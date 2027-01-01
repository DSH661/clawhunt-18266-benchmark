# #18266 — Nest 社交内容社区 · 安全加固与合规改造（Harbor 基准题包）

> 订单 #18266（客户代发）· 来源单号 #09253 · 业务域：社交内容 · 难度：专家 · 形态：Harbor Ultra-Long-Horizon 安全加固与合规改造。
> 本仓库是完整、可复现、可判分的题包：任务说明 + initial 工作区 + 参考解 + 独立判分器（71 项）+
> 判别度变体（S1–S9 + ALT）+ 变异测试（14）+ 里程碑/依赖图/检查点 + 时间戳/token 记录 + 模型试做 + 反作弊审计 + 来源授权。

## 一句话

在 Django 5.2 + DRF 3.18 + psycopg 3 + PostgreSQL 16 的合成社交内容社区 **Nest**（成员/帖子/评论/关注/信息流、
举报与审核、举报附件、私信、审计日志、管理接口）上，不破坏 22 条既有契约测试，完成 RBAC/IDOR、
凭据与会话、SQLi/XSS/上传/CSRF/CORS/安全头/500 封装、PII 三层脱敏、不可变哈希链审计、举报四眼+状态机、
数据主体导出/删除与索引/并发加固共 **71 项**安全合规要求。

## 核心实测数字（全部来自本机原生 PostgreSQL 16.10 + Python 3.12 真实运行）

| 指标 | 结果 |
|---|---|
| 独立 verifier：参考解 `solution/reference` | **71/71 PASS**（`verifier/report.json`、`logs/verifier-reference.log`） |
| 独立 verifier：空提交 `task/initial` | **18/71 FAIL**（`verifier/initial-report.json`、`logs/verifier-initial.log`） |
| 22 条 legacy 契约（冻结三处一致：initial / reference / verifier goldens） | **`Ran 22 tests ... OK`**（`logs/legacy-tests.log`） |
| 判别度：9 个偷懒变体 S1–S9 | 全部 **FAIL** 且命中 `must_fail`（`verifier/discrimination-report.json`） |
| 判别度：ALT 第二套正确实现 | **71/71 PASS**（`logs/discrimination.log` 输出 `overall_ok=True`） |
| 变异测试：14 个单缺陷变异 | **killed=14, alive=0**（`verifier/mutation-report.json`、`logs/mutation.log`） |
| 种子数据 | 20,000 会员 / 24,000 帖 / 48,000 评论 / 40,000 关注 / 6,000 举报 / 1,000 附件 / 30,000 私信 |
| 题包自检 `tools/check_package.py --no-write` | **5/5 parts present + manifest: ok**（`logs/check_package.log`、`package-report.json`） |

## 目录（Harbor 布局）

```
task.toml / instruction.md          Harbor 入口（task_id=18266、verifier_checks=71）
environment/                        Dockerfile + 环境说明（本机无 Docker，未执行，已如实注明）
task/TASK.md, task/docs/            唯一契约来源；baseline.md（种子/金标准/缺陷）；repro.md（复现命令）
task/initial/                       initial workspace（可运行、带真实缺陷的起点，22 条 legacy 测试通过）
solution/reference/                 参考解（加固后；22 条 legacy 测试通过）
solution/reference-solution.patch   对 task/initial 可 git apply，应用后与 solution/reference 逐字节一致
solution/DESIGN.md, BENCHMARKS.md   设计说明与实测基准
solution/solve.sh, tests/test.sh    Harbor 参考解/判分入口（bash -n 静态校验，本机未容器执行）
verifier/                           独立判分器（不 import 目标；一次性数据库 + 真实 runserver HTTP + SQL 计数代理）
  run_verifier.py, common.py, actors.py, checks_*.py（9 模块 71 项）
  goldens.json, goldens/legacy_test_contracts.py
  variants/（S1–S9 + ALT，各带 variant.json 与覆盖文件/替换）
  check_discrimination.py, discrimination-report.json, mutation-report.json, report.json, initial-report.json
milestones/                         M0–M6 拆解、dag.md（Mermaid + 文本）、checkpoints/checkpoint_m0..m6.py（真实调用 verifier）
records/                            timeline.json / timestamps.md / tokens.json / tokens.md / trajectory_template.json
trial/                              TRIAL.md + trial.json（empty/partial/full 三档 + 独立模型试做记录 trial/model-trial/）
audit/                              ANTI_CHEAT.md + anti_cheat_checks.json
tools/                              check_package.py（结构/内容/证据自检，5 部分）、make_manifest.py、mutate_tests.py
logs/                               全部原始输出（verifier-initial/reference、discrimination、mutation、clean-repro、milestones、trial 等）
LICENSE / SOURCES.md / THIRD-PARTY.md / UNIQUENESS.md / rubric.md / rubric.json / MANIFEST.sha256 / package-report.json
```

## 快速自检与复现

```bash
# 1) 题包结构 + 证据 + manifest（固定点）
python -X utf8 tools/check_package.py
python -X utf8 tools/make_manifest.py
python -X utf8 tools/check_package.py --no-write     # 期望：5/5 parts present + manifest: ok

# 2) 独立判分（需本机 PostgreSQL 16，默认 127.0.0.1:54329 trust，可用 NEST_PG_HOST/NEST_PG_PORT/NEST_PG_USER 覆盖）
python -X utf8 verifier/run_verifier.py --target solution/reference --out verifier/report.json   # 71/71 PASS
python -X utf8 verifier/run_verifier.py --target task/initial --out verifier/initial-report.json  # 18/71 FAIL
python -X utf8 verifier/check_discrimination.py       # 10 variants: 9 FAIL + ALT PASS
python -X utf8 tools/mutate_tests.py                  # 14 mutants: killed=14 alive=0

# 3) 里程碑检查点
for i in 0 1 2 3 4 5 6; do python -X utf8 milestones/checkpoints/checkpoint_m$i.py; done
```

详细的复现步骤见 `task/docs/repro.md`；完整可执行契约见 `task/TASK.md`；构建过程与真实时间/等待/token 记录见 `records/`。

## 许可证与来源

- `LICENSE`：MIT + 明确的中英文 AI 训练/评测/改写授权。
- `SOURCES.md` / `THIRD-PARTY.md` / `UNIQUENESS.md`：100% 原创合成数据（seed=20260101），无真实数据/PII/凭证，无随包分发的第三方代码。
- 验收对照见 `rubric.md` / `rubric.json`（6 条验收标准，100 分）。
