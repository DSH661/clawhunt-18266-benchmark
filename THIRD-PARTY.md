# THIRD-PARTY.md — 第三方组件清单（#18266 / #09253）

## 1. 随包分发（redistributed in this package）

**无。** 本包不包含任何第三方源码、素材、字体、图片、音频、视频或数据集。
`MANIFEST.sha256` 覆盖的每个文件均为原创（见 `SOURCES.md`）。

## 2. 不随包分发、由包管理器/环境安装的依赖

| 名称 | 版本 | 用途 | 许可证 | 安装方式 | 是否进 MANIFEST |
|---|---|---|---|---|---|
| Django | 5.2.20 | Web 框架（ORM、模板、CSRF、PBKDF2 密码哈希） | BSD-3-Clause | `pip install -r requirements.txt` | 否 |
| djangorestframework | 3.18.3 | JSON API 视图/认证/权限基类 | BSD-3-Clause | 同上 | 否 |
| psycopg | 3.3.11 | PostgreSQL 驱动（应用与 verifier 独立连接） | LGPL-3.0（附 BSD 风格例外条款） | 同上 | 否 |
| pytest | 9.2.0 | 开发者本地测试工具（verifier 不使用 pytest） | MIT | `pip install -r requirements-dev.txt` | 否 |
| PostgreSQL | 16.10 | 数据库服务（原生实例 127.0.0.1:54329） | PostgreSQL License | 本机预装/官方发行版 | 否 |

说明：
- `requirements.txt` 与 `requirements-dev.txt` 只固定版本号，包内不含 wheel、源码副本或站点包。
- `verifier/` 仅依赖 Python 3.12 标准库 + psycopg 3（与目标相同的驱动，但独立连接、独立代码）。
- `scripts/seed.py` / `verifier/*` 生成的全部数据、日志、截图均为本包原创运行输出。
- 被测应用零第三方运行时依赖（除 Django/DRF/psycopg）：模板与页面为纯手写 HTML/CSS，
  无前端框架、无图标库、无字体文件。
