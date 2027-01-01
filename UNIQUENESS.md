# UNIQUENESS.md — 选题唯一性与差异化说明（#18266 / 来源单号 #09253）

## 1. 一句话选题

在 Django 5.2 + DRF 3.18 + psycopg 3 + PostgreSQL 16 的合成**社交内容社区 Nest** 上，
不破坏 22 条既有业务契约测试，完成 RBAC/对象级归属、凭据与会话、SQLi/XSS/上传/CSRF/CORS/安全头/错误封装、
PII 三层脱敏、不可变哈希链审计、举报审核四眼与状态机、数据主体导出/删除与索引性能共 71 项安全合规加固。

## 2. 与同批/历史题目的差异（不重复）

| 维度 | 本单 #18266（Nest · 社交内容） | 通用电商交易模板题 |
|---|---|---|
| 业务域 | 社交内容社区：帖子/评论/关注/信息流/举报审核/私信/已读回执 | 电商交易：地址/订单/优惠券/退款/客服工单 |
| 数据模型 | `posts_post`/`posts_comment`/`posts_follow`/`reports_report`/`reports_reportattachment`/`messages_directmessage` | 订单/优惠券/工单/退款等交易与客服表 |
| 权限难点 | 可见性（public/friends/private/draft）+ 举报四眼原则 + 审核状态机（pending→upheld/dismissed→enforced）+ 附件归属 | 订单归属、退款/审批流程 |
| 注入面 | 帖子搜索 + 举报搜索（双重参数化），举报 HTML 页存储型 XSS | 搜索/备注等注入面 |
| PII 面 | 成员手机号/证件号（加密封存 + 自视图掩码 + 公开资料零 PII + 管理员列表掩码 + 日志脱敏） | 手机号/证件号/银行卡/收货电话等 |
| DSR | 导出 5 段 schema（profile/content/posts/comments/generated_at）+ 注销删除内容与匿名化 | 导出订单/地址等数据 + 注销保留交易记录 |
| 性能 | token digest 索引、公开信息流 `(status,visibility,-created_at,-id)` 索引、Feed N+1 消除 | 会员/订单/工单类索引 |
| 判分器 | 全新重写 71 项 Nest 契约检查（ID 仍为 G/P/C/I/D/E/U/R/F 九组），内嵌 PG 线协议计数代理统计 SQL 预算 | 电商版检查集 |

- 代码、数据模型、种子（ID 布局 `user00001..19996`、staff `admin/moderator/safety/moderator2`）、
  金标准（公开帖 19754、帖 300、搜索 3294/50）与全部文档均为本单重新编写/实测，不是复制粘贴改名。
- 唯一共用的只是「Harbor 题包结构与验收口径」（task/solution/verifier/tools/logs 目录约定与 6 条验收标准）。

## 3. 素材与授权

- 全部源码与数据为本单原创合成（seed=20260101），无真实用户内容/个人信息/凭证；
- MIT License + 明确的中英文 AI 训练/评测/改写授权（见 `LICENSE`）；
- 第三方依赖仅声明版本、不随包分发（见 `THIRD-PARTY.md`）。

## 4. 可复现与可判定性

- 参考解 71/71 PASS，空提交（initial）18/71 FAIL，9 个偷懒变体全部 FAIL，ALT 第二实现 71/71 PASS，
  14 个单缺陷变异全部被杀；所有数字均来自本机原生 PostgreSQL 16.10 的真实运行（`logs/`、`verifier/*.json`）。
