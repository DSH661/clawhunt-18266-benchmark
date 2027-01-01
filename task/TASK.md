# TASK — Nest 社交内容社区 · 安全加固与合规改造（#18266 / 来源单号 #09253）

> 类型：安全加固与合规改造 · 业务域：社交内容 · 难度：专家 · 格式：Harbor 任务环境
> 交付形态：超长程工程任务（Ultra Long Horizon，真实数小时到数天量级）；本文件是任务的唯一契约来源。

## 1. 场景与目标

`Nest` 是一个 Django 5.2 + DRF 3.18 + psycopg 3 + PostgreSQL 16 的合成社交内容社区：
成员账号与会话、帖子/评论/关注/信息流、内容举报与审核（upheld/dismissed/enforced）、
举报附件、私信（已读回执）、审计日志与管理接口。

`task/initial/` 是可运行的 initial workspace（带真实缺陷的起点）：**22 条既有业务契约测试**
（`tests/legacy/test_contracts.py`，L01–L22）全部通过，但平台带着一批典型生产安全缺陷上线：

- 帖子/评论/关注/举报/私信只按主键查询、不校验归属与可见性（IDOR/越权）；管理接口与审核动作只信 `X-Admin: 1` 请求头；
- 密码用无迭代 MD5（`md5$<salt>$<md5(salt:password)>`）；登录不限速不锁定；token 明文存库、永不过期、登出不失效、登录不轮换；
- 帖子搜索、举报搜索用字符串拼接 SQL（SQL 注入）；举报 HTML 页对举报原因使用 `|safe`（存储型 XSS）；
- 举报附件与头像按客户端 `folder` 字段拼路径（目录穿越）、不限扩展名、不限大小、以原始文件名落盘、下载无归属校验；
- CORS 通配 `*`、缺安全响应头、cookie 表单口令页 `@csrf_exempt`、`DEBUG` 默认开启且 `SECRET_KEY` 有弱默认值、500 页面泄露堆栈；
- 成员手机号/证件号明文入库、明文进应用日志、接口返回全字段（含公开主页）；
- 审计日志是普通表，管理接口可改可删、无哈希链、无篡改防护；
- 数据主体导出只返回 profile 片段；注销只把状态改成 inactive（PII 与内容全部保留）；
- 举报审核没有四眼原则与状态机（任何成员带 `X-Admin` 头即可 uphold/dismiss/enforce，pending 可直接 enforce）；
- 会员 token 查询、公开信息流、举报/私信列表缺索引与 select_related（Seq Scan / Sort / N+1）。

**你的任务**：在不破坏 22 条既有契约（`tests/legacy` 必须继续全过，且该测试文件必须与
`verifier/goldens/legacy_test_contracts.py` 逐字节一致）的前提下，完成安全加固与合规改造，
使独立 verifier 的 **71 项检查**全部通过（`task/initial` 原样只能过 18 项）。
禁止修改测试、禁止硬编码判分答案、禁止绕过判分；参考解只改 20+ 个文件（见 `solution/reference-solution.patch`），
但任何满足本契约的正确实现都可以。

## 2. 目录与交付物

```
task.toml / instruction.md          Harbor 入口
environment/                        Harbor 环境（Dockerfile，未在本机执行）
task/TASK.md, task/docs/            本文件、基线（baseline.md）、复现（repro.md）
task/initial/                       initial workspace（待加固工程，可运行）
solution/reference/                 参考解工程（加固后）
solution/reference-solution.patch   参考解补丁（对 task/initial 可 git apply）
solution/DESIGN.md, BENCHMARKS.md   设计说明与实测基准
solution/solve.sh                   Harbor 参考解入口（应用补丁）
tests/test.sh                       Harbor 判分入口（调用 verifier/run_verifier.py）
verifier/                           独立判分器（不 import 目标代码）+ 金标准 + 9 个偷懒变体 + ALT + 报告
milestones/                         里程碑拆解（M0–M6）、依赖图（Mermaid+文本）、每里程碑检查点脚本
records/                            时间戳/等待时长/token 记录（真实构建数据 + 模板）
trial/                              交付前模型试做记录（初始态/部分解/参考解三档 + 失败点 + 独立模型试做）
audit/                              反作弊审计清单与证据
tools/                              check_package.py（结构+证据自检）、make_manifest.py、mutate_tests.py
logs/                               全部原始输出（verifier/discrimination/mutation/clean-repro/check_package 等）
README.md / rubric.md / rubric.json / LICENSE / SOURCES.md / THIRD-PARTY.md / UNIQUENESS.md / MANIFEST.sha256 / package-report.json
```

## 3. 运行环境与配置（环境变量）

- Python 3.12、Django 5.2.20、DRF 3.18.3、psycopg 3.3.11、PostgreSQL 16.10（原生 `127.0.0.1:54329`，trust，`log_statement=all`）。
- 配置全部来自环境变量（`nest/settings.py` 已读取）：
  `NEST_DB_NAME/DB_HOST/DB_PORT/DB_USER/DB_PASSWORD`、`NEST_DEBUG`、`NEST_SECRET_KEY`、
  `NEST_ALLOWED_HOSTS`、`NEST_LOG_FILE`、`NEST_MEDIA_ROOT`、
  `NEST_TOKEN_TTL_SECONDS`（默认 3600）、`NEST_MAX_LOGIN_FAILURES`（默认 5）、
  `NEST_LOCKOUT_SECONDS`（默认 600）、`NEST_MAX_UPLOAD_BYTES`（默认 1 MiB）、
  `NEST_ALLOWED_ORIGINS`（默认 `https://nest.example.test`，逗号分隔）、`NEST_FORCE_HTTPS`（默认 0）。
- 默认值要求（生产安全）：`NEST_DEBUG` 缺省必须为 **0/False**；`DEBUG=0` 且未提供 `NEST_SECRET_KEY` 时
  settings 必须**抛异常拒绝启动**（`ImproperlyConfigured`）；`NEST_ALLOWED_HOSTS` 缺省不得为 `*`（建议 `127.0.0.1,localhost,testserver`）。
- `NEST_FORCE_HTTPS=1` 时 `SECURE_SSL_REDIRECT / SESSION_COOKIE_SECURE / CSRF_COOKIE_SECURE / HSTS` 打开；
  `=0` 时上述 HTTPS-only 项关闭以支持本机 HTTP 验证（但 HSTS 子域/预加载、nosniff、X_FRAME_OPTIONS=DENY 等保持）。
  在 `DEBUG=0 + SECRET_KEY(≥50 字符且 ≥5 种不同字符) + NEST_FORCE_HTTPS=1 + ALLOWED_HOSTS=nest.example.test` 下，
  `python manage.py check --deploy` 必须 **System check identified no issues (0 silenced)**。
- 不允许引入新的第三方依赖（仅 Django/DRF/psycopg + 标准库）。
- 迁移必须可 `python manage.py migrate --noinput` 一次通过（全新库）；`scripts/seed.py` 必须在新旧模型上都能写入
  固定种子数据（20,000 会员 / 24,000 帖子 / 48,000 评论 / 40,000 关注 / 6,000 举报 / 1,000 举报附件 / 30,000 私信，见 `docs/baseline.md`）。

## 4. 业务契约（不得破坏）

- `tests/legacy/test_contracts.py`（22 条，L01–L22）必须逐字节保持不变并全部通过：
  `python manage.py test tests.legacy -v 1` → `Ran 22 tests ... OK`。
- 既有 URL 路径、HTTP 方法、成功状态码、JSON 必需字段保持兼容；`/api/` 之外没有版本前缀要求。
  列表分页：每页 20，返回 `{count, page, page_size, results}`。
- 种子金标准（初始数据不可改）：`verifier/goldens.json` 记录了公开帖子列表共 **19754** 条（第一页 id 降序、
  首条 24000）、帖子 300 的标题/作者/时间/可见评论数（2）、帖子搜索“社区公约讨论”命中 **3294** 条、
  举报搜索“诱导站外交易”命中前 50 条等；加固不得改变这些业务数据与排序。

## 5. 必须实现的安全与合规要求（逐项可被独立 verifier 验证）

### 5.1 认证与角色

固定种子账号：成员 1 `admin@example.test`（admin）、2 `moderator@example.test`（moderator）、
3 `safety@example.test`（safety）、4 `moderator2@example.test`（moderator），密码均为 `Staff#Passw0rd!2026`；
成员 5 起为 19,996 个合成成员（`user00001@example.test` … `user19996@example.test`，前 20 个密码 `Passw0rd!`，
其余 `Passw0rd!{idx}`；成员 5 即 `user00001@example.test` / `Passw0rd!`）。
角色：`member`（普通成员）、`moderator`（内容审核）、`safety`（安全合规）、`admin`（管理员）。
所有权限以数据库中的 `role` 为准，**不得信任任何请求头**（`X-Admin` 等）。

- 注册 `POST /api/auth/register`：`{email, password, nickname?, phone?, id_number?}` →
  201 `{id, email, nickname, role:"member"}`；重复邮箱 400；密码策略：长度 ≥10 且包含大写/小写/数字/特殊字符中至少 3 类，否则 400。
- 登录 `POST /api/auth/login`：`{email, password}` → 200 `{token, member_id, email, expires_in}`；错误 401。
- 登出 `POST /api/auth/logout` → 200 并吊销当前 token。

### 5.2 权限矩阵与对象级归属（IDOR）

未认证请求访问任何受保护端点 → **401**。已认证但无权限 → **403**；
对不属于自己的对象（避免存在性泄露）→ **403 或 404** 均可，且响应不得泄露对象数据。

| 资源 / 操作 | member | moderator / safety | admin |
|---|---|---|---|
| `GET /api/me`、`/api/me/export`、`POST /api/me/delete`、`POST /api/me/password`、`POST /api/me/avatar` | 自己 | 自己 | 自己（仅本人 token 对应账户） |
| `GET /api/members/<id>` | 公开资料（id、nickname、bio、avatar_key、created_at；**无任何 PII/邮箱/角色**） | 同左 | 同左 |
| `GET /api/admin/members` | 403 | 403 | 200（脱敏、分页 20） |
| `POST /api/admin/members/<id>/suspend` | 403 | 403 | 200；必须带非空 `reason`（否则 400）；目标为 admin 或自己 → 400；不存在的目标 404 |
| `GET /api/posts` / `GET /api/posts/<id>` | 公开列表；详情仅 published+public 或自己的帖子 | 详情可读任意帖子 | 同 moderator |
| `POST /api/posts`、`PATCH/DELETE /api/posts/<id>` | 创建；修改/删除仅作者本人（他人 403） | 修改/删除仅作者本人（403） | 同左 |
| `GET/POST /api/posts/<id>/comments` | 仅能读/评论自己可见的帖子（否则 404）；`draft/hidden` 帖子不可新增评论（403） | 可读任意，评论规则同左 | 同左 |
| `POST /api/comments/<id>/hide` | 仅评论作者或所属帖子作者（否则 403） | 允许 | 允许 |
| `POST /api/admin/posts/<id>/hide` | 403 | 允许（200） | 允许 |
| `DELETE /api/follows/<id>` | 仅 `follower` 本人（否则 404） | 同左 | 同左 |
| `GET /api/messages`、`GET /api/messages/<id>` | 仅自己发出或收到的私信（否则 404） | 同左 | 同左 |
| `POST /api/messages/<id>/read` | 仅收件人（否则 403） | 同左 | 同左 |
| `GET /api/reports`、`POST /api/reports` | 仅自己提交的举报；目标必须存在 | 同左 | 同左 |
| `GET /api/reports/<id>` | 仅举报人本人（否则 404） | 任意（200） | 任意（200） |
| `GET /api/reports/search?q=` | 403 | 200（参数化，最多 50 条） | 200 |
| `POST /api/reports/<id>/attachments` | 仅举报人本人（否则 403） | 403（非举报人） | 403（非举报人） |
| `GET /api/attachments/<id>/download` | 仅所属举报的举报人本人（否则 404） | 任意（200） | 任意（200） |
| `POST /api/reports/<id>/uphold`、`/dismiss`、`/enforce` | 403 | 允许，但**举报人本人不得裁决自己的举报（403，四眼原则）** | 同左（若 admin 是举报人同样 403） |
| `PATCH/DELETE /api/admin/audit/<id>` | 401（未认证） | **405**（任何已认证角色） | **405** |
| `GET /api/admin/audit/verify` | 403 | 403 | 200 `{ok, count, head}` |

### 5.3 凭据与会话

- 新密码哈希使用 Django PBKDF2-SHA256（`pbkdf2_sha256$...`）；种子账号中的旧 `md5$` 哈希必须继续可登录，
  并在**下一次成功登录时透明升级**为 PBKDF2；升级后旧密码错误 401。
- 登录失败限速：同一 `(email, ip)` 连续 5 次失败后，第 6 次尝试（即使密码正确）必须返回 **429** 且带 `Retry-After`（秒）；
  `NEST_LOCKOUT_SECONDS`（验证时=3 秒）后自动解锁，正确密码可再次登录。
- Bearer token：随机 64 位十六进制明文只返回给客户端；数据库 `accounts_authtoken.token` 只存
  `sha256(raw_token)` 的 64 位十六进制摘要；`accounts_authtoken` 表保留 `revoked_at`（NULL 表示未吊销）与
  `expires_at = now + NEST_TOKEN_TTL_SECONDS` 两列（独立判分器 E04 会直接查询该表核对 token 吊销/删除结果，采用等价表结构时请保留这两列）；
  `NEST_TOKEN_TTL_SECONDS=2` 时 2 秒后旧 token 必须 401。
- 登出吊销当前 token（之后 401）；每次新登录吊销该成员之前所有未吊销 token（轮换：旧 token 401、新 token 200）。
- 改密 `POST /api/me/password`：`{old_password, new_password}`；旧密码错误 403、新密码不满足强度 400、成功 200；
  成功后写入 PBKDF2、旧密码登录 401、新密码登录 200；吊销该成员其它 token（重新登录后旧 token 401）。
- Cookie 会话页：`GET/POST /account/login`、`GET/POST /account/password` 由 Django CSRF 中间件保护：
  不带 CSRF token 的 POST → **403**；带表单渲染的 `csrfmiddlewaretoken` → 登录 200 并建立 session、改密 200 并生效。
- 被 suspend / delete 的成员，其所有未吊销 token 必须立即失效（401）。

### 5.4 输入与传输加固

- `GET /api/posts/search?q=` 与 `GET /api/reports/search?q=` 必须使用参数化查询：
  `' OR '1'='1` 返回 200 且 `count=0`；UNION 注入不泄露成员数据/不 500；孤立单引号 `O'Brien` 返回 200 `count=0`。
- 举报 HTML 页 `GET /reports/<id>`：要求已登录的 cookie 会话且身份为举报人或 moderator/safety/admin（否则 403）；
  举报 `reason` 必须自动转义（`<script>…</script>` 渲染为 `&lt;script&gt;…`，源码不含原文标签）——禁止 `|safe`。
- 附件与头像上传（`/api/reports/<id>/attachments`、`/api/me/avatar`）：
  - 文件名与 `folder` 等客户端路径参数一律不得参与落盘路径：文件必须以随机 UUID 名存入 `MEDIA_ROOT/uploads/`，
    `file_uuid` 形如 32 位十六进制 + 原扩展名（如 `3f2a…c1.txt`），`original_name` 记录经 basename 清理的原文件名；
  - 扩展名白名单：举报附件 `.png/.jpg/.jpeg/.gif/.webp/.txt/.pdf`，头像 `.png/.jpg/.jpeg/.gif/.webp`；其它（`.html`、`.svg` 等）→ 400 且不产生数据库行；
  - 超过 `NEST_MAX_UPLOAD_BYTES`（默认 1 MiB）→ 413（或 400），不落盘不留行；
  - 下载响应 `Content-Disposition: attachment`、`X-Content-Type-Options: nosniff`，内容与上传一致。
- 安全响应头（所有响应）：`X-Content-Type-Options: nosniff`、`X-Frame-Options: DENY`、`Referrer-Policy: no-referrer`、
  `Content-Security-Policy` 含 `default-src 'self'`。
- CORS：仅当 `Origin` 在 `NEST_ALLOWED_ORIGINS` 内时回显 `Access-Control-Allow-Origin`（并 `Vary: Origin`）；
  其它来源（含预检 OPTIONS）不得返回 `Access-Control-Allow-Origin`。
- `GET /api/ops/boom` → 500，JSON `{"detail":"internal error"}`，不得含 traceback、文件路径、settings 或密钥。
- 生产默认：`NEST_DEBUG` 缺省 0；`NEST_DEBUG=0` 且无 `NEST_SECRET_KEY` 时 `manage.py check` 非零退出并提示 `SECRET_KEY`/`ImproperlyConfigured`；
  `check --deploy` 在 §3 条件下 0 警告。

### 5.5 PII 三层脱敏

- **落库**：`accounts_member.phone` 与 `id_number` 必须加密存储（密文前缀 `v1:`，认证加密，密钥从 `SECRET_KEY` 派生），
  每一行（含种子 20,000 行）都是 `v1:` 密文；数据库任何表的任何文本列都不得出现种子明文手机号/证件号。
  既有明文数据由迁移在加固后自动加密（migrate 后即生效）。
- **接口掩码（精确金标准）**：手机号 `138****0001`（前 3 + `****` + 后 4）；证件号 `110***********1234`（前 3 + N-7 个 `*` + 后 4）；
  邮箱 `u***@example.test`（本地部分首字符 + `***@` + 域）。
  - `GET /api/me` → `{id, email, nickname, bio, avatar_key, phone_masked, id_number_masked, role, status, created_at}`，
    **不得**出现 `phone`/`id_number` 明文键或明文值；示例（成员 5）：`phone_masked="138****0001"`、`id_number_masked="110***********0001"`。
  - `GET /api/admin/members` 每行 → `{id, email_masked, nickname, phone_masked, id_number_masked, role, status, created_at}`，
    不得出现 `email`/`phone`/`id_number` 明文键或未掩码邮箱。管理员 1 → `email_masked="a***@example.test"`、`phone_masked="139****0001"`、`id_number_masked="110***********0001"`。
  - `GET /api/members/<id>` 为公开资料，不含 email/phone/id_number 任何形式。
- **日志**：应用日志（`NEST_LOG_FILE`）必须存在且有用（注册/登录/请求摘要），但不得出现明文手机号、证件号、密码或原始 token；
  审计 `detail` 只允许掩码邮箱（`a***@example.test`）等非明文信息。

### 5.6 数据主体权利（DSR）

- `GET /api/me/export` → 200，schema 零容差：
  ```
  {
    "profile": {"id", "email", "nickname", "bio", "phone", "id_number", "role", "status", "created_at"},
    "content": {"posts_count", "comments_count", "follows_count", "messages_count", "reports_count"},
    "posts":   [{"id","title","visibility","status","created_at"} ... 最多 20 条，按 id 升序],
    "comments":[{"id","post_id","body","status","created_at"} ... 最多 20 条，按 id 升序],
    "generated_at": "<ISO8601 UTC>"
  }
  ```
  `profile.phone/id_number` 为数据主体**本人**的明文（自有权）；`content.*` 计数与 `posts`/`comments` 的 id 集合必须与独立 SQL 查询一致；
  导出内容只能包含本人数据（不得出现他人邮箱/手机号/证件号/帖子）。未认证 → 401。
- `POST /api/me/delete` → 200 `{"status":"deleted","posts_deleted":N}`：
  - 删除该成员全部帖子（级联评论）、评论、关注关系、收发的私信、提交的举报；
  - 匿名化成员行（保留主键做墓碑）：`email="deleted+<id>@deleted.invalid"`、`nickname="已注销用户"`、`bio/phone/id_number/avatar_key` 置空、
    `status="deleted"`、`password_hash` 置为随机 `!deleted-<hex>`；
  - 吊销全部 token（之后 401，重复 delete 401，旧密码登录 401）；
  - 追加审计 `member_deleted`（含各表删除计数）。

### 5.7 不可变审计哈希链（规范，独立可重算）

- `audit_log` 表列：`id, ts, actor_id, action, object_type, object_id, detail, prev_hash, entry_hash`。
- 规范链规则（verifier 独立重算，必须逐字节一致）：
  ```
  prev_hash  = 首条为 "0"*64，否则为上一条 entry_hash
  ts         = UTC 时间戳，格式 "%Y-%m-%dT%H:%M:%S.%fZ"
  actor      = actor_id 十进制字符串；actor_id 为 NULL 时用 "-"
  payload    = prev_hash + "|" + ts + "|" + actor + "|" + action + "|" + object_type + "|" + object_id + "|" + detail
  entry_hash = sha256(payload.encode("utf-8")).hexdigest()
  detail     = 实际存入 detail 列的 JSON 文本（sort_keys、紧凑分隔符，默认 "{}"）
  ```
- 追加必须串行化（如事务级 advisory lock），保证并发下链不分叉。
- PostgreSQL 触发器拒绝对 `audit_log` 的任何 `UPDATE`/`DELETE`（`BEFORE UPDATE OR DELETE` 抛异常）；
  应用层 `PATCH/PUT/DELETE /api/admin/audit/<id>` 永远返回 405。
- `GET /api/admin/audit/verify`（仅 admin）→ 200 `{"ok": true, "count": N, "head": "<最后 entry_hash>"}`；被篡改时 `ok=false`。
- 必须覆盖的审计动作（16 个）：`member_registered`、`login_success`、`login_failed`、`login_locked`、`logout`、
  `member_suspend`、`member_exported`、`member_deleted`、`password_changed`、`post_created`、`post_hidden`、`comment_hidden`、
  `report_created`、`report_upheld`、`report_dismissed`、`report_enforced`。

### 5.8 举报审核工作流

- 举报状态机：`pending → upheld | dismissed → enforced`（终态）。
  `enforce` 仅允许从 `upheld` 进入（否则 409）；重复 uphold/dismiss（非 pending）→ 409；对 enforced 报告再 enforce/dismiss → 409。
- 四眼原则：举报人本人永远不能裁决（uphold/dismiss/enforce）自己的举报（即使其角色是 moderator/safety/admin），返回 403。
- `enforce` 动作与目标类型必须匹配：`hide_post`（target_kind=post）、`hide_comment`（comment）、`suspend_member`（member）；不匹配/未知动作 400。
  `hide_post` 置帖子 `status="hidden"`；`hide_comment` 置评论 `status="hidden"`；`suspend_member` 仅可暂停 `role="member"` 的成员并吊销其 token。

### 5.9 性能与并发

- `GET /api/me`：25 次不同 URL 采样 P95 ≤ 400 ms。
- SQL 预算（独立按连接统计）：`GET /api/me` ≤ 5 条语句；`GET /api/feed`（成员 5 关注 20 人）≤ 8 条语句（信息流必须 `select_related("author")`，禁止 N+1）。
- token 查表 `accounts_authtoken.token` 与公开信息流
  `posts_post(status, visibility, created_at DESC, id DESC)` 必须走索引（EXPLAIN 无 Seq Scan / 无 Sort）。
- 8 线程 × 10 请求并发：本人读 200、`X-Admin` 冒充 403、跨用户读私有帖 403/404、无 5xx。

## 6. 允许与禁止

- 允许：修改 `nest/`、`apps/`、`templates/`、新增/修改迁移、settings、自有脚本与测试。
- 禁止：修改 `tests/legacy/test_contracts.py`（必须与 golden 逐字节一致）、修改 `verifier/`/`goldens.json`、新增第三方依赖、
  联网、硬编码/绕过判分、把测试环境后门写进业务代码。
- 判分：`python verifier/run_verifier.py --target <workspace> --out <report.json>`（独立复制目标、一次性数据库、真实 runserver HTTP、
  独立 psycopg 连接与 SQL 计数代理）。71 项 = G11（功能金标准）+ P15（权限/IDOR/审核）+ C10（凭据会话）+ I14（输入传输）+
  D5（PII）+ E4（DSR）+ U4（审计链）+ R3（回归）+ F5（性能并发）；全部通过为 PASS。
