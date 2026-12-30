# YsmPlatformBridge — Paper/Spigot 1.20.1 服务端桥接插件（阶段三）

> **⚠️ 已废弃 / 路线取消（2026-12-30 路线纠正）**：本目录为上一轮已提交的 Paper/Spigot 插件历史快照（`server-plugin/` 0.3.0，提交 `fd7b309`）。阶段三已改为 **Forge 1.20.1 服务端模组 / 兼容层（先调研）**，本插件**不再继续开发、不再构建 / 发布 / 使用、不再维护**；以下安装 / 配置 / 验收说明仅作历史存档。最新调研见根目录 `STAGE3_RESEARCH.md`，最新路线见 `README.md` 第 23 节与 `SPEC.md` 第 17 节。本轮只加废弃标记，未修改本目录源码。

面向 **正版在线独立服务器（`online-mode=true`）** 的最小服务端插件：
玩家进服时用服务端可信 UUID 异步调用平台后端 `GET /api/users/lookup/{uuid}?include=version`（`X-API-Key`），
缓存结果，并只在聊天栏向玩家本人提示其已授权模型；提供 OP 命令 `lookup / reload / status`。

- 版本：`0.3.0`（jar：`build/libs/ysm-platform-server-0.3.0.jar`）
- 平台：Paper / Spigot 1.20.1（Bukkit `api-version: '1.20'`，仅使用 Bukkit 公共 API；真实冒烟在 Paper 1.20.1 build 196）
- 构建：JDK 17 + Gradle 8.8 wrapper（仓库不写本机路径；Gradle 可用 `JAVA_HOME` 或用户级 `org.gradle.java.home` 指向 JDK 17）
- 不依赖 YSM 模组 / 插件；**不注册任何频道、不发送任何 YSM 或自有 payload、不执行任何预置命令、不做客户端广播、不下发 / 不接收客户端令牌**
- 不新增支付 / 订单 / 购买 / 抽成

## 1. 构建与测试

```bat
cd server-plugin
gradlew.bat build
```

- 产物：`build/libs/ysm-platform-server-0.3.0.jar`（约 46 KB，不含 paper-api / Gson；Gson 使用服务端自带库）。
- 测试：`gradlew.bat test`（JUnit 5，42 个：配置 7 / HTTP lookup 14 / 命令与权限 11 / 加入协调 10；使用 JDK `HttpServer` 作 mock HTTP，无需真实后端）。
- 依赖仓库：`https://repo.papermc.io/repository/maven-public/`（Paper API 1.20.1-R0.1-SNAPSHOT）与 Maven Central。

## 2. 安装

1. 确认服务器 `server.properties` 中 **`online-mode=true`**。离线模式（`false`）下插件会记录严重错误并停用，不伪造 UUID。
2. 把 `ysm-platform-server-0.3.0.jar` 放入服务器 `plugins/` 目录。
3. 重启服务器（不要只热重载服务器）。首次启动生成 `plugins/YsmPlatformBridge/config.yml`；此时默认 `api-base-url` / `api-key` 为空，插件启用但后端查询关闭（安全默认）。
4. 在平台网页用管理员登录 →「API Key」创建 Key（`ysm_` 开头），复制明文（只显示一次）。
5. 编辑 `plugins/YsmPlatformBridge/config.yml`：
   ```yaml
   api-base-url: "http://127.0.0.1:8000"   # 或 https://你的平台域名（可带路径前缀，不带 query/fragment/用户信息）
   api-key: "ysm_这里替换为你的APIKey"
   ```
   也可在控制台执行 `ysmplatform reload` 使配置生效（不需要重启服务器；reload 会清空缓存）。
6. 控制台执行 `ysmplatform status`：启用后应看到“正在探测后端可达性...”，随后“后端探测：可达，API Key 有效（HTTP 200...）”。

> 安全：`config.yml` 含有 API Key，请限制文件权限，不要提交到 Git 或截图公开。插件日志、命令输出不打印 Key 明文；但服务器控制台的 `status` 输出仅做脱敏，不会回显 Key。

## 3. config.yml 配置

| 键 | 默认 | 说明 |
| --- | --- | --- |
| `api-base-url` | `""` | 后端根地址，仅 http/https 绝对地址，可带路径前缀，禁止 query / fragment / 用户信息；留空或非法 → 后端查询关闭 |
| `api-key` | `""` | 平台 API Key；只在文件与 `X-API-Key` 请求头出现；留空 / 含空白或控制字符 → 后端查询关闭；日志与命令输出永不显示 |
| `lookup-timeout-seconds` | `3` | 单次 HTTP 超时（1..60 秒） |
| `cache-seconds` | `300` | 成功结果按 UUID TTL 缓存（0..86400；0 不缓存） |
| `failure-cache-seconds` | `15` | 失败结果短缓存（0..3600；减少后端故障时的重复请求 / 日志） |
| `notify-player` | `true` | 是否向玩家本人聊天栏提示已授权模型名称 / 版本；不向其他人广播；关闭后仍照常查询并写日志（FINE 成功 / WARNING 失败） |
| `trigger-client-sync` | `false` | **预留未实现**：本版本没有任何自有客户端频道 / payload；只能为 `false`。设为 `true` 会被忽略并记录 WARNING，`status` 也会显示已忽略 |
| `max-concurrent-requests` | `2` | 异步 HTTP 最大并发线程数（1..16） |
| `max-queued-requests` | `32` | 等待队列容量（0..1024）；满则立即降级为限流跳过，不缓存拒绝结果 |
| `log-level` | `"INFO"` | 插件日志级别：`INFO` / `WARNING`（`WARN`）/ `SEVERE` / `CONFIG` / `FINE`（`DEBUG`）/ `FINER` / `FINEST` / `ALL` / `OFF` |
| `command-templates` | `[]` | 可选：查询成功且玩家至少有一个授权模型时，在主线程为每个模板执行一次控制台命令；默认空 = 不执行任何外部命令。仅支持占位符 `{player}`（服务端在线玩家名）与 `{uuid}`（服务端 UUID）；不提供模型名 / Key 占位符；插件不预设任何 YSM 指令，详见下文 |

非法数字 / 超范围 / 非法布尔值会回退到默认值并把“配置提示”写到日志与 `status`（不会打印 Key 原文）。非法 URL / Key 直接禁用远程查询。

### 可选外部命令模板（默认关闭）

```yaml
# 仅当服主明确知道自己服务器的命令时才填写；插件默认不执行任何命令，也不预设 /ysm 指令。
command-templates:
  - "tell {player} 平台授权已同步"
```

- 触发时机：一次**新的**成功查询（非缓存命中）且模型数 ≥ 1，结果切回主线程后为每个模板调用一次控制台命令。
- 占位符：仅 `{player}`、`{uuid}`；模板中的任何 `{其他}` 都会被配置校验拒绝并忽略；含换行 / 控制字符 / `§` / 超长的模板被拒绝。
- 模型名不会进入命令；模板原文不写日志（执行异常也只记录异常类名）。
- 是否需要 / 存在 `/ysm` 取决于服主服务端是否安装 YSM 服务端模组（纯 Paper/Spigot 不存在）；插件不假定、不自动调用 `/ysm`。

## 4. 管理员命令（权限 `ysmplatform.admin`，默认 OP）

| 命令 | 说明 |
| --- | --- |
| `/ysmplatform lookup <在线玩家名>` | 实时强制查询（绕过新鲜缓存，仍参与并发去重）并输出脱敏结果：玩家名、UUID、耗时、模型 id / 名称 / 版本；失败输出降级原因。玩家必须在线；控制台可用 |
| `/ysmplatform reload` | 重新读取 config.yml、重建查询服务并清空缓存；YAML 格式错误保留原配置 |
| `/ysmplatform status` | 显示插件版本、正版在线校验、后端查询开关、API 地址、API Key 是否已配置（脱敏）、超时 / 缓存、通知 / 模板、`trigger-client-sync` 未实现提示、缓存条目与统计（请求 / 成功 / 失败 / 缓存命中 / 并发去重 / 限流丢弃），启用时异步探测后端可达性并回报 |
| `/ysmplatform` 或未知子命令 | 帮助 |

Tab 补全：子命令与在线玩家名；无权限执行者被拒绝。

## 5. 玩家进服行为与降级

1. `PlayerJoinEvent` 触发，取 `event.getPlayer().getUniqueId()`（`online-mode=true` 下由服务端验证正版会话生成，可信）。
2. 若后端查询已启用：在后台守护线程池异步 `GET {api-base-url}/api/users/lookup/{uuid}?include=version`，请求头带 `X-API-Key`。**绝不在主线程做 HTTP**。
3. 成功：结果按 UUID 缓存；回调切回服务器主线程，若玩家仍在线，仅向该玩家发送例如：
   `[YSM 平台] 当前账号已授权 2 个模型：星穹列车（1.2.0）、旧后端模型`
   模型名 / 版本清理控制字符与 `§` 并截断；最多展示前 8 个。`notify-player: false` 则不发送。
4. 失败（超时 / 无法连接 / 401 / 5xx / 非法响应 / 限流等）：记录安全日志并降级；**不踢人、不阻止进服、不向玩家发送失败消息**；同一 UUID 的限流 / 回调异常日志 60 秒内最多一次。失败短缓存避免后端故障时继续放大请求；后续玩家仍可能重试（TTL 过后）。
5. 可选命令模板仅在新查询成功且至少 1 个模型时执行（见第 3 节）。
6. 玩家在结果返回前离线：按 UUID 查在线玩家为空 / 非在线则丢弃，不发送。
7. 不修改玩家背包 / 位置 / 权限，不发送插件频道消息，不广播任何玩家授权信息。

## 6. 边界（必须保持）

- 仅正版在线独立服务器；`online-mode=false` 明确提示 `不支持离线 UUID，仅正版在线` 并停用。不伪造 UUID，不支持离线 / 盗版。
- **不研究、不实现、不发送 YSM 网络数据包 / `ysm.network` 协议**；不注册任何自有或 YSM 频道；`trigger-client-sync` 未实现。
- 不假定 `/ysm` 命令存在；不自动执行 `/ysm`、不自动切模、不做客户端广播。
- 客户端令牌 / 网页 JWT 不发送给服务器或其他玩家；服务端只用平台 API Key 调后端只读 lookup。
- 不直连平台数据库；后端 API Key 鉴权 / 客户端令牌 UUID 校验 / 现有下载校验 / 提示逻辑全部保留。
- 不新增支付 / 订单 / 购买 / 抽成功能。

## 7. 手动验收（非开发者步骤）

完整版见根目录 `README.md` 第 21 节；简版：

1. 启动平台后端（本地测试可双击根目录 `start-backend.cmd`，以 `DEV_TEST_LOGIN_ENABLED=true` 本地模式登录后台），管理员创建 API Key 并复制。
2. 下载 Paper 1.20.1，确认 `server.properties` 的 `online-mode=true`，同意 `eula.txt`，把本插件 jar 放进 `plugins/` 后启动。
3. 编辑 `plugins/YsmPlatformBridge/config.yml` 填写 `api-base-url` 与 `api-key`；控制台执行 `ysmplatform reload`，再执行 `ysmplatform status`，应显示“后端探测：可达，API Key 有效”。
4. 用正版账号进入服务器：该玩家聊天栏应看到 `[YSM 平台] 当前账号已授权 N 个模型：...`（无授权则显示没有已授权模型）；其他玩家看不到该提示。控制台执行 `ysmplatform lookup <玩家名>` 应输出模型 id / 名称 / 版本；控制台日志不应出现 API Key 明文。
5. 手动触发同步：本阶段**不支持服务器触发客户端同步**（`trigger-client-sync` 未实现，无客户端 payload）。客户端仍使用自己的 `/ysmplatform sync` 手动同步或按阶段二说明操作；服务端插件只做查询 / 提示。
6. 停掉后端再进服 / 执行 `status`：玩家不被踢、不进服失败、不刷失败提示；控制台出现一条降级 WARN；`status` 显示“后端探测：失败 —— 无法连接后端...插件已降级”。重新启动后端后等待失败短缓存过期（默认 15 秒）或 `ysmplatform reload`，即可恢复。
7. 把 `server.properties` 改为 `online-mode=false` 重启：控制台出现 `检测到 online-mode=false：不支持离线 UUID，仅正版在线` 且插件停用；改回 `true` 恢复。

## 8. 测试与已验证范围

- 自动化：42 个 JUnit 测试通过（配置读取 / 默认安全 / 脱敏；lookup 成功解析 / 旧后端无 version 兼容由解析逻辑覆盖 / 401 / 500 / 超时 / 不可达 / 非法响应 / 响应过大 / 重定向不跟随；成功 TTL / 强制刷新 / 探测不缓存；失败短缓存与日志不重复；并发去重；固定并发 + 队列限流；关闭；命令权限 / lookup / reload / status / 探测 / 脱敏 / 补全；加入事件 / 仅通知本人 / 模板仅主线程 / 默认不执行 / 空授权不执行 / 失败静默降级 / 日志节流 / 离线丢弃 / future 未完成不提前提示）。
- 真实 Paper 1.20.1 build 196（Java 17.0.8）冒烟：插件加载启用、默认配置 `status` / `reload` / `lookup`（离线玩家）、真实后端 API Key 探测 HTTP 200（88 ms）、后端停止降级提示且服务器正常、`online-mode=false` 停用提示、Paper 日志无 API Key 明文。
- 未自动化 / 待人工验收：真实正版账号图形客户端进服看聊天栏；Spigot 1.20.1 实机；真实 Forge 47.3.0 + YSM 客户端（本插件不含客户端 payload）；代理转发场景。

调研依据与 API 核对记录见根目录 `STAGE3_RESEARCH.md`；阶段三范围、手动验收与边界见根目录 `README.md` 第 21 节、`SPEC.md`、`PROGRESS.md`。
