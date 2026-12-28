# YES 模型授权与分发平台 — 当前真实状态规格（SPEC）

> 本文件记录截至 2026-12-28 的**实际实现状态**，取代早期“注册时手填 Minecraft UUID / 单一上传目录”的过时描述。进度快照与操作手册见 `PROGRESS.md`、`README.md`。

## 1. 项目目标与范围

为 Minecraft 1.20.1 Forge + YSM（Yes Steve Model）生态提供模型授权与分发平台，规划包含 Web 后端/数据库/后台、客户端模组、服务端插件与 YSM 协议适配。

**当前代码库只实现后端 / Web 后台阶段，并已完成两轮增量：Microsoft OAuth 2.0 登录注册、管理员存储设置与安全迁移。**

- 存在模块：`backend/`（FastAPI 应用、静态 Web 控制台、测试、迁移脚本）、`docs/`。
- 不存在模块：`client-mod`、`server-plugin`、`ysm-adapter`。
- 没有客户端 Forge 模组、Spigot/Paper 插件、YSM 频道/payload、同步/广播逻辑；`GET /api/users/lookup/{uuid}` 仅作为后续插件契约先行提供。
- 没有公开市场路由、页面、数据表；`covers/`、`tmp/` 为后续业务预留。

## 2. 运行环境与依赖

- 后端：Python 3.11+（实测 Python 3.13.1 / Windows）、FastAPI 0.169.0、Starlette 1.11.2、Uvicorn 0.58.0、Pydantic 2.14.4 / pydantic-settings 2.16.4、SQLAlchemy 2.1.10、PyJWT 2.15.1、bcrypt 5.1.0、cryptography 51.0.1（Fernet）、httpx 0.29.0、python-multipart、psycopg 3 + psycopg-binary；pytest 为开发依赖。精确版本见 `backend/requirements*.txt`。
- 数据库：开发默认 SQLite `backend/data/yes.db`；ORM 使用通用类型，可经 `DATABASE_URL=postgresql+psycopg://...` 切 PostgreSQL，但**未在真实 PostgreSQL 实例完成集成测试**。
- 客户端目标（未实现）：Minecraft 1.20.1 Forge。
- 服务端插件目标（未实现）：Spigot/Paper 1.20.1，正版 online-mode，UUID 可信。
- 文件存储：数据库 `system_settings.storage_root`，默认 `./storage` 相对 `backend/` 解析为 `backend/storage`，固定子目录 `models/ covers/ tmp/`。

## 3. 角色、账号与认证现状

### 3.1 角色与状态

- `player`：查看并下载自己获授权的模型；管理后台只读“我的授权”。
- `author`：登记/管理自己的模型，按 UUID 给玩家授权。
- `admin`：审批作者、管理全部模型与授权、生成/禁用 API Key、修改系统设置（含 OAuth 与存储）、可执行作者操作。管理员只能由运维 CLI 创建，公开注册不能指定 `admin`。
- 状态：`active` / `pending`。作者受 `auto_approve_authors` 控制；玩家注册直接 `active`。

### 3.2 本地密码登录（管理员 / 历史账号）

- `POST /api/auth/login`：`{username,password}` → `{access_token, token(同值兼容), token_type:"bearer", expires_in:604800, user}`。
- JWT：HS256，7 天有效，不强制刷新、无服务端吊销列表；每次请求重新校验账号 `active`。`SECRET_KEY` 不设硬编码默认，未配置时仅当前进程随机生成临时值并告警，生产必须通过 `.env`/环境变量固定随机长密钥。
- 密码 bcrypt 哈希；用户名去空白转小写、3–32 位 `[a-z0-9_.-]`；本地密码至少 8 字符且 UTF-8 ≤72 字节。普通密码登录错误统一 401；待审批账号正确密码 403。
- `GET /api/auth/me`（Bearer）：返回 `id, username, minecraft_uuid, minecraft_name, minecraft_verified, role, status, created_at`。
- 旧公开手填 UUID 注册 `POST /api/auth/register` **已停用**，返回 `410 Gone`，不再创建账号；不出现在 OpenAPI。
- CLI：`create-admin`、`reset-password`、`init-db`。OAuth-only 账号 `password_hash` 是不可用的 `!oauth!...` 占位，不能用密码登录。

### 3.3 Microsoft OAuth 2.0 登录 / 注册（已实现）

- 授权码流 + PKCE（`S256`），scope 固定 `XboxLive.signin`，不请求 `offline_access`，不保存 refresh token。
- 发起端点 `GET /api/auth/microsoft/login?role=player|author`：未启用或配置不完整返回 503；否则生成一次性 `state` 与 PKCE `code_verifier`，state 仅存 SHA-256（10 分钟 TTL），设置 HttpOnly / SameSite=Lax / Path=/api/auth/microsoft 的 state Cookie（https 回调自动 Secure），302 到 Microsoft 授权端点。
- 固定回调 `GET /api/auth/microsoft/callback`：校验 state Cookie（常量时间）与数据库记录，先消费记录；请求 Microsoft token（附 `code_verifier`，仅当管理员配置可选 Secret 时才附解密后的 `client_secret`）→ Xbox Live `user/authenticate`（`d=<MS token>`）→ XSTS `xsts/authorize`（`https://xsts.auth.xboxlive.com/xsts/authorize`，RelyingParty `rp://api.minecraftservices.com/`，RETAIL）→ `login_with_xbox` → `GET /minecraft/profile`。
- 成功后只以正版 UUID、玩家名、验证时间入库；Microsoft/Xbox/XSTS/Minecraft token 仅内存使用，不写库/日志/响应。
- 账号规则：
  - 按 `minecraft_uuid + minecraft_verified_at IS NOT NULL` 复用账号；仅一个已验证账号可占用某 UUID（部分唯一索引）。
  - 新账号 `minecraft_uuid` = profile UUID 规范化小写带连字符；`minecraft_name` = 官方玩家名；`minecraft_verified_at` = UTC 当前时间；`username` = 玩家名小写（冲突追加 UUID 短后缀，不接管旧账号）；`role` 取发起时 `player|author`，默认 player；作者审批遵循 `auto_approve_authors`（默认 false → pending）。
  - 已存在账号角色不被后续 `role` 参数改变；玩家名变更时刷新 `minecraft_name`。
  - 历史 `UPLOAD_DIR` 裸文件名时代或手填 UUID 的账号 `minecraft_verified_at=NULL`，不会被自动标记已验证；可按原密码登录控制台，但不能使用 `/models/mine` 或作为被授权玩家下载。
  - `authorizations.user_id` 只关联已验证账号；按 UUID 的未关联预授权在新验证账号创建/登录时回填。
- 回调成功不把 JWT 放入 URL：创建一次性 HttpOnly Cookie `yes_oauth_login` 的一次性兑换码（120 秒，只存 SHA-256），302 `/admin/?oauth=success`；前端 `POST /api/auth/microsoft/exchange` 消费兑换码（单次、删除后提交）换取应用 JWT。
- 失败统一 302 `/admin/?oauth_error=<code>`，不向浏览器透传原始 provider 描述；代码含 `oauth_not_configured, oauth_config_error, oauth_state_invalid, oauth_denied, oauth_callback_error, oauth_token_exchange_failed, oauth_service_unavailable, xbox_no_account, xbox_banned, xbox_region_unavailable, xbox_parental_restricted, xbox_child_account, xbox_auth_failed, xsts_auth_failed, xbox_service_unavailable, minecraft_app_not_approved, minecraft_no_profile, minecraft_auth_failed, minecraft_service_unavailable, minecraft_profile_invalid, author_pending, oauth_internal_error` 等。
- XSTS `XErr` 映射：2148916227 封禁；2148916233 无 Xbox 档案；2148916235 地区不可用；2148916236/2148916237 成人验证/家长同意；2148916238 未成年需 Microsoft Family；其余 `xsts_auth_failed`。`login_with_xbox` 403 → `minecraft_app_not_approved`。
- 公开状态 `GET /api/auth/microsoft/status` 只返回 `{enabled: bool}`；`enabled = microsoft_oauth_enabled && Client ID/Tenant/Redirect URI 齐全`。

## 4. 系统设置（仅管理员）

- `GET /api/admin/settings`、`PUT/PATCH /api/admin/settings`：管理员 JWT；部分更新，未提交字段保持不变；未知字段（如 `database_url`）422。
- 读取响应字段：`auto_approve_authors, microsoft_oauth_enabled, microsoft_client_id, microsoft_tenant_id, microsoft_redirect_uri, microsoft_has_client_secret, microsoft_oauth_ready, storage_root, storage_root_effective, storage_available_bytes, storage_used_bytes, storage_legacy_file_count`。永不返回 Secret 明文或密文。

### 4.1 Microsoft OAuth 配置（数据库 `system_settings`）

| 字段 | 规则 / 默认 |
| --- | --- |
| `microsoft_oauth_enabled` | 布尔，默认 `false`；仅三项必填齐全时允许启用 |
| `microsoft_client_id` | Azure Application (client) ID，GUID，规范化为小写带连字符；默认空 |
| `microsoft_tenant_id` | `consumers` / `organizations` / `common` / 租户 GUID；默认空。Minecraft Java 实际为个人微软账号，推荐 `consumers` |
| `microsoft_redirect_uri` | 绝对 http/https，路径必须严格 `/api/auth/microsoft/callback`；仅 localhost/127.0.0.1/::1 可 http，其他必须 https；≤256 字符，无查询/片段/用户信息；默认空。必须与 Azure 注册逐字符一致 |
| 可选 `microsoft_client_secret`（只写） | 机密 Web 客户端可填；纯 PKCE 公开客户端不填且请求不带该字段；Fernet 加密存 `microsoft_client_secret_encrypted`，界面 password 掩码不回显，API 仅 `microsoft_has_client_secret`，日志不记录；空且未勾选清除时保持；`microsoft_clear_client_secret=true` 清除 |

代码、`.env`、`.env.example` 均不包含任何真实或默认的 Client ID / Tenant ID / Redirect URI / Client Secret。配置实时读取，保存立即生效无需重启。Redis/内存缓存不存在。

### 4.2 存储设置与迁移

- `storage_root`：默认 `./storage`，相对 `backend/` 解析；保存为规范化绝对路径。固定子目录 `models/`（.ysm 模型）、`covers/`（封面预留，无业务）、`tmp/`（临时下载/迁移）。
- 保存校验：去空白；拒绝控制字符/NUL、`~`、任何 `..`；拒绝文件系统/磁盘根；Windows 关键目录（Windows、Program Files、Program Files (x86)、ProgramData、Boot、Recovery、System Volume Information、$Recycle.Bin 及其子目录）；POSIX 关键目录（/etc /bin /sbin /usr /boot /dev /proc /sys /lib /lib64 /run /root 等）；用户主目录本身、`.ssh`、`.gnupg`；`backend/` 本身、`backend/app`（含 Web 静态 `app/static`）、`backend/.venv`。自动创建；已存在非目录/父路径为文件/冲突固定子目录/符号链接重定向/不可写均 422 且当前配置不变。保存对根目录与每个固定子目录做写入/fsync/删除探测。
- `models.local_path`：上传模型为相对 `storage_root` 的 POSIX 风格路径 `models/<32位小写uuidhex><安全扩展名>`，绝不保存绝对路径；外链模型 `NULL`。旧版 `UPLOAD_DIR` 裸文件名在迁移前兼容读取，不计入新根目录用量。
- 更改 `storage_root` 到不同目录：
  - DB 无 `source_type=upload` 模型 → 校验后直接保存。
  - 已有上传模型 → `PUT/PATCH /api/admin/settings` 返回 409，`detail.code="storage_migration_required"`，附 `current_root,target_root,file_count,total_bytes`；旧配置、旧文件不动。
- `POST /api/admin/storage/migrate`（管理员 JWT，`{storage_root?}`；省略目标表示迁移旧版文件到当前生效根目录）：
  1. 只迁移 `source_type=upload` 模型；外链模型完全不动。
  2. 预检源文件存在、目标同名文件必须已与数据库 SHA-256/字节数一致（否则拒绝覆盖）、目标可用空间足够。
  3. 复制到 `<target>/tmp/migrate-*` 并计算/校验 SHA-256 与大小，重新读取已写入临时文件校验后原子移动到目标；失败清理临时目录。
  4. 单事务更新所有上传模型 `local_path`（旧 `abc.ysm` → `models/abc.ysm`）与 `storage_root` 后提交切换。
  5. 预检/复制/校验/DB 提交失败：回滚数据库、保留旧配置与旧文件；已完整复制到目标且校验通过的文件可保留供幂等重试复用。
  6. 成功不删除旧目录副本（保留备份）；后续删除模型只删当前生效根目录文件。
- 响应 `previous_root,new_root,files_total,files_copied,files_reused,legacy_migrated,bytes_copied,old_files_retained,message`。
- 独立脚本 `backend/scripts/migrate_storage.py [--target DIR]` 使用同一服务；无 `--target` 迁移旧版文件到当前生效根目录。
- `.gitignore` 排除 `storage/`、`uploads/`、`backend/data/`、数据库、模型、日志、`.env` 等运行数据。

## 5. 模型、授权、下载、查询与 API Key

- `POST /api/models`（author/admin）：JSON `{name,url,sha256_hash?,file_size?}` 登记外链；sha/size 同时提供则不抓取；缺任一则流式 GET（最多 5 重定向、仅 http/https、超时、大小上限）计算并校验；失败/不一致 422。
- `POST /api/models/upload`（author/admin）：multipart `name,file`；写到当前 `<storage_root>/models` 随机名；自动 SHA-256/大小；空 400、超限 413、非法名称 422；失败清理临时文件与记录。
- `GET /api/models`（author/admin）：作者仅自己的，管理员全部，按 id 倒序。`GET/DELETE /api/models/{id}`：所有者或管理员；删除级联授权并删当前存储文件。
- `POST/GET /api/models/{id}/authorizations`、`DELETE /api/models/{id}/authorizations/{aid}`：模型所有者/admin；输入 `minecraft_uuid`（兼容 `player_uuid`），规范化；重复 409。
- `GET /api/models/mine`：任意已认证但必须 `minecraft_verified=true` 的账号；返回 `id,name,source_type,download_url,sha256_hash,file_size` 数组，按 id 升序；不切换当前模型。
- `GET /api/models/{id}/download`：管理员/模型作者/已验证且获授权玩家；上传返回附件 `application/octet-stream`，外链 307 到保存 URL；未登录 401、未授权 403、缺失 404。
- `GET /api/users/lookup/{minecraft_uuid}`：仅请求头 `X-API-Key`；返回 `{uuid, models:[{id,name}]}` 全部授权模型；缺少/错误/禁用 401，UUID 非法 422。
- API Key：管理员 `GET/POST /api/admin/api-keys`、`PATCH /api/admin/api-keys/{id}` `{enabled}`；创建响应一次性返回 `api_key`（`ysm_` + 256bit 随机），数据库只存 SHA-256 `key_hash` 与展示 `prefix`。
- 管理员用户：`GET /api/admin/users?role=&status=`；`POST /api/admin/users/{id}/approve` 作者 pending→active（幂等，非作者 400）；`POST .../reject` 仅待审批作者（204，否则 409）。
- 其它：`GET /api/health`、`/docs`、`/redoc`、`/openapi.json`、`/admin/` 静态控制台、`/` → `/admin/`。

## 6. 数据库实际结构

| 表 | 字段与约束 |
| --- | --- |
| `users` | `id, username(unique), password_hash, minecraft_uuid, minecraft_name, minecraft_verified_at, role, status, created_at`；部分唯一索引 `uq_users_verified_minecraft_uuid(minecraft_uuid) WHERE minecraft_verified_at IS NOT NULL` |
| `models` | `id, author_id(FK users RESTRICT), name, source_type(url/upload), download_url, local_path, sha256_hash, file_size, created_at` |
| `authorizations` | `id, model_id(FK CASCADE), player_uuid, user_id(FK SET NULL), created_at`；唯一 `(model_id,player_uuid)` |
| `system_settings` | `key(PK), value`；默认键见第 4 节 |
| `api_keys` | `id, name, key_hash(unique), prefix, enabled, created_at`；无明文列 |
| `oauth_states` | `state_hash(PK), code_verifier, role, client_id, tenant_id, redirect_uri, created_at, expires_at`；一次性消费、过期清理 |
| `oauth_login_codes` | `code_hash(PK), user_id(FK CASCADE), created_at, expires_at`；一次性消费 |

- `init_database()`：`create_all` + 对旧 `users` 增量 `ALTER TABLE ADD COLUMN minecraft_name / minecraft_verified_at` + `CREATE UNIQUE INDEX IF NOT EXISTS`；SQLite/PostgreSQL 支持，旧数据不删除，可重复执行。
- 自动清理过期 OAuth state / 登录兑换码（发起登录时）。

## 7. Web 管理后台实际页面

- 登录 / 注册页：账号密码登录（管理员/历史账号）+ 启用时的 Microsoft 登录按钮；注册 Tab 只有角色选择（player/author）与 Microsoft 按钮，无用户名/UUID/密码输入；未配置时按钮隐藏并提示。
- 登录成功回到 `/admin/?oauth=success` 自动用 HttpOnly 一次性码换 JWT 并清地址栏参数；失败 `oauth_error` 映射中文提示；`oauth=author_pending` 为警告样式。
- 侧栏：管理员（模型管理/作者审批/API Key/系统设置）、作者（我的模型）、玩家（我的授权只读）。
- 模型管理：卡片列表、统计、登记弹窗（外链/上传）、授权管理弹窗（授予/撤销）、删除确认。
- 作者审批：待审批卡片通过/拒绝、全部作者表、待审批徽标。
- API Key：生成一次性明文提示、复制、关闭后只显示前缀、禁用/重新启用。
- 系统设置：作者自动审批开关；Microsoft OAuth 配置组（GUID/Tenant/Redirect URI/可选 Secret 掩码/启用开关/状态与缺项提示/内联错误）；存储设置（当前生效路径、已用与可用空间、storage_root 输入、内联校验错误、迁移确认框列出旧/新路径与文件数、复制校验切换结果、旧版文件警告与一键迁移）。

## 8. 非功能与已知限制

- 外部提供方端点固定官方 HTTPS 地址；Client Secret、token、授权码、PKCE verifier、state 原文不写日志。state 原文与登录兑换码原文只在浏览器 HttpOnly Cookie；数据库只存哈希。应用 JWT 存前端 localStorage（生产需 HTTPS/CSP）。
- 真实微软 / Xbox / XSTS / Minecraft 线上认证本机未用真实 Azure 应用实测；由 `tests/test_microsoft_oauth.py` 的 MockTransport 精确模拟，真实部署须按 README 第 10 节注册 Azure 应用并申请 Minecraft API 访问审批（<https://aka.ms/mce-reviewappid>）；`consumers` 为 Minecraft Java 推荐租户值。
- 外链自动哈希会由后端访问作者提交 URL，存在 SSRF 面；`REMOTE_HASH_ENABLED=false` 可关闭并要求手动哈希+大小；没有内网地址封禁。
- 外链模型不代理内容，外链之后变化需客户端下载校验；上传无 MIME/扩展名白名单，下载强制 octet-stream。
- 存储迁移同步执行，大文件可能慢；仅覆盖 DB 中 `source_type=upload` 的记录，不登记的孤立旧文件不自动搬家/删除；成功保留旧副本暂时占双份空间。`covers/`、`tmp/` 预留，无封面业务。
- PostgreSQL 未实机集成测试；JWT 无服务端吊销列表（轮换 SECRET_KEY 可使全部失效）；`SECRET_KEY` 变更后原 OAuth Secret 密文无法解密需后台重填。

## 9. 未开始路线图（不属于当前已实现功能）

- **阶段二**：Forge 1.20.1 仅客户端模组——登录/令牌、进入世界按 UUID 冷却同步、拉取 `/models/mine`、动态探测 YSM 模型目录、逐玩家隔离目录、下载进度、SHA-256 校验失败删除、完成后提示“模型已下载，可自行切换”，不自动切换。尚未创建任何代码。
- **阶段三**：单人/局域网主机广播——先调研并确认真实 YSM 1.20.1 网络入口/数据包/命令，再实现独立 `YsmProtocolAdapter`；协议未确认前只输出接口与调研结论，禁止编造频道名或 payload。尚未开始。
- **阶段四**：Spigot/Paper 1.20.1 正版服务器插件——`config.yml` 的 `api_base_url/api_key`、PlayerJoinEvent 取可信 UUID、`X-API-Key` 调 lookup、非空模型列表按已验证 YSM 协议下发；客户端独立服务器下禁用本地广播。尚未开始。
- **公开市场**：未在任何已实现范围内，无设计定稿/代码/API/表。

## 10. 验收基线

- 自动化：在 `backend/` 运行 `.\.venv\Scripts\python.exe -m pytest -q`，当前 **63 passed**。
- 真实进程历史验收：Uvicorn OAuth 20 项、Uvicorn 存储 34 项（复制旧库真实旧模型迁移）、无头 Chrome OAuth 22 项 + 存储 17 项均通过；详细边界见 `PROGRESS.md` 与 `README.md`。
