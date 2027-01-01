# YSM 模型授权平台 · Forge 1.20.1 客户端基础模组（阶段二 · 独立客户端令牌版 0.2.0）

`client-mod/` 是平台阶段二的**仅客户端** Forge 模组（Minecraft 1.20.1 / Forge 47.3.0，Java 17），
modId `ysm_platform_client`，产物 `build/libs/ysm-client-0.2.0.jar`。

它用**独立客户端令牌**（不是网页登录 JWT）把平台的授权模型安全地下载到本机 YSM（Yes Steve Model）模型目录下
**平台自己管理的逐玩家目录**：

- 独立客户端令牌：网页「账号管理 → 客户端令牌」生成（明文只显示一次，后端只存 SHA-256 哈希）、列表、撤销、重新生成
- 客户端每次请求同时携带 `Authorization: Bearer <客户端令牌>` 与 `X-Minecraft-UUID: <当前游戏玩家正版 UUID>`；后端强制校验
  “令牌有效未撤销 + 绑定 UUID == 当前游戏玩家 UUID + 账号 active + 已验证”，授权按该 UUID 查询
- 客户端按当前游戏 UUID 分文件保存令牌，不同正版账号的令牌绝不混用；UUID 不匹配提示“该令牌属于其他正版账号”，不保存
- 进入世界时按当前游戏 UUID 冷却同步；`/ysmplatform set-url`、`login`、`sync`、`status`、`browser`、`logout`、`help`
  （命令别名 `/model-platform`）
- 拉取 `GET /api/client/models/mine`（当前 UUID 有效授权的模型，受控下载地址，不含外链真实 URL）
- 运行时动态探测 YSM 模型目录（YSM 2.x `config/yes_steve_model/custom` 或 YSM 3.x 快照 `ysm/model`）
- 逐玩家隔离目录 `<YSM模型目录>/ysm-platform/<当前游戏 UUID>/`
- 下载进度（动作栏 + 聊天栏结果）
- 受控下载 `GET /api/client/models/{id}/download`（Bearer 客户端令牌 + `X-Minecraft-UUID`；跨源重定向同时丢弃两个头）
- 临时文件下载 → 类型（YSGP 文件头）/ 大小 / SHA-256 校验 → 通过才原子替换；失败保留旧模型；本地只留当前生效版本
- 完成后**只给聊天栏 / 动作栏提示**：新模型 `模型「<名>」已下载，请重载 YSM（或执行 /ysm model reload / 重进世界）后自行切换`；更新 `模型「<名>」已更新，请重载/重启游戏后生效`；授权撤销 / 删除清理 `模型「<名>」授权已撤销/已清理，重载后生效`
- **不自动执行任何 YSM 指令**（包括 `/ysm model reload`、`/ysm auth`），不自动重载 YSM，不自动切换模型；是否重载与切换完全由玩家自行决定（提示里的 `/ysm model reload` 只是一段说明文字，客户端不会调用命令执行 API）
- 令牌无效 / 已撤销 / 401 / 403：**直接中止同步，保留本地旧模型与玩家文件**，提示重新生成令牌并重新绑定
- 授权撤销 / 模型删除（`/api/client/models/mine` 中消失）：只清理平台管理目录里由平台记录的文件，绝不触碰玩家自己放的文件

**明确不在阶段二范围内**（本模组没有相关代码）：任何 YSM 频道 / payload / 协议调用、任何广播或联机同步、
任何自动执行 YSM 指令（`/ysm model reload`、`/ysm auth` 等）、任何自动重载或自动化切换模型、任何 `server-plugin` / `ysm-adapter`。模组不引用 YSM 的任何类，也不读写 YSM 的配置；
**路线调整（已归档说明）**：原阶段三「单人 / 局域网客户端广播 + YSM 网络协议适配」已取消 / 降级为远期可选（不再研究 / 不实现 / 不发送 YSM 网络数据包或频道，禁止臆造协议 / 频道 / payload）；旧 **Spigot/Paper 1.20.1 服务端插件**路线已取消并物理删除（当前仓库无 `server-plugin/` 目录与代码）。**当前阶段三为 Forge 1.20.1 服务端模组**：`server-mod/` **0.3.0**（modId `ysm_platform_server`）已实现并上线，服务端可信 UUID 查询授权 → 自动下载 / 校验 / 原子放置 → 自动调用 YSM 2.6.5 原生 `auth` 与合并重载，并支持无人授权模型宽限期自动清理；详见根 `README.md`、`server-mod/README.md`、`PROGRESS.md`。本客户端模组边界保持不变——独立服务器下由服务端模组 / 服主配置配合，不自动执行任何 `/ysm` 指令、不自动重载、不自动切模。
只向 YSM 会扫描的模型目录写入标准 `.ysm` 文件。

> “动态探测 / 目录布局”依据（核对日期 2026-12）：
> YSM 官方 Wiki <https://ysm.cfpa.team/en/wiki/type/>（2.x：`<gameDir>/config/yes_steve_model/` 下
> `custom/`、`auth/`、`export/` 等；自 2.2.1 起 `custom/` / `auth/` 内的子目录可嵌套最多 16 层并被识别）；
> YSM 官方仓库 `dev/1.20` 快照说明
> <https://github.com/YesSteveModel/YesSteveModel/blob/dev/1.20/docs/snapshot-release-notes/players.md>
> （3.x 快照 modId `ysm`：当前实例目录 `<gameDir>/ysm/model`，旧版 `config/yes_steve_model/custom|auth` 已废弃不再扫描）。

## 1. 构建与测试

环境要求：

- **Minecraft 1.20.1 + Forge 47.3.0**（构建坐标 `net.minecraftforge:forge:1.20.1-47.3.0`，映射 official 1.20.1）
- **JDK 17**：ForgeGradle 6.0.54 + Gradle 8.8；Gradle 8.8 本身需要运行在 **JDK 17–21** 上（不能运行在 Java 26 等更新版本上），
  foojay 0.7.0 只负责自动下载**编译工具链**（17）
- Gradle Wrapper **8.8**（`gradle/wrapper/gradle-wrapper.properties`，无需预装 Gradle）

**仓库里的 `gradle.properties` 不含任何本机 JDK 绝对路径**（不要提交 `org.gradle.java.home` 的机器相关值，也不会有任何个人机器路径）。
在每台机器上任选一种本机方式提供 JDK 17（均不入库）：

```powershell
# 方式 A（推荐）：只在当前终端设置 JAVA_HOME 指向本机 JDK 17，再运行 wrapper
$env:JAVA_HOME = '<你机器上的 JDK 17 目录>'
$env:Path = "$env:JAVA_HOME\bin;$env:Path"
cd client-mod
.\gradlew.bat build

# 方式 B（本机永久生效、不进入任何仓库）：写用户级 Gradle 配置
#   文件：%USERPROFILE%\.gradle\gradle.properties   （Linux / macOS：~/.gradle/gradle.properties）
#   内容一行：org.gradle.java.home=<你机器上的 JDK 17 目录（建议正斜杠）>
# 之后直接运行 wrapper 即可。该文件在任何仓库之外，永远不会被 git 提交。
```

```powershell
cd client-mod
.\gradlew.bat build          # 编译 + JUnit 测试 + 重新混淆（reobfJar）产物
.\gradlew.bat test           # 只跑 JUnit 测试
```

产物：`build/libs/ysm-client-0.2.0.jar`（reobf 后，拖进客户端 `mods/`）。
本模组是仅客户端模组（`IExtensionPoint.DisplayTest.IGNORESERVERONLY`），服务器不需要安装。

真实后端端到端验收（默认跳过；需要一次性临时后端，见 `MANUAL_ACCEPTANCE.md` 的临时后端启动命令）：

```powershell
# 回到 client-mod/（后端已在 127.0.0.1:8765 用临时库 + DEV_TEST_LOGIN_ENABLED=true 启动）：
.\gradlew.bat test "-Dysm.platform.integration.url=http://127.0.0.1:8765" --tests "*RealBackendIntegrationTest"
```

`RealBackendIntegrationTest` 执行完整链路：网页测试登录（仅测试脚手架用来扮演网页用户）→ 作者上传两个私有模型 →
只授权其中一个给 TestPlayer UUID → 玩家生成独立客户端令牌 → `/api/client/me`（Bearer 客户端令牌 + `X-Minecraft-UUID`）→
UUID 不匹配 403 `client_token_uuid_mismatch`（“该令牌属于其他正版账号”）→ 网页 JWT 被本地拒绝 →
`/api/client/models/mine` 只含已授权模型且下载地址为受控地址 → 未授权模型下载 403 → 同步安装 + 校验 →
二次同步 unchanged → 作者更新文件 → 客户端替换且旧版本不保留 → 重新生成令牌（旧令牌立即 401）→
撤销令牌后本地旧模型仍在 → 新令牌继续同步 unchanged → 作者立即撤销授权 → 客户端只清理平台管理目录中的模型，玩家自己放的 `.ysm` 仍在。

### 本机验证记录（2026-12-29 阶段二修订后）

- 使用**环境变量 `JAVA_HOME` 指向 JDK 17**（临时移开用户级配置）直接运行 wrapper 构建：**BUILD SUCCESSFUL**；
  之后用用户级本地配置运行 `mc_gradle build` 同样成功；项目 `gradle.properties` 无 `org.gradle.java.home` 值。
- 客户端 JUnit：**44 项通过** + 真实后端端到端 **1 项通过**（默认运行跳过端到端：44 passed, 1 skipped）。
- 后端全量回归：见根 `README.md` 第 15 节 / `PROGRESS.md` 顶部（阶段二修订后记录）。
- 未在本机启动带图形界面的真实 Minecraft 客户端（无正版启动会话 / 无头 OpenGL 环境），游戏内手动验收步骤见
  `MANUAL_ACCEPTANCE.md`；核心同步逻辑、HTTP 契约、真实后端全链路均已自动化覆盖。

## 2. 安装与配置

1. 把 `build/libs/ysm-client-0.2.0.jar` 放进 Minecraft 1.20.1 Forge 47.x 客户端实例的 `mods/`。
2. 启动一次游戏生成 `config/ysm_platform_client-client.toml`，然后任选其一设置平台地址：
   - 游戏内执行 `/ysmplatform set-url <平台地址>`（推荐，立即写入配置）；或
   - 退出游戏后编辑配置里的 `platformBaseUrl` 再重启。
3. 在网页「账号管理 → 客户端令牌」生成并复制令牌，在游戏内 `/ysmplatform login <客户端令牌>`（或复制后 `/ysmplatform login` 读剪贴板）绑定。
4. 进入任意世界即可自动冷却同步；也可随时用 `/ysmplatform sync` 手动同步。

### 配置项（`config/ysm_platform_client-client.toml`，Forge CLIENT 配置）

| 键 | 默认值 | 说明 |
| --- | --- | --- |
| `platformBaseUrl` | `""`（空） | **必填**。平台根地址；**没有、也不会写死任何本机/回环默认值**。只接受 `http://` 或 `https://` 绝对地址，可带路径前缀；不能带查询参数 / 锚点 / userinfo。生产建议 HTTPS。`/ysmplatform set-url <url>` 会校验并写回该键；修改地址后旧会话失效，需要重新绑定。 |
| `syncCooldownSeconds` | `300` | 进入世界自动同步的冷却秒数，**按当前游戏玩家 UUID 分别计时**（存放在该 UUID 的状态文件，重进游戏 / 重启仍生效）。`0` = 每次进入世界都尝试。手动 `/ysmplatform sync` 不受冷却限制。 |
| `requestTimeoutSeconds` | `30` | 连接平台 / 读取响应头的超时秒数（5–300）。 |
| `maxDownloadBytes` | `268435456`（256 MiB） | 单个模型允许下载的最大字节数硬上限（1 KiB–2 GiB）；平台声明的 `file_size` 超过上限时不会发起下载。 |
| `ysmModelDirectoryOverride` | `""` | 留空 = 运行时自动探测。填写时必须是**已存在**的目录，指向 YSM 扫描模型的根目录（如 `config/yes_steve_model/custom` 或 `ysm/model`）；相对路径相对游戏目录。覆盖目录不存在时不静默回退。 |

客户端自己的数据放在 `<游戏目录>/ysm-platform/`（与 YSM 无关）：

- `sessions/<当前游戏玩家 UUID>.json`：当前正版账号绑定的客户端令牌（`baseUrl`、令牌、令牌摘要 id / label / prefix、账号摘要）。
  **按当前游戏 UUID 分文件保存**，切换正版账号时不会混用其他 UUID 的令牌；令牌与平台地址绑定，地址变更后旧令牌不会被发往新地址。
- `players/<当前游戏玩家 UUID>.json`：该 UUID 的冷却时间、上次成功同步时间、当前生效模型清单（`modelId → 文件名 / SHA-256 / 大小 / 安装时间`）、
  更新后旧文件删除失败的待重试列表。
- 旧版本（复用网页 JWT 时期）的 `session.json` 不再被读取，发现即删除；旧 `dev-login` 命令已移除。

> 令牌以明文保存在本机 `sessions/<uuid>.json`（模组访问平台必需，可在网页随时撤销；平台数据库只存哈希、只显示前缀）。
> 模组不会把完整令牌写入日志、聊天栏或任何提示，也不会发给第三方主机。

## 3. 登录与令牌（独立客户端令牌）

1. 在浏览器打开 `<platformBaseUrl>/admin/`，用 Microsoft 账号（或本地测试环境账号）登录。
2. 侧栏「账号管理」→ 页面下方 **“客户端令牌”** 区域：
   - 填写可选名称 / 设备标签 → 点 **生成客户端令牌**；
   - 生成结果**明文只显示这一次**，立即点「复制令牌」保存（关闭 / 刷新后只会显示前缀，遗失只能撤销并重新生成）；
   - 同时显示归属：`<正版名> · <UUID 后 6 位>`；列表显示名称、前缀、创建时间、最后使用时间、状态（有效 / 已撤销）；
   - 可对单个令牌 **撤销**（立即失效）或 **重新生成**（旧令牌立即撤销，新令牌明文只显示一次）。
3. 游戏内先设置平台地址（首次）：`/ysmplatform set-url <平台地址>`。
4. 游戏内绑定：`/ysmplatform login <客户端令牌>`，或先把令牌复制到剪贴板再执行 `/ysmplatform login`。
5. 客户端读取**当前游戏玩家的正版 UUID**（启动器账号 `Minecraft.getUser().getProfileId()`），与令牌一起发给
   `GET /api/client/me`；后端校验令牌有效未撤销、账号 active 且已验证、**令牌绑定的 `minecraft_uuid` == `X-Minecraft-UUID`**。
   - 匹配：按当前玩家 UUID 保存到 `sessions/<uuid>.json`，提示绑定成功（只显示账号 / 令牌标签 / 前缀），并立即同步一次。
   - 不匹配：提示 **“该令牌属于其他正版账号，未保存令牌”**，不写入任何令牌。
   - 令牌无效 / 已撤销：提示客户端令牌无效或已被撤销，要求在网页重新生成并绑定。
6. 切换正版账号（启动器切换账号）后进入世界：当前 UUID 没有会话 → 提示尚未绑定，不会复用其他账号的令牌。
7. `/ysmplatform logout` 只删除当前正版账号的本地令牌文件；平台上的令牌仍有效，可在网页撤销。已下载模型保留。

> 本地联调（`DEV_TEST_LOGIN_ENABLED=true`）：`/ysmplatform status` 会显示客户端读取到的当前游戏玩家名与正版 UUID（不是秘密，可直接复制到网页）。
> 在网页登录页使用 **“模拟微软验证登录”**（输入真实 UUID + 正版名，查找或创建已验证账号）或由管理员在「系统设置 → 开发测试账号绑定」把 TestUser / TestAuthor 绑定到该真实 UUID，
> 再用该账号在「账号管理 → 客户端令牌」生成令牌即可；无需把启动器改成离线 / 测试 UUID，也不需要等待 Mojang API 审批。
> 生产模式（`DEV_TEST_LOGIN_ENABLED=false`）会隐藏并拒绝全部开发测试入口，仍只允许 Microsoft OAuth。详见 `MANUAL_ACCEPTANCE.md`。
> 客户端在进入世界与绑定令牌时把当前玩家名 / UUID 写入 `logs/latest.log`（`ysm_platform_client`），不会输出完整客户端令牌。

### 命令（客户端命令，仅本机执行，不发送到服务器；`/model-platform` 为等价别名）

| 命令 | 行为 |
| --- | --- |
| `/ysmplatform set-url <平台地址>` | 校验并保存平台根地址到客户端配置（`platformBaseUrl`）；不合法地址拒绝并提示 |
| `/ysmplatform login [客户端令牌]` | 用当前游戏正版 UUID 校验并绑定独立客户端令牌；无参数时读取剪贴板；成功后自动同步一次 |
| `/ysmplatform sync` | 立即同步（不受冷却限制） |
| `/ysmplatform status` | 显示平台地址、**当前游戏玩家名与 Minecraft 正版 UUID**（方便复制到网页绑定测试账号）、令牌绑定（标签 / 前缀 / 令牌 ID，不回显完整令牌）、YSM 目录、平台管理目录、本地模型数与最近同步时间 |
| `/ysmplatform browser` | 打开平台网页后台（登录后在「账号管理 → 客户端令牌」生成并复制令牌） |
| `/ysmplatform logout` | 解绑当前正版账号的本地客户端令牌文件 |
| `/ysmplatform help` | 命令说明 |

## 4. 与后端的接口契约

客户端只使用以下**客户端令牌专用接口**（均在 `/api/client/*`，只接受 `ysm_client_...` 前缀的独立客户端令牌 +
`X-Minecraft-UUID` 头；**网页登录 JWT 在 `/api/client/*` 一律 401**；客户端令牌也不能调用任何网页接口）：

| 接口 | 作用 |
| --- | --- |
| `GET /api/client/me` | 校验令牌 + UUID；返回账号与令牌摘要（id / label / prefix / status，无明文 / 哈希） |
| `GET /api/client/models/mine` | 返回令牌绑定 UUID 的有效授权模型：`id, name, version, source_type, file_size, sha256_hash, download_url`（恒为受控地址 `<base>/api/client/models/{id}/download`）, `updated_at`；`Cache-Control: no-store` |
| `GET /api/client/models/{id}/download` | 再次校验令牌 UUID 对目标模型有有效授权（active 或未到期 pending_revoke）且模型可访问；上传模型返回 `application/octet-stream` 附件，外链模型 307 到外链 |

网页管理接口（只接受网页登录 JWT；仅能管理当前登录用户自己的令牌）：

| 接口 | 行为 |
| --- | --- |
| `GET /api/auth/client-tokens` | 列表：`id, label, prefix, minecraft_uuid, status, is_active, created_at, last_used_at, revoked_at`（无明文 / 哈希） |
| `POST /api/auth/client-tokens` `{label?}` | 生成：明文 `token` 只在本次响应返回一次；要求账号 `minecraft_verified=true` 且有已验证 UUID；标签默认“客户端令牌”，≤64 字符 |
| `DELETE /api/auth/client-tokens/{id}` | 撤销自己的令牌：`status=revoked`、`revoked_at` 写入，立即 401；已撤销再撤销 409 `client_token_revoked` |
| `POST /api/auth/client-tokens/{id}/regenerate` | 重新生成自己的令牌：旧令牌立即撤销，新令牌沿用标签并绑定当前已验证 UUID，返回新明文一次；已撤销令牌 409 |

数据库表 `client_tokens`：`id, user_id, minecraft_uuid, label, token_hash(unique), prefix, status(active/revoked), created_at, last_used_at, revoked_at, revoked_by_id`。
只存 `SHA-256` 哈希；`last_used_at` 在每次客户端请求校验通过后更新；明文不落库、不写日志、列表接口永不回传。

客户端错误语义：令牌缺失 / 无效 / 已撤销 / 网页 JWT → 401 `client_token_invalid`；缺 / 非法 `X-Minecraft-UUID` → 401
`minecraft_uuid_required` / `minecraft_uuid_invalid`；令牌 UUID != 请求头 UUID → 403 `client_token_uuid_mismatch`（“该令牌属于其他正版账号”）；
账号禁用 / 未激活 → 403 `client_account_disabled` / `client_account_inactive`；账号删除 → 401。

## 5. 同步、目录探测与替换规则

### 5.1 进入世界自动同步（按当前游戏 UUID 冷却）

`ClientPlayerNetworkEvent.LoggingIn` → 若 `platformBaseUrl` 已配置：
删除旧版 `session.json` → 读取当前游戏玩家正版 UUID → 读取 `sessions/<uuid>.json`（必须与当前地址匹配且账号 UUID 一致，否则提示未绑定 / 重新绑定）→
读取 `players/<uuid>.json` 的 `lastAttemptAt`，距 `syncCooldownSeconds` 不足则跳过 → 记录尝试时间并异步同步。
不同正版账号各自计时、各自目录、各自令牌文件。每次游戏进程对每个“UUID + 平台地址”只提醒一次去生成令牌。
所有网络 / 磁盘 I/O 在独立守护线程 `ysm-platform-sync`；聊天栏 / 动作栏提示切回客户端主线程。同一时刻只允许一个同步任务。

### 5.2 拉取与下载

同步先调用 `/api/client/me` 校验令牌与 UUID（撤销 / 失效 / 不匹配会在这里失败并**直接中止，不进入同步状态机 → 本地旧模型与清单完全不变**），
再调用 `/api/client/models/mine` 取当前 UUID 有效授权且仍可访问的模型；客户端不使用列表里的 `download_url` 直连第三方，
统一请求受控接口 `GET /api/client/models/{id}/download`（Bearer 客户端令牌 + `X-Minecraft-UUID`）：上传模型直接 200；
外链模型由后端 307 到外链后继续，**重定向到非同源地址时同时丢弃 `Authorization` 与 `X-Minecraft-UUID`**，绝不把令牌发给第三方主机
（最多跟随 5 次重定向，只允许 http/https）。

### 5.3 动态探测 YSM 模型目录（`YsmDirectoryLocator`）

运行时按以下顺序判定（`ModList.get()::isLoaded` 注入真实模组列表；单元测试可注入）：

1. 配置了 `ysmModelDirectoryOverride` → 仅当目录已存在时使用（`Layout.OVERRIDE`）。
2. 加载了 `ysm`（YSM 3.x 快照）且未加载 `yes_steve_model` → `<gameDir>/ysm/model`（`MODERN_INSTANCE`）。
3. 加载了 `yes_steve_model`（YSM 2.x）且未加载 `ysm` → `<gameDir>/config/yes_steve_model/custom`（`LEGACY_CUSTOM`）。
4. 无法判断时按目录存在性启发：`ysm/model` 存在优先，否则 `config/yes_steve_model` 存在用其 `custom/`。
5. 都没有 → 不猜测、不创建随机目录，提示未探测到并告知可用 `ysmModelDirectoryOverride`。

平台管理目录固定为：`<探测到的 YSM 模型目录>/ysm-platform/<当前游戏玩家 UUID>/`。
选择的理由：YSM 2.2.1+ 递归识别 `custom/` 下最多 16 层子目录，YSM 3.x 快照扫描 `ysm/model`；
因此无需修改 YSM 配置或调用 YSM 协议，YSM 即可把平台下载的 `.ysm` 当作普通本地模型列出，由玩家自行切换。
平台只会写入 / 删除该目录内**自己清单记录过**的文件；YSM 目录其它位置（玩家自己放的文件）与其他目录一律不碰。

### 5.4 下载 → 校验 → 替换（`ModelSynchronizer`）

每个模型独立决策，单个模型失败不影响其它模型：

1. 元数据预检：`id > 0`、`source_type ∈ {upload, url}`、SHA-256 为 64 位十六进制、`file_size > 0` 且不超过 `maxDownloadBytes`。
   不满足直接记为失败，不下载、不删除旧模型。
2. 与本地清单对比：`sha256_hash` 与 `file_size` 都相同且本地文件存在、大小一致 → **unchanged**（不重复下载）。
   内容相同仅模型改名 → 本地原子重命名（不重新下载），旧文件名删除。
3. 需要新增 / 更新：下载到同一管理目录下的 `.tmp/<id>-<时间>-<随机>.part` 临时文件
   （扩展名不是 `.ysm`，YSM 递归扫描不会加载半成品）；流式写盘，超过声明大小或 `maxDownloadBytes` 立即中止。
   失败（网络 / HTTP 401/403/404 等）→ 删除临时文件，**旧模型与旧清单原样保留**。
4. 下载完成后依次校验：非空 → 大小 ≤ 上限 → 大小 == `file_size` → SHA-256 == `sha256_hash` →
   **类型**：`YsmFileValidator` 的 YSGP 文件头预检（规则与后端 `storage.py::is_valid_ysm_file` 一致：
   v1/v2 `YSGP` 魔数 + 大端 crypto 版本 1/2 且 ≥ 24 字节；v3 UTF-8 BOM + `YSGP` 文本头含 `<format>N`(N>0) 与
   `<crypto>3`、NUL 后 4 字节小端 crypto 版本为 3、文件 ≥ 文本头 + 5 + 64 字节）。
   任一失败 → 删除临时文件、**旧模型与旧清单保留**、结果标记“旧版本已保留”。只做结构预检，不解密 / 不执行内容。
5. 全部通过后才替换：`SafeFiles.replaceFile` 先把已有目标文件移到 `.tmp/` 备份，再 `ATOMIC_MOVE`（不支持时退回普通 move）
   落位新文件；落位失败则恢复备份。成功后删除备份。若模型改名导致最终文件名变化，则删除旧文件名文件；
   删除失败（如被占用）记入 `staleFiles`，下次同步开始时重试。
6. 最终文件名为 `<modelId>-<清理后的模型名>.ysm`（去掉控制字符 / 路径分隔符 / 非法符号，重复下划线与首尾 `._` 清理，空名回退 `model`，
   最长 64 字符）；只用 `resolveInside` 解析清单里的文件名，拒绝 `..`、绝对路径、盘符等越界路径。
7. 状态：每次新增 / 更新 / 删除后以临时文件 + 原子移动方式写回 `players/<uuid>.json`。
   每个模型只保留当前生效版本文件；旧版本不保留（临时备份成功后即删除）。

### 5.5 撤销 / 删除清理（模型授权层面）与令牌失效

- `/api/client/models/mine` 中不再出现的模型（授权被撤销 / 到期、模型被删除 / 下架到不可访问等）：逐一按清单文件名
  `Files.deleteIfExists(<管理目录>/<文件名>)`，删除成功才从清单移除并报告 `模型「<名>」授权已撤销/已清理，重载后生效`。
  删除失败（被占用）保留清单条目并在后续同步重试。**永远不会**删除清单之外的文件；玩家放在
  `config/yes_steve_model/custom/`（或 `ysm/model/`）里的任何自有文件都不受影响（自动化测试覆盖）。
- **客户端令牌被撤销 / 失效 / 401 / 403 / UUID 不匹配**：认证步骤直接失败并中止，不调用清理，不修改清单，
  **本地旧模型文件原样保留**；提示令牌无效或已被撤销，要求到网页「账号管理 → 客户端令牌」重新生成并重新 `/ysmplatform login` 绑定。

### 5.6 玩家可见提示

- 新模型下载完成：`[YSM 平台] 模型「<模型名>」已下载，请重载 YSM（或执行 /ysm model reload / 重进世界）后自行切换`（绿色）。多个模型同批完成时每个模型各一条，便于逐个识别。
- 已有模型更新（含改名）：`[YSM 平台] 模型「<模型名>」已更新，请重载/重启游戏后生效`（金色）。多个模型同批完成时每个模型各一条。
- 授权撤销 / 模型删除清理：`[YSM 平台] 模型「<模型名>」授权已撤销/已清理，重载后生效`（灰色）。多个模型同批完成时每个模型各一条。
- 失败（下载 / 校验 / 替换）：`[YSM 平台] 模型「<模型名>」同步失败：<原因>`（红色；`oldVersionKept=true` 且原因未写“已保留”时追加“（旧版本已保留）”）；旧模型与旧清单保持不变。
- 令牌绑定失败：`该令牌属于其他正版账号，未保存令牌…`（UUID 不匹配）或 `绑定失败：客户端令牌无效或已被撤销…`。
- 令牌失效：`客户端令牌校验失败：客户端令牌无效或已被撤销，请在网页「账号管理 → 客户端令牌」重新生成并重新执行 /ysmplatform login 绑定`。
- 手动同步且无任何变化：`[YSM 平台] 同步完成：已是最新（N 个授权模型）`；自动同步无变化保持静默。
- 下载中动作栏：`[YSM 平台] 正在下载 <模型名>：<百分比> (<已下载>/<总量> MiB)`（节流约 150–200ms）。
- 任何提示都不回显完整令牌，最多显示令牌标签与 `ysm_client_xxxxxxxx…` 前缀。
- **客户端不执行任何命令 / 不自动重载 / 不自动切模**：完成提示由纯函数 `core/SyncMessages` 生成，只通过 `player.displayClientMessage(...)` 显示；代码中没有 `performCommand` / `sendCommand` / `runCommand` / `ClientCommandHandler` 等命令执行调用，也没有 `auto_reload` 配置项。提示里的 `执行 /ysm model reload` 只是给玩家的操作建议文本。

## 6. 安全要点

- 平台地址无内建默认值；只接受 http/https 绝对地址，拒绝查询参数 / 锚点 / userinfo。
- 客户端只接受 `ysm_client_...` 独立客户端令牌；网页登录 JWT 在客户端本地即被拒绝，后端 `/api/client/*` 也只接受独立客户端令牌；
  客户端令牌在网页接口一律 401（两套凭证严格分离）。
- 令牌只发往配置的平台源站及其同源重定向；外链重定向同时去除 `Authorization` 与 `X-Minecraft-UUID`；不写日志、不显示在聊天栏。
- 会话按当前游戏 UUID 分文件并与平台地址绑定；切换正版账号或改地址后必须重新绑定；旧版 `session.json` 会被清理。
- 下载内容一律先落 `.part` 临时文件，大小 + SHA-256 + YSGP 头三重校验通过才替换；失败回滚 / 保留旧文件。
- 文件名来自平台下发的模型名，统一清理后才使用；清单路径解析强制限制在玩家管理目录内。
- 令牌文件是本地明文（模组访问平台必需）；网页上可随时单独撤销 / 重新生成，共享电脑请及时撤销。生产必须使用 HTTPS。

## 7. 代码结构

```text
client-mod/
├── build.gradle / settings.gradle / gradle.properties   # ForgeGradle 6.0.54 + Gradle 8.8 + JDK 17 + JUnit 5（无本机路径）
├── MANUAL_ACCEPTANCE.md                                # 非开发者游戏内手动验收清单
├── src/main/resources/META-INF/mods.toml               # modId=ysm_platform_client（ASCII 占位符由 Gradle 展开）
├── src/main/java/com/yesmodel/platform/client/
│   ├── YsmClient.java                                  # @Mod 主类：注册 CLIENT 配置、仅客户端 DisplayTest
│   ├── config/ClientConfig.java                        # ForgeConfigSpec：platformBaseUrl 等 5 项 + 运行时保存
│   ├── client/ClientEvents.java                        # LoggingIn → 同步；RegisterClientCommandsEvent → 命令
│   ├── client/ClientCommands.java                      # /ysmplatform 与 /model-platform 命令树（set-url/login/sync/status/browser/logout/help）
│   ├── client/ClientSyncService.java                   # 调度：令牌绑定、按 UUID 会话 / 冷却、目录探测、进度、结果提示（唯一触碰 MC 类的地方）
│   └── core/                                           # 与 Minecraft 解耦、可单测的核心
│       ├── PlatformUrl.java / Uuids.java               # 平台地址校验、同源判定、UUID 规范化
│       ├── PlatformApiClient.java                      # JDK HttpClient：/api/client/me、models/mine、受控下载（重定向去令牌与 UUID 头）
│       ├── PlatformApiException.java
│       ├── Session.java / SessionStore.java            # 独立客户端令牌会话（按游戏 UUID 分文件、与 baseUrl 绑定）
│       ├── PlayerState.java / PlayerStateStore.java    # 逐 UUID 状态与清单（原子写）
│       ├── YsmDirectoryLocator.java                    # 动态探测两种 YSM 目录布局 + 逐玩家管理目录
│       ├── SafeFiles.java                              # 文件名清理 / 目录内路径校验 / 带备份的原子替换
│       ├── YsmFileValidator.java                       # YSGP v1/v2/v3 文件头预检（与后端规则一致）
│       ├── Sha256.java                                 # SHA-256 流式摘要
│       └── ModelSynchronizer.java                      # 下载 → 校验 → 替换 / 清理 核心状态机
└── src/test/java/...                                   # 44 个 JUnit 用例 + 1 个真实后端端到端用例（默认跳过）
```

## 8. 已知限制

- 图形化游戏内验收（真实 Minecraft 客户端 + YSM 加载模型）需按 `MANUAL_ACCEPTANCE.md` 手动完成；自动化以编译、44 项 JUnit、
  真实后端全链路端到端与 jar 元数据检查为准。
- 目录自动探测面向 YSM 2.2.1+（2.x 最新线）与 3.x 快照；更老的 YSM（≤ 2.2.0）不识别子目录，平台隔离目录中的模型不会出现在其界面（可升级 YSM）。
- 客户端令牌绑定**当前游戏玩家（启动器账号）UUID**；启动器账号与平台账号不一致时会被后端以 “该令牌属于其他正版账号” 拒绝（这是预期安全行为）。
- 客户端令牌无自动过期（可随时在网页撤销 / 重新生成）；`/ysmplatform logout` 只删本地令牌文件，不吊销服务端令牌（网页上可撤销）。
- 下载为单线程顺序执行、无断点续传；失败后按冷却在下次进入世界重试或手动 `/ysmplatform sync`。
- 外链模型经平台受控下载 307 后直接读取外链内容，客户端始终执行大小 / SHA-256 / YSGP 头校验，不通过不落位；仍不代理内容、不验证模型加密完整性、不解密 / 不执行 / 不反序列化模型。
