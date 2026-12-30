# 阶段三调研：Paper/Spigot 1.20.1 服务端插件（正版在线独立服务器）

> 调研与实现记录：2026-12-30。范围仅限「服务端可信 UUID → 后端 API Key lookup → 缓存 / 提示 / 管理员命令」最小闭环；
> **不研究、不实现、不发送任何 YSM 网络数据包 / 频道 / payload**，不假定服务端存在 `/ysm` 命令，不做客户端广播，不新增交易 / 支付 / 订单 / 抽成。
> 结论：最小 MVP 已实现并验证；可选的自有客户端 payload **本阶段不实现**（见第 3 节），`client-mod/` 无改动，`config.yml` 的 `trigger-client-sync` 仅保留为默认 `false` 的未启用占位。

## 1. Paper/Spigot 1.20.1 插件构建、JDK、依赖与 plugin.yml

### 1.1 实测结论

| 项 | 结论 | 依据 |
| --- | --- | --- |
| 构建方式 | **Gradle 8.8 wrapper（Groovy DSL）**；Maven 亦可（Paper 文档给 Maven `provided` 示例但标注 discouraged） | Paper 官方 [Project setup](https://docs.papermc.io/paper/dev/project-setup/)；本仓库 `server-plugin/build.gradle`、`settings.gradle`、`gradle/wrapper/gradle-wrapper.properties` |
| JDK | **Java 17**（`java.toolchain.languageVersion = 17`，`options.release = 17`；foojay 0.7.0 自动获取或复用本机 JDK 17；仓库不写任何本机路径） | MC 1.20.x 对应 Java 17；真实 Paper 1.20.1 build 196 用 Java 17.0.8 启动成功 |
| API 依赖 | `compileOnly 'io.papermc.paper:paper-api:1.20.1-R0.1-SNAPSHOT'`；仓库 `https://repo.papermc.io/repository/maven-public/`；**不打进插件 jar** | Paper 文档说明 26.1 前的版本坐标格式为 `{VERSION}-R0.1-SNAPSHOT`；实际 `javap` 核对了 1.20.1 paper-api jar 的签名 |
| JSON | `compileOnly 'com.google.code.gson:gson:2.10.1'`；Gson 由 Paper/Spigot 1.20.1 服务端自带，不 shade | 真实 Paper 1.20.1 启动冒烟插件解析正常；插件 jar 仅 46KB，无第三方类 |
| 测试依赖 | JUnit Jupiter 5.10.2、Mockito 5.12.0（仅测试）；JDK `HttpServer` 作 mock HTTP | `server-plugin/build.gradle`；42 个测试通过 |
| 运行 API 面 | 插件主代码只 `import org.bukkit.*`、Gson、JDK；**不引用 Paper 专属类、NMS、OBC、YSM 类** | 源码审阅；`plugin.yml` 为经典 Bukkit 插件格式（非 Paper plugin bootstrap） |
| 产物 | `server-plugin/build/libs/ysm-platform-server-0.3.0.jar`，`plugin.yml` 版本由 Gradle expand 为 `0.3.0` | `mc_gradle build` 实测 |

### 1.2 plugin.yml（实际文件）

```yaml
name: YsmPlatformBridge
version: '0.3.0'
main: com.yesmodel.platform.server.YsmPlatformPlugin
api-version: '1.20'
author: YES Model Platform
description: Online-mode only bridge that queries YSM Model Platform authorized models for joining players.
commands:
  ysmplatform:
    description: YSM Model Platform bridge admin commands
    usage: /ysmplatform <lookup <player>|reload|status>
    permission: ysmplatform.admin
    permission-message: 你没有权限使用此命令（需要 ysmplatform.admin）。
permissions:
  ysmplatform.admin:
    description: Allows /ysmplatform lookup, reload and status
    default: op
```

- 经典 `plugin.yml` 必填字段：`name / version / main / api-version`；1.20.1 写 `api-version: '1.20'`。
- **没有** `depend` / `softdepend: [YSM]`，没有 Paper bootstrap，没有注册任何频道。插件启动不要求任何其他插件 / 模组存在。
- 构建插件对 Spigot 1.20.1 的兼容策略：只调用 Bukkit 公共 API（如 `Server#getOnlineMode()`、`Player#getUniqueId()`、`Server#getScheduler()`、`Player#sendMessage(String)`），因此预期也可在 Spigot 1.20.1 运行；**本机仅对 Paper 1.20.1 build 196 做了真实启动冒烟，Spigot 1.20.1 实机未运行验证**（见第 6 节）。

## 2. YSM 1.20.1 在独立 Paper 服务器上的命令 / 权限

### 2.1 事实

- YSM（Yes Steve Model）官方 Wiki [安装使用](https://ysm.cfpa.team/wiki/install/)明确写明：**“Yes Steve Model 需要客户端和服务端同时安装才可以正常使用全部功能”**；Forge / NeoForge 版本是 Forge 生态模组。官方 Wiki [相关指令](https://ysm.cfpa.team/wiki/command/)列出的 `/ysm model reload`、`/ysm auth <player> all`、`/ysm model set`、`/ysm play`、`/ysm model disable` 等主指令属于**模组自身**的命令，“可以在服务端和客户端执行”“大部分需要 OP 2 权限才可执行”；`/ysm ping` 无权限要求。
- 纯 **Paper/Spigot 1.20.1 独立服不加载 Forge 模组**，因此纯 Paper/Spigot 上不存在由 YSM 模组注册的 `/ysm` 命令 / 权限节点。只有当服务端是 Forge 或安装了 YSM 服务端模组的混合端时，`/ysm` 才可能存在；具体混合端兼容性与 OP 2 权限必须在目标服务器实测，本插件不负责也不依赖。
- 官方文档中的 `/ysm model reload` 会“重载全部模型文件：同时还会将模型文件向所有客户端玩家全部同步一次”，属于 YSM 自身的客户端同步行为；本平台不自动调用它、不复制该行为、不做客户端广播。

### 2.2 对本插件的硬约束（已落实到代码 / 配置）

1. `server-plugin` **不执行、不自动调用、不硬编码任何 `/ysm` 指令**；`plugin.yml` 无 YSM 依赖；默认 `command-templates: []`，启动 / 重载日志明确“外部命令模板=未配置（不执行任何外部命令）”。
2. 如服主在**确有 YSM 服务端模组的服务器**上自行填写 `command-templates`，模板只支持 `{player}` / `{uuid}` 占位符，由服主自行承担该命令在其服务端的可用性；插件不会预设或推荐任何 YSM 指令。
3. 纯 Paper/Spigot 独立服的定位：**查询 + 提示玩家本人授权模型列表**为 MVP；若玩家使用平台客户端模组，模型下载 / 校验 / 落盘 / 提示仍由客户端自己的令牌流程完成，服务端插件不伪造 YSM 协议、不推模型给客户端、不切模。

## 3. Paper `sendPluginMessage` → Forge 47.3.0 客户端自有 payload：可行性与决策

### 3.1 实际 API 名称（已核对 jar / 源码，不猜测）

**Paper/Bukkit 1.20.1 API（对 `paper-api-1.20.1-R0.1-SNAPSHOT.jar` 执行 `javap` 实测）**

- `org.bukkit.plugin.messaging.PluginMessageRecipient#sendPluginMessage(org.bukkit.plugin.Plugin, java.lang.String, byte[])`
- `org.bukkit.entity.Player#getListeningPluginChannels()`（返回 `Set<String>`）
- `org.bukkit.Server#getMessenger()` → `org.bukkit.plugin.messaging.Messenger`
- `Messenger#registerOutgoingPluginChannel(Plugin, String)` / `registerIncomingPluginChannel(Plugin, String, PluginMessageListener)` / `getOutgoingChannels(Plugin)`
- 依据 Paper 官方 [Plugin messaging](https://docs.papermc.io/paper/dev/plugin-messaging/)：BungeeCord 之外的频道必须是合法的 namespaced key（如 `myplugin:main`）；**Paper 只有在玩家连接已注册该频道（客户端发送 `minecraft:register`）时才会真正发送 `sendPluginMessage`，否则静默丢弃**；可用 `getListeningPluginChannels()` 检查。

**Forge 47.3.0 源码（本机 Gradle 缓存的 `forge-1.20.1-47.3.0-sources.jar` 提取 + 对官方映射 Forge jar `javap -c` 核对）**

- `net.minecraftforge.network.NetworkRegistry#newSimpleChannel(ResourceLocation, Supplier<String>, Predicate<String>, Predicate<String>)` 注册自定义频道（另有 `NetworkRegistry.acceptMissingOr(...)` 生成接受 `ABSENT` / `ACCEPTVANILLA` 的版本谓词）。
- `net.minecraftforge.network.simple.SimpleChannel#registerMessage(...)` / `messageBuilder(...)` 注册消息、编解码器与处理器；`SimpleChannel#send` / `toVanillaPacket`。
- `NetworkConstants.MC_REGISTER_RESOURCE = new ResourceLocation("minecraft:register")`；`NetworkConstants.NETVERSION = "FML3"`。
- Forge 补丁后的 `ClientPacketListener#handleLogin` 在登录完成时调用 `NetworkHooks.sendMCRegistryPackets(connection, "PLAY_TO_SERVER")`，把客户端通过 `NetworkRegistry` 注册的非 `minecraft` 命名空间频道写入 `minecraft:register` 包发送；`MCRegisterPacketHandler` 负责维护该频道列表。
- Forge 补丁后的 `ClientPacketListener#handleCustomPayload(ClientboundCustomPayloadPacket)` 先调用 `NetworkHooks.onCustomPayload(ICustomPacket, Connection)`；其内部 `NetworkRegistry.findTarget(packet.getName())` 找到注册的 `NetworkInstance` 后 `dispatch(...)`，经 `SimpleChannel` 的 `IndexedMessageCodec.consume(...)` 解码。`IndexedMessageCodec` 的帧格式为：**首字节为消息 discriminator（`writeByte(codec.index & 0xff)`），随后是 codec 编码的负载**。
- 官方 Forge 1.20.1 文档 [SimpleImpl](https://docs.minecraftforge.net/en/1.20.1/networking/simpleimpl/)说明：版本谓词需要处理 `NetworkRegistry.ABSENT` / `ACCEPTVANILLA`，否则客户端会把非 Forge 服务端判为频道不兼容。

### 3.2 可行性判断（源码层面可行，但端到端未验证）

- **源码层面存在可行路径**：Forge 客户端注册频道 → 登录后发送 `minecraft:register` → Paper 记录为 listening channel → 服务端插件 `Player#sendPluginMessage(plugin, "ysmplatform:xxx", bytes)` 发送原始 `ClientboundCustomPayloadPacket` → Forge 客户端 `handleCustomPayload` → `NetworkHooks.onCustomPayload` → `SimpleChannel` 解码。前提是：频道名与服务端发送的原始字节严格匹配 Forge 的 `SimpleChannel` 首字节 discriminator + codec 格式；客户端版本谓词必须接受 `ACCEPTVANILLA`（`NetworkRegistry.acceptMissingOr`）；并且要在 `minecraft:register` 到达后再发送。
- **未验证 / 风险点**：
  1. 本机无图形 Minecraft 正版启动环境 / 无头 OpenGL，无法启动真实 Forge 47.3.0 + YSM 客户端与 Paper 1.20.1 做端到端收包验证；
  2. 该路径绕开 FML 握手（Paper 不是 Forge 服务端），没有协议版本协商；不同 Forge 小版本对 vanilla 连接的频道接受行为可能变化；
  3. Paper 的监听频道检查要求客户端 `minecraft:register` 已到达，存在加入瞬间时序 / 重连 / 代理转发的不确定性；
  4. 若要在客户端收到后触发同步，还要改 `client-mod`（新增 Forge 网络注册、版本化消息、线程切换、测试），并确保不能绕过既有的客户端令牌 + UUID + 下载校验流程。
- **本阶段决策（按需求允许的降级路线）**：**不实现自有客户端 payload，不改 `client-mod/`**。插件不注册任何 outgoing / incoming 频道，不调用 `sendPluginMessage`，不发送任何字节；`config.yml` 的 `trigger-client-sync` 默认 `false`；即使改为 `true` 也只被忽略并在日志 / `status` 中明确提示“本版本未实现自有客户端 payload，已忽略（不发送任何频道消息）”。`command-templates` 默认空，外部命令也默认不执行。
- **最小验证范围**：Paper API 签名 `javap`、Forge 47.3.0 源码逐行核对、真实 Paper 1.20.1 启动并确认插件 `status` 显示未实现 / 未注册频道、单元测试锁定无频道发送。**未做**：真实 Forge 47.3.0 客户端接收自定义 payload 的端到端验证（因此不把未验证协议写进产品代码）。
- **后续可选扩展**（不在本阶段范围）：如未来完成真实客户端验收，可新增版本化频道（如 `ysmplatform:sync`，版本号字段 + 简单动作枚举），客户端通过 `NetworkRegistry.newSimpleChannel` 注册并接受 `ACCEPTVANILLA`，收到后只调用现有受令牌保护的同步流程；仍不接收任意命令、不执行 `/ysm`、不携带 / 传递任何令牌 / 密钥，不做广播。

## 4. 后端 lookup 现有契约与最小增量

### 4.1 现有接口（阶段一 / 二既有，代码核对 `backend/app/routers/users.py`、`deps.py`、`schemas.py`）

- `GET /api/users/lookup/{minecraft_uuid}`
- 鉴权：仅请求头 `X-API-Key: <明文 API Key>`（`deps.require_api_key`，HTTP 头大小写不敏感）；API Key 在后台 `POST /api/admin/api-keys`（管理员 JWT）创建，`ysm_` + 256bit 随机；响应只返回一次明文，数据库只存 SHA-256 哈希与短前缀；禁用 Key 立即失效。
- 错误码：
  - 缺少 / 错误 / 已禁用 / 用错凭证（Bearer JWT、`Authorization: ApiKey` 等）→ **401** `{"detail":"无效或已禁用的 API Key"}`（不区分具体原因，不回显 Key）。
  - UUID 不是合法 UUID → **422**，`detail` 为 UUID 规范化错误信息（如 `"UUID 格式不正确"`，含 `UUID` 字样）。
- 成功 `200`（默认精确契约，既有测试锁定）：
  ```json
  {"uuid":"123e4567-e89b-12d3-a456-426614174000","models":[{"id":1,"name":"模型甲"}]}
  ```
  - `uuid` 为规范化后的小写带连字符 UUID（输入无连字符 / 大写也可被规范化）；`models` 按模型 `id` 升序、按模型去重；无有效授权时为 `200` + `models: []`。
  - 仅包含**有效授权**（`active`，或 `pending_revoke` 且 `revoke_after` 未过期）且**模型可用**（`active` / `taken_down`，或 `pending_delete` 且 `delete_after` 未过期）的模型；撤销立即失效、删除 / purged / 已过期不出现。未注册平台账号的 UUID 也可查（按 `authorizations.player_uuid`）。
  - 默认字段只有 `id, name`；不含 `download_url / local_path / sha256_hash / author / 用户 / 授权详情` 等敏感字段。
- 结果不缓存于后端之外；后端 `logger.debug` 只记录 UUID 与模型数量，不记录 API Key。

### 4.2 阶段三最小增量（已实现并保持默认契约不变）

- 插件需要展示模型名与版本（`version` 便于区分同名 / 多版本），原默认响应只有 `id,name`。为**不破坏既有测试与既有调用方**，没有改动默认响应，而是增加可选查询参数：
  - `GET /api/users/lookup/{uuid}?include=version`
  - 返回：
    ```json
    {"uuid":"123e4567-e89b-12d3-a456-426614174000","models":[{"id":1,"name":"模型甲","version":"1.2.0"}]}
    ```
    （未标注版本的历史 / 默认模型返回 `"version":"未标注"`，与模型字段一致。）
  - `include` 只允许 `version`；其他值 → **422**；鉴权 / UUID 校验 / 有效授权过滤与默认查询完全一致；仍只返回 `id,name,version`，不新增敏感字段。
  - 不传 `include` 时响应与阶段一逐字节契约一致（`backend/tests/test_models_access.py` 原测试未改动仍通过）。
- 插件固定请求 `?include=version`；若连接的是尚未升级的旧后端（忽略未知查询参数返回 `id,name`），插件把缺失 `version` 视为空字符串，仍正常工作（兼容旧后端）。
- 未新增任何商业化 / 支付 / 订单接口；`backend/app/routers/users.py` 是唯一被改的后端业务路由文件，新增 `backend/tests/test_stage3_plugin_lookup.py` 3 项测试。
- 后端另有 `GET /api/health`（`{"status":"ok","service":"yes-platform-backend","version":"0.1.0"}`，无鉴权），仅用于运维健康检查；插件 `status` 的“后端可达性”探测使用 `lookup?include=version` 的 nil UUID（`00000000-0000-0000-0000-000000000000`）实时请求，可同时验证网络可达与 API Key 有效，不依赖额外健康接口，也不写缓存。

## 5. MVP 范围与可选扩展

### 5.1 本阶段已实现（MVP）

- `server-plugin/` 标准 Gradle 插件项目（Paper API 1.20.1，JDK 17），产物 `ysm-platform-server-0.3.0.jar`。
- `online-mode=true` 强制守卫：`onEnable` 检查 `Server#getOnlineMode()`；`false` 时记录 `检测到 online-mode=false：不支持离线 UUID，仅正版在线` 严重日志并停用插件（不注册监听器 / 命令，不伪造 UUID）。
- `config.yml`（默认安全）：`api-base-url: ""`、`api-key: ""`、`lookup-timeout-seconds: 3`、`cache-seconds: 300`、`failure-cache-seconds: 15`、`notify-player: true`、`trigger-client-sync: false`、`max-concurrent-requests: 2`、`max-queued-requests: 32`、`log-level: "INFO"`、`command-templates: []`。
- `PlayerJoinEvent` → `Player#getUniqueId()`（正版在线服务端可信 UUID）→ 守护线程池异步 `GET {api-base-url}/api/users/lookup/{uuid}?include=version`，带 `X-API-Key`；不阻塞主线程；不跟随重定向（避免 Key 外泄）；响应体限制 1 MiB；严格校验响应 JSON 的 `uuid` 必须与请求一致。
- 缓存：按 UUID TTL；成功缓存 `cache-seconds`；失败短缓存 `failure-cache-seconds`（避免后端故障反复请求刷日志）；`forceRefresh` / reload 清空；探测请求不写缓存。
- 并发去重 / 限流：同 UUID in-flight 合并为同一个 `CompletableFuture`；固定并发线程池（默认 2）+ 有界队列（默认 32），队满立即返回 `RATE_LIMITED` 降级，不缓存拒绝结果。
- 失败降级：超时、无法连接、401/403/429/5xx、非法 JSON、UUID 不匹配、响应过大、限流等均记录**不含 Key / 原始响应体**的安全日志；不踢人、不阻止进服、不向玩家刷失败消息；同 UUID 的限流 / 回调异常日志 60 秒节流。
- 提示：仅向玩家本人（异步结果切回主线程后按 UUID 取在线玩家）发送其已授权模型名称 / 版本；不向其他玩家广播；`notify-player: false` 可关；模型名 / 版本清理 `§` 与控制字符并截断（最多展示 8 个）。
- 管理员命令（`ysmplatform.admin`，默认 `op`，`plugin.yml` 声明 + 执行器二次校验）：
  - `/ysmplatform lookup <在线玩家>`：实时强制刷新查询并输出玩家名 / UUID / 模型 id / 名称 / 版本 / 耗时；失败输出降级原因；不回显 Key。
  - `/ysmplatform reload`：重载 `config.yml`、重建查询服务并清空缓存；格式错误保留原配置；输出脱敏摘要。
  - `/ysmplatform status`：插件版本、正版在线校验、后端配置、API Key 仅显示“已配置（已脱敏）/未配置”、超时缓存、通知 / 模板、`trigger-client-sync` 未实现说明、缓存条目与统计；若启用则异步探测后端可达性并报告成功 / 失败（失败也降级）。
- 外部命令模板：默认 `[]`；仅服主显式填写才在每个成功新查询且玩家至少有一个授权模型时，切回主线程为每个模板调用 `Server#dispatchCommand(Server#getConsoleSender(), rendered)`；占位符只允许 `{player}` 与 `{uuid}`，**不允许模型名 / Key 进入命令**；模板内容不写日志；插件不预设任何 YSM 指令。缓存命中不重复执行；0 模型不执行。
- 安全：API Key 只在 `config.yml` 与 HTTP `X-API-Key` 请求头出现；`PluginSettings.toString` / 启动日志 / `status` / `reload` / `lookup` / 错误日志 / 测试捕获日志均不含 Key 明文；非法 Key（空白 / 控制字符）被拒绝并禁用远程查询；`api-base-url` 只接受无 userinfo / query / fragment 的 http/https 绝对地址；后端返回模型名视为不可信文本。
- 测试：42 个 JUnit 5 测试（配置读取 7、lookup 成功 / 失败 / 超时 / 缓存 / 并发去重 / 限流 / 关闭 / 响应校验等 14、命令与权限 11、加入协调与主线程投递 / 模板 / 降级 10）；用 JDK `HttpServer` 作 mock HTTP；真实 Paper 1.20.1 build 196 冒烟（见第 6 节）。

### 5.2 本阶段未实现（可选扩展 / 明确不做）

| 项 | 状态 | 说明 |
| --- | --- | --- |
| 自有客户端 payload 触发同步（`trigger-client-sync`） | ❌ 本阶段不实现（`false` 占位，置 `true` 仅警告忽略） | 源码层面可行但无真实 Forge 47.3.0 图形客户端端到端验证，按需求降级为查询 / 通知；不改 `client-mod/` |
| YSM 网络数据包 / `ysm.network` 协议 / 任何 YSM 频道 / payload | ❌ 不研究、不实现、不发送 | 禁止猜测；本插件不注册任何频道，不 import YSM 类 |
| 自动执行 `/ysm` 指令、自动切模、客户端广播 | ❌ 不做 | 插件默认不执行任何外部命令；不向其他玩家发送任何内容 |
| 客户端令牌 / 网页 JWT 下发服务器 | ❌ 不做 | 服务端只用 API Key 调后端 lookup；客户端令牌只留客户端本地；两端凭证体系不互通 |
| 服务端插件支付 / 订单 / 购买 / 抽成 | ❌ 不做 | 无任何新增商业化接口 |
| Spigot 1.20.1 实机运行验证 | ⚠️ 未实机（预期兼容） | 只使用 Bukkit API；真实冒烟仅在 Paper 1.20.1 build 196 |
| 真实正版玩家进服聊天提示 | ⚠️ 待人工验收 | 单元测试用 mock `PlayerJoinEvent` / `Player` 验证；本机无图形 Minecraft 客户端 / 正版会话 |

## 6. 实际验证记录（2026-12-30）

- 基线：后端 `pytest` **125 passed**；`client-mod` Gradle build **BUILD SUCCESSFUL**（JUnit 51 passed + 1 skipped，E2E 默认跳过）；代码未改客户端。
- 阶段三后端增量后：`backend` 新增 `tests/test_stage3_plugin_lookup.py` **3 passed**；全量见 `PROGRESS.md` 顶部最终结果。
- 插件：`mc_gradle build` **BUILD SUCCESSFUL**，JUnit **42 passed**（0 failed / 0 skipped）；`server-plugin/build/libs/ysm-platform-server-0.3.0.jar`；`plugin.yml` 展开版本 `0.3.0`、`api-version: '1.20'`。
- 真实 Paper 冒烟（`paper-1.20.1-196.jar`，SHA-256 `234a9b32098100c6fc116664d64e36ccdb58b5b649af0f80bcccb08b0255eaea`，Java 17.0.8，临时目录运行后清理，未纳入仓库）：
  1. `online-mode=true` + 默认配置：插件加载并启用，日志提示后端查询未启用；控制台 `ysmplatform status` 输出脱敏状态（API Key 未配置、无探测）；`ysmplatform reload` 成功重载；`ysmplatform lookup Steve` 输出玩家不在线；`stop` 正常停用。
  2. `online-mode=true` + 临时真实后端（本仓库 FastAPI + 临时 SQLite，`DEV_TEST_LOGIN_ENABLED=true` 仅本地，临时管理员创建 API Key，端口 8766）：`ysmplatform status` 探测返回 **“后端探测：可达，API Key 有效（HTTP 200，耗时 88 ms）”**；`reload` 成功；`lookup Steve` 提示玩家不在线；Paper 全日志中检索 **API Key 明文 = 未出现**。
  3. `online-mode=true` + 后端已停止：`status` 探测返回 **“后端探测：失败 —— 无法连接后端（耗时 38 ms）。插件已降级：不踢人、不阻止进服。”**，插件保持启用、服务器继续正常运行；日志为安全降级 WARN，不含 Key。
  4. `online-mode=false`：启动日志 ERROR `检测到 online-mode=false：不支持离线 UUID，仅正版在线。YsmPlatformBridge 已停用，不会伪造玩家 UUID。`，插件随即停用；控制台执行 `ysmplatform status` 无法执行（插件已禁用），服务器正常 `Done` / `stop`。符合“离线模式明确提示并停用、不伪造 UUID”。
  5. 未验证：真实正版玩家加入触发 `PlayerJoinEvent` 后的实际聊天栏显示（逻辑由单元测试覆盖）；真实 Forge 47.3.0 + YSM 图形客户端；Spigot 1.20.1 实机；代理（BungeeCord / Velocity）后转发 UUID 场景（插件使用后端 `Player#getUniqueId()`，本阶段未新增代理转发支持）。

## 7. 参考来源

- PaperMC Docs — Project setup：<https://docs.papermc.io/paper/dev/project-setup/>
- PaperMC Docs — Plugin messaging：<https://docs.papermc.io/paper/dev/plugin-messaging/>
- Paper API 1.20.1 `paper-api-1.20.1-R0.1-SNAPSHOT.jar`（Gradle 缓存，`javap` 核对实际方法签名）
- Forge 1.20.1 官方文档 — SimpleImpl：<https://docs.minecraftforge.net/en/1.20.1/networking/simpleimpl/>
- Forge 47.3.0 源码 `forge-1.20.1-47.3.0-sources.jar`（`NetworkRegistry` / `NetworkHooks` / `MCRegisterPacketHandler` / `NetworkConstants` / `IndexedMessageCodec` / `NetworkInstance`）与官方映射 jar `javap`
- YSM 官方 Wiki — 安装使用：<https://ysm.cfpa.team/wiki/install/>
- YSM 官方 Wiki — 相关指令：<https://ysm.cfpa.team/wiki/command/>
- PaperMC Fill API / 下载构建：1.20.1 build 196（`paper-1.20.1-196.jar`，SHA-256 如第 6 节）
- 本仓库后端实现与契约测试：`backend/app/routers/users.py`、`backend/app/deps.py`、`backend/app/schemas.py`、`backend/tests/test_models_access.py`、`backend/tests/test_stage3_plugin_lookup.py`
