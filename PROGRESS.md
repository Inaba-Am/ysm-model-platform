# PROGRESS — 项目进度与交接

> 交接快照：2026-12-28。当前分支 `main`，GitHub 公开仓库 <https://github.com/Inaba-Am/ysm-model-platform> 上一次已推送提交为 `11847a1`（`stage1 backend with oauth and admin base`）。本次收尾只新增/更新交接文档并提交本地，不 push、不改写历史。

## 1. 总体状态

| 模块 | 状态 | 说明 |
| --- | --- | --- |
| 基础后端 / 数据库 / API / Web 后台（阶段一） | ✅ 已完成 | FastAPI + SQLAlchemy 2.0；SQLite 开发默认，PostgreSQL 方言/驱动已接入但未做真实 PG 实例集成测试 |
| Microsoft OAuth 登录 / 注册 | ✅ 已完成并经 Mock / 真实进程发起段 / 浏览器界面验收 | 授权码 + PKCE S256；未用真实 Azure 凭据直连微软 |
| 存储设置与安全迁移 | ✅ 已完成并经真实进程与浏览器验收 | `storage_root` 后台配置、固定子目录、路径校验、复制校验迁移、失败回滚、旧版兼容 |
| 管理员后台 | ✅ 已完成 | 模型、授权、作者审批、系统设置、Microsoft OAuth、存储设置、API Key |
| 阶段二：Forge 客户端模组 | ⛔ 未开始 | 没有 `client-mod`、登录/下载/校验代码 |
| 阶段三：单人/局域网 YSM 广播适配 | ⛔ 未开始 | 没有 `ysm-adapter`、没有写死或实现任何 YSM 频道/payload |
| 阶段四：Spigot/Paper 插件 | ⛔ 未开始 | 没有 `server-plugin` |
| 公开市场 | ⛔ 当前不存在 | 无市场路由、页面或数据表；`covers/`、`tmp/` 仅为存储预留目录 |

## 2. 已完成功能

### 2.1 基础后端与账号

- FastAPI 应用工厂与生命周期；`/admin/` 提供无外部 CDN 的原生 HTML/CSS/JS 控制台；`/docs` Swagger；`/api/health` 健康检查。
- 用户角色 `player` / `author` / `admin`，状态 `active` / `pending`；管理员仅由 CLI 创建，不开放自助注册。
- 本地密码登录保留给管理员与历史账号：bcrypt 哈希、HS256 JWT 7 天有效期、`GET /api/auth/me` 每次校验账号状态。
- 旧的手填 UUID 注册 `POST /api/auth/register` 已停用，返回 `410 Gone`（不出现在 OpenAPI）。
- API Key：`ysm_` 前缀 + 256 bit 随机值，明文只在创建响应出现一次；数据库仅存 SHA-256 哈希与前缀；可管理员禁用/启用。

### 2.2 模型、授权、查询、下载

- 模型登记：
  - `POST /api/models/upload`：multipart 上传，流式写入并自动计算 SHA-256 / 字节数；服务端随机文件名，先写 `.part` 再原子改名；空文件 400、超限 413、失败清理。
  - `POST /api/models`：登记 http/https 外链；缺 `sha256_hash` 或 `file_size` 时后端流式读取外链计算（最多 5 次重定向、超时、大小上限）；可同时手动提供哈希与大小跳过抓取。
- 作者仅能管理自己的模型；管理员可管理全部；玩家无权访问管理端点。
- 按正版 Minecraft UUID 授予 / 查看 / 撤销授权：
  - 支持带/不带连字符、任意大小写，规范化为小写标准 UUID；
  - 同一模型同一 UUID 唯一（409）；
  - 仅自动关联已验证账号的 `user_id`；未注册 UUID 可预授权，之后 OAuth 验证账号创建/登录时回填关联；
  - 删除模型级联删除授权并清理上传文件。
- `GET /api/models/mine`：已验证玩家的 Bearer JWT；返回 `id, name, source_type, download_url, sha256_hash, file_size`；不切换当前模型；未验证账号 403。
- `GET /api/models/{id}/download`：管理员、模型作者、或已验证且获授权玩家可用；上传模型返回 `application/octet-stream` 附件，外链模型 307 跳转；未登录 401、未授权 403、文件缺失 404。
- `GET /api/users/lookup/{minecraft_uuid}`：仅 `X-API-Key`，返回 `{uuid, models:[{id,name}]}`；缺少/错误/禁用 Key 或仅带 JWT 均 401。
- 运维 CLI：`init-db`、`create-admin`、`reset-password`。

### 2.3 Microsoft OAuth 2.0（授权码 + PKCE）

- 发起：`GET /api/auth/microsoft/login?role=player|author`（默认 player）→ 302 到 `https://login.microsoftonline.com/{tenant}/oauth2/v2.0/authorize`；scope 固定 `XboxLive.signin`，不请求 `offline_access`。
- 始终使用 PKCE S256；`state` 原文只在浏览器 HttpOnly/SameSite=Lax Cookie，数据库只存 SHA-256，10 分钟一次性。
- 固定回调：`GET /api/auth/microsoft/callback`。校验 state Cookie 与数据库记录后删除记录，再执行：
  1. Microsoft OAuth token 端点（`grant_type=authorization_code` + `code_verifier`）；
  2. `https://user.auth.xboxlive.com/user/authenticate`（`RpsTicket="d=<MS token>"`）；
  3. `https://xsts.auth.xboxlive.com/xsts/authorize`（`rp://api.minecraftservices.com/`，RETAIL）；
  4. `https://api.minecraftservices.com/authentication/login_with_xbox`；
  5. `https://api.minecraftservices.com/minecraft/profile` 取得正版 UUID 与玩家名。
- 公开客户端默认**不带** `client_secret`；可选机密 Web 客户端 Secret：仍带 PKCE，额外附 `client_secret`；Fernet 加密存 `system_settings.microsoft_client_secret_encrypted`，密钥由 `SECRET_KEY` 派生；界面掩码、API 永不回传明文/密文、日志不记 Secret；支持轮换与清除；更换 `SECRET_KEY` 后需后台重填。
- OAuth 配置仅管理员可读写，存数据库 `system_settings`：`microsoft_oauth_enabled`、`microsoft_client_id`、`microsoft_tenant_id`、`microsoft_redirect_uri`、加密的 client secret。代码、`.env`、`.env.example` 不含任何真实 Client ID / Tenant ID / Redirect URI / Secret。
- 校验：Client ID 为 GUID；Tenant 支持 `consumers` / `organizations` / `common` / 租户 GUID；Redirect URI 必须是绝对地址且路径严格为 `/api/auth/microsoft/callback`，仅本机 loopback 可用 http，正式地址必须 https，禁止查询参数/`#`/用户信息。
- 配置每次请求从数据库读取，保存立即生效无需重启。公开 `GET /api/auth/microsoft/status` 只返回 `{enabled: bool}`。
- 未启用或配置不完整：登录/注册页隐藏 Microsoft 按钮并提示；直接访问发起地址 503；后台显示缺失项。
- 成功：按已验证 `minecraft_uuid` 查找或创建账号，写入 `minecraft_name`、`minecraft_verified_at`；新账号 `username` 为玩家名小写（冲突时追加 UUID 短后缀，不接管旧账号），`password_hash` 为不可用于登录的 `!oauth!...` 占位。
- 新玩家 `active`；新作者遵循 `auto_approve_authors`（默认 `false` → `pending`，管理员审批后同一微软账号可登录）。已有账号角色不被后续 `role` 参数改变。
- 回调成功不把 JWT 放 URL：写一次性短期登录兑换码的 HttpOnly Cookie（数据库只存哈希，120 秒），302 `/admin/?oauth=success`，前端 `POST /api/auth/microsoft/exchange` 换取应用自己的 JWT。
- 失败：302 `/admin/?oauth_error=<稳定错误码>`，前端中文提示；覆盖 `oauth_not_configured`、`oauth_config_error`、`oauth_state_invalid`、`oauth_denied`、`oauth_token_exchange_failed`、`oauth_service_unavailable`、Xbox 封禁/无档案/地区/家长/未成年错误、`xsts_auth_failed`、`minecraft_app_not_approved`、`minecraft_no_profile`、`minecraft_auth_failed`、`minecraft_service_unavailable`、`author_pending`、`oauth_internal_error` 等。
- 下游 Microsoft / Xbox / XSTS / Minecraft token 只在单次回调内存使用，不写库、不写日志、不返回浏览器；不保存 refresh token。
- **历史手填 UUID 账号不自动升级为已验证**；仍可按原密码登录控制台，但不能作为玩家使用 `/models/mine` 或受控下载。`GET /api/auth/me` 返回 `minecraft_name`、`minecraft_verified`。

### 2.4 存储设置与迁移

- 管理员后台“系统设置 → 存储设置”与 OAuth 配置并列；仅 `role=admin` 可读写，数据库文件位置仍只由 `DATABASE_URL` 控制，后台无修改入口。
- `system_settings.storage_root` 默认 `./storage`，相对路径锚定 `backend/`；保存为规范化绝对路径；实际默认位置 `backend/storage/`。
- 固定子目录自动创建：`models/`（.ysm 模型本体）、`covers/`（封面图片预留，当前无封面业务）、`tmp/`（临时下载/迁移）。
- 保存校验：去空白；拒绝控制字符/NUL、`~`、任何 `..`；拒绝磁盘/文件系统根、Windows/Program Files/ProgramData 等系统关键目录、用户主目录本身、`.ssh`/`.gnupg`、`backend/` 本身、`backend/app`（含公开静态目录）、`.venv`；自动创建；拒绝普通文件/冲突固定子目录/符号链接重定向；根目录与每个固定子目录实际写探针并清理；非法保存 422 且不改配置。
- `GET /api/admin/settings` 额外返回 `storage_root`、`storage_root_effective`、`storage_available_bytes`、`storage_used_bytes`、`storage_legacy_file_count`。
- 新上传 `local_path` 为相对 `storage_root` 的 POSIX 风格路径 `models/<32hex><安全扩展名>`，不保存绝对路径；外链模型 `local_path=NULL`。旧版裸文件名（位于历史 `UPLOAD_DIR`）在迁移前仍兼容读取，迁移后更新为相对路径。
- 修改 `storage_root` 到不同目录时：
  - 无上传模型：校验通过直接切换；
  - 已有 `source_type=upload` 模型：`PUT/PATCH /api/admin/settings` 返回 **409 `storage_migration_required`**（含旧/新路径、文件数、总字节数），配置与文件不动；后台弹确认框，可取消。
- `POST /api/admin/storage/migrate`（管理员）与 `backend/scripts/migrate_storage.py` 共用服务：
  - 只迁移上传模型，外链模型不动；
  - 预检源存在、目标冲突、SHA-256/大小、目标磁盘空间；
  - 复制到目标 `tmp/migrate-*` → 重新读取校验 → 原子移动到 `models/...`；
  - 单事务更新 `local_path` 与 `storage_root` 后提交切换；
  - 任何预检/复制/校验/数据库失败：回滚数据库、保留旧配置与全部原文件；已完整校验复制到目标的文件可保留，重试幂等复用；
  - 成功后旧目录文件只复制不删除，保留备份；之后删除模型只删当前生效根目录文件。
- 旧版上传收养：后台“发现 N 个旧版上传文件”提示 +“迁移旧版上传文件”按钮；或脚本 `python scripts/migrate_storage.py`（不传 `--target` 迁移到当前生效根目录）；`--target <目录>` 可迁移并切换。
- `.gitignore` 排除 `storage/`、`uploads/`、`backend/data/`、数据库、模型、日志、`.env` 等。

### 2.5 Web 管理后台

- 地址：`http://127.0.0.1:8000/admin/`（或部署域名 `/admin/`）。
- 登录页：管理员/历史本地账号用用户名密码；配置启用时显示白色 **使用 Microsoft 账号登录**。注册页不再有用户名/UUID/密码手填框，只有角色选择（player/author）与 Microsoft 按钮；未配置时隐藏按钮并提示。
- 管理员导航：模型管理、作者审批、API Key、系统设置。
- 作者导航：我的模型（只能管理自己的）。
- 玩家导航：我的授权（只读列表；要求已验证账号）。
- 模型管理：登记模型弹窗（外链 / 上传文件切换、自动 SHA-256）、卡片展示大小/摘要/来源、授权管理弹窗（授予/撤销）、删除二次确认。
- 作者审批：待审批列表通过/拒绝、全部作者状态、侧栏待审批徽标。
- API Key：生成（黄色一次性明文提示，可复制，关闭后只显示前缀）、禁用/重新启用。
- 系统设置：作者自动审批开关；Microsoft OAuth 配置组（Client ID、Tenant、Redirect URI、可选 Secret 掩码、启用开关、状态提示、内联错误）；存储设置卡片（当前生效路径、已用/可用空间、`storage_root` 输入、迁移确认、旧版迁移按钮）。

## 3. 数据模型现状

- `users`：`id, username, password_hash, minecraft_uuid, minecraft_name, minecraft_verified_at, role, status, created_at`；部分唯一索引 `uq_users_verified_minecraft_uuid (minecraft_uuid) WHERE minecraft_verified_at IS NOT NULL`。
- `models`：`id, author_id, name, source_type, download_url, local_path, sha256_hash, file_size, created_at`；上传模型 `local_path` 当前为相对 `storage_root`，旧记录迁移前为裸文件名。
- `authorizations`：`id, model_id, player_uuid, user_id, created_at`；`(model_id, player_uuid)` 唯一。
- `system_settings`：`key, value`；默认含 `auto_approve_authors=false`、`microsoft_oauth_enabled=false`、`microsoft_client_id=""`、`microsoft_tenant_id=""`、`microsoft_redirect_uri=""`、`microsoft_client_secret_encrypted=""`、`storage_root="./storage"`。
- `api_keys`：`id, name, key_hash, prefix, enabled, created_at`。
- `oauth_states`：`state_hash, code_verifier, role, client_id, tenant_id, redirect_uri, created_at, expires_at`。
- `oauth_login_codes`：`code_hash, user_id, created_at, expires_at`。
- `init_database()` 对旧 SQLite/PostgreSQL 做增量 `ALTER TABLE ADD COLUMN` / `CREATE UNIQUE INDEX IF NOT EXISTS`，不删数据；旧账号保持未验证。

## 4. 启动、管理员账号创建与登录

### 4.1 启动后端

最简单：根目录双击 `start-backend.cmd`，或 PowerShell：

```powershell
cd C:\Users\Ambiel\Documents\deepseek-harness\default-workspace
.\start-backend.cmd
```

等价手动命令：

```powershell
cd C:\Users\Ambiel\Documents\deepseek-harness\default-workspace\backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

依赖安装（干净环境）：`python -m venv .venv`，`.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt`。本机工作区已有 `.venv`；`backend/.env` 是本机真实随机配置且被 Git 忽略。新部署需从 `.env.example` 复制并设置随机 `SECRET_KEY`（未配置时代码只为当前进程生成临时随机密钥，重启后旧 JWT 失效）。

### 4.2 管理员账号创建 / 重置 / 登录

系统没有内置默认管理员，也不在仓库保存任何管理员密码。创建：

```powershell
cd backend
.\.venv\Scripts\python.exe -m app.cli create-admin --username admin
# 按提示交互输入两次密码（不回显）；也可 --password <值>，但不建议留在 shell 历史
```

忘记密码则重置（不改角色 / 状态）：

```powershell
.\.venv\Scripts\python.exe -m app.cli reset-password --username admin
```

登录：启动后浏览器打开 `http://127.0.0.1:8000/admin/`，在“登录”Tab 输入 `admin` 与创建/重置时设置的密码。管理员用账号密码登录；只有配置并启用 Microsoft OAuth 后，玩家/作者才可走微软登录。当前数据库已有本地管理员 `admin`，但**密码不在文档或仓库中**；遗忘请直接运行 `reset-password`。

### 4.3 常用地址

- Web 后台：`http://127.0.0.1:8000/admin/`
- Swagger：`http://127.0.0.1:8000/docs`
- 健康检查：`http://127.0.0.1:8000/api/health`

## 5. 测试命令与当前结果

```powershell
cd backend
$env:PYTHONDONTWRITEBYTECODE='1'
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider --disable-warnings
```

最近一次执行结果：**63 passed, 14 warnings in 20.91s**（警告来自 FastAPI / Starlette / PyJWT 测试依赖的弃用或测试伪造短密钥提示，不是失败）。外部微软认证链由 `tests/test_microsoft_oauth.py` 的 `httpx.MockTransport` 完整模拟，无需真实微软账号、Token 或网络。

测试文件：

- `tests/conftest.py`、`tests/support.py`：独立临时 SQLite、独立 `storage_base_dir`、上传/登录辅助。
- `tests/test_auth_admin.py`：密码登录、bcrypt、JWT、过期/篡改、作者审批、设置、API Key、CLI、旧注册 410。
- `tests/test_microsoft_oauth.py`：OAuth 配置校验、热生效、PKCE/state/一次性兑换码、完整认证链成功与错误映射、角色审批、账号复用/冲突、Secret 加密及日志脱敏。
- `tests/test_models_access.py`：上传/外链/哈希、路径安全、授权、`/mine`、lookup、下载、权限边界。
- `tests/test_platform_meta.py`：表结构、OpenAPI、静态后台、旧库迁移。
- `tests/test_storage_settings.py`：存储默认值/目录/空间、路径校验、409、迁移成功/幂等、目标冲突、源损坏、DB 回滚、空间不足、旧版收养、迁移脚本子进程。

历史人工 / 真实进程验收记录见 README 与 `docs/ACCEPTANCE.md`：真实 Uvicorn OAuth 20 项、真实 Uvicorn 存储 34 项（复制旧库，2 个旧模型 2,501,187 字节）、无头 Chrome OAuth 22 项 + 存储 17 项。真实微软 / Xbox / Minecraft 线上登录仍需要部署者自己的 Azure 应用与 Minecraft API 审批。

## 6. 已知限制与未完成项（交接注意）

1. **真实微软线上登录未在本机完成**：无真实 Azure Client ID / Secret / 审批，只用 MockTransport 验证协议与流程；首次真实联调按 README 第 10 节配置。Minecraft API 访问审批入口 <https://aka.ms/mce-reviewappid>，未通过时 `login_with_xbox` 403 → `minecraft_app_not_approved`。
2. **Minecraft Java 实际为个人微软账号**：Tenant 推荐 `consumers`；后台允许租户 GUID / `organizations` / `common`，但是否能完成 Xbox/Minecraft 链由微软决定。
3. **历史未验证账号**：不会自动升级；旧玩家需微软登录/注册为新已验证账号。旧库两个上传模型仍为旧 `local_path` 裸文件名时，后台会显示旧版待迁移提示，可用按钮或脚本迁移；旧文件保留作备份。
4. **PostgreSQL 未实机集成测试**：全部自动化与真实进程验收均在 SQLite；生产切换前在预发 PG 复跑。
5. **存储迁移同步执行**：大文件/慢盘可能耗时长，必要时用脚本在维护窗口运行；只迁移 `source_type=upload` 的模型记录，未登记的孤立旧文件不自动搬运也不删除；`covers/`、`tmp/` 预留，当前无封面上传业务。
6. **阶段二～四未开始**：客户端模组、YSM 协议适配/广播、服务端插件均未实现。YSM 协议适配必须先调研真实验证，禁止编造频道名/payload。
7. **公开市场未实现**：无相关路由/页面/表。
8. 其它：外链自动哈希有 SSRF 面（可关闭 `REMOTE_HASH_ENABLED`）；外链不代理内容；上传没有 MIME/扩展名白名单；Web JWT 存 localStorage，生产应上 HTTPS/CSP；不保存 refresh token，无服务端 JWT 吊销列表。

## 7. 关键文档与入口

- `README.md`：完整使用、配置、OAuth / 存储部署指南、限制与参考资料。
- `docs/ACCEPTANCE.md`：手工验收 / 排查走查。
- `PROGRESS.md`：本交接快照。
- `SPEC.md`：当前真实状态规格与未开始路线图。
- `backend/scripts/migrate_storage.py`：存储迁移脚本。
- `start-backend.cmd`：Windows 一键启动。
