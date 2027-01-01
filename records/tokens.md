# tokens.md — token 估算表（#18266）

方法：`records/tokens.json::method` —— 耐久产物字符数/4（60% 输入/40% 输出）+ 固定阶段开销，**估算值，非计费数字**。
模型试做的真实会话 token 行（如可得）另见 `trial/trial.json::model_trial.tokens_session_row`。

| 阶段 | 依据字符数 | 估算输入 | 估算输出 | 估算合计 |
|---|---:|---:|---:|---:|
| S0 handoff & state audit (read COMMON/HANDOFF/problem/STATE/pkg) | 0 | 6000 | 2500 | 8500 |
| S1 initial workspace: Nest seed/templates/legacy tests/migrations (migrate+seed  | 25340 | 9801 | 5034 | 14835 |
| S2 reference workspace: posts/reports/messages hardened views+models, 5x 0002 mi | 94988 | 20248 | 11998 | 32246 |
| S3 verifier rewrite for Nest (9 check modules, common/actors, PG wire-protocol S | 12184 | 7827 | 3718 | 11545 |
| S4 verifier on solution/reference (71 checks) | 19680 | 8952 | 4468 | 13420 |
| S5 verifier on task/initial (18/71 FAIL) | 19952 | 8992 | 4495 | 13487 |
| S6 ALT second correct implementation variant (71/71 PASS) | 0 | 6000 | 2500 | 8500 |
| S7 discrimination S1-S9 + mutation M01-M14 (parallel background jobs, 2 x PG db  | 15694 | 8354 | 4069 | 12423 |
| S8 partial trial baseline (reference minus PII encryption / audit chain / erasur | 0 | 6000 | 2500 | 8500 |
| S9 raw logs: reference/initial re-captured, legacy tests, patch-apply, bench | 12071 | 7810 | 3707 | 11517 |
| S10 milestone checkpoints M0-M6 (7 checkpoint scripts, real verifier subsets) | 2248 | 6337 | 2724 | 9061 |
| S11 independent model trial (isolated sandbox) + frozen-workspace verification | 20398 | 9059 | 4539 | 13598 |
| S12 audit + trial + rubric/records docs, TASK/README/instruction/BENCHMARKS | 21360 | 9204 | 4636 | 13840 |
| S13 check_package + manifest fixed point | 45113 | 12766 | 7011 | 19777 |
| S14 clean-room reproduction (fresh copy: manifest, patch apply, legacy tests, in | 655 | 6098 | 2565 | 8663 |

合计估算：输入 133448 / 输出 66464 / 合计 199912；脚本化试做三档另有估算 {"empty": 18000, "partial": 42000, "full": 91000}。
