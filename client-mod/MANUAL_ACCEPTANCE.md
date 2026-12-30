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

## 3. 启动真实正版客户端并读取你的正版 UUID / 玩家名

> 本地 `.env` 的 `DEV_TEST_LOGIN_ENABLED=true` 下支持把测试 / 模拟账号绑定到**你真实 1.20.1 正版客户端的 UUID**，
> 这样不需要等 Mojang API 审批，也不需要把启动器离线 UUID 改成 TestUser 的测试 UUID。
> 生产环境（`DEV_TEST_LOGIN_ENABLED=false`）这些开发测试入口全部不可见、接口返回 403。

1. 打开官方启动器（或第三方启动器），以**你自己的正版 Microsoft 账号**启动第 2 节装好的 `forge-1.20.1-47.3.0` 配置。
2. 进入任意单人世界，在聊天栏执行：
   ```text
   /ysmplatform status
   ```
   此时还没绑定令牌，但会显示客户端读取到的当前游戏账号（这正是后端校验用的 UUID，不是秘密，可以复制）：
   ```text
   [YSM 平台] 当前游戏玩家：<你的正版玩家名>（Minecraft 正版 UUID：<你的真实 UUID>）
   [YSM 平台] 客户端令牌：当前正版账号尚未绑定（网页「账号管理 → 客户端令牌」生成后执行 /ysmplatform login <客户端令牌>）
   ```
   记下这一串 UUID 与正版玩家名（也可以看游戏目录 `logs\latest.log` 中 `ysm_platform_client` 的“客户端进入世界：当前游戏玩家 … UUID …”日志）。

---

## 4. 网页端：把测试 / 模拟账号绑定到真实正版 UUID 并生成客户端令牌（仅开发测试模式）

浏览器打开 <http://127.0.0.1:8000/admin/>。`DEV_TEST_LOGIN_ENABLED=true` 时登录页上方是开发测试登录区（TestAdmin / TestAuthor / TestUser 快捷按钮 + “模拟微软验证登录”表单）；**如果后台已启用 Microsoft OAuth，真实 Microsoft 登录按钮也会同时显示**（Mojang API 审批完成前最后一步可能 403，仅本地联调请用下面的开发方式）。

任选一种绑定方式：

### 方式 A（推荐，最简单）：“模拟微软验证登录”直接创建 / 复用绑定真实 UUID 的已验证账号

1. 登录页“模拟微软验证登录 · 仅本地测试”表单：
   - **Minecraft 正版 UUID**：粘贴第 3 节查到的真实 UUID；
   - **Minecraft 正版玩家名**：填你的正版玩家名（3–16 位字母 / 数字 / 下划线）；
   - 点 **模拟微软验证登录**。
2. 预期：直接进入控制台。该 UUID 没有已验证账号时会自动创建一个 `active`、`role=player`、已验证的账号（OAuth-only 占位密码，不能密码登录）；已存在则复用并刷新正版名。**不请求微软 / Minecraft 网络**。登录用户名 / 显示名可稍后在侧栏「账号管理」查看。
3. 侧栏「账号管理」→ 页面最下方 **“客户端令牌（Forge 1.20.1 模组 /ysmplatform）”** 区域：
   - 在“令牌名称 / 设备标签”输入 `冒烟测试电脑`（可空，默认“客户端令牌”）；
   - 点 **生成客户端令牌**；
   - 出现黄色框 **“新客户端令牌（仅显示这一次）”**，显示归属 `<你的正版名> · <UUID 后 6 位>`、明文令牌（以 `ysm_client_` 开头）与 **复制令牌** 按钮。**立即点复制令牌**。
   - 关闭 / 刷新或离开本页后不再显示明文；列表只显示名称、前缀（`ysm_client_xxxxxxxx…`）、归属、创建时间、最后使用（或“从未使用”）、状态（有效 / 已撤销）与「重新生成」「撤销」按钮。

### 方式 B（管理员）：把 TestUser / TestAuthor 绑定到真实正版 UUID

1. 登录页点 **TestAdmin** 快捷登录。
2. 侧栏「系统设置」→ 拉到页面底部 **「开发测试账号绑定（仅本地测试）」** 面板（只有 `DEV_TEST_LOGIN_ENABLED=true` 且管理员才显示）：
   - 把 **TestUser**（或 **TestAuthor**）行的 UUID / 正版玩家名改成第 3 节查到的真实值 → 点该行 **保存绑定**；
   - 预期该行状态变为 **已验证（仅开发）**，提示“已更新 TestUser：绑定 …”。
   - 两个输入框都留空再保存 = 清除绑定（回到未验证）。
   - 注意：重新绑定 UUID 后，该账号之前生成、绑定旧 UUID 的客户端令牌会自动失效，需要重新生成。
3. 退出登录 → 登录页点 **TestUser** 快捷登录 → 预期已是绑定你真实 UUID 的已验证账号（侧栏「账号管理」显示 `Minecraft UUID` 为你的真实 UUID）。
4. 侧栏「账号管理」→「客户端令牌」→ 生成并复制令牌（归属显示你的正版名 · UUID 后 6 位）。
   - 如果后续要用作者身份做端到端测试：既可把 **TestAuthor** 也按同样方式绑定到真实 UUID（TestAuthor 既能上传模型又能生成令牌），也可以保持 TestAuthor 使用测试 UUID，只在上传模型后手动把模型授权给你真实 UUID。

> 生产环境（`DEV_TEST_LOGIN_ENABLED=false`）：登录页不渲染 Test* 按钮、模拟微软验证表单与 dev 提示；`/api/auth/dev-login*`、`/api/auth/dev-login/simulate-microsoft`、`/api/admin/dev-test-accounts*` 一律 403；系统设置不显示开发测试账号绑定面板。仍只允许 Microsoft OAuth。

---

## 5. 网页端：作者上传模型并授权给你的真实 UUID

1. 登录页点 **TestAuthor** 快捷登录（若你在方式 B 中把 TestAuthor 也绑定成了真实 UUID，则它的 UUID 就是你的真实 UUID，可直接授权给自己；否则按下面输入真实 UUID）。
2. 侧栏「我的模型」→ 点「登记模型」：名称填 `冒烟测试模型`，版本 `v1`，公开状态选 **不公开**，来源选 **上传**，选择你准备的真实 `.ysm` 文件 → 提交。成功后模型卡片出现。
3. 在该模型卡片点 **授权管理** → “手动填写 Minecraft UUID 授权”输入第 3 节查到的**你的真实正版 UUID** → 点 **手动授权**。列表应出现该 UUID、来源“手动 UUID 授权”、已绑定平台账号“是”（当该 UUID 已有已验证账号时）。

---

## 6. 游戏内：设置地址、绑定令牌、同步、查看状态

用第 3 节启动的 Forge 1.20.1 真实正版客户端进入任意**单人世界**，按 `T` 打开聊天栏依次输入（每条回车）：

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
[YSM 平台] 客户端令牌已绑定：<你的显示名>（已验证 Minecraft UUID <你的真实 UUID>；令牌「冒烟测试电脑」，前缀 ysm_client_xxxxxxxx…）
```
随后自动开始同步，动作栏（物品栏上方）显示：
```text
[YSM 平台] 正在下载 冒烟测试模型：xx% (x.x / x.x MiB)
```
完成后聊天栏出现绿色：
```text
[YSM 平台] 模型「冒烟测试模型」已下载，请重载 YSM（或执行 /ysm model reload / 重进世界）后自行切换
```
> **客户端只负责下载、校验、落盘和提示，不会自动执行任何 `/ysm` 指令**（包括 `/ysm model reload`、`/ysm auth`），不会自动重载 YSM，也不会自动切换你的模型。请按提示自己操作：有 OP / 作弊权限可在单人世界执行 `/ysm model reload`，或重进世界 / 重启游戏，然后按 **Alt + Y** 在 YSM 列表里手动切换（见第 7 节）。
> 若令牌不属于当前游戏 UUID（例如拿了其他正版账号 / 未绑定真实 UUID 的 TestAuthor 的令牌），会看到红色：
> `[YSM 平台] 该令牌属于其他正版账号，未保存令牌。请为当前正版账号重新生成并绑定属于它的客户端令牌`
> 且不会保存任何令牌（见 8.1 专门测试）。
> 若令牌被撤销：`绑定失败：客户端令牌无效或已被撤销，请在网页「账号管理 → 客户端令牌」重新生成并重新执行 /ysmplatform login 绑定`。
> 若提示“这不是客户端令牌”：说明粘贴的是网页登录凭据或其他错误文本，请用网页「账号管理 → 客户端令牌」生成的 `ysm_client_…` 令牌。

### 6.3 查看状态

```text
/ysmplatform status
```

预期（模拟微软验证登录 / TestUser 绑定真实 UUID 后 + YSM 2.6.5 + 默认目录）：
```text
[YSM 平台] 平台地址：http://127.0.0.1:8000
[YSM 平台] 当前游戏玩家：<你的正版玩家名>（Minecraft 正版 UUID：<你的真实 UUID>）
[YSM 平台] 已绑定账号：<你的显示名>（@<username>，角色 player）
[YSM 平台] 客户端令牌：「冒烟测试电脑」，前缀 ysm_client_xxxxxxxx…，令牌 ID 1（完整令牌不在任何提示中显示）
[YSM 平台] 本地平台管理的模型：1 个；最近成功同步：2026-12-29 23:xx:xx
[YSM 平台] YSM 模型目录（LEGACY_CUSTOM）：...\.minecraft\config\yes_steve_model\custom
[YSM 平台] 平台管理目录（仅此目录由平台维护）：...\.minecraft\config\yes_steve_model\custom\ysm-platform\<你的真实 UUID>
[YSM 平台] 自动同步冷却：300 秒（按当前游戏 UUID 分别计时）；单模型下载上限：256 MiB
```
（具体模型 ID / 令牌 ID / 路径前缀 / 玩家名因机器而异；**任何提示都不应出现完整令牌**；`status` 会显示当前游戏读取到的玩家名与 UUID，方便复制到网页绑定测试账号。）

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
   config\yes_steve_model\custom\ysm-platform\<你的真实 UUID>\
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

1. 网页上退出当前账号，在登录页「模拟微软验证登录」用**另一个** UUID（例如 `123e4567-e89b-12d3-a456-426614174000`）与玩家名 `OtherPlayer` 登录，进入「账号管理 → 客户端令牌」生成一个令牌并复制。
2. 回到游戏（当前游戏 UUID 仍是你的真实 UUID）执行 `/ysmplatform login`（读剪贴板）。
3. 预期红色：
   ```text
   [YSM 平台] 该令牌属于其他正版账号，未保存令牌。请为当前正版账号重新生成并绑定属于它的客户端令牌
   ```
4. `/ysmplatform status` 应仍显示原来绑定（若之前未绑定则仍显示“当前正版账号尚未绑定”），不会变成 OtherPlayer。
5. 启动器切换成另一个正版账号再进入世界（UUID 不同）：应提示“当前正版账号尚未绑定客户端令牌…”，不会复用上一个账号的令牌；`/ysmplatform status` 的“当前游戏玩家：…（Minecraft 正版 UUID：…）”会变为新账号的玩家名与 UUID。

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
5. 恢复：网页重新上传正确的 v2 文件（或还原那个字节）→ `/ysmplatform sync` → 预期金色 `模型「冒烟测试模型」已更新，请重载/重启游戏后生效`；管理目录中旧文件被替换，仍只有一个 `.ysm`；客户端不会自动重载 / 切换，请自行重启游戏（或 OP 执行 `/ysm model reload` / 重进世界）后再手动切换。

### 8.4 作者更新后重新下载替换

1. 网页 TestAuthor →「我的模型」→ 更新模型 → 重新上传一个内容不同的合法 `.ysm`（版本可改为 `v3`）。
2. 游戏内 `/ysmplatform sync`。预期金色：
   ```text
   [YSM 平台] 模型「冒烟测试模型」已更新，请重载/重启游戏后生效
   ```
3. 管理目录里该模型仍只有 **一个** `.ysm`（旧版本不保留）、大小 / 修改时间变化；**客户端不会自动重载/重启游戏**，请按提示自行重载 YSM（OP/作弊可用 `/ysm model reload`、重进世界或重启游戏）后再手动切换，YSM 才加载新外观。
4. 再登记并授权**第二个**模型给你的真实 UUID → `/ysmplatform sync` → 绿色 `模型「<第二个模型名>」已下载，请重载 YSM（或执行 /ysm model reload / 重进世界）后自行切换`；同批多个模型时每个模型各一条提示，仍不会自动重载或自动切换。

### 8.5 授权撤销后清理平台目录（不碰玩家自己的文件）

1. 先在 `config\yes_steve_model\custom\` 下（**在 `ysm-platform` 文件夹外面**）放一个你自己的文件，例如把某个真实 `.ysm` 复制为 `my-own.ysm`。
2. 网页 TestAuthor → 该模型的 **授权管理** → **撤销**（确认弹窗中选立即撤销 / 按页面要求勾选）。若撤销选“7 天缓冲”，缓冲期内仍可同步；要立即看到清理请选 **立即撤销**。
3. 游戏内 `/ysmplatform sync`。预期灰色：
   ```text
   [YSM 平台] 模型「冒烟测试模型」授权已撤销/已清理，重载后生效
   ```
4. 检查目录：`ysm-platform\<你的真实 UUID>\` 里该 `.ysm` 已被删除；**`custom\my-own.ysm` 仍在**。客户端不会自动重载 YSM；请按提示自行重载（`/ysm model reload` / 重进世界 / 重启游戏）后 YSM 列表才更新，旧模型缓存消失。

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
- 开发模式真实正版 UUID 绑定（`tests/test_dev_real_uuid_binding.py` 4 项）：模拟微软验证登录创建 / 复用已验证账号（新账号 active player、OAuth-only 占位密码、刷新正版名、不重复建号、禁用账号拒绝、参数校验 422）；管理员把 TestAdmin / TestAuthor / TestUser 绑定到真实 UUID / 正版名（标记已验证、TestAuthor 上传模型并按真实 UUID 授权、客户端令牌绑定真实 UUID 可下载、重新绑定后旧令牌自动 401、UUID 已被其他已验证账号绑定 409、非法 / 未知账号 422 / 404、清除绑定后不能生成令牌）；生产模式（`DEV_TEST_LOGIN_ENABLED=false`）下模拟登录与两个管理员开发测试账号接口全部 403 `dev_test_login_disabled`，不创建账号、不改测试账号；Web 契约测试覆盖模拟登录表单、开发测试账号绑定面板、`oauth-login-area` 不再被 dev 隐藏、生产由后端开关控制显隐。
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
- 下载进度动作栏滚动与完成提示（新模型 `模型「<名>」已下载，请重载 YSM（或执行 /ysm model reload / 重进世界）后自行切换`；更新 `模型「<名>」已更新，请重载/重启游戏后生效`；清理 `模型「<名>」授权已撤销/已清理，重载后生效`），且客户端**只显示提示，不自动执行任何 `/ysm` 指令、不自动重载、不自动切换模型**；
- 文件确实落在 `config/yes_steve_model/custom/ysm-platform/<当前游戏UUID>/`，且 **YSM 按 Alt+Y 的模型列表能看见该模型并手动切换外观**；
- 更新后重启客户端，YSM 实际加载了新模型；授权撤销后重启，YSM 列表不再有该模型；
- 启动器真实正版账号 UUID 与令牌绑定 UUID 的匹配 / 不匹配体验：用真实正版账号启动 → `/ysmplatform status` 查看玩家名与 UUID → 网页用“模拟微软验证登录”或管理员「系统设置 → 开发测试账号绑定」把测试账号绑定到该真实 UUID → 生成令牌 → 游戏内绑定并同步下载；再用另一个 UUID 的令牌验证“该令牌属于其他正版账号”。
- 生产模式检查：把 `backend/.env` 的 `DEV_TEST_LOGIN_ENABLED` 改为 `false` 并重启后端 → 登录页不再显示 Test* 按钮 / 模拟微软验证表单 / 开发提示，系统设置无开发测试账号绑定面板，相关接口 403；只保留 Microsoft OAuth（或未启用配置提示）。

---

## 10. 阶段二最终收尾核对（2026-12-30）

### 10.1 阶段二边界（手动验收时请一并确认）

- **只做**：仅客户端 Forge 1.20.1 模组（`ysm_platform_client` 0.2.0）+ 后端 / Web 的独立客户端令牌和本地开发联调支持；负责鉴权 → 下载 → 临时文件 → 大小 / SHA-256 / YSGP 文件头校验 → 成功原子替换 / 失败保留旧模型 → 本地只留当前生效版本 → 授权撤销 / 删除只清平台管理目录 → 聊天栏 / 动作栏提示。
- **没有**：广播 / 联机同步、YSM 协议 / 频道 / payload、`/ysm auth`、任何自动执行的 `/ysm` 指令（含 `/ysm model reload`）、自动重载 YSM、自动切换玩家当前模型、`auto_reload` 配置项、服务端插件（Spigot / Paper）、YSM 适配器（`ysm-adapter`）。提示里的 `执行 /ysm model reload` 只是建议文本，客户端不会调用命令。
- **路线调整（2026-12-30，仅文档）**：原阶段三「单人 / 局域网客户端广播 + YSM 网络协议适配」**已取消 / 降级为远期可选**（不再研究、不实现、不发送 YSM 网络数据包 / 频道，禁止臆造协议 / 频道 / payload；原因：本地文件无法可靠 DRM、强制广播是假安全、风险高收益低）；**新阶段三主线为 Spigot/Paper 1.20.1 服务端插件**（待开始，先调研；本次不创建 `server-plugin/` 目录、不实现代码）；原阶段四 Forge 服务端模组降为远期可选社区扩展。客户端模组边界保持不变，独立服务器下等待服务端插件 / 服主配置配合；详见根 `README.md` 第 20 节与 `SPEC.md` 第 9 节。
- **最终完成提示**（全部带 `[YSM 平台] ` 前缀，不含完整客户端令牌，同批多模型每个模型各一条）：
  - 新模型下载完成（绿）：`模型「<模型名>」已下载，请重载 YSM（或执行 /ysm model reload / 重进世界）后自行切换`
  - 模型更新完成（金）：`模型「<模型名>」已更新，请重载/重启游戏后生效`
  - 授权撤销 / 模型被删除清理完成（灰）：`模型「<模型名>」授权已撤销/已清理，重载后生效`
  - 下载 / 校验 / 替换失败（红）：`模型「<模型名>」同步失败：<原因>`；旧版本保留时追加 `（旧版本已保留）`
  - 手动同步无变化：`同步完成：已是最新（<N> 个授权模型）`；自动同步无变化静默。

### 10.2 下载完成后你必须亲自做的操作（客户端不会替你做）

1. 看到绿色 `模型「<模型名>」已下载，请重载 YSM（或执行 /ysm model reload / 重进世界）后自行切换` 后，**先确认客户端没有任何自动重载 / 自动换模行为**（聊天栏、动作栏、角色外观均未被模组自动改变；只是文件已落盘 + 提示）。
2. 自行选择其一重载 YSM：有 OP / 作弊权限时在单人世界执行 `/ysm model reload`（这是**你手动执行**的 YSM 指令，不是模组执行的）；或重进世界；或重启游戏。
3. 按 **Alt + Y** 打开 YSM 模型选择界面，**手动点击**新模型切换外观。
4. 更新完成时看到金色 `模型「<模型名>」已更新，请重载/重启游戏后生效`，自行重载 / 重启后再手动切换确认新版；清理完成时看到灰色 `模型「<模型名>」授权已撤销/已清理，重载后生效`，自行重载后确认列表中旧模型消失、平台管理目录外你自有的 `.ysm` 仍在。

### 10.3 已验证（自动化，无需你手动确认逻辑）与仍需你在真实游戏里确认

- **已自动化验证**：后端全量 **125 passed**；客户端 JUnit **51 passed + 1 skipped**（`SyncMessagesTest` 7、`ModelSynchronizerTest` 12、`PlatformApiClientTest` 10、`YsmFileValidatorTest` 6、`YsmDirectoryLocatorTest` 6、`SessionAndFilesTest` 5、`PlatformUrlTest` 5、`RealBackendIntegrationTest` 1 默认跳过）；真实后端端到端 **1 passed**；`mc_gradle build` **BUILD SUCCESSFUL**，产物 `client-mod/build/libs/ysm-client-0.2.0.jar`；`node --check app.js` 通过；开发模式“模拟微软验证登录”与“系统设置 → 开发测试账号绑定”经真实 headless Chrome 交互回归通过（登录后进入控制台并保存 JWT、面板 3 行、修改 TestUser 保存生效）。
- **已验证的边界路径**：UUID 不匹配拒绝（403 `client_token_uuid_mismatch`“该令牌属于其他正版账号”，不保存）；令牌撤销 / 无效拒绝（401，保留本地旧模型）；作者更新后重下替换（只留当前版本）；哈希 / 大小 / 文件头校验失败或下载异常保留旧模型与旧清单、清理 `.part`；授权撤销 / 删除只清平台管理目录清单记录文件、不碰玩家自有文件；完成提示仅文本、无命令执行 API、无 `auto_reload` 配置。
- **仍需你在真实图形 1.20.1 Forge + YSM 客户端手动确认（第 1–9 节）**：模组在真实客户端正常启动加载；全部 `/ysmplatform`（与 `/model-platform`）命令、状态 / 动作栏 / 聊天栏显示；`status` 显示当前玩家名与真实 UUID；下载进度与上述完成提示实际文案；确认客户端没有自动执行任何 `/ysm` 指令 / 不自动重载 / 不自动切换；按提示**自行**重载或重启、按 Alt+Y 能看到模型并手动切换、更新后重载 / 重启显示新版、清理后重载列表更新；文件实际落到 `config\yes_steve_model\custom\ysm-platform\<真实UUID>\` 且自有 `.ysm` 保留；真实正版账号的令牌不匹配 / 撤销 / 哈希失败 / 更新替换 / 授权撤销分支；生产模式 `DEV_TEST_LOGIN_ENABLED=false` 隐藏全部开发入口且接口 403；真实 Microsoft OAuth 全链路待 Mojang API 审批后另行验收。
- **阶段三说明（2026-12-30 路线调整）**：本阶段到此收尾，不开始阶段三代码；**原阶段三「单人 / 局域网客户端广播 + YSM 网络协议适配」已取消 / 降级为远期可选**，不再研究、不实现、不发送 YSM 网络数据包 / 频道，禁止臆造 YSM 协议、频道名或 payload；**新阶段三为 Spigot/Paper 1.20.1 服务端插件**（仅规划、待开始，先调研），面向正版在线独立服务器（`online-mode=true`，服务端 UUID 可信），规划 `config.yml` `api_base_url / api_key / 超时 / 缓存`、`PlayerJoinEvent` 异步 `X-API-Key` 调 `GET /api/users/lookup/{uuid}`、缓存 / 日志 / 可选通知；不伪造 YSM 网络包，不绕过客户端、不做假安全；如需 YSM 生效 / 刷新先调研 YSM 1.20.1 服务端已有命令 / 权限 / 配置机制。原阶段四 Forge 服务端模组为远期可选社区扩展。当前无广播、无 YSM 协议、无 `/ysm auth` 自动指令、无 `server-plugin/` 目录与代码、无 `ysm-adapter`。阶段三调研清单与完整路线见根 `README.md` 第 20 节。
