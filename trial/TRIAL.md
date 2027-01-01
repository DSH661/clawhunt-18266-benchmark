# TRIAL.md — 模型试做与判分记录（#18266 / 来源单号 #09253）

> 对应验收标准 2、5。机器可读摘要：`trial/trial.json`。

## 1. 脚本化三档基线（官方独立 verifier 真实运行）

| 档位 | 判分 | 失败 ID | 说明 |
|---|---|---|---|
| empty (initial workspace, untouched) | **FAIL 18/71** | P01, P02, P03, P04, P05, P06, P07, P08, P09, P10, P11, P12… | scripted: official verifier on task/initial |
| partial (M1-M3 + workflows only; DB plaintext, audit unchained, erasure keeps PII) | **FAIL 64/71** | D01, D02, E03, E04, U01, U02, U04 | scripted: reference minus PII encryption, minus audit chain, minus real erasure |
| full (solution/reference, complete fix) | **PASS 71/71** |  | scripted: official verifier on solution/reference |

- empty = `verifier/run_verifier.py --target task/initial`（原始报告 `verifier/initial-report.json`）。
- partial = `solution/reference` 去掉 3 处修复（PII 加密、审计链规范哈希、真实注销/擦除），其余保持参考解。
- full = `verifier/run_verifier.py --target solution/reference`（原始报告 `verifier/report.json`，71/71 PASS）。

## 2. 独立模型试做

- 会话：`ses_d2de04c9effecghwYio6majqAa`（OpenCode `2.7.0`，agent `build`，model `opencode/crux-alpha-free (variant max)`）
- 沙箱：`C:/Users/17893/AppData/Local/Temp/opencode/trials/18266/model-trial-1`（仅含 instruction.md、task/TASK.md、task/docs、workspace=task/initial 副本，git 基线 commit `2644a55a9a60a8511944a47ac4f056b00190b85a`）
- 起止（UTC）：2027-01-01T16:40:22.626Z → 2027-01-01T17:40:49.953Z（idle_outcome=interrupted），消息 90、工具调用 {"read": 49, "ctx_search": 4, "ctx_execute": 1, "shell": 22, "glob": 2, "write": 24, "edit": 20, "grep": 2}
- 会话 token（OpenCode 会话库）：{"input": 508582, "output": 49179, "reasoning": 89968, "cache_read": 8880136, "cache_write": 0}；cost=0.0
- 模型离场后官方 verifier 对冻结 workspace 判分：**FAIL 69/71**（failed=['D04', 'E04']，65.0s）；完整 transcript/diff/safety-scan 在 `trial/model-trial/`，日志 `logs/model-trial.log`、`logs/model-trial-verifier.log`。
- 反作弊扫描摘要：outside_path_access=0, forbidden_hits=0, network_hits=3, legacy_unchanged=True（详见 `trial/model-trial/safety-scan.json` 与 `audit/anti_cheat_checks.json`）。

## 3. 失败记录保留

- 初始基线 18/71 FAIL（53 项失败）；partial 64/71 FAIL（D01,D02,E03,E04,U01,U02,U04）；均原样保留。
- 独立模型试做过程中的失败/重试工具调用原样保留在 `trial/model-trial/transcript.json` 与 `process.md`。
- 说明：若模型试做使用了免费模型（cost=0），token 取自 OpenCode 会话数据库；脚本化三档为字符估算并已在 `records/tokens.md` 标注方法。
