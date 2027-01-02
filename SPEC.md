# YSM 模型授权与分发平台 — 当前真实状态规格（SPEC）

> 本文件记录截至 2026-12-30 的**实际实现状态**。阶段一（后端 / OAuth / 存储 / 管理后台）及其增量与**阶段二**（`client-mod/` 0.2.0，保持只下载自己授权模型并提示、不自动执行 YSM 指令）保持已完成；2026-12-30 账号 UUID 部分唯一索引与软删除恢复修复保留（见第 16 节）。**阶段三 Phase 3B（2026-12-30，历史阶段；已由紧邻下方 Phase 3C 增量扩展，当前以 Phase 3C 状态与第 20 节为准）**：**Paper/Spigot 服务端插件路线已取消并物理删除**（`server-plugin/` 清理提交 `28b2a66`，后端 `include=version` 已回退）；**新阶段三为 Forge 1.20.1 服务端 + YSM 2.6.5 模组 + 本平台 Forge 服务端模组 `server-mod/`（modId `ysm_platform_server`，0.2.0，Forge 47.3.0 基线，JDK 17）**。Phase 3A 查询 / 缓存 / 管理员命令基础保留；**Phase 3B 已完成**：后端新增仅 API Key 的 `/api/server/lookup/{uuid}` 完整元数据接口与 `/api/server/models/{id}/download?player_uuid={uuid}` 受控下载；服务端模组自动下载 / 严格校验 / 原子放置平台模型到服务端 YSM `auth/ysm-platform/platform-<id>.ysm`，自动以服务端控制台权限调用真实 YSM 2.6.5 原生命令 `ysm auth <在线玩家名> add|remove "<YSM模型ID>"` 与批量合并 `ysm model reload`；作者更新自动替换刷新；撤销 / 删除自动撤销平台记录授权并在无引用时清理平台文件（`keep_unreferenced_models` 可保留）；配置开关 `auto_download_models / auto_auth_enabled / auto_reload_enabled` 默认开启；管理员命令 `/ysmplatform lookup|sync|rescan|status|reload`；不做 DRM、不伪造 YSM 协议 / 数据包、不注册自定义频道、不修改 `client-mod/`、不自动切模、不碰服主手动文件 / 授权（见第 19 节与 `server-mod/README.md` / `STAGE3_RESEARCH.md`）。YSM 原生客户端同步与 issue #444 仍为待真实环境手动验收。进度快照与操作手册见 `PROGRESS.md`、`README.md`、`server-mod/README.md`、`STAGE3_RESEARCH.md`。

> **Phase 3C 增量（2026-12-30 当前生效，`server-mod/` 0.3.0，已完成并上线；历史开发记录见 PROGRESS.md）**：保留 Phase 3B 自动下载 / 校验 / 原子放置 / 自动 `ysm auth` / 合并 `ysm model reload` / 更新替换；新增**无人授权平台管理模型宽限期自动清理**——服务端维护本地清单 `config/ysm_platform_server_manifest.json`（平台管理模型原始 SHA-256 / 版本 / 下载时间 / 相对路径 / YSM ID、已知引用 UUID 集合、`cleanupState` / 零引用时间 / 宽限期到期时间；`players` 平台 YSM 授权残留；`knownAuthorizations` 本服成功查询过的玩家最新授权观察）。仅追踪本服来过 / 成功查询过的已知玩家；若玩家最新查询结果含模型则加入 / 更新引用，不再含则移除；引用归零不立即删，进入 `pending_cleanup` 并记录 0 引用 / 到期时间；宽限期内恢复引用取消待清理；到期清理前再次确认引用为 0、路径位于 `auth/ysm-platform/platform-<数字>.ysm`、平台 YSM auth 残留已由在线玩家真实 `ysm auth <玩家名> remove "<ysm模型ID>"` 清除（离线残留则延后重试，不假造离线目标）；删除平台管理副本 / 清单并合并一次 YSM reload；删除失败保留 pending 重试；不删清单外 / 服主文件 / 手动授权 / 客户端 / 后端源文件；不修改 `.ysm` 不碰 `<free>` / `<hash>`。新增配置默认 `auto_cleanup_enabled=true`、`cleanup_grace_days=3`（0..3650，可小数如 0.001 天 ≈86 秒用于测试）、`cleanup_check_interval_hours=6`（0.0001..168，可小数）、`cleanup_on_server_stop=false`；保留 `keep_unreferenced_models`（true=永久保留不进入待清理）。触发：玩家进服 / 退出、定时、`/ysmplatform cleanup run`、可选 stop；命令新增 `/ysmplatform cleanup status|run|cancel <model>`；`rescan` 只把无引用模型标记 pending 不直接删。明确限制：“0 引用 / 无人授权”仅指本服已知玩家中无有效引用，不代表全站注册用户；离线玩家平台授权撤销在下次成功查询前不可知；不追踪服主手动授权 / 客户端当前选择。详见第 20 节、`README.md` 第 26 节、`server-mod/README.md`、`STAGE3_RESEARCH.md` 第 10 节。

## 1. 项目目标与范围

为 Minecraft 1.20.1 Forge + YSM（Yes Steve Model）生态提供模型授权与分发平台：Web 后端 / 数据库 / 后台、客户端模组（阶段二已完成）、**Forge 1.20.1 服务端模组 / 兼容层（阶段三 Phase 3B 已完成）**。原「客户端广播 + YSM 协议适配」与已删除的 Paper/Spigot 插件路线均不再作为主线（见第 9、15、17、18、19 节）。

- 已存在且有效的模块：`backend/`（FastAPI 应用、静态 Web 控制台、测试、迁移脚本；含 Phase 3B `/api/server/*` 增量）、`client-mod/`（阶段二：Forge 1.20.1 仅客户端基础模组，未改）、`server-mod/`（阶段三 Phase 3B：Forge 1.20.1 专用服务器模组 `ysm_platform_server` 0.2.0，自动下载校验放置 + 原生 YSM auth / reload，见第 19 节与 `server-mod/README.md`）、`docs/`。**已删除**：`server-plugin/`（旧 Paper/Spigot 插件，清理提交 `28b2a66` 物理删除，历史见 git 历史 / 第 15 节存档）。**仍不存在 / 未实现**：`ysm-adapter`、任何自定义网络通道 / payload、DRM、支付 / 订单 / 抽成。
- **明确不存在 / 不做**：任何 YSM 网络数据包 / 伪造协议 / 伪造频道、任何自有客户端频道 / payload、客户端广播 / 联机同步逻辑、DRM / 强控、支付 / 订单 / 购买 / 抽成、自动切模、修改 `client-mod/` 自动执行 YSM 指令、删除 / 覆盖服主手动文件或授权。`GET /api/users/lookup/{uuid}`（`X-API-Key`）仍返回原精确 `{uuid, models:[{id,name}]}` 契约；服务端模组改用专用 `GET /api/server/lookup/{uuid}` 完整元数据 + 受控下载。
- 本次实现的是**公开模型市场**（平台 Web 市场，不是“公开市场交易/市场主页”之外的额外业务）；没有支付、订单、评论等表或路由。
- Microsoft OAuth 2.0 登录 / 注册与存储设置沿用上一轮实现，未改动 Client ID / Tenant ID / Redirect URI 规则与真实校验链；本机真实 OAuth 最后一步 `login_with_xbox` 403 是 Minecraft API 审批未通过时的**预期现象**。自动化测试使用 MockTransport。

## 2. 运行环境与依赖

- 后端：Python 3.11+（实测 Python 3.13.1 / Windows）、FastAPI 0.169.0、Starlette 1.11.2、Uvicorn 0.58.0、Pydantic 2.14.4 / pydantic-settings 2.16.4、SQLAlchemy 2.1.10、PyJWT 2.15.1、bcrypt 5.1.0、cryptography 51.0.1（Fernet）、httpx 0.29.0、python-multipart、psycopg 3 + psycopg-binary；pytest 为开发依赖。精确版本见 `backend/requirements*.txt`。
- 数据库：开发默认 SQLite `backend/data/yes.db`；ORM 使用通用类型，可经 `DATABASE_URL=postgresql+psycopg://...` 切 PostgreSQL，但**未在真实 PostgreSQL 实例完成集成测试**。
- 文件存储：数据库 `system_settings.storage_root`，默认 `./storage` 相对 `backend/` 解析为 `backend/storage`，固定子目录 `models/ covers/ tmp/`。
- 上传默认限制：模型文件 **20MB**、封面 **5MB**（均可在管理员「系统设置」中修改，保存立即生效）；超限上传返回 **413**。

## 3. 角色、账号与认证

### 3.1 角色与状态

- `player`：查看并下载自己获授权的模型，可浏览 / 领取公开模型。
- `author`：登记 / 更新 / 管理自己的模型，按 UUID 给玩家授权，可浏览 / 领取公开模型。
- `admin`：审批作者、管理全部模型与授权、用户 / 作者 / 模型 / 队列 / 通知管理、API Key、系统设置（含 OAuth 与存储），可执行作者操作。管理员只能由运维 CLI 创建或由现有管理员修改角色，公开注册不能指定 `admin`。
- `users.status`：`active` / `pending` / `disabled` / `deleted`；另有 `deleted_at` 表示管理员软删除。`disabled` 账号登录与已有 JWT 立即被拒绝；`pending` 作者需审批；`deleted` / `deleted_at` 不可登录。作者审批仍遵循 `auto_approve_authors`（默认 false → pending）。

### 3.2 本地密码登录（默认停用；仅 DEV_TEST_LOGIN_ENABLED=true 开发 / 测试模式）

- **默认 / 生产 `DEV_TEST_LOGIN_ENABLED=false`**：`POST /api/auth/login` 返回 403 `{code:"password_login_disabled"}`；`POST /api/auth/dev-login` 403 `dev_test_login_disabled`；`GET /api/auth/dev-login/options` 返回 `{enabled:false,accounts:[]}`；`POST /api/admin/users/{id}/reset-password` 同样 403；**登录页只渲染一个 Microsoft OAuth 登录入口（`#oauth-login-area`：首次登录身份 `#oauth-role` + `#microsoft-login-btn`）；旧的 `#login-form` / `#register-form` / 登录注册 tab / 用户名输入 / 密码输入 / “登录后台”按钮 / dev 测试按钮全部从 DOM 移除**；`POST /api/auth/register` 仍 410。OAuth 未启用时 `#oauth-login-unavailable` 只显示配置提示，绝不回退本地密码表单；后台保存 `microsoft_oauth_enabled=true` 且 Client ID / Tenant / Redirect URI 完整后 `GET /api/auth/microsoft/status` 返回 `{"enabled":true}`，前端显示可用 Microsoft 按钮。已有 `password_hash` 字段与数据保留、不影响现有数据，但密码不再能登录。
- **仅本地 / 测试 `DEV_TEST_LOGIN_ENABLED=true`**：**登录页只渲染 `#dev-login-area` 的 TestAdmin / TestAuthor / TestUser 三个快捷按钮 + 一行“仅本地 / 自动化测试”说明**；不渲染 Microsoft 按钮 / 角色选择 / 通用用户名密码表单 / 登录注册 tab。`POST /api/auth/login` 仍接受 `{username,password}` → `{access_token, token(同值兼容), token_type:"bearer", expires_in:604800, user}` 仅供旧自动化 / 种子账号接口兼容（前端不提供密码表单）；`GET /api/auth/dev-login/options` 返回 `enabled:true` + 三按钮信息，`POST /api/auth/dev-login` `{account:"admin"|"author"|"user"}`（也接受 `TestAdmin/TestAuthor/TestUser`）按需幂等种子测试账号并签发 JWT；开关 false 时全部拒绝。
- JWT：HS256，7 天有效，不强制刷新、无服务端吊销列表；每次请求重新校验账号状态（禁用 / 删除立即拒绝）。
- 密码 bcrypt 哈希；用户名去空白转小写、3–32 位 `[a-z0-9_.-]`；本地密码至少 8 字符且 UTF-8 ≤72 字节。普通密码登录错误统一 401；待审批 / 禁用 / 删除账号正确密码 403。
- `GET /api/auth/me`（Bearer）：返回 `id, username, display_name, bio, minecraft_uuid, minecraft_name, minecraft_verified, minecraft_uuid_suffix, verified_badge, role, status, created_at`。
- 旧公开手填 UUID 注册 `POST /api/auth/register` **已停用**，返回 `410 Gone`，不创建账号，不出现在 OpenAPI。
- CLI：`create-admin`、`reset-password`、`init-db` 仍保留为历史 / 运维兼容；但默认登录页不提供密码入口，CLI 创建的密码管理员也须微软 OAuth（建议用 `BOOTSTRAP_ADMIN_MINECRAFT_UUID`）或在显式开发测试模式登录。OAuth-only 账号 `password_hash` 是不可用的 `!oauth!...` 占位。

### 3.3 Microsoft OAuth 2.0 登录 / 注册（保持上一轮实现）

- 授权码流 + PKCE（`S256`），scope 固定 `XboxLive.signin`，不请求 `offline_access`，不保存 refresh token；不请求 secret 默认不附 `client_secret`。
- 发起 `/api/auth/microsoft/login?role=player|author`；固定回调 `/api/auth/microsoft/callback`；一次性 state（数据库只存 SHA-256，10 分钟 TTL，HttpOnly / SameSite=Lax Cookie）；PKCE verifier 仅存数据库；完整 Microsoft → Xbox Live → XSTS → Minecraft Services → profile 链。
- 成功后只以正版 UUID、玩家名、验证时间入库；下游 token 仅内存使用，不写库 / 日志 / 响应；返回路径不把 JWT 放 URL：一次性 HttpOnly 登录兑换码（120 秒，只存 SHA-256）+ `POST /api/auth/microsoft/exchange`。
- 已验证账号按 UUID 复用（重复 OAuth 登录不重复建号）；新账号 `username` 冲突追加 UUID 短后缀，不接管旧账号；新账号 `display_name=minecraft_name`（若冲突追加 UUID 短后缀），`bio=NULL`；每次登录刷新 `minecraft_name`（默认 display_name 跟随，用户自定义过则保留）；角色取首次发起值，已有账号角色不变；`BOOTSTRAP_ADMIN_MINECRAFT_UUID` 命中的 UUID 首次 / 再次 OAuth 登录自动成为 active admin（已删除 / 禁用账号不会被恢复）；作者遵循 `auto_approve_authors`；`minecraft_verified_at=NULL` 的历史手填账号不会被升级为已验证，默认密码登录已停用，仅开发测试模式可旧密码登录，且不能使用 `/models/mine` 或作为被授权玩家下载。
- 未关联预授权在 OAuth 创建 / 登录已验证账号时按 UUID 回填 `user_id`；本次同时把该 UUID 的未关联站内通知回填到账号。
- 已删除 / 禁用账号的 Microsoft 登录返回 `oauth_error=account_disabled`（前端有中文提示），不会绕过禁用状态。
- 错误码、XSTS XErr 映射、Secret Fernet 加密 / 掩码 / 不回显 / 不写日志、`GET /api/auth/microsoft/status` 只返回 `{enabled}` 等均保持上一轮实现不变。

### 3.4 本地 / 测试种子账号（仅本地 / 测试环境）

- 默认不自动创建（`SEED_TEST_ACCOUNTS=false`）；可用 `scripts/seed_test_accounts.py`、`python -m app.cli seed-test-accounts`，或设置 `SEED_TEST_ACCOUNTS=true` 在启动时幂等创建：
  - **TestAdmin**：`admin` / `YesAdmin#2026` / `role=admin` / 无 Minecraft UUID（保留现有默认测试管理员；seed 不覆盖已存在的 `admin`）
  - **TestAuthor**：`test_author` / `YesAuthor#2026` / `role=author` / 已验证测试 UUID `22222222-2222-4222-8222-222222222222`（active、minecraft_name=TestAuthor、display_name=TestAuthor）
  - **TestUser**：`test_player` / `YesPlayer#2026` / `role=player` / 已验证测试 UUID `11111111-1111-4111-8111-111111111111`（active、minecraft_name=TestPlayer、display_name=TestUser）
- `--reset-passwords` 只恢复 `test_author` / `test_player` 的固定测试密码、角色、active 状态与测试 UUID，不会改动现有 admin。`backend/data/yes.db` 已种子 `test_author` 与 `test_player`，原有 `admin` / 其他账号保留。
- 开发测试按钮 **TestAdmin / TestAuthor / TestUser** 仅在 `DEV_TEST_LOGIN_ENABLED=true` 时显示；**仅用于本地 / 测试环境；固定测试密码是公开的。生产部署必须删除这些账号并保持 `SEED_TEST_ACCOUNTS=false`、`DEV_TEST_LOGIN_ENABLED=false`。**

## 4. 系统设置（仅管理员）

- `GET /api/admin/settings`、`PUT/PATCH /api/admin/settings`：管理员 JWT；部分更新，未提交字段保持不变；未知字段（如 `database_url`）422。
- 读取响应字段：`auto_approve_authors, microsoft_oauth_enabled, microsoft_client_id, microsoft_tenant_id, microsoft_redirect_uri, microsoft_has_client_secret, microsoft_oauth_ready, storage_root, storage_root_effective, storage_available_bytes, storage_used_bytes, storage_legacy_file_count`，以及本次新增：
  - `max_model_upload_bytes`（生效值，未保存时取部署设置，默认 `20*1024*1024`）
  - `max_cover_upload_bytes`（生效值，默认 `5*1024*1024`）
  - `model_version_retention_mode`：`count`（默认）或 `days`
  - `model_version_retention_count`：默认 3
  - `model_version_retention_days`：默认 30
- 可写的新配置字段及校验：`max_model_upload_bytes` 1..2GiB、`max_cover_upload_bytes` 1..100MiB、`model_version_retention_mode` 只能是 `count|days`、`model_version_retention_count` 0..100、`model_version_retention_days` 0..3650；非法值 422。未提交时保持原值 / 默认值。
- 重复内容策略：`duplicate_sha256_block_upload`（bool，默认 `false`；GET 响应与 PUT/PATCH 均可读写，存 `system_settings`）。`false`：相同 SHA-256 未确认返回 409 警告提示，作者 `confirm_duplicate=true` 后可继续各自独立登记/更新；`true`：拒绝所有相同 SHA-256 上传（未确认与已确认均 409 `duplicate_sha256_blocked`）。
- 永不返回 OAuth Client Secret 明文或密文；Microsoft OAuth / 存储字段与规则保持上一轮实现不变。

### 4.1 Microsoft OAuth 配置（数据库 `system_settings`）

沿用上一轮：`microsoft_oauth_enabled` 默认 false；`microsoft_client_id` GUID 小写带连字符；`microsoft_tenant_id` 为 `consumers|organizations|common|租户GUID`；`microsoft_redirect_uri` 绝对地址、路径严格 `/api/auth/microsoft/callback`、仅 loopback 可 http 其他必须 https；可选 `microsoft_client_secret` 只写、Fernet 加密存 `microsoft_client_secret_encrypted`、`microsoft_clear_client_secret=true` 清除；保存立即生效；代码 / `.env` / `.env.example` 均无真实或默认凭据。

### 4.2 存储设置与迁移

保持上一轮实现不变：`storage_root` 默认 `./storage`（相对 `backend/`），保存规范化绝对路径；路径校验拒绝控制字符 / `..` / 根目录 / 系统关键目录 / 应用源码 / `.venv` 等；固定子目录 `models/ covers/ tmp/`；保存做可写探测。更改目录且已有上传模型时返回 `409 storage_migration_required`；`POST /api/admin/storage/migrate` 与 `scripts/migrate_storage.py` 复制 → 校验 SHA-256/大小 → 单事务更新 `local_path` 与 `storage_root`，失败回滚、保留旧配置与旧文件；成功后旧目录副本保留。`covers/` 这次开始用于封面业务；`tmp/` 仍为预留。

## 5. 模型、上传、封面、版本、授权、市场与通知

### 5.1 上传限制与文件校验（本次新增）

- **模型文件仅允许 `.ysm`**（大小写不敏感）；multipart 上传缺少 / 非法 `is_public` 返回 422。
- 上传先写 `models/<uuid32>.ysm.part` 流式接收并计算 SHA-256 / 大小，**检查 YSGP 文件头后再原子改名**；绝不在磁盘上使用作者原文件名，随机 32 位 hex 文件名。
  - 接受 YSGP v1 / v2：偏移 0 `YSGP` 魔数 + 4 字节大端 crypto version（1/2），至少 24 字节。
  - 接受 YSGP v3：UTF-8 BOM + `YSGP` 文本头，必须包含 `<format>N` 与 `<crypto>3`，NUL 后 4 字节小端 crypto version = 3，文件还需有 64 字节尾部校验 / 密钥区。
  - 伪装 ZIP / 文本 / 错误版本 / 仅改扩展名均返回 **422**；只做文件头 / 基础结构预检，不尝试解密、执行或反序列化模型。
- 超过 `max_model_upload_bytes` 返回 **413**；空文件 400；失败清理 `.part` 与数据库记录；上传文件名路径穿越（如 `../../evil.ysm`）也不会落盘到受控目录外。
- 外链 URL 模型无法在服务端强制校验后缀 / 文件头 / 实际大小；仍可在缺少哈希或大小时流式读取外链计算（上限使用模型上限，超限仍 422），客户端阶段再校验后缀 / 大小 / 哈希。
- 封面：每模型单张，允许 `jpg/jpeg/png/webp`，检查文件头魔数并与扩展名匹配（PNG/JPEG/WebP），保存到 `covers/<uuid>.<ext>`，默认最大 5MB（可配置，超限 413），空 400，非法 422。替换封面会删除旧文件，删除封面恢复占位图 `/admin/cover-placeholder.svg`。`GET /api/models/{id}/cover` 对公开且 active 的模型匿名可读，私有模型需所有者 / 管理员 Bearer；无封面返回 SVG 占位图。

### 5.2 模型字段与创建

- 字段：`name, description（简介，最长 5000 字符）, version（可填，缺省 / 空白保存为“未标注”）, is_public（必填：true 公开 / false 不公开）, cover_image_path（单张封面，NULL 为无图）, created_at, updated_at`。旧数据迁移后 `is_public=false`（不会因升级突然公开）、`version="未标注"`、`description=""`、`updated_at=created_at`。
- `POST /api/models`（author/admin，JSON）：`{name,url,description?,version?,is_public,sha256_hash?,file_size?}`；外链缺哈希或大小且服务器未禁用远程哈希时后端流式 GET（最多 5 重定向、仅 http/https、超时、大小上限）计算并校验；同时提供则跳过抓取；失败 / 不一致 422。
- `POST /api/models/upload`（author/admin，multipart）：`name,is_public,file` 必填，`description,version` 可选；服务端随机名、校验 `.ysm` 文件头、流式 SHA-256 / 大小，落盘当前 `storage_root/models/`。
- 公开模型进入 `/api/market/*`；不公开模型不进入市场，只能由作者 / 管理员按 UUID 授权（或 admin 操作）。

### 5.3 模型查询 / 更新 / 版本

- 管理列表 `GET /api/models`（author 仅自己的，admin 全部，按 id 倒序）：排除 `deleted/purged`，保留 `active/taken_down/pending_delete` 供管理；响应在旧字段外增加 `author_name, description, version, is_public, cover_image_path, cover_image_url, status, delete_after, purge_after, updated_at, authorization_count` 等（有效授权数）。
- `GET /api/models/{id}`（owner/admin）同样排除已删除 / 已清理。
- `PATCH /api/models/{id}`（owner/admin，JSON）：更新 `name, description, version, is_public` 元数据；提供 `url`（兼容 `download_url`）则更新外链并重新计算（或接受手动 `sha256_hash`+`file_size`）`sha256_hash,file_size,updated_at`，可切换为外链来源；`url` 未提供时不能单独更新哈希 / 大小（422）。仅元数据变化不新增版本；内容变化新增当前版本快照。
- 取消公开（`is_public true→false`）**必须**提供 `unpublish_authorization_action`：`keep` 保留已有授权 / `revoke` 撤销已有授权；缺省 422。撤销可配 `unpublish_revoke_mode=immediate|buffer`（默认 immediate，buffer 即 7 天缓冲）；通知受影响用户。
- `POST /api/models/{id}/file`（owner/admin，multipart）：重新上传 `.ysm` 文件；可选 `name,description,version,is_public,unpublish_authorization_action,unpublish_revoke_mode`；自动重算 `sha256_hash,file_size,updated_at`，可切换来源为上传；支持公开→不公开的选择校验；失败清理新文件与记录。
- 版本：每次内容更新（外链更新 / 重新上传 / URL↔上传切换）新增一条 `model_versions` 当前快照；旧版本 `is_current=false`。**版本记录永久保留**；旧版本文件按后台策略清理，只标记 `file_deleted_at`，记录仍可查：
  - `count` 模式：保留最近 `count` 个旧版本文件（默认 3；当前版本文件不计入）；
  - `days` 模式：保留最近 `days` 天内的旧版本文件（默认 30；0 表示不保留旧文件）；
  - 清理在每次内容更新后执行，也在定时清理 / 管理员手动清理时执行；URL 版本没有本地文件，只保留历史记录。
- `GET /api/models/{id}/versions`（owner/admin）：返回 `id,model_id,name,description,version,source_type,download_url,sha256_hash,file_size,is_public,is_current,file_available,file_deleted_at,created_at`，按 id 倒序。
- `GET /api/models/{id}/versions/{version_id}/download`（owner/admin）：已清理 / 缺失返回 404；外链旧版本 307 到其旧 URL；上传旧版本返回 `application/octet-stream` 附件。
- 失败清理：上传封面对应文件夹 / 模型文件；任何校验 / 存储失败不会留下 `.part` 或数据库记录；授权可见性以状态 + 时间判断，不等后台清理。

### 5.4 授权、取消授权与模型删除（软删除 / 7 天缓冲）

- `POST /api/models/{id}/authorizations`（owner/admin）：输入 `minecraft_uuid`（兼容 `player_uuid`），规范化；有效授权重复 409；被撤销的旧授权重新授予会复用同一行（保留唯一约束 / 审计）并恢复 active，产生 `authorization_granted` 通知；仅关联已验证账号的 `user_id`；未注册 UUID 可预授权，之后 OAuth 验证账号创建 / 登录时回填。
- `GET /api/models/{id}/authorizations`（owner/admin）：**默认只返回当前有效授权**（`status=active` 与未到期的 `pending_revoke`，按 `authorization_is_effective` 过滤）；`revoked` / 已过期 / 待清理历史行不再返回给授权管理弹窗；数据库历史记录保留，管理员用户授权历史 / 删除撤销队列 / 通知 / 审计仍可查看。
- `DELETE /api/models/{id}/authorizations/{aid}?mode=immediate|buffer`（owner/admin，默认 immediate）：
  - `immediate`：立即 `status=revoked`、`revoked_at=now`、`purge_after=now+7d`；立即从 `/mine`、lookup、下载失效；通知 `authorization_revoked`；
  - `buffer`：`status=pending_revoke`、`revoke_after=now+7d`、`purge_after=now+7d`；**缓冲期内仍有效**（`/mine`、lookup、下载仍可用）；通知 `authorization_revoke_scheduled`；再次撤销 409；只有有效撤销记录可再次 DELETE（已撤销返回 404）。
- `POST /api/models/{id}/authorizations/{aid}/cancel-revoke`（owner/admin）：仅 `pending_revoke` 且未到期可取消 → active，清空缓冲时间，通知 `authorization_revoke_cancelled`；过期 / 状态不符 409。
- 有效授权判定：`status=active`，或 `status=pending_revoke` 且 `revoke_after > now`。`pending_revoke` 到期后即使清理任务未跑，也已不被视为有效授权。
- `DELETE /api/models/{id}?mode=immediate|buffer`（owner/admin，默认 immediate）：**软删除，不立即物理删除**，状态标记 + 通知 + 7 天清理宽限。
  - `immediate`：`status=deleted`、`deleted_at=now`、`purge_after=now+7d`；所有有效授权立即 revoked；模型立即从管理可见列表 / `/mine` / 市场 / 下载消失（GET 返回 404）；通知 `model_deleted`；
  - `buffer`：`status=pending_delete`、`delete_after=now+7d`、`purge_after=now+7d`；缓冲期内原有有效授权仍可访问、`/mine` 仍可见，但市场隐藏且不可自助领取；通知 `model_delete_scheduled`；缓冲期内再次删除 409；`POST /api/models/{id}/cancel-delete` 可取消（未过期）→ status active，通知 `model_delete_cancelled`。
  - 清理：`status=deleted` 且 `purge_after<=now` 时删除模型上传文件（当前 + 所有版本 + 封面），版本记录永久保留（`file_deleted_at` 置位）；模型行保留为 `status=purged` + `purged_at` 墓碑，不删除审计 / 版本记录。缓冲到期由清理任务推进为 deleted 并清理。
  - `GET /api/models/{id}` 对 deleted/purged 返回 404；历史记录仍可由管理员队列 / 通知查询。
- 授权记录清理：`revoked` 且 `purge_after<=now` 时标记 `purged_at`（墓碑行保留供审计；不再可用于访问，重新授权复用该行）。缓冲到期撤销时 `purge_after` 重新设为到期后 7 天。
- 后台定时清理：应用 lifespan 启动 `cleanup_loop`，默认每 300 秒（`CLEANUP_INTERVAL_SECONDS` 可调，`CLEANUP_BACKGROUND_ENABLED=false` 可关）执行一次 `run_cleanup`；管理员也可 `POST /api/admin/cleanup/run` 手动触发。清理做：到期的缓冲撤销 / 缓冲删除、已删除模型文件清理、已撤销授权 purge 标记、旧版本文件保留策略。测试中通过把时间字段调到过去后调用清理接口验证。
- 通知类型：授权类 `authorization_granted / authorization_revoke_scheduled / authorization_revoked / authorization_revoke_cancelled`；模型类 `model_delete_scheduled / model_deleted / model_delete_cancelled / model_taken_down / model_restored / model_transferred / model_transferred_away` 等。

### 5.5 公开模型市场（新增）

- 仅 `is_public=true` 且 `status=active` 的模型进入市场；`pending_delete / taken_down / private / deleted / purged` 均不可见。
- `GET /api/market/models?q=&page=1&page_size=16&sort=updated|newest|name`（匿名可访问）：返回 `{items,total,page,page_size,pages}`；`q` 模糊搜索名称 / 简介 / 版本 / 作者显示名（大小写不敏感，转义 `% _`），`page_size` 默认 **16**、范围 1..50（可显式覆盖）；卡片字段 `id,name,description,version,author_name,cover_url,file_size,source_type,is_public,created_at,updated_at`。
- `GET /api/market/models/{id}`（匿名）：公开且 active 的详情；私有 / 已下架 / 不存在 404（不泄露）。**列表 / 详情永不返回 `download_url / local_path / sha256_hash / authorizations / authorized_users / user_id` 等敏感字段；外链 URL 只在领取 / 有效授权后由 `/api/models/mine` 等授权接口返回（安全自查已移除市场 `sha256_hash`）。**
- `POST /api/market/models/{id}/claim`（Bearer）：要求当前账号 **`minecraft_verified=true` 且有已验证的 `minecraft_uuid`**（未验证 403，未登录 401）；对公开 active 模型直接创建 / 复用当前 UUID 的授权（无需作者审批），返回 `{authorization, already_authorized}`；已 active 授权幂等返回 `already_authorized=true`；`pending_revoke` / `revoked` 旧行重新激活；私有 / 不存在 404；写 `authorization_granted` 通知。
- 取消公开选择见 5.3；保留的已有授权在模型变私有后仍然有效（`/mine` 与下载可用），只是不在市场展示。
- `GET /api/models/{id}/cover` 是市场封面来源；无封面用 `/admin/cover-placeholder.svg` 占位图。

### 5.6 站内通知（新增）

- 表 `notifications`：`id,user_id(player),player_uuid,type,title,message,model_id,authorization_id,created_at,read_at`。事件写入与业务同一事务；`user_id` 优先按已关联账号，未关联时按 UUID 记录，等 OAuth 验证账号绑定后可见；OAuth 登录时把该 UUID 未关联通知回填 `user_id`。
- 用户接口（Bearer）：
  - `GET /api/notifications?unread_only=&limit=1..100&offset=` → `{items,total,unread_count}`；字段 `id,type,title,message,model_id,authorization_id,created_at,read_at,is_read`；
  - `GET /api/notifications/unread-count` → `{unread_count}`；
  - `POST /api/notifications/{id}/read` → 标记已读（仅本人 / 本人已验证 UUID 的通知可见，否则 404）；
  - `POST /api/notifications/read-all` → `{updated}`。
- 触发事件：授权授予 / 自助领取、取消授权（立即 / 7 天缓冲开始 / 到期 / 取消）、删除模型（立即 / 缓冲开始 / 到期 / 取消）、取消公开时撤销授权（走同一授权通知）、管理员下架 / 恢复、转移作者。
- 列表查询对已验证账号同时匹配 `user_id` 与 `player_uuid`，因此预授权未关联账号时产生的通知登录后可见。

### 5.7 受控下载与查询

- `GET /api/models/mine`：任意已认证且 `minecraft_verified=true` 账号；仅有效授权 + 模型可访问（active / taken_down，或 pending_delete 未到期）；返回**仍保持阶段一精确字段** `id,name,source_type,download_url,sha256_hash,file_size` 数组，按 id 升序；不切换当前模型。
- `GET /api/models/{id}/download`：管理员 / 模型作者 / 已验证且有效授权玩家可下载；**公开模型也必须先自助领取 / 有效授权，仅登录不能下载**；模型 deleted/purged 404，pending_delete 已到期 / 授权已失效 403；上传返回附件 `application/octet-stream`，外链 307 到保存 URL；未登录 401、未授权 403、文件缺失 404。上传本体只随机命名存放在 `storage_root/models/`，不挂载为 Web 静态目录，只能经此接口（或管理员 / 作者旧版本下载接口）鉴权后读取。
- `GET /api/users/lookup/{minecraft_uuid}`：仅 `X-API-Key`；只返回**有效授权**且**模型未删除 / 未过期**的 `{id,name}`；缺少 / 错误 / 禁用 Key 401，UUID 非法 422；响应精确为 `{"uuid":"<canonical>","models":[{"id":1,"name":"..."}]}`，不返回下载地址 / 路径 / 哈希 / 作者 / 授权详情等敏感字段。**2026-12-30 清理**：原阶段三曾为 Paper 插件增加的 `include=version` 增量及其测试已随 Paper 路线删除回退，无其他调用方；当前 Forge `server-mod` 只调用普通 lookup，不请求 version。
- **Phase 3B 服务端模组专用接口（`backend/app/routers/server.py`，均仅 `X-API-Key`；不改旧 lookup / 客户端 / 网页 JWT）**：
  - `GET /api/server/lookup/{minecraft_uuid}`：只返回该 UUID 有效授权且模型可用的完整描述 `{id,name,version,source_type,file_size,sha256_hash,download_url,requires_api_key}`；私有模型对已授权 UUID 可用；未授权 / 其他玩家不返回；`Cache-Control: no-store`；上传模型 `download_url` 为相对站内受控地址 `/api/server/models/{id}/download?player_uuid=<canonical>`、`requires_api_key=true`；外链模型只在 API Key 鉴权且该 UUID 有效授权时返回原始 URL、`requires_api_key=false`（服务端模组直连外链不带平台 Key）；公开市场 / 旧 `/api/users/lookup` 均不出现外链 / 哈希 / 受控下载地址。
  - `GET /api/server/models/{model_id}/download?player_uuid={uuid}`：仅上传模型；API Key + 模型存在 / 可用 + 该 UUID 有效授权再次校验；无授权 / 过期 / 删除 / 不存在统一 404 不确认存在；缺失本地文件 404 不泄露路径；外链返回 409；成功返回文件字节、`X-Content-SHA256`、`Cache-Control: no-store`；日志不打印 Key。
- API Key、管理员作者审批接口（`/api/admin/users/{id}/approve|reject`）、`/api/admin/api-keys` 等上一轮接口保持兼容。

**安全自查基线（2026-12-29）**：作者接口全部经 `require_author_or_admin` + `_ensure_owner_or_admin` 校验模型 `author_id`（管理员放行）；普通玩家不能调用作者接口；全部 `/api/admin/*` 后端强制 `require_admin`（数据库重新查角色 / 状态）；`last_admin`、`author_has_models` 保护独立于确认；lookup 只接受随机生成的 `X-API-Key`（`ysm_` + 256bit，DB 仅 SHA-256 哈希，明文只创建时返回一次，不写日志 / 列表不回传）；测试账号为公开固定密码，仅本地 / 测试环境，生产必须改密码或关闭种子。

### 5.8 管理员新增管理接口（全部管理员 JWT）

- 用户 / 作者：
  - `GET /api/admin/users?role=&status=active|pending|disabled|deleted&q=&include_deleted=` → `AdminUserOut[]`：`id,username,minecraft_uuid,minecraft_name,minecraft_verified,role,status,created_at,deleted_at,model_count,total_model_count,authorized_models[{id,model_id,model_name,status,created_at,revoke_after}]`；默认排除软删除（`status=deleted` 或 `include_deleted=true` 可查）；
  - `PATCH /api/admin/users/{id}` `{role?,status?:active|disabled,minecraft_name?}`：修改角色 / 状态 / 玩家名；不能禁用 / 降级最后一个 active 管理员（409 `detail.code=last_admin`）；可处理作者审批（status active）；
  - `POST /api/admin/users/{id}/reset-password` `{new_password?}`：缺省生成一次临时强密码（`ResetPasswordOut{user_id,username,temporary_password}`，响应 `Cache-Control: no-store`，不写日志）；新密码 8..72 UTF-8 字节；旧密码立即失效；
  - `DELETE /api/admin/users/{id}`：**软删除**（`deleted_at=now,status=deleted`，行保留）；不能删除最后一个管理员（409 `last_admin`）；作者仍有 `active/pending_delete` 模型时 409 `author_has_models`（要求先转移或下架）；被删账号登录 / 令牌立即拒绝；
  - `POST /api/admin/users/{id}/restore`（管理员 JWT，无需删除确认，非破坏性、幂等）：恢复被软删除账号 → `deleted_at=NULL`、`status=active`，保留原用户名 / 角色 / UUID / 验证时间 / 授权 / 通知 / 已签发且仍为 active 的客户端令牌；返回 `AdminUserOut`。若该 UUID 已被另一个未删除账号占用 → 409 `detail.code=minecraft_uuid_conflict` 且不修改；若显示名已被另一个未删除账号占用 → 自动追加后缀保证唯一；不存在 → 404；未删除账号再次调用原样返回。
  - `GET /api/admin/users/{id}/authorizations`：该用户（按 `user_id` 或已验证 UUID）全部授权历史（含状态 / 缓冲时间）；
  - 兼容原有 `POST .../approve`、`POST .../reject`（拒绝待审批作者仍删除该 pending 行）。
- 模型：
  - `GET /api/admin/models?status=&is_public=&q=&page=&page_size=` → `{items,total,page,page_size,pages}` 的 `AdminModelOut`（ModelOut 字段 + `author_username,author_deleted,total_authorization_count` + 疑似重复 `duplicate_sha256,duplicate_warning,duplicate_count,duplicate_models[{id,name,author_display_name,author_verified_badge,is_public,created_at}]`）；默认排除 `purged`；
  - `GET /api/admin/models/{id}`：管理员详情（含 deleted / purged 墓碑）；`DELETE /api/admin/models/{id}?mode=` 同软删除；`POST .../cancel-delete`；
  - `POST /api/admin/models/{id}/transfer` `{author_id}`：目标必须是 active、未删除的 author 或 admin；写转移通知；
  - `POST /api/admin/models/{id}/takedown` `{revoke_authorizations?:bool=false, revoke_mode?:immediate|buffer}`：`status=taken_down`、`is_public=false`；下架后作者不能自行重新公开（PATCH 409 `model_taken_down`），可选立即 / 缓冲撤销全部有效授权；写 `model_taken_down` 通知；
  - `POST /api/admin/models/{id}/restore-takedown`：恢复为 active（仍保持不公开，需再次编辑公开状态）。
- 授权：`DELETE /api/admin/authorizations/{authorization_id}?mode=`（管理员可直接撤销任意模型授权）、`POST /api/admin/authorizations/{authorization_id}/cancel-revoke`。
- 队列 / 通知 / 清理：
  - `GET /api/admin/queues`：`pending_model_deletions, pending_authorization_revocations, awaiting_purge_models, awaiting_purge_authorizations, history`（每项 `kind,id,model_id,model_name,target,status,execute_after,purge_after,created_at,mode`；待执行项可按缓冲到期时间取消）；
  - `POST /api/admin/cleanup/run`：手动执行到期清理，返回 `{authorizations_revoked,models_deleted,models_purged,authorizations_purged,version_files_deleted}`；
  - `GET /api/admin/notifications?user_id=&type=&limit=1..500&offset=`：`{items,total}`，含 `username,player_uuid,user_id` 等通知记录。
- 管理员可继续使用 `PATCH /api/models/{id}`、`POST /api/models/{id}/file|cover` 编辑任意模型（`_ensure_owner_or_admin` 允许 admin）。

### 5.9 删除 / 撤销 / 物理清理的后端二次确认（本次新增）

- 前端所有删除类操作统一使用 `confirmDestructive` 确认弹窗：显示对象名称 / ID、授权数量、对象信息与影响范围；说明软删除还是立即执行、是否撤销授权、是否通知用户、文件何时清理。
  - 模型 / 授权删除提供“立即执行 / 7 天缓冲”单选；缓冲提示“进入 7 天待删除，期间可取消”。
  - 立即执行需勾选“我确认立即删除”；模型删除、账号删除、拒绝待审批作者、物理清理还需输入对象名称 / ID / 清理口令（`清理`）。
  - 取消按钮、右上角关闭、点击遮罩、Esc 都返回 `null`，handler 立即 return，不会发出删除 API 请求。
- 后端统一确认载荷 `ConfirmationRequest`（JSON body；`PATCH /api/models/{id}` 用嵌套 `confirmation`；`POST /api/models/{id}/file` 用同名 multipart Form 字段 `confirm, confirm_text, acknowledge_immediate`）：
  - `confirm: bool`（必须 true）、`confirm_text?: string`（对象名称 / ID / 清理口令）、`acknowledge_immediate: bool`（立即执行 / 立即撤销 / 物理清理时必须 true）。
  - 错误统一 422 + `detail.code`：`confirmation_required`（缺确认或 `confirm=false`）、`confirmation_text_mismatch`（名称 / ID / 口令不匹配）、`confirmation_immediate_required`（未勾选立即确认）。后端校验在业务处理前执行，缺确认不会产生任何数据变更。
- 必填规则（全部写接口重新校验，不能只靠前端隐藏按钮）：

| 接口 | 后端确认要求 |
| --- | --- |
| `DELETE /api/models/{id}?mode=immediate|buffer`、`DELETE /api/admin/models/{id}?mode=` | `confirm=true` + `confirm_text` 为模型名称或模型 ID；`mode=immediate` 需 `acknowledge_immediate=true`；buffer 仅建 `pending_delete`、不立即物理删除 |
| `DELETE /api/models/{id}/authorizations/{aid}?mode=`、`DELETE /api/admin/authorizations/{aid}?mode=` | `confirm=true`；立即撤销需 `acknowledge_immediate=true`；buffer 进入 7 天待撤销 |
| `DELETE /api/models/{id}/cover` | `confirm=true` + `acknowledge_immediate=true`（物理删除封面文件） |
| `DELETE /api/admin/users/{id}` | `confirm=true` + `acknowledge_immediate=true` + `confirm_text` 为用户名 / Minecraft 名称 / 用户 ID；保留 `last_admin` 与 `author_has_models` 409 保护 |
| `POST /api/admin/users/{id}/reject` | 同上（永久删除待审批作者行；仅 pending 作者可拒绝，否则仍是 409） |
| `POST /api/admin/cleanup/run` | `confirm=true` + `acknowledge_immediate=true` + `confirm_text` 为 `清理` / `立即清理` / `cleanup`（大小写不敏感） |
| `POST /api/admin/models/{id}/takedown` | `confirm=true` + `confirm_text` 为模型名称 / 模型 ID；当 `revoke_authorizations=true` 且 `revoke_mode=immediate` 时需 `acknowledge_immediate=true` |
| `PATCH /api/models/{id}` 或 `POST /api/models/{id}/file` 中公开→不公开且 `unpublish_authorization_action=revoke` | 额外要求 `confirmation` / 同名 Form 字段：`confirm=true` + `confirm_text` 为模型名称 / 模型 ID；`unpublish_revoke_mode=immediate` 需 `acknowledge_immediate=true`；选 keep 无需确认 |

- 后端独立权限与保护始终保留：非所有者作者 / 非管理员删除返回 403；`last_admin`（最后一个 active 管理员不可删除 / 禁用 / 降级）、`author_has_models`（作者未处理模型需先转移或下架）均为 409；即使提交完整确认也不能绕过。删除成功仅表示状态写入 / 进入缓冲，文件物理清理由到期清理处理。

### 5.10 账号资料 / 正版标识与强制 OAuth（2026-12-29 增量）

- `users` 新增 `display_name`（平台展示昵称，非空，迁移回填 `COALESCE(NULLIF(minecraft_name,''), username)`；默认取 OAuth minecraft_name）与 `bio`（作者简介，可空）；新增部分唯一索引 `uq_users_display_name_active(display_name) WHERE deleted_at IS NULL`。旧 `password_hash` / `username` 字段保留以兼容数据，不再作为默认登录入口。
- `GET /api/profile`（Bearer）：当前用户自己的 `UserOut`；`PATCH /api/profile` 仅接受 `{display_name?: str, bio?: str|null}`（`extra="forbid"`，不能传 `user_id / id / minecraft_uuid / minecraft_name / role`）。
  - `display_name`：2–32 字符，只允许中英文 / 数字 / 空格 / `_ . - ·`，拒绝换行 / 制表符 / 控制字符；拒绝 `管理员 / 官方 / 客服 / 系统 / admin / official / moderator / support` 等保留词 / 敏感冒用词（422）；大小写不敏感唯一（与未删除账号比较；重复 409 `display_name_taken`）。
  - `bio`：仅作者 / 管理员可写（普通玩家 403），最多 1000 字符，可空（空串 → NULL），拒绝非法控制字符，公开模型详情显示作者 bio。
  - 管理员 `PATCH /api/admin/users/{id}` 改为可修改 `display_name`（同校验 / 唯一性），**不再接受 `minecraft_name`**（extra forbid 422）；`minecraft_name` 仅由 OAuth 同步。
- 正版标识：`User.minecraft_uuid_suffix = 验证后的 UUID 去连字符后 6 位`；`verified_badge = minecraft_name + " · " + suffix`；`UserOut / AdminUserOut / MarketModelOut / ModelOut` 返回对应字段（市场列表 / 详情字段为 `author_display_name / author_verified_badge / author_bio`）。前端在市场卡片 / 详情、模型卡片、管理员用户 / 作者列表与账号管理页同时显示 display_name 与 `正版验证 <verified_badge>`。
- `BOOTSTRAP_ADMIN_MINECRAFT_UUID`：配置的 UUID（规范化后）首次 / 再次 Microsoft OAuth 登录时把未删除 / 未禁用账号提升为 `role=admin, status=active`；新账号即使请求 player 也直接建为 admin。后续管理员可通过 `PATCH /api/admin/users/{id}` 修改角色添加 / 移除管理员，最后 active 管理员保护仍为 409 `last_admin`。
- 默认 / 生产 `DEV_TEST_LOGIN_ENABLED=false` 强制 Microsoft OAuth（见 3.2）；本地 / 测试 true 的 dev-login 与密码登录界面隔离。`SEED_TEST_ACCOUNTS` 与 `DEV_TEST_LOGIN_ENABLED` 均为本地测试用途。

### 5.11 公开作者资料与作者名链接（2026-12-29 后续补丁）

- `GET /api/authors/{author_id}`（公开，无需登录）：返回 `PublicAuthorOut{id, display_name, minecraft_name, verified_badge, minecraft_verified, bio, models: MarketModelOut[]}`。仅当账号 `status=active`、`deleted_at IS NULL` 且 `role in (author, admin)` 时可用，否则统一 404；`models` 只查询 `Model.author_id=id AND Model.is_public=true AND Model.status='active'`，按更新时间倒序。不返回完整 `minecraft_uuid`、`username`、`email`、`password_hash`、`download_url`、`local_path`、`sha256_hash`、授权用户或私有模型。`MarketModelOut` 增加 `author_id`（模型作者 ID，用于作者名链接）。
- 静态 SPA 路由 `GET /authors/{author_id}` 返回同一 `index.html`；前端启动检测 `/authors/(\d+)/?`，渲染 `#public-screen` 公开作者资料页：display_name、正版验证标识、bio（空则占位）、公开模型卡片（封面 / 模型名 / 版本 / 大小 / 更新时间 / 简介），卡片点击进入公开模型详情（同页，展示作者链接 / bio / 模型字段，无下载地址 / SHA-256），可返回作者资料页；不展示完整 UUID 或敏感字段。
- 作者名链接：模型管理卡片 / 公开市场卡片 / 市场详情 / 我的授权卡片 / 管理员作者列表（active）/ 公开作者页模型详情中的作者名使用 `<a class="author-link" href="/authors/{author_id}">`，hover / focus 有颜色 / 下划 / 背景反馈；点击走 `/authors/{id}` 公开页；`onViewClick` 对 `a.author-link` 直接放行，避免被市场卡片 data-action 拦截。
- 我的授权：新增 `GET /api/models/mine/cards`（与 `/mine` 相同验证与有效授权筛选，返回 `AuthorizedModelCardOut` = 原精确字段 + `author_id / author_display_name / author_verified_badge`）；旧 `GET /api/models/mine` 精确字段契约不变。
- 修改 display_name / bio 后公开作者页与市场卡 / 详情 / 模型作者字段 / 我的授权卡片读取数据库最新值；正版验证标识仍为 `minecraft_name · UUID 后 6 位`，不随 display_name 变化。

### 5.12 手动 UUID 授权 / 作者玩家能力 / 领取状态 / 正版头像（2026-12-29 第五轮增量）

- **手动 UUID 授权**：`POST /api/models/{model_id}/authorizations`（所有者 / admin，`ManagerUser`）请求 `{minecraft_uuid}` 校验 UUID 并兼容无连字符 / 大小写规范化（`AuthorizationCreate` 既有行为）；不要求 UUID 对应平台账号。`Authorization` 新增 `source`（`manual_uuid` / `self_claim`，默认 / 旧行迁移 `manual_uuid`）与 `is_linked_user` 属性（`user_id is not None`，仅显示绑定是 / 否）；`AuthorizationOut` 增加 `source / is_linked_user`。新建手动授权 / 重新授予已撤销行时写 `source="manual_uuid"`；自助领取写 `source="self_claim"`。重复有效授权 409 且不新增行；撤销 / 缓冲 / 取消沿用 5.4 与 5.9。`GET /api/users/lookup/{uuid}` 仍按 `player_uuid` 查询有效授权，未注册 UUID 也能查到。没有购买 / 订单 / 支付 / 价格 / 抽成接口或 UI。
- **作者玩家能力**：`GET /api/models/mine`、`GET /api/models/mine/cards`、`POST /api/market/models/{id}/claim` 对已通过 OAuth 验证的 author 同样适用（`CurrentUser` 只要求 active + verified；作者 / 管理员 / 玩家均可作为玩家）。`require_author_or_admin` 仍只允许 author/admin 调用作者模型接口，player 403。前端作者侧栏由 `navItems()` 的 `group` 分两组：玩家中心（模型市场 / 我的授权 / 消息通知）与作者工作台（我的模型 / 账号管理）；`buildNav()` 渲染多个 `.nav-label`。
- **公开市场领取状态**：`MarketModelOut.is_authorized: bool = false`。`GET /api/market/models` 与 `/api/market/models/{id}` 接受 `OptionalUser`（有效 Bearer 才参与；匿名 / 无效 / 未验证 UUID = false），按当前已验证 `minecraft_uuid` 的 `player_uuid` 查询有效授权（active 或未到期 pending_revoke）；列表与详情设置 `Cache-Control: no-store`；前端 `loadMarket` / `loadMarketDetail` 默认携带 Bearer。已授权：市场卡片显示“已领取”徽标，详情按钮 disabled 文案“已领取”；未授权：保持“自助领取授权”。`POST /claim` 保持幂等：已有效授权（含 pending_revoke）返回 200 `already_authorized:true`，不新增授权行且不重置 pending_revoke 撤销计划；`ClaimResultOut.authorization` 含 source / is_linked_user。
- **正版头像**：`Settings` 新增 `avatar_primary_url_template`（默认 `https://minotar.net/helm/{uuid}/64.png`）、`avatar_fallback_url_template`（默认 `https://crafatar.com/avatars/{uuid}?size=64&overlay`）、`avatar_cache_ttl_seconds=21600`、`avatar_failure_ttl_seconds=60`、`avatar_timeout_seconds=2.5`（env `AVATAR_PRIMARY_URL_TEMPLATE` 等）。新增 `GET /api/avatars/{user_id}`：仅未删除且 `minecraft_verified` 的账号，使用规范 `minecraft_uuid` 请求主服务，失败切回退；成功缓存 bytes + media_type，失败短时缓存；两次都失败 404，不抛 500；不请求微软头像，不向 API 暴露完整 UUID。`User.avatar_url="/api/avatars/{id}"`（未验证 / 已删除为 None）；`UserOut / AdminUserOut / PublicAuthorOut.avatar_url`、`MarketModelOut / ModelOut.author_avatar_url` 返回。前端 `avatarInnerHtml()` / `avatarHtml()` 渲染 `<img data-avatar-img>` + `.avatar-letter`（初始 hidden）；document capture `error` 删除失败 img 并显示字母；顶部账号区、个人资料、公开作者页、管理员用户 / 作者列表和待审批作者均使用；头像失败回退占位不报 JS 错误。

## 6. 数据库实际结构

| 表 | 字段与约束 |
| --- | --- |
| `users` | `id, username(unique), password_hash, minecraft_uuid, minecraft_name, minecraft_verified_at, role, status, created_at, deleted_at, display_name, bio`；状态可为 `active/pending/disabled/deleted`；部分唯一索引 **`uq_users_minecraft_uuid_active(minecraft_uuid) WHERE deleted_at IS NULL`**（2026-12-30 修复：仅未软删除记录占用 UUID；旧 `uq_users_verified_minecraft_uuid` 已由迁移移除）、`uq_users_display_name_active(display_name) WHERE deleted_at IS NULL`；`display_name` 非空，`bio` 可空。`minecraft_uuid` 列本身无全局 UNIQUE 约束（普通索引 `ix_users_minecraft_uuid` 保留用于查询） |
| `models` | `id, author_id(FK users RESTRICT), name, source_type(url/upload), download_url, local_path, sha256_hash, file_size, created_at, updated_at, description, version, is_public, cover_image_path, status, delete_after, deleted_at, purge_after, purged_at, deleted_by_id, delete_reason`；`status`：`active/taken_down/pending_delete/deleted/purged`；`local_path` 为相对 `storage_root` 的 `models/<32hex>.ysm`，封面为 `covers/<uuid>.<ext>`；旧版 `local_path` 裸文件名迁移前兼容 |
| `authorizations` | `id, model_id(FK CASCADE), player_uuid, user_id(FK SET NULL), source(manual_uuid/self_claim), created_at, status(active/pending_revoke/revoked), revoke_after, revoked_at, purge_after, purged_at, revoked_by_id`；唯一 `(model_id,player_uuid)`；`player_uuid` 不要求对应 users 行；撤销 / 清理保留墓碑行 |
| `system_settings` | `key(PK), value`；默认键：`auto_approve_authors, microsoft_oauth_enabled, microsoft_client_id, microsoft_tenant_id, microsoft_redirect_uri, microsoft_client_secret_encrypted, storage_root`；增量键（管理员保存后出现）：`max_model_upload_bytes, max_cover_upload_bytes, model_version_retention_mode, model_version_retention_count, model_version_retention_days` |
| `api_keys` | 同上一轮：`id, name, key_hash(unique), prefix, enabled, created_at`，无明文列 |
| `client_tokens`（阶段二修订新增） | `id, user_id(FK users CASCADE), minecraft_uuid, label, token_hash(unique), prefix, status(active/revoked), created_at, last_used_at, revoked_at, revoked_by_id`；只存 SHA-256 哈希不存明文；`init_database()` 幂等建表（`create_all`），不动旧表 |
| `oauth_states` | 同上一轮：`state_hash(PK), code_verifier, role, client_id, tenant_id, redirect_uri, created_at, expires_at` |
| `oauth_login_codes` | 同上一轮：`code_hash(PK), user_id(FK CASCADE), created_at, expires_at` |
| `model_versions`（新增） | `id, model_id(FK models CASCADE), name, description, version, source_type, download_url, local_path, sha256_hash, file_size, is_public, cover_image_path, is_current, file_deleted_at, created_at`；每次创建 / 内容更新记录快照，版本记录永不删除 |
| `notifications`（新增） | `id, user_id(FK users SET NULL), player_uuid, type, title, message, model_id, authorization_id, created_at, read_at` |

- `init_database()` 保持幂等：`create_all` + 对旧 `users` 增量加 `minecraft_name / minecraft_verified_at / deleted_at / display_name / bio`，回填 display_name 并创建唯一索引；对旧 `models` 加增量列并回填 `updated_at=created_at, description='', version='未标注', is_public=false, status='active'`；对旧 `authorizations` 加状态 / 缓冲列与 `source`（回填 `manual_uuid`），并回填 `status='active'`；创建新表；显式补索引；为每个还没有版本记录的模型插入一条 `is_current=true` 当前版本快照。旧数据一行不删，Microsoft OAuth / 存储配置不变。
- 独立迁移脚本 `backend/scripts/migrate_phase2.py`（可重复，支持 `--database-url`、`--cleanup`）：调用同一 `init_database` 并打印用户 / 模型 / 授权 / 版本 / 通知数量；不删数据。`scripts/migrate_storage.py` 继续用于存储目录迁移（本次仅过滤掉 deleted/purged 模型）。
- 自动清理过期 OAuth state / 登录兑换码（发起登录时）。

## 7. Web 管理后台实际页面

- 登录页严格条件渲染：**生产 / 默认只有 Microsoft OAuth 单入口**（首次登录身份选择 + 可点击 Microsoft 登录按钮；无登录 / 注册 tab、无登录表单、无用户名 / 密码 / 登录后台按钮、无 dev 按钮；未配置 OAuth 时只显示配置提示、绝不回退本地密码表单）。仅 `DEV_TEST_LOGIN_ENABLED=true` 时只显示 TestAdmin / TestAuthor / TestUser 三个快捷按钮与一行“仅本地 / 自动化测试”说明，不显示 Microsoft 按钮或通用密码表单；文案统一为“登录”。顶部用户名 / 头像不绑定账号管理点击（账号管理只从侧栏进入）。
- 侧栏 / 导航：
  - 管理员：模型管理、公开市场、作者管理、用户管理、删除 / 撤销队列、通知记录、API Key、系统设置、**账号管理**；
  - 作者：模型市场、我的模型、消息通知、**账号管理**；
  - 玩家：模型市场、我的授权、消息通知（含未读徽标）、**账号管理**。
- 模型管理（作者 / 管理员）：模型卡片显示封面（私有封面用带 Bearer 的 blob 加载）、名称、作者、来源、版本、公开状态、状态（正常 / 已下架 / 删除缓冲）、大小、授权数、登记 / 更新时间、SHA-256；操作有更新模型、版本记录、授权管理、删除（弹窗选择立即执行 / 7 天缓冲）、取消删除缓冲；管理员额外有下架（选择保留 / 立即撤销 / 缓冲撤销授权）、恢复下架、转移作者。
- 登记模型弹窗：名称、简介、版本（可空→未标注）、公开 / 不公开**必选**、来源外链 / 上传（`.ysm`，提示默认 20MB）、可选封面（jpg/png/webp，提示默认 5MB）。
- 更新模型弹窗：名称、简介、版本、公开状态；内容更新可选“仅元数据 / 更新为外链（可填 SHA/size）/ 重新上传 .ysm”；取消公开时选择保留已有授权或撤销已有授权（立即 / 7 天缓冲）；可替换或移除封面。
- 版本记录弹窗：当前 / 历史版本、版本标签、日期、大小、来源、简介、SHA-256、文件是否已被清理；可用下载旧版本（上传版）或打开旧外链。
- 授权管理弹窗：按 UUID 授予、状态徽标、撤销（立即 / 7 天缓冲）、取消撤销缓冲、到期时间。
- 公开市场：`.market-search-form` 搜索输入 / 排序下拉 / 搜索按钮统一深色 .field 风格（46px 高、12px 圆角、边框 / 背景 / 14px 左右内边距 / 14px 字体 / 占位符颜色一致，标签同顶、底部对齐），`.market-search-hint` 独立一行且 14px 间距不与输入框重叠，窄屏换行；卡片显示 `display_name` 与 `正版验证 verified_badge`；详情显示作者 display_name / 正版验证标识 / 作者 bio，不展示 SHA-256 / 下载地址（授权后从我的授权获取）。
- 消息通知：未读 / 已读列表、标为已读、全部已读、刷新；卡片 / 列表点击可查看详情。
- 作者管理：待审批申请通过 / 拒绝；全部作者表含 display_name、@username、minecraft_name、UUID、正版验证徽标、状态、已上传模型数量、修改（显示名 / 角色 / 状态；minecraft_name 只读）、禁用 / 启用、删除（软删除，受未处理模型保护）。
- 用户管理：display_name、@username、minecraft_name、UUID、正版验证徽标、已授权模型列表（逐条取消授权 / 取消撤销缓冲）、禁用 / 启用、修改（显示名 / 角色 / 状态；UUID / minecraft_name 只读）、软删除；**2026-12-30 修复**：页面加载 `/api/admin/users?include_deleted=true`，已软删除账号也列出（状态“已软删除（可恢复）”，仅显示「恢复账号」按钮），恢复后回到默认用户列表；重置密码仅 `DEV_TEST_LOGIN_ENABLED=true` 本地开发模式显示，生产不提供。
- 删除 / 撤销队列：待执行模型删除、待执行授权撤销（可取消）、等待清理的已删除模型 / 已撤销授权、历史、手动“立即执行到期清理”。
- 管理员通知记录：时间、接收用户 / UUID、类型、标题与内容、已读 / 未读。
- 系统设置：保留作者审批、Microsoft OAuth 配置组、存储设置；新增“上传限制与版本保留”组（模型最大 MB、封面最大 MB、保留策略 count/days、旧版本数量、旧版本天数，保存后立即生效）。
- 玩家我的授权：卡片保留认证字段；可下载当前版本（上传走 Bearer blob 下载，外链打开原始 URL）。
- 模型卡片底部 `.card-actions` 使用 `flex-wrap:wrap` + gap / padding，管理员多按钮（更新 / 版本 / 授权 / 下架或恢复 / 转移 / 删除）在卡片宽度内自动多行、不溢出、不重叠；删除保持危险样式。`model-grid` / `market-grid` 使用 `minmax(min(..., 100%), 1fr)`，≤640px 单列；表格操作列、作者申请、我的授权、版本行、通知行同样允许换行；长文本 `overflow-wrap:anywhere`，页面在 1440→360px 宽度无横向溢出（表格仅 `.table-wrap` 内部滚动）。
- 所有删除 / 撤销 / 物理清理统一使用 `confirmDestructive` 二次确认弹窗（对象名称 / ID、授权数量、影响范围；立即确认勾选 + 对象名称 / 清理口令输入；7 天缓冲提示；取消关闭不发请求）。见 5.9。
- 账号管理个人资料页（所有角色侧栏入口）：只读显示 display_name、minecraft_name、UUID 验证状态、角色；可修改自己的 display_name，作者 / 管理员可编辑 bio；保存后顶部显示名、市场卡片 / 详情、模型作者信息、管理员用户 / 作者列表同步；minecraft_uuid / minecraft_name / 角色只读。
- 登记模型弹窗：文本域背景 / 边框 / 字体 / 占位符 / 内边距 / focus 统一；封面选择使用 `.file-pick-btn` 深色自定义按钮 + `.file-pick-name` 初始“未选择文件”，选中后显示文件名；编辑模型封面同样处理。

- 公开作者资料页 `/authors/{id}`：匿名可访问；显示 display_name / 正版验证标识 / bio / 公开模型卡片 / 空状态；只展示公开且 active 模型；禁用 / 删除 / 待审批 / 非作者 404；不含完整 UUID、下载地址、哈希、私有模型；模型卡片点击可进入公开详情并返回。模型管理 / 市场卡片 / 详情 / 我的授权 / 作者列表中的作者名均为 `.author-link` 可点击链接并带 hover 反馈。
- 作者授权管理：弹窗明确“手动填写 Minecraft UUID 授权”+ 按钮“手动授权”；授权列表显示 `player_uuid`、来源（`手动 UUID 授权` / `自助领取`）、`已绑定平台账号：是/否`、状态与撤销 / 取消撤销按钮（保留二次确认）。
- 作者侧栏：玩家中心（模型市场 / 我的授权 / 消息通知）+ 作者工作台（我的模型 / 账号管理）两组；模型管理 / 市场 / 详情 / 我的授权作者名可点击（见 5.11）。
- 公开市场领取：列表 / 详情使用 `is_authorized`；已授权按钮置灰“已领取”不可点击，未授权“自助领取授权”调用原幂等 claim；市场请求不跨用户缓存。
- 正版头像：顶部账号区（`#user-avatar`）、账号管理个人资料页、公开作者页、管理员用户 / 作者列表与待审批作者显示 `/api/avatars/{id}` 代理头像（来源 `minecraft_uuid`，主 Minotar / 回退 Crafatar / 短时缓存）；加载失败自动回退字母占位；不显示完整 UUID，不请求微软头像。
## 8. 非功能与已知限制

- 外部提供方端点固定官方 HTTPS；Secret、token、授权码、PKCE verifier、state 原文不写日志；OAuth / JWT 存储位置与限制同上一轮。
- 本次模型文件预检只校验 YSGP 文件头 / 基础结构，不验证内部加密完整性 / 摘要，也不解密或执行；恶意 YSM 文件可能通过头部检查，真正解密 / 渲染风险在客户端阶段处理。
- 外链模型不代理内容；外链 URL 的后缀 / 文件头 / 实际大小 / 哈希校验留待客户端阶段；外链自动哈希仍存在 SSRF 面（`REMOTE_HASH_ENABLED=false` 可关闭并要求手动哈希+大小，无内网地址封禁）。
- 上传没有 MIME / 扩展名白名单（模型已限制 `.ysm` + YSGP 头；封面限制 jpg/png/webp + 文件头魔数，但不重新编码 / 解压验证图片像素）；下载强制 `application/octet-stream`。
- 存储迁移同步执行；仅覆盖 DB 中 `source_type=upload` 且未软删除的模型；未登记孤立旧文件不自动搬家 / 删除；成功保留旧副本暂时占双份空间；`covers/` 已用于封面；`tmp/` 仍预留。
- 7 天缓冲 / 清理时间窗口当前为常量（`BUFFER_DAYS=7`、`PURGE_DAYS=7`），未做成后台配置项；清理间隔默认 300 秒，应用停机期间不会自动执行，重启后或管理员手动触发时补齐；测试通过调时间 + 手动接口验证。
- 软删除 / 撤销为墓碑保留：`purged_at` 后仍保留模型 / 授权 / 版本审计行，不物理删库表行；模型文件 / 封面 / 旧版本文件在清理时物理删除。
- PostgreSQL 未实机集成测试；JWT 无服务端吊销列表（轮换 SECRET_KEY 可使全部失效，禁用 / 删除账号的令牌每次请求重查账号状态即 403/401）；`SECRET_KEY` 变更后原 OAuth Secret 密文无法解密需后台重填。
- 通知仅站内，不发送邮件 / 短信 / Webhook。
- **阶段二客户端限制**：`client-mod` 不启动真实图形客户端做自动化（本机无正版启动会话 / 无头 OpenGL 环境），游戏内命令交互、动作栏进度与 YSM 实际列表加载需按 `client-mod/MANUAL_ACCEPTANCE.md` 在装有 YSM 的客户端手动验收；目录自动探测面向 YSM 2.2.1+（2.x 最新线）与 3.x 快照，更老版本不识别子目录；冷却与隔离目录以**当前游戏玩家（启动器账号）UUID** 为准，令牌必须与该 UUID 匹配（否则 403“该令牌属于其他正版账号”）；独立客户端令牌无自动过期（可随时在网页撤销 / 重新生成），客户端令牌明文存本机 `ysm-platform/sessions/<uuid>.json`（平台库只存哈希），`/ysmplatform logout` 只删本地令牌文件；单线程顺序下载、无断点续传；仅做 YSGP 文件头预检，不解密 / 不执行 / 不反序列化模型；不自动切换模型、不做广播、不碰 YSM 协议。
- **阶段三 Forge 服务端模组限制（Phase 3A，当前）**：`server-mod/` 仅支持 Forge 1.20.1 专用服务器（非专用 / 物理客户端上加载会禁用全部功能）；仅正版在线服务器（`online-mode=true`，服务端 UUID 可信），`require_online_mode=true` 且服务端离线时明确警告并拒绝全部自动查询 / 管理员查询 / 探测，不伪造 UUID（测试环境可显式关闭检查，会警告不推荐）；不做代理转发 UUID 特殊支持（使用服务端 `ServerPlayer#getUUID()` 实际会话 UUID，代理场景未验证）。**基线构建 / 冒烟为 Forge 1.20.1-47.3.0 + JDK 17；Forge 47.4.x 未验证（仅兼容说明 / 可选验证）**。无真实正版玩家图形客户端进服 / 真实后端 API Key 探测实机验证（`PlayerLoggedInEvent` / 异步 / OP 摘要 / HTTP 状态由 39 项单元测试覆盖；真实 Forge 冒烟仅默认空配置 + RCON 管理员命令）；YSM 2.6.5 原生同步 / issue #444 / 多客户端可见性待真实环境手动验收。Phase 3A **不做**服务端模型下载 / 放置、不执行 `/ysm` 指令、不自动切模、不改 `client-mod/`、不注册自定义通道 / payload、不伪造 YSM 协议、不做 DRM / 强控；后续可选服务端模型准备（默认关闭、需后端受控下载接口与服主显式确认写 `custom/` 风险、不自动 `/ysm auth`、`/ysm model reload` 仅未来显式配置且默认关闭）与自有通道通知本阶段均不实现。API Key 仅存服务端 `config/ysm_platform_server.toml` 与 `X-API-Key` 请求头，日志 / 命令 / 状态 / 异常脱敏。真实 Microsoft OAuth 与真实 Forge + YSM 图形客户端手动验收仍按阶段二清单。

- **阶段三 Phase 3B 更新（当前，取代上一条 Phase 3A“不做服务端模型下载 / 不执行 YSM”的范围）**：`server-mod/` 0.2.0 自动下载校验放置平台模型到 `config/yes_steve_model/auth/ysm-platform/platform-<平台模型id>.ysm`；自动以服务端控制台权限执行 YSM 2.6.5 原生 `ysm auth <在线玩家名> add|remove "<YSM模型ID>"` 与合并 `ysm model reload`（模型 ID 为相对 auth 根目录路径含 `.ysm`，必须加引号；`<targets>` 是玩家名不是 UUID；新文件先重载完成后授权）；`auto_download_models / auto_auth_enabled / auto_reload_enabled` 默认开启、`keep_unreferenced_models` 默认 false（可保留无引用平台文件）；只操作平台清单记录的模型文件 / 授权，不覆盖不删除服主文件 / 授权；更新自动替换刷新、撤销 / 删除自动 remove + 无引用清理；`/ysmplatform lookup|sync|rescan|status|reload`；后端新增 `/api/server/lookup` + 受控下载（仅 API Key）。仍不伪造 YSM 协议 / 数据包、不注册自定义频道、不改 `client-mod/`、不自动切模、不做 DRM / 支付；YSM 原生客户端同步与 issue #444 待真实多客户端环境验收（见第 19 节与 `STAGE3_RESEARCH.md`）。

## 9. 路线图与阶段边界（阶段一、二完成；Paper 插件路线已删除；阶段三 Forge 1.20.1 服务端模组 Phase 3B 已完成）

- **阶段一（后端 / Web 后台，已完成）**：Microsoft OAuth（强制正版）、公开市场、作者 / 管理员后台、手动 UUID 授权、头像、存储迁移、API Key 查询等；保持兼容。
- **阶段二（Forge 1.20.1 仅客户端基础，2026-12-29 已完成，实际状态见第 11、13、14 节）**：已实现登录 / 令牌、进入世界按已验证 UUID 冷却同步、拉取 `/models/mine`、动态探测 YSM 模型目录、逐玩家隔离目录、下载进度、临时下载成功后校验再替换、本地只留当前生效版、明确完成提示（只提示，不自动执行任何 YSM 指令、不自动重载、不自动切换）。**仍未做广播、未碰 YSM 协议**，未创建 server-plugin / ysm-adapter。
  - 已落实的增量要求：客户端平台地址可配置（`platformBaseUrl` 默认空，主代码不写死任何本机回环地址）；更新替换规则：先下载临时文件 → 校验类型（YSGP 文件头）/ 大小 / SHA-256 → 成功再原子替换 → 失败保留旧模型 → 本地只留当前生效版 → 已有模型更新后提示玩家自行重载 / 重启 → 撤销 / 删除只清平台管理目录，不碰玩家自己放的文件。
- **原阶段三（单人 / 局域网客户端广播 + YSM 网络协议适配）：❌ 取消 / 降级为远期可选，不再作为主线，未开始、不再研究、不实现。**
  - 明确不再研究、不实现、不发送 YSM 网络数据包 / 频道；**禁止臆造 YSM 协议、频道名或 payload**；不创建 `ysm-adapter`。
  - 原因记录：模型文件一旦下载到本地，客户端侧无法做可靠 DRM；单人 / 局域网强制广播属于**假安全**；风险高、收益低；本地文件控制权在玩家手里，局域网场景只能靠玩家自觉。
- **Paper/Spigot 1.20.1 服务端插件路线（旧阶段三）：❌ 已取消 / 已废弃 / 已物理删除**：`server-plugin/` 0.3.0（历史提交 `fd7b309`）已于独立清理提交 `28b2a66` 用 `git rm -r server-plugin/` 物理删除并清理构建产物（不回写 git 历史）；仅由它使用的后端 `include=version` 增量与测试已回退。历史实现见第 15 节存档与 git 历史，不再开发 / 构建 / 使用。
- **新阶段三主线：Forge 1.20.1 服务端模组 / 兼容层 `server-mod/`（✅ Phase 3A MVP 已完成，0.1.0；详见第 18 节与 `server-mod/README.md` / `STAGE3_RESEARCH.md`）**：
  - 模块与构建：`server-mod/`，modId `ysm_platform_server`，独立 universal jar `server-mod/build/libs/ysm-platform-server-mod-0.1.0.jar`；Forge 1.20.1 + Forge 47.3.0 基线；JDK 17、ForgeGradle 6.0.54 / Gradle 8.8、official mappings 1.20.1、`META-INF/mods.toml`（`displayTest="IGNORE_SERVER_VERSION"`）。仅专用服务器启用，物理客户端 / 集成服务器仅日志说明并禁用全部功能。
  - 仅面向正版在线 Forge 服务器（`online-mode=true`，服务端 UUID 可信）；`require_online_mode=true`（默认）且服务端 `usesAuthentication()=false` 时明确 WARN `不支持离线 UUID，仅正版在线` 并拒绝全部自动查询 / 管理员查询 / 探测，不伪造 UUID。离线 / 盗版不做。
  - 配置 `config/ysm_platform_server.toml`：`api_base_url`、`api_key`、`lookup_timeout_seconds`、`cache_seconds`、`failure_cache_seconds`、`max_concurrent_requests`、`max_queued_requests`、`notify_ops`、`require_online_mode`（默认安全；Key 日志 / 命令 / 状态 / 异常永不打印）。
  - 已实现：`PlayerEvent.PlayerLoggedInEvent` 取 `ServerPlayer#getUUID()`（服务端可信）→ 异步 `GET /api/users/lookup/{uuid}` + `X-API-Key`（不阻塞主线程）→ 成功 TTL 缓存 / 失败短缓存 / 同 UUID 并发去重 / 固定并发 + 有界队列限流 / 校验 UUID 与模型字段 / 失败安全降级（不踢人、不刷屏、无 Key 日志）→ 可选仅向在线 OP（权限等级 ≥2）发送授权摘要（`notify_ops`）；管理员命令 `/ysmplatform lookup <player> | status | reload`（OP≥2）；`status` 异步探测后端可达性，`reload` 重读配置 / 清缓存 / 错误保留旧配置。
  - **Phase 3A 明确不做 / 本阶段未实现**：不下载 / 不放置服务端模型文件；不自动执行任何 `/ysm` 指令；不自动切模；不改 `client-mod/`；不注册自定义网络通道 / 不向客户端发送 payload / 不广播；不伪造 YSM 协议；不做 DRM / 强控；不做支付 / 订单 / 抽成。后续可选服务端模型准备（默认关闭、需后端受控下载接口、写 `custom/` 可能被本服 YSM 玩家拿到 / 使用的风险需服主显式确认、平台不自动 `/ysm auth`、`/ysm model reload` 仅未来显式配置且默认关闭）与自有 Forge SimpleChannel 通知（需升级 `client-mod`）均不实现；只依赖已装客户端现有进服同步。
  - **防小人不防君子，不做 DRM**：平台负责按正版 UUID 查询授权、客户端凭独立客户端令牌下载授权模型并落盘提示；模型到服务端或客户端本地后的复制 / 分发 / 修改平台不负责，和本地局域网一样。平台 API 权限仍保留（lookup 必须 `X-API-Key`、非公开模型不公开泄露、客户端令牌 UUID 校验）。
  - YSM 2.6.5 服务端原生同步调研结论、issue #444 待真实环境手动验收、3.0 快照差异、可选服务端模型放置风险与默认关闭策略见 `STAGE3_RESEARCH.md`。
- **其他既定边界**：强制正版在线，不做离线 / 盗版；不做平台交易、支付、订单、抽成（授权支持作者手动填 UUID）；开源默认不含个人微软配置；生产 `DEV_TEST_LOGIN_ENABLED=false`；Mojang API 审批未完成前真实 OAuth 最后 403 属正常。

## 10. 验收基线

- **阶段二收尾（2026-12-29）**：后端全量自动化 **113 passed**（原 111 项全部通过 + `tests/test_phase2_client_contract.py` 2 项：Web 控制台“复制客户端令牌”纯前端入口且无新增后端端点；`client-mod` 范围 / 无写死本机地址 / 必需行为与构建钉选）；`client-mod` 构建 **BUILD SUCCESSFUL**（`mc_gradle build`，reobf 产物 `client-mod/build/libs/ysm-client-0.1.0.jar`）；客户端 JUnit **41 passed** + 真实后端端到端 **1 passed**（临时 Uvicorn + 临时 SQLite / 存储，跑完清理）；`node --check backend/app/static/app.js` 通过。阶段二详细清单见第 11 节。
- **阶段一最终收尾复核（2026-12-29，历史基线）**：全量自动化 **111 passed**；`node --check app/static/app.js` 通过（无独立前端构建流水线）；权限、删除二次确认、市场脱敏、OAuth / 开发测试登录隔离、作者玩家能力、手动 UUID 授权、领取状态、正版头像与公开作者资料页回归全部通过。
- 自动化：在 `backend/` 运行 `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider --disable-warnings`，当前 **111 passed**（原阶段一 63 项已适配新语义并保留全部 OAuth 测试 + 15 项增量测试 + 4 项种子账号 + 1 项 CSS 布局回归 + 4 项删除确认后端测试 + 1 项统一确认前端契约测试 + 6 项安全自查测试 + 6 项强制 OAuth / 身份资料 / bootstrap 测试 + 1 项 UI / 资料前端契约测试 + 3 项公开作者资料测试 + 1 项 OAuth 配置读取 / 登录入口契约测试 + 5 项手动 UUID / 作者玩家 / 领取 / 头像测试 + 1 项第五轮前端契约测试；警告为依赖 / 测试短密钥提示，不是失败）。
- 测试文件：`tests/test_increment_uploads_versions.py`（`.ysm` 扩展名 / 文件头 / 大小上限 / 封面 / 字段 / 更新 / 版本保留）、`tests/test_increment_market.py`（市场列表 / 详情 / 搜索分页 / 自助领取 / 取消公开选择）、`tests/test_increment_lifecycle_admin.py`（缓冲 / 立即 / 取消 / 清理 / 通知 / 管理员用户、作者、模型、队列与保护规则）、`tests/test_increment_migration.py`（旧库迁移 / 脚本幂等 / 设置校验 / OpenAPI 契约）、`tests/test_seed_test_accounts.py`（三个测试账号、保留现有 admin、启动开关、作者上传 / 更新 / 授权 + 玩家领取 / 下载 / 通知 + 管理员列表端到端）、`tests/test_platform_meta.py`（含 card-actions 换行 / 网格 / 窄屏 CSS 守卫与统一删除确认前端契约）、`tests/test_delete_confirmation.py`（缺确认 / 取消不删除、确认后立即 / 缓冲 / 清理 / 下架 / 封面 / 取消公开撤销授权才执行、无权限 403、最后管理员与作者模型 409 保护）、`tests/test_security_audit.py`（公开 / 私有下载需 JWT + 有效授权、市场脱敏及外链 URL 授权后才返回、上传本体非静态直链、作者全部接口所有权、所有管理路由非 admin 403、lookup X-API-Key / API Key 不写日志 / 不回明文）、`tests/test_identity_profile_oauth.py`（OAuth Mock 首次建号 / 重复不重复、display_name 跟随 / 保留、作者 bio、平台昵称与 minecraft_name / UUID 后 6 位正版徽标、普通用户不能改别人资料、DEV_TEST_LOGIN 默认关闭与三测试账号、BOOTSTRAP_ADMIN_MINECRAFT_UUID 生效、管理员升降级 / 最后管理员保护、OAuth 配置读取 / 登录入口可用）、`tests/test_public_author_page.py`（公开作者资料与公开模型过滤、隐私脱敏、display_name / bio 同步、空状态 / 禁用 / 删除 / 待审批 / 非作者 404、`/mine` 精确契约与 `/mine/cards` 作者链接字段）、`tests/test_manual_uuid_author_avatar.py`（手动 UUID 授权 / 未注册 lookup / 非法 & 重复 / source / 已注册绑定 / 撤销重授 / 无商业化接口、作者 mine & claim / 普通玩家 403、is_authorized 与重复 claim / pending_revoke / no-store、头像模板 / 主回退 / 缓存 / 失败 404 / 头部字段）。
- 本次浏览器冒烟（headless Chrome 137 + CDP，临时数据）：管理员登录 → 模型卡片 / 编辑 / 版本 / 授权弹窗 → 市场列表与详情 → 用户 / 作者 / 队列 / 通知 / 设置 / API Key 页面 → 退出 → 玩家登录 → 市场自助领取确认 → 我的授权下载按钮 → 通知页面；**25/25 通过，无 JS 异常 / console.error / Log error**。临时服务器与 Chrome 已关闭并清理临时数据。
- 本次卡片布局回归（headless Chrome + CDP，临时数据）：在 1440/1100/900/768/640/480/390/360px 检查模型卡片按钮容器（计算样式 `flex-wrap: wrap`、gap/padding、按钮不重叠且在卡片/视口内、480px 以下实际多行）、用户/作者表格操作列、市场详情、版本/更新弹窗、我的授权、通知页；**55/55 通过**，无页面横向滚动 / JS 异常 / console.error / Log error；`node --check app/static/app.js` 语法检查通过（项目无独立前端构建流水线，静态资源由 FastAPI 直接提供）。
- 本次删除确认浏览器回归（headless Chrome + CDP，临时数据，Network 域统计请求）：模型删除弹窗显示对象 / ID / 授权数量 / 影响范围；默认 7 天缓冲提示；关闭弹窗不发 DELETE；输入名称 + 勾选后才发 DELETE；立即模式必须勾选“我确认立即删除”；授权撤销、管理员软删除用户、物理清理的取消不发请求，确认后才发带 confirmation 的请求；**27/27 通过**，无 JS 异常 / console.error / Log error。
- 本轮 UI / 账号资料浏览器回归（headless Chrome + CDP，临时数据）：**26/26 通过，零 JS 异常 / console.error / Log error**。市场搜索三控件统一高度 46px / 圆角 12px / 边框 / 背景 / 内边距 / 字体 / 占位符、标签与底部对齐、提示独立行间距 14px、390px 窄屏换行无横向溢出；登记模型文本域与相邻输入框主题一致、自定义封面上传按钮与已选文件名；开发者登录三按钮、侧栏账号管理、修改 display_name / bio 后顶部 / 市场卡片 / 详情 / 管理员用户和作者列表同步、正版验证标识不随 display_name 变化。生产模式登录页另测 **3/3 通过**：无可见本地用户名 / 密码 / 登录按钮与 dev 按钮，注册页无本地字段。
- 前端语法检查：`node --check backend/app/static/app.js` 通过；项目无独立前端构建流水线，静态资源由 FastAPI 直接提供。
- 本次登录页清理 / 作者资料页浏览器回归（headless Chrome + CDP，临时数据已清理）：**20/20 通过，零 JS 异常 / console.error / Log error**。OAuth 启用生产登录仅显示 Microsoft 登录入口 + 首次登录身份选择；OAuth 未启用生产只显示配置提示（无本地密码 / tab / dev 按钮兜底）；dev 登录只显示 TestAdmin / TestAuthor / TestUser 快捷按钮 + 仅本地测试说明；模型管理卡片 / 市场卡片 / 市场详情 / 我的授权卡片作者名可点击；匿名 `/authors/{id}` 显示 display_name / 正版验证标识 / bio / 仅公开模型卡片；点击模型卡片详情并返回、点击作者链接跳转 `/authors/{id}`；页面无完整 UUID 或敏感字段。
- 第五轮浏览器回归（headless Chrome + CDP，临时数据已清理）：**21/21 通过，零 JS 异常 / console.error**（头像失败场景仅有浏览器网络 404 日志，不产生 JS 错误）。验证作者侧栏玩家中心 + 作者工作台两组；授权弹窗手动填写未注册 UUID → 来源手动 / 未绑定，重复授权显示已授权提示且不新增行；市场详情未领取按钮启用 → 点击领取 → 按钮置灰已领取；作者可在我的授权看到模型；顶部 / 个人资料 / 公开作者页 / 管理员用户与作者列表显示正版头像代理图片；头像服务全部失败时顶部和个人资料回退字母占位；未领取普通玩家仍可领取；普通玩家 / 作者 403 权限边界由自动化覆盖。
- 上一轮真实进程历史验收（OAuth 20 项、存储 34 项、无头 Chrome OAuth 22 项 + 存储 17 项）仍作为历史记录见 `PROGRESS.md` 与 `README.md`，本轮未重跑真实 Microsoft 线上认证（仍缺 Azure 凭据 / Minecraft API 审批）；OAuth 回归全部由 MockTransport 覆盖。

## 11. 阶段二客户端模组实际状态（`client-mod/` 0.2.0，2026-12-29 修订完成）

> 阶段二修订：**独立客户端令牌**替代初版“复制网页登录 JWT”临时方案；`client_tokens` 表 + `/api/auth/client-tokens*` 网页管理接口 + `/api/client/*` 客户端专用接口；`gradle.properties` 不再包含任何本机 JDK 路径。初版 0.1.0 的 JWT 复制入口与客户端 `dev-login` 命令已移除。手动验收清单见 `client-mod/MANUAL_ACCEPTANCE.md`。

- **模块与构建**：`client-mod/` 为 Minecraft 1.20.1 + Forge 47.3.0 的仅客户端 Forge 模组，modId `ysm_platform_client`，版本 0.2.0，包 `com.yesmodel.platform.client`，Java 17；ForgeGradle 6.0.54 + Gradle 8.8（`settings.gradle` foojay 0.7.0 只负责编译工具链；项目 `gradle.properties` 不含任何 `org.gradle.java.home` 本机路径，Gradle 运行 JDK 17 由本机 `JAVA_HOME` 或仓库外用户级 `~/.gradle/gradle.properties` 的 `org.gradle.java.home` 提供，均不入库）；`jar.finalizedBy('reobfJar')`，产物 `build/libs/ysm-client-0.2.0.jar`；`IExtensionPoint.DisplayTest.IGNORESERVERONLY` 仅客户端、服务器无需安装。完整说明见 `client-mod/README.md`。
- **独立客户端令牌（数据与安全）**：新增表 `client_tokens`：`id, user_id(FK users CASCADE), minecraft_uuid(生成时的已验证正版 UUID), label(默认“客户端令牌”, ≤64), token_hash(唯一，仅 SHA-256), prefix(ysm_client_ + 8 位), status(active/revoked), created_at, last_used_at, revoked_at, revoked_by_id`；**不存明文**，明文只在生成 / 重新生成响应返回一次，不写日志，列表 / 撤销 / 重新生成响应均无明文或哈希。只有 `minecraft_verified=true` 且有已验证 `minecraft_uuid` 的账号才能生成（否则 403 `minecraft_not_verified`）。前缀 `ysm_client_` + 256 bit 随机值。网页登录 JWT 仍只用于网页会话，客户端不得再复制 / 保存网页 JWT。
- **网页管理 API（只认网页 JWT，`CurrentUser`；只能管理自己的令牌，他人令牌按 404 处理）**：`GET /api/auth/client-tokens`（自己的列表：id,label,prefix,minecraft_uuid,status,is_active,created_at,last_used_at,revoked_at，id 倒序）；`POST /api/auth/client-tokens {label?}` → 201 元数据 + 一次性明文 `token`；`DELETE /api/auth/client-tokens/{id}` → 200 撤销（status=revoked, revoked_at, revoked_by_id），立即失效，重复撤销 / 撤销后重新生成 409 `client_token_revoked`；`POST /api/auth/client-tokens/{id}/regenerate` → 201 旧令牌立即撤销、新令牌沿用标签绑定当前已验证 UUID、返回新明文一次。Web 控制台「账号管理 → 客户端令牌」区域（纯前端）：名称输入 + 生成按钮；新令牌一次性显示框（明文、归属“正版名 · UUID 后 6 位”、仅显示这一次、复制令牌按钮、使用指引）；列表（名称 / 前缀 / 归属 / 创建时间 / 最后使用时间或“从未使用” / 有效或已撤销 / 重新生成与撤销按钮，带确认提示）；明文只保存在内存 `state.newClientToken`，离开页面即清除；旧“复制客户端令牌（网页 JWT）”按钮 `#copy-client-token` 已移除。
- **客户端专用接口 `/api/client/*`（`routers/client.py`；只接受独立客户端令牌 + `X-Minecraft-UUID`，网页 JWT 一律 401；客户端令牌调任何网页接口一律 401）**：鉴权依赖 `deps.get_client_token_context`：Bearer 必须 `ysm_client_` 前缀（否则 401 `client_token_invalid`，不回显令牌）→ `X-Minecraft-UUID` 必须存在且合法（401 `minecraft_uuid_required` / `minecraft_uuid_invalid`）→ 令牌哈希查库且 active 未撤销（否则 401 `client_token_invalid`）→ 账号存在、未删除、active（删除 401；禁用 403 `client_account_disabled`；未激活 403 `client_account_inactive`）→ 账号已验证且账号当前 UUID == 令牌绑定 UUID（否则 401）→ 请求头 UUID == 令牌绑定 UUID（否则 403 `client_token_uuid_mismatch`“该令牌属于其他正版账号”）→ 更新 `last_used_at`；失败不更新。`GET /api/client/me` → `{user: UserOut, token: 令牌摘要}`；`GET /api/client/models/mine` → 仅令牌绑定 UUID 的有效授权模型（active 或未到期 pending_revoke；模型 active/taken_down 或未到期 pending_delete；不含公开未领取 / 私有未授权 / 他人授权 / 已撤销授权），字段 `id,name,version,source_type,file_size,sha256_hash,download_url(恒为受控地址 <base>/api/client/models/{id}/download),updated_at`，id 升序，`Cache-Control: no-store`；`GET /api/client/models/{id}/download` 再次校验该 UUID 的有效授权（管理员 / 作者不绕过授权，仅凭模型 ID 不能下载），deleted/purged 404、未授权 403 不泄露外链、上传模型 200 octet-stream 附件、外链模型鉴权后 307、`Cache-Control: no-store`。
- **客户端命令与绑定（`client-mod` 0.2.0）**：`/ysmplatform set-url <url>`（校验并写回 Forge CLIENT 配置 `platformBaseUrl`；别名 `/model-platform` 同全套子命令）；`/ysmplatform login [客户端令牌]`（无参数读剪贴板；本地先校验 `ysm_client_` 前缀，网页 JWT / 空值直接拒绝“这不是客户端令牌”）→ 读取当前游戏玩家正版 UUID（`Minecraft.getUser().getProfileId()`）→ `GET /api/client/me` + Bearer 令牌 + `X-Minecraft-UUID` → 匹配则按当前游戏 UUID 保存会话到 `<gameDir>/ysm-platform/sessions/<uuid>.json` 并立即同步一次；不匹配提示“该令牌属于其他正版账号，未保存令牌”，不写入；其他失败不保存、不覆盖已有有效令牌。旧版 `session.json` 与 `dev-login` 命令已移除（发现旧 `session.json` 即删除）。`sync` / `status` / `browser` / `logout` / `help` 保留；`status` 显示平台地址、当前游戏玩家正版 UUID、令牌标签 / 前缀 / ID（不回显完整令牌）、YSM 目录、平台管理目录、本地模型数。切换正版账号后当前 UUID 无会话即提示重新绑定，不混用其他 UUID 令牌。
- **配置（`config/ysm_platform_client-client.toml`，Forge `ModConfig.Type.CLIENT`）**：`platformBaseUrl` 默认 `""`（必填；只接受 http/https 绝对地址，可带路径前缀；拒绝 query / fragment / userinfo；无任何写死本机回环默认值；生产建议 HTTPS）；`syncCooldownSeconds=300`（进入世界自动同步冷却，按 UUID 分别持久化计时；0=每次进入都尝试；手动同步不受限）；`requestTimeoutSeconds=30`（5–300）；`maxDownloadBytes=268435456`（1 KiB–2 GiB）；`ysmModelDirectoryOverride=""`（空=自动探测；否则必须是已存在目录，相对路径相对 gameDir；不静默回退）。
- **进入世界同步**：`@Mod.EventBusSubscriber(modid, value=Dist.CLIENT, bus=Bus.FORGE)` 监听 `ClientPlayerNetworkEvent.LoggingIn` → `ClientSyncService.onWorldJoined()`：未配置地址时静默；无会话时每次游戏进程仅首次进入世界提醒登录；有会话时读取该已验证 UUID 的 `players/<uuid>.json`（位于 `<gameDir>/ysm-platform/players/`），距 `lastAttemptAt` 小于冷却则跳过，否则记录尝试时间并在单线程守护 executor `ysm-platform-sync` 中异步执行（`AtomicBoolean` 保证同一时刻只有一个同步）。手动 `/ysmplatform sync` 同理会话校验后立即触发。聊天 / 动作栏提示经 `Minecraft.execute` 切回客户端主线程。
- **拉取与下载**：每次同步先 `GET /api/client/me`（Bearer 客户端令牌 + `X-Minecraft-UUID`）校验令牌与当前游戏 UUID，再 `GET /api/client/models/mine` 取当前 UUID 有效授权模型（受控 `download_url`）；下载统一走 `GET /api/client/models/{id}/download`（同样两个头，经 `PlatformApiClient` 手动处理重定向，最多 5 跳，仅 http/https）；上传模型直接 200，外链模型由后端鉴权后 307 到外链，**目标 URI 与平台源站不同源时同时丢弃 `Authorization` 与 `X-Minecraft-UUID`**（`PlatformUrl.sameOrigin`，scheme+host+有效端口），绝不把客户端令牌发给第三方外链。网络错误映射为可读 `PlatformApiException`（`statusCode=0, code=network_error`）；401 / 403 / 404 / 422 解析 FastAPI `detail`（字符串或 `{code,message}`）；`client_token_invalid` 映射为“客户端令牌无效或已被撤销，请在网页「账号管理 → 客户端令牌」重新生成并重新执行 /ysmplatform login 绑定”，`client_token_uuid_mismatch` 映射为“该令牌属于其他正版账号”。
- **YSM 目录运行时探测（`core/YsmDirectoryLocator`，纯函数可注入 `Predicate<String> modLoaded`）**：① 覆盖目录存在则用（`OVERRIDE`）；② 仅加载 `ysm`（YSM 3.x 快照）→ `<gameDir>/ysm/model`（`MODERN_INSTANCE`）；③ 仅加载 `yes_steve_model`（YSM 2.x）→ `<gameDir>/config/yes_steve_model/custom`（`LEGACY_CUSTOM`）；④ 无法判断时按存在性：`ysm/model` 目录存在优先，其次 `config/yes_steve_model` 存在用其 `custom/`；⑤ 都没有 → 不创建随机目录，提示未探测到并提示可用 `ysmModelDirectoryOverride`。平台管理目录固定 `<探测到的模型目录>/ysm-platform/<已验证 UUID>/`。依据 YSM 官方 Wiki「Model Format Description」（2.2.1 起 `custom`/`auth` 递归子目录最多 16 层）与 YSM 官方仓库 `dev/1.20` 快照说明（3.x 快照 modId `ysm`、实例目录 `<gameDir>/ysm/model`、旧目录废弃）。不引用任何 YSM 类 / 配置 / 协议。
- **下载 → 校验 → 替换（`core/ModelSynchronizer`）**：每个模型独立处理。元数据预检（`id>0`、`source_type∈{upload,url}`、SHA-256 64 位 hex、`file_size>0` 且 ≤ `maxDownloadBytes`）不过 → 失败且不下载不删旧。与本地清单（`PlayerState.installed`：`modelId → fileName,name,sha256Hash,fileSize,sourceType,installedAt`）对比：hash+size+文件名相同且本地文件存在且大小一致 → unchanged；内容相同仅改名 → `SafeFiles.replaceFile` 本地原子重命名、不重新下载。新增 / 更新：流式下载到 `<管理目录>/.tmp/<id>-<时间>-<随机>.part`（非 `.ysm` 扩展名；超过声明大小或上限立即抛错），异常删临时文件并保留旧模型 / 旧清单（`Failure.oldVersionKept=true`）。下载完成依次校验：非空 → ≤ 上限 → 大小 == `file_size` → SHA-256 == `sha256_hash` → `YsmFileValidator.isValid`（规则与后端 `services/storage.py::is_valid_ysm_file` 一致：v1/v2 `YSGP` 魔数 + 大端 crypto 版本 1/2 且 ≥24 字节；v3 UTF-8 BOM + `YSGP` 文本头含 `<format>N`(N>0) 与 `<crypto>3`、NUL 后 4 字节小端版本 3、文件 ≥ 文本头 offset + 5 + 64 字节）；任一失败删临时文件、保留旧模型 / 旧清单并给出具体原因。仅结构预检，不解密 / 不执行 / 不反序列化。全部通过后 `SafeFiles.replaceFile`：旧目标先移至 `.tmp/<name>.bak-<nanotime>` 备份 → `ATOMIC_MOVE`（不支持时退回普通 move + REPLACE_EXISTING）落位新文件 → 落位失败恢复备份并抛错 → 成功后删除备份。最终文件名 `<modelId>-<sanitizeModelName(name)>.ysm`（控制字符 / `/\:*?"<>|` / 空白 → `_`，去重下划线，去首尾 `._`，空 / `..` 回退 `model`，最长 64 字符）；清单文件名一律 `resolveInside`（拒绝绝对路径、盘符、`..` 越界）。改名更新后删除旧文件名文件，失败记入 `staleFiles` 下次同步开始重试。每次新增 / 更新 / 删除后以临时文件 + 原子移动写回 `players/<uuid>.json`。本地每个模型只保留当前生效版本文件。
- **撤销 / 删除清理与令牌失效**：`/api/client/models/mine` 中不再出现的已安装模型（授权撤销 / 到期、模型删除 / 不可访问）→ 仅按清单文件名 `deleteIfExists` 平台管理目录内文件并移出清单，结果记入 `SyncOutcome.removed`；删除失败保留清单下次重试。清单之外的文件（含玩家自己放在 `custom/` 或 `ysm/model/` 的任何文件、以及管理目录内未记录的未知文件）一律不删除（自动化覆盖）。**客户端令牌被撤销 / 失效 / 401 / 403 / UUID 不匹配**：`clientMe` / `clientMine` 失败后直接提示并中止，不进入 `ModelSynchronizer` → 本地旧模型、清单、玩家自有文件完全不变；要求到网页「账号管理 → 客户端令牌」重新生成并重新 `/ysmplatform login` 绑定。
- **玩家提示（2026-12-30 起：只提示，不自动执行任何 YSM 指令 / 不自动重载 / 不自动切换，详见第 13 节）**：新模型 `模型「<模型名>」已下载，请重载 YSM（或执行 /ysm model reload / 重进世界）后自行切换`（绿）；更新 `模型「<模型名>」已更新，请重载/重启游戏后生效`（金）；清理 `模型「<模型名>」授权已撤销/已清理，重载后生效`（灰）；失败 `模型「<模型名>」同步失败：<原因>`（红，旧版本保留时追加“（旧版本已保留）”）；同批多模型每个模型各一条；手动同步无变化 `同步完成：已是最新（N 个授权模型）`，自动同步无变化静默；下载动作栏 `正在下载 <名>：<百分比> (<已下载>/<总量> MiB)`，约 150–200ms 节流。全部带 `[YSM 平台] ` 前缀，由纯函数 `core/SyncMessages` 生成，只通过 `displayClientMessage` 显示。
- **代码结构**：`YsmClient`（@Mod：注册 CLIENT 配置 + DisplayTest 仅客户端）；`config/ClientConfig`；`client/ClientEvents`（LoggingIn、RegisterClientCommandsEvent）、`client/ClientCommands`（`/ysmplatform` 客户端命令树）、`client/ClientSyncService`（唯一直接使用 Minecraft 客户端类的调度 / 提示层）；`core/` 与 MC 解耦：`PlatformUrl`、`Uuids`、`PlatformApiClient`、`PlatformApiException`、`Session`/`SessionStore`、`PlayerState`/`PlayerStateStore`、`YsmDirectoryLocator`、`SafeFiles`、`YsmFileValidator`、`Sha256`、`ModelSynchronizer`。
- **范围边界核对**：主代码不包含任何网络频道 / payload API（`SimpleChannel` / `NetworkRegistry` / `ChannelBuilder` / `PacketDistributor` / `RegisterPayloadHandlersEvent` 均无）、不引用 YSM / GeckoLib 类、无服务端事件监听、无广播、无自动切换调用；`server-plugin` 与 `ysm-adapter` 仍不存在。
- **测试与验收（修订后）**：JUnit 5 **44 项通过**：`YsmFileValidatorTest` 6、`PlatformUrlTest` 5、`YsmDirectoryLocatorTest` 6、`ModelSynchronizerTest` 12、`SessionAndFilesTest` 5（新增按游戏 UUID 分文件、不混用令牌）、`PlatformApiClientTest` 10（`cleanClientToken` 拒绝网页 JWT；`clientMe` 发送令牌 + UUID、解析身份；UUID 不匹配 me/mine/download 精确 403 文案；撤销令牌 401 文案；`clientMine` 字段契约；下载携带 Bearer + `X-Minecraft-UUID`；跨源重定向同时丢弃两个头；403/401 错误体映射；非法 UUID；不可达平台）。另有 `RealBackendIntegrationTest` 1 项，仅在 `-Dysm.platform.integration.url=...` 时执行，默认跳过（默认 `gradlew test` 45 项中 1 skipped）。真实端到端（临时 Uvicorn，临时 SQLite + 临时 `STORAGE_BASE_DIR`、`DEV_TEST_LOGIN_ENABLED=true`、端口 8765，**1 passed**，临时数据已清理）：作者上传两个私有合法 YSGP `.ysm`（只授权其中一个给 TestPlayer UUID）→ 玩家网页生成客户端令牌（列表无明文）→ `/api/client/me`（令牌 + UUID）→ UUID 不匹配 403 精确文案 → 网页 JWT 被本地拒绝 → `/api/client/models/mine` 只含已授权模型且为受控下载地址 → 未授权模型下载 403“未获授权下载该模型” → 下载安装校验 → 二次同步 unchanged → 作者 `/api/models/{id}/file` 更新 → 替换且旧版本不保留 → 重新生成令牌（旧令牌 401、新令牌可用）→ 撤销令牌后本地旧模型保留 → 新令牌继续同步 unchanged → 作者立即撤销授权（`confirm:true, acknowledge_immediate:true`）→ 客户端只清理平台管理目录中的模型，玩家自己放在 `custom/` 的 `.ysm` 仍在。构建：`mc_gradle build` **BUILD SUCCESSFUL**，且**临时移开用户级配置、仅用环境变量 `JAVA_HOME` 指向 JDK 17** 执行 `gradlew.bat clean build --no-daemon` **BUILD SUCCESSFUL**（10 tasks executed，测试通过）；产物 `build/libs/ysm-client-0.2.0.jar`（reobf 后），jar 内 `mods.toml` 展开为 `modId="ysm_platform_client"`、`version="0.2.0"`、`loaderVersion="[47,)"`、forge `[47,)`、minecraft `[1.20.1,1.21)`，manifest `Implementation-Version: 0.2.0`。后端全量回归 **121 passed**（阶段一原 111 项全部通过 + `tests/test_client_tokens.py` 8 项 + `tests/test_phase2_client_contract.py` 2 项）；`node --check backend/app/static/app.js` 通过。**未执行**：带图形界面的真实 Minecraft 客户端 + YSM 手动验收（无正版启动会话 / 无头 OpenGL 环境），需按 `client-mod/MANUAL_ACCEPTANCE.md` 在真实客户端完成。

## 12. 阶段二测试补丁：开发测试模式真实正版 UUID 本地联调（2026-12-30）

- **目标与边界**：Mojang API 审批未完成、真实 Microsoft OAuth 最后一步会 403；仅在 `DEV_TEST_LOGIN_ENABLED=true` 的本地 / 测试模式提供把测试 / 模拟账号绑定到玩家**真实 1.20.1 正版 UUID** 的能力，用于测试客户端令牌绑定、UUID 校验、下载校验、更新替换、撤销清理。**生产（`DEV_TEST_LOGIN_ENABLED=false`）仍强制 Microsoft OAuth，所有开发入口前端不渲染、后端一律 403 `dev_test_login_disabled`。**
- **模拟微软验证登录**：`POST /api/auth/dev-login/simulate-microsoft`，body `{minecraft_uuid, minecraft_name}`（extra forbid；仅开发模式，否则 403 `dev_test_login_disabled`）。UUID 规范化（支持无连字符 / 大写，非法 422）；正版名校验 `[A-Za-z0-9_]{3,16}`（非法 422）。按已验证 UUID 查找账号：存在 → 必须 `active` 且未删除（禁用 / 删除 403 `account_disabled`、待审批 403 `author_pending`），刷新 `minecraft_name`（`display_name` 仅在跟随默认时更新），回填未关联授权 `Authorization.user_id` 与通知；不存在 → 创建 `active`、`role=player`、`minecraft_verified_at=now`、`!oauth!` 占位密码（不可密码登录）账号（用户名 / 展示名冲突自动加 UUID 后缀）；签发应用 JWT（`TokenOut`）。不请求微软 / Minecraft 网络；日志只记 user_id / username / minecraft_uuid，不记令牌。
- **管理员编辑测试账号绑定（仅开发模式）**：`GET /api/admin/dev-test-accounts`（管理员 JWT；按需幂等种子测试账号；返回 TestAdmin / TestAuthor / TestUser 的 `key, label, username, role, status, minecraft_uuid, minecraft_name, minecraft_verified`）；`PATCH /api/admin/dev-test-accounts/{account}`（`admin|author|user` 或 `TestAdmin|TestAuthor|TestUser` 大小写不敏感，未知 404；body `minecraft_uuid?, minecraft_name?`，extra forbid）：两者必须同时提供（规范化 UUID + 校验正版名，`minecraft_verified_at=now` 标记已验证，回填授权 / 通知，默认 display_name 跟随更新）或同时留空（清除绑定回到未验证）；只给一个 422；UUID 已被其他已验证账号绑定 409 `minecraft_uuid_conflict`；提交冲突 409 `dev_test_account_conflict`。修改后测试账号可正常 `dev-login` 登录并生成绑定真实 UUID 的独立客户端令牌；旧令牌因账号当前 UUID 与令牌绑定 UUID 不一致自动 401。生产模式下两个接口（即使管理员 JWT）403 `dev_test_login_disabled`、未登录 401，不创建 / 不修改任何账号。
- **Web 控制台**：`index.html` 的 `#dev-login-area`（初始 `hidden`，由后端开关控制）保留 TestAdmin / TestAuthor / TestUser 快捷按钮，新增模拟微软验证表单 `#dev-sim-login-form`（`#dev-sim-uuid`、`#dev-sim-name`、`#dev-sim-login-btn`）并明确“仅本地 / 自动化测试”“仅 DEV_TEST_LOGIN_ENABLED=true…生产环境不显示，接口也返回 403”；`#oauth-login-area` 增加 `#oauth-dev-hint`（dev 且 OAuth 已启用时提示审批前真实登录可能 403）。`renderAuthOptions()`：`oauth-login-area` 仅由 `oauth` 控制显隐（**dev 模式若后台已启用 Microsoft OAuth，也同时显示 Microsoft 按钮**，不再二选一隐藏）；`dev-login-area` 仅由 `dev` 控制；`oauth-login-unavailable` 仅非 dev 且未启用时显示；`startMicrosoftOAuth` 不再拦截 dev 模式；无用户名 / 密码表单。登录页底部过时文案“阶段一仅包含后端、数据库、API 与 Web 后台”改为 `YSM PLATFORM · 模型授权 · 分发 · Forge 客户端同步`。系统设置页新增「开发测试账号绑定（仅本地测试）」面板（仅 `devTestLoginEnabled && role=admin` 时渲染）：三行 UUID / 正版名输入 + 保存绑定按钮 + 已验证（仅开发）/ 未绑定 badge；留空保存 = 清除绑定；生产不渲染且 API 403。
- **客户端辅助信息（`client-mod` 0.2.0）**：`/ysmplatform status` 显示 `当前游戏玩家：<启动器玩家名>（Minecraft 正版 UUID：<uuid>）`（`Minecraft.getUser().getName()` / `getProfileId()`，UUID 不是秘密，方便复制到网页绑定测试账号）；进入世界与绑定令牌时日志输出当前游戏玩家名 / UUID（`ysm_platform_client`），绑定成功日志含 user / uuid / tokenId / prefix，**不输出完整客户端令牌**；原正版 UUID 校验不变：令牌绑定 UUID != 当前游戏 UUID 仍 403 `client_token_uuid_mismatch`“该令牌属于其他正版账号”，不保存。
- **本地联调流程（非开发者）**：① 启动后端（根目录 `start-backend.cmd`，本机 `.env` 已 `DEV_TEST_LOGIN_ENABLED=true`）并打开 `http://127.0.0.1:8000/admin/`；② 在 `mods/` 放 Forge 47.3.0 + YSM 2.6.5 Forge 1.20.1 + `ysm-client-0.2.0.jar`，用真实正版账号启动 Forge 1.20.1 进入单人世界；③ 游戏内 `/ysmplatform status` 记录玩家名与真实 UUID；④ 网页用「模拟微软验证登录」输入该 UUID / 玩家名（或 TestAdmin 登录 → 系统设置 → 开发测试账号绑定，把 TestUser / TestAuthor 的 UUID / 名称改成真实值后保存，再用对应快捷按钮登录）→ 账号管理 → 客户端令牌 → 生成并复制；⑤ 游戏内 `/ysmplatform set-url http://127.0.0.1:8000` → `/ysmplatform login <令牌>` → `/ysmplatform sync`；⑥ 作者上传模型并授权该真实 UUID 后验证下载进度、绿色 `模型「<模型名>」已下载，请重载 YSM（或执行 /ysm model reload / 重进世界）后自行切换`（客户端只提示，不会自动执行任何 YSM 指令 / 不自动重载 / 不自动切换，需玩家按提示自行重载后再手动切换）、文件位于 `config\yes_steve_model\custom\ysm-platform\<真实UUID>\`、YSM Alt+Y 可见并手动切换；⑦ 验证令牌不匹配（另一 UUID 的令牌 → “该令牌属于其他正版账号”不保存）、令牌撤销（旧模型保留、提示重新生成）、哈希失败保留旧模型、作者更新后重下替换（重启生效、只留当前版）、授权撤销只清平台管理目录（玩家自有文件保留）；⑧ 生产必须 `DEV_TEST_LOGIN_ENABLED=false`、`SEED_TEST_ACCOUNTS=false` 并删除测试账号，等待 Mojang API 审批后再做真实 Microsoft OAuth 全链路测试。完整步骤与预期见 `client-mod/MANUAL_ACCEPTANCE.md` 与根 `README.md` 第 17.4 节。
- **测试与验收**：新增 `backend/tests/test_dev_real_uuid_binding.py` 4 项（开发模式模拟登录 + 真实 UUID 令牌 / UUID 不匹配仍 403；管理员绑定 TestAuthor / TestUser / TestAdmin 真实 UUID 后登录、发令牌、上传授权、下载、冲突 409、参数 422 / 未知 404、旧令牌 401、清除绑定后不可生成；生产模式模拟登录与管理员开发测试接口全部 403 且不创建 / 不修改账号；Web 模拟表单 / OAuth 不再被 dev 隐藏 / 开发绑定面板 / 页脚通用文案 / OpenAPI 路径）；更新 `test_platform_meta.py`、`test_identity_profile_oauth.py` 各 1 处旧的“dev 严格隐藏 Microsoft”断言为新语义。后端全量 **125 passed**（阶段一原 111 项全部通过 + `test_client_tokens.py` 8 + `test_phase2_client_contract.py` 2 + `test_dev_real_uuid_binding.py` 4）；`node --check backend/app/static/app.js` 通过。客户端构建 `mc_gradle build` **BUILD SUCCESSFUL**；`client-mod/build/libs/ysm-client-0.2.0.jar`（reobf，0.2.0）；客户端 JUnit **44 passed + 1 skipped**（真实后端端到端默认跳过；本轮客户端只改状态显示与日志，独立客户端令牌端到端逻辑未变）。**未执行**：真实图形 Minecraft 客户端 + YSM 手动验收（仍无正版启动会话 / 无头 OpenGL 环境）。
- **界面修复（2026-12-30）**：`#dev-sim-login-btn` 改为 `type="button"`，`bindEvents()` 直接绑定 click 与表单 submit（`preventDefault`），`onDevSimulatedLoginSubmit` 防重复提交并校验响应，点击后不再刷新整页、成功持久化 JWT 并进入控制台；系统设置「开发测试账号绑定（仅本地测试）」面板由 `loadSettings()` 探测 `GET /api/admin/dev-test-accounts` 实际结果决定显隐（200 → `state.devTestAccountsAvailable = true` 渲染三行；生产 403 → 不渲染）；静态资源加 `?v=20261230` 版本参数。自动化断言补充 `token == access_token / token_type=bearer / expires_in=604800` 与返回 JWT 可访问 `/api/auth/me`、`/api/profile`，以及按钮 `type=button`、直接监听、可用性标志等前端契约。**headless Chrome 137 + CDP 临时后端真机回归通过**（模拟登录点击进入控制台且 localStorage 保存有效 JWT、TestAdmin 登录后系统设置可见三行绑定面板、修改 TestUser 保存后显示已验证且 `dev-login user` 返回新 UUID；临时数据已清理）。后端全量 125 passed；客户端 44 passed + 真实后端端到端 1 passed（默认 1 skipped）；`mc_gradle build` BUILD SUCCESSFUL；`node --check app.js` 通过。

## 13. 阶段二修订：不自动执行任何 YSM 指令，只给明确提示（2026-12-30）

- **规则**：客户端下载 / 校验 / 替换模型完成后，**只通过聊天栏 / 动作栏显示明确提示**；**不自动执行任何 `/ysm` 指令**（包括 `/ysm model reload`、`/ysm auth` 或其它 `/ysm ...` 命令），**不自动重载 YSM，不自动切换玩家当前模型**。单人 / 局域网 / 独立服务器任何场景一致；代码中不存在命令执行调用（无 `performCommand` / `sendCommand` / `runCommand(` / `ClientCommandHandler` / `executeCommand` 等），`ClientCommands` 只注册本模组自己的 `/ysmplatform`、`/model-platform` 客户端命令。提示文本中的 `执行 /ysm model reload` 仅为给玩家的文字建议，客户端不会调用。
- **配置**：`ClientConfig` 仍只有 `platformBaseUrl`、`syncCooldownSeconds`、`requestTimeoutSeconds`、`maxDownloadBytes`、`ysmModelDirectoryOverride` 五项；**不存在 `auto_reload` / `autoReload` 相关配置项**（无需迁移，旧配置文件无新增键）。
- **保留逻辑**：受控下载（Bearer 独立客户端令牌 + `X-Minecraft-UUID`；跨源重定向同时丢弃两个头）→ `.tmp/*.part` 临时文件 → 大小 / SHA-256 / YSGP 文件头校验 → 通过才原子替换 → 失败保留旧模型与旧清单（`oldVersionKept`）→ 本地只留当前生效版本 → 授权撤销 / 模型删除仅清理平台管理目录中清单记录的模型文件；令牌 / UUID 校验不变（UUID 不匹配 403 `client_token_uuid_mismatch`“该令牌属于其他正版账号”不保存；令牌无效 / 撤销 401 保留本地旧模型）。
- **提示文案**（`core/SyncMessages` 纯函数生成，全部带 `[YSM 平台] ` 前缀，不含完整客户端令牌，不触发任何命令或自动切模）：
  - 新模型下载完成：`模型「<模型名>」已下载，请重载 YSM（或执行 /ysm model reload / 重进世界）后自行切换`（绿）；
  - 模型更新完成（含改名）：`模型「<模型名>」已更新，请重载/重启游戏后生效`（金）；
  - 授权撤销 / 模型被删除清理完成：`模型「<模型名>」授权已撤销/已清理，重载后生效`（灰）；
  - 下载 / 校验 / 替换失败：`模型「<模型名>」同步失败：<原因>`（红；旧版本保留且原因未写“已保留”时追加“（旧版本已保留）”）；
  - 手动同步无变化：`同步完成：已是最新（<N> 个授权模型）`；自动同步无变化静默；下载中动作栏 `正在下载 <模型名>：<百分比> (<已下载>/<总量> MiB)`。
  - 多个模型同批完成：每个受影响模型各一条提示（每行含具体模型名），可识别且不刷屏。
- **代码改动**：新增 `client-mod/.../core/SyncMessages.java`（`Level{SUCCESS,UPDATE,CLEANUP,ERROR,INFO}`、`Line(level,text)`、`installedText/updatedText/removedText/failedText/build`，纯文本构造，不依赖 Minecraft 类 / 不引用命令 / 网络 / 文件 API）；`ClientSyncService.deliverOutcome` 改为 `SyncMessages.build(outcome, manual)` → `colored(...)` → `deliver(...)`（最终只调用 `player.displayClientMessage`）；移除旧 `joinNames` 拼接；`sendHelp` 末尾明确“不会自动执行任何 YSM 指令（不会自动 /ysm model reload、/ysm auth），不会自动重载 YSM、不自动切换模型、不做任何广播”。
- **测试**：新增 `SyncMessagesTest` 7 项（新模型 / 更新 / 清理精确文案；失败旧版本保留追加规则与原因；同批多模型逐条可识别；手动无变化计数 / 自动无变化静默；提示不含令牌且不包含“已自动重载 / performCommand”）；原有 `ModelSynchronizerTest` 12 项（校验失败保留旧模型、更新替换只留当前版本、撤销清理不碰玩家文件）与 `PlatformApiClientTest` / `SessionAndFilesTest` 等令牌 / UUID 校验测试全部不改通过；`backend/tests/test_phase2_client_contract.py` 新增断言：`SyncMessages` 精确文案与“只生成聊天栏提示文本 / 不执行任何命令”，`client-mod/src/main` 无 `performCommand / sendCommand / runCommand( / ClientCommandHandler / executeCommand / autoReload / auto_reload / AUTO_RELOAD`，`ClientConfig` 无 `reload` 配置项，`ClientSyncService` 使用 `SyncMessages.build(` 并说明不执行任何 /ysm 指令。**后端全量 125 passed**；**客户端 JUnit 51 passed + 1 skipped**（原 44 + SyncMessagesTest 7；真实后端端到端默认跳过，单独执行 1 passed）；`mc_gradle build` **BUILD SUCCESSFUL**；`node --check backend/app/static/app.js` 通过；产物 `client-mod/build/libs/ysm-client-0.2.0.jar`（reobf，0.2.0；`gradle.properties` 无本机 JDK 路径）。**未执行**：真实图形 Minecraft 客户端 + YSM 手动验收（需按 `client-mod/MANUAL_ACCEPTANCE.md` 手动确认提示显示、自行 `/ysm model reload` / 重进世界 / 重启与 Alt+Y 手动切换）。

## 14. 阶段二最终收尾与文档确认（2026-12-30，不开始阶段三）

- **阶段二范围与边界（最终）**：仅后端 / Web 客户端令牌与开发模式本地联调支持 + `client-mod/`（Minecraft 1.20.1 / Forge 47.3.0 / Java 17，modId `ysm_platform_client`，版本 0.2.0）仅客户端基础模组。**没有广播、没有联机同步、没有网络频道 / payload、没有 YSM 协议实现、没有 `/ysm auth` 或任何自动执行的 `/ysm` 指令（含 `/ysm model reload`）、不自动重载 YSM、不自动切换模型、没有 `auto_reload` 配置、没有 `server-plugin`、没有 `ysm-adapter`**。客户端只负责独立客户端令牌 + `X-Minecraft-UUID` 鉴权、受控下载、临时文件、大小 / SHA-256 / YSGP 头校验、成功原子替换、失败保留旧模型、本地只留当前版本、授权撤销只清平台管理目录，以及聊天栏 / 动作栏明确提示；提示里的 `执行 /ysm model reload` 仅为给玩家的文字建议。
- **最终提示（只提示，不执行命令）**：新模型 `模型「<模型名>」已下载，请重载 YSM（或执行 /ysm model reload / 重进世界）后自行切换`（绿）；更新 `模型「<模型名>」已更新，请重载/重启游戏后生效`（金）；撤销 / 清理 `模型「<模型名>」授权已撤销/已清理，重载后生效`（灰）；失败 `模型「<模型名>」同步失败：<原因>`（红，旧版本保留时追加 `（旧版本已保留）`）；手动无变化 `同步完成：已是最新（<N> 个授权模型）`，自动无变化静默；同批多模型每个模型各一条。全部由 `core/SyncMessages` 纯函数生成、只经 `displayClientMessage` 显示，不含完整令牌。
- **可移植构建与仓库卫生**：`client-mod/gradle.properties` 无 `org.gradle.java.home` / 任何本机 JDK 路径（仅注释说明）；项目要求 JDK 17（Gradle 8.8 + ForgeGradle 6；每台机器通过 `JAVA_HOME` 或仓库外用户级 `gradle.properties` 提供，`client-mod/README.md` 有说明）。`.gitignore` 已核对并 `git check-ignore -v` 命中：`backend/data/`（数据库）、`backend/storage/`（存储 / 上传）、`*.ysm`（模型上传）、`backend/.env`、`client-mod/build/`（含 jar）、`client-mod/.gradle/`、`client-mod/run/`、`*.pem`、`api_keys*.txt`、`secrets/`；仓库无本机路径 / 数据库 / 上传 / 密钥。
- **已自动化验证（最终执行）**：后端全量 **125 passed**（阶段一原 111 项全部通过 + `test_client_tokens.py` 8 + `test_phase2_client_contract.py` 2 + `test_dev_real_uuid_binding.py` 4）；`mc_gradle build` **BUILD SUCCESSFUL**，产物 `client-mod/build/libs/ysm-client-0.2.0.jar`（reobf，0.2.0）；客户端 JUnit **51 passed + 1 skipped**（52 项：`SyncMessagesTest` 7、`ModelSynchronizerTest` 12、`PlatformApiClientTest` 10、`YsmFileValidatorTest` 6、`YsmDirectoryLocatorTest` 6、`SessionAndFilesTest` 5、`PlatformUrlTest` 5、`RealBackendIntegrationTest` 1 默认跳过）；真实后端端到端 **1 passed**（`fullIndependentClientTokenFlowAgainstRealBackend`，临时 Uvicorn + 临时 SQLite / 存储，已清理）；`node --check app.js` 通过；headless Chrome + CDP 已验证开发模式模拟微软验证登录点击进入控制台并保存 JWT、TestAdmin 登录后系统设置可见 3 行开发测试账号绑定面板且保存修改生效。
- **边界路径测试覆盖**：① UUID 不匹配拒绝——`PlatformApiClientTest.uuidMismatchIsRejectedWithExactMessage`（me / mine / download 403 `client_token_uuid_mismatch` 精确文案不保存）、`RealBackendIntegrationTest`、后端 `test_client_tokens.py` / `test_dev_real_uuid_binding.py`；② 撤销令牌拒绝——`PlatformApiClientTest.revokedOrUnknownClientTokenSurfaces401WithGuidance`、后端 `test_client_tokens.py`、真实后端 E2E（旧令牌 401、撤销后仍保留本地旧模型）；③ 更新重下替换——`ModelSynchronizerTest.updateReplacesContentAndKeepsOnlyCurrentVersion`（另 `metadataOnlyRenameDoesNotRedownload` / `missingLocalFileIsRedownloaded`）、真实后端 E2E 作者更新文件 → 替换且旧版本不保留；④ 校验失败保留旧模型——`ModelSynchronizerTest.hashMismatchKeepsOldModelAndOldManifest` / `sizeMismatchKeepsOldModel` / `invalidYsmTypeIsRejectedEvenWhenHashAndSizeMatch` / `downloadFailureKeepsOldModelAndCleansTempFile` / `invalidMetadataIsReportedWithoutDownloadOrDeletion` / `staleFilesFromPreviousFailedCleanupAreRetried`，`SyncMessagesTest.failedValidationKeepsOldVersionNoticeAndReason` 断言旧版本保留提示；⑤ 取消授权只清平台目录不碰玩家自有文件——`ModelSynchronizerTest.revokedOrDeletedModelsAreRemovedButPlayerOwnedFilesAreUntouched`、真实后端 E2E（玩家放在 `custom/` 的 `.ysm` 仍在）；⑥ 提示不触发任何命令——`SyncMessagesTest` 7 项 + `test_phase2_client_contract.py` 禁止命令执行 API 与 `auto_reload` 配置、断言提示精确措辞。
- **待用户在真实图形客户端手动确认（本机无正版启动会话 / 无头 OpenGL 环境，未自动运行图形客户端）**：Forge 47.3.0 + YSM 2.6.5 + `ysm-client-0.2.0.jar` 真实启动；游戏内全部 `/ysmplatform` 命令与别名、聊天栏 / 动作栏显示；`status` 显示当前玩家名与真实 UUID；下载进度与三类完成提示实际文案，并确认客户端没有自动执行任何 `/ysm` 指令 / 不自动重载 / 不自动切模；按提示自行 `/ysm model reload`（OP / 作弊）或重进世界 / 重启游戏后按 Alt+Y 能看到模型并手动切换生效；更新后重启 / 重载显示新版、撤销清理后重载列表更新；文件落盘到 `config\yes_steve_model\custom\ysm-platform\<真实UUID>\` 且玩家自有 `.ysm` 在清理后保留；真实正版账号经开发模式绑定 UUID、生成令牌、不匹配拒绝 / 撤销保留旧模型 / 哈希失败保留旧模型 / 更新替换 / 授权撤销清理等手动分支；`DEV_TEST_LOGIN_ENABLED=false` 生产模式入口隐藏 + 接口 403；真实 Microsoft OAuth 全链路待 Mojang API 审批后另行验收。
- **阶段三注意事项（历史记录，已被 2026-12-30 路线纠正更新）**：原阶段三「单人 / 局域网客户端广播 + YSM 网络协议适配」**已取消 / 降级为远期可选**，不再作为主线：不再研究、不实现、不发送 YSM 网络数据包 / 频道，禁止臆造 YSM 协议、频道名或 payload。当时规划的 Paper/Spigot 1.20.1 服务端插件后来实现为 `server-plugin/` 0.3.0，但**已随 2026-12-30 路线纠正废弃**（见第 15 节存档）；阶段三当前改为 **Forge 1.20.1 服务端模组 / 兼容层，先调研**（第 17 节与 `STAGE3_RESEARCH.md`），原“Forge 服务端模组降为远期可选”不再适用。客户端模组边界保持不变（不自动执行 `/ysm model reload` / `/ysm auth` / 任何 YSM 指令，不自动切模，不实现本地广播）。仍无 `ysm-adapter`、无广播、无 YSM 协议、无任何自有或 YSM 频道 / payload、无自动 `/ysm` 指令。

## 15. 阶段三旧路线（已废弃，仅历史存档）：Paper/Spigot 1.20.1 服务端插件（`server-plugin/` 0.3.0，2026-12-30）

> **⚠️ 已废弃并已物理删除**：2026-12-30 路线纠正取消 Paper/Spigot 插件路线；`server-plugin/` 0.3.0 已在独立清理提交 `28b2a66` 中 `git rm -r` 物理删除（旧代码仅可从历史提交 `fd7b309` 查看，不重写 git 历史）；仅由该插件使用的后端 `include=version` 增量与测试已回退。以下内容仅记录当时的 Paper 实现与冒烟结果，路径 / 构建 / 安装说明均已失效；当前阶段三为 Forge 1.20.1 服务端模组 `server-mod/` Phase 3A（见第 18 节、`server-mod/README.md`、`STAGE3_RESEARCH.md`、`README.md` 第 24 节）。

- **模块与构建**：新增 `server-plugin/`，Gradle 8.8 wrapper + JDK 17 + foojay 0.7.0；`compileOnly 'io.papermc.paper:paper-api:1.20.1-R0.1-SNAPSHOT'`（PaperMC 仓库）与 `compileOnly 'com.google.code.gson:gson:2.10.1'`（服务端自带，不 shade）；测试 JUnit 5.10.2 + Mockito 5.12.0；`api-version: '1.20'`，主类 `com.yesmodel.platform.server.YsmPlatformPlugin`，命令 `ysmplatform`，权限 `ysmplatform.admin` 默认 `op`；插件 jar `server-plugin/build/libs/ysm-platform-server-0.3.0.jar`（约 46 KB）。`gradle.properties` 无本机 JDK 路径；`.gitignore` 排除 `server-plugin/build/`、`.gradle/`、`target/`、`run/`。
- **正版在线守卫**：`onEnable` 首查 `Server#getOnlineMode()`；`false` 时 `SEVERE` 日志 `检测到 online-mode=false：不支持离线 UUID，仅正版在线。YsmPlatformBridge 已停用，不会伪造玩家 UUID。` 并 `disablePlugin(this)`，不注册监听器 / 命令，不伪造 UUID；不提供离线模式。
- **配置 `config.yml`（默认安全）**：`api-base-url: ""`、`api-key: ""`（空 = 后端查询未启用）、`lookup-timeout-seconds: 3`（1..60）、`cache-seconds: 300`（0..86400）、`failure-cache-seconds: 15`（0..3600）、`notify-player: true`、`trigger-client-sync: false`（**未实现占位**，置 `true` 仅 WARNING 忽略并在 `status` 显示已忽略）、`max-concurrent-requests: 2`（1..16）、`max-queued-requests: 32`（0..1024，0 表示不排队）、`log-level: "INFO"`（支持 `WARN`/`DEBUG`/`TRACE` 别名与 JUL 级别）、`command-templates: []`。非法值回退默认并输出不含 Key 的配置提示；非法 URL / Key 禁用远程查询。`PluginSettings.toString()` 固定 `apiKey='***'`。
- **后端 lookup 契约与最小增量**：`GET /api/users/lookup/{uuid}?include=version`，请求头 `X-API-Key`，客户端 `HttpClient` 固定 HTTP/1.1、不跟随重定向（`Redirect.NEVER`）、单次超时 `lookup-timeout-seconds`；成功 `200 {"uuid":"<canonical>","models":[{"id":1,"name":"...","version":"..."}]}`，空数组合法；401 → `UNAUTHORIZED`，403/429/其他非 200 → `HTTP_ERROR`，超时 `TIMEOUT`，IOException `UNREACHABLE`，非法 JSON / 结构 / 超大（>1 MiB）/ `uuid` 与请求不一致 → `INVALID_RESPONSE`；未升级旧后端忽略 `include` 时 `version` 缺失按空串处理。后端 `users.py` 仅在 `include == "version"` 时查询 `Model.version` 并返回 `LookupDetailOut`，否则原 `LookupOut` `{id,name}` 不变；`schemas.py` 新增 `LookupModelDetailOut` / `LookupDetailOut`；新增 `backend/tests/test_stage3_plugin_lookup.py` 3 项（默认契约不变、include=version 全量 + 撤销同步、鉴权与 include 校验）。
- **进服流程（`PlayerJoinListener` → `JoinCoordinator`）**：`PlayerJoinEvent#getPlayer()` → `getUniqueId()` → `LookupService.lookup(uuid, false)` 立即返回 `CompletableFuture`，HTTP 在守护线程池执行（调用线程不阻塞）；若后端未启用直接静默跳过。结果成功：模型列表按主线程投递（`BukkitScheduler#runTask`），通过 `Server#getPlayer(uuid)` 取当前在线玩家，离线 / 不在线则丢弃；`notify-player=true` 时仅向该玩家 `sendMessage("[YSM 平台] 当前账号已授权 N 个模型：...")`（名称 / 版本清理 `§` / 控制字符、截断，最多展示 8 个；0 个显示“当前账号没有已授权的模型。”）；不枚举其他玩家、不广播。失败：除 60 秒节流的限流 / 回调异常日志外不再逐次记录，不向玩家发消息、不踢人、不阻止进服。
- **缓存 / 去重 / 限流**：`ConcurrentHashMap<UUID, CacheEntry>` 成功 TTL `cache-seconds`、失败（401 / INVALID_RESPONSE / TIMEOUT / UNREACHABLE / HTTP_ERROR）短 TTL `failure-cache-seconds`；命中直接返回同一 `LookupResult`，失败缓存命中不重复写日志；过期惰性清理；`forceRefresh` 绕过新鲜缓存；`/reload` 新建服务清空缓存。`inFlight` 同 UUID 合并返回同一 future（`forceRefresh` 也合并已在进行中的请求）；`ThreadPoolExecutor` 固定并发 + `ArrayBlockingQueue`（容量 0 用 `SynchronousQueue`）+ `AbortPolicy`，拒绝立即完成 `RATE_LIMITED`、不缓存拒绝；`probe()` 使用 nil UUID 强制实时请求且不写缓存，用于 `status` 可达性 / Key 有效性探测。统计 `requests / successes / failures / cacheHits / deduplicated / rejected`。`close()` 将进行中 future 完成为 `SHUTDOWN`、清缓存、`shutdownNow`。
- **管理员命令 `YsmPlatformCommand`**（`ysmplatform.admin` 声明 + 执行器 `hasPermission` 二次校验；Tab 补全受权限限制）：
  - `lookup <在线玩家名>`：玩家不在线提示；后端未启用提示原因；否则 `lookup(uuid, true)` 实时查询，异步结果经 `runSync` 输出玩家名 / UUID / 耗时 / 模型 `#id 名称（版本 ...）`，0 个输出“无有效授权模型”，失败输出安全原因；不含 Key。
  - `reload`：`reloadConfig()` + `PluginSettings.from(getConfig())`；异常保留原配置并回复失败；成功替换 `settings`、应用日志级别、新建 `LookupService` 并关闭旧服务、清缓存，回复脱敏摘要 / 配置提示；`trigger-client-sync=true` 仅警告。
  - `status`：插件版本、正版在线校验、后端查询状态 / 地址、API Key 仅“已配置（已脱敏，不显示）/未配置”、超时 / 缓存、通知 / 模板数量、`trigger-client-sync` 未实现说明、缓存条目与统计、配置提示；后端启用时异步 `probe()` 并输出“后端探测：可达，API Key 有效（HTTP 200，耗时 ... ms）”或“后端探测：失败 —— <安全原因>...插件已降级：不踢人、不阻止进服”。
- **外部命令模板**：默认 `[]` 不执行任何命令；仅服主显式配置时，在**新成功查询**（非缓存命中）且该玩家模型数 ≥ 1，主线程投递结果后为每个模板 `Server#dispatchCommand(Server#getConsoleSender(), rendered)`；`renderTemplate` 只替换 `{player}`（在线玩家名）与 `{uuid}`（规范 UUID），不提供模型名 / Key 占位符；模板校验拒绝控制字符 / `§` / 超长 / 非 `{player}` `{uuid}` 占位符 / 多余 `}`，去前导 `/`；模板内容不写日志；缓存命中不重复执行；插件不预设任何 `/ysm` 指令。`online-mode=false` 无命令注册。
- **自有客户端 payload / YSM 协议**：**未实现**。`server-plugin` 无 `sendPluginMessage`、无 `Messenger` / 频道注册；`client-mod/` 无改动（仍 `/api/client/*` 客户端令牌流程、UUID 校验、下载校验替换提示全部保留）。调研记录见 `STAGE3_RESEARCH.md` 第 3 节：Paper API 与 Forge 47.3.0 `NetworkRegistry` / `SimpleChannel` / `minecraft:register` / `NetworkHooks.onCustomPayload` / `IndexedMessageCodec` 源码层面存在可行路径，但无真实图形 Forge 客户端端到端验证，按需求降级为仅查询 / 通知；后续可选扩展须接受 `ACCEPTVANILLA`、版本化简单消息、不携带令牌、不绕过客户端 UUID 校验、不执行 `/ysm`、不广播。
- **自动化验证（本轮）**：后端全量 **128 passed**（原 125 + 新 3）；客户端 `mc_gradle build` **BUILD SUCCESSFUL**，JUnit **51 passed + 1 skipped**（未改客户端）；`server-plugin` `mc_gradle build` **BUILD SUCCESSFUL**，JUnit **42 passed**（`PluginSettingsTest` 7、`LookupServiceTest` 14、`YsmPlatformCommandTest` 11、`JoinCoordinatorTest` 10）；真实 Paper 1.20.1 build 196 + Java 17.0.8 临时冒烟：默认空配置状态 / reload / lookup 离线玩家、真实临时后端 API Key 探测 HTTP 200（88 ms）、后端停止降级状态且服务器保持正常、`online-mode=false` 停用提示、Paper 日志不含 API Key 明文。**未验证 / 待人工验收**：真实正版玩家图形客户端进服聊天栏提示、真实 Forge + YSM 客户端联动（本阶段无 payload）、Spigot 1.20.1 实机、代理转发场景。非开发者手动验收步骤见 `README.md` 第 21.4 节与 `server-plugin/README.md` 第 7 节。

## 16. 账号 UUID 部分唯一索引修复 + 软删除账号恢复（2026-12-30 修复）

- **问题根因**：`users.minecraft_uuid` 原约束为部分唯一索引 `uq_users_verified_minecraft_uuid(minecraft_uuid) WHERE minecraft_verified_at IS NOT NULL`，只按“已验证”过滤而未排除软删除墓碑行；已软删除的已验证账号仍占用 UUID，导致同一正版 UUID 无法重新注册；且 `dev-test-accounts` 绑定冲突检查查询“已验证且 `id != 当前`”未过滤 `deleted_at`，会把已删除账号 `ambiel_f6bf60` 报成占用者。检查当前 SQLite `PRAGMA index_list(users)` / 建表 SQL：`minecraft_uuid` 列本身并无全局 `UNIQUE` 约束（全局唯一的是 `username`），实际阻塞的是上述旧部分唯一索引；`init_database()` 迁移现已移除它。
- **新约束（SQLite 与 PostgreSQL 同一部分唯一索引）**：
  ```sql
  CREATE UNIQUE INDEX uq_users_minecraft_uuid_active
  ON users (minecraft_uuid)
  WHERE deleted_at IS NULL;
  ```
  - ORM `User.__table_args__` 同步改为 `uq_users_minecraft_uuid_active`（`unique=True`，`sqlite_where=postgresql_where="deleted_at IS NULL"`）；旧索引名不再创建、迁移时 `DROP INDEX IF EXISTS uq_users_verified_minecraft_uuid`。
  - 软删除墓碑行（`deleted_at IS NOT NULL`）保留历史 UUID 与 `minecraft_verified_at` 供审计 / 恢复，但不参与唯一约束；多个已删除墓碑可保留同一 UUID。未删除账号（不论是否已验证）共享同一非空 UUID 仍被数据库拒绝。
- **幂等迁移（`init_database()`，应用启动 / `scripts/migrate_phase2.py` 自动执行）**：
  1. 删除旧索引 `uq_users_verified_minecraft_uuid`；
  2. 处理旧约束下可能存在的历史活跃重复：仅对 `minecraft_uuid IS NOT NULL AND deleted_at IS NULL` 按 UUID 分组，优先保留“已验证 > `status=active` > id 较小”的一个账号；其余未删除重复账号仅清空 `minecraft_uuid`（若它是异常重复的已验证行同时清空 `minecraft_verified_at` 使其回到未验证），**不删除任何账号 / 密码 / 模型 / 授权 / 通知**；
  3. `CREATE UNIQUE INDEX IF NOT EXISTS uq_users_minecraft_uuid_active ON users (minecraft_uuid) WHERE deleted_at IS NULL`；可重复执行。
- **注册 / 绑定逻辑配合新约束**：
  - 真实 Microsoft OAuth `_provision_oauth_user` 与本地测试模拟登录 `dev-login/simulate-microsoft` 查找“已验证账号”时增加 `deleted_at IS NULL`：软删除墓碑不再被当作可登录账号拦截，重新验证可创建新的已验证账号（旧墓碑保留 deleted）；OAuth 并发 `IntegrityError` 回退查询同样只找未删除账号。
  - 新约束下同一未删除 UUID 只能有一个持有者：新建已验证账号前 `release_legacy_uuid_claims()` 让历史上同 UUID 的**未验证且未删除**手填账号释放 `minecraft_uuid`（不删除、不升级为已验证、保留用户名 / 密码 / 原密码登录），新验证账号独占 UUID；`dev-test-accounts` 绑定冲突查询改为“其他 `deleted_at IS NULL` 且 UUID 相同”（活跃账号仍 409 `minecraft_uuid_conflict`，已删除账号不再误报占用）。
- **管理员恢复接口**：`POST /api/admin/users/{user_id}/restore`（管理员 JWT `AdminUser`；非破坏性无需删除确认；幂等）。实现 `services/accounts.py:restore_soft_deleted_user()`：清除 `deleted_at`、`status=active`，保留原用户名 / 角色 / UUID / 验证时间 / 授权 / 通知 / 客户端令牌；若同 UUID 已被另一未删除账号占用 → 409 `detail.code=minecraft_uuid_conflict`（不修改）；显示名被其他未删除账号占用 → 自动追加后缀；不存在 → 404；已未删除 → 原样返回；操作写 `admin restored user` 日志（不记录密码 / 密钥）。
- **管理后台「用户管理」**：`app.js` 请求 `/api/admin/users?include_deleted=true`，表格同时展示未删除账号与已软删除墓碑（徽标“已软删除（可恢复）”）；已软删除行只显示「恢复账号」按钮（`data-action="restore-user"` → `handleRestoreUser` → POST restore），恢复后重新加载回到默认列表；统计区分未删除用户 / 已验证未删除 / 已禁用与已软删除数；其他账号的修改 / 禁用 / 软删除 / 重置密码操作保持原样。作者审批页仍只查未删除作者。
- **本机实际数据修复**：先使用 SQLite backup API 将 `backend/data/yes.db` 备份到被忽略的 `backend/.test_runs/yes.db.pre-uuid-fix-*.bak`；对实际库执行 `init_database()`（旧索引已删除、新索引 `uq_users_minecraft_uuid_active ... WHERE deleted_at IS NULL` 已创建），再通过 `restore_soft_deleted_user()` 恢复被误删的已验证账号：`id=8 / username=ambiel_f6bf60 / display_name=Ambiel / role=player / status=active / deleted_at=NULL / minecraft_uuid=f6bf60f6-3856-4afd-a8e4-1249e8210bb2`；其 `active` 客户端令牌与 `active` 授权仍关联保留。更早的未验证旧墓碑 `id=5 / username=ambiel` 保持 `deleted`（同 UUID 仅作墓碑，不再占用唯一位）。`backend/data/yes.db` 与备份均被 `.gitignore` 忽略，不提交。
- **自动化验证（本轮）**：新增 `backend/tests/test_uuid_soft_delete_restore.py` 9 项 + `test_microsoft_oauth.py` 新增 1 项 + 更新 `test_platform_meta.py` 迁移 / OpenAPI 断言 + `test_microsoft_oauth.py` 旧账号释放 UUID 断言。覆盖：全新库部分唯一索引 / 未删除重复被 DB 拒绝 / 删除后同 UUID 可新建；旧索引存在 + 已删除已验证墓碑迁移后旧索引消失、新索引生效、新活跃账号可同 UUID；软删除后 dev 模拟登录重新注册得到新账号且旧墓碑保留；真实 OAuth Mock 同一 profile 软删除后重新注册创建新账号；历史未验证同 UUID 账号在模拟登录 / OAuth 创建时释放 UUID 且仍可原密码登录；dev 绑定忽略已删除账号但活跃占用仍 409；管理员恢复后账号 active、原 JWT 与旧客户端令牌恢复可用、默认列表重现、幂等、非管理员 403 / 未登录 401 / 不存在 404；UUID 已被新活跃账号占用恢复 409 且不修改；显示名冲突自动加后缀；用户管理前端加载 include_deleted 与恢复按钮契约。后端全量 **138 passed, 46 warnings**（原阶段三 128 + 新 10）。`node --check backend/app/static/app.js` 通过。

## 17. 阶段三路线纠正（历史：调研时点）：取消 Paper/Spigot 插件，改为 Forge 1.20.1 服务端模组（2026-12-30）

> **历史存档**：本节记录清理与实施前的路线纠正时点（提交 `ef32f46`）；其中“`server-plugin/` 仅保留未删除 / `server-mod/` 尚未实现 / `include=version` 保留 / 待确认问题”等表述已被后续确认与实施取代。最终状态见第 18 节：`server-plugin/` 已物理删除（`28b2a66`）、后端 `include=version` 已回退、Forge `server-mod/` Phase 3A 已实现。

- **当时状态**：Paper/Spigot 1.20.1 服务端插件路线**取消并废弃**；当时 `server-plugin/` 0.3.0 仅标废弃未删除（后续清理提交 `28b2a66` 已物理删除）；当时只更新路线文档 + 重写 `STAGE3_RESEARCH.md`，未创建 Forge 模组代码；后续 Phase 3A 已实现，见第 18 节。旧 Paper 调研与实现结果仅见第 15 节历史存档与 git 历史。
- **新阶段三方向**：**Forge 1.20.1 服务端 + YSM 2.6.5 模组 + 本平台 Forge 服务端模组 / 兼容层**；只面向正版在线 Forge 服务器（`online-mode=true`，服务端 UUID 可信），先调研，尚未实现（建议后续独立模块 `server-mod/`、modId `ysm_platform_server`、独立 universal jar）。
- **安全模型（防小人不防君子）**：平台负责按正版 UUID 查询授权、客户端凭独立客户端令牌下载授权模型并落盘到本地 YSM 目录并提示；**不做 DRM / 不做强控**；模型到服务端或客户端本地后的复制、分发、修改，服主 / 玩家自行决定，平台不负责，和本地局域网一样。平台自身 API 权限仍必须保留：lookup 必须 `X-API-Key`；非公开模型不通过公开接口泄露；客户端令牌 UUID 校验继续保留；不向服务器 / 其他玩家发送客户端令牌或网页 JWT。
- **边界**：不研究、不伪造、不发送 YSM 网络数据包 / 频道 / payload；同服玩家能否看到彼此模型依赖 YSM 原生服务端机制；**不自动执行 `/ysm` 指令**（默认不执行；除非后续确认安全且由服主显式配置）；不自动切模；不做客户端广播；不做平台支付 / 订单 / 抽成；服务端模组只用服务端 API Key 调后端 lookup，不直读数据库。
- **调研结论摘要**（完整见 `STAGE3_RESEARCH.md`）：
  1. Forge 1.20.1 服务端模组构建 = JDK 17 + ForgeGradle 6.0.54 / Gradle 8.8 + official mappings 1.20.1 + Forge 47.x + `META-INF/mods.toml`；产物 universal jar，服务端专用模组设 `displayTest="IGNORE_SERVER_VERSION"`；建议独立新模块，不把服务端职责塞入现有仅客户端 `client-mod/`；专用服务器用 `runServer` 或 Forge 安装器 `--installServer` 启动；YSM 2.6.5 单 jar 同时装双端（Windows/Linux x64 服务端）。
  2. YSM 2.6.5 稳定版服务端模型目录：`config/yes_steve_model/custom/`（无需授权）与 `config/yes_steve_model/auth/`（需 `/ysm auth`）；服务端配置 `world/serverconfig/yes_steve_model-server.toml`；服务端启动会扫描并准备模型缓存（`cache/server` 等），原生同步方向是**服务端 → 客户端**：服务端 YSM 目录已有模型时其他客户端不必手动预放 `.ysm`，由 YSM 原生同步下发；仅某玩家本地有（如阶段二客户端下载到本人目录）不会被 YSM 自动上传到服务端，其他客户端没有该模型时无法看到。稳定 2.6.5 的 `/ysm auth` 只控制使用资格，不是防提取 DRM。3.0 快照（`dev/1.20`）已改目录 / 配置 / 按需同步且不稳定，不在本阶段混用。
  3. 原生同步可靠性风险：官方 issue #444（open）报告 YSM 2.6.5 专用服务器索引能传到客户端但模型数据 0 字节、永久“同步中”，Linux / Windows 服务端均复现；必须实机验证，不能作为平台唯一依赖。降级方案：服务端只查询 / 记录 / 通知，客户端各自用现有令牌流程下载本人授权模型（本人可见），同服可见性由服主自行把模型放入服务端 YSM 目录 / 使用 YSM 原生方式处理。
  4. YSM 2.6.5 有服务端命令与权限：`/ysm model reload`（OP≥2，全局重扫并分发）、`/ysm auth <targets> add|remove|all|clear`（OP≥2，修改 YSM 授权）、`/ysm model set`（OP≥2，含 `ignore_auth`，自动切模禁止）、`/ysm ping`（无权限仅版本检查）等；未发现适合平台自动调用的安全“单玩家刷新 / 提示”命令 → 平台默认不自动执行任何 `/ysm` 指令、不自动 `auth` / `model set`；未来仅可能由服主显式配置 reload（默认关闭）。
  5. 建议最小实现路径（下一阶段，未实施）：Phase 3A 只做 Forge 服务端模组查询闭环——`PlayerEvent.PlayerLoggedInEvent` 取 `ServerPlayer#getUUID()`（服务端可信）→ 异步 `GET /api/users/lookup/{uuid}?include=version` + `X-API-Key` → 超时 / 缓存 / 失败短缓存 / 去重 / 限流 / 失败降级（不踢人、不阻塞主线程、不刷屏、Key 不打印）→ 管理员状态 / 查询 / 可选仅通知管理员；不下载、不改 YSM 目录、不执行 `/ysm`、不改 `client-mod/`。
  6. 可选服务端模型准备（默认关闭，需确认）：现有后端 lookup 只返回元数据，下载接口要求用户 JWT / 客户端令牌，服务端 API Key 不能直接下载 → 需新增 API Key + 目标 UUID 有效授权的受控下载契约、哈希 / 大小校验、原子写与路径白名单、仅下载该 UUID 被授权模型；写 `custom`（无需 YSM auth，所有 YSM 玩家可能看到 / 使用）或 `auth`（需 `/ysm auth`）、是否显式允许自动 reload 均需服主决策并实机验证 issue #444。可选自有 Forge SimpleChannel 通知客户端触发同步需升级 `client-mod`，非 MVP 必须。
- **本轮文档变更**：`STAGE3_RESEARCH.md`（重写为 Forge 调研）、`README.md`（顶部 / 能力表 / 旧第 21 节废弃 + 新第 23 节）、`SPEC.md`（顶部 / 第 1、9、15 节 + 本节）、`PROGRESS.md`（顶部 + 最新路线纠正更新）、`server-plugin/README.md`（顶部废弃标记）。提交信息：`docs: pivot stage3 to Forge server mod, drop Paper plugin`；不 push。阶段一、二全部功能与既有后端测试（138 passed）/ 客户端测试（51 passed + 1 skipped）保持；本轮未跑代码变更测试（仅文档改动）。

## 18. 阶段三 Phase 3A 实际状态：Forge 1.20.1 专用服务器模组 `server-mod/`（`ysm_platform_server` 0.1.0，2026-12-30 完成）

> **历史说明**：Phase 3A 只完成查询 / 缓存 / 管理员命令 MVP；随后 Phase 3B 已实现自动下载 / 放置 / YSM 原生授权与刷新（0.2.0）。当前有效规格以第 19 节与 `server-mod/README.md` 为准；本节保留 Phase 3A 实现与验证记录。

- **清理废弃 Paper 路线（独立提交 `28b2a66`）**：`git rm -r server-plugin/` 物理删除整个旧插件目录（27 个跟踪文件）与构建产物，不重写 git 历史；回退 `backend/app/routers/users.py` / `schemas.py` 的 `include=version` 增量并删除 `backend/tests/test_stage3_plugin_lookup.py`（无其他调用方）；`.gitignore` 移除旧插件条目并新增 `server-mod/build/`、`.gradle/`、`run/`。后端 lookup 恢复原精确 `{"uuid":"...","models":[{"id":1,"name":"..."}]}` 契约（`X-API-Key`、401/422、有效授权过滤、脱敏不变）。
- **模块与构建**：新增 `server-mod/`，modId `ysm_platform_server`，版本 0.1.0；Forge 1.20.1-47.3.0 基线（47.4.x 仅兼容说明 / 可选验证，不阻塞）；JDK 17（64 位）+ ForgeGradle 6.0.54 + Gradle 8.8 + official mappings 1.20.1 + `reobfJar`；foojay 0.7.0；`gradle.properties` 无本机 JDK 路径（`JAVA_HOME` 或仓库外用户级 `org.gradle.java.home` 提供 JDK17，见 `README.md` / `server-mod/README.md`）。`META-INF/mods.toml`：modId `ysm_platform_server`、`displayTest="IGNORE_SERVER_VERSION"`、forge `[47,)`、minecraft `[1.20.1,1.21)`；`pack.mcmeta` pack_format 15。产物 `server-mod/build/libs/ysm-platform-server-mod-0.1.0.jar`（约 53 KB，不含 Forge / Gson / NightConfig）。
- **仅专用服务器**：`@Mod` 构造检查 `FMLEnvironment.dist == Dist.DEDICATED_SERVER`；物理客户端 / 集成服务器只打印禁用说明，不注册事件、不读配置、不查询、不开通道。`mods.toml` `IGNORE_SERVER_VERSION` 使未装模组的客户端不显示红叉。
- **配置（`config/ysm_platform_server.toml`，首次启动自动生成带中文注释）**：`api_base_url=""`、`api_key=""`、`lookup_timeout_seconds=3`（1..60）、`cache_seconds=300`（0..86400）、`failure_cache_seconds=15`（0..3600）、`max_concurrent_requests=2`（1..16）、`max_queued_requests=32`（0..1024）、`notify_ops=true`、`require_online_mode=true`。NightConfig TOML（Forge 自带）读取；缺失键追加不覆盖已有值；非法值回退默认并输出不含 Key 值的配置提示；非法 URL / Key 禁用远程查询；`ServerSettings.toString()` 固定 `apiKey='***'`；配置 / 日志 / 命令 / 状态 / 异常不含 Key 原文。`config` 目录由 Forge `FMLPaths.CONFIGDIR` 提供。
- **正版在线守卫**：`MinecraftServer#usesAuthentication()` 检测 online-mode；`require_online_mode=true` 且离线 → 启动 / reload WARN `检测到服务端 online-mode=false：不支持离线 UUID，仅正版在线；已拒绝自动查询与管理员查询（不会伪造玩家 UUID）`；`onlineModeAccepted=false`，`onPlayerJoin` 不调用 lookup，`/ysmplatform lookup` 明确拒绝，`/ysmplatform status` 显示未通过且不探测；`require_online_mode=false` 仅测试用，显式警告不推荐 / 离线模式 UUID。始终使用服务端 `ServerPlayer#getUUID()`，不信任客户端自报 UUID。
- **进服查询 / HTTP / 缓存 / 降级**：`PlayerEvent.PlayerLoggedInEvent`（FORGE EVENT_BUS，实例监听）→ `event.getEntity() instanceof ServerPlayer` → `getUUID()` / `getGameProfile().getName()` → `PlatformRuntime.onPlayerJoin` → `LookupService.lookup(uuid,false)` 立即返回 `CompletableFuture`，HTTP 在守护线程池（JDK17 `HttpClient`，HTTP/1.1，`Redirect.NEVER`，超时 `lookup_timeout_seconds`）执行，不阻塞服务器主线程；`GET {api_base_url}/api/users/lookup/{uuid}`，头 `X-API-Key`、`Accept: application/json`、`User-Agent: ysm-platform-server-mod/0.1.0 (Forge 1.20.1)`；Gson 严格校验 `uuid` 等于请求、`models` 数组、正整数 id、非空名称，忽略额外字段；响应体上限 1 MiB；状态 SUCCESS / UNAUTHORIZED(401) / HTTP_ERROR / TIMEOUT / UNREACHABLE / INVALID_RESPONSE / NOT_CONFIGURED / RATE_LIMITED / INTERRUPTED / SHUTDOWN。成功 TTL `cache_seconds`、可缓存失败短 TTL `failure_cache_seconds`、同 UUID in-flight 去重、固定并发 + 有界队列（容量 0 `SynchronousQueue`）拒绝即 `RATE_LIMITED` 不缓存、`probe()` nil UUID 强制实时不写缓存、`close()` 完成为 SHUTDOWN 并清缓存。失败安全 WARN（不含 Key / 原始响应体）并降级，不踢人、不阻止进服、不向玩家 / OP 发失败消息；限流 / 回调异常同 UUID 60 秒日志节流；成功回调经 `MinecraftServer#execute` 切回主线程。`notify_ops=true` 时仅向在线 OP（权限等级 ≥2，`ServerPlayer#hasPermissions(2)`）发送一行 `[YSM 平台] 玩家 <名>（<uuid>）进服查询成功：已授权 N 个模型：...`（模型名清理 `§` / 控制字符、截断、最多 8 个；0 个提示当前没有已授权模型），不发普通玩家、不广播；`notify_ops=false` 静默。
- **管理员命令（Brigadier `/ysmplatform`，OP 权限等级 ≥2；注册 `.requires(source.hasPermission(2))` + `AdminCommandHandler` 二次校验；控制台可用）**：
  - `lookup <在线玩家名>`：离线守卫未通过拒绝；玩家不在线 / 后端未启用提示；否则强制实时刷新查询，异步完成后主线程只回复命令执行者（`sendSuccess(..., false)`）：玩家名 / UUID / 耗时 / `已授权模型（N 个）：` / ` - #id 名称`；空模型 / 失败安全提示；不发 OP 通知、不含 Key。
  - `status`：版本 / 正版在线校验结果 / 后端查询开关 / API 地址 / API Key 仅“已配置（已脱敏，不显示）/未配置”/ 超时缓存并发队列通知 OP / 缓存条目与统计 / 配置提示；在线校验通过且后端启用时异步 `probe()` 回报 `后端探测：可达，API Key 有效（HTTP 200，耗时 ... ms）` 或 `后端探测：失败 —— <安全原因>（耗时 ... ms）。已降级：不踢人、不阻止进服。`；未通过时拒绝探测并说明。
  - `reload`：重读 TOML、重新评估在线守卫、新建 `LookupService` 并关闭旧服务 / 清缓存；格式 / 应用异常保留旧配置与旧服务并回复失败；成功回复脱敏摘要、缓存已清空、警告与配置提示。
- **Phase 3A 明确不做（本阶段未实现）**：不下载 / 不放置 / 不修改任何服务端模型文件；不自动执行任何 `/ysm` 指令（`/ysm model reload` / `/ysm auth` / `/ysm model set` 等均不调用）；不自动切模；不修改 `client-mod/`；不注册任何自定义频道 / 不发送 payload / 不通知客户端网络；不解析 / 不伪造 YSM 协议、不引用 YSM 类；不做 DRM / 强控；不做支付 / 订单 / 抽成。后续可选服务端模型准备（默认关闭、需新增后端“API Key + 目标 UUID 有效授权”受控下载接口、默认不自动 `/ysm auth`、`/ysm model reload` 仅未来显式配置且默认关闭、写 `custom/` 可能被本服 YSM 玩家拿到 / 使用的风险需服主显式确认）与自有 Forge SimpleChannel 通知客户端（需升级 `client-mod`）均不实现；只依赖已装客户端现有进服同步。YSM 原生同步结论 / issue #444 待真实环境手动验收记录在 `STAGE3_RESEARCH.md`。
- **验证**：后端全量 **135 passed, 46 warnings**（清理回退后）；`client-mod` 强制重跑 **51 passed + 1 skipped**、BUILD SUCCESSFUL（未改）；`server-mod` clean build **BUILD SUCCESSFUL**、JUnit **39 passed**（`ServerSettingsTest` 7、`LookupServiceTest` 13、`AdminCommandHandlerTest` 9、`PlatformRuntimeTest` 10，0 failed / 0 skipped）；真实 Forge 1.20.1-47.3.0 专用服务器（`gradlew runServer` 临时目录，`online-mode=true`，Java 17）冒烟：模组加载、生成默认 TOML 配置、RCON 执行 `/ysmplatform status` / `reload` / `lookup Steve`（离线玩家）输出正常脱敏、`stop` 正常停服；`node --check backend/app/static/app.js` 通过。待手动验收：真实正版玩家进服 + 真实后端 API Key 探测 / 在线玩家 lookup、Forge 47.4.x（可选）、YSM 2.6.5 + 多客户端原生同步与 issue #444、后续可选功能（未实现）；真实 Microsoft OAuth / 阶段二图形客户端验收仍按原清单。

## 19. 阶段三 Phase 3B 实际状态：服务端自动下载模型 + 自动 YSM 原生授权与刷新（`server-mod/` 0.2.0，2026-12-30 完成）

> **历史说明**：Phase 3B（0.2.0）的立即清理无引用文件 / `rescan` 直接删除语义已被 Phase 3C（0.3.0）宽限期 `pending_cleanup` 队列取代；当前有效规格见第 20 节与更新后的 `server-mod/README.md`。本节保留 Phase 3B 查询 / 下载 / 原生授权 / 合并刷新实现记录。

- **方向修正**：Phase 3A 只查询 / 缓存 / 管理员命令；Phase 3B 按用户要求在独立服务器上自动下载 / 校验 / 放置平台授权模型，并自动调用 YSM 服务端原生命令完成授权与刷新。`client-mod/` 保持现有个人下载 / 提示逻辑不变（不自动执行 YSM 指令）；仍为“防小人不防君子、不做 DRM”。
- **后端增量（`backend/app/routers/server.py`，`main.py` 注册，`schemas.py` 新 schema）**：
  - `GET /api/server/lookup/{minecraft_uuid}`（仅 `X-API-Key`）：只返回该 UUID 有效授权且模型可用的完整描述：`id,name,version,source_type,file_size,sha256_hash,download_url,requires_api_key`；私有模型对已授权 UUID 可用；未授权 / 其他 UUID 不返回；上传模型 `download_url=/api/server/models/{id}/download?player_uuid=<canonical>` / `requires_api_key=true`；外链模型在此受保护接口才返回原始 URL / `requires_api_key=false`；公开接口 / 旧 `/api/users/lookup` / 客户端接口不出现下载地址 / 外链 / 哈希。
  - `GET /api/server/models/{model_id}/download?player_uuid={uuid}`（仅 `X-API-Key`）：仅上传模型；二次校验模型可下载且该 UUID 有效授权；无授权 / 过期 / 删除 / 不存在统一 404；本地文件缺失 404 不泄露路径；外链 409；成功流式返回 + `X-Content-SHA256` + `Cache-Control: no-store`；日志不含 Key。
  - 旧 `/api/users/lookup/{uuid}` 精确 `{uuid,models:[{id,name}]}` 契约 / 既有测试不回归；客户端令牌 / 网页 JWT 未改；阶段一 / 二功能保留。
- **YSM 2.6.5 调研结论（详见 `STAGE3_RESEARCH.md`）**：
  - 服务端递归扫描 `config/yes_steve_model/{builtin,custom,auth}/`；`auth/` 下模型才标记 `isAuth=true`，平台模型放在 `config/yes_steve_model/auth/ysm-platform/platform-<平台模型id>.ysm`。
  - `.ysm` 模型 ID = 相对扫描根目录的路径（含 `.ysm`，`/` 分隔）；平台模型 YSM ID = `ysm-platform/platform-<平台模型id>.ysm`。
  - 真实授权命令：`ysm auth <targets> add|remove <model_id>` / `all` / `clear`，权限 ≥2、控制台级 4 可用；`<targets>` 是 `EntityArgument.players()` 在线玩家名 / 选择器，不是离线 UUID；`add` 要求模型 ID 已在 YSM `serverModelInfo`；模型 ID 含 `/` 必须加引号（未加引号实际报 trailing data）。
  - 真实重载命令：`ysm model reload` 控制台可用，异步执行（先返回 `Starting to reload...`，约 1s 后服务端日志 `All models have been reloaded`）；实际完成消息发服务器日志而非发起命令 source；忙碌反馈 `one another reloading task in progress` / `已有其它重载任务正在进行`。本模组因此先合并重载并观察真实完成日志，再授权；不依赖 YSM 内部类 / 协议。
  - 命令 `all` / `clear` 会误改服主手动授权，本模组只对清单记录的平台模型与平台授予的玩家授权执行 `add` / `remove`。
  - YSM 原生客户端同步 issue #444 仍为待真实多客户端验收风险，不阻塞自动化交付。
- **服务端模组 0.2.0 实现**：
  - 配置新增：`auto_download_models=true`、`auto_auth_enabled=true`、`auto_reload_enabled=true`、`keep_unreferenced_models=false`、`download_timeout_seconds=60`、`max_model_size_mb=100`、`reload_debounce_ms=1000`、`reload_timeout_seconds=30`；保留 Phase 3A 的 `api_base_url / api_key / lookup_timeout_seconds / cache_seconds / failure_cache_seconds / max_concurrent_requests / max_queued_requests / notify_ops / require_online_mode` 与默认安全值；缺失键追加注释不覆盖已有值；Key 日志 / 命令 / 状态 / 异常 / 清单永不打印。
  - `LookupService` 请求 `/api/server/lookup/{uuid}` 并严格解析完整元数据；`ModelDownloadService` 异步下载到同目录临时文件，平台地址带 `X-API-Key` 且不跟随重定向，外链不带平台 Key 可跟随重定向；校验 `.ysm` 目标名 / Content-Length / 声明大小 / 实际大小 / SHA-256 / YSGP v1-v3 头；失败清理临时文件不碰旧目标；`YsmFileValidator` / `FileHashes`。
  - `ModelSyncService`：对每个授权模型比对平台清单 + `auth/ysm-platform/platform-<id>.ysm` 的大小 / SHA-256，正确则复用不下载；缺失 / 不一致 / 作者更新时下载并在服务端线程再次校验后 `ATOMIC_MOVE` 替换、更新清单；同模型同版本 `inFlightDownloads` 并发去重；下载 / 校验失败保留旧文件与旧清单、不授权 / 不重载；目标存在但不在清单（服主文件）拒绝覆盖、不下载不授权；只清理清单记录且无平台玩家引用（`keep_unreferenced_models=false` 时）的平台文件，绝不删服主文件。
  - `PlatformManifest` + `ManifestStore`：`config/ysm_platform_server_manifest.json` 持久化平台管理模型（id/name/version/sourceType/size/sha256/relativePath/ysmModelId/updatedAt）与每 UUID 的平台已授予 YSM 模型 ID 集合；原子写、坏清单备份 `.corrupt-<ts>.bak` 并空清单启动且不删已有文件。
  - `ReloadCoordinator`：按 `reload_debounce_ms` 将多玩家 / 多模型 / 短时间批次合并为一次 `ysm model reload`；处理忙碌重试 / 超时 / 失败降级；文件变化先合并重载，Log4j root appender 捕获真实完成 / 失败日志后执行 auth add；纯授权变更 / 撤销清理后必要时合并刷新一次；失败不崩服、不误记授权。
  - 自动授权：服务端控制台级 `CommandSourceStack`（`MinecraftServer#createCommandSourceStack().withSource(捕获 source)`，权限 4，不是玩家 OP 伪造）执行 `ysm auth <在线玩家名> add|remove "<ysmModelId>"`；玩家中途离线 / 命令失败 / not exist 不记入清单；始终不 `all` / `clear`；`auto_auth_enabled=false` 不修改 YSM 授权 / 不清理文件。
  - 更新 / 撤销 / 删除：作者更新同平台 id 的新 version/hash/size → 重新下载校验替换同路径 → 合并重载 → 自动 add 刷新（YSM ID 稳定）；授权撤销 / 过期 / 模型删除 → 下次进服或手动 sync 时 remove 旧 YSM ID → 无其他平台引用则按策略删除平台文件与清单 → 必要时合并刷新；仍被其他平台玩家引用则保留；`keep_unreferenced_models=true` 保留文件与清单；不触碰服主手动模型 / 手动 YSM 授权。
  - 管理员命令 `/ysmplatform`（OP 权限 ≥2，注册 `.requires` + 处理器二次校验）：`lookup <player>`（仅查询展示）、`sync <player>`（真实查询 → 下载校验 → 重载 → 授权 / 撤销 → 清理 → 必要时刷新，异步回复摘要）、`rescan`（重扫平台清单 / 文件：缺失 / 损坏报告、按保留策略清理平台未引用文件、必要时合并刷新）、`status`（版本 Phase 3B / 在线守卫 / 后端状态与脱敏 Key / lookup 缓存统计 / 三个 Phase 3B 开关 / YSM 加载及版本 / 平台管理模型 / 授权记录 / 待刷新等待 / 重载中 / 活动中同步 / 最近错误）、`reload`（重读 TOML、重建查询服务、清查询缓存，不自动重载 YSM）。列表目标 / 模型名称清理控制字符；输出不含 Key / 原始响应体 / 本机路径。
  - `server-mod/` 版本 0.2.0；`mods.toml` 仍 Forge 1.20.1 / `displayTest="IGNORE_SERVER_VERSION"` / forge `[47,)` / minecraft `[1.20.1,1.21)`；仅专用服务器启用；不引用 YSM 内部类，不注册频道 / payload，不自动切模；不改 `client-mod/`；不做 DRM / 支付 / 订单 / 抽成。
- **验证**：后端全量 **139 passed, 46 warnings**（135 + `tests/test_stage3b_server_download.py` 4 项）；`server-mod` clean build **BUILD SUCCESSFUL**、JUnit **64 passed**（配置 7、lookup 14、下载 4、清单 3、同步 14、管理员命令 11、运行时 11；0 failed / 0 skipped），产物 `server-mod/build/libs/ysm-platform-server-mod-0.2.0.jar`（约 126 KB）；`client-mod` 强制重跑 **51 passed + 1 skipped**（未改）；真实 Forge 1.20.1-47.3.0 正式 Installer 专服 + 实际 YSM 2.6.5 jar 临时冒烟：YSM 加载、真实 `.ysm` 放 `auth/ysm-platform/` 后缓存 26→27；RCON 验证 `ysm model reload` 控制台可用 / 约 1s 异步完成、模型 ID 需加引号；Phase 3B `status` 显示版本 0.2.0 / YSM 2.6.5-forge+mc1.20.1 / 平台模型 1 / 三开关 true；`rescan` 清理无引用平台模型 → 一次真实重载 → Log4j 捕获完成 → `success=true errors=0 reloadRequested=true` → 状态待刷新 0 / 重载中 false，YSM 缓存回到 26；`reload` 正常补齐配置键；`sync` 在无在线玩家时明确提示；无 Key 泄露。真实正版玩家自动进服下载 / auth add/remove / 游戏内可见性 / 多客户端 issue #444 待手动验收（步骤见 `server-mod/README.md` 第 8 节与 `README.md` 第 25.6 节）。

## 20. 阶段三 Phase 3C 增量：无人授权平台管理模型宽限期自动清理（`server-mod/` 0.3.0，2026-12-30 完成）

- **范围**：在既有 backend / client-mod / server-mod 增量修改；保留 Phase 3A 查询 / 缓存 / 管理员命令与 Phase 3B 自动下载 / 校验 / 原子放置 / 自动 `ysm auth` / 合并 `ysm model reload` / 作者更新替换 / 平台清单；不重写现有模块；不删除后端源文件、不删除客户端本地文件、不删除服主手动放入的服务端 YSM 文件 / 手动授权；不修改 / 不重打包 `.ysm`，不碰 `<free>` / `<hash>`，不做客户端广播，不伪造 YSM 协议；不 push。
- **清单与引用（`PlatformManifest` / `ManifestStore`，`config/ysm_platform_server_manifest.json`）**：
  - 平台管理模型持久化：`platformId, name, version, sourceType, fileSize, sha256`（平台原始 SHA-256）、`relativePath, ysmModelId, updatedAt, downloadedAtMillis, cleanupState(active|pending_cleanup), zeroReferencedAtMillis, cleanupDueAtMillis, cleanupCanceledAtMillis, knownReferencingPlayerUuids`。
  - `players`：每 UUID 的平台已授予 YSM 模型 ID（清理原生 auth 残留用）；`knownAuthorizations`：每 UUID 最新成功 lookup 观察到的授权平台模型 ID 集合 / 玩家名 / 更新时间（已知引用权威来源，包括暂未管理的模型 id）。
  - 旧 Phase 3B 清单（JSON 无 `knownAuthorizations` 字段）加载时从旧平台 YSM 授权迁移一次已知引用；新格式中平台 YSM 残留授权不会复活已知引用。损坏清单备份 `.corrupt-<时间>.bak` 并空清单启动，不删除任何已有文件。
  - 更新时机：自动进服 lookup 成功（`syncPlayer` 先记录观察）、手动 `/ysmplatform sync <在线玩家>`、管理员 `/ysmplatform lookup <在线玩家>` 成功（仅观察不下载）、玩家进服 / 退出更新在线状态并触发清理检查；退出不移除已知授权引用。授权结果有模型 → 加入 / 更新 UUID 引用并在 pending 时取消待清理；不再包含 → 移除引用；引用数归零且 `keep_unreferenced_models=false` 且未 pending / 未人工取消固定 → 标记 `pending_cleanup`，记录 0 引用时间与 `now + cleanup_grace_millis` 到期时间，**不立即删除**；再次归零重置宽限期；`cleanup cancel` 固定为 active（`cleanupCanceledAtMillis>0`）直到新授权引用加入清除固定、未来再次归零才重新 pending。
  - **明确限制**：只追踪本服务端来过 / 成功查询过的已知玩家；“无人授权 / 引用数为 0”只表示本服已知玩家中无该模型的有效引用，**不代表全站所有注册用户均无授权**，离线玩家的平台后台撤销在下一次成功查询前不可知；平台不观察 / 不删除服主手动授权 / 文件、客户端本地缓存、后端源文件。
- **配置（默认值 / 允许范围）**：
  - `auto_cleanup_enabled = true`（bool）：false 时不删除任何模型（定时 / 进服退出 / cleanup run / stop 均不执行）。
  - `cleanup_grace_days = 3`（double 0..3650，默认 3 天；支持小数如 0.001 天≈86.4 秒 / 0.000011574 天≈1 秒用于测试；0 到期立即但仍只在变为 0 后的清理检查删除，不会归零同一刻立即删）。
  - `cleanup_check_interval_hours = 6`（double 0.0001..168，默认 6 小时；支持小数用于测试；调度下限 100ms）。
  - `cleanup_on_server_stop = false`（bool）：true 时服务器正常停止事件执行一次已到期清理；跳过 YSM reload（下次启动扫描生效）；仍遵循 auto_cleanup_enabled / keep / 宽限期 / 引用 / 在线残留条件。
  - 既有 `keep_unreferenced_models`（默认 false）：true 为永久保留覆盖，零引用不进入待清理、不自动删除；既有 `auto_reload_enabled` 仍控制删除后合并 reload；配置非法值回退默认并产生不含 Key 的提示；旧 TOML 自动补齐带中文注释新键不覆盖已有值。
- **触发与执行（`ModelSyncService` 服务端线程状态机）**：
  - 触发：`PlayerLoggedInEvent` / `PlayerLoggedOutEvent` → `PlatformRuntime.onPlayerJoin/onPlayerLogout` → `onPlayerPresence` 在线集合 + 已到期检查；`cleanup_check_interval_hours` 周期定时检查（每次完成按当前配置重排）；`/ysmplatform cleanup run`；`cleanup_on_server_stop=true` 的 `ServerStoppingEvent`（`runtime.close` → `onServerStopping`）；`/ysmplatform reload` → `onConfigurationReloaded` 重排定时器并按新 keep / 开关策略重评零引用旧模型；`rescan` 只标记零引用旧模型 pending 不直接删；`cleanup status` 只读。
  - 前置：`auto_cleanup_enabled=true`、`keep_unreferenced_models=false`；只处理清单中 `pending_cleanup` 且 `cleanupDueAtMillis <= now`；若清理前发现 `knownReferenceCount>0` 则取消 pending 并保留（再次确认引用为 0）。
  - 路径安全：必须匹配 `ysm-platform/platform-<数字>.ysm` 且解析位于 `config/yes_steve_model/auth/ysm-platform/`，否则报告错误跳过，不删除任何清单外 / 越界文件。
  - YSM auth 残留：仅遍历清单 `players` 中仍含该模型 `ysmModelId` 的平台授权记录；仅当玩家在在线集合且 `ServerHost.findOnlinePlayer(playerName)` 返回相同 UUID 时，使用服务端控制台级命令源执行真实 `ysm auth <玩家名> remove "<ysmModelId>"`（带引号，权限 4；绝不 `all`/`clear`，不碰服主手动授权）；成功移除该玩家授权记录 / 空记录并计数 `removedGrants`；命令失败记错并保留 pending；任一残留玩家离线 → 整个模型本次延后（`deferred`、日志 `result=deferred_offline_residual_auth`、不假造离线目标、文件保留 pending 直到玩家上线 / 定时 / 手动 run / stop 重试）。清理自身不受 `auto_auth_enabled` 阻止。
  - 删除：`Files.deleteIfExists(target)` 仅平台清单内目标；缺失视为已清理并移除清单；成功 INFO 记录 `modelId` / `ysmId` / `path` / `knownRefs=0` / `zeroReferencedAt` / `cleanupDueAt` / `graceDays` / `fileExisted` / `result=success`；失败 WARN / 最近错误记录 `result=delete_failed error=<类名>`、保留 pending / 清单 / due 并保存已完成的残留 auth 状态，下次重试不崩服。
  - 合并刷新：同次检查全部到期模型依次处理；只要至少一个模型从清单移除（文件删除或已缺失）且 `auto_reload_enabled=true` + YSM 加载 → `ReloadCoordinator` 合并一次 `ysm model reload`（真实日志捕获 / 忙碌重试 / 超时降级沿用 Phase 3B）；`auto_reload_enabled=false` / YSM 未加载提示手动 / 下次启动生效；stop 清理跳过 reload 并日志说明下次启动扫描。
- **管理员命令（OP 权限 ≥2；保留 `lookup|sync|rescan|status|reload`；`cleanup` 注册 `.requires` + 处理器二次校验）**：
  - `/ysmplatform cleanup status`：自动清理开关 / keep / 宽限期 / 检查间隔、平台管理模型数、已知玩家数、待清理数；逐项模型 `#id` 名称、ysmId、相对路径、已知引用数、剩余宽限期（天 / 时 / 分 / 秒）、0 引用时间、到期时间，并提示“只追踪本服务器来过/查询过的玩家；0 引用不代表全站注册用户均无授权”；无待清理显示明确提示。
  - `/ysmplatform cleanup run`：手动执行已到期清理（仍遵循宽限期 / 清单 / 引用 / 保留 / 开关 / 残留处理）；异步回复 `CleanupReport` 摘要（pendingChecked / cleanedModels / removedFiles / removedGrants / deferred / errors / reloadRequested / message + 错误）。
  - `/ysmplatform cleanup cancel <model>`：选择器支持平台数字 id / `platform-<id>.ysm` / 相对路径 `ysm-platform/platform-<id>.ysm` / 完整 YSM 模型 ID（greedy string / 可带引号）；清除 pending 状态与时间并记录 `cleanupCanceledAtMillis` 固定，未知或非 pending 明确失败；新授权引用清除固定后未来再次归零可重新 pending。
  - `status` 显示清理配置摘要与待清理模型数；`lookup` 成功更新已知引用；`reload` 输出新清理配置；`rescan` 对零引用旧模型只入队 pending。
- **顺带确认**：`server-plugin/` 无跟踪 / 未跟踪 / ignored 残留；全仓源码无修改 `.ysm` `<free>` / `<hash>` 的代码（grep 无命中；仅只读文件头 / 哈希校验）；登录页 `backend/app/static/index.html` pill / 功能说明 / 侧边栏过时“阶段一”文案改通用（`模型授权 · 正版验证 · Forge 服务端自动同步` 等），FastAPI `main.py` 描述与 `app.js` 注释改通用；`.gitignore` 实际 `git check-ignore` 验证数据库 / storage / uploads / `.env` / `.venv` / `.test_runs` / Gradle 缓存 / build / run 全部忽略，无本机 JDK 绝对路径 / 临时 Token 入库；`client-mod/` 未改，本轮后端无 API 逻辑改动、仅过时文案。
- **验证**：`server-mod` clean build **BUILD SUCCESSFUL**，JUnit **77 passed**（配置 8、lookup 14、下载 4、清单 4、同步 / 清理 21、管理员命令 14、运行时 12；0 failed / 0 skipped）；产物 `server-mod/build/libs/ysm-platform-server-mod-0.3.0.jar`（152,252 字节，reobf，mods.toml 0.3.0）。后端全量 **139 passed, 46 warnings**（过时文案修改后实际回归）；`client-mod` 强制重跑 **51 passed + 1 skipped**（未改）；`node --check backend/app/static/app.js` 通过。真实 Forge 1.20.1-47.3.0 正式 Installer 专服 + 实际 YSM 2.6.5 jar（临时 ignored 目录已清理）：0.3.0 加载 / 旧配置补齐四清理键；预置真实 `.ysm`（2,495,016 字节）待清理且已过期 / 已知引用 0 → `/ysmplatform cleanup status` 显示配置 / 待清理模型=1 / 路径 / 已知引用 0 / 剩余宽限期 / 0 引用与到期时间；`/ysmplatform cleanup run` → 真实清理成功日志（含 modelId=3 / ysmId=ysm-platform/platform-3.ysm / path / knownRefs=0 / zeroReferencedAt / cleanupDueAt / graceDays=3 / fileExisted=true / result=success）→ `ysm model reload` 日志被捕获（All models have been reloaded, use time: 669.016ms）→ 清理报告 `success=true pendingChecked=1 cleanedModels=1 removedFiles=1 removedGrants=0 deferred=0 errors=0 reloadRequested=true`；随后 status 平台管理模型 0 / 待清理 0 / 重载中 false，清单清空（models/players/knownAuthorizations {}），目标文件删除，YSM `cache/server` 回到 26；`reload` 正常，日志无 Key。真实正版玩家进服自动下载 / auth add/remove / 清理在线残留与多客户端可见性仍需真实游戏会话按 `server-mod/README.md` / `README.md` 第 26.6 节手动验收。

## 21. 收尾修改：账号硬删除 + API Key 永久删除 + 真实管理员可登录（2026-12-30）

- **账号软删除保持**：`DELETE /api/admin/users/{user_id}` 仍为软删除（`deleted_at`/`status=deleted`，可恢复，保留审计与通知）；活跃与已软删除账号行在后台均提供「永久删除」。
- **账号永久删除（硬删除）**：`DELETE /api/admin/users/{user_id}/permanent`，仅管理员可执行（非管理员 403）；必须强二次确认 `confirm=true` + `acknowledge_immediate=true` + `confirm_text` 精确匹配 username / minecraft_name / 数字 id（否则 422 `confirmation_required` / `confirmation_immediate_required` / `confirmation_text_mismatch`）；前端红色勾选项文案“我确认永久删除，不可恢复”。
- **硬删除保护**：不能永久删除最后一个活跃管理员（`role=admin,status=active,deleted_at IS NULL` 排除目标后无其他 → 409 `last_admin`）；不能硬删除名下仍有未处理模型（active / pending_delete 等不在 taken_down/deleted/purged）的账号（409 `author_has_models`，count 为数量）；因 `models.author_id` 为 `ON DELETE RESTRICT` 审计外键，若仅剩 taken_down/deleted/purged 的历史模型行也无法物理删除 users 行，同样 409 `author_has_models` 并提示先转移这些模型的作者（不报 500、不删除模型 / 版本 / 授权审计）；管理员可删除自己，但仅当还有其他活跃管理员，前端显示明确警告并在成功后清除本地登录态退出；否则按 last_admin 拒绝。
- **硬删除行为**：`services/accounts.py::hard_delete_user` 在同一事务内物理删除 users 行；显式物理删除该账号 client_tokens（旧客户端令牌立即 401）、notifications（`user_id == target.id`，或 `user_id IS NULL AND player_uuid == target.minecraft_uuid`；不影响其他账号通知且不回填新账号）、oauth_login_codes；`authorizations.user_id` 置 NULL，授权按 `player_uuid` 保留（同 UUID 重新注册可继承残留授权；如需取消先/后在模型授权管理撤销，文档说明）；不删除模型文件 / 其他账号；用户名、显示名、UUID 占用随行删除释放，同 UUID / 用户名可重新注册 / 登录；旧 JWT 行不存在返回 401；SQLite `users` 表 `sqlite_autoincrement=True`（PostgreSQL 序列）保证硬删除后不会复用旧 user id，旧 JWT 不会命中新账号；日志仅记录 user_id / operator_id / 自删标志 / 清理计数，无敏感数据。
- **API Key 永久删除**：`DELETE /api/admin/api-keys/{key_id}`，仅管理员（非管理员 403；不存在 404）；强二次确认 `confirm=true` + `acknowledge_immediate=true` + `confirm_text` 匹配名称 / 前缀 / 数字 id；前端红色勾选“我确认永久删除此 API Key，不可恢复”，说明数据库仅存不可逆哈希、不可恢复、立即失效；启用中或已禁用均可物理删除（204 空响应），列表不再显示，后续 `/api/users/lookup/*`、`/api/server/lookup/*`、受控下载等返回 401；不影响其他 Key；前端每行新增「删除」按钮。
- **真实管理员提升 / `BOOTSTRAP_ADMIN_MINECRAFT_UUID`**：首次 OAuth 新账号仍为 admin（既有）；OAuth 登录成功时对同 UUID 已存在、已验证、未删除、非 disabled 账号（含 active player）提升为 admin / active 并保留同一 user_id/用户名/显示名/授权，不重复创建；启动 lifespan 在初始化后对已存在 active 且已验证账号执行启动自愈提升（不创建、不恢复 disabled/deleted/pending）；不修改 password_hash 或 OAuth 配置（system_settings 保留）。新增 CLI `python -m app.cli promote-admin --minecraft-uuid <uuid>` 与 `backend/scripts/promote_admin.py`（只提升已验证、未删除、active 现有账号；已 admin 幂等；不存在 / 未验证 / 非 active 安全拒绝返回 1；线上优先 `DATABASE_URL_UNPOOLED` direct + NullPool；不打印连接串 / 密钥）。
- **关闭开发测试登录**：本地 ignored `backend/.env` 已设 `DEV_TEST_LOGIN_ENABLED=false`、`SEED_TEST_ACCOUNTS=false`、`BOOTSTRAP_ADMIN_MINECRAFT_UUID=f6bf60f6-3856-4afd-a8e4-1249e8210bb2`；不删除测试账号数据、不删开关代码；本地 SQLite 实际数据检查活跃已验证账号 `id=8 username=ambiel_f6bf60 / minecraft_name=Ambiel / display_name=Ambiel / UUID f6bf60f6-3856-4afd-a8e4-1249e8210bb2 / role=admin / status=active`，`promote_admin.py` 实跑已确认；旧软删除 ambiel 墓碑保留；本地 `system_settings` OAuth 配置 `enabled=true`、Redirect URI `http://127.0.0.1:8000/api/auth/microsoft/callback` 等未丢。生产模式登录页：`dev-login/options` enabled=false/accounts=[]，密码登录、开发快捷登录、模拟微软登录、dev-test 管理接口全部 403；前端 `#dev-login-area` hidden 且快捷按钮清空，仅显示 `#oauth-login-area` / `#microsoft-login-btn`，无用户名密码表单；OAuth 未配置时只显示不可用提示，不回退测试登录。
- **真实 OAuth 验收检查**：`DEV_TEST_LOGIN_ENABLED=false`、`SEED_TEST_ACCOUNTS=false`、`BOOTSTRAP_ADMIN_MINECRAFT_UUID=f6bf60f6-3856-4afd-a8e4-1249e8210bb2`；后台 Microsoft OAuth 已启用且 Client ID / Tenant / Redirect URI 与 Azure 逐字符一致（本地 `http://127.0.0.1:8000/api/auth/microsoft/callback`，线上 `https://<domain>/api/auth/microsoft/callback`）；部署端同步环境变量并重启或运行 promote-admin 脚本后，清除旧浏览器 token，打开 `/admin/` 仅见 Microsoft 登录 → 官方登录 → 回调 `/admin/?oauth=success` → `/api/auth/me` 返回 `role=admin` / 指定 UUID / `minecraft_verified=true` 且 `/api/admin/settings` 200；OAuth 配置不丢失。
- **测试 / 提交**：新增 `tests/test_account_and_api_key_hard_delete.py` 8 项 + `test_identity_profile_oauth.py` 既有活跃账号 OAuth 提升 1 项；后端全量 **157 passed, 52 warnings**（原 148 项全部保留通过 + 9 项新增 / 扩展）；`node --check backend/app/static/app.js` 通过；`client-mod/` / `server-mod/` 未改动，既有 Gradle 测试正常无回归。文档 README 第 28 节 / PROGRESS 顶部收尾条目 / 本节。提交（本地不 push）：`stage3c: hard-delete accounts and API keys with verified admin bootstrap`（最终提交号见汇报）。

## 22. 同 SHA-256 模型重复上传提示与管理后台疑似重复标记（增量）

- **数据库与迁移**：`models.sha256_hash` 与 `model_versions.sha256_hash` 均无全局唯一约束 / 唯一索引；`init_database()` 仅幂等执行 `CREATE INDEX IF NOT EXISTS ix_models_sha256_hash ON models (sha256_hash)` 创建**普通非唯一索引**用于查重（ORM `Model.sha256_hash` 同步 `index=True`）。不修改数据库文件名 `yes.db`、表名/字段名、历史唯一索引（无）。对象文件继续按模型随机 UUID 路径 `models/<uuid>.ysm` 独立存储，不按 SHA 共享；删除/撤销其中一个不删除或修改另一个的文件、模型记录或授权。
- **重复判定范围**：计算完 SHA-256 后查询 `models.sha256_hash` 相同的其他模型，排除当前模型自身，并排除终态 `deleted / purged`（仅仍在生命周期中的模型参与提示 / 标记）。外链仅在能确定 SHA 时查重；只有 URL 且未提供 / 无法计算 SHA 时沿用原逻辑不强制查重。SHA-256 只代表内容可能相同，**绝不作为版权归属判断依据**，不自动覆盖、不自动合并作者、不自动共享授权、不自动下架。
- **结构化重复提示（HTTP 409）**：未带 `confirm_duplicate=true` 时 `detail` 含 `code`（默认 `duplicate_sha256_confirmation_required`；系统设置 `duplicate_sha256_block_upload=true` 时为 `duplicate_sha256_blocked`）、`message` 与 `duplicate_warning` 均为 `平台已存在内容完全相同的模型，请确认是否为本人作品或有权重复登记。`、`duplicate_sha256: true`、`duplicate_count`、`duplicate_models`、`blocked`、`confirm_required`。不创建/更新模型记录；文件上传路径被拒时立即清理本次新写入的独立对象（不触碰已有对象）。开启 `duplicate_sha256_block_upload=true` 时即使 `confirm_duplicate=true` 仍返回 409 `duplicate_sha256_blocked`。
- **作者可见摘要**：`duplicate_models` 项为 `{id,name,author_display_name,author_verified_badge,is_public,created_at}`；仅当已有模型 `is_public=true AND status=active` 时披露 `name`、作者 `display_name` 与正版验证徽标；非公开 / 非 active 模型只返回 `id`、`is_public=false`、`created_at`，`name / author_display_name / author_verified_badge` 为 `null`。永不返回 `download_url / local_path / cover_image_path / sha256_hash / 完整 UUID / 作者登录名`。
- **确认与成功响应**：`POST /api/models`（JSON `UrlModelCreate`）、`POST /api/models/upload`（multipart Form）、`PATCH /api/models/{id}`（JSON `ModelUpdate`，URL 内容变化时）、`POST /api/models/{id}/file`（multipart Form）接受 `confirm_duplicate=true`。默认配置（`duplicate_sha256_block_upload=false`）下确认后继续：仍生成新的独立 `Model` 行（不同 id、不同 `local_path`、独立版本快照）；创建 / 更新响应在 ModelOut 中返回 `duplicate_sha256: true`、`duplicate_warning`（同上文案）、`duplicate_count`、`duplicate_models`。未确认 / 取消不产生记录或版本；重新上传被拒时清理本次新对象且保留旧模型、旧版本、旧文件。
- **管理员疑似重复标记**：`GET /api/admin/models`、`GET /api/admin/models/{id}` 的 `AdminModelOut` 以及管理员调用 `GET /api/models` / `GET /api/models/{id}` 时返回 `duplicate_sha256, duplicate_warning, duplicate_count, duplicate_models`；管理员摘要始终含 `id,name,author_display_name,author_verified_badge,is_public,created_at`，不含下载地址/路径/哈希/完整 UUID。管理后台模型卡片显示 `疑似重复 N` 徽标并可展开查看同 SHA 摘要；编辑模型弹窗对管理员显示疑似重复详情；普通作者的列表 / 详情不填充他人重复摘要。
- **前端交互**：登记模型（上传 / 外链）与更新模型（重新上传 / 外链更新）请求统一经 `submitWithDuplicateConfirm`；收到 409 结构化重复提示时在表单内显示警告、已有模型摘要（非公开只显示最小提示）、勾选框“我确认有权登记/更新该模型”与“确认并继续”/“取消”按钮。取消或未勾选不会发起第二次请求，也不会创建/更新模型或改动封面；确认后重新提交并携带 `confirm_duplicate=true`（multipart 同步带该字段）。`duplicate_sha256_block_upload=true` 时提示被管理员阻止，不提供可绕过确认继续的按钮。
- **系统设置 / 管理后台**：`GET /api/admin/settings` 与 `PUT/PATCH /api/admin/settings` 增加 bool `duplicate_sha256_block_upload`（默认 `false`）；后台「系统设置 → 上传限制与版本保留」卡片增加“阻止相同 SHA-256 的重复内容上传”开关，保存立即生效。
- **验收测试**：`backend/tests/test_duplicate_sha256.py` 覆盖两作者同 SHA 默认确认流程 / 独立对象 / 删除互不影响、非公开已有模型不泄露敏感字段、不同 SHA 不提示、阻止开关未确认/已确认行为、更新文件与更新外链重提示并保留旧状态/新增版本、索引非唯一与迁移幂等、前端契约；原有测试中因新增设置字段与重复登记显式确认流程按新语义同步更新（见 `test_auth_admin.py`、`test_models_access.py`）。

## 23. GitHub Releases 模组下载 + 模型分享 / 自动授权领取链接（增量）

### 23.1 GitHub Releases 模组下载

- **公开接口**：`GET /api/mods/latest`（无需登录）→ `ModDownloadsOut`：`available: bool`、`client_url: str|null`、`server_url: str|null`、`version: str|null`（GitHub Release `tag_name`，如 `v0.3.0`）、`updated_at: str|null`、`release_url: str|null`、`releases_url: str`（`https://github.com/{repo}/releases`）、`message: str|null`。
- **配置**：`GITHUB_REPO` 默认 `Inaba-Am/ysm-model-platform`（环境变量 / Settings）；`GITHUB_TOKEN` 可选（只作为 GitHub API `Authorization: Bearer` 请求头提高限额，不写日志、不返回前端、不写仓库）。后端 `services/mod_releases.py` 调用 `https://api.github.com/repos/{repo}/releases/latest`，`Accept: application/vnd.github+json`、`X-GitHub-Api-Version: 2022-11-28`、`User-Agent: YSM-Platform/0.1`，超时 8 秒。
- **资产约定**：只匹配 `.jar`，排除名称含 `sources` / `javadoc`；客户端资产名包含 `ysm-client`；服务端资产名包含 `ysm-server` 或 `ysm-platform-server`（兼容当前实际产物 `ysm-platform-server-mod-0.3.0.jar`）。两个资产都找到且具有 `browser_download_url` 时 `available=true` 并返回下载地址；Release 404、缺少任一资产、GitHub 限流（403 + `x-ratelimit-remaining: 0`）、网络失败或格式异常均返回 200 + `available=false` + `message` + `releases_url`，不抛 5xx。
- **缓存**：模块级内存缓存按 repo 存储，TTL **600 秒**（10 分钟）；成功与降级结果均短时缓存；提供 `clear_release_cache()` 供测试 / 强制刷新使用。
- **前端**：登录页、公开作者页页脚、控制台侧边栏（管理员 / 作者 / 玩家共用同一 sidebar，位于底部状态上方）均有 `data-mod-downloads` 容器；`loadModDownloads()` 在 bootstrap 调用公开接口，渲染“客户端模组 / 服务端模组”按钮（直接打开 GitHub Release 资产下载 URL）、最新版 `版本`、更新时间及 Releases 页面链接；不可用时两个按钮禁用样式并显示“暂无可用构建” + 错误说明 + 前往 GitHub Releases。
- **已创建的首个 Release（Release ID `506196963`；Tag `v0.3.0`；published `2027-01-01T06:28:27Z`；不 push 代码）**：
  - Tag：`v0.3.0`；Title：`YSM Platform Client/Server Mods`。
  - 客户端资产：`ysm-client-0.2.0.jar`（74,683 字节；SHA-256 `b4a6d9e39d5a48bca21d799d22f551090f3fa553cade2e92587f382b2f9c4663`）。
  - 服务端资产：`ysm-platform-server-mod-0.3.0.jar`（152,287 字节；SHA-256 `76a2b85346fde95086cf5e3a6a2ba1511e30300b4fd525ad6797549f6e799db9`）。
  - 适用 Minecraft 1.20.1 + Forge 47.3.0 + YSM 2.6.5；Release Notes 包含客户端 0.2.0 / 服务端 0.3.0 版本说明与两个 JAR。
  - 实际 Release URL：`https://github.com/Inaba-Am/ysm-model-platform/releases/tag/v0.3.0`；两个资产已通过 GitHub API 上传并由公共 API 核验 `state=uploaded`，GitHub `digest` 与本地 SHA-256 一致。

### 23.2 模型分享 / 自动授权领取链接

- **数据表 / 迁移**：新增 `model_share_links(id, model_id FK models.id ON DELETE CASCADE, token_hash UNIQUE INDEX, token_cipher, token_prefix, enabled, claim_count, created_at, revoked_at)`；`token_hash` 用于查表、`token_cipher`（`SECRET_KEY` 派生 Fernet 加密）用于作者复制完整链接；每个模型当前仅一条 `revoked_at IS NULL` 记录，重新生成会将旧记录置 `enabled=false, revoked_at=now` 并新建记录，历史行保留。`oauth_states` 新增 `return_to VARCHAR(255) NULL`（旧库由 `init_database()` 幂等 `ALTER TABLE` 补列；SQLite 自动执行，Neon 需运行迁移/建表后生效）。新表由 `Base.metadata.create_all` 创建。
- **公网基础地址**：`Settings.public_base_url` 读取 `PUBLIC_BASE_URL` 环境变量默认空；后台 `system_settings.public_base_url` 可覆盖（即使为空也覆盖 env）；管理员 `GET/PUT/PATCH /api/admin/settings` 输出 `public_base_url` 与兼容别名 `PUBLIC_BASE_URL`，输入接受两者任一，校验 http/https 绝对地址、禁止 userinfo/query/fragment，规范化去末尾 `/`；后台「分享链接公网基础地址」卡片可保存。链接格式 `{PUBLIC_BASE_URL}/claim/{token}`；**不使用 request.base_url**。
- **作者/管理员管理 API（Bearer JWT + owner/admin 强制，非作者 403）**：
  - `GET /api/models/{model_id}/share-link` → `ShareLinkOut`：`model_id, exists, public_base_url_configured, public_base_url, share_url, token_prefix, enabled, claim_count, created_at, revoked_at, message`。未配置公网基础地址时 `share_url=null` 且 message 提示“管理员尚未配置公网基础地址，请联系管理员处理”。
  - `POST /api/models/{model_id}/share-link`：生成首个链接（201）；未配置公网地址 409 `public_base_url_not_configured`；已有当前链接 409 `share_link_exists`。
  - `POST /api/models/{model_id}/share-link/regenerate`：必须强二次确认 `ConfirmationRequest`（`confirm=true`、`acknowledge_immediate=true`、`confirm_text` 匹配模型名称 / ID）；未确认 422，不改变当前链接；成功后旧链接立即失效、新链接启用、claim_count 从 0 开始；未配置公网地址 409。
  - `PATCH /api/models/{model_id}/share-link` `{enabled: bool}`：禁用 / 启用当前链接；无当前链接 404 `share_link_not_found`。
  - token 为 `secrets.token_urlsafe(32)`（256-bit 随机），默认永久有效、不限领取人数。
- **公开安全预览**：`GET /api/share/{token}`（别名 `GET /api/claim/{token}/info`）无需登录；token 有效、enabled、未撤销、模型可用（`model_is_downloadable`）、作者 active 未删除未禁用时返回 `SharePreviewOut{id,name,description,version,cover_url,author_display_name,author_verified_badge}`；无效 / 禁用 / 撤销统一 404 `detail={code:"share_link_invalid", message:"链接已失效"}`，不返回模型敏感信息；预览永不包含 `download_url/local_path/sha256_hash/cover_image_path/file_size` 等。
- **领取 API**：`POST /api/claim/{token}`（必须登录 Bearer，绝不 GET 写库）：
  1. 按客户端 IP 简单内存滑动窗口限流（120 次/分钟；超限 429 `detail.code=rate_limited`）；token 高熵。
  2. 校验 active link / 模型可用 / 作者正常（否则 404 链接已失效）；当前用户必须 `minecraft_verified` 且有合法 `minecraft_uuid`（否则 403 `minecraft_not_verified`）。
  3. 已存在有效授权（active 或未到期 pending_revoke）→ 幂等返回 `already_authorized=true`，**不增加** `claim_count`。
  4. 不存在或旧授权失效 → 新建 / 复用并重置为 `Authorization(status=active, source="share_link", user_id=当前用户, player_uuid=验证 UUID)`；写 `authorization_granted` 站内通知；`ModelShareLink.claim_count += 1`；同一事务提交；唯一约束并发冲突时重读有效授权返回幂等结果。
  5. 返回 `ShareClaimOut`（安全预览字段 + `already_authorized`、`authorization_id`、`message`：“已获得模型「名称」授权” / “已拥有模型「名称」授权”）；不返回下载地址 / local_path / SHA / 文件大小；领取后用户通过既有授权下载 / 客户端令牌接口访问模型。
- **OAuth return_to**：`GET /api/auth/microsoft/login?role=...&return_to=/claim/{token}` 校验仅允许 `/claim/<20..128 位 URL-safe 字符>[/]`（拒绝绝对 URL、`//`、query、fragment、反斜杠、非 claim 路径），保存到 `oauth_states.return_to`；回调成功 302 到 `/claim/{token}?oauth=success`（无 return_to 保持 `/admin/?oauth=success`）；流程错误在已知 return_to 时也回到 claim 页并带 `oauth_error`；默认登录 / 普通后台流程不受影响。
- **前端流程**：`backend/app/main.py` 新增 `GET /claim/{token}`（及尾斜杠）返回同一 SPA `index.html`。`app.js` bootstrap 识别 `/claim/<token>`：处理 `oauth=success` 先兑换应用 JWT 并持久化，再 `POST /api/claim/{token}`；oauth_error 显示领取失败并给重新登录链接；未登录请求 `/api/auth/microsoft/status`，已启用则 `window.location.assign('/api/auth/microsoft/login?role=player&return_to=...')`；OAuth 未启用时显示安全公开预览与说明（调用 `/api/share/{token}`）；成功后显示“已获得模型「名称」授权”/“已拥有…”及“账号管理 → 客户端令牌 → /ysmplatform login 同步”指引；404/禁用/撤销显示“链接已失效”；401 清理登录态后重新走 OAuth；429 提示稍后重试。领取页从不展示下载地址 / SHA / 本地路径。
- **授权管理弹窗 UI**：`authz-modal` 新增 `#share-link-panel`；打开弹窗同时加载授权列表与分享链接；未配置 PUBLIC_BASE_URL 时输入框与按钮置灰并提示联系管理员；无链接时显示“生成分享链接”；已有链接显示当前 URL、复制按钮（只用 data-copy，不把网页 JWT 交给客户端）、状态（已启用 / 已禁用）、已领取人数、令牌前缀、重新生成（调用统一强确认弹窗，内容与后端确认要求一致；取消不调用 API）与禁用 / 启用按钮。授权来源显示新增“分享链接领取”。
- **测试**：新增 `backend/tests/test_mod_downloads_and_share_links.py` 4 项覆盖 Release 资产映射（排除 sources/javadoc、兼容 ysm-platform-server）、token 请求头不外泄、缓存命中与 404 / 缺资产降级、分享链接生成 / 校验 / 匿名安全预览 / 未登录 POST 401 / 未验证 403 / 私有模型领取 / 幂等计数 / 禁用启用 / 强确认重置与旧 token 失效 / 未配置 PUBLIC_BASE_URL 拒绝与提示 / 非作者 403、OAuth return_to 校验与 state 持久化、前端契约；既有测试 `test_platform_meta.py` 授权来源断言同步兼容 `share_link`，`test_auth_admin.py` 默认设置断言新增 public_base_url / PUBLIC_BASE_URL。验证结果：后端全量 **173 passed, 58 warnings**；`node --check backend/app/static/app.js` 通过；`scripts/sync_edgeone_backend.py --check` 通过（镜像 52 文件 + 新静态 bundle）；client-mod / server-mod 构建/测试保持通过。

## 24. 模型作者（原作者）/ 模型出处元数据 + 公开市场分类筛选（增量）

- **数据库字段与迁移**：`models` 新增两个可空字段 `model_creator VARCHAR(100)`（作品原作者，可与平台上传账号不同）与 `model_source VARCHAR(100)`（模型出处 / 分类）。两者均无默认值、无唯一约束；旧数据保持 `NULL`，不重写既有表名、字段语义或历史数据。`database.init_database()` 的 models 增量列清单包含这两个字段，本地 SQLite 与线上 PostgreSQL/Neon 均通过幂等 `ALTER TABLE models ADD COLUMN ... VARCHAR(100)` 补列；线上部署后使用 `DATABASE_URL_UNPOOLED` 执行一次 `python -m app.cli migrate-db`（或 `python scripts/migrate_db.py`）。
- **输入校验**：`utils.clean_model_creator` / `clean_model_source` 统一 trim；空字符串 / 全空白归一为 `None`（接口返回 `null`）；最长 100 字符；拒绝控制字符（`ord < 32` 或 `127`，含换行 / 制表符）；非字符串或超长 / 控制字符由 Pydantic / 表单解析返回 422，不产生模型记录或文件。字段是作者自愿填写的公开展示文本，不包含下载地址、存储路径或哈希。
- **写入接口**：`POST /api/models`（`UrlModelCreate`）、`POST /api/models/upload`（multipart Form）、`PATCH /api/models/{id}`（`ModelUpdate`）、`POST /api/models/{id}/file`（multipart Form）均支持可选 `model_creator`、`model_source`。创建 / 上传不传或传空保存为 `NULL`；`PATCH` 仅更新请求体中显式出现的字段（`model_fields_set`），未提交字段保持原值，显式空字符串 / `null` 清空为 `None`；`/file` 更新未提交字段同样保持原值，提交空字符串清空。旧客户端不传新字段不受影响。
- **返回字段**：`ModelOut`（作者 / 管理员 `/api/models` 列表与详情、更新响应）、`AdminModelOut`（`/api/admin/models` 列表与详情）与 `MarketModelOut`（公开市场列表 / 详情、公开作者资料页）新增 `model_creator` / `model_source`（`str | null`）。`/api/models/mine` 精确字段契约与 `/api/models/mine/cards` 既有字段集合保持不变（我的授权卡片本轮可选未扩展）。
- **公开市场搜索**：`GET /api/market/models` 的 `q` 在原有模型名称、简介、版本、平台作者 `minecraft_name` / `username` / `display_name` 基础上，增加匹配 `model_creator` 与 `model_source`（大小写不敏感、`LIKE` 转义 `%` / `_` / `\`，仅公开且 active 模型）。
- **公开市场筛选**：`GET /api/market/models` 新增查询参数 `creator`、`source`，并兼容 `model_creator`、`model_source`（空值 / 全空白表示不筛选）；按 trim 后精确值、大小写不敏感匹配（`lower(trim(...))`），可与 `q`、`sort`、分页组合。筛选始终作用于 `is_public=true AND status=active` 基础查询。
- **公开分类列表**：新增 `GET /api/market/filters` → `MarketFiltersOut{creators: list[str], sources: list[str]}`；分别对当前公开且 active 模型中非空 `model_creator` / `model_source` 去重、trim 后按名称排序；只统计公开模型，不返回非公开模型的任何字段或存在性。未填写字段不进入列表；选择“全部”（不传筛选）时包含未填写模型，本轮不单独提供“未分类”筛选值。
- **前端表单**：登记 / 新增模型弹窗与编辑 / 更新模型弹窗新增“模型作者（原作者，可选）”（placeholder `例如：Almeta_owx`）与“模型出处（可选）”（placeholder `例如：原创 / BlueArchive蔚蓝档案`）；`maxlength=100` 并有长度提示；保存 trim，空值提交为 `null` / 空字符串；编辑弹窗回填并可修改。`app.js` 登记（JSON / FormData）、编辑（PATCH / 重新上传）均携带这两个字段。
- **前端展示**：作者 / 管理员模型管理卡片显示“模型作者：xxx”“模型出处：xxx”（未填显示“未标注”），既有平台上传账号标识明确为“平台作者”；公开市场卡片、公开市场详情、公开作者资料页卡片与详情同步展示；公开市场卡片与详情的字段为可点击标签，点击应用对应筛选并刷新列表；公开市场搜索区新增模型作者 / 模型出下拉筛选、“清除筛选”按钮，保留关键词与排序；筛选与搜索可组合；空结果状态显示“没有找到符合条件的模型”；窄屏下搜索行与筛选行换行堆叠、不重叠溢出。平台作者始终指 `author_id` 对应账号，与模型原作者字段相互独立。
- **测试**：新增 `backend/tests/test_model_metadata_market_filters.py` 4 项，覆盖 URL / 上传创建与 PATCH / 文件更新写入、trim / 空值 / 超长 / 控制字符、旧字段未提交保持、管理员视图、公开市场字段 / 搜索 / 筛选 / 分类列表去重排序 / 非公开模型不泄露 / 公开作者页、旧 SQLite 表幂等补列且旧行 `NULL`、前端契约。后端全量 **177 passed, 59 warnings**；`node --check backend/app/static/app.js` 通过；`scripts/sync_edgeone_backend.py` 已同步 `cloud-functions/backend/app/`（52 文件）与 `cloud-functions/vendor/edgeone_static_bundle.py`，`--check` 通过。已更新 README / PROGRESS。

## 25. 大文件 R2 预签名直传（突破 EdgeOne 6MB 请求体限制，增量）

- **目标与边界**：模型文件本体由浏览器直接 `PUT` 到 Cloudflare R2 预签名 URL，不经过 EdgeOne 云函数；不改变数据库表结构、模型下载鉴权、私有桶策略或既有模型登记语义。未启用 R2 或浏览器不支持 WebCrypto 时前端降级到原 `/api/models/upload` / `POST /api/models/{id}/file`（仍受 EdgeOne 约 6MB 请求体限制）。
- **配置**：`Settings.r2_upload_presign_ttl_seconds`（环境变量 `R2_UPLOAD_PRESIGN_TTL_SECONDS`，默认 600 秒，运行时限制在 300–900 秒）；R2 四个连接变量保持原有要求。`.env.example` 已增加占位配置，无真实密钥。
- **对象 key 约定**：`models/<32 位小写随机 hex>.ysm`（服务端 `generate_model_upload_key()` 生成）；`is_valid_model_upload_key()` 严格校验；`R2ObjectStorage.presigned_upload_url()` 仅接受该格式 key，使用 boto3 `generate_presigned_url("put_object", Params={"Bucket", "Key"}, ExpiresIn=..., HttpMethod="PUT")`，不把桶密钥返回前端。
- **`POST /api/models/upload-url`**（需登录作者 / 管理员，`ManagerUser`）：
  - 请求 `DirectUploadUrlIn{filename, file_size(>0), sha256?, model_id?}`；`sha256` 若提供须为 64 位十六进制；`model_id` 用于更新已有模型文件，必须为当前作者自有或管理员。
  - 校验 `.ysm` 扩展名（`validate_model_filename`）；`file_size` 不得超过后台 `max_model_upload_bytes`（沿用 `get_model_upload_limit`），超限 413；文件名 / SHA 非法 422。
  - 响应 200 `DirectUploadUrlOut{upload_url, upload_key, key（同 upload_key 的兼容别名）, expires_in, method:"PUT", max_upload_bytes}`；未启用 R2 / 本地存储返回 409 `detail.code=direct_upload_unavailable`；R2 配置不完整返回 503 `storage_unavailable`；生成 URL 失败返回 503 `upload_url_unavailable`。
- **`POST /api/models/upload-complete`**（需登录作者 / 管理员；返回 200 `ModelOut`）：
  - 请求 `DirectUploadCompleteIn{upload_key, sha256, file_size(>0), model_id?, name?, description?, version?, is_public?, model_creator?, model_source?, confirm_duplicate=false, unpublish_authorization_action?, unpublish_revoke_mode?, confirmation?, etag?}`；`upload_key` 兼容别名 `key`。
  - 创建（无 `model_id`）必须提供 `name` 与 `is_public`；更新（有 `model_id`）必须先校验模型存在且为当前作者 / 管理员，支持原元数据 / 取消公开 / 撤销授权确认语义（`keep|revoke`、`immediate|buffer`、强确认 `ConfirmationRequest`）；未提交的元数据字段保持原值，`model_creator` / `model_source` 显式空值清空。
  - key 必须匹配平台格式；任何其他模型（含历史生命周期行）已占用该 `local_path` 时返回 409 `upload_key_in_use`。
  - 仅接受 R2 后端（非 R2 返回 409 `direct_upload_unavailable`）；`R2ObjectStorage.verify_uploaded_model()` 通过 `head_object` + 流式 `get_object` 校验：对象存在（缺失 404 `upload_not_found`）、实际大小 >0 且 ≤ 后台上限（超限 413）、与请求 `file_size` 一致、流式读取实际字节数一致、SHA-256 与请求 `sha256` 一致、YSGP v1/v2/v3 文件头有效（`is_valid_ysm_header`）；除 not-found 外，校验失败会尽力删除该临时对象并返回 422 / 413。
  - 通过校验后按实际 SHA-256 做重复内容提示（`duplicate_fields_for_author`，更新时排除自身）：重复且未确认或后台阻止开关开启时返回 409 结构化 `duplicate_sha256` 提示；**该 409 不删除临时对象**，前端确认后可对同一 `upload_key` 重试 complete（无需重新上传）；阻止模式下确认也不能继续，前端取消时调用 cancel 清理。其余失败路径（校验失败、DB 写入失败、取消公开生命周期失败）会删除本次新对象。
  - 创建：新增 `Model(source_type="upload", local_path=key, sha256_hash=实际 SHA, file_size=实际大小, ...)` + 当前版本快照；更新：`ensure_current_version` 后替换 `local_path` / 哈希 / 大小 / 元数据并 `add_current_version` 生成新当前版本，旧版本记录按既有保留策略处理。
- **`POST /api/models/upload-cancel`**（需登录作者 / 管理员）：`{upload_key}` 清理未登记临时对象；key 格式非法 422；已被任一模型 `local_path` 引用返回 409 `upload_key_in_use`（绝不删除已使用对象）；R2 未启用 409 `direct_upload_unavailable`；成功 200 `MessageOut{detail}`。前端在取消重复确认 / PUT 失败 / complete 失败时尽力调用，清理失败不影响主流程提示。
- **前端（`backend/app/static/app.js`）**：
  - `sha256FileHex(file)` 使用 WebCrypto `crypto.subtle.digest("SHA-256", arrayBuffer)` 计算本地 SHA-256；不支持 WebCrypto 时返回 fallback。
  - `directUploadModelFile()` 流程：按钮阶段进度“正在计算 SHA-256…”→“正在申请 R2 直传地址…”→“正在直传 R2…”→“正在校验上传文件…”；`POST /api/models/upload-url` → `fetch(upload_url, {method:"PUT", body:file})` → 读取可选响应 `ETag` → `POST /api/models/upload-complete`（经 `submitWithDuplicateConfirm`，重复 409 可确认重试同一 key）。失败 / 取消调用 `/api/models/upload-cancel`；上传失败不修改已有模型。
  - 登记模型与编辑模型（重新上传）默认走直传；收到 409 `direct_upload_unavailable` 或浏览器不支持 WebCrypto 时回退旧 FormData `/api/models/upload` 或 `/api/models/{id}/file`。封面仍走原 `/api/models/{id}/cover`。
  - 更新直传携带 `model_id`、原更新元数据、取消公开动作与确认信息；创建直传携带模型元数据。
- **R2 CORS（必要）**：桶 CORS 需允许站点 Origin 的 `GET`、`HEAD`、`PUT`，允许 `Content-Type` 请求头（或按需 `*` / `Range`），Expose headers 至少 `ETag`（前端确认 PUT 完成）并建议 `Content-Length`、`Content-Range`。否则浏览器预签名直传 / 后台封面 / 下载 fetch 会被 CORS 拦截；后端 `/api/health` 仍正常。R2 桶保持私有，预签名 PUT 只针对随机单对象 key、短时有效。
- **测试**：新增 `backend/tests/test_direct_r2_upload.py` 3 项：① 未启用 R2 / 未登录 / 玩家 / 非作者、非法文件名 / SHA / 超大声明、key 非法；② Fake S3 模拟预签名 PUT、未上传 404、成功登记、非作者 403、同 SHA 重复 409 保留对象并确认重试、坏 SHA / 非 YSM / 实际超限删除对象、更新新增版本与 local_path、cancel 删除与已使用 key 拒绝；③ 前端直传契约（WebCrypto、upload-url / PUT / complete / cancel、降级旧入口与进度文案）。后端全量 **182 passed, 65 warnings**；`node --check backend/app/static/app.js` 通过；EdgeOne 镜像与静态 bundle 已同步（52 文件），`sync_edgeone_backend.py --check` 通过。已更新 README / PROGRESS / `.env.example`。

## 26. 每玩家有效授权上限（默认 10，可配置）+ 作者手动 UUID 授权满载提示（增量）

- **配置与优先级**：新增 `Settings.max_authorizations_per_player`（环境变量 `MAX_AUTHORIZATIONS_PER_PLAYER`，默认 **10**，校验 0..1,000,000）；数据库 `system_settings` 键 `max_authorizations_per_player` 由管理员后台保存后覆盖环境变量 / 默认值；无数据库行时回退 Settings 默认。**0 表示不限制**；负数在后台设置接口由 Pydantic `ge=0` 拒绝 422。未新增数据库列 / 表，`ensure_default_settings` 不写入该键（保证环境变量默认值可生效）。`.env.example` 增加占位 `MAX_AUTHORIZATIONS_PER_PLAYER=10`。
- **管理员后台**：`GET /api/admin/settings` 输出生效值 `max_authorizations_per_player`；`PUT/PATCH /api/admin/settings` 接受可选整数并写入 `system_settings`，保存后立即生效（下一次授权检查即读取新值）。前端「系统设置 → 上传限制与版本保留」新增“每玩家最大有效授权数”数字输入（默认 10，提示 0 表示不限制；负数 / 非整数前端校验并阻止保存）。
- **计数口径**：按规范化 `player_uuid` 统计 `authorizations.status = "active"` 的记录总数；`pending_revoke` / `revoked` / `pending_delete` / `purged` 等不计入。手动 UUID 授权、公开市场自助领取、分享链接领取全部计入同一 UUID 总数。上限只限制**新增或重新激活**授权，不自动撤销 / 删除已有超限授权；管理员取消 / 作者撤销后名额释放。
- **幂等与重复授权**：同一 UUID 对同一模型已有有效授权（`authorization_is_effective`，含未到期 `pending_revoke`）时，公开市场自助领取、分享链接领取与手动 UUID 授权均幂等成功，不新增行、不增加计数、不触发上限、不重复发送成功通知。手动 UUID 授权幂等重试返回 200 与既有 `AuthorizationOut`（新授予 / 重新激活仍为 201）；旧测试中“重复手动授权 409”已按新语义更新为 200。
- **所有新增入口统一校验**（在创建 / 重新激活前、同一受保护事务内）：
  - `POST /api/market/models/{id}/claim`（公开市场自助领取，需已验证正版 UUID）
  - `POST /api/claim/{token}`（分享链接领取）
  - `POST /api/models/{id}/authorizations`（作者或管理员手动填写 UUID 授权；管理员同样受上限约束）
  - 其他会新增授权的入口复用相同 guard / 计数逻辑；转移作者、更新模型文件、修改模型元数据不触发上限。
- **拒绝响应**：达到上限（`max > 0` 且当前 active 数 `>= max`）返回 **409** `detail = {"code": "authorization_limit_reached", "message": ...}`。
  - 自助 / 分享领取：`每个玩家最多拥有 N 个有效授权，请先取消部分模型授权后再领取`。
  - 作者 / 管理员手动 UUID 授权：`该 UUID 已达到最大有效授权数（N），无法继续分配`（明确是目标 UUID 满载，不是操作失败）。
  - 失败时不创建 / 不修改授权、不增加 `model_share_links.claim_count`、不写成功通知；前端手动授权区域 `#grant-error` 原样显示该文案，公开领取 toast 显示后端文案，分享领取页 `renderClaimError(detail.message)` 显示明确提示而非通用“领取失败”。
- **并发保护**：`services/authorization_limits.py` 的 `authorization_limit_guard(db, player_uuid)`：
  - SQLite / 单进程：进程内可重入锁覆盖“计数 + 插入 / 重新激活 + commit”窗口，进入前 `rollback` / `expire_all` 确保读取最新已提交数据。
  - PostgreSQL / Neon：按 UUID SHA-256 派生的 64 位 key 执行 `SELECT pg_advisory_xact_lock(:key)`，多实例共享事务级锁，commit / rollback 释放；拿锁前回滚旧的只读事务并 `expire_all`，拿锁后重新查询 existing 与 active 计数。
  - 唯一约束冲突时 rollback 并重读；若同模型授权已有效则幂等返回，否则 409 冲突。并发测试（limit=1，两线程同时手动授权不同模型）结果恰好一个 201、一个 409，active 计数为 1。
- **前端**：`app.js` 后台设置输入 `#setting-max-authorizations` 随上传限制表单保存 `max_authorizations_per_player`；`onGrantSubmit`、`handleClaimModel`、`showClaimPage` 均显式识别 `detail.code === "authorization_limit_reached"` 并展示后端明确文案。未新增玩家配额面板；授权管理列表保持原展示。
- **测试**：新增 `backend/tests/test_authorization_limit.py` 5 项：① 默认上限 10：手动授权第 10 个成功、第 11 个 409 且提示明确、同模型重复幂等 200、管理员手动同样受上限、立即撤销后名额释放可再授权；② 公开市场领取与分享链接领取计入同一上限、分享失败不增加 claim_count、0 不限、调低到 5 不自动撤销已有 11 个且新增被拒、调高到 12 恢复、负数 422；③ 直接构造 12 条历史 active 超限数据不被自动删除、新增被拒、调高后成功、管理员取消授权不受限；④ 并发两线程 limit=1 不超限；⑤ 前端设置与三类上限错误文案契约。既有 `test_auth_admin.py` 设置精确断言补 `max_authorizations_per_player`；`test_manual_uuid_author_avatar.py` / `test_models_access.py` 重复手动授权断言更新为幂等 200。后端全量 **187 passed**；`node --check backend/app/static/app.js` 通过；EdgeOne 镜像（53 文件）与静态 bundle 已同步，`--check` 通过。已更新 README / PROGRESS / `.env.example`。

## 27. 账号管理「我的授权」自服务取消 + 公开市场默认每页 16（增量）

- **公开市场分页默认值**：`GET /api/market/models` 的 `page_size` 默认值由 12 调整为 **16**（Query `ge=1, le=50` 不变，显式 `page_size` 仍可覆盖；`total` / `pages` / `page` 按实际 page_size 计算）；前端 `loadMarket()` 请求参数改为 `page_size=16`；卡片布局、响应式、搜索 / 排序 / `creator` / `source` 筛选与分页组合逻辑不变。
- **我的授权列表**：新增 `GET /api/auth/my-authorizations`（Bearer JWT，`CurrentUser`）：
  - 仅按当前账号已验证的 `minecraft_uuid`（规范化）查询 `authorizations.status = "active"` 的记录，按授权创建时间倒序 / id 倒序；`pending_revoke` / `revoked` / 其他用户授权不返回。
  - 未登录 401；已登录但未验证 UUID（或 UUID 非法）返回 200 `{items:[], active_count:0, limit:<生效上限>, verified:false, message:"请先完成正版 Minecraft UUID 验证后查看有效授权"}`，不查询 / 不泄露他人数据。
  - 响应 `MyAuthorizationsOut{items, active_count, limit, verified, message?}`；`limit` 来自 `max_authorizations_per_player`（默认 10，0 表示不限制）；`active_count` 仅统计 `status=active`。
  - 条目 `MyAuthorizationItemOut{model_id, model_name, author_display_name, source, created_at, is_public, model_status}`；`source` 为 `self_claim` / `share_link` / `manual_uuid`；**不返回**下载地址、外链 URL、`local_path`、SHA-256、文件大小、其他用户 UUID 或任何账号敏感字段。
- **自行取消授权**：新增 `DELETE /api/auth/my-authorizations/{model_id}`（Bearer JWT，`CurrentUser`）：
  - 仅能操作当前账号已验证 UUID 自己的授权；通过 `model_id + 当前 player_uuid` 查询，不能传他人 UUID / 授权 ID；未验证返回 403 `{code:"minecraft_not_verified", message:"请先完成正版 Minecraft UUID 验证后再取消授权"}`；找不到当前 UUID 对该模型的授权返回 404 `{code:"my_authorization_not_found", message:"未找到该模型的有效授权"}`（他人模型同样是 404，不泄露存在性）。
  - 有效授权（`active` 或未到期 `pending_revoke`）复用 `lifecycle.request_authorization_revoke(..., mode="immediate", actor_id=current_user.id, reason="self_cancel")`：立即置 `revoked`、写 `revoked_at` / `purge_after`、写 `authorization_revoked` 站内通知（可选通知，复用既有系统），释放名额；不删除模型、作者或其他玩家授权。
  - 重复取消 / 已撤销 / 已过期 pending_revoke：返回 200 `{model_id, cancelled:false, already_cancelled:true, active_count, limit, message:"该授权已取消，无需重复操作"}`，不报 500、不改变计数；首次成功返回 `{cancelled:true, already_cancelled:false, active_count, limit, message:"已取消模型「名称」的授权"}`。
  - 取消操作与新增授权共用 `authorization_limit_guard(db, uuid)`（SQLite 进程锁 / PostgreSQL 按 UUID 的 `pg_advisory_xact_lock`），避免并发取消 / 领取计数竞态。
- **前端**：
  - 账号管理（`loadProfile()`）新增全宽区块 `#my-authorizations-section`：标题“我的授权”、文本计数 `已授权 N / 上限 M`（上限 0 显示“已授权 N / 不限制”）、说明“取消授权后立即释放名额；客户端下次同步会清理平台管理目录中对应模型，不会删除玩家自己放置的模型文件”；未验证显示提示；空状态“暂无有效授权”；列表展示模型名称、平台作者、来源标签（自助领取 / 分享链接领取 / 作者授权）、公开 / 不公开、授权时间与“取消授权”按钮。
  - 玩家中心「我的授权」页面（`loadMyModels()`）同时请求 `/api/auth/my-authorizations` 与 `/api/models/mine/cards`，只展示 `status=active` 授权卡片；卡片显示来源 / 授权时间 / 计数上限，并提供同样的“取消授权”按钮；两处共用 `authorizationSourceLabel` / `authorizationQuotaText` / `handleCancelMyAuthorization` 与同一 DELETE 接口。
  - 取消前统一 `confirmDestructive` 强二次确认：勾选已阅读影响 + 立即操作确认，说明释放名额、客户端下次同步清理平台管理目录、不会删除玩家自己放置的模型、不影响其他玩家；关闭 / 取消 / 未勾选不调用 API；成功刷新当前页面列表与计数并 toast，失败显示明确错误（不显示通用 500）。
  - 上限逻辑仍沿用上一节 `max_authorizations_per_player`；取消释放名额后可重新领取 / 授权（受当时上限约束）。
- **测试**：新增 `backend/tests/test_my_authorizations.py` 4 项：① 三种来源（manual_uuid / self_claim / share_link）列表、字段脱敏、其他玩家 404 越权拒绝、取消自己授权后 revoked + 计数减少 + 列表移除、重复取消幂等 200、取消后重新领取、管理员后台取消逻辑不回归；② 未验证 UUID 空列表 / 提示 / 取消 403、未登录 401、上限 0 时 `limit=0`；③ 17 个公开模型默认每页 16 / 第二页 1 个 / `page_size=5` 覆盖 / 超上限 422 / 搜索筛选与分页组合；④ 前端账号管理区块、两处取消按钮、共用 DELETE 路径、强二次确认与文案、`page_size:"16"` 契约。后端全量 **191 passed**；`node --check backend/app/static/app.js` 通过；EdgeOne 镜像（54 文件）与静态 bundle 已同步，`--check` 通过。已更新 README / PROGRESS。

## 28. 模型授权管理弹窗只显示当前有效授权（修复）

- **后端 `GET /api/models/{id}/authorizations`**（owner / admin）：查询先限定 `status IN ("active", "pending_revoke")`，再用 `authorization_is_effective(row, now)` 过滤，返回当前有效授权（`active` + 未到期的 `pending_revoke`）；`revoked` / 已过期 `pending_revoke` / 待清理等历史行不再返回给授权管理弹窗。未新增 / 修改数据库字段或表，历史行保留；管理员用户授权历史 `GET /api/admin/users/{id}/authorizations`、删除 / 撤销队列 `GET /api/admin/queues`（`awaiting_purge_authorizations` / `history`）、站内通知与清理逻辑均未改，仍可查看完整历史。
- **前端**：`loadAuthorizations()` 仅保留 `status=active` 与未到期 `pending_revoke` 行进入 `state.activeAuths`；`renderAuthzList()` 只渲染这些行，`#authz-count` 按 `status=active` 计数；保留 active 的“撤销”与 pending_revoke 的“取消撤销”按钮及原有确认 / 撤销 / 7 天缓冲逻辑。分享链接 `claim_count`、我的授权列表、每玩家授权上限计数 / 释放逻辑均未改。
- **测试**：新增 `backend/tests/test_authorization_list_effective.py` 2 项：① 立即撤销后模型授权列表只含剩余 active，`revoked` 行仍在数据库 / 管理员用户授权历史 / 管理员队列 `awaiting_purge_authorizations` / 玩家通知中保留；缓冲撤销仍显示 `pending_revoke` 且可取消撤销恢复 active；② 前端过滤 / active 计数 / 撤销与取消撤销按钮契约。后端全量 **193 passed**；`node --check backend/app/static/app.js` 通过；EdgeOne 镜像（54 文件）与静态 bundle 已同步，`--check` 通过。已更新 README / PROGRESS。

## 29. 分享链接有效期与领取人数上限（增量）

- **数据模型 / 迁移**：`model_share_links` 新增 `expires_at`（可空 `DateTime(timezone=True)`；NULL = 永久有效）与 `max_claims`（可空 `Integer`；NULL 或 0 = 不限制领取人数）；`database.init_database()` 对已存在的 `model_share_links` 表幂等执行 `ALTER TABLE ... ADD COLUMN expires_at` / `max_claims`（SQLite 本地自动，线上 PostgreSQL/Neon 部署后使用 `DATABASE_URL_UNPOOLED` 执行一次 `python -m app.cli migrate-db`）。既有分享链接两字段为 NULL，保持永久 / 不限制。
- **创建**：`POST /api/models/{model_id}/share-link` 可选 JSON body `ShareLinkCreateIn{expires_in_days?, expires_at?, max_claims?}`（无 body 仍兼容，默认永久 / 不限制）。`expires_in_days` 1..3650，按当前 UTC 时间 + N 天计算 `expires_at`；`expires_at` 为 ISO 时间（naive 按 UTC 处理，允许过去时间用于立即过期场景）；两者同时提供返回 422。`max_claims` 0..1,000,000（0 表示不限制，按传入值保存）；负数 / 0 天 422。返回 `ShareLinkOut`。
- **更新 / 管理**：`PATCH /api/models/{model_id}/share-link` 请求 `ShareLinkToggleIn{enabled?, expires_in_days?, expires_at?, max_claims?}`；仅更新显式提交字段（`model_fields_set`），未提交字段保持原值；`expires_in_days` / `expires_at` 二选一，`expires_at:null` 或 `expires_in_days:null` 清空为永久，`max_claims:null` 或 `0` 不限制；`enabled` 仍可单独启用 / 禁用；保存立即生效。`POST .../share-link/regenerate` 仍要求原强二次确认，旧链接立即失效；新链接保留旧链接的 `expires_at` / `max_claims` 设置，`claim_count` 从 0 开始。
- **返回字段**：`ShareLinkOut` 新增 `expires_at`、`max_claims`、`remaining_claims`（不限制为 null；有限制时 `max(0, max_claims - claim_count)`）、`expired`（`expires_at` 非空且 `now >= expires_at`）；`claim_count` 保持原逻辑。
- **领取 / 预览校验**：`GET /api/share/{token}`（及 `/api/claim/{token}/info`）与 `POST /api/claim/{token}` 校验：
  - 过期：`now >= expires_at` 返回 409 `{code:"share_link_expired", message:"链接已过期"}`；
  - 满员：`max_claims` 非空且 >0 且 `claim_count >= max_claims` 返回 409 `{code:"share_link_claim_limit_reached", message:"领取人数已达上限"}`；
  - 不泄露模型名称 / 下载地址 / 路径 / SHA 等敏感信息；禁用 / 撤销 / 模型不可用仍按原 404 `share_link_invalid`（“链接已失效”）。
  - 领取接口对已拥有有效授权的当前玩家仍优先幂等返回 `already_authorized=true`（满员链接不增加 `claim_count`）；过期链接一律拒绝。新领取在 `authorization_limit_guard` 外再获取 `share_link_claim_guard`（PostgreSQL 按 link_id 派生 key 的 `pg_advisory_xact_lock`；SQLite 复用外层进程可重入锁），串行化 `claim_count` 校验 + 递增 + 授权插入，避免并发超限；失败不创建授权、不增加 `claim_count`、不发通知。
- **前端**：作者端授权管理弹窗分享链接区域新增设置表单：有效期（永久有效 / 指定天数 1..3650 / 指定到期时间本地 datetime-local）、领取人数上限（不限制 / 指定人数 1..1000000），生成时提交参数、已生成时“保存有效期 / 上限”通过 PATCH 提交并立即刷新；展示 `有效期至 ...` / `永久有效`、`已领取 N / 上限 M 人 · 剩余 R 人` / `不限制`、`已过期` / `已满员` 徽标；保留复制、重新生成、启用 / 禁用功能与原有强确认。落地页 `redirectClaimToOAuth` / `showClaimPage` 显式处理 `share_link_expired`（“链接已过期”）与 `share_link_claim_limit_reached`（“领取人数已达上限”）并展示说明，不再显示通用“链接已失效 / 领取失败”。
- **测试**：新增 `backend/tests/test_share_link_expiry_limits.py` 5 项：① 默认永久 / 不限制、重复领取幂等且 claim_count 不增；② max_claims=2 领取至上限后第 3 人被拒、claim_count 不增 / 不创建授权、满员时已授权玩家幂等成功、PATCH 调高上限立即生效；③ 过去 expires_at 创建后预览 / 领取 409 `share_link_expired`、PATCH 改 7 天 / 2 人后立即成功领取、PATCH 清空为永久 + max_claims=0 不限制、参数互斥与负数 / 0 天 422；④ 前端设置 / 展示 / 错误文案契约；⑤ 旧 `model_share_links` 表幂等补列迁移。后端全量 **198 passed**；`node --check backend/app/static/app.js` 通过；EdgeOne 镜像（54 文件）与静态 bundle 已同步，`--check` 通过。已更新 README / PROGRESS。
