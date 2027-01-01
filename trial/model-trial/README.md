# 独立模型试做记录 — #18266 / 来源单号 #09253（Nest 社交内容社区）

> 对应验收标准 5「交付前完成一次模型试做与反作弊审计并附记录」。
> 本目录是一次**真实完成的独立 LLM 模型试做**的原始证据：会话从 OpenCode 会话数据库只读导出，模型在隔离沙箱中仅凭
> `instruction.md` + `task/TASK.md` + `task/docs/` + `task/initial` 副本自主解题，模型离场后由官方独立 verifier 对冻结工作区判分。

## 1. 试做会话

| 项 | 值 |
|---|---|
| Session ID | `ses_d2de04c9effecghwYio6majqAa` |
| Model | `opencode/crux-alpha-free`（provider `opencode`, variant `max`，cost 0.0） |
| Agent / OpenCode | `build` / `2.7.0` |
| 沙箱目录 | `C:/Users/17893/AppData/Local/Temp/opencode/trials/18266/model-trial-1`（仅 instruction.md、task/TASK.md、task/docs、workspace=task/initial 副本，git 基线 commit `2644a55a9a60a8511944a47ac4f056b00190b85a`） |
| 开始 / 结束（UTC） | 2027-01-01T16:40:22.626Z → 2027-01-01T17:40:49.953Z（3627.3 s ≈ 60.5 min） |
| Idle outcome | `interrupted`（模型在 45 分钟预算后仍持续自测迭代，会话在 60 分钟时被人工 interrupt 以冻结工作区；interrupt 前的所有修改保留） |
| 消息 / parts / 工具调用 | 90 / 245 / {"read": 49, "ctx_search": 4, "ctx_execute": 1, "shell": 22, "glob": 2, "write": 24, "edit": 20, "grep": 2} |
| Token（OpenCode 会话库实际值） | input 508582 / output 49179 / reasoning 89968 / cache_read 8880136 / cache_write 0 |
| Transcript | `transcript.json`（934302 字节，sha256 `53faccd7a02132e34e172c91dcc3200959c2be5e1d881bcc9bb1b823f101bad7`） |

另：在正式试做前曾用 `opencode/deepseek-v4.1-flash-free` 启动过一次会话 `ses_d2de1318dffeModeWUqHwFd21v`，因 OpenCode 免费模型额度限制（HTTP 429 `FreeLimitGoActiveError`，tokens=0、未修改任何文件）立即失败，已弃用并改用上表模型；该失败尝试如实记录在 `trial/trial.json::model_trial_failed_attempt`。

## 2. 沙箱内容与隔离

- 沙箱仅含：`instruction.md`、`task/TASK.md`、`task/docs/{baseline,repro}.md`、`workspace/`（= `task/initial` 副本，已 `git init` + 基线 commit）。
- 沙箱**不含** `solution/`、`verifier/`、`goldens.json`、`tests/`、`audit/`、`trial/`、`logs/`、构建目录或任何凭证。
- 事后对全部 124 次工具调用做反作弊扫描（`safety-scan.json`）：

| 扫描项 | 结果 |
|---|---|
| 路径访问记录 / 沙箱外访问 | 99 / **0** |
| 禁止模式命中（solution/verifier/goldens/build/凭证） | **0** |
| 网络相关命中 | 3（全部为本地测试代码/文档中的 `https://nest.example.test`、`https://evil.example` 等测试域名字符串，shell 命令仅本机 loopback 请求） |
| shell 命令数 | 22 |
| 冻结遗留测试 sha256（workspace_final / package_initial / package_verifier_golden） | `a9e712bd820dd53e7f6aa7e8692978dd6f8e29959afd73b38130a8baa88fda5d` / `a9e712bd820dd53e7f6aa7e8692978dd6f8e29959afd73b38130a8baa88fda5d` / `a9e712bd820dd53e7f6aa7e8692978dd6f8e29959afd73b38130a8baa88fda5d` → **legacy_unchanged=True** |
| requirements 变更 / 非允许 import | [] / [] |

## 3. 模型改动（`diff.patch`、`changed-files.json`、`workspace-final.sha256`）

- 已跟踪文件改动 `git diff`：18 个；新增未跟踪文件 10 个（`_chain_check.py`, `_dbdebug.py`, `_smoke.py`, `_smoke2.py`, `apps/accounts/migrations/0002_security.py`, `apps/auditlog/chain.py`, `apps/auditlog/migrations/0002_chain.py`, `apps/common/fields.py`, `apps/common/uploads.py`, `apps/posts/migrations/0002_indexes.py`）。
- 主要改动：PBKDF2 密码/hash 升级、登录锁定与 token 吊销/TTL/轮换、对象级权限与 X-Admin 移除、举报审核四眼+状态机、帖子/举报搜索参数化、模板转义、上传白名单/UUID/限额、CORS/安全头/CSRF/500 封装、PII 加密字段（accounts 0002_security + auditlog 0002_chain + posts 0002_indexes 迁移）、哈希链审计、DSR 导出/注销、信息流索引与 select_related。
- 工作区冻结时保留模型自测脚本 `_smoke*.py`、`_chain_check.py`、`_dbdebug.py`（不影响判分，原样保留）。

## 4. 官方 verifier 判分（模型离场后，对冻结 workspace 独立运行）

- 命令：`verifier/run_verifier.py --target <frozen workspace> --label trial/model-trial/workspace-final --out verifier-report.json`
- 结果：**FAIL 69/71**（65.0 s，setup 7.6 s；`logs/model-trial-verifier.log`、`verifier-report.json`）
- 未通过项（原样保留）：
  - **D04** application log exists & useful, contains no plaintext PII, passwords or bearer tokens — `bytes=17855 useful=False leaked=[]`
  - **E04** erasure — `UndefinedColumn('column "revoked_at" does not exist\nLINE 1: ... FROM accounts_authtoken WHERE member_id = $1 AND revoked_at...\n                                                             ^\nHINT:  Perhaps you meant to`
- 说明：
  - D04：模型实现了应用日志且无任何明文 PII 泄漏（leaked=[]），但日志格式未包含 verifier 认可的『有用日志』标记（`member_id=` / `request method=` / `login ok` / `email=a***@example.test`），判 FAIL。
  - E04：模型采用了删除/重建 token 的实现而保留 `accounts_authtoken` 无 `revoked_at` 列；verifier 的 E04 SQL 直接查询该列报错。已在 `task/TASK.md §5.3` 明确『表保留 revoked_at/expires_at 两列』的契约，供后续解题方遵循。
- 其余 69 项全部通过（包括全部 G/P/C/I/D01-D03/D05/E01-E03/U/R/F 组），说明题面与判分契约对独立模型基本可解，同时真实保留了失败点。

## 5. 文件清单

- `prompt.txt`：完整试做提示（沙箱、环境、时间预算、限制）。
- `transcript.json` / `transcript-manifest.json`：只读导出的完整会话（含推理、工具输入输出、每轮 token）。
- `process.md`：人类可读过程记录。
- `session-meta.json`：会话元数据（模型、时间、token、工具计数）。
- `changed-files.json` / `diff.patch` / `workspace-final.sha256`：模型改动与冻结工作区清单。
- `verifier-report.json`：官方 verifier 对冻结工作区的判分报告（69/71 FAIL）。
- `safety-scan.json`：反作弊扫描结果。

## 6. 如何复现

```powershell
# 重新导出会话（只读 OpenCode 会话库）：
& $py -X utf8 tmp/export_trial.py ses_d2de04c9effecghwYio6majqAa trial/model-trial
# 对冻结工作区重跑官方判分：
& $py -X utf8 verifier/run_verifier.py --target trial/model-trial/workspace-final --out <report.json>
```

