# SOURCES.md — 来源与授权说明（Nest 社交内容社区 · #18266 / 来源单号 #09253）

## 1. 原创声明

本包（任务说明、initial workspace、参考解、独立 verifier、判别度变体、ALT 第二套实现、
里程碑/依赖图/检查点、时间戳/token 记录、模型试做与反作弊审计材料、文档与工具）
为本次订单**完全原创**：源码、数据模型、接口契约、漏洞注入与修复方案、判分规则均由
作者从零编写，不复制任何开源项目代码，不属于「移除开源实现再补规格」的造题。
所有 Python/HTML/SQL/Markdown 文本均为原创；第三方依赖只通过 `requirements.txt` /
`requirements-dev.txt` 声明版本，不随包分发（见 `THIRD-PARTY.md`）。

- 业务域：社交内容社区（成员、帖子/评论/关注/信息流、举报与审核、举报附件、私信、审计日志、管理接口）。
- 技术栈：Django 5.2.20 + DRF 3.18.3 + psycopg 3.3.11 + PostgreSQL 16.10（本机原生实测）。
- 题目形态：Harbor 任务环境（task.toml / instruction.md / environment / solution / tests）
  + 完整 task/solution/verifier/tools/logs/milestones/records/trial/audit。

## 2. 数据来源：100% 合成、固定种子、可复现

- 生成器：`task/initial/scripts/seed.py`（参考解共用同一脚本），固定 `SEED = 20260101`。
- 规模：20,000 会员（4 个合成员工账号 + 19,996 个合成成员）、24,000 帖子、48,000 评论、
  40,000 关注、6,000 举报、1,000 举报附件元数据、30,000 私信、20,000 条旧 token 记录。
  基准时间 `2026-01-01T00:00:00Z` 起按确定性规则递增。
- 合成 PII 仅用于验证脱敏/加密/匿名化：手机号形如 `13800000001`/`13712345678`，
  证件号形如 `110101199000000101`，邮箱域名为 `@example.test`/`@deleted.invalid`，
  昵称如「用户00001」。**这些不是真实个人数据**，不对应任何真实自然人，不可用于反查。
- 不存在真实生产数据、真实用户内容、真实交易/财务数据、有效凭证、真实密钥、Cookie 或 token；
  即全包**无真实数据**、无 PII、无凭证。`NEST_SECRET_KEY` 等均为占位测试值；
  参考解在 `DEBUG=0` 时强制要求外部注入密钥。
- 固定种子校验：两次运行 `scripts/seed.py` 后行数、公开帖子数（19754）、帖子 300 金标准与
  `sum(posts.id≤24000)`（288,012,000）一致；`verifier/goldens.json` 即由该确定性种子推得。

## 3. 漏洞与修复的来源

- initial workspace 中故意保留的缺陷（IDOR/越权、X-Admin 头伪造、MD5 弱哈希、无限速、
  token 明文/不过期/不轮换、raw SQL 拼接、模板 `|safe` XSS、上传目录穿越/白名单缺失、
  CORS `*`/缺安全头/DEBUG 泄露、PII 明文入库与日志泄露、审计可改无链、无数据主体导出/删除、
  举报审核无四眼/状态机等）是真实社交/UGC 系统常见缺陷类别的**教学化合成复现**，不来自任何单一真实事故。
- 参考解（`solution/reference/`）的修复方案为本包原创实现；判分器独立实现同一套契约
  （不 import 目标代码，不共享业务工具函数）。

## 4. 授权与许可证

- 本包采用 **MIT License**，并在 `LICENSE` 中附**中英文 AI 训练/评测/改写授权声明**：
  明确允许将本包用于 AI 模型训练、微调、评测、基准测试、修改、改写、翻译、再分发与
  衍生作品创作（保留许可声明即可）。
- 需求方权利与合规要求：来源可追溯、授权覆盖 AI 模型训练与评测并允许改写加工、
  不含真实生产数据 / 有效凭证 / 个人隐私 / 无权对外交付的第三方内容 —— 均已满足。

## 5. 第三方依赖（不随包分发）

见 `THIRD-PARTY.md`：Django（BSD-3-Clause）、djangorestframework（BSD-3-Clause）、
psycopg（LGPL-3.0）、pytest（MIT）、PostgreSQL（PostgreSQL License）。
包内不包含任何第三方源码、素材、字体、图片或数据文件；`verifier/` 只使用 Python 标准库与 psycopg。

## 6. 环境与复现声明（如实披露）

- 造题机为 Windows 11 + 本机常驻 PostgreSQL 16.10（127.0.0.1:54329，trust，log_statement=all）
  + Python 3.12 虚拟环境；全部实测（migrate/seed/legacy tests/verifier/discrimination/mutation/
  clean-repro）均在**原生 PostgreSQL 16.10** 上真实执行，原始输出见 `logs/`。
- 造题机没有 Docker / make 工具链：`Dockerfile`、`docker-compose.yml`、`Makefile`、
  `solution/solve.sh`、`tests/test.sh` 仅做静态校验（`bash -n` / `py_compile` / 文本审查），
  **未在本机执行**；`task/docs/repro.md` 已如实注明。Harbor 运行器未在本机运行。
