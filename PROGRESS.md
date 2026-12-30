# PROGRESS — 项目进度与交接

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
