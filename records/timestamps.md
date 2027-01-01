# timestamps.md — 真实时间戳与等待记录（#18266，UTC）

| 阶段 | 开始 (UTC) | 结束 (UTC) | 时长 (s) | 有意等待 (s) | 主要产物 |
|---|---|---|---:|---:|---|
| S0 handoff & state audit (read COMMON/HANDOFF/problem/STATE/pkg) | 2027-01-01T15:56:00Z | 2027-01-01T15:57:52Z | 112.3 | 0.0 | STATE.md |
| S1 initial workspace: Nest seed/templates/legacy tests/migrations (migrate+seed 5.3s+22 tests OK) | 2027-01-01T15:57:52Z | 2027-01-01T16:08:08Z | 616.3 | 0.0 | task/initial/scripts/seed.py, task/initial/tests/legacy/test_contracts.py, task/initial/templates/* |
| S2 reference workspace: posts/reports/messages hardened views+models, 5x 0002 migrations (PII encrypt, audit chain+trigger, indexes), 22 tests OK | 2027-01-01T16:08:08Z | 2027-01-01T17:01:33Z | 3204.5 | 0.0 | solution/reference/*, solution/reference-solution.patch |
| S3 verifier rewrite for Nest (9 check modules, common/actors, PG wire-protocol SQL counter, goldens, 10 variants, mutation tool) | 2027-01-01T17:01:33Z | 2027-01-01T17:45:36Z | 2643.6 | 0.0 | verifier/*.py, verifier/goldens.json, verifier/variants/* |
| S4 verifier on solution/reference (71 checks) | 2027-01-01T17:45:36Z | 2027-01-01T17:46:40Z | 64.2 | 6.2 | verifier/report.json |
| S5 verifier on task/initial (18/71 FAIL) | 2027-01-01T17:46:39Z | 2027-01-01T17:47:18Z | 38.2 | 6.2 | verifier/initial-report.json |
| S6 ALT second correct implementation variant (71/71 PASS) | 2027-01-01T17:47:21Z | 2027-01-01T17:47:21Z | 0.0 | 6.2 | tmp/disc_alt.json |
| S7 discrimination S1-S9 + mutation M01-M14 (parallel background jobs, 2 x PG db each time) | 2027-01-01T16:38:04Z | 2027-01-01T16:57:13Z | 1149.0 | 148.8 | verifier/discrimination-report.json, verifier/mutation-report.json, logs/discrimination.log |
| S8 partial trial baseline (reference minus PII encryption / audit chain / erasure) | 2027-01-01T16:40:34Z | 2027-01-01T16:42:11Z | 97.3 | 6.2 | tmp/partial-report.json |
| S9 raw logs: reference/initial re-captured, legacy tests, patch-apply, bench | 2027-01-01T16:57:13Z | 2027-01-01T17:47:19Z | 3005.9 | 6.2 | logs/verifier-reference.log, logs/verifier-initial.log, logs/legacy-tests.log |
| S10 milestone checkpoints M0-M6 (7 checkpoint scripts, real verifier subsets) | 2027-01-01T17:10:21Z | 2027-01-01T17:11:21Z | 60.0 | 43.4 | logs/milestones.log |
| S11 independent model trial (isolated sandbox) + frozen-workspace verification | 2027-01-01T17:11:21Z | 2027-01-01T17:42:18Z | 1857.2 | 0.0 | trial/model-trial/verifier-report.json, logs/model-trial-verifier.log |
| S12 audit + trial + rubric/records docs, TASK/README/instruction/BENCHMARKS | 2027-01-01T17:42:18Z | 2027-01-01T17:54:48Z | 750.4 | 0.0 | audit/anti_cheat_checks.json, trial/trial.json, rubric.json |
| S13 check_package + manifest fixed point | 2027-01-01T17:50:32Z | 2027-01-01T17:51:32Z | 60.0 | 0.0 | logs/check_package.log, package-report.json, MANIFEST.sha256 |
| S14 clean-room reproduction (fresh copy: manifest, patch apply, legacy tests, initial 18/71, reference 71/71) | 2027-01-01T17:50:19Z | 2027-01-01T17:51:19Z | 60.0 | 12.4 | logs/clean-repro.log |

- 合计：15 阶段，墙钟累计 13718.9 s，有意等待 235.6 s（verifier 内部 C05 锁定到期等待 3.6s + C06 token TTL 2.6s 每次完整判分；判别度/变异共 24 次运行）。
- 等待来源：`verifier/checks_session.py::C05`（sleep 3.6s）与 `C06`（sleep 2.6s，短 TTL runserver）。
- 并发：S7 阶段 discrimination 与 mutation 两个后台任务并行（各 1 个 verifier 进程）；其余阶段串行。
- 锁：本单所有重 PG 运行使用独立实例 `127.0.0.1:54330`（NEST_PG_PORT=54330），未持有共享 `build/pg.lock`（当时由其他订单 worker 占用）；临时数据库 `nestv_*` 每次判分后 DROP。
- 计时精度：阶段边界来自文件 mtime（1 秒精度）与 verifier 报告内的 elapsed_seconds。
