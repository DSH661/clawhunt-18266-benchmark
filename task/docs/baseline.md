# baseline.md — 初始基线与种子金标准（Nest #18266）

## 1. 种子数据（`scripts/seed.py`，seed=20260101，100% 合成）

| 表 | 行数 | 说明 |
|---|---|---|
| `accounts_member` | 20,000 | 1–4 为 staff（admin / moderator / safety / moderator2），5–20000 为 `user00001..19996@example.test` |
| `accounts_authtoken` | 20,000 | 每人一条旧 token（64 hex 摘要形式） |
| `posts_post` | 24,000 | `status∈{published,draft,hidden}`，`visibility∈{public,friends,private}` |
| `posts_comment` | 48,000 | 约 1/23 为 `hidden` |
| `posts_follow` | 40,000 | 成员 5 关注成员 6..25（20 人） |
| `reports_report` | 6,000 | `pending/dismissed/upheld/enforced` 各约 1/4；原因 7 类循环 |
| `reports_reportattachment` | 1,000 | 仅元数据（无真实文件） |
| `messages_directmessage` | 30,000 | 约 1/3 已读 |

固定密码：staff `Staff#Passw0rd!2026`；成员 idx 1–20 `Passw0rd!`，其余 `Passw0rd!{idx}`；
全部为 `md5$<salt>$<md5(salt:password)>` 旧格式（加固后应在登录时透明升级）。

## 2. 金标准（`verifier/goldens.json`）

- `public_posts_count = 19754`；公开帖子列表按 `(-created_at, -id)` 排序，首页 id：
  `[24000, 23999, 23996, 23995, 23994, ...]`（draft/private/friends 被过滤）。
- 帖子 300：`社区公约讨论 #00300`，作者 `id=2105`（`用户02101`），`published/public`，
  `created_at=2026-01-02T15:11:40Z`，可见评论 2 条（总 2 条）。
- 帖子搜索 `q=社区公约讨论`：命中 3294 条。
- 举报搜索 `q=诱导站外交易`（仅 staff）：按 `(-created_at,-id)` 取前 50 条（`count=50`）。
- 种子不变量：20,000 会员 / 24,000 帖 / 48,000 评论 / 40,000 关注 / 6,000 举报 / 1,000 附件 / 30,000 私信；
  `sum(posts.id≤24000)=288012000`，`sum(comments.id≤48000)=1152024000`。

## 3. 初始工作区的已知缺陷（对应 verifier 失败组）

| 组 | 缺陷 | 初始表现 |
|---|---|---|
| P | `X-Admin` 头即可管理/审核；无对象级归属；举报无四眼/状态机 | P01–P14 FAIL（P15 匿名 401 已过） |
| C | MD5 密码、无锁定、token 明文/不过期/不吊销/不轮换 | C01–C04、C06–C10 FAIL |
| I | SQL 拼接、`\|safe` XSS、上传穿越/白名单/大小/UUID、CSRF exempt、通配 CORS、无安全头、DEBUG 堆栈 | I01–I14 FAIL |
| D | phone/id_number 明文入库与明文日志；接口返回明文 PII | D01–D05 FAIL |
| E | 导出仅 profile 片段；注销只置 inactive | E01–E04 FAIL |
| U | audit_log 普通表可改可删、无哈希链、verify 404 | U01–U04 FAIL |
| G/R | 业务功能与 22 条 legacy 契约 | 全部 PASS |
| F | 无索引/无 select_related、N+1、并发越权 | F02/F03/F04/F05 FAIL（F01 延迟本身达标） |

## 4. 22 条 legacy 契约（`tests/legacy/test_contracts.py`）

L01–L03 健康检查；L04–L09 注册/登录/鉴权/身份；L10–L15 帖子创建/列表/草稿详情/可见性/更新/删除；
L16–L17 评论创建/列表/作者隐藏；L18–L19 关注/取关/信息流；L20 私信收发与已读；L21 举报+附件上传下载；
L22 staff 举报搜索与登出。测试文件必须与 `verifier/goldens/legacy_test_contracts.py` 逐字节一致。
