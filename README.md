# YES 模型授权与分发平台

面向 Minecraft 1.20.1 Forge + YSM 生态的模型授权平台。目前实现的是**阶段一后端与 Web 后台**（含 Microsoft OAuth 2.0、存储安全迁移，以及本轮“阶段一增量”：公开市场、封面、版本、软删除 / 7 天缓冲、站内通知与管理员补充）。

没有创建 `client-mod`、`server-plugin`、`ysm-adapter`，没有编写 Forge 客户端、Spigot/Paper 插件、YSM 网络协议或任何同步指令。

![登录页（启用 Microsoft OAuth 时）](docs/screenshots/login.png)

## 1. 当前能力与验收结果

| 模块 | 状态 | 说明 |
| --- | --- | --- |
| Microsoft OAuth 登录 / 注册 | ✅ | `GET /api/auth/microsoft/login` → 微软授权页 → 固定回调 `/api/auth/microsoft/callback` → Microsoft token → Xbox Live → XSTS → Minecraft Services profile → 自动绑定正版 UUID 与玩家名并标记已验证 |
| 授权码 + PKCE | ✅ | 始终使用 `response_type=code`、`code_challenge_method=S256`、一次性 `state`；不依赖 Client Secret |
| 可选 Client Secret | ✅ | 仅机密 Web 应用需要时填写；Fernet 认证加密入库，界面掩码，API 永不回传明文 / 密文，日志不记录 |
| 后台 OAuth 配置 | ✅ | 仅管理员可读写；保存在数据库 `system_settings`，保存立即生效，无需重启；无任何代码 / `.env` 默认 Client ID / Tenant ID / Redirect URI |
| 未配置 / 关闭行为 | ✅ | 前台隐藏 Microsoft 登录 / 注册按钮并提示未启用；直接访问发起地址返回 503；后台显示未配置或不完整缺项 |
| 正版 UUID 验证 | ✅ | OAuth-only 账号 `minecraft_verified_at` 非空；历史手填 UUID 的账号保持未验证，不能作为玩家使用 `/models/mine` 或受控下载 |
| 密码登录 | ✅ | 保留给管理员、历史本地账号；CLI 创建的管理员继续用密码登录后台 |
| 模型 / 授权 / API Key / 下载 | ✅ | 阶段一能力保留：上传与外链自动哈希、UUID 授权、`/models/mine`、`/api/users/lookup`（X-API-Key）、受控下载、API Key 哈希存储 |
| 存储设置与安全迁移 | ✅ | 后台“系统设置 → 存储设置”共同管理 `storage_root`（默认 `./storage`）；固定 `models/`、`covers/`、`tmp/`；保存时规范化路径、自动创建、可写探测、拒绝穿越 / 系统关键目录 / 源码与 Web 静态目录；修改已有上传的根目录必须走复制 → SHA-256/大小校验 → 单事务更新相对 `local_path` 与配置；失败回滚保留旧配置与原文件；外链模型不迁移 |
| 上传限制 / 封面（增量） | ✅ | 模型仅 `.ysm` 并检查 YSGP v1/v2/v3 文件头防伪装，随机 ID 命名；默认最大 20MB（后台可配，超限 413）；封面单张 jpg/png/webp 文件头校验、默认最大 5MB（可配）、独立 `covers/` 接口、替换删旧、无图占位 SVG |
| 模型字段 / 更新 / 版本（增量） | ✅ | `description, version（缺省“未标注”）, is_public（必填）, cover_image_path, created_at, updated_at`；作者可更新元数据、更新外链、重新上传 `.ysm`；自动重算 sha256 / size / updated_at；版本记录永久保留，旧文件按“最近 3 个旧版本 / 最近 30 天”可配置策略清理 |
| 公开模型市场（增量） | ✅ | 匿名列表 / 详情 / 搜索 / 分页 / 排序；登录且 Minecraft UUID 已验证的用户可自助领取公开模型授权，无需作者审批，幂等；私有 / 下架模型 404 不泄露 |
| 取消公开 / 软删除 / 7 天缓冲（增量） | ✅ | 取消公开必须选保留或撤销已有授权；删除模型与撤销授权支持立即执行或 7 天缓冲（期间可取消）；状态标记、通知、定时清理（默认每 300 秒 + 管理员手动接口），版本记录永久保留 |
| 站内通知（增量） | ✅ | 授权 / 删除 / 缓冲开始、到期、取消 / 下架 / 转移等事件写入通知；用户列表、未读数、单条已读、全部已读；未关联账号 UUID 的通知在 OAuth 验证绑定后可见 |
| 管理员补充（增量） | ✅ | 用户管理（UUID 验证状态、已授权模型、取消授权、禁用、重置密码、修改、软删除）、作者管理（模型数、审批 / 禁用 / 修改 / 删除）、模型管理（版本 / 公开 / 状态 / 授权数 / 下架 / 恢复 / 转移作者 / 删除）、删除撤销队列、通知记录、不能删除最后一个管理员、删除作者前必须处理模型 |

**本次自动化结果（实际运行）**

- `pytest`：**94 passed**（在 83 项基础上新增 4 项删除确认后端测试 + 1 项统一确认前端契约测试：缺确认 / 取消不删除、确认后才执行、无权限 403、最后管理员 / 作者模型 409 保护、取消公开撤销授权与 multipart Form 确认）。包括完整微软认证链 Mock、PKCE/state/一次性兑换码、XSTS 错误码映射、角色审批、Secret 加密、旧 SQLite 表自动迁移、原有模型 / 授权 / 下载 / API Key 回归、存储设置 / 迁移 / 回滚 / 旧版兼容，以及市场、上传限制、封面、版本保留、软删除 / 7 天缓冲、通知、管理员操作、队列与旧库迁移用例。
- 本轮前端布局回归（headless Chrome + CDP，临时数据）：在 1440 / 1100 / 900 / 768 / 640 / 480 / 390 / 360 px 宽度检查模型卡片（`.card-actions` 计算样式 `flex-wrap: wrap`、gap / padding、按钮不重叠且都在卡片与视口内、480px 以下确认实际多行）、用户 / 作者表格操作列、市场详情、版本 / 更新弹窗、玩家我的授权卡片、通知页；**55/55 通过，零 JS 异常 / console.error / Log error**，无页面级横向溢出。
- 删除确认浏览器回归（headless Chrome + CDP，临时数据 + Network 请求统计）：弹窗显示对象 / 授权数量 / 影响范围；关闭弹窗不发 DELETE；7 天缓冲需名称输入、立即删除需勾选“我确认立即删除”；作者授权撤销、管理员软删除用户、物理清理均取消不发请求、确认后才带 confirmation 调用；**27/27 通过，零 JS 异常 / console.error / Log error**。
- 安全自查回归：`tests/test_security_audit.py` **6 项**覆盖公开 / 私有模型下载授权、市场脱敏与外链 URL 授权后才返回、上传本体非静态直链且随机命名、作者全部接口所有权 / 普通玩家 403、全部管理路由非管理员 403、lookup X-API-Key 及 API Key 不写日志 / 列表不回明文 / 禁用失效；全量 **94 passed**。
- 本轮无头 Chrome（137 + CDP，临时 SQLite / 临时 storage）：**25/25 通过，零 JS 异常 / console.error / Log error**。覆盖管理员登录、模型卡片新字段、编辑 / 版本 / 授权弹窗、公开市场列表与详情、用户 / 作者 / 队列 / 通知 / 设置 / API Key 页面，以及玩家登录、自助领取、我的授权下载按钮、消息通知页面。
- 真实 Uvicorn 进程 · OAuth（复制旧本地库到临时目录，端口 8012）：**20 项通过**。验证旧库自动迁移、管理员密码登录仍可用、默认关闭、保存配置立即生效、真实生成 PKCE 授权跳转、state Cookie、错误回调映射、密文落库等。
- 真实 Uvicorn 进程 · 存储（复制含旧上传的本地库到临时目录，端口 8013）：**34 项通过**。验证旧版裸文件名仍可下载、默认 `./storage` 与固定目录、409 迁移提示、2 个真实旧模型（共 2,501,187 字节）复制校验后切到相对 `models/...`、幂等重试、外链不迁移、迁移后新上传/删除、独立脚本对运行中服务即时切换。
- 无头 Chrome 实际点击：**OAuth 22 项 + 存储 17 项通过，零 JS 运行时错误**。OAuth 覆盖微软按钮显示/隐藏、点击进入发起地址、注册页无手填 UUID、回调错误提示、一次性兑换码登录、配置掩码、非法 Redirect URI 内联报错、开关即时生效；存储覆盖设置卡片/当前路径/空间、非法 `..` 内联报错、409 弹出迁移确认、取消保持旧配置、确认后复制校验切换、旧版上传警告与一键迁移。

> 说明：在无真实 Azure 应用凭据与 Minecraft API 审批的环境里，外部认证链（Microsoft / Xbox / XSTS / Minecraft）由 `httpx.MockTransport` 精确模拟并用真实 Uvicorn 验证前两段（配置与授权跳转）。真实上线仍需部署者按第 10 节注册自己的 Azure 应用并取得 Minecraft API 访问审批。

### 界面预览

| 登录（启用微软登录） | 注册（仅 Microsoft 账号） |
| --- | --- |
| ![登录](docs/screenshots/login.png) | ![注册](docs/screenshots/register.png) |
| **管理员后台：Microsoft OAuth 配置** | **模型管理** |
| ![OAuth 配置](docs/screenshots/oauth-settings.png) | ![模型管理](docs/screenshots/models-dashboard.png) |

截图中的 Client ID、Redirect URI、Secret 占位均为一次性演示库的合成测试值，不随代码提供。

## 2. 目录结构

```text
.
├── backend/
│   ├── app/
│   │   ├── main.py                     # FastAPI 工厂、生命周期、路由与静态后台
│   │   ├── config.py                   # 环境配置（不含任何 Microsoft OAuth 值）
│   │   ├── database.py                 # 引擎/会话 + init_database() 旧库就地迁移
│   │   ├── models.py                   # User / Model / Authorization / ModelVersion / Notification / 设置 / API Key / OAuth 临时表
│   │   ├── schemas.py                  # Pydantic 请求/响应模型
│   │   ├── security.py                 # bcrypt、JWT、API Key 哈希
│   │   ├── deps.py                     # DB、Bearer 当前用户、角色守卫、X-API-Key
│   │   ├── cli.py                      # init-db / create-admin / reset-password
│   │   ├── services/
│   │   │   ├── microsoft_auth.py       # PKCE、Microsoft token、Xbox Live、XSTS、Minecraft login/profile
│   │   │   ├── oauth_config.py         # 配置读取、GUID/租户/Redirect URI 校验
│   │   │   ├── secret_box.py           # Fernet 加密（密钥由 SECRET_KEY 派生）
│   │   │   ├── settings_service.py     # system_settings 读写与默认值
│   │   │   ├── storage_config.py       # storage_root 校验/规范化、固定子目录、空间统计
│   │   │   ├── storage_migration.py    # 复制→校验→单事务更新相对路径与配置；旧版 UPLOAD_DIR 收养
│   │   │   ├── storage.py              # 上传落盘、外链哈希、受控删除、旧 local_path 兼容解析
│   │   │   ├── lifecycle.py            # 软删除 / 7 天缓冲 / 到期清理 / 下架 / 通知生命周期
│   │   │   ├── model_versions.py       # 版本快照与旧版本文件保留策略清理
│   │   │   ├── notifications.py        # 站内通知写入 / 查询 / 已读
│   │   │   ├── platform_policy.py      # 上传上限与版本保留策略读取
│   │   │   └── test_accounts.py        # 本地/测试种子账号（固定密码，默认不启用）
│   │   ├── routers/
│   │   │   ├── auth.py                 # 管理员/历史账号密码登录、/me；旧 register 返回 410
│   │   │   ├── microsoft_oauth.py      # status / login / callback / exchange
│   │   │   ├── models.py               # 模型登记 / 更新 / 封面 / 版本 / 授权 / /mine / 受控下载
│   │   │   ├── market.py               # 公开市场列表 / 详情 / 自助领取
│   │   │   ├── notifications.py        # 用户站内通知
│   │   │   ├── users.py                # lookup（X-API-Key）
│   │   │   └── admin.py                # 设置、用户 / 作者 / 模型管理、队列、通知、API Key
│   │   └── static/                     # 原生 HTML/CSS/JS 后台
│   ├── scripts/migrate_storage.py      # 存储目录迁移脚本
│   ├── scripts/migrate_phase2.py       # 阶段一增量数据库迁移脚本（幂等）
│   ├── scripts/seed_test_accounts.py   # 本地/测试固定密码账号种子脚本（生产勿用）
│   ├── tests/                          # pytest（每个用例独立临时库与独立 storage）
│   ├── requirements.txt / requirements-dev.txt
│   └── .env.example                    # 只有占位与说明
├── docs/
│   ├── ACCEPTANCE.md                   # 手工验收走查（含 OAuth 说明）
│   └── screenshots/
├── start-backend.cmd                   # Windows 一键启动
└── README.md
```

## 3. 快速开始

环境：Python 3.11+（本项目在 Python 3.13.1 / Windows 验收）。工作区已有安装好依赖的 `backend/.venv`（含新增的 `cryptography`）。

```powershell
cd backend
# 干净机器才需要：
# python -m venv .venv
# .\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt

# 本地配置（本工作区已存在 backend/.env，含随机 SECRET_KEY）
Copy-Item .env.example .env   # 已有可跳过；不要覆盖你的真实密钥

# 创建管理员（若尚未创建）
.\.venv\Scripts\python.exe -m app.cli create-admin --username admin

# 启动
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

或直接运行项目根目录的 `start-backend.cmd`（双击即可）。Web 后台：<http://127.0.0.1:8000/admin/>，Swagger：<http://127.0.0.1:8000/docs>，健康检查：<http://127.0.0.1:8000/api/health>。

首次启动或升级后会执行 `init_database()`：创建新表，给旧 `users` 表补 `minecraft_name`、`minecraft_verified_at`、`deleted_at` 与部分唯一索引；给旧 `models` 补 `description / version / is_public / cover_image_path / updated_at / status / delete_after / deleted_at / purge_after / purged_at / deleted_by_id / delete_reason` 并回填安全默认（旧模型 `is_public=false`、`version="未标注"`、`status=active`）；给旧 `authorizations` 补 `status / revoke_after / revoked_at / purge_after / purged_at / revoked_by_id`；创建 `model_versions`、`notifications` 并给已有模型补当前版本快照。**不会删除既有账号、模型、授权、版本记录或 OAuth / 存储配置。** 也可先手动执行 `python scripts/migrate_phase2.py`（可重复）。

**系统默认不预置任何管理员或 Microsoft OAuth 值。** 默认 `microsoft_oauth_enabled=false`，所有 OAuth 字段为空，因此未配置时前台不显示 Microsoft 按钮。本地 / 测试环境可显式创建固定密码的测试种子账号（见下一节）；生产部署必须保持 `SEED_TEST_ACCOUNTS=false`（默认）并修改 / 删除这些测试账号。

### 本地 / 测试种子账号（仅本地 / 测试环境使用）

`backend/data/yes.db` 已创建以下三个测试账号；也可运行种子脚本创建 / 修复。它们可以直接用用户名密码登录，用于在 Minecraft API 审批完成前测试作者、玩家与管理员完整流程：

| 用户名 | 密码 | 角色 | 测试 Minecraft UUID | 状态 / 说明 |
| --- | --- | --- | --- | --- |
| `admin` | `YesAdmin#2026` | `admin` | 无 | 保留现有默认测试管理员账号；种子脚本不会覆盖已存在的 `admin` 密码 |
| `test_author` | `YesAuthor#2026` | `author` | `22222222-2222-4222-8222-222222222222` | `active`（正常 / 已通过），`minecraft_verified=true`，测试玩家名 `TestAuthor` |
| `test_player` | `YesPlayer#2026` | `player` | `11111111-1111-4111-8111-111111111111` | `active`（正常），`minecraft_verified=true`，测试玩家名 `TestPlayer` |

创建 / 查看（在 `backend` 目录）：

```powershell
.\.venv\Scripts\python.exe scripts\seed_test_accounts.py
# 或
.\.venv\Scripts\python.exe -m app.cli seed-test-accounts
# 需要把已存在的 test_author / test_player 恢复为文档测试密码与测试 UUID 时（不会改动已有 admin）
.\.venv\Scripts\python.exe scripts\seed_test_accounts.py --reset-passwords
```

- 种子脚本幂等：已存在的账号默认跳过，**保留现有 `admin` 账号与密码**；`test_author` / `test_player` 只有在缺失时创建，`--reset-passwords` 才恢复它们的测试密码 / 角色 / 已验证测试 UUID。
- 也可设置环境变量 `SEED_TEST_ACCOUNTS=true` 让应用启动时自动执行同一幂等种子（默认 `false`）。关闭方式：保持 / 设置 `SEED_TEST_ACCOUNTS=false`，或不要运行种子脚本。
- **⚠️ 这些账号使用公开固定密码，仅限本地 / 测试环境。生产部署必须修改密码或删除这些测试账号，并保持 `SEED_TEST_ACCOUNTS=false`；不要在生产启用启动种子。** OAuth 未审批时真实微软登录仍会在 Minecraft 步骤 403，但上述测试账号可用本地密码 + 已验证测试 UUID 走完作者上传 / 更新 / 授权、玩家市场领取 / 下载 / 通知与管理员查看流程。

## 4. 环境配置（不含 OAuth 与 storage_root 配置）

优先级：环境变量 > `backend/.env` > 代码默认值。

| 变量 | 默认 | 说明 |
| --- | --- | --- |
| `APP_NAME` | YES 模型授权与分发平台 | 应用名 |
| `DATABASE_URL` | SQLite `backend/data/yes.db` | 生产可切 `postgresql+psycopg://...`（PG 未实机集成测试） |
| `SECRET_KEY` | 未配置时为当前进程随机生成（启动告警，重启后旧令牌失效） | JWT 签名密钥；**也用于派生 OAuth Client Secret 加密密钥**。代码不含硬编码默认密钥；部署必须在 `.env` / 环境变量固定随机长密钥。更换后旧密文无法解密，需后台重新填写 Secret |
| `ACCESS_TOKEN_EXPIRE_DAYS` | 7 | 应用自身 JWT 有效期 |
| `BCRYPT_ROUNDS` | 12 | 本地密码账号 bcrypt cost |
| `UPLOAD_DIR` | `backend/data/uploads` | **旧版阶段一上传目录，仅用于兼容读取 / 迁移历史裸文件名记录**；新上传不再写入这里，而是写入数据库配置的 `storage_root/models/` |
| `MAX_UPLOAD_BYTES` | 20971520（20 MiB） | 模型上传与外链自动哈希默认上限；管理员保存 `max_model_upload_bytes` 后以后台值为准 |
| `MAX_COVER_UPLOAD_BYTES` | 5242880（5 MiB） | 封面默认上限；管理员保存 `max_cover_upload_bytes` 后以后台值为准 |
| `CLEANUP_INTERVAL_SECONDS` / `CLEANUP_BACKGROUND_ENABLED` | 300 / true | 后台定时清理（到期缓冲、文件、旧版本）的间隔 / 是否启动任务 |
| `SEED_TEST_ACCOUNTS` | false | **仅本地 / 测试**：true 时启动自动创建 `admin / test_author / test_player` 固定测试账号；生产必须保持 false |
| `REMOTE_HASH_ENABLED` / `REMOTE_HASH_TIMEOUT_SECONDS` | true / 30 | 外链自动计算哈希 |
| `LOG_LEVEL` | INFO | 日志级别 |

**`.env` 里故意没有 `MICROSOFT_CLIENT_ID`、`MICROSOFT_TENANT_ID`、`MICROSOFT_REDIRECT_URI`、`MICROSOFT_CLIENT_SECRET`。** 这些配置只从数据库 `system_settings` 读取，由管理员在后台填写；代码、样例、环境默认值均不包含任何部署者的真实值。

**`storage_root` 同样不在 `.env` 中配置**，由管理员在后台“系统设置 → 存储设置”保存到数据库；默认 `./storage`。数据库文件本身的路径只由 `DATABASE_URL` 决定，后台没有修改数据库路径的入口。

## 5. Microsoft OAuth 配置（仅管理员，后台“系统设置”）

字段与存储键：

| 字段 | `system_settings` 键 | 规则 |
| --- | --- | --- |
| `microsoft_oauth_enabled` | 同名 | 布尔，默认 `false`；只有前三项配置齐全时才允许开启 |
| `microsoft_client_id` | 同名 | Azure 应用注册的 Application (client) ID，GUID；保存时校验并规范为小写带连字符 |
| `microsoft_tenant_id` | 同名 | `consumers`、`organizations`、`common` 或租户 GUID。**Minecraft Java 实际使用个人微软账号，推荐 `consumers`**；工作/学校租户账号能否完成 Xbox / Minecraft 登录由微软决定 |
| `microsoft_redirect_uri` | 同名 | 完整绝对地址，路径必须严格等于 `/api/auth/microsoft/callback`；必须与 Azure 重定向 URI 逐字符一致。允许 `http://localhost`、`http://127.0.0.1`（本机测试）及 `https://` 正式地址；不允许 `http` 非本机、查询参数、`#`、用户名密码；≤256 字符 |
| `microsoft_client_secret` | — | 可选、只写；界面输入框（password）永不回填；为空且未勾选清除时保持原值 |
| `microsoft_clear_client_secret` | — | 提交 `true` 清除已保存 Secret |
| 只读 `microsoft_has_client_secret` | `microsoft_client_secret_encrypted`（密文） | 表示是否已配置 Secret，不返回明文或密文 |
| 只读 `microsoft_oauth_ready` | — | `enabled` 且三项齐全 |

- 接口：`GET /api/admin/settings` 管理员 JWT；`PUT`/`PATCH /api/admin/settings` 支持部分更新（未提交字段保持不变），仅 `role=admin`。
- 配置在**每次请求**时从数据库读取，保存后立即生效，无需重启，也没有内存缓存需要清理。
- 公开接口 `GET /api/auth/microsoft/status` 只返回 `{"enabled": true|false}`，不泄露任何配置值。
- 未启用或不完整时：登录页 / 注册页隐藏 Microsoft 按钮并展示未配置提示；直接访问 `GET /api/auth/microsoft/login` 返回 503；后台黄色状态条列出缺失字段。

### 可选 Client Secret 的加密

- **公开客户端（纯 PKCE）**：Secret 留空，授权请求与令牌交换请求都不带 `client_secret`。
- **机密 Web 客户端**：管理员可填写 Azure 签发的客户端密码；流程仍始终带 PKCE 的 `code_verifier`，同时附带 `client_secret`。
- 加密：`Fernet(HKDF-like SHA-256 derivation from SECRET_KEY)`，数据库只保存以 `gAAAA` 开头的 Fernet 密文；同一明文每次加密结果不同。
- 管理 API 响应只含 `microsoft_has_client_secret` 布尔值；错误响应、日志只记键名或稳定错误码，不记录 Secret。若更换 `SECRET_KEY` 后密文无法解密，回调返回 `oauth_config_error`，管理员重新填写即可。

### 存储设置（与 Microsoft OAuth 同属管理员“系统设置”）

只有 `role=admin` 可查看 / 修改。配置保存在 `system_settings.storage_root`，未配置或为空时使用默认 `./storage`，相对路径锚定 `backend/` 目录解析为规范化绝对路径。**数据库文件位置不在此修改**，继续由 `DATABASE_URL` 部署配置控制。

固定目录结构（保存或启动时自动创建）：

```text
<storage_root>/
├── models/    # .ysm 模型本体；新上传 local_path 形如 models/<32位uuid>.<扩展名>
├── covers/    # 封面图片（预留；当前阶段一未实现封面上传业务）
└── tmp/       # 临时下载 / 临时迁移文件；迁移结束自动清理子目录
```

`GET /api/admin/settings` 新增只读字段：

| 字段 | 说明 |
| --- | --- |
| `storage_root` | 当前保存值；未配置时 `"./storage"`，保存后为规范化绝对路径 |
| `storage_root_effective` | 当前实际生效的规范化绝对路径 |
| `storage_available_bytes` | 当前根目录所在磁盘可用字节数（读取失败为 `null`） |
| `storage_used_bytes` | 当前根目录 `models/` + `covers/` 下文件总大小 |
| `storage_legacy_file_count` | 数据库中仍为旧版裸文件名 `local_path` 的上传模型数量 |

`PUT` / `PATCH /api/admin/settings` 新增可写字段 `storage_root`（字符串；空表示默认 `./storage`）。保存时校验：

1. 去首尾空白；拒绝控制字符 / NUL、`~` 简写、任何 `..` 路径穿越片段；相对路径相对 `backend/` 解析，`Path.resolve()` 规范化并解析符号链接。
2. 禁止文件系统 / 磁盘根目录；禁止 Windows 的 `Windows`、`Program Files`、`Program Files (x86)`、`ProgramData`、`Boot`、`Recovery`、`System Volume Information`、`$Recycle.Bin` 及其子目录；POSIX 的 `/etc /bin /sbin /usr /boot /dev /proc /sys /lib /lib64 /run /root` 等；禁止用户主目录本身、`.ssh`、`.gnupg`；禁止 `backend/` 本身、`backend/app`（应用源码，含 Web 静态目录 `backend/app/static`）、`backend/.venv`。
3. 自动 `mkdir -p` 创建根目录；若已存在但不是目录、父路径是文件、无法创建或无权限，返回 422 并说明原因。
4. 创建后重新 `resolve` 再检查受保护目录，防止路径上的链接指向受保护位置。
5. 固定子目录 `models/`、`covers/`、`tmp/` 必须是真实目录；若被同名文件占用、符号链接重定向到别处或无法创建，返回 422。
6. 对根目录与每个固定子目录实际创建 / 写入 / fsync / 删除探测文件，任何一步失败即视为不可写（422），探测文件会清理。
7. 只有全部校验通过才写入数据库并返回 200；非法保存不会改变当前配置。

`local_path` 语义：上传模型统一为**相对 `storage_root` 的 POSIX 风格路径**（如 `models/<文件名>`），不保存绝对路径；外链模型 `local_path=NULL`。下载 / 删除只接受根目录内的相对路径并做 `resolve` 边界检查。旧版裸文件名（阶段一存于 `UPLOAD_DIR`）在迁移前仍可从历史目录兼容读取，不计入新根目录用量，并在后台显示“发现 N 个旧版上传文件”提示及迁移按钮。

### 修改 `storage_root` 时的安全迁移

直接 `PUT storage_root` 到不同路径时：

- 若数据库没有 `source_type=upload` 的模型：校验通过后直接保存切换。
- 若已有上传模型：返回 **409**，`detail.code="storage_migration_required"`，附带 `current_root`、`target_root`、`file_count`、`total_bytes`，**此时不修改配置、不移动文件**。后台会弹出确认框显示旧 / 新路径、文件数量与流程；取消则旧配置不变。

确认后调用 `POST /api/admin/storage/migrate`（管理员 JWT），请求 `{"storage_root": "<目标>"}`；`storage_root` 省略 / 为空表示迁移到当前生效根目录（用于收养旧版 `UPLOAD_DIR` 文件）。独立脚本 `backend/scripts/migrate_storage.py` 调用同一服务。流程：

1. 重新执行目标路径全部校验；扫描所有 `source_type=upload` 的模型，**外链模型不迁移**。
2. 预检：每个源文件必须存在；目标已有同名文件必须 SHA-256 与字节数同数据库一致，否则拒绝覆盖；检查目标磁盘可用空间 ≥ 需要复制的总字节数。
3. 流式复制到 `<target>/tmp/migrate-<随机>/`，同时计算 SHA-256 / 大小；校验源内容与数据库记录一致；再重新读取写入后的临时文件校验落盘内容；通过后才原子移动到 `<target>/models/...`（或对应的 `covers/...` 相对路径）。失败时清理临时目录。
4. 单事务更新所有上传模型的 `local_path`（仍为相对路径，例如旧 `abc.ysm` → `models/abc.ysm`）并写入新的 `storage_root`，一次 `commit` 才切换生效。
5. **任何预检 / 复制 / 校验 / 数据库提交失败**：回滚数据库，旧 `storage_root` 与旧 `local_path` 保持不变，旧文件从不删除；已经复制到目标且校验通过的完整文件可能保留，重试会识别并复用（幂等）。
6. 成功后**旧目录文件只复制不删除**，保留作为备份；确认新目录可用后可自行清理旧副本。后续删除模型只删当前生效根目录中的文件。

返回 `StorageMigrationOut`：`previous_root,new_root,files_total,files_copied,files_reused,legacy_migrated,bytes_copied,old_files_retained,message`。

## 6. Microsoft OAuth 登录 / 注册流程

```text
浏览器点击“使用 Microsoft 账号登录/注册”
  → GET /api/auth/microsoft/login?role=player|author
      生成 state（仅存 SHA-256）与 PKCE code_verifier，S256 challenge；
      设置 HttpOnly SameSite=Lax 的 state Cookie；302 到
      https://login.microsoftonline.com/{tenant}/oauth2/v2.0/authorize
      scope=XboxLive.signin，不请求 offline_access，不需要 refresh token
  → 用户在微软官方页面完成登录与同意
  → GET /api/auth/microsoft/callback?code=...&state=...
      校验 Cookie state 常量时间相等、state 记录存在未过期（10 分钟），先删除记录保证一次性
      POST /oauth2/v2.0/token：client_id + code + redirect_uri + code_verifier (+ 可选 client_secret)
      Microsoft access token（内存）
        → POST https://user.auth.xboxlive.com/user/authenticate
             RpsTicket = "d=<Microsoft access token>"，取得 Xbox Live Token 与 uhs
        → POST https://xsts.auth.xboxlive.com/xsts/authorize
             RelyingParty = "rp://api.minecraftservices.com/"，SandboxId = RETAIL
        → POST https://api.minecraftservices.com/authentication/login_with_xbox
             identityToken = "XBL3.0 x=<uhs>;<XSTS token>"
        → GET https://api.minecraftservices.com/minecraft/profile
             取得正版 id（32 hex）与 name（玩家名）
      按已验证 UUID 查找或创建账号
      生成一次性短期登录兑换码（只存 SHA-256，120 秒），写入 HttpOnly Cookie
      302 → /admin/?oauth=success
  → 前端 POST /api/auth/microsoft/exchange（携带 HttpOnly Cookie）
      消费一次性兑换码 → 返回应用自己的 7 天 JWT，前端持久化并进入控制台
```

账号绑定规则：

- 新账号：`minecraft_uuid` = Minecraft profile 的规范化 UUID，`minecraft_name` = 官方玩家名（保留大小写），`minecraft_verified_at` 写入当前 UTC 时间，`minecraft_verified=true`。`username` 为玩家名小写（若与历史账号冲突则追加 UUID 短后缀，不接管旧账号）；`password_hash` 为不可登录的 `!oauth!...` 占位，**OAuth-only 账号不能密码登录**。
- 已有已验明账号再次登录：按 `minecraft_uuid + verified_at IS NOT NULL` 复用同一账号，刷新 `minecraft_name`，保留 id / role / username。
- 角色：`role=player` 新账号直接 `active`；`role=author` 新账号遵循 `auto_approve_authors`，默认 `pending` 需管理员审批，审批后再登录即可。已有账号的角色不会被后续 `role` 参数改变。`admin` 仍只能由 CLI / 运维创建。
- 待审批作者 OAuth 登录显示 `author_pending` 提示，不签发应用 JWT。
- 历史按 UUID 的预授权：如果 `authorizations.user_id` 为空且 UUID 匹配，新验证账号创建 / 登录时自动回填 `user_id`；`/models/mine` 也按已验证 UUID 匹配。
- **历史手填 UUID 的账号不自动升级为已验证**（否则抢注者可用预先注册的密码继续控制验证后的账号）。它们仍可按原密码登录，但 `minecraft_verified=false`，不能使用 `/models/mine` 或作为被授权玩家下载；旧 `POST /api/auth/register` 保留为 410 Gone 明确提示迁移。
- 下游 Microsoft / Xbox / Minecraft token 只在单次回调内存中使用，不写数据库、不写日志、不返回浏览器；服务端不保存 refresh token。最终只落库正版 UUID、玩家名、验证时间与自己的应用 JWT。

错误回调只带稳定代码：`/admin/?oauth_error=<code>`，前端映射为中文提示并立即清理地址栏。常见代码：`oauth_not_configured`、`oauth_config_error`、`oauth_state_invalid`、`oauth_denied`、`oauth_callback_error`、`oauth_token_exchange_failed`、`xbox_no_account`、`xbox_banned`、`xbox_region_unavailable`、`xbox_parental_restricted`、`xbox_child_account`、`xsts_auth_failed`、`minecraft_app_not_approved`、`minecraft_no_profile`、`minecraft_auth_failed`、`minecraft_service_unavailable`、`author_pending`、`oauth_internal_error`。

XSTS 常见错误码映射：`2148916227` 封禁、`2148916233` 无 Xbox 档案、`2148916235` 地区不可用、`2148916236/2148916237` 需成人验证 / 家长同意、`2148916238` 未成年账号需加入 Microsoft Family。`login_with_xbox` 返回 403 时提示 `minecraft_app_not_approved`（通常是应用未通过 Minecraft API 访问审批）。

## 7. API 一览

### 7.1 认证

| 方法 | 路径 | 鉴权 | 说明 |
| --- | --- | --- | --- |
| GET | `/api/auth/microsoft/status` | 无 | `{enabled: bool}`，仅表示当前是否已启用且配置齐全 |
| GET | `/api/auth/microsoft/login?role=player\|author` | 无 | 302 到 Microsoft 授权页；设置 state Cookie；未配置 / 关闭返回 503；`role` 默认 player |
| GET | `/api/auth/microsoft/callback` | state Cookie + URL state | 固定回调；成功 302 `/admin/?oauth=success` 并设置一次性登录 Cookie；失败 302 `/admin/?oauth_error=<code>` |
| POST | `/api/auth/microsoft/exchange` | HttpOnly `yes_oauth_login` Cookie | 一次性兑换应用 JWT，返回与密码登录相同的 `TokenOut` |
| POST | `/api/auth/login` | 无 | 管理员 / 历史账号用户名密码登录，返回 7 天 JWT |
| GET | `/api/auth/me` | Bearer JWT | 当前用户，新增 `minecraft_name`、`minecraft_verified` |
| POST | `/api/auth/register` | — | **已停用**，返回 410，不再接受手填 UUID |

### 7.2 管理后台设置

`GET /api/admin/settings` 响应示例（不含任何 Secret 明文 / 密文）：

```json
{
  "auto_approve_authors": false,
  "microsoft_oauth_enabled": false,
  "microsoft_client_id": "",
  "microsoft_tenant_id": "",
  "microsoft_redirect_uri": "",
  "microsoft_has_client_secret": false,
  "microsoft_oauth_ready": false,
  "storage_root": "./storage",
  "storage_root_effective": "C:\\...\\backend\\storage",
  "storage_available_bytes": 123456789012,
  "storage_used_bytes": 0,
  "storage_legacy_file_count": 0,
  "max_model_upload_bytes": 20971520,
  "max_cover_upload_bytes": 5242880,
  "model_version_retention_mode": "count",
  "model_version_retention_count": 3,
  "model_version_retention_days": 30
}
```

`PUT` / `PATCH` 请求字段全部可选、仅提交的字段生效：`auto_approve_authors`、`microsoft_oauth_enabled`、`microsoft_client_id`、`microsoft_tenant_id`、`microsoft_redirect_uri`、`microsoft_client_secret`、`microsoft_clear_client_secret`、`storage_root`，以及增量字段 `max_model_upload_bytes`（1..2GiB）、`max_cover_upload_bytes`（1..100MiB）、`model_version_retention_mode`（`count|days`）、`model_version_retention_count`（0..100）、`model_version_retention_days`（0..3650）。其他字段（例如 `database_url`）422。保存时校验格式；OAuth 启用缺任何必填项 422；存储路径非法 422；已有上传文件时改 `storage_root` 返回 409 `storage_migration_required`。增量参数保存立即生效，不影响未提交的 OAuth / 存储设置。

管理员确认迁移使用 `POST /api/admin/storage/migrate`，JSON `{"storage_root": "<目标路径>"}`（省略表示迁移旧文件到当前根目录）；仅 `role=admin`。

### 7.3 模型、授权、查询、下载、API Key

| 方法 | 路径 | 鉴权 | 说明 |
| --- | --- | --- | --- |
| POST | `/api/models` | author / admin | 登记外链 `{name,url,is_public（必填）,description?,version?,sha256_hash?,file_size?}`；缺哈希或大小时流式读取自动计算 |
| POST | `/api/models/upload` | author / admin | multipart `name,is_public（必填）,file` + 可选 `description,version`；仅 `.ysm` 且检查 YSGP 文件头；自动 SHA-256 / 字节数 / 随机存储名；默认 20MB 后台可配 |
| GET | `/api/models` | author / admin | 作者仅自己，管理员全部（排除 deleted/purged）；含简介 / 版本 / 公开状态 / 封面 / 状态 / 更新时间 / 授权数等 |
| GET/PATCH | `/api/models/{id}` | 所有者 / admin | 详情 / 更新元数据或外链（`url` 触发重算哈希与大小；公开→不公开必须选择 `unpublish_authorization_action=keep|revoke`） |
| POST | `/api/models/{id}/file` | 所有者 / admin | multipart 重新上传 `.ysm`（可同时更新版本 / 简介 / 公开状态）；新增版本并重算 sha256 / size / updated_at；旧文件按保留策略清理 |
| GET | `/api/models/{id}/versions` | 所有者 / admin | 版本记录（永久保留）；`GET .../versions/{version_id}/download` 下载仍保留的旧版本 |
| POST/DELETE/GET | `/api/models/{id}/cover` | 所有者 / admin（GET 公开模型匿名可读） | 上传单张 jpg/png/webp 封面（文件头校验，默认 5MB 可配）/ 删除 / 读取；无封面返回占位 SVG |
| DELETE | `/api/models/{id}?mode=immediate|buffer` | 所有者 / admin | 软删除：立即（立即撤权 + `deleted`，7 天后清理文件）或 7 天缓冲（`pending_delete`，期间可取消）；`POST /api/models/{id}/cancel-delete` 取消缓冲 |
| POST/GET | `/api/models/{id}/authorizations` | 所有者 / admin | 按 UUID 授权 / 查看（含 `status` 等）；有效授权重复 409；被撤销旧行重新授予复用；只自动关联已验证账号 |
| DELETE | `/api/models/{id}/authorizations/{aid}?mode=immediate|buffer` | 所有者 / admin | 撤销授权（默认立即；buffer 7 天内仍有效且可取消）；`POST .../authorizations/{aid}/cancel-revoke` 取消缓冲 |
| GET | `/api/models/mine` | 已验证 Bearer JWT | 返回全部授权模型：`id,name,source_type,download_url,sha256_hash,file_size`；未验证返回 403 |
| GET | `/api/models/{id}/download` | Bearer JWT | 管理员 / 模型作者 / 已验证且获授权玩家；上传本体 200 附件，外链 307 |
| GET | `/api/users/lookup/{uuid}` | `X-API-Key` | 返回 `{uuid,models:[{id,name}]}`；不接受 JWT 代替 API Key |
| GET/POST | `/api/admin/api-keys` | admin | 生成时明文只返回一次；数据库只存 SHA-256 哈希 |
| PATCH | `/api/admin/api-keys/{id}` | admin | 启用 / 禁用，立即生效 |
| GET | `/api/admin/users?role=&status=&q=&include_deleted=` | admin | 增强用户列表：`AdminUserOut`（含 UUID 验证状态、已授权模型、模型数、软删除时间等；默认排除软删除） |
| PATCH/DELETE | `/api/admin/users/{id}` | admin | 修改角色 / 状态 / 玩家名 / 软删除；最后管理员保护、作者未处理模型保护 |
| POST | `/api/admin/users/{id}/reset-password` | admin | 生成一次性临时密码或指定 `new_password`，响应 `Cache-Control: no-store` |
| GET/PATCH | `/api/admin/models` / `{id}` | admin | 模型列表（含作者 / 授权数 / 状态 / 公开）/ 详情；`POST .../transfer|takedown|restore-takedown|cancel-delete`、`DELETE ...?mode=` 管理操作 |
| GET | `/api/admin/queues` | admin | 待执行删除 / 撤销、等待清理、历史队列 |
| POST | `/api/admin/cleanup/run` | admin | 手动执行一次到期缓冲、文件清理、版本保留策略 |
| GET | `/api/admin/notifications` | admin | 全平台通知记录（可按 `user_id` / `type` 过滤） |
| POST | `/api/admin/users/{id}/approve` / `reject` | admin | 作者审批 |
| GET | `/api/health` | 无 | 健康检查 |

上传存储：新文件写入 `<storage_root>/models/`，文件名为随机 `<uuid4hex>.ysm`；封面写入 `<storage_root>/covers/<uuid>.<ext>`；数据库 `local_path` / `cover_image_path` 保存相对 `storage_root` 的路径，不保存绝对路径。旧版 `UPLOAD_DIR`（默认 `backend/data/uploads`）仅兼容读取裸文件名记录，直到后台迁移或 `scripts/migrate_storage.py` 迁移为相对路径。模型大小上限默认 20MB（`MAX_UPLOAD_BYTES` 可作为未保存增量设置时的默认值；后台保存 `max_model_upload_bytes` 后以其为准）；封面默认 5MB（`MAX_COVER_UPLOAD_BYTES` / `max_cover_upload_bytes`）；模型下载统一 `application/octet-stream` 附件。

### 7.4 本次增量接口（公开市场 / 通知 / 版本 / 软删除 / 管理员）

| 方法 | 路径 | 鉴权 | 说明 |
| --- | --- | --- | --- |
| GET | `/api/market/models?q=&page=&page_size=&sort=updated|newest|name` | 无 | 公开模型市场分页列表（仅 `is_public=true AND status=active`）；返回 `{items,total,page,page_size,pages}` |
| GET | `/api/market/models/{id}` | 无 | 公开模型详情；私有 / 下架 / 删除 404 |
| POST | `/api/market/models/{id}/claim` | Bearer 且 `minecraft_verified=true` | 自助领取：直接给当前已验证 UUID 授权，无需作者审批；返回 `{authorization, already_authorized}`；未验证 403、私有 / 不存在 404 |
| GET | `/api/notifications?unread_only=&limit=&offset=` | Bearer | 当前用户通知 `{items,total,unread_count}`；`GET /api/notifications/unread-count`；`POST /api/notifications/{id}/read`；`POST /api/notifications/read-all` |
| GET | `/api/admin/users/{id}/authorizations` | admin | 该用户全部授权历史（含撤销 / 缓冲状态） |
| DELETE | `/api/admin/authorizations/{aid}?mode=immediate|buffer` | admin | 管理员撤销任意授权；`POST .../cancel-revoke` 取消缓冲 |
| GET | `/api/admin/models?status=&is_public=&q=&page=&page_size=` | admin | 管理模型分页列表（默认排除 purged；含 deleted / taken_down 等墓碑与状态） |
| DELETE | `/api/admin/models/{id}?mode=` | admin | 管理员软删除模型（同 `/api/models/{id}` 生命周期） |

授权 / 删除生命周期细节与 `error detail.code`（如 `last_admin`、`author_has_models`、`model_taken_down`、`model_delete_already_scheduled`）见 `SPEC.md` 第 5 节。所有生命周期事件写站内通知。

### 7.5 删除 / 撤销 / 物理清理的二次确认（前端统一弹窗 + 后端强制校验）

所有删除类接口都要求 `ConfirmationRequest`：`{ "confirm": true, "confirm_text": "对象名称 / ID / 清理口令", "acknowledge_immediate": true }`。缺失 / `confirm=false` 返回 **422 `confirmation_required`**；立即操作未勾选返回 **422 `confirmation_immediate_required`**；名称或口令不匹配返回 **422 `confirmation_text_mismatch`**。前端统一弹窗 `confirmDestructive` 显示对象名称 / ID、授权数量、影响范围、立即 / 7 天缓冲说明；取消、关闭、Esc、点击遮罩不会调用删除 API。后端权限与保护仍独立生效（403 / 409）。

| 接口 | 确认要求 |
| --- | --- |
| `DELETE /api/models/{id}?mode=immediate|buffer`、`DELETE /api/admin/models/{id}?mode=` | `confirm=true` + `confirm_text` = 模型名称或 ID；immediate 需 `acknowledge_immediate=true`；buffer 进入 7 天待删除 |
| `DELETE /api/models/{id}/authorizations/{aid}?mode=`、`DELETE /api/admin/authorizations/{aid}?mode=` | `confirm=true`；immediate 需 `acknowledge_immediate=true` |
| `DELETE /api/models/{id}/cover` | `confirm=true` + `acknowledge_immediate=true`（封面文件物理删除） |
| `DELETE /api/admin/users/{id}`、`POST /api/admin/users/{id}/reject` | `confirm=true` + `acknowledge_immediate=true` + `confirm_text` = 用户名 / Minecraft 名称 / 用户 ID |
| `POST /api/admin/cleanup/run` | `confirm=true` + `acknowledge_immediate=true` + `confirm_text` = `清理` / `立即清理` / `cleanup` |
| `POST /api/admin/models/{id}/takedown` | `confirm=true` + `confirm_text` = 模型名称或 ID；立即撤销授权还需 `acknowledge_immediate=true` |
| `PATCH /api/models/{id}` / `POST /api/models/{id}/file` 取消公开并 `unpublish_authorization_action=revoke` | JSON 嵌套 `confirmation` 或同名 multipart 字段；`confirm_text` = 模型名称或 ID；立即撤销需 `acknowledge_immediate=true`；选 `keep` 不需要 |

示例（作者删除模型，7 天缓冲）：

```bash
curl -X DELETE "http://127.0.0.1:8000/api/models/12?mode=buffer" \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"confirm": true, "confirm_text": "模型名称", "acknowledge_immediate": false}'
```

### 7.6 安全自查基线（2026-12-29）

- **下载必须 JWT + 有效授权**：`GET /api/models/{id}/download` 与旧版本下载都先验证 Bearer JWT；只有模型作者 / 管理员或**有效授权**（`active` 或未到期 `pending_revoke`）玩家可下载。公开模型也必须先自助领取授权，普通登录用户未领取一律 403；不能凭模型 ID 猜测下载。未登录 401、未授权 403、已删除 / 已到期 404 / 403。
- **公开市场脱敏**：`/api/market/models` 列表与详情只返回 `is_public=true AND status=active` 模型；私有模型不出现在列表 / 搜索，详情与领取均 404。市场响应永不包含 `download_url / local_path / sha256_hash / authorizations / authorized_users / user_id`；已移除市场 `sha256_hash`，外链 URL 仅在玩家领取（或作者按 UUID 有效授权）后由 `/api/models/mine` 返回。市场详情页提示“授权后可查看外链地址 / 下载地址与 SHA-256”。
- **受控下载本地上传**：上传文件使用随机 32 位 hex `.ysm` 文件名，存放在未被 StaticFiles 挂载的 `storage_root/models/`；`/admin` 仅挂载 `app/static`，存储路径校验禁止指向静态 / 源码目录，`/storage/...`、`/admin/../storage/...` 等直链猜测不可达。只能经 Bearer 受控下载接口返回流，旧版本下载同样要求作者 / 管理员。
- **作者接口所有权**：`PATCH /api/models/{id}`、`POST .../file`、模型删除 / 取消删除、取消公开并撤销授权、封面、版本列表 / 旧版本下载、授权列表 / 授予 / 撤销 / 取消撤销全部先校验 `model.author_id == 当前用户` 或 admin（`require_author_or_admin` + `_ensure_owner_or_admin`）；普通玩家调用作者接口 403。
- **管理员强制**：全部 `/api/admin/*` 路由后端依赖 `require_admin`（从数据库重新校验角色 / 状态）；非管理员 403、未登录 401 / 403。最后一个 active 管理员不可删除 / 禁用 / 降级（409 `last_admin`）；作者仍有未处理模型不可删除（409 `author_has_models`），需先转移或下架；这些保护与删除确认独立。
- **lookup 与 API Key**：`GET /api/users/lookup/{uuid}` 只认 `X-API-Key`，Bearer JWT 不可以替代；Key 使用 `secrets.token_urlsafe` 随机生成 `ysm_` 前缀，DB 只存 SHA-256 哈希与前缀，明文只在创建响应出现一次，列表 / 日志不回传明文；禁用立即 401。
- **测试账号警告**：`admin / test_author / test_player` 固定测试密码仅本地 / 测试环境使用；生产部署必须修改密码或删除账号，并保持 `SEED_TEST_ACCOUNTS=false`（见“本地 / 测试种子账号”）。
- 自动化覆盖：`backend/tests/test_security_audit.py` 6 项（公开 / 私有下载授权、市场脱敏与外链 URL 授权后才返回、上传文件非静态直链、作者全部接口所有权 / 普通玩家 403、全部管理路由非管理员 403、lookup X-API-Key + Key 不写日志 / 列表不回明文 / 禁用失效）。

## 8. 数据库

| 表 | 关键字段 / 说明 |
| --- | --- |
| `users` | `id, username, password_hash, minecraft_uuid, minecraft_name, minecraft_verified_at, role, status, created_at, deleted_at`。状态 `active/pending/disabled/deleted`。部分唯一索引 `uq_users_verified_minecraft_uuid (minecraft_uuid) WHERE minecraft_verified_at IS NOT NULL`：同一正版 UUID 只能有一个已验证账号；历史未验证记录不参与 |
| `models` / `authorizations` | 上传模型 `local_path` 为相对 `storage_root` 的 `models/<32hex>.ysm`（旧记录迁移前为裸文件名），外链模型 `local_path=NULL`；新增 `description,version,is_public,cover_image_path,updated_at,status,delete_after,deleted_at,purge_after,purged_at,deleted_by_id,delete_reason`；授权新增 `status,revoke_after,revoked_at,purge_after,purged_at,revoked_by_id`；`user_id` 仅关联已验证账号，可后补 |
| `system_settings` | `auto_approve_authors` + 5 个 Microsoft OAuth 配置键（其中 Secret 仅存 Fernet 密文）+ `storage_root`（默认 `./storage`）+ 增量可选键 `max_model_upload_bytes, max_cover_upload_bytes, model_version_retention_mode, model_version_retention_count, model_version_retention_days` |
| `api_keys` | 只存 Key 哈希、前缀、启用状态 |
| `oauth_states` | `state_hash, code_verifier, role, client_id, tenant_id, redirect_uri, created_at, expires_at`；一次授权一行，消费即删除，过期清理 |
| `oauth_login_codes` | `code_hash, user_id, created_at, expires_at`；回调后一次性兑换码，只存哈希，消费即删除 |
| `model_versions`（新增） | `model_id, name, description, version, source_type, download_url, local_path, sha256_hash, file_size, is_public, cover_image_path, is_current, file_deleted_at, created_at`；版本记录永久保留，旧文件按策略清理 |
| `notifications`（新增） | `user_id, player_uuid, type, title, message, model_id, authorization_id, created_at, read_at`；未关联 UUID 的预授权通知可在 OAuth 绑定后看到 |

`init_database()` 对旧 SQLite / PostgreSQL 做就地增量迁移：`ALTER TABLE ADD COLUMN`、`CREATE INDEX / UNIQUE INDEX IF NOT EXISTS`、`UPDATE` 回填与 `INSERT` 当前版本快照，不删数据，可重复执行；SQLite / PostgreSQL 之外的方言仅建新表不执行旧表升级。独立迁移脚本 `backend/scripts/migrate_phase2.py` 复用同一函数（支持 `--database-url`、`--cleanup`）并输出统计。

## 9. 运维命令行与自动化测试

```powershell
cd backend
.\.venv\Scripts\python.exe -m app.cli init-db
.\.venv\Scripts\python.exe -m app.cli create-admin --username admin
.\.venv\Scripts\python.exe -m app.cli reset-password --username admin
```

### 上传存储迁移脚本

`init-db` 会按数据库中的 `storage_root` 准备根目录与 `models/ covers/ tmp/`。升级旧库后若后台出现“发现 N 个旧版上传文件”，可在管理员后台直接点“迁移旧版上传文件”，或运行同一迁移服务的独立脚本：

```powershell
cd backend
# 把旧版 UPLOAD_DIR 下的裸文件名上传收养进当前生效 storage_root（默认 ./storage）/models/
.\.venv\Scripts\python.exe scripts\migrate_storage.py

# 或直接迁移到新的存储位置并切换 storage_root（全部上传模型）
.\.venv\Scripts\python.exe scripts\migrate_storage.py --target D:\YESData\storage
```

脚本读取与后端相同的 `backend/.env` / 环境变量（数据库、`UPLOAD_DIR` 旧来源）；流程与后台迁移按钮完全一致，输出 `原存储根目录 / 新存储根目录 / 复制并校验数量 / 复用数量 / 迁移字节数 / 旧文件是否保留`。失败退出码非 0，旧配置与数据库相对路径不会改变，旧文件不会删除；外链模型不迁移。

### 阶段一增量数据库迁移脚本

应用启动时 `init_database()` 会自动幂等升级；也可在上线前手动执行并核对数量（不删任何已有数据）：

```powershell
cd backend
.\.venv\Scripts\python.exe scripts\migrate_phase2.py
# 可选：指定数据库 URL / 迁移后立即执行一次到期清理
.\.venv\Scripts\python.exe scripts\migrate_phase2.py --database-url sqlite:///.../yes.db --cleanup
```

脚本输出用户 / 模型 / 授权 / 版本 / 通知数量；旧模型默认 `is_public=false`、`version="未标注"`、`status=active`，并补当前版本快照。可重复执行。旧的 `scripts/migrate_storage.py` 仍用于存储目录迁移，本次只过滤掉已软删除 / 已清理的模型墓碑桶。

自动化测试（唯一需要的命令；外部认证链由 `tests/test_microsoft_oauth.py` 中的 `httpx.MockTransport` 完整模拟，不消耗真实微软账号）：

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

当前结果：**94 passed**（原阶段一 63 项已按新语义适配 + 15 项增量测试 + 5 项测试账号 / 布局回归 + 5 项删除确认回归 + 6 项安全自查回归；OAuth 测试完整保留）。

真实运行服务的非 OAuth 手工检查（健康检查、管理员密码登录、旧接口 410、模型 API 等）见 [docs/ACCEPTANCE.md](docs/ACCEPTANCE.md)。真实 Microsoft 登录需要按第 10 节配置自己的 Azure 应用后用浏览器验证。

## 10. 部署者指南：注册自己的 Azure 应用并把配置填进后台

> 以下步骤基于 Microsoft Learn 的 OAuth 2.0 授权码流、重定向 URI、公共 / 机密客户端文档，以及 Minecraft Wiki / Minecraft 官方帮助中关于 Xbox Live 与 Minecraft API 审批的公开说明（链接见第 13 节）。Microsoft 门户菜单文字可能随更新调整，以官方页面为准。

### 10.1 先了解两种客户端模式

| 模式 | Azure 应用平台 | Client Secret | 适用 |
| --- | --- | --- | --- |
| **A. 公开客户端（纯 PKCE，推荐先尝试）** | Authentication → Add a platform → **Mobile and desktop applications** | 不创建、后台留空；令牌请求只带 `code_verifier` | 本机 localhost 调试与不依赖 Secret 的部署。Azure 的 “Advanced settings → Allow public client flows” 设为 **Yes** |
| **B. 机密 Web 客户端** | Authentication → Add a platform → **Web** | 在 Certificates & secrets 创建，后台可选字段填写 | 微软官方推荐的传统服务端 Web 应用模式；正式 HTTPS 域名回调若无法用模式 A，就用模式 B。本服务仍会带 PKCE，并在令牌交换时附上解密的 Secret |

不要选 **Single-page application (SPA)** 平台：本服务在 Python 后端兑换授权码，不是浏览器端 SPA；SPA 平台会拒绝机密客户端凭据，流程不匹配。

微软官方把传统服务端 Web 应用归为机密客户端，公开客户端 PKCE 主要是原生 / SPA 场景；因此“不需要 Client Secret”在本项目中是**首选且代码默认不带 Secret**，但某些 Azure 注册（尤其是 Web 平台的正式域名回调）可能要求 Secret，此时使用模式 B 即可，无需改代码。本地 localhost 用模式 A 更简单。

### 10.2 在 Microsoft Entra 管理中心创建应用注册

1. 用可管理应用注册的微软账号登录 <https://entra.microsoft.com>（或 Azure 门户 → Microsoft Entra ID → 应用注册）。
2. **应用注册 → 新注册**，填应用名称（例如 `YES Model Platform`）。
3. **支持的帐户类型**：
   - Minecraft Java 正版玩家使用的是**个人 Microsoft 账号**。选择包含个人账号的类型（如 “仅个人 Microsoft 帐户” 或 “任何组织目录中的帐户和个人 Microsoft 帐户”）。
   - 后台 `microsoft_tenant_id` 对个人账号填 **`consumers`**（Minecraft 社区资料指出 `XboxLive.signin` + Minecraft 实际只接受 consumer 个人账号；工作/学校 Entra 账号通常不能完成 Minecraft Java 链）。后台也允许填写租户 GUID / `organizations` / `common`，但能否通过 Xbox / Minecraft 由微软服务决定，不由本平台保证。
4. **重定向 URI**：
   - 本地开发（模式 A）：平台选 **Mobile and desktop applications**，自定义重定向 URI 填 `http://localhost:8000/api/auth/microsoft/callback`（端口与路径必须与你实际访问的一致；本平台固定回调路径 `/api/auth/microsoft/callback`）。
   - 正式生产（模式 B）：平台选 **Web**，填 `https://你的域名/api/auth/microsoft/callback`。
   - 必须**逐字符一致**：协议、主机名、端口、路径大小写。Azure 对 localhost 有端口匹配特例，但本平台发送的是你在后台保存的原值；为避免不一致，请让浏览器访问的 host / port 与登记值一致。
5. 进入 **Authentication（身份验证）**：
   - 模式 A：确认重定向 URI 在 Mobile and desktop applications 下；**Advanced settings → Allow public client flows = Yes**，保存。不要创建客户端密码。
   - 模式 B：确认重定向 URI 在 Web 下；到 **Certificates & secrets（证书和密码）→ Client secrets → New client secret**，复制生成的 **Value**（只显示一次）。Client ID 与 Tenant ID 在应用 **Overview（概述）** 页复制。
6. 记下 **Application (client) ID**、**Directory (tenant) ID**（个人账号场景后台仍填 `consumers`）、重定向 URI；如用模式 B 还记下 Secret Value。不要把这些值提交到 Git。

### 10.3 API 权限与 Minecraft API 访问审批

1. **不需要 Microsoft Graph 的 `User.Read` 等权限**：本服务不调用 Graph，也不读取邮箱 / 通讯录，只使用 Minecraft profile 返回的 UUID 与玩家名。
2. 授权请求固定带 `scope=XboxLive.signin`（委托权限，不需要 `offline_access` / refresh token）。为了让应用注册里可见并便于同意，可在 **API permissions → Add a permission → APIs my organization uses** 搜索 **Xbox Live**，添加委托权限 `XboxLive.signin`；个人账号首次登录时会在微软同意页请求该权限。若你的租户门户未列出该 API，核心仍是授权请求中的 scope 与后续 Xbox Live 交换。
3. **Minecraft Services 应用访问审批（关键，独立于 Azure 权限）**：
   - 据 Minecraft 官方帮助与 Minecraft Wiki，**2023 年 5 月之后创建的 Entra 应用**需要单独申请 Minecraft API 访问；未获批准时 `POST https://api.minecraftservices.com/authentication/login_with_xbox` 会返回 **403 `Invalid app registration`**。
   - 申请入口：<https://aka.ms/mce-reviewappid>（Minecraft API 访问 / AppID 审核表）。按表要求提交你的 **Application (client) ID**、应用用途等真实信息，等待 Mojang / Microsoft 人工审核。是否通过、审核耗时由官方决定，本平台无法保证。
   - 审核通过前，本平台回调会显示友好错误 `minecraft_app_not_approved`（“可能尚未完成 Minecraft API 访问审批”）；Xbox Live / XSTS 步骤成功也可能仍停在这一步。
   - 不要重复提交多份；应用改名、换 Client ID 或换 Redirect URI 后按官方要求更新材料。
4. 测试账号必须拥有可用的 Minecraft Java Edition 正版档案（已购买并创建过角色；Game Pass 用户需先登录官方启动器初始化）。没有档案时 profile 返回 404，本平台映射为 `minecraft_no_profile`。

### 10.4 把配置填进本平台后台（保存即生效）

1. 启动后端（`start-backend.cmd` 或 uvicorn），用管理员登录后台 `http://localhost:8000/admin/`（或你的正式域名），点左侧 **系统设置**。
2. 找到 **Microsoft OAuth 配置**（卡片标注“仅管理员可查看 / 修改”）。
3. 先保持开关关闭，填写：
   - **Client ID**：Azure 的 Application (client) ID（GUID）。
   - **Tenant ID**：个人微软账号 / Minecraft 填 `consumers`。
   - **Redirect URI**：必须与 Azure 注册中的完全一致（本地 `http://localhost:8000/api/auth/microsoft/callback`，生产 `https://你的域名/api/auth/microsoft/callback`）。
   - **Client Secret**：模式 A 留空；模式 B 粘贴 Azure 密码 Value。已保存时输入框显示 `••••••…` 占位且不回显明文，留空保存表示保持不变，可勾选“清除已保存的 Client Secret”或输入新值轮换。
4. 打开 **启用 Microsoft 账号登录 / 注册** 开关，点 **保存 Microsoft OAuth 配置**。保存成功后顶部状态变为绿色“已启用并生效”，**无需重启**。关闭开关再保存则立即隐藏前台按钮并使发起地址返回 503。
5. 退出登录或开无痕窗口打开登录页：应看到白色 **使用 Microsoft 账号登录** 按钮；切到“注册账号”Tab 应只看到角色选择与 **使用 Microsoft 账号继续**，不再要求用户名 / UUID / 密码。
6. 点击按钮，在微软官方页用**拥有 Minecraft Java 正版档案的个人微软账号**登录并同意 `XboxLive.signin`：
   - 若此前在后台批准 / 开启了作者自动审批，成功后回到后台并自动登录；玩家只看到“我的授权”，作者看到模型工作台。
   - 若选择作者且自动审批关闭，回调提示待管理员审批，账号已创建且 `minecraft_verified=true`；管理员在“作者审批”通过后，再用同一个微软账号登录即可。

### 10.5 本地 localhost 测试清单

1. 服务运行在 `http://127.0.0.1:8000` / `http://localhost:8000`；Azure 注册的重定向 URI 与后台填写都用 `http://localhost:8000/api/auth/microsoft/callback`，浏览器用 `http://localhost:8000/admin/` 打开（localhost 与 127.0.0.1 对 Azure 是不同 redirect 值；本平台原样发送后台保存值）。
2. 模式 A：Mobile and desktop applications + 该 URI + Allow public client flows Yes + 不填 Secret。若微软令牌端点仍提示需要客户端凭据（如 `AADSTS700025` / `AADSTS7000218` 等与平台 / 客户端类型相关），改用模式 B 的 Web 平台 + Secret。
3. 先在后台保存并开启；登录页立即出现微软按钮。
4. 登录时浏览器只应跳转到 `https://login.microsoftonline.com/consumers/oauth2/v2.0/authorize?...`（或你配置的租户 GUID）；地址中应只有 `client_id,response_type=code,redirect_uri,response_mode=query,scope=XboxLive.signin,state,code_challenge,code_challenge_method=S256`，**没有 client_secret**。
5. 成功后地址回到 `/admin/?oauth=success`，浏览器 JS 立即清掉查询参数并用一次性 HttpOnly Cookie 换 JWT；刷新不会重复兑换。
6. 常见问题：
   - `AADSTS50011` / 回显 redirect URI 不匹配：Azure 注册值与后台字段不完全一致（端口 / 路径 / localhost 与 127.0.0.1）。
   - `oauth_state_invalid`：登录页停留超过 10 分钟、重复刷新回调地址、Cookie 被禁用或跨站拦截；重新点击登录。不要使用与 Azure 登记值不同的 host（Cookie 按主机隔离）。
   - `xbox_no_account` / `xbox_child_account` / `xbox_region_unavailable`：按前端中文提示处理 Xbox 档案、家庭组或地区限制。
   - `minecraft_app_not_approved`：提交 Minecraft AppID 审核并等待通过；或检查 Client ID 是否填成了别的应用。
   - `minecraft_no_profile`：该微软账号没有 Java 正版档案。

### 10.6 正式上线修改 Redirect URI

1. 给服务配置 HTTPS 反向代理（Nginx / Caddy / 云负载均衡等），对外域名例如 `mc.example.com`，转发到 `127.0.0.1:8000`。本项目按后台保存的 Redirect URI 决定 `Secure` Cookie，TLS 终止在代理时请保证浏览器侧为 HTTPS。
2. 在 Azure 应用注册 **Authentication** 中，为正式域名添加 `https://mc.example.com/api/auth/microsoft/callback`（Web 平台；正式域名不支持 `http`）。建议为开发和生产使用**两个独立的应用注册**；若共用，验证正式地址后删除不再使用的 localhost URI，避免多余回调。
3. 登录本平台正式后台 **系统设置 → Microsoft OAuth 配置**，把 Redirect URI 改为同一个 `https://.../api/auth/microsoft/callback`。**保存立即生效，无需重启**，平台无任何写死回调主机。若从纯 PKCE 改为 Web + Secret，在同一表单填入 Secret 即可；仍继续使用 PKCE。
4. 生产 `SECRET_KEY` 必须为随机长密钥并妥善保管；更换后原 Client Secret 密文失效，请在后台重新填写。`.env`、数据库、上传目录、密钥文件均已 `.gitignore`。
5. Azure 客户端密码有有效期，到期前在 Azure 新建密码 → 后台填写新值保存 → 验证登录 → 删除 Azure 旧密码。
6. 上线后按第 10.3 节确认 Minecraft API 审核状态，并用真实玩家账号走一次登录、`/me` 验证标记、`/models/mine` 与下载。

### 10.7 部署者如何修改默认存储位置

1. 未配置时默认 `storage_root=./storage`，实际位于 **`backend/storage/`**（`models/`、`covers/`、`tmp/` 自动创建）。数据库仍是 `DATABASE_URL` 指向的 `backend/data/yes.db`，**修改存储根目录不会移动数据库文件**。
2. 推荐将模型文件放到独立磁盘 / 挂载卷（例如 `D:\YESData\storage`、`/srv/yes-storage`），不要把 `storage_root` 指向磁盘根、Windows / 系统目录、`backend/app` 或公开静态目录。
3. 已有上传文件的部署：管理员登录后台 **系统设置 → 存储设置**，把 `storage_root` 改成新路径（绝对路径或相对 `backend/` 的路径）并保存。系统检测到已有上传会弹出确认框，列出旧 / 新路径、文件数与总大小；确认后执行复制 → SHA-256/大小校验 → 更新数据库相对 `local_path` → 单事务切换 `storage_root`。失败保留旧配置与全部原文件，旧目录副本始终保留；外链模型不迁移。也可在维护窗口停止写入后运行 `scripts/migrate_storage.py --target <路径>`，完成后重启/刷新后台。
4. 首次部署尚无上传文件时可直接填写并保存，或保留默认；之后上传均写到 `<storage_root>/models/`。可用空间显示在存储设置卡片，迁移前后端也会预检目标磁盘空间是否足够。
5. 容器化部署请把 `<storage_root>` 挂载为持久卷；旧版 `UPLOAD_DIR` 仅在升级迁移时需要，迁移完成后可归档旧目录副本。`storage/`、`backend/data/` 与上传内容均已被 `.gitignore` 排除。

## 11. 开源仓库清洁与安全清单

- `.gitignore`（根目录与 `backend/`）排除：`.env` / `.env.*`（仅保留 `.env.example`）、`*.db*` / `*.sqlite*`、`backend/data/`、`storage/`、`uploads/` 等上传目录与 `*.ysm`、`*.log`、`*.pem` / `*.key` / `*.p12` / `*.pfx`、`secrets/`、`api_keys*.json|txt`、`client_secret*`、虚拟环境与测试缓存。
- `.env.example` 只有占位符与说明；**没有 Client ID / Tenant ID / Redirect URI / Client Secret 的示例真实值或默认值**。本机实际 `backend/.env` 已被忽略。
- 代码中没有任何硬编码的 Microsoft Client ID / Tenant ID / Redirect URI / Client Secret；只有官方提供方 HTTPS 端点与固定 scope `XboxLive.signin`。
- 日志：OAuth 流程只记录阶段、角色、错误代码 / XErr / HTTP 状态；不记录 Microsoft / Xbox / XSTS / Minecraft token、授权码、PKCE verifier、Client Secret 明文或密文。
- 浏览器：state Cookie 与登录兑换码 Cookie 都 `HttpOnly; SameSite=Lax; Path=/api/auth/microsoft`，HTTPS 回调时自动 `Secure`；登录兑换码 120 秒、一次性、只存 SHA-256；应用 JWT 仍由前端存 localStorage（生产请使用 HTTPS 并加 CSP 等响应头）。
- 数据库：`oauth_states.code_verifier` 是短期临时值（10 分钟一次性，消费即删除）；Client Secret 只存 Fernet 密文；Microsoft / Xbox / Minecraft access token 从不落库。

## 12. 已知限制与取舍

1. **真实微软链未在本环境实连**：没有部署者的 Azure 应用与已审批 Client ID，因此真实登录需要你按第 10 节配置后验证；Mock 测试覆盖了请求/响应结构、全部常见 XErr 与错误映射，但不能替代真实微软服务行为。微软门户 UI 与政策可能变化，以官方为准。
2. **Minecraft API 审批由微软 / Mojang 决定**：没有审批时 Xbox / XSTS 可能成功，但 Minecraft 登录 403；本平台无法绕过，也不会伪造正版身份。
3. **`consumers` 与租户**：后台允许租户 GUID / `organizations` / `common` / `consumers`，但 Minecraft Java 使用个人微软账号，实际请优先 `consumers`；工作/学校账号通常无法完成 Minecraft 链。
4. **历史本地账号**：旧的手填 UUID 账号保留用于管理员 / 作者密码登录，但永不自动标记已验证。旧玩家账号需要重新用微软账号登录/注册新验证账号；此前按 UUID 的授权会在新已验证账号出现时自动关联。不会删除或合并旧账号，避免抢注接管风险。
5. **密码登录未完全移除**：管理员由 CLI 创建仍需密码登录后台；历史本地作者可继续用密码。公开手填 UUID 注册端点已停用（410），没有新的未验证账号入口。OAuth-only 账号的占位哈希不是合法 bcrypt，不能密码登录。
6. **Client Secret 可选**：纯 PKCE 公开客户端不带 Secret；若 Azure 将你的应用视为机密 Web 客户端，必须填写 Secret 才能令牌交换。密码 / Secret 的加密依赖 `SECRET_KEY`，轮换需重新填写 Secret。
7. **不保存 refresh token / 下游 token**：每次登录都重新走微软授权；应用会话是自己签发的 7 天 JWT，无服务端吊销列表（每次请求仍校验账号 `active`；轮换 SECRET_KEY 可立即使全部 JWT 失效）。
8. **PostgreSQL 未实机集成**：迁移与模型使用标准 SQLAlchemy / 标准 SQL，但本次测试仍全部在 SQLite；上线 PostgreSQL 前请在预发复跑迁移与登录。
9. **阶段二～四未实现**：没有客户端模组、YSM 协议适配、插件或同步指令；OAuth 仅解决网页注册 / 登录时的正版身份验证，不改变后续服务端插件按 UUID lookup 的契约。
10. 其余限制：外链自动哈希存在 SSRF 面（可关闭 `REMOTE_HASH_ENABLED`）、外链 URL 的后缀 / 文件头 / 大小 / 哈希校验留待客户端阶段、上传未重新解码图片像素（封面只做文件头魔数 + 扩展名校验）、Web 令牌存 localStorage（生产请加 HTTPS / CSP）。模型 `.ysm` 预检只校验 YSGP 头 / 基础结构，不验证内部加密完整性，也不解密或执行模型。
11. **存储迁移范围与耗时**：迁移覆盖 DB 中 `source_type=upload` 且未处于 deleted/purged 的模型记录；外链模型不迁移；`covers/` 现已用于封面业务、`tmp/` 仍为预留，未登记在 models 表的孤立旧文件不会被自动搬运或删除。后台迁移在单个管理员 HTTP 请求内同步执行，大文件 / 慢磁盘可能耗时较长，必要时请用独立脚本在维护窗口执行并适当调大反向代理超时。迁移成功后旧副本保留会暂时占用双份空间，确认无误后由运维清理。
12. **增量生命周期**：7 天缓冲 / 清理窗口当前为常量（`BUFFER_DAYS=7`、`PURGE_DAYS=7`）；后台清理任务默认每 300 秒运行，应用停机期间不会执行，重启或管理员手动 `POST /api/admin/cleanup/run` 补齐；版本记录永久保留，清理只删旧文件并标记；软删除 / 撤销 / 已清理模型保留墓碑行与审计记录。通知仅站内（无邮件 / 短信 / Webhook）。
13. **阶段二客户端更新模型备注（本阶段不实现，仅写入文档）**：客户端更新模型时先下载临时文件 → 校验类型 / 大小 / SHA-256 → 成功再替换 → 失败保留旧模型 → 本地只留当前生效版 → 游戏运行中提示重启生效 → 撤销 / 删除只清平台管理目录，不碰玩家自己放的文件。仍不存在 `client-mod`、`server-plugin`、`ysm-adapter`；公开市场仅平台 Web 市场，不含支付 / 交易。

## 13. 参考资料

- Microsoft identity platform – OAuth 2.0 authorization code flow（PKCE / tenant / scope / confidential vs public）: <https://learn.microsoft.com/en-us/entra/identity-platform/v2-oauth2-auth-code-flow>
- Public and confidential client apps: <https://learn.microsoft.com/en-us/entra/identity-platform/msal-client-applications>
- Redirect URI (reply URL) best practices and limitations: <https://learn.microsoft.com/en-us/entra/identity-platform/reply-url>
- Minecraft Wiki – Microsoft authentication（Xbox Live `d=` RpsTicket、XSTS `rp://api.minecraftservices.com/`、XErr、`login_with_xbox`、profile）: <https://minecraft.wiki/w/Microsoft_authentication>
- Minecraft Help – Java Edition Microsoft account / Minecraft API app review 说明: <https://help.minecraft.net/hc/en-us/articles/16254801392141>
- Minecraft API access review form: <https://aka.ms/mce-reviewappid>
- Microsoft Q&A – Minecraft Services 403 “Invalid app registration” 与 AppID 审批经验: <https://learn.microsoft.com/en-us/answers/questions/5984225/minecraft-services-http-403-invalid-app-registrati>
