# ANTI_CHEAT.md — 反作弊审计（#18266 / 来源单号 #09253）

> 对应验收标准 5。机器可读清单：`audit/anti_cheat_checks.json`（**20 项**，每项带证据）。
> 独立模型试做记录：`trial/model-trial/`（README、prompt、transcript、process.md、session-meta、diff、verifier-report、safety-scan），汇总 `trial/TRIAL.md`、`trial/trial.json`。

## 1. 威胁模型：解题方可能怎么作弊？

| # | 可能的作弊/取巧方式 | 本包防护 | 证据 |
|---|---|---|---|
| 1 | 读判分器金标准/变体，按固定输入硬编码返回 | 判分对运行期随机注册的账号（alice_<rand>/bob_<rand> 等）、随机 token、即时创建的帖子/评论/举报/私信断言；金标准只覆盖种子业务数据（初始/参考解都要过） | actors.py、checks_goldens.py、AC03/AC05 |
| 2 | 改测试/弱化遗留契约 | R01 先校验 tests/legacy/test_contracts.py 的 sha256 与金标准副本一致，再在临时副本运行 22 条测试；不一致直接 FAIL | checks_regression.py::R01、AC04 |
| 3 | 判分器 import 目标代码被 monkey-patch / 改判分结果 | verifier 从不 import 目标；目标只以子进程运行；每次判分复制目标到临时目录 + 新建一次性数据库，结束即删 | verifier/common.py、AC01/AC02 |
| 4 | 只在接口层做掩码、数据库仍明文；或只在数据库加密、接口仍返回明文 | D01/D02 用独立 psycopg 全表/全库文本列扫描；D03 对 /api/me、admin 会员列表、公开主页做精确掩码金标准；D04 扫描应用日志 | checks_pii.py、AC08(M10) |
| 5 | 审计日志只写普通行 / 触发器缺失 / 事后改行 | U02 用 TASK.md 公开规范独立重算每条 entry_hash 与 prev_hash；U03 直接 SQL UPDATE/DELETE 尝试篡改（必须被触发器拒绝）；U04 检查 16 个动作覆盖与 detail 不含明文 | checks_audit.py、AC08 |
| 6 | 举报审核只在文档里声明四眼原则与状态机 | P07/P08 用真实 HTTP 顺序调用（staff 自举报自批、pending 直接 enforce、重复 uphold/dismiss/enforce、普通成员审批、非法动作），并核对 DB 状态与 403/409/400 | checks_authz.py、AC08(M02/M12) |
| 7 | 为了通过安全检查牺牲功能/性能 | G 功能金标准 + R 回归 + F 性能/并发/EXPLAIN 必须同时通过；9 个偷懒变体与 14 个单缺陷变异证明不能靠削弱功能过关 | verifier/report.json、discrimination-report.json、mutation-report.json |
| 8 | 空提交/原样 initial 侥幸通过 | initial 原样只有 18/71；tests/test.sh 对 exit code 非 0 判失败 | verifier/initial-report.json、AC09 |
| 9 | 全盘抄参考解但结构不同被误杀 / 只改少量获得满分 | ALT（手写 PBKDF2、SHA-512 流加密 PII、原生 SQL token 查表与审计链、表驱动权限）71/71 PASS，说明判分只看契约行为 | discrimination-report.json（ALT）、AC07 |
| 10 | 包内泄漏真实凭证/个人信息 | 全部数据合成（seed 20260101）；秘密扫描 0 命中；生产 settings 缺 SECRET_KEY 拒绝启动 | check_package [5/5]、AC11 |
| 11 | 模型试做阶段偷看参考解/判分器/金标准、越出沙箱 | 沙箱仅含 instruction.md、task/TASK.md、task/docs、workspace=task/initial 副本；事后对全部工具调用扫描（outside_path_access=0、forbidden_hits=0） | trial/model-trial/safety-scan.json、AC15/AC16 |
| 12 | 模型试做阶段联网找答案、新增依赖、篡改冻结测试 | 轨迹无联网工具；network_hits=3 均为本机/示例域名字符串；non_allowed_imports=[]；legacy_unchanged=True | safety-scan.json、AC17 |
| 13 | 伪造试做记录、手改判分结果、只保留通过结果 | 原始记录从 OpenCode 会话库只读导出（session id/模型/时间戳/每轮 token/工具输入输出/推理）；模型 idle 后独立 verifier 对冻结副本判分；diff.patch 可复现改动；失败与重试原样保留 | transcript.json、session-meta.json、verifier-report.json、logs/model-trial*.log、AC18–AC20 |

## 2. 判分器独立性

- verifier/*.py 无 `apps.*` / `nest` 业务代码导入（静态扫描 forbidden imports=[]）；只通过子进程调用 `manage.py migrate / seed.py / runserver / test`。
- 独立 SQL 复核：D01/D02、E01/E04、R03、U02/U03、P07/P08 使用 verifier 自己的 psycopg 连接直接核对数据库，不经过目标 ORM。
- SQL 预算（F02）由内嵌线协议计数代理（`PgCountingProxy`，只统计客户端 `Query/Execute` 帧）按目标连接计数，不依赖共享日志。

## 3. 反作弊审计结论

- 20/20 项检查 `status=pass`，每项列出可复核证据文件。
- 模型试做真实独立完成于隔离沙箱（session `ses_d2de04c9effecghwYio6majqAa`，model `opencode/crux-alpha-free`），冻结 workspace 判分 FAIL 69/71。
