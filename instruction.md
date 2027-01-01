# Nest 社交内容社区 · 安全加固与合规改造（Harbor 指令）

你是一名安全工程师。工作区 `/workspace` 是 **Nest** —— 一个 Django 5.2 + DRF 3.18 + psycopg 3 + PostgreSQL 16
的合成社交内容社区（成员/帖子/评论/关注/信息流、举报与审核、举报附件、私信、审计日志、管理接口）。
它带着一批真实的生产安全缺陷上线：**22 条既有业务契约测试全部通过，但独立安全判分只有 18/71 通过。**

## 你要做的

在不破坏既有契约（`tests/legacy/test_contracts.py` 的 22 条测试必须保持逐字节不变并全部通过）的前提下，
完成 **安全加固与合规改造**，使独立判分器 `verifier/run_verifier.py` 的 **71 项检查全部通过**：

1. **权限**：RBAC（member / moderator / safety / admin）+ 对象级归属校验（帖子/评论/关注/举报/私信/附件拒绝 IDOR/越权；
   管理接口与审核动作只信数据库角色，绝不信 `X-Admin` 等请求头；举报审核四眼原则 + `pending→upheld|dismissed→enforced` 状态机）。
2. **凭据与会话**：PBKDF2 密码哈希、旧 MD5 登录后透明升级、登录失败 5 次锁定（429 + Retry-After）、
   Bearer token 只存 64 位十六进制摘要并带 TTL/吊销/登录轮换、登出吊销、改密接口（API 与 cookie 表单）吊销旧 token、CSRF 保护。
3. **输入与传输**：帖子/举报搜索参数化（SQL 注入）、举报 HTML 页转义（存储型 XSS）、附件上传目录/扩展名/大小/UUID 落盘/下载归属、
   安全响应头、CORS 白名单、通用 JSON 500 错误封装、生产默认配置（DEBUG 默认 0、无 SECRET_KEY 拒绝启动、`check --deploy` 0 告警）。
4. **PII 三层脱敏**：成员手机号/证件号在数据库加密存储（`v1:` 密文）、接口按精确掩码金标准输出（无明文）、日志中不得出现明文 PII/密码/token/完整邮箱。
5. **不可变审计链**：哈希链（规范见 `task/TASK.md §5.7`）+ PostgreSQL 触发器禁止 UPDATE/DELETE + 管理端 `/api/admin/audit/verify` 独立可重算。
6. **数据主体权利**：`/api/me/export` 导出 schema 零容差；`/api/me/delete` 匿名化注销并删除内容、吊销 token；
   举报/审核完整审计动作。
7. **性能容量**：`GET /api/me` P95 ≤ 400 ms、SQL 预算（me ≤5、feed ≤8 条语句）、token 查找与公开信息流走索引无 Seq Scan、8×10 并发不越权不 5xx。

**完整、可执行的契约（字段名、状态码、掩码格式、链规范、环境变量、金标准）见 `task/TASK.md`。先读它。**

## 约束

- 只改业务代码（`nest/`、`apps/`、`templates/`、迁移、设置、自有脚本）；**禁止**修改 `tests/legacy/test_contracts.py`、
  `verifier/`、`milestones/`、`records/`、`trial/`、`audit/`、`rubric.*`、`MANIFEST.sha256`。
- 不得引入新的第三方依赖（仅 Django/DRF/psycopg + Python 标准库）；不得联网；不得硬编码判分答案或绕过判分。
- 环境变量：`NEST_DB_*`、`NEST_SECRET_KEY`、`NEST_LOG_FILE`、`NEST_MEDIA_ROOT`、
  `NEST_TOKEN_TTL_SECONDS`、`NEST_MAX_LOGIN_FAILURES`、`NEST_LOCKOUT_SECONDS`、
  `NEST_MAX_UPLOAD_BYTES`、`NEST_ALLOWED_ORIGINS`、`NEST_FORCE_HTTPS`（详见 `task/TASK.md §3`）。

## 参考与判分

- 初始工程：`task/initial/`；参考解：`solution/reference/` + `solution/reference-solution.patch`。
- 复现与判分（原生 PostgreSQL 16.10）：`python verifier/run_verifier.py --target <你的工作区> --out <report.json>`；
  Harbor 入口：`tests/test.sh`。目标：`TOTAL 71/71 passed, 0 failed -> PASS`。
- 起始基线：`python verifier/run_verifier.py --target task/initial` → `18/71 passed, 53 failed -> FAIL`。
- 里程碑（M0–M6）、依赖图与逐里程碑检查点见 `milestones/`；先跑 `milestones/checkpoints/checkpoint_m0.py` 确认基线。
