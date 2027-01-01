# rubric.md — 验收 rubric（#18266 / 来源单号 #09253）

> 机器可读版：`rubric.json`（policy `nest-rubric-v1`）。判定规则：6 条来源验收标准逐条**是/否**，全部「是」= 通过。总分 **100** = 验收标准 6×12（72）+ 证据与工程质量 28。

## A. 六条验收标准（72 分）

| # | 验收标准（来源订单原文） | 判定 | 得分 | 交付什么 | 怎么验证 / 证据 |
|---|---|---|---:|---|---|
| AC1 | 一个 Harbor 任务环境「社交内容·安全加固与合规改造」：任务说明、环境、参考解、判分测试齐全，环境可稳定复现 | **是** | 12/12 | task.toml、instruction.md、environment/Dockerfile、task/TASK.md + docs、task/initial（Nest 工程 + 22 条遗留测试 + seed）、solution/reference + patch、verifier 71 项、tests/test.sh、solution/solve.sh | tools/check_package.py --no-write -> 5/5 parts present + manifest ok (254 files); logs/clean-repro.log 在全新临时拷贝复跑（manifest ok -> git apply -> migrate -> 22 条遗留测试 OK -> verifier initial 18/71 FAIL -> reference 71/71 PASS -> clean-repro: OK）；原生 PostgreSQL 16.10 实测，Docker/Harbor 未在本机执行已如实注明（task/docs/repro.md）。 |
| AC2 | 参考解通过判分，空提交不通过 | **是** | 12/12 | solution/reference/、verifier/report.json、verifier/initial-report.json | verifier/run_verifier.py --target solution/reference -> 71/71 PASS（64.2 s）；--target task/initial -> 18/71 PASS、53 FAIL（overall FAIL，38.2 s）；trial 三档 empty 18/71 FAIL / partial 64/71 FAIL（None）/ full 71/71 PASS；独立模型试做 FAIL 69/71 |
| AC3 | 测试经变异测试验证并附结果 | **是** | 12/12 | tools/mutate_tests.py、verifier/mutation-report.json、verifier/check_discrimination.py、verifier/discrimination-report.json、verifier/variants/（S1–S9 + ALT） | 14 个单缺陷变异体 M01–M14：killed=14, alive=0（1148.9 s，每个命中 expected_kill 并记录 failing_checks）；判别度 10 变体：S1–S9 全部 overall=FAIL 且 must_fail_missing=[]，ALT 第二套正确实现（手写 PBKDF2 / SHA-512 流加密 / 原生 SQL token 查表与审计链 / 表驱动权限）71/71 PASS，overall_ok=True（828.0 s）。 |
| AC4 | 附里程碑拆解、依赖图、各里程碑检查点 | **是** | 12/12 | milestones/milestones.md（M0–M6）、milestones/dag.md（Mermaid+文本 DAG）、checkpoint_m0..m6.py + _lib.py | 7 个检查点脚本均真实调用独立 verifier（--only 子集断言 + 必要前置组）：M0 基线 G/R/F01 过且 P01/P04/C01/D01/F02 败；M1 P01–P15（15/15）；M2 C01–C10（10/10）；M3 I01–I14（14/14）；M4 G/P/C/E/D/U 全过（D5+U4）；M5 P+E 全过；M6 全量 71/71；logs/milestones.log 含 7 个 `OK: all expected checks behaved as required`。 |
| AC5 | 交付前完成一次模型试做与反作弊审计并附记录（含时间戳/等待时长/token） | **是** | 12/12 | trial/TRIAL.md + trial.json + trial/model-trial/、audit/ANTI_CHEAT.md + anti_cheat_checks.json（20 项）、records/timeline.json + timestamps.md + tokens.json/md + trajectory_template.json | 脚本化三档基线（真实 verifier）：empty 18/71 FAIL、partial 64/71 FAIL（None）、full 71/71 PASS。独立模型试做（`trial/model-trial/`）：session `ses_d2de04c9effecghwYio6majqAa`，model `opencode/crux-alpha-free`（variant max），90 条消息、工具调用 {"read": 49, "ctx_search": 4, "ctx_execute": 1, "shell": 22, "glob": 2, "write": 24, "edit": 20, "grep": 2}，起止 2027-01-01T16:40:22.626Z → 2027-01-01T17:40:49.953Z，token 取自 OpenCode 会话库（input 508582 / output 49179 / reasoning 89968 / cache_read 8880136，cost 0.0）；模型离场后官方 verifier 对冻结 workspace 判分 **FAIL 69/71**（failed=['D04', 'E04']，65.0s）；反作弊扫描 outside_path_access=0、forbidden_hits=0、network_hits=3、legacy_unchanged=True。 反作弊审计 20 项全部 pass 带证据（判分器不 import 目标、临时副本+一次性库、随机账号、遗留测试三处同哈希、SQL 预算线协议计数、变体/ALT/变异覆盖）。records/timeline.json 记录 15 阶段真实时间戳/耗时/有意等待（verifier C05 3.6s + C06 2.6s）；tokens 为字符估算并标注方法。 |
| AC6 | 附来源与授权说明 | **是** | 12/12 | SOURCES.md、LICENSE（MIT+AI）、THIRD-PARTY.md、UNIQUENESS.md | SOURCES：全原创、seed=20260101 纯合成（20,000 会员 / 24,000 帖 / 48,000 评论 / 40,000 关注 / 6,000 举报 / 30,000 私信）、无真实数据/PII/凭证、MIT；LICENSE：MIT + 中英文 AI 训练/评测/改写授权；THIRD-PARTY：随包第三方无，仅列依赖许可；UNIQUENESS：与电商模板题在业务域/模型/难点/判分器上的差异；包内秘密扫描 0 命中。 |

## B. 证据与工程质量（28 分）

| # | 项目 | 分值 | 得分 | 证据 |
|---|---|---:|---:|---|
| Q1 | 判分器独立性：不 import 目标，仅 HTTP/独立 psycopg/子进程/内嵌线协议计数代理；每次判分一次性副本+一次性数据库 | 6 | 6 | verifier/common.py::TargetContext + PgCountingProxy、tools/check_package.py [4/5]、audit AC01/AC02 |
| Q2 | 71 项检查广度与零容差：G11/P15/C10/I14/D5/E4/U4/R3/F5；掩码金标准/计数精确/独立重算/EXPLAIN/并发 | 6 | 6 | verifier/checks_*.py、verifier/goldens.json、verifier/report.json |
| Q3 | 判别度与 ALT：9 个偷懒/不完整变体全部命中 must_fail；第二套结构不同的正确实现 71/71 通过 | 6 | 6 | verifier/discrimination-report.json、verifier/variants/ALT-raw-sql-alt-impl/ |
| Q4 | 证据留存：logs/ 全部原始输出、MANIFEST.sha256、package-report.json、check_package 固定点 | 5 | 5 | logs/、MANIFEST.sha256、package-report.json、logs/check_package.log |
| Q5 | 如实披露：无 Docker/make/Harbor 实测（脚本仅静态校验）；脚本化基线 token 为字符估算并说明方法；模型试做记录保留真实会话与失败 | 5 | 5 | task/docs/repro.md、records/tokens.md、trial/TRIAL.md、trial/model-trial/README.md |

**合计：72 + 28 = 100 / 100，判定：通过（pass）。**

## C. 复验命令（任何人可重跑）

```powershell
$py = "python"        # Python 3.12 + Django 5.2.20 / DRF 3.18.3 / psycopg 3.3.11
cd <package root>
& $py -X utf8 tools\check_package.py --no-write        # 5/5 parts present + manifest ok
& $py -X utf8 verifier\run_verifier.py --target solution\reference --no-out   # 71/71 PASS
& $py -X utf8 verifier\run_verifier.py --target task\initial --no-out         # 18/71 PASS, 53 failed -> FAIL
& $py -X utf8 milestones\checkpoints\checkpoint_m1.py   # 例：M1 子集 15/15
```
