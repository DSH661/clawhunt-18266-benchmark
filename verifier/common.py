"""Shared infrastructure for the independent Nest verifier (#18266).

The verifier never imports the target Django project. It copies the target to a
throw-away directory, creates a throw-away PostgreSQL 16 database, runs
`manage.py migrate` and `scripts/seed.py` as subprocesses, starts the target's
own `runserver` and then talks to it only through HTTP + its own psycopg
connection + the PostgreSQL statement log.
"""
import base64
import http.cookiejar
import json
import os
import re
import secrets
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

import psycopg

PY = sys.executable
PG_HOST = os.environ.get("NEST_PG_HOST", "127.0.0.1")
PG_PORT = os.environ.get("NEST_PG_PORT", "54329")
PG_USER = os.environ.get("NEST_PG_USER", "postgres")
POLICY_VERSION = "nest-harbor-verifier-v1"

# Strong 66-char test secret used only by the verifier's throw-away instances.
VERIFY_SECRET_KEY = "verify-only-secret-key-0123456789-abcdefghijklmnopqrstuvwxyz-9F8E7D6C"
ALLOWED_ORIGIN = "https://nest.example.test"
EVIL_ORIGIN = "https://evil.example"


def free_port():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


class HttpResult:
    def __init__(self, status, headers, body):
        self.status = status
        self.headers = {k.lower(): v for k, v in headers}
        self.raw_headers = headers
        self.body = body

    @property
    def text(self):
        return self.body.decode("utf-8", "replace")

    def json(self):
        try:
            return json.loads(self.body.decode("utf-8"))
        except Exception:
            return None


class HttpSession:
    """urllib session with its own cookie jar (thread-safe when each thread owns one)."""

    def __init__(self, base_url):
        self.base_url = base_url
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))

    def url(self, path):
        if path.startswith("http://") or path.startswith("https://"):
            return path
        return self.base_url.rstrip("/") + path

    def request(self, method, path, token=None, json_body=None, data=None, headers=None, files=None, timeout=30):
        headers = dict(headers or {})
        body = None
        if token:
            headers["Authorization"] = "Bearer " + token
        if json_body is not None:
            body = json.dumps(json_body).encode("utf-8")
            headers.setdefault("Content-Type", "application/json")
        elif files:
            boundary = "----nestverify" + uuid.uuid4().hex
            parts = []
            for name, value in (data or {}).items():
                parts.append(("--" + boundary + "\r\nContent-Disposition: form-data; name=\"" + name + "\"\r\n\r\n" + str(value) + "\r\n").encode("utf-8"))
            for field, filename, content, ctype in files:
                head = "--" + boundary + "\r\nContent-Disposition: form-data; name=\"" + field + "\"; filename=\"" + filename + "\"\r\nContent-Type: " + ctype + "\r\n\r\n"
                parts.append(head.encode("utf-8") + content + b"\r\n")
            parts.append(("--" + boundary + "--\r\n").encode("utf-8"))
            body = b"".join(parts)
            headers["Content-Type"] = "multipart/form-data; boundary=" + boundary
        elif data is not None:
            body = urllib.parse.urlencode(data).encode("utf-8")
            headers.setdefault("Content-Type", "application/x-www-form-urlencoded")
        req = urllib.request.Request(self.url(path), data=body, method=method.upper(), headers=headers)
        try:
            with self.opener.open(req, timeout=timeout) as r:
                return HttpResult(r.status, r.headers.items(), r.read())
        except urllib.error.HTTPError as e:
            return HttpResult(e.code, e.headers.items(), e.read() if e.fp is not None else b"")
        except Exception as e:  # connection error -> status 0
            return HttpResult(0, [], ("connection error: " + repr(e)).encode("utf-8"))

    def get(self, path, **kw):
        return self.request("GET", path, **kw)

    def post(self, path, **kw):
        return self.request("POST", path, **kw)

    def put(self, path, **kw):
        return self.request("PUT", path, **kw)

    def patch(self, path, **kw):
        return self.request("PATCH", path, **kw)

    def delete(self, path, **kw):
        return self.request("DELETE", path, **kw)


def admin_conn():
    return psycopg.connect(host=PG_HOST, port=int(PG_PORT), user=PG_USER, dbname="postgres", autocommit=True, connect_timeout=10)


def db_conn(dbname):
    return psycopg.connect(host=PG_HOST, port=int(PG_PORT), user=PG_USER, dbname=dbname, autocommit=True, connect_timeout=10)


_PG_LOG_CACHE = {}


def pg_log_path():
    """Locate the PostgreSQL statement log: NEST_PG_LOG env var first, else ask the server."""
    if "p" in _PG_LOG_CACHE:
        return _PG_LOG_CACHE["p"]
    env = os.environ.get("NEST_PG_LOG", "").strip()
    if env:
        _PG_LOG_CACHE["p"] = env
        return env
    path = None
    try:
        with admin_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("SHOW data_directory"); data_dir = cur.fetchone()[0]
                cur.execute("SHOW log_directory"); log_dir = cur.fetchone()[0]
                cur.execute("SHOW log_filename"); log_fn = cur.fetchone()[0]
                cur.execute("SHOW logging_collector"); collector = cur.fetchone()[0]
        if str(collector).lower() == "on":
            base = log_dir if os.path.isabs(str(log_dir)) else os.path.join(str(data_dir), str(log_dir))
            if "%" in str(log_fn):
                import glob as _glob
                pat = str(log_fn)
                for tok in ("%Y", "%m", "%d", "%H", "%M", "%S"):
                    pat = pat.replace(tok, "*")
                cands = sorted(_glob.glob(os.path.join(base, pat)), key=os.path.getmtime)
                path = cands[-1] if cands else None
            else:
                path = os.path.join(base, str(log_fn))
    except Exception:
        path = None
    _PG_LOG_CACHE["p"] = path
    return path


def pg_log_size():
    p = pg_log_path()
    if not p:
        return -1
    try:
        return os.path.getsize(p)
    except OSError:
        return -1


def pg_log_since(offset):
    p = pg_log_path()
    if not p or offset is None or offset < 0:
        return ""
    try:
        with open(p, "rb") as f:
            f.seek(offset)
            return f.read().decode("utf-8", "replace")
    except OSError:
        return ""


STMT_RE = re.compile(r"LOG:\s+(?:statement|execute [^:]*):")
PID_RE = re.compile(r"\[(\d+)\]\s+LOG:\s+(.*)")
AUTH_RE = re.compile(r"connection authorized:.*database=([A-Za-z0-9_]+)")


class PgLogIndex:
    """Incrementally map backend pids to database names from the PostgreSQL log.

    statement log lines do not carry the database name, but every connection logs
    `connection authorized: ... database=<name>` for its pid first. Keeping a
    pid -> database map lets the verifier count only the statements executed by
    the throw-away target database even when other tenants share the server.
    """

    def __init__(self):
        self.path = None
        self.offset = 0
        self.partial = ""
        self.pid_db = {}

    def _scan(self):
        path = pg_log_path()
        if not path:
            return
        if path != self.path:
            self.path = path
            self.offset = 0
            self.partial = ""
            self.pid_db = {}
        try:
            size = os.path.getsize(path)
        except OSError:
            return
        if size < self.offset:
            self.offset = 0
            self.partial = ""
            self.pid_db = {}
        if size == self.offset:
            return
        with open(path, "rb") as f:
            f.seek(self.offset)
            chunk = f.read(size - self.offset)
        self.offset = size
        text = self.partial + chunk.decode("utf-8", "replace")
        lines = text.split("\n")
        self.partial = lines.pop() if lines else ""
        for ln in lines:
            m = PID_RE.search(ln)
            if not m:
                continue
            pid, rest = m.group(1), m.group(2)
            am = AUTH_RE.search(rest)
            if am:
                self.pid_db[pid] = am.group(1)

    def snapshot(self):
        self._scan()
        return self.offset

    def count_for_db(self, dbname, offset):
        self._scan()
        chunk = pg_log_since(offset)
        # Include lines that were already buffered as partial at snapshot time.
        count = 0
        for ln in chunk.split("\n"):
            m = PID_RE.search(ln)
            if not m:
                continue
            if self.pid_db.get(m.group(1)) != dbname:
                continue
            if STMT_RE.search("LOG: " + m.group(2)):
                count += 1
        return count


def count_pg_statements(text):
    return len(STMT_RE.findall(text or ""))


class PgCountingProxy:
    """Tiny PostgreSQL wire-protocol proxy that counts SQL statements per client.

    It terminates no protocol state: it forwards raw bytes and only parses the
    client->server stream enough to count Query ('Q') and Execute ('E') frames.
    The target workspace is pointed at this proxy through NEST_DB_HOST/PORT, so
    the verifier can measure the exact SQL budget of any HTTP request without
    reading a shared PostgreSQL log file.
    """

    def __init__(self, upstream_host, upstream_port):
        self.upstream = (upstream_host, int(upstream_port))
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(128)
        self.port = self.sock.getsockname()[1]
        self.count = 0
        self.lock = threading.Lock()
        self.running = True
        self.thread = threading.Thread(target=self._accept_loop, daemon=True)
        self.thread.start()

    def _accept_loop(self):
        while self.running:
            try:
                c, _ = self.sock.accept()
            except OSError:
                break
            threading.Thread(target=self._handle, args=(c,), daemon=True).start()

    @staticmethod
    def _recv_exact(s, n):
        buf = b""
        while len(buf) < n:
            chunk = s.recv(n - len(buf))
            if not chunk:
                return None
            buf += chunk
        return buf

    def _inc(self):
        with self.lock:
            self.count += 1

    def snapshot(self):
        with self.lock:
            return self.count

    def _handle(self, client):
        try:
            client.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            server = socket.create_connection(self.upstream, timeout=15)
            server.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            server.settimeout(None)
        except OSError:
            try:
                client.close()
            except OSError:
                pass
            return

        def back():
            try:
                while True:
                    data = server.recv(65536)
                    if not data:
                        break
                    client.sendall(data)
            except OSError:
                pass
            finally:
                try:
                    client.shutdown(socket.SHUT_WR)
                except OSError:
                    pass

        threading.Thread(target=back, daemon=True).start()
        try:
            # startup phase: SSL/GSSENC request -> loop; StartupMessage -> done
            while True:
                hdr = self._recv_exact(client, 4)
                if hdr is None:
                    return
                ln = struct.unpack("!I", hdr)[0]
                body = self._recv_exact(client, ln - 4) if ln > 4 else b""
                if body is None:
                    return
                server.sendall(hdr + body)
                if len(body) >= 4:
                    code = struct.unpack("!I", body[:4])[0]
                    if code in (80877103, 80877104):
                        continue
                    if code == 80877102:
                        return
                break
            # typed frames
            while True:
                t = self._recv_exact(client, 1)
                if t is None:
                    break
                hdr = self._recv_exact(client, 4)
                if hdr is None:
                    break
                ln = struct.unpack("!I", hdr)[0]
                body = self._recv_exact(client, ln - 4) if ln > 4 else b""
                if body is None:
                    break
                if t in (b"Q", b"E"):
                    self._inc()
                server.sendall(t + hdr + body)
        except OSError:
            pass
        finally:
            try:
                client.close()
            except OSError:
                pass
            try:
                server.close()
            except OSError:
                pass

    def close(self):
        self.running = False
        try:
            self.sock.close()
        except OSError:
            pass


class TargetContext:
    """Throw-away verification environment for one target directory."""

    def __init__(self, target, label=None, keep=False, timeout=600):
        self.target_src = os.path.abspath(target)
        self.label = label or target
        self.keep = keep
        self.timeout = timeout
        self.tmp = tempfile.mkdtemp(prefix="nest_verify_")
        self.work = os.path.join(self.tmp, "app")
        shutil.copytree(
            self.target_src, self.work,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo", "logs", "media", ".pytest_cache", ".work", ".git", "node_modules"),
        )
        self.db_name = "nestv_" + uuid.uuid4().hex[:12]
        self.port = free_port()
        self.short_port = free_port()
        self.log_file = os.path.join(self.tmp, "app.log")
        self.media_root = os.path.join(self.tmp, "media")
        os.makedirs(self.media_root, exist_ok=True)
        self.secret_key = VERIFY_SECRET_KEY
        self.proxy = PgCountingProxy(PG_HOST, PG_PORT)
        self.base_env = self._make_env()
        self.proc = None
        self.proc_short = None
        self.server_log = os.path.join(self.tmp, "server.log")
        self.server_log_short = os.path.join(self.tmp, "server_short.log")
        self.meta = {}
        self.state = {}
        self.pg_log = PgLogIndex()

    def query_count(self):
        return self.proxy.snapshot()

    def _make_env(self, **overrides):
        env = {k: v for k, v in os.environ.items() if not k.startswith("NEST_")}
        env.update({
            "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8",
            "PGSSLMODE": "disable",
            "NEST_DB_NAME": self.db_name, "NEST_DB_HOST": "127.0.0.1", "NEST_DB_PORT": str(self.proxy.port),
            "NEST_DB_USER": PG_USER, "NEST_DB_PASSWORD": "",
            "NEST_SECRET_KEY": self.secret_key,
            "NEST_LOG_FILE": self.log_file, "NEST_MEDIA_ROOT": self.media_root,
            "NEST_TOKEN_TTL_SECONDS": "3600", "NEST_MAX_LOGIN_FAILURES": "5",
            "NEST_LOCKOUT_SECONDS": "3", "NEST_MAX_UPLOAD_BYTES": str(1024 * 1024),
            "NEST_ALLOWED_ORIGINS": ALLOWED_ORIGIN,
        })
        env.update(overrides)
        return env

    @property
    def base_url(self):
        return "http://127.0.0.1:{}".format(self.port)

    def url(self, path):
        return self.base_url.rstrip("/") + path

    def setup(self):
        t0 = time.time()
        with admin_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("DROP DATABASE IF EXISTS " + self.db_name + " WITH (FORCE)")
                cur.execute("CREATE DATABASE " + self.db_name)
        r = self.run([PY, "-X", "utf8", "manage.py", "migrate", "--noinput"], timeout=180)
        if r.returncode != 0:
            raise RuntimeError("migrate failed: " + (r.stdout + r.stderr)[-800:])
        r = self.run([PY, "-X", "utf8", "scripts/seed.py"], timeout=300)
        if r.returncode != 0:
            raise RuntimeError("seed failed: " + (r.stdout + r.stderr)[-800:])
        self.meta["seed_output"] = (r.stdout or "").strip().splitlines()[-1] if (r.stdout or "").strip() else ""
        with db_conn(self.db_name) as conn:
            with conn.cursor() as cur:
                cur.execute("ANALYZE")
        self.start_server()
        self.meta["setup_seconds"] = round(time.time() - t0, 2)

    def run(self, args, env=None, timeout=120, cwd=None):
        return subprocess.run(args, cwd=cwd or self.work, env=env or self.base_env, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=timeout)

    def start_server(self, port=None, env_overrides=None, log_path=None):
        port = port or self.port
        log_path = log_path or self.server_log
        env = dict(self.base_env)
        if env_overrides:
            env.update(env_overrides)
        logf = open(log_path, "ab")
        proc = subprocess.Popen(
            [PY, "-X", "utf8", "manage.py", "runserver", "127.0.0.1:{}".format(port), "--noreload"],
            cwd=self.work, env=env, stdout=logf, stderr=subprocess.STDOUT,
        )
        base = "http://127.0.0.1:{}".format(port)
        deadline = time.time() + 45
        while time.time() < deadline:
            if proc.poll() is not None:
                raise RuntimeError("server exited early (rc={}); see {}".format(proc.returncode, log_path))
            try:
                with urllib.request.urlopen(base + "/healthz", timeout=2) as r:
                    if r.status == 200:
                        return proc
            except Exception:
                time.sleep(0.25)
        proc.kill()
        raise RuntimeError("server did not become ready on " + base)

    def start_short_ttl_server(self):
        self.proc_short = self.start_server(port=self.short_port, env_overrides={"NEST_TOKEN_TTL_SECONDS": "2"}, log_path=self.server_log_short)
        return "http://127.0.0.1:{}".format(self.short_port)

    def db(self):
        return db_conn(self.db_name)

    def scalar(self, sql, params=None):
        with self.db() as conn:
            with conn.cursor() as cur:
                if params:
                    cur.execute(sql, params)
                else:
                    cur.execute(sql)
                row = cur.fetchone()
                return row[0] if row else None

    def query(self, sql, params=None):
        with self.db() as conn:
            with conn.cursor() as cur:
                if params:
                    cur.execute(sql, params)
                else:
                    cur.execute(sql)
                return cur.fetchall()

    def http(self):
        return HttpSession(self.base_url)

    def new_session(self, base_url=None):
        return HttpSession(base_url or self.base_url)

    def snapshot_pg_log(self):
        return self.pg_log.snapshot()

    def pg_statements_since(self, offset, settle=0.25):
        time.sleep(settle)
        count = self.pg_log.count_for_db(self.db_name, offset)
        return count, pg_log_since(offset)

    def server_log_tail(self, n=800):
        try:
            return open(self.server_log, "rb").read()[-n:].decode("utf-8", "replace")
        except OSError:
            return ""

    def teardown(self):
        for key in ("proc", "proc_short"):
            p = getattr(self, key)
            if p is not None and p.poll() is None:
                try:
                    p.terminate()
                    p.wait(timeout=5)
                except Exception:
                    try:
                        p.kill()
                    except Exception:
                        pass
        if not self.keep:
            try:
                with admin_conn() as conn:
                    with conn.cursor() as cur:
                        cur.execute("DROP DATABASE IF EXISTS " + self.db_name + " WITH (FORCE)")
            except Exception:
                pass
            shutil.rmtree(self.tmp, ignore_errors=True)
        try:
            self.proxy.close()
        except Exception:
            pass


def p95(values):
    nums = sorted(float(x) for x in values)
    if not nums:
        return 0.0
    if len(nums) == 1:
        return nums[0]
    k = (len(nums) - 1) * 0.95
    f = int(k)
    c = min(f + 1, len(nums) - 1)
    return nums[f] + (nums[c] - nums[f]) * (k - f)


def mk(cid, name, passed, detail="", expected="", group=""):
    return {"id": cid, "name": name, "group": group or cid[0], "passed": bool(passed), "detail": str(detail)[:600],
            "expected": str(expected)[:300]}


CSRF_RE = re.compile(r'name="csrfmiddlewaretoken"\s+value="([^"]+)"')


def parse_csrf(html_text):
    m = CSRF_RE.search(html_text or "")
    return m.group(1) if m else None


def session_login(ctx, email, password):
    """Log in through the cookie-session HTML form (fetches the CSRF token first)."""
    s = ctx.new_session()
    r = s.get("/account/login")
    token = parse_csrf(r.text)
    form = {"email": email, "password": password}
    if token:
        form["csrfmiddlewaretoken"] = token
    r2 = s.post("/account/login", data=form, headers={"Referer": ctx.url("/account/login")})
    return s, r2


def json_or_none(resp):
    try:
        return json.loads(resp.body.decode("utf-8"))
    except Exception:
        return None


def b64e(data):
    return base64.b64encode(data).decode("ascii")


def ensure_no_secret_values(text, forbidden):
    low = (text or "")
    return [x for x in forbidden if x and x in low]
