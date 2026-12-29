package com.yesmodel.platform.client.core;

import com.google.gson.Gson;
import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParseException;
import com.google.gson.JsonParser;

import java.io.IOException;
import java.io.InputStream;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/**
 * 平台客户端接口（纯 JDK HttpClient + Gson，不依赖 Minecraft 类，可在单元测试中直接验证）。
 *
 * <p><b>独立客户端令牌</b>：只接受网页「账号管理 → 客户端令牌」生成的 {@code ysm_client_...} 令牌，
 * 每次请求同时携带 {@code Authorization: Bearer <client_token>} 与 {@code X-Minecraft-UUID: <当前游戏玩家UUID>}。
 * 网页登录 JWT 不是客户端令牌，会在本地被直接拒绝（{@link #cleanClientToken(String)}）。</p>
 *
 * <p>令牌与 UUID 请求头只会发往配置的平台根地址（或其同源地址）；下载被重定向到第三方外链时
 * 立即丢弃这两个请求头，避免凭证泄露给外链主机。</p>
 */
public final class PlatformApiClient {
    public static final String USER_AGENT = "ysm-platform-client/0.2.0 (Forge 1.20.1)";
    public static final String CLIENT_TOKEN_PREFIX = "ysm_client_";
    public static final String MINECRAFT_UUID_HEADER = "X-Minecraft-UUID";
    private static final int MAX_REDIRECTS = 5;
    private static final int MAX_ERROR_BODY_BYTES = 16 * 1024;

    private final String baseUrl;
    private final Duration requestTimeout;
    private final HttpClient http;
    private final Gson gson = new Gson();

    public PlatformApiClient(String baseUrl, Duration requestTimeout) {
        this(baseUrl, requestTimeout, HttpClient.newBuilder()
                .connectTimeout(requestTimeout)
                .followRedirects(HttpClient.Redirect.NEVER)
                .build());
    }

    public PlatformApiClient(String baseUrl, Duration requestTimeout, HttpClient http) {
        this.baseUrl = PlatformUrl.normalizeBaseUrl(baseUrl);
        this.requestTimeout = requestTimeout;
        this.http = http;
    }

    public String baseUrl() {
        return baseUrl;
    }

    /** 校验通过后的客户端身份：账号信息 + 本次使用的令牌摘要（永不含令牌明文）。 */
    public record ClientIdentity(AccountInfo account, long tokenId, String tokenLabel, String tokenPrefix) {
    }

    // ------------------------------------------------------------------ 令牌校验

    /**
     * 规范化并本地预检客户端令牌：去空白 / 可选的 "Bearer " 前缀；必须是以 {@code ysm_client_} 开头的
     * 独立客户端令牌，网页登录 JWT 等其它凭证直接拒绝（不发网络请求）。
     */
    public static String cleanClientToken(String raw) throws PlatformApiException {
        String value = raw == null ? "" : raw.trim();
        if (value.length() >= 7 && value.regionMatches(true, 0, "Bearer ", 0, 7)) {
            value = value.substring(7).trim();
        }
        if (value.isEmpty()) {
            throw new PlatformApiException(401, "empty_token", "客户端令牌不能为空");
        }
        if (value.chars().anyMatch(Character::isWhitespace)) {
            throw new PlatformApiException(401, "invalid_token", "客户端令牌格式不正确");
        }
        if (!value.startsWith(CLIENT_TOKEN_PREFIX) || value.length() <= CLIENT_TOKEN_PREFIX.length()) {
            throw new PlatformApiException(401, "not_client_token",
                    "这不是客户端令牌：请在网页「账号管理 → 客户端令牌」生成客户端令牌（不要使用网页登录凭据）");
        }
        return value;
    }

    /**
     * 校验客户端令牌与当前游戏玩家正版 UUID：
     * {@code GET /api/client/me} + Bearer 客户端令牌 + {@code X-Minecraft-UUID}。
     *
     * @throws PlatformApiException 401 令牌无效 / 已撤销；403 {@code client_token_uuid_mismatch} 表示“该令牌属于其他正版账号”
     */
    public ClientIdentity clientMe(String token, String minecraftUuid) throws PlatformApiException {
        String clean = cleanClientToken(token);
        String uuid = requireGameUuid(minecraftUuid);
        HttpRequest request = clientRequest("/api/client/me", clean, uuid, "application/json").GET().build();
        HttpResponse<String> response = sendString(request);
        ensureSuccess(response, "校验客户端令牌");
        JsonObject root = parseObject(response.body(), "平台返回的客户端会话格式不正确");
        JsonElement userEl = root.get("user");
        JsonElement tokenEl = root.get("token");
        if (userEl == null || !userEl.isJsonObject() || tokenEl == null || !tokenEl.isJsonObject()) {
            throw new PlatformApiException(0, "bad_response", "平台返回的客户端会话不完整");
        }
        AccountInfo account = parseAccount(userEl.getAsJsonObject());
        if (!account.minecraftVerified() || account.minecraftUuid() == null) {
            throw new PlatformApiException(403, "minecraft_not_verified",
                    "该账号尚未完成 Minecraft 正版 UUID 验证，无法绑定客户端令牌");
        }
        if (!uuid.equals(account.minecraftUuid())) {
            // 后端已做同样校验；客户端再兜底一次，绝不保存不匹配的令牌
            throw new PlatformApiException(403, "client_token_uuid_mismatch", "该令牌属于其他正版账号");
        }
        JsonObject tokenObj = tokenEl.getAsJsonObject();
        return new ClientIdentity(account, optLong(tokenObj, "id"), optString(tokenObj, "label"),
                optString(tokenObj, "prefix"));
    }

    // ------------------------------------------------------------------ 授权模型

    /** {@code GET /api/client/models/mine}：当前令牌绑定 UUID 的有效授权模型列表。 */
    public List<RemoteModel> clientMine(String token, String minecraftUuid) throws PlatformApiException {
        String clean = cleanClientToken(token);
        String uuid = requireGameUuid(minecraftUuid);
        HttpRequest request = clientRequest("/api/client/models/mine", clean, uuid, "application/json").GET().build();
        HttpResponse<String> response = sendString(request);
        ensureSuccess(response, "拉取我的授权模型");
        JsonElement root;
        try {
            root = JsonParser.parseString(response.body());
        } catch (JsonParseException e) {
            throw new PlatformApiException(0, "bad_response", "平台返回的模型列表不是合法 JSON");
        }
        if (!root.isJsonArray()) {
            throw new PlatformApiException(0, "bad_response", "平台返回的模型列表格式不正确");
        }
        JsonArray array = root.getAsJsonArray();
        List<RemoteModel> models = new ArrayList<>(array.size());
        for (JsonElement element : array) {
            if (!element.isJsonObject()) {
                throw new PlatformApiException(0, "bad_response", "平台返回的模型条目格式不正确");
            }
            JsonObject obj = element.getAsJsonObject();
            models.add(new RemoteModel(
                    optLong(obj, "id"),
                    optString(obj, "name"),
                    optString(obj, "source_type"),
                    optString(obj, "download_url"),
                    optString(obj, "sha256_hash"),
                    optLong(obj, "file_size")));
        }
        return models;
    }

    /**
     * 打开受控模型下载：{@code GET <base>/api/client/models/{id}/download} + Bearer 客户端令牌 + X-Minecraft-UUID。
     * 上传模型直接 200 返回文件流；外链模型由后端校验授权后 307 到外链，跨源重定向时令牌与 UUID 头都不再携带。
     */
    public DownloadStream clientDownload(String token, String minecraftUuid, long modelId) throws PlatformApiException {
        String clean = cleanClientToken(token);
        String uuid = requireGameUuid(minecraftUuid);
        if (modelId <= 0) {
            throw new PlatformApiException(422, "bad_model_id", "模型 ID 不合法");
        }
        URI platformOrigin = URI.create(baseUrl);
        URI current = PlatformUrl.resolve(baseUrl, "/api/client/models/" + modelId + "/download");
        boolean attachCredentials = true;
        for (int hop = 0; hop <= MAX_REDIRECTS; hop++) {
            HttpRequest.Builder builder = HttpRequest.newBuilder(current)
                    .timeout(requestTimeout)
                    .header("Accept", "*/*")
                    .header("User-Agent", USER_AGENT)
                    .GET();
            if (attachCredentials) {
                builder.header("Authorization", "Bearer " + clean);
                builder.header(MINECRAFT_UUID_HEADER, uuid);
            }
            HttpResponse<InputStream> response;
            try {
                response = http.send(builder.build(), HttpResponse.BodyHandlers.ofInputStream());
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
                throw new PlatformApiException(0, "interrupted", "下载被中断");
            } catch (IOException e) {
                throw new PlatformApiException(0, "network_error", "无法连接下载地址：" + describeIo(e));
            }
            int status = response.statusCode();
            if (status == 200) {
                long contentLength = response.headers().firstValueAsLong("Content-Length").orElse(-1L);
                return new DownloadStream(response.body(), contentLength, current);
            }
            String errorBody = readSmall(response.body());
            if (status == 301 || status == 302 || status == 303 || status == 307 || status == 308) {
                String location = response.headers().firstValue("Location").orElse(null);
                if (location == null || location.isBlank()) {
                    throw new PlatformApiException(status, "redirect_without_location", "下载重定向缺少地址");
                }
                URI next;
                try {
                    next = current.resolve(location);
                } catch (IllegalArgumentException e) {
                    throw new PlatformApiException(status, "bad_redirect", "下载重定向地址不合法");
                }
                String scheme = next.getScheme() == null ? "" : next.getScheme().toLowerCase(Locale.ROOT);
                if (!scheme.equals("http") && !scheme.equals("https")) {
                    throw new PlatformApiException(status, "bad_redirect", "下载被重定向到不支持的协议");
                }
                // 一旦离开平台源站就永久丢弃令牌与 UUID 头：绝不把客户端令牌发给第三方外链。
                attachCredentials = attachCredentials && PlatformUrl.sameOrigin(next, platformOrigin);
                current = next;
                continue;
            }
            throw fromError(status, errorBody);
        }
        throw new PlatformApiException(0, "too_many_redirects", "下载重定向次数过多");
    }

    // ------------------------------------------------------------------ 内部工具

    private static String requireGameUuid(String raw) throws PlatformApiException {
        String uuid = Uuids.normalize(raw);
        if (uuid == null) {
            throw new PlatformApiException(401, "minecraft_uuid_invalid", "无法读取当前游戏玩家的正版 UUID");
        }
        return uuid;
    }

    private static AccountInfo parseAccount(JsonObject user) {
        String rawUuid = optString(user, "minecraft_uuid");
        String uuid = Uuids.normalize(rawUuid);
        return new AccountInfo(
                optLong(user, "id"),
                optString(user, "username"),
                optString(user, "display_name"),
                uuid,
                optString(user, "minecraft_name"),
                optBoolean(user, "minecraft_verified"),
                optString(user, "role"));
    }

    private HttpRequest.Builder clientRequest(String path, String token, String uuid, String accept) {
        return HttpRequest.newBuilder(PlatformUrl.resolve(baseUrl, path))
                .timeout(requestTimeout)
                .header("Accept", accept)
                .header("Authorization", "Bearer " + token)
                .header(MINECRAFT_UUID_HEADER, uuid)
                .header("User-Agent", USER_AGENT);
    }

    private HttpResponse<String> sendString(HttpRequest request) throws PlatformApiException {
        try {
            return http.send(request, HttpResponse.BodyHandlers.ofString(StandardCharsets.UTF_8));
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new PlatformApiException(0, "interrupted", "请求被中断");
        } catch (IOException e) {
            throw new PlatformApiException(0, "network_error", "无法连接平台：" + describeIo(e));
        }
    }

    private static void ensureSuccess(HttpResponse<String> response, String action) throws PlatformApiException {
        int status = response.statusCode();
        if (status >= 200 && status < 300) {
            return;
        }
        throw fromError(status, response.body());
    }

    private static PlatformApiException fromError(int status, String body) {
        String message = null;
        String code = null;
        if (body != null && !body.isBlank()) {
            try {
                JsonElement root = JsonParser.parseString(body);
                if (root.isJsonObject()) {
                    JsonElement detail = root.getAsJsonObject().get("detail");
                    if (detail != null && detail.isJsonPrimitive()) {
                        message = detail.getAsString();
                    } else if (detail != null && detail.isJsonObject()) {
                        JsonObject d = detail.getAsJsonObject();
                        message = optString(d, "message");
                        code = optString(d, "code");
                    }
                }
            } catch (RuntimeException ignored) {
                // 非 JSON 错误页：使用状态码默认文案
            }
        }
        if ("client_token_invalid".equals(code)) {
            message = "客户端令牌无效或已被撤销，请在网页「账号管理 → 客户端令牌」重新生成并重新执行 /ysmplatform login 绑定";
        } else if ("client_token_uuid_mismatch".equals(code)) {
            message = "该令牌属于其他正版账号";
        } else if (message == null || message.isBlank()) {
            message = defaultMessageFor(status);
        }
        if (status == 401 && !message.contains("重新登录") && !message.contains("客户端令牌")) {
            message = message + "；请重新登录：/ysmplatform login";
        }
        return new PlatformApiException(status, code == null ? "http_" + status : code, message);
    }

    private static String defaultMessageFor(int status) {
        return switch (status) {
            case 401 -> "客户端令牌无效或已被撤销";
            case 403 -> "当前账号无权执行该操作（授权可能已撤销或令牌不属于当前玩家）";
            case 404 -> "模型不存在或文件已被移除";
            case 422 -> "请求参数不合法";
            default -> status >= 500 ? "平台服务暂时不可用（HTTP " + status + "）" : "请求失败（HTTP " + status + "）";
        };
    }

    private static JsonObject parseObject(String body, String errorMessage) throws PlatformApiException {
        try {
            JsonElement root = JsonParser.parseString(body);
            if (!root.isJsonObject()) {
                throw new PlatformApiException(0, "bad_response", errorMessage);
            }
            return root.getAsJsonObject();
        } catch (JsonParseException e) {
            throw new PlatformApiException(0, "bad_response", errorMessage);
        }
    }

    private static String readSmall(InputStream in) {
        try (InputStream stream = in) {
            byte[] bytes = stream.readNBytes(MAX_ERROR_BODY_BYTES);
            return new String(bytes, StandardCharsets.UTF_8);
        } catch (IOException e) {
            return "";
        }
    }

    private static String describeIo(IOException e) {
        String msg = e.getMessage();
        return msg == null || msg.isBlank() ? e.getClass().getSimpleName() : msg;
    }

    private static String optString(JsonObject obj, String key) {
        JsonElement el = obj.get(key);
        if (el == null || el.isJsonNull() || !el.isJsonPrimitive()) {
            return null;
        }
        return el.getAsString();
    }

    private static long optLong(JsonObject obj, String key) {
        JsonElement el = obj.get(key);
        if (el == null || el.isJsonNull() || !el.isJsonPrimitive()) {
            return -1L;
        }
        try {
            return el.getAsLong();
        } catch (NumberFormatException e) {
            return -1L;
        }
    }

    private static boolean optBoolean(JsonObject obj, String key) {
        JsonElement el = obj.get(key);
        if (el == null || el.isJsonNull() || !el.isJsonPrimitive()) {
            return false;
        }
        try {
            return el.getAsBoolean();
        } catch (RuntimeException e) {
            return false;
        }
    }

    /** 下载响应：文件字节流 + 声明长度（未知为 -1）。关闭时必须关闭底层 HTTP 流。 */
    public static final class DownloadStream implements AutoCloseable {
        private final InputStream body;
        private final long contentLength;
        private final URI finalUri;

        DownloadStream(InputStream body, long contentLength, URI finalUri) {
            this.body = body;
            this.contentLength = contentLength;
            this.finalUri = finalUri;
        }

        public InputStream body() {
            return body;
        }

        public long contentLength() {
            return contentLength;
        }

        public URI finalUri() {
            return finalUri;
        }

        @Override
        public void close() {
            try {
                body.close();
            } catch (IOException ignored) {
                // 关闭流失败无可补救
            }
        }
    }

    /** 把异常转成适合展示的短原因（不含堆栈）。 */
    public static String shortReason(Throwable error) {
        String msg = error.getMessage();
        if (msg == null || msg.isBlank()) {
            return error.getClass().getSimpleName();
        }
        return msg;
    }
}
