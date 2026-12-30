# ysm_platform_server — Forge 1.20.1 专用服务器模组（阶段三 Phase 3A MVP）

面向 **Minecraft 1.20.1 + Forge 47.x 正版在线专用服务器** 的最小平台兼容层：
监听玩家进服，用服务端可信 UUID 异步查询平台后端授权模型，缓存 / 日志 / 可选仅提示在线 OP，并提供 `/ysmplatform` 管理员命令。

- modId：`ysm_platform_server`；版本 `0.1.0`；jar：`build/libs/ysm-platform-server-mod-0.1.0.jar`
- 构建基线：**Forge 1.20.1-47.3.0**（与现有 `client-mod` 一致）；ForgeGradle 6.0.54 + Gradle 8.8 + official mappings 1.20.1；**JDK 17（64 位）**
- 仅专用服务器启用：在物理客户端 / 集成服务器加载时只打印一次说明并禁用全部功能；`mods.toml` 使用 `displayTest="IGNORE_SERVER_VERSION"`，未安装本模组的客户端不会看到红叉
- **本阶段明确不做**：不下载 / 不放置任何服务端模型文件；不自动执行任何 `/ysm` 指令；不改 `client-mod/`；不注册任何自定义网络通道 / 不广播通知客户端；不伪造 YSM 协议；不做 DRM / 强控；不做支付 / 订单 / 抽成
- 不依赖 YSM 模组类 / 内部 API；YSM 原生同步与 issue #444 风险属部署环境行为，详见根目录 `STAGE3_RESEARCH.md`

## 1. 构建与测试

```bat
cd server-mod
gradlew.bat build
```

- 要求本机有 **JDK 17** 运行 Gradle（ForgeGradle 6 + Gradle 8.8）；仓库 `server-mod/gradle.properties` **不写任何本机 JDK 路径**。用 `JAVA_HOME` 指向 JDK 17，或在本机用户级 `%USERPROFILE%\.gradle\gradle.properties` 设置 `org.gradle.java.home`（该文件不入库）；`settings.gradle` 含 foojay 0.7.0 自动解析工具链。
- 产物：`server-mod/build/libs/ysm-platform-server-mod-0.1.0.jar`（约 53 KB；`reobfJar` 后；只含本模组类与资源，不 shade Forge / Minecraft / Gson / NightConfig）。
- 测试：`gradlew.bat test` —— JUnit 5 **39 项**：配置 7、HTTP lookup 13、管理员命令 9、运行时 / 离线守卫 / 缓存重载 10；使用 JDK `HttpServer` 作 mock HTTP，不需要启动 Minecraft 或真实后端。
- 专用服务器测试环境（可选）：`gradlew.bat runServer`，工作目录 `server-mod/run/server/`（首次需 `eula.txt` 的 `eula=true` 与 `server.properties` 的 `online-mode=true`）。此目录已被 `.gitignore` 忽略。

> Forge 47.4.x 仅做兼容说明 / 可选验证（YSM 2.6.5 issue #444 报告环境为 47.4.23）；本模组 `mods.toml` 依赖 `forge [47,)`，基线构建与冒烟为 47.3.0，47.4.x 未在本轮验证，不阻塞 Phase 3A。

## 2. 安装到 Forge 专用服务器

1. 安装 Forge 1.20.1 专用服务器（如 `java -jar forge-1.20.1-47.3.0-installer.jar --installServer`），确认 `server.properties` 中 **`online-mode=true`**（正版在线，服务端 UUID 才可信），同意 `eula.txt`。
2. 把 `ysm-platform-server-mod-0.1.0.jar` 放入服务端 `mods/`。客户端不需要安装本模组。
3. 启动服务器；模组在 `ServerAboutToStartEvent` 读取 / 生成 `config/ysm_platform_server.toml`（服务端工作目录下，即默认 `config/`）。首次启动默认 `api_base_url` / `api_key` 为空 → 模组启用但后端查询关闭（安全默认）。
4. 在平台网页用管理员登录 →「API Key」创建一个 Key（`ysm_` 开头，只显示一次明文），写入服务端 `config/ysm_platform_server.toml`：
   ```toml
   api_base_url = "http://127.0.0.1:8000"   # 或 https://你的平台域名；可带路径前缀，不带 query/fragment/用户信息
   api_key = "ysm_替换为你的APIKey"
   ```
5. 在服务器控制台 / OP 执行 `/ysmplatform reload` 或重启服务器；执行 `/ysmplatform status`，启用后应看到 `正在探测后端可达性...` 与 `后端探测：可达，API Key 有效（HTTP 200...）`。

> 安全：`config/ysm_platform_server.toml` 含 API Key 明文（受服务端文件权限保护）；不要提交到 Git / 截图公开。日志、管理员命令、状态输出、异常信息均不会打印 Key 明文；非法 Key / URL 会禁用后端查询并只输出不含值的配置提示。

## 3. 配置项（`config/ysm_platform_server.toml`）

| 键 | 默认 | 说明 |
| --- | --- | --- |
| `api_base_url` | `""` | 平台后端根地址，仅 http/https 绝对地址，可带路径前缀，禁止 query / fragment / 用户信息；留空或非法 → 后端查询关闭 |
| `api_key` | `""` | 平台 API Key；只保存在本文件与 `X-API-Key` 请求头；留空 / 含空白或控制字符 → 后端查询关闭；日志与命令永不显示 |
| `lookup_timeout_seconds` | `3` | 单次 HTTP 超时（1..60 秒） |
| `cache_seconds` | `300` | 成功结果按 UUID TTL 缓存（0..86400；0 不缓存）；`reload` 清空 |
| `failure_cache_seconds` | `15` | 失败结果短缓存（0..3600；减少后端故障时重复请求 / 日志；限流拒绝不缓存） |
| `max_concurrent_requests` | `2` | 异步 HTTP 最大并发线程数（1..16） |
| `max_queued_requests` | `32` | 等待队列容量（0..1024）；满则立即 `RATE_LIMITED` 降级 |
| `notify_ops` | `true` | 进服查询成功后在聊天栏提示**在线 OP（权限等级 ≥ 2）**授权模型摘要；不含 Key、不发给普通玩家、不广播；失败不通知；设为 `false` 关闭 |
| `require_online_mode` | `true` | 正版在线检查开关（默认安全）。`true` 且服务端 `online-mode=false` → 启动 / reload 时明确警告并拒绝全部自动查询与管理员查询 / 探测（不会伪造 UUID）。仅测试环境可显式设为 `false`（会记录不推荐警告） |

非法数字 / 超范围 / 非法布尔值回退默认并写“配置提示”到日志 / `status`（不打印 Key 原文）；缺失的新键会在下次启动 / reload 时追加到文件，已有值不覆盖；`reload` 遇到 TOML 格式错误时保留旧配置与旧查询服务。

## 4. 管理员命令（OP 权限等级 ≥ 2；控制台可用）

| 命令 | 说明 |
| --- | --- |
| `/ysmplatform lookup <在线玩家名>` | 强制实时查询（跳过新鲜缓存，仍参与并发去重）并输出：玩家名、UUID、耗时、模型 `#id 名称`；失败输出安全降级原因。离线模式守卫未通过时拒绝；玩家不在线 / 后端未启用时明确提示；不泄露 API Key / 敏感字段 |
| `/ysmplatform status` | 显示 `ysm_platform_server 0.1.0` 状态、正版在线校验结果、后端查询开关、API 地址、API Key 是否已配置（脱敏）、超时 / 缓存 / 并发 / 队列 / 通知 OP、缓存条目与统计（请求 / 成功 / 失败 / 缓存命中 / 并发去重 / 限流丢弃）；启用且在线校验通过时异步探测后端可达性并回报成功 / 失败降级 |
| `/ysmplatform reload` | 重新读取 `config/ysm_platform_server.toml`、重新评估 `online-mode` 守卫、重建查询服务并清空缓存；格式 / 应用错误保留原配置；回复脱敏摘要与配置提示 |

子命令注册时 `.requires(hasPermission(2))`，业务处理入口再次校验权限；非 OP 无法执行。不注册 / 不模拟任何 `/ysm` 命令。

## 5. 玩家进服行为与降级

1. `PlayerEvent.PlayerLoggedInEvent`（Forge EVENT_BUS，专用服务器）→ `event.getEntity()` 判断 `ServerPlayer` → `ServerPlayer#getUUID()`（`online-mode=true` 下端内会话 UUID，服务端可信；不信任任何客户端自报值）。
2. 若正版在线校验未通过（`require_online_mode=true` 且 `online-mode=false`）：不查询、不伪造 UUID；启动 / reload 时已记录明确警告。若后端未配置：静默跳过。
3. 异步：在守护线程池用 JDK `java.net.http.HttpClient` `GET {api_base_url}/api/users/lookup/{uuid}`，请求头 `X-API-Key`、`Accept: application/json`；**不在服务端主线程做 HTTP**。不跟随重定向（防 Key 外泄）；响应体上限 1 MiB；校验返回 `uuid` 与请求一致并解析 `id/name`（后端当前仅返回这两个字段）。
4. 缓存：成功 TTL `cache_seconds`；失败短缓存 `failure_cache_seconds`；同 UUID in-flight `CompletableFuture` 合并；固定并发线程 + 有界队列（容量 0 用 `SynchronousQueue`）满则立即限流跳过，不缓存拒绝；`probe()` 使用 nil UUID 强制实时且不写缓存。
5. 成功：调试日志记录玩家名 / UUID / 模型数；若 `notify_ops=true` 且在线校验通过，切回服务端主线程后仅向在线 OP（权限等级 ≥2）发送一行 `[YSM 平台] 玩家 <名>（<uuid>）进服查询成功：已授权 N 个模型：...`（0 个显示“当前没有已授权的模型”；模型名清理 `§` / 控制字符并截断，最多展示 8 个）。普通玩家 / 其他非 OP 不会收到任何消息，服务端不做广播。
6. 失败（超时 / 无法连接 / 401 / 5xx / 非法响应 / 限流等）：`LookupService` 写安全 WARN（不含 Key / 原始响应体），同 UUID 限流 / 回调异常日志 60 秒节流；不通知 OP、不给玩家发消息、**不踢人、不阻止进服**；后续请求由失败短缓存抑制。
7. 手动 `/ysmplatform lookup` 输出仅发送给命令执行者（`sendSuccess(..., false)`），不会通知其他 OP。

## 6. Phase 3A 范围与后续可选（未实现）

- **只做**：服务端查询 / 缓存 / 安全日志 / 管理员命令与状态 / 可选仅 OP 提示。**不下载、不放置、不修改任何服务端模型文件**；不执行任何 `/ysm` 指令；不自动切模；不注册任何频道 / 不通知客户端网络；不改 `client-mod/`；不伪造 YSM 协议；不做 DRM；不做支付 / 订单 / 抽成。
- **后续可选（本阶段不实现，默认关闭，需服主显式确认风险）**：
  - 服务端下载 / 准备授权模型到 YSM 服务端目录：需先新增后端“API Key + 目标 UUID 有效授权”的受控下载接口；只下载该 UUID 被授权模型；写入 `custom/` 的模型可能被本服拥有 YSM 的玩家拿到 / 使用（防小人不防君子，非 DRM），`auth/` 另需 `/ysm auth`；平台不自动执行 `/ysm auth`；`/ysm model reload` 只可能作为未来显式配置且默认关闭；必须真实验证 YSM 2.6.5 原生同步与 issue #444。
  - 自有客户端通道通知已装 `client-mod` 玩家触发同步：需升级 `client-mod` 与自有 Forge SimpleChannel，非 MVP 必须；当前只依赖客户端现有进服同步逻辑。
- **YSM 原生同步与 issue #444**：当前没有多台真实客户端 + 专服验收环境，YSM 原生同步 / issue #444 风险记录为“待真实环境手动验收”，不阻塞 Phase 3A MVP；调研结论见根目录 `STAGE3_RESEARCH.md`。

## 7. 已验证范围与待手动验收

- 自动化：`mc_gradle build` **BUILD SUCCESSFUL**；JUnit **39 passed**（0 failed / 0 skipped）。
- 真实 Forge 1.20.1-47.3.0 专用服务器（`gradlew runServer` 临时目录，`online-mode=true`）冒烟：模组加载并生成 `config/ysm_platform_server.toml`（默认空 API Key、后端查询未启用、正版在线检查开启）；RCON 执行 `/ysmplatform status` / `reload` / `lookup Steve`（离线玩家提示）均正常输出脱敏结果。
- **待手动验收**：真实正版玩家进入 Forge 专服后 `PlayerLoggedInEvent` → 后端查询 → 在线 OP 聊天栏摘要；真实后端 API Key 探测（本机 Forge 冒烟只验证默认空配置，HTTP 行为由 13 项 mock HTTP 单元测试覆盖）；真实 YSM 2.6.5 客户端 + 多客户端原生同步 / issue #444；Forge 47.4.x；服务端模型准备 / 自有客户端通道（未实现，不在本阶段验收）；真实 Microsoft OAuth / 阶段二图形客户端验收仍按原清单。
