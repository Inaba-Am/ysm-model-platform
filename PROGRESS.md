# PROGRESS — 项目进度与交接


> **最终状态（项目收尾，2027-01-01）**
> - **阶段完成**：阶段一（Web 后端与后台）、阶段二（Forge 1.20.1 客户端模组 0.2.0，`ysm_platform_client`）、阶段三（Forge 1.20.1 服务端模组 0.3.0，`ysm_platform_server`）全部完成并上线可用；旧 Paper/Spigot 服务端插件路线已取消并删除（无 `server-plugin/` 残留）。
> - **线上部署**：腾讯云 EdgeOne Pages Python 云函数 + Neon PostgreSQL + 私有 Cloudflare R2；自定义域名 **https://ysmmodelplatform.cn**（`/api/health` 返回 200；`/admin/` 静态后台由纯 Python 静态资源兜底模块随函数打包，静态资源已同步）。默认 `*.edgeone.run` 域名在含中国大陆区域需绑定自定义域名或使用预览 token。
> - **首个 GitHub Release**：`v0.3.0`（Release ID `506196963`，Title `YSM Platform Client/Server Mods`，https://github.com/Inaba-Am/ysm-model-platform/releases/tag/v0.3.0 ）：客户端 `ysm-client-0.2.0.jar`（74,683 字节，SHA-256 `b4a6d9e39d5a48bca21d799d22f551090f3fa553cade2e92587f382b2f9c4663`）、服务端 `ysm-platform-server-mod-0.3.0.jar`（152,287 字节，SHA-256 `76a2b85346fde95086cf5e3a6a2ba1511e30300b4fd525ad6797549f6e799db9`），适用 Minecraft 1.20.1 + Forge 47.3.0 + YSM 2.6.5。
> - **版本与品牌**：客户端 `0.2.0` / 服务端 `0.3.0`；品牌 **YSM PLATFORM** / 中文全称 **YSM 模型授权平台**；License 为 **MIT License**（`Copyright (c) 2027 Inaba-Am`，见 `LICENSE`）。
> - **已完成功能摘要**：强制 Microsoft OAuth 2.0（授权码 + PKCE）、独立客户端令牌（生成 / 撤销 / 重新生成 / 永久删除）、公开市场、作者公开资料页、手动 UUID 授权、自助领取、7 天删除 / 撤销生命周期与站内通知、模型分享 / 自动授权领取链接（`PUBLIC_BASE_URL` + `/claim/{token}`：登录后 POST 领取、幂等、可重置 / 禁用 / 启用、领取计数）、同 SHA-256 重复上传提示与管理员疑似重复标记、GitHub Releases 模组下载入口（`GET /api/mods/latest`，10 分钟缓存，失败降级 Releases 页面）、Forge 客户端模组（独立令牌、下载校验原子替换、只提示不自动执行 YSM 指令）、Forge 服务端模组（自动下载 / 校验 / 原子放置、自动调用 YSM 原生 `auth` 与合并重载、宽限期自动清理、手动 `cleanup` 命令）。模型元数据新增模型作者（原作者）与模型出处，公开市场支持按这两项搜索 / 筛选与分类列表。
> - **已知限制**：EdgeOne 单请求体约 6MB（大模型待后续 R2 预签名直传或改用外链）；默认域名在含中国大陆区域需自定义域名或预览 token；**ICP 备案未做**；R2 桶必须配置 CORS（后台私有封面 fetch+blob、浏览器 307 预签名下载）；EdgeOne 无原生 schedule，7 天到期队列需管理员手动 `POST /api/admin/cleanup/run`；`PUBLIC_BASE_URL` 未配置时分享按钮置灰，修改后旧链接需作者重新生成；分享领取限流为单实例内存窗口；GitHub API 失败时模组下载降级到 Releases 页面；服务端模组基于 YSM 2.6.5 原生机制，多客户端同步 issue #444 仍需真实多客户端手动验收；真实 Microsoft OAuth 需部署者 Azure 应用 + Minecraft Services API 审批。
> - **运维入口**：管理员后台 https://ysmmodelplatform.cn/admin/ → 系统设置：`PUBLIC_BASE_URL`、Microsoft OAuth 配置（Client ID / Tenant / Redirect URI / 可选 Client Secret，密文存库）；部署环境变量仅列占位名：`DATABASE_URL`、`DATABASE_URL_UNPOOLED`、`SECRET_KEY`、`R2_ENDPOINT`、`R2_ACCESS_KEY_ID`、`R2_SECRET_ACCESS_KEY`、`R2_BUCKET`、`PUBLIC_BASE_URL`、`GITHUB_REPO`、`GITHUB_TOKEN`（可选）、`CLEANUP_INTERVAL_SECONDS`、`CLEANUP_BACKGROUND_ENABLED`、`BOOTSTRAP_ADMIN_MINECRAFT_UUID` 等（真实值绝不入库）；Neon 结构变更在部署后执行 `python -m app.cli migrate-db`。
> - **历史记录**：以下为按时间倒序保留的增量开发日志与原始 README 归档，未删除；历史条目中的“不 push / 待部署 / 旧名称”等均为当时状态记录。

> **增量修复：分享链接支持配置有效期与领取人数上限（不 push）**：在现有分享链接功能上增量实现，默认仍永久有效 / 不限制领取人数。**数据模型 / 迁移**：`ModelShareLink` 新增 `expires_at`（可空 DateTime，NULL=永久）与 `max_claims`（可空 Integer，NULL 或 0=不限制）；`database.init_database()` 对既有 `model_share_links` 表幂等 `ALTER TABLE ... ADD COLUMN expires_at / max_claims`（SQLite 自动，线上部署后需用 `DATABASE_URL_UNPOOLED` 执行 `python -m app.cli migrate-db`）；旧链接两字段 NULL 保持永久 / 不限制。**后端**：`services/share_links.py` 新增 `normalize_link_expiry` / `expiry_from_days` / `is_share_link_expired` / `share_link_claim_limit_reached` / `share_link_remaining_claims` / `share_link_claim_error`，`new_link_record` 接收 `expires_at` / `max_claims`；`schemas.py` 扩展 `ShareLinkOut{expires_at, max_claims, remaining_claims, expired}`、新增 `ShareLinkCreateIn`、扩展 `ShareLinkToggleIn{enabled?, expires_in_days?, expires_at?, max_claims?}`；`routers/share_links.py`：创建支持可选 body（`expires_in_days` 1..3650 或 `expires_at` 二选一，`max_claims` 0..1,000,000；无 body 默认永久 / 不限制；同时提供两个有效期参数 422）；PATCH 仅更新显式字段（`expires_at:null` / `expires_in_days:null` 清空永久，`max_claims:null/0` 不限制），保存立即生效；重新生成保留旧链接的 expires_at / max_claims 并从 0 重新统计 claim_count。`GET /api/share/{token}` 预览与 `POST /api/claim/{token}` 校验过期 / 满员：409 `{code:"share_link_expired", message:"链接已过期"}` / `{code:"share_link_claim_limit_reached", message:"领取人数已达上限"}`，不泄露敏感信息；已拥有有效授权玩家在满员链接上仍幂等返回 `already_authorized=true`（不增加 claim_count），过期链接一律拒绝；新领取在 `authorization_limit_guard` 内再获取新增的 `share_link_claim_guard`（PostgreSQL 按 link_id 派生 key 的 `pg_advisory_xact_lock`，SQLite 重入外层进程锁），串行化 claim_count 校验 + 递增 + 授权插入，失败不创建授权 / 不增计数 / 不发通知。**前端**：作者端分享链接面板新增设置表单（有效期：永久 / 指定天数 / 指定到期时间；领取人数上限：不限制 / 指定人数），生成时提交、已生成时“保存有效期 / 上限”PATCH；展示到期时间、`已领取 N / 上限 M 人 · 剩余 R 人` / 不限制、已过期 / 已满员徽标；保留复制、重新生成、启用 / 禁用与强确认；落地页 `redirectClaimToOAuth` 先预览并识别过期 / 满员，`showClaimPage` 增加对应明确提示，不再显示通用“链接已失效 / 领取失败”。**测试**：新增 `backend/tests/test_share_link_expiry_limits.py` 5 项（默认永久无上限 / 幂等；max_claims 达到上限拒绝第 3 人、claim_count 不增、满员已授权幂等、调高上限立即生效；过期预览 / 领取 409、PATCH 改 7 天 / 2 人后生效、清空永久 / max_claims=0 不限、互斥与非法值 422；前端设置 / 展示 / 错误文案契约；旧表幂等补列迁移）。后端全量 **198 passed**；`node --check backend/app/static/app.js` 通过；`scripts/sync_edgeone_backend.py` 已同步 `cloud-functions/backend/app/`（54 文件）与 `cloud-functions/vendor/edgeone_static_bundle.py`，`--check` 通过。已更新 README / SPEC / PROGRESS。提交信息：`feat: configurable expiry and claim limit for model share links`（本地不 push，提交号见汇报）。


> **修复：模型授权管理弹窗不再显示已撤销授权（不 push）**：`GET /api/models/{id}/authorizations` 原先返回该模型全部授权行（含 revoked / 过期 pending_revoke），导致作者 / 管理员授权管理弹窗“已授权 UUID”列表出现已撤销记录。现改为查询 `status IN ("active", "pending_revoke")` 后再用 `authorization_is_effective(row, now)` 过滤，只返回当前有效授权（active + 未到期 pending_revoke）；revoked / 已过期 / 待清理历史行不再返回给弹窗。数据库记录不删除；管理员用户授权历史、删除 / 撤销队列（`awaiting_purge_authorizations` / `history`）、通知与审计、清理逻辑均未改。前端 `loadAuthorizations()` 仅保留 active 与未到期 pending_revoke 进入 `state.activeAuths`，`renderAuthzList()` 只渲染有效行且 `#authz-count` 按 `status=active` 计数；保留 active “撤销”与 pending_revoke “取消撤销”按钮及原确认 / 撤销 / 7 天缓冲逻辑；分享链接 `claim_count`、账号管理「我的授权」列表、每玩家授权上限计数 / 释放逻辑均未改。**测试**：新增 `backend/tests/test_authorization_list_effective.py` 2 项（撤销后弹窗列表只含剩余 active、revoked 行保留在数据库 / 管理员用户历史 / 管理员队列 / 玩家通知、缓冲 pending_revoke 仍显示且可取消撤销恢复 active；前端过滤 / active 计数 / 按钮契约）；既有 `test_increment_lifecycle_admin.py` / `test_manual_uuid_author_avatar.py` 中 pending_revoke 列表断言保持通过。后端全量 **193 passed**；`node --check backend/app/static/app.js` 通过；`scripts/sync_edgeone_backend.py` 已同步 `cloud-functions/backend/app/`（54 文件）与 `cloud-functions/vendor/edgeone_static_bundle.py`，`--check` 通过。已更新 README / SPEC / PROGRESS。提交信息：`fix: show only effective authorizations in model authorization modal`（本地不 push，提交号见汇报）。


> **增量功能：账号管理「我的授权」自服务取消 + 公开市场默认每页 16（不 push）**：在现有代码上增量实现，保留既有玩家中心「我的授权」与管理员后台取消授权逻辑。**后端**：新增 `routers/my_authorizations.py`（`main.py` 注册）：`GET /api/auth/my-authorizations` 仅按当前账号已验证规范化 `minecraft_uuid` 查询 `status=active` 授权，返回 `items[{model_id, model_name, author_display_name, source, created_at, is_public, model_status}]`、`active_count`、`limit`（`max_authorizations_per_player`，0 不限制）、`verified` / 可选 `message`；未验证 UUID 返回 200 空列表与提示；不返回下载地址 / 外链 / `local_path` / SHA / 文件大小 / 其他用户 UUID。`DELETE /api/auth/my-authorizations/{model_id}` 仅按当前 UUID + model_id 查询（他人模型 404 `my_authorization_not_found`，未验证 403 `minecraft_not_verified`），有效授权复用 `request_authorization_revoke(mode="immediate", reason="self_cancel")` 立即置 `revoked`、释放名额并写站内通知；重复取消 / 已撤销返回 200 `already_cancelled=true`，不报 500；与新增授权共用 `authorization_limit_guard` 防并发竞态。**公开市场分页**：`GET /api/market/models` 默认 `page_size` 12 → **16**（1..50 上限与显式 `page_size` 覆盖不变）；前端 `loadMarket()` 请求参数 `page_size=16`；卡片布局 / 响应式 / 搜索 / 筛选 / 排序 / 分页组合未改。**前端**：账号管理 `loadProfile()` 新增全宽 `#my-authorizations-section`：计数 `已授权 N / 上限 M`（0 显示“已授权 N / 不限制”）、空状态“暂无有效授权”、未验证提示、条目显示模型名称 / 平台作者 / 来源标签（自助领取 / 分享链接领取 / 作者授权）/ 公开状态 / 授权时间 / “取消授权”按钮；玩家中心「我的授权」同时请求新接口与 `/api/models/mine/cards`，只展示 active 授权，卡片增加来源 / 授权时间 / 计数与同样的取消按钮；两处共用 `authorizationSourceLabel` / `authorizationQuotaText` / `handleCancelMyAuthorization` 与同一 DELETE 接口。取消前统一 `confirmDestructive` 强二次确认（已阅读影响 + 立即操作勾选，说明释放名额、客户端下次同步清理平台管理目录、不会删除玩家自己放置的模型、不影响他人）；关闭 / 取消不发请求；成功刷新当前列表与计数并 toast，失败明确提示。**测试**：新增 `backend/tests/test_my_authorizations.py` 4 项（三种来源与脱敏字段、越权 404、取消释放名额与重复幂等、取消后重新领取、管理员后台取消回归；未验证 / 未登录 / 上限 0；17 个公开模型默认 16 条 / 第 2 页 / `page_size=5` 覆盖 / 超上限 422 / 搜索分页；前端区块与强确认契约）。后端全量 **191 passed**；`node --check backend/app/static/app.js` 通过；`scripts/sync_edgeone_backend.py` 已同步 `cloud-functions/backend/app/`（54 文件）与 `cloud-functions/vendor/edgeone_static_bundle.py`，`--check` 通过。已更新 README / SPEC / PROGRESS。提交信息：`feat: self-service authorization management and market page size 16`（本地不 push，提交号见汇报）。


> **增量功能：每玩家有效授权上限（默认 10，可配置）+ 作者手动 UUID 授权满载提示（不 push）**：在现有代码上增量实现，未新增数据库表 / 列，未改授权 / 下载鉴权语义。**配置**：`Settings.max_authorizations_per_player`（环境变量 `MAX_AUTHORIZATIONS_PER_PLAYER`，默认 10，校验 0..1,000,000）；`system_settings.max_authorizations_per_player` 由管理员后台覆盖，无数据库行时回退 Settings 默认；0 表示不限制，负数后台设置 422；`.env.example` 增加 `MAX_AUTHORIZATIONS_PER_PLAYER=10` 占位。**管理员设置**：`GET /api/admin/settings` 输出生效值；`PUT/PATCH /api/admin/settings` 接受并保存 `max_authorizations_per_player`，立即生效；前端「上传限制与版本保留」新增“每玩家最大有效授权数”输入（`#setting-max-authorizations`，默认 10，提示 0 不限制）。**计数与校验**：新增 `services/authorization_limits.py`：`get_max_authorizations_per_player`、`count_active_authorizations`（仅按规范化 `player_uuid` 统计 `status=active`）、`authorization_limit_detail`（409 `code=authorization_limit_reached`，自助 / 分享 message=`每个玩家最多拥有 N 个有效授权，请先取消部分模型授权后再领取`，手动 message=`该 UUID 已达到最大有效授权数（N），无法继续分配`）、`authorization_limit_guard`（SQLite 进程内可重入锁 + rollback/expire_all；PostgreSQL 按 UUID SHA-256 派生 key 的 `pg_advisory_xact_lock` 事务级锁，commit/rollback 释放）。三个新增入口在创建 / 重新激活前于 guard 内校验：公开市场 `POST /api/market/models/{id}/claim`、分享 `POST /api/claim/{token}`、作者 / 管理员手动 `POST /api/models/{id}/authorizations`；管理员手动同样受上限约束。同一模型已有有效授权（含未到期 pending_revoke）时幂等成功，不新增 / 不计数 / 不触发上限 / 不重复通知；手动重复授权改为幂等返回 200 + 既有授权（新授予 / 重新激活仍 201）。失败时不创建 / 不修改授权、不增加分享链接 `claim_count`、不写成功通知。只限制新增 / 重新激活，不自动撤销已有超限授权；撤销或管理员取消后名额释放。**前端**：`onGrantSubmit`、`handleClaimModel`、`showClaimPage` 均显式识别 `authorization_limit_reached` 并原样展示后端明确文案（手动授权区域 `#grant-error` / 公开领取 toast / 分享领取错误页），不再显示通用 500 或“领取失败”。**测试**：新增 `backend/tests/test_authorization_limit.py` 5 项（默认 10 第 11 个拒绝、同模型幂等 200、管理员手动受限、撤销释放名额；公开 / 分享领取共用上限、分享失败 claim_count 不增、0 不限、调低 5 不自动撤销历史超限、调高恢复、负数 422；12 条历史 active 超限数据不自动删除；并发 limit=1 两线程恰好一个 201 一个 409；前端设置与三类错误文案契约）；既有 `test_auth_admin.py` 设置精确断言补字段，`test_manual_uuid_author_avatar.py` / `test_models_access.py` 重复手动授权断言更新为幂等 200。后端全量 **187 passed**；`node --check backend/app/static/app.js` 通过；`scripts/sync_edgeone_backend.py` 已同步 `cloud-functions/backend/app/`（53 文件）与 `cloud-functions/vendor/edgeone_static_bundle.py`，`--check` 通过。已更新 README / SPEC / PROGRESS / `.env.example`。提交信息：`feat: configurable per-player authorization limit (default 10)`（本地不 push，提交号见汇报）。


> **阶段三增量：大文件模型上传改为 R2 预签名直传（不 push）**：模型文件本体由浏览器直接 `PUT` 到 R2，绕过 EdgeOne 约 6MB 请求体限制；未改数据库表结构、下载鉴权或 R2 私有桶策略。**后端**：`Settings.r2_upload_presign_ttl_seconds`（`R2_UPLOAD_PRESIGN_TTL_SECONDS`，默认 600，运行时限制 300–900）；`services/object_storage.py` 新增 `generate_model_upload_key()` / `is_valid_model_upload_key()`（`models/<32位随机hex>.ysm`）、`R2ObjectStorage.presigned_upload_url()`（boto3 `put_object` + `HttpMethod="PUT"`）与 `verify_uploaded_model()`（`head_object` + 流式 `get_object` 校验存在性 / 实际大小 / 声明大小 / 流式 SHA-256 / YSGP v1-v3 文件头；校验失败删除临时对象）；`storage.py` 新增 `UploadedObjectNotFoundError`。`routers/models.py` 新增三个需作者/管理员权限接口：`POST /api/models/upload-url`（接收 filename/file_size/sha256?/model_id?；校验 `.ysm` 与后台上传上限；返回短时 `upload_url`、`upload_key`、`expires_in`、`method:"PUT"`、`max_upload_bytes`；未启用 R2 返回 409 `direct_upload_unavailable`）、`POST /api/models/upload-complete`（创建或带 `model_id` 更新；校验 key 格式与未被其他模型占用、R2 对象实际大小 / SHA-256 / YSGP 头；通过后登记模型或替换文件并 `add_current_version`，更新支持原取消公开 / 撤销确认；重复 SHA 409 保留临时对象供同一 key 确认重试；其余校验失败 / DB 失败删除新对象）、`POST /api/models/upload-cancel`（清理未登记临时对象；已被模型引用返回 409 `upload_key_in_use`）。旧 `POST /api/models/upload` 与 `POST /api/models/{id}/file` 保留为兼容 / 小文件入口。**前端**：`app.js` 新增 `sha256FileHex()`（WebCrypto）与 `directUploadModelFile()`：登记 / 更新选择 `.ysm` 后按“计算 SHA-256 → 申请直传地址 → PUT R2 → complete 校验”阶段进度执行，`fetch(upload_url,{method:"PUT",body:file})` 直传并读取可选 `ETag`；失败 / 取消尽力调用 `upload-cancel`；收到 409 `direct_upload_unavailable` 或浏览器不支持 WebCrypto 时降级旧 FormData 入口（`/api/models/upload` 或 `/{id}/file`）；封面仍走原 `/cover`。`.env.example` 增加 `R2_UPLOAD_PRESIGN_TTL_SECONDS=600` 占位。**R2 CORS 必要配置**：允许站点 Origin 的 `GET`/`HEAD`/`PUT`，允许 `Content-Type` 请求头（或按需 `*`/`Range`），Expose headers 至少 `ETag`（建议含 `Content-Length`、`Content-Range`）；否则直传 / 后台封面 / 下载 fetch 被拦截。**测试**：新增 `backend/tests/test_direct_r2_upload.py` 3 项（权限 / 校验、Fake S3 模拟预签名 PUT + 成功登记 + 未上传 404 + 重复 409 保留对象确认重试 + 坏 SHA / 非 YSM / 实际超限删除 + 更新新增版本 + cancel 清理 / 已用 key 拒绝、前端契约）；后端全量 **182 passed, 65 warnings**；`node --check backend/app/static/app.js` 通过；`scripts/sync_edgeone_backend.py` 已同步 `cloud-functions/backend/app/`（52 文件）与 `cloud-functions/vendor/edgeone_static_bundle.py`，`--check` 通过。已更新 README / SPEC / PROGRESS。提交信息：`feat: direct-to-r2 presigned model uploads`（本地不 push，提交号见汇报）。


> **网页端修复：模型管理后台封面加载竞态（不 push）**：仅调整前端 `backend/app/static/app.js`，未改 R2 配置、后端接口或鉴权逻辑。根因：`hydrateAuthImages()` 使用无 `AbortController` 的 `fetch`，旧列表的封面请求在快速切换「模型管理 ↔ 公开市场」后仍会回调并写入已脱离文档的 `img`；同时 `loadModels()` 只检查 `state.view`，旧列表响应可能覆盖新列表 DOM；全局 `error` 监听会把任何图片错误立即永久替换为 `cover-placeholder.svg`，取消 / 竞态错误因此可能被当作真实失败。修复：① 后台封面 `fetch` 增加 `AbortController` + `signal` 与 `cache: "no-store"`；每个 `img` 用 `coverLoads` Map 记录 `{controller, objectUrl}`，回调通过 `coverLoads.get(img) === record && img.isConnected && !aborted` 校验身份，旧 DOM / 已取消请求不再触碰新列表；② `AbortError` / `controller.signal.aborted` 直接返回，不替换占位图，失败 / 取消都删除记录并重置 `coverLoading` / `loaded` 状态，重新渲染或重新 hydrate 可再次请求；③ 成功时记录 object URL，`cleanupCoverLoads()` 在 `navigate`、`renderViewLoading`、`renderViewError`、`renderModels`、`clearAuth` 时统一 abort 旧请求、revoke 旧 object URL 并清理状态，不 revoke 当前仍在使用的 URL；④ `loadModels()` 增加 `modelsRequestSeq`，旧列表响应（含错误）不再覆盖新列表；⑤ 全局 `error` 回退忽略已脱离文档或 `coverLoading=1` 的图片，真实 404/401/403 与非 abort 失败仍回退占位图；公开市场直接 `img` 封面路径未改。**测试**：新增 `backend/tests/test_cover_loading_race.py` 静态回归断言（AbortController、身份校验、object URL 回收、重试状态、`modelsRequestSeq`、error 守卫、清理调用点）；后端全量 **179 passed, 59 warnings**；`node --check backend/app/static/app.js` 通过；`scripts/sync_edgeone_backend.py` 已同步 `cloud-functions/backend/app/`（52 文件）与 `cloud-functions/vendor/edgeone_static_bundle.py`，`--check` 通过。提交信息：`fix: guard admin cover hydration against navigation races`（本地不 push，提交号见汇报）。


> **网页端 UI 修复：公开市场模型详情页封面区域与竖图适配（不 push）**：仅调整 `backend/app/static/styles.css` 中 `.market-detail` / `.market-detail-cover` / `.market-detail-cover img` 及 `@media (max-width: 900px)` 规则，未改业务逻辑、数据库或接口。桌面端详情两栏 `align-items: stretch`，左侧封面容器 `position: relative; display: flex; align-items: center; justify-content: center; min-height: 340px`，高度随右侧详情行撑满；主图绝对铺满容器并 `object-fit: contain; object-position: center`，YSM 常见竖图（如 52:90）与横图均完整按比例显示、不裁切不拉伸，留白使用深色 `#0b1426` 背景；无封面 / 加载失败仍由既有 `coverImageHtml` 与 `data-cover-img` 错误监听回退 `cover-placeholder.svg`。≤900px 堆叠时封面回到普通文档流（`display: block; min-height: 0; height: auto`），图片 `position: static; width: 100%; height: auto; max-height: min(70vh, 640px)`，宽度 100% 且不溢出。公开市场列表卡片 `.market-cover-wrap` / `.market-cover` 与模型管理卡片样式未改。`backend/tests/test_platform_meta.py` 新增详情封面 CSS 回归断言；后端全量 **178 passed, 59 warnings**；`node --check backend/app/static/app.js` 通过；`scripts/sync_edgeone_backend.py` 已同步 `cloud-functions/backend/app/`（52 文件）与 `cloud-functions/vendor/edgeone_static_bundle.py`，`--check` 通过；未修改截图文件。提交信息：`fix: enlarge model detail cover area and fit vertical YSM previews`（本地不 push，提交号见汇报）。


> **增量功能：模型作者（原作者）/ 模型出处元数据 + 公开市场分类筛选（不 push）**：在现有代码上增量实现，未重写、未改动既有功能与契约。**数据库 / 迁移**：`models` 新增可空字段 `model_creator VARCHAR(100)`（作品原作者，可与平台上传账号 `author_id` 不同）与 `model_source VARCHAR(100)`（模型出处 / 分类）；`database.init_database()` 的 models 增量列清单加入两列，SQLite 与 PostgreSQL/Neon 均幂等 `ALTER TABLE models ADD COLUMN ...`；旧数据保持 `NULL`、不改写；线上部署后使用 `DATABASE_URL_UNPOOLED` 执行一次 `python -m app.cli migrate-db`。**校验**：`utils.clean_model_creator` / `clean_model_source` trim、空值归一 `None`、最长 100 字符、拒绝控制字符（含换行 / 制表符）；非法值 422 且不创建 / 更新模型或保留新上传文件。**写入 / 返回**：`UrlModelCreate`、`ModelUpdate`、上传表单、`/{id}/file` 表单支持可选两字段；`PATCH` 用 `model_fields_set` 仅更新显式提交字段（未提交保持旧值，空字符串 / null 清空），`/file` 未提交保持旧值；`ModelOut` / `AdminModelOut` / `MarketModelOut` 与公开作者资料页返回 `model_creator` / `model_source`；`/api/models/mine` 精确契约与 `/mine/cards` 字段集合保持不变（我的授权卡片本轮可选未扩展）。**公开市场**：`GET /api/market/models` 的 `q` 新增匹配 `model_creator` / `model_source`（大小写不敏感、转义通配符）；新增 `creator` / `source` 精确筛选并兼容 `model_creator` / `model_source`（trim、大小写不敏感，可与 `q` / 排序 / 分页组合）；新增 `GET /api/market/filters` → `{creators, sources}`，只统计 `is_public=true AND status=active` 的非空值，去重、trim、按名称排序，不泄露非公开模型。**前端**：登记 / 编辑弹窗新增“模型作者（原作者，可选）”（placeholder `例如：Almeta_owx`）与“模型出处（可选）”（placeholder `例如：原创 / BlueArchive蔚蓝档案`），`maxlength=100` 并带提示；登记 / 编辑 / 重新上传提交并回填；作者 / 管理员模型卡片、公开市场卡片 / 详情、公开作者资料页卡片 / 详情显示“模型作者 / 模型出处”（空值“未标注”），既有上传账号统一标注为“平台作者”；公开市场卡片 / 详情的字段标签可点击筛选，搜索区新增两个下拉筛选与“清除筛选”，保留关键词 / 排序并可组合，空结果显示“没有找到符合条件的模型”，窄屏换行堆叠。**测试**：新增 `backend/tests/test_model_metadata_market_filters.py` 4 项，覆盖创建 / 上传 / PATCH / 文件更新、空值 / trim / 超长 / 控制字符、未提交保持、管理员视图、公开市场字段 / 搜索 / 筛选 / 分类去重排序 / 隐私、旧 SQLite 幂等补列、前端契约；后端全量 **177 passed, 59 warnings**；`node --check backend/app/static/app.js` 通过；`scripts/sync_edgeone_backend.py` 已同步镜像（52 文件）与静态 bundle，`--check` 通过。已更新 README / SPEC。提交信息：`feat: model creator/source metadata and public market filters`（本地不 push，提交号见汇报）。


> **增量功能：GitHub Releases 模组下载 + 模型分享 / 自动授权领取链接（不 push）**：**① GitHub Release 前置步骤**：检查现有最新构建产物 `client-mod/build/libs/ysm-client-0.2.0.jar`（74,683 字节，SHA-256 `b4a6d9e39d5a48bca21d799d22f551090f3fa553cade2e92587f382b2f9c4663`）与 `server-mod/build/libs/ysm-platform-server-mod-0.3.0.jar`（152,287 字节，SHA-256 `76a2b85346fde95086cf5e3a6a2ba1511e30300b4fd525ad6797549f6e799db9`）；公开查询 `https://api.github.com/repos/Inaba-Am/ysm-model-platform/releases` 返回 `releases_count=0`。**已使用用户提供的临时 GitHub Token 通过 GitHub API 创建首个 Release 并上传两个 JAR**（token 仅用于该次 API 调用，未写入仓库/配置/文档）：Tag `v0.3.0`、Title `YSM Platform Client/Server Mods`、Release ID `506196963`、published `2027-01-01T06:28:27Z`、Release URL `https://github.com/Inaba-Am/ysm-model-platform/releases/tag/v0.3.0`；Release Notes 注明客户端 0.2.0 / 服务端 0.3.0、Minecraft 1.20.1 Forge 47.3.0 + YSM 2.6.5。公共 API 核验两个资产 `state=uploaded`：`ysm-client-0.2.0.jar`（74,683 字节，SHA-256 `b4a6d9e39d5a48bca21d799d22f551090f3fa553cade2e92587f382b2f9c4663`，下载 URL `https://github.com/Inaba-Am/ysm-model-platform/releases/download/v0.3.0/ysm-client-0.2.0.jar`）与 `ysm-platform-server-mod-0.3.0.jar`（152,287 字节，SHA-256 `76a2b85346fde95086cf5e3a6a2ba1511e30300b4fd525ad6797549f6e799db9`，下载 URL `https://github.com/Inaba-Am/ysm-model-platform/releases/download/v0.3.0/ysm-platform-server-mod-0.3.0.jar`）；GitHub 返回的 `digest` 与本地 SHA-256 完全一致。**② 模组下载**：新增 `backend/app/services/mod_releases.py` 与 `backend/app/routers/mod_downloads.py`（`GET /api/mods/latest` 公开）：`Settings` 新增 `github_repo`（默认 `Inaba-Am/ysm-model-platform`）、`github_token`（可选，仅 Authorization 头提高限额，不返回/不记日志）；按资产名匹配 `.jar`（排除 sources/javadoc；客户端含 `ysm-client`；服务端含 `ysm-server` 或 `ysm-platform-server`），返回 available/client_url/server_url/version/updated_at/release_url/releases_url/message；模块级按 repo 缓存 600 秒，404/缺资产/限流/网络异常均优雅返回 `available:false` + message + releases_url。前端 `app.js` `loadModDownloads`/`renderModDownloads` 在 bootstrap 调公开接口，渲染登录页、公开页页脚和侧边栏（所有角色共用的 `sidebar-mod-downloads`，位于底部状态上方）的客户端/服务端下载按钮、最新版号、更新时间和 Releases 链接；不可用显示“暂无可用构建”。**③ 分享 / 自动授权领取链接**：`models.py` 新增 `ModelShareLink` 表（model_id FK CASCADE、token_hash 唯一索引、token_cipher 加密、token_prefix、enabled、claim_count、created_at、revoked_at；历史行保留，每模型当前一条未撤销链接）；`OAuthState` 新增 `return_to` 列，`database.init_database()` 对旧库幂等 `ALTER TABLE oauth_states ADD COLUMN return_to VARCHAR(255)`，新表 `Base.metadata.create_all` 创建（本地 SQLite 自动，Neon 部署后需运行 `migrate-db` 创建新表 / 补列）。新增 `services/share_links.py`（token 256-bit 随机、SHA-256 查表、SECRET_KEY Fernet 加密、公网地址校验、IP 领取限流 120/min）与 `routers/share_links.py`：作者/管理员 API `GET/POST /api/models/{id}/share-link`、`POST .../regenerate`（强确认 `confirm + acknowledge_immediate + confirm_text`）、`PATCH .../share-link`（禁用/启用）；公开安全预览 `GET /api/share/{token}`（别名 `/api/claim/{token}/info`）；登录后 `POST /api/claim/{token}` 校验 active/enabled/未撤销/模型可用/作者正常/当前用户已验证正版 UUID，幂等返回已拥有或创建/复用 `Authorization(source="share_link")`、发通知、`claim_count+1`，不返回下载地址/local_path/SHA/路径。`config.py`/系统设置新增 `public_base_url`（兼容输出/输入 `PUBLIC_BASE_URL`，admin 后台「分享链接公网基础地址」卡片保存，规范化去掉末尾 `/`，校验 http/https 无 userinfo/query/fragment）；未配置时前端分享输入框/按钮置灰提示“管理员尚未配置公网基础地址，请联系管理员处理”，后端生成/重置 409 `public_base_url_not_configured`；链接只用配置的基础地址拼 `{PUBLIC_BASE_URL}/claim/{token}`，不使用 request.base_url；修改后新生成链接生效，旧链接需作者重置。`routers/microsoft_oauth.py` 登录接受 `return_to`（仅允许 `/claim/<20..128 URL-safe>[/]`，拒绝开放重定向），存 `oauth_states.return_to`，成功回调回 `/claim/{token}?oauth=success`，普通登录仍回 `/admin/`；`main.py` 新增 `/claim/{token}` SPA 路由、注册新路由器与 `github_http_transport` 测试注入点；`app.js` 新增 `/claim/{token}` 落地流程（oauth 兑换→自动 POST 领取→成功指引 / 链接失效错误页；未登录先查 OAuth 状态后带 return_to 跳转；OAuth 未启用显示安全预览）与授权管理弹窗分享链接区域（当前链接复制、生成、强确认重新生成、禁用/启用、领取人数、未配置置灰、来源标签“分享链接领取”），`index.html`/`styles.css` 新增侧边栏/公开模组下载区、share-link-panel 与 claim 页面样式；`backend/.env.example` 增加 GITHUB_REPO/GITHUB_TOKEN/PUBLIC_BASE_URL 占位。**测试**：新增 `backend/tests/test_mod_downloads_and_share_links.py` 4 项；原 `test_platform_meta.py` 授权来源断言兼容 share_link，`test_auth_admin.py` 设置精确断言补 public_base_url / PUBLIC_BASE_URL；后端全量 **173 passed, 58 warnings**；`node --check` 通过；`scripts/sync_edgeone_backend.py` 已同步 `cloud-functions/backend/app/`（52 文件）并重新生成 `cloud-functions/vendor/edgeone_static_bundle.py`，`--check` 通过；client-mod / server-mod 构建/测试保持通过。已更新 README/SPEC。提交信息：`feat: github release mod downloads and model share claim links`（本地不 push，提交号见汇报）。

> **增量功能：同 SHA-256 模型重复上传提示 + 管理后台疑似重复标记（不 push）**：在现有代码上增量实现，不自动覆盖/合并作者/共享授权/共享对象；对象继续按模型随机 UUID 路径独立存储。**数据库/迁移**：确认 `models.sha256_hash` 与 `model_versions.sha256_hash` 原本均无全局唯一约束/唯一索引；`Model.sha256_hash` 增加普通 `index=True`（名 `ix_models_sha256_hash`，非唯一），`database.init_database()` 同步幂等 `CREATE INDEX IF NOT EXISTS ix_models_sha256_hash ON models (sha256_hash)`；未改数据库名/表名/字段/环境变量/API 路径。**后端**：新增 `services/duplicates.py`（查重排除自身及 deleted/purged；作者摘要仅公开+active 模型披露名称/作者/正版标识，非公开模型只给 id/is_public=false/created_at；管理员摘要含 id/name/作者/正版标识/public/创建时间，均不含下载地址/路径/哈希/完整 UUID）；`models.py` 的 URL 登记、文件上传、URL 更新、重新上传文件计算 SHA 后查重：未确认或管理员开启阻止时返回 409 `duplicate_sha256_confirmation_required` / `duplicate_sha256_blocked`（`detail` 含 `duplicate_sha256:true`、`duplicate_warning`/`message` 固定提示文案、`duplicate_count`、`duplicate_models`、`blocked`、`confirm_required`），被拒上传立即删除本次新对象且不写记录/版本；默认 `duplicate_sha256_block_upload=false` 下 `confirm_duplicate=true` 可继续并返回 `duplicate_sha256=true` + 警告 + 摘要，仍生成独立记录/对象/版本；开启 `duplicate_sha256_block_upload=true` 时即使确认也拒绝；`schemas.py` 增加 `DuplicateModelSummaryOut`、`ModelOut` 的 `duplicate_sha256/duplicate_warning/duplicate_count/duplicate_models`、`UrlModelCreate/ModelUpdate.confirm_duplicate` 与 Settings 字段；`settings_service.py` 新增 `duplicate_sha256_block_upload` 默认 false（`ensure_default_settings` 补键）；`admin.py` 设置读取/更新与 `_admin_model_out`（`/api/admin/models` 列表/详情及管理员 `/api/models` 列表/详情均带疑似重复数量与摘要，普通作者端列表/详情不填他人摘要）。**前端**：`index.html` 新增登记/更新重复提示容器与管理员详情疑似重复信息容器；`styles.css` 新增 warning/badge/details 样式；`app.js` 新增 `duplicateSummaryListHtml`、`adminDuplicateDetailsHtml`、`askDuplicateConfirm`、`submitWithDuplicateConfirm`，登记/更新上传与外链表单均接入 409 重复确认流程（勾选“我确认有权登记/更新该模型”后重试携带 `confirm_duplicate=true`；取消/关闭不发起第二次请求、不创建/更新、不改封面；阻止模式只显示不可绕过提示），后台模型卡片显示“疑似重复 N”徽标与可展开摘要、编辑弹窗显示管理员标记，设置页新增“阻止相同 SHA-256 的重复内容上传”开关并随上传限制表单保存。**测试**：新增 `tests/test_duplicate_sha256.py` 6 项覆盖两作者同 SHA 确认/独立对象/删除不影响另一模型及授权、非公开不泄露、不同 SHA、阻止设置、文件与 URL 更新重复提示与版本、非唯一索引/迁移幂等、前端契约；既有可能同 SHA URL 测试显式 `confirm_duplicate:true` 并更新设置响应断言（`test_auth_admin.py`、`test_models_access.py`）。**验证**：后端全量 pytest **169 passed, 56 warnings**（原 163 全部保持通过 + 新增 6）；`node --check backend/app/static/app.js` 通过；`scripts/sync_edgeone_backend.py` 已同步 `cloud-functions/backend/app/`（48 文件）并重新生成 `cloud-functions/vendor/edgeone_static_bundle.py`（含新 app.js/index.html/styles.css），`--check` 通过。已更新 README/SPEC。提交信息：`feat: warn on duplicate sha256 model uploads and flag in admin`（本地不 push，提交号见汇报）。

> **品牌显示名更名：统一为 YSM PLATFORM（不 push）**：对外品牌统一为英文 **YSM PLATFORM**、中文全称 **YSM 模型授权平台**、简短标识 **YSM · 模型授权平台**、描述性文案 **YSM 模型授权与分发平台**。已更新：`backend/app/static/index.html`（`<title>YSM · 模型授权平台</title>`、三处侧边栏/公开页/登录页 Logo 改为 `YSM` / `PLATFORM`、登录页版权行与公开页页脚改为 `YSM PLATFORM · ...`）、`backend/app/static/app.js`（文件头注释、作者资料/错误页 `document.title` 改为 `YSM PLATFORM`）、`backend/app/static/styles.css` 注释、`backend/app/static/cover-placeholder.svg` 占位图文字 `YSM PLATFORM · 暂无封面`；后端 `config.py` 默认 `app_name` / `main.py` `APP_TITLE` / OpenAPI description / 启动日志统一为 YSM，健康检查 `service` 字段改为 `ysm-platform-backend`（`test_platform_meta.py` 增加健康服务断言并更新 OpenAPI title 断言 `startswith("YSM")`，`test_deployment_adaptation.py` 静态兜底 title 断言同步为 `<title>YSM`）；`avatars.py` / `microsoft_auth.py` / `storage.py` 出站 `User-Agent` 改为 `YSM-Platform/0.1 ...`；`backend/.env.example` APP_NAME、本地 ignored `backend/.env` APP_NAME、`backend/requirements.txt` 注释、`app/__init__.py`、CLI/迁移/种子脚本描述同步更新；`start-backend.cmd` 控制台前缀 `[YSM]`；`client-mod/gradle.properties`（`mod_name=YSM Platform Client`、`mod_authors=YSM Platform`）与 `server-mod/gradle.properties`（`mod_name=YSM Platform Server`、`mod_authors=YSM Platform`）及 `mods.toml` 展开显示名同步更新，`client-mod` / `server-mod` Java 文件头注释品牌名改为 YSM，modid `ysm_platform_client` / `ysm_platform_server`、包路径、数据库/环境变量/API 路径/JSON 字段/令牌逻辑保持不变；当前文档 `README.md`（健康示例 `service: ysm-platform-backend`、`APP_NAME` 默认值）、`SPEC.md`（标题与页脚文案记录）、`docs/ACCEPTANCE.md`（健康示例、演示 payload 与示例存储路径）、`client-mod/README.md`（标题）同步更新。`PROGRESS.md` 历史日志/旧版 README 归档保留当时名称不改（历史记录）；第三方版权/许可证与第三方包路径不动。EdgeOne 同步：已运行 `scripts/sync_edgeone_backend.py` 更新 `cloud-functions/backend/app/` 镜像（含更新后的静态 title/Logo/footer/app.js/cover-placeholder 与后端代码）及重新生成 `cloud-functions/vendor/edgeone_static_bundle.py`，`--check` 通过；后端全量 pytest 163 passed / 56 warnings、`node --check` 通过，client-mod / server-mod `build` 均 BUILD SUCCESSFUL。验证结果与提交号见最终汇报。

> **网页端增量修复（不 push）**：**① 公开市场封面不显示**：根因是 `market._cover_url`（以及 `models._cover_url_for`）用 `request.base_url` 拼绝对封面地址，在 EdgeOne 云函数/反向代理下主机或协议不可靠导致公开市场 `<img src="cover_url">` 裂图；后台模型管理卡片使用 `coverImageHtml` 相对 `/api/models/{id}/cover` + Auth fetch，因此后台显示正常而市场异常；同时公开市场列表/详情/公开作者页直接输出 `<img src="${esc(item.cover_url)}">`，没有无封面/加载失败占位回退。修复：`backend/app/routers/market.py` 与 `backend/app/routers/models.py` 统一返回同源相对 `cover_url` / `cover_image_url`（有封面 `/api/models/{id}/cover`，无封面 `/admin/cover-placeholder.svg`）；`backend/app/static/app.js` 新增统一 `COVER_PLACEHOLDER = "/admin/cover-placeholder.svg"`、`coverUrlFor(model)` 与 `coverImageHtml(model, cls, options)`，公开市场列表卡片、市场详情、公开作者资料页模型卡片、公开模型详情全部改走共享 helper（公开模型封面匿名 `img` 直连同源端点，R2 下自动跟随 307 短时预签名 URL，无需作者 JWT/权限），后台模型卡片保持带 Bearer 的 `fetch+blob`（`options.auth: true`）并统一失败占位；全局 capture `error` 监听对 `img[data-cover-img]` 统一回退占位图，占位图自身也失败时隐藏裂图防循环；`hydrateAuthImages` 失败也保持占位图。公开模型封面接口原已允许匿名：`get_model_cover` 对 `is_public=true AND status=active` 无需登录返回 200（本地）或 307（R2），私有模型匿名 404；后台 fetch R2 跨域仍须配置桶 CORS（公开市场 `<img>` 不需 CORS 预检）。**② 客户端令牌永久删除**：新增 `DELETE /api/auth/client-tokens/{token_id}/permanent`（`backend/app/routers/client_tokens.py`），仅当前登录用户自己的令牌（`_owned_or_404`，他人 token_id 统一 404 不泄露存在性），复用 `ensure_confirmation` 强二次确认（`confirm=true`、`acknowledge_immediate=true`、`confirm_text` 精确匹配令牌名称 / 前缀 / ID；缺失/取消/名称不匹配/未勾选立即删除均 422 且不删除）；有效与已撤销令牌均可物理删除（`db.delete(record)` + commit），删除后列表消失、旧令牌 `/api/client/*` 立即 401 `client_token_invalid`，注销/撤销/重新生成原逻辑不变。前端 `backend/app/static/app.js`：客户端令牌表格每行（有效与已撤销）增加 `永久删除` 按钮（`data-action="delete-client-token-permanent"`），新增 `handleDeleteClientTokenPermanent`，使用统一 `confirmDestructive` 强确认弹窗（标题/对象/前缀/状态、不可恢复与立即失效提示；有效令牌额外提示客户端将无法同步/下载需重新生成并绑定；双勾选 + 输入令牌名称/ID/前缀确认），取消/关闭/未确认不调用 API，确认后 `DELETE /api/auth/client-tokens/${id}/permanent` body `result.confirmation`，成功后清理一次性明文状态并刷新资料/列表。**测试**：`backend/tests/test_increment_market.py` 新增公开市场封面相对 URL / 匿名可读 / 私有 404 / 前端共享占位回退契约 2 项；`backend/tests/test_deployment_adaptation.py` R2 测试新增公开市场 `cover_url` 相对与匿名 307 预签名含 `X-Amz-Expires=300`，并修正静态资源大小断言为动态读取源文件；`backend/tests/test_client_tokens.py` 新增永久删除测试（成功、列表消失、物理删除、旧令牌 401、删除已撤销、他人 404、缺失/取消/名称错误/未勾选确认 422 不删除、未登录 401）并补 OpenAPI path；`backend/tests/test_phase2_client_contract.py` 新增前端永久删除按钮/路径/强确认 handler 与取消不调用 API 契约。**验证**：`pytest` 全量 **163 passed, 56 warnings**；`node --check backend/app/static/app.js` 通过；`scripts/sync_edgeone_backend.py` 已同步镜像（47 文件）并重新生成 `cloud-functions/vendor/edgeone_static_bundle.py`（含新 app.js；`--check` 通过）。已更新 `README.md`（功能特性、R2 CORS、客户端使用）。提交信息：`fix: public market cover rendering and permanent client token deletion`（本地不 push，提交号见汇报）。

> **README 已整理为项目门面（本次提交，不 push）**：按“首次访问者优先”的结构重新组织 `README.md`：项目简介/状态、模块功能（Web 后端与后台 / 客户端模组 / 服务端模组）、快速开始、EdgeOne + Neon + R2 部署、客户端/服务端使用、配置与环境变量、已知边界、文档索引、License/致谢。README 顶部原有的“收尾修改 / 部署适配 / 阶段三当前状态 / 测试 passed / 提交号”等开发日志全部移至本文件顶部；原 README 全文（含阶段一/二/三历史细节、旧版测试与验收记录、历史路线记录）原样归档在本文件末尾附录，技术事实无删除；README 中仅保留精简“当前状态/已知限制”和关键架构事实。提交信息：`docs: restructure README for first-time visitors`。

## README 重构前顶部开发状态（从 README 顶部移至 PROGRESS，保留原文）

> **收尾修改已完成（2026-12-30，本地提交不 push）**：后端增量新增**账号永久删除（硬删除）**、**API Key 永久删除**、**真实管理员提升与关闭开发测试登录**。账号硬删除接口 `DELETE /api/admin/users/{user_id}/permanent`（仅管理员，强二次确认：勾选永久删除 + 输入用户名 / Minecraft 名 / 用户 ID；真正物理删除 users 行并清理 client_tokens、通知、OAuth 兑换码，授权按 player_uuid 保留、user_id 置空；最后一个活跃管理员 / 作者仍有模型（含受 RESTRICT 审计外键保护的历史模型行）拒绝；管理员可删自己但仅当还有其他活跃管理员，前端额外警告并在成功后退出登录；软删除与恢复保留）。API Key 永久删除接口 `DELETE /api/admin/api-keys/{key_id}`（仅管理员，强二次确认；启用中 / 已禁用均可删除，立即失效、列表消失、后续请求 401）。`BOOTSTRAP_ADMIN_MINECRAFT_UUID` 现在除首次创建外，还会在 OAuth 登录成功时提升同 UUID 已存在活跃账号，并在应用启动时对已存在 active/已验证账号执行管理员提升；新增安全一次性修复命令 `python -m app.cli promote-admin --minecraft-uuid <uuid>` / `scripts/promote_admin.py`。本地 ignored `.env` 已置 `DEV_TEST_LOGIN_ENABLED=false`、`SEED_TEST_ACCOUNTS=false`、`BOOTSTRAP_ADMIN_MINECRAFT_UUID=f6bf60f6-3856-4afd-a8e4-1249e8210bb2`；本地 SQLite 活跃账号 `ambiel_f6bf60`（显示名 / 正版名 `Ambiel`，已验证 UUID）已是 admin，测试账号数据与开关代码保留，OAuth 配置未改动。后端全量回归 **157 passed, 52 warnings**；新增/扩展测试见第 28 节。

> **部署适配已完成（2026-12-30，本地提交不 push）**：后端增量适配 **EdgeOne Pages Python 云函数 + Neon PostgreSQL + Cloudflare R2**。唯一 FastAPI 云函数入口 `cloud-functions/[[default]].py`（根级 catch-all，保留现有 `/api/*` 与 `/admin` 路径）、云函数依赖 `cloud-functions/requirements.txt`（Python 3.10 兼容锁定）、`edgeone.json`（`maxDuration=120` + `includeFiles` 打包 `backend/app` 源码与静态资源）；本地 `uvicorn main:app --reload`（仓库根目录，SQLite + 本地 `backend/storage/`）。数据库读取 `DATABASE_URL`：未设置回退 SQLite，`postgres://` / `postgresql://` / `postgresql+asyncpg://` 自动规范为 `postgresql+psycopg://`，Neon pooled 用于应用运行时、`DATABASE_URL_UNPOOLED` 用于 `python -m app.cli migrate-db` / `backend/scripts/migrate_db.py` 一次性建表迁移；PostgreSQL 连接池小池 + `pool_pre_ping` + 定期回收 + 连接超时，非 SQLite 启动不执行 DDL。存储抽象 `app/services/object_storage.py`：本地 `LocalObjectStorage` 为默认；四个 `R2_*` 环境变量齐全时切换私有桶 `R2ObjectStorage`（boto3 `endpoint_url=R2_ENDPOINT`、`region_name="auto"`、流式 `upload_fileobj`、校验后保存对象 key 至数据库、普通下载 307 短时预签名 URL、Forge 服务端模组受控下载由后端代理流返回 200 原始字节）；外链模型仍只存 URL；R2 模式不访问本地存储目录，缺项启动失败不静默回退。现有阶段一/二/三功能与 `client-mod/`、`server-mod/` 逻辑不变；后端全量回归 **148 passed, 46 warnings**（原 139 + 9 项部署适配测试）。完整部署步骤、环境变量清单、Neon 迁移、R2 私有桶/CORS 与本地/线上差异见第 27 节；详见 `PROGRESS.md` 顶部部署适配条目。

面向 Minecraft 1.20.1 Forge + YSM 生态的模型授权平台。已实现**阶段一后端与 Web 后台**（含 Microsoft OAuth 2.0、存储安全迁移、公开市场、封面、版本、软删除 / 7 天缓冲、站内通知与管理员补充）、**阶段二 Forge 1.20.1 客户端基础模组**（`client-mod/` 0.2.0，保持不变：独立客户端令牌 / 个人授权模型下载 / 校验替换 / 只提示不执行 YSM 指令；见 `client-mod/README.md`）与**阶段三 Forge 1.20.1 服务端模组 Phase 3B + 3C**（`server-mod/` **0.3.0**，modId `ysm_platform_server`：仅专用服务器；服务端可信 UUID + 平台 API Key 进服查询 → 自动下载 / 校验 / 原子放置平台管理模型到服务端 YSM `auth/ysm-platform/` → 自动以服务端控制台权限调用 YSM 2.6.5 原生 `ysm auth <玩家> add|remove "<model_id>"` 与批量合并 `ysm model reload`；作者更新自动替换刷新；**Phase 3C 无人授权平台管理模型宽限期自动清理**：只追踪本服来过 / 查询过的已知玩家，引用归零 → `pending_cleanup`（默认 3 天宽限）→ 到期再次确认无引用 / 无在线授权残留后删除平台管理副本与 YSM auth 残留并合并一次 reload；`cleanup status|run|cancel`；不碰服主手动文件 / 授权 / 客户端 / 后端源文件；不做 DRM / 不伪造 YSM 协议 / 不开自定义频道；见 [server-mod/README.md](server-mod/README.md)、[STAGE3_RESEARCH.md](STAGE3_RESEARCH.md) 与第 25、26 节）。**Paper/Spigot 服务端插件路线已取消并物理删除（`server-plugin/` 于清理提交 `28b2a66` 删除，后端 `include=version` 增量已回退）。**

**阶段三当前状态（2026-12-30 Phase 3C，已实现并本地提交，不 push）**：Phase 3A 查询 / 缓存 / 管理员命令与 Phase 3B 自动下载 / 校验 / 原子放置 / 自动 `ysm auth` / 合并 `ysm model reload` / 更新替换保留；Phase 3B 的“撤销时立即删无引用平台文件”已被 Phase 3C **宽限期清理队列**取代。**Phase 3C 规则**：已知引用来自本服务端成功 lookup 过的玩家 UUID 最新授权结果（进服 / 退出 / 管理员 `/ysmplatform lookup` / 手动 sync 更新在线与引用；退出不移除已知授权引用，只更新在线状态）；平台管理模型读取 / 待清理对象仅来自本服 `config/ysm_platform_server_manifest.json`；引用数变为 0 → 标记 `pending_cleanup` 记录 0 引用时间与到期时间（**不立即删**）；宽限期内恢复任一已知授权引用 → 取消待清理；到期清理前再次确认引用仍为 0、清单路径在 `auth/ysm-platform/platform-<数字>.ysm` 内、无在线平台 YSM auth 残留（残留玩家必须在线才用真实 `ysm auth <玩家名> remove "<YSM模型ID>"`；离线残留延后到玩家上线 / 下次检查，不假造离线目标）；删除平台管理副本（缺失视为已清理）并移除清单；多个到期模型处理后合并一次 `/ysm model reload`；删除失败保留待清理稍后重试；绝不删服主手动文件 / 手动授权 / 客户端 / 后端源文件；不修改 `.ysm`、不碰 `<free>` / `<hash>`、不做客户端广播 / 原生协议伪造。**新增配置默认值**：`auto_cleanup_enabled=true`、`cleanup_grace_days=3`（0..3650，可为小数如 0.001 ≈86 秒用于测试；不会在归零同一刻立即删除）、`cleanup_check_interval_hours=6`（0.0001..168，支持小数）、`cleanup_on_server_stop=false`；`keep_unreferenced_models=true` 为永久保留覆盖（零引用不进入待清理、不自动删除）；`auto_cleanup_enabled=false` 时定时 / 进服退出 / `cleanup run` / stop 均不删除。**限制**：只追踪本服来过 / 查询过的已知玩家，“无人授权 / 引用为 0”仅指本服已知玩家中无有效引用，不代表全站所有注册用户均无授权；无法观察 / 不会删除服主手动授权的在线占用；离线玩家平台 auth 残留需其上线后清理。命令新增 `/ysmplatform cleanup status`（待清理模型 / 剩余宽限期 / 已知引用数）、`cleanup run`（只执行已到期清理，仍遵循宽限期 / 清单 / 引用 / 保留与清理开关）、`cleanup cancel <model>`（取消待清理并固定直到未来新授权循环）。**顺带确认**：仓库无 `server-plugin/` 残留（已物理删除，无跟踪 / 未跟踪文件）；全仓源码无修改 `.ysm` `<free>` / `<hash>` 标签的代码（仅只读校验 YSGP 文件头 / 哈希）；登录页 / FastAPI 描述 / 静态资源中原“阶段一 · 后端 + API + Web 后台”等过时文案已改通用说明；`.gitignore` 已忽略数据库 / storage / uploads / `.env` / Gradle 缓存与 run 目录 / `*.ysm` / 密钥，无本机 JDK 路径入库；`client-mod/` 未改，后端仅改过时文案（无 API 业务变更；Phase 3B 139 项回归基线仍通过）。详见第 25、26 节与 `server-mod/README.md`、`STAGE3_RESEARCH.md`。


> **核实：server-mod 无人授权自动清理 & EdgeOne 7 天队列到期机制（仅文档/注释修正，不 push）**：**① server-mod**：实际配置文件为 `config/ysm_platform_server.toml`（`FMLPaths.CONFIGDIR` 下；清单文件 `config/ysm_platform_server_manifest.json`，受管目录 `config/yes_steve_model/auth/ysm-platform/`）。配置项：`auto_cleanup_enabled`（默认 `true`；`false` 时不执行自动删除，零引用模型仍可进入 `pending_cleanup` 供查看但不删除；`keep_unreferenced_models=true` 时永不进入待清理且不删除）、`cleanup_grace_days`（默认 `3` 天，0..3650，支持小数；引用归零先入 `pending_cleanup`，必须到期后由清理检查执行，不会归零即删）、`cleanup_check_interval_hours`（默认 `6` 小时，0.0001..168）、`cleanup_on_server_stop`（默认 `false`，正常停服时仅清理已到期平台模型且不触发 YSM reload）；另 `keep_unreferenced_models` 默认 `false`（保留模式）。管理员命令（OP 权限 ≥2 / 控制台）：`/ysmplatform cleanup status`、`/ysmplatform cleanup run`（手动执行已到期清理）、`/ysmplatform cleanup cancel <model>`；相关命令 `/ysmplatform sync|lookup|rescan|reload`。实际清理执行 `runCleanupInternal` 触发方式：**玩家进服 / 退出**（`PlayerLoggedInEvent` / `PlayerLoggedOutEvent` → `onPlayerPresence`，在 `auto_cleanup_enabled=true && keep_unreferenced_models=false` 时每次进出服触发一次已到期清理检查）、**定时器**（`cleanup_check_interval_hours` 到期循环 `onCleanupTimer`，`reload` 会重排）、**管理员 `cleanup run`**、**正常停服**（仅 `cleanup_on_server_stop=true` 时 `onServerStopping` 执行已到期清理，不 reload）。`lookup` / `sync` / `rescan` 只更新已知授权引用、`pending_cleanup` 标记 / 宽限期（`rescan` 只标记不直接删除），不直接执行清理删除。清理范围仅平台清单登记的 `auth/ysm-platform/platform-<数字id>.ysm` 及平台清单记录、由平台 `add` 留下的 YSM auth 残留（要求残留玩家在线且 YSM `auth <玩家> remove <model>` 成功才删文件）；绝不触碰清单外 / 服主手动放置模型 / 服主手动授权 / 客户端 / 后端文件。已修正 `server-mod/README.md` 中 `cleanup_check_interval_hours` 行把 lookup/sync 写成触发清理检查的不准确措辞，以及 `SettingsStore.java` 中 `auto_cleanup_enabled=false` 注释中“false 时不标记”与实际行为不一致之处（仅文档/配置注释，无业务逻辑改动）。**② 后端 7 天待删除 / 待撤销队列与通知（EdgeOne）**：`run_cleanup()` 仅有两个调用方：`backend/app/main.py` lifespan 的 `_cleanup_loop` 后台任务（先 sleep `CLEANUP_INTERVAL_SECONDS` 默认 300s 再循环执行；受 `CLEANUP_BACKGROUND_ENABLED` 控制，仅当前实例存活且未冻结时运行；EdgeOne Serverless 单请求 `maxDuration=120s` 且实例按请求冻结 / 回收，默认 300s 不可依赖，调小也只对持续存活实例有效）与管理员手动 `POST /api/admin/cleanup/run`（`/admin/`「删除 / 撤销队列」页「立即执行到期清理（物理删除）」按钮，管理员 JWT + 强确认体 `confirm=true&acknowledge_immediate=true&confirm_text∈{清理,立即清理,cleanup}`）。**没有 EdgeOne 原生定时器 / `edgeone.json` schedules（未添加、不得虚构）**。读取时的惰性检查（`authorization_is_effective` / `model_is_downloadable` 与 lookup/列表/下载查询）只在到期后拒绝访问（不可下载 / 不再返回可用授权），**不会**改变数据库 pending→revoked/deleted/purged 状态、不会发到期通知、不会物理删除文件或清理旧版本；`GET /api/admin/queues` 仅查询展示 `execute_after`/`purge_after`/历史，不触发 `run_cleanup`。缓冲创建时（`request_model_delete` / `request_authorization_revoke`）发“将在 7 天后…”通知；到期通知（`model_deleted` / `authorization_revoked` 等）只在手动执行 `run_cleanup()` 推进状态时产生；未触发前队列可超过 `execute_after` 但仍保持 pending（文件仍在存储中，但下载/可用性已按时间被拒绝）。已在 `README.md` 第 27.10 节与第 12 节 / 27.2 表格、本文件写清实际机制与线上手动操作步骤；`edgeone.json` 未改动。本轮未改业务代码、未 push；修正文件：`server-mod/README.md`、`server-mod/src/main/java/com/yesmodel/platform/server/config/SettingsStore.java`（仅注释）、`README.md`、`PROGRESS.md`。

> **EdgeOne 静态后台挂载修复（2026-12-30，本地提交不 push）**：`/api/health` 返回 200 说明入口与后端已正常加载；`/admin/`、`/admin`、`/admin/index.html` 返回 FastAPI `{"detail":"Not Found"}` 的原因是 EdgeOne Python 函数产物只可靠复制 `cloud-functions/` 内 `.py` 辅助模块，构建产物中的 `backend/app/static` 缺少非 `.py` 静态文件（或为空目录），导致 `StaticFiles` 没有 `index.html` / `app.js` / `styles.css`。修复：`scripts/sync_edgeone_backend.py` 同步镜像时额外把 `backend/app/static` 全部文件 zlib 压缩 + base64 编码生成纯 Python 辅助模块 `cloud-functions/vendor/edgeone_static_bundle.py`（约 95KB；`--check` 同时校验镜像与静态兜底模块内容一致）；`cloud-functions/[[default]].py` 的 `_ensure_static_dir()` 改为检查 `index.html` / `app.js` / `styles.css` / `cover-placeholder.svg` 是否真实存在（不再仅判断目录存在），依次查找包内 `backend/app/static`、候选根目录，若都没有则从 `vendor/edgeone_static_bundle.py` 解码到系统临时目录 `<tmp>/yes-edgeone-static-*`（进程退出 atexit 清理）并覆盖 `_backend_main.STATIC_DIR`，随后再由 `configure_app` 挂载 `/admin`；启动日志新增 `static_dir_source=package_default|package_fallback|python_bundle|missing`、`static_bundle_found=true ... materialized=true files=4` 等。另在 `backend/app/main.py`（及镜像）`configure_app` 的 `/admin` mount 前新增显式 `GET /admin` → 307 相对 `Location: /admin/`（避免反向代理 / 云函数下 StaticFiles 自动生成错误绝对主机地址），`/admin/` 与 `/admin/index.html`、`app.js`、`styles.css`、`cover-placeholder.svg` 由 StaticFiles 正常提供。本地验证：正常本地 `/admin` 307 → `/admin/` 200、`/admin/index.html` 200、JS/CSS/SVG 200；模拟 EdgeOne 删除函数包 `backend/app/static` 中全部非 `.py` 静态文件后，入口日志显示 `static_bundle_found=true ... materialized=true files=4`、`static_dir_source=python_bundle`，TestClient 访问 `/api/health` 200、`/admin` 307 `/admin/`、`/admin/` 与 `/admin/index.html`（28542 字节）、`/admin/app.js`（204341 字节）、`/admin/styles.css`（74135 字节）、`/admin/cover-placeholder.svg`（1153 字节）均 200，输出 `STATIC_FALLBACK_SERVED_OK` / 自动化测试通过；`backend` 全量 **160 passed, 53 warnings**（原 159 + 静态兜底 1 项）；`scripts/sync_edgeone_backend.py --check` 通过（47 个镜像文件 + 静态 bundle 同步）；`node --check` 通过。提交：`fix(edgeone): bundle admin static assets as python fallback`（本地不 push，提交号见汇报）。

> **EdgeOne 依赖修复第二轮（2026-12-30，本地提交不 push）**：已确认本地 `HEAD` 与 `origin/main` 均为 `9ea1031`（推送成功）；线上仍报 `No module named 'botocore.docs'`。根因判断：EdgeOne 构建器仍会裁剪/不恢复安装包及 vendor 中名为 `docs` 的目录，且入口在 fallback 失败时因 `object_storage.py` 顶层 `import boto3` 导致整个 Web 函数无法加载。本次同时实施方向 A + B：**方向 A**：`cloud-functions/vendor/botocore_extra/docs` 与 `vendor/boto3_extra/docs` 改名为 `runtime_docs`（cloud-functions/vendor 下不再有任何名为 `docs` 的目录；内容仍为 botocore 1.35.99 的 16 个运行时 docs 模块与 boto3 1.35.99 的 13 个 docs 模块，`includeFiles` 仍包含 `cloud-functions/vendor/**`）；重写 `cloud-functions/[[default]].py` 启动流程，`_ensure_optional_dependency_docs()` 在任何 `fastapi` / 后端 / boto3 导入之前最先执行（早于 `from fastapi import FastAPI`），定位 `vendor/*_extra/runtime_docs` 并临时复制到系统临时目录 `<tmp>/<pkg>/docs`（`tempfile.mkdtemp("yes-edgeone-docs-")`，进程退出 atexit 清理；仅使用临时空间），随后把该临时搜索根注入 botocore/boto3 的模块 `__path__` 并预加载包，使 `botocore.docs`/`boto3.docs` 与 `boto3` 均可正常导入；入口打印 `[edgeone-bootstrap] starting dependency docs check`、`package=... installed_docs=... vendor_found=... vendor_path=... injected=... search_root=... mode=preload`、`backend_loaded=true`、`entry_ready=true` 启动日志便于线上排查。**方向 B**：`backend/app/services/object_storage.py`（及同步的 `cloud-functions/backend/app` 镜像）移除顶层 `import boto3` / `from botocore...`，改为 `_load_boto3_and_config()` / `_boto_error_types()` 懒加载，仅在真正访问 R2 客户端 / 错误类型时导入；缺少 boto3/botocore/docs 时 Web 入口、`/api/health`、`/admin/` 仍可正常加载，R2 操作会明确抛 `StorageError` 提示依赖缺失；同步更新 `scripts/sync_edgeone_backend.py` 检查（47 文件通过）。**验证**：本地安装并导入 `boto3 1.35.99 / botocore 1.35.99 / s3transfer 0.10.4` 正常；模拟 EdgeOne 产物测试（把 `cloud-functions` 铺平到函数根、删除函数包中所有名为 `docs` 的目录及 partial boto3/botocore 的 docs 目录）通过：入口日志显示 `installed_docs=missing vendor_found=true ... injected=true mode=preload`，`botocore.docs`/`boto3.docs` 成功导入，`/api/health` 路由与包内 `backend/app/static` 正常，输出 `NO_DOCS_DIRS_ANYWHERE_FALLBACK_OK`；新增无 boto3/botocore 环境懒加载测试 `LAZY_BOTO_OK`；`pytest` 后端全量 **159 passed, 53 warnings**；`node --check` 通过。仍不 push，等待验证后推送。提交信息：`fix(edgeone): materialize runtime docs and lazy-load boto3`（提交号见汇报）。

> **EdgeOne 云函数依赖修复（2026-12-30，本地提交不 push）**：部署日志 `No module named 'botocore.docs'` 表明 boto3/botocore 依赖在 EdgeOne 构建产物中被裁剪。修复：`cloud-functions/requirements.txt` 与 `backend/requirements.txt` 固定 `boto3==1.35.99`、`botocore==1.35.99`（boto3 直接依赖 botocore 版本一致），并把 `s3transfer==0.10.4`、`python-dateutil==2.9.0.post0`（本地 requirements 同步，`six==1.17.0`）对齐兼容版本；`edgeone.json` 的 `python.includeFiles` 改为 `backend/app/**`、`cloud-functions/backend/app/**`（后端源码部署镜像）与 `cloud-functions/vendor/**`（docs 运行库兜底）；`cloud-functions/[[default]].py` 在加载后端前执行 `_ensure_optional_dependency_docs()`：若安装的 botocore/boto3 缺少 `docs` 子包，则把随函数打包的 `cloud-functions/vendor/botocore_extra/docs`（botocore 1.35.99 全部运行时 docs 16 文件，排除仅 Sphinx 用的 translator.py）或 `cloud-functions/vendor/boto3_extra/docs`（boto3 1.35.99 全部 docs 13 文件）预加载并挂到对应包 `__path__`，不会覆盖完整 boto3/botocore；入口仍直接定义 `app = FastAPI(...)`（全仓唯一入口字面标记）并兼容函数根 / cloud-functions / 扁平目录布局。本地已把 venv 降级并验证 `boto3 1.35.99 / botocore 1.35.99 / s3transfer 0.10.4` 导入正常（`botocore.docs`、`boto3.docs` 均可导入）；模拟 EdgeOne 产物的子进程测试（复制 `cloud-functions` 铺平到函数根、构造缺少 docs 的 partial botocore/boto3）成功加载入口并注册 `/api/health` 路由（`FALLBACK_OK`）。后端全量 **158 passed, 53 warnings**（原 157 + 新增 pins/vendor 测试 1 项）；`scripts/sync_edgeone_backend.py --check` 通过（47 个镜像文件）；后端部署镜像 `cloud-functions/backend/app` 保持不变，仅入口/配置/依赖/兜底 vendor 更新。提交：`fix(edgeone): pin boto3 1.35.99 and bundle docs fallback`（本地不 push，提交号见最终汇报）。

> **最新收尾修改（2026-12-30，本地提交不 push）**：**账号永久删除（硬删除）** + **API Key 永久删除** + **关闭开发测试登录前确保真实管理员可登录**。账号：保留原有软删除 / 恢复；新增 `DELETE /api/admin/users/{user_id}/permanent`（仅管理员；强二次确认 `confirm=true` + `acknowledge_immediate=true` + `confirm_text` 匹配用户名 / Minecraft 名 / ID；前端勾选“我确认永久删除，不可恢复”）；活跃行与已软删除行均有「永久删除」与恢复（仅已删除行）。保护：不能硬删除最后一个活跃管理员（409 `last_admin`）；作者 / 任意账号仍有未处理模型或因 `models.author_id ON DELETE RESTRICT` 审计外键保留的历史模型行时 409 `author_has_models` 提示先转移作者（不报外键 500、不删模型审计）；管理员可删除自己但仅当还有其他活跃管理员，前端额外红色警告并在成功后清除登录态 / 退出。硬删除同事务物理删除 client_tokens、notifications（user_id 匹配，或 user_id 为空且 player_uuid 匹配）、oauth_login_codes，`authorizations.user_id` 置 NULL 且按 player_uuid 保留（同 UUID 新账号可继承残留授权，先在「已授权模型」或模型授权管理撤销可取消；文档已说明）；物理删除 users 行释放用户名 / UUID / 显示名，同 UUID 可重新注册；SQLite users 表 `AUTOINCREMENT` / PostgreSQL 序列不复用 user id，旧 JWT 与旧客户端令牌均失效；不删模型文件 / 其他账号。API Key：新增 `DELETE /api/admin/api-keys/{key_id}`（仅管理员；强二次确认 confirm + immediate + 名称 / 前缀 / ID）；启用中或已禁用均可物理删除（204 空响应），列表移除，后续受 API Key 保护接口 401；前端每行新增「删除」+ 明确不可恢复 / 立即失效二次确认。**真实管理员 / 关闭测试登录**：`BOOTSTRAP_ADMIN_MINECRAFT_UUID` 除首次创建外，OAuth 登录成功时把同 UUID 已存在、已验证、未删除、非 disabled 账号（含 active player）提升为 admin / active，保留同一 user_id 且不重复建号；应用启动对已存在 active 已验证的同 UUID 账号执行自愈提升（不创建 / 不恢复 disabled / deleted / pending）；新增安全一次性修复 CLI `python -m app.cli promote-admin --minecraft-uuid <uuid>` 与 `scripts/promote_admin.py`（只提升已验证、未删除、active 现有账号；幂等；非 active / 不存在安全拒绝；线上优先 `DATABASE_URL_UNPOOLED` + NullPool；不打印连接串 / 密钥）。本地 ignored `backend/.env` 已置 `DEV_TEST_LOGIN_ENABLED=false`、`SEED_TEST_ACCOUNTS=false`、`BOOTSTRAP_ADMIN_MINECRAFT_UUID=f6bf60f6-3856-4afd-a8e4-1249e8210bb2`；不删测试账号数据 / 开关代码，OAuth 配置（enabled / Client ID / Tenant / Redirect URI `http://127.0.0.1:8000/api/auth/microsoft/callback`）保留；本地 SQLite 实际数据活跃已验证账号 `id=8 username=ambiel_f6bf60 / minecraft_name=Ambiel / display_name=Ambiel / UUID f6bf60f6-3856-4afd-a8e4-1249e8210bb2 / role=admin / status=active`，`scripts/promote_admin.py` 实跑确认已是管理员；旧软删除 ambiel 墓碑保留。生产模式登录页自动化确认：`/api/auth/dev-login/options` enabled=false/accounts=[]，密码 / 开发快捷 / 模拟微软 / dev-test 管理接口全部 403；`#dev-login-area` 隐藏且按钮清空、无用户名密码表单，仅 `#oauth-login-area` / `#microsoft-login-btn` Microsoft 登录。文档 README 第 28 节 / SPEC 第 21 节 / 本节写清真实 OAuth 验收清单（`DEV_TEST_LOGIN_ENABLED=false`、`SEED_TEST_ACCOUNTS=false`、OAuth 启用且 Redirect URI 与 Azure 一致、部署环境变量设置 bootstrap UUID + 重启或运行 promote_admin.py、清除旧 token 后只显示 Microsoft 登录、登录后 `/api/auth/me` role=admin 且 `/api/admin/settings` 200）。测试：新增 `tests/test_account_and_api_key_hard_delete.py` 8 项 + `test_identity_profile_oauth.py` 既有活跃 player OAuth 提升 1 项；后端全量 **157 passed, 52 warnings**（原 148 项全部保留通过 + 9 项）；`node --check backend/app/static/app.js` 通过；`client-mod/` / `server-mod/` 未改动，Gradle 既有测试任务正常无回归。提交（本地不 push）：`stage3c: hard-delete accounts and API keys with verified admin bootstrap`（提交号见最终汇报；如后续整理提交信息差异以 git log 为准）。
> **最新部署适配（2026-12-30，本地提交不 push）**：后端增量适配 **EdgeOne Pages 云函数 + Neon PostgreSQL + Cloudflare R2**，保留阶段一 / 二 / 三全部功能与测试。**入口**：唯一 FastAPI 云函数入口 `cloud-functions/[[default]].py`（根级 catch-all 保留 `/api/*`、`/admin` 路径；全仓仅此文件包含平台扫描字面标记；`backend/app/main.py` 改为 `configure_app` / `create_app` 装配函数，不再包含该标记）；`cloud-functions/requirements.txt` 为 EdgeOne Python 3.10 兼容锁定（fastapi 0.162.5 / starlette 1.7.0 / pydantic 2.14.4 / pydantic-settings 2.15.0 / SQLAlchemy 2.0.59 / psycopg 3.3.11 + psycopg-binary / boto3 1.45.10 / botocore / uvicorn 0.54.0 等）；`edgeone.json` 设 `outputDirectory=public`、`maxDuration=120`、`includeFiles` 打包 `backend/app` 源码与静态资源；仓库根 `main.py` 仅 re-export `backend.app.main:app` 供本地 `uvicorn main:app --reload`（SQLite + 本地 storage），不含入口标记。**数据库**：`Settings.database_url` 读取 `DATABASE_URL`，未设置/空回退 `backend/data/yes.db` SQLite；`normalize_database_url` 把 `postgres://`、`postgresql://`、`postgresql+asyncpg://` 等统一为 `postgresql+psycopg://`（保留账号密码查询参数）；`DATABASE_URL_UNPOOLED` 优先用于 `python -m app.cli migrate-db` / `backend/scripts/migrate_db.py`，未设置时回退 `DATABASE_URL`；`build_engine(..., migration=True)` 用 NullPool 一次性连接，应用 PG 引擎 `pool_pre_ping=True` + 小连接池（默认 pool_size=2 / max_overflow=3 / recycle=300s / timeout=10s / connect_timeout=10s，可由环境变量覆盖）；启动时 SQLite 自动 `init_database` 保持本地体验，PostgreSQL/Neon 不通过 pooled 连接做 DDL，只执行连通性查询并依赖已执行迁移。**对象存储**：`app/services/object_storage.py` 抽象 `StorageBackend`（`LocalObjectStorage` 默认沿用本地 storage_root 原子落盘 / 存储迁移 / 服主文件区分；`R2ObjectStorage` 使用 boto3 `endpoint_url=R2_ENDPOINT`、`region_name="auto"`、环境变量凭据、私有桶，模型/封面流式暂存校验 YSGP 头/大小/封面头后 `upload_fileobj`，数据库 `local_path` / `cover_image_path` 仅保存 `models/<随机id>.ysm` / `covers/<随机id>.<ext>` 对象 key；普通下载 / 封面 / 旧版本 / 客户端受控下载返回 307 短时预签名 URL（client-mod 已支持跟随重定向并剥离跨域凭据）；Forge 服务端模组 `/api/server/models/{id}/download` 因 `Redirect.NEVER` 保持 200 受控代理流原始字节 + `X-Content-SHA256`；删除 / 版本保留 / 生命周期清理均走对象存储删除；R2 只存平台管理文件，外链模型仍只存 URL；全部 R2_* 留空回退本地，部分配置启动失败不静默回退；R2 模式启动不创建本地 storage 目录，后台 storage_root 只读展示、拒绝保存/迁移；`R2_PRESIGN_TTL_SECONDS` 默认 300 可调 30..3600）。**CORS**：`CORS_ALLOW_ORIGINS` 逗号分隔，默认留空不启用（EdgeOne 同域部署即可）；配置后仅允许白名单 Origin、GET/POST/PUT/PATCH/DELETE/OPTIONS、Authorization/Content-Type/X-API-Key/X-Minecraft-UUID 等头，不使用 Cookie 凭据。**测试**：后端全量 **148 passed, 46 warnings**（原 139 全保留 + `tests/test_deployment_adaptation.py` 9 项：DATABASE_URL/SQLite 回退/Neon 规范化/迁移 URL、Neon 池参数与 NullPool、migrate-db CLI 脱敏、R2 路由上传/封面/预签名下载/客户端令牌 307/服务端 lookup+代理流 200/删除清理、R2 流式校验与真实 boto3 离线预签名生成、本地回退、部分配置启动失败、CORS、全仓唯一入口与云函数路由；全部 SQLite 回退模式通过）；`node --check backend/app/static/app.js` 通过；`client-mod/` 与 `server-mod/` 未改动（保留既有构建与测试基线）。文档：`README.md` 顶部状态 + 第 27 节部署手册、`PROGRESS.md` 本节、`backend/.env.example` 环境变量占位说明。不提交 `.env` / 密钥 / 数据库 / 上传文件；未 push。详细部署步骤、环境变量清单、本地 vs 线上差异与部署后手动验收见 README 第 27 节。
> 最新快照：2026-12-30。当前分支 `main`，GitHub 仓库 <https://github.com/Inaba-Am/ysm-model-platform>；阶段一、二已完成并已推送到 `main`（阶段二最终提交 `07ad10e`）。**顶部状态：阶段一、二完成；原阶段三客户端广播取消 / 降级；新阶段三 Paper/Spigot 1.20.1 服务端插件最小实现已完成（`server-plugin/` 0.3.0，本轮本地提交、不 push）**。本轮阶段三范围：后端 lookup 可选 `include=version` 最小增量 + `server-plugin/` 查询 / 提示 / 管理员命令 + 测试 / 构建 / 文档；**可选自有客户端 payload 本阶段不实现**（`trigger-client-sync` 默认 false 的未实现占位，置 true 仅警告忽略），**`client-mod/` 零改动**，不发送任何 YSM 协议 / 频道 / payload，不自动执行任何外部命令（模板默认空），不做客户端广播，不新增商业化。最终验证：后端 **128 passed**（46 warnings；原 125 + 新 3）；`client-mod` 构建 **BUILD SUCCESSFUL**、JUnit 强制重跑 **51 passed + 1 skipped**（52 项，真实后端 E2E 默认跳过），产物 `client-mod/build/libs/ysm-client-0.2.0.jar`；`server-plugin` 构建 **BUILD SUCCESSFUL**、JUnit **42 passed**（0 failed / 0 skipped），产物 `server-plugin/build/libs/ysm-platform-server-0.3.0.jar`；真实 Paper 1.20.1 build 196（Java 17.0.8）临时冒烟通过（默认空配置、真实后端 API Key 探测 HTTP 200 88 ms、后端停止降级、`online-mode=false` 停用、日志无 API Key 明文）；无本机路径入库；`.gitignore` 排除 `server-plugin/build/`、`.gradle/`、`target/`、`run/`。**仍待人工验收**：真实正版图形客户端进服聊天提示、Spigot 1.20.1 实机、真实 Forge 47.3.0 + YSM 客户端（本阶段无 payload）、真实 Microsoft OAuth 与阶段二客户端图形验收；详见 `README.md` 第 21.4 节、`STAGE3_RESEARCH.md`、`server-plugin/README.md`。

> **最新修复（2026-12-30 后续，本地提交不 push）**：软删除账号不再占用 Minecraft UUID——`users` 的 UUID 唯一约束从 `uq_users_verified_minecraft_uuid ... WHERE minecraft_verified_at IS NOT NULL` 改为部分唯一索引 **`uq_users_minecraft_uuid_active(minecraft_uuid) WHERE deleted_at IS NULL`**（SQLite/PostgreSQL）；OAuth / 本地模拟登录不再被已删除墓碑拦截，历史未验证同 UUID 手填账号释放占用；`dev-test-accounts` 冲突检查忽略已删除账号；新增管理员 `POST /api/admin/users/{id}/restore` 与用户管理页「恢复账号」；**本机实际 `backend/data/yes.db` 已迁移并恢复被误删账号 `id=8 ambiel_f6bf60` 为 active**（原 UUID `f6bf60f6-3856-4afd-a8e4-1249e8210bb2`、验证时间、active 令牌与授权保留；修改前备份到被忽略的 `backend/.test_runs/yes.db.pre-uuid-fix-*.bak`）。后端全量 **138 passed, 46 warnings**（原 128 + 新 10），`node --check backend/app/static/app.js` 通过；详见下方最新更新、`README.md` 第 22 节、`SPEC.md` 第 16 节。

> **最新路线纠正（2026-12-30，仅文档 + 调研，未 push）**：**取消 Paper/Spigot 插件路线**——上一轮已提交的 `server-plugin/` 0.3.0（提交 `fd7b309`）标记**已废弃**，仅保留为历史快照，不再继续写代码 / 构建 / 发布 / 使用；实施前 `git status` 干净、**没有未提交的 Paper 插件文件**，本轮遵守“只做路线文档 + 调研文档”，未删除已提交的 `server-plugin/`、未回退后端 `include=version`、未修改 `backend/` / `client-mod/` 源码。**阶段三改为：Forge 1.20.1 服务端 + YSM 2.6.5 模组 + 本平台 Forge 服务端模组 / 兼容层，先调研、尚未实现**（建议后续独立 `server-mod/`，modId `ysm_platform_server`）。安全模型“**防小人不防君子**”：不做 DRM / 强控；平台按正版 UUID 查授权、客户端凭客户端令牌下载并落盘提示，模型到服务端 / 本地后的复制分发修改平台不负责；平台 API 权限（lookup 必须 `X-API-Key`、非公开模型不通过公开接口泄露、客户端令牌 UUID 校验）保留。边界：只面向正版在线 Forge 服；不研究 / 不伪造 / 不发送 YSM 网络数据包 / 频道 / payload；同服可见性依赖 YSM 原生机制；**不自动执行 `/ysm` 指令**（默认不执行，除非后续确认安全且由服主显式配置）；不自动切模；不做客户端广播；不做支付 / 订单 / 抽成。调研已重写进 `STAGE3_RESEARCH.md`；文档同步 `README.md`（第 23 节 + 旧第 21 节废弃）、`SPEC.md`（第 17 节 + 旧第 15 节废弃）、`server-plugin/README.md`（废弃标记）。既有后端 **138 passed, 46 warnings**、客户端 **51 passed + 1 skipped** 基线保持；本轮仅文档，无代码 / 数据变更。

> **最新进展（2026-12-30，Phase 3A 已完成，本地提交不 push）**：已按确认答复执行——清理提交 `28b2a66` 物理删除废弃的 `server-plugin/`（`git rm -r`，含构建产物）并回退仅由 Paper 手工插件使用的后端 `include=version` 增量与测试；新增 `server-mod/`（modId `ysm_platform_server` 0.1.0，Forge 1.20.1-47.3.0 基线，JDK17，ForgeGradle 6.0.54 / Gradle 8.8），Phase 3A MVP 已实现：仅专用服务器、正版在线守卫、进服 `ServerPlayer#getUUID()` 异步 lookup / TTL 缓存 / 失败短缓存 / 并发去重 / 限流 / 失败降级、可选仅提示在线 OP、`/ysmplatform lookup|status|reload`（OP≥2），配置 `config/ysm_platform_server.toml` 默认安全且 Key 不打印；**不做服务端模型下载 / 不执行 `/ysm` / 不改 `client-mod/` / 不开通道 / 不伪造 YSM 协议 / 不做 DRM**；`client-mod/` 与阶段一/二全部保留。最终验证：后端 **135 passed, 46 warnings**（回退 Paper 增量测试 3 后）；`client-mod` **51 passed + 1 skipped**（BUILD SUCCESSFUL，未改）；`server-mod` clean build **BUILD SUCCESSFUL**、JUnit **39 passed**；真实 Forge 1.20.1-47.3.0 专用服务器 `gradlew runServer` 冒烟 + RCON `/ysmplatform status` / `reload` / `lookup Steve`（离线）/ `stop` 正常；产物 `server-mod/build/libs/ysm-platform-server-mod-0.1.0.jar`。详见下方更新、`README.md` 第 24 节、`SPEC.md` 第 18 节、`server-mod/README.md`、重写的 `STAGE3_RESEARCH.md`。仍待手动验收：真实正版玩家进服 + 真实后端 API Key 探测 / 在线玩家 lookup、Forge 47.4.x（可选）、YSM 2.6.5 原生同步与 issue #444（待真实多客户端环境，不阻塞 Phase 3A）、真实 Microsoft OAuth / 阶段二图形客户端验收。

> **最新进展（2026-12-30，Phase 3B 已完成，本地提交不 push）**：用户纠正 Phase 3A 只查询不够，Phase 3B 已实现**服务端模组自动下载 / 校验 / 原子放置授权模型到 YSM `auth/ysm-platform/`，自动以服务端控制台权限调用 YSM 2.6.5 原生 `ysm auth <在线玩家名> add|remove "<YSM模型ID>"` 与批量合并 `ysm model reload`**；后端新增仅 API Key 的 `/api/server/lookup/{uuid}`（完整元数据：id/name/version/source_type/file_size/sha256_hash/download_url/requires_api_key；私有模型对已授权 UUID 可用）与 `/api/server/models/{id}/download?player_uuid={uuid}` 受控下载（二次校验授权；外链只在受保护 lookup 返回原始 URL 且 `requires_api_key=false`）。`server-mod/` 版本 **0.2.0**：新增 `auto_download_models / auto_auth_enabled / auto_reload_enabled`（默认开启）、`keep_unreferenced_models=false`、`download_timeout_seconds / max_model_size_mb / reload_debounce_ms / reload_timeout_seconds`；平台清单 `config/ysm_platform_server_manifest.json`；更新自动替换刷新；撤销 / 删除只 remove 平台记录授权并在无引用时清理平台文件（可保留），绝不 `all`/`clear`、绝不覆盖 / 删除服主手动文件或授权；管理员命令 `/ysmplatform lookup|sync|rescan|status|reload`（OP≥2）；`client-mod/` 保持不变；不伪造 YSM 协议 / 数据包、不注册自定义频道、不引用 YSM 内部类、不做 DRM / 支付。实际 YSM 2.6.5 调研：服务端递归扫描 `auth/`，`.ysm` 模型 ID 为相对路径含扩展名（`ysm-platform/platform-3.ysm`），含 `/` 必须加引号；auth targets 是玩家名不是 UUID；`ysm model reload` 控制台可用且异步约 1s，完成消息写服务器日志而非发起命令 source → 实现用 Log4j appender 观察真实完成后再授权。验证：后端 **139 passed, 46 warnings**（135 + Phase3B 4）；服务端模组 clean build **BUILD SUCCESSFUL**、JUnit **64 passed**（配置 7 / lookup 14 / 下载 4 / 清单 3 / 同步 14 / 管理员命令 11 / 运行时 11）；`client-mod` 强制重跑 **51 passed + 1 skipped**（未改）；真实 Forge 1.20.1-47.3.0 正式 Installer 专服 + 实际 YSM 2.6.5 jar 临时冒烟：真实 `.ysm` 放 `auth/ysm-platform/` 后 YSM 缓存 26→27，RCON 验证重载命令异步约 1s 完成与引号语法，Phase 3B `status` 显示 YSM 2.6.5 / 开关 / 管理清单，`rescan` 删除无引用平台模型触发一次真实重载并成功捕获完成（缓存回到 26、重载中 false），`reload` 正常；产物 `server-mod/build/libs/ysm-platform-server-mod-0.2.0.jar`（约 126 KB）。真实正版玩家进服自动下载 / auth / 多客户端可见性 / issue #444 仍需按 `server-mod/README.md` 第 8 节手动验收。提交信息：`stage3b: server auto model download + ysm auth/reload`。详见本节、`README.md` 第 25 节、`SPEC.md` 第 19 节、`server-mod/README.md`、更新后的 `STAGE3_RESEARCH.md`。

> **最新进展（2026-12-30，Phase 3C 已完成，本地提交不 push）**：在既有模块上增量实现**无人授权平台管理模型宽限期自动清理**，保留 Phase 3A / 3B 的查询 / 自动下载校验 / 原生 `ysm auth` / 合并 reload / 更新替换。服务端清单 `config/ysm_platform_server_manifest.json` 新增已知引用（`knownAuthorizations` 最新授权观察 + 每个平台模型的 `knownReferencingPlayerUuids`）、下载时间 `downloadedAtMillis`、`cleanupState` / `zeroReferencedAtMillis` / `cleanupDueAtMillis` / `cleanupCanceledAtMillis`；旧 Phase 3B 清单加载自动迁移一次 grants→known references。引用更新时机：自动进服 lookup 成功、手动 sync、管理员 lookup 成功、进服 / 退出在线状态并触发检查；退出不移除已知授权引用；宽限期内恢复引用取消 pending；引用归零**不立即删**改记 `pending_cleanup`。到期清理再次确认引用为 0 / 清单路径合法（仅 `auth/ysm-platform/platform-<数字>.ysm`）/ 平台 YSM auth 残留已由在线玩家真实 `ysm auth <玩家名> remove "<ysmId>"` 清除（离线残留延后到玩家上线 / 下次检查）；删除平台清单内副本并移除清单、失败保留 pending 重试；同一检查多个到期模型最终只合并一次 `ysm model reload`（stop 清理跳过 reload）；只操作平台清单，不删服主文件 / 手动授权 / 客户端 / 后端源文件；不修改 `.ysm`、不碰 `<free>` / `<hash>`；不做客户端广播 / 协议伪造。新增配置默认：`auto_cleanup_enabled=true`、`cleanup_grace_days=3`（0..3650，支持小数如 0.001 天≈86.4 秒测试）、`cleanup_check_interval_hours=6`（0.0001..168，支持小数）、`cleanup_on_server_stop=false`；保留 `keep_unreferenced_models=true` 永久保留覆盖；触发：进服 / 退出、定时、`/ysmplatform cleanup run`、可选 stop；命令新增 `/ysmplatform cleanup status|run|cancel <model>`，`rescan` 不再立即删除无引用平台文件而是入队 pending；`status / reload` 补充清理配置；`client-mod/` 未改，后端仅登录页 / 描述过时阶段文案改通用（无 API 逻辑变更）。版本 **server-mod 0.3.0**。验证：`server-mod` 构建 **BUILD SUCCESSFUL**、JUnit **77 passed**（Phase 3B 64 项保留并适配 + 13 项 Phase 3C 新增 / 扩展；配置 8 / lookup 14 / 下载 4 / 清单 4 / 同步清理 22 / 管理员命令 14 / 运行时 12；0 failed / 0 skipped），产物 `server-mod/build/libs/ysm-platform-server-mod-0.3.0.jar`（152,252 字节）；后端全量 **139 passed, 46 warnings**；`client-mod` 强制重跑 **51 passed + 1 skipped**；`node --check` 通过。真实 Forge 1.20.1-47.3.0 正式 Installer 专服 + 实际 YSM 2.6.5 jar（临时目录已清理）：0.3.0 加载并补齐清理配置键；预置真实待清理已过期模型 → `/ysmplatform cleanup status` 显示待清理 / 剩余宽限期 / 已知引用 0 / 时间；`cleanup run` 删除平台模型文件、清单清空、真实 YSM reload 约 0.67s 完成被 Log4j 捕获、报告 `success=true cleanedModels=1 removedFiles=1 errors=0 reloadRequested=true`，YSM `cache/server` 回到 26；`status` / `reload` / `cleanup status` 正常，无 Key 泄露。顺带确认：`server-plugin/` 无残留；全仓无修改 `<free>` / `<hash>` 代码；登录页 / FastAPI 描述 / 静态注释过时阶段一文案已改通用；`.gitignore` 忽略数据库 / storage / uploads / `.env` / Gradle 缓存 / run 等，无本机 JDK 路径入库。真实正版玩家进服授权撤销 → 自动引用归零 → 宽限期 → 清理残留 auth / 多客户端可见性仍按文档手动验收。提交信息：`stage3c: grace-period cleanup for unreferenced platform-managed server models`。详见 `README.md` 第 26 节、`SPEC.md` 第 20 节、`STAGE3_RESEARCH.md` 第 10 节、`server-mod/README.md`。

## 最新更新：阶段三 Phase 3C 完成 — 无人授权平台管理模型宽限期自动清理（2026-12-30，本地提交不 push）

- **服务端清单 / 引用**：`PlatformManifest` 扩展 `knownAuthorizations`（最新成功 lookup 观察到的授权平台模型 ID）、`ManagedModel.knownReferencingPlayerUuids`、`downloadedAtMillis`、`cleanupState(active|pending_cleanup)`、`zeroReferencedAtMillis`、`cleanupDueAtMillis`、`cleanupCanceledAtMillis`；`ManifestStore` 通过 JSON 是否含 `knownAuthorizations` 识别旧 Phase 3B 清单并一次性从旧 grants 迁移已知引用；旧零引用且未取消模型在启动 / 配置重载时入 pending。`recordObservedAuthorizations` 有授权加入引用 / 取消待清理并清除 cancel 固定；无授权移除引用；引用归零且未 pending / 未取消固定 / 未 keep → 标 pending 记 zero / due；新模型从已有 knownAuthorizations seed 引用；平台 YSM grant 残留不复活引用。明确限制：只追踪本服来过 / 成功查询过的玩家，“0 引用 / 无人授权”不代表全站注册用户。
- **清理执行 `ModelSyncService`**：新增 `observeAuthorizations` / `onPlayerPresence`（进服 / 退出） / `onConfigurationReloaded` / `onServerStopping` / `cleanupRun` / `cleanupCancel` / `cleanupStatus` 与周期定时；删除 Phase 3B 撤销 / rescan 立即清理逻辑，改 `pending_cleanup` 宽限期；`runCleanupInternal` 只处理到期 pending，清理前再次确认引用 0、路径合法、先移除在线玩家平台 YSM auth 残留（真实带引号 `ysm auth <玩家名> remove`，离线残留延后并日志 `deferred_offline_residual_auth`），再删除清单内平台副本 / 移除清单；删除失败 WARN + 保 pending / 清单 + `result=delete_failed` 重试；多个模型处理后合并一次 reload（真实日志观察 / 忙碌重试沿用）；`auto_reload_enabled=false` / YSM 未加载 / stop 降级；所有日志含模型 id / ysmId / path / zero时间 / due时间 / graceDays / 结果，不含 Key；不删服主文件 / 手动授权 / 客户端 / 后端源文件；不碰 `.ysm` 的 `<free>` / `<hash>` 标签。
- **配置 `ServerSettings` / `SettingsStore`**：新增 `auto_cleanup_enabled=true`、`cleanup_grace_days=3.0`（0..3650，TOML 数字 / 小数，毫秒换算 `round(days*86400000)`）、`cleanup_check_interval_hours=6.0`（0.0001..168，`max(100ms, round(hours*3600000))`）、`cleanup_on_server_stop=false`；保留 `keep_unreferenced_models=false`（true 永久保留）；注释 / 默认键补齐 / 非法值回退 / `toString` 脱敏；PlatformRuntime 摘要补充自动清理配置。
- **运行时 / 命令**：`PlatformRuntime.onPlayerJoin` 调 `onPlayerPresence(true)`；新增 `onPlayerLogout` 调 `onPlayerPresence(false)`，`YsmPlatformServerMod` 监听 `PlayerEvent.PlayerLoggedOutEvent`；`reload` 调 `onConfigurationReloaded` 重排定时器 / 重评零引用；`close` 先 `onServerStopping` 再 `close`；`observeAuthorizations`（管理员 lookup 成功调用 + syncPlayer 内部）更新已知引用；`requestCleanupRun/Cancel/Status` 委托。`AdminCommandHandler` 新增 `cleanupStatus/cleanupRun/cleanupCancel`，`status` 增加清理配置摘要与待清理数，版本 0.3.0；`BrigadierCommands` 注册 `/ysmplatform cleanup status|run|cancel <greedy model>`。`cleanup cancel` 支持数字 id / `platform-<id>.ysm` / 完整相对 / YSM ID，固定到新引用循环；`rescan` 改为只入队 pending 不直接删。
- **顺带修复 / 核查**：`server-plugin/` 无跟踪 / 未跟踪 / ignored 残留；源码 grep 无 `<free>` / `<hash>` 修改代码；`backend/app/static/index.html` 登录页 pill 改 `模型授权 · 正版验证 · Forge 服务端自动同步`、功能 04 改服务端自动同步说明、侧边栏状态改通用；`backend/app/main.py` FastAPI 描述与 `backend/app/static/app.js` 注释去掉阶段一过时文案；`.gitignore` 实际 `git check-ignore` 验证 DB / storage / uploads / `.env` / `.venv` / `.test_runs` / 客户端 / 服务端 Gradle 缓存 / build / run 等全部忽略；仓库无本机 JDK 路径 / 临时 Token 入库；`client-mod/` 零改动；后端无 API 业务逻辑 / schema / 路由改动，无源文件删除。
- **测试 / 构建 / 真实专服**：`server-mod` `mc_gradle clean` + `build` **BUILD SUCCESSFUL**、JUnit **77 passed**（配置 8、lookup 14、下载 4、清单 4、同步 / 清理 21、管理员命令 14、运行时 12；0 failed / 0 errors / 0 skipped），产物 `server-mod/build/libs/ysm-platform-server-mod-0.3.0.jar`（152,252 字节，reobf，mods.toml 0.3.0）；后端全量 **139 passed, 46 warnings**（仅过时文案修改后）；`client-mod` `cleanTest` + 强制 `test` **51 passed + 1 skipped**（未改，BUILD SUCCESSFUL）；`node --check backend/app/static/app.js` 通过。真实 Forge 1.20.1-47.3.0 正式 Installer 专服 + 实际 YSM 2.6.5 jar（ignored 临时目录已清理）：0.3.0 加载日志 / 旧默认配置自动补齐四清理键（`auto_cleanup_enabled = true`、`cleanup_grace_days = 3.0`、`cleanup_check_interval_hours = 6.0`、`cleanup_on_server_stop = false`）；预置真实 `.ysm`（2,495,016 字节，platform-3.ysm，清单 pending / 已过期 / knownRefs0）→ RCON `/ysmplatform cleanup status` 输出模型 #3 / ysmId / 路径 / 已知引用 0 / 剩余宽限期 0 秒 / 0 引用与到期 ISO 时间；`/ysmplatform cleanup run` → 日志 `平台管理模型自动清理成功 modelId=3 ysmId=ysm-platform/platform-3.ysm path=ysm-platform/platform-3.ysm knownRefs=0 zeroReferencedAt=... cleanupDueAt=... graceDays=3 fileExisted=true result=success` → `已请求 YSM 原生重载` → 实际 YSM `All models have been reloaded, use time: 669.016ms` 被 Log4j 捕获 → 报告 `success=true pendingChecked=1 cleanedModels=1 removedFiles=1 removedGrants=0 deferred=0 errors=0 reloadRequested=true message=YSM 模型已刷新`；随后 `/ysmplatform status` 显示 `ysm_platform_server 0.3.0`、YSM 2.6.5-forge+mc1.20.1、平台管理模型=0、待清理模型=0、重载中=false；`cleanup status` 显示当前没有待清理模型；清单 `{models:{},players:{},knownAuthorizations:{}}`、目标文件已删、YSM `cache/server` 回到 26；`/ysmplatform reload` 正常重读新配置；全程日志无 API Key。RCON 协议未保留 `cleanup run` 延迟最终回复的送达（服务端日志已记录完整报告），游戏内玩家聊天最终摘要待真实玩家验收。
- **仍需真实玩家手动验收**：真实正版玩家进服自动下载 / auth / 平台撤销后引用归零 → `cleanup status` 待清理 / 宽限期 → 恢复引用取消 / cancel 固定 → 到期在线残留 remove / 离线延后到上线 → 删除文件与 YSM 原生多客户端可见性；`/ysmplatform cleanup run` 游戏内最终聊天回复；真实服主手动 `auth/` / `custom/` 文件 + 手动 YSM 授权在清理后保持不变；Forge 47.4.x 可选。详细 10 步验收见 `README.md` 第 26.6 节 / `server-mod/README.md` 第 8 节。
- **文档 / 提交**：`README.md`（顶部 / 能力表 / 自动化结果 / 第 25 节历史说明 / 新增第 26 节）、`SPEC.md`（顶部 Phase 3C 状态 / 第 19 节历史说明 / 新增第 20 节）、`PROGRESS.md` 顶部与本节、`STAGE3_RESEARCH.md` 顶部 / 新增第 10 节、`server-mod/README.md` 更新 0.3.0 清理手册。提交信息：`stage3c: grace-period cleanup for unreferenced platform-managed server models`；不 push。

## 最新更新：阶段三 Phase 3B 完成 — 服务端自动下载模型 + 自动调用 YSM 原生授权与刷新（2026-12-30，本地提交不 push）

- **后端（最小增量）**：新增 `backend/app/routers/server.py`（`/api/server/lookup/{uuid}`、`/api/server/models/{id}/download?player_uuid={uuid}`，全部仅 `X-API-Key`），`main.py` 注册，`schemas.py` 新增 `ServerLookupModelOut` / `ServerLookupOut`；旧 `/api/users/lookup` 精确 `{uuid,models:[{id,name}]}` 契约、客户端令牌 / 网页 JWT 逻辑、阶段一 / 二功能均未改。lookup 只返回该 UUID 有效授权且模型可用的完整描述；私有模型对已授权 UUID 正常可用；上传模型返回相对站内受控地址 `requires_api_key=true`；外链模型仅在此受保护接口返回原始 `download_url` 且 `requires_api_key=false`（服务端模组直连外链不带 Key）；受控下载二次校验 API Key + 有效授权，无授权 / 过期 / 删除 / 不存在统一 404，外链 409，缺失本地文件 404 不泄露路径，成功附 `X-Content-SHA256` / `no-store`；日志不含 Key。新增 `backend/tests/test_stage3b_server_download.py` 4 项。
- **YSM 2.6.5 实际调研（写入 `STAGE3_RESEARCH.md` 第 9 节 + `server-mod/README.md` 第 5 节）**：官方 Modrinth `2.6.5-forge+mc1.20.1` jar（SHA-1 吻合）+ 官方 issue #444 / Wiki + 第三方源码镜像 OpenYSM-D（仅目录 / 命令 / 模型 ID 逻辑，不涉及网络包格式）+ **真实生产 Forge 1.20.1-47.3.0 专服 + 实际 YSM jar RCON 验证**。目录 `config/yes_steve_model/{builtin,custom,auth}` 递归扫描；只有 `auth/` 标记 isAuth；模型落盘 `auth/ysm-platform/platform-<平台id>.ysm`；YSM 模型 ID = 相对 auth 根目录路径含 `.ysm`（`ysm-platform/platform-3.ysm`，不含 `auth/` 前缀）；auth 命令 `ysm auth <在线玩家名/选择器> add|remove "<model_id>"`（权限 ≥2，控制台 4 可用；targets 是 `EntityArgument.players()` 在线玩家不是 UUID；`add` 检查 `serverModelInfo.containsKey`）；模型 ID 含 `/` 未加引号实际报 `Expected whitespace to end one argument`，加引号才语法通过（无玩家返回 No player was found）；`ysm model reload` 控制台可用、权限 ≥2、异步（返回 Starting... 约 1s 后日志输出 All models have been reloaded），完成消息写 `minecraft/MinecraftServer` 日志而非发起命令 source，忙碌输出 in progress；服务端模组绝不用 `all` / `clear`（会误改服主手动授权）。
- **服务端模组 0.2.0 实现**：`AuthorizedModel` 扩展制品元数据；`LookupService` 用 `/api/server/lookup/{uuid}` 严格解析；新增 `ModelDownloadService`（异步守护池；平台 URL 带 Key 且不跟随重定向；外链无 Key 且可跟随重定向；临时 `.part`；目标 `.ysm` / Content-Length / 声明大小 / 实际大小 / SHA-256 / YSGP v1-v3 头校验；失败清理临时文件、绝不触碰旧目标）、`YsmFileValidator`、`FileHashes`、`ModelSyncService` + `PlatformManifest` / `ManifestStore`（`config/ysm_platform_server_manifest.json` 原子写、损坏备份 `.corrupt-<ts>.bak`）、`ServerScheduler` / `SyncReport` / `ModelSyncStatus` / `ModelSyncHandler`、`ForgeServerScheduler`、`ForgeYsmCommandBridge`（`MinecraftServer#createCommandSourceStack().withSource(捕获 source)` 控制台级权限；重载时临时 Log4j root appender 观察 YSM 真实完成 / 失败日志并写入反馈供协调器轮询）、装配进 `YsmPlatformServerMod`；`PlatformRuntime` 挂接异步同步处理器；`AdminCommandHandler` / `BrigadierCommands` 新增 `sync <player>` / `rescan` 并扩展 `status` 显示 Phase 3B 开关 / YSM 版本 / 清单模型 / 授权记录 / 待刷新 / 重载中 / 活动中同步 / 最近错误；`reload` 仍为配置重载。
- **配置**：`ServerSettings` / `SettingsStore` 新增 `auto_download_models=true`、`auto_auth_enabled=true`、`auto_reload_enabled=true`、`keep_unreferenced_models=false`、`download_timeout_seconds=60`、`max_model_size_mb=100`、`reload_debounce_ms=1000`、`reload_timeout_seconds=30`（旧 TOML 自动补注释新键不覆盖已有值）；原 Phase 3A 配置保留；关键校验 / 脱敏不变；Key 不在日志 / 命令 / 状态 / 异常 / 清单。
- **同步数据流**：进服 lookup 成功（含空列表）或 `/ysmplatform sync <在线玩家>` → `ModelSyncService`：校验 YSM 已加载 / 在线守卫 / 元数据；每个模型比对清单 + 目标实际文件大小 / SHA-256 → 正确复用；缺失 / 不一致 / 作者更新 → `auto_download_models` 下异步下载校验 → 服务端线程再校验 + `ATOMIC_MOVE` 替换同路径、更新清单；同模型同版本 in-flight 合并只下载一次；临时失败保旧不授权不刷新；目标存在但不在清单（服主文件）拒绝覆盖不下载不授权；撤销该玩家不再拥有的平台模型（`remove`）→ 文件变化且自动刷新开启时请求一次合并 `ysm model reload` → 观察真实完成日志后 `add` 各就绪模型（带引号）；玩家中途离线 / 命令失败 / not exist 不记入清单；纯授权变化 / 清理后必要时合并刷新；无引用平台文件按 `keep_unreferenced_models` 清理且只删除清单记录的 `auth/ysm-platform/platform-<数字>.ysm`；不删服主文件 / 不 `all` / `clear`；`auto_auth_enabled=false` 不改 YSM 授权、不清理文件；`auto_reload_enabled=false` 不调用重载并明确提示需手动刷新。重载协调器按 debounce 合并多玩家 / 多模型；忙碌重试；失败 / 超时 / YSM 缺失明确日志 + 最近错误 + 降级不崩服、不误授权。
- **测试 / 构建 / 真实验证**：后端全量 **139 passed, 46 warnings**（59.13s）；`server-mod` clean build **BUILD SUCCESSFUL**、JUnit **64 passed**（`ServerSettingsTest` 7、`LookupServiceTest` 14、`ModelDownloadServiceTest` 4、`ManifestStoreTest` 3、`ModelSyncServiceTest` 14、`AdminCommandHandlerTest` 11、`PlatformRuntimeTest` 11；0 failed / 0 skipped），jar `server-mod/build/libs/ysm-platform-server-mod-0.2.0.jar`（约 126 KB，reobf，mods.toml 0.2.0）；`client-mod` 强制重跑 **51 passed + 1 skipped**、BUILD SUCCESSFUL（未改）；`node --check backend/app/static/app.js` 通过。真实 Forge 1.20.1-47.3.0 正式 Installer 专服 + 实际 YSM 2.6.5 jar（临时 ignored `server-mod/run/prod`，用后清理）：YSM + Phase 3B 正常加载；生成 YSM 目录与 `world/serverconfig/yes_steve_model-server.toml`；放真实 2,495,016 字节 `.ysm` 到 `auth/ysm-platform/platform-3.ysm` 后 YSM `cache/server` 26→27；RCON 验证 `ysm model reload` 控制台可用 / 约 1s 异步完成 / 未加引号 auth 报 trailing data / 加引号语法通过（无玩家返回 No player was found）；`/ysmplatform status` 显示 0.2.0 / YSM 已加载 2.6.5-forge+mc1.20.1 / 平台管理模型 1 / 开关均 true；`/ysmplatform rescan` 删除清单无引用平台模型 `platform-3.ysm`、更新清单空、触发一次真实重载、Log4j 捕获实际完成日志后报告 `success=true removedFiles=1 errors=0 reloadRequested=true message=YSM 模型已刷新`；状态随后平台管理模型 0 / 待刷新 0 / 重载中 false，YSM 缓存回 26；`/ysmplatform reload` 正常重读并补键；`sync Steve` 无在线玩家明确提示；日志无 Key。注：ForgeGradle dev `runServer`（official mappings）直接加载生产 YSM 会 Mixin refmap 失败，真实 YSM 验证须用正式 Forge Installer 专服。
- **仍需真实环境手动验收**：真实正版玩家图形客户端进服触发自动下载 / 自动 auth / 合并重载 / 在线 OP 摘要全链路（本机无在线正版玩家会话；RCON 手工验证命令语法与文件 / 重载集成，单元测试覆盖状态机）；游戏内 `/ysmplatform sync|rescan` 异步最终聊天回复；真实 YSM 2.6.5 多客户端原生同步 / auth 模型可选性 / issue #444；作者更新 / 撤销 / 删除在真实客户端的体验；Forge 47.4.x 可选。详细管理员命令与 9 步游戏内验收见 `server-mod/README.md` 第 4、8 节与 `README.md` 第 25.6 节。
- **文档 / 提交**：更新 `README.md`（顶部 / 能力表 / 自动化结果 / 新增第 25 节 / 第 24 节历史说明）、`SPEC.md`（顶部 / §1 / §5.7 新接口 / §8 / §9 / §18 历史说明 / 新增第 19 节）、`PROGRESS.md` 顶部与本节、`STAGE3_RESEARCH.md` 顶部 / §3 / §5 / §6 / 新增 Phase 3B 调研与验收第 9 节、`server-mod/README.md` 重写为 Phase 3B 手册。提交信息：`stage3b: server auto model download + ysm auth/reload`；不 push。

## 最新更新：阶段三 Phase 3A 完成 — 清理废弃 Paper 路线 + Forge 1.20.1 服务端模组 MVP（2026-12-30，本地提交不 push）

- **确认答复落实**：`server-plugin/` 物理删除（独立清理提交 `28b2a66`，不回写历史）；使用 `server-mod/`、modId `ysm_platform_server`；Forge 基线 47.3.0，47.4.x 仅兼容说明 / 可选验证不阻塞；MVP 仅 Phase 3A 查询 / 缓存 / 日志 / 管理员命令与状态；服务端模型下载、自动 `/ysm`、自有通道均不做；`client-mod/` 本阶段不改；没有多客户端 + 专服验收环境，YSM 原生同步与 issue #444 记为“待真实环境手动验收”，不阻塞 MVP。
- **清理提交 `28b2a66`（`chore: remove deprecated Paper plugin and revert lookup version increment`）**：`git rm -r server-plugin/` 删除 27 个跟踪文件并删除本地构建产物目录；`git checkout b35bfb5 -- backend/app/routers/users.py backend/app/schemas.py` 回退 `include=version` 增量；`git rm backend/tests/test_stage3_plugin_lookup.py` 删除仅测该增量的 3 项测试；`.gitignore` 移除旧插件 4 行条目。回退测试确认后端全量 **135 passed, 46 warnings**（原 138 − 3；阶段一 / 二与账号 UUID 修复 / 恢复全部保留）。后端 lookup 恢复精确 `{"uuid":"...","models":[{"id":1,"name":"..."}]}`，仅 `X-API-Key` 鉴权、401/422、有效授权 + 模型可用过滤、脱敏不变。
- **新增 `server-mod/`（Phase 3A 实现）**：
  - 构建：ForgeGradle 6.0.54 / Gradle 8.8 / JDK17 toolchain（foojay 0.7.0）/ official mappings 1.20.1 / Forge 1.20.1-47.3.0 / `reobfJar`；`server-mod/gradle.properties` 无本机 JDK 路径；`META-INF/mods.toml` modId `ysm_platform_server` version `0.1.0`、`displayTest="IGNORE_SERVER_VERSION"`、依赖 forge `[47,)` / minecraft `[1.20.1,1.21)`；`pack.mcmeta` pack_format 15；产物 `server-mod/build/libs/ysm-platform-server-mod-0.1.0.jar` 约 53 KB（不 shade 依赖）。
  - 仅专用服务器：`YsmPlatformServerMod` 构造检查 `FMLEnvironment.dist == Dist.DEDICATED_SERVER`；非专用（客户端 / 集成服务器）只日志说明并禁用一切功能；专用服注册 FORGE EVENT_BUS 监听 `ServerAboutToStartEvent` / `ServerStoppingEvent` / `RegisterCommandsEvent` / `PlayerEvent.PlayerLoggedInEvent`。`ForgeServerHost` 仅使用服务端 / 通用 Minecraft 类（`MinecraftServer#usesAuthentication/execute/getPlayerList`、`ServerPlayer#getUUID/getGameProfile/hasPermissions/sendSystemMessage`、`Component.literal`）；无任何客户端类 / YSM 类 / 网络频道。
  - 配置：`SettingsStore` 用 Forge 自带 NightConfig TOML 读写 `FMLPaths.CONFIGDIR/ysm_platform_server.toml`，首次生成带中文注释默认文件、缺失键追加不覆盖既有值、错误回退默认并产生不含 Key 值的配置提示；`ServerSettings` 字段 `api_base_url=""`、`api_key=""`、`lookup_timeout_seconds=3`、`cache_seconds=300`、`failure_cache_seconds=15`、`max_concurrent_requests=2`、`max_queued_requests=32`、`notify_ops=true`、`require_online_mode=true`；`toString` 的 `apiKey='***'`；非法 URL（非 http/https / userinfo / query / fragment）或含空白 / 控制字符的 Key 被拒绝并禁用远程查询；配置文件格式错误异常只带异常类名不回显内容。
  - 正版在线守卫：`PlatformRuntime.initialize/applySettings` 检查 `host.isOnlineMode()`（Forge `MinecraftServer#usesAuthentication()`）；`require_online_mode=true` 且离线时 WARN 明确 `online-mode=false` / `不支持离线 UUID，仅正版在线` / `已拒绝自动查询与管理员查询（不会伪造玩家 UUID）`，`onlineModeAccepted=false`：`onPlayerJoin` 不调用 lookup、`/ysmplatform lookup` 拒绝、`/ysmplatform status` 不探测；仅显式 `require_online_mode=false` 才允许离线测试并警告不推荐。
  - 进服 / HTTP / 缓存 / 降级：`PlayerLoggedInEvent` → `ServerPlayer#getUUID()`（服务端可信）与 `getGameProfile().getName()` → `PlatformRuntime.onPlayerJoin` → `LookupService.lookup(uuid,false)` 立即返回 `CompletableFuture`，守护线程池 JDK17 `HttpClient`（HTTP/1.1、`Redirect.NEVER`、超时 `lookup_timeout_seconds`）异步 `GET {api_base_url}/api/users/lookup/{uuid}`，头 `X-API-Key` / `Accept: application/json` / `User-Agent: ysm-platform-server-mod/0.1.0 (Forge 1.20.1)`；Gson 严格校验 `uuid` 等于请求、`models` 数组、正整数 id、非空名称（忽略额外字段），响应体上限 1 MiB；状态 SUCCESS/UNAUTHORIZED/HTTP_ERROR/TIMEOUT/UNREACHABLE/INVALID_RESPONSE/NOT_CONFIGURED/RATE_LIMITED/INTERRUPTED/SHUTDOWN。成功 TTL `cache_seconds`、可缓存失败短 TTL `failure_cache_seconds`、同 UUID inFlight 合并、固定线程池 + `ArrayBlockingQueue`（容量 0 `SynchronousQueue`）拒绝即 RATE_LIMITED 不缓存、`probe()` nil UUID 实时不缓存、`close()` 完成为 SHUTDOWN 清缓存 shutdownNow；统计 requests/successes/failures/cacheHits/deduplicated/rejected。失败只安全 WARN（不含 Key / 响应体），限流 / 回调异常同 UUID 60 秒日志节流；不踢人、不阻止进服、不发失败消息；成功回调经 `MinecraftServer#execute` 切回主线程，`notify_ops=true` 时仅向在线 OP（权限等级 ≥2）发一行 `[YSM 平台] 玩家 <名>（<uuid>）进服查询成功：已授权 N 个模型：...`（清理 `§` / 控制字符、最多展示 8 个、0 个提示当前没有已授权模型），普通玩家 / 非 OP 不收、不广播；`notify_ops=false` 静默。
  - 管理员命令：`BrigadierCommands` 注册 `/ysmplatform`（`.requires(source.hasPermission(2))`），子命令 `lookup <player>`（`StringArgumentType.word`）/ `status` / `reload`；`AdminCommandHandler` 再做权限检查（无权限拒绝且零操作）。`lookup`：离线守卫拒绝 / 玩家不在线 / 后端未启用提示；否则强制刷新异步查询，主线程只回复执行者（`sendSuccess(..., false)`）玩家名 / UUID / 耗时 / 模型 `#id 名称`；空 / 失败安全提示；不通知 OP、不含 Key。`status`：版本 / 正版在线校验结果 / 后端开关 / API 地址 / Key 仅“已配置（已脱敏，不显示）/未配置” / 超时缓存并发队列通知 OP / 缓存条目与统计 / 配置提示；通过时异步 `probe()` 成功“后端探测：可达，API Key 有效（HTTP 200，耗时 ... ms）”或失败降级；未通过拒绝探测。`reload`：重读 TOML、重评在线守卫、重建服务并关闭旧服务 / 清缓存；格式 / 应用错误保留旧配置与旧服务；成功回复脱敏摘要 / 缓存已清空 / 警告 / 配置提示。
  - 明确未实现：无服务端模型下载 / 放置代码；无 `/ysm` 指令执行；无自动切模；未改 `client-mod/`；无自定义网络通道 / `SimpleChannel` / 客户端广播；无 YSM 协议 / YSM 类引用；无 DRM；无支付 / 订单 / 抽成。后续可选服务端模型准备（默认关闭、需后端受控下载 API、写 `custom/` 风险需服主显式确认、不自动 `/ysm auth`、`/ysm model reload` 仅未来显式配置且默认关闭）与自有通道通知（需升级客户端模组）本阶段均未实现，只依赖已装客户端现有进服同步。
- **测试与构建（最终实际执行）**：后端全量 **135 passed, 46 warnings**（51.06s）；`client-mod` `cleanTest` + 强制 `test` **BUILD SUCCESSFUL**、JUnit **51 passed + 1 skipped**（52 项，真实后端 E2E 默认跳过），jar `client-mod/build/libs/ysm-client-0.2.0.jar`；`server-mod` `clean` + `build` **BUILD SUCCESSFUL**，JUnit **39 passed**（`ServerSettingsTest` 7、`LookupServiceTest` 13、`AdminCommandHandlerTest` 9、`PlatformRuntimeTest` 10；0 failed / 0 errors / 0 skipped），jar `server-mod/build/libs/ysm-platform-server-mod-0.1.0.jar`；`node --check backend/app/static/app.js` 通过。测试使用 JDK `HttpServer` mock HTTP，不需要真实后端 / Minecraft；覆盖配置读取 / 脱敏、lookup 成功 / 失败 / 超时 / 不可达 / 非法响应 / 缓存 / 并发去重 / 限流 / 关闭、管理员命令权限 / lookup / status / reload、API Key 不打印、离线模式警告与拒绝。
- **真实 Forge 专用服务器冒烟（临时 `server-mod/run/server`，用后已清理，未入库）**：`gradlew runServer`（Forge 1.20.1-47.3.0，JDK17/Java17，`online-mode=true`）启动成功并加载模组：日志出现 `ysm_platform_server v0.1.0 专用服务器模组已加载` 与配置摘要（默认未配置后端、正版在线检查开启）；首次生成 `config/ysm_platform_server.toml`（全部默认键与中文注释，API Key 空）；开启临时 RCON 后执行 `/ysmplatform status` 输出正版在线校验通过 / 后端未启用 / 缓存条目 0 / 统计 0、`/ysmplatform reload` 输出配置已重载与缓存已清空、`/ysmplatform lookup Steve` 输出该玩家当前不在线、`stop` 正常停止；输出不含任何 Key。注：Gradle `runServer` 不转发 stdin，因此用临时 RCON 验证控制台命令；RCON 临时文件与运行目录已清理。
- **仍待手动验收（不阻塞 Phase 3A）**：真实正版玩家图形客户端进 Forge 专服触发 `PlayerLoggedInEvent` 的查询日志 / 在线 OP 聊天摘要（事件 / 异步 / 主线程投递由单元测试覆盖）；真实后端 API Key 探测 / 在线玩家 lookup 在真实 Forge 服上的端到端（HTTP 行为由 mock HTTP 测试覆盖；Forge 冒烟为默认空配置）；Forge 47.4.x（可选）；YSM 2.6.5 专用服务器原生同步 + 多真实客户端 + issue #444（当前无环境，记录为待真实验收；Phase 3A 不依赖原生同步、不写 YSM 目录、不执行 `/ysm`）；后续可选服务端模型准备 / 自有客户端通道未实现；真实 Microsoft OAuth 与阶段二图形客户端 + YSM 手动验收仍按原清单。
- **本轮文档**：`README.md`（顶部 / 能力表 / 旧第 21 节废弃删除 / 第 23 节历史标注 / 新增第 24 节）、`SPEC.md`（顶部 / 第 1、5.7、8、9、15、17 节 + 新增第 18 节）、`PROGRESS.md` 顶部与本节、`STAGE3_RESEARCH.md` 更新为 Phase 3A 实施后的结论 / 确认答复 / 待验收、`server-mod/README.md` 新增。**未 push**；两次提交：`28b2a66` 清理提交 + 随后的 Phase 3A 实现提交。

## 最新更新：阶段三路线纠正 — 取消 Paper/Spigot 插件，改为 Forge 1.20.1 服务端模组（2026-12-30，仅文档 + 调研，不 push）

- **立即执行 / 旧代码处置**：启动时 `git status --short` 输出为空（工作区干净），**无未提交 `server-plugin/` 文件**；上一轮 Paper 插件（`server-plugin/` 0.3.0）已提交在 `fd7b309`，本轮没有可清理的未提交 Paper 代码。按“本次只做路线文档更新 + Forge 服务端模组调研文档”的要求，**保留已提交的 `server-plugin/` 代码不删**，只在根文档与 `server-plugin/README.md` 顶部标注已废弃 / 不再开发 / 不再使用；如果后续要物理删除该目录或回退后端可选 `include=version` 增量，另开代码清理任务确认。`backend/`、`client-mod/` 功能与测试全部保留，未重写。
- **新方向**：阶段三改为 **Forge 1.20.1 服务端 + YSM 模组 + 本平台 Forge 服务端模组 / 兼容层**。安全模型明确为“**防小人不防君子**”：平台负责按正版 UUID 查询授权、客户端按客户端令牌下载授权模型、落到玩家本地 YSM 目录并提示；模型一旦到服务端或客户端本地，服主 / 玩家如何复制、分发、修改，平台不做 DRM、不做强控，和本地局域网一样。平台自身 API 权限仍保留：lookup 必须 API Key；非公开模型不通过平台公开接口泄露；客户端令牌 UUID 校验继续保留。边界：只面向正版在线 Forge 服务器（`online-mode=true`，服务端 UUID 可信）；不研究 / 不伪造 / 不发送 YSM 网络数据包 / 频道 / payload；同服玩家能否看到彼此模型依赖 YSM 原生服务端机制；不自动执行 `/ysm` 指令（默认不执行；除非后续调研确认 YSM 服务端有安全可用命令且由服主显式配置）；不做客户端广播；不做平台支付 / 订单 / 抽成。
- **调研文档（`STAGE3_RESEARCH.md` 完全重写，旧 Paper 调研归档于 git 历史）核心结论**：
  1. **Forge 1.20.1 服务端构建**：JDK 17（64 位）+ ForgeGradle 6.0.54 + Gradle 8.8（沿用 `client-mod` 已实测基线）+ official mappings 1.20.1 + Forge 1.20.1-47.x；`META-INF/mods.toml`（Forge 格式）；默认产物 universal jar，单个 jar 可被双端加载；建议新服务端模组独立模块 / 独立 jar（建议 `server-mod/`、modId `ysm_platform_server`），`displayTest="IGNORE_SERVER_VERSION"`，不把服务端代码塞进现有仅客户端 `client-mod/`。专用服运行：MDK `runServer`（需接受 `eula.txt`）或正式 Forge 安装器 `java -jar forge-1.20.1-<build>-installer.jar --installServer` 后运行脚本；YSM 2.6.5 是单一 universal jar `ysm-2.6.5-forge+mc1.20.1-release.jar`（Modrinth 实测 63,269,843 bytes，SHA-1 `151ac7b24da8beeca1a20864565743cfd77af286`，modId `yes_steve_model`、`forge [46,)`、`minecraft [1.20,1.20.2)`），服务端支持 Windows / Linux x64。
  2. **YSM 2.6.5 稳定版服务端原生机制**：服务端工作目录 `config/yes_steve_model/`，`custom/`（无需授权）与 `auth/`（需 `/ysm auth` 授权）是模型放置目录；服务端配置 `world/serverconfig/yes_steve_model-server.toml`（2.3.0+，含 `BandwidthLimit` / `ThreadCount` / `PlayerSyncTimeout` 等分发参数）；服务端启动扫描并生成 `cache/server`、`cache/server_index` 等。官方项目说明与 Wiki / issue 日志证明原生同步方向为 **服务端 → 客户端**：模型放服务端 YSM 目录后，其他客户端不必手动预放 `.ysm`，由 YSM 原生同步下发；仅某玩家本地有模型（阶段二客户端下载到自己的 `custom/ysm-platform/<uuid>/`）时 YSM 不会自动上传到服务端，其他客户端本地没有该模型就看不到。稳定 2.6.5 `/ysm auth` 控制的是能否选择使用 auth 模型，不是防提取 DRM。**注意版本差异**：官方 `dev/1.20` 默认分支现为 3.0 不稳定快照（配置文件改 `ysm-server.toml`、旧 `custom/auth` 废弃改新 `model` 目录、`.mxc`、按需同步、`RestrictedAuth`），阶段三钉选 2.6.5 稳定版，不混用快照文档。
  3. **可靠性风险**：官方 issue #444（<https://github.com/YesSteveModel/YSM-Wiki-Issues/issues/444>，2026-10-03，open）报告 YSM 2.6.5 专服出现索引能传、服务端 `cache/server` 正常、客户端 `cache/client` 0 文件、永久卡“同步中”，Linux 容器与 Windows 本地服务端均复现（环境 Forge 47.4.23，online-mode=false）；根因未公布。因此原生同步不能作为平台唯一依赖，必须在正版在线 Forge + YSM 2.6.5 + 真实多客户端验收。3.0 快照不稳定也不作为当前目标。
  4. **YSM 服务端命令 / 权限**：存在 `/ysm` 命令（官方 Wiki 指令页 + OpenYSM-D 第三方 2.6.5 源码镜像核对）：`/ysm model reload`（OP≥2，全局重扫全部模型并向在线客户端分发变更）、`/ysm auth <targets> add|remove|all|clear`（OP≥2，改 YSM 授权状态）、`/ysm model set`（OP≥2，强制指定模型，含 `ignore_auth`，自动切模禁止）、`/ysm model disable`、`/ysm play`、`/ysm ping`（无权限要求、仅玩家版本检查）、`/ysm molang execute`（OP≥2，安全敏感不使用；3.0 快照已移除）等。未发现适合平台自动调用的安全“只提示 / 只刷新单玩家”命令 → **平台模组默认不自动执行任何 `/ysm` 指令**；未来若允许，仅服主显式配置（优先考虑模型文件更新后节流的 `/ysm model reload` 开关，默认关闭），绝不自动 `/ysm auth` / `/ysm model set`，不自动切模。
  5. **平台 Forge 服务端模组最小职责建议（Phase 3A，待后续实现）**：监听 `net.minecraftforge.event.entity.player.PlayerEvent.PlayerLoggedInEvent`（FORGE bus），`event.getEntity()` 判断 `ServerPlayer`，取 `ServerPlayer#getUUID()`（online-mode 下服务端可信，不信任客户端自报）与玩家名；异步 JDK `HttpClient`（守护线程池）`GET /api/users/lookup/{uuid}?include=version` + `X-API-Key`（Java 17 HttpClient、Minecraft/Forge 自带 Gson；禁止服务端主线程做 HTTP）；超时 / 成功 TTL / 失败短缓存 / 同 UUID 并发去重 / 固定并发 + 有界队列限流 / 响应校验 / 失败安全降级（不踢人、不阻塞主线程、不刷屏、日志无 Key、切回 `MinecraftServer#execute` 再触碰玩家 / 命令）。结果用于安全日志 / 管理员 `status|reload|lookup <player>`（平台自有命令，不模拟 `/ysm`）/ 可选仅通知管理员；不自动下载、不改 YSM 目录、不自动执行 `/ysm`、不改 `client-mod/`。建议配置 `api-base-url` / `api-key` 默认空安全、超时 / 缓存 / 并发 / 日志级别与可选扩展项默认关闭。
  6. **可选服务端模型准备（默认关闭，待确认）**：YSM 2.6.5 服务端扫描 `config/yes_steve_model/custom|auth` 的 `.ysm` 或含 `ysm.json` 文件夹，写文件到该目录本身可行（需临时文件 + 哈希 / 大小校验 + 原子改名 + 路径白名单 + 只下载该 UUID 有效授权模型）；但**现有后端 lookup 只返回元数据，下载接口仅支持用户 JWT / 客户端令牌，服务端 API Key 不能直接下载**，要做必须先新增后端“API Key + 目标 UUID 有效授权”的受控下载接口与测试（不向未授权泄露非公开模型下载地址、限流 / 审计 / 不记 Key）。写入 `custom/` 无需 YSM 授权、所有 YSM 客户端可能拿到并使用（防小人不防君子但绕过平台授权使用限制）；写入 `auth/` 另需 `/ysm auth`，平台不自动执行；新增模型需 `/ysm model reload` 或重启才生效，平台默认不自动执行，最多由服主显式开启；且必须实机验证 issue #444 原生同步。**可选自有 Forge SimpleChannel 通知客户端同步**源码上可行（Forge↔Forge），但需升级现有仅客户端 `client-mod`、版本协商、重新测试/验收；客户端进服本来就自动同步，非 MVP 必须，列为后续可选。
  7. **降级方案**：若 YSM 原生同步不可行 / 不可靠，服务端模组只做查询 / 记录 / 管理员通知；客户端各自用现有独立令牌流程下载自己的授权模型到本地（本人可见）；同服可见性由服主自行把模型（如平台导出的 `.ysm`）手动放到服务端 `config/yes_steve_model/custom/` 或 `auth/` 并走 YSM 原生刷新 / 授权，或客户端各自也安装该模型；平台不承诺同服互见、不伪造 YSM 协议、不做 DRM。
- **文档改动**：`STAGE3_RESEARCH.md`（完全重写为 Forge 调研）、`README.md`（顶部定位 / 当前阶段三状态、能力表旧 Paper 行标废弃 + 新 Forge 行、旧第 21 节废弃横幅、新第 23 节路线 / 调研摘要 / 待确认）、`SPEC.md`（顶部、第 1 节模块、第 9 节路线图重写、旧第 15 节废弃横幅、新第 17 节路线纠正）、`PROGRESS.md` 本节、`server-plugin/README.md` 顶部废弃说明。**未改动任何代码 / 测试 / 数据库**（`server-plugin/` Java 源码、`backend/`、`client-mod/` 均未动）；既有基线：后端 138 passed / 46 warnings，客户端 51 passed + 1 skipped（此前提交记录，本轮仅文档未重跑）。提交信息：`docs: pivot stage3 to Forge server mod, drop Paper plugin`；不 push。
- **仍待确认**（详见 `STAGE3_RESEARCH.md` 第 6 节）：是否另开代码清理提交物理删除已废弃 `server-plugin/` 及回退后端 `include=version`；新模块名 / modId；Forge 基线 47.3.0 vs 47.4.x；MVP 是否仅查询 / 记录 / 管理员通知（推荐）；若做服务端模型准备选 `custom` 还是 `auth`、是否允许显式开启自动 `/ysm model reload`；是否需要客户端自有通道；是否有正版在线 Forge + YSM 2.6.5 多真实客户端验收环境。

## 最新更新：修复软删除账号占用 UUID 并恢复被误删账号（2026-12-30，本地提交不 push）

- **问题定位**：实际 SQLite `PRAGMA index_list('users')` 与 `sqlite_master` 核对：`minecraft_uuid` 列没有表级全局 `UNIQUE`，实际阻塞的是旧部分唯一索引 `uq_users_verified_minecraft_uuid(minecraft_uuid) WHERE minecraft_verified_at IS NOT NULL`——它只排除未验证、未排除软删除墓碑；本地库存在已软删除的已验证账号 `id=8 ambiel_f6bf60`（显示名 Ambiel，UUID `f6bf60f6-3856-4afd-a8e4-1249e8210bb2`，`deleted_at=2026-12-30 03:17:04`）以及更早的已删除未验证旧账号 `id=5 ambiel`（同 UUID）。`dev_test.update_dev_test_account` 冲突查询只按已验证 + `id !=` 查、未过滤 `deleted_at`，因而报“该 Minecraft UUID 已被账号 ambiel_f6bf60 绑定”；真实 OAuth / 模拟登录的已验证账号查询也未过滤 `deleted_at`，软删除账号仍会拦截同一 UUID。
- **数据库/ORM 修复**：`backend/app/models.py` 移除旧 `uq_users_verified_minecraft_uuid`，新增 `Index("uq_users_minecraft_uuid_active", "minecraft_uuid", unique=True, sqlite_where=postgresql_where=text("deleted_at IS NULL"))`。`backend/app/database.py:init_database()` 在 SQLite/PostgreSQL 分支：`DROP INDEX IF EXISTS uq_users_verified_minecraft_uuid`；对 `minecraft_uuid IS NOT NULL AND deleted_at IS NULL` 的活跃重复按 UUID 分组消歧（优先保留已验证 > active > id 较小者，其余仅清空 `minecraft_uuid`，异常重复已验证行同时清空 `minecraft_verified_at`，**不删除账号 / 密码 / 模型 / 授权 / 通知**）；`CREATE UNIQUE INDEX IF NOT EXISTS uq_users_minecraft_uuid_active ON users (minecraft_uuid) WHERE deleted_at IS NULL`；可重复执行。`scripts/migrate_phase2.py` 调用同一 `init_database()`，无需单独脚本。
- **新增 `backend/app/services/accounts.py`**：
  - `release_legacy_uuid_claims(db, uuid)`：把同 UUID 的**未删除且未验证**历史手填账号的 `minecraft_uuid` 置空，不删除、不升级为已验证，保留用户名 / 密码与原密码登录；用于 OAuth / 模拟登录新建已验证账号前以及已有已验证账号登录时。
  - `restore_soft_deleted_user(db, user)`：未删除账号幂等原样返回；检查其他未删除账号是否占用同 UUID → `AccountRestoreError("minecraft_uuid_conflict", ...)`；显示名被其他未删除账号占用时 `unique_display_name` 自动追加后缀；设置 `deleted_at=None`、`status="active"`，提交并刷新；保留角色 / UUID / 验证时间 / 授权 / 通知 / 既有 active 客户端令牌。`IntegrityError` 回滚并抛 `account_restore_conflict`。
- **路由修复**：
  - `microsoft_oauth._provision_oauth_user`：已验证账号查询与并发回退查询增加 `User.deleted_at.is_(None)`；命中已有验证账号或新建前调用 `release_legacy_uuid_claims`。软删除墓碑不再返回 `account_disabled`，同一正版 UUID 重新 OAuth 登录按新用户建号（旧墓碑保留 deleted）。
  - `dev_test.dev_simulate_microsoft_login`：同上过滤 `deleted_at`、创建前释放历史未验证占用、并发回退过滤删除；`update_dev_test_account` 冲突查询改为 `User.deleted_at.is_(None)`（不再限定已验证），活跃占用仍 409 `minecraft_uuid_conflict`，已删除账号不再误报。
  - `admin.py` 新增 `POST /api/admin/users/{user_id}/restore`（`AdminUser` 管理员 JWT）：不存在 404；调用 `restore_soft_deleted_user`，冲突 409 `detail:{code,message}`；成功返回 `AdminUserOut`（status active、deleted_at null），仅在账号原为 deleted 时写 `admin restored user` 日志；非破坏性无需确认、幂等。
- **管理后台 `backend/app/static/app.js`**：`loadAdminUsers()` 改为 `/api/admin/users?include_deleted=true`；`renderAdminUsers()` 区分未删除 / 已软删除，已删除行状态“已软删除（可恢复）”、仅显示「恢复账号」按钮（`data-action="restore-user"`），未删除行保留原修改 / 禁用启用 / 重置密码（开发）/ 软删除按钮；统计卡改为未删除用户 / 已验证未删除 / 已禁用与已软删除数；新增 `handleRestoreUser(id, btn)` 调用恢复接口并 toast 刷新；事件分派新增 `restore-user`；info-strip 说明恢复规则。作者审批页仍只加载未删除作者。`node --check backend/app/static/app.js` 通过。
- **本机实际数据恢复**：先用 Python sqlite3 `backup()` 备份 `backend/data/yes.db` 到被忽略的 `backend/.test_runs/yes.db.pre-uuid-fix-20261230-124948.bak`；使用新代码 `load_settings()` + `build_engine` + `init_database` 迁移实际库，再通过 `restore_soft_deleted_user` 恢复 `username=ambiel_f6bf60` 的账号。结果：`id=8, username=ambiel_f6bf60, display_name=Ambiel, role=player, status=active, deleted_at=NULL, minecraft_uuid=f6bf60f6-3856-4afd-a8e4-1249e8210bb2, minecraft_verified_at=2026-12-30 02:53:57.686511`；旧 `id=5 username=ambiel` 保持 `deleted`（墓碑保留同 UUID，不占部分唯一索引）；其 `client_tokens id=1 (active, prefix ysm_client_TccjOFjw)` 与 `authorizations id=5 (active, self_claim, user_id=8)`、通知 1 条仍关联保留。实际库索引现为 `ix_users_minecraft_uuid`、`ix_users_username`、`uq_users_display_name_active ... WHERE deleted_at IS NULL`、`uq_users_minecraft_uuid_active ... WHERE deleted_at IS NULL`（旧 `uq_users_verified_minecraft_uuid` 已不存在）。本机 8000 端口当前无后端监听；数据库与备份均未跟踪。
- **测试**：新增 `backend/tests/test_uuid_soft_delete_restore.py` **9 passed**（全新库部分唯一索引 + 直接 SQL 验证未删除重复被 DB 拒绝 / 墓碑释放 UUID；旧索引存在 + 已删除已验证墓碑迁移后旧索引移除新索引生效且新活跃同 UUID 可插入；软删除后 dev 模拟登录重新注册新账号且旧墓碑保留；历史未验证同 UUID 账号释放占用且可原密码登录；dev 测试账号绑定忽略已删除账号、活跃占用仍 409；管理员恢复后 active / 原 JWT 与旧客户端令牌恢复可用 / 默认列表重现 / 幂等 / 非管理员 403 / 未登录 401 / 不存在 404；UUID 已被新账号占用恢复 409 且不修改；显示名冲突自动后缀；前端 include_deleted 与恢复按钮契约）。`test_microsoft_oauth.py` 新增 `test_soft_deleted_oauth_account_releases_uuid_for_reregistration`（真实 OAuth Mock 流程软删除后同 profile 重新注册得到新 id、旧墓碑保留 deleted）并更新 `test_username_collision_does_not_take_over_legacy_account` 断言 legacy UUID 已释放；`test_platform_meta.py` 更新旧库迁移断言（旧索引不存在、新索引 `uq_users_minecraft_uuid_active` unique 且 SQL `WHERE deleted_at IS NULL`、legacy_a 保留 UUID / legacy_b 释放、账号数不变、重复迁移幂等）并把 `/api/admin/users/{user_id}/restore` 加入 OpenAPI 必含路径。后端全量 **138 passed, 46 warnings**（53.07s 左右；之前 128 passed + 新 10）；`node --check backend/app/static/app.js` 通过。`server-plugin/`、`client-mod/` 无改动、未 push。
- **文档**：`README.md` 能力表新增行、§8 `users` 索引说明、§14.2 唯一性说明、新增第 22 节（根因 / 修复 / 实际数据恢复 / 自动化验证）；`SPEC.md` §5.8 新增 restore 接口、§7 用户管理恢复按钮、§6 `users` 索引更新、新增第 16 节；`PROGRESS.md` 顶部与本节。

## 最新更新：阶段三完成 — Paper/Spigot 1.20.1 正版在线服务端插件 + 后端 lookup 可选 version（2026-12-30，本地提交不 push）

- **范围**：一次性完成调研 + 最小实现 + 测试 + 文档 + 本地 commit（提交信息 `stage3: paper/spigot lookup plugin + optional client payload`，无 push）。未重写项目、未触碰阶段一 / 二业务逻辑（后端 `users.py` lookup 仅新增可选查询参数分支）。未使用脚手架流程。
- **基线确认**：改动前后端全量 **125 passed**（46 warnings）；改动前 `client-mod` `mc_gradle build` **BUILD SUCCESSFUL**（JUnit 报告 51 passed + 1 skipped）；改动后客户端源码零改动、强制 `cleanTest` + `test` 重跑 **51 passed + 1 skipped**（52 项：`SyncMessagesTest` 7 / `ModelSynchronizerTest` 12 / `PlatformApiClientTest` 10 / `YsmFileValidatorTest` 6 / `YsmDirectoryLocatorTest` 6 / `SessionAndFilesTest` 5 / `PlatformUrlTest` 5 / `RealBackendIntegrationTest` 1 默认跳过）。
- **调研（`STAGE3_RESEARCH.md`）**：Paper/Spigot 1.20.1 构建 = Gradle 8.8 + JDK 17 + `io.papermc.paper:paper-api:1.20.1-R0.1-SNAPSHOT` `compileOnly` + PaperMC 仓库 + Maven Central；Gson 2.10.1 服务端自带 `compileOnly`；经典 `plugin.yml`（`name/version/main/api-version: '1.20'` + `commands` + `permissions`），未用 Paper 专属 API / NMS。YSM 官方 Wiki：需客户端与服务端同时安装；`/ysm` 主指令属于 YSM 模组，多数 OP 2，`/ysm model reload` 会向所有客户端同步模型，`/ysm ping` 无权限要求；纯 Paper/Spigot 不加载 Forge 模组故不存在 `/ysm`，插件不依赖 / 不假定 / 不自动调用。Paper→Forge 47.3.0 自有 payload：实测 API `PluginMessageRecipient#sendPluginMessage(Plugin,String,byte[])`、`Player#getListeningPluginChannels()`、`Server#getMessenger()`、`Messenger#registerOutgoingPluginChannel`，Paper 仅向通过 `minecraft:register` 注册频道的连接发送；Forge 47.3.0 源码 `NetworkRegistry.newSimpleChannel` / `SimpleChannel` / `NetworkConstants.MC_REGISTER_RESOURCE = minecraft:register` / `NetworkHooks.sendMCRegistryPackets`（登录后调用）/ `NetworkHooks.onCustomPayload` / `IndexedMessageCodec` 首字节 discriminator 帧；源码层面可行，但无真实图形 Forge 客户端环境端到端验证、存在 vanilla 连接版本谓词（`acceptMissingOr` / `ACCEPTVANILLA`）与时序 / 帧格式风险 → **按需求降级为仅查询 / 通知，不实现客户端 payload、不改 `client-mod/`**。后端现有 lookup：`GET /api/users/lookup/{uuid}`，仅 `X-API-Key`，缺 / 错 / 禁用 401 `无效或已禁用的 API Key`，UUID 非法 422，成功 `{uuid,models:[{id,name}]}` 只含有效授权 + 可用模型、按 id 升序、无敏感字段。
- **后端最小增量**：`backend/app/routers/users.py` 增加 `include: Literal["version"] | None` 可选查询参数；`include=version` 时查询并返回 `{id,name,version}`（新 schema `LookupModelDetailOut` / `LookupDetailOut`），其他值 422；不传时保持原 `LookupOut` 精确契约（既有测试未改仍通过）；鉴权 / 有效授权 / 模型可用过滤 / 排序 / 不泄露敏感字段全部一致。新增 `backend/tests/test_stage3_plugin_lookup.py` **3 passed**：默认 `{id,name}` 精确不变、`include=version` 返回全部有效授权模型版本（未标注版本 `未标注`）且撤销后同步消失、无 / 错 Key 401 与非法 include 422。全量后端 **128 passed, 46 warnings**。
- **`server-plugin/` 0.3.0**：标准 Gradle 8.8（Groovy）+ JDK 17 toolchain（foojay 0.7.0，`gradle.properties` 无本机路径）+ JUnit 5 / Mockito 仅测试；主代码只 `org.bukkit.*`、Gson、JDK；产物 `server-plugin/build/libs/ysm-platform-server-0.3.0.jar`（约 46 KB，`plugin.yml` 版本 expand 为 `0.3.0`，`api-version: '1.20'`，主类 `com.yesmodel.platform.server.YsmPlatformPlugin`，命令 `ysmplatform`，权限 `ysmplatform.admin` 默认 `op`）。
  - **在线模式守卫**：`onEnable` 检查 `Server#getOnlineMode()`；false 时 `SEVERE` 日志明确 `检测到 online-mode=false：不支持离线 UUID，仅正版在线...` 并 `disablePlugin`，不注册监听 / 命令，不伪造 UUID。
  - **`config.yml` 默认安全**：`api-base-url: ""`、`api-key: ""`、`lookup-timeout-seconds: 3`、`cache-seconds: 300`、`failure-cache-seconds: 15`、`notify-player: true`、`trigger-client-sync: false`（未实现占位，置 true 仅 WARN 忽略）、`max-concurrent-requests: 2`、`max-queued-requests: 32`、`log-level: "INFO"`、`command-templates: []`。`PluginSettings` 校验范围 / 类型 / URL（仅 http/https 无 userinfo/query/fragment）/ Key（拒绝空白或控制字符）；非法项回退默认并产生不含 Key 的 problems；`toString` 的 `apiKey='***'`。
  - **HTTP lookup**：`LookupService` 守护线程池异步 `GET {base}/api/users/lookup/{uuid}?include=version`，头 `X-API-Key`、`Accept: application/json`、`User-Agent: ysm-platform-server/0.3.0`；JDK `HttpClient` 连接 / 请求超时 = `lookup-timeout-seconds`、不跟随重定向、HTTP/1.1；响应体上限 1 MiB；Gson 严格解析 `uuid` 必须等于请求 UUID、`models` 数组、正整数 id、非空名称、可选字符串 version（旧后端缺失视为空）；状态映射 SUCCESS / UNAUTHORIZED(401) / HTTP_ERROR(403,429,其他) / TIMEOUT / UNREACHABLE / INVALID_RESPONSE / NOT_CONFIGURED / RATE_LIMITED / INTERRUPTED / SHUTDOWN；日志只含 UUID 与固定安全原因，不含 Key / 原始响应体。
  - **缓存 / 去重 / 限流**：成功 TTL `cache-seconds`、可缓存失败短 TTL `failure-cache-seconds`；同 UUID `inFlight` 合并返回同一 future；固定线程池 + `ArrayBlockingQueue`（容量 0 用 `SynchronousQueue`）拒绝即 `RATE_LIMITED` 不缓存；`probe()`（nil UUID）实时且不写缓存；`close()` 完成为 SHUTDOWN、清缓存、shutdownNow；统计 requests / successes / failures / cacheHits / deduplicated / rejected。
  - **加入事件**：`PlayerJoinListener` → `JoinCoordinator` 使用 `Player#getUniqueId()`，调用 `lookup(uuid,false)` 立即返回 future（调用线程不阻塞）；成功回调经 `PlatformHost#runSync`（`BukkitScheduler#runTask`）回主线程，按 UUID 取在线玩家，离线 / 不在线丢弃；仅向玩家本人发 `[YSM 平台] 当前账号已授权 N 个模型：...`（0 个则“当前账号没有已授权的模型。”；名称 / 版本清理 `§` / 控制字符 / 截断，最多 8 个）；失败不发消息、不踢人、不阻止进服；限流 / 回调异常按 UUID 60 秒日志节流；不枚举其他玩家。
  - **命令**：`/ysmplatform lookup <在线玩家>` 强制刷新实时查询后输出玩家名 / UUID / 耗时 / 模型 id 名称 版本，离线 / 未启用 / 失败安全提示；`reload` 重新读取配置（异常保留原配置）、重建服务清空缓存、回复脱敏摘要与提示；`status` 显示版本 / 正版在线 / 后端开关 / 地址 / Key 仅“已配置（已脱敏，不显示）” / 超时缓存 / 通知模板 / `trigger-client-sync` 未实现 / 缓存与统计，后端启用时异步 `probe()` 输出可达（HTTP 200、耗时）或失败降级；权限 `ysmplatform.admin` 在 plugin.yml 与执行器双重检查，Tab 补全受权限限制。
  - **外部命令模板（可选，默认空）**：仅新成功查询（缓存命中不执行）且模型 ≥ 1 时在主线程经 `Server#dispatchCommand(Server#getConsoleSender(), ...)` 执行；占位符仅 `{player}` 与 `{uuid}`，拒绝其他占位符 / 控制字符 / `§` / 超长 / 多余 `}`；模型名不进命令，模板不写日志，插件不预设任何 `/ysm` 指令。
  - **明确未实现**：无 `sendPluginMessage` 调用、无 `Messenger` / 频道注册、无自有客户端 payload；`client-mod/` 无改动；不发送 YSM 协议；不广播；不传令牌；不新增商业化。
- **插件测试（42 passed，0 failed / 0 skipped，JDK `HttpServer` mock HTTP + Mockito）**：`PluginSettingsTest` 7（打包默认值安全、自定义解析 + Key 不入 toString、非法 Key 不回显、非法 URL 拒绝、越界 / 错误类型数字回退、模板占位符校验、日志级别别名 / 空白 Key）；`LookupServiceTest` 14（成功 GET / 路径 / query / X-API-Key / UA / 解析含缺失与 null version；401 / 500 降级且 Key 与响应体不进日志 / 消息；超时且 `lookup()` 立即返回不阻塞、工作线程执行；不可达；11 种非法响应含 UUID 不一致 / 过大响应；成功缓存 TTL / 强制刷新 / probe 不缓存；失败短缓存与日志不重复；并发同 UUID 去重同一 future；固定并发 1 + 队列 0 限流拒绝不缓存且释放后恢复；302 不跟随；缺配置禁用且零请求；close 完成 pending 为 SHUTDOWN 且后续快速失败；通知格式与模板渲染有界注入安全）；`YsmPlatformCommandTest` 11（无权限拒绝且零操作 / Tab 为空；帮助；lookup 参数 / 离线 / 未启用；future 完成后才输出且模型名清 `§` 换行、无 Key；空模型 / 超时降级不踢人；reload 转发报告及失败报告；status 状态 / 统计 / 异步探测成功；探测失败降级；未启用不探测且非法 Key 脱敏；`trigger-client-sync=true` 仅显示已忽略、通知关闭；Tab 补全子命令与在线玩家）；`JoinCoordinatorTest` 10（加入触发非强制查询仅通知本人；`notify-player=false` 静默；模板仅在 `runSync` 投递后执行且仅替换 player/uuid、模型注入内容不进命令；空授权不执行模板；后端失败静默不踢人不发消息不执行命令且不重复 WARN；5 次限流加入仅 1 条节流 WARN；离线 / 非在线丢弃；pending future 完成后才提示；`PlayerJoinEvent` 监听转发）。
- **真实 Paper 冒烟（临时目录，未入库，已清理）**：`paper-1.20.1-196.jar`（SHA-256 `234a9b32098100c6fc116664d64e36ccdb58b5b649af0f80bcccb08b0255eaea`，PaperMC Fill API 下载；用 `fill.papermc.io` 查得 1.20.1 最新 build 196），JDK 17.0.8，Windows；服务端首次启动需 Mojang 资产下载，因本机 Java 直连受限用 curl 预置 `cache/mojang_1.20.1.jar`（SHA-256 核对）并加 `-Djava.net.preferIPv4Stack=true` 后正常启动。
  1. `online-mode=true` 默认配置：插件 `Enabling` / 启用日志提示未配置；生成的 `config.yml` 可重载；`ysmplatform status` 输出脱敏状态、后端未启用无探测；`reload` 成功；`lookup Steve` 输出玩家不在线；`stop` 正常停用。
  2. `online-mode=true` + 临时真实后端（本仓库 FastAPI，临时 SQLite / 存储位于 `backend/.test_runs/stage3-paper-smoke`，`DEV_TEST_LOGIN_ENABLED=true` 仅本地，dev-login 管理员创建临时 API Key，端口 8766）：`status` 探测输出 `[YSM 平台] 后端探测：可达，API Key 有效（HTTP 200，耗时 88 ms）。`；Paper 全日志搜索临时 API Key 明文为 False。
  3. `online-mode=true` + 后端已停止：`status` 探测输出 `后端探测：失败 —— 无法连接后端（耗时 38 ms）。插件已降级：不踢人、不阻止进服。`，控制台一条 WARN 授权查询失败降级，插件保持启用，reload / lookup / stop 正常，日志无 Key。
  4. `online-mode=false`：启动 ERROR `[YsmPlatformBridge] 检测到 online-mode=false：不支持离线 UUID，仅正版在线。YsmPlatformBridge 已停用，不会伪造玩家 UUID。` 随后 `Disabling YsmPlatformBridge`；服务器正常 `Done` / `stop`；控制台 `ysmplatform status` 因插件已禁用不可执行（预期）。
- **未验证 / 待人工确认**：真实正版玩家进服的实际聊天栏显示（`PlayerJoinEvent` → `JoinCoordinator` → 主线程消息由单元测试 Mockito 覆盖，真实 Paper 仅验证控制台命令 / 探测）；真实 Forge 47.3.0 + YSM 图形客户端与本插件联动（本阶段无 payload，未实现也未验证）；Spigot 1.20.1 实机（仅用 Bukkit API，预期兼容，未运行）；真实 Microsoft OAuth 全链路 / 阶段二真实图形客户端 + YSM 验收仍待原清单；代理转发 UUID 场景未支持 / 未验证；命令模板执行外部命令的真实服主配置场景未在真实服运行（单元测试验证默认空不执行、配置后主线程调用）。
- **文档**：新增 `STAGE3_RESEARCH.md`、`server-plugin/README.md`；更新 `README.md`（顶部状态、能力表、限制、19.5、20 历史标注、新增第 21 节阶段三范围 / 配置 / 结果 / 非开发者手动验收 / 改动文件）、`SPEC.md`（顶部、1 范围、5.7 lookup 增量、8 限制、9 路线图与调研结论、第 14 节历史标注、新增第 15 节阶段三实际状态）、`PROGRESS.md` 本节、`.gitignore`（`server-plugin/build/`、`.gradle/`、`target/`、`run/`；`.smoke/` 原本已忽略）。`client-mod/README.md` / `client-mod/MANUAL_ACCEPTANCE.md` 本阶段未改（客户端零改动；阶段二边界仍有效）。
- **本地提交**：本轮 `git add` + `git commit -m "stage3: paper/spigot lookup plugin + optional client payload"`，**不 push**（等验收后另行提供临时 Token）。提交仅含源码 / 构建脚本 / wrapper / 文档，不含构建产物、`.gradle`、Paper 临时目录、数据库、API Key、本机绝对路径。

## 最新更新：路线调整 — 取消客户端广播，阶段三改为 Spigot/Paper 服务端插件（2026-12-30，仅文档，不开始代码）

- **方向调整**：
  - **原阶段三「单人 / 局域网客户端广播 + YSM 网络协议适配」：❌ 取消 / 降级为远期可选，不再作为主线。** 明确不再研究、不实现、不发送 YSM 网络数据包 / 频道；禁止臆造 YSM 协议、频道名或 payload；不创建 `ysm-adapter`。**原因**：模型文件一旦下载到本地，客户端侧无法做可靠 DRM；单人 / 局域网强制广播属于**假安全**；风险高、收益低；本地文件控制权在玩家手里，局域网只能靠自觉。
  - **新阶段三主线（⏳ 待开始，先调研；本次仅规划，不实现）**：**Spigot/Paper 1.20.1 服务端插件**，面向正版在线独立服务器（`online-mode=true`，服务端 UUID 可信）；不做离线 / 盗版。
  - **原阶段四（Forge 服务端模组）**：降为**远期可选社区扩展**，不作为主线，不要求本次设计，当前无实现。
- **新阶段三插件规划（仅规划，不实现）**：
  - `config.yml`：`api_base_url`、`api_key`、超时 / 缓存等；API Key 安全存储，不暴露到日志。
  - 监听 `PlayerJoinEvent` → **异步**调用后端 `GET /api/users/lookup/{uuid}`，使用 `X-API-Key` 鉴权（后端既有契约）；获取该玩家授权模型列表；服务端缓存 / 日志 / 可选通知玩家。
  - 与客户端模组配合：客户端仍只负责下载、校验、落盘、提示，**不自动执行 `/ysm model reload` / `/ysm auth` 或任何 YSM 指令、不自动切模、不实现本地广播**；独立服务器下等待服务端插件 / 服主配置配合。
  - **不伪造 YSM 网络包**；如需让 YSM 生效 / 刷新，先调研 YSM 1.20.1 服务端已有命令、权限和配置机制，再决定插件可安全调用的服务端命令或提示方式。
  - 若服主希望限制未授权模型使用，按 YSM 服务端原生权限 / 配置能力处理；**插件只做查询与辅助，不做客户端绕过或假安全**；不直接读平台数据库。
  - 当前仓库**没有 `server-plugin/` 目录与代码**；本次不创建目录、不改任何业务代码。
- **客户端模组边界保持不变（阶段二已完成功能不改）**：独立客户端令牌、UUID 校验（不匹配 403“该令牌属于其他正版账号”不保存）、玩家独立目录 `ysm-platform/<UUID>/`、临时下载 → 大小 / SHA-256 / YSGP 验签头校验 → 成功原子替换 → 失败保留旧模型、本地只留当前生效版本、撤销 / 删除只清平台管理目录不碰玩家自有 `.ysm`、完成提示只显示文本（新模型“已下载，请重载 YSM（或执行 /ysm model reload / 重进世界）后自行切换”，更新“已更新，请重载/重启游戏后生效”，清理“授权已撤销/已清理，重载后生效”，失败保留旧模型并提示原因）；不自动执行任何 `/ysm` 指令、不自动重载、不自动切模。
- **其他既定边界（写入文档）**：强制正版在线，不做离线 / 盗版；不做平台交易、支付、订单、抽成（授权支持作者手动填 UUID）；开源默认不含个人微软配置；生产必须 `DEV_TEST_LOGIN_ENABLED=false`；Mojang API 审批未完成前真实 OAuth 最后 403 属正常。
- **阶段三开始前待调研清单（只写入文档，本次不执行代码）**：
  1. YSM 1.20.1 服务端是否提供可用的命令 / 权限 / 配置用于模型授权、刷新或玩家提示；具体命令、权限等级、在线执行限制。
  2. Paper/Spigot 1.20.1 插件异步 HTTP 请求、超时、失败重试、缓存策略。
  3. 玩家进服查询失败 / 后端不可达时的降级提示。
  4. API Key 安全存储（`config.yml` 不暴露到日志）。
  5. 是否只做 lookup + 通知，还是根据调研结果安全调用 YSM 服务端命令。
  6. 明确不调查 / 不实现 YSM 自定义网络数据包伪造。
- **文档更新**：`SPEC.md`（顶部定位、阶段边界、第 9 节路线图与调研清单重写、第 14 节阶段三注意事项更新）、`README.md`（顶部定位、能力表新增路线状态、限制项、第 19.5 节更新并新增第 20 节路线调整）、`PROGRESS.md`（顶部状态、本节、状态表阶段三 / 四行、后续项第 6 条更新）、`client-mod/MANUAL_ACCEPTANCE.md`（第 10 节边界与阶段三说明同步）、`client-mod/README.md`（范围边界说明同步，不改已完成功能描述）。本次仅文档变更，未运行代码 / 测试（阶段二测试结果保持上一节记录），commit 仅包含文档，**不 push**。

## 最新更新（续）：阶段二最终收尾与文档确认（2026-12-30，不开始阶段三）

- **确认最新修订已完成**：客户端下载 / 更新 / 清理后**不自动执行任何 `/ysm` 指令**（包括 `/ysm model reload`、`/ysm auth`）、不自动重载 YSM、不自动切换模型，只显示明确提示（`core/SyncMessages` 纯文本生成，经 `displayClientMessage` 显示）。提示含模型名：新模型 `模型「<模型名>」已下载，请重载 YSM（或执行 /ysm model reload / 重进世界）后自行切换`；更新 `模型「<模型名>」已更新，请重载/重启游戏后生效`；清理 `模型「<模型名>」授权已撤销/已清理，重载后生效`；失败 `模型「<模型名>」同步失败：<原因>`（旧版本保留时追加 `（旧版本已保留）`）；同批多模型每个模型各一条。代码中无 `performCommand / sendCommand / runCommand( / ClientCommandHandler / executeCommand` 等命令执行调用；`ClientConfig` 无 `auto_reload` / `reload` 配置项（仍只有 5 项）。
- **阶段二边界（最终确认，代码 + 契约测试锁定）**：仅后端 / Web 客户端令牌与开发联调 + `client-mod` Forge 1.20.1 0.2.0 仅客户端基础模组；**无广播、无联机同步、无网络频道 / payload、无 YSM 协议实现、无 `/ysm auth`、无任何自动重载 / 自动执行 `/ysm` 指令、无自动切模、无 `server-plugin`、无 `ysm-adapter`**。客户端只负责下载、校验、落盘、只清平台管理目录和提示；不改现有下载 / 校验 / 替换 / 失败保留旧模型 / 本地只留当前生效版逻辑；UUID / 令牌校验不变。
- **本轮实际测试与构建**：后端全量 **125 passed, 46 warnings**（阶段一原 111 + `test_client_tokens.py` 8 + `test_phase2_client_contract.py` 2 + `test_dev_real_uuid_binding.py` 4）；`mc_gradle build` **BUILD SUCCESSFUL**；客户端 JUnit 默认 **51 passed + 1 skipped**（52 项：`SyncMessagesTest` 7 / `ModelSynchronizerTest` 12 / `PlatformApiClientTest` 10 / `YsmFileValidatorTest` 6 / `YsmDirectoryLocatorTest` 6 / `SessionAndFilesTest` 5 / `PlatformUrlTest` 5 / `RealBackendIntegrationTest` 1 默认跳过）；真实后端端到端 **1 passed**（`fullIndependentClientTokenFlowAgainstRealBackend`，临时 Uvicorn + 临时 SQLite / 存储，已清理）；`node --check app.js` 通过；产物 `client-mod/build/libs/ysm-client-0.2.0.jar`（reobf，0.2.0）。
- **构建可移植性**：`client-mod/gradle.properties` 只含注释说明，**无硬编码本机 JDK 路径 / 未注释 `org.gradle.java.home`**；`client-mod/README.md` 明确 **JDK 17 要求**（Gradle 8.8 + ForgeGradle 6；本机通过 `JAVA_HOME` 或仓库外用户级 `gradle.properties` 提供）；仓库内无本机 JDK 绝对路径字面量。
- **`.gitignore` 核对（`git check-ignore -v` 实际命中）**：`backend/data/yes.db`（`backend/.gitignore` `data/`）、`backend/storage/**`（`storage/`，含上传模型）、`*.ysm`（根规则，所有位置模型上传文件）、`backend/.env`（`.env`）、`client-mod/build/**`（`build/`，含 jar）、`client-mod/.gradle/**`（显式）、`client-mod/run/**`（显式）、`*.pem` / `api_keys*.txt` / `secrets/`（密钥类）；本轮提交不含数据库 / 存储 / 上传 / `.env` / 密钥 / 构建缓存 / 本机路径。
- **边界路径测试覆盖（已确认）**：① UUID 不匹配拒绝：`PlatformApiClientTest.uuidMismatchIsRejectedWithExactMessage`（me / mine / download 403 `client_token_uuid_mismatch`“该令牌属于其他正版账号”）、`RealBackendIntegrationTest`、后端 `test_client_tokens.py` / `test_dev_real_uuid_binding.py`；② 撤销令牌拒绝：`PlatformApiClientTest.revokedOrUnknownClientTokenSurfaces401WithGuidance`、后端 `test_client_tokens.py`、真实后端 E2E（旧令牌 401、撤销后保留本地旧模型、新令牌继续 unchanged）；③ 更新重下替换：`ModelSynchronizerTest.updateReplacesContentAndKeepsOnlyCurrentVersion`（另 `metadataOnlyRenameDoesNotRedownload`、`missingLocalFileIsRedownloaded`）、真实后端 E2E 更新替换且旧版本不保留；④ 校验失败保留旧模型：`ModelSynchronizerTest.hashMismatchKeepsOldModelAndOldManifest` / `sizeMismatchKeepsOldModel` / `invalidYsmTypeIsRejectedEvenWhenHashAndSizeMatch` / `downloadFailureKeepsOldModelAndCleansTempFile` / `invalidMetadataIsReportedWithoutDownloadOrDeletion` / `staleFilesFromPreviousFailedCleanupAreRetried`，`SyncMessagesTest.failedValidationKeepsOldVersionNoticeAndReason`；⑤ 取消授权只清平台目录不碰玩家自有文件：`ModelSynchronizerTest.revokedOrDeletedModelsAreRemovedButPlayerOwnedFilesAreUntouched`、真实后端 E2E（玩家自有 `custom/` `.ysm` 保留）；⑥ 提示不执行命令：`SyncMessagesTest` 7 项 + `test_phase2_client_contract.py`（禁止命令执行 API 与 `auto_reload` 配置，断言精确提示文案）。
- **已验证 vs 待手动确认**：自动化已验证后端 / 客户端 / E2E / 构建 / 开发模式浏览器 UI（模拟微软验证登录 & 系统设置开发测试账号绑定面板）；**待用户在真实图形 1.20.1 Forge + YSM 客户端手动确认**（本机无正版启动会话 / 无头 OpenGL 环境）：模组真实启动与加载；`/ysmplatform` 及 `/model-platform` 所有命令与聊天栏 / 动作栏显示；`status` 显示当前玩家名与真实 UUID；下载进度与三类完成提示实际显示；确认客户端无自动 `/ysm` 指令 / 无自动重载 / 无自动切模；按提示自行 `/ysm model reload`（OP / 作弊）或重进世界 / 重启游戏后 Alt+Y 可见模型并手动切换生效；文件落盘到 `custom\ysm-platform\<真实UUID>\`、自有 `.ysm` 文件保留；真实正版账号令牌不匹配 / 撤销 / 哈希失败 / 更新 / 授权撤销分支；生产模式 `DEV_TEST_LOGIN_ENABLED=false` 入口隐藏且接口 403；真实 Microsoft OAuth 全链路待 Mojang API 审批后另行验收。完整清单见 `client-mod/MANUAL_ACCEPTANCE.md` 第 10 节与根 `README.md` 第 19 节。
- **文档同步**：`README.md` 新增第 19 节、`SPEC.md` 新增第 14 节、`client-mod/MANUAL_ACCEPTANCE.md` 新增第 10 节（均写清阶段二最终边界、最终提示文案、已验证项、待手动确认项与阶段三注意事项）。**不开始阶段三**（历史记录；旧路线已被本文件顶部 2026-12-30 路线调整取代：原阶段三客户端广播 / YSM 协议适配**已取消 / 降级为远期可选**，不再研究、不实现、不发送 YSM 网络数据包 / 频道，禁止臆造协议 / 频道 / payload；**新阶段三为 Spigot/Paper 1.20.1 服务端插件待开始（先调研）**，只通过后端公开 API Key 查询接口 `GET /api/users/lookup/{uuid}` 查询与辅助，不直读平台数据库，不伪造 YSM 网络包；当前无 `server-plugin/` / `ysm-adapter` 目录与代码）。

## 最新更新（续）：阶段二修订 — 不自动执行任何 YSM 指令，只给明确提示（2026-12-30，当前生效）

- **行为**：客户端只负责下载、校验、落盘和提示；下载 / 校验 / 替换完成（或清理完成）后**只显示聊天栏 / 动作栏提示**，**不自动执行任何 `/ysm` 指令**（包括 `/ysm model reload`、`/ysm auth`），**不自动重载 YSM，不自动切换玩家当前模型**；单人 / 局域网 / 独立服务器任何场景一致。代码核对：`client-mod/src/main` 无 `performCommand / sendCommand / runCommand( / ClientCommandHandler / executeCommand` 等命令执行调用（`ClientCommands` 仅注册本模组 `/ysmplatform` 与 `/model-platform` 客户端命令）；`ClientConfig` 仍只有 5 项（`platformBaseUrl / syncCooldownSeconds / requestTimeoutSeconds / maxDownloadBytes / ysmModelDirectoryOverride`），无 `auto_reload` / `autoReload` 配置（原先也没有，无需迁移）。提示里的 `/ysm model reload` 仅为给玩家的文字建议，客户端不调用。
- **保留逻辑**：受控下载（Bearer 独立客户端令牌 + `X-Minecraft-UUID`，跨源重定向同时丢弃两个头）→ `.tmp/*.part` 临时文件 → 大小 / SHA-256 / YSGP 文件头校验 → 通过才原子替换 → 失败保留旧模型与旧清单（`oldVersionKept`）→ 本地只留当前生效版本 → 授权撤销 / 模型删除只清平台管理目录中清单记录的文件；令牌 / UUID 校验逻辑未改（UUID 不匹配 403 `client_token_uuid_mismatch`“该令牌属于其他正版账号”不保存；令牌无效 / 撤销 401 保留本地旧模型）。
- **提示文案（`core/SyncMessages` 纯函数，仅生成文本）**：新模型 `模型「<模型名>」已下载，请重载 YSM（或执行 /ysm model reload / 重进世界）后自行切换`（绿）；更新 `模型「<模型名>」已更新，请重载/重启游戏后生效`（金）；授权撤销 / 删除清理 `模型「<模型名>」授权已撤销/已清理，重载后生效`（灰）；失败 `模型「<模型名>」同步失败：<原因>`（红，`oldVersionKept=true` 且原因未写“已保留”时追加“（旧版本已保留）”）；手动无变化 `同步完成：已是最新（N 个授权模型）`，自动无变化静默；同批多模型每个模型各一条提示（每行含具体模型名）；全部带 `[YSM 平台] ` 前缀，不含完整令牌，不触发任何命令 / 自动切模。
- **代码改动**：新增 `client-mod/src/main/java/com/yesmodel/platform/client/core/SyncMessages.java`（`Level{SUCCESS,UPDATE,CLEANUP,ERROR,INFO}`、`Line(level,text)`、`installedText / updatedText / removedText / failedText / build`，纯文本构造，不依赖 Minecraft 类、不引用命令 / 网络 / 文件 API）；`ClientSyncService.deliverOutcome` 改为 `SyncMessages.build(outcome, manual)` → `colored(...)` → `deliver(...)`（只调用 `player.displayClientMessage`），移除旧 `joinNames` 拼接；`sendHelp` 末尾改为明确说明“不会自动执行任何 YSM 指令（不会自动 /ysm model reload、/ysm auth），不会自动重载 YSM、不自动切换模型、不做任何广播”。
- **测试**：新增 `client-mod/src/test/java/.../SyncMessagesTest.java` 7 项（新模型 / 更新 / 清理精确文案；失败旧版本保留追加规则与原因；同批多模型逐条可识别；手动无变化计数 / 自动无变化静默；提示不含令牌且不包含“已自动重载 / performCommand”）；原有 `ModelSynchronizerTest` 12 项（SHA-256 / 大小 / 类型校验失败保留旧模型、更新替换只留当前版本、撤销清理不碰玩家文件）与 `PlatformApiClientTest` / `SessionAndFilesTest` 等令牌 / UUID 校验测试全部不改通过。`backend/tests/test_phase2_client_contract.py` 新增断言：`SyncMessages` 精确提示措辞与“只生成聊天栏提示文本 / 不执行任何命令”；`client-mod/src/main` 不含 `performCommand / sendCommand / runCommand( / ClientCommandHandler / executeCommand / autoReload / auto_reload / AUTO_RELOAD`；`ClientConfig` 无 `reload` 配置项；`ClientSyncService` 使用 `SyncMessages.build(` 并说明“不执行任何 /ysm 指令”。**后端全量 125 passed**；**客户端 JUnit 51 passed + 1 skipped**（真实后端端到端默认跳过，单独执行 1 passed）；`mc_gradle build` **BUILD SUCCESSFUL**；`node --check app/static/app.js` 通过；产物 `client-mod/build/libs/ysm-client-0.2.0.jar`（reobf，0.2.0）。
- **文档**：根 `README.md` 新增第 18 节（旧提示文案同步更新为“只提示、不自动执行”）；`SPEC.md` 新增第 13 节并更新第 11 节提示描述；`client-mod/README.md` 顶部摘要 / §5.6 提示 / 不执行说明更新；`client-mod/MANUAL_ACCEPTANCE.md` 更新完成 / 更新 / 清理提示与“下载完成后按提示自行重载 / 切换”的验收步骤（**客户端只提示，不会自动执行 `/ysm model reload` / `/ysm auth`、不自动重载、不自动切模**）。**未执行**：真实图形 Minecraft 客户端 + YSM 手动验收。

## 最新更新（续）：阶段二测试补丁 — 开发模式真实正版 UUID 本地联调（2026-12-30，当前生效）

> 目的：Mojang API 审批未完成、真实 Microsoft OAuth 最后一步 403 时，仍能用**真实 1.20.1 正版客户端**在 `DEV_TEST_LOGIN_ENABLED=true` 本地模式完整测试客户端令牌绑定、UUID 校验、下载校验、更新替换、撤销清理。**生产（false）保持强制 Microsoft OAuth，无任何开发绕过入口（前端隐藏 + 后端 403）。** 已本地 commit、未 push。
>
> 说明：上一轮 2026-12-29 独立客户端令牌 + 可移植构建提交为 `b786185`；本轮在其上增量修改。
>
> **界面修复（2026-12-30）**：① “模拟微软验证登录”按钮由 `type="submit"` 改为 `type="button"` 并在 `bindEvents()` 中直接绑定 click + 表单 submit（`preventDefault`），`onDevSimulatedLoginSubmit` 增加防重复提交与响应校验，点击后不再整页刷新、成功持久化 JWT 并 `enterApp()`；② 系统设置「开发测试账号绑定（仅本地测试）」面板改为由 `loadSettings()` 探测 `GET /api/admin/dev-test-accounts` 的实际结果决定显隐（200 → `state.devTestAccountsAvailable = true` 渲染；生产 403 → 完全不渲染），不再依赖缓存的 dev 登录开关；③ 静态资源加版本参数 `?v=20261230` 避免旧 `app.js` 缓存。**headless Chrome + CDP 真机回归通过**（临时后端 / 数据已清理）：模拟登录点击后进入控制台且 `localStorage['yes.token']` 保存 193 字节 JWT、顶部 `RealSteve / 玩家`；管理员 TestAdmin 登录 → 系统设置可见 `#dev-test-accounts-card` 3 行 → 修改 TestUser 为 `bbbbbbbb-… / RealUser` 保存后显示已验证，`/api/auth/dev-login user` 返回新 UUID；`BROWSER_SMOKE_OK=true`。后端全量 **125 passed**；客户端 44 passed + 真实后端端到端 1 passed（默认 1 skipped）；`mc_gradle build` BUILD SUCCESSFUL；`node --check app.js` 通过。两种本地绑定真实 UUID 方法（登录页模拟验证、系统设置修改测试账号）详见根 `README.md` 第 17.4 节与 `client-mod/MANUAL_ACCEPTANCE.md`。

- **后端新增 `routers/dev_test.py`**（`auth_router` / `admin_router` 挂载于 main.py；schemas 新增 `DevSimulatedLoginRequest / DevTestAccountUpdate / DevTestAccountOut`）：所有路由第一步 `_require_dev_enabled(settings)` → `DEV_TEST_LOGIN_ENABLED=false` 一律 403 `dev_test_login_disabled`（不靠前端隐藏）。
  - `POST /api/auth/dev-login/simulate-microsoft` `{minecraft_uuid, minecraft_name}`（extra forbid）：仅开发模式。UUID 规范化（支持无连字符 / 大写）；正版名校验 `[A-Za-z0-9_]{3,16}`（422）；按已验证 UUID 查找账号——存在：必须 active 未删除（禁用 / 删除 / 待审批 403）、刷新 minecraft_name（display_name 仅默认跟随）、回填未关联授权与通知；不存在：创建 `active`、`role=player`、已验证、`!oauth!` 占位密码（不可密码登录）账号（用户名 / 显示名冲突加 UUID 后缀）；签发 JWT `TokenOut`；不请求任何外部网络；日志只记 user_id / username / minecraft_uuid。
  - `GET /api/admin/dev-test-accounts`（管理员 JWT + 开发模式）：按需种子测试账号，返回 TestAdmin / TestAuthor / TestUser 三行：`key(admin|author|user), label, username, role, status, minecraft_uuid, minecraft_name, minecraft_verified`。
  - `PATCH /api/admin/dev-test-accounts/{account}`（`account` 接受 admin/author/user 或 TestAdmin/TestAuthor/TestUser，未知 404）：body `{minecraft_uuid?, minecraft_name?}`（extra forbid）；两者必须同时非空（标记已验证 `minecraft_verified_at=utcnow()`）或同时留空（清除绑定回未验证），只给一个 422；UUID 已被其他已验证账号绑定 → 409 `minecraft_uuid_conflict`；更新默认 display_name、回填授权 / 通知；提交冲突 409 `dev_test_account_conflict`。修改后测试账号可 `dev-login` 得到真实 UUID 并生成绑定该 UUID 的独立客户端令牌；旧令牌因账号 UUID 变化自动 401。
- **生产实测**（`DEV_TEST_LOGIN_ENABLED=false`）：`simulate-microsoft`、`GET/PATCH /api/admin/dev-test-accounts*`（管理员 JWT）全部 403 `dev_test_login_disabled`；未登录 401；不创建 / 不种子任何测试账号；原 `/api/auth/dev-login` 403、`/api/auth/dev-login/options` 仍 `{enabled:false, accounts:[]}`（结构未变）。
- **Web 前端**：`index.html` 开发测试区内保留 TestAdmin / TestAuthor / TestUser 快捷按钮 + 新增模拟微软验证表单 `#dev-sim-login-form`（`#dev-sim-uuid` / `#dev-sim-name` / `#dev-sim-login-btn`），标注仅本地 / 自动化测试、仅 `DEV_TEST_LOGIN_ENABLED=true`，生产不显示且接口 403；`#oauth-login-area` 增加 `#oauth-dev-hint`（dev + OAuth 时提示真实登录审批前可能 403）；页脚过时文案“阶段一仅包含后端、数据库、API 与 Web 后台”改为 `YES Model Platform · 模型授权 · 分发 · Forge 客户端同步`。`app.js`：`renderAuthOptions()` 中 `oauth-login-area` 只由 `oauth` 控制显隐（**dev 模式不再隐藏已启用的 Microsoft 按钮**）、`dev-login-area` 只由 `dev` 控制、`oauth-login-unavailable` 仅非 dev 且未启用时显示、`oauth-dev-hint` 仅 dev && oauth 显示；`startMicrosoftOAuth` 移除 `devTestLoginEnabled` 拦截；新增 `onDevSimulatedLoginSubmit()`（调 `POST /api/auth/dev-login/simulate-microsoft`）；无任何用户名 / 密码表单。系统设置页仅 `devTestLoginEnabled === true && role === "admin"` 时加载并渲染「开发测试账号绑定（仅本地测试）」面板（`renderDevTestAccountsPanel()` / `handleSaveDevTestAccount()` / `data-action="save-dev-test-account"`，三行输入 UUID + 正版名 + 保存绑定，状态 badge，留空清除；生产不渲染且 API 403）。`styles.css` 增加 `.dev-sim-form / .dev-account-table`。
- **客户端（client-mod 0.2.0）**：`ClientSyncService` 新增 `currentGameName()`（`Minecraft.getUser().getName()`）与 `logCurrentPlayer(event)`；`/ysmplatform status` 改为显示 `当前游戏玩家：<玩家名>（Minecraft 正版 UUID：<uuid>）`（UUID 不是秘密，方便复制到网页绑定测试账号）；进入世界 / 发起令牌绑定 / 绑定成功写日志（玩家名、UUID、令牌 ID / 前缀；**绝不输出完整客户端令牌**）；正版 UUID 校验逻辑不变（令牌绑定 UUID != 当前游戏 UUID 仍 403 `client_token_uuid_mismatch`“该令牌属于其他正版账号”，不保存）。
- **测试**：新增 `backend/tests/test_dev_real_uuid_binding.py` 4 项：① 模拟微软验证登录（规范化 UUID、创建 active player 已验证账号、占位密码、同 UUID 复用不重复建号、刷新正版名、可生成绑定真实 UUID 的客户端令牌、UUID 不匹配 me/mine/download 403、非法参数 422、禁用账号 403）；② 管理员绑定 TestAuthor / TestUser / TestAdmin 到真实 UUID / 正版名（`dev-login` 返回真实 UUID、`minecraft_verified=True`、旧令牌 401、新令牌绑定真实 UUID、TestAuthor 可上传模型并按真实 UUID 授权、客户端令牌列表含模型并可下载、其他 UUID 403、绑定冲突 409、非法 / 未知账号 422 / 404、清除绑定后不能生成令牌且旧令牌 403）；③ 生产模式全部入口 403 `dev_test_login_disabled`、不创建 / 不改任何账号（只存在生产管理员）；④ Web 契约（模拟表单 / dev 提示 / 开发绑定面板 / OAuth 不再被 dev 隐藏 / 页脚通用文案 / OpenAPI 新路径）。更新 `test_platform_meta.py` 与 `test_identity_profile_oauth.py` 各 1 处旧“dev 严格隐藏 Microsoft”断言为新语义。后端全量 **125 passed**（111 + 8 + 2 + 4）。`node --check backend/app/static/app.js` 通过。客户端 JUnit 44 passed + 真实后端端到端 1 passed（本轮客户端仅改状态展示与日志；`mc_gradle build` BUILD SUCCESSFUL，jar `client-mod/build/libs/ysm-client-0.2.0.jar`）。
- **非开发者本地联调步骤**（详见根 `README.md` 第 17.4 节与 `client-mod/MANUAL_ACCEPTANCE.md`）：① 双击 `start-backend.cmd`，确认本地 `.env` `DEV_TEST_LOGIN_ENABLED=true`；② 1.20.1 Forge 47.3.0 + YSM 2.6.5 + `ysm-client-0.2.0.jar`，用**真实正版账号**进入单人世界；③ `/ysmplatform status` 记录玩家名与真实 UUID；④ 网页登录页用「模拟微软验证登录」输入该 UUID / 玩家名（或 TestAdmin → 系统设置 → 开发测试账号绑定改 TestUser / TestAuthor 的 UUID / 名称）→ 账号管理 → 客户端令牌 → 生成并复制；⑤ 游戏内 `/ysmplatform set-url http://127.0.0.1:8000` → `/ysmplatform login <令牌>` → `/ysmplatform sync`；⑥ 作者上传 / 授权该真实 UUID 后验证下载进度、完成提示、文件落到 `custom\ysm-platform\<真实UUID>\`、YSM Alt+Y 可见并手动切换；⑦ 测试令牌不匹配（另一 UUID 的令牌 → “该令牌属于其他正版账号”不保存）、令牌撤销（旧模型保留 + 提示重新生成）、哈希失败保留旧模型（改坏后端 v2 副本 1 字节 → SHA-256 不符旧版本保留）、作者更新重下替换（重启生效、只留当前版）、授权撤销只清平台目录（玩家自有 `my-own.ysm` 保留）；⑧ 生产必须 `DEV_TEST_LOGIN_ENABLED=false`、删除测试账号，等待 Mojang API 审批后再做真实 Microsoft OAuth 全链路。
- **未执行**：真实图形 Minecraft 客户端 + YSM 手动验收（仍无正版启动会话 / 无头 OpenGL 环境）；需按 `client-mod/MANUAL_ACCEPTANCE.md` 在真实客户端完成。

## 最新更新（续）：阶段二修订 — 独立客户端令牌 + 可移植构建（2026-12-29，当前生效）

> 本轮修改基于未提交的阶段二初版（复用网页 JWT 临时方案）继续增量完成，覆盖替代了初版令牌实现；已本地 commit，**未 push**（等用户之后提供临时 GitHub Token）。阶段一全部功能保留：原 111 项回归全部通过。

- **后端独立客户端令牌**：`models.py` 新增 `ClientToken` + `CLIENT_TOKEN_STATUSES`（表 `client_tokens`：id, user_id FK CASCADE, minecraft_uuid, label 默认“客户端令牌” ≤64, token_hash 唯一仅 SHA-256, prefix `ysm_client_`+随机前 8 位, status active/revoked, created_at, last_used_at, revoked_at, revoked_by_id；不存明文）；`security.py` 新增 `CLIENT_TOKEN_PREFIX/generate_client_token()/hash_client_token()/client_token_prefix()`（`secrets.token_urlsafe(32)` = 256 bit）；`schemas.py` 新增 `ClientTokenCreate / ClientTokenOut / ClientTokenCreatedOut / ClientTokenInfoOut / ClientSessionOut / ClientModelOut`；`database.py` 的 `init_database()` 经 `create_all` 幂等建新表，旧表零改动；`scripts/migrate_phase2.py` 统计追加客户端令牌数量（保留原输出子串，旧迁移测试兼容）。
- **网页管理接口 `routers/client_tokens.py`（`/api/auth/client-tokens`，只认网页 JWT `CurrentUser`，只管理自己的令牌，他人令牌按 404）**：`GET ""` 列表（元数据，无明文 / 哈希，id 倒序）；`POST ""` 201 生成（要求 `minecraft_verified=true` 且有规范化 `minecraft_uuid`，否则 403 `minecraft_not_verified`；标签可空默认“客户端令牌”、拒绝控制字符、≤64、extra forbid；明文 `token` 只在本次响应返回一次；日志只记 id / user_id / prefix / uuid）；`DELETE "/{token_id}"` 200 撤销（status=revoked、revoked_at、revoked_by_id；重复撤销 / 撤销后重新生成 → 409 `client_token_revoked`）；`POST "/{token_id}/regenerate"` 201（旧令牌立即撤销、新令牌沿用标签并绑定当前已验证 UUID、返回新明文一次；已撤销 → 409）。`main.py` 挂载新路由。
- **客户端专用接口 `routers/client.py`（`/api/client/*`）+ 鉴权依赖 `deps.get_client_token_context` / `ClientCurrent`**：只接受 `Authorization: Bearer ysm_client_...` + `X-Minecraft-UUID` 请求头；网页 JWT / 空值 / 未知格式 → 401 `client_token_invalid`（不回显令牌）；`X-Minecraft-UUID` 缺失 / 非法 → 401 `minecraft_uuid_required` / `minecraft_uuid_invalid`；令牌哈希查库且 active 未撤销 → 否则 401 `client_token_invalid`；账号存在未删除 active（删除 401 / 禁用 403 `client_account_disabled` / 未激活 403 `client_account_inactive`）；账号已验证且当前 UUID == 令牌绑定 UUID（否则 401）；请求头 UUID == 令牌绑定 UUID（否则 **403 `client_token_uuid_mismatch`“该令牌属于其他正版账号”**）；通过后更新 `last_used_at` 并提交，失败不更新。接口：`GET /api/client/me` → `{user: UserOut, token: ClientTokenInfoOut}`（无明文 / 哈希，no-store）；`GET /api/client/models/mine` → 仅令牌 UUID 的有效授权模型（active / 未到期 pending_revoke；模型 active / taken_down / 未到期 pending_delete；按 id 升序；字段 `id,name,version,source_type,file_size,sha256_hash,download_url(恒为受控地址 <base>/api/client/models/{id}/download),updated_at`；外链真实 URL / local_path 不出现；no-store）；`GET /api/client/models/{id}/download` → 再次校验该 UUID 有效授权（管理员 / 作者不绕过授权），deleted/purged 404、未授权 403 不泄露外链、上传模型 200 `application/octet-stream` 附件、外链模型鉴权后 307、no-store。**网页 JWT 在 `/api/client/*` 一律 401；客户端令牌调任何网页接口（`/api/auth/me`、`/api/models/mine`、`/api/models/mine/cards`、`/api/auth/client-tokens`、`/api/profile` 等）一律 401。**
- **Web 控制台「账号管理 → 客户端令牌」**（`backend/app/static/app.js` + `styles.css`）：移除旧 `#copy-client-token`（复制网页 JWT）按钮及其 “复制客户端令牌” 文案；新增 `#client-token-section`：名称输入 `#client-token-label` + `#generate-client-token`（`data-action="generate-client-token"`）；一次性明文框 `#new-client-token-box` / `#new-client-token-value`（仅显示这一次、归属“正版名 · UUID 后 6 位”、`data-copy` 复制的是独立客户端令牌明文、`/ysmplatform set-url` / `login` 使用指引）；令牌列表（名称、前缀、归属、创建时间、最后使用或“从未使用”、有效 / 已撤销 badge、重新生成 / 撤销按钮，撤销与重新生成用 `window.confirm` 确认）；`state.newClientToken` 仅在内存保存，离开账号管理页即清空；`clearAuth` 同步清理；新增 `handleGenerateClientToken / handleRevokeClientToken / handleRegenerateClientToken`；`loadProfile` 并行拉取 `/api/profile` 与 `/api/auth/client-tokens`。CSS 新增 `.client-token-panel / .client-token-generate / .client-token-once / .client-token-plain / .client-token-table`。
- **客户端模组 0.2.0（`client-mod/`）**：`PlatformApiClient` 重写为 `clientMe / clientMine / clientDownload`（全部带 Bearer 独立客户端令牌 + `X-Minecraft-UUID`；`cleanClientToken` 本地拒绝网页 JWT / 空值 / 非 `ysm_client_` 前缀“这不是客户端令牌：请在网页「账号管理 → 客户端令牌」生成客户端令牌（不要使用网页登录凭据）”；`client_token_invalid` → “客户端令牌无效或已被撤销，请在网页「账号管理 → 客户端令牌」重新生成并重新执行 /ysmplatform login 绑定”；`client_token_uuid_mismatch` → “该令牌属于其他正版账号”；跨源重定向同时丢弃两个头）；移除 `loginWithToken / devLogin / me / mine / openDownload` 等网页接口方法。`Session` 增加 `tokenId / tokenLabel / tokenPrefix`（仅展示用摘要）；会话文件改为 `<gameDir>/ysm-platform/sessions/<当前游戏 UUID>.json`，按游戏 UUID 分文件、不混用其他账号令牌；旧 `session.json` 在进入世界 / 登录 / 登出时自动删除。`ClientSyncService`：新增 `currentGameUuid()`（`Minecraft.getUser().getProfileId()`）与 `setPlatformUrl()`（校验并写回 `ClientConfig.PLATFORM_BASE_URL`）；`loginWithToken` 用当前游戏 UUID 调 `clientMe`，匹配才保存并立即同步，不匹配提示“该令牌属于其他正版账号，未保存令牌”，不写入不覆盖；移除 `devLogin`；`logout` 只清当前 UUID 本地令牌文件；`showStatus` 显示当前游戏 UUID、令牌标签 / 前缀 / 令牌 ID（绝不回显完整令牌）、目录与本地模型数；`runSync` 先 `clientMe` / `clientMine`，认证失败直接中止、不进入 `ModelSynchronizer` → 本地旧模型 / 清单 / 玩家自有文件完全不变；`downloadModel` 改用 `clientDownload`；原有下载校验替换、逐玩家管理目录、冷却、结果提示、YSM 目录探测逻辑保留。`ClientCommands`：新增 `set-url <url>`、注册 `/ysmplatform` 与等价别名 `/model-platform`、移除 `dev-login`；保留 `login [令牌]`、`sync`、`status`、`browser`、`logout`、`help`。`mod_version=0.2.0`，`USER_AGENT=ysm-platform-client/0.2.0 (Forge 1.20.1)`。
- **可移植构建**：`client-mod/gradle.properties` 无 `org.gradle.java.home` 未注释配置、无任何本机路径（仅注释说明 + `org.gradle.jvmargs=-Xmx3G`、`org.gradle.daemon=false`）；要求 JDK 17（运行 Gradle 8.8）/ Forge 1.20.1-47.3.0 / ForgeGradle 6.0.54 / foojay 0.7.0；本机临时移开用户级 `~/.gradle/gradle.properties` 只设 `JAVA_HOME` 指向本机 JDK 17 执行 `gradlew.bat clean build --no-daemon` → **BUILD SUCCESSFUL**（10 tasks executed）——该用户级配置仅存在于仓库外，不会提交；恢复后 `mc_gradle build` 同样成功。
- **测试与验收**：后端 **121 passed**（原 111 + `tests/test_client_tokens.py` 8 项 + 更新后的 `tests/test_phase2_client_contract.py` 2 项）；`test_client_tokens.py` 覆盖生成只显示一次明文 / 数据库只存哈希且无明文列 / 日志与列表无明文、默认与非法标签、未验证 403、客户端鉴权与 UUID 不匹配 403 精确文案、缺 / 非法 UUID 头 401、无 / 未知 / 网页 JWT 冒充 401、撤销后 401 且不更新 last_used_at、网页接口拒绝客户端令牌、只能操作自己的令牌（他人撤销 / 重新生成 404）、撤销 / 重复撤销 409、重新生成旧失效新可用沿用标签、`/api/client/models/mine` 只返回当前 UUID 有效授权（排除私有未授权 / 公开未领取 / 他人授权 / 已撤销授权）、字段契约与受控 `download_url`、外链真实 URL 与 local_path 不泄露、下载授权校验（上传 200 / 外链 307 / 未授权 403 无泄露 / 不存在 404 / UUID 不匹配 403 / 管理员不绕过 / 网页接口与客户端接口互相 401）、授权立即撤销 403 与 7 天缓冲到期后（清理未跑）403、令牌撤销 401、禁用 / 删除账号 403 / 401、OpenAPI 路径；契约测试覆盖 Web 客户端令牌 UI 生成 / 列表 / 撤销 / 重新生成 / 一次性明文且已移除复制网页 JWT 入口 + OpenAPI 6 个新路径 + client-mod 无 `/api/auth/*` / `dev-login`、只调 `/api/client/*`、含 `X-Minecraft-UUID` / `ysm_client_` / “该令牌属于其他正版账号”、无本机地址 / 无网络频道 API / 无 YSM 引用、`gradle.properties` 无未注释 `org.gradle.java.home`。`node --check backend/app/static/app.js` 通过。
- **客户端测试**：JUnit **44 passed**（`YsmFileValidatorTest` 6、`PlatformUrlTest` 5、`YsmDirectoryLocatorTest` 6、`ModelSynchronizerTest` 12、`SessionAndFilesTest` 5、`PlatformApiClientTest` 10 重写为客户端令牌契约）+ `RealBackendIntegrationTest` **1 passed**（临时 Uvicorn + 临时 SQLite / `STORAGE_BASE_DIR`、端口 8765；默认 `gradlew test` 时 45 项中 1 skipped）。端到端：作者上传两个私有模型（只授权一个给 TestPlayer UUID）→ 玩家网页生成客户端令牌 → `clientMe` → UUID 不匹配 403 精确文案 → 网页 JWT 本地拒绝 → `clientMine` 仅已授权模型且受控下载地址 → 未授权模型下载 403 → 下载安装校验 → unchanged → 作者更新 → 替换且旧版本不保留 → 重新生成令牌（旧 401、新可用）→ 撤销令牌后本地旧模型仍在 → 新令牌继续同步 unchanged → 授权立即撤销 → 只清理平台管理目录、玩家自有 `.ysm` 仍在；临时数据已删除、端口已关闭。构建产物 `client-mod/build/libs/ysm-client-0.2.0.jar`（reobf，`mods.toml` 展开 `modId="ysm_platform_client"`、`version="0.2.0"`、`loaderVersion="[47,)"`、forge `[47,)`、minecraft `[1.20.1,1.21)`；manifest `Implementation-Version: 0.2.0`）。
- **手动验收**：`client-mod/MANUAL_ACCEPTANCE.md` 给出非开发者完整清单（启动后端 / 网页、Forge 47.3.0 安装器、YSM 2.6.5-forge+mc1.20.1 Modrinth、jar 放置、TestUser / 真实账号 UUID 两种方式、网页生成令牌、`/ysmplatform set-url` / `login` / `sync` / `status`、文件目录与 YSM Alt+Y 手动切换、令牌不匹配 / 撤销令牌 / 哈希错误保留旧模型 / 作者更新替换 / 授权撤销清理平台目录、自动化已覆盖 vs 必须真实图形客户端手动确认）。**未执行**：真实图形 Minecraft 客户端 + YSM 手动验收（无正版会话 / 无头 OpenGL 环境）。

## 最新更新（续）：阶段二初版记录 — Forge 1.20.1 客户端基础（`client-mod/` 0.1.0，已被上方修订取代）

> 本轮改动位于工作区，**尚未本地提交 / 推送**（等待用户确认客户端令牌方案后再决定；用户明确要求暂不 commit / push）。**客户端令牌当前为临时方案**：复用网页登录 JWT（复制网页 localStorage 中的同一 JWT）作为客户端 Bearer 令牌，没有独立 `client_tokens` 表 / 可撤销客户端令牌；是否改为独立可按设备撤销的客户端令牌待用户决策（改动范围见交接说明）。阶段一后端 API / 数据库 / 测试契约未破坏：唯一后端目录改动是 `backend/app/static/app.js`「账号管理」个人资料页新增纯前端“复制客户端令牌”按钮，以及新增 `backend/tests/test_phase2_client_contract.py`；无后端端点 / 模型 / 迁移改动。
>
> **此后修补（仍在工作区）**：`client-mod/gradle.properties` 已移除机器相关的 `org.gradle.java.home` 硬编码（仓库中不再出现本机 JDK 绝对路径）；本机改用用户级 `~/.gradle/gradle.properties`（不在仓库内，未跟踪）提供 JDK 17 给 Gradle 8.8，文档（`client-mod/README.md`）给出 `JAVA_HOME` / 用户级配置两种可移植做法；移除后已通过 `mc_gradle build`（BUILD SUCCESSFUL）复核。

- **新增模块 `client-mod/`**：Minecraft 1.20.1 + Forge 47.3.0 仅客户端模组，modId `ysm_platform_client`，Java 17，ForgeGradle 6.0.54 + Gradle 8.8 + foojay 0.7.0，`jar.finalizedBy('reobfJar')`；`IExtensionPoint.DisplayTest.IGNORESERVERONLY`。项目 `gradle.properties` 不写任何本机 JDK 路径（Gradle 8.8 需 JDK 17–21 运行，仓库在别人机器上可直接用 `JAVA_HOME` 指向 JDK 17 或用户级 `~/.gradle/gradle.properties` 的 `org.gradle.java.home` 构建，两者均不入库；本机已用后者配置）；`build.gradle` 补全 `loader_version_range / forge_version_range / minecraft_version_range` 占位符展开值并让 `replaceProperties` 作为 `processResources` 输入。`gradle.properties` 的 `mod_description` 只放 ASCII（processResources 读取 properties 为 ISO-8859-1，中文会乱码）。
- **登录 / 令牌**：`/ysmplatform browser` 打开 `<platformBaseUrl>/admin/`；网页「账号管理」新增 `#copy-client-token`（`data-copy="${esc(state.token || "")}"`）复制当前 JWT；`/ysmplatform login [令牌]`（无参数读 GLFW 剪贴板）→ `GET /api/auth/me` 校验 `minecraft_verified=true` + 已验证 UUID → 会话（`baseUrl + token + 账号摘要`）写入 `<gameDir>/ysm-platform/session.json`（与平台地址绑定，改地址后旧令牌不发送到新地址）→ 立即同步一次。`/ysmplatform dev-login [admin|author|user]` 调 `POST /api/auth/dev-login`（仅 `DEV_TEST_LOGIN_ENABLED=true`；默认 `user`；`admin` 无 UUID 被拒）；`/ysmplatform sync`、`status`、`browser`、`logout`、`help`。令牌只在本机文件，不写日志 / 聊天栏；跨源重定向立即丢弃 `Authorization`。
- **配置**（`config/ysm_platform_client-client.toml`，CLIENT）：`platformBaseUrl` 默认 `""` 必填（http/https 绝对地址，无写死本机回环默认值）；`syncCooldownSeconds=300`（按已验证 UUID 持久化计时）；`requestTimeoutSeconds=30`；`maxDownloadBytes=268435456`；`ysmModelDirectoryOverride=""`（空=自动探测；覆盖目录必须存在）。`core/PlatformUrl` 校验并拒绝 query / fragment / userinfo；`PlatformApiClient` 统一处理受控下载重定向（≤5 跳，仅 http/https，非同源丢弃令牌）。
- **进入世界同步**：`client/ClientEvents`（`@Mod.EventBusSubscriber(value=Dist.CLIENT, bus=FORGE)`）监听 `ClientPlayerNetworkEvent.LoggingIn` → `ClientSyncService.onWorldJoined()`：未配置地址静默；无会话时每进程首次进入世界提醒一次登录；有会话则读取 `players/<uuid>.json`（`<gameDir>/ysm-platform/players/`），冷却内跳过，否则记录 `lastAttemptAt` 并在单线程守护 executor `ysm-platform-sync` 异步同步（`AtomicBoolean` 单任务）；手动同步不受冷却限制。聊天 / 动作栏提示经 `Minecraft.execute` 回客户端主线程。
- **YSM 目录动态探测**（`core/YsmDirectoryLocator`）：覆盖目录（存在）> 仅加载 `ysm`（YSM 3.x 快照）→ `<gameDir>/ysm/model` > 仅加载 `yes_steve_model`（YSM 2.x）→ `<gameDir>/config/yes_steve_model/custom` > 无法判断时按目录存在性（`ysm/model` 优先）> 都没有则提示且不创建目录。依据 YSM 官方 Wiki <https://ysm.cfpa.team/en/wiki/type/>（2.2.1 起 `custom`/`auth` 可递归子目录最多 16 层）与官方仓库 `dev/1.20` 快照说明（3.x 快照 modId `ysm`、实例目录 `<gameDir>/ysm/model`、旧目录废弃）。平台管理目录固定 `<探测到的模型目录>/ysm-platform/<已验证 UUID>/`。**不引用任何 YSM 类、不读写 YSM 配置、不调用 YSM 协议、不做广播、不自动切换**。
- **下载 → 校验 → 替换**（`core/ModelSynchronizer`，与 MC 解耦）：元数据预检（id / source_type / SHA-256 64 hex / fileSize>0 / ≤ maxDownloadBytes）→ 与清单对比（hash+size+文件名+本地存在且大小一致 → unchanged；仅改名 → 本地原子重命名不重下）→ 流式下载到 `<管理目录>/.tmp/<id>-<时间>-<随机>.part`（非 `.ysm`）→ 校验：非空 / ≤上限 / 大小 == `file_size` / SHA-256 == `sha256_hash` / `YsmFileValidator` YSGP 头预检（与后端 `is_valid_ysm_file` 同规则，v1/v2/v3；只结构预检不解密不执行）→ 全通过才 `SafeFiles.replaceFile`（旧目标先移 `.tmp/` 备份 → `ATOMIC_MOVE`/退回普通 move → 失败恢复备份 → 成功删备份）→ 改名时删旧文件（失败记 `staleFiles` 下次重试）→ 清单原子写回 `players/<uuid>.json`。任何失败删 `.part`、旧模型与旧清单保留并标记 `oldVersionKept`。最终文件名 `<id>-<清理后的名称>.ysm`，`resolveInside` 拒绝越界路径。本地每模型只留当前生效版本。
- **撤销 / 删除清理**：`/mine` 中不再出现的已安装模型只按清单文件名删除平台管理目录内文件并移出清单；清单之外的文件（含玩家自己放在 YSM 目录里的自有 `.ysm`、管理目录内未知文件）绝不删除。删除失败保留下次重试。
- **提示文案**：新模型 `模型已下载，可自行切换：<名称…>`（不自动切换）；更新 `模型已更新，重启游戏后生效：<名称…>`；清理 `授权已撤销或模型已删除，已清理平台管理目录中的模型：<…>`；失败 `模型 <名> 同步失败：<原因>`（保留旧版追加“（旧版本已保留）”）；手动同步无变化 `同步完成：已是最新（N 个授权模型）`；动作栏下载百分比 + MiB（约 150–200ms 节流）。
- **测试**：`client-mod/src/test/java` JUnit 5 —— `YsmFileValidatorTest` 6、`PlatformUrlTest` 5、`YsmDirectoryLocatorTest` 6、`ModelSynchronizerTest` 12、`SessionAndFilesTest` 4、`PlatformApiClientTest` 8（本机 `HttpServer` 桩验证真实 HTTP：登录校验 / dev-login / `/mine` 契约 / 401 文案 / Bearer 下载 / 跨源重定向去令牌 / 403·401 错误体 / 不可达平台）= **41 passed**；`RealBackendIntegrationTest` 1 项默认跳过（`-Dysm.platform.integration.url=http://127.0.0.1:8765`），本轮对临时 Uvicorn（临时 SQLite + 临时 `STORAGE_BASE_DIR`、`DEV_TEST_LOGIN_ENABLED=true`、端口 8765）执行：dev-login author/user → 作者上传私有合法 YSGP 模型 → 按 TestPlayer UUID 授权 → 客户端同步安装 + 校验 → 二次同步 unchanged → 作者更新文件 → 客户端替换且旧文件不保留 → 作者立即撤销（`confirm:true, acknowledge_immediate:true`）→ 客户端仅清理平台管理目录、玩家自有文件仍在；**1 passed**，临时数据已删除。
- **验证结果**：`mc_gradle build`（`client-mod`）**BUILD SUCCESSFUL**；jar `client-mod/build/libs/ysm-client-0.1.0.jar`（reobf 后）内 `META-INF/mods.toml` 展开为 `modId="ysm_platform_client"` / `version="0.1.0"` / `loaderVersion="[47,)"` / forge `[47,)` / minecraft `[1.20.1,1.21)`，manifest `Implementation-Version: 0.1.0`；`client-mod/JUnit` 41 passed + E2E 1 passed；后端 `pytest` **113 passed, 39 warnings**（原 111 项全部通过 + `tests/test_phase2_client_contract.py` 2 项：Web 复制令牌入口且 OpenAPI 无新增客户端端点；client-mod 主代码无 localhost/127.0.0.1、无 SimpleChannel/NetworkRegistry/ChannelBuilder/PacketDistributor 等网络 API、必需行为关键字与构建钉选齐全）；`node --check backend/app/static/app.js` 通过（使用 DSH 内置 Node：`D:\DSH NEXT\resources\runtime\x64\primary-runtime\dependencies\node\bin\node.exe`）。
- **未执行 / 限制**：未在本机启动带图形界面的真实 Minecraft 客户端 + YSM 做游戏内手动冒烟（无正版启动会话 / 无头 OpenGL 环境限制）；`runClient` 未运行。目录自动探测面向 YSM 2.2.1+ 与 3.x 快照；冷却 / 隔离目录以令牌账号已验证 UUID 为准；令牌 7 天有效、无刷新、明文存本机 `session.json`；单线程顺序下载无断点续传。详见 `client-mod/README.md`、根 `README.md` 第 15 节、`SPEC.md` 第 11 节。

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
| 阶段二：Forge 1.20.1 客户端基础模组（`client-mod/` 0.2.0，独立客户端令牌版） | ✅ 已完成（仅客户端基础） | 独立客户端令牌（网页生成 / 列表 / 撤销 / 重新生成，只存哈希、明文只显示一次，绑定已验证正版 UUID；客户端携带 Bearer 令牌 + `X-Minecraft-UUID`，UUID 不匹配 403“该令牌属于其他正版账号”）、`set-url` / `login` / `sync` / `status` + `/model-platform` 别名、进世界按当前游戏 UUID 冷却同步、`/api/client/models/mine`、YSM 目录动态探测、逐玩家隔离目录、下载进度、临时下载 → 大小 / SHA-256 / YSGP 头校验 → 原子替换、失败 / 令牌撤销保留旧模型、本地只留当前生效版、更新提示重启、授权撤销只清平台管理目录、完成提示只显示文本（不自动执行任何 `/ysm` 指令 / 不自动重载 / 不自动切模）；无广播 / 无 YSM 协议 / 无服务端插件；构建 SUCCESSFUL（含可移植构建），JUnit 51 passed + 1 skipped（含 `SyncMessagesTest` 7；真实后端 E2E 单独执行 1 passed），后端 125 passed |
| 原阶段三：单人/局域网客户端广播 + YSM 协议适配 | ❌ 取消 / 降级为远期可选（不再作为主线） | 不再研究、不实现、不发送 YSM 网络数据包 / 频道；禁止臆造协议 / 频道 / payload；没有 `ysm-adapter`。原因：本地模型无法可靠 DRM，强制广播是假安全，风险高收益低 |
| 新阶段三：Spigot/Paper 1.20.1 服务端插件 | ⏳ 待开始（先调研；仅规划，不实现） | 面向正版在线独立服务器（`online-mode=true`，服务端 UUID 可信）；规划 `config.yml` `api_base_url / api_key / 超时 / 缓存`、`PlayerJoinEvent` 异步 `X-API-Key` 调 `GET /api/users/lookup/{uuid}`、缓存 / 日志 / 可选通知；不伪造 YSM 网络包；不绕过客户端 / 不做假安全；当前无 `server-plugin/` 目录与代码 |
| 原阶段四：Forge 服务端模组 | 远期可选社区扩展（非主线） | 不作为主线，不要求本次设计；当前无实现 |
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
cd <项目根目录>
.\start-backend.cmd
```

等价手动命令：

```powershell
cd <项目根目录>\backend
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

最近一次执行结果（阶段二修订后）：**121 passed**（阶段一原 111 项全部通过 + `tests/test_client_tokens.py` 8 项 + 更新后的 `tests/test_phase2_client_contract.py` 2 项；警告来自 FastAPI / Starlette / PyJWT 测试依赖的弃用或测试伪造短密钥提示，不是失败）。外部微软认证链由 `tests/test_microsoft_oauth.py` 的 `httpx.MockTransport` 完整模拟，无需真实微软账号、Token 或网络。测试文件列表见顶部“最新更新”。

阶段二客户端（`client-mod/`）：

```powershell
cd client-mod
.\gradlew.bat build      # BUILD SUCCESSFUL；产物 build/libs/ysm-client-0.2.0.jar（reobf）
.\gradlew.bat test       # 44 passed, 1 skipped（真实后端端到端默认跳过）
# 真实后端端到端：先以临时库 + DEV_TEST_LOGIN_ENABLED=true 启动后端（见 client-mod/README.md），然后
.\gradlew.bat test "-Dysm.platform.integration.url=http://127.0.0.1:8765" --tests "*RealBackendIntegrationTest"
```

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
6. **阶段二已完成（仅客户端基础）；路线已调整：原阶段三客户端广播取消 / 降级，新阶段三 Spigot/Paper 服务端插件待开始（先调研）**：`client-mod/` 实现独立客户端令牌、UUID 校验、进世界按已验证 UUID 冷却同步、`/api/client/models/mine`、YSM 目录动态探测、逐玩家隔离目录、下载进度、临时下载 → 类型 / 大小 / SHA-256 校验 → 成功再替换、失败保留旧模型、本地只留当前生效版、撤销 / 删除只清平台管理目录、只显示完成提示（不自动执行 `/ysm model reload` / `/ysm auth` 或任何 YSM 指令、不自动重载、不自动切模）；平台地址完全可配置（无写死本机地址），未做广播、未碰 YSM 协议、未创建 `server-plugin` / `ysm-adapter`。**原阶段三「单人 / 局域网客户端广播 + YSM 网络协议适配」已取消 / 降级为远期可选**（原因：本地文件无法可靠 DRM、强制广播是假安全、风险高收益低；不再研究、不实现、不发送 YSM 网络数据包 / 频道，禁止臆造协议 / 频道 / payload）。**新阶段三主线为 Spigot/Paper 1.20.1 服务端插件**（仅规划、待开始）：面向正版在线独立服务器（`online-mode=true`，服务端 UUID 可信），规划 `config.yml` `api_base_url / api_key / 超时 / 缓存`、`PlayerJoinEvent` 异步 `X-API-Key` 调 `GET /api/users/lookup/{uuid}`、缓存 / 日志 / 可选通知玩家；不伪造 YSM 网络包，如需 YSM 生效 / 刷新先调研 YSM 1.20.1 服务端已有命令 / 权限 / 配置，再决定安全调用或提示方式；插件只做查询与辅助，服主限制未授权模型使用按 YSM 原生权限 / 配置处理，不做客户端绕过或假安全。原阶段四 Forge 服务端模组为远期可选社区扩展（非主线，不要求本次设计）。其他边界：强制正版在线，不做离线 / 盗版；不做平台交易 / 支付 / 订单 / 抽成；开源默认不含个人微软配置；生产 `DEV_TEST_LOGIN_ENABLED=false`；Mojang API 审批前真实 OAuth 最后 403 属正常。当前无 `server-plugin/` 目录与代码。阶段二未在本机跑图形化真实客户端冒烟，自动化与真实后端端到端结果见顶部与 `client-mod/README.md`。
7. **外部等待项**：Minecraft API 访问审批（<https://aka.ms/mce-reviewappid>）尚未完成；通过前真实 OAuth 最后一步 403 属正常，本地 / 自动化用 MockTransport 与开发测试登录验证。
8. 其它：外链自动哈希有 SSRF 面（可关闭 `REMOTE_HASH_ENABLED`）；外链不代理内容；上传没有 MIME/扩展名白名单；Web JWT 存 localStorage，生产应上 HTTPS/CSP；不保存 refresh token，无服务端 JWT 吊销列表。

## 7. 关键文档与入口

- `README.md`：完整使用、配置、OAuth / 存储部署指南、限制与参考资料。
- `client-mod/README.md`：阶段二 Forge 1.20.1 客户端模组：安装 / 配置 / 命令 / 登录流程 / YSM 目录探测 / 下载校验替换规则 / 安全说明 / 构建与测试 / 已知限制。
- `docs/ACCEPTANCE.md`：手工验收 / 排查走查。
- `PROGRESS.md`：本交接快照。
- `SPEC.md`：当前真实状态规格与未开始路线图。
- `backend/scripts/migrate_storage.py`：存储迁移脚本。
- `start-backend.cmd`：Windows 一键启动。

---

## 附录：README 重构前全文归档（保留全部旧版技术事实与开发日志）

> 以下为 `README.md` 重构为项目门面前的全文原样归档（含阶段一/二/三历史细节、旧版测试/验收记录、历史路线与配置说明），仅作为技术档案保留；新的项目门面请阅读 `README.md`。

# YSM 模型授权与分发平台

> **收尾修改已完成（2026-12-30，本地提交不 push）**：后端增量新增**账号永久删除（硬删除）**、**API Key 永久删除**、**真实管理员提升与关闭开发测试登录**。账号硬删除接口 `DELETE /api/admin/users/{user_id}/permanent`（仅管理员，强二次确认：勾选永久删除 + 输入用户名 / Minecraft 名 / 用户 ID；真正物理删除 users 行并清理 client_tokens、通知、OAuth 兑换码，授权按 player_uuid 保留、user_id 置空；最后一个活跃管理员 / 作者仍有模型（含受 RESTRICT 审计外键保护的历史模型行）拒绝；管理员可删自己但仅当还有其他活跃管理员，前端额外警告并在成功后退出登录；软删除与恢复保留）。API Key 永久删除接口 `DELETE /api/admin/api-keys/{key_id}`（仅管理员，强二次确认；启用中 / 已禁用均可删除，立即失效、列表消失、后续请求 401）。`BOOTSTRAP_ADMIN_MINECRAFT_UUID` 现在除首次创建外，还会在 OAuth 登录成功时提升同 UUID 已存在活跃账号，并在应用启动时对已存在 active/已验证账号执行管理员提升；新增安全一次性修复命令 `python -m app.cli promote-admin --minecraft-uuid <uuid>` / `scripts/promote_admin.py`。本地 ignored `.env` 已置 `DEV_TEST_LOGIN_ENABLED=false`、`SEED_TEST_ACCOUNTS=false`、`BOOTSTRAP_ADMIN_MINECRAFT_UUID=f6bf60f6-3856-4afd-a8e4-1249e8210bb2`；本地 SQLite 活跃账号 `ambiel_f6bf60`（显示名 / 正版名 `Ambiel`，已验证 UUID）已是 admin，测试账号数据与开关代码保留，OAuth 配置未改动。后端全量回归 **157 passed, 52 warnings**；新增/扩展测试见第 28 节。

> **部署适配已完成（2026-12-30，本地提交不 push）**：后端增量适配 **EdgeOne Pages Python 云函数 + Neon PostgreSQL + Cloudflare R2**。唯一 FastAPI 云函数入口 `cloud-functions/[[default]].py`（根级 catch-all，保留现有 `/api/*` 与 `/admin` 路径）、云函数依赖 `cloud-functions/requirements.txt`（Python 3.10 兼容锁定）、`edgeone.json`（`maxDuration=120` + `includeFiles` 打包 `backend/app` 源码与静态资源）；本地 `uvicorn main:app --reload`（仓库根目录，SQLite + 本地 `backend/storage/`）。数据库读取 `DATABASE_URL`：未设置回退 SQLite，`postgres://` / `postgresql://` / `postgresql+asyncpg://` 自动规范为 `postgresql+psycopg://`，Neon pooled 用于应用运行时、`DATABASE_URL_UNPOOLED` 用于 `python -m app.cli migrate-db` / `backend/scripts/migrate_db.py` 一次性建表迁移；PostgreSQL 连接池小池 + `pool_pre_ping` + 定期回收 + 连接超时，非 SQLite 启动不执行 DDL。存储抽象 `app/services/object_storage.py`：本地 `LocalObjectStorage` 为默认；四个 `R2_*` 环境变量齐全时切换私有桶 `R2ObjectStorage`（boto3 `endpoint_url=R2_ENDPOINT`、`region_name="auto"`、流式 `upload_fileobj`、校验后保存对象 key 至数据库、普通下载 307 短时预签名 URL、Forge 服务端模组受控下载由后端代理流返回 200 原始字节）；外链模型仍只存 URL；R2 模式不访问本地存储目录，缺项启动失败不静默回退。现有阶段一/二/三功能与 `client-mod/`、`server-mod/` 逻辑不变；后端全量回归 **148 passed, 46 warnings**（原 139 + 9 项部署适配测试）。完整部署步骤、环境变量清单、Neon 迁移、R2 私有桶/CORS 与本地/线上差异见第 27 节；详见 `PROGRESS.md` 顶部部署适配条目。

面向 Minecraft 1.20.1 Forge + YSM 生态的模型授权平台。已实现**阶段一后端与 Web 后台**（含 Microsoft OAuth 2.0、存储安全迁移、公开市场、封面、版本、软删除 / 7 天缓冲、站内通知与管理员补充）、**阶段二 Forge 1.20.1 客户端基础模组**（`client-mod/` 0.2.0，保持不变：独立客户端令牌 / 个人授权模型下载 / 校验替换 / 只提示不执行 YSM 指令；见 `client-mod/README.md`）与**阶段三 Forge 1.20.1 服务端模组 Phase 3B + 3C**（`server-mod/` **0.3.0**，modId `ysm_platform_server`：仅专用服务器；服务端可信 UUID + 平台 API Key 进服查询 → 自动下载 / 校验 / 原子放置平台管理模型到服务端 YSM `auth/ysm-platform/` → 自动以服务端控制台权限调用 YSM 2.6.5 原生 `ysm auth <玩家> add|remove "<model_id>"` 与批量合并 `ysm model reload`；作者更新自动替换刷新；**Phase 3C 无人授权平台管理模型宽限期自动清理**：只追踪本服来过 / 查询过的已知玩家，引用归零 → `pending_cleanup`（默认 3 天宽限）→ 到期再次确认无引用 / 无在线授权残留后删除平台管理副本与 YSM auth 残留并合并一次 reload；`cleanup status|run|cancel`；不碰服主手动文件 / 授权 / 客户端 / 后端源文件；不做 DRM / 不伪造 YSM 协议 / 不开自定义频道；见 [server-mod/README.md](server-mod/README.md)、[STAGE3_RESEARCH.md](STAGE3_RESEARCH.md) 与第 25、26 节）。**Paper/Spigot 服务端插件路线已取消并物理删除（`server-plugin/` 于清理提交 `28b2a66` 删除，后端 `include=version` 增量已回退）。**

**阶段三当前状态（2026-12-30 Phase 3C，已实现并本地提交，不 push）**：Phase 3A 查询 / 缓存 / 管理员命令与 Phase 3B 自动下载 / 校验 / 原子放置 / 自动 `ysm auth` / 合并 `ysm model reload` / 更新替换保留；Phase 3B 的“撤销时立即删无引用平台文件”已被 Phase 3C **宽限期清理队列**取代。**Phase 3C 规则**：已知引用来自本服务端成功 lookup 过的玩家 UUID 最新授权结果（进服 / 退出 / 管理员 `/ysmplatform lookup` / 手动 sync 更新在线与引用；退出不移除已知授权引用，只更新在线状态）；平台管理模型读取 / 待清理对象仅来自本服 `config/ysm_platform_server_manifest.json`；引用数变为 0 → 标记 `pending_cleanup` 记录 0 引用时间与到期时间（**不立即删**）；宽限期内恢复任一已知授权引用 → 取消待清理；到期清理前再次确认引用仍为 0、清单路径在 `auth/ysm-platform/platform-<数字>.ysm` 内、无在线平台 YSM auth 残留（残留玩家必须在线才用真实 `ysm auth <玩家名> remove "<YSM模型ID>"`；离线残留延后到玩家上线 / 下次检查，不假造离线目标）；删除平台管理副本（缺失视为已清理）并移除清单；多个到期模型处理后合并一次 `/ysm model reload`；删除失败保留待清理稍后重试；绝不删服主手动文件 / 手动授权 / 客户端 / 后端源文件；不修改 `.ysm`、不碰 `<free>` / `<hash>`、不做客户端广播 / 原生协议伪造。**新增配置默认值**：`auto_cleanup_enabled=true`、`cleanup_grace_days=3`（0..3650，可为小数如 0.001 ≈86 秒用于测试；不会在归零同一刻立即删除）、`cleanup_check_interval_hours=6`（0.0001..168，支持小数）、`cleanup_on_server_stop=false`；`keep_unreferenced_models=true` 为永久保留覆盖（零引用不进入待清理、不自动删除）；`auto_cleanup_enabled=false` 时定时 / 进服退出 / `cleanup run` / stop 均不删除。**限制**：只追踪本服来过 / 查询过的已知玩家，“无人授权 / 引用为 0”仅指本服已知玩家中无有效引用，不代表全站所有注册用户均无授权；无法观察 / 不会删除服主手动授权的在线占用；离线玩家平台 auth 残留需其上线后清理。命令新增 `/ysmplatform cleanup status`（待清理模型 / 剩余宽限期 / 已知引用数）、`cleanup run`（只执行已到期清理，仍遵循宽限期 / 清单 / 引用 / 保留与清理开关）、`cleanup cancel <model>`（取消待清理并固定直到未来新授权循环）。**顺带确认**：仓库无 `server-plugin/` 残留（已物理删除，无跟踪 / 未跟踪文件）；全仓源码无修改 `.ysm` `<free>` / `<hash>` 标签的代码（仅只读校验 YSGP 文件头 / 哈希）；登录页 / FastAPI 描述 / 静态资源中原“阶段一 · 后端 + API + Web 后台”等过时文案已改通用说明；`.gitignore` 已忽略数据库 / storage / uploads / `.env` / Gradle 缓存与 run 目录 / `*.ysm` / 密钥，无本机 JDK 路径入库；`client-mod/` 未改，后端仅改过时文案（无 API 业务变更；Phase 3B 139 项回归基线仍通过）。详见第 25、26 节与 `server-mod/README.md`、`STAGE3_RESEARCH.md`。

![登录页（启用 Microsoft OAuth 时）](docs/screenshots/login.png)

## 1. 当前能力与验收结果

| 模块 | 状态 | 说明 |
| --- | --- | --- |
| Microsoft OAuth 登录 / 注册（强制） | ✅ | 生产 / 默认登录与注册只允许 Microsoft OAuth；`GET /api/auth/microsoft/login` → 微软授权页 → 固定回调 `/api/auth/microsoft/callback` → Microsoft token → Xbox Live → XSTS → Minecraft Services profile → 自动绑定正版 UUID 与玩家名并标记已验证；首次 OAuth 自动建号（不重复建号），每次登录同步 `minecraft_name`，`display_name` 默认取 `minecraft_name` |
| 授权码 + PKCE | ✅ | 始终使用 `response_type=code`、`code_challenge_method=S256`、一次性 `state`；不依赖 Client Secret |
| 可选 Client Secret | ✅ | 仅机密 Web 应用需要时填写；Fernet 认证加密入库，界面掩码，API 永不回传明文 / 密文，日志不记录 |
| 后台 OAuth 配置 | ✅ | 仅管理员可读写；保存在数据库 `system_settings`，保存立即生效，无需重启；无任何代码 / `.env` 默认 Client ID / Tenant ID / Redirect URI |
| 未配置 / 关闭行为 | ✅ | 登录页只显示 Microsoft 登录暂未启用的配置提示（绝不回退本地密码登录 / 表单 / 注册 tab）；直接访问发起地址返回 503；后台显示未配置或不完整缺项。已启用且配置完整时显示可点击的 Microsoft 登录按钮 + 首次登录身份选择 |
| 正版 UUID 验证 | ✅ | OAuth-only 账号 `minecraft_verified_at` 非空；历史手填 UUID 的账号保持未验证，不能作为玩家使用 `/models/mine` 或受控下载 |
| 密码登录 / DEV_TEST_LOGIN | ✅ | **默认 false / 生产强制 Microsoft OAuth**：本地密码登录、账号注册、管理员重置密码入口全部停用（403）；登录页严格条件渲染：生产只显示 Microsoft OAuth 入口，`DEV_TEST_LOGIN_ENABLED=true` 时只显示 TestAdmin / TestAuthor / TestUser 快捷按钮 + “仅本地 / 自动化测试”说明，**两种模式都不显示通用用户名 / 密码表单与登录 / 注册账号 tab**（开发模式接口仍兼容旧自动化测试，但 UI 不提供密码表单）。历史 `password_hash` 字段保留不破坏数据 |
| 账号资料 / 正版标识 | ✅ | `display_name` 可改（唯一、长度、保留词 / 敏感冒用词 / 非法字符校验），`bio` 作者可编辑；`minecraft_uuid` / `minecraft_name` / 角色不可自行修改；展示 `正版验证 minecraft_name · UUID 后 6 位`；侧边栏「账号管理」个人资料页；`BOOTSTRAP_ADMIN_MINECRAFT_UUID` OAuth 初始化管理员 |
| 作者公开资料页 | ✅ | 新增 `GET /api/authors/{id}` + 前端路由 `/authors/{id}`：display_name、正版验证标识（minecraft_name · UUID 后 6 位）、bio、公开模型卡片；只展示 `is_public=true AND status=active` 模型；禁用 / 删除 / 待审批 / 非作者 404；不返回完整 UUID、登录名、下载地址、哈希、私有模型；模型管理卡片 / 市场卡片 / 详情 / 我的授权 / 作者资料页作者名均可点击跳转（hover 反馈） |
| 手动 UUID 授权 / 来源 | ✅ | 作者授权管理明确提供“手动填写 Minecraft UUID 授权”：标准 36 位或 32 位无连字符自动规范化；不要求目标已注册账号；重复有效授权 409；`authorizations.source` = `manual_uuid` / `self_claim`，`is_linked_user` 仅表示已 / 未绑定平台账号；兼容现有立即 / 7 天缓冲撤销与二次确认；lookup 按 player_uuid 查询，未注册 UUID 也可查到 |
| 作者拥有完整玩家功能 | ✅ | 作者侧栏同时显示 **玩家中心**（模型市场 / 我的授权 / 消息通知）与 **作者工作台**（我的模型 / 账号管理）；作者可访问 `/api/models/mine`、`/api/models/mine/cards` 并自助领取公开模型；普通玩家仍不能调用作者接口（403） |
| 公开市场领取状态 | ✅ | 市场列表 / 详情按当前已验证 UUID 返回 `is_authorized`；已授权按钮置灰“已领取”，未授权可“自助领取授权”；后端重复领取返回 200 + `already_authorized:true`（明确已授权提示），不新增授权行；缓冲待撤销期间仍视为已授权且 claim 不重置撤销计划；个性化市场响应 `Cache-Control: no-store` |
| Minecraft 正版头像 | ✅ | 基于已验证 `minecraft_uuid` 生成（不请求微软头像）：主 `https://minotar.net/helm/{uuid}/64.png`、回退 `https://crafatar.com/avatars/{uuid}?size=64&overlay`，模板可经 `AVATAR_PRIMARY_URL_TEMPLATE` / `AVATAR_FALLBACK_URL_TEMPLATE` 配置；后端 `/api/avatars/{user_id}` 代理并按用户短时缓存成功 / 失败；两端失败返回 404，前端 `onerror` 回退字母占位不报 JS 错误；顶部账号区、个人资料、公开作者页、用户 / 作者列表均显示头像 |
| 搜索区 / 登记模型弹窗 UI | ✅ | 市场搜索输入框 / 排序下拉 / 搜索按钮统一深色主题、高度 46px、圆角 12px、边框 / 背景 / 内边距 / 字体 / 占位符颜色，说明独立一行不与输入框重叠，窄屏自动换行；登记模型文本域样式统一、封面自定义深色文件选择并显示已选文件名 / 未选择文件 |
| 模型 / 授权 / API Key / 下载 | ✅ | 阶段一能力保留：上传与外链自动哈希、UUID 授权、`/models/mine`、`/api/users/lookup`（X-API-Key）、受控下载、API Key 哈希存储 |
| 存储设置与安全迁移 | ✅ | 后台“系统设置 → 存储设置”共同管理 `storage_root`（默认 `./storage`）；固定 `models/`、`covers/`、`tmp/`；保存时规范化路径、自动创建、可写探测、拒绝穿越 / 系统关键目录 / 源码与 Web 静态目录；修改已有上传的根目录必须走复制 → SHA-256/大小校验 → 单事务更新相对 `local_path` 与配置；失败回滚保留旧配置与原文件；外链模型不迁移 |
| 上传限制 / 封面（增量） | ✅ | 模型仅 `.ysm` 并检查 YSGP v1/v2/v3 文件头防伪装，随机 ID 命名；默认最大 20MB（后台可配，超限 413）；封面单张 jpg/png/webp 文件头校验、默认最大 5MB（可配）、独立 `covers/` 接口、替换删旧、无图占位 SVG |
| 模型字段 / 更新 / 版本（增量） | ✅ | `description, version（缺省“未标注”）, is_public（必填）, cover_image_path, created_at, updated_at`；作者可更新元数据、更新外链、重新上传 `.ysm`；自动重算 sha256 / size / updated_at；版本记录永久保留，旧文件按“最近 3 个旧版本 / 最近 30 天”可配置策略清理 |
| 公开模型市场（增量） | ✅ | 匿名列表 / 详情 / 搜索 / 分页 / 排序；登录且 Minecraft UUID 已验证的用户可自助领取公开模型授权，无需作者审批，幂等；私有 / 下架模型 404 不泄露 |
| 取消公开 / 软删除 / 7 天缓冲（增量） | ✅ | 取消公开必须选保留或撤销已有授权；删除模型与撤销授权支持立即执行或 7 天缓冲（期间可取消）；状态标记、通知、定时清理（默认每 300 秒 + 管理员手动接口），版本记录永久保留 |
| 站内通知（增量） | ✅ | 授权 / 删除 / 缓冲开始、到期、取消 / 下架 / 转移等事件写入通知；用户列表、未读数、单条已读、全部已读；未关联账号 UUID 的通知在 OAuth 验证绑定后可见 |
| 管理员补充（增量） | ✅ | 用户管理（UUID 验证状态、已授权模型、取消授权、禁用、重置密码、修改、软删除；**2026-12-30 修复：已软删除账号也在用户管理列出，可由管理员「恢复账号」**）、作者管理（模型数、审批 / 禁用 / 修改 / 删除）、模型管理（版本 / 公开 / 状态 / 授权数 / 下架 / 恢复 / 转移作者 / 删除）、删除撤销队列、通知记录、不能删除最后一个管理员、删除作者前必须处理模型 |
| 账号 UUID 占用修复 / 软删除恢复 | ✅ | 2026-12-30：`users.minecraft_uuid` 唯一约束改为部分唯一索引 `uq_users_minecraft_uuid_active(minecraft_uuid) WHERE deleted_at IS NULL`；软删除墓碑不再占用 UUID，可重新 OAuth 注册 / 绑定；新增管理员 `POST /api/admin/users/{id}/restore`，恢复 active 并保留原角色 / UUID / 授权 / 令牌；详见第 22 节与 `SPEC.md` 第 16 节 |
| 阶段二：Forge 1.20.1 客户端基础（`client-mod/` 0.2.0，独立客户端令牌版） | ✅ 已完成（仅客户端；无广播 / 无 YSM 协议 / 无服务端插件） | 独立客户端令牌（网页生成 / 列表 / 撤销 / 重新生成；明文只显示一次；只存哈希；绑定已验证正版 UUID；客户端请求 Bearer 令牌 + `X-Minecraft-UUID`，UUID 不匹配 403“该令牌属于其他正版账号”）；进入世界按当前游戏 UUID 冷却同步、`/api/client/models/mine`、YSM 目录动态探测（2.x `config/yes_steve_model/custom` / 3.x `ysm/model`）、逐玩家隔离目录 `ysm-platform/<UUID>/`、下载进度、临时文件 → 大小 + SHA-256 + YSGP 头校验 → 原子替换、失败保留旧模型、本地只留当前生效版本、令牌失效保留本地旧模型、授权撤销只清平台管理目录；**只给明确提示，不自动执行任何 `/ysm` 指令、不自动重载、不自动切换模型**。详见第 16、18 节 |
| 原阶段三：单人 / 局域网客户端广播 + YSM 协议适配 | ❌ 取消 / 降级为远期可选（不再作为主线） | **不再研究、不实现、不发送 YSM 网络数据包 / 频道**；禁止臆造 YSM 协议、频道名或 payload；不创建 `ysm-adapter`。原因：模型文件下载到本地后客户端侧无法做可靠 DRM；单人 / 局域网强制广播属于假安全；风险高、收益低；本地文件控制权在玩家手里，局域网靠自觉。详见第 20 节 |
| 阶段三旧路线（已废弃并物理删除）：Paper/Spigot 1.20.1 服务端插件（`server-plugin/` 0.3.0） | ❌ 路线取消 / 代码已删除 | 使用独立清理提交 `28b2a66` 执行 `git rm -r server-plugin/` 物理删除（含构建产物，不重写历史）；后端 `include=version` 增量及测试已回退。旧 Paper 路线不再开发 / 构建 / 使用；历史存档见第 21 节与 git 历史 |
| 新阶段三：Forge 1.20.1 服务端模组 / 兼容层（`server-mod/` 0.2.0，modId `ysm_platform_server`） | ✅ Phase 3B 已完成（Phase 3A 查询基础保留） | 独立 Forge jar，仅专用服务器启用（Forge 47.3.0 基线，JDK17 / ForgeGradle 6.0.54 / Gradle 8.8）；进服查询 / TTL 缓存 / 去重 / 限流 / 可选仅提示在线 OP 保留；**新增自动下载校验原子放置到 YSM `auth/ysm-platform/`、自动调用真实 YSM 2.6.5 原生命令 `ysm auth <玩家名> add|remove "<model_id>"`、批量合并 `ysm model reload`（先重载后授权）、更新替换 / 撤销清理 / 平台清单 / 三开关默认开启 / `keep_unreferenced_models`**；`/ysmplatform lookup|sync|rescan|status|reload`；后端新增 `/api/server/lookup` + 受控下载；**不做 DRM、不伪造 YSM 协议、不开自定义频道、不改 `client-mod/`、不自动切模、不碰服主手动文件 / 授权**；YSM 原生同步与 issue #444 待真实多客户端手动验收。详见第 25 节与 `server-mod/README.md` |
| 原阶段四：Forge 服务端模组 | ✅ 已并入阶段三（Phase 3A/3B 已完成） | 即当前 `server-mod/`；不再仅是远期可选 |
| 阶段三 Phase 3C 增量：无人授权平台管理模型宽限期自动清理 | ✅ 已完成（`server-mod/` 0.3.0） | 保留 Phase 3B 查询 / 下载 / 自动 YSM 授权 / 合并刷新；新增已知引用追踪（仅本服成功查询过的玩家）、零引用进入 `pending_cleanup`（默认宽限 3 天，恢复引用取消）、到期再次确认引用为 0 / 路径合法 / 在线 YSM auth 残留清理；离线残留延后；删除失败保留待清理重试；删除平台管理副本与清单并合并一次 `/ysm model reload`；配置 `auto_cleanup_enabled / cleanup_grace_days / cleanup_check_interval_hours / cleanup_on_server_stop`；保留 `keep_unreferenced_models`；命令 `/ysmplatform cleanup status|run|cancel <model>`；不删服主文件 / 手动授权 / 客户端 / 后端源文件；不碰 `.ysm` 标签；详见第 26 节 |

**本次自动化结果（实际运行）**

- **阶段三 Phase 3C 结果（2026-12-30，当前）**：`server-mod` 0.3.0 构建 **BUILD SUCCESSFUL**、JUnit **77 passed**（0 failed / 0 skipped；Phase 3B 64 项保留并适配新清理语义 + 13 项 Phase 3C 新增 / 扩展：引用归零→pending、宽限期恢复取消、再次归零重置、到期删除、在线残留 YSM auth remove + 合并单次 reload、离线残留延后到上线清理、删除失败保 pending 重试、清理开关 / keep 保留 / stop 选项、定时 / 进服 / 退出触发、cancel 固定、旧清单迁移与 pending 字段持久化、管理员 cleanup 命令与 lookup 引用更新）；后端回归（仅登录页 / 描述过时文案改通用说明，无 API 逻辑变更）**139 passed, 46 warnings**；客户端未改强制重跑 **51 passed + 1 skipped**；`node --check backend/app/static/app.js` 通过；真实 Forge 1.20.1-47.3.0 专服 + 实际 YSM 2.6.5 jar 上 Phase 3C 0.3.0 冒烟结果见第 26 节。产物 `server-mod/build/libs/ysm-platform-server-mod-0.3.0.jar`。
- **阶段三 Phase 3B 历史结果（2026-12-30，已由 Phase 3C 扩展）**：后端全量 **139 passed, 46 warnings**（Phase 3A 回退后的 135 + 新 `tests/test_stage3b_server_download.py` 4 项：服务端 lookup 完整元数据与旧契约不回归 / 外链只对已授权 API Key lookup 披露 / 受控下载鉴权与生命周期 / 缺失文件 404 不泄露路径）；`server-mod` `mc_gradle clean` + `build` **BUILD SUCCESSFUL**，JUnit **64 passed**（配置 7 / lookup 14 / 下载校验 4 / 清单 3 / 同步授权合并重载撤销 14 / 管理员命令 11 / 运行时与离线守卫 11；0 failed / 0 skipped），产物 `server-mod/build/libs/ysm-platform-server-mod-0.2.0.jar`；真实 **Forge 1.20.1-47.3.0 正式 Installer 专服 + 实际 YSM 2.6.5 jar** 临时冒烟（用后清理）：YSM 加载并扫描平台模型（`cache/server` 26→27）；RCON 实证 `ysm model reload` 控制台可用且异步约 1s 完成、模型 ID 含 `/` 必须加引号；Phase 3B `status` 显示 YSM 已加载 2.6.5、平台管理模型=1；`rescan` 删除无引用平台模型并触发一次真实重载、约 1s 捕获日志完成、状态回到待刷新 0 / 重载中 false、缓存 26；`reload` 正常；`client-mod` 强制重跑 **51 passed + 1 skipped**、BUILD SUCCESSFUL（未改）；`node --check backend/app/static/app.js` 通过。详见第 25 节与 `server-mod/README.md`。
- **阶段三 Phase 3A 历史结果（2026-12-30，已由 Phase 3B 扩展取代其“不下载/不执行 YSM”范围）**：清理提交 `28b2a66` 物理删除 `server-plugin/` 并回退后端 `include=version`；当时后端 **135 passed**、`server-mod` **39 passed** / 产物 0.1.0、Forge `gradlew runServer` 冒烟；保留为历史记录，详见第 24 节。
- **阶段三路线纠正（2026-12-30，历史：仅文档 + 调研时点）**：当时旧 Paper 路线取消、`server-plugin/` 仅标废弃未删除，新阶段三改为 Forge 服务端模组且尚未实现；随后由清理提交 `28b2a66` 与 Phase 3A 实现提交完成，最终状态以上一条 / 第 24 节为准。详见第 23 节存档。
- **阶段三旧 Paper 路线（2026-12-30，已废弃并删除；历史测试记录）**：当时 `server-plugin` 构建 **BUILD SUCCESSFUL**、JUnit **42 passed**，Paper 1.20.1 build 196 临时冒烟通过，后端全量曾为 128 passed；该路线已取消且代码/测试已删除，相关结果仅存档于第 21 节与 git 历史，不代表当前阶段三交付。
- **阶段二测试补丁（2026-12-30，开发模式真实正版 UUID 本地联调）**：后端全量回归 **125 passed**（阶段一原 111 项 + 客户端令牌 8 项 + 阶段二契约 2 项 + 新增 `tests/test_dev_real_uuid_binding.py` 4 项；原有 2 项登录页二选一契约按新需求更新为“dev 模式也可同时显示已启用的 Microsoft 按钮”）；`client-mod` 编译与测试 **BUILD SUCCESSFUL**，客户端 JUnit **44 passed** + 真实后端端到端 **1 passed**（默认 45 项中 1 skipped）；构建产物 `client-mod/build/libs/ysm-client-0.2.0.jar`（reobf，0.2.0；`gradle.properties` 仍无任何本机 JDK 路径）；`node --check backend/app/static/app.js` 通过。详见第 17 节。
- **阶段二修订（2026-12-29，独立客户端令牌 + 可移植构建）**：后端全量回归 **121 passed**（原 111 项全部通过 + `tests/test_client_tokens.py` 8 项 + `tests/test_phase2_client_contract.py` 2 项）；`client-mod` 0.2.0 构建 **BUILD SUCCESSFUL**（ForgeGradle 6.0.54 / Gradle 8.8 / JDK 17，且用**环境变量 `JAVA_HOME`** 临时移开本机用户级配置后 `gradlew.bat clean build` 跑通一次；reobf 产物 `client-mod/build/libs/ysm-client-0.2.0.jar`）；客户端 JUnit **44 passed + 1 个真实后端端到端 passed**（默认 `test` 运行 45 项中 1 项端到端跳过）；真实后端端到端覆盖独立客户端令牌全链路（生成 / 校验 / UUID 不匹配 / 网页 JWT 拒绝 / 只返回授权模型 / 未授权下载 403 / 安装 / unchanged / 更新替换 / 重新生成 / 撤销令牌保留本地旧模型 / 新令牌继续同步 / 授权撤销清理平台目录且玩家自有文件不动，临时数据已删除）；`node --check backend/app/static/app.js` 通过。
- **最终收尾复核（2026-12-29）**：全量 `pytest` **111 passed**；`node --check backend/app/static/app.js` 通过；项目没有独立前端构建流水线（无 `package.json`），静态资源由 FastAPI 直接提供。仓库扫描未跟踪 `.env`、数据库、storage / uploads、日志、venv、node_modules 或真实密钥 / Token。
- `pytest`：**111 passed**（105 项既有回归 + 5 项手动 UUID 授权 / 作者玩家 / 领取状态 / 正版头像代理测试 + 1 项前端契约测试）。
- 本轮前端布局回归（headless Chrome + CDP，临时数据）：在 1440 / 1100 / 900 / 768 / 640 / 480 / 390 / 360 px 宽度检查模型卡片（`.card-actions` 计算样式 `flex-wrap: wrap`、gap / padding、按钮不重叠且都在卡片与视口内、480px 以下确认实际多行）、用户 / 作者表格操作列、市场详情、版本 / 更新弹窗、玩家我的授权卡片、通知页；**55/55 通过，零 JS 异常 / console.error / Log error**，无页面级横向溢出。
- 删除确认浏览器回归（headless Chrome + CDP，临时数据 + Network 请求统计）：弹窗显示对象 / 授权数量 / 影响范围；关闭弹窗不发 DELETE；7 天缓冲需名称输入、立即删除需勾选“我确认立即删除”；作者授权撤销、管理员软删除用户、物理清理均取消不发请求、确认后才带 confirmation 调用；**27/27 通过，零 JS 异常 / console.error / Log error**。
- 安全自查回归：`tests/test_security_audit.py` **6 项**覆盖公开 / 私有模型下载授权、市场脱敏与外链 URL 授权后才返回、上传本体非静态直链且随机命名、作者全部接口所有权 / 普通玩家 403、全部管理路由非管理员 403、lookup X-API-Key 及 API Key 不写日志 / 列表不回明文 / 禁用失效；全量 **101 passed**（该轮 94 项 + 本轮 7 项）。
- 本轮 UI / 账号资料浏览器回归（headless Chrome + CDP，临时数据）：**26/26 通过，零 JS 异常 / console.error / Log error**。验证开发模式 TestAdmin/TestAuthor/TestUser 按钮；市场搜索三控件高度 / 圆角 / 边框 / 背景 / 内边距 / 字体 / 占位符一致、标签对齐、说明文字独立一行间距 ≥12px、390px 窄屏自动换行无重叠 / 横向溢出；登记模型文本域与相邻输入框主题一致，自定义封面上传按钮初始显示“未选择文件”、选中文件后显示 `ui-cover.png`；作者账号管理页修改 display_name / bio 后顶部显示名、市场卡片、模型详情（正版验证 TestAuthor · 222222、作者简介）与管理员用户 / 作者列表同步；普通玩家无 bio 编辑框。生产模式登录页单独验证 **3/3 通过**：无可见本地用户名 / 密码 / 登录按钮与 dev 测试按钮，注册页无本地输入框（仅 Microsoft 角色选择 + 按钮）。
- 登录页清理 / 公开作者资料页浏览器回归（headless Chrome + CDP，临时数据）：**20/20 通过，零 JS 异常 / console.error / Log error**。OAuth 启用生产登录仅显示 Microsoft 登录入口 + 身份选择；OAuth 未启用生产只显示配置提示且无本地密码兜底；dev 登录只显示 TestAdmin / TestAuthor / TestUser 快捷按钮 + 仅本地测试说明；模型管理卡片、公开市场卡片 / 详情、我的授权卡片的作者链接；匿名 `/authors/{id}` 作者资料页、公开模型卡片、bio、隐私字段检查；点击作者链接跳转、点击模型卡片进入详情并可返回。
- 第五轮浏览器回归（headless Chrome + CDP，临时数据已清理）：**21/21 通过，零 JS 异常 / console.error**（头像失败时浏览器仅记录网络 404，不产生 JS 错误）。验证作者侧栏两组菜单；授权弹窗手动填写未注册 UUID 授权 + 重复 409 提示；市场详情未领取按钮启用 → 点击领取 → 按钮置灰“已领取”；作者在我的授权看到已领取模型；顶部 / 个人资料 / 公开作者页 / 管理员用户与作者列表显示正版头像代理图片；头像服务不可用时顶部及个人资料回退字母占位；未领取普通玩家仍可领取。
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
├── client-mod/                         # 阶段二：Forge 1.20.1 仅客户端模组（见第 15 节 / client-mod/README.md）
│   ├── build.gradle / settings.gradle / gradle.properties
│   ├── src/main/java/com/yesmodel/platform/client/   # YsmClient、config、client/（事件/命令/调度）、core/（HTTP、探测、校验、同步）
│   ├── src/main/resources/META-INF/mods.toml         # modId=ysm_platform_client
│   └── src/test/java/...                             # JUnit 5 单元测试 + 真实后端端到端（默认跳过）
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

首次启动或升级后会执行 `init_database()`：创建新表，给旧 `users` 表补 `minecraft_name`、`minecraft_verified_at`、`deleted_at`、`display_name`（回填 `COALESCE(minecraft_name, username)`）、`bio` 与部分唯一索引；给旧 `models` 补 `description / version / is_public / cover_image_path / updated_at / status / delete_after / deleted_at / purge_after / purged_at / deleted_by_id / delete_reason` 并回填安全默认（旧模型 `is_public=false`、`version="未标注"`、`status=active`）；给旧 `authorizations` 补 `status / revoke_after / revoked_at / purge_after / purged_at / revoked_by_id`；创建 `model_versions`、`notifications` 并给已有模型补当前版本快照。**不会删除既有账号、模型、授权、版本记录或 OAuth / 存储配置。** 也可先手动执行 `python scripts/migrate_phase2.py`（可重复）。

**生产 / 默认模式登录页只显示 Microsoft OAuth，不再提供本地用户名密码登录 / 注册表单。** 系统默认不写死任何部署者的 OAuth 值（`microsoft_oauth_enabled=false`），首次部署请按第 14 节“首次管理员 / OAuth 初始化”操作：在可信的本地维护窗口临时开启 `DEV_TEST_LOGIN_ENABLED=true`（或用种子脚本）登录后台填写 Microsoft OAuth 配置、设置 `BOOTSTRAP_ADMIN_MINECRAFT_UUID`，然后**务必重启并关闭 DEV_TEST_LOGIN_ENABLED**，由该 UUID 的 Microsoft 首次登录成为管理员。本地 / 测试环境可显式创建固定密码的测试种子账号（见下一节）；生产部署必须保持 `SEED_TEST_ACCOUNTS=false`、`DEV_TEST_LOGIN_ENABLED=false`（均为默认）并修改 / 删除这些测试账号。

### 本地 / 测试种子账号（仅本地 / 测试环境使用）

`backend/data/yes.db` 已创建以下三个测试账号；也可运行种子脚本创建 / 修复。**仅当 `DEV_TEST_LOGIN_ENABLED=true` 时**可在登录页点击 **TestAdmin / TestAuthor / TestUser** 三个开发测试按钮一键模拟登录（也可用下方用户名 / 密码走测试模式 `/api/auth/login`），用于在 Minecraft API 审批完成前测试作者、玩家与管理员完整流程。`DEV_TEST_LOGIN_ENABLED=false`（默认）时这些按钮、本地密码输入框与密码登录接口全部关闭，登录页只显示 Microsoft OAuth。

| 开发测试按钮 | 用户名 | 密码 | 角色 | 测试 Minecraft UUID | 状态 / 说明 |
| --- | --- | --- | --- | --- | --- |
| **TestAdmin** | `admin` | `YesAdmin#2026` | `admin` | 无 | 保留现有默认测试管理员账号；种子脚本不会覆盖已存在的 `admin` 密码 |
| **TestAuthor** | `test_author` | `YesAuthor#2026` | `author` | `22222222-2222-4222-8222-222222222222` | `active`（正常 / 已通过），`minecraft_verified=true`，测试玩家名 `TestAuthor`，display_name `TestAuthor` |
| **TestUser** | `test_player` | `YesPlayer#2026` | `player` | `11111111-1111-4111-8111-111111111111` | `active`（正常），`minecraft_verified=true`，测试玩家名 `TestPlayer`，display_name `TestUser` |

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
- **⚠️ 这些账号使用公开固定密码，仅限本地 / 测试环境。生产部署必须删除这些测试账号、关闭 `SEED_TEST_ACCOUNTS=false` 与 `DEV_TEST_LOGIN_ENABLED=false`，不要在生产启用启动种子或开发测试登录。** 本地 `.env` 可直接设置 `DEV_TEST_LOGIN_ENABLED=true` 供浏览器 / 自动化验收；生产关闭后登录页只有 Microsoft 登录。OAuth 未审批时真实微软登录仍会在 Minecraft 步骤 403（属正常），测试 / 开发模式可用 TestAdmin / TestAuthor / TestUser 走完作者上传 / 更新 / 授权、玩家市场领取 / 下载 / 通知、管理员查看以及账号管理流程。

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
| `SEED_TEST_ACCOUNTS` | false | **仅本地 / 测试**：true 时启动自动创建 `admin / test_author / test_player` 固定测试账号（开发测试按钮对应 TestAdmin / TestAuthor / TestUser）；生产必须保持 false |
| `DEV_TEST_LOGIN_ENABLED` | false | **仅本地 / 开发 / 测试**：true 时登录页显示 TestAdmin / TestAuthor / TestUser 一键模拟登录，并允许 `/api/auth/login` 与管理员重置密码（供测试 / 本地种子账号）；false（默认 / 生产）密码登录 / 开发测试登录 / 重置密码均 403、登录页只显示 Microsoft OAuth。生产必须保持 false |
| `BOOTSTRAP_ADMIN_MINECRAFT_UUID` | 空 | 该正版 UUID 首次 Microsoft OAuth 登录后自动成为 `admin`（支持带 / 不带连字符，大小写不敏感）；管理员后续可在后台添加 / 移除管理员，始终不能删除最后一个管理员。留空不自动提升 |
| `AVATAR_PRIMARY_URL_TEMPLATE` | `https://minotar.net/helm/{uuid}/64.png` | Minecraft 正版头像主服务 URL 模板（`{uuid}` 替换为标准 36 位 UUID；只使用已验证 minecraft_uuid，不请求微软头像） |
| `AVATAR_FALLBACK_URL_TEMPLATE` | `https://crafatar.com/avatars/{uuid}?size=64&overlay` | 主服务失败时的回退头像模板 |
| `AVATAR_CACHE_TTL_SECONDS` / `AVATAR_FAILURE_TTL_SECONDS` / `AVATAR_TIMEOUT_SECONDS` | 21600 / 60 / 2.5 | 头像代理成功缓存 / 失败缓存 / 上游超时；服务不可用时前端字母占位，不影响页面 |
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
- 未启用或不完整时：登录页不显示 Microsoft 按钮，只显示“Microsoft 登录暂未启用”的配置提示（不会回退本地密码登录 / 表单）；直接访问 `GET /api/auth/microsoft/login` 返回 503；后台黄色状态条列出缺失字段。保存为启用且 Client ID / Tenant / Redirect URI 完整后，`GET /api/auth/microsoft/status` 变为 `{"enabled":true}`，登录页显示可点击 Microsoft 登录按钮与首次登录身份选择。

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

- 新账号：`minecraft_uuid` = Minecraft profile 的规范化 UUID，`minecraft_name` = 官方玩家名（保留大小写），`display_name` 默认 = `minecraft_name`（平台内唯一，冲突时追加 UUID 短后缀），`bio=NULL`，`minecraft_verified_at` 写入当前 UTC 时间，`minecraft_verified=true`。`username` 为玩家名小写（若与历史账号冲突则追加 UUID 短后缀，不接管旧账号）；`password_hash` 为不可登录的 `!oauth!...` 占位，**OAuth-only 账号不能密码登录**。
- 已有已验明账号再次登录：按 `minecraft_uuid + verified_at IS NOT NULL` 复用同一账号（不重复建号），每次刷新 `minecraft_name`；若 `display_name` 仍是上一版默认 / 用户名则跟随新 `minecraft_name`，用户自定义过的 display_name 保留。保留 id / role / username / bio。
- 角色：`role=player` 新账号直接 `active`；`role=author` 新账号遵循 `auto_approve_authors`，默认 `pending` 需管理员审批，审批后再登录即可。已有账号的角色不会被后续 `role` 参数改变。**`BOOTSTRAP_ADMIN_MINECRAFT_UUID` 配置的 UUID 首次 OAuth 登录自动成为 `admin`（已有未删除 / 未禁用账号也会被提升为 active admin）；其余 admin 可由管理员在后台修改角色添加 / 移除，始终保护最后一个管理员。**
- 待审批作者 OAuth 登录显示 `author_pending` 提示，不签发应用 JWT。
- 历史按 UUID 的预授权：如果 `authorizations.user_id` 为空且 UUID 匹配，新验证账号创建 / 登录时自动回填 `user_id`；`/models/mine` 也按已验证 UUID 匹配。
- **历史手填 UUID 的账号不自动升级为已验证**（否则抢注者可用预先注册的密码继续控制验证后的账号）。默认 / 生产下本地密码登录已停用；只有在显式 `DEV_TEST_LOGIN_ENABLED=true` 的本地测试模式才可用原密码登录，但 `minecraft_verified=false`，不能使用 `/models/mine` 或作为被授权玩家下载；旧 `POST /api/auth/register` 保留为 410 Gone 明确提示迁移。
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
| POST | `/api/auth/microsoft/exchange` | HttpOnly `yes_oauth_login` Cookie | 一次性兑换应用 JWT，返回 `TokenOut`（含 display_name / bio / minecraft_uuid_suffix / verified_badge） |
| POST | `/api/auth/login` | 无 | **仅 `DEV_TEST_LOGIN_ENABLED=true`** 的本地测试模式接受历史用户名密码登录；默认 / 生产返回 403 `password_login_disabled`，不提供登录表单 |
| GET | `/api/auth/dev-login/options` | 无 | `{enabled, accounts}`；仅开关 true 时返回 TestAdmin / TestAuthor / TestUser 三个按钮信息，生产返回 `{enabled:false, accounts:[]}` |
| POST | `/api/auth/dev-login` | 无（仅开发开关） | `{account:"admin"|"author"|"user"}`（也接受 TestAdmin / TestAuthor / TestUser）；开关 false 时 403；true 时按需种子测试账号并返回 TokenOut |
| GET/PATCH | `/api/profile` | Bearer JWT | 只读写当前登录用户资料；PATCH 仅接受 `display_name` / `bio`，其中 display_name 唯一且校验长度 / 保留词 / 敏感词 / 非法字符，bio 仅作者 / 管理员可编辑、可清空（空串 → NULL）；minecraft_uuid / minecraft_name / role 等字段 extra forbid 422 |
| GET | `/api/auth/me` | Bearer JWT | 当前用户，含 `display_name`、`bio`、`minecraft_name`、`minecraft_verified`、`minecraft_uuid_suffix`、`verified_badge` |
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
| POST/GET | `/api/models/{id}/authorizations` | 所有者 / admin | 手动填写 UUID 授权 / 查看：标准 36 位或 32 位无连字符规范化；不要求目标已注册；返回 `id, model_id, player_uuid, user_id, source(manual_uuid/self_claim), is_linked_user, status, revoke_after, created_at`；有效授权重复 409；被撤销旧行重新授予复用并更新 source；只自动关联已验证账号 |
| DELETE | `/api/models/{id}/authorizations/{aid}?mode=immediate|buffer` | 所有者 / admin | 撤销授权（默认立即；buffer 7 天内仍有效且可取消）；`POST .../authorizations/{aid}/cancel-revoke` 取消缓冲 |
| GET | `/api/models/mine` | 已验证 Bearer JWT | 返回全部授权模型：`id,name,source_type,download_url,sha256_hash,file_size`；未验证返回 403 |
| GET | `/api/models/mine/cards` | 已验证 Bearer JWT | 「我的授权」卡片数据：保留上述精确字段并额外返回 `author_id,author_display_name,author_verified_badge`；同样只返回有效授权模型 |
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
| GET | `/api/market/models?q=&page=&page_size=&sort=updated|newest|name` | 可选 Bearer（用于 `is_authorized`） | 公开模型市场分页列表（仅 `is_public=true AND status=active`）；返回 `{items,total,page,page_size,pages}`；每个模型含 `is_authorized`（当前已验证 UUID 是否有有效授权），响应 `Cache-Control: no-store` |
| GET | `/api/market/models/{id}` | 可选 Bearer（用于 `is_authorized`） | 公开模型详情；含 `is_authorized` 与 `author_id`；私有 / 下架 / 删除 404；`Cache-Control: no-store` |
| GET | `/api/avatars/{user_id}` | 无（仅已验证 / 未删除用户的代理头像） | 正版头像代理：按已验证 `minecraft_uuid` 从配置模板拉取（主 Minotar、回退 Crafatar），成功 / 失败均短时缓存；两个服务都失败 404，前端回退字母占位；不返回 / 不泄露完整 UUID |
| GET | `/api/authors/{id}` | 无 | 公开作者资料：display_name、minecraft_name、verified_badge、bio、只含 `is_public=true AND status=active` 的 `models`；禁用 / 删除 / 待审批 / 非作者 404；不泄露完整 UUID、登录名、私有模型或下载地址 |
| POST | `/api/market/models/{id}/claim` | Bearer 且 `minecraft_verified=true` | 自助领取：直接给当前已验证 UUID 授权，来源 `self_claim`，无需作者审批；返回 `{authorization, already_authorized}`；有效授权重复领取返回 200 且 `already_authorized:true`、不插入新行；pending_revoke 仍有效时不重置撤销计划；未验证 403、私有 / 不存在 404 |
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
| `users` | `id, username, password_hash, minecraft_uuid, minecraft_name, minecraft_verified_at, role, status, created_at, deleted_at`。状态 `active/pending/disabled/deleted`。部分唯一索引 **`uq_users_minecraft_uuid_active (minecraft_uuid) WHERE deleted_at IS NULL`**：同一正版 UUID 只能被一个**未软删除**账号持有；软删除墓碑保留 UUID 但不占用；旧 `uq_users_verified_minecraft_uuid` 已被迁移移除（`minecraft_uuid` 列无全局 UNIQUE） |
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

当前结果：**111 passed**（原阶段一 63 项已按新语义适配 + 15 项增量测试 + 5 项测试账号 / 布局回归 + 5 项删除确认回归 + 6 项安全自查回归 + 8 项强制 OAuth / 资料 / UI 回归 + 3 项公开作者资料回归 + 6 项手动 UUID / 作者玩家 / 领取 / 头像回归；OAuth 测试完整保留）。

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
5. 退出登录或开无痕窗口打开登录页：应看到 **首次登录身份** 选择与白色 **使用 Microsoft 账号登录** 按钮，不再有本地登录 / 注册 tab 或用户名 / UUID / 密码 / 登录后台表单；仅当显式 `DEV_TEST_LOGIN_ENABLED=true` 的本地测试模式才显示 TestAdmin / TestAuthor / TestUser 快捷按钮与“仅本地 / 自动化测试”说明。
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
4. **历史本地账号**：旧的手填 UUID 账号保留在数据库但不自动标记已验证。默认 / 生产下本地密码登录已停用，只有显式 `DEV_TEST_LOGIN_ENABLED=true` 的本地测试模式才可用原密码走 `/api/auth/login`（前端不提供密码表单）；旧账号 `minecraft_verified=false`，不能使用 `/models/mine` 或受控下载。旧玩家 / 作者需用 Microsoft 账号登录（同名 UUID 的预授权会自动关联）；此前按 UUID 的授权会在新已验证账号出现时自动关联。不会删除或合并旧账号，避免抢注接管风险。
5. **密码登录默认停用**：CLI `create-admin` / `reset-password` 仍保留作历史 / 运维兼容，但默认登录页只支持 Microsoft OAuth，密码登录接口与管理员重置密码接口均返回 403；本地测试模式（`DEV_TEST_LOGIN_ENABLED=true`）才可开启测试账号密码登录与重置密码。初始化管理员请配置 `BOOTSTRAP_ADMIN_MINECRAFT_UUID`。公开手填 UUID 注册端点已停用（410），没有新的未验证账号入口。OAuth-only 账号的占位哈希不是合法 bcrypt，不能密码登录。
6. **Client Secret 可选**：纯 PKCE 公开客户端不带 Secret；若 Azure 将你的应用视为机密 Web 客户端，必须填写 Secret 才能令牌交换。密码 / Secret 的加密依赖 `SECRET_KEY`，轮换需重新填写 Secret。
7. **不保存 refresh token / 下游 token**：每次登录都重新走微软授权；应用会话是自己签发的 7 天 JWT，无服务端吊销列表（每次请求仍校验账号 `active`；轮换 SECRET_KEY 可立即使全部 JWT 失效）。
8. **PostgreSQL 未实机集成**：迁移与模型使用标准 SQLAlchemy / 标准 SQL，但本次测试仍全部在 SQLite；上线 PostgreSQL 前请在预发复跑迁移与登录。
9. **阶段二客户端基础与阶段三 Paper/Spigot 服务端插件均已实现；原阶段三客户端广播取消 / 降级**：`client-mod/` 只做 Forge 1.20.1 仅客户端基础（见第 15–18 节）；原阶段三「单人 / 局域网客户端广播 + YSM 网络协议适配」不再作为主线，不再研究、不实现、不发送 YSM 网络数据包 / 频道，禁止臆造 YSM 协议、频道名或 payload（原因见第 20 节）；阶段三 `server-plugin/` 只做正版在线服务器的 API Key lookup / 提示 / 管理员命令（见第 21 节与 `STAGE3_RESEARCH.md`）；仍没有 YSM 协议适配（`ysm-adapter`）、任何自有或 YSM 频道 / payload、客户端广播或联机同步指令；原阶段四 Forge 服务端模组降为远期可选社区扩展。OAuth 仅解决网页登录时的正版身份验证；服务端插件通过 `X-API-Key` 按 UUID lookup，与客户端令牌 / 网页 JWT 分离。
10. 其余限制：外链自动哈希存在 SSRF 面（可关闭 `REMOTE_HASH_ENABLED`）、外链 URL 的后缀 / 文件头 / 大小 / 哈希校验留待客户端阶段、上传未重新解码图片像素（封面只做文件头魔数 + 扩展名校验）、Web 令牌存 localStorage（生产请加 HTTPS / CSP）。模型 `.ysm` 预检只校验 YSGP 头 / 基础结构，不验证内部加密完整性，也不解密或执行模型。
11. **存储迁移范围与耗时**：迁移覆盖 DB 中 `source_type=upload` 且未处于 deleted/purged 的模型记录；外链模型不迁移；`covers/` 现已用于封面业务、`tmp/` 仍为预留，未登记在 models 表的孤立旧文件不会被自动搬运或删除。后台迁移在单个管理员 HTTP 请求内同步执行，大文件 / 慢磁盘可能耗时较长，必要时请用独立脚本在维护窗口执行并适当调大反向代理超时。迁移成功后旧副本保留会暂时占用双份空间，确认无误后由运维清理。
12. **增量生命周期**：7 天缓冲 / 清理窗口当前为常量（`BUFFER_DAYS=7`、`PURGE_DAYS=7`）；后台清理任务默认每 300 秒运行，应用停机期间不会执行，重启或管理员手动 `POST /api/admin/cleanup/run` 补齐；**EdgeOne Serverless 上后台循环只随实例存活、不可靠（默认 300s 超过 maxDuration 120s），7 天队列实际到期推进靠管理员手动触发清理接口，读取时的到期判断只做访问拒绝，详见 27.10**；版本记录永久保留，清理只删旧文件并标记；软删除 / 撤销 / 已清理模型保留墓碑行与审计记录。通知仅站内（无邮件 / 短信 / Webhook）。
13. **阶段二客户端更新替换规则（已实现并自动化验证）**：先下载到平台管理目录内 `.tmp/*.part` 临时文件 → 校验类型（YSGP 文件头）/ 大小 / SHA-256 → 全部通过才原子替换 → 任一失败删除临时文件并保留旧模型与旧清单 → 本地每个模型只留当前生效版本（改名时删除旧文件名文件）→ 已有模型更新后提示“重启游戏后生效” → 撤销 / 删除只清理平台管理目录中清单记录过的文件，不碰玩家自己放在 YSM 目录里的文件 → 新模型 / 更新 / 清理只给明确聊天栏提示（**不自动执行任何 `/ysm` 指令、不自动重载 YSM、不自动切换模型**；提示里的 `/ysm model reload` 只是给玩家的文字建议）。服务端桥接插件已由阶段三实现（仅查询 / 提示，不含客户端 payload）；仍不存在 `ysm-adapter`、YSM 协议 / 广播代码；公开市场仅平台 Web 市场，不含支付 / 交易。

## 13. 参考资料

- Microsoft identity platform – OAuth 2.0 authorization code flow（PKCE / tenant / scope / confidential vs public）: <https://learn.microsoft.com/en-us/entra/identity-platform/v2-oauth2-auth-code-flow>
- Public and confidential client apps: <https://learn.microsoft.com/en-us/entra/identity-platform/msal-client-applications>
- Redirect URI (reply URL) best practices and limitations: <https://learn.microsoft.com/en-us/entra/identity-platform/reply-url>
- Minecraft Wiki – Microsoft authentication（Xbox Live `d=` RpsTicket、XSTS `rp://api.minecraftservices.com/`、XErr、`login_with_xbox`、profile）: <https://minecraft.wiki/w/Microsoft_authentication>
- Minecraft Help – Java Edition Microsoft account / Minecraft API app review 说明: <https://help.minecraft.net/hc/en-us/articles/16254801392141>
- Minecraft API access review form: <https://aka.ms/mce-reviewappid>
- Microsoft Q&A – Minecraft Services 403 “Invalid app registration” 与 AppID 审批经验: <https://learn.microsoft.com/en-us/answers/questions/5984225/minecraft-services-http-403-invalid-app-registrati>

## 14. 阶段一增量修补：强制 Microsoft OAuth、账号资料与 UI 统一（2026-12-29）

### 14.1 强制 Microsoft OAuth 与开发测试登录隔离

- **默认 / 生产（`DEV_TEST_LOGIN_ENABLED=false`，默认值）**：登录页**只显示一个 Microsoft OAuth 登录入口**（首次登录身份选择 + 可点击的 Microsoft 登录按钮），**不渲染**“登录 / 注册账号”切换、`login-form`、用户名 / 密码 / 登录按钮、开发测试按钮与 dev 提示；文案统一为“登录”，没有“登录后台”。`POST /api/auth/login`、`POST /api/auth/dev-login`、`GET /api/auth/dev-login/options` 分别返回 403 `password_login_disabled` / 403 `dev_test_login_disabled` / `{enabled:false, accounts:[]}`；`POST /api/auth/register` 继续 410；管理员重置密码（仅开发用途）也返回 403 `password_login_disabled`。OAuth 未启用时只显示配置提示（绝不回退本地密码表单）；后台保存 `microsoft_oauth_enabled=true` 且 Client ID / Tenant / Redirect URI 完整后，`GET /api/auth/microsoft/status` 返回 `{"enabled":true}`，登录页显示并可使用 Microsoft 按钮。
- **本地 / 测试（显式 `DEV_TEST_LOGIN_ENABLED=true`）**：登录页**只显示 TestAdmin / TestAuthor / TestUser 三个快捷模拟登录按钮 + 一行“仅本地 / 自动化测试”说明**；不显示 Microsoft 按钮、通用用户名 / 密码表单或登录 / 注册 tab（`POST /api/auth/dev-login` 接受 `admin|author|user` 或 `TestAdmin|TestAuthor|TestUser`，按需幂等种子测试账号）。`POST /api/auth/login` 在 dev 模式仍保留给旧自动化测试与种子账号接口，但前端不提供密码表单。当前本地 `backend/.env` 已设置 `DEV_TEST_LOGIN_ENABLED=true`；生产必须改回 `false`（默认）并删除测试账号，同时 `SEED_TEST_ACCOUNTS=false`。
- **首次 OAuth 自动建号**：`_provision_oauth_user` 按已验证正版 UUID 查找 / 新建；新账号 `minecraft_uuid`、`minecraft_name`、`display_name`（默认 minecraft_name）、`minecraft_verified_at` 自动写入；重复登录不重复建号，每次同步 `minecraft_name`；用户自定义的 `display_name` 与 `bio` 不被覆盖；不要求、也不提供手填 UUID 或本地密码设置。
- **初始化管理员**：`.env` 设置 `BOOTSTRAP_ADMIN_MINECRAFT_UUID=<正版 UUID>`，该 UUID 首次 Microsoft OAuth 登录后自动成为 active `admin`（不新增 CLIENT_ID / Tenant / Redirect 硬编码，OAuth 配置仍在管理员后台）。管理员后续通过 `PATCH /api/admin/users/{id}` 修改角色添加 / 移除管理员；最后管理员删除 / 禁用 / 降级仍 409 `last_admin`。开发测试模式仍可用 TestAdmin（映射 `admin` 测试账号）。
- **Mojang API 审批未完成前，真实 OAuth 最后一步返回 403 属正常**（`minecraft_app_not_approved`）；本地 / 自动化使用 `httpx.MockTransport` mock OAuth 与开发测试登录，不需要真实微软账号。

### 14.2 账号字段、防冒充与个人资料

- `users` 新增 `display_name`（默认取 `minecraft_name`；老库迁移回填 `COALESCE(NULLIF(minecraft_name,''), username)`，非空）与 `bio`（作者简介，可空）；`password_hash` 等旧字段保留以兼容历史数据，但默认不能用于登录。
- `display_name`：平台展示昵称，用户可修改；2–32 字符，只允许中英文 / 数字 / 空格 / `_ . - ·`；拒绝控制字符、`管理员 / 官方 / 客服 / 系统 / admin / official / moderator / support` 等保留词 / 敏感冒用词；大小写不敏感唯一（应用校验 + `deleted_at IS NULL` 部分唯一索引）；重复 409 `display_name_taken`，非法 422。管理员修改也走同一校验。
- `minecraft_uuid` 对未软删除账号唯一（部分唯一索引 `WHERE deleted_at IS NULL`）+ 正版验证；已软删除墓碑不占用 UUID，历史未验证同 UUID 手填账号在新验证账号接管时释放 UUID（不删除、不升级）；`minecraft_name` 仅由每次 OAuth 登录同步（管理员也不能手填修改，`PATCH /api/admin/users/{id}` 仅接受 `display_name` / 角色 / 状态）；个人资料接口 `PATCH /api/profile` 仅自己的 Bearer JWT，`extra=forbid` 拒绝 `minecraft_uuid / minecraft_name / role / user_id` 等字段（422）。
- `bio`：仅作者 / 管理员可编辑，最多 1000 字符，可空（空串保存为 NULL），显示在公开模型详情；普通玩家 `PATCH bio` 返回 403。
- **正版验证标识** `verified_badge = "minecraft_name · UUID 后 6 位"`（API 另有 `minecraft_uuid_suffix`、`minecraft_name`）；市场列表 / 详情、模型卡片、管理员用户 / 作者列表、账号管理页始终显示 `正版验证 <badge>`。修改 `display_name` 不会改变 `minecraft_name`、UUID 或该标识，不能仅凭 display_name 冒充正版玩家。
- 侧边栏三种角色（管理员 / 作者 / 玩家）均有「账号管理」菜单项；顶部用户名 / 头像不绑定点击跳转。个人资料页只读显示 `display_name`、`minecraft_name`、UUID 验证状态、角色；可改 display_name，作者（及管理员）可改 bio；保存后顶部显示名、市场卡片 / 详情、模型作者信息、管理员用户 / 作者列表同步读取最新数据库值。
- 新接口：`GET /api/profile`、`PATCH /api/profile`；`UserOut` / `AdminUserOut` 增加 `display_name / bio / minecraft_uuid_suffix / verified_badge`；`MarketModelOut` 增加 `author_id / author_display_name / author_verified_badge / author_bio`（保持原 `author_name = display_name` 兼容）；`ModelOut` 增加对应作者字段。新增 `GET /api/models/mine/cards`（「我的授权」卡片用；保留 `/api/models/mine` 原精确字段契约，仅额外返回 `author_id / author_display_name / author_verified_badge`）。公开市场仍不返回 `download_url / local_path / sha256_hash / 作者授权用户`。

### 14.3 本轮 UI 修复

- **公开市场搜索区**：搜索输入框 `type=search` 纳入统一 `.field` 样式；`.market-search-form` 三列网格（输入 / 排序 / 搜索），三者统一高度 46px、圆角 12px、边框 / 背景 / 左右内边距 14px / 字体 14px / 字体颜色 / 占位符颜色，标签同顶、控件底部对齐；`market-search-hint` 独立一行（margin-top 14px，不再使用 `panel-lead` 的负上边距），不会重叠；720px / 520px 断点自动换行、按钮整行、无横向溢出。
- **登记模型弹窗**：`.field textarea` 统一高度自适应、最小 96px、内边距、行高、背景 / 边框 / 字体 / 占位符 / focus 样式；封面选择改为深色自定义文件按钮（`.file-pick-row .file-pick-btn`）与文件名显示 `.file-pick-name`，初始“未选择文件”，选中后显示文件名并高亮；编辑模型封面同样处理；编辑模型文件的原生 file input 也套深色主题。
- 浏览器检查地址（本地已启动 / `start-backend.cmd` 后）：<http://127.0.0.1:8000/admin/>；Swagger <http://127.0.0.1:8000/docs>。当前本地 `DEV_TEST_LOGIN_ENABLED=true`，打开登录页应只看到三个开发测试按钮与“仅本地 / 自动化测试”说明，**没有用户名 / 密码输入框**；生产检查设 `DEV_TEST_LOGIN_ENABLED=false` 重启后登录页只显示 Microsoft 登录（未配置 OAuth 时仅显示未启用配置提示）；配置完整 OAuth 后应显示 Microsoft 登录按钮与首次登录身份选择。
- 手工验收步骤：① 开发模式点 **TestAuthor** → 侧边栏「账号管理」→ 改 display_name / bio 保存 → 顶部与市场卡片 / 详情显示新昵称，但正版验证标识仍为 `正版验证 TestAuthor · 222222`；② 公开市场搜索区在桌面 / 390px 窄屏检查三控件对齐与提示行；③ 作者「我的模型」→ 登记模型弹窗检查文本框样式、封面按钮选文件显示文件名；④ 作者登出 → 点 **TestAdmin** → 用户 / 作者列表可见 display_name、minecraft_name、正版验证标识与原有禁用 / 删除二次确认；⑤ 关闭 `DEV_TEST_LOGIN_ENABLED` 重启后登录页只显示 Microsoft 登录（未配置 OAuth 时只显示配置提示，不出现任何本地密码输入框）；⑥ 模型管理 / 公开市场 / 模型详情 / 我的授权卡片上的作者名可点击 → 打开 `/authors/{id}` 公开作者资料页，检查 display_name、正版验证标识、bio、公开模型卡片（私有模型不出现）与点击模型进入详情。

### 14.4 首次管理员 / OAuth 初始化（重要）

- 系统默认没有硬编码 OAuth 配置，生产默认登录页仅 Microsoft OAuth 且未配置时无法登录。**在可信的本地维护窗口**将 `backend/.env` 的 `DEV_TEST_LOGIN_ENABLED=true`（或使用种子脚本 / 直连数据库预配置）→ 用 TestAdmin 登录后台 →「系统设置 → Microsoft OAuth」填写并启用真实配置 → 设置 `BOOTSTRAP_ADMIN_MINECRAFT_UUID=<你的正版 UUID>` → 重启服务 → 用 Microsoft 账号完成 OAuth（首次自动建号并成为管理员）→ **立即把 `DEV_TEST_LOGIN_ENABLED=false`、`SEED_TEST_ACCOUNTS=false`，删除测试账号**。不要把开发测试登录遗留在生产。
- 本地当前 `.env` 的 `DEV_TEST_LOGIN_ENABLED=true` 仅用于开发验收；若用于真实上线必须关闭。


### 14.5 作者名链接与公开作者资料页（2026-12-29 后续补丁）

- 新增公开接口 `GET /api/authors/{id}`（无需登录）返回 `{id, display_name, minecraft_name, verified_badge, minecraft_verified, bio, models}`，其中 `models` 为 `MarketModelOut[]`，只包含 `author_id=id AND is_public=true AND status=active` 的模型；响应不含 `minecraft_uuid`（完整）、`username`、`email`、`password_hash`、`download_url`、`local_path`、`sha256_hash`、授权用户或私有模型。作者被禁用 / 软删除 / 待审批 / 非作者统一 404，不泄露账号状态。
- 新增静态 SPA 路由 `GET /authors/{id}`（同一 `index.html`，前端按 pathname 渲染公开作者页）；匿名或已登录均可用。页面包含 display_name、`正版验证 <minecraft_name · UUID 后 6 位>`、bio（空时显示“作者暂未填写简介”）、公开模型卡片（封面 / 模型名 / 版本 / 大小 / 更新时间 / 简介）与空状态；点击卡片进入公开模型详情（显示作者链接 / bio / 模型字段，不包含下载地址或 SHA-256），可返回作者资料页。不展示完整 UUID 或敏感字段。
- 作者名可点击：模型管理卡片 `.badge.author-link`、公开市场卡片 / 市场详情 / 公开作者页模型详情、我的授权卡片、管理员作者列表（仅 active）中的作者名改为 `<a class="author-link" href="/authors/{author_id}">`，hover / focus 有高亮与下划线反馈；点击通过整页路由进入公开作者资料页。`MarketModelOut` 增加 `author_id`；「我的授权」改用新 `GET /api/models/mine/cards` 获取 `author_id / author_display_name / author_verified_badge`（旧 `/api/models/mine` 字段契约完全不变）。
- 作者修改 display_name / bio 后，公开作者页、市场卡片 / 详情、模型管理作者字段和授权卡片同步读取数据库最新值；正版验证标识始终由 minecraft_name + UUID 后 6 位生成，不随 display_name 变化。
- 自动化：`tests/test_public_author_page.py` 3 项（公开资料只返回公开模型与安全身份、display_name / bio 同步；空状态 / 禁用 / 待审批 / 作者软删除 / 非作者 404；`/mine` 精确契约不变 + `/mine/cards` 作者链接字段）；`test_identity_profile_oauth.py` 增加 Microsoft OAuth 配置读取 / 启用后登录入口可用 / 登录页清理契约。全量 **105 passed, 39 warnings in 约 42.1s**。
- 本轮浏览器回归（headless Chrome + CDP，临时数据已清理）：**20/20 通过**，零 JS 运行时 / console / Log error。覆盖：OAuth 启用生产登录只显示 Microsoft 按钮 + 身份选择；OAuth 未启用生产只显示配置提示（无本地密码兜底 / 无 tab / 无测试按钮）；dev 登录只显示 TestAdmin / TestAuthor / TestUser 快捷按钮 + 仅本地测试说明；模型管理卡片、公开市场卡片、市场详情、我的授权卡片的作者链接；匿名 `/authors/{id}` 公开资料页 / 公开模型卡片 / 作者 bio / 空状态与隐私；点击作者链接跳转 `/authors/{id}`、点击模型卡片进入详情并返回作者页。
- 浏览器检查地址：<http://127.0.0.1:8000/admin/>（本地 dev 登录页见 Test* 快捷按钮）；作者资料页例如 `/authors/{作者ID}`（从任意作者名链接进入）。测试步骤：开发模式登录 TestAuthor → 我的模型 / 公开市场卡片查看作者链接 → 点击作者名 → `/authors/{id}` 页面检查公开资料 / 公开模型 / 点击模型详情；对含私有模型的作者确认私有模型不显示，页面源码不含完整 UUID。


### 14.6 手动 UUID 授权 / 作者玩家能力 / 领取状态 / 正版头像（2026-12-29 第五轮增量）

- **手动 UUID 授权**：作者授权管理入口改名为“手动填写 Minecraft UUID 授权”，按钮“手动授权”。`POST /api/models/{id}/authorizations` 仍是 `{minecraft_uuid}`，`AuthorizationCreate` 校验标准 UUID 并兼容 32 位无连字符 / 大写输入自动规范化；不要求 UUID 存在平台账号。`Authorization` 新增 `source`（`manual_uuid` / `self_claim`；旧行迁移默认 `manual_uuid`）与 `is_linked_user` 计算属性；`AuthorizationOut` 返回它们（`is_linked_user` 仅表示 `user_id` 是否非空，不强制注册）。授权列表显示 UUID、来源（手动 UUID 授权 / 自助领取）、已绑定平台账号：是 / 否；保留原 7 天缓冲 / 立即撤销与 `confirmDestructive` 二次确认。`GET /api/users/lookup/{uuid}` 只按 `player_uuid` 查询有效授权，未注册 UUID 也可查到。重复有效授权返回 409，不新增记录；撤销后重新授予复用同一行并更新 source。没有新增任何购买 / 订单 / 支付 / 价格功能或接口。
- **作者完整玩家功能**：`navItems()` 支持分组；作者侧栏两段：**玩家中心**（模型市场 / 我的授权 / 消息通知）与 **作者工作台**（我的模型 / 账号管理）；`buildNav()` 按 `group` 渲染多个 `.nav-label`。后端 `CurrentUser` 的 `/api/models/mine`、`/api/models/mine/cards` 和 `/api/market/models/{id}/claim` 对已验证作者同样开放（作者可自助领取），普通玩家访问作者接口仍 403；`/api/models`（作者接口）仍由 `ManagerUser` 限定 `author/admin`。
- **公开市场领取状态**：`MarketModelOut.is_authorized` 由 `OptionalUser` 的已验证 `minecraft_uuid` + 有效授权（active 或未到期 pending_revoke）计算，列表 / 详情都返回；未登录 / 未验证 / 其他 UUID 为 false。市场列表与详情改为携带 Bearer（匿名仍可调用）并设置 `Cache-Control: no-store` 防止跨用户缓存。前端市场卡片显示“已领取”徽标、详情已授权按钮 disabled 且文案“已领取”，未授权仍“自助领取授权”。后端重复领取返回 200 `{already_authorized:true}`（明确已授权提示），不重复插入；pending_revoke 有效期间仍返回已授权且不重置撤销计划。`ClaimResultOut.authorization` 也包含 source / is_linked_user。
- **正版头像代理**：新增 `app/services/avatars.py` 与 `GET /api/avatars/{user_id}`（`app/routers/avatars.py`）。配置：`AVATAR_PRIMARY_URL_TEMPLATE` 默认 `https://minotar.net/helm/{uuid}/64.png`，`AVATAR_FALLBACK_URL_TEMPLATE` 默认 `https://crafatar.com/avatars/{uuid}?size=64&overlay`，`AVATAR_CACHE_TTL_SECONDS=21600`、`AVATAR_FAILURE_TTL_SECONDS=60`、`AVATAR_TIMEOUT_SECONDS=2.5`；只使用已验证 `minecraft_uuid`，不请求微软头像。后端按 user_id 代理拉取（主失败切回退，均失败 404、失败短缓存，成功缓存 bytes），响应不给完整 UUID；`User.avatar_url` = `/api/avatars/{id}`（仅未删除且已验证 UUID）。`UserOut / AdminUserOut / PublicAuthorOut` 返回 `avatar_url`，`MarketModelOut / ModelOut` 返回 `author_avatar_url`。前端 `avatarInnerHtml()` / `avatarHtml()` 用 `<img data-avatar-img>`，`document` capture `error` 监听移除失败 img 并显示 `.avatar-letter`；顶部账号区 / 个人资料 / 公开作者页 / 管理用户 / 作者列表与待审批作者头像均使用，失败回退字母占位无 JS 错误。
- **测试 / 验证**：新增 `backend/tests/test_manual_uuid_author_avatar.py` 5 项（未注册 UUID 手动授权 + lookup + 规范化 + 非法 / 重复拒绝 + 已注册绑定 + 立即 / 缓冲撤销 / 重新授予 + 无商业化接口；作者可 mine / claim / 普通玩家 403；`is_authorized` 匿名/未授权/已授权/pending_revoke/手动授权 + 重复 claim 不新增 + no-store；头像默认 / 自定义模板 URL；头像主失败回退成功 + 缓存 + 双失败 404 + 未验证不请求 + API avatar 字段）。`test_platform_meta.py` 新增前端契约。全量 **111 passed, 39 warnings in 约 43.0s**；`node --check app/static/app.js` 通过。
- **浏览器验收**（本地启动后）：<http://127.0.0.1:8000/admin/>；本地 `.env` `DEV_TEST_LOGIN_ENABLED=true`，点 TestAuthor 登录 → 侧栏应见 玩家中心 / 作者工作台 两组；打开任意模型「授权管理」→ 手动填写未注册 UUID → 应显示“来源：手动 UUID 授权 / 已绑定平台账号：否”；到模型市场打开模型详情 → 未领取按钮“自助领取授权” → 点击后变置灰“已领取”；作者可点玩家中心「我的授权」看到该模型；顶部、个人资料、公开作者资料页、管理员用户 / 作者列表显示正版头像（第三方服务不可达时自动显示字母占位，不报 JS 错误）。手动 UUID 授权不需要玩家先注册，仍无购买 / 订单 / 支付入口。

### 14.7 阶段一最终交接（2026-12-29，阶段二开始前阅读）

- **当前状态**：阶段一全部完成并推送到 GitHub `main`；仓库 <https://github.com/Inaba-Am/ysm-model-platform.git>，最新提交以 `git log -1 --oneline` 为准。全量自动化测试 **111 passed**（39 warnings），`node --check backend/app/static/app.js` 通过；无独立前端构建流水线。
- **启动**：根目录双击 `start-backend.cmd`，或 `cd backend` 后运行 `.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000`；Web 后台 <http://127.0.0.1:8000/admin/>，Swagger <http://127.0.0.1:8000/docs>，健康检查 <http://127.0.0.1:8000/api/health>。完整依赖安装与配置见第 3 节。
- **开发测试登录**：`backend/.env` 或环境变量设 `DEV_TEST_LOGIN_ENABLED=true` 并重启后端 → 登录页只显示 **TestAdmin / TestAuthor / TestUser** 三个快捷按钮（`admin` / `test_author` / `test_player`，固定测试密码与测试 UUID 见第 3 节表格；仅本地测试用途）；设回 `DEV_TEST_LOGIN_ENABLED=false` 并重启 → 登录页只显示 Microsoft OAuth 入口（OAuth 未配置时仅显示未启用配置提示）。生产必须关闭 `DEV_TEST_LOGIN_ENABLED` 与 `SEED_TEST_ACCOUNTS`，并删除测试账号。
- **生产认证 / 外部等待项**：生产强制 Microsoft OAuth，不提供本地密码登录 / 注册表单；管理员可用 `BOOTSTRAP_ADMIN_MINECRAFT_UUID` 首次 OAuth 登录初始化。Minecraft API 访问审批（<https://aka.ms/mce-reviewappid>）尚未完成；在审批通过前，真实 OAuth 最后一步（`login_with_xbox` → `minecraft_app_not_approved`）返回 403 属正常，MockTransport / 开发测试登录可完整回归其余流程。
- **仓库排除项**：`.gitignore` 排除 `.env` / `.env.*`（仅保留 `.env.example` 占位）、`*.db*` / `*.sqlite*`、`backend/data/`、`storage/`、`uploads/`、`*.ysm`、`*.log`、`*.pem` / `*.key` / `*.p12` / `*.pfx`、`secrets/`、`backend/.venv/` / `.venv/` / `venv/`、`node_modules/`、`dist/` / `build/`、`backend/.test_runs/`、`__pycache__/`、`.pytest_cache/` 等。本机 `backend/.env`、本地数据库、上传文件与测试运行产物均未跟踪；仓库无真实 Microsoft Client Secret / JWT SECRET_KEY / API Key / 密码 / GitHub Token。
- **阶段二（新开会话，仅做 Forge 1.20.1 客户端基础）**：只实现登录、进服同步 + 冷却、下载校验、玩家独立目录、临时下载成功再替换、本地只留当前生效版、完成提示。**先不做广播；暂不碰 YSM 协议**；不创建 server-plugin / ysm-adapter，不开始阶段三 / 四。进入阶段二前先确认客户端平台地址可配置（不要写死 `localhost` / `127.0.0.1`），并先定义旧模型更新替换规则（临时文件下载 → 类型 / 大小 / SHA-256 校验 → 成功再替换 → 失败保留旧模型 → 本地只留当前生效版）。

## 15. 阶段二：Forge 1.20.1 客户端基础（2026-12-29 初版记录）

> **本节保留初版（0.1.0，复用网页 JWT 临时方案）的实现与测试记录；该令牌方案已被第 16 节修订取代。**
> 当前生效实现（0.2.0，独立客户端令牌 + 可移植构建）以第 16 节、`client-mod/README.md`、`client-mod/MANUAL_ACCEPTANCE.md` 为准；
> 第 15.3 / 15.4 的同步、目录探测、下载校验替换规则与配置项在修订后保持不变。

### 15.1 范围与边界

- 新增 `client-mod/`：Minecraft 1.20.1 + Forge 47.3.0 的**仅客户端**模组，modId `ysm_platform_client`，Java 17，ForgeGradle 6.0.54 + Gradle 8.8，产物 `client-mod/build/libs/ysm-client-0.1.0.jar`（reobf 后）。`IExtensionPoint.DisplayTest.IGNORESERVERONLY`，服务器无需安装。
- **只做**：登录 / 令牌、进入世界按已验证 UUID 冷却同步、`GET /api/models/mine`、YSM 模型目录动态探测、逐玩家隔离目录、下载进度、临时下载 → 类型 / 大小 / SHA-256 校验 → 成功再原子替换、失败保留旧模型、本地只留当前生效版本、更新提示重启生效、撤销 / 删除只清平台管理目录、明确完成提示（只提示、不自动执行任何 YSM 指令、不自动重载、不自动切换）。
- **不做**：广播、YSM 频道 / payload / 协议调用、引用 YSM / GeckoLib 类、`server-plugin`、`ysm-adapter`、自动切换模型、任何后端 API / 数据库变更。模组不读写 YSM 配置。
- 初版曾复用阶段一既有接口（`/api/auth/me`、`/api/auth/dev-login`、`/api/models/mine`、`/api/models/{id}/download`）并复制网页 JWT；**修订后已改为独立客户端令牌 + `/api/client/*` 专用接口**（见第 16 节），客户端源码中已无 `/api/auth/*` 依赖与 `dev-login` 命令。

### 15.2 登录 / 令牌（初版，已由第 16 节取代）

初版曾让网页「账号管理」复制当前登录 JWT 作为客户端 Bearer 令牌，并支持 `/ysmplatform dev-login`。该方案已被废止：
网页登录 JWT 只用于网页会话；游戏内改为使用网页「账号管理 → 客户端令牌」生成的独立 `ysm_client_...` 令牌，并同时携带当前游戏玩家正版 UUID。
完整设计与流程见第 16 节与 `client-mod/README.md`。

### 15.3 同步与目录

- `ClientPlayerNetworkEvent.LoggingIn` 触发自动同步：按令牌账号的**已验证 Minecraft UUID** 分别记录冷却时间（`syncCooldownSeconds` 默认 300 秒，持久化在 `players/<uuid>.json`，重进游戏仍生效）；手动 `/ysmplatform sync` 不受冷却限制。网络 / 磁盘 I/O 在独立守护线程，同一时刻只允许一个同步；结果与进度切回客户端主线程显示。
- YSM 目录运行时探测（`YsmDirectoryLocator`）：配置 `ysmModelDirectoryOverride`（必须已存在）优先；否则按 `ModList` 判定——加载 `ysm`（YSM 3.x 快照）→ `<gameDir>/ysm/model`，加载 `yes_steve_model`（YSM 2.x）→ `<gameDir>/config/yes_steve_model/custom`；无法判定时按目录存在性（`ysm/model` 优先于 `config/yes_steve_model`）；都没有则提示未探测到，不创建随机目录。依据：YSM 官方 Wiki 与官方仓库 `dev/1.20` 快照说明（见 `client-mod/README.md` 顶部链接）。
- 平台管理目录固定为 `<探测到的 YSM 模型目录>/ysm-platform/<已验证 UUID>/`。YSM 2.2.1+ 会递归扫描 `custom/` 下最多 16 层子目录，YSM 3.x 快照扫描 `ysm/model`，因此无需调用 YSM 协议即可让 YSM 列表出现平台下载的 `.ysm`，由玩家自行切换。

### 15.4 下载 → 校验 → 替换（核心状态机，`ModelSynchronizer`，与 Minecraft 解耦可单测）

1. 元数据预检：`id>0`、`source_type∈{upload,url}`、SHA-256 为 64 位十六进制、`file_size>0` 且 ≤ `maxDownloadBytes`（默认 256 MiB）；不满足直接失败、不下载、不删除旧模型。
2. 与本地清单对比：`sha256_hash` + `file_size` 相同、文件存在且大小一致 → unchanged（不重复下载）；仅模型改名 → 本地原子重命名，不重新下载。
3. 新增 / 更新：受控接口流式下载到 `.tmp/<id>-<时间>-<随机>.part`（非 `.ysm` 扩展名，YSM 扫描不会加载半成品）；超声明大小或上限立即中止。网络 / HTTP 失败 → 删除临时文件，旧模型与旧清单原样保留。
4. 校验顺序：非空 → ≤ 上限 → 大小 == `file_size` → SHA-256 == `sha256_hash` → `YsmFileValidator` 的 YSGP 头预检（与后端 `is_valid_ysm_file` 同规则：v1/v2 魔数 + 大端版本 1/2 且 ≥24 字节；v3 BOM + `YSGP` 文本头含 `<format>N`(N>0) 与 `<crypto>3`、NUL 后小端版本 3、至少 64 字节尾部）。任一失败 → 删临时文件、保留旧模型 / 旧清单并标记“旧版本已保留”。只做结构预检，不解密 / 不执行。
5. 全部通过后才替换：先把旧目标移到 `.tmp/` 备份 → `ATOMIC_MOVE`（不支持时退回普通 move + REPLACE_EXISTING）落位新文件 → 失败则恢复备份 → 成功后删除备份；模型改名时删除旧文件名文件（删不掉记入 `staleFiles` 下次同步重试）。
6. 最终文件名 `<modelId>-<清理后的模型名>.ysm`（清理控制字符 / 路径分隔符 / 非法符号，空名回退 `model`，≤64 字符）；清单文件名解析用 `resolveInside` 拒绝 `..` / 绝对路径 / 盘符。
7. 状态每次变更后原子写回 `players/<uuid>.json`；每个模型只保留当前生效版本文件。
8. `/api/client/models/mine` 中不再出现的模型（授权撤销 / 到期、模型删除 / 不可访问）：只删除清单记录过的平台管理文件并移出清单；删除失败保留下次重试。**清单之外的文件（包括玩家自己放在 YSM 目录里的任何文件）一律不碰。** 令牌本身失效 / 401 / 403 时直接中止同步、不进入清理流程，本地旧模型保持不变。

### 15.5 玩家可见提示

- 新模型：`模型「<模型名>」已下载，请重载 YSM（或执行 /ysm model reload / 重进世界）后自行切换`（绿色；多个模型同批各一条；不自动重载 / 不自动切换）。
- 更新：`模型「<模型名>」已更新，请重载/重启游戏后生效`（金色；多个模型同批各一条）。
- 撤销 / 删除清理：`模型「<模型名>」授权已撤销/已清理，重载后生效`（灰色；多个模型同批各一条）。
- 失败：`模型 <名> 同步失败：<原因>`（红色；旧版本保留时追加“（旧版本已保留）”）。
- 下载中动作栏显示百分比与 MiB 进度（节流约 150–200ms）；手动同步无变化时提示“同步完成：已是最新（N 个授权模型）”，自动同步无变化保持静默。

### 15.6 配置项（`config/ysm_platform_client-client.toml`）

| 键 | 默认 | 说明 |
| --- | --- | --- |
| `platformBaseUrl` | `""` | 必填；只接受 http/https 绝对地址（生产建议 HTTPS），可带路径前缀，不允许 query / fragment / userinfo；修改后旧会话失效需重登 |
| `syncCooldownSeconds` | `300` | 进入世界自动同步冷却（秒，按 UUID 分别计时）；0 = 每次进入世界都同步；手动同步不受限 |
| `requestTimeoutSeconds` | `30` | 连接 / 响应头超时秒数（5–300） |
| `maxDownloadBytes` | `268435456` | 单模型下载大小硬上限（1 KiB–2 GiB） |
| `ysmModelDirectoryOverride` | `""` | 空 = 自动探测；否则必须是已存在的 YSM 模型根目录（相对路径相对 gameDir）；不静默回退 |

### 15.7 自动化与验收（本轮实际结果）

- `mc_gradle build`（`client-mod`）：**BUILD SUCCESSFUL**；产物 `client-mod/build/libs/ysm-client-0.1.0.jar`（reobf 后）；jar 内 `META-INF/mods.toml` 已展开为 `modId="ysm_platform_client"` / `version="0.1.0"` / `loaderVersion="[47,)"` / forge + minecraft 依赖区间正确；manifest 含 `Implementation-Version: 0.1.0`。
- 客户端 JUnit（`gradlew test`）：**41 passed** + 1 个默认可跳过的真实后端端到端用例（`RealBackendIntegrationTest`）。覆盖：YSGP v1/v2/v3 头校验与伪装 / 截断 / 错误版本拒绝（6 项）、平台地址 / 同源 / UUID（5 项）、YSM 两种目录布局 / 覆盖目录 / 启发式（6 项）、`ModelSynchronizer` 安装 / 幂等 / 更新只留当前版本 / 仅改名不重下 / SHA-256 不符保留旧模型 / 大小不符 / 伪装类型 / 下载异常 / 撤销清理不碰玩家文件 / 元数据非法不下载 / 本地文件丢失重下 / stale 重试 / 进度与重复 ID（12 项）、会话与平台地址绑定 / 逐 UUID 状态 / 文件名清理与防越界 / 备份替换（4 项）、`PlatformApiClient` 真实 HTTP 桩（8 项：登录校验、dev-login、`/mine` 契约、401 文案、Bearer 下载、跨源重定向丢弃令牌、403/401 错误体映射、不可达平台）。
- 真实后端端到端（临时 SQLite + 临时存储目录启动真实 Uvicorn，`DEV_TEST_LOGIN_ENABLED=true`，端口 8765）：**1 passed**。执行 dev-login(author/user) → 作者 multipart 上传私有 `.ysm` → 按 TestPlayer UUID 授权 → 客户端 `me` / `mine` → 下载安装并校验 → 第二次同步 unchanged 不重复下载 → 作者重新上传更新 → 客户端替换且旧版本不保留 → 作者立即撤销授权（带 `confirmation`：`confirm` + `acknowledge_immediate`）→ 客户端只清理平台管理目录中该模型，玩家自己放在 `custom/` 的 `.ysm` 仍在。跑完已删除临时数据库 / 存储并关闭临时进程。
- 后端全量回归：**113 passed**（原 111 项全部保持通过；新增 `tests/test_phase2_client_contract.py` 2 项：Web 控制台复制令牌入口且无新增后端端点；`client-mod` 无写死本机地址 / 无网络频道或 YSM 协议 API / 覆盖必需行为关键字 / 构建元数据钉选）；`node --check backend/app/static/app.js` 通过。
- **未执行**：本机未用带图形界面的真实 Minecraft 客户端 + YSM 做手动冒烟（无正版会话 / OpenGL 无头环境限制）；游戏内命令交互、动作栏进度与 YSM 列表加载显示需在装有 YSM 的客户端手工确认。核心逻辑、HTTP 契约、真实后端全链路与 jar 元数据均已自动化验证。

### 15.8 已知限制（阶段二）

- 目录自动探测面向 YSM 2.2.1+ 与 3.x 快照；≤2.2.0 的 YSM 不识别子目录，平台隔离目录中的模型不会出现在其界面（可升级 YSM）。
- 冷却与隔离目录以**当前游戏玩家（启动器账号）UUID** 为准；令牌必须与当前游戏 UUID 匹配，否则 403“该令牌属于其他正版账号”。客户端令牌无自动过期，可随时在网页单独撤销 / 重新生成；`/ysmplatform logout` 只删本地令牌文件，不吊销服务端令牌。
- 单线程顺序下载、无断点续传；失败后按冷却在下次进入世界重试或手动 `/ysmplatform sync`。令牌明文保存在本机 `ysm-platform/sessions/<uuid>.json`（模组访问平台必需），平台数据库只存哈希；共享电脑请及时在网页撤销令牌。
- 外链模型经平台受控下载 307 后直接读取外链内容，客户端始终执行大小 / SHA-256 / YSGP 头校验，不通过不落位；仍不代理内容、不验证模型加密完整性、不解密 / 不执行 / 不反序列化模型。

## 16. 阶段二修订：独立客户端令牌 + 可移植构建（2026-12-29，当前生效）

> 完整安装 / 配置 / 命令 / 替换规则 / 安全说明见 `client-mod/README.md`；非开发者游戏内手动验收步骤与自动化覆盖对照见 `client-mod/MANUAL_ACCEPTANCE.md`。

### 16.1 独立客户端令牌（替代“复制网页登录 JWT”）

- **数据表 `client_tokens`**（ORM `ClientToken`，`init_database()` 幂等建表，不动旧表）：`id, user_id(FK users CASCADE), minecraft_uuid(绑定生成时的已验证正版 UUID), label(默认“客户端令牌”, ≤64), token_hash(唯一，仅 SHA-256), prefix(展示用 ysm_client_ + 8 位), status(active/revoked), created_at, last_used_at, revoked_at, revoked_by_id`。**不存明文**；明文只在生成 / 重新生成响应出现一次；不写日志、列表 / 撤销 / 重新生成响应均不含明文或哈希。
- **仅已验证账号可生成**：`POST /api/auth/client-tokens` 要求当前用户 `minecraft_verified=true` 且有规范化 `minecraft_uuid`（否则 403 `minecraft_not_verified`），令牌绑定该 UUID；标签可空默认“客户端令牌”，≤64 字符、拒绝控制字符；多余字段 422。
- **网页管理接口（只接受网页登录 JWT，`CurrentUser`；只能管理自己的令牌，他人令牌按 404 不泄露存在）**：
  - `GET /api/auth/client-tokens` → 自己的令牌列表（元数据：id,label,prefix,minecraft_uuid,status,is_active,created_at,last_used_at,revoked_at），按 id 倒序；
  - `POST /api/auth/client-tokens` `{label?}` → 201 `ClientTokenCreatedOut`（元数据 + `token` 明文一次）；
  - `DELETE /api/auth/client-tokens/{id}` → 200 撤销（`status=revoked`、`revoked_at`、`revoked_by_id`），立即失效；重复撤销 / 撤销后重新生成 → 409 `client_token_revoked`；
  - `POST /api/auth/client-tokens/{id}/regenerate` → 201：旧令牌立即撤销，新令牌沿用标签并绑定当前已验证 UUID，返回新明文一次；已撤销 → 409。
- **客户端鉴权依赖 `deps.get_client_token_context`（只用于 `/api/client/*`）**：`Authorization: Bearer ysm_client_...` + **`X-Minecraft-UUID`** 请求头。顺序校验：Bearer 与 `ysm_client_` 前缀（网页 JWT / 空值 / 未知格式一律 401 `client_token_invalid`，不回显令牌）→ UUID 头存在且合法（否则 401 `minecraft_uuid_required` / `minecraft_uuid_invalid`）→ 令牌哈希查库且 `status=active`、未撤销（否则 401 `client_token_invalid`）→ 账号存在、未删除、active（删除 401、禁用 403 `client_account_disabled`、其他非 active 403 `client_account_inactive`）→ 账号已验证且账号当前 UUID == 令牌绑定 UUID（否则 401）→ 请求头 UUID == 令牌绑定 UUID（否则 **403 `client_token_uuid_mismatch`“该令牌属于其他正版账号”**）→ 更新 `last_used_at` 并提交。失败不更新 `last_used_at`。
- **客户端专用接口 `/api/client/*`（`routers/client.py`；只认独立客户端令牌，网页 JWT 一律 401；客户端令牌调任何网页接口也一律 401，两套凭证严格区分）**：
  - `GET /api/client/me` → `{user: UserOut, token: {id,label,prefix,minecraft_uuid,status,created_at,last_used_at}}`，`Cache-Control: no-store`；
  - `GET /api/client/models/mine` → `ClientModelOut[]`：`id,name,version,source_type,file_size,sha256_hash,download_url(恒为受控地址 <base>/api/client/models/{id}/download),updated_at`，按 id 升序，`Cache-Control: no-store`；**只返回令牌绑定 UUID 的有效授权**（active 或未到期 pending_revoke，且模型 active/taken_down 或未到期 pending_delete）——私有未授权、公开未领取、他人授权、已撤销授权一律不返回；外链真实 URL、local_path 等不出现在列表；
  - `GET /api/client/models/{id}/download` → 再次校验该令牌 UUID 对目标模型有效授权（管理员 / 作者身份不绕过授权；仅凭模型 ID 不能下载）；deleted/purged 404；未授权 403 且不泄露外链；上传模型 200 `application/octet-stream` 附件；外链模型鉴权通过后 307 到外链；`Cache-Control: no-store`。
- **Web 控制台「账号管理 → 客户端令牌」区域**（纯前端 `app.js` + `styles.css`；旧的“复制客户端令牌”（复制网页 JWT）按钮已移除）：令牌名称输入 + **生成客户端令牌** → 新令牌一次性显示框（明文 `ysm_client_...`、归属“正版名 · UUID 后 6 位”、仅显示这一次、复制令牌按钮、使用指引）；下方列表：名称 / 标签、前缀、归属、创建时间、最后使用时间（或“从未使用”）、状态（有效 / 已撤销）、操作（重新生成 / 撤销，撤销与重新生成有确认提示）；明文只保存在内存 `state.newClientToken`，离开账号管理页即清除；不提供任何复制 `state.token`（网页 JWT）的入口。
- **客户端（`client-mod` 0.2.0）**：`/ysmplatform set-url <url>`（校验并写入 Forge CLIENT 配置 `platformBaseUrl`，也支持别名 `/model-platform`）；`/ysmplatform login [客户端令牌]`（无参数读剪贴板；本地先校验 `ysm_client_` 前缀，网页 JWT / 空值直接拒绝“这不是客户端令牌”）→ 读取当前游戏玩家正版 UUID（`Minecraft.getUser().getProfileId()`）→ `GET /api/client/me` + Bearer 令牌 + `X-Minecraft-UUID` → 匹配：按当前游戏 UUID 保存会话到 `<gameDir>/ysm-platform/sessions/<uuid>.json` 并立即同步一次；不匹配：提示“该令牌属于其他正版账号，未保存令牌”，不写入；其他失败不保存、不覆盖已有有效令牌。旧版 `session.json` 与 `dev-login` 命令已移除，发现旧 `session.json` 即删除。`/ysmplatform sync`、`/ysmplatform status`、`/ysmplatform browser`、`/ysmplatform logout`、`/ysmplatform help` 保留；状态最多显示令牌标签 + 前缀 + 令牌 ID，任何提示不回显完整令牌。`PlatformApiClient` 改为 `clientMe / clientMine / clientDownload`（移除 `loginWithToken / devLogin / me / mine / openDownload`）；下载跨源重定向时同时丢弃 `Authorization` 与 `X-Minecraft-UUID`；401 `client_token_invalid` 映射为“客户端令牌无效或已被撤销，请在网页「账号管理 → 客户端令牌」重新生成并重新执行 /ysmplatform login 绑定”，403 `client_token_uuid_mismatch` 映射为“该令牌属于其他正版账号”。
- **同步失败语义**：`runSync` 先 `clientMe` / `clientMine`，任一认证失败（401/403、令牌撤销、UUID 不匹配）或网络失败直接提示并返回，**不进入 `ModelSynchronizer`** → 本地旧模型、清单、玩家自有文件完全不动；只有成功拿到当前 UUID 的授权列表后，才按既有规则下载 → 校验 → 替换 / 清理平台管理目录（`/api/client/models/mine` 中消失的已安装模型才会被清理）。

### 16.2 可移植构建（JDK 17，不写死本机路径）

- 项目 `client-mod/gradle.properties` **不含 `org.gradle.java.home` 等本机 JDK 绝对路径**（只保留注释说明与 `org.gradle.jvmargs=-Xmx3G`、`org.gradle.daemon=false`）；仓库内不包含任何本机 JDK 目录的绝对路径。
- 要求：Gradle 8.8 需运行在 JDK 17–21 上；ForgeGradle 6.0.54 + Forge 1.20.1-47.3.0；foojay 0.7.0 自动装编译工具链 17。
- 本机做法：仓库外的用户级 `~/.gradle/gradle.properties` 写 `org.gradle.java.home=<本机 JDK 17 目录>`（不入库）；或终端设置 `JAVA_HOME=<JDK 17 目录>`。`client-mod/README.md` §1 写明两种方式与命令。
- 验证：临时移开用户级配置、只设环境变量 `JAVA_HOME` 指向本机 JDK 17 执行 `gradlew.bat clean build --no-daemon` → **BUILD SUCCESSFUL**（10 tasks executed，测试通过）；恢复用户级配置后 `mc_gradle build` 同样成功。

### 16.3 修订后自动化与验收结果

- **后端全量回归：121 passed**（`backend/`：`.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider --disable-warnings`）：阶段一原 111 项全部通过 + 新增 `tests/test_client_tokens.py` 8 项 + 更新后的 `tests/test_phase2_client_contract.py` 2 项。`test_client_tokens.py` 覆盖：生成只显示一次明文 / 数据库仅存 SHA-256 哈希 / 无明文列 / 日志与列表不回传；默认标签与标签校验；未验证账号 403；客户端令牌 + `X-Minecraft-UUID` 校验 / UUID 不匹配 403 精确文案 / 缺或非法 UUID 头 401 / 无令牌 / 未知令牌 / 网页 JWT 冒充 401 / 撤销后 401 且不更新 `last_used_at`；网页接口拒绝客户端令牌（`/api/auth/me`、`/api/models/mine`、`/api/models/mine/cards`、`/api/auth/client-tokens`、`/api/profile`）；只能操作自己的令牌（他人撤销 / 重新生成 404 且令牌仍有效）；撤销 / 重复撤销 409 / 重新生成旧令牌立即失效、新令牌可用并沿用标签与绑定 UUID；模型列表只含当前 UUID 有效授权（私有已授权 / 公开已领取 / 外链已授权在列；私有未授权 / 公开未领取 / 他人授权 / 已撤销授权不在列）、字段契约、受控 `download_url`、外链真实 URL 与 `local_path` 不泄露、`Cache-Control: no-store`；下载：已授权上传 200 字节、已授权外链 307、未授权 403 无泄露、不存在 404、UUID 不匹配 403、网页 JWT 在 `/api/client/*` 401、客户端令牌在网页下载接口 401、管理员令牌不绕过授权、立即撤销后 403、7 天缓冲期内仍可用且到期后（清理未跑）立即 403、令牌撤销后 401；账号禁用 403 / 启用恢复 / 软删除 401；OpenAPI 新增接口路径。
- 契约测试 `tests/test_phase2_client_contract.py` 2 项：Web 控制台含客户端令牌生成 / 列表 / 撤销 / 重新生成 / 一次性明文显示区且**已移除复制网页 JWT 的旧入口**、OpenAPI 含 6 个新接口且无商业化路径；`client-mod` 主代码无 localhost / 127.0.0.1、只调用 `/api/client/*`、无 `/api/auth/*` 与 `dev-login`、含 `X-Minecraft-UUID` / `ysm_client_` 校验与“该令牌属于其他正版账号”、无 `SimpleChannel / NetworkRegistry / ChannelBuilder / PacketDistributor / RegisterPayloadHandlersEvent` 等网络频道 API、不引用 YSM / GeckoLib 类、命令含 `set-url/login/sync/status` 与 `/model-platform` 别名、`gradle.properties` 无未注释的 `org.gradle.java.home` 且钉选 Forge 1.20.1 / ForgeGradle 6.0.54 / Java 17 / reobfJar。
- `node --check backend/app/static/app.js` 通过（DSH 内置 Node）。
- **客户端构建**：`mc_gradle build` 与 `JAVA_HOME` 环境变量构建均 **BUILD SUCCESSFUL**；产物 `client-mod/build/libs/ysm-client-0.2.0.jar`（reobf 后）；jar 内 `META-INF/mods.toml` 展开为 `modId="ysm_platform_client"` / `version="0.2.0"` / `loaderVersion="[47,)"` / forge `[47,)` / minecraft `[1.20.1,1.21)`，manifest `Implementation-Version: 0.2.0`。
- **客户端 JUnit：44 passed**（`YsmFileValidatorTest` 6、`PlatformUrlTest` 5、`YsmDirectoryLocatorTest` 6、`ModelSynchronizerTest` 12、`SessionAndFilesTest` 5、`PlatformApiClientTest` 10）+ **`RealBackendIntegrationTest` 1 passed**（真实临时后端，默认 `gradlew test` 时跳过：45 项中 1 skipped）。`PlatformApiClientTest` 覆盖：`cleanClientToken` 拒绝网页 JWT / 空值 / 缺前缀；`clientMe` 发送令牌 + UUID 并解析账号与令牌摘要；UUID 不匹配 me/mine/download 均 403 `client_token_uuid_mismatch`“该令牌属于其他正版账号”；撤销 / 无效令牌 401 文案；`clientMine` 字段契约；下载携带 Bearer + `X-Minecraft-UUID`；跨源重定向同时丢弃两个头；403 `not_authorized` / 401 错误体映射；非法 UUID；不可达平台网络错误。`SessionAndFilesTest` 新增“按游戏 UUID 分文件保存、不同账号令牌不混用”。`ModelSynchronizerTest` 12 项（安装 / 幂等 / 更新只留当前版 / 仅改名不重下 / SHA-256 不符保留旧模型 / 大小不符 / 伪装类型 / 下载异常 / 撤销清理不碰玩家文件 / 元数据非法不下载 / 缺失本地文件重下 / stale 重试 / 进度与重复 ID）继续通过。
- **真实后端端到端 1 passed**（临时 SQLite + 临时 `STORAGE_BASE_DIR` 启动真实 Uvicorn，端口 8765，`DEV_TEST_LOGIN_ENABLED=true`）：作者上传两个私有模型（仅一个授权给 TestPlayer UUID）→ 玩家在网页生成客户端令牌（列表无明文）→ `/api/client/me`（令牌 + UUID）→ UUID 不匹配 403 精确文案 → 网页 JWT 被本地拒绝 → `/api/client/models/mine` 只含已授权模型且为受控下载地址 → 未授权模型下载 403“未获授权下载该模型” → 下载安装校验 → unchanged → 作者更新文件 → 替换且旧版本不保留 → 重新生成令牌（旧令牌 401、新令牌可用）→ 撤销令牌后本地旧模型仍在 → 新令牌继续同步 unchanged → 作者立即撤销授权（`confirm` + `acknowledge_immediate`）→ 客户端只清理平台管理目录中的模型，玩家自己放在 `custom/` 的 `.ysm` 仍在。跑完临时数据库 / 存储已删除、临时进程已关闭、端口 8765 已关闭。
- **未执行**：带图形界面的真实 Minecraft 客户端 + YSM 手动验收（本机无正版启动会话 / 无头 OpenGL 环境）；需按 `client-mod/MANUAL_ACCEPTANCE.md` 在真实客户端完成（包括游戏内命令显示、下载进度动作栏、YSM Alt+Y 能看到模型并手动切换、更新重启生效等）。

## 17. 阶段二测试补丁：开发模式真实正版 UUID 本地联调（2026-12-30）

> 目的：Mojang API 审批未完成、真实 Microsoft OAuth 最后一步会 403 的前提下，仍能用**真实 1.20.1 正版客户端**（`DEV_TEST_LOGIN_ENABLED=true` 本地模式）完整测试客户端令牌绑定、UUID 校验、下载校验、更新替换、撤销清理。**生产（`DEV_TEST_LOGIN_ENABLED=false`）保持强制 Microsoft OAuth，所有开发绕过入口隐藏且后端一律 403。**

### 17.1 后端：仅开发测试模式可用的真实 UUID 绑定

- 新增 [dev_test.py](backend/app/routers/dev_test.py)（`auth_router = /api/auth`、`admin_router = /api/admin`），每个路由第一步 `_require_dev_enabled(settings)`：`DEV_TEST_LOGIN_ENABLED=false` → **403 `dev_test_login_disabled`**，不依赖前端隐藏。
- **模拟微软验证登录**：`POST /api/auth/dev-login/simulate-microsoft`，body `{minecraft_uuid, minecraft_name}`（extra forbid）。仅开发模式：UUID 规范化（支持无连字符 / 大写）、正版名校验 `[A-Za-z0-9_]{3,16}`（否则 422）；按已验证 UUID 查找账号——存在则检查未删除 / 未禁用 / active（禁用 / 删除 / 待审批 403 `account_disabled` / `author_pending`）、刷新 `minecraft_name`（display_name 仅在跟随默认时更新）、回填未关联授权与通知；不存在则创建 `active`、`role=player`、已验证、`!oauth!` 占位密码（不可密码登录）的账号，用户名 / 展示名冲突自动加 UUID 后缀；签发 JWT（`TokenOut`）。不请求微软 / Minecraft 网络。请求日志只记 user_id / username / minecraft_uuid。
- **管理员开发测试账号绑定**（需管理员 JWT + 开发模式）：
  - `GET /api/admin/dev-test-accounts` → `DevTestAccountOut[]`：`key(admin|author|user), label(TestAdmin/TestAuthor/TestUser), username, role, status, minecraft_uuid, minecraft_name, minecraft_verified`；按需幂等种子测试账号。
  - `PATCH /api/admin/dev-test-accounts/{account}`（`account` 接受 `admin|author|user` 或 `TestAdmin|TestAuthor|TestUser`，未知 404），body `{minecraft_uuid?, minecraft_name?}`（extra forbid）：**两者必须同时提供或同时留空**（否则 422）；规范化 UUID + 正版名校验；UUID 已被其他已验证账号绑定 → **409 `minecraft_uuid_conflict`**；保存后 `minecraft_verified_at=utcnow()`（标记已验证）、检测并更新默认 display_name、回填未关联授权 / 通知；两者留空 = 清除绑定（回到未验证）。修改后该测试账号可正常 `dev-login` 登录并生成绑定新 UUID 的独立客户端令牌；此前绑定旧 UUID 的客户端令牌因账号 UUID 不再匹配自动 401。写入前后 `db.commit` / `IntegrityError` 回滚 409 `dev_test_account_conflict`。
- 生产模式（`DEV_TEST_LOGIN_ENABLED=false`）实测：`POST /api/auth/dev-login/simulate-microsoft` 403 `dev_test_login_disabled`；`GET/PATCH /api/admin/dev-test-accounts*` 管理员 JWT 也 403 `dev_test_login_disabled`（未登录 401）；不创建任何账号、不种子测试账号；原 `/api/auth/dev-login` 仍 403、`/api/auth/dev-login/options` 仍 `{enabled:false,accounts:[]}`（响应结构未变，旧测试兼容）。

### 17.2 Web 登录页 / 系统设置改动

- `index.html`：`#dev-login-area`（仍在 `hidden` 初始态，由后端开关控制）内保留 TestAdmin / TestAuthor / TestUser 快捷按钮，并新增 **模拟微软验证登录表单** `#dev-sim-login-form`（`#dev-sim-uuid` 真实正版 UUID、`#dev-sim-name` 正版玩家名、`#dev-sim-login-btn` 提交），提示“仅本地 / 自动化测试”“仅 DEV_TEST_LOGIN_ENABLED=true 的本地 / 测试环境…生产环境不显示，接口也返回 403”。`#oauth-login-area` 增加 `#oauth-dev-hint`（dev + OAuth 同时启用时提示：Microsoft 按钮仍可尝试，但审批完成前可能 403，本地联调优先用开发测试登录）。页脚过时文案“阶段一仅包含后端、数据库、API 与 Web 后台”改为通用说明 `YES Model Platform · 模型授权 · 分发 · Forge 客户端同步`。
- `app.js` 的 `renderAuthOptions()`：`dev-login-area` 仅由 `dev` 控制显隐；`oauth-login-area` 仅由 `oauth` 控制显隐（**dev 模式不再隐藏已启用的 Microsoft 按钮**）；`oauth-login-unavailable` 仅在非 dev 且 OAuth 未启用时显示；`oauth-dev-hint` 仅在 dev && oauth 时显示；`startMicrosoftOAuth` 移除 `devTestLoginEnabled` 拦截。`onDevSimulatedLoginSubmit` 提交 `{minecraft_uuid, minecraft_name}` 到 `/api/auth/dev-login/simulate-microsoft`，成功持久化 JWT 并进入控制台，失败在登录页显示后端错误；没有用户名 / 密码表单。
- 系统设置页（管理员，且后端开发测试账号接口实际可用）：`loadSettings()` 在管理员进入设置页时请求 `GET /api/admin/dev-test-accounts`：仅当后端返回 200（即 `DEV_TEST_LOGIN_ENABLED=true`）才把 `state.devTestAccountsAvailable = true` 并保存三行数据；生产模式下该接口返回 403 → `devTestAccountsAvailable = false` → 面板完全不渲染（不再依赖缓存的 dev 登录开关状态）。`renderDevTestAccountsPanel()` 渲染 **「开发测试账号绑定（仅本地测试）」** 面板：TestAdmin / TestAuthor / TestUser 三行，每行两个输入框（UUID、正版玩家名）+ 「保存绑定」按钮（`data-action="save-dev-test-account"`）+ 状态 badge（已验证（仅开发） / 未绑定）；`handleSaveDevTestAccount()` PATCH 并刷新，两框同时留空 = 清除绑定。

### 17.3 客户端辅助信息（`client-mod` 0.2.0）

- `/ysmplatform status` 新增 / 改为显示：`当前游戏玩家：<启动器玩家名>（Minecraft 正版 UUID：<uuid>）`（来自 `Minecraft.getUser().getName()` 与 `getProfileId()`），方便复制到网页绑定测试账号；同时保留平台地址、令牌标签 / 前缀 / 令牌 ID（绝不回显完整令牌）、YSM 目录、管理目录、本地模型数。
- 日志：进入世界与绑定令牌时输出 `当前游戏玩家 <name> UUID <uuid>`（`logCurrentPlayer("客户端进入世界")` / `logCurrentPlayer("客户端令牌绑定请求")`），绑定成功日志记录 `user=… uuid=… tokenId=… tokenPrefix=…`，**不输出完整客户端令牌**。
- 正版 UUID 校验逻辑**未改变**：令牌绑定 UUID != 当前游戏 UUID 仍 403 `client_token_uuid_mismatch`“该令牌属于其他正版账号”，客户端不保存。

### 17.4 非开发者本地联调步骤（真实 1.20.1 正版客户端）

1. **启动后端并确认开发测试模式**：项目根目录双击 `start-backend.cmd`（本机 `backend/.env` 已设 `DEV_TEST_LOGIN_ENABLED=true`），浏览器打开 <http://127.0.0.1:8000/admin/>，登录页应出现 TestAdmin / TestAuthor / TestUser 快捷按钮 + “模拟微软验证登录”表单；若后台 Microsoft OAuth 也已启用，Microsoft 登录按钮同时显示（审批完成前真实登录可能 403，本地联调不用它）。
2. **启动 1.20.1 Forge + YSM 客户端，用真实正版账号进入**：Minecraft 1.20.1 + Forge 47.3.0 + YSM 2.6.5 Forge 版 + `client-mod/build/libs/ysm-client-0.2.0.jar`（放入 `mods/`），官方启动器用你自己的正版账号启动 Forge 配置，进入单人世界。
3. **游戏内查看自己的正版 UUID**：`/ysmplatform status` → 记录 `当前游戏玩家：<玩家名>（Minecraft 正版 UUID：<UUID>）`（也可看 `logs\latest.log` 的 `ysm_platform_client` 日志）。此时尚未绑定令牌属于正常。
4. **网页把测试 / 模拟账号绑定到该真实 UUID 并生成客户端令牌**（二选一）：
   - **推荐：模拟微软验证登录**：登录页“模拟微软验证登录 · 仅本地测试”填入游戏显示的 UUID + 正版玩家名 → 点按钮 → 自动查找 / 创建已验证 `active player` 账号并登录 → 侧栏「账号管理」→「客户端令牌」→ 填标签 → **生成客户端令牌** → 黄色框“仅显示这一次”里点 **复制令牌**（明文 `ysm_client_…`，归属显示 `正版名 · UUID 后 6 位`）。
   - **或管理员改测试账号**：登录页点 **TestAdmin** → 「系统设置」→ 页面底部「开发测试账号绑定（仅本地测试）」→ 把 TestUser（或 TestAuthor）的 UUID / 正版玩家名改成真实值 → **保存绑定**（状态“已验证（仅开发）”）→ 退出 → 点 **TestUser**（或 TestAuthor）快捷登录 → 「账号管理」→「客户端令牌」→ 生成并复制。
5. **游戏内绑定并同步**：`/ysmplatform set-url http://127.0.0.1:8000` → `/ysmplatform login <令牌>`（或复制后 `/ysmplatform login` 读剪贴板）→ `/ysmplatform sync`。预期：`客户端令牌已绑定：…（已验证 Minecraft UUID <你的真实 UUID>…）`、动作栏下载进度、绿色 `模型「<模型名>」已下载，请重载 YSM（或执行 /ysm model reload / 重进世界）后自行切换`。
6. **作者上传 / 授权模型后验证**：网页点 TestAuthor（或把 TestAuthor 也绑定到真实 UUID）→ 「我的模型」→ 登记模型上传真实 `.ysm` → 「授权管理」手动输入你的真实 UUID（若 TestAuthor 已绑定该 UUID 则直接授权给自己）。游戏内 `/ysmplatform sync` → 下载进度 → 完成提示；文件落到 `<游戏目录>\config\yes_steve_model\custom\ysm-platform\<你的真实 UUID>\`；**客户端只提示、不自动执行任何 YSM 指令 / 不自动重载 / 不自动切换**：请按提示自行执行 `/ysm model reload`（需 OP / 作弊权限）、重进世界或重启游戏，再按 **Alt + Y** 打开 YSM 模型列表可见该模型并**手动切换**。
7. **失败 / 撤销 / 更新分支**：
   - 令牌不匹配：网页用“模拟微软验证登录”以另一个 UUID（如 `123e4567-e89b-12d3-a456-426614174000` / `OtherPlayer`）登录并生成令牌 → 游戏内 `/ysmplatform login` → 红色 `该令牌属于其他正版账号，未保存令牌…`，`status` 原绑定不变。
   - 令牌撤销：网页「账号管理 → 客户端令牌」点 **撤销** → 游戏内 `/ysmplatform sync` → 红色 `客户端令牌校验失败：客户端令牌无效或已被撤销，请在网页「账号管理 → 客户端令牌」重新生成并重新执行 /ysmplatform login 绑定`；管理目录旧 `.ysm` 仍在。重新生成 / 新生成令牌并 `/ysmplatform login` 后恢复同步。
   - 哈希失败保留旧模型（可请开发者协助）：作者上传 v2 后先不同步，把后端 `backend/storage/models/` 中最新上传的 v2 副本改 1 个字节（不改长度），游戏内 `/ysmplatform sync` → 红色 `模型「<模型名>」同步失败：下载校验失败：SHA-256 不符（旧版本已保留）`，管理目录仍是旧版本且无 `.part` 残留；网页重新上传正确的 v2 后同步成功。
   - 作者更新后重下替换：作者更新模型文件 → 游戏内 `/ysmplatform sync` → 金色 `模型「<模型名>」已更新，请重载/重启游戏后生效`；管理目录只保留一个当前版本文件（旧版本不保留）；客户端不会自动重载，请按提示自行执行 `/ysm model reload` / 重进世界 / 重启游戏后再手动切换。
   - 授权撤销只清平台目录：先在 `config\yes_steve_model\custom\`（平台管理目录外）自己放一个 `my-own.ysm`；作者立即撤销授权 → 游戏内 `/ysmplatform sync` → 灰色 `模型「<模型名>」授权已撤销/已清理，重载后生效`；`ysm-platform\<真实UUID>\` 里该模型被删，`custom\my-own.ysm` 仍在；请自行重载 YSM 后列表才更新。
8. **生产部署要求**：真实上线必须 `DEV_TEST_LOGIN_ENABLED=false`、`SEED_TEST_ACCOUNTS=false` 并删除测试账号；此时登录页不显示 Test* 按钮 / 模拟微软验证表单 / 开发提示，系统设置不显示开发测试账号绑定面板，`/api/auth/dev-login*` 与 `/api/admin/dev-test-accounts*` 后端一律 403。等待 Minecraft API（Mojang）审批通过、配置真实 Azure OAuth 后，再按第 14 节做真实 Microsoft OAuth 全链路测试。完整手动步骤与预期见 `client-mod/MANUAL_ACCEPTANCE.md`。

### 17.5 测试与构建（本轮实际结果）

- 后端全量回归：**125 passed**（阶段一原 111 项全部通过 + 客户端令牌 8 项 + 阶段二契约 2 项 + 新增 `tests/test_dev_real_uuid_binding.py` 4 项：① 模拟微软验证登录创建 / 复用已验证账号、绑定真实 UUID、可生成绑定该 UUID 的客户端令牌、UUID 不匹配 me/mine/download 仍 403、参数校验、禁用账号拒绝；② 管理员把 TestAuthor / TestUser / TestAdmin 绑定到真实 UUID / 正版名后 `dev-login` 返回真实 UUID、旧令牌自动 401、新令牌绑定真实 UUID、TestAuthor 上传并按真实 UUID 授权 / 客户端列表与下载成功、他人令牌 UUID 不匹配 403、绑定冲突 409、非法 / 未知 422 / 404、清除绑定后不能生成令牌；③ 生产模式模拟登录与两个管理员接口全部 403 `dev_test_login_disabled`，不创建 / 不修改任何账号；④ Web 登录页模拟表单、OAuth 不再被 dev 隐藏、系统设置开发绑定面板、页脚文案、OpenAPI 路径契约）。原有 `test_platform_meta.py` 与 `test_identity_profile_oauth.py` 中各 1 项旧“dev 时严格隐藏 Microsoft”断言按新需求更新；其余原回归全部不改通过。
- 客户端：`mc_gradle build` **BUILD SUCCESSFUL**；`client-mod/build/libs/ysm-client-0.2.0.jar`（reobf，69 KB 级；mods.toml `version="0.2.0"`）；JUnit **44 passed + 1 skipped（真实后端端到端默认跳过）**；真实后端端到端 **1 passed**（本轮后端改动不影响独立客户端令牌流程，若需最终重跑记录见 PROGRESS.md 顶部）。`gradle.properties` 无未注释 `org.gradle.java.home`、无任何本机 JDK 路径。
- `node --check backend/app/static/app.js` 通过。

### 17.6 界面修复（2026-12-30）：模拟登录按钮与开发测试账号绑定入口

- **修复“点击模拟微软验证登录只刷新页面”**：`#dev-sim-login-btn` 由 `type="submit"` 改为 **`type="button"`**（点击不再触发浏览器原生表单提交 / 整页刷新），并改为在 `bindEvents()` 中**直接**给按钮绑定 click（`devSimBtn.addEventListener("click", ...)`）、给表单绑定 submit（回车触发，`event.preventDefault()`）；`onDevSimulatedLoginSubmit()` 增加防重复提交标志 `state.devSimSubmitting` 与响应校验（缺 `access_token` / `user` 报错），成功后 `persistAuth` 写入 localStorage 并 `enterApp()` 进入控制台。文档级 submit 委托中旧的 dev-sim 分支已移除，避免与直接监听重复触发。
- **修复系统设置找不到“开发测试账号绑定”入口**：面板显示条件改为后端接口**实际可用性**——`loadSettings()` 对管理员总是先请求 `GET /api/admin/dev-test-accounts`：返回 200（开发模式）→ `state.devTestAccountsAvailable = true` 并渲染三行绑定面板；返回 403（生产）→ 面板完全不渲染。不再依赖可能过期的 `state.devTestLoginEnabled` 缓存；同时在加载/清空登录态时重置该标志。
- **静态资源缓存破坏**：`index.html` 的样式 / 脚本引用改为 `/admin/styles.css?v=20261230`、`/admin/app.js?v=20261230`，避免浏览器继续使用旧版 `app.js`（旧版没有模拟登录监听与绑定面板）导致入口缺失 / 点击刷新。
- **真实浏览器回归（headless Chrome 137 + CDP，临时后端 + 临时数据，已清理）**：登录页开发测试区可见；模拟登录按钮 `type=button`；填入 UUID `aaaaaaaa-…` + `RealSteve` 点击后**未刷新页面**、`#app-screen` 显示、`localStorage['yes.token']` 保存 193 字节 JWT、顶部显示 `RealSteve / 玩家`；退出后点 TestAdmin 快捷登录进入管理员；进入「系统设置」可见 `#dev-test-accounts-card` 标题“开发测试账号绑定（仅本地测试）”与 3 行；把 TestUser 改为 UUID `bbbbbbbb-…` / `RealUser` 点保存 → 行状态显示“已验证”、输入框回填新值、`/api/auth/dev-login user` 返回的新 UUID 即 `bbbbbbbb-…`；全部断言通过（`BROWSER_SMOKE_OK=true`）。
- 自动化测试补充：`test_dev_real_uuid_binding.py` 模拟登录用例新增断言 `token == access_token`、`token_type=bearer`、`expires_in=604800`、返回 JWT 可访问 `/api/auth/me` 与 `/api/profile`（有效会话）；Web 契约新增模拟按钮 `type="button"`、直接 click / submit 监听、`devSimSubmitting`、`devTestAccountsAvailable`、静态资源版本化参数等断言；`test_platform_meta.py` 更新样式表引用断言。**后端全量 125 passed；客户端 44 passed + 真实后端端到端 1 passed（默认 45 项中 1 skipped）；`mc_gradle build` BUILD SUCCESSFUL；`node --check app.js` 通过。**

## 18. 阶段二修订：不自动执行任何 YSM 指令，只给明确提示（2026-12-30）

### 18.1 行为约束

- **客户端只负责下载、校验、落盘和提示**：下载 / 校验 / 替换模型完成后，**不会自动执行任何 YSM 指令**（包括 `/ysm model reload`、`/ysm auth` 或任何其它 `/ysm ...` 命令），**不自动重载 YSM，不自动切换玩家当前模型**；任何场景（单人、局域网、独立服务器）下都不调用命令执行 API。
- 代码核对：`client-mod/src/main` 中没有 `performCommand` / `sendCommand` / `runCommand(` / `ClientCommandHandler` / `executeCommand` 等命令执行调用；`ClientCommands` 只注册本模组自己的 `/ysmplatform` 与 `/model-platform` 客户端命令；`ClientConfig` 没有任何 `auto_reload` / reload 相关配置项（配置仍只有 `platformBaseUrl`、`syncCooldownSeconds`、`requestTimeoutSeconds`、`maxDownloadBytes`、`ysmModelDirectoryOverride` 五项）。提示文本里的 `执行 /ysm model reload` 只是给玩家的文字建议，客户端不会执行它。
- 保留原有全部下载 / 安全逻辑：受控下载（Bearer 客户端令牌 + `X-Minecraft-UUID`、跨源重定向丢弃两个头）→ `.tmp/*.part` 临时文件 → 大小 / SHA-256 / YSGP 文件头校验 → 通过才原子替换 → 失败保留旧模型与旧清单 → 本地只留当前生效版本 → 授权撤销 / 删除只清理平台管理目录中清单记录的模型文件；令牌 / UUID 校验逻辑未改（UUID 不匹配 403“该令牌属于其他正版账号”，不保存；令牌无效 / 撤销 401 保留本地旧模型）。

### 18.2 完成提示文案（`core/SyncMessages`，纯函数只生成文本）

| 场景 | 聊天栏提示（均带 `[YSM 平台] ` 前缀） | 颜色 |
| --- | --- | --- |
| 新模型下载完成 | `模型「<模型名>」已下载，请重载 YSM（或执行 /ysm model reload / 重进世界）后自行切换` | 绿色 |
| 模型更新完成（含改名） | `模型「<模型名>」已更新，请重载/重启游戏后生效` | 金色 |
| 授权撤销 / 模型被删除清理完成 | `模型「<模型名>」授权已撤销/已清理，重载后生效` | 灰色 |
| 下载 / 校验 / 替换失败 | `模型「<模型名>」同步失败：<原因>`（`oldVersionKept=true` 且原因未写“已保留”时追加“（旧版本已保留）”） | 红色 |
| 手动同步无变化 | `同步完成：已是最新（<N> 个授权模型）`；自动同步无变化静默 | 绿色 |

- 多个模型同批完成：**每个受影响模型各一条提示**（每行都含具体模型名），既避免刷屏又保证可识别。
- 下载中动作栏仍显示 `正在下载 <模型名>：<百分比> (<已下载>/<总量> MiB)`（节流约 150–200ms）；`/ysmplatform help` 明确说明不会自动执行任何 YSM 指令 / 不自动重载 / 不自动切换 / 不做广播。
- 任何提示不包含完整客户端令牌；不自动切换玩家当前模型。

### 18.3 代码改动与测试

- 新增 `client-mod/src/main/java/com/yesmodel/platform/client/core/SyncMessages.java`（纯文本构造器：`installedText / updatedText / removedText / failedText / build`，不依赖 Minecraft 类，不引用任何命令 / 网络 / 文件 API）；`ClientSyncService.deliverOutcome` 改为调用 `SyncMessages.build(outcome, manual)` 后只做 `player.displayClientMessage(...)`（聊天栏）与动作栏进度，移除了旧的 `joinNames` 拼接；`sendHelp` 更新为明确不自动执行 YSM 指令。
- 新增 `SyncMessagesTest` **7 项**：新模型提示精确文案（含“请重载 YSM（或执行 /ysm model reload / 重进世界）后自行切换”）、更新提示精确文案、撤销清理提示、失败保留旧版本追加规则与原因、同批多模型逐条可识别、手动无变化计数 / 自动无变化静默、提示不含令牌且不包含“已自动重载 / performCommand”等；原有 `ModelSynchronizerTest` 12 项（含 SHA-256 / 大小 / 类型校验失败保留旧模型、更新替换只留当前版本、撤销清理不碰玩家文件）全部继续通过；`PlatformApiClientTest` / `SessionAndFilesTest` 等令牌与 UUID 校验测试未改继续通过。
- 更新 `backend/tests/test_phase2_client_contract.py`：断言 `SyncMessages` 中三条完成提示 / 失败文案的精确措辞与“只生成聊天栏提示文本、不执行任何命令”说明；断言 `client-mod/src/main` 不含 `performCommand / sendCommand / runCommand( / ClientCommandHandler / executeCommand / autoReload / auto_reload / AUTO_RELOAD`；断言 `ClientConfig` 无 `reload` 配置项；断言 `ClientSyncService` 使用 `SyncMessages.build(` 且说明“不执行任何 /ysm 指令”。
- **测试结果**：后端全量 **125 passed**；客户端 JUnit **51 passed + 1 skipped**（原 44 项 + `SyncMessagesTest` 7 项；真实后端端到端默认跳过，单独执行仍 1 passed）；`mc_gradle build` **BUILD SUCCESSFUL**；`node --check backend/app/static/app.js` 通过；产物 `client-mod/build/libs/ysm-client-0.2.0.jar`（reobf 后，0.2.0）。
- 文档同步：`SPEC.md` 第 13 节、`PROGRESS.md` 顶部、`client-mod/README.md`（顶部摘要、§5.6 提示、§5.6 末尾不执行说明）、`client-mod/MANUAL_ACCEPTANCE.md`（下载完成 / 更新 / 清理提示与“下载完成后按提示自行重载 / 切换”的验收步骤）。

## 19. 阶段二最终收尾与文档确认（2026-12-30，不开始阶段三）

### 19.1 阶段二边界（已确认）

- **交付范围**：仅后端 / Web 客户端令牌与开发模式本地联调支持 + `client-mod/`（Minecraft 1.20.1 / Forge 47.3.0，Java 17，modId `ysm_platform_client`，版本 `0.2.0`）仅客户端基础模组。
- **明确没有（代码中不存在，契约测试锁定）**：
  - 无广播、无联机同步、无网络频道 / payload 分发；
  - 无 YSM 协议实现，不引用 / 不调用任何 YSM 类、不读写 YSM 配置，只向 YSM 会扫描的模型目录写入标准 `.ysm` 文件；
  - **无 `/ysm auth`、无自动执行任何 `/ysm` 指令**（包括 `/ysm model reload`）、**不自动重载 YSM、不自动切换模型**；`ClientConfig` 无 `auto_reload` / `autoReload` 配置项；提示里的 `执行 /ysm model reload` 仅为给玩家的操作建议文字；
  - 无 `server-plugin`、无 `ysm-adapter`（没有 Spigot / Paper 插件、没有服务端模组）。
- **客户端只负责**：独立客户端令牌 + `X-Minecraft-UUID` 鉴权 → 受控下载到 `.tmp/*.part` → 大小 / SHA-256 / YSGP 文件头校验 → 通过才原子替换 → 失败保留旧模型与旧清单 → 本地只留当前生效版本 → 授权撤销 / 模型删除只清理平台管理目录中清单记录的文件（不碰玩家自有文件）→ 聊天栏 / 动作栏提示（不执行命令）。
- **最终提示文案**（`core/SyncMessages` 纯文本生成，全部带 `[YSM 平台] ` 前缀，不含完整客户端令牌）：
  - 新模型：`模型「<模型名>」已下载，请重载 YSM（或执行 /ysm model reload / 重进世界）后自行切换`（绿）
  - 更新：`模型「<模型名>」已更新，请重载/重启游戏后生效`（金）
  - 撤销 / 删除清理：`模型「<模型名>」授权已撤销/已清理，重载后生效`（灰）
  - 失败：`模型「<模型名>」同步失败：<原因>`（红；旧版本保留时追加 `（旧版本已保留）`）
  - 手动无变化：`同步完成：已是最新（<N> 个授权模型）`；自动无变化静默；同批多模型每个模型各一条提示。
- **可移植构建**：`client-mod/gradle.properties` 不含 `org.gradle.java.home` 或任何本机 JDK 绝对路径（仅有注释说明）；项目要求 **JDK 17**（Gradle 8.8 + ForgeGradle 6，本机通过 `JAVA_HOME` 或仓库外用户级 `gradle.properties` 提供，详见 `client-mod/README.md` 与本节构建记录）。
- **`.gitignore` 核对（`git check-ignore -v` 实际命中）**：`backend/data/yes.db` → `backend/.gitignore` 的 `data/`；`backend/storage/**`（含上传模型）→ `storage/`；`*.ysm`（根 `.gitignore`，任何位置的模型上传文件）；`backend/.env` → `.env`；`client-mod/build/**`（含 jar）→ `build/`；`client-mod/.gradle/**` → 显式规则；`client-mod/run/**` → 显式规则；`*.pem`、`api_keys*.txt`、`secrets/` → 密钥类排除。仓库内无数据库 / 存储 / 上传模型 / `.env` / 密钥 / 本机 JDK 路径。

### 19.2 自动化验证结果（本轮实际执行）

| 项目 | 结果 |
| --- | --- |
| 后端全量 `pytest`（`backend/`：`.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider --disable-warnings`） | **125 passed, 46 warnings**（阶段一原 111 项全部通过 + `test_client_tokens.py` 8 + `test_phase2_client_contract.py` 2 + `test_dev_real_uuid_binding.py` 4） |
| `mc_gradle build`（`client-mod`） | **BUILD SUCCESSFUL** |
| 客户端 JUnit 默认运行 | **51 passed, 1 skipped**（52 项：`SyncMessagesTest` 7、`ModelSynchronizerTest` 12、`PlatformApiClientTest` 10、`YsmFileValidatorTest` 6、`YsmDirectoryLocatorTest` 6、`SessionAndFilesTest` 5、`PlatformUrlTest` 5、`RealBackendIntegrationTest` 1 默认跳过） |
| 真实后端端到端 `RealBackendIntegrationTest`（临时 Uvicorn + 临时 SQLite / 存储，`DEV_TEST_LOGIN_ENABLED=true`，端口 8765） | **1 passed**（`fullIndependentClientTokenFlowAgainstRealBackend`；本轮 62eb058 后已重跑通过，临时数据已清理、端口已关闭） |
| `node --check backend/app/static/app.js` | 通过 |
| 真实浏览器 UI 回归（headless Chrome + CDP，临时后端 / 数据已清理） | 通过：模拟微软验证登录点击后进入控制台并保存 JWT；TestAdmin 登录后系统设置显示 3 行开发测试账号绑定面板，修改 TestUser 保存后显示已验证且 `dev-login user` 返回新 UUID |
| 构建产物 | `client-mod/build/libs/ysm-client-0.2.0.jar`（reobf 后；modId `ysm_platform_client`，version `0.2.0`） |

### 19.3 边界路径测试覆盖（已自动化验证）

| 边界场景 | 测试位置 | 覆盖断言 |
| --- | --- | --- |
| 令牌绑定 UUID ≠ 当前游戏 UUID → 拒绝 | 客户端 `PlatformApiClientTest.uuidMismatchIsRejectedWithExactMessage`；真实后端 `RealBackendIntegrationTest.fullIndependentClientTokenFlowAgainstRealBackend`；后端 `tests/test_client_tokens.py`、`tests/test_dev_real_uuid_binding.py` | me / mine / download 均返回 403 `client_token_uuid_mismatch`“该令牌属于其他正版账号”；客户端本地不保存令牌；后端断言响应码与精确文案 |
| 令牌已撤销 / 无效 → 拒绝同步并保留本地旧模型 | 客户端 `PlatformApiClientTest.revokedOrUnknownClientTokenSurfaces401WithGuidance`；后端 `tests/test_client_tokens.py`（撤销 / 重新生成 / 重复撤销）；真实后端 E2E（重新生成后旧令牌 401、撤销后 401；撤销令牌后本地旧模型仍在，新令牌继续 unchanged） | 401 + 中文提示“客户端令牌无效或已被撤销，请在网页「账号管理 → 客户端令牌」重新生成并重新执行 /ysmplatform login 绑定”；不删除已下载模型 |
| 作者更新模型文件 → 重新下载并原子替换，只留当前版本 | 客户端 `ModelSynchronizerTest.updateReplacesContentAndKeepsOnlyCurrentVersion`（及 `metadataOnlyRenameDoesNotRedownload`、`missingLocalFileIsRedownloaded`）；真实后端 E2E：作者更新文件 → 同步替换且旧版本不保留 | 新内容写入校验通过后替换，目录中只留一个当前版本 `.ysm`，清单更新；仅改名不重下 |
| 类型 / 大小 / SHA-256 校验失败或下载异常 → 保留旧模型 | 客户端 `ModelSynchronizerTest.hashMismatchKeepsOldModelAndOldManifest`、`sizeMismatchKeepsOldModel`、`invalidYsmTypeIsRejectedEvenWhenHashAndSizeMatch`、`downloadFailureKeepsOldModelAndCleansTempFile`、`invalidMetadataIsReportedWithoutDownloadOrDeletion`、`staleFilesFromPreviousFailedCleanupAreRetried` | 旧 `.ysm` 内容与旧清单原样保留、无 `.part` 残留；`SyncOutcome.failed` 标记 `oldVersionKept=true`，`SyncMessagesTest.failedValidationKeepsOldVersionNoticeAndReason` 断言提示 `模型「<名>」同步失败：<原因>（旧版本已保留）` |
| 授权撤销 / 模型删除 → 只清平台管理目录，不碰玩家自有文件 | 客户端 `ModelSynchronizerTest.revokedOrDeletedModelsAreRemovedButPlayerOwnedFilesAreUntouched`；真实后端 E2E：作者立即撤销授权 → 客户端只清理平台管理目录模型，玩家自己放在 `custom/` 的 `.ysm` 仍在 | 只删除清单记录的平台管理目录文件；`custom/my-own.ysm` 保留；提示 `模型「<名>」授权已撤销/已清理，重载后生效` |
| 完成提示不自动执行命令 | 客户端 `SyncMessagesTest` 7 项；`backend/tests/test_phase2_client_contract.py` | 提示只由 `SyncMessages.build` 生成并经 `displayClientMessage` 显示；主源码无 `performCommand / sendCommand / runCommand( / ClientCommandHandler / executeCommand / autoReload / auto_reload / AUTO_RELOAD`；`ClientConfig` 无 `reload` 键 |

### 19.4 已验证 vs 仍需手动在真实游戏里确认

- **已自动化验证（无需重复确认逻辑）**：见 19.2 / 19.3——后端全部回归、客户端 JUnit、真实后端端到端、Gradle 构建、令牌 / UUID 校验、下载校验 / 替换 / 失败保留旧模型 / 清理只清平台目录、开发测试登录与系统设置绑定面板的浏览器交互。
- **尚待你在真实图形 1.20.1 Forge + YSM 客户端手动确认的项目**（本机无正版启动会话 / 无头 OpenGL 环境，未自动运行图形客户端）：
  1. Forge 47.3.0 + YSM 2.6.5 + `ysm-client-0.2.0.jar` 真实启动不崩溃，模组加载成功。
  2. 游戏内 `/ysmplatform set-url / status / login（含读剪贴板）/ sync / browser / logout / help` 与 `/model-platform` 别名的聊天栏 / 动作栏实际显示；`status` 能看到当前玩家名与真实 UUID。
  3. 下载进度动作栏与完成提示实际显示：新模型 `模型「<名>」已下载，请重载 YSM（或执行 /ysm model reload / 重进世界）后自行切换`；更新 `模型「<名>」已更新，请重载/重启游戏后生效`；清理 `模型「<名>」授权已撤销/已清理，重载后生效`；并确认**客户端没有自动执行任何 `/ysm` 指令、没有自动重载、没有自动切换模型**。
  4. 按提示自行执行 `/ysm model reload`（OP / 作弊权限）或重进世界 / 重启游戏后，按 **Alt + Y** YSM 模型列表能看到下载的模型，并**手动切换**生效；更新后重启 / 重载才加载新版；撤销清理后重载列表不再有该模型。
  5. 文件实际落在 `config\yes_steve_model\custom\ysm-platform\<当前游戏真实 UUID>\`，玩家自有 `custom\my-own.ysm` 在授权撤销后仍保留。
  6. 真实正版账号链路：`/ysmplatform status` UUID → 网页“模拟微软验证登录”或 TestAdmin → 系统设置「开发测试账号绑定（仅本地测试）」→ 生成客户端令牌 → 游戏内绑定；令牌不匹配（另一 UUID 的令牌）提示“该令牌属于其他正版账号，未保存令牌”；网页撤销令牌后同步提示重新生成且旧模型保留；生产模式 `DEV_TEST_LOGIN_ENABLED=false` 时开发入口全部消失 / 接口 403。
  7. 真实 Microsoft OAuth 全链路（等待 Mojang API 审批与 Azure 应用配置，当前本地只用开发测试登录替代）。

### 19.5 阶段三注意事项（2026-12-30 路线已调整；阶段三最小实现见第 21 节）

- 原阶段三「单人 / 局域网客户端广播 + YSM 网络协议适配」**已取消 / 降级为远期可选**，不再作为主线：不再研究、不实现、不发送 YSM 网络数据包 / 频道，禁止臆造 YSM 协议、频道名或 payload（原因见第 20.1 节）。
- **新阶段三主线为 Spigot/Paper 1.20.1 服务端插件**（已实现 `server-plugin/` 0.3.0，见第 21 节与 `STAGE3_RESEARCH.md`）：面向正版在线独立服务器（`online-mode=true`，服务端 UUID 可信），只通过后端公开 API Key 查询接口 `GET /api/users/lookup/{uuid}` 做查询与提示，不直接读取平台数据库；不伪造 YSM 网络包、不发送任何自有客户端 payload、不绕过客户端、不做假安全；不假定 `/ysm` 命令存在，不预设任何外部命令。
- 原阶段四 Forge 服务端模组降为**远期可选社区扩展**，不作为主线，不要求设计。阶段二客户端边界保持不变：不自动执行 `/ysm model reload` / `/ysm auth` / 任何 YSM 指令、不自动重载、不自动切换模型、不实现本地广播、独立服务器下等待服务端插件 / 服主配置配合。

## 20. 路线调整（历史记录）：取消客户端广播，阶段三改为 Spigot/Paper 服务端插件（2026-12-30 实施前仅文档）

> **历史记录**：本节记录阶段三实施前的路线调整与规划，其中“待开始 / 无 `server-plugin/` / 仅文档”等表述仅代表当时状态，**已被第 21 节阶段三实际实现取代**；方向性边界（取消客户端广播 / YSM 协议、仅正版在线、不做商业化等）继续有效。阶段三实际实现、配置与手动验收以第 21 节、`STAGE3_RESEARCH.md`、`server-plugin/README.md` 为准。

### 20.1 明确方向调整：原阶段三客户端广播取消 / 降级

- **原阶段三「单人 / 局域网客户端广播 + YSM 网络协议适配」：❌ 取消 / 降级为远期可选，不再作为主线。未开始、不再研究、不实现。**
- **明确不再研究、不实现、不发送 YSM 网络数据包 / 频道**；**禁止臆造 YSM 协议、频道名或 payload**；不创建 `ysm-adapter`。
- **原因记录**：模型文件一旦下载到本地，客户端侧无法做可靠 DRM；单人 / 局域网强制广播属于**假安全**；风险高、收益低；本地文件控制权在玩家手里，局域网场景只能靠玩家自觉。
- 不自行恢复客户端广播或 YSM 数据包方案；如文档与旧记录冲突，以本节路线调整方向为准（历史阶段记录仅作存档）。

### 20.2 新阶段三主线规划：Spigot/Paper 1.20.1 服务端插件（待开始，先调研）

- **定位**：面向**正版在线独立服务器**（`online-mode=true`，服务端 UUID 可信）；强制正版在线，不做离线 / 盗版服务器。
- **配置规划（`config.yml`）**：`api_base_url`、`api_key`、超时、缓存等；API Key 安全存储，不暴露到日志。
- **职责规划（只规划，本次不实现）**：
  - 监听 `PlayerJoinEvent`，**异步**调用后端 `GET /api/users/lookup/{uuid}`，使用 `X-API-Key` 鉴权（后端既有契约，不新增后端接口）。
  - 获取该玩家授权模型列表；服务端缓存 / 日志 / 可选通知玩家。
  - 与客户端模组配合：客户端仍只负责下载、校验、落盘、提示，**不自动执行 `/ysm` 指令、不自动切模**。
  - **不伪造 YSM 网络包**；如需让 YSM 生效 / 刷新，先调研 YSM 1.20.1 服务端已有命令、权限和配置机制，再决定插件可安全调用的服务端命令或提示方式。
  - 若服主希望限制未授权模型使用，按 YSM 服务端原生权限 / 配置能力处理；**插件只做查询与辅助，不做客户端绕过或假安全**；不直接读平台数据库。
- 当前仓库**没有 `server-plugin/` 目录与代码**；后续另开会话先完成调研，再做单人 / 局域网最小验证原型，最后实现插件。

### 20.3 客户端模组边界保持不变

- 不自动执行 `/ysm model reload`、`/ysm auth` 或任何 YSM 指令；不自动切换模型；不实现本地广播。
- 独立服务器下等待服务端插件 / 服主配置配合；保留阶段二已完成的独立客户端令牌、UUID 校验（不匹配 403“该令牌属于其他正版账号”不保存）、玩家独立目录、临时下载 → 校验 → 成功替换、失败保留旧模型、本地只留当前生效版、撤销 / 删除只清平台管理目录、完成提示（只文本、不含完整客户端令牌）。

### 20.4 Forge 服务端模组

- 标记为**远期可选社区扩展，不作为主线，不要求本次设计**；当前无实现。

### 20.5 其他既定边界

- 强制正版在线，不做离线 / 盗版。
- 不做平台交易、支付、订单、抽成；授权支持作者手动填 UUID。
- 开源默认不含个人微软配置（不内置 Client ID / Tenant / Secret 等）。
- 生产必须 `DEV_TEST_LOGIN_ENABLED=false`（本地测试才允许 `true`）；Mojang API 审批未完成前，真实 OAuth 最后一步 403 属正常。

### 20.6 阶段三开始前待调研清单（只写入文档，本次不执行代码）

1. YSM 1.20.1 服务端是否提供可用的命令 / 权限 / 配置用于模型授权、刷新或玩家提示；具体命令、权限等级、在线执行限制。
2. Paper/Spigot 1.20.1 插件异步 HTTP 请求、超时、失败重试、缓存策略。
3. 玩家进服查询失败 / 后端不可达时的降级提示。
4. API Key 安全存储（`config.yml` 不暴露到日志）。
5. 是否只做 lookup + 通知，还是根据调研结果安全调用 YSM 服务端命令。
6. **明确不调查 / 不实现 YSM 自定义网络数据包伪造。**

### 20.7 本次变更范围

- 仅更新文档：`README.md`、`SPEC.md`、`PROGRESS.md`、`client-mod/MANUAL_ACCEPTANCE.md`、`client-mod/README.md`（路线 / 边界说明）。
- 不开始阶段三代码实现、不创建 `server-plugin/` 目录、不改业务代码、不重写已有功能；本次文档提交不 push。

## 21. 阶段三旧路线（已废弃）：Paper/Spigot 1.20.1 服务端插件（2026-12-30，历史记录）

> **⚠️ 已废弃并已物理删除（2026-12-30）**：Paper/Spigot 插件路线已取消；`server-plugin/` 0.3.0 已在独立清理提交 `28b2a66` 中用 `git rm -r server-plugin/` 物理删除（构建产物一并删除，不重写 git 历史）；仅由该插件使用的后端 `GET /api/users/lookup/{uuid}?include=version` 增量及测试也已回退。本节仅作历史存档，文中路径 / 构建 / 验收说明不再适用。当前阶段三为 **Forge 1.20.1 服务端模组 `server-mod/` Phase 3A（已实现）**，见第 24 节与新的 `STAGE3_RESEARCH.md`。

### 21.1 范围与边界

- **新增 `server-plugin/` 0.3.0**：标准 Gradle 8.8（Groovy DSL）+ JDK 17 的经典 Bukkit 插件（`io.papermc.paper:paper-api:1.20.1-R0.1-SNAPSHOT` `compileOnly`，Gson 由服务端提供），`api-version: '1.20'`，产物 `server-plugin/build/libs/ysm-platform-server-0.3.0.jar`（约 46 KB）。
- **仅正版在线独立服务器**：`onEnable` 检查 `Server#getOnlineMode()`；`online-mode=false` 时记录 ERROR `检测到 online-mode=false：不支持离线 UUID，仅正版在线。YsmPlatformBridge 已停用，不会伪造玩家 UUID。` 并停用插件（不注册监听 / 命令）。插件不使用离线 UUID，不做盗版 / 离线兼容。
- **后端只读 lookup（现有 `X-API-Key` 鉴权不变）**：`GET /api/users/lookup/{uuid}?include=version`，`X-API-Key` 头；成功返回该 UUID 全部**有效授权且模型可用**的 `{id,name,version}`，无授权返回空数组；缺 / 错 / 禁用 Key 401；UUID 非法 422。**后端最小增量**：只新增可选 `include=version`；不传时保持阶段一精确 `{uuid,models:[{id,name}]}` 契约（既有测试未改动仍通过）；不返回下载地址 / 路径 / 哈希 / 作者 / 授权详情等敏感字段。插件兼容未升级旧后端（缺失 `version` 视为空）。
- **进服查询**：`PlayerJoinEvent` → `Player#getUniqueId()`（正版在线服务端可信 UUID）→ 守护线程池异步 HTTP（不阻塞主线程）→ 按 UUID TTL 缓存（成功 `cache-seconds` 默认 300；失败短缓存 `failure-cache-seconds` 默认 15）→ 同 UUID in-flight 并发去重 → 固定并发线程（默认 2）+ 有界队列（默认 32）限流，队满立即降级且不缓存拒绝 → 结果切回主线程后只向玩家本人聊天栏提示已授权模型名称 / 版本（`notify-player` 默认 true；最多展示 8 个、清理 `§` / 控制字符 / 截断）；不向其他玩家广播。
- **失败降级**：超时 / 无法连接 / 401 / 403 / 429 / 5xx / 非法 JSON / UUID 不一致 / 响应过大 / 限流等只记录安全 WARN（不含 API Key / 原始响应体），不踢人、不阻止进服、不向玩家刷失败消息；同 UUID 的限流 / 回调异常日志 60 秒节流；不跟随 HTTP 重定向（防 Key 外泄）；响应体上限 1 MiB。
- **管理员命令**（权限 `ysmplatform.admin`，默认 `op`，`plugin.yml` 声明 + 执行器二次校验）：`/ysmplatform lookup <在线玩家名>` 实时查询并输出模型 id / 名称 / 版本；`/ysmplatform reload` 重载 config.yml 并清空缓存（格式错误保留原配置）；`/ysmplatform status` 查看状态、缓存 / 统计并异步探测后端可达性（用 nil UUID 实时 lookup，同时验证网络与 API Key）。输出永不含 API Key 明文。
- **配置 `config.yml` 默认安全**：`api-base-url: ""`、`api-key: ""`（留空 = 后端查询未启用）、`lookup-timeout-seconds: 3`、`cache-seconds: 300`、`failure-cache-seconds: 15`、`notify-player: true`、`trigger-client-sync: false`、`max-concurrent-requests: 2`、`max-queued-requests: 32`、`log-level: "INFO"`、`command-templates: []`。API Key 只保存在配置文件与 HTTP 请求头，日志 / 命令 / `toString` 均脱敏；非法 URL（非 http/https、带 userinfo / query / fragment）或含空白 / 控制字符的 Key 被拒绝并禁用远程查询。
- **默认不自动执行外部命令**：`command-templates` 默认空；如服主填写，仅在一次新的成功查询且模型数 ≥ 1 时在主线程为每个模板执行一次控制台命令；占位符只支持 `{player}`（服务端在线玩家名）与 `{uuid}`，不支持模型名 / Key；模板含控制字符 / 非法占位符会被拒绝；插件不预设、不拼写任何 `/ysm` 指令，不假定 `/ysm` 存在。
- **不发送 YSM 协议 / 自有客户端 payload**：不研究、不实现、不发送任何 YSM 网络数据包 / 频道 / payload；插件不注册任何频道、不调用 `sendPluginMessage`；`trigger-client-sync` 仅为默认 `false` 的未实现占位，设为 `true` 只记录 WARNING 并在 `status` 显示已忽略；`client-mod/` 本阶段零改动。Paper→Forge 47.3.0 的源码层面可行路径与实际 API 名称、未验证风险见 `STAGE3_RESEARCH.md` 第 3 节；待未来有真实图形 Forge 客户端环境后再作为可选扩展评估。
- **其他边界**：不自动切模、不做客户端广播；不发送客户端令牌 / 网页 JWT 给服务器或其他玩家；保留后端 API Key 鉴权、客户端令牌 UUID 校验、现有下载 / 校验 / 提示逻辑；不新增支付 / 订单 / 购买 / 抽成；不直接读平台数据库；不修改阶段一 / 二已有业务逻辑（除后端 lookup 可选 `version` 增量）。

### 21.2 配置示例（`plugins/YsmPlatformBridge/config.yml` 关键项）

```yaml
api-base-url: "http://127.0.0.1:8000"      # 生产改为 https://你的平台域名
api-key: "ysm_替换为后台生成的APIKey"
lookup-timeout-seconds: 3
cache-seconds: 300
failure-cache-seconds: 15
notify-player: true
trigger-client-sync: false                  # 未实现，保持 false
max-concurrent-requests: 2
max-queued-requests: 32
log-level: "INFO"
command-templates: []                       # 默认不执行任何外部命令；插件不预设 /ysm
```

首次启动生成的完整 `config.yml` 含中文注释，可在 `server-plugin/src/main/resources/config.yml` 查看默认值。API Key 在平台后台「API Key」创建，明文只显示一次，不要提交到 Git / 截图。

### 21.3 自动化与真实冒烟结果（本轮实际执行）

| 项目 | 结果 |
| --- | --- |
| 后端全量 `pytest`（`backend/`，`.\.venv\Scripts\python.exe -m pytest -q`） | **128 passed, 46 warnings**（原 125 项全部通过 + 新增 `tests/test_stage3_plugin_lookup.py` 3 项；原 `test_models_access.py` 默认 lookup 精确契约未改动仍通过） |
| 客户端 `mc_gradle build` | **BUILD SUCCESSFUL**；客户端源码本阶段未改动；JUnit 默认 **51 passed + 1 skipped**（真实后端 E2E 默认跳过） |
| 服务端插件 `mc_gradle build`（`server-plugin/`） | **BUILD SUCCESSFUL**；JUnit **42 passed**（0 failed / 0 skipped：配置 7、lookup HTTP 14、命令权限 11、加入协调 10）；jar `server-plugin/build/libs/ysm-platform-server-0.3.0.jar` |
| 真实 Paper 1.20.1 冒烟（`paper-1.20.1-196.jar`，Java 17.0.8，临时目录，未提交） | `online-mode=true` 插件加载启用；默认配置 `status / reload / lookup Steve（离线）` 正常；配置真实临时后端后 `ysmplatform status` 显示“后端探测：可达，API Key 有效（HTTP 200，耗时 88 ms）”；后端停止后 `status` 显示“后端探测：失败 —— 无法连接后端...插件已降级：不踢人、不阻止进服”，服务器持续正常运行；`online-mode=false` 时插件记录 `不支持离线 UUID，仅正版在线` 并停用；Paper 全日志不含 API Key 明文 |
| 实际验证边界 | 本机没有图形 Minecraft 客户端 / 正版游戏会话：**真实正版玩家进服聊天栏显示**仅由 Mockito 单元测试覆盖，待人工验收；**Spigot 1.20.1 实机**未运行（仅用 Bukkit 公共 API，预期兼容）；**自有客户端 payload / Forge 47.3.0 客户端联动**本阶段未实现、未验证；真实 Microsoft OAuth 与真实图形客户端 + YSM 的手动验收仍按阶段二清单 |

### 21.4 非开发者手动验收步骤

#### 准备

1. **启动后端（本地测试模式）**：双击仓库根目录 `start-backend.cmd`；确认黑色窗口显示服务运行在 `http://127.0.0.1:8000`，浏览器打开 `http://127.0.0.1:8000/api/health` 能看到 `{"status":"ok",...}`。本地测试需 `.env` 中 `DEV_TEST_LOGIN_ENABLED=true`（生产必须 false；生产用 Microsoft OAuth 管理员登录）。
2. **创建 API Key**：浏览器打开 `http://127.0.0.1:8000/admin/` → 本地测试模式点 **TestAdmin** 管理员登录 → 侧栏「API Key」→ 新建（例如名称 `paper-local`）→ 复制只显示一次的 `ysm_...` 明文，妥善暂存。
3. **准备一个授权模型给测试玩家**：用作者账号（TestAuthor 或真实作者）上传一个 `.ysm` 模型；记下准备进服的**正版账号真实 UUID**，在模型的「授权管理」→「手动授权」填入该 UUID。若暂时没有模型，进服提示应显示“当前账号没有已授权的模型。”也属正常。
4. **准备 Paper 1.20.1**：下载 Paper 1.20.1（官方 <https://papermc.io/downloads/paper>），放到一个空文件夹；新建 `eula.txt` 写 `eula=true`；`server.properties` 保持 **`online-mode=true`**（默认）；安装 Java 17。首次可先运行 `java -jar paper-1.20.1-196.jar --nogui` 生成配置（本验收用 build 196 冒烟通过），看到 `Done (...)` 后在控制台输入 `stop` 关闭。
5. **放入插件**：把 `server-plugin/build/libs/ysm-platform-server-0.3.0.jar` 复制到该 Paper 文件夹的 `plugins/` 目录；重新启动服务器。

#### 步骤与预期

1. **首次启动（默认空配置）**：控制台应出现
   - `[YsmPlatformBridge] Enabling YsmPlatformBridge v0.3.0`
   - `... v0.3.0 已启用：后端查询未启用（未配置 api-base-url 与 api-key）...外部命令模板=未配置（不执行任何外部命令）...trigger-client-sync=false...`
   - 生成 `plugins/YsmPlatformBridge/config.yml`。此时不会请求后端、不会踢人，玩家进服无授权提示。
2. **配置后端**：打开 `plugins/YsmPlatformBridge/config.yml`，把 `api-base-url` 改为 `"http://127.0.0.1:8000"`，`api-key` 改为步骤 2 的 `ysm_...`（保留引号；不要改 `trigger-client-sync` / `command-templates`）。保存后在服务器控制台执行：
   - `ysmplatform reload`：预期输出 `[YSM 平台] 配置已重载：后端查询已启用（地址 http://127.0.0.1:8000，API Key 已配置且不显示）...`、`缓存已清空...`。
   - `ysmplatform status`：预期在 `正在探测后端可达性...` 之后出现 `[YSM 平台] 后端探测：可达，API Key 有效（HTTP 200，耗时 ... ms）。`；状态里 API Key 只显示“已配置（已脱敏，不显示）”，绝不出现 `ysm_...` 明文。
3. **正版玩家进服**：用步骤 3 授权的**正版账号**登录 Minecraft 1.20.1（Forge 客户端可装 YSM 与阶段二客户端模组；也可先用原版客户端验证服务端插件）→ 多人游戏连接 `127.0.0.1:25565`（端口以 `server.properties` 为准）→ 进入后：
   - **仅该玩家本人**聊天栏出现 `[YSM 平台] 当前账号已授权 N 个模型：<模型名>（<版本>）、...`；若未授权任何模型则显示 `[YSM 平台] 当前账号没有已授权的模型。`。其他在线玩家不会收到该提示。
   - 控制台会有该玩家进服查询日志（成功为 FINE，默认 INFO 级别不显示；失败会在控制台出现一条 `授权查询失败（已降级，不踢人、不阻止进服）...`）。管理员可执行 `ysmplatform lookup <该玩家名>`：预期输出 `玩家 <名>（<UUID>）授权查询成功，耗时 ... ms：`、`已授权模型（N 个）：`、` - #<id> <模型名>（版本 <版本>）`；没有模型时输出 `（无有效授权模型）`。再次 `ysmplatform status` 可看到缓存条目 / 请求 / 成功计数变化。
   - 非 OP 玩家执行 `/ysmplatform ...` 应收到无权限提示（`ysmplatform.admin` 默认仅 OP）。可给普通玩家临时 OP 验证完整命令。
4. **手动触发客户端同步**：本阶段**不支持从服务端触发客户端同步**（`trigger-client-sync` 是未实现的占位，即使改为 `true` 也只在控制台出现 WARNING 并被忽略，`status` 显示已忽略，玩家不会收到任何频道消息）。客户端同步仍按阶段二方式由玩家自己执行 `/ysmplatform sync`（客户端需已用独立客户端令牌登录、平台地址指向同一后端）；服务端插件只负责查询 / 提示授权模型，不代替客户端下载，不执行任何 `/ysm` 指令、不切模。
5. **后端不可达降级**：回到后端黑色窗口按 `Ctrl+C` 停止后端（或临时把配置 `api-base-url` 改为不可用端口并 `reload`）。让玩家重新进服（或控制台执行 `ysmplatform status`）：
   - 预期控制台出现一次 `WARN ... 授权查询失败（已降级，不踢人、不阻止进服） ... 原因=无法连接后端`；`status` 显示 `[YSM 平台] 后端探测：失败 —— 无法连接后端（耗时 ... ms）。插件已降级：不踢人、不阻止进服。`，服务器与插件保持启用。
   - 玩家**正常进服不被踢**；聊天栏不出现失败报错（也不会收到授权列表提示）；不会向其他玩家发任何内容。后端故障期间进服请求会被失败短缓存（默认 15 秒）抑制，避免重复刷日志。
   - 重新启动后端，等待 15 秒以上或执行 `ysmplatform reload`，再执行 `ysmplatform status` 应恢复“后端探测：可达，API Key 有效”。
6. **离线模式守卫**：停止服务器，把 `server.properties` 的 `online-mode` 改为 `false` 后启动：控制台预期出现 `ERROR ... 检测到 online-mode=false：不支持离线 UUID，仅正版在线。YsmPlatformBridge 已停用，不会伪造玩家 UUID。`，随后插件停用（`ysmplatform` 命令不可用属预期）。验收完把 `online-mode` 改回 `true` 重启。
7. **安全自检**：在服务器控制台 / `logs/latest.log` 中搜索你的 API Key 明文，应**搜不到**；`status` / `reload` / `lookup` 输出中同样没有。检查 `plugins/YsmPlatformBridge/config.yml` 的 `command-templates` 保持 `[]`（默认不执行任何外部命令）；`server-plugin` 不依赖 / 不调用 YSM 命令，不注册任何频道。验证完成后关闭测试服务器与后端；不要把含真实 API Key 的配置提交到 Git。

### 21.5 本轮改动文件

- 后端：`backend/app/routers/users.py`、`backend/app/schemas.py`（可选 `include=version` 最小增量）、新增 `backend/tests/test_stage3_plugin_lookup.py`。
- 服务端插件：新增 `server-plugin/`（`build.gradle`、`settings.gradle`、`gradle.properties`、Gradle wrapper、`src/main`、`src/test`、`README.md`）。
- 文档与忽略：新增 `STAGE3_RESEARCH.md`；更新 `README.md`、`SPEC.md`、`PROGRESS.md`、`.gitignore`。
- `client-mod/` 未改动；没有本机绝对路径进入仓库；未 push。

## 22. 修复：软删除账号不再占用 UUID + 恢复被误删账号（2026-12-30）

### 22.1 问题与根因

- 现象：绑定真实正版 UUID 的账号被软删除后，重新注册 / 开发者测试账号绑定提示“该 Minecraft UUID 已被账号 `<旧用户名>` 绑定”；管理后台「用户管理」默认只展示未删除账号，已删除账号不可见也无法恢复。
- 根因：旧 `users` 索引 `uq_users_verified_minecraft_uuid(minecraft_uuid) WHERE minecraft_verified_at IS NOT NULL` 只按“已验证”过滤，没有排除 `deleted_at IS NOT NULL` 的墓碑行，旧已验证账号软删除后仍占用 UUID；同时 `dev-test-accounts` 绑定冲突查询也未过滤 `deleted_at`。检查确认 SQLite `users.minecraft_uuid` 列本身无全局 `UNIQUE`（全局唯一的仍是 `username`），实际阻塞来自旧部分唯一索引；`init_database()` 迁移现在会删除旧索引。

### 22.2 修复内容

- **新部分唯一索引**（ORM 与 `init_database()` 同步，SQLite / PostgreSQL）：
  ```sql
  CREATE UNIQUE INDEX uq_users_minecraft_uuid_active
  ON users (minecraft_uuid)
  WHERE deleted_at IS NULL;
  ```
  软删除墓碑保留原 UUID 与验证时间供审计 / 恢复，但不占用 UUID；未删除账号间共享同一非空 UUID 仍被数据库拒绝。
- **幂等迁移**：`init_database()` 自动 `DROP INDEX IF EXISTS uq_users_verified_minecraft_uuid` → 处理旧约束下可能存在的活跃重复（按 UUID 分组，优先保留已验证 > active > id 较小者；其余仅清空 `minecraft_uuid` 并保留账号，不删除任何数据）→ `CREATE UNIQUE INDEX IF NOT EXISTS uq_users_minecraft_uuid_active ... WHERE deleted_at IS NULL`。应用启动与 `scripts/migrate_phase2.py` 均执行同一迁移，可重复运行；`server-plugin/` 与 `client-mod/` 未改动。
- **重新注册 / 绑定**：
  - 真实 Microsoft OAuth 与本地 `dev-login/simulate-microsoft` 查找已验证账号时过滤 `deleted_at IS NULL`：软删除账号不再拦截同一正版 UUID，重新验证会创建新的已验证账号（旧墓碑保留 `deleted`）；并发 `IntegrityError` 回退也只查未删除账号。
  - 新约束下历史“未验证手填 UUID + 同一 UUID 已验证账号”不能并存：新验证账号接管前，历史同 UUID 的未验证未删除账号仅释放 `minecraft_uuid`（不删除、不升级、仍可原密码登录）；迁移也会对旧库活跃重复做同样消歧。
  - `PATCH /api/admin/dev-test-accounts/{account}` 冲突检查改为其他 `deleted_at IS NULL` 且 UUID 相同的账号：已软删除账号不再误报占用；活跃账号占用仍返回 409 `minecraft_uuid_conflict`。
- **管理员恢复**：
  - `POST /api/admin/users/{user_id}/restore`（管理员 JWT；非破坏性、无需删除确认、幂等）：清除 `deleted_at`、`status=active`，保留用户名 / 角色 / UUID / 验证时间 / 授权 / 通知 / 仍为 active 的客户端令牌；返回 `AdminUserOut`。若 UUID 已被另一个未删除账号占用 → 409 `detail.code=minecraft_uuid_conflict`（不修改）；若显示名被其他未删除账号占用 → 自动追加后缀；不存在 404；未删除账号调用原样返回。
  - 管理后台「用户管理」加载 `/api/admin/users?include_deleted=true`，已软删除账号显示徽标“已软删除（可恢复）”与「恢复账号」按钮，点击调用恢复接口后刷新；其他账号操作保持不变。
- **本机数据已恢复**：实际 SQLite `backend/data/yes.db` 已执行迁移并恢复被误删的已验证账号 `id=8`（`ambiel_f6bf60` / 显示名 `Ambiel` / `status=active` / `deleted_at=NULL`，保留真实正版 UUID、验证时间、active 客户端令牌与 active 授权）；更早的未验证旧墓碑 `id=5 / ambiel` 保持 `deleted`（不占用 UUID）。修改前已备份到被忽略的 `backend/.test_runs/yes.db.pre-uuid-fix-*.bak`；数据库与备份均未提交。

### 22.3 自动化验证

- 新增 `backend/tests/test_uuid_soft_delete_restore.py` 9 项：全新库部分唯一索引（未删除重复被 DB 拒绝；软删除后同 UUID 可新建；多个墓碑可共存）；旧索引存在 + 已删除已验证墓碑迁移后旧索引移除 / 新索引生效 / 新活跃账号可同 UUID；软删除后 dev 模拟登录重新注册新账号且旧墓碑保留；历史未验证同 UUID 账号释放占用并可原密码登录；dev 测试账号绑定忽略已删除账号但仍阻止活跃占用；管理员恢复后 active、原 JWT / 客户端令牌恢复可用、默认列表重现、幂等、权限与 404；UUID 已被新账号占用恢复 409 且不修改；显示名冲突自动加后缀；用户管理前端加载 include_deleted 与恢复按钮契约。
- `backend/tests/test_microsoft_oauth.py` 新增真实 OAuth Mock 软删除后同 UUID 重新注册创建新账号 1 项，并断言历史未验证同 UUID 账号释放 UUID；`test_platform_meta.py` 更新迁移断言（旧索引不存在、新索引 `WHERE deleted_at IS NULL`、历史重复消歧保留账号）并把恢复接口加入 OpenAPI 契约。
- 后端全量 **138 passed, 46 warnings**；`node --check backend/app/static/app.js` 通过。本次不 push，等验收后另行提供临时 Token。

## 23. 阶段三路线纠正：取消 Paper/Spigot 插件，改为 Forge 1.20.1 服务端模组（2026-12-30，仅文档 + 调研）

> **历史存档说明**：本节记录路线纠正时点（提交 `ef32f46`）的决策与调研摘要；其中“`server-plugin/` 未删除 / `server-mod/` 尚未实现 / 后端 `include=version` 保留 / 待确认问题”等表述已被后续确认与实施取代。最终状态：`server-plugin/` 已由清理提交 `28b2a66` 物理删除，后端 `include=version` 已回退，Forge 服务端模组 Phase 3A 已实现，见第 24 节。

### 23.1 立即执行事项与旧代码处置

- **暂停 / 停止 Paper/Spigot 插件实现**：不再编写任何 `server-plugin/` 代码。检查 `git status` 时工作区干净，**没有未提交的 `server-plugin/` 文件**；旧 Paper 插件代码是上一轮已提交快照（`fd7b309`，`server-plugin/` 0.3.0），本轮**没有删除已提交代码**（遵守“本次只做路线文档 + 调研文档”），只在根文档与 `server-plugin/README.md` 标注已废弃并保留为历史存档，不构建、不使用、不继续维护；如需物理删除旧目录 / 回退后端 `include=version` 增量，需另开代码清理任务确认。
- **本轮只做**：路线文档更新（`README.md`、`SPEC.md`、`PROGRESS.md`、`server-plugin/README.md` 废弃标记）+ 重写 `STAGE3_RESEARCH.md` 为新 Forge 1.20.1 服务端模组调研文档。**未创建 `server-mod/` 或任何 Forge 服务端模组代码；未改 `backend/`（业务代码 / 测试 / 数据库）、`client-mod/`、`server-plugin/` 源码；未重写阶段一 / 二；未 push。**
- **保留**：阶段一、阶段二全部功能（OAuth / 市场 / 管理后台 / 管理员恢复账号 / 客户端令牌同步 / 下载校验替换提示等）与既有测试；`client-mod/` 0.2.0 不变。

### 23.2 新方向与安全模型

- **新阶段三**：Forge 1.20.1 服务端 + YSM 2.6.5 模组 + 本平台 Forge 服务端模组 / 兼容层；仅面向正版在线 Forge 服务器（`online-mode=true`，服务端 UUID 可信）。
- **防小人不防君子，不做 DRM / 不做强控**：平台负责按正版 UUID 查询授权、客户端凭独立客户端令牌下载授权模型并落到玩家本地 YSM 目录并提示；模型一旦到服务端或客户端本地，服主 / 玩家如何复制、分发、修改，平台不负责，和本地局域网一样。平台接口权限仍保留：lookup 必须 `X-API-Key`；非公开模型不通过公开接口泄露；客户端令牌 `X-Minecraft-UUID` 校验继续保留；不向服务器 / 其他玩家发送客户端令牌或网页 JWT。
- **明确边界**：不研究、不伪造、不发送 YSM 网络数据包 / 频道 / payload；同服玩家能否看到彼此模型依赖 YSM 原生服务端机制；不自动执行 `/ysm` 指令（默认不执行；除非后续确认安全且由服主显式配置）；不自动切模；不做客户端广播；不做平台支付 / 订单 / 抽成；服务端模组只用服务端 API Key 调后端 lookup，不直读数据库。

### 23.3 调研结论要点（完整调研、来源与证据等级见 [STAGE3_RESEARCH.md](STAGE3_RESEARCH.md)）

1. **Forge 构建**：Forge 1.20.1 + Forge 47.x；JDK 17（64 位），ForgeGradle 6.0.54（沿用 `client-mod` 实测基线）/ Gradle 8.8 / official mappings 1.20.1 / `reobfJar`；`META-INF/mods.toml`（Forge 1.20.1 格式，非 NeoForge）。服务端专用模组可构建为 universal jar，但应独立模块 / 独立 jar（建议 `server-mod/`、modId `ysm_platform_server`），`displayTest="IGNORE_SERVER_VERSION"`；不要把服务端代码塞进现有 `client-mod/`。专用服务器可用 MDK `runServer` 或正式 Forge 安装器 `--installServer` 运行；YSM 2.6.5 单 jar 同时装客户端与服务端（Windows / Linux x64）。
2. **YSM 2.6.5 服务端原生机制**：服务端工作目录 `config/yes_steve_model/custom/`（无需授权）与 `.../auth/`（需 `/ysm auth` 授权）是模型放置目录；服务端启动扫描并生成 `cache/server` / `server_index` 等缓存（服务端配置 `world/serverconfig/yes_steve_model-server.toml`，含分发带宽 / 线程 / 超时等）。YSM 原生同步方向是 **服务端 → 客户端**：放在服务端 YSM 目录的模型由 YSM 原生同步给连入客户端，其他客户端不必手动预先放置该 `.ysm`；只存在某玩家本地的模型不会被 YSM 服务端自动上传分发，其他客户端没有该模型时无法看到（除非也主动放置 / 下载）。稳定 2.6.5 的 `/ysm auth` 控制能否使用 auth 模型，不是防提取 DRM。
3. **可靠性风险**：官方 issue #444（仍 open）报告 YSM 2.6.5 专用服务器出现客户端只收到索引、模型数据 0 字节、永久“同步中”，Linux / Windows 服务端均复现；因此不能把原生同步当成平台保证，目标环境必须实测。3.0 快照（`dev/1.20` 默认分支）已改变目录 / 配置 / 按需同步，且官方标注不稳定；阶段三钉选 2.6.5 稳定版。
4. **YSM 服务端命令 / 权限**：存在 `/ysm` 命令，`/ysm model reload`（OP≥2，全局重扫并分发变更）、`/ysm auth <targets> add|remove|all|clear`（OP≥2，改 YSM 授权）、`/ysm model set`（OP≥2，强制切模，含 `ignore_auth`）等；`/ysm ping` 无权限但只做版本检查。未发现适合平台自动调用的安全“单玩家刷新 / 提示”命令 → **平台模组默认不自动执行任何 `/ysm` 指令**，不自动 `auth`、不自动 `model set`；未来如允许 reload 仅服主显式配置、默认关闭。
5. **平台服务端模组最小职责（调研建议，下一阶段再实现）**：监听 `PlayerEvent.PlayerLoggedInEvent`，取 `ServerPlayer#getUUID()`（服务端可信），异步 `GET /api/users/lookup/{uuid}?include=version` + `X-API-Key`，超时 / TTL 缓存 / 失败短缓存 / 同 UUID 去重 / 并发限流 / 失败降级（不踢人、不阻塞主线程、不刷屏、日志不含 Key），结果用于安全日志、管理员命令查询 / 状态、可选仅通知管理员。**可选服务端下载 / 准备授权模型到 YSM 目录目前缺少后端接口**（现有 lookup 仅元数据，下载接口要求用户 JWT 或客户端令牌，服务端 API Key 不能直接下载），如做需新增 API Key + 目标 UUID 有效授权的受控下载契约、校验哈希 / 大小 / 原子写 / 路径白名单，默认关闭；写入 `custom` 或 `auth`、自动 reload 均需服主明确决策并实机验证原生同步与 issue #444。**可选自有客户端通道**（Forge SimpleImpl）源码上可行但需改 `client-mod` 并重新验收，非 MVP 必须（客户端本来进服就会同步）。
6. **降级方案**：若原生同步不可行 / 不可靠，服务端模组只做查询 / 记录 / 通知；客户端各自用现有令牌流程下载自己的授权模型（本人可见）；同服可见性由服主自行把模型放到服务端 YSM 目录或使用 YSM 原生方式处理，平台不保证同服互见、不做假安全或伪造协议。

### 23.4 本轮变更与下一步

- 本轮改动文件（均为文档）：`STAGE3_RESEARCH.md`（重写为 Forge 服务端模组调研）、`README.md`（本节 + 顶部 / 能力表 / 旧第 21 节废弃标记）、`SPEC.md`（路线 / 旧第 15 节废弃标记 + 新第 17 节）、`PROGRESS.md`（最新路线纠正记录）、`server-plugin/README.md`（顶部废弃标记）。提交信息：`docs: pivot stage3 to Forge server mod, drop Paper plugin`；**不 push**。
- 旧 `server-plugin/` 代码、`backend/`、`client-mod/` 未在本轮修改；后端既有回归基线仍为 **138 passed, 46 warnings**，`client-mod` 仍为 **51 passed + 1 skipped**（本轮仅文档，不重跑全部构建）。
- 当时的待确认问题已全部答复并实施（见第 24 节与 `STAGE3_RESEARCH.md` 第 6 节）：`server-plugin/` 已删除；使用 `server-mod/`、modId `ysm_platform_server`；Forge 基线 47.3.0；MVP 仅 Phase 3A；后续可选均默认关闭不实现；当前无多客户端真实验收环境，issue #444 待手动验收。

## 24. 阶段三 Phase 3A 实现：Forge 1.20.1 服务端模组 `server-mod/`（2026-12-30，已完成）

> **历史说明**：Phase 3A 仅完成查询 / 缓存 / 管理员命令的 MVP；随后用户纠正方向并要求 Phase 3B 自动下载模型 + 自动调用 YSM 授权/刷新，当前有效交付与边界以第 25 节与 `server-mod/README.md`（0.2.0）为准。本节保留 Phase 3A 实现 / 清理 / 测试记录。

### 24.1 清理废弃 Paper 路线（独立提交 `28b2a66`）

- `git rm -r server-plugin/` **物理删除**整个旧 Paper/Spigot 插件目录（源码 / Gradle wrapper / README 共 27 个文件）并删除本地构建产物（`server-plugin/build`、`.gradle` 等忽略目录一并移除）；**未重写 git 历史**，旧代码仍可在提交 `fd7b309` 历史中查看。
- 回退后端 `include=version` 增量：`backend/app/routers/users.py`、`backend/app/schemas.py` 恢复到阶段三之前版本（移除 `LookupDetailOut` / `LookupModelDetailOut` / `include` 参数分支）；删除仅测试该增量的 `backend/tests/test_stage3_plugin_lookup.py`（3 项）。该增量无其他调用方（新 Forge 模组不请求它）。`GET /api/users/lookup/{uuid}` 恢复原精确契约：`{"uuid":"...","models":[{"id":1,"name":"..."}]}`，`X-API-Key` 鉴权 / 401 / 422 / 有效授权过滤 / 脱敏不变；阶段一 / 二与账号 UUID 修复测试全部保留。
- `.gitignore` 移除 `server-plugin/` 条目，新增 `server-mod/build/`、`server-mod/.gradle/`、`server-mod/run/`。
- 文档同步：Paper/Spigot 插件路线已取消并删除，阶段三主线为 Forge 1.20.1 服务端模组。

### 24.2 新模块 `server-mod/`（modId `ysm_platform_server`，0.1.0，Phase 3A MVP）

- **构建**：Forge 1.20.1 + Forge 47.3.0 基线（与客户端一致；47.4.x 仅兼容说明 / 可选验证，不阻塞）；JDK 17（64 位）；ForgeGradle 6.0.54 + Gradle 8.8 + official mappings 1.20.1 + `reobfJar`；foojay 0.7.0 自动解析工具链；`server-mod/gradle.properties` **不写本机 JDK 路径**（通过 `JAVA_HOME` 或仓库外用户级 `org.gradle.java.home` 提供 JDK17，README 已说明）。`META-INF/mods.toml`：modId `ysm_platform_server`、version `0.1.0`、`displayTest="IGNORE_SERVER_VERSION"`、依赖 forge `[47,)` / minecraft `[1.20.1,1.21)`；`pack.mcmeta` pack_format 15。产物 `server-mod/build/libs/ysm-platform-server-mod-0.1.0.jar`（约 53 KB，不含 Forge / Gson / NightConfig 依赖）。
- **仅专用服务器启用**：`@Mod` 构造时检查 `FMLEnvironment.dist == Dist.DEDICATED_SERVER`；物理客户端 / 集成服务器（单人或 LAN 内置服）只打印一次禁用说明、不注册事件、不读配置、不做查询；`mods.toml` `IGNORE_SERVER_VERSION` 使未装本模组的客户端不显示红叉。
- **配置 `config/ysm_platform_server.toml`**（首次启动由 `SettingsStore` 用 NightConfig TOML 生成带中文注释的默认文件；缺失键追加不覆盖已有值；非法值回退默认并输出不含 Key 值的配置提示）：
  - `api_base_url: ""`（默认空 = 后端查询未启用；仅 http/https 绝对地址，可带路径前缀，拒绝 userinfo/query/fragment）；
  - `api_key: ""`（默认空；只保存在配置文件与 `X-API-Key` 请求头；日志 / 命令 / 状态 / 异常 / `toString` 永不打印；含空白或控制字符时拒绝并禁用远程查询）；
  - `lookup_timeout_seconds: 3`（1..60）；
  - `cache_seconds: 300`（0..86400，成功结果按 UUID TTL 缓存）；
  - `failure_cache_seconds: 15`（0..3600，失败短缓存，避免后端故障刷日志 / 刷请求）；
  - `max_concurrent_requests: 2`（1..16）、`max_queued_requests: 32`（0..1024，0 = 不排队，满则立即限流降级）；
  - `notify_ops: true`（进服查询成功仅向在线 OP（权限等级 ≥2）发一行摘要，0 模型也有提示；不发普通玩家、不广播、失败不通知）；
  - `require_online_mode: true`（**正版在线检查开关，默认安全**：服务端 `MinecraftServer#usesAuthentication()` 为 false 且开关为 true 时，启动 / reload 明确 WARN `检测到服务端 online-mode=false：不支持离线 UUID，仅正版在线；已拒绝自动查询与管理员查询（不会伪造玩家 UUID）`，自动查询 / 手动 lookup / status 探测全部拒绝；仅测试环境可显式 false，会额外警告不推荐）。
- **进服查询**：`@Mod` 实例监听 `PlayerEvent.PlayerLoggedInEvent`（`MinecraftForge.EVENT_BUS`，仅 dedicated）→ `event.getEntity() instanceof ServerPlayer` → `ServerPlayer#getUUID()`（online-mode 下服务端可信，不信任客户端自报）与 `getGameProfile().getName()` → `PlatformRuntime.onPlayerJoin`：在线守卫通过且网关启用时调用 `LookupService.lookup(uuid,false)`，立即返回 `CompletableFuture`，HTTP 在守护线程池执行（不阻塞服务器主线程）；成功回调经 `MinecraftServer#execute` 切回主线程后才通知 OP。
- **HTTP lookup**：JDK 17 `java.net.http.HttpClient`（HTTP/1.1、连接 / 请求超时 = `lookup_timeout_seconds`、`Redirect.NEVER` 不跟随重定向防 Key 外泄）`GET {api_base_url}/api/users/lookup/{uuid}`，请求头 `X-API-Key`、`Accept: application/json`、`User-Agent: ysm-platform-server-mod/0.1.0 (Forge 1.20.1)`；Gson 解析并严格校验返回 `uuid` 等于请求 UUID、`models` 为数组、正整数 id、非空名称（忽略未来可能扩展的额外字段；当前后端仅返回 id/name）；响应体上限 1 MiB。状态映射：SUCCESS / UNAUTHORIZED(401) / HTTP_ERROR(403,429,其他非 200) / TIMEOUT / UNREACHABLE / INVALID_RESPONSE / NOT_CONFIGURED / RATE_LIMITED / INTERRUPTED / SHUTDOWN。
- **缓存 / 并发 / 限流**：成功 TTL `cache_seconds`；可缓存失败短 TTL `failure_cache_seconds`；同 UUID `inFlight` 合并返回同一 future；固定线程池 + `ArrayBlockingQueue`（容量 0 用 `SynchronousQueue`）+ `AbortPolicy`，满则 `RATE_LIMITED` 不缓存拒绝结果；`probe()` 使用 nil UUID 实时请求且不写缓存；`close()` 完成为 `SHUTDOWN`、清缓存、shutdownNow；统计 requests / successes / failures / cacheHits / deduplicated / rejected。
- **失败降级**：超时 / 无法连接 / 401 / 5xx / 非法响应 / 响应过大 / 限流等只写安全 WARN（不含 Key / 原始响应体），同 UUID 限流 / 回调异常日志 60 秒节流；不踢人、不阻止进服、不向玩家 / OP 发失败消息；服务端继续运行。成功后仅打 DEBUG 摘要；`notify_ops` 为 true 时主线程向在线 OP 发送 `[YSM 平台] 玩家 <名>（<uuid>）进服查询成功：已授权 N 个模型：...`（模型名清理 `§` / 控制字符并截断，最多展示 8 个；0 个提示“当前没有已授权的模型”）。
- **管理员命令（Brigadier，`/ysmplatform`，OP 权限等级 ≥ 2，控制台可用；注册 `.requires` + 处理器二次校验）**：
  - `/ysmplatform lookup <在线玩家名>`：离线守卫未通过 → 明确拒绝；玩家不在线 / 后端未启用 → 提示；否则实时强制刷新查询，完成后切回主线程输出玩家名、UUID、耗时、`#id 名称` 列表（无模型提示无有效授权模型；失败输出安全原因）；仅回复命令执行者（`sendSuccess(..., false)`），不通知其他 OP，不泄露 Key。
  - `/ysmplatform status`：输出版本 / 专用服务器 Phase 3A、正版在线校验结果（通过 / 未通过 / 检查已关闭）、后端查询开关、API 地址、API Key 仅“已配置（已脱敏，不显示）/未配置”、超时缓存并发队列通知 OP、缓存条目与统计、配置提示；在线校验通过且后端启用时异步 `probe()` 输出 `后端探测：可达，API Key 有效（HTTP 200，耗时 ... ms）` 或 `后端探测：失败 —— <安全原因>（耗时 ... ms）。已降级：不踢人、不阻止进服。`；离线校验未通过时拒绝探测并说明。
  - `/ysmplatform reload`：重新读取 TOML、重新评估正版在线守卫、重建 `LookupService` 并关闭旧服务 / 清空缓存；格式错误或应用异常保留原配置 / 原服务并回复失败；成功回复脱敏摘要、缓存已清空、警告与配置提示。
- **明确不做（Phase 3A 范围外，本阶段未实现）**：不下载 / 不放置 / 不修改服务端模型文件；不自动执行任何 `/ysm` 指令（`/ysm model reload` / `/ysm auth` / `/ysm model set` 均不调用）；不自动切模；不修改 `client-mod/`；不注册任何自定义频道 / 不发送任何 payload / 不广播通知客户端；不解析 / 不伪造 YSM 协议、不引用 YSM 类；不做 DRM / 强控；不做支付 / 订单 / 抽成。后续可选：服务端模型准备（先补后端 API Key 受控下载接口，默认关闭，需服主显式确认写 `custom/` 可能被本服 YSM 玩家拿到 / 使用的风险，平台不自动 `/ysm auth`，`/ysm model reload` 仅未来显式配置且默认关闭、本阶段不实现）；自有 Forge SimpleChannel 通知客户端（需升级 `client-mod`，本阶段不实现；只依赖已装客户端现有进服同步）。
- **安全模型**：防小人不防君子，不做 DRM；平台按正版 UUID 查询授权、客户端凭独立客户端令牌下载并落盘提示；模型到服务端或本地后的复制 / 分发 / 修改平台不负责；平台自身 API 权限保留（lookup 必须 `X-API-Key`、非公开模型不公开泄露、客户端令牌 UUID 校验）。YSM 原生同步调研结论、issue #444 待真实环境手动验收、后续可选服务端模型放置风险与默认关闭策略均记录在重写后的 `STAGE3_RESEARCH.md`。

### 24.3 自动化测试、构建与真实冒烟

| 项目 | 结果 |
| --- | --- |
| 后端全量 `pytest`（清理回退后） | **135 passed, 46 warnings**（原 138 − 回退 Paper `include=version` 测试 3；阶段一 / 二与账号 UUID 修复全部保留） |
| 客户端 `mc_gradle cleanTest` + `test`（未改 `client-mod/`） | **BUILD SUCCESSFUL**；JUnit **51 passed + 1 skipped**（52 项，真实后端 E2E 默认跳过）；jar `client-mod/build/libs/ysm-client-0.2.0.jar` |
| 服务端模组 `mc_gradle clean` + `build` | **BUILD SUCCESSFUL**；JUnit **39 passed**（0 failed / 0 errors / 0 skipped）：`ServerSettingsTest` 7（默认配置生成 / 读取 / 校验 / 脱敏 / 缺键追加 / 重载 / 非法 TOML 不泄露 Key）、`LookupServiceTest` 13（成功 GET 路径与 X-API-Key / 401 与 500 不泄露 Key 与响应体 / 超时且不阻塞调用线程 / 不可达 / 10 种非法响应 / 过大响应 / 成功 TTL 与强制刷新与 probe 不缓存 / 失败短缓存不重复日志 / 并发同 UUID 去重 / 有界并发队列限流 / 302 不跟随 / 缺配置零请求 / close 完成为 SHUTDOWN）、`AdminCommandHandlerTest` 9（OP 权限拒绝零操作 / lookup 参数与玩家与后端状态 / 离线拒绝查询与探测 / future 完成后投递且模型名清理无 Key / 空结果与失败降级 / status 脱敏统计与异步探测成功 / 探测失败降级 / 远程禁用与非法 Key 脱敏 / reload 转发与失败保旧配置）、`PlatformRuntimeTest` 10（默认配置零请求 / 离线模式明确警告且拒绝自动查询 / 显式关闭检查警告并允许 / 成功后仅通知 OP 且名称清理 / notify_ops=false 静默 / 未完成 future 不通知且主线程调度 / 失败静默与限流日志节流 / 空模型通知 / reload 换网关关旧网关与坏配置保旧 / 启动坏配置回退安全默认且不泄露 Key / OP 通知格式有界注入安全） |
| 真实 Forge 1.20.1-47.3.0 专用服务器冒烟（`gradlew runServer` 临时目录，Java 17，`online-mode=true`，用后清理且未入库） | 模组在专用服务器加载并初始化：日志输出 `ysm_platform_server v0.1.0 ...` 与配置摘要（默认 `api_base_url/api_key` 空 → 后端查询未启用；`require_online_mode=true`）；首次生成 `config/ysm_platform_server.toml`（含全部默认键与中文注释，API Key 为空）；RCON 执行 `/ysmplatform status` 输出正版在线校验通过 / 后端未启用 / 缓存统计，`/ysmplatform reload` 输出配置已重载与缓存已清空，`/ysmplatform lookup Steve` 输出玩家当前不在线，`stop` 正常停服 |
| JS 语法检查 | `node --check backend/app/static/app.js` 通过 |

### 24.4 仍需手动验收项（不阻塞 Phase 3A）

- 真实正版玩家进入 Forge 1.20.1 专服触发 `PlayerEvent.PlayerLoggedInEvent` 后的后端查询日志 / 在线 OP 聊天栏摘要（事件、异步回调、主线程投递由单元测试覆盖；真实客户端会话未在本机运行）。
- 真实后端 API Key 探测（`/ysmplatform status` 在 Forge 专服 + 真实 FastAPI 后端下的 HTTP 200 / 401 / 后端停止降级）与在线玩家 `/ysmplatform lookup <玩家>` 实测（HTTP 行为已由 13 项 mock HTTP 测试覆盖；Forge 冒烟只覆盖默认空配置）。
- Forge 47.4.x 兼容性（可选验证，不阻塞；基线 47.3.0 已构建并冒烟）。
- YSM 2.6.5 专用服务器原生同步 + 多台真实客户端 + issue #444 风险（当前无多客户端 + 专服验收环境；Phase 3A 不依赖同步，也不修改 YSM 目录 / 不执行 `/ysm`）。
- 后续可选服务端模型准备 / 客户端自有通道未实现，不在本阶段验收；真实 Microsoft OAuth 与阶段二图形客户端 + YSM 手动验收仍按原清单。

### 24.5 本轮改动文件

- 清理提交 `28b2a66`：删除 `server-plugin/` 全部 27 个跟踪文件、删除 `backend/tests/test_stage3_plugin_lookup.py`、回退 `backend/app/routers/users.py` / `backend/app/schemas.py`、`.gitignore` 移除旧插件条目。
- Phase 3A 提交：新增 `server-mod/`（`build.gradle`、`settings.gradle`、`gradle.properties`、Gradle wrapper、`README.md`、`src/main/resources/META-INF/mods.toml`、`pack.mcmeta`、`src/main/java/...` 20 个源文件、`src/test/java/...` 5 个测试与支持文件）；`.gitignore` 新增 `server-mod/build/`、`server-mod/.gradle/`、`server-mod/run/`；更新 `README.md`、`SPEC.md`、`PROGRESS.md`、`STAGE3_RESEARCH.md`。`backend/`（除清理回退外）、`client-mod/` 无功能改动；**不 push**。

## 25. 阶段三 Phase 3B：服务端自动下载模型 + 自动调用 YSM 原生授权与刷新（2026-12-30，已完成）

> **历史说明**：本节记录 Phase 3B（`server-mod/` 0.2.0）的实现与边界；其中“授权撤销 / 无引用时立即删除平台管理文件”以及 `rescan` 立即清理的语义已被 Phase 3C（0.3.0）的 `pending_cleanup` 宽限期队列取代。当前有效行为、配置、命令与手动验收以第 26 节和更新后的 `server-mod/README.md` 为准。

### 25.1 方向与边界

- 用户纠正 Phase 3A“只查询 / 不下载 / 不执行 YSM 指令在独立服务器无实际意义”：Phase 3B 在保留 Phase 3A 查询 / 缓存 / 异步 / 离线守卫 / 管理员状态的基础上，自动把该玩家被授权的平台模型下载、校验、放到服务端 YSM 模型目录，并自动以服务端控制台权限调用 YSM 原生授权 / 刷新命令。
- 客户端模组保持现有逻辑不变（只下载自己授权模型到本地并提示，不自动执行任何 YSM 指令）；保留“防小人不防君子、不做 DRM”；仍保留平台 API Key、客户端令牌 UUID 校验、非公开模型不通过公开接口泄露。
- 不伪造 YSM 网络数据包 / 协议；只使用 YSM 2.6.5 原生控制台命令与文件机制（不引用 YSM 类 / 不调用内部 API / 不开自定义频道 / 不自动切模 / 不做支付订单）：下载校验 / 文件替换 / YSM 命令 / 授权 / 刷新；不做 DRM / 防服主提取。

### 25.2 YSM 2.6.5 实际调研结论（已写入 STAGE3_RESEARCH.md）

- 调研证据：官方 Modrinth `2.6.5-forge+mc1.20.1` jar（`mods.toml` / 命令反馈文本 / 实际生产 Forge 1.20.1-47.3.0 专服 RCON 运行）、官方 issue #444、官方 Wiki、第三方可读源码镜像 OpenYSM-D（只核对服务端目录 / 命令 / 模型 ID 逻辑，未使用或记录任何网络包格式）。
- **模型目录**：YSM 2.6.5 递归扫描 `config/yes_steve_model/{builtin,custom,auth}/`；只有 `auth/` 下模型标记 `isAuth=true`，由 YSM auth 机制控制使用；`custom/` 模型无需授权。平台把模型放到 `config/yes_steve_model/auth/ysm-platform/platform-<平台模型id>.ysm`；YSM 服务端配置在 `world/serverconfig/yes_steve_model-server.toml`。
- **YSM 模型 ID**：对 `.ysm` 文件是相对扫描根目录的路径（含 `.ysm`，`/` 分隔）；`auth/ysm-platform/platform-3.ysm` 的模型 ID 是 **`ysm-platform/platform-3.ysm`**（不加 `auth/` 前缀、不省略扩展名）。文件夹格式模型 ID 是 `ysm.json` 所在目录相对路径；本模组只生成单个 `.ysm`。
- **授权命令真实语法 / 权限**：`ysm auth <targets> add|remove <model_id>`、`ysm auth <targets> all|clear`；权限等级 ≥2（服务端控制台源权限 4 可用）；`<targets>` 是 `EntityArgument.players()`，只接受**在线玩家名 / 选择器**，不是离线 UUID；`add` 检查 `ServerModelManager.getServerModelInfo().containsKey(model_id)`，不存在输出 `not exist` 且不生效。本模组使用进服在线 `ServerPlayer` 的可信 profile 名（`online-mode=true` 下正版名）并二次校验玩家 UUID 在线。
- **必须加引号**：实际 RCON 执行 `ysm auth Steve add ysm-platform/platform-3.ysm` 未加引号报 `Expected whitespace to end one argument, but found trailing data`（`StringArgumentType.string()` 未加引号不接受 `/`）；加引号 `ysm auth Steve add "ysm-platform/platform-3.ysm"` 才进入玩家解析（无在线玩家返回 `No player was found`）。本模组对模型 ID 做双引号 + 反斜杠转义。
- **重载命令真实行为**：`ysm model reload` 控制台可用（权限 ≥2），同步返回 `Starting to reload...`，实际约 1 秒后服务端日志输出 `【YSM】All models have been reloaded, use time: ...`（异步；实际还把完成消息发服务器日志 `minecraft/MinecraftServer`，不回发起命令的 source）；有 `one another reloading task in progress`（中文“已有其它重载任务正在进行”）忙碌反馈；失败消息 `重载模型失败 / Reloading task failed`。实际 YSM 关闭重载时不会识别新放入文件 → 新模型 auth add 会 `not exist`。因此本模组顺序为：**文件就绪 → 派发合并 `/ysm model reload` → 观察真实完成日志（或失败 / 超时）→ 再执行 auth add / remove**；授权命令自身立即同步玩家 auth capability，不需要每个模型各刷新一次。重载忙碌自动延后合并重试，时间窗超过 `reload_timeout_seconds` 才失败。
- **为什么不用 all / clear**：会把服主手动授给玩家的其它 YSM 模型一并改掉；本模组只 remove 清单中自己成功 add 的模型 ID，保护服主手动授权。
- **服务端原生同步风险**：issue #444（2.6.5、Forge 47.4.23、`online-mode=false` 报告，Linux/Windows 复现，open）只记录为待真实多客户端手动验收风险；Phase 3B 只负责文件准备 / 原生 auth / 原生 reload，不伪造协议，不保证修复 YSM 上游同步；3.0 快照目录 / 配置不同，不混用。

### 25.3 后端增量（最小、仅 API Key）

- 新文件 `backend/app/routers/server.py`，在 `backend/app/main.py` 注册；`backend/app/schemas.py` 新增 `ServerLookupModelOut` / `ServerLookupOut`（不动旧 `LookupOut`）。
- `GET /api/server/lookup/{minecraft_uuid}`（仅 `X-API-Key`，401 缺 / 错 / 禁用 Key）：只返回该 UUID 当前有效授权（`active` / 未到期 `pending_revoke`）且模型可用（`active` / `taken_down` / 未到期 `pending_delete`）的完整描述：`id, name, version, source_type, file_size, sha256_hash, download_url, requires_api_key`。私有模型对已授权 UUID 可用；`download_url` 仅出现在这个 API Key 接口；未授权 / 其它玩家不返回；`Cache-Control: no-store`。
  - 上传模型：`download_url = /api/server/models/{id}/download?player_uuid=<canonical>`（相对路径由服务端模组与 `api_base_url` 拼接，不依赖反向代理 Host），`requires_api_key=true`。
  - 外链模型：这里才返回原始 `download_url`，`requires_api_key=false`（服务端模组直连外链时不得携带平台 Key）。
- `GET /api/server/models/{model_id}/download?player_uuid={uuid}`（仅 `X-API-Key`）：仅上传模型；再次校验模型存在 / 可下载 + 该 UUID 对模型有效授权；无授权 / 过期 / 删除 / 不存在统一 404 不确认存在；缺失本地文件 404 不回显路径；外链模型 409 要求走外链地址；成功返回文件（`X-Content-SHA256`、`Cache-Control: no-store`、下载文件名 `platform-<id>.ysm`）；日志不打印 Key。
- 旧 `GET /api/users/lookup/{uuid}` 精确 `{uuid, models:[{id,name}]}` 契约 / 旧测试全部不回归；客户端令牌 / 网页 JWT、公开市场不泄露外链 / 私有模型逻辑未改。

### 25.4 服务端模组 Phase 3B（`server-mod/` 0.2.0）

- 新增 / 修改核心类：`AuthorizedModel`（扩展 version / sourceType / fileSize / sha256Hash / downloadUrl / requiresApiKey + 严格元数据校验）；`LookupService` 改用 `/api/server/lookup/{uuid}` 解析完整元数据；`ModelDownloadService`（JDK HttpClient 异步下载，平台上传地址带 `X-API-Key`、不跟随重定向，外链不带 Key 且可跟随重定向；`.ysm` 目标名 / Content-Length / 声明大小 / 实际大小 / SHA-256 / YSGP v1-v3 文件头校验；临时文件失败清理，不碰最终目标）；`YsmFileValidator`；`ModelSyncService`（核心状态机：清单 / 文件复用 / 原子替换 / 并发去重 / 异步下载后主线程应用 / 自动授权撤销 / 清理 / 重载合并）；`PlatformManifest` + `ManifestStore`（`config/ysm_platform_server_manifest.json`，原子写，损坏备份 `.corrupt-<ts>.bak` 重建空清单而不删文件）；`ServerScheduler` / `SyncReport` / `ModelSyncStatus` / `ModelSyncHandler`；`PlatformRuntime` 挂接异步同步处理器并扩展 `requestModelSync/requestModelRescan/modelSyncStatus`；`AdminCommandHandler` 新增 sync / rescan 与 status 同步状态 / 最近错误；`BrigadierCommands` 注册 `sync <player>` / `rescan`；`ForgeServerScheduler`、`ForgeYsmCommandBridge`（服务端控制台源 `createCommandSourceStack().withSource(捕获 source)` + 重载期间 Log4j root appender 观察实际 YSM 完成日志）、`YsmPlatformServerMod` 装配。
- 新增配置默认值：`auto_download_models=true`、`auto_auth_enabled=true`、`auto_reload_enabled=true`、`keep_unreferenced_models=false`、`download_timeout_seconds=60`、`max_model_size_mb=100`、`reload_debounce_ms=1000`、`reload_timeout_seconds=30`；旧 TOML 自动补新键注释，不覆盖已有值；API Key 仍不出现在日志 / 命令 / 状态 / 异常 / 清单。
- 行为：
  - **下载 / 放置**：`auth/ysm-platform/platform-<模型 id>.ysm`；清单 + 实际文件大小 / SHA-256 与后端一致 → 复用不下载；缺失 / 不一致 / 作者更新 → 异步下载到同目录 `.part` → 严格校验 → 主线程再次校验 + `ATOMIC_MOVE` 替换 → 清单更新；下载 / 临时校验失败保留旧文件和旧清单、删除临时文件、不授权 / 不刷新；同模型同版本 `inFlightDownloads` 合并只下载一次；目标存在但不在清单（服主手动文件）→ 拒绝覆盖并报错，不下载、不授权；仅删除清单记录且位于 `auth/ysm-platform/platform-<数字>.ysm` 的平台管理文件，绝不删服主文件 / 其它 YSM 文件。
  - **自动授权**：服务端控制台级源执行 `ysm auth <玩家名> add "<ysmModelId>"`（模型 ID 带引号）；离线 / 命令失败 / `not exist` / 权限错误均不记入清单；`auto_auth_enabled=false` 不改 YSM 授权 / 不清理文件，只下载并刷新等待服主手动授权。
  - **合并刷新**：`ReloadCoordinator` 按 `reload_debounce_ms` 窗口合并多个玩家 / 多个模型请求为一次 `ysm model reload`；YSM 忙碌反馈 → 回队合并稍后重试直到超时；新文件 / 替换 / 删除 → 先一次重载，等真实完成（通过实际完成日志或命令反馈）后再授权；纯授权变更 / 撤销清理后必要时再合并刷新一次，同批文件已经刷新过不会重复；重载失败或超时 → 错误日志 + 最近错误，跳过新模型授权，不崩服；`auto_reload_enabled=false` 不调用重载命令并明确提示需服主手动刷新。
  - **更新 / 撤销 / 清理**：作者更新同 id 新 version / hash / size → 替换同路径文件（YSM ID 稳定）→ 重载 → add；后端不再返回的模型 → 下次该玩家进服或手动 sync → remove 该玩家清单中的旧 YSM ID → 若无其他平台玩家引用且 `keep_unreferenced_models=false` → 删除平台文件 / 移除清单 → 合并刷新；仍被其他平台玩家引用则保留；`keep_unreferenced_models=true` 保留文件 / 清单；撤销 / 删除只操作平台清单，不执行 all/clear，不碰服主手动授权 / 文件。
  - **管理员命令**：`lookup <player>` 仅查询展示；`sync <player>` 强制实时查询并触发完整 查询→下载校验→合并重载→授权/撤销→清理→必要时刷新 流程并异步回复摘要；`rescan` 校验平台清单 / 文件（缺失 / 损坏报告、按保留策略清理未引用平台文件、必要时刷新）；`status` 扩展 Phase 3B 开关、YSM 是否加载 / 版本、平台管理模型数 / 授权记录 / 待刷新等待数 / 重载进行中 / 活动中同步数 / 最近错误；`reload` 重读 TOML / 重建查询服务 / 清查询缓存（不自动重载 YSM）。全部 OP≥2（注册 `.requires` + 处理器二次校验）。

### 25.5 测试、构建与真实专服验证

| 项目 | 结果 |
| --- | --- |
| 后端全量 `pytest`（含 Phase 3B 新测试） | **139 passed, 46 warnings**（59.13s）：原 135 全通过 + `tests/test_stage3b_server_download.py` 4 项（旧 lookup 契约保持不变 / 私有模型只对已授权 UUID 返回完整元数据 / 外链只在 API Key lookup 披露 / 下载二次校验 API Key + 有效授权 + 撤销缓冲与到期 / 下架 / 删除 / 缺失文件 404 不泄露路径 / 外链下载端点 409） |
| 服务端模组 `mc_gradle clean` + `build` | **BUILD SUCCESSFUL**；JUnit **64 passed**（0 failed / 0 errors / 0 skipped）：`ServerSettingsTest` 7（含新配置默认值 / 缺键追加 / 非法值 / 脱敏）、`LookupServiceTest` 14（含新完整元数据严格解析 / 非法类型拒绝）、`ModelDownloadServiceTest` 4（平台 Key 仅发平台 / 外链不带 Key 且跟随重定向 / 错误 SHA / 错误 YSGP 头 / 大小不符 / 401 不泄露 Key 或响应体且旧目标不变、临时清理 / 超大元数据零请求）、`ManifestStoreTest` 3、`ModelSyncServiceTest` 14（新模型原子放置 + 异步重载完成后才授权、复用不下载、作者更新原子替换、下载 / 临时校验失败保旧、并发同模型下载去重、多模型 / 多玩家合并一次重载、撤销 remove + 无引用清理且不碰服主文件、他玩家引用保留 / keep 模式、三开关独立、目标冲突不覆盖、rescan 损坏报告与清理、重载失败跳过授权 / 忙重试、YSM 缺失零下载 / 非法元数据不删旧授权）、`AdminCommandHandlerTest` 11（含 sync / rescan / status 同步状态与权限）、`PlatformRuntimeTest` 11（含 join 成功委托同步处理器 / notify_ops=false 不影响同步 / 离线守卫同时阻止查询与同步） |
| 服务端产物 | `server-mod/build/libs/ysm-platform-server-mod-0.2.0.jar`（约 126 KB，reobf，mods.toml 版本 0.2.0） |
| 客户端 `mc_gradle cleanTest` + `test` | 最终强制重跑 **51 passed + 1 skipped**、BUILD SUCCESSFUL；`client-mod/` 零改动，jar `client-mod/build/libs/ysm-client-0.2.0.jar` |
| 真实 Forge 1.20.1-47.3.0 正式 Installer 专服 + 实际 YSM 2.6.5 jar 冒烟（临时 ignored 目录，用后清理，不提交） | YSM + Phase 3B 0.2.0 正常加载；生成 YSM `config/yes_steve_model/{builtin,custom,auth,cache}` 与 `world/serverconfig/yes_steve_model-server.toml`；真实 `.ysm`（后端测试模型 3，2,495,016 字节）放到 `auth/ysm-platform/platform-3.ysm` 后 YSM `cache/server` 26→27；RCON 实际验证：`ysm model reload` 控制台源可用，返回 `Starting to reload...` 后约 1s 服务端日志 `All models have been reloaded`；未加引号 `ysm auth Steve add ysm-platform/platform-3.ysm` 报 trailing data，加引号 `ysm auth Steve add "ysm-platform/platform-3.ysm"` 语法通过并返回 `No player was found`（无在线玩家环境，实际玩家 add/remove 待游戏内验收）；Phase 3B `/ysmplatform status` 输出 `ysm_platform_server 0.2.0`、YSM 已加载 `2.6.5-forge+mc1.20.1`、平台管理模型=1、三开关 true；`/ysmplatform rescan` 识别清单中无引用的平台模型、删除 `platform-3.ysm`、更新清单为空、触发一次真实 `ysm model reload`，通过 Log4j 观察真实完成日志后 rescan `success=true removedFiles=1 errors=0 reloadRequested=true message=YSM 模型已刷新`；随后 status 显示平台管理模型=0 / 待刷新等待=0 / 重载进行中=false，YSM `cache/server` 回到 26；`/ysmplatform reload` 重读配置并补齐新键注释；`/ysmplatform sync Steve` 在无在线玩家时明确提示不在线；日志无 API Key |
| JS 语法 | `node --check backend/app/static/app.js` 通过 |

> 说明：真实专服冒烟使用实际生产 Forge + 实际 YSM 2.6.5 jar；ForgeGradle dev `runServer` 使用 official mappings，直接加载生产 YSM jar 会在 Mixin refmap 处失败（YSM `@Shadow` SRG 字段名不匹配），因此真实验收请使用正式 Forge Installer 安装的专服，不要用 dev `runServer` 判断 YSM 兼容性。本机没有真实正版图形客户端 / 在线玩家会话，自动进服下载 + auth add/remove + 客户端可见性仍需按 25.6 手动验收。

### 25.6 管理员命令与游戏内验收步骤（真实 Forge 1.20.1 专服 + YSM 2.6.5）

1. 正式安装 Forge 1.20.1-47.3.0 专服，`server.properties` `online-mode=true`，同意 EULA；`mods/` 放 `ysm-2.6.5-forge+mc1.20.1-release.jar` 与 `ysm-platform-server-mod-0.2.0.jar`；启动确认 `config/yes_steve_model/` 目录生成、日志有 YSM 加载与 `ysm_platform_server v0.2.0 ... Phase 3B`。
2. 平台后端更新到含 `/api/server/*` 的版本并启动；管理员后台创建一个 API Key（`ysm_` 明文只显示一次）。上传/确保存在至少一个 `.ysm` 模型（`source_type=upload` 或 `url` 均可），在平台把该模型授权给测试正版玩家的 UUID；模型可以是私有（`is_public=false`）——服务端模组仍可对其授权 UUID 查询到完整元数据。
3. 修改专服 `config/ysm_platform_server.toml`：`api_base_url` 指向真实后端、`api_key` 填新 Key；`/ysmplatform reload`，再 `/ysmplatform status` 应看到正版在线校验通过、后端探测可达 / API Key 有效、YSM 已加载版本、`auto_download_models=true`、`auto_auth_enabled=true`、`auto_reload_enabled=true`、平台管理模型=0。确认日志 / 命令输出无 Key 明文。
4. 正版测试玩家 A（已装 YSM 2.6.5 与 `client-mod` 0.2.0）使用其已授权正版账号进入专服；观察专服控制台日志应出现 `平台管理模型已就绪 modelId=<id> ... ysmId=ysm-platform/platform-<id>.ysm`、`已请求 YSM 原生重载`、约 1 秒后的 `YSM 重载完成`、`已自动授予平台管理的 YSM 授权 player=<玩家名> modelId=ysm-platform/platform-<id>.ysm`；`config/yes_steve_model/auth/ysm-platform/platform-<id>.ysm` 存在且 SHA-256 与平台模型一致；`config/ysm_platform_server_manifest.json` 记录模型与 A 的 UUID 授权；`/ysmplatform status` 显示平台管理模型=1 / 授权记录=1 / 最近错误空；在线 OP 若 `notify_ops=true` 收到摘要。
5. 玩家 A 在游戏内 YSM 模型选择界面应能看到并使用该 auth 模型（真实 auth 授权由 `ysm auth` 完成，客户端 auth 列表由 YSM 原生包同步）；另一台装了 YSM 的客户端玩家 B（未获该模型授权）进服后，若原生同步正常，YSM 可能缓存到服务端模型资源供渲染 A 使用，但 B 不能在 auth 列表中选用该模型；验证 YSM 2.6.5 原生同步是否完成（检查客户端 `cache/client`、不卡“同步中”；若复现 issue #444 记录现象，不修改协议）。
6. 管理员在游戏内 / 控制台测试：`/ysmplatform lookup <玩家>`（仅查询展示）、`/ysmplatform sync <在线玩家>`（强制实时查询 → 下载校验 → 重载 → 授权 / 撤销 → 清理并回复摘要）、`/ysmplatform rescan`、`/ysmplatform status`（看最近错误 / 待刷新 / 管理数量）；非 OP 玩家执行应提示无权限（或命令不可见）；不安装 YSM 启动时 sync 应明确日志错误但不崩服。
7. 更新验证：平台作者上传同模型新版本（`version` / 文件内容或哈希变化）→ 对在线玩家执行 `/ysmplatform sync`（或等待 `cache_seconds` 过期后重进；自动进服查询有 TTL 缓存）→ 服务端日志重新下载、SHA-256 更新、清单版本变化、合并重载一次；确认文件替换为新哈希、旧临时文件不存在、玩家可选到新版本（YSM 客户端缓存刷新）。
8. 撤销 / 删除验证：平台撤销玩家 A 对该模型的授权（立即或等待 7 天缓冲结束 / 删除模型）→ 等 `cache_seconds` 过期后重进或 `/ysmplatform sync A` → 日志应 `remove "ysm-platform/platform-<id>.ysm"`（不含 `clear`/`all`），A 不再能在 auth 列表选用；若没有其他平台授权玩家引用该模型且 `keep_unreferenced_models=false`，平台文件被删除且清单移除，YSM 重载后 `cache/server` 对应缓存移除；若仍有玩家 B 的平台授权引用则文件保留；若先手动把 `keep_unreferenced_models=true` 再撤销，文件与清单保留用于以后复用。服主自行放在 `config/yes_steve_model/auth/` 或 `custom/` 的模型、以及服主手动 `/ysm auth` 授给玩家的其它模型必须保持不变。
9. 失败 / 降级验证：临时停后端或填错 Key → `status` / 查询应显示安全错误、不踢人不禁用服务器；下载过程中断 / 后端返回篡改内容 → 旧模型保持可用、临时文件清理、日志不输出 Key / 响应体；关闭 `auto_download_models` / `auto_auth_enabled` / `auto_reload_enabled` 任一开关并 `/ysmplatform reload`，确认对应不下载 / 不授权 / 不重载并给出明确降级提示。

### 25.7 仍需手动验收项（不阻塞自动化交付）

- 真实正版玩家图形客户端进服触发 `PlayerLoggedInEvent` 自动下载 / 自动 auth / 重载 / OP 摘要全链路（本机无正版客户端会话，仅验证了真实专服命令 / 文件 / 重载日志集成与 64 项单元测试）。
- 真实客户端之间 YSM 2.6.5 原生同步可视化、auth 模型可选 / 不可选行为、issue #444 回归（无多客户端主体验收环境）。
- 游戏内 `/ysmplatform sync|rescan|status` 异步最终回复显示（控制台 RCON 已验证初始回复 / rescan 服务端完成；RCON 协议不保留延迟消息送达，玩家聊天最终摘要需游戏内确认）；Forge 47.4.x 可选验证。
- 真实平台作者更新 / 撤销 / 删除在真实客户端上的端到端体验按 25.6 第 7-9 步验收。

### 25.8 本轮改动文件与提交

- 后端：`backend/app/routers/server.py`（新增）、`backend/app/schemas.py`、`backend/app/main.py`、`backend/tests/test_stage3b_server_download.py`（新增）；旧 `/api/users/lookup`、客户端令牌 / 网页 JWT 未改。
- 服务端模组：`server-mod/` 版本 `0.2.0`（`gradle.properties`、`build.gradle` 产物版本、`src/main/java/...` 新增 `ModelSyncService` / `ModelDownloadService` / `PlatformManifest` / `ManifestStore` / `YsmFileValidator` / `FileHashes` / `ServerScheduler` / `SyncReport` / `ModelSyncStatus` / `ModelSyncHandler` / `DownloadOutcome` / `ModelArtifactDownloader` / `YsmCommandBridge` / `ForgeServerScheduler` / `ForgeYsmCommandBridge`，修改 `AuthorizedModel` / `LookupService` / `PlatformRuntime` / `AdminCommandHandler` / `BrigadierCommands` / `ForgeServerHost` / `YsmPlatformServerMod` / `ServerSettings` / `SettingsStore`；测试新增 `ModelDownloadServiceTest` / `ManifestStoreTest` / `ModelSyncServiceTest` 并扩展 `LookupServiceTest` / `AdminCommandHandlerTest` / `PlatformRuntimeTest` / `ServerSettingsTest` / `TestSupport`）；`server-mod/README.md` 重写为 Phase 3B 操作与验收手册。
- 文档：`README.md`、`SPEC.md`、`PROGRESS.md`、`STAGE3_RESEARCH.md` 更新 Phase 3B 边界、调研结论、实际实现、测试与手动验收步骤。
- 提交：`stage3b: server auto model download + ysm auth/reload`（本地提交，不 push）。未改阶段一 / 二既有业务逻辑与 `client-mod/`；未 push。

## 26. 阶段三 Phase 3C 增量：无人授权平台管理模型宽限期自动清理（2026-12-30，`server-mod/` 0.3.0，已完成）

### 26.1 总原则 / 边界

- 在现有 `backend/`、`client-mod/`、`server-mod/` 增量修改，保留 Phase 3A 查询 / 缓存 / 管理员命令与 Phase 3B 自动下载 / 校验 / 原子放置 / 仓库原生 `ysm auth` / 合并 `ysm model reload` / 作者更新替换 / 平台清单等功能；**不重写**现有模块，不删除后端源文件，不删除客户端本地文件。
- 不修改、不重打包任何 `.ysm` 文件；全仓无修改 `<free>` / `<hash>` 标签的代码（服务端下载校验只读检查 YSGP 头 / 大小 / SHA-256）；不碰 `<free>`；不做客户端广播；不伪造 YSM 协议 / 数据包 / 频道，只使用已确认的真实 YSM 2.6.5 原生命令语法。
- 仅删除**平台管理清单内、位于 `config/yes_steve_model/auth/ysm-platform/` 的平台管理模型副本**与**平台自己授予的 YSM auth 残留**；绝不删除清单外文件、服主手动放入的服务端 YSM 文件 / 手动授权、后端源文件、客户端文件；不删除 API Key / 数据库等任何内容；不 push。
- Phase 3B 的“授权撤销时立即删除无引用平台文件”和 `rescan` 立即清理语义已被本阶段取代：零引用先进入 `pending_cleanup` 宽限期队列，只有到期且再次确认满足安全条件才删除。

### 26.2 已知引用如何追踪 / 明确限制

- 服务端清单 `config/ysm_platform_server_manifest.json` 持久化：
  - 平台管理模型字段：`platformId`（平台模型真实 id）、`name`、`version`、`sourceType`、`fileSize`、`sha256`（平台原始 SHA-256）、`relativePath`（相对 YSM auth 根目录，如 `ysm-platform/platform-3.ysm`）、`ysmModelId`、`updatedAt`、`downloadedAtMillis`（下载时间）、`cleanupState`（`active` / `pending_cleanup`）、`zeroReferencedAtMillis`（变为 0 引用的时间）、`cleanupDueAtMillis`（宽限期到期时间）、`cleanupCanceledAtMillis`（人工取消固定时间）、`knownReferencingPlayerUuids`（已知引用该模型的玩家 UUID 集合）。
  - `players`：每个玩家 UUID 的平台已授予 YSM 模型 ID 集合（用于清理平台 YSM auth 残留；与已知授权引用分开）。
  - `knownAuthorizations`：本服务端成功 lookup 观察过的玩家 UUID → 玩家名、最新授权平台模型 ID 集合、更新时间（已知引用权威来源；未下载 / 未管理的授权 id 也保存，待模型下载时 seed 引用）。
- 更新引用时机：自动进服 lookup 成功（`syncPlayer` 内部先记录观察）、手动 `/ysmplatform sync <在线玩家>`（强制实时查询后记录）、管理员 `/ysmplatform lookup <在线玩家>` 成功（仅记录观察，不下载 / 不授权）、玩家进服 / 退出（`PlayerLoggedInEvent` / `PlayerLoggedOutEvent` 只更新在线状态并触发清理检查）；玩家通过平台后端的真实授权变化需下次查询（进服等待 `cache_seconds` 过期或手动 sync 强制刷新）才能被服务端观察到。退出不移除已知授权引用（只更新在线状态）。
- 有该模型 id 出现在玩家最新成功查询结果中 → 加入 / 更新该 UUID 引用（宽限期内若模型 `pending_cleanup` 立即取消待清理，清 0 时间 / due）；不再出现 → 从该玩家引用移除；某平台管理模型引用数变为 0 且 `keep_unreferenced_models=false` 且未处于待清理 / 未被人工取消固定 → 标记 `pending_cleanup`（记录 0 引用时间与 `now + cleanup_grace_days` 到期时间），**不立即删除**。
- **明确限制（写入文档）**：服务端只知道本服务器来过 / 成功查询过 / 已记录的玩家；**“无人授权 / 引用数为 0”仅指本服已知玩家中没有该模型的有效引用，不代表全站所有注册用户均无授权，也不代表某离线玩家在平台后台的授权一定已被撤销**（离线玩家的撤销在下一次成功查询前不可知；若其仍被引用则不会清理）。未在平台授权记录中的其它玩家本地 / 客户端缓存资源、服主手动授权 / 文件都不由平台清理逻辑管理。

### 26.3 清理触发、宽限期、安全范围

- 新增配置（`ServerSettings` / `SettingsStore` / `config/ysm_platform_server.toml`；旧 TOML 自动补键注释，不覆盖已有值；非法值回退默认并输出不含 Key 的提示）：
  - `auto_cleanup_enabled = true`：自动清理开关。`false` 时定时检查 / 进服退出 / `cleanup run` / `cleanup_on_server_stop` 均不删除任何模型（零引用模型可仍标记待清理但不会执行；`cleanupRun` 返回 `自动清理已关闭（auto_cleanup_enabled=false），未删除任何模型`）。
  - `cleanup_grace_days = 3`（默认 3 天；允许 0..3650，支持小数，如 `0.001` ≈ 86.4 秒、`0.000011574` ≈ 1 秒用于测试；0 = 到期时间立即，但仍只在变为 0 后的下一次清理检查执行，不会在归零同一刻立即删除）。
  - `cleanup_check_interval_hours = 6`（默认 6 小时；允许 0.0001..168，支持小数用于测试；最小调度间隔实现下限 100ms）。
  - `cleanup_on_server_stop = false`（默认 false；`true` 时 `ServerStoppingEvent` 正常停止流程执行一次**已到期**清理，跳过 YSM reload，下次启动扫描生效；仍遵循 `auto_cleanup_enabled`、`keep_unreferenced_models`、宽限期、清单 / 引用 / 在线残留条件）。
  - 既有 `keep_unreferenced_models`（默认 false）保留为永久保留覆盖：`true` 时零引用平台模型不进入待清理且永不自动删除 / 不清理；`auto_reload_enabled` 仍控制删除后是否合并调用 `/ysm model reload`。
- 触发检查时机：
  1. 玩家进服 / 退出（`onPlayerPresence` 更新在线集合后立即运行已到期检查）；
  2. 定时任务（`cleanup_check_interval_hours` 周期，每次完成后按当前配置重排下一次；`/ysmplatform reload` 应用新配置后通过 `onConfigurationReloaded` 重排并根据新保留 / 开关策略重新评估零引用旧模型）；
  3. 管理员 `/ysmplatform cleanup run`（手动执行已到期清理；仍严格遵循宽限期 / 清单 / 引用 / 保留 / 开关）；
  4. 可选服务器停止 `cleanup_on_server_stop=true`（`PlatformRuntime.close` → `ModelSyncService.onServerStopping`，仅到期项）；
  5. `/ysmplatform cleanup status` 只读查看；`/ysmplatform cleanup cancel <model>` 取消待清理；`/ysmplatform rescan` 对零引用旧模型只入队 pending，不直接删。
- 到期清理逐项再次确认与执行（`runCleanupInternal` 服务端线程；清单 / 文件 / 命令状态机不阻塞主线程网络 / 下载，清理文件 I/O 与命令在主线程安全执行）：
  1. `auto_cleanup_enabled=true` 且 `keep_unreferenced_models=false`；模型仍存在于清单、`cleanupState=pending_cleanup`、`cleanupDueAtMillis <= now`；若清理前发现 `knownReferenceCount > 0` 则取消 pending 并保留文件（防御性再次确认）。
  2. `relativePath` 必须匹配 `ysm-platform/platform-<数字>.ysm` 且解析后位于平台管理目录 `config/yes_steve_model/auth/ysm-platform/` 内（越界 / 非法清单路径跳过并报错，不删除）。
  3. 清理平台 YSM auth 残留：遍历清单 `players` 中 `ysmModelIds` 仍含该模型 `ysmModelId` 的记录；玩家需同时满足在线集合有该 UUID 且服务端 `findOnlinePlayer(playerName)` 返回同一 UUID；在线者执行真实原生命令 `ysm auth <玩家名> remove "<ysmModelId>"`（带引号，权限 4 控制台源；绝不 `all` / `clear`，不碰服主手动授权），成功则从该玩家授权清单移除 / 空记录清理并计数 `removedGrants`；命令失败记录错误保留 pending；若有任何残留玩家离线则整个模型本次清理延后（`deferred`，日志 `result=deferred_offline_residual_auth player=<uuid>`，保留 pending 与文件，不假造离线目标；下次进服 / 定时 / cleanup run 重试）。清除后 YSM 原生 remove 会重置该玩家当前正在使用的 auth 模型（如适用）。
  4. 在线安全：除上述平台残留外，平台无法观察服主手动 YSM 授权或玩家客户端当前选择；平台只保证在自身可追踪的引用为 0、平台残留清除后才删除自身管理副本，不把它当作 DRM / 对所有客户端缓存的远程删除（“防小人不防君子”）。
  5. 删除 `Files.deleteIfExists(target)`：仅清单记录的平台管理副本；文件已缺失视为已清理并移除清单项；成功移除清单条目并记录 INFO：`平台管理模型自动清理成功 modelId=<平台id> ysmId=<YSM模型ID> path=<相对路径> knownRefs=0 zeroReferencedAt=<ISO时间> cleanupDueAt=<ISO时间> graceDays=<天数> fileExisted=<true/false> result=success`；失败记录 WARN / 最近错误并保留 `pending_cleanup`、清单与 due 供下次重试（`result=delete_failed error=<异常类名>`），不崩服；同时保存清单（即使删除失败，已完成的 auth 残留清理状态也持久化）。
  6. 合并 reload：同一次清理检查内所有到期模型依次处理；只要至少一个模型从清单移除（文件删除或已缺失清理）且 `auto_reload_enabled=true` + `ysm.isAvailable()` → 通过 `ReloadCoordinator` 合并触发**一次** `ysm model reload`（复用真实日志观察 / 忙碌重试 / 超时降级）；不会每个模型单独 reload。`auto_reload_enabled=false` 提示需手动 `/ysm model reload`；YSM 未加载提示下次启动 / 重载生效；`cleanup_on_server_stop` 跳过 reload 并记录 `服务器停止时清理完成；YSM 将在下次启动扫描时移除模型`。
- 管理员命令（保留原 `/ysmplatform lookup|sync|rescan|status|reload`；新增均 OP 权限 ≥2，Brigadier `.requires` + 处理器二次校验，控制台可用）：
  - `/ysmplatform cleanup status`：显示 `auto_cleanup_enabled`、`keep_unreferenced_models`、`cleanup_grace_days`、`cleanup_check_interval_hours`、平台管理模型数、已知玩家数、待清理数量；逐项显示模型 `#平台id` / 名称 / `ysmId` / 相对路径 / `已知引用=N` / 剩余宽限期（天 / 时 / 分 / 秒）/ 0 引用时间 / 到期时间，并提示“只追踪本服务器来过/查询过的玩家；0 引用不代表全站注册用户均无授权”；无待清理显示 `当前没有待清理模型。`。
  - `/ysmplatform cleanup run`：管理员手动执行已到期清理；异步完成后回复 `CleanupReport` 摘要（`pendingChecked / cleanedModels / removedFiles / removedGrants / deferred / errors / reloadRequested / message` + 错误）；未到期模型不会被删；配置关闭 / keep 保留 / 无到期时给出明确说明；删除失败保留 pending 并回复错误。
  - `/ysmplatform cleanup cancel <model>`：取消某平台管理模型的待清理；选择器支持平台数字 id、`platform-<id>.ysm`、相对路径 `ysm-platform/platform-<id>.ysm`、完整 YSM 模型 ID（Brigadier greedy string，可带引号）；成功清 pending / 时间并设置 `cleanupCanceledAtMillis` 固定为 active，直到未来出现新的授权引用（added 时清除固定标志）并再次归零才会重新入队；不存在或非待清理返回失败。
  - `status` / `reload` 摘要补充自动清理配置项；`/ysmplatform lookup` 成功也会更新已知引用观察（不下载 / 不授权）。

### 26.4 测试、构建与真实专服验证

| 项目 | 结果 |
| --- | --- |
| 服务端模组 `mc_gradle clean` + `build` | **BUILD SUCCESSFUL**；JUnit **77 passed**（0 failed / 0 errors / 0 skipped）：`ServerSettingsTest` 8（含 4 个新清理配置默认值 / 小数宽限期 / 小数间隔 / 非法回退）、`LookupServiceTest` 14、`ModelDownloadServiceTest` 4、`ManifestStoreTest` 4（含旧 Phase 3B 清单 grants→knownAuthorizations 迁移、pending 字段保存 / 加载往返）、`ModelSyncServiceTest` 21（原 14 + 7 清理测试：引用归零 pending / 宽限期恢复取消 / 再次归零重置 / 到期删除；多到期模型在线残留 YSM auth remove + 文件删除 + 合并一次 reload；离线残留延后到上线触发清理；删除失败保留 pending 重试；`auto_cleanup_enabled=false` / `keep_unreferenced_models=true` / `cleanup_on_server_stop=false|true` 开关行为；定时检查 / 进服 / 退出触发；`cleanup cancel` 固定 / 新引用循环 / 未知与非 pending 失败；原撤销 / rescan 测试适配为 pending 宽限）、`AdminCommandHandlerTest` 14（原 11 + cleanup status / run / cancel 权限与脱敏 / 空队列与关闭 / lookup 观察）、`PlatformRuntimeTest` 12（原 11 + presence / logout / observe / cleanup / stop / reload 委托） |
| 服务端产物 | `server-mod/build/libs/ysm-platform-server-mod-0.3.0.jar`（152,252 字节，reobf；`mods.toml` 版本 0.3.0） |
| 后端全量 `pytest` | **139 passed, 46 warnings**（Phase 3B 139 项基线；本轮后端仅更新登录页 / FastAPI 描述 / 静态注释过时阶段文案，无 API 逻辑变更 / 无新增后端源文件删除；实际执行见本轮验证） |
| 客户端模组 | `client-mod/` 零改动；强制重跑 `mc_gradle cleanTest` + `test` **51 passed + 1 skipped**、BUILD SUCCESSFUL；jar `client-mod/build/libs/ysm-client-0.2.0.jar` 未变 |
| JS 语法 | `node --check backend/app/static/app.js` 通过（bundled node） |
| 真实 Forge 1.20.1-47.3.0 正式 Installer 专服 + 实际 YSM 2.6.5 jar（Phase 3C 0.3.0 临时 ignored 目录，用后清理） | 模组加载日志 `ysm_platform_server v0.3.0 ... 查询/下载校验/自动 YSM 授权与合并刷新/宽限期自动清理`；旧 Phase 3B 默认配置自动补齐 Phase 3C 键 `auto_cleanup_enabled = true`、`cleanup_grace_days = 3.0`、`cleanup_check_interval_hours = 6.0`、`cleanup_on_server_stop = false`；预置真实平台模型（2,495,016 字节 `.ysm`，清单为 `pending_cleanup` 且已过宽限期、已知引用 0）后 RCON `/ysmplatform cleanup status` 显示自动清理配置、待清理模型=1、模型 #3 test、ysmId / 路径 `ysm-platform/platform-3.ysm`、已知引用=0、剩余宽限期=0秒、0 引用时间 / 到期时间；`/ysmplatform cleanup run` 触发真实清理日志 `平台管理模型自动清理成功 modelId=3 ysmId=ysm-platform/platform-3.ysm path=ysm-platform/platform-3.ysm knownRefs=0 zeroReferencedAt=... cleanupDueAt=... graceDays=3 fileExisted=true result=success` → `已请求 YSM 原生重载（ysm model reload）` → 真实 YSM `All models have been reloaded, use time: 669.016ms` 被 Log4j 捕获 → 清理报告 `success=true pendingChecked=1 cleanedModels=1 removedFiles=1 removedGrants=0 deferred=0 errors=0 reloadRequested=true message=YSM 模型已刷新`；随后 `/ysmplatform status` 显示 `ysm_platform_server 0.3.0`、YSM 已加载 `2.6.5-forge+mc1.20.1`、平台管理模型=0、待清理模型=0、重载进行中=false；`/ysmplatform cleanup status` 显示当前没有待清理模型；清单清除为 `models:{} players:{} knownAuthorizations:{}`，平台文件 `platform-3.ysm` 已删除，YSM `cache/server` 回到 **26** 个内置缓存；`/ysmplatform reload` 重读并包含新配置摘要；`/ysmplatform cleanup run` 的异步最终回复在 RCON 协议下未保留送达（服务端日志已完整记录报告），游戏内玩家聊天最终摘要仍需真实玩家确认；全程无 API Key |

### 26.5 顺带确认结果（不扩展范围）

- **旧 Paper/Spigot 残留**：`server-plugin/` 在本轮开始时已不存在（`Test-Path` false、`git ls-files server-plugin` 无输出、无 ignored 残留）；无需清理，不重写历史 / 不 force push。
- **`.ysm` `<free>` / `<hash>`**：全仓源码 grep `<free>` / `<hash>` / free_tag / hash_tag 无修改代码命中；本模组只读写平台模型文件字节与校验 YSGP 文件头 / 大小 / SHA-256，不解析 / 不修改 `<free>` / `<hash>` 标签，不重打包 `.ysm`。`client-mod/` 保持原逻辑未改。
- **登录页 / 平台描述过时文案**：`backend/app/static/index.html` 登录页 pill 由“阶段一 · 后端 + API + Web 后台”改为通用 `模型授权 · 正版验证 · Forge 服务端自动同步`；功能 04 `API Key 查询` 改为 `服务端自动同步` 说明；侧边栏状态小字改为通用 `在线 · Forge 1.20.1 服务端兼容`；FastAPI `create_app` 描述改为通用平台说明；`app.js` 顶部注释去掉阶段一。`index.html` 登录页页脚已是通用说明 `YES Model Platform · 模型授权 · 分发 · Forge 客户端同步`；后端测试 `test_dev_real_uuid_binding.py` 继续断言旧过时文案不存在。
- **`.gitignore` 核查**：实际 `git check-ignore -v` 验证 `backend/data/yes.db`、`backend/data/uploads/`、`backend/storage/`、`backend/.env`、`backend/.venv/`、`backend/.test_runs/`、`client-mod/.gradle/`、`client-mod/build/`、`server-mod/.gradle/`、`server-mod/build/`、`server-mod/run/` 均被忽略（`backend/.gitignore` 另有 `data/`、`storage/`、`.env`、`.venv/`、`.test_runs/` 规则）；`.env` / `*.env`、`*.db`、`*.ysm`、storage / uploads、secrets / key 证书等未跟踪；仓库无本机 JDK 绝对路径入库（`server-mod/gradle.properties` 仅说明用 JAVA_HOME 或仓库外用户级配置）；无临时 Token / 真实 Key 入库。

### 26.6 手动验收步骤（真实专服，模拟撤销授权 → 0 引用 → 宽限期 → 清理）

1. 使用真实 Forge 1.20.1-47.3.0 正式 Installer 专服 + `ysm-2.6.5-forge+mc1.20.1-release.jar` + `ysm-platform-server-mod-0.3.0.jar`；`server.properties` `online-mode=true`；后端含 Phase 3B `/api/server/*`；配置 `api_base_url` / `api_key` 并对真实测试玩家 A 授权一个 `.ysm` 模型（模型可私有）。启动后确认 `config/ysm_platform_server.toml` 包含 Phase 3C 四个新键，`/ysmplatform status` 显示版本 0.3.0 / YSM 2.6.5 / 自动清理开启 / 宽限期 3 天 / 检查间隔 6 小时。
2. **快速模拟宽限期**（避免等 3 天）：在专服 `config/ysm_platform_server.toml` 临时设 `cleanup_grace_days = 0.001`（≈86.4 秒；或 `0.000011574` ≈1 秒）、`cleanup_check_interval_hours = 0.0001`（360 毫秒，便于看定时触发；不需要定时也可设 6 并只靠 `cleanup run`），`/ysmplatform reload`。生产建议恢复默认 3 / 6。也可以保持默认 3 天，到期后手动 `/ysmplatform cleanup run`。
3. 正版玩家 A（已装 YSM 2.6.5 + 客户端模组）进服并成功同步该模型：日志 `平台管理模型已就绪` / `已自动授予...`；A 游戏内可选并看到模型；`/ysmplatform cleanup status` 此时应无待清理（或该模型非 pending）。在线 OP 收摘要。
4. 平台后台**立即撤销** A 对该模型的授权（或删除模型）。等待 `cache_seconds` 过期后让 A 重新进服，或执行 `/ysmplatform sync A` 强制刷新查询；日志应出现查询结果不再含该模型、`已撤销平台管理的 YSM 授权 player=A ...`，以及 `平台管理模型进入待清理 state=pending_cleanup modelId=<id> ... knownRefs=0 zeroReferencedAt=<时间> cleanupDueAt=<时间> graceDays=<配置>`；A 在 YSM 中不再能选择该模型。
5. 立即执行 `/ysmplatform cleanup status`：应显示该模型 `pending_cleanup`、`已知引用=0`、`剩余宽限期=<配置>`、路径 / ysmId 为 `ysm-platform/platform-<id>.ysm`。此时手动 `/ysmplatform cleanup run`：若宽限期未到，报告应 `cleanedModels=0`、`removedFiles=0`，文件仍存在（不立即删除）。
6. **宽限期内恢复引用（可选验证 cancel/恢复）**：在平台重新给 A 授权同一模型 → 等缓存过期后 A 重进或 `/ysmplatform sync A` → 日志 `引用恢复，已取消待清理`，`cleanup status` 待清理项消失，文件保留；或管理员 `/ysmplatform cleanup cancel <模型id>` 取消某模型待清理（固定直到未来新引用循环），`cleanup status` 不再显示，宽限期后也不会自动删除该固定模型。
7. **到期清理**：重新撤销授权并让 A 查询（或对已 pending 的模型等宽限期/短宽限配置到期）→ 等定时检查（若配置短间隔）或管理员 `/ysmplatform cleanup run` / 触发玩家进服退出检查。到期日志应出现（若 A 仍持有平台 YSM auth 残留）：在线时先真实 `ysm auth A remove "ysm-platform/platform-<id>.ysm"` 清理残留（若 A 已离线，日志 `result=deferred_offline_residual_auth`，文件保留待 A 上线 / 下次检查，不会假造离线目标）；随后 `平台管理模型自动清理成功 modelId=<id> ysmId=... path=ysm-platform/platform-<id>.ysm knownRefs=0 zeroReferencedAt=... cleanupDueAt=... graceDays=... fileExisted=true result=success`，一次 `ysm model reload`（真实 YSM 日志约 1 秒完成）被捕获，清理报告 `cleanedModels=1 removedFiles=1 ... errors=0 reloadRequested=true`；`cleanup status` 显示平台管理模型减 1 / 无待清理，`config/yes_steve_model/auth/ysm-platform/platform-<id>.ysm` 已删除，YSM `cache/server` 对应缓存移除；A 不再能选择该模型。
8. **保护范围验证**：在 `auth/`（例如 `auth/owner-manual.ysm`）与 `custom/` 放服主自己的模型文件，并用服主手动 `/ysm auth` 给玩家授权一个非平台模型；执行撤销 / 到期清理后确认这些文件与手动授权保持不变；`auth/ysm-platform/` 内未记录在清单的 owner 文件也保持不变；目标路径若被服主文件占用，平台同步拒绝覆盖且清理绝不删除。后端源文件、客户端本地文件同样不变。
9. **开关 / 失败降级验证**：`auto_cleanup_enabled=false` + reload → 即使到期执行 `cleanup run` / 定时 / 退出 / stop 也不删除（报告 `自动清理已关闭...`）；`keep_unreferenced_models=true` → 零引用模型不进入待清理并保留（报告保留说明）；`cleanup_on_server_stop=false` 停止不清理到期项，设为 `true` 且 `auto_cleanup_enabled=true` / keep=false 后在宽限期已到期时正常 `stop` 会执行已到期清理（不调用 YSM reload，下次启动扫描生效）；将平台管理目标替换为不可删除的非空目录 / 只读文件模拟删除失败 → 日志 `result=delete_failed`，清单仍 pending，修复后下一次 `cleanup run` / 定时重试成功；全程日志 / 命令 / 状态无 API Key。
10. 多到期模型可在一次 `cleanup run` 中验证仅合并触发一次 `/ysm model reload`（日志 `reloadRequested=true` 且 YSM 重载完成日志只出现一次）；离线玩家残留 auth 场景验证玩家重新上线（进服事件触发）后自动完成清理。

### 26.7 本轮改动文件与提交

- 服务端模组 `server-mod/` 版本 `0.3.0`：新增 `CleanupReport` / `CleanupStatus` / `PendingCleanupEntry`；`PlatformManifest`（已知引用 knownAuthorizations / knownReferencingPlayerUuids、downloadedAtMillis、cleanupState / zeroReferencedAt / due / canceledAt、观察更新 / 标记 pending / cancel / 旧清单迁移）；`ManifestStore`（旧清单字段检测迁移、JSON 解析备份）；`ModelSyncService`（引用观察、在线 presence / logout、定时任务、配置重载重排、到期清理状态机、残留 YSM auth remove、离线延后、失败重试、合并 reload、列出 / 取消待清理、onServerStopping、清理报告 / 日志）；`ModelSyncHandler` 默认扩展；`PlatformRuntime`（presence / logout / observe / cleanup / stop / reload 委托与摘要）；`AdminCommandHandler`（cleanup status / run / cancel、status 清理摘要、lookup 观察、版本 0.3.0）；`BrigadierCommands`（cleanup 子树）；`YsmPlatformServerMod`（版本 0.3.0、PlayerLoggedOutEvent）；`ServerSettings` / `SettingsStore` 四个新清理配置及默认值 / 注释 / 校验；版本 / User-Agent / 描述更新为 0.3.0；测试更新 + 扩展至 77 项（如上）。
- 后端：`backend/app/static/index.html`、`backend/app/main.py`、`backend/app/static/app.js` 仅过时阶段文案改通用说明，无 API / 数据 / 业务逻辑改动，无源文件删除。
- 文档：`README.md`（顶部状态 / 能力表 / 自动化结果 / 第 25 节历史说明 / 新增第 26 节）、`SPEC.md`、`PROGRESS.md`、`STAGE3_RESEARCH.md` 追加 Phase 3C 规则 / 限制 / 配置 / 命令 / 验收；`server-mod/README.md` 更新 0.3.0 清理手册与验收步骤。
- 提交信息：`stage3c: grace-period cleanup for unreferenced platform-managed server models`（本地提交，不 push）。

## 27. 部署适配：EdgeOne Pages 云函数 + Neon PostgreSQL + Cloudflare R2（2026-12-30，已完成，本地提交不 push）

### 27.1 改动摘要（全部为 backend/ 增量，保留阶段一/二/三）

- **EdgeOne Pages 云函数入口**
  - 新增唯一云函数入口 `cloud-functions/[[default]].py`（根级 catch-all）：这是全仓**唯一**包含平台入口扫描字面标记的源码文件；直接定义 ASGI `app` 并调用 `backend.app.main` 的共享装配函数 `configure_app(app)`，不重写任何业务路由。
  - `backend/app/main.py` 重构为 `configure_app(application, settings)` + `create_app(settings)`，不再包含 `app` 赋值为 FastAPI 构造的字面标记；本地 `create_app` 仍创建 FastAPI 并装配全部 routers、静态 `/admin`、`/authors/{id}` 与 `/api/health`，并保留模块级 `app = create_app()` 供 `uvicorn app.main:app`。
  - 仓库根新增 `main.py`（仅 `from backend.app.main import app`，无入口扫描标记）供本地 `uvicorn main:app --reload` 从仓库根启动。
  - 为什么入口放根级 `cloud-functions/[[default]].py` 而不是 `cloud-functions/api/[[default]].py`：本项目现有路由自带 `/api/*` 前缀并且还有 `/admin`、`/authors/*`；根级 catch-all 不剥离路径前缀，原路由可直接匹配。若放到 `api/` 子目录，平台会剥离 `/api` 前缀导致 `/api/health` 等不匹配。该入口与官方 Python FastAPI 模板同为 Framework/ASGI 模式，平台按源码中的 FastAPI 实例标记识别，不需要自己启动 uvicorn。
  - `cloud-functions/requirements.txt`：放在云函数根目录（`cloud-functions/`），显式锁定 EdgeOne Python 3.10 运行时可用的依赖：`fastapi==0.162.5`、`starlette==1.7.0`、`pydantic==2.14.4`、`pydantic-core==2.50.5`、`pydantic-settings==2.15.0`、`SQLAlchemy==2.0.59`、`psycopg==3.3.11` + `psycopg-binary==3.3.11`（同步驱动；无需 asyncpg）、`boto3==1.45.10` + `botocore==1.45.10`、`uvicorn==0.54.0`、`PyJWT`、`bcrypt`、`cryptography`、`httpx`、`python-multipart`、`python-dotenv` 及必要传递依赖（anyio/exceptiongroup/greenlet/opentelemetry-api/python-dateutil/six/s3transfer/urllib3 等）。与本地 `backend/requirements.txt`（Python 3.13 实测锁定）分开维护；`backend/requirements.txt` 增加 boto3/botocore 及传递依赖锁定。
  - `edgeone.json`：`outputDirectory` 指向仅含占位 `.gitkeep` 的 `public/`（避免把仓库源码/文档当静态站点发布；FastAPI 自己从打包进去的 `backend/app/static` 提供 `/admin/` 页面与资源）；`cloudFunctions.python.maxDuration=120`；`cloudFunctions.python.includeFiles` 显式包含 `backend/app/**`、`cloud-functions/backend/app/**` 与 `cloud-functions/vendor/**`；由于 EdgeOne Python 运行时只自动打包 `cloud-functions/` 内的辅助模块，仓库中同步维护 `cloud-functions/backend/app` 部署镜像（与 `backend/app` 完全一致，由 `scripts/sync_edgeone_backend.py` 同步、backend 测试校验一致性），内含全部后端源码与 `static/` 静态资源；入口兼容镜像位于函数根 / `cloud-functions/` 及被扁平为 `app/main.py` 的布局，并自动定位 `backend/app/static`。`cloud-functions/requirements.txt` 固定 `boto3==1.35.99` / `botocore==1.35.99`（直接依赖版本一致）与 `s3transfer==0.10.4`；`cloud-functions/vendor/botocore_extra/runtime_docs`（16 个运行时模块）与 `vendor/boto3_extra/runtime_docs`（13 个模块）是来自对应 1.35.99 wheel 的 docs 子包兜底副本，刻意不命名为 `docs` 以避免 EdgeOne 构建器裁剪 docs 目录；入口在任何 FastAPI / 后端 / boto3 导入之前先执行 `_ensure_optional_dependency_docs()`，在安装包缺少 `botocore.docs` / `boto3.docs` 时把 `runtime_docs` 临时复制到系统临时目录的 `<pkg>/docs` 并预加载对应包、扩展模块搜索路径（进程退出清理），并打印 `[edgeone-bootstrap]` 启动诊断日志；同时 `backend/app/services/object_storage.py` 改为懒加载 boto3/botocore，即使依赖异常缺少 docs，`/api/health` 仍可加载，仅 R2 操作时报明确 `StorageError`。`/admin/` 静态后台：`scripts/sync_edgeone_backend.py` 额外把 `backend/app/static` 的 `index.html` / `app.js` / `styles.css` / `cover-placeholder.svg` 压缩编码为纯 Python 辅助模块 `cloud-functions/vendor/edgeone_static_bundle.py`；入口 `_ensure_static_dir()` 会校验这些文件是否真实存在，若 Cloud Function 构建产物未带入非 `.py` 静态文件，则在冷启动时解码到系统临时目录并作为 `STATIC_DIR` 供 FastAPI `StaticFiles` 挂载（启动日志 `static_dir_source=python_bundle` / `static_bundle_found=true ... materialized=true files=4`）；`GET /admin` 显式 307 相对跳转到 `/admin/`（避免云函数/反代下自动生成错误绝对主机地址），`/admin/`、`/admin/index.html` 与 JS/CSS/SVG 均由挂载提供。
  - 云函数自身不需要 uvicorn；`uvicorn` 仅作为本地 / 显式清单依赖保留。
- **数据库：SQLite 本地回退 / Neon PostgreSQL**
  - `Settings.database_url` 读取环境变量 `DATABASE_URL`；未设置或空字符串时回退 `backend/data/yes.db` 的 SQLite（`DEFAULT_DATABASE_URL`，相对 `sqlite:///./data/yes.db` 也会锚定到 `backend/`，保证从仓库根 `uvicorn main:app` 与 backend 目录内启动指向同一数据库文件）。
  - `normalize_database_url(raw)` 自动转换 PostgreSQL URL：`postgres://...`、`postgresql://...`、`postgresql+psycopg://...`、`postgresql+asyncpg://...` 等统一规范为 `postgresql+psycopg://...`（保留账号、密码转义与 `sslmode` / `channel_binding` 等查询参数）；项目使用同步 SQLAlchemy 引擎 + psycopg 3，应用运行时使用 Neon **pooled** 连接串（主机通常含 `-pooler`）。
  - `Settings.migration_database_url` 优先读取 `DATABASE_URL_UNPOOLED`（Neon **Direct** 非 pooled 连接串），未设置时回退 `DATABASE_URL`。迁移入口：`python -m app.cli migrate-db` 或 `backend/scripts/migrate_db.py`；执行 `init_database`（`Base.metadata.create_all` + 幂等就地列/索引/版本快照升级），使用 `build_engine(settings, migration=True)` 的 `NullPool` 一次性连接，结束后释放；只打印 `dialect=postgresql` 与迁移来源（unpooled/direct 或 DATABASE_URL 回退），绝不打印连接串 / 账号 / 密码。
  - 应用运行时 `build_engine` 对 PostgreSQL：`pool_pre_ping=True`，默认 `pool_size=2`、`max_overflow=3`、`pool_recycle=300s`、`pool_timeout=10s`、`connect_timeout=10s`、`application_name=yes-platform`，小连接池适配 Serverless 多实例（可经环境变量覆盖）；SQLite 保持原 `check_same_thread=False` 与 `PRAGMA foreign_keys=ON`。Neon pooled 连接串只用于应用运行时；**应用启动不再在 PostgreSQL / Neon 上执行 DDL**（仅 `SELECT 1` 检查连通性），线上首次部署 / 升级必须先运行上面的迁移命令（可重复执行）。SQLite 本地仍自动建表 / 就地升级，现有本地 SQLite 数据可直接运行。
- **对象存储抽象：本地 storage / Cloudflare R2**
  - 新增 `backend/app/services/object_storage.py` 定义 `StorageBackend` 抽象与两个实现：
    - `LocalObjectStorage`（默认）：沿用既有本地 `storage_root`（数据库 `system_settings.storage_root`，默认 `./storage`）、原子 `.part → rename` 落盘、`resolve_stored_file` / `remove_stored_file`、旧版 `UPLOAD_DIR` 兼容、安全路径校验与存储迁移流程不变；本地测试 / 后台 storage_root 功能完全保留。
    - `R2ObjectStorage`：四个环境变量 `R2_ENDPOINT`、`R2_ACCESS_KEY_ID`、`R2_SECRET_ACCESS_KEY`、`R2_BUCKET` 全部非空时启用；boto3 `client("s3", endpoint_url=settings.r2_endpoint, region_name="auto", aws_access_key_id=..., aws_secret_access_key=..., config=Config(signature_version="s3v4", connect_timeout=5, read_timeout=30, retries=...))`。服务端直接读取环境变量，不把任何密钥写入代码 / 数据库 / 响应 / 日志。
  - R2 上传：模型（`.ysm`）与封面（jpg/jpeg/png/webp）经 `UploadFile` 分块读取（1MiB chunk）到内存/临时 spool（仅校验用，`SpooledTemporaryFile` 超过 1MiB 落临时文件，上传结束立即关闭；不作为持久存储），同时计算 SHA-256 / 大小 / 文件头，校验 YSGP v1/v2/v3 或封面文件头/扩展名后调用 `client.upload_fileobj(spool, bucket, key, ExtraArgs={"ContentType": ...})` **流式上传**到私有桶；存储对象 key 固定为平台管理 key：模型 `models/<uuid>.ysm`、封面 `covers/<uuid>.<ext>`，数据库 `Model.local_path` / `ModelVersion.local_path` / `Model.cover_image_path` 只保存这个相对 key（不保存 R2 URL、不保存绝对路径）。上传校验失败 / 超限 / 空文件 / 数据库保存失败清理规则沿用本地语义（失败对象 `delete_object` 清理）。
  - R2 下载（私有桶，绝不设公开读）：普通网页下载 `/api/models/{id}/download`、旧版本 `/api/models/{id}/versions/{vid}/download`、客户端受控下载 `/api/client/models/{id}/download`、封面 `/api/models/{id}/cover` 在后端完成原有鉴权 / 生命周期校验后返回 **307 到短时 presigned GET URL**（`generate_presigned_url("get_object", Params={"Bucket": bucket, "Key": key}, ExpiresIn=R2_PRESIGN_TTL_SECONDS 默认 300 秒，范围 30..3600)`）；client-mod 已支持跟随 307 并在跨域重定向时剥离令牌 / UUID 头（不会把凭据发给 R2）；外链模型仍 307 到原始下载 URL，行为不变。
  - **Forge 服务端模组兼容**：`/api/server/models/{id}/download` 的平台 HTTP 客户端配置为不跟随重定向，因此 R2 模式下该接口不使用 307，而由后端调用 `get_object` 读取私有对象并通过 `StreamingResponse` **受控代理流**返回 200 原始字节，保留 `Content-Type: application/octet-stream`、`Content-Length`、`Content-Disposition: attachment; filename="platform-<id>.ysm"`、`Cache-Control: no-store`、`X-Content-SHA256: <原始 sha256>`；现有 API Key + 目标 UUID 有效授权双重校验、lookup 契约、客户端令牌 / UUID 校验逻辑完全不变。外部链接模型 lookup 仍返回原始 URL 且 `requires_api_key=false`。
  - 删除 / 版本保留 / 生命周期清理：`models` 上传失败回滚、删除封面、替换旧封面、`apply_version_retention` 旧版本清理、`run_cleanup` 删除 / 清理（后台 / 管理员手动）与 `rescan` 清理全部通过 `StorageBackend.delete`；R2 只允许删除平台管理前缀 `models/`、`covers/` 下的合法两段 key，拒绝 `..`、绝对路径、旧版裸文件名 / 清单外 key；不会触碰服主手动文件、外链原始对象、客户端本地文件或后端源文件。`storage_migration` 本地迁移逻辑保留用于本地模式，R2 模式下后台设置接口拒绝修改 / 迁移本地 `storage_root`（409），后台存储卡片只读显示 `r2://<bucket>` 与说明。
  - 部分 R2 配置：四个变量任一已设置但不全时 `r2_partial=True`，应用启动 lifespan 直接抛出明确配置错误（不静默回退本地磁盘）；四个全部留空时本地回退（默认开发 / 测试 / 现有测试）。R2 模式启动不调用 `ensure_storage_layout`、不创建 / 不探测本地 storage 目录，线上不依赖本地持久磁盘与 SQLite；`R2_PRESIGN_TTL_SECONDS` 可调签 URL 有效期。
- **CORS / Serverless 参数**
  - 新增 `CORS_ALLOW_ORIGINS`（逗号分隔前端 Origin，可带末尾 `/` 自动去除）；留空 = 不添加 CORS 中间件（推荐 EdgeOne 同域部署，前端 `/admin/` 与 API 都由同一云函数提供，无需 CORS）。配置后启用 `CORSMiddleware`：`allow_origins=白名单`、`allow_credentials=False`（使用 Authorization / X-API-Key / X-Minecraft-UUID 头，不依赖 Cookie）、允许 GET/POST/PUT/PATCH/DELETE/OPTIONS、允许 `Authorization`、`Content-Type`、`X-Minecraft-UUID`、`X-API-Key`、`Accept`、`Origin`，暴露 `X-Content-SHA256`、`Content-Disposition`；非白名单 Origin 不返回允许头。
  - 连接 / 超时：PostgreSQL connect_timeout 10s、pool_timeout 10s、pool_recycle 300s、boto3 connect_timeout 5s / read_timeout 30s / 2 次重试；`edgeone.json` `maxDuration=120` 适配上传/下载 / 代理流的函数最大时长；现有 `LOOKUP` / `REMOTE_HASH_TIMEOUT_SECONDS` / `CLEANUP_INTERVAL_SECONDS` 等参数不变。**EdgeOne 限制提示**：平台单次请求体默认上限约 6MB（平台硬限制），而项目后台默认模型上传上限为 20MB / 封面 5MB；经现有 `/api/models/upload` 流式转存 R2 的模型大于 6MB 时可能在到达函数前被 EdgeOne 拒绝，线上请将后台 `max_model_upload_bytes` / `MAX_UPLOAD_BYTES` 调到 ≤ 约 5–6MB 的模型做验证，或后续采用 R2 直传（服务端预签名 PUT + 校验登记）方案；外链模型不经过函数上传、不受此限制。大文件下载由预签名 URL 直连 R2（普通网页 / 客户端）；服务端模组代理流受函数 120s 超时限制，超大模型建议关注。

### 27.2 环境变量清单（密钥只存 EdgeOne 环境变量 / 本地 `backend/.env` 或进程环境，绝不提交）

| 变量 | 本地开发默认 / 行为 | 线上 EdgeOne 配置 | 说明 |
| --- | --- | --- | --- |
| `DATABASE_URL` | 未设置 / 空 → `sqlite:///backend/data/yes.db` | Neon **pooled** 连接串（`postgresql://...-pooler...` 或 `postgres://...`） | 自动规范为 `postgresql+psycopg://`；线上勿用 SQLite；密码放 EdgeOne 环境变量 |
| `DATABASE_URL_UNPOOLED` | 可不设 | Neon **Direct** 非 pooled 连接串（运行迁移的机器 / CI 环境变量，不必注入前端；本地执行迁移时设置） | 仅 `migrate-db` / `scripts/migrate_db.py` 使用，未设置回退 `DATABASE_URL` |
| `DATABASE_POOL_SIZE` / `DATABASE_MAX_OVERFLOW` | 2 / 3 | 建议 1–2 / 1–2（按并发实例数调整） | 应用 PG 连接池；Neon pooled 保持短连接 |
| `DATABASE_POOL_RECYCLE_SECONDS` / `DATABASE_POOL_TIMEOUT_SECONDS` / `DATABASE_CONNECT_TIMEOUT_SECONDS` | 300 / 10 / 10 | 默认即可 | 回收 / 获取 / 连接超时；`pool_pre_ping=True` 固定启用 |
| `R2_ENDPOINT` | 留空 → 本地 storage | `https://<account-id>.r2.cloudflarestorage.com` | R2 API endpoint；四个 R2 变量齐全才启用 |
| `R2_ACCESS_KEY_ID` | 留空 | R2 API Token 的 Access Key ID（建议仅该桶 Object Read & Write） | 只存服务端环境变量 |
| `R2_SECRET_ACCESS_KEY` | 留空 | R2 API Token 的 Secret Access Key | 只存服务端环境变量，不打印 |
| `R2_BUCKET` | 留空 | 私有桶名（不要开启 Public Access / 不要公开读） | R2 只存平台管理的 models/ covers/ 对象 |
| `R2_PRESIGN_TTL_SECONDS` | 300（可选） | 300（可选，30..3600） | 预签名 GET 有效期 |
| `CORS_ALLOW_ORIGINS` | 留空（同源） | 同域部署留空；前端独立域名时逗号分隔白名单 | 如 `https://app.example.com,https://admin.example.com` |
| `SECRET_KEY` | 未设置时当前进程随机临时密钥 | **必须**设置随机长密钥（EdgeOne 环境变量） | 用于 JWT 与 Microsoft Client Secret 加密；更换后旧 JWT 失效且需重填 OAuth Secret |
| `JWT_ALGORITHM` / `ACCESS_TOKEN_EXPIRE_DAYS` / `BCRYPT_ROUNDS` | HS256 / 7 / 12 | 默认即可（`BCRYPT_ROUNDS` 线上可保持默认） | 认证参数 |
| `DEV_TEST_LOGIN_ENABLED` / `SEED_TEST_ACCOUNTS` | 本地可临时开；默认 false | **必须 false** | 生产禁止开发测试登录 / 测试种子账号 |
| `BOOTSTRAP_ADMIN_MINECRAFT_UUID` | 可选 | 生产可设首个管理员正版 UUID（也可后台指定） | 首次 Microsoft OAuth 登录自动管理员 |
| `MAX_UPLOAD_BYTES` / `MAX_COVER_UPLOAD_BYTES` | 默认 20MiB / 5MiB（后台可覆盖） | 可调；受 EdgeOne 请求体约 6MB 限制，当前流式上传模型请 ≤ 约 5–6MB | 外链哈希也受模型上限约束 |
| `REMOTE_HASH_ENABLED` / `REMOTE_HASH_TIMEOUT_SECONDS` | true / 30 | 默认；serverless 可适当调低超时 | 登记外链时是否后端拉取计算 SHA-256 |
| `CLEANUP_INTERVAL_SECONDS` / `CLEANUP_BACKGROUND_ENABLED` | 300 / true | 可设 false 或依赖管理员手动清理；EdgeOne Serverless 后台循环只随实例存活、默认 300s 超过 maxDuration 120s，不可依赖（见 27.10） | 模型 / 授权生命周期清理 |
| `MICROSOFT_*` OAuth 配置 | 管理后台数据库 `system_settings` | 管理后台填写，不提交环境变量 | 不是本部署新增环境变量；重定向 URI 指向线上域名 `/api/auth/microsoft/callback` |
| `AVATAR_*`、`APP_NAME`、`LOG_LEVEL` | 既有默认 | 可选 | 保持原功能 |

### 27.3 EdgeOne Pages 部署步骤（GitHub push 自动构建部署）

1. 确认 GitHub 仓库为当前项目根目录（包含 `cloud-functions/[[default]].py`、`cloud-functions/requirements.txt`、`edgeone.json`、`backend/app/`、`public/`、根 `main.py`）；本地提交由开发者完成（本轮不 push）。
2. 在 EdgeOne Pages 控制台新建项目 → 导入 GitHub 仓库 → 选择部署根目录（仓库根）与生产分支；无需填写自定义构建脚本（使用平台 `edgeone pages build` 自动识别 `cloud-functions` Python 功能；若控制台要求输出目录，使用 `public` / `edgeone.json` 已指定；`cloudFunctions.python.maxDuration` 已设 120，计划需支持 Python 3.10 Runtime 与 120s 函数时长）。
3. 配置 Production 环境变量：至少 `DATABASE_URL`（Neon pooled）、`R2_ENDPOINT`、`R2_ACCESS_KEY_ID`、`R2_SECRET_ACCESS_KEY`、`R2_BUCKET`、`SECRET_KEY`；生产保持 `DEV_TEST_LOGIN_ENABLED=false`、`SEED_TEST_ACCOUNTS=false`；如前端独立域名设置 `CORS_ALLOW_ORIGINS`。环境变量只保存在 EdgeOne 控制台，不在仓库 / 前端暴露 R2 密钥 / 数据库密码 / JWT 密钥。
4. **先执行 Neon 迁移再让线上接流量**：在本地已安装依赖的 `backend/` 目录设置 Neon Direct 连接串并运行迁移（见 27.4），确认输出“数据库迁移完成（dialect=postgresql...）”且无密码回显；之后在 EdgeOne 触发部署或重新部署。应用启动只通过 pooled 做 `SELECT 1`，不会自动建表。
5. 绑定测试域名 / 正式域名，访问 `https://<你的域名>/admin/` 登录页；确认 `/api/health` 返回 `{"status":"ok","service":"yes-platform-backend","version":"0.1.0"}`；生产配置好 Microsoft OAuth（Azure 重定向 URI 为 `https://<你的域名>/api/auth/microsoft/callback`）并登录管理员；按 27.6 验收。
6. 后续升级：GitHub push → EdgeOne 自动构建部署；若 ORM 表 / 列有变化，先运行迁移再部署。Git 仓库不得提交 `.env`、`*.db`、`storage/`、`uploads/`、Neon / R2 凭据；`.gitignore` 已覆盖。

### 27.4 Neon PostgreSQL 配置与迁移命令

1. 在 Neon 控制台创建项目 / 数据库，复制 **Pooled connection string**（主机通常带 `-pooler`，形如 `postgresql://<user>:<password>@<host>-pooler.<region>.aws.neon.tech/<db>?sslmode=require`）作为 EdgeOne `DATABASE_URL`；复制 **Direct connection string**（不带 `-pooler`）仅在迁移环境作为 `DATABASE_URL_UNPOOLED`（也可临时使用 `DATABASE_URL` 的 direct 串执行迁移）。
2. 在本地 `backend/` 安装依赖（本地 Python 3.13 用 `backend\requirements.txt` / `.venv`；或任意 Python 3.10+ 环境 `pip install -r backend/requirements.txt`；仅迁移可只装 SQLAlchemy + psycopg-binary）。
3. 运行迁移（PowerShell 示例，尖括号替换为真实值，不要把真实命令 / 密码提交）：

```powershell
cd backend
$env:DATABASE_URL_UNPOOLED = "postgresql://<user>:<password>@<direct-host>/<database>?sslmode=require"
.\.venv\Scripts\python.exe scripts\migrate_db.py
# 等价： python -m app.cli migrate-db
```

Linux / macOS / CI：

```bash
cd backend
DATABASE_URL_UNPOOLED="postgresql://<user>:<password>@<direct-host>/<database>?sslmode=require" \
  python scripts/migrate_db.py
```

4. 迁移行为：`init_database` 幂等建表（`users` / `models` / `model_versions` / `authorizations` / `api_keys` / `client_tokens` / `system_settings` / 通知等全部 ORM 表）并就地补齐旧列 / 索引 / 当前版本快照；使用 `NullPool` 一次性直连；不会写入测试数据 / 不会打印连接串 / 不删除已有数据。首次建表后可重复执行；表结构缺失时应用接口会报数据库错误，请先重跑迁移。
5. 迁移完成后验证（本地任意 PostgreSQL 客户端或管理接口）：用户登录 / 市场 / 授权 / 客户端令牌读写正常；Neon 控制台可见数据持久化；应用运行时日志 `db=postgresql`，连接池使用 pooled 主机。

### 27.5 Cloudflare R2 配置

1. Cloudflare 控制台创建 R2 私有桶（如 `yes-platform-models`）；**不要**开启 Public Access / 不要把 R2 自定义公开域名直接暴露桶；桶仅通过服务端 boto3 凭据访问，下载 URL 是后端鉴权后生成的短时预签名 URL。
2. 创建 R2 API Token（Object Read & Write，限定该桶），记录 Access Key ID / Secret Access Key 与账户 R2 S3 endpoint（`https://<account-id>.r2.cloudflarestorage.com`）；写入 EdgeOne 环境变量 `R2_ENDPOINT`、`R2_ACCESS_KEY_ID`、`R2_SECRET_ACCESS_KEY`、`R2_BUCKET`（可选 `R2_PRESIGN_TTL_SECONDS`）。
3. **R2 CORS（浏览器使用预签名 URL 时需要）**：网页前端 `apiBlob` 用 fetch + Bearer 获取下载，307 跨域跳到 R2 私有预签名 URL 时需要 R2 桶允许平台前端 / 同域源站的 GET/HEAD 跨域请求；在 R2 桶 Settings → CORS Policy 添加（将域名替换为你的实际站点的 scheme+host+port，不要用 `*` 对所有人开放）：

```json
[
  {
    "AllowedOrigins": ["https://<your-edgeone-domain>"],
    "AllowedMethods": ["GET", "HEAD"],
    "AllowedHeaders": ["Range"],
    "ExposeHeaders": ["Content-Length", "Content-Range", "Content-Disposition"],
    "MaxAgeSeconds": 3600
  }
]
```

   （若前端与后端不同域，再把前端 Origin 一并加入 `AllowedOrigins`；`CORS_ALLOW_ORIGINS` 同时需包含前端 Origin。Forge 客户端 / 服务端模组是原生 HTTP 客户端，不受浏览器 CORS 限制；普通浏览器直接新窗口下载也可能不需要 CORS，但 web `apiBlob` fetch 需要。）
4. 本地开发保持 `R2_ENDPOINT` / `R2_ACCESS_KEY_ID` / `R2_SECRET_ACCESS_KEY` / `R2_BUCKET` 全部为空 → 使用本地 `backend/storage/`；不要为了本地测试把真实生产凭据写进仓库 `.env`（本地 `.env` 已被忽略，仍建议用临时测试桶 / 测试 Token）。线上四项齐全才启用 R2；缺失任一项启动直接报 `R2 存储配置不完整`，不静默回退本地磁盘。
5. 验证：上传一个合法 `.ysm` 模型与封面 → 后台存储设置显示 `r2://<bucket>`（只读）；R2 控制台 Objects 出现 `models/<uuid>.ysm`、`covers/<uuid>.<ext>`；数据库 `models.local_path` / `cover_image_path` 保存对应相对 key（无 R2 URL / 密钥）；网页 / 客户端下载端点 307 到带 `X-Amz-Signature` 的短期 URL 并能取回字节；Forge 服务端模组 `/api/server/models/{id}/download` 返回 HTTP 200 原始字节与正确 `X-Content-SHA256`；删除模型 / 封面 / 旧版本 / 生命周期清理后 R2 对应对象消失；外链模型仍保存原始 URL 且未上传 R2；R2 桶未开启公开访问（不带签名的对象 URL 应被拒绝）。

### 27.6 本地开发与线上差异

| 项目 | 本地开发（默认） | 线上 EdgeOne |
| --- | --- | --- |
| 启动 | 仓库根 `uvicorn main:app --reload`（SQLite + 本地 storage）；或 `cd backend && uvicorn app.main:app --reload`；或 `edgeone pages dev`（读 `cloud-functions` 入口 + `requirements.txt`） | 平台自动承载 `cloud-functions/[[default]].py` ASGI `app`；GitHub push 自动构建部署；不自己起 uvicorn |
| 数据库 | `DATABASE_URL` 未设置 → SQLite `backend/data/yes.db`（启动自动 init_database，现有数据保留） | `DATABASE_URL` = Neon pooled；表结构由 `DATABASE_URL_UNPOOLED` Direct 运行 `python -m app.cli migrate-db` / `scripts/migrate_db.py` 建立；应用启动不 DDL |
| 文件 | 本地 `backend/storage/`（后台 storage_root 可配置 / 迁移；旧 UPLOAD_DIR 兼容）；`.ysm` 落本地磁盘 | 无本地持久存储依赖；R2 私有桶存 `models/` `covers/`；不要求 / 不创建本地 storage；R2_* 全部来自 EdgeOne 环境变量 |
| 下载 | 后端 `FileResponse` 直接 200 字节（外链 307） | 普通网页 / 旧版本 / 封面 / 客户端端 307 短时预签名 R2 URL；Forge 服务端模组受控下载后端代理流 200 原始字节（兼容不跟随重定向） |
| 上传 | 本地 .part 临时文件校验后原子 rename | 分块流式暂存校验后 `upload_fileobj` 到 R2 私有桶，数据库存对象 key；受 EdgeOne 单次请求体约 6MB 上限约束（见 27.1 提示） |
| 配置 | `backend/.env`（不提交）+ 进程环境变量；`DEV_TEST_LOGIN_ENABLED=true` 可本地测试 | 密钥 / 连接串只存 EdgeOne 环境变量；生产 `DEV_TEST_LOGIN_ENABLED=false`、`SEED_TEST_ACCOUNTS=false`；同域无需 CORS，跨域设 `CORS_ALLOW_ORIGINS` |
| 外链 / 客户端 / 服务端模组 / 清理 | 全部保留原逻辑与原测试 | 全部接口契约、客户端令牌 / UUID 校验、`/api/server/lookup` / 下载契约、YSM 服务端模组逻辑不变；外链仍只存 URL；不修改 `.ysm` 标签 |

### 27.7 测试与构建结果（本轮实际运行）

- 后端全量（SQLite 回退默认模式）：`backend\.venv\Scripts\python.exe -m pytest -q` → **148 passed, 46 warnings**（原 139 项全部保留通过；新增 `backend/tests/test_deployment_adaptation.py` **9 passed**：DATABASE_URL 切换 / SQLite 回退 / Neon URL 自动规范化与 unpooled 迁移回退；Neon PG 连接池参数 `pool_pre_ping`/小池/回收与迁移 NullPool；`migrate-db` CLI 用 unpooled 建表且不打印路径 / 密码；R2 模式通过 Fake R2/S3 mock 完成模型上传 / 封面流式上传 / 真实校验拒绝非法上传 / HEAD+预签名生成；网页下载 307 预签名、封面 307、旧版本路由、客户端令牌下载 307 且错误 UUID 403、服务端 API Key lookup + 受控下载 200 原始字节且 `X-Content-SHA256` 一致、删除封面 / 删除模型清理 R2 对象；真实 boto3 离线生成预签名 URL 含 `X-Amz-Signature`/`X-Amz-Expires` 且不泄露 secret、拒绝越界 key / 旧版裸文件名；R2 部分配置启动失败；本地 storage 回退上传 / 200 字节下载；CORS 白名单与默认关闭；全仓唯一 FastAPI 入口、`cloud-functions/requirements.txt` 依赖与 `edgeone.json` 配置、入口 app 暴露完整现有路由且与根 `main` 一致）。
- `node --check backend/app/static/app.js` 通过（新增 R2 只读存储卡片）。
- `cloud-functions/requirements.txt` 版本已按 EdgeOne Python 3.10 的 PyPI `Requires-Python` / cp310 wheel 元数据逐个核对（现有本地 backend 锁定版本中 FastAPI/Starlette/SQLAlchemy/uvicorn/pydantic-settings/python-multipart 的新版本要求 Python ≥3.11，故云函数单独锁定 3.10 可用版本：FastAPI 0.162.5、Starlette 1.7.0、SQLAlchemy 2.0.59、uvicorn 0.54.0、pydantic-settings 2.15.0、python-multipart 0.0.32 等）。
- `client-mod/`、`server-mod/` 本轮未改动（保留 Phase3B/3C 已提交代码、jar 与既有测试基线）；后端 139 项旧测试（含阶段三服务端 lookup / 受控下载 / 客户端令牌 / OAuth / 存储迁移）全部在 148 中通过。
- **本机未执行**：`edgeone pages dev` / 真实 EdgeOne 部署构建（本机未安装 EdgeOne CLI / 未登录控制台）、真实 Neon PostgreSQL 连接读写（无 Neon 项目凭据）、真实 Cloudflare R2 桶上传下载（无 R2 凭据；用 mock + 离线预签名生成测试）、真实浏览器跨域预签名 fetch；这些需按下节手动验收。

### 27.8 部署后需要你手动验证的步骤

1. 将本地提交推送到 GitHub（本轮不 push）；EdgeOne Pages 导入仓库，配置 27.2 环境变量，先执行 27.4 Neon 迁移；触发部署并查看构建日志：应识别 `cloud-functions/[[default]].py` 为 Python 云函数入口（仅一个入口，无 `/server` 等额外脏路由），依赖按 `cloud-functions/requirements.txt` Python 3.10 集合安装成功，`/api/health` 200。
2. 网页可访问：`https://<域名>/admin/` 登录页正常加载 CSS/JS（由后端 `/admin` 静态资源提供，无 404）；配置 Microsoft OAuth 或临时测试环境 dev login 完成登录；作者 / 管理员 / 玩家页面、公开市场 `/api/market/models`、模型详情、授权 / 撤销、通知与既有接口正常。
3. Neon：登录后创建 / 修改数据（上传模型、授权玩家、创建客户端令牌），刷新页面 / 触发新冷启动后数据仍在；Neon 控制台可查表；日志显示 `db=postgresql`；错误密码不会被日志 / 响应回显；停止或重启函数后数据不丢（不再使用 SQLite）。可用 `migrate-db` 再跑一次确认幂等。
4. R2：上传一个合法 `.ysm`（建议先 <5MB 以避开 EdgeOne 6MB 请求体上限）与 PNG 封面；确认 R2 桶出现 `models/<uuid>.ysm` / `covers/<uuid>.png` 且桶无公开访问；网页 / 客户端下载能通过 307 预签名 URL 获取完整字节且 sha256 一致；客户端模组登录 / 同步授权模型成功（验证客户端令牌 / UUID 校验）；删除封面 / 删除模型并执行清理后 R2 对象被删除；登记一个外链模型并下载，确认返回原始外链 URL、未写入 R2。
5. Forge 服务端模组（`server-mod` 0.3.0）：配置 `api_base_url` 指向线上域名、`api_key`；正版专服玩家进服触发 `/api/server/lookup/{uuid}` 并下载 `/api/server/models/{id}/download` 成功（后端代理流 200 原始字节，不能是 307/空文件），真实 YSM 自动下载 / 授权 / reload / 宽限期清理流程与 Phase3C 验收项不变；确认未泄漏 API Key。
6. 安全 / 边界：未授权 UUID / 错误 API Key / 错误客户端令牌 / 跨域非白名单 Origin 被拒绝；检查 EdgeOne 环境变量中只存在服务端密钥、仓库 Git 中没有 `.env` / `.db` / `storage/` / 上传模型 / 真实凭据；后台存储设置显示 `r2://<bucket>` 只读且不能切换本地 `storage_root`；清理 `.env` 等本地敏感文件不进提交。
7. 若需要上传 >6MB 模型：当前经 `POST /api/models/upload` 的流式转存会受 EdgeOne 单请求 6MB 平台限制，先将后台 `max_model_upload_bytes` 调到 ≤ 约 5MB 验证，或后续规划 R2 直传（预签名 PUT + 校验登记）方案；下载大模型已走预签名直连 R2，Forge 服务端模组代理下载注意函数 120s maxDuration 与网络速度。

### 27.9 本轮改动文件（提交信息见最终汇报）

- 入口 / 部署配置：新增 `cloud-functions/[[default]].py`、`cloud-functions/requirements.txt`、`edgeone.json`、`public/.gitkeep`、根 `main.py`；更新 `backend/requirements.txt`、`backend/.env.example`。
- 后端：`app/config.py`（DATABASE_URL / UNPOOLED / pool / R2 / CORS 配置与规范化）、`app/database.py`（psycopg URL / Neon 池 / NullPool 迁移）、`app/main.py`（configure_app / app_lifespan / R2 启动跳过本地目录 / PG 不自动 DDL / CORS）、`app/schemas.py` 未变字段兼容、`app/routers/models.py` / `client.py` / `server.py` / `admin.py`（对象存储上传 / 下载 / 删除 / 管理设置）、`app/services/storage.py`（共享 YSGP 文件头校验）、`app/services/object_storage.py`（新增 StorageBackend / LocalObjectStorage / R2ObjectStorage）、`app/services/lifecycle.py` / `model_versions.py`（存储抽象删除）、`app/cli.py`（migrate-db）、`scripts/migrate_db.py`（新增）、`app/static/app.js`（R2 只读存储卡片）；新增 `tests/test_deployment_adaptation.py` 9 项。
- 文档：`README.md` 顶部状态 + 本节第 27 节、`PROGRESS.md` 顶部部署适配条目。
- 不提交任何 `.env` / 连接串 / 密钥 / 数据库 / 上传文件；`client-mod/` / `server-mod/` 未改。

### 27.10 EdgeOne 无原生定时触发时「7 天待删除队列 / 通知」的实际到期机制

- **当前配置事实**：`edgeone.json` 只有 `outputDirectory`、`cloudFunctions.python.maxDuration`、`cloudFunctions.python.includeFiles`，**没有 `schedules` 或任何平台定时触发器配置**；本项目没有实现 EdgeOne 原生 schedule，也没有外部定时任务代码。
- **`run_cleanup()` 的全部调用入口只有两个**：
  1. `backend/app/main.py` 的 lifespan 后台任务 `_cleanup_loop`：应用实例启动后先 `asyncio.sleep(CLEANUP_INTERVAL_SECONDS)`（默认 300 秒），再在线程池调用 `run_cleanup()`，之后循环；受 `CLEANUP_BACKGROUND_ENABLED`（默认 `true`）控制。该 asyncio 任务只在当前函数进程存活且未被冻结时推进；EdgeOne Serverless 按请求执行、单次函数 `maxDuration=120s`，默认 300 秒间隔在单次调用内到不了，请求结束后实例也可能被冻结 / 回收，因此**在 EdgeOne 上不能依赖这个循环保证到期清理**（调小间隔也只在该实例持续存活期间有效，仍不是平台级定时任务）。
  2. 管理员手动接口 `POST /api/admin/cleanup/run`：后台 `/admin/` 的「删除 / 撤销队列」页「立即执行到期清理（物理删除）」按钮触发；要求管理员登录，并提交强确认请求体（`confirm=true`、`acknowledge_immediate=true`、`confirm_text` 为 `清理` / `立即清理` / `cleanup`）。这是当前 EdgeOne 上可靠推进到期状态 / 通知 / 文件清理的实际方式。
- **惰性检查只做“访问拒绝”，不会推进到期状态**：`authorization_is_effective()` 与 `model_is_downloadable()` 在查询 / 客户端同步 / 下载等读取路径比较 `revoke_after` / `delete_after` 与当前时间；已到期的 `pending_revoke` 授权 / `pending_delete` 模型会立即对这些接口表现为不可用（不再出现在可用授权列表、不能下载等）。但读取时**不会**把数据库状态改成 `revoked` / `deleted` / `purged`、不会发送到期通知、不会删除模型 / 封面 / 旧版本文件、不会执行版本保留清理。`GET /api/admin/queues` 仅按当前状态查询并显示 `execute_after` / `purge_after` / 历史，同样不调用 `run_cleanup()`。
- **通知实际何时产生**：进入 7 天缓冲时，`request_model_delete` / `request_authorization_revoke` 会立即发“将在 7 天后删除 / 撤销”的通知；真正的到期通知（`model_deleted`、`authorization_revoked` 等）只在 `run_cleanup()` 实际推进已到期项时创建并发送。管理员未手动触发清理前，即使当前时间已超过 `execute_after`，队列中的项仍可能保持 `pending_delete` / `pending_revoke`（文件仍保留在后端存储，但下载 / 可用性检查已按时限拒绝），用户不会收到“已到期删除 / 已撤销”的通知。
- **当前 EdgeOne 线上操作步骤**：管理员登录 `/admin/` → 打开「删除 / 撤销队列」→ 在到期后点击「立即执行到期清理（物理删除）」并完成确认（或直接带管理员 JWT 调用 `POST /api/admin/cleanup/run`）。一次执行会统一处理所有已到期 7 天缓冲（撤销 / 删除状态、到期通知、物理清理到期文件、已撤销授权标记清理、旧版本保留策略）以及立即删除项；尚未到期的缓冲项不受影响。若需要无人值守的定时到期，需要另行提供外部定时触发（当前仓库未实现、未配置），不能依赖 `edgeone.json` 的 `schedules`（不存在该配置）。

## 28. 收尾修改：账号硬删除 + API Key 删除 + 关闭测试登录前确保真实管理员可登录（2026-12-30）

### 28.1 账号永久删除（硬删除）

- 保留现有 **软删除**（`DELETE /api/admin/users/{user_id}`）：仅标记 `deleted_at` / `status=deleted`，数据库行、用户名 / UUID 墓碑、审计与通知保留，可点「恢复账号」；活跃账号原有操作不变。
- 新增 **永久删除**：`DELETE /api/admin/users/{user_id}/permanent`，仅管理员（`require_admin`，非管理员带完整确认也返回 403）。后台「用户管理」活跃账号行同时提供「软删除」与「永久删除」；已软删除账号行同时提供「恢复账号」与「永久删除」。
- 强二次确认（后端 `ensure_confirmation` 再次校验，不能只靠 UI）：`ConfirmationRequest` 必须同时满足：
  - `confirm=true`；
  - `acknowledge_immediate=true`（前端专用红色勾选框文案 `我确认永久删除，不可恢复`；缺少返回 422 `confirmation_immediate_required`）；
  - `confirm_text` 精确匹配目标 `username`、`minecraft_name` 或用户数字 `id`（不区分大小写均允许；不匹配返回 422 `confirmation_text_mismatch`）。
- 保护规则（在二次确认前检查，后端服务内再次校验；失败返回 409）：
  - **最后一个活跃管理员**：目标为 `role=admin`、`status=active`、`deleted_at IS NULL` 且排除目标后无其他活跃管理员 → 拒绝 `last_admin`（“不能永久删除最后一个活跃管理员”）。现有禁用 / 降级 / 软删除最后一个管理员的保护保留（`update_user` / `soft_delete_user`）。
  - **作者 / 任意账号名下仍有模型**：`models.author_id` 是 `ON DELETE RESTRICT` 审计外键。存在 `active` / `pending_delete` 等未处理模型（状态不在 `taken_down/deleted/purged`）→ 409 `author_has_models`，`count` 为未处理数量，提示先转移作者或下架模型（沿用删除作者前必须处理其模型规则）。即使模型已 `taken_down` / `deleted` / `purged`，其历史行仍保留 `author_id` 外键，无法物理删除账号行 → 同样拒绝 `author_has_models` 并提示先转移这些历史模型的作者；不会抛出 500 外键错误或删除模型 / 版本 / 授权审计数据。
  - **管理员删除自己**：前端确认弹窗显示红色 notice 明确警告“正在永久删除当前登录的管理员账号（你自己）……成功后立即退出且不可恢复”，并要求同样强确认；其他活跃管理员存在时后端允许成功，成功后前端清除本地登录态并回到登录页；若自己是最后一个活跃管理员则按 `last_admin` 409 拒绝。
- 硬删除行为（`services/accounts.py::hard_delete_user`，同一事务内显式清理后物理删除 `users` 行）：
  - 真正 `DELETE FROM users WHERE id=...`，不再占用 **用户名**、**Minecraft UUID**（活跃部分唯一索引 `uq_users_minecraft_uuid_active` + `username` 唯一约束）或显示名；之后同一正版 UUID 可以重新通过 Microsoft OAuth / 开发模拟验证注册并登录，同一用户名也可复用。
  - 物理删除该账号的 **client_tokens**（旧客户端令牌立即失效 → `/api/client/*` 返回 401）、**站内通知**（`notifications.user_id == target.id` 的记录，或 `user_id IS NULL AND player_uuid == target.minecraft_uuid` 的按 UUID 预投递记录；不会回填给未来同 UUID 新账号，也不会误删另一活跃账号同 UUID 通知）、**OAuth 登录兑换码**（`oauth_login_codes.user_id`）；其他账号通知不受影响。
  - `authorizations.user_id` 显式置 `NULL`（避免 `SET NULL` 外键 / ORM 残留错误），**授权记录按 `player_uuid` 保留**：这是平台既有“按正版 UUID 授权”设计。硬删除后同一 UUID 重新注册的新账号会按 UUID 自动关联 / 继承这些残留有效授权；如需彻底取消，应在硬删除前先在管理员用户列表的「已授权模型」点「取消授权」（或由作者 / 管理员在模型授权管理中撤销），硬删除后仍可由模型作者 / 管理员通过模型授权管理撤销残留记录。不会因残留授权行报错。
  - 不删除任何模型文件 / 版本 / 其他账号数据；模型授权 / 授权撤销审计不级联删除。`models.author_id` 有外键占用时按上述规则拒绝。
  - 旧网页 JWT 失效：删除后 `users` 行不存在 → `/api/auth/me` 等返回 401；SQLite 新 schema 的 `users` 表使用 `AUTOINCREMENT`（SQLAlchemy `sqlite_autoincrement=True`），PostgreSQL 使用序列，均不会在硬删除后复用旧 `users.id`，同一 UUID 重新注册得到新 `id`，旧 JWT 的 `sub` 不会命中新账号；旧客户端令牌已被物理删除且哈希不再存在，始终 401。
  - 管理员操作日志只记录 `user_id` / `operator_id` / 是否自删 / 各类清理计数，不记录密码 / 令牌 / 密钥。
- 前端：用户表格活跃行和已软删除行均显示「永久删除」；确认弹窗复用 `confirmDestructive`，新增可配置 `immediateText`（硬删除为“我确认永久删除，不可恢复”），影响范围明确列出物理删除、令牌 / 通知失效、UUID / 用户名释放、残留授权说明、自己删除警告；API 成功后若删除的是当前登录账号立即 `clearAuth()` + `showAuth()`。

### 28.2 API Key 永久删除

- 新增 `DELETE /api/admin/api-keys/{key_id}`（仅管理员；非管理员 403；不存在 404），保留 `PATCH /api/admin/api-keys/{key_id}` 禁用 / 重新启用。
- 强二次确认：`ConfirmationRequest` 必须 `confirm=true`、`acknowledge_immediate=true`、`confirm_text` 匹配 Key 名称 / Key 前缀 / 数字 ID；缺确认 / 缺勾选 / 不匹配分别 422。前端确认弹窗红色勾选文案为“我确认永久删除此 API Key，不可恢复”，明确说明数据库只保存不可逆哈希、删除后不可恢复 / 立即失效 / 列表不再显示 / 明文已不存在。
- 启用中或已禁用 Key 均可删除；删除为物理删除 `api_keys` 行（204 空响应），列表不再显示；后续携带该 Key 调用 `/api/users/lookup/*`、`/api/server/lookup/*`、`/api/server/models/{id}/download` 等受 API Key 保护接口均返回 **401**。不会影响其他 API Key；如仍需要访问需重新生成新 Key。
- 前端 API Key 列表每行在「禁用 / 重新启用」旁新增「删除」按钮；成功后从 `state.apiKeys` 移除并重新渲染，toast 提示已永久删除并立即失效。

### 28.3 关闭测试登录前确保真实管理员可登录 / `BOOTSTRAP_ADMIN_MINECRAFT_UUID`

- `BOOTSTRAP_ADMIN_MINECRAFT_UUID` 统一规范为 36 位小写 UUID（支持无连字符 / 大小写混用配置）：
  - 首次 Microsoft OAuth 登录的新正版 UUID 账号：直接创建为 `role=admin`、`status=active`（既有行为）。
  - **已存在账号**：OAuth 登录成功时若该 UUID 对应已存在、未软删除、已验证、非 `disabled` 的账号，即使当前是 `player` / 普通作者 / 待审批作者，也提升为 `role=admin`、`status=active` 并记录日志 `bootstrap admin promoted existing account during OAuth login ...`；复用同一账号（保留原 user_id、用户名、显示名、模型、授权、已有令牌），不会重复创建账号。
  - **启动自愈**：应用 lifespan 在 `init_database` / `ensure_default_settings` 后，对 `BOOTSTRAP_ADMIN_MINECRAFT_UUID` 指向的**已存在、已验证、未软删除、status=active** 账号执行同样的管理员提升并记录 `bootstrap admin promoted existing active account at startup ...`；不会创建新账号，不会提升 `disabled` / `deleted` / `pending` 账号（待审批作者需先审批或走 OAuth 登录提升语义）。
  - 不修改 `password_hash`、不修改 Microsoft OAuth 配置（Client ID / Tenant / Redirect URI / 加密 Secret 原样保留）；已保存的 OAuth 配置只在数据库 `system_settings`，关闭测试登录不会清除。
- **安全一次性管理员提升 / 数据库修复脚本**：
  - CLI：`python -m app.cli promote-admin --minecraft-uuid <uuid>`（省略 `--minecraft-uuid` 则读取环境变量 `BOOTSTRAP_ADMIN_MINECRAFT_UUID`）；封装脚本：`backend/scripts/promote_admin.py --minecraft-uuid <uuid>`。
  - 行为：只提升 `minecraft_uuid` 匹配、`minecraft_verified_at` 非空、`deleted_at IS NULL` 且 `status=active` 的现有账号；已是管理员幂等输出“已经是管理员”；账号不存在 / 未验证 / 非 active 输出安全错误并返回 1，绝不创建 / 恢复 / 修改其他账号或角色；输出仅 username / user_id / 角色变化，不打印连接串或密钥。
  - 线上修复优先使用 Neon Direct：设置 `DATABASE_URL_UNPOOLED`（未设置回退 `DATABASE_URL`）后运行 `backend/scripts/promote_admin.py`，使用一次性 `NullPool` 连接；本地 SQLite 直接运行同一脚本即可。
- **本机已完成的实际配置 / 数据检查**：
  - 本地 ignored `backend/.env` 已改为 `DEV_TEST_LOGIN_ENABLED=false`、`SEED_TEST_ACCOUNTS=false`、`BOOTSTRAP_ADMIN_MINECRAFT_UUID=f6bf60f6-3856-4afd-a8e4-1249e8210bb2`（未提交 `.env`；其他变量与秘密未改动、未打印）。`.env.example` 已更新说明（示例占位 UUID，不含真实凭据）。
  - 本地 SQLite 实际数据检查：存在活跃已验证账号 `id=8 username=ambiel_f6bf60`、`minecraft_name=Ambiel`、`display_name=Ambiel`、`minecraft_uuid=f6bf60f6-3856-4afd-a8e4-1249e8210bb2`、`role=admin`、`status=active`；`scripts/promote_admin.py` 实跑输出“账号 ambiel_f6bf60（user_id=8）已经是管理员，无需修改。”；另有旧软删除账号 `id=5 username=ambiel` 墓碑保留（未删除测试 / 历史数据）。测试账号数据（admin / test_author / test_player 等）未删除，开发登录开关代码保留（运行时默认关闭）。
  - 本地 SQLite `system_settings` OAuth 配置检查：`microsoft_oauth_enabled=true`、`microsoft_redirect_uri=http://127.0.0.1:8000/api/auth/microsoft/callback`、Client ID / Tenant 仍存在、未清除或重写；关闭测试登录不丢失 OAuth 配置。
- **生产模式登录页确认**（`DEV_TEST_LOGIN_ENABLED=false`，自动化测试覆盖）：
  - `/api/auth/microsoft/status` 返回 `{"enabled": true}`（配置完整启用时）；`/api/auth/dev-login/options` 返回 `{"enabled": false, "accounts": []}`；
  - `/api/auth/login`（本地密码）403；`/api/auth/dev-login`（TestAdmin / TestUser 快捷登录）403；`/api/auth/dev-login/simulate-microsoft`（模拟微软验证）403；`/api/admin/dev-test-accounts` 及相关修改接口 403。
  - `/admin/` 登录页：`#dev-login-area` 静态带 `hidden` 且 JS `renderAuthOptions` 在 dev=false 时保持隐藏并把 `#dev-login-buttons` 置空，因此不显示 TestAdmin / TestAuthor / TestUser 快捷按钮，也不显示其内的“模拟微软验证登录”表单；页面无 `login-form` / `register-form` / `login-username` / `login-password` 用户名密码表单；仅显示 `#oauth-login-area` / `#microsoft-login-btn` Microsoft 登录（以及启用 OAuth 的角色选择）。若 OAuth 未配置，仅显示“暂未启用，请联系管理员”提示，不回退密码 / 测试登录。
- **关闭测试登录后管理员如何登录 / 真实 OAuth 验收前检查清单**：
  1. 环境变量确认：`DEV_TEST_LOGIN_ENABLED=false`、`SEED_TEST_ACCOUNTS=false`（本地 `.env` 已改；EdgeOne / 其他部署必须在控制台环境变量同步设为 false，并配置 `SECRET_KEY`、`BOOTSTRAP_ADMIN_MINECRAFT_UUID=f6bf60f6-3856-4afd-a8e4-1249e8210bb2` 等）；保留现有数据库与 OAuth 配置，不删除测试账号数据 / 开关代码。
  2. 后台 Microsoft OAuth：以管理员身份确认「系统设置 → Microsoft OAuth 配置」已启用、Client ID / Tenant ID / Redirect URI 已保存（可选 Client Secret 若 Azure 应用注册为机密 Web 客户端则保留）。Redirect URI 必须与 Azure 应用注册「身份验证 → 重定向 URI」逐字符一致：本地测试用 `http://127.0.0.1:8000/api/auth/microsoft/callback`（或 `http://localhost:8000/api/auth/microsoft/callback`，取决于实际访问地址且必须与配置一致），线上用 `https://<你的 EdgeOne 域名>/api/auth/microsoft/callback`；不使用查询参数 / 片段，非本机必须 https。
  3. 确保真实管理员：在关闭测试登录前已设置 `BOOTSTRAP_ADMIN_MINECRAFT_UUID=f6bf60f6-3856-4afd-a8e4-1249e8210bb2` 并重启 / 重新部署（启动自愈），或运行一次性修复：`cd backend; $env:DATABASE_URL_UNPOOLED="postgresql://...direct..."; .\.venv\Scripts\python.exe scripts\promote_admin.py --minecraft-uuid f6bf60f6-3856-4afd-a8e4-1249e8210bb2`（本地 SQLite 直接 `python scripts\promote_admin.py`）。若该活跃真实 UUID 账号尚是 player，脚本会改为 admin；若不存在，先让本人用 Microsoft 登录一次，账号会按 bootstrap 直接创建为 admin。
  4. 清除旧开发登录缓存的浏览器 token（可选：退出登录 / 清除站点 localStorage），打开 `/admin/`：只应看到 Microsoft 登录按钮 / 角色选择，不应看到任何 Test* 按钮、“模拟微软验证登录”或用户名密码框；确认 `GET /api/auth/dev-login/options` 为 enabled=false，旧 `/api/auth/dev-login` / `/api/auth/login` 返回 403。
  5. 点击「使用 Microsoft 账号登录」，在微软官方页面用该真实账号登录并完成 Xbox Live / XSTS / Minecraft Services 验证；回调 `/api/auth/microsoft/callback` 后应跳转 `/admin/?oauth=success` 并由前端调用 `/api/auth/microsoft/exchange` 获得 JWT。检查 `GET /api/auth/me` 返回该账号 `role=admin`、UUID 为 `f6bf60f6-3856-4afd-a8e4-1249e8210bb2`、`minecraft_verified=true`；应能打开后台「用户管理 / 系统设置」等管理员页面并成功调用 `/api/admin/*`（如 `/api/admin/settings` 200）。如登录成功但仍非管理员，重新确认环境变量 `BOOTSTRAP_ADMIN_MINECRAFT_UUID` 已生效（重启 / 重新部署）或重跑 `promote_admin.py` 后重新登录。
  6. 验证 OAuth 配置未丢失：后台系统设置仍显示原 Client ID / Tenant / Redirect URI / 是否已保存 Secret；不因关闭 `DEV_TEST_LOGIN_ENABLED` 或硬删除 / 清理账号而清除 `system_settings`。真实微软 / Minecraft 服务最后一步受 Mojang API 审批等外部条件影响时，按现有 OAuth 错误提示排查（本机自动化仅用 mock 验证流程，不替代真实 Azure / Mojang 登录验收）。

### 28.4 本轮改动文件 / 测试结果

- 后端：`app/services/accounts.py`（`AccountHardDeleteError`、`assert_hard_delete_allowed`、`hard_delete_user`、`active_admin_count`、`promote_bootstrap_admin`）；`app/routers/admin.py`（硬删除端点、API Key 删除端点、导入/日志）；`app/routers/microsoft_oauth.py`（既有活跃账号 OAuth 登录提升日志）；`app/main.py`（启动自愈提升）；`app/cli.py` + `scripts/promote_admin.py`（安全一次性提升 / 修复）；`app/models.py`（SQLite `users.id` AUTOINCREMENT，避免硬删除后 id 复用）；`app/static/app.js`（`immediateText` 确认文案、用户表格永久删除按钮与自删警告 / 退出、API Key 删除按钮 / 确认 / 状态刷新）；`backend/.env.example` 管理员提升说明；本地 ignored `backend/.env` 已按 28.3 改配置（未提交）。
- 测试：新增 `backend/tests/test_account_and_api_key_hard_delete.py` 8 项（硬删除成功与确认 / 非管理员 / 关联 client_tokens、通知、OAuth 码清理、auth.user_id 置空、旧 JWT / 客户端令牌失效、UUID / 用户名重新注册、残留授权按 UUID 生效与通知不回填；软删除后可永久删除与复用；最后一个管理员 / 自删仅当其他活跃管理员存在；作者有模型及已下架历史外键行保护；API Key 强确认 / 启用中与已禁用删除 / 立即 401 / 列表消失 / 非管理员 403；生产模式登录页只 Microsoft + OAuth 配置保留；启动自愈仅提升 active 已验证账号；promote-admin CLI 成功 / 幂等 / 非 active / 不存在安全拒绝）；`backend/tests/test_identity_profile_oauth.py` 新增既有活跃 player 通过 OAuth 登录提升为同一账号 admin 1 项。
- 验证结果：后端全量（SQLite 回退默认）**157 passed, 52 warnings**（原 148 项全部保留通过 + 9 项新增 / 扩展）；`node --check backend/app/static/app.js` 通过；`client-mod/` / `server-mod/` 本轮未改动，Gradle 既有测试任务 `test` / 构建正常（无回归）。
- 提交信息：`stage3c: hard-delete accounts and API keys with verified admin bootstrap`（本地提交，不 push；最终提交号见汇报）。
