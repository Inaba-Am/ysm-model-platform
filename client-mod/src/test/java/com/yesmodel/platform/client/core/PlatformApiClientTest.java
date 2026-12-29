package com.yesmodel.platform.client.core;

import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.List;
import java.util.concurrent.atomic.AtomicReference;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * 用本机 HTTP 桩验证客户端与平台独立客户端令牌接口之间的真实 HTTP 契约：
 * Bearer 客户端令牌 + X-Minecraft-UUID 头、UUID 不匹配拒绝、撤销 / 无效令牌 401、
 * 跨源重定向同时丢弃令牌与 UUID 头。
 */
class PlatformApiClientTest {
    private static final String TOKEN = "ysm_client_good";
    private static final String UUID = "11111111-1111-4111-8111-111111111111";
    private static final String OTHER_UUID = "22222222-2222-4222-8222-222222222222";
    private static final byte[] DOWNLOAD_BYTES = TestYsmFiles.valid(256, 7);
    private static final String HASH_A = "a".repeat(64);
    private static final String HASH_B = Sha256.ofBytes(DOWNLOAD_BYTES);

    private HttpServer platform;
    private HttpServer external;
    private String baseUrl;
    private String externalBaseUrl;
    private final AtomicReference<String> externalAuthorization = new AtomicReference<>();
    private final AtomicReference<String> externalUuidHeader = new AtomicReference<>();
    private final AtomicReference<String> platformDownloadAuthorization = new AtomicReference<>();
    private final AtomicReference<String> platformDownloadUuidHeader = new AtomicReference<>();

    private static String userJson(boolean verified, String uuid) {
        return "{\"id\":2,\"username\":\"player1\",\"display_name\":\"Player One\",\"bio\":null,"
                + "\"minecraft_uuid\":" + (uuid == null ? "null" : "\"" + uuid + "\"") + ","
                + "\"minecraft_name\":\"PlayerOne\",\"minecraft_verified\":" + verified + ","
                + "\"minecraft_uuid_suffix\":\"111111\",\"verified_badge\":\"PlayerOne · 111111\","
                + "\"avatar_url\":null,\"role\":\"player\",\"status\":\"active\",\"created_at\":\"2026-12-29T00:00:00Z\"}";
    }

    private static String sessionJson() {
        return "{\"user\":" + userJson(true, UUID) + ",\"token\":{\"id\":5,\"label\":\"Test PC\","
                + "\"prefix\":\"ysm_client_good\",\"minecraft_uuid\":\"" + UUID + "\",\"status\":\"active\","
                + "\"created_at\":\"2026-12-29T00:00:00Z\",\"last_used_at\":null}}";
    }

    private static void respond(HttpExchange exchange, int status, String contentType, byte[] body)
            throws IOException {
        exchange.getResponseHeaders().set("Content-Type", contentType);
        exchange.sendResponseHeaders(status, body.length == 0 ? -1 : body.length);
        try (OutputStream out = exchange.getResponseBody()) {
            out.write(body);
        }
    }

    private static void json(HttpExchange exchange, int status, String json) throws IOException {
        respond(exchange, status, "application/json", json.getBytes(StandardCharsets.UTF_8));
    }

    private String baseUrl() {
        return baseUrl;
    }

    /**
     * 校验客户端令牌与 X-Minecraft-UUID 请求头；通过返回 true。
     * 与真实后端契约一致：令牌无效 / 撤销 / 网页 JWT 一律 401；缺 UUID 头 401；UUID 不匹配 403。
     */
    private boolean authorized(HttpExchange exchange) throws IOException {
        String auth = exchange.getRequestHeaders().getFirst("Authorization");
        String uuid = exchange.getRequestHeaders().getFirst("X-Minecraft-UUID");
        if (!("Bearer " + TOKEN).equals(auth)) {
            json(exchange, 401, "{\"detail\":{\"code\":\"client_token_invalid\",\"message\":\"客户端令牌无效或已撤销\"}}");
            return false;
        }
        if (uuid == null || uuid.isBlank()) {
            json(exchange, 401, "{\"detail\":{\"code\":\"minecraft_uuid_required\",\"message\":\"缺少 X-Minecraft-UUID 请求头\"}}");
            return false;
        }
        if (!UUID.equals(uuid)) {
            json(exchange, 403, "{\"detail\":{\"code\":\"client_token_uuid_mismatch\",\"message\":\"该令牌属于其他正版账号\"}}");
            return false;
        }
        return true;
    }

    @BeforeEach
    void startServers() throws IOException {
        external = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        external.createContext("/external/model.ysm", exchange -> {
            externalAuthorization.set(exchange.getRequestHeaders().getFirst("Authorization"));
            externalUuidHeader.set(exchange.getRequestHeaders().getFirst("X-Minecraft-UUID"));
            respond(exchange, 200, "application/octet-stream", DOWNLOAD_BYTES);
        });
        external.start();
        externalBaseUrl = "http://127.0.0.1:" + external.getAddress().getPort();

        platform = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        platform.createContext("/api/client/me", exchange -> {
            if (!authorized(exchange)) {
                return;
            }
            if (!"GET".equals(exchange.getRequestMethod())) {
                json(exchange, 405, "{\"detail\":\"Method Not Allowed\"}");
                return;
            }
            json(exchange, 200, sessionJson());
        });
        platform.createContext("/api/client/models/mine", exchange -> {
            if (!authorized(exchange)) {
                return;
            }
            json(exchange, 200, "["
                    + "{\"id\":1,\"name\":\"Model A\",\"version\":\"v1\",\"source_type\":\"upload\","
                    + "\"file_size\":24,\"sha256_hash\":\"" + HASH_A + "\","
                    + "\"download_url\":\"" + baseUrl() + "/api/client/models/1/download\","
                    + "\"updated_at\":\"2026-12-29T00:00:00Z\"},"
                    + "{\"id\":2,\"name\":\"Model B\",\"version\":\"v2\",\"source_type\":\"url\","
                    + "\"file_size\":" + DOWNLOAD_BYTES.length + ",\"sha256_hash\":\"" + HASH_B + "\","
                    + "\"download_url\":\"" + baseUrl() + "/api/client/models/2/download\","
                    + "\"updated_at\":\"2026-12-29T00:00:00Z\"}]");
        });
        platform.createContext("/api/client/models/1/download", exchange -> {
            platformDownloadAuthorization.set(exchange.getRequestHeaders().getFirst("Authorization"));
            platformDownloadUuidHeader.set(exchange.getRequestHeaders().getFirst("X-Minecraft-UUID"));
            if (!authorized(exchange)) {
                return;
            }
            respond(exchange, 200, "application/octet-stream", DOWNLOAD_BYTES);
        });
        platform.createContext("/api/client/models/2/download", exchange -> {
            platformDownloadAuthorization.set(exchange.getRequestHeaders().getFirst("Authorization"));
            platformDownloadUuidHeader.set(exchange.getRequestHeaders().getFirst("X-Minecraft-UUID"));
            if (!authorized(exchange)) {
                return;
            }
            exchange.getResponseHeaders().set("Location", externalBaseUrl + "/external/model.ysm");
            exchange.sendResponseHeaders(307, -1);
            exchange.close();
        });
        platform.createContext("/api/client/models/3/download", exchange ->
                json(exchange, 403, "{\"detail\":{\"code\":\"not_authorized\",\"message\":\"未获授权下载该模型\"}}"));
        platform.createContext("/api/client/models/4/download", exchange ->
                json(exchange, 401, "{\"detail\":{\"code\":\"client_token_invalid\",\"message\":\"客户端令牌无效或已撤销\"}}"));
        platform.start();
        baseUrl = "http://127.0.0.1:" + platform.getAddress().getPort();
    }

    @AfterEach
    void stopServers() {
        if (platform != null) {
            platform.stop(0);
        }
        if (external != null) {
            external.stop(0);
        }
        externalAuthorization.set(null);
        externalUuidHeader.set(null);
        platformDownloadAuthorization.set(null);
        platformDownloadUuidHeader.set(null);
    }

    private PlatformApiClient client() {
        return new PlatformApiClient(baseUrl, Duration.ofSeconds(5));
    }

    @Test
    void clientTokenValidationRejectsWebJwtLocallyAndAcceptsClientTokens() throws Exception {
        assertEquals(TOKEN, PlatformApiClient.cleanClientToken("  " + TOKEN + " "));
        assertEquals(TOKEN, PlatformApiClient.cleanClientToken("Bearer " + TOKEN));

        PlatformApiException webJwt = assertThrows(PlatformApiException.class,
                () -> PlatformApiClient.cleanClientToken("eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIyIn0.signature"));
        assertEquals("not_client_token", webJwt.errorCode());
        assertTrue(webJwt.getMessage().contains("客户端令牌"), webJwt.getMessage());
        assertTrue(webJwt.getMessage().contains("网页"), webJwt.getMessage());

        PlatformApiException empty = assertThrows(PlatformApiException.class,
                () -> PlatformApiClient.cleanClientToken("   "));
        assertEquals("empty_token", empty.errorCode());
        assertThrows(PlatformApiException.class, () -> PlatformApiClient.cleanClientToken("ysm_client_"));
    }

    @Test
    void clientMeSendsTokenAndGameUuidAndParsesIdentity() throws Exception {
        PlatformApiClient.ClientIdentity identity = client().clientMe("  " + TOKEN + " ", UUID);
        assertEquals(2L, identity.account().id());
        assertEquals("Player One", identity.account().displayName());
        assertEquals(UUID, identity.account().minecraftUuid());
        assertTrue(identity.account().minecraftVerified());
        assertEquals("player", identity.account().role());
        assertEquals(5L, identity.tokenId());
        assertEquals("Test PC", identity.tokenLabel());
        assertEquals("ysm_client_good", identity.tokenPrefix());
    }

    @Test
    void uuidMismatchIsRejectedWithExactMessage() {
        PlatformApiException mismatch = assertThrows(PlatformApiException.class,
                () -> client().clientMe(TOKEN, OTHER_UUID));
        assertEquals(403, mismatch.statusCode());
        assertEquals("client_token_uuid_mismatch", mismatch.errorCode());
        assertEquals("该令牌属于其他正版账号", mismatch.getMessage());
        // clientMine / clientDownload 同样被后端拒绝
        PlatformApiException mineMismatch = assertThrows(PlatformApiException.class,
                () -> client().clientMine(TOKEN, OTHER_UUID));
        assertEquals("client_token_uuid_mismatch", mineMismatch.errorCode());
        PlatformApiException downloadMismatch = assertThrows(PlatformApiException.class,
                () -> client().clientDownload(TOKEN, OTHER_UUID, 1));
        assertEquals("client_token_uuid_mismatch", downloadMismatch.errorCode());
    }

    @Test
    void revokedOrUnknownClientTokenSurfaces401WithGuidance() {
        PlatformApiException revoked = assertThrows(PlatformApiException.class,
                () -> client().clientMe("ysm_client_revoked", UUID));
        assertEquals(401, revoked.statusCode());
        assertEquals("client_token_invalid", revoked.errorCode());
        assertTrue(revoked.getMessage().contains("已被撤销"), revoked.getMessage());
        assertTrue(revoked.getMessage().contains("网页「账号管理 → 客户端令牌」"), revoked.getMessage());
        assertTrue(revoked.getMessage().contains("/ysmplatform login"), revoked.getMessage());

        PlatformApiException mine = assertThrows(PlatformApiException.class,
                () -> client().clientMine("ysm_client_revoked", UUID));
        assertEquals(401, mine.statusCode());
        assertEquals("client_token_invalid", mine.errorCode());
    }

    @Test
    void mineParsesContractFields() throws Exception {
        List<RemoteModel> models = client().clientMine(TOKEN, UUID);
        assertEquals(2, models.size());
        RemoteModel first = models.get(0);
        assertEquals(1L, first.id());
        assertEquals("Model A", first.name());
        assertEquals("upload", first.sourceType());
        assertEquals(baseUrl + "/api/client/models/1/download", first.downloadUrl());
        assertEquals(HASH_A, first.sha256Hash());
        assertEquals(24L, first.fileSize());
        RemoteModel second = models.get(1);
        assertEquals("url", second.sourceType());
        assertEquals(baseUrl + "/api/client/models/2/download", second.downloadUrl());
        assertEquals(HASH_B, second.sha256Hash());
        assertEquals(DOWNLOAD_BYTES.length, second.fileSize());
    }

    @Test
    void downloadCarriesBearerTokenAndGameUuid() throws Exception {
        try (PlatformApiClient.DownloadStream stream = client().clientDownload(TOKEN, UUID, 1)) {
            assertArrayEquals(DOWNLOAD_BYTES, stream.body().readAllBytes());
            assertEquals(DOWNLOAD_BYTES.length, stream.contentLength());
            assertTrue(stream.finalUri().toString().endsWith("/api/client/models/1/download"));
        }
        assertEquals("Bearer " + TOKEN, platformDownloadAuthorization.get());
        assertEquals(UUID, platformDownloadUuidHeader.get());
    }

    @Test
    void redirectToExternalHostDropsBothTokenAndUuidHeader() throws Exception {
        try (PlatformApiClient.DownloadStream stream = client().clientDownload(TOKEN, UUID, 2)) {
            assertArrayEquals(DOWNLOAD_BYTES, stream.body().readAllBytes());
            assertTrue(stream.finalUri().toString().startsWith(externalBaseUrl + "/external/"));
        }
        assertEquals("Bearer " + TOKEN, platformDownloadAuthorization.get(), "平台下载端点应收到客户端令牌");
        assertEquals(UUID, platformDownloadUuidHeader.get(), "平台下载端点应收到 X-Minecraft-UUID");
        assertNull(externalAuthorization.get(), "第三方外链绝不能收到客户端令牌");
        assertNull(externalUuidHeader.get(), "第三方外链绝不能收到 X-Minecraft-UUID");
    }

    @Test
    void downloadErrorBodiesAreMappedToStableCodes() {
        PlatformApiException forbidden = assertThrows(PlatformApiException.class,
                () -> client().clientDownload(TOKEN, UUID, 3));
        assertEquals(403, forbidden.statusCode());
        assertEquals("not_authorized", forbidden.errorCode());
        assertEquals("未获授权下载该模型", forbidden.getMessage());

        PlatformApiException invalid = assertThrows(PlatformApiException.class,
                () -> client().clientDownload(TOKEN, UUID, 4));
        assertEquals(401, invalid.statusCode());
        assertEquals("client_token_invalid", invalid.errorCode());
        assertTrue(invalid.getMessage().contains("已被撤销"), invalid.getMessage());
    }

    @Test
    void invalidUuidArgumentFailsBeforeNetwork() {
        PlatformApiException error = assertThrows(PlatformApiException.class,
                () -> client().clientMe(TOKEN, "not-a-uuid"));
        assertEquals("minecraft_uuid_invalid", error.errorCode());
        assertTrue(error.getMessage().contains("正版 UUID"), error.getMessage());
    }

    @Test
    void unreachablePlatformBecomesReadableNetworkError() throws Exception {
        int deadPort;
        try (java.net.ServerSocket socket = new java.net.ServerSocket(0)) {
            deadPort = socket.getLocalPort();
        }
        PlatformApiClient dead = new PlatformApiClient("http://127.0.0.1:" + deadPort, Duration.ofSeconds(2));
        PlatformApiException error = assertThrows(PlatformApiException.class,
                () -> dead.clientMe(TOKEN, UUID));
        assertEquals(0, error.statusCode());
        assertEquals("network_error", error.errorCode());
        assertTrue(error.getMessage().contains("无法连接平台"), error.getMessage());
    }
}
