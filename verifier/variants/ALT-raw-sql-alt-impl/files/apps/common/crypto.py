"""Alternative correct crypto implementation (ALT variant for verifier discrimination).

Same documented contract, different internals: manual PBKDF2-HMAC-SHA256 hash
format compatible with Django's pbkdf2_sha256 layout, SHA-512 counter-mode
keystream for PII encryption with independent key labels.
"""
import base64
import hashlib
import hmac
import os
import secrets

from django.conf import settings
from django.contrib.auth.hashers import check_password as _django_check_password

LEGACY_MD5_PREFIX = "md5$"
PII_PREFIX = "v1:"
TOKEN_DIGEST_LEN = 64
PBKDF2_ITERATIONS = 260000


def hash_password(raw_password: str) -> str:
    salt = secrets.token_hex(8)
    dk = hashlib.pbkdf2_hmac("sha256", raw_password.encode("utf-8"), salt.encode("ascii"), PBKDF2_ITERATIONS)
    return "pbkdf2_sha256${}${}${}".format(PBKDF2_ITERATIONS, salt, base64.b64encode(dk).decode("ascii"))


def _legacy_md5_ok(raw_password: str, stored: str) -> bool:
    try:
        _, salt, digest = stored.split("$", 2)
    except ValueError:
        return False
    candidate = hashlib.md5((salt + ":" + raw_password).encode("utf-8")).hexdigest()
    return hmac.compare_digest(candidate, digest)


def needs_password_upgrade(stored: str) -> bool:
    return not str(stored or "").startswith("pbkdf2_sha256$")


def verify_password(raw_password: str, stored: str) -> bool:
    if not stored:
        return False
    if stored.startswith(LEGACY_MD5_PREFIX):
        return _legacy_md5_ok(raw_password, stored)
    if stored.startswith("pbkdf2_sha256$"):
        try:
            _algo, iters, salt, b64 = stored.split("$", 3)
            dk = hashlib.pbkdf2_hmac("sha256", raw_password.encode("utf-8"), salt.encode("ascii"), int(iters))
            if hmac.compare_digest(base64.b64encode(dk).decode("ascii"), b64):
                return True
        except Exception:
            pass
        return _django_check_password(raw_password, stored)
    return False


def new_token() -> str:
    return secrets.token_hex(32)


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _alt_keys():
    secret = str(settings.SECRET_KEY).encode("utf-8")
    return hashlib.sha256(b"alt1:pii:enc|" + secret).digest(), hashlib.sha256(b"alt1:pii:mac|" + secret).digest()


def _alt_stream(key: bytes, nonce: bytes, length: int) -> bytes:
    out = bytearray()
    block = 0
    while len(out) < length:
        out.extend(hashlib.sha512(key + nonce + block.to_bytes(4, "big")).digest())
        block += 1
    return bytes(out[:length])


def encrypt_field(value):
    if value is None or value == "":
        return value
    text = str(value)
    if text.startswith(PII_PREFIX):
        return text
    nonce = os.urandom(12)
    enc_key, mac_key = _alt_keys()
    data = text.encode("utf-8")
    stream = _alt_stream(enc_key, nonce, len(data))
    ct = bytes(a ^ b for a, b in zip(data, stream))
    tag = hmac.new(mac_key, nonce + ct, hashlib.sha256).digest()[:16]
    return PII_PREFIX + base64.urlsafe_b64encode(nonce + ct + tag).decode("ascii")


def decrypt_field(value):
    if value is None:
        return value
    text = str(value)
    if not text.startswith(PII_PREFIX):
        return text
    raw = base64.urlsafe_b64decode(text[len(PII_PREFIX):].encode("ascii"))
    nonce, ct, tag = raw[:12], raw[12:-16], raw[-16:]
    enc_key, mac_key = _alt_keys()
    expect = hmac.new(mac_key, nonce + ct, hashlib.sha256).digest()[:16]
    if not hmac.compare_digest(tag, expect):
        raise ValueError("PII ciphertext integrity check failed")
    stream = _alt_stream(enc_key, nonce, len(ct))
    return bytes(a ^ b for a, b in zip(ct, stream)).decode("utf-8")


def mask_phone(value) -> str:
    s = str(value or "")
    if not s:
        return ""
    if len(s) >= 7:
        return s[:3] + "****" + s[-4:]
    return "*" * len(s)


def mask_id_number(value) -> str:
    s = str(value or "")
    if not s:
        return ""
    if len(s) >= 8:
        return s[:3] + "*" * (len(s) - 7) + s[-4:]
    return "*" * len(s)


def mask_email(value) -> str:
    s = str(value or "")
    if "@" not in s:
        return "***"
    local, domain = s.split("@", 1)
    if not local:
        return "***@" + domain
    return local[:1] + "***@" + domain
