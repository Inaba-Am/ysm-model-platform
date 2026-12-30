# 阶段三调研：Forge 1.20.1 服务端模组 / 兼容层（路线纠正后）

> 调研日期：2026-12-30；**Phase 3A 实施后更新**：原「Paper/Spigot 1.20.1 服务端插件（`server-plugin/`）」路线**已取消并物理删除**（独立清理提交 `28b2a66`；仅由它使用的后端 `include=version` 增量与测试已回退）；阶段三现为 **Forge 1.20.1 服务端 + YSM 2.6.5 模组 + 本平台 Forge 服务端模组 `server-mod/`（modId `ysm_platform_server` 0.1.0，Forge 47.3.0 基线）**，**Phase 3A MVP 已实现**（仅进服查询 / 缓存 / 安全日志 / 可选仅提示在线 OP / `/ysmplatform lookup|status|reload`；不下载 / 不放置服务端模型、不执行 `/ysm`、不改 `client-mod/`、不开自定义通道、不伪造 YSM 协议、不做 DRM）。下文第 1–2 节为调研结论，第 3 / 5 节标注实际实现与后续可选，第 6 节为用户已确认答复与仍待手动验收项，第 8 节为 Phase 3A 实现与验证记录。
>
> 安全模型：**防小人不防君子，不做 DRM / 不做强控**。平台负责按正版 UUID 查询授权、客户端凭独立客户端令牌下载授权模型并落到本地 YSM 目录提示；模型一旦到服务端或客户端本地，服主 / 玩家如何复制、分发、修改，平台不做 DRM。平台自身 API 权限（lookup 必须 `X-API-Key`、非公开模型不通过公开接口泄露、客户端令牌 UUID 校验）继续保留。
>
> 边界：只面向正版在线 Forge 服务器（`online-mode=true`，服务端 UUID 可信）；**不研究、不伪造、不发送 YSM 网络数据包 / 频道 / payload**；同服玩家能否看到彼此模型依赖 YSM 原生服务端机制；**不自动执行 `/ysm` 指令**（除非后续确认安全且由服主显式配置，默认不执行）；**不做客户端广播**；不做平台支付 / 订单 / 抽成。

## 0. 结论摘要

1. **Forge 1.20.1 服务端模组可行**：使用官方 MDK 的 ForgeGradle 6.x / Gradle 8.x / **JDK 17**，产物是 Forge 通用 jar（universal jar），可单独作为服务端模组安装；建议新建独立模块（如 `server-mod/`，modId 建议 `ysm_platform_server`），**不要**塞进现有 `client-mod/`。服务端专用模组在 `mods.toml` 使用 `displayTest="IGNORE_SERVER_VERSION"`（或等效扩展点）避免未装该模组的客户端显示红叉；通过 `gradlew runServer` 或正式 Forge 安装器 `--installServer` 在专用服务器运行。
2. **YSM 2.6.5 Forge 1.20.1 存在原生服务端模型同步**：官方 Modrinth 项目说明写明“玩家进入服务器时，服务端会自动把模型同步到玩家电脑”；服务端启动会生成 `config/yes_steve_model/`（含 `custom/`、`auth/`、`cache/` 等），把模型放到服务端 `config/yes_steve_model/custom/`（无需授权）或 `config/yes_steve_model/auth/`（需 `/ysm auth` 授权）后，由 YSM 服务端扫描、准备缓存并原生分发给客户端；**其他客户端不需要手动预先放置同一个 `.ysm` 才能看到使用该模型的玩家**（前提是 YSM 服务端同步正常工作且客户端安装 YSM）。如果模型只存在于某玩家本地目录（例如阶段二客户端把模型下到自己的 `config/yes_steve_model/custom/ysm-platform/<uuid>/`），YSM 默认是**服务端 → 客户端**下发，不会把本地模型自动上传到服务端；其他没装该模型的客户端无法看到该模型（除非服主也把它放到服务端 YSM 目录或客户端各自已有）。
3. **原生同步 2.6.5 专服存在未关闭的可靠性问题**：官方 issue #444（2026-10-03 创建，仍 open）报告 YSM `2.6.5-forge+mc1.20.1` 在专用服务器上出现“索引传成功、`cache/server` 已生成，但客户端 `cache/client` 0 文件、永久卡在同步中”，在 Linux 容器与本地 Windows 服务端均复现，根因尚未公布。该 issue 环境是 `online-mode=false`，但机制相同，正版在线服也必须实机验证。**因此不能把“服务端原生同步”当成平台保证**；降级方案见第 5 节。
4. **YSM 有服务端命令，但没有发现适合平台自动调用的安全“单玩家刷新 / 提示”命令**：`/ysm model reload`（OP ≥ 2）会重扫全部模型并向在线玩家分发变更，是全局操作；`/ysm auth`（OP ≥ 2）修改 YSM 自身的模型授权；`/ysm model set`（OP ≥ 2，可选 `ignore_auth`）会强制切换玩家模型（平台明确不做自动切模）。`/ysm ping` 无权限要求但只做版本检查且仅玩家可执行。**结论：平台模组 MVP 默认不自动执行任何 `/ysm` 指令**；后续如允许，只能由服主显式配置，且优先考虑仅“模型新增/更新后重载”之类的显式开关，默认关闭。
5. **可选“服务端下载 / 准备授权模型到 YSM 目录”目前缺少后端接口，Phase 3A 不做**：现有 `GET /api/users/lookup/{uuid}`（`X-API-Key`）只返回 `{id,name}` 元数据（Paper 时期的 `include=version` 已随清理回退），不返回下载地址 / 文件内容；现有下载接口分别要求用户 JWT 或客户端令牌，**服务端模组的 API Key 不能直接下载**。如未来要做可选服务端准备，需要后端新增“仅 API Key + 目标 UUID 的有效授权”受控下载契约，并做哈希 / 大小 / 原子写 / 路径白名单；默认关闭、由服主显式确认写 `custom/` 的风险，平台不自动 `/ysm auth`，`/ysm model reload` 仅可作为未来显式配置且默认关闭，本阶段不实现。**已实施的 Phase 3A 最小 MVP** = 服务端进服查询 / TTL 缓存 / 安全日志 / 可选仅提示在线 OP / 管理员命令与状态；不下载、不改 YSM 目录、不执行 `/ysm`、不改 `client-mod/`、不开自定义通道。

## 1. Forge 1.20.1 服务端模组构建与运行要求

### 1.1 构建矩阵（官方文档 + 仓库现有 `client-mod` 实测基线）

| 项 | 要求 / 结论 | 依据 |
| --- | --- | --- |
| 平台 | Minecraft **1.20.1** + **Forge 47.x**（MCP / official mappings 1.20.1 线；不是 NeoForge） | 阶段二 `client-mod` 已使用 `net.minecraftforge.gradle` **6.0.54** + Forge **1.20.1-47.3.0**；官方 [Forge 1.20.1 Getting Started](https://docs.minecraftforge.net/en/1.20.1/gettingstarted/) |
| JDK | **必须 JDK 17（64 位）**；Gradle 8.8 + ForgeGradle 6；foojay 0.7.0 自动获取或复用本机 JDK 17 | Forge 官方文档 Prerequisites 明确 Java 17；现有 `client-mod` 同款工具链已构建通过 |
| Gradle wrapper | 沿用 `client-mod` 的 **Gradle 8.8** wrapper；仓库不写任何本机 JDK 路径（`JAVA_HOME` / 用户级 `org.gradle.java.home` / foojay） | `client-mod/gradle/wrapper/gradle-wrapper.properties` |
| 构建插件 | `id 'net.minecraftforge.gradle' version '6.0.54'`；`minecraft { mappings channel: 'official', version: '1.20.1' }`；`minecraft "net.minecraftforge:forge:1.20.1-47.3.0"`；`jar.finalizedBy('reobfJar')` | `client-mod/build.gradle`（已在本仓库构建成功，可直接作为新模块模板，避免手工猜测版本） |
| 测试依赖 | JUnit 5.10.2（纯 Java 单元测试可脱离 Minecraft 启动）；如需 mock Forge/MC 类可后续评估，但服务端模组核心（HTTP / 缓存 / 限流 / 配置解析）应像现有插件思路一样与 Forge 类解耦 | `client-mod/build.gradle` 的 `testImplementation 'org.junit.jupiter:junit-jupiter:5.10.2'` 已验证 |
| 产物 | `build/libs/<name>-<version>.jar`；`reobfJar` 后放入服务端 `mods/`。建议服务端模组独立版本号（如 0.1.0）与独立 modId | Forge 文档 Building and Testing |
| 元数据 | **`src/main/resources/META-INF/mods.toml`**（1.20.1 Forge 格式，非 NeoForge 的 `neoforge.mods.toml`）：`modLoader="javafml"`、`loaderVersion="[47,)"`、`license`、`[[mods]] modId/version/displayName/description`；依赖 `forge` `versionRange="[47,)"`、`minecraft` `versionRange="[1.20.1,1.21)"`（或 `[1.20,1.20.2)`，与现有客户端一致） | 官方 [The Mod Files](https://docs.minecraftforge.net/en/1.20.1/gettingstarted/modfiles/)；现有 `client-mod/src/main/resources/META-INF/mods.toml` |

### 1.2 通用 jar（universal jar）与“服务端 / 客户端是否共用”

- Forge 1.20.1 的 `jar` 任务默认生成单个 **universal jar**，同一 jar 可被物理客户端、集成服务器、专用服务器加载；Forge **没有**强制把客户端与服务端拆成两个 jar（ForgeGradle 可以按 source set 拆，但 MDK 默认不是）。官方 Sides 文档明确讨论 “single universal jar for client and server mods”。引用：[Sides in Minecraft](https://docs.minecraftforge.net/en/1.20.1/concepts/sides/)。
- **现有 `client-mod/` 就是一个 universal jar 形态的仅客户端模组**：主类 `YsmClient` 注册 `ModConfig.Type.CLIENT`，并注册 `IExtensionPoint.DisplayTest` 返回 `IGNORESERVERONLY` + 始终接受；在专用服务器上加载不报错但不做任何事，客户端可以不要求服务端装它。
- **建议新服务端模组单独一个 universal jar，不与现有客户端模组合并打包**：
  - 服务端模组安装在服务端 `mods/`，客户端不需要安装；客户端未安装时不应显示红叉 → `mods.toml` 的 `[[mods]]` 设 `displayTest="IGNORE_SERVER_VERSION"`（官方 Sides 文档：“use this if you're a server only mod”），或在代码中像现有客户端模组一样注册 `IExtensionPoint.DisplayTest` 并返回等价的“忽略服务端版本”语义。
  - 服务端模组的主代码只能引用服务端 / 通用类（如 `net.minecraft.server.*`、`net.minecraftforge.event.entity.player.PlayerEvent`、`net.minecraftforge.eventbus.api.SubscribeEvent` 等）；**禁止**在通用代码里引用 `net.minecraft.client.*` 或任何屏幕 / 渲染类，否则专用服务器加载会崩溃。若未来确实做“服务端+客户端一体通用 jar”，所有客户端类必须经 `DistExecutor` / `FMLEnvironment.dist` 严格隔离且 `displayTest` 改为 `MATCH_VERSION` 语义——本轮不建议，保持两模组独立（客户端 = 现有 `ysm_platform_client`，服务端 = 新模块），不需要共享代码；若共享 DTO 可抽纯 Java 公共库或复制少量纯数据类。
- 结论：**可共用 universal jar 构建形式，但不要共用同一个 jar 交付**；服务端模组独立构建 / 独立安装 / 独立升级，避免影响已验收的 `client-mod/` 0.2.0。

### 1.3 专用服务器运行方式

- **开发期（MDK）**：`gradlew runServer`；首次需要在运行目录（`client-mod` MDK 是 `run/`，新模块可设 `run/server/` 或独立目录）接受 `eula.txt`（`eula=true`），之后可本地 `localhost` 连接。官方 Getting Started 明确 `runServer` 会先生成 EULA 后退出一次。服务端主代码必须通过专用服务器测试（Forge 文档特别提醒 one-sided mods 也要在 dedicated server 验证）。
- **正式服务器**：
  1. 安装 JDK 17（Windows / Linux x64）；
  2. 在空服务端目录运行 Forge 1.20.1 安装器：`java -jar forge-1.20.1-<build>-installer.jar --installServer`（无图形界面；生成 `libraries/`、`run.sh` / `run.bat`、`user_jvm_args.txt` 等；也可用 MDK 生成的分发包）；
  3. 将 `ysm-2.6.5-forge+mc1.20.1-release.jar`（YSM 服务端，Windows/Linux x64 支持；官方 Modrinth 项目说明 macOS / Android 不支持服务端）与本平台新服务端模组 jar 一起放入 `mods/`；
  4. `server.properties` 设 `online-mode=true`（正版在线，服务端 UUID 才可信）；同意 `eula.txt`；启动脚本运行（Windows `run.bat` 或 `java @user_jvm_args.txt @libraries/net/minecraftforge/forge/1.20.1-<build>/win_args.txt nogui`，Linux 对应 `run.sh` / `unix_args.txt`）。
- 版本配合：现有客户端钉选 Forge **47.3.0**；YSM 2.6.5 的 `mods.toml` 依赖 `forge [46,)`、`minecraft [1.20,1.20.2)`（已解包实际 Modrinth 1.20.1 jar 核对）。建议服务端模组开发与基线测试用 **47.3.0**（与客户端一致），并在 **47.4.x**（如 issue 中的 47.4.23）再验证一次，因 YSM 实际专服 bug 报告使用 47.4.23。Forge 47.4.x 与本模组 `versionRange="[47,)"` 兼容，但具体构建兼容性以实机为准。

## 2. YSM 1.20.1 Forge 服务端原生机制

### 2.1 目标版本与 artifact（必须区分 2.6.5 稳定版与 3.0 快照）

- 截至调研日，Modrinth `yes-steve-model` 项目 Forge + 1.20.1 的**最新正式版为 `2.6.5-forge+mc1.20.1`**（2026-04-22 发布；文件 `ysm-2.6.5-forge+mc1.20.1-release.jar`，63,269,843 字节，SHA-1 `151ac7b24da8beeca1a20864565743cfd77af286`）。实际解包核对 `META-INF/mods.toml`：`modId="yes_steve_model"`、`version="2.6.5-forge+mc1.20.1"`、`loaderVersion="[46,)"`、`forge [46,)`、`minecraft [1.20,1.20.2)`、可选 `tacz [1.0.2,)`，**单 jar 同时用于客户端与服务端**（无单独 server classifier；不是 Paper 插件）。
- **不要把 3.0 快照文档当成 2.6.5 行为**：官方 GitHub `YesSteveModel/YesSteveModel` 默认分支 `dev/1.20` 已出现 `3.0-snapshot1`（2026-12-06，jar `ysm-3.0-snap2-forge+mc1.20.1.jar`）及新版说明：配置文件改为 `<world>/serverconfig/ysm-server.toml`、旧 `config/yes_steve_model/custom` 与 `auth` 不再扫描、新目录 `<gameDir>/ysm/model` + 全局 `YSM_HOME/model`、`.mxc` 格式、按需分发、`RestrictedAuth` 等，且文档自己标注“**快照版尚不稳定，部署需谨慎**”。阶段三应**钉选 2.6.5 稳定版**；未来如要兼容 3.0 需单独评估，不能混用两套目录 / 配置 / 行为。
- 2.6.5 官方 Wiki（[安装使用](https://ysm.cfpa.team/wiki/install/)、[模型格式](https://ysm.cfpa.team/wiki/type/)、[配置](https://ysm.cfpa.team/wiki/config/)、[相关指令](https://ysm.cfpa.team/wiki/command/)、[FAQ](https://ysm.cfpa.team/wiki/faq/)）及官方 Modrinth 项目说明是主要公开依据；另用 OpenYSM-D 第三方公开源码镜像（自述包含 YSM 2.6.5 源码，含同步兼容修改）只读核对 2.6.5 `ServerModelManager` / `ServerConfig` / 命令权限；**未分析、未记录 YSM 网络数据包 / 频道 / payload 格式**。

### 2.2 服务端模型目录与配置

- **稳定 2.6.5 服务端模型目录**（相对于服务端工作目录 / 游戏目录）：
  - `config/yes_steve_model/custom/`：放置自定义模型，**无需授权**即可使用；YSM 服务端会加载并分发给客户端。
  - `config/yes_steve_model/auth/`：放置需要授权的自定义模型；玩家只有被 `/ysm auth` 授权后才能选择 / 使用对应模型。
  - 同目录下还有 `cache/`（服务端 `cache/server/` 是预处理后的模型缓存、`cache/server_index` 是索引）、`export/`、内置模型解压目录（Wiki / issue 记录为 `builtin` 或 `built`，属于内置生成目录，**不要手工放模型**）、`blacklist.txt`（内置模型黑名单）。
  - 证据：官方 Wiki [模型格式](https://ysm.cfpa.team/wiki/type/) 写明 `config/yes_steve_model` 下 `custom`（无需授权）/`auth`（必须授权）/`cache`（“系统自动从服务端获取的加密模型文件缓存文件夹”）等；issue #444 的 2.6.5 专服实际启动日志列出 `config/yes_steve_model/{auth,builtin,cache,custom,export,blacklist.txt}`；OpenYSM-D 2.6.5 源码镜像 `ServerModelManager` 的目录常量 `FOLDER=config/yes_steve_model`、`CUSTOM=custom`、`AUTH=auth`，`nativeLoadModels` 扫描 `CUSTOM` 与 `AUTH`（文件夹格式含 `ysm.json` 或 `.ysm` 文件）；第三方同步模组 SkySync README 也说明“放进服务器的 `config/yes_steve_model/custom/`，由 YSM 自己同步给所有人”。
  - 平台模型是加密 `.ysm` 文件；放服务端时建议直接放到 `config/yes_steve_model/custom/` 或 `auth/`（也可放子目录；稳定 2.6.5 源码对 `.ysm` 文件名取相对路径作为模型 ID，具体 model_id 以 YSM 扫描结果 / `/ysm` 补全为准，**不要硬编码猜测**）。
- **服务端配置文件（2.6.5 稳定版）**：官方 Wiki [配置](https://ysm.cfpa.team/wiki/config/)：`config/yes_steve_model-common.toml`（通用 / 客户端通用配置）与 `<世界存档目录>/serverconfig/yes_steve_model-server.toml`（2.3.0 之后；服务端配置热重载，无需重启）。2.6.5 专服 issue 也以 `world/serverconfig/yes_steve_model-server.toml` 为准。服务端配置包含 `DefaultModelId`、`DefaultModelTexture`、`CanSwitchModel`、`ClientNotDisplayModels`，以及 `[server_scheduler]` 的 `ThreadCount`、`BandwidthLimit`（服务端分发模型时每玩家带宽 Mbps，默认 5）、`PlayerSyncTimeout`、`LowBandwidthUsage`、`AcceptSoundFX`。这些说明 **YSM 服务端本身就承担模型分发 / 同步**；`BandwidthLimit` 等会影响首次同步速度，大量模型时不能假设瞬间完成。
- **3.0 快照（勿混用）**：默认分支新版说明称旧 `config/yes_steve_model/custom` / `auth` 废弃、新目录 `<gameDir>/ysm/model` 与 `YSM_HOME`、新配置 `<world>/serverconfig/ysm-server.toml`、新 `.mxc`；且快照不稳定。阶段三按 2.6.5 稳定版调研，若用户实际服务器换版本需重新验证。

### 2.3 同服其他客户端如何看到某玩家模型

- **YSM 服务端原生同步方向是 服务端 → 客户端**：
  - 官方 Modrinth 项目说明：自动同步客户端模型——“When players enter the server, the server will automatically synchronize the models to the player's computer”；模型授权功能只允许 OP 授权后的模型被玩家使用。
  - 官方 Wiki 安装 / FAQ 说明玩家首次进入服务器需要等待约十几秒模型同步（时间随服务端模型数量变化）；`BandwidthLimit`、`PlayerSyncTimeout` 都是服务端分发参数。
  - issue #444 的服务端目录证据：YSM 2.6.5 专服启动时 `config/yes_steve_model/cache/server/` 生成 26 个缓存文件（17.19 MB），正常会话时客户端 `cache/client/<会话>/` 完整收到 26 个文件；故障时只有索引到达、模型数据 0 文件。
- **因此**：
  - 若模型文件放在**服务端** `config/yes_steve_model/custom/`（或 `auth/` 且有 YSM 授权），并让 YSM 扫描到（启动时已加载 / 服主执行 `/ysm model reload` / 重启），YSM 服务端会把它同步给连接的客户端；**其他客户端不需要事先在自己电脑上放过这个 `.ysm`**（前提：客户端装有 YSM、服务端同步正常）。玩家选择使用哪个模型仍由 YSM 的模型选择 / 授权机制决定；平台不控制、不自动切模。
  - 若模型**只在某玩家本地**（阶段二 `client-mod` 下载到该玩家 `config/yes_steve_model/custom/ysm-platform/<uuid>/`），YSM 服务端不会因为该玩家用了本地模型就自动把它上传分发；其他客户端如果本地没有该模型、服务端也没有，则无法渲染该模型，只能看到默认模型 / 404 等降级表现。**“玩家各自下载自己的授权模型”只能保证本人可见，不能保证同服其他人可见**——这是旧路线与 Forge 路线最大的区别。
  - 稳定 2.6.5 的 `auth/` 授权语义：`/ysm auth` 控制玩家能否**选择 / 使用** auth 模型；旧版进服同步整体模型缓存，未获授权的玩家客户端也可能拿到 auth 模型缓存资源（官方 3.0 快照说明里新增 `RestrictedAuth=true` 才是“未授权禁止下载资源”的新机制；2.6.5 `ServerConfig` 源码镜像里无此配置）。因此 **不能把 YSM auth 当 DRM**；若服务端放 `custom/`，所有连接到该 YSM 服的客户端都可能拿到并使用该模型。这正是“防小人不防君子”的边界。
- **可靠性警告（必须实机确认）**：官方 issue #444（<https://github.com/YesSteveModel/YSM-Wiki-Issues/issues/444>，2026-10-03，open）报告 YSM `2.6.5-forge+mc1.20.1` 专用服务器（Linux amd64 JDK17 容器与 Windows 11 JDK17，Forge 47.4.23，online-mode=false）出现：
  - 服务端启动正常、`cache/server/` 26 个文件正常、`cache/server_index` 更新、`/ysm model reload` 成功；
  - 客户端收到索引但 `cache/client/<会话>/` 与 `cache/server/` 0 文件，永久“YSM 模型同步状态：同步中”；
  - 同一客户端 / 服务端以前有成功同步会话，之后多组参数（带宽、超时、线程、清缓存、reload、`-Duser.home`）均无效；截至记录时无官方修复结论。
  - 结论：**原生同步在目标正版在线 Forge 服务端 + 真实多客户端环境未验证前，不能作为平台功能的唯一依赖**；平台必须准备第 5 节降级方案。另官方 Modrinth 说明 YSM 服务端仅支持 Windows AMD64 / Linux AMD64（macOS、Android 不支持服务端）。

### 2.4 YSM 服务端命令与权限（2.6.5 稳定线）

官方 Wiki [相关指令](https://ysm.cfpa.team/wiki/command/)（当前 FAQ 确认最新正式版 2.6.5）与 2.6.3–2.6.5 命令实现（OpenYSM-D 2.6.5 源码镜像核对权限级别）列出：

| 命令 | 权限 | 作用 / 风险 | 平台模组是否应自动调用 |
| --- | --- | --- | --- |
| `/ysm model reload` | OP ≥ 2（`hasCommandPermission(source, 2)`） | 服务端重扫全部模型目录，重建缓存并向在线客户端下发变更（YSM 自身全局重载 + 同步） | ❌ 默认否。全局操作，可能造成带宽 / 卡顿；仅在未来服主显式开启并在模型文件变更后节流调用，或由服主手动执行 / 重启 |
| `/ysm auth <targets> add\|remove <model_id>`、`/ysm auth <targets> all\|clear` | OP ≥ 2 | 修改 YSM 玩家授权状态（目标为在线玩家选择器；`add` 校验模型存在），并通知 YSM 客户端 | ❌ 默认否。平台授权与 YSM 授权是两套状态；自动映射需明确策略与实机验证，不能让平台模组静默扩权 / 撤权 |
| `/ysm model set <targets> <model_id> <texture_id> [ignore_auth]` | OP ≥ 2 | 强制指定玩家模型 / 材质；`ignore_auth=true` 可无视 YSM 授权 | ❌ 禁止：平台边界明确“不自动切模” |
| `/ysm model disable <players> <true\|false>` | OP ≥ 2 | 禁用 / 启用玩家模型显示 | ❌ 不需要 |
| `/ysm play <players> <animation>` | OP ≥ 2 | 强制玩家播放动画 | ❌ 不需要 |
| `/ysm ping` | 无权限要求（仅玩家执行） | 返回版本并触发 YSM 握手检查，不授予授权、不刷新全服模型 | ❌ 非平台所需 |
| `/ysm molang execute <player> <expr>` | OP ≥ 2（2.6.5 存在；3.0 快照已移除） | 服务端向客户端下发并执行 Molang 表达式 | ❌ 安全敏感，绝不使用 |
| `/ysm export` 等 | OP ≥ 2（服务端能力随版本不同；3.0 快照说明专服不支持导出） | 导出 `.ysm` 等 | ❌ 平台不依赖 |

- **明确结论**：YSM 2.6.5 专服**确实有** `/ysm` 原生命令与权限体系（不是“没有命令”）；但**没有发现**一个既能“只提示 / 只刷新某个玩家的授权模型”又无全局副作用、且适合平台默认自动调用的安全命令。`/ysm model reload` 是所有在线玩家范围的全局重载 / 同步，`/ysm auth` 会直接改变 YSM 自身授权，`/ysm model set` 涉及自动切模。**平台模组默认不自动执行任何 `/ysm` 指令**；未来若提供可配置项，只允许服主显式填写 / 开启并自行承担 YSM 版本差异；默认空 / 关闭。
- 注意：以上源码级结论来自第三方 OpenYSM-D 公开镜像（可能包含社区同步兼容修改，不等同官方二进制）；官方 Wiki 命令表与 issue 日志作为交叉印证。实际命令行为（尤其权限、模型 ID、reload 耗时）需在目标 Forge + YSM 2.6.5 服务端人工确认。

## 3. 本平台 Forge 服务端模组最小职责与可行性

### 3.1 模块定位与配置（✅ Phase 3A 已按此实现）

- **实际模块**：`server-mod/`，modId `ysm_platform_server`，版本 `0.1.0`，jar `server-mod/build/libs/ysm-platform-server-mod-0.1.0.jar`（约 53 KB），只装服务端 `mods/`；旧 `server-plugin/` 已物理删除，没有复用其任何 Paper/Bukkit 代码。构建：ForgeGradle 6.0.54 + Gradle 8.8 + JDK 17（foojay 0.7.0）+ official mappings 1.20.1 + Forge 1.20.1-47.3.0 + `reobfJar`；**47.3.0 为基线与冒烟版本；47.4.x 仅兼容说明 / 可选验证，未在本轮验证**。`gradle.properties` 无本机 JDK 路径；`JAVA_HOME` 或仓库外用户级 `org.gradle.java.home` + README JDK17 说明。
- `META-INF/mods.toml`：modId `ysm_platform_server`、version `0.1.0`、`displayTest="IGNORE_SERVER_VERSION"`、依赖 forge `[47,)` / minecraft `[1.20.1,1.21)`；`pack.mcmeta` pack_format 15；主类 `@Mod("ysm_platform_server")` 仅当 `FMLEnvironment.dist == Dist.DEDICATED_SERVER` 时注册 FORGE EVENT_BUS 与运行时，物理客户端 / 集成服务器仅打印禁用说明、不读配置 / 不查询 / 不开通道。主代码不引用任何客户端类或 YSM 类。
- **实际配置**（不是 ForgeConfigSpec；为支持 `/ysmplatform reload` 使用 Forge 自带 NightConfig TOML 读写 `FMLPaths.CONFIGDIR/ysm_platform_server.toml`，首次生成含中文注释默认文件；缺失键追加不覆盖既有值；坏值回退默认并产生不含 Key 值的配置提示；坏 TOML 异常只含异常类名，不回显含 Key 的行）：
  - `api_base_url = ""`（默认空 = 关闭后端查询；http/https 绝对地址，可带路径前缀，拒绝 userinfo / query / fragment）；
  - `api_key = ""`（默认空；只保存在文件与 `X-API-Key` 请求头；含空白 / 控制字符则拒绝并禁用远程查询；日志 / 命令 / 状态 / 异常 / `toString` 永不打印，`toString` 固定 `apiKey='***'`）；
  - `lookup_timeout_seconds = 3`（1..60）、`cache_seconds = 300`（0..86400）、`failure_cache_seconds = 15`（0..3600）；
  - `max_concurrent_requests = 2`（1..16）、`max_queued_requests = 32`（0..1024）；
  - `notify_ops = true`（成功后仅向在线 OP（权限等级 ≥2）发一行摘要；失败不通知；普通玩家 / 非 OP 不收；不广播）；
  - `require_online_mode = true`（**正版在线检查开关，默认安全**：`MinecraftServer#usesAuthentication()` 为 false 且开关 true → 启动 / reload WARN 明确 `online-mode=false` / `不支持离线 UUID，仅正版在线` / `已拒绝自动查询与管理员查询（不会伪造玩家 UUID）`，自动查询 / 管理员 lookup / status 探测全部拒绝；仅测试环境可显式 false，会额外警告不推荐）。
  - 没有实现 `download-authorized-models` / `auto-run-ysm-reload` / `enable-client-notify-channel` 等可选开关——这些功能本阶段不存在，不会用“看似可配置但实际不生效”的键误导服主。
- API Key 仅用于服务端 → 平台后端 lookup（`X-API-Key`）；**绝不**把 API Key、客户端令牌、网页 JWT 发给客户端或其他玩家；客户端令牌仍只在客户端本地会话文件，用于 `/api/client/*`；服务端不直读平台数据库。

### 3.2 进服查询与管理员命令（✅ Phase 3A 已按此实现，仅普通 lookup）

- 监听 Forge `PlayerEvent.PlayerLoggedInEvent`（`@Mod` 实例在 `MinecraftForge.EVENT_BUS` 注册 `@SubscribeEvent`，仅专用服务器；`event.getEntity() instanceof ServerPlayer`）。事件只在逻辑服务端触发；从 `ServerPlayer#getUUID()` 读取服务端会话 UUID（`online-mode=true` 下由正版验证生成），玩家名用 `getGameProfile().getName()`；**不读取任何客户端自报 UUID**。`ServerAboutToStartEvent` 初始化配置 / 运行时并生成默认配置；`ServerStoppingEvent` 关闭运行时与 HTTP 线程池。
- 若 `api_base_url` / `api_key` 未配置：启动日志输出脱敏摘要（`后端查询=未启用（...）`），进服静默不查询；若离线守卫拒绝：不查询、不伪造 UUID、只记录一次明确 WARN。
- 异步：JDK 17 `java.net.http.HttpClient` + 守护线程池在后台执行 `GET {api_base_url}/api/users/lookup/{uuid}`（**普通 lookup，不带 `include=version`；后端增量已随 Paper 清理回退**），请求头 `X-API-Key`、`Accept: application/json`、`User-Agent: ysm-platform-server-mod/0.1.0 (Forge 1.20.1)`；**禁止在服务端主线程 / 事件线程阻塞 HTTP**。回调切回 `MinecraftServer#execute(...)` 后再执行 OP 通知 / 命令回复；命令执行者回复用 `CommandSourceStack#sendSuccess(..., false)` 仅给执行者。
- 超时 / 缓存 / 失败降级：JDK `HttpClient` 连接与请求超时 = `lookup_timeout_seconds`；**不跟随重定向（`Redirect.NEVER`）**；响应体上限 1 MiB；成功 TTL `cache_seconds`、可缓存失败短 TTL `failure_cache_seconds`、同 UUID `CompletableFuture` in-flight 合并、固定并发线程池 + 有界队列（容量 0 `SynchronousQueue`）拒绝即 `RATE_LIMITED` 不缓存拒绝、`probe()` 使用 nil UUID 实时且不写缓存、`close()` 完成为 `SHUTDOWN`、清缓存、shutdownNow；统计 requests / successes / failures / cacheHits / deduplicated / rejected。Gson 严格校验返回 `uuid` 等于请求、`models` 数组、正整数 id、非空名称（忽略额外字段；后端当前只返回 id/name）；所有失败只写安全 WARN（不含 Key / 原始响应体），限流 / 回调异常同 UUID 60 秒日志节流；**不踢人、不阻止进服、不向普通玩家或 OP 发失败消息**；异常不会抛到服务端主线程。
- 结果用途（Phase 3A）：DEBUG 进服查询摘要日志；`notify_ops=true` 时切主线程仅向在线 OP（权限等级 ≥2）发送 `[YSM 平台] 玩家 <名>（<uuid>）进服查询成功：已授权 N 个模型：...`（0 个提示当前没有已授权模型；模型名清理 `§` / 控制字符并截断，最多展示 8 个；不发给普通玩家、不广播）；管理员命令查询；**不自动把查询结果改成 YSM 授权或模型选择**；不发任何自定义网络通道 / 客户端通知。
- 管理员命令（实际 `BrigadierCommands` + `AdminCommandHandler`）：`/ysmplatform` 注册 `.requires(source -> source.hasPermission(2))`，处理器再次校验权限等级 ≥2（无权限拒绝且零操作），控制台权限足够。子命令：
  - `/ysmplatform lookup <在线玩家名>`（`StringArgumentType.word`）：在线守卫未通过 → 明确拒绝 `online-mode=false` / `不支持离线 UUID，仅正版在线`；玩家不在线 / 后端未启用 → 提示；否则 `lookup(uuid,true)` 强制实时刷新，完成后主线程只回复执行者：玩家名 / UUID / 耗时 / `已授权模型（N 个）：` / ` - #id 名称`；空模型 / 失败安全提示；不通知其他 OP、不含 Key。
  - `/ysmplatform status`：版本 / 正版在线校验结果（通过 / 未通过 / 检查已关闭）/ 后端查询开关 / API 地址 / API Key 仅“已配置（已脱敏，不显示）/未配置”/ 超时缓存并发队列通知 OP / 缓存条目与统计 / 配置提示；通过且后端启用时异步 `probe()` 回报 `后端探测：可达，API Key 有效（HTTP 200，耗时 ... ms）` 或 `后端探测：失败 —— <安全原因>（耗时 ... ms）。已降级：不踢人、不阻止进服。`；离线校验未通过拒绝探测。
  - `/ysmplatform reload`：重读 TOML、重评在线守卫、重建服务并关闭旧服务 / 清缓存；格式或应用异常保留旧配置 / 旧服务并回复失败；成功回复脱敏摘要、缓存已清空、警告与配置提示。
- **没有实现**通用外部命令模板、可选 YSM 检测 / 版本、`ModList` 诊断等未确认项；不执行任何 `/ysm` 指令、不自动切模、不改 YSM 配置 / 授权 / 目录、不注册频道。

### 3.3 可选：服务端下载 / 准备授权模型到 YSM 模型目录

- **需求描述**：玩家进服由服务端查询其被授权模型，然后服务端把这些模型文件下载 / 准备到服务端 YSM 模型目录，让 YSM 原生同步给客户端；**只下载该玩家被授权模型，不批量拉全站**。
- **技术可行性（分层判断）**：
  1. **写文件到 YSM 服务端目录本身可行**：YSM 2.6.5 服务端扫描工作目录 `config/yes_steve_model/custom/` 与 `auth/` 下 `.ysm`（或含 `ysm.json` 的文件夹格式）；平台上传模型是 `.ysm`，可写入其中一个目录。写入需用临时文件 + 大小 / SHA-256 校验（平台返回 / 平台模型元数据）后原子改名，文件名 / 路径做白名单消毒（只允许受控相对路径与 `.ysm`，防目录穿越）；不覆盖服主自己放的未知文件，或只在带平台前缀 / 受管子目录内写；注意磁盘 / 带宽 / 模型大小（平台默认上传上限 20MB 可配置）与并发下载限流。
  2. **当前后端契约不足**：`GET /api/users/lookup/{uuid}` 只返回 `{id,name}`（Paper 时期的 `include=version` 已随清理回退）；`GET /api/models/{id}/download` 要求管理员 / 作者 / 已验证授权玩家的 **用户 JWT**；`GET /api/client/models/mine` / `/api/client/models/{id}/download` 要求 **客户端令牌 + X-Minecraft-UUID**；没有 API Key 可用的服务端下载接口。服务端模组不能拿客户端令牌 / JWT，也不能直读平台数据库。要做可选准备，**必须先扩展后端**，例如：
     - 新 API：服务端 API Key 鉴权的批量 / 单模型下载，入参目标正版 UUID + 模型 id（或 lookup 扩展返回受控下载凭据）；后端每次校验 `authorizations` 有效（active / 未到期 pending_revoke）+ 模型可用（active / taken_down / 未到期 pending_delete）+ 不泄露给未授权；返回 `sha256_hash,file_size,source_type` 与受控下载流 / 短时下载 token；外链模型是否允许平台代下载要单独政策（SSRF / 流量 / 外链变更）；限流、审计日志（只记录 uuid/model id，不记录 Key）。不能让普通用户或匿名拿到该 API Key 能力。
     - 风险：API Key 是服务器级凭证，持有者理论上可查 / 拉任意它知道 UUID 的授权模型（现有 lookup 已是任意 UUID 可查）；这是“服主可信”的边界，**不是 DRM**。若需更细粒度可后续做 per-server key 绑定/白名单，但不属于本阶段最小范围。
  3. **YSM 授权与可见性**：写入 `config/yes_steve_model/custom/` 的模型**无需 YSM 授权**，服务端会把资源同步给所有连入的 YSM 客户端，任何 YSM 玩家都可能选择 / 使用（不仅是平台授权玩家）——这直接符合“防小人不防君子”，但会绕过平台授权作为使用限制。写入 `config/yes_steve_model/auth/` 时，使用还要求 YSM `/ysm auth` 授权；平台授权不会自动变成 YSM auth，若自动调用 `/ysm auth` 属于平台边界禁止的“自动执行 `/ysm` 指令”（除非后续显式服主配置且验证）。因此，**写入 custom 还是 auth、是否自动授权、是否自动 reload，必须由服主明确决策**，不能平台默认悄悄做。
  4. **生效时机**：YSM 服务端启动时已扫描模型；运行中新增文件不会自动出现在 YSM 已加载模型列表（除非 YSM 有文件监听，未见依据）。需要服主手动 `/ysm model reload` 或重启服务器；平台模组**不能默认自动执行 `/ysm model reload`**。如果未来加可选开关，只应在服主显式开启后、在文件落盘成功后做节流（例如同一批变更合并、debounce）调用，且接受全局重载 / 在线玩家同步的带宽与卡顿风险；默认永远不执行。
  5. **平台 model id ↔ YSM model_id 映射**：平台模型 id 是数据库数字 id，YSM 模型 ID 来自服务端相对路径 / 文件名（不同 YSM 版本 / 路径规则可能不同）；写入文件名要避免冲突，授权命令 / 日志映射需用 YSM 实际扫描结果验证；不要凭猜测拼 `/ysm auth ...` 的模型 ID。MVP 不依赖此映射。
  6. **原生同步不可靠风险**：见第 2.3 节 issue #444；即使服务端文件 / 缓存就绪，客户端仍可能卡同步。该可选功能必须先在目标正版在线 Forge 47.x + YSM 2.6.5 + 多真实客户端环境验证原生同步（含 Windows / Linux 服务端），否则只能作为“文件已准备”不保证客户端可见，不能承诺同服可见。
- **已确认策略（Phase 3A 不实现，未来可选默认关闭）**：服务端自动下载 / 放置准备本阶段与 Phase 3A MVP 均不做；如未来要做，必须**默认关闭、由服主显式开启并确认写 `custom/` 下模型可能被本服 YSM 玩家拿到 / 使用的风险**，先补后端受控下载 API + 实机验证；平台不自动执行 `/ysm auth`，`/ysm model reload` 仅可作为未来显式配置且默认关闭，本阶段不实现。Phase 3A 实际只做查询 / 缓存 / 安全日志 / 可选仅提示在线 OP / 管理员命令与状态。

### 3.4 可选：通过本平台自有通道通知已装客户端模组的玩家触发同步

- Forge 1.20.1 原生 SimpleImpl（`NetworkRegistry.newSimpleChannel`、`SimpleChannel#registerMessage` / `messageBuilder` 等，官方 [SimpleImpl 1.20.1](https://docs.minecraftforge.net/en/1.20.1/networking/simpleimpl/)）是 Forge ↔ Forge 的可靠通道机制，比上一轮 Paper→Forge 路径自然；但仍需在**现有 `client-mod/`** 增加网络注册 / 版本协商 / handler / 测试（当前 `client-mod/` 0.2.0 是仅客户端 `IGNORESERVERONLY`，无任何频道）。服务端模组需注册自有命名空间频道（如 `ysmplatform:...`，**与 YSM 无关**，不猜测 / 不冒用 YSM 频道）。
- 好处：玩家进服后服务端可主动提醒客户端“现在触发一次同步”，不必等客户端进入世界默认逻辑；客户端当前本身已在进入世界时自动同步（阶段二），所以**不是必须**。若做，消息只包含简单版本号 / 动作（如 `SYNC_AVAILABLE`），**不得携带令牌 / API Key / 授权清单**；客户端收到后只能调度现有受令牌保护的同步流程（仍要 `/api/client/me`、UUID、下载校验；服务端触发不能绕过 UUID 校验、冷却与下载校验替换）；不接收任意命令、不执行 `/ysm`、不切模、不做广播；需要客户端与服务端模组版本兼容（显示 `MATCH_VERSION` 或自有版本字段协商）并更新 `client-mod` 版本 / 重新验收。
- **建议**：本阶段不做；列为后续可选，只有在查询 MVP + 真实双端环境稳定后再评估。

### 3.5 明确不做

- 不伪造 / 不实现 / 不发送 YSM 网络数据包 / 频道 / payload，不 import YSM 内部类 / 不依赖 YSM 私有 API；不注册与 YSM 同名或相似频道；不读取 / 改写 YSM 内部 capability、模型选择、授权状态（除非未来通过官方公开命令且服主显式配置，默认不执行）。
- 不自动切模、不自动执行 `/ysm model set` / `/ysm auth` / `/ysm moload execute` 等；不自动执行 `reload` 默认关闭。
- 不做客户端广播：不向非管理员 / 其他玩家广播某玩家的授权信息或模型列表；平台自有通道即使未来实现，也只服务端 → 对应已装模组客户端本人，不做全体广播。
- 不向客户端 / 其他玩家下发客户端令牌、网页 JWT、API Key；服务端只用 API Key 调 lookup。
- 不新增支付 / 订单 / 购买 / 抽成；不修改阶段一、二已有功能和数据。

## 4. “防小人不防君子”与平台接口安全边界

- **明确定位**：平台做授权查询、受控分发（凭客户端令牌 / UUID 校验）和本地落盘提示；**不做 DRM、不做本地文件加密之外的强控、不承诺模型到端后防复制 / 防分发 / 防修改**。服主 / 玩家对下载到服务端或本地的模型如何复制、分发、修改、在其他服务器使用，平台不负责也无法阻止；和本地局域网一样是信任边界。YSM 自身的 `.ysm` 加密只是 YSM 的原生格式，不等同平台 DRM。
- **服务端准备 / 缓存模型后的可见性**：若服主选择把模型放到 YSM 服务端目录（或未来平台服务端模组按服主配置下载到该目录），YSM 会按自身机制同步给连接的客户端，其他客户端可能看到 / 拿到模型资源；这是**服主的选择与 YSM 原生行为**，平台不负责 DRM，也不保证“只有被授权玩家能拿到文件”。`auth` + `/ysm auth` 只限制 YSM 能否选择使用，不是防提取；`RestrictedAuth` 是 3.0 快照新特性，不适用于 2.6.5。
- **平台自身接口仍必须保持的权限**（不得因“不做 DRM”而放开）：
  - `GET /api/users/lookup/{uuid}` 必须 `X-API-Key`（错误 / 缺失 / 禁用 401）；只返回有效授权且可用模型；不返回下载地址 / 本地路径 / 哈希 / 作者 / 授权详情；不提供给匿名 / 普通 JWT / 客户端令牌。
  - 非公开模型不得通过市场、公开作者页、公开封面等匿名接口泄露；下载地址 / 外链真实 URL / `local_path` / `sha256_hash` 等仍只给有权限者（现有 `/api/models/{id}/download`、`/api/client/models/{id}/download` 守卫保留）。
  - 客户端令牌只留客户端本地；独立客户端令牌 + `X-Minecraft-UUID` 校验（403 `client_token_uuid_mismatch`）继续保留；服务端 API Key 与客户端令牌 / 网页 JWT 严格分离；服务端模组不接收客户端令牌，也不向客户端或其他玩家下发令牌 / Key。
  - 若未来新增服务端下载接口：必须 API Key 鉴权 + 按目标 UUID 校验有效授权 + 只返回该 UUID 被授权模型（不批量导出全站 / 非公开目录），限流 / 审计 / 不记录 Key / 客户端错误不泄露外链；外链模型代下载需单独评估（SSRF、外链指向私有网络等）。即便如此，仍不改变“防小人不防君子”的定位。

## 5. 若 YSM 原生同步不可行 / 不可靠：降级方案与建议路径

### 5.1 最小实现路径（Phase 3A 已实施；Phase 3B 仍为可选未实现）

**Phase 3A（✅ 已实现于 `server-mod/` 0.1.0，2026-12-30；不依赖 YSM 原生同步成功，不改客户端、不改 YSM 目录）**：
1. 新建 Forge 1.20.1 服务端模组 `server-mod/`（独立 modId / universal jar / JDK17 / ForgeGradle 6.0.54 / Gradle 8.8），`displayTest="IGNORE_SERVER_VERSION"`；仅服务端逻辑，不引用客户端类。
2. 配置 `api-base-url`、`api-key` 等默认安全项；监听 `PlayerEvent.PlayerLoggedInEvent`，取 `ServerPlayer#getUUID()`（`online-mode=true` 服务端可信）。
3. 异步 HTTP `GET /api/users/lookup/{uuid}`（普通 lookup，无 `include=version`）+ `X-API-Key`；超时 / TTL 缓存 / 失败短缓存 / 同 UUID 去重 / 并发限流 / 响应校验 / 失败安全降级（不踢人、不卡主线程、不刷屏、无 Key 日志）。
4. 结果只用于：受权限管理员命令查询、查询日志 / 在线状态统计、可选仅向管理员 / OP 提示；**不自动执行任何 `/ysm` 指令、不自动切模、不改 YSM 配置 / 授权 / 目录、不广播**。
5. `status` / `reload` / `lookup <player>` 管理员命令（本平台命令，OP 权限等级 ≥2；未实现可选 YSM 检测 / 版本诊断；未实现通用外部命令模板）。
6. 单元测试（39 项：配置 7 / HTTP lookup 13 / 命令 9 / 运行时与离线守卫 10）+ clean build 成功；真实 Forge 1.20.1-47.3.0 专用服务器 `runServer` 冒烟 + RCON 执行控制台命令通过（详见第 8 节）。

**Phase 3B（可选，用户已确认本阶段不做、默认关闭；不阻塞 3A）**：
- B1. 服务端模型准备：先补后端 API Key 受控下载契约与测试 → 服务端模组默认关闭的 `download-authorized-models` → 临时文件校验 / 原子写 / 只写平台受管子目录 / 仅下载该 UUID 有效授权模型 → 服主选择写 `custom` 或 `auth`；默认不自动 `/ysm auth`；`/ysm model reload` 默认不自动，仅服主显式开启或手动 / 重启；必须在正版在线 Forge + YSM 2.6.5 多真实客户端验证原生同步（issue #444 回归）。
- B2. 自有客户端通道：仅在需要即时触发 / 状态提示时，升级 `client-mod` 与新增服务端模组 SimpleChannel（版本化、只触发同步、无令牌），重新跑客户端测试与真实双端验收；不是 MVP 必需。

### 5.2 原生同步不可行 / 不可靠时的降级方案（明确写入边界）

- 服务端模组只做 **进服查询 / 记录 / 管理员状态与通知**；不尝试自动下载或自动执行 `/ysm`。
- 客户端各自通过现有阶段二流程（独立客户端令牌 + UUID 校验 + `/api/client/models/mine` + 下载校验替换 + 提示）下载自己的授权模型到本地 YSM 目录，本人可见（重启 / 重载 YSM 后手动切换）。
- 同服可见性由**服主自行处理**：  
  - 服主把模型文件（平台导出的 `.ysm`）手动放到服务端 `config/yes_steve_model/custom/`（所有 YSM 玩家可用）或 `auth/`（另需 `/ysm auth`），由 YSM 原生机制同步（若原生同步故障，则等待上游修复 / 降级 / 改用其他服主方案，不伪造协议）；或  
  - 其他客户端自己也安装 / 下载同模型到本地；或使用 YSM 原生方式（服主在服务端放模型后手动 `/ysm model reload` / 重启、必要时手动 `/ysm auth`）。
- 平台不承诺“同服互相可见”作为授权控制或强制功能；**同服可见性不是平台防泄露的保证**，只是 YSM 原生行为与服主配置的结果。

## 6. 用户确认答复与仍待手动验收项

### 6.1 已确认答复（2026-12-30，已落实）

1. **旧 Paper 路线**：`server-plugin/` **物理删除**（独立清理提交 `28b2a66`，`git rm -r server-plugin/`，不重写 git 历史）；后端 `include=version` 增量仅由旧 Paper 插件使用，无其他调用方，已回退（恢复原 `{uuid,models:[{id,name}]}` 契约并删除仅测该增量的 3 项测试）。
2. **模块名 / modId**：使用 `server-mod/`，modId `ysm_platform_server`（已实现，版本 0.1.0）。
3. **Forge 基线**：Forge **47.3.0**（与客户端一致）；47.4.x 仅做兼容说明 / 可选验证，不阻塞（本轮未验证 47.4.x）。
4. **MVP 范围**：接受 **Phase 3A**——只做服务端查询 / 缓存 / 日志 / 管理员命令与状态；不下载 / 不放置服务端模型；不自动执行 `/ysm`；本阶段不改 `client-mod/`；不做自定义通道 / 客户端广播；不伪造 YSM 协议；不做 DRM。
5. **后续可选服务端模型准备**：MVP 不做。以后若做，**默认关闭**、需服主显式开启并确认写 `custom/` 下模型可能被本服拥有 YSM 的玩家拿到 / 使用的风险；平台不自动执行 `/ysm auth`；`/ysm model reload` 仅可作为未来显式配置且默认关闭，本阶段不实现。
6. **自有通道通知**：MVP 不做；只依赖已装客户端模组现有进服同步逻辑。
7. **真实环境验收**：当前没有多台真实客户端 + 专服验收环境；YSM 原生同步与 issue #444 风险记录为“**待真实环境手动验收**”，不阻塞 Phase 3A MVP。

### 6.2 仍待手动验收 / 未验证项

- 真实正版玩家图形客户端进入 Forge 专用服务器触发 `PlayerEvent.PlayerLoggedInEvent` 后的后端查询日志与在线 OP 聊天栏摘要（事件 / 异步 / 主线程投递由单元测试覆盖；本机仅跑无头专用服务器 RCON 冒烟）。
- 真实 Forge 专服 + 真实 FastAPI 后端的 API Key 探测（`status` 200/401/后端停止降级）与在线玩家 `lookup <player>` 端到端（HTTP 行为由 mock HTTP 测试覆盖；Forge 冒烟只覆盖默认空配置）。
- Forge 47.4.x 兼容性（可选，不阻塞）。
- YSM 2.6.5 专用服务器原生同步 + 多台真实客户端 + issue #444 回归（记录为待真实验收；Phase 3A 不依赖原生同步、不写 YSM 目录、不执行 `/ysm`）。
- 后续可选服务端模型准备 / 自有客户端通道均未实现、不在本阶段验收；真实 Microsoft OAuth 与阶段二图形客户端 + YSM 手动验收仍按原清单。

## 7. 参考来源与证据等级

| 来源 | 用途 / 证据等级 |
| --- | --- |
| 官方 Forge 1.20.1 文档 [Getting Started](https://docs.minecraftforge.net/en/1.20.1/gettingstarted/)、[The Mod Files](https://docs.minecraftforge.net/en/1.20.1/gettingstarted/modfiles/)、[Sides](https://docs.minecraftforge.net/en/1.20.1/concepts/sides/)、[SimpleImpl](https://docs.minecraftforge.net/en/1.20.1/networking/simpleimpl/) | 官方：JDK17、MDK/Gradle、`mods.toml`、universal jar、`displayTest` server-only、`Dist`/`DistExecutor`、事件/网络 API；一手 |
| 官方 YSM Wiki：[安装使用](https://ysm.cfpa.team/wiki/install/)、[模型格式](https://ysm.cfpa.team/wiki/type/)、[配置](https://ysm.cfpa.team/wiki/config/)、[指令](https://ysm.cfpa.team/wiki/command/)、[FAQ](https://ysm.cfpa.team/wiki/faq/) | 官方：需双端安装；`config/yes_steve_model/{auth,custom,cache,builtin?,export}`；`custom` 无需授权 / `auth` 需授权；服务端配置与分发参数；命令及 OP2 / ping 无权限；一手（部分 Wiki 页面较旧，但 FAQ 确认最新正式版 2.6.5） |
| 官方 Modrinth 项目 `yes-steve-model` 说明 + `2.6.5-forge+mc1.20.1` 文件（`ysm-2.6.5-forge+mc1.20.1-release.jar`，63,269,843 bytes，SHA-1 `151ac7b24da8beeca1a20864565743cfd77af286`） | 官方发布渠道：正式版 2.6.5 单 universal jar；项目说明“自动同步客户端模型 / OP 授权 / Windows、Linux 服务端支持”；已实际解包核对 `META-INF/mods.toml`（modId/version/依赖） |
| 官方仓库 `YesSteveModel/YesSteveModel` 默认分支 `dev/1.20` 的 `docs/snapshot-release-notes/server-admins.md`、`players.md` 与 Release `3.0-snapshot1` | 官方但属 **3.0 不稳定快照**：仅用于说明未来变化 / 区分旧目录，不作为 2.6.5 行为依据 |
| 官方 issue tracker `YesSteveModel/YSM-Wiki-Issues#444`（2026-10-03，open） | 社区官方 issue（用户复现记录，非官方定论）：2.6.5 专服原生同步卡住的实际故障与目录 / cache 证据；说明原生同步可靠性风险 |
| OpenYSM-D 第三方源码镜像（`github.com/xiwanzi/OpenYSM-D`，自述包含 YSM 2.6.5 源码，含社区同步修复）只读核对 `ServerModelManager` / `ServerConfig` / 命令类 | **非官方**辅助证据：目录常量、扫描 `custom`+`auth`、`/ysm auth` / `/ysm model reload` 权限级别 2、`/ysm model set` 存在 `ignore_auth`、2.6.5 ServerConfig 无 RestrictedAuth；**未分析 / 未记录网络包格式**，具体以目标官方二进制实机为准 |
| 第三方 `AsakuraLyo/SkySync` README | **非官方**交叉印证：服务器 `config/yes_steve_model/custom/` 放模型后由 YSM 自身同步给所有人；auth 模型不自动上传；仅作参考 |
| 本仓库 `client-mod/build.gradle`、`src/main/resources/META-INF/mods.toml`、`YsmClient.java` | 仓库已实测基线：ForgeGradle 6.0.54 / Gradle 8.8 / JDK17 / Forge 47.3.0 / 客户端 `IGNORESERVERONLY`，可直接作为新服务端模块构建参考 |
| 本仓库 `backend/app/routers/users.py`、`client.py`、`client_tokens.py`、`deauth` 守卫与测试 | 现有后端 lookup / 下载权限契约：API Key 只能 lookup 元数据，不能下载；服务端准备模型需新增受控接口 |

## 8. Phase 3A 实施与验证记录（2026-12-30）

- **清理**：独立清理提交 `28b2a66`（`chore: remove deprecated Paper plugin and revert lookup version increment`）删除 `server-plugin/` 27 个跟踪文件与本地构建产物；回退 `backend/app/routers/users.py` / `schemas.py` 的 `include=version`；删除 `backend/tests/test_stage3_plugin_lookup.py`。后端全量回归 **135 passed, 46 warnings**（原 138 − 3；阶段一 / 二、账号 UUID 部分唯一索引 / 恢复测试全部保留）。
- **实现**：新增 `server-mod/`（`ysm_platform_server` 0.1.0，Forge 1.20.1-47.3.0 / JDK17 / ForgeGradle 6.0.54 / Gradle 8.8）：`YsmPlatformServerMod`（`@Mod`，仅 dedicated；监听 `ServerAboutToStartEvent` / `ServerStoppingEvent` / `RegisterCommandsEvent` / `PlayerEvent.PlayerLoggedInEvent`）、`ForgeServerHost`（`MinecraftServer#usesAuthentication/execute/getPlayerList`、`ServerPlayer#hasPermissions/sendSystemMessage`）、`BrigadierCommands`、`Slf4jPlatformLog`、`config/ServerSettings` + `SettingsStore`（NightConfig TOML）、`core/LookupService`（JDK HttpClient + Gson 严格解析 / 缓存 / 去重 / 限流 / 关闭）、`core/PlatformRuntime`（在线守卫 / 进服查询 / OP 提示 / reload / 摘要脱敏）、`core/AdminCommandHandler`（lookup/status/reload 权限与输出）、`core/TextSanitizer`。详见 `server-mod/README.md`。
- **边界落实检查**：`server-mod/src/main` 无任何客户端类（`net.minecraft.client.*`）引用、无 YSM 类 / 包引用、无 `SimpleChannel` / `NetworkRegistry` / `sendPluginMessage` / 频道注册、无 `/ysm` 命令调用、无模型文件下载 / 写入 / 放置代码、无 `client-mod/` 修改；只引用平台自己的 `/api/users/lookup/{uuid}` 与 API Key。
- **测试 / 构建**：`server-mod` `mc_gradle clean` + `build` **BUILD SUCCESSFUL**，JUnit **39 passed**（0 failed / 0 errors / 0 skipped：`ServerSettingsTest` 7、`LookupServiceTest` 13、`AdminCommandHandlerTest` 9、`PlatformRuntimeTest` 10）；`client-mod` `cleanTest` + `test` **BUILD SUCCESSFUL**、**51 passed + 1 skipped**（未改）；后端 **135 passed, 46 warnings**；`node --check backend/app/static/app.js` 通过。产物 `server-mod/build/libs/ysm-platform-server-mod-0.1.0.jar`（约 53 KB）。`server-mod/gradle.properties` 无本机 JDK 路径；JDK17 说明写入 `server-mod/README.md` / `README.md` / `SPEC.md`。
- **真实 Forge 专用服务器冒烟**：`gradlew runServer`（Forge 1.20.1-47.3.0，Java 17，`online-mode=true`，临时 `server-mod/run/server`，用后清理并忽略）成功启动；日志出现 `ysm_platform_server v0.1.0 专用服务器模组已加载（Phase 3A：仅查询/缓存/日志/管理员命令）` 与配置摘要 `ysm_platform_server 配置：后端查询=未启用（未配置 api_base_url 与 api_key），超时=3s，成功缓存=300s，失败短缓存=15s，并发=2，队列=32，notify_ops=true，正版在线检查=开启`；首次生成 `config/ysm_platform_server.toml`（全部默认键 + 中文注释，Key 空）。因 `gradlew runServer` 不转发 stdin，临时启用 RCON 验证命令：`/ysmplatform status` → 正版在线校验通过 / 后端未启用 / API Key 未配置 / 缓存 0 / 统计 0；`/ysmplatform reload` → 配置已重载、缓存已清空；`/ysmplatform lookup Steve` → 该玩家当前不在线；`stop` 正常停服；输出不含 Key。
- **仍待手动验证**：见第 6.2 节（真实正版玩家进服查询 / OP 摘要、真实后端 Forge 专服端到端、Forge 47.4.x 可选、YSM 2.6.5 原生同步 + 多客户端 issue #444、后续可选功能不在本阶段）。

### 本阶段合规声明

- 已创建 `server-mod/` 并实现 Phase 3A；已按确认删除 `server-plugin/` 并回退后端 `include=version`；未修改 `client-mod/`；未修改阶段一 / 二既有业务功能（仅按清理要求回退 Paper 增量）；未下载 / 放置服务端模型、未执行任何 `/ysm` 指令、未注册任何自定义网络通道 / payload、未研究或记录 YSM 网络数据包 / 频道 / payload 格式、未伪造 YSM 协议、未做 DRM、未做支付 / 订单 / 抽成；未 push。
