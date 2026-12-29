# 手工验收与自动化测试

> 旧的“手填 Minecraft UUID 注册”已停用，`POST /api/auth/register` 现在返回 **410 Gone**。新的玩家 / 作者注册与登录必须走 Microsoft OAuth；管理员与历史本地账号仍可使用用户名密码登录。

## 1. 自动化测试（无需真实微软账号）

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -q
```

当前结果：**53 passed**。重点文件：

- `tests/test_microsoft_oauth.py`：用 `httpx.MockTransport` 模拟 Microsoft token、Xbox Live、XSTS、Minecraft login/profile，覆盖完整成功链、PKCE S256、state Cookie CSRF / 重放 / 过期、一次性兑换码、角色审批、可选 Secret 加密、全部常见 XErr 映射与安全回归。
- `tests/test_auth_admin.py`：管理员 / 历史密码登录、bcrypt、JWT、审批、API Key、CLI。
- `tests/test_models_access.py`：上传 / 外链 / 授权 / `/mine` / lookup / 下载。
- `tests/test_platform_meta.py`：表结构、API 契约、Web 静态资源、旧 SQLite 表增量迁移。

真实 Microsoft 登录链必须由部署者提供自己的 Azure 应用并在浏览器完成，步骤见 [README 第 10 节](../README.md#10-部署者指南注册自己的-azure-应用并把配置填进后台)。

## 2. 启停与健康检查

```powershell
cd C:\Users\Ambiel\Documents\deepseek-harness\default-workspace
.\start-backend.cmd
```

另开终端：

```powershell
curl.exe -s http://127.0.0.1:8000/api/health
# {"status":"ok","service":"yes-platform-backend","version":"0.1.0"}
```

升级后首次启动会自动迁移旧库：在 `users` 增加 `minecraft_name` / `minecraft_verified_at`，创建 `oauth_states` / `oauth_login_codes`，保留原有账号、模型与授权。旧账号不会自动变成已验证。

## 3. 未配置 Microsoft OAuth 时的表现

```powershell
curl.exe -s http://127.0.0.1:8000/api/auth/microsoft/status
# {"enabled":false}

curl.exe -s -o NUL -w "login start HTTP %{http_code}`n" http://127.0.0.1:8000/api/auth/microsoft/login
# HTTP 503

curl.exe -s -o NUL -w "old register HTTP %{http_code}`n" -X POST http://127.0.0.1:8000/api/auth/register `
  -H "Content-Type: application/json" -d "{\"username\":\"x\",\"password\":\"Passw0rd!2026\",\"minecraft_uuid\":\"11111111-1111-4111-8111-111111111111\"}"
# HTTP 410
```

浏览器打开 <http://127.0.0.1:8000/admin/>：登录页不应显示 Microsoft 按钮；切到“注册账号”只看到角色选择与未配置提示。

## 4. 管理员登录并检查后台配置

```powershell
$BASE = "http://127.0.0.1:8000"
$adminLogin = Invoke-RestMethod -Method Post -Uri "$BASE/api/auth/login" -ContentType "application/json" -Body (@{
    username = "admin"; password = "你的管理员密码"
} | ConvertTo-Json)
$admin = @{ Authorization = "Bearer $($adminLogin.access_token)" }

Invoke-RestMethod -Uri "$BASE/api/admin/settings" -Headers $admin | ConvertTo-Json
```

预期包含：

```json
{
  "auto_approve_authors": false,
  "microsoft_oauth_enabled": false,
  "microsoft_client_id": "",
  "microsoft_tenant_id": "",
  "microsoft_redirect_uri": "",
  "microsoft_has_client_secret": false,
  "microsoft_oauth_ready": false
}
```

在后台 **系统设置 → Microsoft OAuth 配置** 填写自己的 Azure 配置并保存后，再次调用公开 `status` 应立即变为 `{"enabled":true}`，无需重启。注意响应永远只有 `microsoft_has_client_secret` 布尔值，没有 Secret 明文或密文。

## 5. 模型 API 快速回归（管理员令牌即可）

管理员可执行作者操作（上传、登记、授权）。`/api/models/mine` 与玩家受控下载只对已完成 Microsoft 验证的账号开放，因此下面的手工 curl 不伪造普通玩家令牌；该链路由 pytest Mock 及真实浏览器 OAuth 验收覆盖。

准备测试文件：

```powershell
Set-Content -LiteralPath .\demo-model.ysm -Value "YES demo model payload v1" -Encoding Ascii

$upload = Invoke-RestMethod -Method Post -Uri "$BASE/api/models/upload" -Headers $admin -Form @{
    name = "手工验收 · 上传模型"; file = Get-Item .\demo-model.ysm
}
$upload | Format-List id, name, source_type, sha256_hash, file_size, download_url

# 登记外链：同时提供合法的 sha256_hash 与 file_size 可跳过服务器抓取
$sha = "a" * 64
$urlModel = Invoke-RestMethod -Method Post -Uri "$BASE/api/models" -Headers $admin -ContentType "application/json" -Body (@{
    name = "手工验收 · 外链模型"; url = "https://cdn.example.com/demo.ysm"; sha256_hash = $sha; file_size = 4096
} | ConvertTo-Json)
$urlModel | Format-List id, name, source_type, download_url

# 按 UUID 授权（管理员可授任意模型）
$grantUuid = "11111111-1111-4111-8111-111111111111"
Invoke-RestMethod -Method Post -Uri "$BASE/api/models/$($upload.id)/authorizations" -Headers $admin -ContentType "application/json" -Body (@{
    minecraft_uuid = $grantUuid
} | ConvertTo-Json) | Format-List id, model_id, player_uuid, user_id

# API Key：明文只在创建响应出现一次
$key = Invoke-RestMethod -Method Post -Uri "$BASE/api/admin/api-keys" -Headers $admin -ContentType "application/json" -Body '{"name":"manual-lobby"}'
Invoke-RestMethod -Uri "$BASE/api/users/lookup/$grantUuid" -Headers @{ "X-API-Key" = $key.api_key } | ConvertTo-Json -Depth 5
```

预期：

- 上传模型 `source_type=upload`，`sha256_hash` / `file_size` 自动计算，`download_url` 指向 `/api/models/{id}/download`。
- 外链模型 `source_type=url`，`download_url` 为登记 URL。
- lookup 仅凭 `X-API-Key` 返回该 UUID 的授权模型 `id/name`；未授权 UUID 返回空数组；缺少或禁用 Key 返回 401。
- 管理员可访问上传模型的下载地址；未登录 401。

## 6. 真实 Microsoft OAuth 浏览器验证

按 README 第 10 节准备 Azure 应用、Minecraft API 访问审批，并在后台填好配置后：

1. 用管理员登录后台，打开“系统设置”确认绿色“已启用并生效”，Secret 输入框为空且只显示掩码占位。
2. 退出登录，确认登录页出现白色 **使用 Microsoft 账号登录**；切到注册页不再有用户名 / UUID / 密码输入框。
3. 点击按钮，核对浏览器跳到 `https://login.microsoftonline.com/{tenant}/oauth2/v2.0/authorize`，查询参数含 `response_type=code`、`code_challenge_method=S256`、`scope=XboxLive.signin`，且不含 `client_secret`。
4. 用拥有 Minecraft Java 正版档案的个人微软账号登录并同意。成功应回到 `/admin/?oauth=success`，随后地址栏清理参数并自动登录；玩家只看到“我的授权”，作者看到模型相关导航。
5. 观察 `GET /api/auth/me`（浏览器 localStorage 里的 `yes.token` 为应用 JWT）：`minecraft_uuid` 应为正版 UUID，`minecraft_name` 为官方玩家名，`minecraft_verified=true`。
6. 失败时前端会显示中文原因；常见：未通过审批 `minecraft_app_not_approved`、无正版档案 `minecraft_no_profile`、待审批作者 `author_pending`、取消授权 `oauth_denied`。回调地址被重复刷新或超过 10 分钟会得到 `oauth_state_invalid`，重新点击登录即可。

修改后台“启用”开关并保存后，退出 / 刷新登录页即可立即看到按钮显示或隐藏，不需要重启服务。

## 7. 存储设置与迁移手工检查

1. 管理员登录后台 → **系统设置**，滚动到 **存储设置**：初始应显示 `storage_root=./storage`，当前生效根目录为规范化绝对路径 `backend/storage`，并显示已用 / 可用空间；其下自动存在 `models/`、`covers/`、`tmp/`。
2. 尝试保存 `../escape`、`C:\Windows\something`、`app/static/storage`、`~` 等：应在卡片内显示 422 校验错误，当前生效路径不变。
3. 无上传文件时改成一个独立新目录（如 `D:\YESData\storage`）保存会立即生效；之后上传新模型，磁盘位于 `<storage_root>/models/<uuid>.<ext>`，数据库 `models.local_path` 为 `models/<uuid>.<ext>` 相对路径。
4. 已有上传文件时改成另一目录并保存：后端返回 409 `storage_migration_required`，后台弹出“迁移存储目录？”确认框，列出旧 / 新路径、文件数量、约多少 MB 以及“复制→校验→更新相对路径→切换配置”流程；点取消则旧配置、旧文件不动。
5. 点“迁移并切换”：完成后卡片立即显示新根目录，旧文件仍保留；已有模型继续可下载且 SHA-256 一致；外链模型 `local_path` 始终为 NULL，不参与迁移。
6. 如果升级后存在旧版 `UPLOAD_DIR` 的裸文件名记录，存储卡片显示“发现 N 个旧版上传文件”与“迁移旧版上传文件”按钮；迁移前旧模型仍可下载，迁移后数据库更新为 `models/<文件名>`，旧目录副本保留。
7. 等价命令行（在 `backend/` 下，先确保服务无并发写入或停服维护）：

```powershell
.\.venv\Scripts\python.exe scripts\migrate_storage.py
.\.venv\Scripts\python.exe scripts\migrate_storage.py --target D:\YESData\storage
```

成功时输出原 / 新根目录、复制并校验数量、复用数量、旧版迁移数量、字节数与旧文件保留说明；失败时退出码非 0，旧配置与旧文件不丢。数据库文件位置仍只由 `DATABASE_URL` 控制，后台修改存储目录不会移动数据库。

## 8. 阶段一增量手工验收（公开市场 / 封面 / 版本 / 生命周期 / 通知 / 管理员）

> 注意：第 5 节的旧示例现在需要额外提供 `is_public` 且上传文件必须是合法 `.ysm`（YSGP 文件头）。旧示例的纯文本文件会被新的文件头校验以 422 拒绝（这是预期的安全增强）。

地址：`http://127.0.0.1:8000/admin/`（启动后端后）。旧数据库升级会在启动时自动幂等迁移；也可先 `cd backend && .\.venv\Scripts\python.exe scripts\migrate_phase2.py` 核对数量。旧模型默认不公开、版本“未标注”。

1. **管理员登录**：侧栏应出现 模型管理 / 公开市场 / 作者管理 / 用户管理 / 删除·撤销队列 / 通知记录 / API Key / 系统设置。系统设置底部新增“上传限制与版本保留”，默认显示模型 20MB、封面 5MB、count 模式保留 3 个旧版本、days 30。
2. **上传限制**：作者登记模型时公开状态必选；上传非 `.ysm`（如 `.txt` / `.zip`）或把普通文本改名为 `.ysm` 应 422；把正常 `.ysm` 文件调小后台模型上限后再传应 413；模型写入 `storage/models/<32hex>.ysm`。
3. **封面**：创建模型（上传或外链均可）上传 jpg / png / webp 封面成功；伪造图片（文本改名 .png）422；私有模型封面匿名访问 404，作者 / 管理员可见；无封面显示占位 SVG；替换封面后旧文件清理；移除封面恢复占位。
4. **更新与版本**：卡片点“更新模型”修改简介 / 版本（仅元数据不新增版本），选择“重新上传 .ysm”或“更新为外链”，保存后 SHA-256 / 大小 / updated_at 变化并新增版本；点“版本记录”能看到当前与历史版本、旧文件是否已清理，可下载仍保留的旧版本。设置保留策略 count=1 后连续更新，旧版本记录仍全部存在，但超出保留数量的旧文件被清理（下载 404）。
5. **取消公开选择**：把公开模型改为不公开且不选策略会提示必须选“保留已有授权 / 撤销已有授权”（422）；选保留时已授权玩家 `/mine` 仍可见；选撤销（立即或 7 天缓冲）按选择处理并写通知。
6. **公开市场**：未登录也可打开 API `GET /api/market/models`；后台“公开市场”有搜索、排序、分页、卡片与详情。未验证 UUID 的账号领取返回 403；已验证玩家打开详情点“自助领取授权”立即获得授权且重复点击幂等；私有模型在市场和直接详情 / 领取均 404。
7. **7 天缓冲 / 立即执行**：在授权管理弹窗选择撤销（立即 / 7 天缓冲）或模型卡片删除（立即 / 7 天缓冲）：
   - 立即撤销 / 删除后 `/mine`、lookup、下载立即失效（模型 GET 404），文件在清理宽限期后才删除；
   - 7 天缓冲时已授权玩家缓冲期内仍能访问并收到“将在 7 天后…”通知；可在模型卡片“取消删除”或授权列表“取消撤销”，取消后恢复并收到取消通知；缓冲到期由定时任务（默认 300 秒）或管理员手动“立即执行到期清理”执行；
   - 缓冲中模型从市场立即隐藏且不可新领取；版本记录永久保留。
8. **通知**：玩家（含历史未关联 UUID，后经 OAuth 验证注册的账号）登录后侧栏“消息通知”有未读徽标；可看到授权 / 缓冲 / 撤销 / 删除等通知；可单条已读、全部标为已读；管理员“通知记录”可查全平台通知与接收用户。
9. **管理员用户 / 作者 / 模型**：用户管理显示 UUID 验证徽标、已授权模型与逐条取消授权；可禁用（旧令牌立即 403 / 登录 403）、重新启用、重置密码（弹窗显示一次临时密码，旧密码失效）、修改玩家名 / 角色 / 状态、软删除（默认列表隐藏，`status=deleted` 可查）。作者管理显示已上传模型数，可审批 / 禁用 / 修改 / 删除；作者有未处理模型时删除返回 409 `author_has_models`，需先在模型管理转移作者或下架 / 删除。管理员模型可下架（可选保留 / 立即 / 缓冲撤销授权）、恢复下架、转移作者、删除。最后管理员不可删除 / 禁用 / 降级（409 `last_admin`）。
10. **队列与清理**：“删除 / 撤销队列”列出待执行模型删除、待执行授权撤销（可取消）、等待清理的已删除模型 / 已撤销授权、历史；点“立即执行到期清理”返回撤销 / 删除 / 清理 / 旧版本文件清理数量，之后列表与文件状态更新。
11. **回归**：原 Microsoft OAuth 配置 / 登录按钮 / Mock 测试、存储设置与迁移、API Key、lookup `{uuid,models:[{id,name}]}`、`/api/models/mine` 精确字段均保持；真实 Minecraft API 未审批时 `login_with_xbox` 403 为预期，不影响 Mock 回归。

## 9. 本地测试账号（仅本地 / 测试环境，生产勿用）

在 `backend` 下运行 `.\.venv\Scripts\python.exe scripts\seed_test_accounts.py`（或 `python -m app.cli seed-test-accounts`；`--reset-passwords` 可恢复被改过的 test_* 账号，不会改现有 admin）。也可设置 `SEED_TEST_ACCOUNTS=true` 启动自动幂等种子（默认 false；生产必须保持 false 并修改密码 / 删除账号）。

| 用户名 | 密码 | 角色 | 测试 UUID |
| --- | --- | --- | --- |
| `admin` | `YesAdmin#2026` | admin | 无（保留现有默认测试管理员，seed 不覆盖） |
| `test_author` | `YesAuthor#2026` | author（active / 已通过） | `22222222-2222-4222-8222-222222222222`（已验证） |
| `test_player` | `YesPlayer#2026` | player（active） | `11111111-1111-4111-8111-111111111111`（已验证） |

用 `test_author` 上传公开模型 → 更新模型 / 重新上传文件 → 上传私有模型并按 `test_player` UUID 授权；用 `test_player` 在模型市场领取公开模型、查看我的授权 / 下载 / 通知；用 `admin` 查看用户 / 作者 / 模型列表、授权关系与通知记录。模型卡片底部按钮（更新 / 版本 / 授权 / 下架 / 转移 / 删除）在窄屏应为多行排列且不重叠、不溢出。完整自动化见 `tests/test_seed_test_accounts.py` 与 `tests/test_platform_meta.py`。

## 10. 删除二次确认手工验收

所有删除 / 撤销 / 物理清理统一使用确认弹窗，取消、右上角关闭、点击遮罩、Esc 都不应调用删除 API；确认前确认按钮保持 disabled。

1. **作者删除模型**：模型管理点“删除”→ 弹窗显示模型名称 / 模型 ID / 授权数量 / 影响范围；默认“7 天缓冲”，提示“进入 7 天待删除，期间可取消”；选“立即执行（软删除 + 立即撤销授权）”时出现“我确认立即删除”勾选框，输入模型名称或 ID + 勾选后才可确认；确认后立即执行会撤销授权、通知用户、模型立即不可访问但文件 7 天后物理清理。点取消后模型仍为 active 且未发出 DELETE 请求。
2. **作者取消授权**：授权管理点“撤销”→ 弹窗显示模型名、授权 #ID、玩家 UUID、授权数量 1 与立即 / 缓冲影响；取消不删除；选立即撤销必须勾“我确认立即删除”；缓冲提示“进入 7 天待撤销，期间可取消”。
3. **管理员删除 / 软删除用户与作者**：用户管理 / 作者管理点删除 / 软删除→ 弹窗显示显示名、@用户名 #ID、已授权模型数、影响范围；需输入用户名 / 用户 ID 并勾“我确认立即删除”；确认后软删除（非物理删除）；最后一个管理员仍 409 `last_admin`、作者仍有未处理模型仍 409 `author_has_models`（即使带完整确认）。待审批作者“拒绝”也需确认（物理删除待审批行）。
4. **管理员模型下架 / 转移 / 删除**：下架弹窗可选“仅下架（保留授权、不通知）/ 下架并立即撤销授权 / 下架并 7 天缓冲撤销授权”，需输入模型名称 / ID；删除模型同作者规则；转移作者不是删除操作。
5. **物理清理**：“删除 / 撤销队列”点“立即执行到期清理”→ 弹窗显示待执行 / 等待清理模型与授权数量、影响范围（物理删除模型文件 / 封面 / 旧版本，保留版本与审计）；需勾“我确认立即删除”并输入“清理”；取消不调用 `POST /api/admin/cleanup/run`。
6. **API 强制校验**：不带确认 body 的 DELETE / reject / cleanup 返回 422 `confirmation_required`；缺“立即确认”返回 `confirmation_immediate_required`；名称 / 口令不符返回 `confirmation_text_mismatch`。非所有者 / 非管理员返回 403；最后管理员 / 作者未处理模型 409 不变。


## 11. 安全自查手工验收

1. 使用普通已登录玩家访问公开模型下载 `/api/models/{公开模型ID}/download`（未领取）：应 403；未带 JWT 应 401；在模型市场领取后再访问应 200；撤销授权后立即再访问应 403。私有模型未授权玩家应 403，仅作者 / 管理员 / 被授权玩家可下。
2. 匿名打开 `GET /api/market/models` 与 `GET /api/market/models/{公开模型ID}`：只出现 `is_public=true` 且 active 的模型；返回 JSON 不含 `download_url`、`local_path`、`sha256_hash`、`authorizations`、`authorized_users`、`user_id`，也不含该模型的外链 URL；领取后在 `/api/models/mine` 才看到 `download_url` 与 `sha256_hash`。私有模型详情 / 领取均 404，搜索不出现。
3. 上传模型后查看数据库 `local_path`：随机 32 位 hex `.ysm`，文件只在 `storage_root/models/`；浏览器直接访问 `/storage/...`、`/admin/../storage/...`、`/uploads/...` 均不可下载（404/400），只有带 JWT 的下载接口可用。
4. 用另一个作者或普通玩家令牌调用所有者接口（GET / PATCH 模型，file 上传，versions，versions 下载，authorizations 查看 / 授予 / 撤销 / 取消撤销，cover 上传 / 删除，delete / cancel-delete）：全部 403，模型 / 授权不变。
5. 用普通玩家或作者令牌逐个调用 `/api/admin/*`：全部 403；未登录 401/403。带完整确认删除最后一个管理员仍 409 `last_admin`；删除仍有未处理模型的作者仍 409 `author_has_models`。
6. `GET /api/users/lookup/{uuid}`：无 Key / 错 Key / 已禁用 Key / 仅 Bearer JWT 均 401；正确 `X-API-Key` 才能 200。创建 API Key 时明文只出现一次，列表与日志不出现明文。
7. 本地测试账号（admin / test_author / test_player）固定密码仅用于测试；生产请删除 / 改密并关闭 `SEED_TEST_ACCOUNTS`。


## 12. 阶段一增量：强制 Microsoft OAuth、账号管理、UI 统一手工验收

1. **默认 / 生产模式**：设置 `DEV_TEST_LOGIN_ENABLED=false` 重启并打开 `/admin/`：登录页只看见 Microsoft 登录按钮（OAuth 未配置时显示未启用提示），看不到用户名、密码、登录按钮或 TestAdmin / TestAuthor / TestUser；切到注册页只有角色选择 + Microsoft 按钮，没有本地账号输入框。`POST /api/auth/login` 与 `/api/auth/dev-login` 返回 403，`/api/auth/dev-login/options` 返回 `{enabled:false,accounts:[]}`。历史账号、`password_hash` 等数据未被删除。
2. **本地开发模式**：`backend/.env` 设 `DEV_TEST_LOGIN_ENABLED=true` 并重启：登录页显示 **TestAdmin / TestAuthor / TestUser** 三按钮，点击可一键进入管理员 / 作者 / 玩家；也可用原测试账号密码登录；管理员用户列表在 dev 模式显示“重置密码（开发）”，默认生产隐藏。
3. **OAuth 自动建号 / 重复登录**：用 MockTransport 测试覆盖；真实环境按 `README` 第 14 节配置 Azure 应用后完成 Microsoft OAuth，首次登录自动建号并绑定 `minecraft_uuid` / `minecraft_name`，重复登录同 UUID 不新增账号且 `minecraft_name` 更新；`display_name` 默认跟随 minecraft_name，自定义后保留；Mojang API 审批未完成前真实 OAuth 最后一步 403 属正常。
4. **bootstrap 管理员**：设置 `BOOTSTRAP_ADMIN_MINECRAFT_UUID=<自己的正版 UUID>`，用该 UUID 首次 Microsoft OAuth 登录，账号应为 `role=admin`、`status=active`，可打开 `/api/admin/settings` 与后台系统设置。管理员后台可通过 `PATCH /api/admin/users/{id}` 修改角色添加 / 移除管理员；最后一个管理员仍不能被禁用 / 降级 / 删除（409 `last_admin`）。
5. **账号管理（侧边栏入口）**：三种角色侧栏均有「账号管理」，顶部用户名 / 头像点击无跳转。个人资料页显示 display_name、minecraft_name、UUID、UUID 验证状态、角色；作者有 bio 文本框，玩家没有。修改自己的 display_name / bio 保存后，顶部显示名、个人资料页、返回公开市场卡片 / 详情、管理员用户 / 作者列表均显示新值；`正版验证 minecraft_name · UUID 后 6 位` 不变（例如 TestAuthor 仍为 `正版验证 TestAuthor · 222222`）。
6. **资料校验 / 越权**：PATCH `/api/profile` 带 `minecraft_uuid` / `minecraft_name` / `role` / `user_id` 返回 422 且数据不变；玩家尝试写 bio 返回 403；把 display_name 改成别人的显示名返回 409 `display_name_taken`；`管理员` / `admin` / `官方客服` / `<script>` / 换行 / 过短 / 过长返回 422。普通用户无法通过资料接口修改别人的资料。
7. **市场搜索区 UI**：桌面宽度检查搜索输入框、排序下拉、搜索按钮高度 / 圆角 / 边框 / 背景 / 内边距 / 字号 / 颜色 / 占位符颜色一致，标签水平对齐；说明文字单独一行且与控件有 14px 间距，不重叠；390px 窄屏换行、不重叠、无横向页面溢出。
8. **登记模型弹窗 UI**：文本域背景、边框、字体颜色、占位符、内边距、focus 与相邻输入框协调；封面图片选择不是浏览器灰色原生样式，而是深色自定义按钮，初始显示“未选择文件”，选中后显示文件名并高亮；弹窗内其余输入框 / 下拉 / 文本域 / 按钮样式统一。
9. 本地浏览器检查地址：<http://127.0.0.1:8000/admin/>；Swagger <http://127.0.0.1:8000/docs>；启动方式与测试步骤见 `README.md` 第 14 节。


## 13. 登录页清理 + 公开作者资料页手工验收（2026-12-29）

1. **生产 / DEV_TEST_LOGIN_ENABLED=false，OAuth 未配置**：打开 `/admin/`，登录卡片只显示 “Microsoft 登录暂未启用…” 配置提示；页面没有用户名 / 密码输入框、没有“登录后台”按钮、没有登录 / 注册账号 tab、没有 TestAdmin / TestAuthor / TestUser 按钮；未回退本地密码表单。`POST /api/auth/login`、`/api/auth/dev-login` 403；`/api/auth/dev-login/options` 的 enabled=false。
2. **生产 + OAuth 已启用且配置完整**：管理员在后台保存 `microsoft_oauth_enabled=true`、Client ID、Tenant、Redirect URI 完整；刷新登录页（或重启）后显示角色选择 + 可点击的 Microsoft 登录按钮，不再显示未启用提示；点击按钮应跳到 Microsoft 授权地址（未获 Minecraft API 审批前最后返回 403 属正常）。`GET /api/auth/microsoft/status` 返回 `{"enabled":true}`。
3. **DEV_TEST_LOGIN_ENABLED=true**：登录页只显示 TestAdmin / TestAuthor / TestUser 三个快捷按钮与“仅本地 / 自动化测试”说明；不显示 Microsoft 按钮、登录 / 注册 tab、用户名 / 密码输入框或“登录后台”。点 TestAuthor 可直接进入作者工作台。
4. **验证地址**：<http://127.0.0.1:8000/admin/>（本地 `.env` DEV_TEST_LOGIN_ENABLED=true）；生产检查改 false 重启。公开作者资料页：`http://127.0.0.1:8000/authors/{作者ID}`（点击任意模型卡片 / 市场卡片 / 详情 / 我的授权作者名进入）。
5. **作者名链接**：模型管理卡片、公开市场卡片、模型详情、我的授权卡片作者名都应带链接样式 / hover 反馈；点击后地址为 `/authors/{id}`，整页打开公开作者资料页（匿名也可访问）。
6. **公开作者资料页**：应显示 display_name、正版验证标识（minecraft_name · UUID 后 6 位，如 `正版验证 TestAuthor · 222222`）、作者 bio；展示该作者的公开模型卡片（封面 / 名称 / 版本 / 大小 / 更新时间）；无公开模型显示空状态；页面不应出现完整 UUID、登录名、邮箱、密码哈希、下载地址、私有模型名。
7. **点击模型卡片**：公开作者页模型卡片可点击进入公开模型详情（显示作者链接 / bio / 模型字段；无下载地址 / SHA-256），返回按钮回到作者资料页。
8. **隐私 / 状态**：用 API 检查 `GET /api/authors/{id}` 只返回 `is_public=true` 且 `status=active` 的模型；作者禁用 / 软删除 / 待审批 / 普通玩家 / 不存在均 404 或不可用，不泄露敏感信息。作者修改 display_name / bio 后，作者资料页、市场卡片 / 详情、模型管理作者字段、授权卡片同步显示新值；验证标识不变。


## 14. 手动 UUID 授权 / 作者玩家功能 / 领取状态 / 正版头像手工验收

1. **作者手动 UUID 授权**：本地 `DEV_TEST_LOGIN_ENABLED=true` 点 TestAuthor 登录 → 模型「授权管理」→ 应看到“手动填写 Minecraft UUID 授权”与“手动授权”按钮。输入一个不存在的合法 UUID（标准 36 位带连字符，或 32 位无连字符 / 大写）→ 授权列表出现规范化后的 UUID，显示“来源：手动 UUID 授权”“已绑定平台账号：否”。对同一 UUID 再提交应提示已授权，列表仍只有一行。非法 UUID 应被拒绝。
2. **未注册 UUID 可被 lookup 查到**：管理员创建 API Key 后 `GET /api/users/lookup/{UUID}` 带 `X-API-Key` 应返回该模型；平台用户表没有该 UUID 也不影响。撤销授权（立即 / 7 天缓冲）沿用现有带二次确认流程；缓冲期内 lookup 仍可查到，取消撤销恢复 active。
3. **作者玩家功能**：TestAuthor 登录后侧栏应同时有“玩家中心”（模型市场 / 我的授权 / 消息通知）与“作者工作台”（我的模型 / 账号管理）两组；作者点「模型市场」→ 打开公开模型详情 → 点“自助领取授权”后应可在「我的授权」看到并下载该模型。普通玩家令牌请求 `/api/models` 等作者接口仍 403。
4. **领取按钮状态**：未领取用户的市场详情显示可点击“自助领取授权”；点击领取后，按钮应变为 disabled 的“已领取”，市场卡片出现“已领取”徽标；刷新 / 重新进入详情仍为“已领取”。已授权用户再次调用领取接口返回 200 + `already_authorized:true`，不新增授权行；缓冲待撤销期间按钮仍为“已领取”，claim 不取消撤销计划。匿名或未验证用户 `is_authorized=false`。
5. **正版头像**：TestAuthor 登录后顶部账号头像应加载正版头像图片（来源 `/api/avatars/{id}`，而不是字母）；账号管理、公开作者资料页、管理员用户 / 作者列表也应显示头像。把 `AVATAR_PRIMARY_URL_TEMPLATE` / `AVATAR_FALLBACK_URL_TEMPLATE` 配成不可用地址并重启后，头像加载失败应回退到字母占位，页面无 JS 异常 / console.error。默认模板为 Minotar 主 + Crafatar 回退（见 backend/.env.example）。
6. **无商业化功能**：授权管理只有手动 UUID 授权与撤销，不存在购买 / 订单 / 支付 / 价格 / 抽成按钮或接口；OpenAPI 不出现 order / payment / purchase / price / checkout 等路径。
7. 检查地址：<http://127.0.0.1:8000/admin/>（本地 `.env` 已开 DEV_TEST_LOGIN_ENABLED=true）；接口文档 <http://127.0.0.1:8000/docs>。
