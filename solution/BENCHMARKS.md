# BENCHMARKS.md — 实测基准（#18266，原生 PostgreSQL 16.10 + Python 3.12）

> 所有数字来自本机真实运行：`verifier/report.json`、`verifier/initial-report.json`、`logs/bench.log`。
> 造题机无 Docker/make；`Dockerfile`/`docker-compose.yml`/`Makefile`/`solve.sh`/`test.sh` 仅静态校验未执行。

## 1. 端到端判分（`verifier/run_verifier.py`，一次性副本 + 一次性库 + 真实 runserver）

| 目标 | 结果 | elapsed | setup（migrate+seed+ANALYZE+启动） | 报告 |
|---|---|---:|---:|---|
| `solution/reference` | **71/71 PASS** | 64.2 s | 7.8 s | `verifier/report.json`、`logs/verifier-reference.log` |
| `task/initial`（空提交基线） | **18/71 FAIL**（53 failed） | 38.3 s | 7.2 s | `verifier/initial-report.json`、`logs/verifier-initial.log` |
| ALT 第二套正确实现 | 71/71 PASS | 61.9 s（单跑） | — | `verifier/discrimination-report.json` |
| partial（去 PII 加密/审计链/真实注销） | 64/71 FAIL（D01,D02,E03,E04,U01,U02,U04） | 97.5 s | — | `trial/trial.json` |

初始态通过项固定为 18：G01–G11（功能金标准）、P15（匿名 401）、C02（升级后密码校验）、C05（锁定到期）、R01–R03（回归）、F01（延迟）。

## 2. 性能（reference，成员 5 `user00001@example.test`，seed=20260101）

`scripts/bench.py`（warm-up 5 次 + N 次采样，每次带 cache-buster；详见 `logs/bench.log`）：

| 接口 | 采样数 | P50 | P95 | Max | 状态码 |
|---|---:|---:|---:|---:|---|
| `GET /api/me` | 60 | 62.3 ms | **73.9 ms** | 76.1 ms | 200 |
| `GET /api/feed` | 40 | 76.9 ms | 81.5 ms | 84.6 ms | 200 |
| `GET /api/posts` | 40 | 77.1 ms | 84.7 ms | 117.4 ms | 200 |
| `GET /api/posts/search?q=test` | 30 | 76.2 ms | 81.7 ms | 92.4 ms | 200 |

verifier F 组（更严格/独立实现）：

| 检查 | reference | initial | 预算/期望 |
|---|---|---|---|
| F01 `/api/me` P95（25 次不同 URL） | **65.8 ms**（max 66.6） | 68.5 ms（max 70.5） | ≤ 400 ms |
| F02 SQL 预算（线协议计数代理按连接统计） | `/api/me` **2** 条、`/api/feed` **5** 条 | `/api/me` 2、`/api/feed` **25**（N+1） | me ≤ 5、feed ≤ 8 |
| F03 `EXPLAIN accounts_authtoken.token` | `Index Scan using ix_auth_token_digest` | `Seq Scan on accounts_authtoken` | 有索引、无 Seq Scan |
| F04 `EXPLAIN` 公开信息流首页 | `Index Only Scan using ix_posts_public_feed`（无 Sort） | `Limit → Sort → Seq Scan` | 有索引、无 Seq Scan / Sort |
| F05 并发 8 线程 × 10 请求（80 请求） | 本人读 200、X-Admin 冒充 403、跨用户读私有帖 404、0 个 5xx | 本人读 200、**冒充 200、跨用户 200** | 403 / 403-404 / 无 5xx |

## 3. 数据规模与耗时

| 项 | 数值 |
|---|---|
| 种子规模 | 20,000 会员 / 24,000 帖子 / 48,000 评论 / 40,000 关注 / 6,000 举报 / 1,000 附件元数据 / 30,000 私信 / 20,000 旧 token |
| `scripts/seed.py` 耗时 | initial 5.31 s；reference 5.98 s（20,000×2 个 PII 字段加密） |
| 22 条 legacy 契约（`manage.py test tests.legacy`） | initial 0.25 s；reference 10.44 s（PBKDF2 哈希） |
| `migrate --noinput`（全新库） | initial 8 个迁移；reference 13 个迁移（多 5 个 0002：PII 加密、审计链+触发器、posts/reports/messages 索引） |
| 金标准 | 公开帖 19754；帖子 300（作者 2105，可见评论 2）；搜索“社区公约讨论” 3294；举报搜索“诱导站外交易” 50（LIMIT） |
| `reference-solution.patch` | 95,050 字节，26 个文件 |

## 4. 判别度与变异

- `verifier/check_discrimination.py`：**10/10 变体符合预期**，`overall_ok=True`（828.0 s）。
  S1 23/71、S2 66/71、S3 63/71、S4 68/71、S5 69/71、S6 67/71、S7 69/71、S8 68/71、S9 68/71（全部 FAIL 且 `must_fail_missing=[]`）；
  ALT 71/71 PASS。
- `tools/mutate_tests.py`：**total=14, killed=14, alive=0**（1148.9 s），每个变异体命中 `expected_kill` 并记录 `failing_checks`
  （M01 P01/F05 85.4 s；M02 P04/P05/P10/P14/F05 87.5 s；M03 C01/C03/C10 58.1 s；M04 C04/U04 80.6 s；M05 C06 81.1 s；M06 C07 78.9 s；
  M07 I01/I02/I03 105.8 s；M08 I04 82.5 s；M09 I06 74.9 s；M10 P11/D03/D05/F05 92.1 s；M11 U03 76.9 s；M12 P08 87.2 s；M13 I10 82.8 s；M14 I09/I14 73.6 s）。
