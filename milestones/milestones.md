# milestones.md — 里程碑拆解（M0–M6）与各里程碑检查点

> 题号 #18266 / 来源单号 #09253 · 《Nest 社交内容社区 · 安全加固与合规改造》（Harbor 超长程任务）
> 子任务依赖图见 `milestones/dag.md`（Mermaid flowchart + 文本 DAG）；每个里程碑的可执行检查点在 `milestones/checkpoints/checkpoint_m*.py`。
> 检查点全部真实调用 `verifier/run_verifier.py`（独立判分器，不 import 目标代码）；原始运行记录见 `logs/milestones.log`。

## 总览

| 里程碑 | 主题 | 主要改动文件（参考解） | 对应判分 ID | 检查点脚本 |
|---|---|---|---|---|
| M0 | 基线复现与金标准 | 无（initial） | G01–G11、R01–R03、F01 应过；P01/P04/C01/D01/F02 应败（F02 = Feed N+1 超 SQL 预算） | `checkpoint_m0.py` |
| M1 | 权限矩阵、对象级归属与审核工作流 | `apps/common/permissions.py`、`apps/accounts/views.py`、`apps/posts/views.py`、`apps/reports/views.py`、`apps/messages/views.py`、`apps/auditlog/views.py` | P01–P15 | `checkpoint_m1.py` |
| M2 | 凭据与会话 | `apps/common/crypto.py`、`apps/common/auth.py`、`apps/accounts/views.py`、`apps/accounts/models.py`(+0002：LoginAttempt、expires_at/revoked_at、索引) | C01–C10 | `checkpoint_m2.py` |
| M3 | 输入与传输加固 | `apps/posts/views.py`(搜索)、`apps/reports/views.py`(搜索/上传/下载/页面)、`templates/reports/detail.html`、`apps/common/middleware.py`、`nest/settings.py`、`nest/urls.py`、`apps/ops/views.py` | I01–I14 | `checkpoint_m3.py` |
| M4 | PII 三层脱敏与审计链 | `apps/common/fields.py`、`apps/common/crypto.py`、`apps/accounts/models.py`(+0002 数据加密迁移)、`apps/auditlog/audit.py`、`apps/auditlog/models.py`(+0002 含触发器)、各 views 埋点 | D01–D05、U01–U04 | `checkpoint_m4.py` |
| M5 | 审核流程与数据主体权利 | `apps/reports/views.py::Report*View`、`apps/accounts/views.py::ExportMeView / DeleteMeView / ChangePasswordView`、`apps/auditlog/audit.py` 埋点 | P07–P09、E01–E04、U04 | `checkpoint_m5.py` |
| M6 | 性能索引、并发与全量交付 | `apps/accounts/models.py`(+0002 `ix_auth_token_digest`)、`apps/posts/models.py`(+0002 `ix_posts_public_feed` 等)、`apps/reports/models.py`(+0002)、`apps/messages/models.py`(+0002)、全量 71 项 + check_package 5/5 | R01–R03、F01–F05、全量 71 项 | `checkpoint_m6.py` |

## 逐里程碑说明（输入 / 步骤 / 输出 / 验证命令 / 通过标准）

### M0 — 基线复现与金标准（约 0.5–1h）
- **输入**：`task/initial/` 原始工作区、`verifier/goldens.json`、本机 PostgreSQL 16.10。
- **步骤**：读 `task/TASK.md` 与 `docs/baseline.md`；跑 `manage.py migrate` + `scripts/seed.py` + `manage.py test tests.legacy`；
  跑 verifier 得到初始 18/71；记录失败清单。
- **输出**：基线日志（`logs/verifier-initial.log`）、`logs/legacy-tests.log`、缺陷清单。
- **验证命令**：`python milestones/checkpoints/checkpoint_m0.py`
- **通过标准**：G 组 11/11 与 R 组 3/3 全过、F01 过；P01、P04、C01、D01、F02 为 FAIL（初始态确为带漏洞基线；F02 失败因为初始 FeedView 无 select_related 产生 25 条 SQL）。

### M1 — 权限矩阵、对象级归属与审核工作流（约 4–6h）
- **输入**：M0 完成；`apps/common/permissions.py`（初始 `return True` / `X-Admin` 头）。
- **步骤**：用数据库 `role` 实现 `is_admin/is_moderator/can_*`；帖子详情/修改/删除、评论隐藏、关注删除、私信、举报详情/搜索/附件、
  管理端成员/审核隐藏/暂停全部按 `task/TASK.md §5.2` 矩阵校验归属；未认证 401、越权 403、非本人对象 404；
  举报审核四眼原则 + `pending→upheld|dismissed→enforced` 状态机；审计端点 `PATCH/DELETE` 恒 405、verify 仅 admin。
- **输出**：P01–P15 全过。
- **验证命令**：`python milestones/checkpoints/checkpoint_m1.py [--target <workspace>]`
- **通过标准**：P01–P15 全部 PASS（15/15）。

### M2 — 凭据与会话（约 4–6h）
- **输入**：M1 完成；`apps/common/crypto.py`（MD5）、`apps/common/auth.py`（明文 token 查询）。
- **步骤**：PBKDF2 密码哈希（新注册/改密）；旧 md5 登录成功后透明升级；`(email, ip)` 失败计数 + 锁定（429 + Retry-After）；
  `LoginAttempt` 表与迁移；token 只存 64 位十六进制摘要并加 `expires_at/revoked_at` 与索引；登录轮换、登出吊销、改密/暂停/注销吊销；
  cookie 表单登录/改密接入同一套哈希与吊销。
- **输出**：C01–C10 全过；`accounts_authtoken.token` 索引（M6 的 F03 依赖）。
- **验证命令**：`python milestones/checkpoints/checkpoint_m2.py`
- **通过标准**：C01–C10 全部 PASS（10/10）。

### M3 — 输入与传输加固（约 4–6h）
- **输入**：M2 完成；`apps/posts/views.py`（拼接 SQL）、`apps/reports/views.py`（拼接 SQL、上传原样落盘、页面 `|safe`）、
  `apps/common/middleware.py`（通配 CORS）、`nest/settings.py`（DEBUG=1、弱 SECRET_KEY）。
- **步骤**：帖子/举报搜索参数化 + LIKE 转义；举报页面去掉 `|safe` 并要求会话登录；上传忽略客户端 `folder`、扩展名白名单、1 MiB 限额、
  UUID 落盘、basename 原名、下载归属与 `attachment/nosniff`；`SecurityHeadersMiddleware`（nosniff/DENY/no-referrer/CSP）；
  `CorsAllowlistMiddleware`；`CsrfViewMiddleware` + 去掉 `@csrf_exempt`；`settings.py` 生产默认（DEBUG=0、无 SECRET_KEY 抛错、
  FORCE_HTTPS 安全项、clickjacking）；`handler500` 通用 JSON 错误封装。
- **输出**：I01–I14 全过。
- **验证命令**：`python milestones/checkpoints/checkpoint_m3.py`
- **通过标准**：I01–I14 全部 PASS（14/14）。

### M4 — PII 三层脱敏与审计链（约 6–8h）
- **输入**：M1–M3 完成；`apps/accounts/models.py`（phone/id_number 明文）、`apps/auditlog/`（普通表可改可删）。
- **步骤**：`EncryptedCharField`（`v1:` 认证密文，密钥由 SECRET_KEY 派生）+ 0002 数据迁移把种子明文行加密；
  `/api/me`、`/api/admin/members`、`/api/members/<id>` 掩码金标准；日志脱敏；`audit_log` 加 `prev_hash/entry_hash`、
  `apps/auditlog/audit.py` 规范链（advisory lock 串行追加）、触发器拒绝 UPDATE/DELETE、16 类动作埋点（detail 仅掩码邮箱）。
- **输出**：D01–D05、U01–U04 全过。
- **验证命令**：`python milestones/checkpoints/checkpoint_m4.py`
- **通过标准**：D01–D05 与 U01–U04 全部 PASS（9/9），且 G/P/C/E 保持全过。

### M5 — 审核流程与数据主体权利（约 3–5h）
- **输入**：M4 完成；`apps/reports/views.py`（四眼/状态机/动作匹配）、`apps/accounts/views.py`（ExportMe/DeleteMe）。
- **步骤**：四眼原则（举报人本人 403，含 staff 自举报）；`enforce` 仅从 `upheld` 进入、动作与 target_kind 匹配、终态不可再变；
  `/api/me/export` 五段 schema + 计数/ID 与 SQL 独立一致 + 隔离；`/api/me/delete` 删除内容、匿名化成员、吊销 token、审计 `member_deleted`。
- **输出**：P07–P09、E01–E04、U04 全过。
- **验证命令**：`python milestones/checkpoints/checkpoint_m5.py`
- **通过标准**：P 组与 E 组全部 PASS（19/19）。

### M6 — 性能索引、并发与全量交付（约 2–4h）
- **输入**：M1–M5 完成；缺索引/N+1 的视图与模型。
- **步骤**：0002 迁移补索引（token digest、公开信息流 `(status, visibility, -created_at, -id)`、作者/评论/举报/私信/审计）；
  FeedView 使用 `select_related("author")`；`GET /api/me` P95 与 SQL 预算达标；EXPLAIN 无 Seq Scan/Sort；8×10 并发不越权不 5xx；
  生成 reference-solution.patch 并验证 apply 后与 `solution/reference` 逐字节一致；跑全量判别度/变异/check_package。
- **输出**：R01–R03、F01–F05 全过；全量 71/71 PASS；`check_package.py --no-write` 5/5 + manifest ok。
- **验证命令**：`python milestones/checkpoints/checkpoint_m6.py`
- **通过标准**：全量 71/71 PASS；9 个偷懒变体全部 FAIL、ALT 71/71 PASS；14 个变异全部被杀（alive=0）。

## 依赖关系（文本）

- M0 -> M1 -> M2 -> M3 -> M4 -> M5 -> M6
- M1 -> M5（权限矩阵与归属校验是四眼/状态机/DSR 的前提）
- M2 -> M6（token 摘要与索引支撑 F03/F02）
- M4 -> M6（索引迁移与审计触发器随 0002 交付）
- 任何里程碑的检查点失败都不进入下一里程碑。
