# YSM 模型授权与分发平台

面向 **Minecraft 1.20.1 Forge + YSM（Yes Steve Model）** 生态的个人开源模型授权与分发平台：作者上传或登记模型并管理授权，玩家用正版 Microsoft 账号登录后自助领取授权，客户端/服务端模组把被授权的模型安全同步到各自的 YSM 环境。

> 个人开源、用爱发电，原则是 **“防小人不防君子”**：它管理的是正常的分发与授权流程，不做 DRM，也不阻止服主或玩家持有本地模型文件。详细开发进度、历史阶段记录与旧版测试日志见 [PROGRESS.md](PROGRESS.md)。

![登录页（启用 Microsoft OAuth 时）](docs/screenshots/login.png)

## 1. 项目状态

- **阶段一 ✅ Web 后端与后台**：FastAPI + SQLAlchemy + 原生 HTML/CSS/JS 管理后台，强制 Microsoft OAuth 2.0（授权码 + PKCE）、模型上传/外链登记、公开市场、授权/撤销、7 天生命周期、站内通知、管理员运维与安全存储迁移。
- **阶段二 ✅ Forge 1.20.1 客户端模组**（`client-mod/` **0.2.0**，modId `ysm_platform_client`）：独立客户端令牌 + 正版 UUID 绑定，只负责把授权模型安全同步到本机 YSM 目录并提示；**不自动执行任何 YSM 指令**。
- **阶段三 ✅ Forge 1.20.1 服务端模组**（`server-mod/` **0.3.0**，modId `ysm_platform_server`）：仅专用服务器，服务端可信 UUID 查询授权 → 自动下载/校验/原子放置 → 自动调用 YSM 2.6.5 原生命令授权与合并重载；支持无人授权平台管理模型的宽限期自动清理。
- **当前部署形态（已上线）**：已部署至 **腾讯云 EdgeOne Pages Python 云函数 + Neon PostgreSQL + 私有 Cloudflare R2**，自定义域名 **https://ysmmodelplatform.cn**（`/api/health` 已验证返回 200；`/admin/` 静态后台由纯 Python 静态资源兜底模块随函数打包，线上页面与资源正常）；本地默认 SQLite + 本地 `backend/storage/`。模组安装包通过 GitHub Release **v0.3.0** 发布：`ysm-client-0.2.0.jar`（客户端 0.2.0）与 `ysm-platform-server-mod-0.3.0.jar`（服务端 0.3.0），适用 Minecraft 1.20.1 + Forge 47.3.0 + YSM 2.6.5。
- **旧路线说明**：原阶段三“客户端广播 + YSM 网络协议适配”已取消并降级为远期可选；旧 Paper/Spigot 服务端插件路线已取消并物理删除（无 `server-plugin/` 目录）。历史细节保留在 [PROGRESS.md](PROGRESS.md)。

**已知限制先看这里：**

- **EdgeOne 单请求体约 6MB**：模型文件默认走 **R2 预签名直传**（浏览器 PUT 到 R2，不经云函数），可上传超过 6MB 的模型（受后台 `max_model_upload_bytes` 限制）；旧 `/api/models/upload` 兼容入口、封面 `/cover` 上传仍经云函数，受约 6MB 限制（封面默认 5MB）。未启用 R2 时前端会回退旧上传入口，此时大文件无法通过 EdgeOne 上传，可改用外链模型。
- **EdgeOne 默认域名在“含中国大陆”区域**：需要绑定自定义域名或使用预览 token 访问（以 EdgeOne 控制台实际策略为准）；本地 / 其他区域与自定义域名按控制台配置。
- **ICP 备案未做**：自定义域名 https://ysmmodelplatform.cn 目前未完成中国大陆 ICP 备案；如在中国境内正式公网运营，请自行评估并完成相应备案 / 合规手续。
- **R2 桶需要配置 CORS**：浏览器下载会 307 跳转到 R2 预签名 URL，后台封面通过 `fetch` 加载，模型直传会 `PUT` 到 R2 预签名 URL；R2 桶需允许站点 Origin 的 `GET` / `HEAD` / `PUT`，允许 `Content-Type` 请求头并暴露 `ETag`（否则直传 / 后台封面会被浏览器跨域拦截；详见第 4 节）。
- **EdgeOne 没有为本项目配置原生定时触发**：`edgeone.json` 没有 `schedules`；7 天待删除/待撤销队列的到期状态推进与到期通知需要管理员手动执行清理接口，读取时的到期判断只拒绝访问，不删除文件（详见 4.6）。
- **真实微软登录**需要部署者自己的 Azure 应用注册，并完成 Minecraft Services API 访问审批；未审批时登录可能停在 `minecraft_app_not_approved`。
- **服务端模组**基于 YSM 2.6.5 原生控制台命令与目录机制，不解决 YSM 自身多客户端同步 issue #444；真实多客户端体验需实际游戏环境手动验收（见 [server-mod/README.md](server-mod/README.md)）。

## 2. 功能特性

### 2.1 Web 后端与后台（`backend/`）

- **认证与账号**
  - 强制 **Microsoft OAuth 2.0 授权码 + PKCE**（`response_type=code`、`code_challenge_method=S256`、一次性 `state`）；生产默认只显示 Microsoft 登录入口，不提供本地密码登录 / 注册表单。
  - 可选 Client Secret（公开客户端纯 PKCE 可留空；机密 Web 客户端可填），只以 Fernet 密文存数据库，界面掩码、API / 日志不回传明文或密文；`SECRET_KEY` 也用于 JWT 签名，生产必须固定随机长密钥。
  - OAuth 配置（`microsoft_oauth_enabled/client_id/tenant_id/redirect_uri/client_secret`）仅管理员可在后台“系统设置”修改，存于数据库 `system_settings`，保存立即生效；代码与 `.env` 不硬编码部署者值。Minecraft Java 个人账号推荐 `tenant_id=consumers`。
  - OAuth 完整链：Microsoft token → Xbox Live → XSTS → Minecraft Services profile → 绑定正版 UUID / 玩家名并标记 `minecraft_verified`；每次登录同步 `minecraft_name`，`display_name` 默认取正版名。`BOOTSTRAP_ADMIN_MINECRAFT_UUID` 可让指定正版 UUID 的活跃已验证账号成为管理员（首次 OAuth 创建、已有账号登录时提升、启动自愈提升；另有一次性 CLI `promote-admin`）。
  - 开发测试登录仅显式 `DEV_TEST_LOGIN_ENABLED=true` 时开启（TestAdmin / TestAuthor / TestUser 按钮与种子账号，供本地 / 自动化测试）；默认与生产必须 `false`，`SEED_TEST_ACCOUNTS=false`。历史 `password_hash` 字段保留兼容，不提供前端密码表单。
  - 角色 `player / author / admin`；账号资料 `display_name`（唯一、长度、保留词/敏感词/非法字符校验）与 `bio`（作者/管理员可编辑）；展示正版验证 badge（正版名 · UUID 后 6 位）；不泄露完整 UUID / 登录名 / 密码。
  - 作者公开资料页 `/authors/{id}`：display_name、正版验证标识、bio、仅 `is_public=true AND status=active` 的公开模型；禁用/删除/待审批/非作者 404。
  - Minecraft 正版头像由已验证 UUID 生成，经后端 `/api/avatars/{user_id}` 代理（主 Minotar、回退 Crafatar，可经 `AVATAR_*` 模板配置），双失败 404 时前端回退字母占位。

- **模型、授权与公开市场**
  - 作者/管理员上传 `.ysm`（校验 YSGP v1/v2/v3 文件头防伪装，自动 SHA-256/大小，随机存储名）或登记外链 URL（可自动流式拉取计算哈希/大小，可由 `REMOTE_HASH_ENABLED` 关闭；外链哈希存在 SSRF 面，生产按需限制）。
  - **大文件 R2 预签名直传**：`POST /api/models/upload-url`（作者 / 管理员；支持可选 `model_id` 用于更新已有模型）接收 `filename`、`file_size`、可选 `sha256`，校验 `.ysm` 扩展名与后台配置的上传大小上限，返回短时预签名 `PUT` `upload_url`、平台随机对象 key `upload_key`、`expires_in`（默认 600 秒，限制 300–900 秒）与 `method: "PUT"`；未启用 R2 时返回 409 `direct_upload_unavailable`。前端登记 / 更新选择文件后先在浏览器计算 SHA-256（按钮显示“计算 SHA-256 / 申请直传地址 / 直传 R2 / 校验上传文件”阶段进度），再 `fetch(upload_url, { method: "PUT", body: file })` 直传 R2，最后 `POST /api/models/upload-complete` 提交 key、SHA-256、大小与模型元数据；后端校验 key 格式与未被其他模型占用、R2 对象存在性、实际大小 / SHA-256 / YSGP 文件头，通过后才登记新模型或替换文件并新增版本（`model_id` 时支持原更新元数据 / 取消公开 / 撤销授权确认）。`POST /api/models/upload-cancel` 可清理尚未登记的临时对象（已被模型引用的 key 拒绝删除）；直传重复 SHA 的 409 保留临时对象供同一 key 确认后重试，前端取消时调用清理。旧 `POST /api/models/upload` 与 `POST /api/models/{id}/file` 保留为小文件 / 兼容入口，R2 未启用或浏览器不支持本地 SHA-256 时前端自动降级到旧入口。
  - 模型元数据 `description / version / is_public / cover_image_path / created_at / updated_at`；支持替换文件、更新外链、版本快照（记录永久保留，旧文件按“最近 N 个旧版本 / 最近 N 天”保留策略清理）；封面支持 jpg/png/webp 文件头校验，默认 5MB、可配，无封面返回占位 SVG。
  - **模型作者（原作者）与模型出处**：`models` 新增可选字段 `model_creator`（作品原作者，可与平台上传账号不同）与 `model_source`（模型出处 / 分类），均可空、`VARCHAR(100)`；后端 trim、拒绝控制字符、空值保存为 `NULL`，旧模型自动为 `NULL`（界面显示“未标注”，不进入筛选列表，选择“全部”时包含）。`POST /api/models`、`POST /api/models/upload`、`PATCH /api/models/{id}`、`POST /api/models/{id}/file` 支持这两个字段；`PATCH` 未提交字段保持原值，显式空字符串 / `null` 清空。`ModelOut` / `AdminModelOut` / `MarketModelOut` 与公开作者资料页均返回。公开市场 `GET /api/market/models` 的 `q` 同时匹配模型名称、简介、版本、平台作者显示名、`model_creator`、`model_source`；支持 `creator=<value>&source=<value>`（兼容 `model_creator=` / `model_source=`）精确筛选，可与 `q` / 排序组合；`GET /api/market/filters` 返回 `creators` / `sources` 去重排序列表，只统计 `is_public=true AND status=active` 模型（不泄露非公开模型）。前端登记 / 更新表单可填、回填并显示字符上限；模型管理卡片、公开市场卡片 / 详情、公开作者资料页与管理员视图展示“模型作者 / 模型出处”，公开市场卡片与详情可点击标签快速筛选，并提供下拉筛选与“清除筛选”；“平台作者”始终指平台上传账号（`author_id`）。线上部署后使用 `DATABASE_URL_UNPOOLED` 执行一次 `python -m app.cli migrate-db` 幂等补列。
  - **相同 SHA-256 重复内容提示**：上传文件、外链登记（有 SHA 时）、重新上传文件、更新外链计算完 SHA-256 后，查询其他未处于 `deleted/purged` 的同哈希模型（排除当前模型自身）。SHA-256 只用于提示可能内容相同，**不作为版权归属依据**，不自动覆盖/合并作者、不自动共享授权、不共享对象文件；不同作者确认后仍各自生成独立模型记录与独立 `models/<uuid>.ysm` 对象。未带 `confirm_duplicate=true` 时返回 **409** 结构化提示（`duplicate_sha256: true`、`duplicate_warning` / `message` 为“平台已存在内容完全相同的模型，请确认是否为本人作品或有权重复登记。”、`duplicate_models` 最小摘要），不创建/更新模型；旧 `/upload` / `/{id}/file` 拒绝时不保留新对象，直传 `upload-complete` 的重复 409 保留临时对象供同一 key 确认后重试（用户取消时前端调用 `upload-cancel` 清理），其余校验失败会删除临时对象。作者勾选“我确认有权登记/更新该模型”并带 `confirm_duplicate=true` 重试后方可继续。已有公开且 active 模型摘要含 id、name、作者 display_name / 正版验证标识、公开状态、创建时间；非公开模型只给 id/非公开标记/创建时间（不泄露名称、作者、下载地址、路径、封面路径或完整 UUID）。系统设置 `duplicate_sha256_block_upload`（默认 false）开启后拒绝全部重复 SHA 上传（即使带确认也返回 409 `duplicate_sha256_blocked`）；关闭时允许确认后继续。数据库 `models.sha256_hash` 仅有普通非唯一索引 `ix_models_sha256_hash`（无全局唯一约束；旧库由 `init_database` 幂等补普通索引）。
  - 手动 UUID 授权（标准 36 位或 32 位无连字符规范化，不要求目标已注册；来源 `manual_uuid` / `self_claim`，`user_id` 可后补关联已验证账号）、同一 UUID 对同一模型已有效授权时手动授权幂等成功（200，不新增记录 / 不重复通知 / 不占额外名额）、撤销/缓冲撤销、取消撤销。
  - **模型授权管理弹窗只显示当前有效授权**：`GET /api/models/{id}/authorizations` 默认只返回 `active` 与未到期的 `pending_revoke`（按 `authorization_is_effective` 过滤）；`revoked` / 已过期 / 待清理历史行不再返回给弹窗，前端弹窗仅渲染这些有效行并按 `active` 统计数量；数据库历史记录保留，管理员用户授权历史、删除 / 撤销队列、通知与审计仍可查看完整历史。
  - **每玩家有效授权上限**：系统设置 `max_authorizations_per_player`（默认 **10**，**0 表示不限制**；环境变量 `MAX_AUTHORIZATIONS_PER_PLAYER` 可提供默认值，管理员后台保存的 `system_settings` 覆盖；负数 422）。按规范化 `player_uuid` 统计 `status=active` 的授权总数；公开市场自助领取、分享链接 `POST /api/claim/{token}`、作者 / 管理员手动 UUID 授权在新增或重新激活前统一校验（同一模型已有有效授权幂等返回，不占名额）。达到上限返回 409 `{code:"authorization_limit_reached", message:"每个玩家最多拥有 N 个有效授权，请先取消部分模型授权后再领取"}`；手动 UUID 授权返回 `该 UUID 已达到最大有效授权数（N），无法继续分配`，前端在授权管理区域 / 领取页 / 提示中原样展示。只限制新增，**不自动撤销已有超限授权**；撤销 / 管理员取消授权后名额释放。SQLite 使用进程内锁、PostgreSQL 使用按 UUID 哈希的事务级 advisory lock，防止并发请求超限；失败时不创建授权、不增加分享链接 `claim_count`、不发送成功通知。后台「系统设置 → 上传限制与版本保留」可查看 / 修改，保存立即生效。
  - 公开市场列表/详情/搜索/分页/排序匿名可读，只展示 `is_public=true AND status=active`；**默认每页 16 条**（`page_size` 可覆盖，范围 1..50；`page` / `pages` / `total` 按实际 page_size 计算），保留搜索 / 排序 / 模型作者与出处筛选和分页组合；响应脱敏（不含下载地址、外链真实 URL、哈希、私有模型）；登录且 Minecraft UUID 已验证用户可自助领取授权（幂等，`already_authorized` 返回 200；缓冲待撤销期间仍有效且不重置撤销计划）。
  - 公开市场封面：列表/详情统一返回同源相对 `cover_url`（有封面为 `/api/models/{id}/cover`，无封面为 `/admin/cover-placeholder.svg`）；公开且 active 模型的封面匿名可读（私有模型封面匿名 404），R2 模式下返回 307 短时预签名地址；前端公开市场卡片的 `img` 直接加载同源封面并跟随 307，后台/公开市场/公开作者页/详情统一使用 `coverImageHtml` 与占位图回退，404/401/403/加载失败均显示 `/admin/cover-placeholder.svg`，不显示裂图。
  - `/api/models/mine` 与 `/api/models/mine/cards` 只返回当前已验证 UUID 的有效授权；作者同时拥有玩家中心与作者工作台；模型/市场/我的授权卡片作者名可点进公开资料页。
  - **账号管理「我的授权」与自行取消**：`GET /api/auth/my-authorizations`（Bearer JWT）只按当前账号已验证正版 UUID 返回 `status=active` 的授权：`model_id`、模型名称、平台作者 `display_name`、来源（`self_claim` / `share_link` / `manual_uuid`）、授权时间、`is_public`、`model_status`，以及 `active_count` / `limit`（0 表示不限制）；未验证 UUID 返回 `verified:false` 空列表与提示；不返回下载地址 / `local_path` / SHA / 文件大小 / 其他用户 UUID。`DELETE /api/auth/my-authorizations/{model_id}` 只能取消当前账号自己的有效授权（他人模型统一 404），立即置 `revoked` 并释放名额、写站内通知（复用既有 immediate 撤销语义）；重复取消幂等返回 200 `already_cancelled:true`；不影响模型、作者或其他玩家。账号管理页新增全宽“我的授权”区块（计数 / 上限文本、来源标签、授权时间、取消授权按钮），玩家中心“我的授权”同样展示来源 / 时间 / 计数并提供取消按钮，两处共用同一接口与强二次确认弹窗（说明释放名额、客户端下次同步清理平台管理目录、不会删除玩家自己放置的模型）；取消后刷新列表与计数。上限仍沿用 `max_authorizations_per_player`（默认 10，0 不限制）。
  - 受控下载：JWT + 有效授权（作者/管理员或有效授权玩家）；下载必须过鉴权，公开模型也需先领取；上传文件存于非静态挂载目录，不能凭 `/storage/...` 或猜测模型 ID 下载。

- **生命周期、通知与管理员运维**
  - 删除模型 / 撤销授权支持立即或 7 天缓冲；立即操作与高风险删除有统一二次确认弹窗 + 后端强制 `ConfirmationRequest`（`confirm`、`confirm_text`、`acknowledge_immediate`；后端独立校验权限/保护规则）。缓冲期间可取消；状态机 `active / taken_down / pending_delete / deleted / purged`、授权 `active / pending_revoke / revoked` 等。
  - 管理员可管理用户（审批/角色/状态/软删除/恢复/永久删除）、作者（模型数/审批/禁用/删除）、模型（下架/恢复/转移作者/删除）、删除撤销队列、全站通知记录、API Key、系统设置、存储设置；不能删除/禁用/降级最后一个活跃管理员，删除仍有未处理/历史模型外键占用的作者会被拒绝并提示先转移。
  - **管理员疑似重复标记**：管理员模型列表 / 详情（`/api/admin/models`、`/api/admin/models/{id}` 及管理员视图使用的 `/api/models`）返回 `duplicate_sha256`、`duplicate_count`（同 SHA 的其他生命周期内模型数量）、`duplicate_models`（id、名称、作者 display_name / 正版标识、公开状态、创建时间）与 `duplicate_warning`；管理后台模型卡片显示“疑似重复 N”徽标并可展开同 SHA 摘要，编辑详情弹窗也显示管理员标记。仅提示管理员人工判断，不自动下架/合并/共享授权，不暴露下载地址或存储路径。
  - 账号永久删除（`DELETE /api/admin/users/{user_id}/permanent`）：强二次确认；同一事务物理删除 `users` 行并清理 client_tokens、notifications、OAuth 兑换码，`authorizations.user_id` 置空但授权按 `player_uuid` 保留；释放用户名/UUID 供重新注册，旧 JWT/客户端令牌失效；最后一个活跃管理员或有模型外键占用则拒绝。
  - API Key：`/api/admin/api-keys` 创建时明文只返回一次，数据库只存 SHA-256 哈希与前缀；启用/禁用与永久删除立即生效；仅用于 `X-API-Key` 的查询/服务端接口，不接受网页 JWT 替代。
  - 客户端令牌：登录用户在「账号管理 → 客户端令牌」可生成、列表、撤销、重新生成及**永久删除**自己的令牌；`DELETE /api/auth/client-tokens/{token_id}/permanent` 仅操作当前账号的令牌（他人 ID 统一 404），要求后端强二次确认（`confirm=true`、`acknowledge_immediate=true`、`confirm_text` 匹配令牌名称 / 前缀 / ID，前端统一弹窗需勾选确认并输入名称/ID）；有效与已撤销令牌均可永久删除，物理删除记录后列表不再显示，旧令牌请求 `/api/client/*` 立即 401，不影响其他令牌。
  - 站内通知（无邮件/短信/Webhook）：授权/删除/缓冲开始/到期/取消/下架/转移等事件入库；用户未读计数、单条/全部已读；未绑定账号 UUID 的预授权通知在 OAuth 绑定后可见。
  - 存储设置：`storage_root`（默认 `./storage`，锚定 `backend/`）只能在管理员后台修改，保存时规范化并拒绝穿越、系统关键目录、源码/静态目录；已有上传模型时切换路径需走 `POST /api/admin/storage/migrate`（复制 → SHA-256/大小/写入校验 → 单事务更新相对路径与配置；失败保留旧配置与原文件，旧副本保留；外链不迁移）。旧版 `UPLOAD_DIR` 裸文件名仅兼容读取，可用后台或 `backend/scripts/migrate_storage.py` 收养迁移。
  - 对象存储抽象：本地 `LocalObjectStorage`（默认）；四个 `R2_*` 齐全时切换私有 `R2ObjectStorage`（boto3 `endpoint_url`、流式 `upload_fileobj`、数据库只存对象 key `models/...` / `covers/...`）；普通下载 307 短时预签名 GET，Forge 服务端模组受控代理流返回 200 原始字节并带 `X-Content-SHA256`；R2 只删除平台前缀对象，不触碰外链原对象/服主文件；部分 R2 配置启动失败不静默回退。
  - API 文档：本地启动后 Swagger `/docs`；完整接口、错误码、状态机与数据库字段见 [SPEC.md](SPEC.md)；历史增量细节已归档在 [PROGRESS.md](PROGRESS.md)。
  - **GitHub Releases 模组下载**：首个 Release 已发布：[v0.3.0 — YSM Platform Client/Server Mods](https://github.com/Inaba-Am/ysm-model-platform/releases/tag/v0.3.0)（资产 `ysm-client-0.2.0.jar`、`ysm-platform-server-mod-0.3.0.jar`）。公开接口 `GET /api/mods/latest` 从 GitHub Releases API 读取仓库（`GITHUB_REPO`，默认 `Inaba-Am/ysm-model-platform`）最新 Release，按资产名匹配 `.jar`：客户端包含 `ysm-client`、服务端包含 `ysm-server` 或 `ysm-platform-server`（排除 sources/javadoc）；返回 `available / client_url / server_url / version / updated_at / release_url / releases_url / message`。后端默认内存缓存 10 分钟；可选 `GITHUB_TOKEN` 仅用于提高 GitHub API 限额（绝不返回前端或写入日志）；Release / 资产缺失或网络失败时返回 `available:false` 与 Releases 页面链接。登录页、公开作者页及控制台侧边栏（管理员 / 作者 / 玩家共用）均显示“客户端模组 / 服务端模组”下载按钮与最新版本 / 更新时间，无需登录即可打开公开入口；不可用时显示“暂无可用构建”和 GitHub Releases 链接。
  - **模型分享 / 自动授权领取链接**：作者（或管理员）可在模型「授权管理」弹窗中为任意自有模型生成分享链接（模型可不公开，不进入公开市场），查看令牌前缀 / 当前链接 / 领取人数，复制链接、强二次确认后重新生成（旧链接立即失效）、禁用 / 启用；每个模型当前一条未撤销记录，历史行保留用于审计。链接使用后台配置的公网基础地址 `PUBLIC_BASE_URL` 拼装 `{PUBLIC_BASE_URL}/claim/{token}`（**不使用 request.base_url**）；未配置时前端输入框 / 按钮置灰并提示“管理员尚未配置公网基础地址，请联系管理员处理”，后端生成 / 重置返回 409 `public_base_url_not_configured`。修改 `PUBLIC_BASE_URL` 后新生成 / 重建链接立即使用新地址；已生成的旧链接仍指向旧域名，需作者重新生成。落地页 `/claim/{token}`：未登录自动携带 `return_to=/claim/{token}` 跳转 Microsoft OAuth（首次登录自动建号并绑定正版 UUID），返回后前端自动 `POST /api/claim/{token}` 领取（绝非 GET 写库）；有效 token 且模型可用 / 作者正常 / 当前账号已验证正版 UUID 时发放授权（来源 `share_link`），已拥有则幂等返回，新领取使 `claim_count +1`；非法 / 撤销 / 禁用 / 模型不可用统一显示“链接已失效”不泄露模型敏感信息。公开预览接口 `/api/share/{token}`（及 `/api/claim/{token}/info`）只返回名称、简介、版本、封面 URL、作者显示名 / 正版徽标，不含下载地址、存储路径、SHA、文件大小等；领取成功后响应同样不返回下载地址 / SHA / 路径，玩家通过既有授权接口 / 客户端令牌下载。领取接口有按客户端 IP 的简单滑动窗口限流（120 次/分钟），token 为 256-bit 随机值；token 以 SHA-256 哈希查找 + 加密存储用于作者复制完整链接。详细规则见 SPEC 第 23 节。
  - **分享链接有效期与领取人数上限**：`model_share_links` 新增可空 `expires_at`（NULL = 永久有效）与 `max_claims`（NULL 或 0 = 不限制）；本地 SQLite / 线上 PostgreSQL 由 `init_database()` 幂等补列（线上部署后执行一次 `python -m app.cli migrate-db`）。`POST /api/models/{id}/share-link` 支持可选 `expires_in_days`（1..3650）或 `expires_at`（二选一）与 `max_claims`（0..1,000,000），未传默认永久 / 不限制；`PATCH /api/models/{id}/share-link` 支持修改 `enabled`、`expires_in_days` / `expires_at`（`expires_at:null` 清空为永久）与 `max_claims`（`null` / `0` 不限制），保存后立即生效；重新生成保留当前有效期 / 上限设置并从 0 重新统计领取人数。列表 / 详情返回 `expires_at`、`max_claims`、`claim_count`、`remaining_claims`、`expired`；领取 `POST /api/claim/{token}` 与公开预览校验 `expires_at` 未过期且 `claim_count < max_claims`（若设置上限），过期返回 409 `share_link_expired`（“链接已过期”），满员返回 409 `share_link_claim_limit_reached`（“领取人数已达上限”），不泄露模型敏感信息；已拥有有效授权的玩家在满员链接上重复领取仍幂等成功且不增加 `claim_count`，过期链接一律拒绝新领取。作者端分享链接区域新增有效期（永久 / 指定天数 / 指定到期时间）与领取人数上限（不限制 / 指定人数）设置、到期时间与已领取 / 上限 / 剩余名额展示、已过期 / 已满员徽标与保存按钮；过期或满员落地页显示明确提示。

### 2.2 客户端模组（`client-mod/`，Forge 1.20.1 仅客户端）

- modId `ysm_platform_client`，版本 `0.2.0`；Minecraft 1.20.1 + Forge 47.3.0，JDK 17，构建产物 `client-mod/build/libs/ysm-client-0.2.0.jar`，服务器无需安装。
- **独立客户端令牌**：网页「账号管理 → 客户端令牌」生成（明文只显示一次，后端只存哈希）、列表、撤销、重新生成、永久删除（强二次确认、物理删除后立即失效）；客户端请求同时带 `Authorization: Bearer ysm_client_...` 与 `X-Minecraft-UUID`；后端校验令牌有效、账号 active、已验证、UUID 与令牌绑定一致，不匹配返回 403“该令牌属于其他正版账号”。
- 客户端按当前游戏 UUID 分文件保存令牌与同步状态，绝不混用不同正版账号的令牌；进世界按冷却自动同步，也有 `/ysmplatform set-url | login | sync | status | browser | logout | help`（别名 `/model-platform`）。
- 运行时动态探测 YSM 目录（2.x `config/yes_steve_model/custom`；3.x 快照 `ysm/model`）；平台写入独立逐玩家目录 `<YSM模型目录>/ysm-platform/<当前UUID>/`，只写标准 `.ysm` 文件。
- 拉取 `/api/client/models/mine` 当前 UUID 有效授权列表；下载经 `/api/client/models/{id}/download` 受控接口（跨源重定向同时剥离 Bearer 与 UUID 头）；下载 `.part` 临时文件 → YSGP 类型/大小/SHA-256 校验 → 全部通过才原子替换；失败保留旧模型；本地只留当前生效版本。
- **只提示，不执行**：完成后只在聊天栏/动作栏提示重载 YSM 或重启，不自动调用 `/ysm auth` / `/ysm model reload`，不自动切模；令牌失效/撤销中止同步但保留本地旧模型与玩家文件；授权撤销只清理平台管理目录中平台记录的文件，不碰玩家自己的模型。
- 自动探测面向 YSM 2.2.1+ 与 3.x 快照（更老 YSM 不识别嵌套隔离目录）；单线程无断点续传；令牌明文保存在本机 `ysm-platform/sessions/<uuid>.json`，共享电脑请及时在网页撤销。详细配置项与手动验收见 [client-mod/README.md](client-mod/README.md) 与 [client-mod/MANUAL_ACCEPTANCE.md](client-mod/MANUAL_ACCEPTANCE.md)。

### 2.3 服务端模组（`server-mod/`，Forge 1.20.1 仅专用服务器）

- modId `ysm_platform_server`，版本 `0.3.0`；Forge 1.20.1-47.3.0 / JDK 17 / Gradle 8.8；产物 `server-mod/build/libs/ysm-platform-server-mod-0.3.0.jar`；物理客户端/集成服加载时禁用全部功能，客户端不必安装本模组；不声明 YSM 为强制依赖，缺失时明确报错降级不崩服。
- 服务端可信正版 UUID + 平台 API Key 异步查询 `/api/server/lookup/{uuid}`（TTL 缓存、并发去重、限流、降级；`notify_ops` 仅向在线 OP 发摘要）；下载上传模型走受控 `/api/server/models/{id}/download`（再次校验 API Key + UUID 有效授权），外链只从 lookup 原始 `download_url` 直连且**不携带平台 API Key**。
- 下载到临时文件后校验 `.ysm` 扩展名 / YSGP 头 / 大小 / SHA-256，再在主线程原子放到服务端 `config/yes_steve_model/auth/ysm-platform/platform-<模型id>.ysm`；只操作平台清单 `config/ysm_platform_server_manifest.json` 记录的文件与平台授予的 YSM 授权，服主手动文件/授权永不覆盖或删除。
- 自动以服务端控制台权限（不伪造玩家 OP、不伪造数据包）调用 YSM 2.6.5 原生命令：`ysm auth <玩家名> add|remove "<YSM模型ID>"`（模型 ID 含 `/` 必须带引号）；文件新增/更新/删除后按批合并一次 `ysm model reload`，等待真正重载完成再授权；重载失败/超时/未知命令明确记录并降级，不误记授权、不崩服。
- 作者更新（版本/哈希变化）自动重新下载校验、原子替换、合并刷新并授权；撤销/删除只撤销平台清单记录的 YSM 授权，保留仍被其他已知玩家引用的模型。
- **Phase 3C 无人授权平台管理模型宽限期自动清理**：只追踪本服成功 lookup 过的玩家 UUID 最新授权结果；“引用归零”仅指本服已知玩家中无有效引用，不代表全站无授权。归零进入 `pending_cleanup`（默认宽限 3 天，恢复引用取消），到期后再次确认引用为 0、路径合法、平台 YSM auth 残留可清除（残留玩家必须在线才用真实原生命令移除，离线则延后重试）后删除平台管理副本与清单项并合并一次 reload；删除失败保留 pending 重试。配置与触发见下节。

#### 服务端配置、命令与清理触发

- 配置文件：`config/ysm_platform_server.toml`；清单：`config/ysm_platform_server_manifest.json`；受管目录：`config/yes_steve_model/auth/ysm-platform/`。
- 关键配置默认值：`api_base_url=""`、`api_key=""`（为空时后端查询关闭；API Key 不写日志/不显示明文）、`auto_download_models=true`、`auto_auth_enabled=true`、`auto_reload_enabled=true`、`keep_unreferenced_models=false`、`auto_cleanup_enabled=true`、`cleanup_grace_days=3`（0..3650，可小数，归零不会立即删）、`cleanup_check_interval_hours=6`（0.0001..168）、`cleanup_on_server_stop=false`、`require_online_mode=true`。完整配置表见 [server-mod/README.md](server-mod/README.md)。
- 管理员命令（OP 权限 ≥ 2，控制台可用）：`/ysmplatform status`、`/ysmplatform lookup <玩家>`、`/ysmplatform sync <玩家>`、`/ysmplatform rescan`、`/ysmplatform reload`、`/ysmplatform cleanup status`、`/ysmplatform cleanup run`、`/ysmplatform cleanup cancel <model>`。
- **实际清理执行触发**：玩家进服/退服事件（`auto_cleanup_enabled=true` 且 `keep_unreferenced_models=false` 时触发已到期清理检查）、`cleanup_check_interval_hours` 定时器（reload 重排定时器）、管理员 `/ysmplatform cleanup run`、以及开启 `cleanup_on_server_stop=true` 时的正常停服清理（停服清理跳过 YSM reload）。`lookup`/`sync`/`rescan` 只更新引用、待清理标记或宽限期，不直接执行清理删除；`cleanup cancel` 固定保留直到未来新引用循环。
- **只清理平台管理范围**：仅删除清单内匹配 `auth/ysm-platform/platform-<数字>.ysm` 的副本与平台 `add` 留下的在线可清 YSM auth 残留；不碰服主手动模型/授权/客户端/后端文件；不修改 `.ysm` 文件、不碰 `<free>` / `<hash>`。
- YSM 2.6.5 调研、命令语法与多客户端同步 issue #444 说明见 [STAGE3_RESEARCH.md](STAGE3_RESEARCH.md) 与 [server-mod/README.md](server-mod/README.md)。

## 3. 快速开始 / 本地开发

### 3.1 环境要求

- Python **3.11+**（本机以 Python 3.13.1 / Windows 验收；项目代码兼容 EdgeOne Python 3.10 运行时，云函数依赖以 [cloud-functions/requirements.txt](cloud-functions/requirements.txt) 锁定为准）。
- Windows 可直接双击 [start-backend.cmd](start-backend.cmd)；Linux/macOS 使用等价命令。
- 模组构建需 **JDK 17**、Minecraft 1.20.1 + Forge 47.3.0（Gradle Wrapper 8.8，无需预装 Gradle；`gradle.properties` 不写任何本机 JDK 路径）。
- YSM（Yes Steve Model）2.6.5 为外部模组，不包含在本仓库。

### 3.2 启动后端（本地 SQLite + 本地存储）

```powershell
cd backend
# 干净机器才需要：
# python -m venv .venv
# .\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt

# 本地配置（不要提交 backend/.env；已有可跳过，勿覆盖真实密钥）
Copy-Item .env.example .env
# 编辑 .env：至少设置稳定的 SECRET_KEY（未设置时进程内随机，重启后旧 JWT / OAuth Secret 密文会失效）

# 创建管理员（若尚未创建）
.\.venv\Scripts\python.exe -m app.cli create-admin --username admin

# 启动
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

- 本地入口：后台 <http://127.0.0.1:8000/admin/>、Swagger <http://127.0.0.1:8000/docs>、健康检查 <http://127.0.0.1:8000/api/health>。仓库根也可运行 `uvicorn main:app --reload`（`main.py` 仅 re-export 后端 `app`，不含云函数入口标记）。
- 默认配置下登录页只显示 Microsoft OAuth；部署者需按 3.3 配置自己的 Azure 应用并完成 Minecraft API 审批。首次本地开发可在受控的本地 `.env` 中临时显式设置 `DEV_TEST_LOGIN_ENABLED=true`、`SEED_TEST_ACCOUNTS=true` 使用 **TestAdmin / TestAuthor / TestUser** 一键模拟登录与种子账号（固定测试密码，**仅本地 / 测试环境**）；生产必须保持 `DEV_TEST_LOGIN_ENABLED=false`、`SEED_TEST_ACCOUNTS=false`，不要保留测试账号。
- 启动时 SQLite 自动执行幂等 `init_database()` 增量迁移（补列/部分唯一索引/版本快照，不删除已有账号、模型、授权、版本或设置）。PostgreSQL/Neon 生产模式**不在应用启动执行 DDL**，需先运行迁移（见第 4 节）。
- 本地自动测试（不需要真实微软账号；OAuth 链由 `httpx.MockTransport` 模拟）：

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -q
```

- 辅助脚本（在 `backend/` 下运行）：`scripts/migrate_phase2.py`（旧库增量迁移，可 `--database-url` / `--cleanup`）、`scripts/migrate_storage.py`（本地存储目录迁移/旧 `UPLOAD_DIR` 收养）、`scripts/seed_test_accounts.py`（仅本地测试种子）、`scripts/migrate_db.py`（Neon/PostgreSQL 迁移入口）、`scripts/promote_admin.py`（安全一次性提升已验证活跃管理员）。

### 3.3 配置 Microsoft OAuth（管理员后台）

1. 在 Microsoft Entra 管理中心注册应用（个人账号选包含个人 Microsoft 帐户的类型，`microsoft_tenant_id` 推荐 `consumers`；不要选 SPA 平台）。
2. 首选公开客户端（纯 PKCE）：平台选 **Mobile and desktop applications**，重定向 URI 填实际回调地址（本地 `http://localhost:8000/api/auth/microsoft/callback`，生产 `https://<你的域名>/api/auth/microsoft/callback`），开启 Allow public client flows，Secret 留空；若 Azure 要求机密客户端，则用 **Web** 平台 + Client Secret，本服务仍会带 PKCE。
3. 在 Minecraft API 访问审核表（<https://aka.ms/mce-reviewappid>）提交 Application (client) ID 等待审批；未审批时 Minecraft 登录步骤返回 403 属预期。不需要 Graph `User.Read`；授权 scope 为 `XboxLive.signin`。
4. 管理员登录后台 → **系统设置 → Microsoft OAuth 配置**：填 Client ID、Tenant ID、Redirect URI（必须与 Azure 逐字符一致）、可选 Client Secret，开启开关保存即生效（无需重启）。Client Secret 仅以 `SECRET_KEY` 派生密钥的 Fernet 密文入库，界面/接口不回显。
5. 本地 / 生产重定向 URI 的 host、端口、路径必须与 Azure 注册一致；配置未启用/不完整时登录页只显示配置提示，直接访问登录发起地址返回 503。完整排错与 Azure 步骤见 [PROGRESS.md](PROGRESS.md) 归档的旧 README 第 10 节或 [SPEC.md](SPEC.md)。

### 3.4 构建客户端 / 服务端模组

```powershell
# 客户端（仅客户端，拖入客户端 mods/）
cd client-mod
.\gradlew.bat build          # 产物 build/libs/ysm-client-0.2.0.jar

# 服务端（仅专用服务器，放入服务端 mods/）
cd ..\server-mod
.\gradlew.bat build          # 产物 build/libs/ysm-platform-server-mod-0.3.0.jar
```

需要 JDK 17 运行 Gradle；可用当前终端 `$env:JAVA_HOME = '<JDK17目录>'` 或在仓库外用户级 `%USERPROFILE%\.gradle\gradle.properties` 设置 `org.gradle.java.home`，不要把本机路径写进仓库。详细构建、测试、运行目录见 [client-mod/README.md](client-mod/README.md) 与 [server-mod/README.md](server-mod/README.md)。

### 3.5 目录结构（概览）

```text
.
├── backend/                     # FastAPI 后端 + 原生管理后台 + pytest
│   ├── app/                     # main/config/database/models/schemas/routers/services/static
│   ├── scripts/                 # 存储迁移、阶段迁移、种子、Neon 迁移、promote_admin
│   ├── tests/                   # 后端自动化测试（每个用例独立临时库/存储）
│   ├── requirements.txt / requirements-dev.txt
│   └── .env.example             # 仅占位符与说明
├── client-mod/                  # Forge 1.20.1 仅客户端模组（ysm_platform_client 0.2.0）
├── server-mod/                  # Forge 1.20.1 仅专用服务器模组（ysm_platform_server 0.3.0）
├── cloud-functions/             # EdgeOne Python 云函数入口、依赖、后端镜像、docs/static 兜底
├── docs/                        # ACCEPTANCE.md + screenshots/
├── scripts/                     # sync_edgeone_backend.py（同步云函数镜像 + 生成静态兜底）
├── edgeone.json                 # EdgeOne 构建/函数配置（无 schedules）
├── main.py / start-backend.cmd  # 本地入口 / Windows 一键启动
├── SPEC.md / PROGRESS.md / STAGE3_RESEARCH.md
└── README.md                    # 本文件
```

## 4. 部署（EdgeOne + Neon + R2）

### 4.1 部署架构与入口文件

- **EdgeOne Pages Python 云函数**负责 FastAPI 后端与 `/admin/` 静态后台：唯一入口 [cloud-functions/[[default]].py](cloud-functions/[[default]].py)（根级 catch-all，保留 `/api/*`、`/admin`、`/authors/*` 原路径；文件内直接构造 `app = FastAPI(...)`，平台据此识别）。
- [edgeone.json](edgeone.json)：`outputDirectory=public`（仅占位 `.gitkeep`，避免把仓库源码/文档当静态站点发布）、`cloudFunctions.python.maxDuration=120`、`cloudFunctions.python.includeFiles=["backend/app/**","cloud-functions/backend/app/**","cloud-functions/vendor/**"]`；**没有 `schedules` 配置**。
- EdgeOne Python 只自动打包 `cloud-functions/` 内 `.py` 辅助模块，因此仓库维护：
  - `cloud-functions/backend/app/`：与 `backend/app/` 完全一致的部署镜像（48 文件，含 routers/services/static 源文件）；修改 `backend/app` 后运行 `python scripts/sync_edgeone_backend.py` 同步并提交，`--check` 校验一致性。
  - `cloud-functions/vendor/botocore_extra/runtime_docs`（16 模块）与 `vendor/boto3_extra/runtime_docs`（13 模块）：来自 PyPI `botocore/boto3==1.35.99` 的 docs 运行库兜底副本，故意命名为 `runtime_docs`（构建器可能裁剪名为 `docs` 的目录）；入口在导入 FastAPI/后端前执行 `_ensure_optional_dependency_docs()`，仅在安装包缺少 `botocore.docs` / `boto3.docs` 时临时复制到系统临时目录 `<tmp>/<pkg>/docs` 并预加载扩展搜索路径，并打印 `[edgeone-bootstrap]` 启动诊断日志。依赖版本固定 `boto3==1.35.99`、`botocore==1.35.99`、`s3transfer==0.10.4` 等（见 [cloud-functions/requirements.txt](cloud-functions/requirements.txt)）。
  - `cloud-functions/vendor/edgeone_static_bundle.py`：由同步脚本从 `backend/app/static/` 生成（`index.html` / `app.js` / `styles.css` / `cover-placeholder.svg` 的 zlib+base64 纯 Python 兜底）。入口 `_ensure_static_dir()` 校验静态文件真实存在；若函数包没有非 `.py` 静态文件则解码到系统临时目录并作为 FastAPI `StaticFiles` 的 `STATIC_DIR`，启动日志显示 `static_dir_source=python_bundle` / `static_bundle_found=true ... materialized=true files=4`。`GET /admin` 显式 307 相对跳到 `/admin/`；`/admin/`、`/admin/index.html` 与 JS/CSS/SVG 均可访问。
  - `backend/app/services/object_storage.py`（及镜像）懒加载 boto3/botocore：即使依赖异常缺少 docs，`/api/health` 仍可加载，仅 R2 操作时抛明确 `StorageError`；正常安装依赖完整时直接跳过兜底。

### 4.2 配置 Neon PostgreSQL

1. 在 Neon 创建项目/数据库；复制 **Pooled** 连接串作为 EdgeOne `DATABASE_URL`（应用运行时经 `normalize_database_url` 规范为 `postgresql+psycopg://`）；复制 **Direct**（无 `-pooler`）连接串仅在迁移环境作为 `DATABASE_URL_UNPOOLED`。
2. 在本地已安装依赖的 `backend/` 执行迁移（在接流量之前，且可重复执行）：

```powershell
cd backend
$env:DATABASE_URL_UNPOOLED = '<Neon Direct 连接串，勿提交>'
.\.venv\Scripts\python.exe -m app.cli migrate-db
# 等价包装： .\.venv\Scripts\python.exe scripts\migrate_db.py
```

迁移使用 `NullPool` 一次性连接，输出只包含方言/来源，不打印连接串或密码。PostgreSQL/Neon 上应用启动只做连通性 `SELECT 1`，不执行 DDL；本地 SQLite 仍自动 `init_database()`。

### 4.3 配置 Cloudflare R2 私有桶

1. 创建 R2 桶（保持私有，不开启 Public Access）；创建 API Token（建议仅该桶 Object Read & Write），记下 Access Key ID / Secret Access Key。
2. 在 EdgeOne 生产环境变量配置 **四个齐全才启用**：`R2_ENDPOINT=https://<account-id>.r2.cloudflarestorage.com`、`R2_ACCESS_KEY_ID`、`R2_SECRET_ACCESS_KEY`、`R2_BUCKET`；任一部分配置会启动失败而非静默回退本地。`R2_PRESIGN_TTL_SECONDS` 默认 300（30..3600 可调，下载 / 封面预签名）；`R2_UPLOAD_PRESIGN_TTL_SECONDS` 默认 600（运行时限制 300..900，模型直传 PUT 有效期）。
3. **配置 R2 桶 CORS（浏览器下载 / 后台封面 fetch / 模型直传 PUT 必需）**：普通网页/客户端下载由后端鉴权后返回 307 到 R2 预签名 URL；公开市场封面 `<img src="/api/models/{id}/cover">` 直接加载并跟随 307（图片请求不触发浏览器 CORS 预检）；管理员后台私有封面通过 `fetch + Authorization` 获取 blob；模型直传由浏览器 `fetch(upload_url, { method: "PUT", body: file })` 直接 PUT 到 R2 预签名 URL。必须配置桶 CORS 允许站点 Origin：例如 Allowed origins 填你的站点域名（如 `https://<你的域名>`），Allowed methods 至少 `GET`、`HEAD`、`PUT`，Allowed headers 至少包含 `Content-Type`（或按需 `*` / `Range`），Expose headers 至少包含 `ETag`（前端确认 PUT 完成所需；也建议包含 `Content-Length`、`Content-Range`）。未配置 CORS 时后端 `/api/health` 仍正常，但浏览器经 fetch 直连 R2 的下载 / 后台封面 / 模型直传会报跨域错误；公开市场封面失败时统一回退 `/admin/cover-placeholder.svg`；Forge 客户端/服务端模组不受浏览器 CORS 限制。预签名直传的 PUT 不经过云函数，R2 CORS 未允许 `PUT` 时前端上传必失败。
4. R2 只存平台管理的 `models/<随机id>.ysm` 与 `covers/<随机id>.<ext>` 对象 key；数据库只保存相对 key，不保存 R2 URL/密钥；外链模型仍只保存 URL。

### 4.4 配置 EdgeOne 环境变量并部署

| 变量 | 生产建议 / 说明 |
| --- | --- |
| `DATABASE_URL` | Neon **pooled** 连接串（运行时） |
| `DATABASE_URL_UNPOOLED` | 仅迁移机器/CI 使用的 Neon **direct** 连接串；不必注入运行时 |
| `SECRET_KEY` | **必须设置**随机长密钥；用于 JWT 与 OAuth Client Secret 加密，更换后旧 JWT 失效且需后台重填 Secret |
| `R2_ENDPOINT` / `R2_ACCESS_KEY_ID` / `R2_SECRET_ACCESS_KEY` / `R2_BUCKET` | 四个齐全才启用 R2；密钥只放 EdgeOne 环境变量 |
| `R2_PRESIGN_TTL_SECONDS` | 可选，默认 300（30..3600） |
| `R2_UPLOAD_PRESIGN_TTL_SECONDS` | 可选，模型直传 PUT 有效期，默认 600（运行时限制 300..900） |
| `DEV_TEST_LOGIN_ENABLED` / `SEED_TEST_ACCOUNTS` | 生产**必须** `false` |
| `BOOTSTRAP_ADMIN_MINECRAFT_UUID` | 可选；指定正版 UUID 成为初始/自愈管理员（留空不自动提升） |
| `CORS_ALLOW_ORIGINS` | 同域部署留空；前端独立域名时逗号分隔白名单，不使用 Cookie 凭据 |
| `CLEANUP_INTERVAL_SECONDS` / `CLEANUP_BACKGROUND_ENABLED` | 默认 300 / true；EdgeOne Serverless 下后台循环不可依赖（见 4.6） |
| `MAX_UPLOAD_BYTES` / `MAX_COVER_UPLOAD_BYTES` | 默认 20MiB / 5MiB（后台可覆盖）；模型直传 R2 不受 EdgeOne 6MB 限制（仍受后台模型上限约束）；旧 `/upload` 兼容入口与封面仍经云函数，受约 6MB 限制 |
| `MAX_AUTHORIZATIONS_PER_PLAYER` | 每玩家最大有效授权数默认值（默认 10；0 表示不限制）；管理员后台 `max_authorizations_per_player` 保存后覆盖；按 UUID 统计 `status=active` 授权，只限制新增 |
| `REMOTE_HASH_ENABLED` / `REMOTE_HASH_TIMEOUT_SECONDS` | 外链自动哈希开关 / 超时；默认 true / 30 |
| `GITHUB_REPO` / `GITHUB_TOKEN` | GitHub Releases 来源仓库（默认 `Inaba-Am/ysm-model-platform`） / 可选只读 token（提高 API 限额；绝不提交真实值、不返回前端、不写日志）；结果缓存 10 分钟 |
| `PUBLIC_BASE_URL` | 公网基础地址（如 `https://ysmmodelplatform.cn`）；也可在管理员后台「系统设置」覆盖；留空则作者端分享链接不可用 |
| `MICROSOFT_*` OAuth 配置 | **不是环境变量**：仅管理员后台数据库 `system_settings` 填写（见 3.3） |

部署步骤：

1. 确认 GitHub 仓库根包含 `cloud-functions/[[default]].py`、`cloud-functions/requirements.txt`、`edgeone.json`、`backend/app/`、`public/`、根 `main.py`；将仓库推送/同步到 GitHub。
2. EdgeOne Pages 控制台新建项目 → 导入 GitHub 仓库 → 部署根目录选仓库根，生产分支 `main`；无需自定义构建脚本（平台自动识别 `cloud-functions` Python 功能；输出目录 `public`；计划需支持 Python 3.10 Runtime 与 120s 函数时长；`edgeone.json` 已设 `maxDuration=120`）。
3. 配置 Production 环境变量（见上表），并先完成 Neon 迁移再切流量；部署后绑定域名/使用预览访问方式（默认域名在“含中国大陆”区域需自定义域名或预览 token，见第 1 节）。
4. 部署后验证：
   - `GET /api/health` → 200，`{"status":"ok","service":"ysm-platform-backend","version":"0.1.0"}`
   - 函数启动日志：`[edgeone-bootstrap] starting dependency docs check`、`backend_loaded=true`、`entry_ready=true`；若依赖/静态被裁剪应见 `vendor_found=true ... injected=true`、`static_dir_source=python_bundle` / `static_bundle_found=true ... materialized=true files=4`
   - `GET /admin` → 307 `/admin/`；`GET /admin/` → 200 登录页 HTML；`/admin/app.js`、`/admin/styles.css`、`/admin/cover-placeholder.svg` → 200
   - 管理员登录后台完成 Microsoft OAuth 配置、上传/外链登记、授权、玩家领取与下载；验证 R2 上传/封面/预签名下载与后台设置显示 `r2://<bucket>` 只读；验证模型管理选择大于 6MB 的 `.ysm` 走浏览器直传 R2（Network 中 PUT 到 R2 预签名地址、complete 校验通过），并核对 EdgeOne 环境变量与仓库均无真实凭据。
5. 后续更新：push → 自动构建；ORM 变更先迁移再部署；修改 `backend/app` 后先 `python scripts/sync_edgeone_backend.py` 同步镜像并提交。**不要在 `edgeone.json` 添加不存在的 `schedules` 配置。**

### 4.5 本地开发与线上差异要点

- 本地默认 SQLite + `LocalObjectStorage`（`backend/storage/`，旧 `UPLOAD_DIR` 仅兼容读取）；生产 EdgeOne 为 Neon PostgreSQL + R2，R2 模式不创建/不探测本地 storage 目录，后台拒绝切换本地 `storage_root`（409）并只读展示 `r2://<bucket>`。
- PostgreSQL 连接池默认 `pool_size=2`、`max_overflow=3`、`pool_recycle=300s`、`pool_timeout=10s`、`connect_timeout=10s`、`pool_pre_ping=True`；R2 客户端 connect_timeout 5s / read_timeout 30s / 2 次重试；EdgeOne 函数 `maxDuration=120s`。
- 上传请求体 EdgeOne 平台限制约 6MB：模型文件默认走 R2 预签名直传（浏览器 PUT 到 R2，不受 6MB 限制，受后台 `max_model_upload_bytes` 约束）；旧 `/api/models/upload` 兼容入口与封面 `/cover` 仍经云函数，受约 6MB 限制。大文件下载前端 / 客户端走 R2 预签名直连，服务端模组代理流受 120s 限制。
- 线上静态后台与后端源码打包有 `vendor` 兜底（见 4.1）；修改静态资源后同步脚本会更新 `edgeone_static_bundle.py`，需一并提交。

### 4.6 EdgeOne 无原生定时触发时「7 天待删除 / 待撤销队列」的实际到期机制

- **当前事实**：`edgeone.json` 没有 `schedules` 或任何平台定时触发器；本项目未实现 EdgeOne 原生 schedule，也没有外部定时任务代码。
- `backend/app/services/lifecycle.py::run_cleanup()` 的全部调用入口只有：
  1. **lifespan 后台任务 `_cleanup_loop`**：应用实例启动后先 `sleep(CLEANUP_INTERVAL_SECONDS)`（默认 **300 秒**）再执行并循环，受 `CLEANUP_BACKGROUND_ENABLED`（默认 true）控制。该任务只随当前函数实例存活且未被冻结；EdgeOne Serverless 按请求执行、单次 `maxDuration=120s`，默认 300s 在单次调用内到不了，请求结束后实例可能被冻结/回收，因此**不能依赖它保证到期清理**（调小间隔也只在实例持续存活期间有效，仍非平台级定时任务）。
  2. **管理员手动接口 `POST /api/admin/cleanup/run`**：后台 `/admin/` →「删除 / 撤销队列」页的「立即执行到期清理（物理删除）」按钮；需管理员登录 + 强确认请求体（`confirm=true`、`acknowledge_immediate=true`、`confirm_text` 为 `清理` / `立即清理` / `cleanup`）。这是当前 EdgeOne 上可靠推进到期状态、到期通知与文件清理的实际方式。
- **读取时的惰性检查只做访问拒绝**：`authorization_is_effective()` / `model_is_downloadable()` 及查询/客户端同步/下载等路径会按 `revoke_after` / `delete_after` 比较当前时间；已到期 `pending_revoke` 授权 / `pending_delete` 模型立即对接口不可用、不可下载，但**不修改数据库状态**、不发到期通知、不撤销 DB 状态、不删除模型/封面/旧版本文件、不执行版本保留清理。`GET /api/admin/queues` 只查询并展示 `execute_after` / `purge_after` / 历史，同样不调用 `run_cleanup()`。
- **通知实际何时产生**：进入 7 天缓冲时（`request_model_delete` / `request_authorization_revoke`）立即发“将在 7 天后…”通知；真正的到期通知（`model_deleted` / `authorization_revoked` 等）只在 `run_cleanup()` 实际推进已到期项时创建并发送。未手动触发清理前，即使超过 `execute_after`，队列项仍可能保持 `pending_delete` / `pending_revoke`（文件仍在存储中，但下载/可用性已按时间被拒绝），用户不会收到“已到期删除”的通知。
- **当前线上操作**：管理员登录 `/admin/` → 打开「删除 / 撤销队列」→ 到期后点击「立即执行到期清理（物理删除）」并完成确认，或直接用管理员 JWT 调 `POST /api/admin/cleanup/run`。一次执行会处理所有已到期缓冲（状态推进、到期通知、物理清理到期文件、已撤销授权标记清理、旧版本保留策略）及立即删除项；尚未到期项不受影响。若需无人值守自动到期，需另行提供外部定时触发（当前仓库未实现、未配置）。

## 5. 客户端模组使用

1. 构建/获取 `client-mod/build/libs/ysm-client-0.2.0.jar`，放入客户端 `mods/`（仅客户端，服务器无需安装）。
2. 客户端需 Minecraft 1.20.1 + Forge 47.3.0 + YSM（2.6.5；YSM 为外部依赖，不随仓库分发）。
3. 在平台网页登录（真实 Microsoft OAuth 或本地开发测试模式），进入「账号管理 → 客户端令牌」生成令牌；明文只显示一次，妥善保存。列表中对有效或已撤销令牌均可「撤销 / 重新生成 / 永久删除」；永久删除需完成强二次确认，删除后不可恢复且该令牌立即失效（使用中的客户端将无法继续同步/下载，需重新生成并绑定）。
4. 启动 Minecraft 进入世界，游戏内执行 `/ysmplatform set-url <平台地址>`（例如 `http://127.0.0.1:8000` 或线上 HTTPS 域名）→ `/ysmplatform login <客户端令牌>`（或按命令提示输入）→ `/ysmplatform status` 检查绑定 UUID；进世界会自动按冷却同步，也可手动 `/ysmplatform sync`。
5. 模型下载校验后写入 YSM 模型目录下 `ysm-platform/<你的正版UUID>/`；按聊天/动作栏提示自行重载 YSM（例如 `/ysm model reload`）并在 YSM 界面手动选择模型。客户端**不会**替玩家执行任何 YSM 指令或自动切模。
6. 更新会原子替换并只留当前生效版本；令牌撤销/失效会保留本地旧模型；撤销或删除授权只清理平台管理目录记录，不碰玩家自己放的文件。共享电脑请及时在网页撤销令牌。
7. 配置项在 `config/ysm_platform_client-client.toml`：`platformBaseUrl`（必填 http/https，可带路径前缀，禁 query/fragment/userinfo）、`syncCooldownSeconds=300`、`requestTimeoutSeconds=30`、`maxDownloadBytes=268435456`、`ysmModelDirectoryOverride=""`（空自动探测）。完整构建、命令、验收与限制见 [client-mod/README.md](client-mod/README.md)、[client-mod/MANUAL_ACCEPTANCE.md](client-mod/MANUAL_ACCEPTANCE.md)。

## 6. 服务端模组使用

1. 安装 Forge 1.20.1-47.3.0 专用服务器并确认 `server.properties` 的 `online-mode=true`；本模组仅专用服务器启用。
2. 服务端 `mods/` 放入 `server-mod/build/libs/ysm-platform-server-mod-0.3.0.jar` 与 YSM 2.6.5（`ysm-2.6.5-forge+mc1.20.1-release.jar`，不随仓库分发）；客户端无需安装本服务端模组。YSM 缺失时本模组明确报错降级不崩服；不兼容 YSM 3.0 快照目录。
3. 首次启动生成 `config/ysm_platform_server.toml`，填写平台地址 `api_base_url`（如 `https://<你的域名>`）与管理员后台创建的 `api_key`；执行 `/ysmplatform status` 确认 YSM 已加载、后端可达、开关状态；`reload` 在改配置后重载。
4. 玩家进服时服务端以可信 UUID 查询授权并自动下载/校验/放置到 `config/yes_steve_model/auth/ysm-platform/`，自动通过 YSM 2.6.5 原生控制台命令授权和合并重载；更新/撤销/清理行为见 2.3 与 [server-mod/README.md](server-mod/README.md)。
5. 常用运维命令：`/ysmplatform status`、`/ysmplatform sync <在线玩家>`、`/ysmplatform lookup <在线玩家>`、`/ysmplatform rescan`、`/ysmplatform reload`、`/ysmplatform cleanup status|run|cancel <model>`（OP ≥2 / 控制台可用）。
6. 已知限制：只追踪本服成功查询过的玩家，“无人授权”不代表全站无授权；服主手动文件/授权永不删除；离线玩家的平台 YSM auth 残留延后至其上线清理；YSM 2.6.5 原生多客户端同步 issue #444 待真实多客户端手动验收。

## 7. 配置与环境变量清单

> 所有值均为占位/默认值说明，**不要在仓库中填写真实密钥、连接串或 Token**。优先级：环境变量 > `backend/.env` > 代码默认值；EdgeOne 生产以控制台环境变量为准。

### 7.1 后端环境变量（本地 / EdgeOne）

| 变量 | 默认 | 说明 |
| --- | --- | --- |
| `APP_NAME` | YSM 模型授权与分发平台 | 应用显示名 |
| `DATABASE_URL` | SQLite `backend/data/yes.db` | 生产用 Neon PostgreSQL pooled（也可 `postgresql+psycopg://...`）；`postgres://`、`postgresql://`、`postgresql+asyncpg://` 自动规范化 |
| `DATABASE_URL_UNPOOLED` | 未设置回退 `DATABASE_URL` | 仅迁移入口 `migrate-db` / `scripts/migrate_db.py` 使用的 Neon Direct 串 |
| `DATABASE_POOL_SIZE` / `DATABASE_MAX_OVERFLOW` | 2 / 3 | PG 应用连接池（Serverless 可调小） |
| `DATABASE_POOL_RECYCLE_SECONDS` / `POOL_TIMEOUT_SECONDS` / `CONNECT_TIMEOUT_SECONDS` | 300 / 10 / 10 | 连接池回收与超时；PG `pool_pre_ping=True` 固定启用 |
| `SECRET_KEY` | 未设置时进程内随机生成（启动告警） | JWT 签名密钥，也用于派生 Client Secret 加密密钥；生产必须固定随机长密钥，更换后旧 JWT 失效、OAuth Secret 需重填 |
| `JWT_ALGORITHM` / `ACCESS_TOKEN_EXPIRE_DAYS` / `BCRYPT_ROUNDS` | HS256 / 7 / 12 | 应用自身 JWT 与本地密码哈希参数 |
| `UPLOAD_DIR` | `backend/data/uploads` | 旧版阶段一上传目录，仅兼容读取/迁移裸文件名旧记录；新上传写 `<storage_root>/models/` |
| `MAX_UPLOAD_BYTES` / `MAX_COVER_UPLOAD_BYTES` | 20971520（20 MiB） / 5242880（5 MiB） | 模型/封面默认上限；管理员保存 `max_model_upload_bytes` / `max_cover_upload_bytes` 后以后台为准；EdgeOne 上传模型建议 ≤ 约 5–6MB |
| `MAX_AUTHORIZATIONS_PER_PLAYER` | 10 | 每玩家最大有效授权数（0 = 不限制）；后台保存 `max_authorizations_per_player` 后以后台为准 |
| `CLEANUP_INTERVAL_SECONDS` / `CLEANUP_BACKGROUND_ENABLED` | 300 / true | 后台清理循环间隔/开关；EdgeOne Serverless 下不可依赖，详见 4.6 |
| `SEED_TEST_ACCOUNTS` | false | **仅本地/测试**：启动自动创建/修复 TestAdmin/TestAuthor/TestUser 固定测试账号；生产必须 false |
| `DEV_TEST_LOGIN_ENABLED` | false | **仅本地/开发**：true 时登录页显示 TestAdmin/TestAuthor/TestUser 快捷按钮并允许测试登录/重置密码；生产必须 false |
| `BOOTSTRAP_ADMIN_MINECRAFT_UUID` | 空 | 指定正版 UUID 首次 OAuth 自动成为管理员；已有活跃已验证账号在 OAuth 登录/启动时提升；支持带/不带连字符、大小写不敏感；留空不自动提升 |
| `AVATAR_PRIMARY_URL_TEMPLATE` | `https://minotar.net/helm/{uuid}/64.png` | 正版头像主服务模板（仅使用已验证 `minecraft_uuid`，不请求微软头像） |
| `AVATAR_FALLBACK_URL_TEMPLATE` | `https://crafatar.com/avatars/{uuid}?size=64&overlay` | 主服务失败回退模板 |
| `AVATAR_CACHE_TTL_SECONDS` / `AVATAR_FAILURE_TTL_SECONDS` / `AVATAR_TIMEOUT_SECONDS` | 21600 / 60 / 2.5 | 头像代理成功/失败缓存与上游超时；失败前端回退字母占位 |
| `REMOTE_HASH_ENABLED` / `REMOTE_HASH_TIMEOUT_SECONDS` | true / 30 | 外链自动计算 SHA-256/大小开关与超时（存在 SSRF 面，可关闭） |
| `CORS_ALLOW_ORIGINS` | 空（不启用） | 逗号分隔前端 Origin 白名单（可带末尾 `/`）；同域 EdgeOne 留空；`allow_credentials=False` |
| `R2_ENDPOINT` / `R2_ACCESS_KEY_ID` / `R2_SECRET_ACCESS_KEY` / `R2_BUCKET` | 均留空（本地存储） | 四个全部非空才启用私有 R2；任一已设置但不全则启动失败；密钥只放环境变量 |
| `R2_PRESIGN_TTL_SECONDS` | 300 | R2 预签名 GET 有效期（30..3600 秒） |
| `LOG_LEVEL` | INFO | 日志级别 |

**不在 `.env` 中的配置**：Microsoft OAuth（`microsoft_oauth_enabled`、`microsoft_client_id`、`microsoft_tenant_id`、`microsoft_redirect_uri`、`microsoft_client_secret` 密文）保存在数据库 `system_settings`，仅管理员后台“系统设置”可改、保存即生效；`storage_root` 同样存数据库（默认 `./storage` 锚定 `backend/`），不通过环境变量配置，数据库文件位置只由 `DATABASE_URL` 决定。`max_authorizations_per_player` 也可只由管理员后台保存（无数据库行时回退 `MAX_AUTHORIZATIONS_PER_PLAYER` / 默认 10）。

### 7.2 管理员后台设置要点

- OAuth：`microsoft_oauth_enabled`（默认 false，三项必填齐全才允许启用）、`microsoft_client_id`（GUID）、`microsoft_tenant_id`（`consumers` / `organizations` / `common` / 租户 GUID；Minecraft Java 个人账号推荐 `consumers`）、`microsoft_redirect_uri`（完整绝对地址，路径必须严格 `/api/auth/microsoft/callback`，本地允许 `http://localhost` / `http://127.0.0.1`，正式必须 `https://`，须与 Azure 逐字符一致）、可选 `microsoft_client_secret`（只写，永不回填；`microsoft_clear_client_secret` 清除）。
- 存储：`storage_root`（只读字段 `storage_root_effective`、`storage_available_bytes`、`storage_used_bytes`、`storage_legacy_file_count`）；已有上传时改路径需 `POST /api/admin/storage/migrate`（或 `scripts/migrate_storage.py`）；R2 模式只展示 `r2://<bucket>` 只读并拒绝修改本地存储路径。
- 上传/版本策略：`max_model_upload_bytes`（1..2GiB）、`max_cover_upload_bytes`（1..100MiB）、`model_version_retention_mode`（`count|days`）、`model_version_retention_count`（0..100，默认 3）、`model_version_retention_days`（0..3650，默认 30）；`auto_approve_authors` 作者自动审批开关。
- 重复内容策略：`duplicate_sha256_block_upload`（默认 `false`）：重复 SHA 先提示并由作者确认后可继续独立登记/更新；开启后阻止任何重复 SHA 上传（即使带确认也拒绝）。设置保存在 `system_settings`，后台「系统设置 → 上传限制与版本保留」卡片可切换。
- 公网基础地址：`public_base_url`（同时接受 / 返回 `PUBLIC_BASE_URL` 别名，后台「分享链接公网基础地址」卡片可保存；空 = 未配置，仅接受 http/https 绝对地址，可带路径前缀，不能含 query / fragment / 用户名密码）。
- 项目未内置默认 Microsoft Client ID / Tenant / Redirect URI / Secret；首次部署按 3.3 配置。

### 7.3 模组配置

- 客户端：`config/ysm_platform_client-client.toml`（`platformBaseUrl`、`syncCooldownSeconds`、`requestTimeoutSeconds`、`maxDownloadBytes`、`ysmModelDirectoryOverride`，详见 [client-mod/README.md](client-mod/README.md)）。
- 服务端：`config/ysm_platform_server.toml`（`api_base_url`、`api_key`、三项 Phase 3B 开关、`keep_unreferenced_models`、清理四项、`require_online_mode`、超时/缓存/并发等完整表见 [server-mod/README.md](server-mod/README.md)）。`api_key` 与 `api_base_url` 为空时后端查询关闭；非法配置回退默认并产生不含 Key 原文的提示；`reload` 遇 TOML 语法错误保留旧配置/旧服务。

## 8. 已知边界与不做的事

- **安全定位**：个人开源、防小人不防君子；模型文件一旦到玩家或服主手里，平台不提供 DRM、不保证防提取/防复制；`auth/` 只控制 YSM 使用/选择。
- **不做支付 / 订单 / 抽成 / 商业化**：授权由作者手动 UUID、市场自助领取或管理员授予，无购买流程。
- **不伪造 YSM 协议**：不研究/不实现/不发送 YSM 网络数据包或频道，不创建 `ysm-adapter`，不注册自定义 Forge `SimpleChannel`/payload，不直接调用 YSM 内部类。服务端模组只用 YSM 2.6.5 原生控制台命令与目录机制；客户端模组不引用 YSM/GeckoLib 类、不读写 YSM 配置、不自动执行任何 `/ysm` 指令、不自动重载、不自动切模。
- **取消的路线**：原阶段三客户端广播/局域网强制同步取消（本地文件控制权在玩家手里，强制广播属假安全）；旧 Paper/Spigot 1.20.1 服务端插件路线已取消并物理删除（无 `server-plugin/`），历史记录保留在 [PROGRESS.md](PROGRESS.md)。
- **真实 Microsoft 链**：真实 Azure 应用与 Minecraft API 审批由微软/Mojang 决定，本环境无法替代；未审批时 Minecraft 登录 403 `Invalid app registration`；工作/学校租户账号通常无法完成 Minecraft Java 链；旧手填 UUID 账号保留但不自动标记已验证，默认/生产本地密码登录已停用；不保存 refresh token/下游 token，应用 JWT 无服务端吊销列表（轮换 `SECRET_KEY` 可全部失效），密码登录接口仅显式 `DEV_TEST_LOGIN_ENABLED=true` 可用。
- **PostgreSQL / R2 / EdgeOne 验证状态**：Neon 迁移与 SQLAlchemy 模型按标准 SQL 实现，但本机自动化测试以 SQLite 为主，PostgreSQL/Neon、R2 实际桶与 EdgeOne 线上需部署者按第 4 节验收；真实 R2 上传/预签名下载与 CORS 需以你的桶配置验证。
- **EdgeOne 平台限制**：单请求体约 6MB（模型文件默认 R2 预签名直传；旧 `/upload` 兼容入口与封面仍受约 6MB 限制）；默认域名在“含中国大陆”区域需自定义域名或预览 token；R2 桶需 CORS（含直传 `PUT` 与暴露 `ETag`）；函数 `maxDuration=120s`；没有原生定时触发，7 天队列到期主要靠管理员手动 `POST /api/admin/cleanup/run`（4.6）。
- **生命周期限制**：`BUFFER_DAYS=7`、`PURGE_DAYS=7` 为常量；读取时到期只是访问拒绝，状态推进/到期通知/物理清理需 `run_cleanup()`；EdgeOne 上后台循环只随实例存活，不可靠。
- **服务端模组清理限制**：只追踪本服成功 lookup 过的玩家，“无引用”不代表全站所有注册用户；只清理平台清单内 `auth/ysm-platform/platform-<数字>.ysm` 与平台在线 auth 残留；离线残留延后；不删服主手动文件/授权/客户端/后端文件；不修改 `.ysm` 的 `<free>`/`<hash>` 标签；YSM 2.6.5 多客户端原生同步 issue #444 待真实多客户端手动验收。
- **客户端模组限制**：YSM 目录自动探测面向 2.2.1+ 与 3.x 快照（更老版本不识别嵌套隔离目录）；单线程下载、无断点续传；令牌明文保存在本机 `ysm-platform/sessions/<uuid>.json`（共享电脑请及时撤销）；令牌无自动过期，`/ysmplatform logout` 只删本地令牌文件，不吊销服务端令牌；外链模型经受控 307 下载后仍执行大小/SHA-256/YSGP 头校验，但不验证模型内部加密完整性、不解密/执行。
- **其他安全边界**：外链自动哈希存在 SSRF 面（可关闭 `REMOTE_HASH_ENABLED`）；封面只做文件头魔数+扩展名校验，不重新解码像素；Web JWT 存 localStorage（生产用 HTTPS 并加 CSP 等响应头）；`.ysm` 预检只校验 YSGP 头/基础结构，不验证内部加密完整性；日志不记录 Microsoft/Xbox/XSTS/Minecraft token、授权码、PKCE verifier、Client Secret 明文或密文；上传/模型/密钥/数据库/环境文件已 `.gitignore` 排除，生产请复核仓库无真实凭据。
- **GitHub Releases / 分享链接**：模组下载依赖仓库已有含客户端 / 服务端 JAR 的 Release 且可访问 GitHub API；GitHub API 限额或网络失败时页面降级为 Releases 页面链接；上传的 Release 资产需按上述命名包含 `ysm-client` / `ysm-server` 或 `ysm-platform-server`。分享链接需管理员配置 `PUBLIC_BASE_URL`，否则按钮置灰；`PUBLIC_BASE_URL` 变更不追溯旧链接，需作者重新生成；分享链接默认永久有效且不限领取人数，禁用 / 重置前已领取授权不会自动撤销；领取限流为单实例内存滑动窗口（多实例 Serverless 不共享计数）。EdgeOne 单请求约 6MB 等既有平台限制不变。
- **开发测试账号**：TestAdmin / TestAuthor / TestUser 固定密码仅本地/测试，生产必须删除并关闭 `DEV_TEST_LOGIN_ENABLED`/`SEED_TEST_ACCOUNTS`；完整旧版验收记录与详细限制见 [PROGRESS.md](PROGRESS.md) 附录。

## 9. 文档索引

| 文档 | 内容 |
| --- | --- |
| [SPEC.md](SPEC.md) | 完整技术规格：接口契约、数据库字段/状态机、权限、错误码、安全与验收细节 |
| [PROGRESS.md](PROGRESS.md) | 开发进度、阶段一/二/三历史、部署适配与修复记录、旧版 README 全文归档 |
| [client-mod/README.md](client-mod/README.md) | 客户端模组构建、命令、独立令牌、配置、限制与测试说明 |
| [client-mod/MANUAL_ACCEPTANCE.md](client-mod/MANUAL_ACCEPTANCE.md) | 客户端模组非开发者手动验收清单 |
| [server-mod/README.md](server-mod/README.md) | 服务端模组完整配置表、命令、YSM 2.6.5 对齐、清理规则与手动验收步骤 |
| [STAGE3_RESEARCH.md](STAGE3_RESEARCH.md) | YSM 2.6.5 命令/目录/重载机制调研与来源 |
| [docs/ACCEPTANCE.md](docs/ACCEPTANCE.md) | Web 后端手工验收走查（含 OAuth 说明） |
| [backend/.env.example](backend/.env.example) | 本地环境变量占位说明（不含真实值） |
| [edgeone.json](edgeone.json) / [cloud-functions/requirements.txt](cloud-functions/requirements.txt) / [scripts/sync_edgeone_backend.py](scripts/sync_edgeone_backend.py) | EdgeOne 云函数配置、依赖锁定、部署镜像与静态/docs 兜底同步脚本 |

截图目录：[docs/screenshots](docs/screenshots)（登录、模型工作台、授权弹窗、OAuth 设置、存储设置等）。

## 10. License / 致谢 / 联系方式

- **License**：本项目采用 [MIT License](LICENSE)，Copyright (c) 2027 Inaba-Am。第三方依赖及随函数打包的第三方运行库兜底副本（如 boto3/botocore runtime docs）仍遵循各自原许可证与版权声明。
- **致谢**：Microsoft identity platform OAuth 2.0 / PKCE 与 Minecraft 认证公开文档、Minecraft Wiki、Yes Steve Model（YSM）及其社区调研（含 issue #444）、Forge / ForgeGradle、FastAPI / Starlette / SQLAlchemy、Minotar / Crafatar 头像服务，以及所有相关开源项目与社区经验。
- **联系方式**：GitHub [@Inaba-Am](https://github.com/Inaba-Am) · 仓库 [Inaba-Am/ysm-model-platform](https://github.com/Inaba-Am/ysm-model-platform)。问题、建议或使用咨询请通过仓库 Issue / Pull Request（具体可用入口以 GitHub 仓库页面为准）。
