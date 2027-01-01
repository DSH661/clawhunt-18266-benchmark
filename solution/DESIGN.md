# DESIGN.md — Nest 参考解设计说明（#18266 / #09253）

> 参考解位于 `solution/reference/`，由 `solution/reference-solution.patch` 对 `task/initial/` 应用得到
> （`git -c core.autocrlf=false apply` 后与 `solution/reference/` 逐字节一致）。本文说明每个加固点落地的文件与设计取舍。

## 1. 总览

| 层 | 文件 | 关键改动 |
|---|---|---|
| 配置 | `nest/settings.py` | DEBUG 默认 0；无 `NEST_SECRET_KEY` 时 `ImproperlyConfigured`；ALLOWED_HOSTS 默认 `127.0.0.1,localhost,testserver`；`NEST_FORCE_HTTPS` 控制 SSL 重定向/安全 cookie/HSTS；nosniff/Referrer-Policy/X-Frame-Options；中间件链：Security→Session→Common→CORS 白名单→SecurityHeaders→CSRF→XFrame→RequestLog；`CONN_MAX_AGE=60` |
| 入口 | `nest/urls.py`、`apps/ops/views.py` | `handler500 = apps.ops.views.server_error` → `{"detail":"internal error"}`；`readyz` 出错不泄露细节 |
| 权限 | `apps/common/permissions.py` | `is_admin/is_moderator/is_safety` 只看数据库 `role`；`can_read_post/can_edit_post/can_read_report/can_decide_report/can_read_message` |
| 密码学 | `apps/common/crypto.py`、`apps/common/fields.py` | PBKDF2-SHA256（Django hasher）+ 旧 md5 兼容与透明升级；token `sha256` 摘要；PII `EncryptedCharField`：HMAC-SHA256 派生密钥 + HMAC-SHA256 计数器流 + HMAC 标签，`v1:` + urlsafe base64(nonce12+ct+tag16)；`mask_phone/mask_id_number/mask_email` |
| 会话 | `apps/common/auth.py`、`apps/accounts/models.py`、`apps/accounts/migrations/0002_*` | `AuthToken` 加 `expires_at/revoked_at` + 索引 `ix_auth_token_digest(token)`、`ix_auth_token_member`；`LoginAttempt`（唯一 `(email,ip)`）；查表按摘要 + 未吊销 + 未过期 + 成员 active |
| 账号 | `apps/accounts/views.py` | 注册密码强度；登录锁定（429+Retry-After）/审计/升级哈希/轮换 token；登出吊销；`/api/me` 掩码；`/api/members/<id>` 公开资料；admin 列表掩码；suspend 需 reason、禁停 admin/自己、吊销 token；导出 5 段 schema；注销删除内容+匿名化+吊销+审计；改密吊销其它 token；头像白名单/限额/UUID 落盘；cookie 登录/改密页（CSRF 中间件保护） |
| 帖子 | `apps/posts/models.py`(+`0002_*`)、`views.py` | 索引 `ix_posts_public_feed(status,visibility,-created_at,-id)`、`ix_posts_author_created`、`ix_comments_post_status`、`ix_follows_follower_created`；搜索参数化（LIKE 转义 + ESCAPE）；详情/评论按 `can_read_post`；改删仅作者；评论隐藏限评论作者/帖主/staff；admin 隐藏需 moderator+；取关仅 follower；Feed `select_related("author")` |
| 举报 | `apps/reports/models.py`(+`0002_*`)、`views.py` | 索引 `ix_reports_reporter_created`、`ix_reports_status_created`、`ix_attachment_report`；详情 reporter/staff；搜索 staff-only+参数化；附件上传仅 reporter、白名单 `.png/.jpg/.jpeg/.gif/.webp/.txt/.pdf`、1 MiB、UUID 落盘、忽略 `folder`；下载 reporter/staff + `attachment` + `nosniff`；uphold/dismiss 仅 staff 且非举报人（四眼）；enforce 仅从 upheld 且动作匹配；HTML 页要求会话、staff/reporter、自动转义 |
| 私信 | `apps/messages/models.py`(+`0002_*`)、`views.py` | 索引 `ix_dm_sender_created`、`ix_dm_recipient_read`；详情仅参与者（否则 404）；单查询 `Q(sender)|Q(recipient)` + select_related；已读仅收件人 |
| 审计 | `apps/auditlog/models.py`、`audit.py`、`views.py`、迁移 `0002_*` | `prev_hash/entry_hash` + `ix_audit_action_ts`；`append()`：事务 + `pg_advisory_xact_lock(7719201)` 串行 + 规范 payload sha256；`verify_chain()` 重算；`RunPython` 回填旧行；触发器 `trg_audit_log_immutable` 拒绝 UPDATE/DELETE；`PATCH/PUT/DELETE` 恒 405；`verify` 仅 admin |

## 2. 关键设计取舍

- **规范化优先于「藏起来」**：越权访问非本人对象统一 `404`（举报/私信/帖子），避免存在性泄露；权限不足（角色不够）返回 `403`。
- **审计链可独立重算**：链规则写进 `task/TASK.md §5.7`，验证器用独立实现（不复用参考解代码）逐行重算；`detail` 强制 JSON 紧凑序列化并只写掩码邮箱。
- **PII 加密只用标准库**：不引入第三方密码库；`EncryptedCharField` 通过 `get_prep_value/from_db_value` 让 ORM 层透明加解密，迁移 `0002` 用 `RunPython` 把旧明文行批量改写为 `v1:` 密文（全新库迁移时无行，为空操作）。
- **登录锁定粒度 `(email, ip)`**：`LoginAttempt` 唯一约束；锁定窗口内即使密码正确也 429（`Retry-After` 向上取整）；成功登录删除记录。
- **Token 轮换 + 吊销**：登录时在同一事务里吊销旧 token 并写入新 token（只存摘要）；登出/改密/暂停/删除均吊销。
- **上传落盘**：忽略一切客户端路径参数，统一 `MEDIA_ROOT/uploads/<uuid><ext>`；原文件名只做 `basename` 后存 `original_name`；大小超限时删除半成品文件并返回 413。
- **性能**：公开信息流索引顺序与查询 `ORDER BY created_at DESC, id DESC` 完全匹配（倒序索引扫描，无 Sort）；Feed 与评论列表用 `select_related` 消除 N+1；`AuthToken.token` 摘要唯一索引支撑每次请求的鉴权查询。
- **500 封装**：`handler500` 只对非 DRF 异常兜底；DRF 视图自身异常由 DRF 处理为 JSON；`DEBUG=0` 时 Django 不再输出 traceback 页面。

## 3. 未在本机执行的部分（如实披露）

- `Dockerfile`、`docker-compose.yml`、`Makefile`、`solve.sh`、`tests/test.sh` 仅静态检查（无 Docker/make/bash 工具链）；
- 全部判分/测试/基准均在 Windows 11 + 原生 PostgreSQL 16.10 + Python 3.12 venv 上真实执行。
