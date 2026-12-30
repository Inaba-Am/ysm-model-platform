# ysm_platform_server — Forge 1.20.1 专用服务器模组（阶段三 Phase 3B）

面向 **Minecraft 1.20.1 + Forge 47.x 正版在线专用服务器 + YSM（Yes Steve Model）2.6.5** 的平台服务端兼容层：

1. 监听玩家进服，用服务端可信 UUID + `X-API-Key` 异步查询本平台后端授权列表（缓存 / 并发去重 / 限流 / 降级）；
2. **自动**把该玩家被授权、由平台管理的模型下载到临时文件，校验 `.ysm` 扩展名 / YSGP 文件头 / 大小 / SHA-256 后，在主线程原子替换到服务端 YSM `auth/ysm-platform/platform-<模型id>.ysm`；
3. **自动**以服务端控制台级命令源（`MinecraftServer#createCommandSourceStack()`，权限等级 4，不伪造玩家 OP、不伪造数据包）调用 YSM 原生 2.6.5 命令：
   - `/ysm auth <玩家名> add "<YSM模型ID>"` / `remove "<YSM模型ID>"`；
   - 新文件 / 更新 / 删除后按批合并触发 `/ysm model reload`，等 YSM 真正重载完成后才授权；
4. 作者更新（版本 / SHA-256 变化）→ 重新下载校验并原子替换 → 刷新 → 授权；授权撤销 / 模型删除 → 只撤销平台记录的 YSM 授权 → 无其他平台授权引用时清理平台管理文件（可配置保留）；
5. 管理员命令 `/ysmplatform lookup|sync|rescan|status|reload`（OP 权限等级 ≥ 2，控制台可用）。

- modId：`ysm_platform_server`；版本 `0.2.0`；jar：`build/libs/ysm-platform-server-mod-0.2.0.jar`（约 126 KB）
- 构建基线：**Forge 1.20.1-47.3.0**（与 `client-mod` 一致）；ForgeGradle 6.0.54 + Gradle 8.8 + official mappings 1.20.1 + `reobfJar`；**JDK 17（64 位）**；47.4.x 仅兼容说明 / 可选验证，本轮未验证
- 仅专用服务器启用：物理客户端 / 集成服务器加载时只打印一次禁用说明并禁用全部功能；`mods.toml` `displayTest="IGNORE_SERVER_VERSION"`，未装本模组的客户端不显示红叉；不声明 YSM 为强制依赖，YSM 缺失时同步明确报错降级而不崩服
- **不改 `client-mod/`**：客户端继续只下载自己授权模型到本地并提示，不自动执行任何 YSM 指令

## 1. 边界（Phase 3B）

**做**：
- 服务端用**平台 API Key**查询 `/api/server/lookup/{uuid}` 并下载上传模型的站内受控地址 `/api/server/models/{id}/download?player_uuid={uuid}`（再次校验 API Key + 该 UUID 有效授权）；外链模型只从 lookup 返回的原始 `download_url` 直连下载，**绝不携带平台 API Key**；下载内容一律按平台声明的 `file_size` / `sha256_hash` 与 YSGP 头校验
- 仅操作 `config/ysm_platform_server_manifest.json` 清单记录的平台管理文件（位于 `config/yes_steve_model/auth/ysm-platform/`）与平台授予的 YSM 授权；**不覆盖、不删除服主自己放的文件**；目标路径若存在非平台管理文件则拒绝覆盖并记录错误
- 自动授权只对平台管理模型执行 `add`，撤销只对清单里该玩家由平台 `add` 的模型执行 `remove`；**绝不执行 `all` / `clear`**，不会清掉服主手动授予的 YSM 授权
- 重载合并：同一批多个模型 / 多名玩家 / 短时间连续同步合并为一次 `/ysm model reload`；YSM 正在重载时延后重试，直到超时；重载失败 / 命令未知 / 非 YSM 服务器明确日志与状态错误并降级，不崩服，不把未授权成功记入清单
- “防小人不防君子，不做 DRM”：模型到服务端后服主如何复制不管；`auth/` 授权只控制 YSM 选择 / 使用，不等于防提取；仍保留平台 API Key、客户端令牌 UUID 校验、非公开模型不公开泄露

**明确不做**：
- 不伪造 YSM 网络协议 / 数据包 / 频道；不注册任何自定义 Forge `SimpleChannel` / payload；不直接调用 YSM 内部类，只用 YSM 2.6.5 原生控制台命令与文件目录机制（重载完成从服务端日志观察，因为实际 YSM 2.6.5 把完成消息输出到服务器日志而不是发起命令的 CommandSource）
- 不修改 `client-mod/`，不把客户端改成自动执行 YSM 指令
- 不做 DRM / 防服主提取；不做支付 / 订单 / 抽成
- 不支持 YSM 3.0 快照目录 / 配置；不等同于解决 YSM 原生客户端同步 issue #444（待真实多客户端环境手动验收）

## 2. 构建与测试

```bat
cd server-mod
gradlew.bat build
```

- 需要本机 **JDK 17** 运行 Gradle（ForgeGradle 6 + Gradle 8.8）；`server-mod/gradle.properties` **不含任何本机 JDK 路径**。用 `JAVA_HOME` 指向 JDK 17，或在本机用户级 `%USERPROFILE%\.gradle\gradle.properties` 设置 `org.gradle.java.home`（不入库）；`settings.gradle` foojay 0.7.0 自动解析工具链。
- 产物：`server-mod/build/libs/ysm-platform-server-mod-0.2.0.jar`（只含本模组类与资源，不 shade Forge / Minecraft / Gson / NightConfig / Log4j；Log4j 由 Forge 运行时提供）。
- 测试：`gradlew.bat test` —— JUnit 5 **64 项**（配置 7、HTTP lookup 14、下载校验 4、清单 3、同步 / 授权 / 合并重载 / 撤销 14、管理员命令 11、运行时与离线守卫 11）；使用 JDK `HttpServer` mock、假 YSM 命令桥、手动调度器，不需要启动 Minecraft 或真实 YSM。
- 专用服务器开发运行：`gradlew.bat runServer`（工作目录 `server-mod/run/server/`，首次需 `eula.txt` `eula=true` 与 `online-mode=true`；注意 ForgeGradle dev 运行时是 official mappings，生产版 YSM 的 Mixin 可能无法在 dev `runServer` 加载——真实验收请用正式 Forge Installer 专服）。

## 3. 安装与配置

1. 正式安装 Forge 1.20.1 专用服务器（例如 `java -jar forge-1.20.1-47.3.0-installer.jar --installServer`），确认 `server.properties` **`online-mode=true`**，同意 EULA。
2. 服务端 `mods/` 放：
   - `ysm-platform-server-mod-0.2.0.jar`（本模组）；
   - YSM `ysm-2.6.5-forge+mc1.20.1-release.jar`（真实 2.6.5，验证过 SHA-1 `151ac7b24da8beeca1a20864565743cfd77af286`）。
   客户端需要已有阶段二 `client-mod` 与 YSM 2.6.5；本模组不需要安装到客户端。
3. 启动一次服务器生成 `config/ysm_platform_server.toml`（自动补齐新键，不覆盖已有值）。默认 `api_base_url=""`、`api_key=""` → 后端查询关闭；配置平台地址和管理员后台创建的 API Key：
   ```toml
   api_base_url = "http://127.0.0.1:8000"   # 或 https://平台域名；可带路径前缀，不带 query/fragment/用户信息
   api_key = "ysm_替换为你的APIKey"
   ```
4. 控制台 / OP 执行 `/ysmplatform reload`、`/ysmplatform status`（应显示 YSM 已加载版本、后端探测可达 / API Key 有效、三项 Phase 3B 开关）。

### 配置项（`config/ysm_platform_server.toml`）

| 键 | 默认 | 说明 |
| --- | --- | --- |
| `api_base_url` | `""` | 平台后端根地址；http/https 绝对地址，可带路径前缀，禁止 query/fragment/userinfo；空 / 非法 → 后端查询关闭 |
| `api_key` | `""` | 平台 API Key；仅保存在本文件与平台请求头；日志 / 命令 / 状态 / 异常 / `toString` 永不打印；空 / 含空白控制字符 → 查询关闭 |
| `lookup_timeout_seconds` | `3` | lookup HTTP 超时（1..60 秒） |
| `cache_seconds` | `300` | lookup 成功 TTL（0..86400；手动 sync / lookup 实时刷新跳过） |
| `failure_cache_seconds` | `15` | lookup 失败短缓存（0..3600） |
| `max_concurrent_requests` | `2` | lookup 异步最大并发（1..16） |
| `max_queued_requests` | `32` | lookup 等待队列（0..1024；满则限流跳过） |
| `notify_ops` | `true` | 进服查询成功仅向在线 OP（权限等级 ≥2）发一行摘要；不广播、不发普通玩家、失败不通知 |
| `require_online_mode` | `true` | 正版在线校验（默认安全）。`true` 且服务端 `online-mode=false` → 明确 WARN 并拒绝全部自动查询 / 同步 / 管理员查询 / 探测，不伪造 UUID；仅测试环境可显式 false（警告不推荐） |
| `auto_download_models` | `true` | **Phase 3B 核心开关**：自动下载、校验并原子放置平台管理模型；false 时不下载缺失 / 不一致文件，但可复用已有正确文件并做授权 / 撤销 |
| `auto_auth_enabled` | `true` | **Phase 3B 核心开关**：自动调用 YSM 原生 `auth add/remove`；false 时不改 YSM 授权记录、不清理未引用文件（文件可下载并由自动刷新加载，等待服主手动授权） |
| `auto_reload_enabled` | `true` | **Phase 3B 核心开关**：文件变化后自动 `/ysm model reload`（及纯授权变化后的合并刷新）；false 时不调用重载命令，日志 / 报告明确提示需服主手动 `/ysm model reload` |
| `keep_unreferenced_models` | `false` | 无任何平台授权记录引用平台管理模型时：false 清理清单内管理文件；true 保留文件与清单供以后复用；任何情况不删服主文件 |
| `download_timeout_seconds` | `60` | 单模型下载超时（5..600 秒）；异步守护线程，不阻塞主线程 |
| `max_model_size_mb` | `100` | 单模型文件大小上限（1..1024 MB）；后端声明或实际字节超过即拒绝并清理临时文件 |
| `reload_debounce_ms` | `1000` | YSM 重载批合并等待（0..30000 ms）；窗口内多玩家 / 多模型合并一次重载 |
| `reload_timeout_seconds` | `30` | 等待 YSM 重载完成反馈超时（5..300 秒）；超时只记录错误 / 降级，不崩服、不误记授权 |

> 三个 Phase 3B 核心开关默认 `true`（独立服开箱即用）；API Key 未配置时仍不会发起任何请求 / 下载。非法值回退默认并产生不含 Key 原文的配置提示；`reload` 遇到 TOML 格式错误保留旧配置 / 旧查询服务。

## 4. 管理员命令（OP 权限等级 ≥ 2；控制台可用；Brigadier `.requires` + 处理器二次校验）

| 命令 | 说明 |
| --- | --- |
| `/ysmplatform lookup <在线玩家名>` | 仅实时查询并显示授权模型 `#id name`（不下载 / 不授权）；离线守卫拒绝 / 玩家不在线 / 后端未启用有明确提示 |
| `/ysmplatform sync <在线玩家名>` | 手动触发完整流程：强制实时 lookup → 异步下载校验原子放置 → 合并 YSM 重载 → 自动授权 / 撤销 → 清理 → 必要时刷新；异步完成后回复脱敏摘要（成功、ready/downloaded/reused/removedFiles/addedGrants/removedGrants/errors/reloadRequested 与错误列表） |
| `/ysmplatform rescan` | 重扫平台清单与 `auth/ysm-platform/` 中平台管理的文件：校验存在 / 大小 / SHA-256，报告缺失 / 损坏，按 `keep_unreferenced_models` 清理无平台授权引用的清单内文件，必要时合并刷新 YSM；不扫描删除服主文件 |
| `/ysmplatform status` | 版本 Phase 3B、正版在线校验、后端开关 / API 地址 / Key 仅脱敏状态、lookup 超时 / 缓存 / 并发、Phase 3B 开关、缓存与查询统计、YSM 模组是否加载及版本、平台管理模型数 / 授权记录数 / 待刷新等待数 / 重载进行中 / 活动中同步数、最近 5 条错误；后端启用且在线校验通过时异步探测后端可达性 |
| `/ysmplatform reload` | 重读 TOML、重评在线守卫、重建查询服务并清空查询缓存；格式 / 应用错误保留旧配置与旧服务；不会自动重载 YSM（用 `rescan` 或手动 `/ysm model reload`） |

非 OP 无法执行 / 无权限零动作；输出与日志均不含 API Key、原始响应体或本机绝对路径。

## 5. 实际 YSM 2.6.5 机制与实现对齐（调研结论）

调研来源：官方 Modrinth `2.6.5-forge+mc1.20.1` jar（已核对 `mods.toml`、命令帮助、实际生产 Forge 1.20.1-47.3.0 专服 RCON 运行）、官方 issue #444、官方 Wiki，以及可读源码镜像 `OpenYSM-D`（第三方，仅核对服务端命令 / 目录逻辑，未使用 / 记录网络包格式）；完整记录见根目录 `STAGE3_RESEARCH.md`。

- **目录**：YSM 2.6.5 服务端扫描 `config/yes_steve_model/builtin/`、`custom/`、`auth/`（递归）。只有 `auth/` 下扫描的模型标记为 `isAuth=true`，所以平台将下载的模型放入 **`config/yes_steve_model/auth/ysm-platform/platform-<模型id>.ysm`**，用 YSM 自身 auth 机制控制使用；`custom/` 模型无需 YSM 授权。服务端配置在 `world/serverconfig/yes_steve_model-server.toml`。
- **模型 ID**：实际 2.6.5 对 `.ysm` 文件用**相对扫描根目录的路径（含 `.ysm` 扩展名，`/` 分隔）**作为模型 ID；因此本模组文件 `auth/ysm-platform/platform-3.ysm` 的 YSM 模型 ID 是 **`ysm-platform/platform-3.ysm`**（不要写成绝对路径、不要省略扩展名、不要加 `auth/` 前缀）。`auth/` 下文件夹格式则是相对目录（`ysm.json` 所在目录），本模组只生成 `.ysm`。
- **授权语法（源码镜像 + 实际专服命令树）**：`ysm auth <targets> add|remove <model_id>`、`ysm auth <targets> all|clear`；权限等级 ≥2（控制台级 4 可用）；`<targets>` 是 `EntityArgument.players()`，只接受**在线玩家选择器 / 玩家名**，不是离线 UUID；`add` 前会检查 `ServerModelManager.getServerModelInfo().containsKey(model_id)`，不存在输出 `'<id>' is not exist`。本模组用服务端可信的在线 `GameProfile` 名（`ServerPlayer` 的 scoreboard/profile name），不把 UUID 当玩家名传给命令。
- **关键语法坑（实际 RCON 验证）**：模型 ID 含 `/`，`StringArgumentType.string()` 未加引号会报 `Expected whitespace to end one argument, but found trailing data`。必须写成 `ysm auth Steve add "ysm-platform/platform-3.ysm"` 这种**带引号**参数；本模组对所有模型 ID 做双引号 + 反斜杠转义。
- **重载语法与异步性（实际专服 RCON 验证）**：`ysm model reload` 控制台可用，权限 ≥2；返回 `Starting to reload...` 后约 1 秒才在服务端日志输出 `【YSM】All models have been reloaded, use time: ...`。实际 YSM 把完成消息发到服务器日志（`minecraft/MinecraftServer`），不回到发起命令的 source。因此实现：先用 `/ysm auth` 需要模型已在 YSM 注册表中的事实 → **新文件 / 替换 / 删除时先派发一次合并的 `/ysm model reload`，观察服务器日志中的真实完成 / 失败消息，再执行 auth add/remove**；授权命令本身立即同步 auth capability（不要求每模型一次重载）。已确认成品 Phase 3B 在真实 Forge + YSM 2.6.5 专服上 `rescan` 删除平台模型后触发一次 YSM 重载并在约 1 秒后收到完成、状态回到 `重载进行中=false`；YSM `cache/server` 从 27 个文件回到 26 个内置模型缓存，证明平台文件被 YSM 递归扫描并随重载清理。
- **为什么不 `all` / `clear`**：它们会改掉服主手动授给玩家的其它 YSM 模型授权；本模组只对清单中自己 `add` 成功的模型 ID 发 `remove`，保证不误删服主授权。
- **YSM 原生客户端同步 issue #444**：上游社区 issue 报告 2.6.5 专服可能只发索引 / 0 字节 / 永久同步中（环境为 Forge 47.4.23、`online-mode=false`），根因未公布；本模组只保证文件放到真实服务端目录、使用原生命令授权 / 重载，无法替代 YSM 自身同步可靠性，**必须真实多客户端手动验收**，不阻塞 Phase 3B 自动化交付。

## 6. 后端增量（`/api/server/*`，仅 API Key）

- `GET /api/server/lookup/{uuid}`（`X-API-Key`）：只返回该 UUID 当前有效授权（active / 未到期 pending_revoke，模型 active / taken_down / 未到期 pending_delete）的完整描述：
  ```json
  {"uuid":"...","models":[{"id":3,"name":"...","version":"...","source_type":"upload","file_size":2495016,"sha256_hash":"...","download_url":"/api/server/models/3/download?player_uuid=...","requires_api_key":true}]}
  ```
  私有模型对**已授权 UUID** 可用；未授权 UUID 不返回；`download_url` 只出现在这个 API Key 接口，不出现在公开市场 / 普通 `/api/users/lookup` / 客户端接口；普通 `/api/users/lookup/{uuid}` 保持原精确 `{uuid,models:[{id,name}]}` 契约不回归。
- `GET /api/server/models/{id}/download?player_uuid={uuid}`（`X-API-Key`）：仅上传模型；再次校验模型可用 + 该 UUID 有效授权；无授权 / 撤销到期 / 删除 / 不存在统一 404、不确认模型存在；返回文件字节 + `X-Content-SHA256` + `no-store`；外链模型返回 409（服务端模组从 lookup 的原始 `download_url` 直接下载，不带平台 Key）。
- 外链模型：`source_type="url"`，lookup 在该 UUID 已授权且 API Key 正确时返回原始 `download_url` 与 `requires_api_key=false`；公开 / 未授权请求绝不会拿到它。
- 不改客户端令牌 / 网页 JWT 逻辑。

## 7. 进服 / 手动同步数据流

1. `PlayerEvent.PlayerLoggedInEvent`（仅专用服务器）→ `ServerPlayer#getUUID()` + profile name → `PlatformRuntime.onPlayerJoin`（在线模式守卫 + 查询缓存 / 并发去重 / 超时降级，沿用 Phase 3A）。
2. lookup 成功（含空列表）→ `ModelSyncService.syncPlayer` 调度到服务端线程：
   - 校验 YSM 已加载、在线守卫、后端元数据（`file_size`、`sha256_hash`、`source_type`、`download_url`、`requires_api_key`）；
   - 每个模型检查平台清单 + `auth/ysm-platform/platform-<id>.ysm` 是否存在且大小 / SHA-256 与后端一致：一致 → 复用（不下载）；缺失或非一致 → `auto_download_models` 开启时异步下载到同目录 `.part` 临时文件；下载校验 `.ysm` 目标名 / Content-Length / 声明的 `file_size` / SHA-256 / YSGP 文件头；成功后回到服务端线程再次校验临时文件并 `ATOMIC_MOVE` 替换目标、更新清单。失败删除临时文件、保留旧模型与旧清单，不授权、不重载；
   - 同平台模型同版本并发下载用 `inFlightDownloads` 去重（多玩家同时进服只下载一次）；
   - 授权阶段：自动撤销清单中该玩家已不再拥有的平台模型（`remove`）；若文件变化且 `auto_reload_enabled` → 先将本批请求合并进 `ReloadCoordinator` 触发一次 `ysm model reload`；观察真实重载完成日志（或超时 / 失败降级）后，对每个就绪模型 `add`（带引号模型 ID）；玩家中途离线 / 命令失败 / 模型不存在标记均不记入授权清单；授权变化或清理文件后必要时再触发一次合并刷新（同一批文件已刷新时不会重复刷新）。
3. 撤销 / 删除 / 更新：
   - 作者更新同 id：后端新 `version` / `sha256_hash` / `file_size` → 清单哈希不一致 → 重新下载校验 → 原子替换同一路径（YSM 模型 ID 稳定不变）→ 合并重载 → 自动 add 刷新；其它已授权玩家无需逐人重新下载，YSM 重载广播新模型缓存。
   - 授权撤销 / 模型删除 / 到期：后端 lookup 不再返回该模型 → 下次该在线玩家进服或 `/ysmplatform sync <玩家>` → `remove` 平台记录的那条 YSM auth → 若 `keep_unreferenced_models=false` 且清单无任何玩家再引用该模型 → 删除平台管理文件并移除清单项 → 合并重载触发 YSM 清理缓存 / 同步移除。模型仍被其他平台授权玩家引用时文件保留；服主自己放的文件永不删除。
4. 清单文件：`config/ysm_platform_server_manifest.json`，记录平台管理模型（平台 id / name / version / sourceType / size / sha256 / 相对路径 / YSM 模型 ID / 更新时间）与每个玩家 UUID 的平台已授予 YSM 模型 ID 集合；不保存 API Key。清单损坏 → 备份为 `.corrupt-<时间>.bak` 并从空清单开始，不删任何已有模型文件（平台目录下原文件会被视为非平台管理文件拒绝覆盖，需服主确认清理）。

## 8. 已验证范围与仍需手动验收

**已自动化 / 本机验证**：
- `mc_gradle clean` + `build` **BUILD SUCCESSFUL**；JUnit **64 passed**（0 failed / 0 skipped）：配置读取 / 新默认值 / 脱敏；HTTP lookup 完整元数据严格解析；下载成功 / 外链不发送 Key / 跟随外链重定向 / 平台不跟随重定向 / 错误 SHA / 错误 YSGP 头 / 大小不符 / 401 不含 Key 与响应体 / 超大拒绝；清单持久化 / 损坏备份 / 部分 JSON；新模型原子放置 + 清单 + 异步重载完成后授权、已有正确文件复用、作者更新原子替换、失败保留旧模型、并发去重、批量合并重载、授权撤销 / 引用保留 / `keep_unreferenced_models`、三项开关、不覆盖不删除服主文件、rescan 损坏与清理、重载失败 / 忙重试降级、YSM 未加载零下载、非法元数据保留旧授权；管理员命令权限 / sync / rescan / status / 离线守卫 / Key 不打印。
- 后端全量 **139 passed, 46 warnings**（原 135 + `tests/test_stage3b_server_download.py` 4 项）；客户端未改，强制重跑 **51 passed + 1 skipped**。
- 真实 **Forge 1.20.1-47.3.0 正式 Installer 专服 + 实际 YSM 2.6.5 jar**（临时目录，用后清理）：YSM 成功加载并生成 `config/yes_steve_model/{custom,auth,builtin,cache}`；放入真实 `.ysm` 模型到 `auth/ysm-platform/platform-3.ysm` 后 YSM `cache/server` 26 → 27；RCON 验证 `ysm model reload` 控制台可用、约 1s 异步完成、`ysm auth <player> add "ysm-platform/platform-3.ysm"` 带引号模型 ID 才通过参数解析（未装引号报 trailing data；无在线玩家时返回 No player was found）。Phase 3B `0.2.0` 上执行 `/ysmplatform status` 显示 YSM 已加载 `2.6.5-forge+mc1.20.1`、平台管理模型=1、开关均 true；`/ysmplatform rescan` 删除清单中无引用的平台模型文件，触发一次真实 YSM 重载，约 1 秒捕获完成；随后状态 `平台管理模型=0`、`待/刷新中等待=0`、`重载进行中=false`，日志无错误，YSM `cache/server` 回到 26；`/ysmplatform reload` 正常重读并补齐配置新键。

**必须由你在真实专服手动验收（本机未完成 / 无法替代）**：
1. 真实正版玩家图形客户端进入 Forge 1.20.1 专服触发 `PlayerLoggedInEvent` → 平台后端真实 API Key 查询（私有模型需已授权该 UUID）→ 服务端异步下载校验并放置 `config/yes_steve_model/auth/ysm-platform/platform-<id>.ysm` → 日志出现 `平台管理模型已就绪` / `已自动授予...`，另一在线 OP 收到摘要；真实玩家能选择 / 使用授权模型，未授权玩家不能选择该 auth 模型。
2. 安装真实 `client-mod` 0.2.0 的玩家进服后，YSM 2.6.5 原生同步把服务端模型送到客户端并在另一客户端可见 / 可用；重点观察 issue #444（同步中 / 0 字节）；本模组不伪造协议、不保证上游同步修复。
3. 作者上传新版本 / 替换模型（版本 + 哈希变化）→ `/ysmplatform sync <在线玩家>` 或不进服等待 TTL 后下次进服 → 服务端替换、重载、玩家看到新版本；撤销授权 / 删除模型 → `remove` 后玩家不再能选，且无引用文件被清理；服主手动放在 `auth/` 或 `custom/` 的文件 / YSM 授权不被删除。
4. `/ysmplatform sync <在线玩家>`、`rescan`、`reload`、`lookup` 的游戏内聊天反馈（RCON 已验证控制台命令与脱敏输出；真实玩家聊天异步最终摘要需游戏内确认）；Forge 47.4.x 可选验证。
