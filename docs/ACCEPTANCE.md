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
