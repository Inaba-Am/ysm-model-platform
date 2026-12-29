# 阶段二 · 非开发者游戏内手动验收清单（独立客户端令牌版 0.2.0）

> 适用：Windows + Minecraft 1.20.1 + Forge 47.3.0 + YSM 2.6.5（Forge 1.20.1）+ 本仓库 `client-mod/build/libs/ysm-client-0.2.0.jar`。
> 自动化已覆盖的部分见文末第 9 节；本清单其余步骤需要你在真实图形客户端里手动完成。

---

## 1. 准备：启动后端与网页

1. 打开资源管理器，进入项目目录：
   `C:\Users\Ambiel\Documents\deepseek-harness\default-workspace`
2. 双击 **`start-backend.cmd`**，保持弹出的黑色窗口不要关闭。
3. 等待几秒后，浏览器打开：<http://127.0.0.1:8000/admin/>。
   - 本地 `backend/.env` 已设置 `DEV_TEST_LOGIN_ENABLED=true`，所以登录页只显示三个测试按钮：**TestAdmin / TestAuthor / TestUser**。
   - 这是本地测试模式；测试账号与固定密码只能在本机用，不要把这个后端暴露到公网。
4. 本阶段修订新增了 `client_tokens` 表：后端启动时会自动建表（幂等），你不需要手动迁移，也不会动已有账号 / 模型 / 授权数据。
5. 若 8000 端口被占用或打不开网页，先关掉占用程序或查看黑色窗口里的报错；后端必须一直运行到验收结束。

---

## 2. 装 Forge 与 YSM、放模组 jar

### 2.1 Forge（1.20.1）

1. 你的启动器里必须已有 **Minecraft Java Edition 1.20.1**。
2. 下载 Forge 1.20.1 安装器（官方 Maven，版本 **47.3.0**，即本项目构建 / 测试所用版本）：
   <https://maven.minecraftforge.net/net/minecraftforge/forge/1.20.1-47.3.0/forge-1.20.1-47.3.0-installer.jar>
3. 双击安装器 → 选 **Install client** → 点 OK 安装完成。
4. 打开 MC 启动器（官方启动器或你常用的启动器），应出现 `forge-1.20.1-47.3.0` 配置。先选它启动一次进到主菜单，然后退出游戏。

### 2.2 YSM（是，史蒂夫模型）

1. 从 Modrinth 下载 YSM：<https://modrinth.com/mod/yes-steve-model>
   选 **Minecraft 1.20.1 + Forge** 的文件：`2.6.5-forge+mc1.20.1`（文件名 `ysm-2.6.5-forge+mc1.20.1-release.jar`，约 60 MB）。
   - **不要**下载成 Fabric 或 NeoForge 版；CurseForge 上的 YSM 已下架，不要从那里找。
   - 若启动时提示缺少 GeckoLib，再按 Modrinth 页面提示安装对应 1.20.1 Forge 的 GeckoLib；当前 2.6.5 版本页未列出必装前置。
2. 本模组按 **YSM 2.x（modId `yes_steve_model`）** 的目录 `config/yes_steve_model/custom` 探测；YSM 2.2.1 及以上才会递归识别子目录，请使用 2.6.5。
   （YSM 3.x 快照版是另一套 `ysm/model` 目录，本模组也支持探测，但快照版尚不稳定，本次手动验收请用 2.6.5 正式版。）

### 2.3 放模组 jar

1. 打开你的游戏目录：
   - 官方启动器默认：在资源管理器地址栏输入 `%APPDATA%\.minecraft` 回车；
   - 第三方整合包 / 启动器：打开该实例的**版本隔离目录**（里面有 `mods`、`config`、`logs` 的那个文件夹）。
2. 进入 `mods` 文件夹（没有就新建），放入：
   - `ysm-2.6.5-forge+mc1.20.1-release.jar`（YSM）
   - 本项目产物：`C:\Users\Ambiel\Documents\deepseek-harness\default-workspace\client-mod\build\libs\ysm-client-0.2.0.jar`
3. 用 `forge-1.20.1-47.3.0` 配置启动游戏到主菜单，确认没有崩溃，然后退出。
   此时游戏目录会生成：
   - `config\ysm_platform_client-client.toml`（本模组配置）
   - `config\yes_steve_model\`（YSM 自动生成的目录，里面有 `custom` 等）
4. 如果想直接验证后续同步，可先在游戏里用 `/ysm export <模型ID>` 导出一个真实 `.ysm`（在 `config/yes_steve_model/export/`），或准备任意社区下载的真实 `.ysm` 文件。**假文件（改名的 zip / 文本）会被后端 422 拒绝。**

---

## 3. 网页端：登记模型并授权给 TestUser（本地测试账号流程）

> 若你用自己真实的 Microsoft 正版账号流程，见第 4 节“方式 B”；下面先用本地测试账号把流程跑通。

1. 浏览器打开 <http://127.0.0.1:8000/admin/> → 点 **TestAuthor** 登录。
2. 侧栏「我的模型」→ 点「登记模型」：名称填 `冒烟测试模型`，版本 `v1`，公开状态选 **不公开**，来源选 **上传**，选择你准备的真实 `.ysm` 文件 → 提交。成功后模型卡片出现。
3. 在该模型卡片点 **授权管理** → “手动填写 Minecraft UUID 授权”输入：
   ```text
   11111111-1111-4111-8111-111111111111
   ```
   点 **手动授权**。列表应出现该 UUID、来源“手动 UUID 授权”、已绑定平台账号“是”。

---

## 4. 启动游戏账号与正版 UUID 的注意事项（重要）

客户端 `/ysmplatform login` 会把**当前游戏玩家（启动器账号）的 UUID** 发给后端，后端强制要求它等于令牌绑定的 UUID，否则提示
**“该令牌属于其他正版账号，未保存令牌”**。因此：

- **方式 A（推荐手动验收：本地测试账号 TestUser）**
  以玩家 UUID = `11111111-1111-4111-8111-111111111111` 启动游戏，例如：
  - 使用启动器（HMCL / PCL2 等）的离线 / 自定义账号，设置离线 UUID 为上面的 UUID；或
  - 用 ForgeGradle 开发环境运行 `runClient` 并传 `--uuid 11111111-1111-4111-8111-111111111111`（开发者协助）；或
  - 你自己的启动器只要能让游戏读取到的账号 UUID 等于该值即可。
  - 在游戏里 `/ysmplatform status` 的“当前游戏玩家正版 UUID”应显示 `11111111-1111-4111-8111-111111111111`。
  - 官方启动器用真实 Microsoft 账号登录时，游戏 UUID 是你的真实正版 UUID，**不会**等于 TestUser 的测试 UUID；这种“不匹配”正是本模组要拒绝的情况，不要用官方真实账号去绑定 TestUser 的令牌。
- **方式 B（真实账号流程）**
  - 平台后端按根 `README.md` 配置好真实 Microsoft OAuth，用与启动器**同一个正版账号**登录网页后台，在「账号管理 → 客户端令牌」生成令牌；游戏用官方启动器以该正版账号启动。两侧 UUID 相同即可通过。
  - 本地未完成 Minecraft API 审批时真实 OAuth 最后一步 403 属预期，请用方式 A 完成本地手动验收。

---

## 5. 网页生成客户端令牌

1. 浏览器（新标签页）打开 <http://127.0.0.1:8000/admin/>，点 **TestUser** 登录（对应账号已验证 UUID `11111111-1111-4111-8111-111111111111`）。
2. 侧栏「账号管理」→ 页面最下方 **“客户端令牌（Forge 1.20.1 模组 /ysmplatform）”** 区域：
   - 在“令牌名称 / 设备标签”输入 `冒烟测试电脑`（可空，默认“客户端令牌”）；
   - 点 **生成客户端令牌**；
   - 页面出现黄色提示框 **“新客户端令牌（仅显示这一次）”**，显示归属 `TestUser · 111111`、明文令牌（以 `ysm_client_` 开头）和 **复制令牌** 按钮。**立即点复制令牌**。
   - 关闭 / 刷新页面或离开本页后，明文不再显示；列表只显示名称、前缀（`ysm_client_xxxxxxxx…`）、归属、创建时间、最后使用（从未使用）、状态（有效），以及「重新生成」「撤销」按钮。
3. 记下或保持剪贴板里的令牌（不要再点其他复制操作）。令牌等同于该账号的模组访问凭证，不要发给别人，也不要贴进聊天栏。

---

## 6. 游戏内：设置地址、绑定令牌、同步、查看状态

用第 4 节方式 A 的 Forge 1.20.1 客户端进入任意**单人世界**，按 `T` 打开聊天栏依次输入（每条回车）：

### 6.1 设置平台地址

```text
/ysmplatform set-url http://127.0.0.1:8000
```

预期（`[YSM 平台]` 金色前缀，白色正文）：
```text
[YSM 平台] 平台地址已保存：http://127.0.0.1:8000
[YSM 平台] 请先在网页后台登录 → 「账号管理 → 客户端令牌」生成客户端令牌，再执行 /ysmplatform login <客户端令牌> 绑定当前正版账号…
```
（地址同时写入 `config\ysm_platform_client-client.toml` 的 `platformBaseUrl`；以后连正式服务器改成 https 地址。地址没有写死的默认值。）

### 6.2 绑定客户端令牌

剪贴板里还是刚才复制的令牌时，直接：
```text
/ysmplatform login
```
（无参数会读取剪贴板；也可以 `/ysmplatform login <客户端令牌>` 直接粘贴，但注意聊天栏历史上会留下这行文本，推荐用剪贴板方式。）

预期：
```text
[YSM 平台] 正在校验客户端令牌…
[YSM 平台] 客户端令牌已绑定：TestUser（已验证 Minecraft UUID 11111111-1111-4111-8111-111111111111；令牌「冒烟测试电脑」，前缀 ysm_client_xxxxxxxx…）
```
随后自动开始同步，动作栏（物品栏上方）显示：
```text
[YSM 平台] 正在下载 冒烟测试模型：xx% (x.x / x.x MiB)
```
完成后聊天栏出现绿色：
```text
[YSM 平台] 模型已下载，可自行切换：冒烟测试模型
```
> 若令牌不属于当前游戏 UUID（例如拿了 TestAuthor 的令牌），会看到红色：
> `[YSM 平台] 该令牌属于其他正版账号，未保存令牌。请为当前正版账号重新生成并绑定属于它的客户端令牌`
> 且不会保存任何令牌（见 8.1 专门测试）。
> 若令牌被撤销：`绑定失败：客户端令牌无效或已被撤销，请在网页「账号管理 → 客户端令牌」重新生成并重新执行 /ysmplatform login 绑定`。
> 若提示“这不是客户端令牌”：说明粘贴的是网页登录凭据或其他错误文本，请用网页「账号管理 → 客户端令牌」生成的 `ysm_client_…` 令牌。

### 6.3 查看状态

```text
/ysmplatform status
```

预期（本地测试账号 + YSM 2.6.5 + 默认目录）：
```text
[YSM 平台] 平台地址：http://127.0.0.1:8000
[YSM 平台] 当前游戏玩家正版 UUID：11111111-1111-4111-8111-111111111111
[YSM 平台] 已绑定账号：TestUser（@test_player，角色 player）
[YSM 平台] 客户端令牌：「冒烟测试电脑」，前缀 ysm_client_xxxxxxxx…，令牌 ID 1（完整令牌不在任何提示中显示）
[YSM 平台] 本地平台管理的模型：1 个；最近成功同步：2026-12-29 23:xx:xx
[YSM 平台] YSM 模型目录（LEGACY_CUSTOM）：...\.minecraft\config\yes_steve_model\custom
[YSM 平台] 平台管理目录（仅此目录由平台维护）：...\.minecraft\config\yes_steve_model\custom\ysm-platform\11111111-1111-4111-8111-111111111111
[YSM 平台] 自动同步冷却：300 秒（按当前游戏 UUID 分别计时）；单模型下载上限：256 MiB
```
（具体模型 ID / 令牌 ID / 路径前缀因机器而异；**任何提示都不应出现完整令牌**。）

### 6.4 手动同步

```text
/ysmplatform sync
```
- 无变化时预期绿色：`[YSM 平台] 同步完成：已是最新（1 个授权模型）`
- 有新模型 / 更新时分别出现第 7、8 节对应提示。
- 命令别名：`/model-platform set-url|login|sync|status|browser|logout|help` 与 `/ysmplatform` 完全等价。
- `/ysmplatform browser` 会用系统浏览器打开平台后台；`/ysmplatform logout` 只解绑当前账号的本地令牌文件；`/ysmplatform help` 列出全部命令。

---

## 7. 检查文件与 YSM 中“能看到并自行切换”

1. 打开资源管理器地址栏输入 `%APPDATA%\.minecraft`（或你的实例目录）回车，进入：
   ```text
   config\yes_steve_model\custom\ysm-platform\11111111-1111-4111-8111-111111111111\
   ```
   预期有且只有一个 `.ysm` 文件，形如 `1-冒烟测试模型.ysm`（前缀是平台模型 ID；名称里的非法符号会变成下划线）。
   同级的 `config\yes_steve_model\custom\` 下没有其它被平台额外写入的文件。
2. 回到游戏，按 **Alt + Y** 打开 YSM 的模型选择界面（YSM 2.x Forge 默认快捷键，见 YSM FAQ <https://ysm.cfpa.team/en/wiki/faq/>；以你的按键绑定为准）。
   - 列表里应出现 **冒烟测试模型**；
   - **手动点击它** → 角色外观切换为该模型。模组**不会**自动帮你切换——这一步是验收“可自行切换”。
   - 若列表里没有立刻出现：**重启游戏**（YSM 在启动时扫描目录并建缓存），或（有作弊 / OP 权限时）在单人世界执行 YSM 自己的 `/ysm model reload` 后重新按 Alt+Y。

---

## 8. 异常与生命周期测试

### 8.1 令牌不匹配（拒绝且不保存）

1. 网页上退出 TestUser，点 **TestAuthor** 登录（已验证 UUID `22222222-2222-4222-8222-222222222222`）→「账号管理」→ 客户端令牌 → 生成一个令牌并复制。
2. 回到游戏（当前游戏 UUID 仍是 TestUser 的 `11111111-…`）执行 `/ysmplatform login`（读剪贴板）。
3. 预期红色：
   ```text
   [YSM 平台] 该令牌属于其他正版账号，未保存令牌。请为当前正版账号重新生成并绑定属于它的客户端令牌
   ```
4. `/ysmplatform status` 应仍显示原来 TestUser 的绑定（若之前未绑定则仍显示“当前正版账号尚未绑定”），不会变成 TestAuthor。
5. 启动器切换成另一个正版账号再进入世界（UUID 不同）：应提示“当前正版账号尚未绑定客户端令牌…”，不会复用上一个账号的令牌；`/ysmplatform status` 的“当前游戏玩家正版 UUID”会变为新账号的 UUID。

### 8.2 撤销客户端令牌（保留本地旧模型）

1. 网页登录 TestUser →「账号管理 → 客户端令牌」→ 在使用中的那条令牌行点 **撤销** → 浏览器确认弹窗点确定 → 状态变为 **已撤销**（最后使用时间应显示最近一次同步 / 下载的时间）。
2. 回到游戏（不退出世界）执行 `/ysmplatform sync`。
3. 预期红色：
   ```text
   [YSM 平台] 客户端令牌校验失败：客户端令牌无效或已被撤销，请在网页「账号管理 → 客户端令牌」重新生成并重新执行 /ysmplatform login 绑定
   ```
4. 立即检查第 7 节的管理目录：**旧模型 `.ysm` 仍然完整存在**（令牌失效不能清空玩家本地模型）。
5. 网页重新生成：对同一条点 **重新生成**（或“生成客户端令牌”新建一条）→ 复制新明文 → 游戏内 `/ysmplatform login`（读剪贴板）→ 预期绑定成功，随后提示 `同步完成：已是最新（1 个授权模型）`。
   - 也可以验证：重新生成后旧令牌立即失效、新令牌刷新了“最后使用时间”。

### 8.3 哈希错误保留旧模型（需能接触后端存储目录，可请开发者协助）

前提：已安装 v1；准备一个内容不同的合法 v2 `.ysm`。

1. 网页 TestAuthor →「我的模型」→ 对该模型点 **更新模型** → 选“重新上传 `.ysm`” → 上传 v2 并保存（此时平台记录的 `sha256_hash` 是 v2 的）。
2. 先**不要**在游戏里同步。打开后端存储目录 `backend\storage\models\`（若后台改过存储根目录，以系统设置显示的生效路径为准），按修改时间找到最新的那个 32 位十六进制 `.ysm`（就是刚上传的 v2 副本）。
3. 用十六进制编辑器（如 HxD）把该文件**改掉 1 个字节但不改变文件长度**并保存；不要改数据库。这模拟传输 / 存储损坏。
4. 游戏内执行 `/ysmplatform sync`。预期红色：
   ```text
   [YSM 平台] 模型 冒烟测试模型 同步失败：下载校验失败：SHA-256 不符（旧版本已保留）
   ```
   检查管理目录：仍是 **v1** 的文件且只有一个 `.ysm`，没有残留 `.part` 临时文件。
5. 恢复：网页重新上传正确的 v2 文件（或还原那个字节）→ `/ysmplatform sync` → 预期金色 `模型已更新，重启游戏后生效：冒烟测试模型`；管理目录中旧文件被替换，仍只有一个 `.ysm`；**重启游戏**后 YSM 显示 v2。

### 8.4 作者更新后重新下载替换

1. 网页 TestAuthor →「我的模型」→ 更新模型 → 重新上传一个内容不同的合法 `.ysm`（版本可改为 `v3`）。
2. 游戏内 `/ysmplatform sync`。预期金色：
   ```text
   [YSM 平台] 模型已更新，重启游戏后生效：冒烟测试模型
   ```
3. 管理目录里该模型仍只有 **一个** `.ysm`（旧版本不保留）、大小 / 修改时间变化；**重启游戏**后 YSM 加载新外观（更新生效需要重启）。
4. 再登记并授权**第二个**模型给 TestUser → `/ysmplatform sync` → 绿色 `模型已下载，可自行切换：<第二个模型名>`，仍不会自动切换。

### 8.5 授权撤销后清理平台目录（不碰玩家自己的文件）

1. 先在 `config\yes_steve_model\custom\` 下（**在 `ysm-platform` 文件夹外面**）放一个你自己的文件，例如把某个真实 `.ysm` 复制为 `my-own.ysm`。
2. 网页 TestAuthor → 该模型的 **授权管理** → **撤销**（确认弹窗中选立即撤销 / 按页面要求勾选）。若撤销选“7 天缓冲”，缓冲期内仍可同步；要立即看到清理请选 **立即撤销**。
3. 游戏内 `/ysmplatform sync`。预期灰色：
   ```text
   [YSM 平台] 授权已撤销或模型已删除，已清理平台管理目录中的模型：冒烟测试模型
   ```
4. 检查目录：`ysm-platform\11111111-…\` 里该 `.ysm` 已被删除；**`custom\my-own.ysm` 仍在**。YSM 界面可能仍缓存旧模型，重启游戏后消失。

### 8.6 其它可选检查

- **冷却**：退出世界再进（300 秒内）不会自动重复同步；`/ysmplatform sync` 总能立即执行。
- **后端断开**：关闭后端黑窗口 → `/ysmplatform sync` → 红色 `客户端令牌校验失败：无法连接平台：…`，本地旧模型不动；重新启动后端后同步恢复。
- **令牌列表显示最后使用时间**：每次游戏内成功同步 / 下载后，刷新网页「账号管理」应看到该令牌“最后使用”时间更新。
- **日志**：游戏目录 `logs\latest.log` 搜索 `ysm_platform_client` / `YSM 平台` 可排查问题；日志不会出现完整令牌。

---

## 9. 哪些自动化已覆盖，哪些必须你手动确认

### 9.1 自动化测试已覆盖（不需要你手动验证逻辑正确性）

**后端（pytest，真实 FastAPI + 临时 SQLite）**

- 客户端令牌：生成响应含明文一次；数据库只存 SHA-256 哈希（`token_hash == sha256(token)`，表里没有明文列），日志与列表不回传明文 / 哈希；前缀显示；默认标签 / 自定义标签 / 超长 / 控制字符校验；未完成正版验证的账号不能生成。
- 令牌管理只能操作自己的：列表只含自己的令牌；他人撤销 / 重新生成返回 404 且令牌仍有效；撤销后立即 401、重复撤销 / 撤销后重新生成 409；重新生成后旧令牌立即失效、新令牌可用且沿用标签、绑定当前已验证 UUID。
- 客户端鉴权：必须 `Bearer ysm_client_…` + `X-Minecraft-UUID`；缺令牌 / 未知令牌 / 网页登录 JWT 当客户端令牌 → 401；缺 / 非法 UUID 头 → 401；**令牌 UUID ≠ 请求头 UUID → 403 `client_token_uuid_mismatch`（“该令牌属于其他正版账号”）**；禁用账号 → 403；删除账号 → 401；校验通过更新 `last_used_at`、失败不更新。
- 网页 JWT 与客户端令牌严格区分：客户端令牌调用 `/api/auth/me`、`/api/models/mine`、`/api/models/mine/cards`、`/api/auth/client-tokens`、`/api/profile` 一律 401；网页 JWT 调 `/api/client/*` 一律 401。
- `/api/client/models/mine` 只返回令牌 UUID 有效授权的模型：私有已授权 / 公开已领取 / 外链已授权在列；私有未授权、公开未领取、他人授权、已撤销授权不在列；字段契约（`id,name,version,source_type,file_size,sha256_hash,download_url,updated_at`）；`download_url` 恒为受控地址，列表不出现外链真实 URL / `local_path` / 敏感字段；`Cache-Control: no-store`。
- 客户端下载：已授权上传 → 200 字节附件；已授权外链 → 307 到外链；未授权上传 / 外链 → 403 且不泄露外链；不存在 → 404；令牌 UUID 不匹配 → 403；客户端令牌调网页下载接口 → 401；管理员令牌不绕过授权；授权立即撤销后 403、7 天缓冲期内仍可用、到期后（清理未跑）立即 403；令牌撤销后 401。
- 缓冲授权到期、禁用 / 软删除账号对客户端令牌的影响。
- 阶段一全部回归：OAuth（MockTransport）、公开市场、作者后台、管理员后台、删除二次确认、正版头像、手动 UUID 授权、上传校验 / 版本 / 存储迁移 / 种子账号 / 公开作者页等原 111 项全部保持通过。
- Web 控制台静态契约：个人资料页含「客户端令牌」生成 / 列表 / 撤销 / 重新生成 / 一次性明文显示区，且已移除任何复制网页登录 JWT 的入口；OpenAPI 新增 6 个接口路径；`node --check app.js` 通过。

**客户端（JUnit 5 + 本机 HTTP 桩 + 真实后端端到端）**

- `client-mod` 构建：ForgeGradle 6.0.54 / Gradle 8.8 / JDK 17，reobf 产物；`gradle.properties` 无本机 JDK 路径，且用环境变量 `JAVA_HOME` 实际跑通一次构建。
- `PlatformApiClientTest`：`cleanClientToken` 拒绝网页 JWT / 空值 / 缺前缀；`clientMe` 解析账号 + 令牌摘要（id / label / prefix）；UUID 不匹配精确返回 403 `client_token_uuid_mismatch`“该令牌属于其他正版账号”（me / mine / download 三处）；撤销令牌 401 文案；`clientMine` 字段契约；下载携带 Bearer + `X-Minecraft-UUID`；跨源重定向同时丢弃两个头；403 / 401 错误体映射；非法 UUID；不可达平台网络错误。
- `ModelSynchronizerTest`：安装 / 幂等 / 更新只留当前生效版本 / 仅改名不重下 / SHA-256 不符保留旧模型 / 大小不符 / 伪装类型拒绝 / 下载异常保留旧模型 / 撤销清理不碰玩家文件 / 元数据非法不下载 / 本地文件丢失重下 / stale 重试 / 进度与重复 ID。
- `YsmFileValidatorTest` / `YsmDirectoryLocatorTest` / `SessionAndFilesTest` / `PlatformUrlTest`：YSGP v1/v2/v3 头校验、YSM 两种目录布局探测、按游戏 UUID 分文件且不混用令牌、会话与平台地址绑定、文件名清理 / 防路径穿越 / 备份替换。
- `RealBackendIntegrationTest`（对真实临时后端执行，已通过）：独立客户端令牌全链路——作者上传 / 授权 → 生成令牌 → me / mine / UUID 不匹配 / 网页 JWT 拒绝 / 未授权下载 403 → 下载安装校验 → unchanged → 更新替换 → 重新生成（旧令牌 401）→ 撤销令牌（本地旧模型保留）→ 新令牌继续同步 unchanged → 授权撤销后只清理平台管理目录、玩家自有文件仍在。

### 9.2 只能由你在真实图形客户端手动确认

- Forge / YSM / 本模组 jar 放进真实 1.20.1 客户端能正常启动、不崩溃；
- 游戏内 `/ysmplatform set-url`、`login`（含读剪贴板）、`sync`、`status`、`browser`、`logout`、`help` 以及 `/model-platform` 别名的聊天栏 / 动作栏实际显示；
- 下载进度动作栏滚动与完成提示“模型已下载，可自行切换”；
- 文件确实落在 `config/yes_steve_model/custom/ysm-platform/<当前游戏UUID>/`，且 **YSM 按 Alt+Y 的模型列表能看见该模型并手动切换外观**；
- 更新后重启客户端，YSM 实际加载了新模型；授权撤销后重启，YSM 列表不再有该模型；
- 启动器真实正版账号 UUID 与令牌绑定 UUID 的匹配 / 不匹配体验（方式 A / 方式 B）；本地测试账号方式 A 需要让启动器账号 UUID 等于 TestUser UUID，否则会按设计被拒绝。
