# PROGRESS — 项目进度与交接

> 最终收尾快照：2026-12-29。当前分支 `main`，GitHub 仓库 <https://github.com/Inaba-Am/ysm-model-platform>；阶段一全部增量已提交并推送到 `main`（最新提交号见 `git log -1 --oneline`），未改写历史。最终收尾复跑：**111 passed**，前端 `node --check app/static/app.js` 通过（无独立前端构建流水线）；仓库安全扫描未发现已跟踪的 `.env` / 数据库 / 存储 / 日志 / 虚拟环境或真实密钥 / Token。

## 最新更新（续）：手动 UUID 授权 + 作者玩家功能 + 领取状态 + 正版头像（2026-12-29）

> 本次修改本地提交：`6522bbc`（`feat: add manual UUID grants, author player access, claim state and avatars`），未 push。

- **手动 UUID 授权**：原授权管理内的 UUID 授予入口升级为明确的“手动填写 Minecraft UUID 授权”（按钮“手动授权”），支持标准 36 位带连字符、32 位无连字符 / 大写输入自动规范化；`AuthorizationCreate` 既有校验；不要求目标 UUID 注册平台账号；有效重复授权 409 不新增；撤销 / 7 天缓冲 / 取消沿用原逻辑与二次确认。`Authorization` 新增 `source`（`manual_uuid` / `self_claim`，旧行迁移 / 默认 manual_uuid）与 `is_linked_user` 属性（user_id 非空与否，只显示绑定是 / 否）；`AuthorizationOut` 返回 source / is_linked_user。手动授权新建 / 重新授予已撤销行写 `manual_uuid`，自助领取新建 / 重新领取写 `self_claim`。授权列表显示 UUID、来源、已绑定平台账号是 / 否；lookup 仍按 player_uuid 查询，未注册 UUID 可被查到。**没有新增任何购买 / 订单 / 支付 / 价格 / 抽成接口或页面元素**（OpenAPI 与 HTML 自动化断言）。
- **作者完整玩家功能**：`navItems()` 支持 `group`，作者侧栏同时渲染 **玩家中心**（模型市场 / 我的授权 / 消息通知）与 **作者工作台**（我的模型 / 账号管理）两个 `.nav-label` 分组；`buildNav()` 按组渲染。作者可访问 `/api/models/mine`、`/api/models/mine/cards` 并 `POST /api/market/models/{id}/claim`；普通玩家调用作者接口 `/api/models` 等仍 403。
- **领取状态**：`MarketModelOut.is_authorized`（默认 false）由 `list_market_models` / `market_model_detail` 的 `OptionalUser` 按已验证 `minecraft_uuid` + 有效授权（active / 未到期 pending_revoke）计算；匿名、未验证、其他 UUID 均为 false。列表 / 详情设置 `Cache-Control: no-store`；前端 `loadMarket` / `loadMarketDetail` 改为携带 Bearer（匿名仍可访问），卡片显示已领取徽标，详情已授权按钮 disabled + “已领取”，未授权仍“自助领取授权”。重复 claim 改判任何 `authorization_is_effective(existing)`（含 pending_revoke）→ 返回 200 `already_authorized:true`，不插入新行、不重置 pending_revoke 计划；`ClaimResultOut.authorization` 含 source / is_linked_user。
- **正版头像代理**：新增配置 `AVATAR_PRIMARY_URL_TEMPLATE`（默认 `https://minotar.net/helm/{uuid}/64.png`）、`AVATAR_FALLBACK_URL_TEMPLATE`（默认 `https://crafatar.com/avatars/{uuid}?size=64&overlay`）、`AVATAR_CACHE_TTL_SECONDS=21600`、`AVATAR_FAILURE_TTL_SECONDS=60`、`AVATAR_TIMEOUT_SECONDS=2.5`；新服务 `services/avatars.py` + `GET /api/avatars/{user_id}` 使用已验证 `minecraft_uuid` 向主头像服务拉取，失败切回退，成功 bytes 按 TTL 缓存、双失败 404 且失败短缓存；不请求微软头像，不返回完整 UUID。`User.avatar_url=/api/avatars/{id}`（未验证 / 已删除 None）；`UserOut / AdminUserOut / PublicAuthorOut.avatar_url`、`MarketModelOut / ModelOut.author_avatar_url` 输出；`User` ORM 增加 avatar_url 属性。前端 `avatarInnerHtml()` / `avatarHtml()` 输出 `<img data-avatar-img>` + `.avatar-letter`，document capture `error` 移除失败 img 显示字母；顶部账号区、个人资料、公开作者页、管理员用户 / 作者列表与待审批作者全部接入，加载失败回退字母占位且无 JS 错误。
- **测试**：新增 `tests/test_manual_uuid_author_avatar.py` 5 项：① 未注册 UUID 手动授权（规范化 / 非法 / 重复 / lookup / 已注册绑定 / source / 立即 & 缓冲撤销 / 重新授予 / 无商业接口）② 作者 mine / claim / 我的授权 cards / 普通玩家作者接口 403 ③ is_authorized（匿名 / 未授权 / 已授权 / pending_revoke / 手动授权）+ 重复 claim 不新增 + no-store ④ 默认 / 自定义头像模板 URL ⑤ 头像代理主失败回退成功 + 缓存 / 双失败 404 + 未验证不请求 + API avatar 字段。`test_platform_meta.py` 增加 1 项前端契约（manual 入口、无商业文案、作者两组菜单、is_authorized/已领取、source/is_linked_user、头像 helper / error fallback / CSS）并补 `/api/avatars/{user_id}` 契约。全量回归 **111 passed, 39 warnings in 约 43.0s**；`node --check app/static/app.js` 通过。
- **浏览器验证（headless Chrome + CDP，临时数据库 / 临时头像本机静态 mock，已清理）**：**21/21 通过**，零 JS 异常 / console.error（头像失败场景仅浏览器网络 404 日志）。验证作者侧栏玩家中心 + 作者工作台两组；授权管理手动填写未注册 UUID → 显示来源手动 / 未绑定；重复手动授权 409 提示且仍 1 行；市场详情未领取按钮“自助领取授权”启用 → 点击领取成功后 disabled “已领取”；作者可进「我的授权」看到已领取模型；顶部 / 个人资料 / 公开作者页 / 管理员用户和作者列表显示正版头像代理图片（自然宽 > 0）；另一临时服务全部头像源不可达时顶部和个人资料回退字母占位且无 JS 错误；未领取普通玩家仍显示可领取按钮。
- **验证地址**：<http://127.0.0.1:8000/admin/>（本地 `.env` DEV_TEST_LOGIN_ENABLED=true，点 TestAuthor 登录）；作者授权管理在模型卡片「授权管理」；市场在「玩家中心 → 模型市场」；个人资料在「账号管理」；公开作者页 `/authors/{id}`。本地 `.env` 可设置 AVATAR_* 模板；默认使用 Minotar / Crafatar。

## 最新更新（续）：登录页清理 + 公开作者资料页与作者链接（2026-12-29）

> 本次修改本地提交：`d05db2e`（`feat: clean login page and add public author profiles`），未 push。

- **登录页彻底清理旧本地密码表单**：从 `index.html` 删除 `#login-form` / `#register-form` / 登录注册 tab / `login-username` / `login-password` / `login-submit` / “登录后台” / `microsoft-register-btn` / `reg-role` / 旧 register 区域；`app.js` 删除 `switchAuthTab` / `onLoginSubmit` / `onMicrosoftRegisterClick` 及对应事件绑定。新增统一 `renderAuthOptions()` 严格条件渲染：**DEV_TEST_LOGIN_ENABLED=false** 时仅 `#oauth-login-area`（首次登录身份 `#oauth-role` + 可点击 `#microsoft-login-btn`）可见；OAuth 未启用时仅 `#oauth-login-unavailable` 配置提示可见，**绝不回退本地密码表单**；**DEV_TEST_LOGIN_ENABLED=true** 时仅 `#dev-login-area` 的 TestAdmin / TestAuthor / TestUser 三快捷按钮 + “仅本地 / 自动化测试”说明可见，Microsoft 入口与任何通用密码表单都不显示。文案统一为“登录”，页脚不再出现测试账号名或“登录后台”。后端 `/api/auth/login` 仍仅在 dev=true 可用（旧自动化 / 种子账号接口兼容，前端不提供表单），默认 / 生产 403 `password_login_disabled`；`/api/auth/dev-login` 仍仅 dev=true 可用，默认 403。**检查 OAuth 配置读取**：`GET /api/auth/microsoft/status` 使用数据库 `microsoft_oauth_enabled + client_id + tenant_id + redirect_uri` 的 `config.ready`；测试中保存配置后 status 变 true，`GET /api/auth/microsoft/login?role=author` 302 到微软授权地址；浏览器用已配置 OAuth 的生产模式确认登录页显示可点击 Microsoft 按钮 + 身份选择，而 dev=false 且 OAuth 关闭时只显示配置提示、无任何本地密码入口 / tab / dev 按钮。
- **公开作者资料接口**：新增 `GET /api/authors/{author_id}`（`PublicAuthorOut`，无需登录）返回 `id, display_name, minecraft_name, verified_badge, minecraft_verified, bio, models`；仅账号 active、未删除且 role=author/admin 可用，否则统一 404（禁用 / 删除 / 待审批 / 非作者）；`models` 只查询该作者 `is_public=true AND status=active` 的模型；`MarketModelOut` 增加 `author_id`。响应不含完整 UUID、username、email、password_hash、download_url、local_path、sha256_hash、授权用户、私有模型字段（测试逐一断言）。
- **公开作者资料页**：新增静态 SPA 路由 `GET /authors/{author_id}`（返回 index.html）；前端 `publicAuthorIdFromPath()` 检测 `/authors/\d+` 后渲染 `#public-screen` 公开页：display_name、正版验证标识、bio（无则“作者暂未填写简介”）、公开模型卡片（封面 / 模型名 / 版本 / 大小 / 更新时间 / 简介）、空状态；模型卡片可点击进入同页公开模型详情（作者链接 / bio / 模型字段，无下载地址 / SHA-256），可返回作者资料页；匿名 / 已登录均可用；不展示完整 UUID 或敏感字段。
- **作者名可点击**：模型管理卡片 `.badge.author-link`、公开市场卡片、市场详情、我的授权卡片、管理员作者列表（仅 active）与公开页模型详情中的作者名改为 `<a class="author-link" href="/authors/{author_id}">`，hover / focus 有颜色 / 下划线 / 背景反馈；`onViewClick` 对 `a.author-link` 直接放行避免被市场卡片 data-action 拦截。新增 `GET /api/models/mine/cards`（同 `/mine` 授权与验证过滤，保留原精确字段并额外返回 `author_id / author_display_name / author_verified_badge`）供我的授权卡片使用；旧 `/api/models/mine` 字段契约未变，前端 `loadMyModels` 改用新接口。
- **测试**：新增 `backend/tests/test_public_author_page.py` 3 项（公开资料只含公开模型与安全身份、display_name / bio 同步；空状态 / 禁用 / 待审批 / 软删除 / 非作者 404；`/mine` 精确契约不变 + `/mine/cards` 作者字段与未验证 403）；`test_identity_profile_oauth.py` 新增 1 项 Microsoft OAuth 配置读取 / 启用后发起登录 302 / 登录页单入口契约；`test_platform_meta.py` 更新登录 DOM 清理断言并加 `.author-link` / 公开作者页静态契约。全量回归：**105 passed, 39 warnings in 约 42.1s**；`node --check app/static/app.js` 通过。
- **浏览器验证（headless Chrome + CDP，临时数据已清理）**：**20/20 通过**，零 JS 异常 / console.error / Log error。验证 OAuth 启用生产登录仅 Microsoft 按钮 + 身份选择；OAuth 未启用生产仅配置提示（无密码 / tab / dev 按钮）；dev 登录仅三快捷按钮 + 仅本地测试说明；模型管理卡片 / 市场卡片 / 市场详情 / 我的授权卡片作者链接；匿名 `/authors/{id}` 作者资料页（display_name / 正版验证 TestAuthor · 222222 / bio / 2 个公开模型卡片，私有模型不可见、无完整 UUID / 敏感字段）；点击模型卡片进入详情并返回、点击市场卡片作者名整页跳转 `/authors/{id}`。
- **验证地址**：<http://127.0.0.1:8000/admin/>；公开作者页 `/authors/{作者ID}`（可点击任意作者名进入）。本地 `.env` 当前 `DEV_TEST_LOGIN_ENABLED=true`，登录页只应显示 TestAdmin / TestAuthor / TestUser 三快捷按钮；生产置 false 后只显示 Microsoft 登录（未配置 OAuth 只显示配置提示）；已配置完整 OAuth 时显示 Microsoft 按钮。

## 最新更新（续）：强制 Microsoft OAuth + 侧边栏账号管理 + UI 统一（2026-12-29）

> 本次修改本地提交：`7e2b7bf`（`feat: enforce Microsoft OAuth and add account profile UI`），未 push。

- **强制 Microsoft OAuth（默认 / 生产）**：新增配置 `DEV_TEST_LOGIN_ENABLED`（默认 false）。false 时 `POST /api/auth/login` 返回 403 `password_login_disabled`，`/api/auth/dev-login` 返回 403 `dev_test_login_disabled`，`/api/auth/dev-login/options` 返回 `{enabled:false, accounts:[]}`，管理员 reset-password 也 403；登录页隐藏本地用户名 / 密码 / 登录按钮，注册页只有 Microsoft 角色选择 + 按钮。历史 `password_hash` / `username` 字段保留不删数据，仅不再作为默认登录入口；`POST /api/auth/register` 仍 410。仅 `DEV_TEST_LOGIN_ENABLED=true` 本地 / 测试模式显示 **TestAdmin / TestAuthor / TestUser** 三个一键开发测试按钮（`POST /api/auth/dev-login`，也接受 admin/author/user），原用户名密码登录在该模式仅供旧自动化测试使用；当前本地 `backend/.env` 已设 `DEV_TEST_LOGIN_ENABLED=true`，生产必须改回 false 并删除测试账号。
- **OAuth 自动建号 / 正版名 / display_name**：首次 OAuth 仍按已验证 UUID 自动建号（不重复建号），新增 `display_name` 默认取 Minecraft Services 返回的 `minecraft_name`、`bio=NULL`；每次登录同步 `minecraft_name`（默认 display_name 跟随新名，用户自定义过的保留），重复登录不重复建号。`minecraft_uuid / minecraft_name / role` 不可通过个人资料修改。
- **bootstrap 管理员**：新增 `BOOTSTRAP_ADMIN_MINECRAFT_UUID`（`backend/.env.example` 有示例，支持带 / 不带连字符、大小写规范化）；命中的 UUID 首次 / 再次 Microsoft OAuth 登录后自动成为 active `admin`（已删除 / 禁用不恢复）；管理员仍可通过后台修改角色添加 / 移除管理员，并保留最后管理员 409 `last_admin` 保护。
- **账号字段与迁移**：`users` 增加 `display_name`（非空、迁移回填 COALESCE(minecraft_name, username)、部分唯一索引 `uq_users_display_name_active` 仅未删除账号）与 `bio`（可空）。display_name 2–32 字符，仅中英文 / 数字 / 空格 / `_ . - ·`；拒绝换行 / 控制字符、管理员 / 官方 / 客服 / 系统 / admin / official / moderator / support 等保留词 / 敏感冒用词（422）；大小写不敏感唯一（409 `display_name_taken`）。`GET/PATCH /api/profile` 仅当前 Bearer 用户自己的 `display_name / bio`（extra forbid 拒绝 user_id / minecraft_uuid / minecraft_name / role）。bio 仅作者 / 管理员可编辑（普通玩家 403），最多 1000 字符，可空。管理员 `PATCH /api/admin/users/{id}` 现在只接受 display_name / role / status，不再接受 minecraft_name。已对本地 `backend/data/yes.db` 执行幂等迁移（新增列 / 回填 / 唯一索引）并对 test_author / test_player 运行 seed `--reset-passwords` 同步 display_name=TestAuthor / TestUser（admin 保留）。
- **正版验证标识与展示**：`UserOut / AdminUserOut / MarketModelOut / ModelOut` 新增 `display_name`、`bio`、`minecraft_uuid_suffix`（UUID 去连字符后 6 位）、`verified_badge = "minecraft_name · suffix"`、`author_display_name / author_verified_badge / author_bio` 等字段。前端侧栏新增「账号管理」个人资料页（管理员 / 作者 / 玩家均一致，顶部用户名 / 头像不绑定跳转）：只读显示 minecraft_name、UUID、验证状态、角色，可改自己的 display_name，作者 / 管理员可编辑 bio；保存后顶部显示名、公开市场卡片 / 详情（作者 bio + 正版验证）、管理员用户 / 作者列表同步。修改 display_name 不改变正版验证标识，不能冒充正版玩家。
- **UI 修复**：公开市场搜索区换用 `.market-search-form` 三列网格；搜索输入框 `type=search` 纳入 .field 样式，搜索框 / 排序下拉 / 搜索按钮统一高度 46px、圆角 12px、边框 / 背景 / 14px 左右内边距 / 字体 / 颜色 / 占位符；标签同顶、底部对齐，`.market-search-hint` 独立一行（14px 间距，移除旧 panel-lead 负边距重叠），720px / 520px 断点自动换行、无横向溢出。登记模型文本域样式统一（高度自适应、最小 96px、内边距、placeholder、focus），封面改成深色自定义 `.file-pick-btn` + `.file-pick-name`（初始“未选择文件”，选中显示文件名并高亮），编辑模型封面与文件输入同步统一。
- **测试**：新增 `backend/tests/test_identity_profile_oauth.py` 6 项（默认 dev 登录关闭 / 密码登录 403 / 历史账号也拒绝、dev 开关三测试账号登录、OAuth 首次自动建号 / 重复不重复 / display_name 跟随与保留、display_name + bio + 伪造字段拒绝 + 唯一性 / 保留词 / 非法字符 + 市场作者 bio + 管理员列表、bootstrap UUID 管理员与重复登录、管理员升降级与最后管理员保护）；`test_platform_meta.py` 新增 1 项前端 UI / 资料契约测试（dev-login hidden、账号管理入口、搜索三控件与提示独立行、封面自定义、textarea 样式）。全量回归：**101 passed, 39 warnings in 约 40.5s**（94 项既有 + 7 项本轮）；`node --check app/static/app.js` 通过。
- **浏览器验证（headless Chrome + CDP，临时数据已清理）**：开发模式 **26/26 通过**，零 JS 异常 / console.error / Log error。验证 TestAdmin / TestAuthor / TestUser 按钮、侧栏账号管理、搜索三控件计算样式完全一致 / 标签与底部对齐 / 提示间距 >=12px / 390px 窄屏换行无溢出、登记模型 textarea 主题一致 + 封面自定义按钮 + 选中文件显示文件名、作者修改 display_name / bio 后顶部显示名 / 市场卡片 / 详情 / 管理员用户与作者列表同步且验证标识仍为 `正版验证 TestAuthor · 222222`。生产模式登录页 **3/3 通过**：无可见本地用户名 / 密码 / 登录按钮、无 dev 测试按钮，注册页只有 Microsoft 角色选择 + 按钮，无 JS 错误。
- **验证地址**：本机服务启动后 <http://127.0.0.1:8000/admin/>（本地 `.env` 的 DEV_TEST_LOGIN_ENABLED=true 时可直接点 TestAuthor / TestAdmin）；生产检查设 `DEV_TEST_LOGIN_ENABLED=false` 重启；Mojang API 审批未完成前真实 OAuth 最后返回 403 属正常，本地测试用 MockTransport / 开发测试登录。

## 最新更新（续）：安全自查与修补（2026-12-29）

> 本次修改本地提交：`6b76b4b`（`security: remove market hash exposure and add audit regression tests`），未 push。

- 逐项复核下载鉴权、公开市场脱敏、上传本体受控、作者接口所有权、管理员强制、lookup / API Key、测试账号生产警告：除一处外均已满足；发现并修补 **公开市场列表 / 详情返回了 `sha256_hash`**（前端市场详情也展示了 SHA-256）→ 已从 `MarketModelOut` / `market.py` / `app.js` 市场详情移除，市场详情改为“授权后可查看外链地址 / 下载地址与 SHA-256”。公开市场现不返回 `download_url / local_path / sha256_hash / authorizations / authorized_users / user_id`；外链 URL 仅在自助领取（或作者按 UUID 授权）后由 `/api/models/mine` 返回。
- 复核确认（现有保护保留，无需重写）：
  - `GET /api/models/{id}/download` 必须 Bearer JWT；只有模型作者 / 管理员 / 有效授权玩家可下载；**公开模型也须先自助领取**，仅登录未领取 403；非公开模型仅作者授权对象 / 作者 / 管理员可下；未登录 401、未授权 403；模型 deleted/purged 404 / 到期 403。
  - 上传本体随机 32 位 hex `.ysm` 存放 `storage_root/models/`，`storage_root` 不被 StaticFiles 挂载且校验禁止指向静态 / 源码目录；只有受控下载接口（或旧版本下载，均鉴权）返回文件。
  - 作者接口全部 `require_author_or_admin` + `_ensure_owner_or_admin` 校验 `author_id`（admin 除外）；普通玩家调用作者接口 403。
  - 全部 `/api/admin/*` 路由经 `require_admin`（数据库重新校验角色 / 状态），非 admin 403 / 未登录 401；`last_admin`、`author_has_models` 409 保护独立于确认。
  - `GET /api/users/lookup/{uuid}` 只接受 `X-API-Key`，JWT 不可替代；API Key 随机生成、DB 仅存 SHA-256 哈希、明文只在创建时返回一次、不写日志、列表不回明文、禁用立即 401。
  - 三个测试账号固定密码仅本地 / 测试环境，README / PROGRESS / ACCEPTANCE 已注明生产必须改密码或删除账号并保持 `SEED_TEST_ACCOUNTS=false`。
- 新增 `backend/tests/test_security_audit.py` 6 项：公开 / 私有下载授权（无 JWT、错误 JWT、未领取 / 未授权 403、作者 / 管理员、claim 后才可、撤销后拒绝）、市场只返回公开且不泄露 `download_url / local_path / sha256_hash / authorizations / authorized_users`（外链 URL 授权后 `/mine` 才返回）、上传本体随机命名且 `/storage/...` / `/admin/../storage/...` 等静态直链不可达、作者全部接口对其他作者 / 普通玩家 403 且数据未被改动、遍历全部 admin 路由对普通玩家 / 作者 403 且未登录 401/403、lookup 的 X-API-Key 强制与 API Key 不写日志 / 列表不回明文 / 禁用失效。
- 全量回归：**94 passed, 37 warnings in 约 37.6s**（88 项 + 6 项安全自查）；`node --check app/static/app.js` 通过。

## 最新更新（续）：所有删除类操作统一二次确认（2026-12-29）

> 本次修改本地提交：`9463468`（`feat: require confirmed destructive actions with unified dialog`），未 push。

### 前端（统一 `confirmDestructive` 弹窗）

- 所有删除 / 撤销 / 物理清理统一使用 `confirmDestructive`（`backend/app/static/app.js`）动态弹窗，展示：对象名称、对象 ID、**授权数量**、对象信息与**影响范围**；明确写出软删除还是立即执行、是否撤销授权、是否通知用户、文件何时物理清理。模型 / 授权撤销提供“立即执行 / 7 天缓冲”单选，缓冲提示“**进入 7 天待删除，期间可取消**”（授权为“进入 7 天待撤销，期间可取消”）。
- 立即执行 / 立即撤销 / 账号删除 / 拒绝待审批作者 / 封面物理删除 / 物理清理都需勾选“**我确认立即删除**”；模型删除、管理员删除模型、账号删除、拒绝待审批作者需输入对象名称 / ID（模型名、模型 ID、用户名、Minecraft 名称或用户 ID），物理清理需输入“清理”（也接受 `立即清理` / `cleanup`）。确认按钮在阅读勾选、必要勾选、名称输入全部满足前保持 disabled。
- 取消按钮、右上角关闭、点击遮罩、Esc 都 resolve `null`，各 handler 立即 `return`，不调用任何删除 API。覆盖范围：作者模型删除（立即 / 缓冲）、作者取消授权（立即 / 缓冲）、编辑模型时取消公开并撤销授权（PATCH / 重新上传 multipart 都带确认字段）、移除封面；管理员删除 / 软删除用户与作者、拒绝待审批作者、删除模型（`/api/models/{id}` 与 `/api/admin/models/{id}`）、取消授权、下架并撤销授权、物理清理，以及取消公开撤销授权。
- 删除按钮继续区分危险样式（`btn-ghost-danger` / 红色确认按钮“我确认立即删除”）。

### 后端强制校验（不能只靠前端）

- 新增 `app/services/confirmation.py` 与 `schemas.ConfirmationRequest {confirm, confirm_text, acknowledge_immediate}`；所有破坏性接口都要求确认载荷：DELETE / cleanup / reject 使用请求 JSON body，`PATCH /api/models/{id}` 使用嵌套 `confirmation`，`POST /api/models/{id}/file` 使用同名 multipart 字段。缺少或 `confirm=false` → **422 `confirmation_required`**；立即操作未勾选 → **422 `confirmation_immediate_required`**；名称 / ID / 清理口令不匹配 → **422 `confirmation_text_mismatch`**；校验失败前不产生任何变更。
- 强制确认范围：`DELETE /api/models/{id}`（`confirm_text`=模型名或 ID；immediate 需立即确认）、`DELETE /api/models/{id}/authorizations/{aid}`（immediate 需立即确认）、`DELETE /api/models/{id}/cover`（需立即确认）、`DELETE /api/admin/users/{id}`（立即确认 + 名称 / ID）、`POST /api/admin/users/{id}/reject`（同上）、`DELETE /api/admin/models/{id}`、`DELETE /api/admin/authorizations/{aid}`、`POST /api/admin/cleanup/run`（立即确认 + `清理`/`立即清理`/`cleanup`）、`POST /api/admin/models/{id}/takedown`（确认 + 模型名 / ID；立即撤销授权需立即确认）、`PATCH /api/models/{id}` 或 `POST /api/models/{id}/file` 中公开→不公开且 `unpublish_authorization_action=revoke`（确认 + 模型名 / ID；立即撤销需立即确认；keep 不需要）。
- 权限与业务保护完全保留且独立于确认：非所有者作者 / 非管理员 403；最后一个 active 管理员不能删除 / 禁用 / 降级（409 `last_admin`）；作者仍有未处理模型不能删除（409 `author_has_models`）；待审批作者以外不能 reject（409）；无效 / 不存在 404。确认弹窗不会绕过任何后端校验。
- 新测试 `backend/tests/test_delete_confirmation.py` 4 项：缺确认 / 取消式载荷不删除、确认后立即 / 缓冲 / 物理清理 / 下架 / 封面 / 取消公开撤销授权才执行、无权限 403、最后管理员 / 作者模型 409 保护、PATCH 与 multipart Form 确认；`test_platform_meta.py` 增加统一确认前端契约（`confirmDestructive`、对象 / 授权数 / 影响范围、立即确认、7 天缓冲文案、handler 取消 return、confirmation body）。
- 浏览器回归（headless Chrome + CDP + Network 请求计数，临时数据已清理）：**27/27 通过**，零 JS 异常 / console.error / Log error；验证关闭弹窗不发 DELETE、取消不删除、输入名称 + 勾选后才调用、默认 7 天缓冲提示、立即模式必须勾选、授权撤销 / 管理员软删除用户 / 物理清理取消不发请求、确认后才发带 `confirmation` body 的请求。前端无独立构建流水线，`node --check app/static/app.js` 通过。
- 该轮全量回归（当时）：**88 passed, 37 warnings in 约 39.0s**（原 83 + 4 项删除确认后端 + 1 项前端契约）；最新 94 passed 见上方。

## 最新更新：卡片按钮布局修复 + 本地测试账号（2026-12-29）

> 本次修改本地提交：`67b0200`（`fix: wrap model card actions; add local seeded test accounts`），未 push。

### 布局修复（全部模型卡片底部按钮溢出 / 重叠）

- `.card-actions` 改为 `display:flex; flex-wrap:wrap; gap:8px; padding:4px 2px 2px; min-width:0; max-width:100%; flex:1 1 100%; justify-content:flex-end`，按钮 `flex:0 0 auto`，在卡片宽度内自动多行、不溢出卡片、不重叠；底部“删除”继续使用 `btn-ghost-danger` 危险样式。
- 模型网格改为 `minmax(min(330px, 100%), 1fr)`，窄屏（≤640px）由媒体查询降为单列；市场网格同理 `minmax(min(250px, 100%), 1fr)`。长简介 / 长 SHA / 长名称增加 `overflow-wrap:anywhere`，避免撑破卡片。
- 同类容器一并检查修复：表格操作列 `.table-actions`、作者申请 `.request-actions`、玩家“我的授权” `.my-card-actions`（`.my-card` 允许换行）、版本记录 `.version-row` / `.version-actions`、通知 `.notification-row`；390px 下 `.detail-meta` 单列、`.my-card-actions` / `.version-actions` 占满整行。表格保持 `.table-wrap` 内部横向滚动，页面本身不再出现横向溢出。
- 验证：项目无独立前端构建流水线（`app/static/app.js` / `styles.css` 由 FastAPI 直接提供，无 package.json），以 `node --check app/static/app.js` 作为前端语法构建检查；headless Chrome + CDP 在 **1440 / 1100 / 900 / 768 / 640 / 480 / 390 / 360 px** 实测模型卡片、用户 / 作者列表、市场详情、版本 / 更新弹窗、我的授权、通知页：**55/55 通过**，`.card-actions` 计算样式为 `flex-wrap: wrap`，按钮不重叠且均在卡片与视口内，480px 以下实际多行排列，无页面级横向滚动、无 JS 异常 / console.error / Log error。新增 CSS 回归断言在 `backend/tests/test_platform_meta.py`。

### 本地 / 测试种子账号（三个均可用户名密码直接登录）

| 用户名 | 密码 | 角色 | 测试 Minecraft UUID | 状态 / 说明 |
| --- | --- | --- | --- | --- |
| `admin` | `YesAdmin#2026` | `admin` | 无 | **保留现有默认测试管理员账号**；种子脚本默认不会覆盖已存在的 admin 密码 |
| `test_author` | `YesAuthor#2026` | `author` | `22222222-2222-4222-8222-222222222222` | `active`（正常 / 已通过），`minecraft_verified=true`，`minecraft_name=TestAuthor` |
| `test_player` | `YesPlayer#2026` | `player` | `11111111-1111-4111-8111-111111111111` | `active`（正常），`minecraft_verified=true`，`minecraft_name=TestPlayer` |

- 已在本地 `backend/data/yes.db` 执行种子脚本：新建 `test_author`、`test_player`，`admin` 已存在被跳过（原密码 / 账号未改动）；现有 `demo_*` / 其他账号数据均保留。
- 脚本：`backend/scripts/seed_test_accounts.py`（支持 `--database-url`、`--reset-passwords`）；CLI：`python -m app.cli seed-test-accounts [--reset-passwords]`；服务 `app/services/test_accounts.py::seed_test_accounts` 幂等，默认只创建缺失账号，`--reset-passwords` 只恢复 `test_author` / `test_player` 的测试密码 / 角色 / 已验证测试 UUID，**不会改动现有 admin**。
- 启动开关：`SEED_TEST_ACCOUNTS=true` 时应用 lifespan 启动执行同一幂等种子；默认 **false**（`.env.example` 已注明）。生产部署**必须保持 false**，并修改密码或删除这三个测试账号；固定测试密码仅用于本地 / 测试环境。
- 自动化测试：`tests/test_seed_test_accounts.py` 4 项（三账号创建与幂等、保留现有 admin 且重置只作用于 test_* 账号、启动开关、三账号端到端流程：作者上传公开模型 → 更新元数据 → 重新上传文件新增版本 → 上传私有模型并按测试玩家 UUID 授权；玩家市场自助领取 → `/mine` / 下载 → 通知；管理员查看用户 / 作者 / 模型列表与通知记录）。
- 该轮全量回归（当时）：**83 passed, 19 warnings in 约 39.5s**（78 项原回归 + 4 项种子账号 + 1 项 CSS 布局回归）；最新结果 **94 passed** 见上方。

> 历史提示：下方第 0–7 节保留阶段一各轮开发过程记录，部分早期描述（如“公开市场未实现”“管理员仅 CLI 创建”“本地密码登录”“旧导航”）已被顶部 2026-12-29 最新更新及 README.md / SPEC.md 取代；当前最终状态以上述最新文档为准。

## 0. 阶段一增量交接快照（本次完成，见 SPEC.md 最新版本）

### 0.1 本次完成范围

| 增量模块 | 状态 | 要点 |
| --- | --- | --- |
| 上传限制 / 文件头校验 | ✅ | 模型仅 `.ysm`，校验 YSGP v1/v2/v3 文件头防伪装；默认 20MB 后台可配置，超限 413；随机 ID 落盘 |
| 封面 | ✅ | 单张 jpg/png/webp，文件头 + 扩展名匹配；默认 5MB 可配置；`covers/` 独立目录与接口；替换删旧；无图占位 SVG |
| 模型字段 | ✅ | `description, version(缺省“未标注”), is_public(必填), cover_image_path, created_at, updated_at`；旧数据默认不公开 |
| 公开市场 | ✅ | 匿名列表 / 详情 / 搜索 / 分页 / 排序；`/api/market/models/{id}/claim` 要求已验证 UUID，直接授权无需作者审批，幂等 |
| 作者更新模型 / 版本 | ✅ | `PATCH /api/models/{id}`（元数据 + 外链）、`POST /api/models/{id}/file`（重新上传）；自动重算 sha256/size/updated_at；版本记录永久保留，旧文件按 count（默认3）或 days（默认30）策略清理，可后台配置 |
| 取消公开选择 | ✅ | 公开→不公开必须 `unpublish_authorization_action=keep|revoke`，缺省 422；撤销可立即或 7 天缓冲 |
| 取消授权 / 删除模型 | ✅ | `DELETE ...?mode=immediate|buffer` 软删除 / 缓冲；缓冲期内可取消（`cancel-delete` / `cancel-revoke`）；7 天到期由清理任务执行；立即撤权 / 删除但文件留到清理宽限 |
| 站内通知 | ✅ | 表 + 用户接口（列表 / 未读数 / 单条已读 / 全部已读）；授权、删除、缓冲开始 / 到期 / 取消、下架、转移等事件写入；未关联 UUID 的通知在 OAuth 绑定后可见 |
| 管理员补充 | ✅ | 用户列表（UUID 验证状态 / 已授权模型 / 取消授权 / 禁用 / 重置密码 / 软删除 / 修改）；作者管理（审批 / 禁用 / 修改 / 删除 / 已上传模型）；模型列表详情编辑 / 下架 / 恢复 / 删除 / 转移作者 / 授权数量；删除撤销队列、通知记录、手动清理；最后管理员保护；删除作者前必须处理模型 |
| 前端控制台 | ✅ | 市场、通知、用户管理、作者管理、队列、通知记录页面；模型更新 / 版本 / 封面 / 删除与撤销方式选择；设置页上传限制与版本保留；私有封面走 Bearer blob 加载 |
| 数据库迁移 | ✅ | `init_database()` 幂等增量升级 + 回填当前版本快照；独立脚本 `backend/scripts/migrate_phase2.py`（`--database-url` / `--cleanup`），旧数据不删，旧 OAuth / 存储配置不动 |
| 自动化测试 | ✅ | **111 passed**（原 63 项按新上传 / 软删除语义适配，OAuth 测试全部保留；15 项增量测试 + 4 项测试账号 + 1 项 CSS 布局 + 4 项删除确认后端 + 1 项确认前端契约 + 6 项安全自查 + 6 项 OAuth / 资料 / bootstrap + 1 项 UI 契约 + 3 项公开作者资料 + 1 项 OAuth 配置 / 登录入口契约 + 5 项手动 UUID / 作者玩家 / 领取 / 头像 + 1 项前端契约；最新见顶部） |
| 浏览器冒烟 | ✅ | headless Chrome 137 + CDP：25/25，通过管理员 / 玩家登录、市场领取、各新页面与弹窗；无 JS 异常 / console.error / Log error |

### 0.2 增量 API 速查

- 市场（匿名）：`GET /api/market/models?q=&page=&page_size=&sort=updated|newest|name`、`GET /api/market/models/{id}`；领取（Bearer）：`POST /api/market/models/{id}/claim`。
- 模型更新：`PATCH /api/models/{id}`、`POST /api/models/{id}/file`、`GET /api/models/{id}/versions`、`GET /api/models/{id}/versions/{version_id}/download`、`POST/DELETE /api/models/{id}/cover`、`GET /api/models/{id}/cover`。
- 软删除 / 缓冲：`DELETE /api/models/{id}?mode=immediate|buffer`、`POST /api/models/{id}/cancel-delete`、`DELETE /api/models/{id}/authorizations/{aid}?mode=`、`POST /api/models/{id}/authorizations/{aid}/cancel-revoke`。
- 通知：`GET /api/notifications`、`GET /api/notifications/unread-count`、`POST /api/notifications/{id}/read`、`POST /api/notifications/read-all`。
- 管理员：`GET/PATCH/DELETE /api/admin/users...`（含 `reset-password`、`authorizations`）；`GET /api/admin/models`、`GET/DELETE /api/admin/models/{id}`、`POST .../transfer|takedown|restore-takedown|cancel-delete`；`DELETE /api/admin/authorizations/{aid}?mode=`、`POST .../cancel-revoke`；`GET /api/admin/queues`、`POST /api/admin/cleanup/run`、`GET /api/admin/notifications`。
- 设置新增字段：`max_model_upload_bytes`（默认 20MB）、`max_cover_upload_bytes`（默认 5MB）、`model_version_retention_mode`（count|days）、`model_version_retention_count`（默认 3）、`model_version_retention_days`（默认 30）。保存后立即生效；未改动的 OAuth / 存储字段保持。

### 0.3 生命周期实际语义（细节见 SPEC 5.4）

- 有效授权 = `active` 或（`pending_revoke` 且未到 `revoke_after`）；到期后即使后台任务未跑，也不再视为有效。
- 立即撤销：`revoked` 现在生效、`purge_after=now+7d`；缓冲撤销：`pending_revoke`，7 天内仍有效、可取消，到期后 `revoked`（再 7 天后标记 `purged_at`，行永久保留）。
- 立即删除模型：`deleted` 现在生效，文件在清理宽限（`purge_after=now+7d`）后删除；缓冲删除：`pending_delete`，7 天内已有授权仍可访问，但市场立即隐藏、不可新领取，可取消（取消恢复 active），到期后清理（`purged` 墓碑 + 版本记录保留）。
- 后台任务：应用 lifespan 启动 `cleanup_loop`，默认 300 秒一次（`CLEANUP_INTERVAL_SECONDS`、`CLEANUP_BACKGROUND_ENABLED` 可经环境变量调整）；管理员也可 `POST /api/admin/cleanup/run` 手动清理。
- 旧版本文件清理：count 模式保留最近 N 个旧版本文件；days 模式保留最近 N 天（0 表示不保留旧文件）；每次内容更新后执行，并在定时 / 手动清理时再执行；仅清文件，版本记录永久保留。

### 0.4 本次测试命令与结果

```powershell
cd backend
$env:PYTHONDONTWRITEBYTECODE='1'
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider --disable-warnings
# 111 passed, 39 warnings in 43.0s（约）
```

新增测试：`tests/test_increment_uploads_versions.py`、`tests/test_increment_market.py`、`tests/test_increment_lifecycle_admin.py`、`tests/test_increment_migration.py`、`tests/test_seed_test_accounts.py`、`tests/test_delete_confirmation.py`、`tests/test_security_audit.py`、`tests/test_identity_profile_oauth.py`、`tests/test_public_author_page.py`、`tests/test_manual_uuid_author_avatar.py`。既有 `test_microsoft_oauth.py` 完整保留（MockTransport，不依赖真实 Minecraft API 审批），仅将其中的上传样本包装成合法 YSGP 容器、下载断言按实际入库字节调整。

浏览器冒烟临时数据 / 截图在 `backend/.test_runs/ui_check/`（已清理，不提交）。可检查页面地址：`http://127.0.0.1:8000/admin/`（启动后）；API 文档 `/docs`。

浏览器检查步骤（本机已有库启动时自动幂等迁移，旧数据保留；也可先运行 `python scripts/migrate_phase2.py` 手动确认）：

1. 启动后端（根目录 `start-backend.cmd` 或 `backend` 下 `uvicorn app.main:app --host 127.0.0.1 --port 8000`），打开 `http://127.0.0.1:8000/admin/`，用本地管理员账号密码登录。
2. 管理员侧栏依次打开「模型管理」（卡片展示封面 / 版本 / 公开 / 状态 / 作者 / 授权数 / 更新时间；“更新模型”“版本记录”“授权管理”“删除”、下架 / 恢复 / 转移作者）、「公开市场」「作者管理」「用户管理」「删除 / 撤销队列」「通知记录」「API Key」「系统设置」（上传限制与版本保留卡片）。
3. 以作者登录：登记模型时填写简介 / 版本并**必选公开或不公开**，上传 `.ysm`（会校验文件头，非 `.ysm` / 伪装内容会 422）；在“更新模型”中改简介 / 版本 / 公开状态、重新上传 `.ysm` 或更新外链、替换 / 移除封面，选择取消公开时“保留已有授权 / 撤销已有授权”；在“版本记录”查看当前 / 历史版本并可下载旧版本。
4. 以作者或管理员在授权管理中撤销授权 / 删除模型：选择立即执行或 7 天缓冲；缓冲项可在模型卡片“取消删除”或授权列表“取消撤销”。管理员可在「删除 / 撤销队列」查看并手动执行到期清理。
5. 以已验证的玩家（Microsoft OAuth 登录后）进入「模型市场」：搜索 / 分页 / 打开详情 → 点“自助领取授权” → “我的授权”出现并可下载；“消息通知”徽标与列表可看到授权、缓冲、撤销 / 删除等通知，支持标为已读 / 全部已读。
6. 管理员「用户管理」可对玩家取消授权（立即 / 缓冲）、禁用 / 启用、重置密码（弹窗显示一次性临时密码）、修改、软删除；「作者管理」对待审批作者通过 / 拒绝，对正常作者禁用 / 修改 / 删除（作者仍有未处理模型时删除被拒绝，需先转移或下架模型）。
7. Microsoft OAuth 按钮 / 配置 / 真实登录链未改动：真实 Minecraft API 审批未通过时最后 403 仍为预期；自动化回归用 MockTransport。

### 0.5 提交

阶段一各轮改动先本地 `git commit`，最终收尾后已统一推送到 `main`，未改写历史、未删除 `.gitignore`。阶段一未创建 `client-mod` / `server-plugin` / `ysm-adapter`。

## 1. 总体状态

| 模块 | 状态 | 说明 |
| --- | --- | --- |
| 基础后端 / 数据库 / API / Web 后台（阶段一） | ✅ 已完成 | FastAPI + SQLAlchemy 2.0；SQLite 开发默认，PostgreSQL 方言/驱动已接入但未做真实 PG 实例集成测试 |
| 阶段一增量（市场 / 封面 / 版本 / 软删除 / 通知 / 管理员补充） | ✅ 已完成 | 详见上方第 0 节与 `SPEC.md`；保留 OAuth / 存储 / 原 API 兼容 |
| Microsoft OAuth 登录 / 注册 | ✅ 已完成并经 Mock / 真实进程发起段 / 浏览器界面验收 | 授权码 + PKCE S256；未用真实 Azure 凭据直连微软 |
| 存储设置与安全迁移 | ✅ 已完成并经真实进程与浏览器验收 | `storage_root` 后台配置、固定子目录、路径校验、复制校验迁移、失败回滚、旧版兼容 |
| 管理员后台 | ✅ 已完成 | 模型、授权、作者审批、系统设置、Microsoft OAuth、存储设置、API Key |
| 阶段二：Forge 客户端模组 | ⛔ 未开始 | 没有 `client-mod`、登录/下载/校验代码 |
| 阶段三：单人/局域网 YSM 广播适配 | ⛔ 未开始 | 没有 `ysm-adapter`、没有写死或实现任何 YSM 频道/payload |
| 阶段四：Spigot/Paper 插件 | ⛔ 未开始 | 没有 `server-plugin` |
| 公开市场 | ✅ 已完成 | 公开列表 / 详情 / 搜索 / 分页 / 排序 / 自助领取；作者资料页、领取状态、作者名链接见顶部最新更新与 `SPEC.md` |

## 2. 已完成功能

### 2.1 基础后端与账号

- FastAPI 应用工厂与生命周期；`/admin/` 提供无外部 CDN 的原生 HTML/CSS/JS 控制台；`/docs` Swagger；`/api/health` 健康检查。
- 用户角色 `player` / `author` / `admin`，状态 `active` / `pending` / `disabled` / `deleted`；管理员可由 CLI、`BOOTSTRAP_ADMIN_MINECRAFT_UUID` 的首次 Microsoft OAuth 或后台角色管理产生，不开放手填 UUID 自助注册。
- **默认 / 生产只允许 Microsoft OAuth**；本地密码登录接口在默认模式 403，仅 `DEV_TEST_LOGIN_ENABLED=true` 的本地测试模式保留给旧自动化 / 种子账号接口（前端无密码表单）；bcrypt 哈希、HS256 JWT 7 天有效期、`GET /api/auth/me` 每次校验账号状态。历史 `password_hash` 数据保留。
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
- 未启用或配置不完整：生产登录页只显示“Microsoft 登录暂未启用”的配置提示（不回退本地密码表单）；直接访问发起地址 503；后台显示缺失项。启用且 Client ID / Tenant / Redirect URI 完整时 `GET /api/auth/microsoft/status` 返回 `{"enabled":true}`，登录页显示可点击 Microsoft 登录按钮。
- 成功：按已验证 `minecraft_uuid` 查找或创建账号，写入 `minecraft_name`、`minecraft_verified_at`；新账号 `username` 为玩家名小写（冲突时追加 UUID 短后缀，不接管旧账号），`password_hash` 为不可用于登录的 `!oauth!...` 占位。
- 新玩家 `active`；新作者遵循 `auto_approve_authors`（默认 `false` → `pending`，管理员审批后同一微软账号可登录）。已有账号角色不被后续 `role` 参数改变。
- 回调成功不把 JWT 放 URL：写一次性短期登录兑换码的 HttpOnly Cookie（数据库只存哈希，120 秒），302 `/admin/?oauth=success`，前端 `POST /api/auth/microsoft/exchange` 换取应用自己的 JWT。
- 失败：302 `/admin/?oauth_error=<稳定错误码>`，前端中文提示；覆盖 `oauth_not_configured`、`oauth_config_error`、`oauth_state_invalid`、`oauth_denied`、`oauth_token_exchange_failed`、`oauth_service_unavailable`、Xbox 封禁/无档案/地区/家长/未成年错误、`xsts_auth_failed`、`minecraft_app_not_approved`、`minecraft_no_profile`、`minecraft_auth_failed`、`minecraft_service_unavailable`、`author_pending`、`oauth_internal_error` 等。
- 下游 Microsoft / Xbox / XSTS / Minecraft token 只在单次回调内存使用，不写库、不写日志、不返回浏览器；不保存 refresh token。
- **历史手填 UUID 账号不自动升级为已验证**；默认密码登录已停用，仅本地测试模式可旧密码登录（前端不提供表单），且不能作为玩家使用 `/models/mine` 或受控下载。`GET /api/auth/me` 返回 `minecraft_name`、`minecraft_verified`、`display_name`、`bio`、`verified_badge`、`avatar_url` 等字段。

### 2.4 存储设置与迁移

- 管理员后台“系统设置 → 存储设置”与 OAuth 配置并列；仅 `role=admin` 可读写，数据库文件位置仍只由 `DATABASE_URL` 控制，后台无修改入口。
- `system_settings.storage_root` 默认 `./storage`，相对路径锚定 `backend/`；保存为规范化绝对路径；实际默认位置 `backend/storage/`。
- 固定子目录自动创建：`models/`（.ysm 模型本体）、`covers/`（封面图片，已实现封面业务）、`tmp/`（临时下载/迁移）。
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
- 登录页：生产 / 默认只显示 Microsoft OAuth 登录单入口（首次登录身份选择 + 可点击 Microsoft 按钮；OAuth 未配置时只显示配置提示，不回退本地密码表单）；仅 `DEV_TEST_LOGIN_ENABLED=true` 显示 TestAdmin / TestAuthor / TestUser 快捷按钮与“仅本地 / 自动化测试”说明，无登录 / 注册 tab、无用户名 / 密码 / 登录后台表单。
- 管理员导航：模型管理、公开市场、作者管理、用户管理、删除 / 撤销队列、通知记录、API Key、系统设置、账号管理。
- 作者导航：玩家中心（模型市场 / 我的授权 / 消息通知）+ 作者工作台（我的模型 / 账号管理）；玩家导航：模型市场 / 我的授权 / 消息通知 / 账号管理。
- 模型管理：登记模型弹窗（外链 / 上传文件切换、自动 SHA-256）、卡片展示大小/摘要/来源、授权管理弹窗（授予/撤销）、删除二次确认。
- 作者审批：待审批列表通过/拒绝、全部作者状态、侧栏待审批徽标。
- API Key：生成（黄色一次性明文提示，可复制，关闭后只显示前缀）、禁用/重新启用。
- 系统设置：作者自动审批开关；Microsoft OAuth 配置组（Client ID、Tenant、Redirect URI、可选 Secret 掩码、启用开关、状态提示、内联错误）；存储设置卡片（当前生效路径、已用/可用空间、`storage_root` 输入、迁移确认、旧版迁移按钮）。

## 3. 数据模型现状

- `users`：`id, username, password_hash, minecraft_uuid, minecraft_name, minecraft_verified_at, display_name, bio, role, status, created_at, deleted_at`；部分唯一索引 `uq_users_verified_minecraft_uuid` 与 `uq_users_display_name_active`；`display_name` 非空、`bio` 可空。
- `models`：`id, author_id, name, source_type, download_url, local_path, sha256_hash, file_size, created_at`；上传模型 `local_path` 当前为相对 `storage_root`，旧记录迁移前为裸文件名。
- `authorizations`：`id, model_id, player_uuid, user_id, source(manual_uuid/self_claim), status(active/pending_revoke/revoked), revoke_after, revoked_at, purge_after, purged_at, revoked_by_id, created_at`；`(model_id, player_uuid)` 唯一；`player_uuid` 不要求对应已注册 users 行。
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

登录：启动后浏览器打开 `http://127.0.0.1:8000/admin/`。**默认 / 生产只显示 Microsoft OAuth 登录入口**（首次登录身份选择 + 按钮）；配置并启用 OAuth 后，可通过 `BOOTSTRAP_ADMIN_MINECRAFT_UUID` 的 UUID 首次 OAuth 登录成为管理员。本地测试可在 `backend/.env` 设置 `DEV_TEST_LOGIN_ENABLED=true` 后重启，登录页只显示 **TestAdmin / TestAuthor / TestUser** 三个快捷按钮（分别对应 `admin` / `test_author` / `test_player` 测试账号）；默认不显示用户名 / 密码表单，`/api/auth/login` 仅测试模式可用。真实 OAuth 在 Minecraft API 审批未完成前最后一步 403 属正常。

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

最近一次执行结果：**111 passed, 39 warnings in 约 43.0s**（警告来自 FastAPI / Starlette / PyJWT 测试依赖的弃用或测试伪造短密钥提示，不是失败）。外部微软认证链由 `tests/test_microsoft_oauth.py` 的 `httpx.MockTransport` 完整模拟，无需真实微软账号、Token 或网络。本次新增测试文件见第 0.4 节与顶部“最新更新”。

测试文件：

- `tests/conftest.py`、`tests/support.py`：独立临时 SQLite、独立 `storage_base_dir`、上传/登录辅助。
- `tests/test_auth_admin.py`：密码登录、bcrypt、JWT、过期/篡改、作者审批、设置、API Key、CLI、旧注册 410。
- `tests/test_microsoft_oauth.py`：OAuth 配置校验、热生效、PKCE/state/一次性兑换码、完整认证链成功与错误映射、角色审批、账号复用/冲突、Secret 加密及日志脱敏。
- `tests/test_models_access.py`：上传/外链/哈希、路径安全、授权、`/mine`、lookup、下载、权限边界。
- `tests/test_platform_meta.py`：表结构、OpenAPI、静态后台、旧库迁移。
- `tests/test_storage_settings.py`：存储默认值/目录/空间、路径校验、409、迁移成功/幂等、目标冲突、源损坏、DB 回滚、空间不足、旧版收养、迁移脚本子进程。
- `tests/test_increment_uploads_versions.py`、`test_increment_market.py`、`test_increment_lifecycle_admin.py`、`test_increment_migration.py`、`test_seed_test_accounts.py`、`test_delete_confirmation.py`、`test_security_audit.py`、`test_identity_profile_oauth.py`、`test_public_author_page.py`、`test_manual_uuid_author_avatar.py`：阶段一增量与最终收尾功能回归（最新总结果 111 passed）。

历史人工 / 真实进程验收记录见 README 与 `docs/ACCEPTANCE.md`：真实 Uvicorn OAuth 20 项、真实 Uvicorn 存储 34 项（复制旧库，2 个旧模型 2,501,187 字节）、无头 Chrome OAuth 22 项 + 存储 17 项。真实微软 / Xbox / Minecraft 线上登录仍需要部署者自己的 Azure 应用与 Minecraft API 审批。

## 6. 已知限制与未完成项（交接注意）

1. **真实微软线上登录未在本机完成**：无真实 Azure Client ID / Secret / 审批，只用 MockTransport 验证协议与流程；首次真实联调按 README 第 10 节配置。Minecraft API 访问审批入口 <https://aka.ms/mce-reviewappid>，未通过时 `login_with_xbox` 403 → `minecraft_app_not_approved`。
2. **Minecraft Java 实际为个人微软账号**：Tenant 推荐 `consumers`；后台允许租户 GUID / `organizations` / `common`，但是否能完成 Xbox/Minecraft 链由微软决定。
3. **历史未验证账号**：不会自动升级；旧玩家需微软登录/注册为新已验证账号。旧库两个上传模型仍为旧 `local_path` 裸文件名时，后台会显示旧版待迁移提示，可用按钮或脚本迁移；旧文件保留作备份。
4. **PostgreSQL 未实机集成测试**：全部自动化与真实进程验收均在 SQLite；生产切换前在预发 PG 复跑。
5. **存储迁移同步执行**：大文件/慢盘可能耗时长，必要时用脚本在维护窗口运行；只迁移 `source_type=upload` 的模型记录，未登记的孤立旧文件不自动搬运也不删除；`covers/` 已用于封面业务，`tmp/` 预留。
6. **阶段二～四未开始（阶段二从此开始）**：阶段二**只做 Forge 1.20.1 客户端基础**：登录、进服同步 + 冷却、下载校验、玩家独立目录、临时下载成功再替换、本地只留当前生效版、完成提示；**先不做广播、暂不碰 YSM 协议**。阶段三 YSM 协议适配/广播必须先调研真实验证，禁止编造频道名/payload；阶段四服务端插件未实现。阶段二增量提醒：客户端平台地址必须可配置（不要写死 localhost）；旧模型更新替换规则需在客户端实现时定义并验证（先下载临时文件 → 校验 → 成功再替换 → 失败保留旧模型 → 本地只留当前生效版）。
7. **外部等待项**：Minecraft API 访问审批（<https://aka.ms/mce-reviewappid>）尚未完成；通过前真实 OAuth 最后一步 403 属正常，本地 / 自动化用 MockTransport 与开发测试登录验证。
8. 其它：外链自动哈希有 SSRF 面（可关闭 `REMOTE_HASH_ENABLED`）；外链不代理内容；上传没有 MIME/扩展名白名单；Web JWT 存 localStorage，生产应上 HTTPS/CSP；不保存 refresh token，无服务端 JWT 吊销列表。

## 7. 关键文档与入口

- `README.md`：完整使用、配置、OAuth / 存储部署指南、限制与参考资料。
- `docs/ACCEPTANCE.md`：手工验收 / 排查走查。
- `PROGRESS.md`：本交接快照。
- `SPEC.md`：当前真实状态规格与未开始路线图。
- `backend/scripts/migrate_storage.py`：存储迁移脚本。
- `start-backend.cmd`：Windows 一键启动。
