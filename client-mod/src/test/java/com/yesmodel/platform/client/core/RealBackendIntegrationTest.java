package com.yesmodel.platform.client.core;

import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import org.junit.jupiter.api.Assumptions;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.stream.Stream;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * 真实后端端到端验收（默认跳过）：对一个运行中的、DEV_TEST_LOGIN_ENABLED=true 的平台后端执行
 * 独立客户端令牌全链路：
 * 网页 dev-login（仅测试脚手架用来扮演网页用户）→ 作者上传 / 授权 → 玩家在网页生成客户端令牌 →
 * 客户端 me/mine（Bearer 客户端令牌 + X-Minecraft-UUID）→ 下载安装校验 → unchanged →
 * 作者更新替换 → 重新生成令牌（旧令牌失效）→ 撤销令牌后本地旧模型保留 → 新令牌继续同步 →
 * 授权撤销后清理平台管理目录、玩家自有文件仍在。
 *
 * <p>运行方式：{@code gradlew test "-Dysm.platform.integration.url=http://127.0.0.1:8765"}。
 * 请使用一次性临时数据库启动后端，避免测试数据写入正式库。</p>
 */
class RealBackendIntegrationTest {
    private static final String PLAYER_UUID = "11111111-1111-4111-8111-111111111111";
    private static final String AUTHOR_UUID = "22222222-2222-4222-8222-222222222222";
    private static final long MAX = 64L * 1024 * 1024;

    @TempDir
    Path tempDir;

    private final HttpClient http = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(5)).build();

    private static String multipart(String boundary, List<String[]> fields, byte[] file) throws IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        for (String[] field : fields) {
            out.write(("--" + boundary + "\r\n").getBytes(StandardCharsets.UTF_8));
            out.write(("Content-Disposition: form-data; name=\"" + field[0] + "\"\r\n\r\n").getBytes(StandardCharsets.UTF_8));
            out.write(field[1].getBytes(StandardCharsets.UTF_8));
            out.write("\r\n".getBytes(StandardCharsets.UTF_8));
        }
        if (file != null) {
            out.write(("--" + boundary + "\r\n").getBytes(StandardCharsets.UTF_8));
            out.write("Content-Disposition: form-data; name=\"file\"; filename=\"model.ysm\"\r\n".getBytes(StandardCharsets.UTF_8));
            out.write("Content-Type: application/octet-stream\r\n\r\n".getBytes(StandardCharsets.UTF_8));
            out.write(file);
            out.write("\r\n".getBytes(StandardCharsets.UTF_8));
        }
        out.write(("--" + boundary + "--\r\n").getBytes(StandardCharsets.UTF_8));
        return new String(out.toByteArray(), StandardCharsets.ISO_8859_1);
    }

    private HttpResponse<String> multipartPost(String url, String webJwt, List<String[]> fields, byte[] file)
            throws Exception {
        String boundary = "----YsmTest" + UUID.randomUUID().toString().replace("-", "");
        String body = multipart(boundary, fields, file);
        HttpRequest request = HttpRequest.newBuilder(URI.create(url))
                .timeout(Duration.ofSeconds(30))
                .header("Authorization", "Bearer " + webJwt)
                .header("Content-Type", "multipart/form-data; boundary=" + boundary)
                .POST(HttpRequest.BodyPublishers.ofString(body, StandardCharsets.ISO_8859_1))
                .build();
        return http.send(request, HttpResponse.BodyHandlers.ofString(StandardCharsets.UTF_8));
    }

    private HttpResponse<String> json(String method, String url, String bearerToken, String jsonBody) throws Exception {
        HttpRequest.Builder builder = HttpRequest.newBuilder(URI.create(url))
                .timeout(Duration.ofSeconds(30))
                .header("Accept", "application/json");
        if (bearerToken != null) {
            builder.header("Authorization", "Bearer " + bearerToken);
        }
        if (jsonBody != null) {
            builder.header("Content-Type", "application/json");
            builder.method(method, HttpRequest.BodyPublishers.ofString(jsonBody, StandardCharsets.UTF_8));
        } else {
            builder.method(method, HttpRequest.BodyPublishers.noBody());
        }
        return http.send(builder.build(), HttpResponse.BodyHandlers.ofString(StandardCharsets.UTF_8));
    }

    private HttpResponse<String> get(String url, String bearerToken) throws Exception {
        HttpRequest.Builder builder = HttpRequest.newBuilder(URI.create(url)).timeout(Duration.ofSeconds(30)).GET();
        if (bearerToken != null) {
            builder.header("Authorization", "Bearer " + bearerToken);
        }
        return http.send(builder.build(), HttpResponse.BodyHandlers.ofString(StandardCharsets.UTF_8));
    }

    private static String okBody(HttpResponse<String> response, String what) {
        assertTrue(response.statusCode() >= 200 && response.statusCode() < 300,
                what + " 应成功，实际 HTTP " + response.statusCode() + "：" + response.body());
        return response.body();
    }

    private static List<Path> ysmFiles(Path dir) throws IOException {
        if (!Files.isDirectory(dir)) {
            return List.of();
        }
        try (Stream<Path> files = Files.list(dir)) {
            return files.filter(Files::isRegularFile).filter(p -> p.getFileName().toString().endsWith(".ysm")).sorted()
                    .toList();
        }
    }

    /** 网页端测试登录（模拟网页控制台；脚手架只拿它签发客户端令牌 / 上传模型，不交给客户端）。 */
    private String webDevLogin(String base, String account) throws Exception {
        HttpResponse<String> response = json("POST", base + "/api/auth/dev-login", null,
                "{\"account\":\"" + account + "\"}");
        JsonObject obj = JsonParser.parseString(okBody(response, "dev-login " + account)).getAsJsonObject();
        return obj.get("access_token").getAsString();
    }

    private JsonObject issueClientToken(String base, String webJwt, String label) throws Exception {
        HttpResponse<String> response = json("POST", base + "/api/auth/client-tokens", webJwt,
                "{\"label\":\"" + label + "\"}");
        return JsonParser.parseString(okBody(response, "生成客户端令牌")).getAsJsonObject();
    }

    private static ModelSynchronizer.SyncOutcome runClientSync(PlatformApiClient api, String clientToken,
                                                                Path managedDir, PlayerState state,
                                                                PlayerStateStore store, AtomicInteger downloads)
            throws Exception {
        List<RemoteModel> mine = api.clientMine(clientToken, PLAYER_UUID);
        ModelSynchronizer.Downloader downloader = (model, tempFile, progress) -> {
            downloads.incrementAndGet();
            try (PlatformApiClient.DownloadStream stream = api.clientDownload(clientToken, PLAYER_UUID, model.id());
                 InputStream in = stream.body();
                 var out = Files.newOutputStream(tempFile)) {
                byte[] buffer = new byte[8192];
                int read;
                long total = 0;
                while ((read = in.read(buffer)) >= 0) {
                    out.write(buffer, 0, read);
                    total += read;
                    if (progress != null) {
                        progress.onProgress(total, model.fileSize());
                    }
                }
            }
        };
        return ModelSynchronizer.sync(managedDir, state, store, mine, downloader, null,
                System.currentTimeMillis(), MAX);
    }

    @Test
    void fullIndependentClientTokenFlowAgainstRealBackend() throws Exception {
        String base = System.getProperty("ysm.platform.integration.url", "").trim();
        Assumptions.assumeTrue(!base.isEmpty(),
                "未设置 -Dysm.platform.integration.url，跳过真实后端端到端验收");

        String authorJwt = webDevLogin(base, "author");
        String playerJwt = webDevLogin(base, "user");
        PlatformApiClient api = new PlatformApiClient(base, Duration.ofSeconds(20));

        byte[] v1 = TestYsmFiles.valid(4096, 201);
        byte[] v2 = TestYsmFiles.valid(6144, 202);
        String modelName = "E2E 模型 " + System.currentTimeMillis();

        // 作者上传两个私有模型：m1 授权给 TestPlayer；m2 不授权
        JsonObject created = JsonParser.parseString(okBody(multipartPost(base + "/api/models/upload", authorJwt,
                List.of(new String[] {"name", modelName}, new String[] {"is_public", "false"},
                        new String[] {"version", "v1"}), v1), "上传模型")).getAsJsonObject();
        long modelId = created.get("id").getAsLong();
        JsonObject other = JsonParser.parseString(okBody(multipartPost(base + "/api/models/upload", authorJwt,
                List.of(new String[] {"name", "E2E 未授权 " + System.currentTimeMillis()},
                        new String[] {"is_public", "false"}), v1), "上传未授权模型")).getAsJsonObject();
        long otherModelId = other.get("id").getAsLong();
        String fileName = SafeFiles.managedFileName(modelId, modelName);

        String grantBody = okBody(json("POST", base + "/api/models/" + modelId + "/authorizations",
                authorJwt, "{\"minecraft_uuid\":\"" + PLAYER_UUID + "\"}"), "授权");
        long authorizationId = JsonParser.parseString(grantBody).getAsJsonObject().get("id").getAsLong();

        // 玩家在网页生成独立客户端令牌：明文只在生成响应里出现一次
        JsonObject createdToken = issueClientToken(base, playerJwt, "E2E 客户端");
        String token1 = createdToken.get("token").getAsString();
        long tokenId1 = createdToken.get("id").getAsLong();
        assertTrue(token1.startsWith("ysm_client_"));
        assertEquals("E2E 客户端", createdToken.get("label").getAsString());
        assertEquals(PLAYER_UUID, createdToken.get("minecraft_uuid").getAsString());
        String listBody = okBody(get(base + "/api/auth/client-tokens", playerJwt), "令牌列表");
        assertFalse(listBody.contains(token1), "列表接口绝不能回传明文令牌");
        assertFalse(listBody.contains("token_hash"));
        assertTrue(listBody.contains(createdToken.get("prefix").getAsString()));

        // 客户端校验：令牌 + 当前游戏正版 UUID
        PlatformApiClient.ClientIdentity identity = api.clientMe(token1, PLAYER_UUID);
        assertEquals(PLAYER_UUID, identity.account().minecraftUuid());
        assertEquals(tokenId1, identity.tokenId());
        assertEquals("E2E 客户端", identity.tokenLabel());

        // UUID 不匹配 → 该令牌属于其他正版账号
        PlatformApiException mismatch = assertThrows(PlatformApiException.class,
                () -> api.clientMe(token1, AUTHOR_UUID));
        assertEquals(403, mismatch.statusCode());
        assertEquals("client_token_uuid_mismatch", mismatch.errorCode());
        assertEquals("该令牌属于其他正版账号", mismatch.getMessage());

        // 网页登录 JWT 不是客户端令牌（客户端本地即拒绝）
        PlatformApiException webJwtRejected = assertThrows(PlatformApiException.class,
                () -> api.clientMe(playerJwt, PLAYER_UUID));
        assertEquals("not_client_token", webJwtRejected.errorCode());

        // 客户端模型列表：只包含该 UUID 有效授权的模型；未授权模型不可见、外链 / 受控地址不泄露
        List<RemoteModel> mine = api.clientMine(token1, PLAYER_UUID);
        List<Long> mineIds = new ArrayList<>();
        for (RemoteModel m : mine) {
            mineIds.add(m.id());
        }
        assertTrue(mineIds.contains(modelId), "已授权模型应出现在列表中");
        assertFalse(mineIds.contains(otherModelId), "未授权模型绝不能出现在列表中");
        RemoteModel listed = mine.stream().filter(m -> m.id() == modelId).findFirst().orElseThrow();
        assertEquals(modelName, listed.name());
        assertEquals("upload", listed.sourceType());
        assertEquals(Sha256.ofBytes(v1), listed.sha256Hash());
        assertEquals(v1.length, listed.fileSize());
        assertEquals(base + "/api/client/models/" + modelId + "/download", listed.downloadUrl());

        // 未授权模型即使知道 ID 也不能下载
        PlatformApiException denied = assertThrows(PlatformApiException.class,
                () -> api.clientDownload(token1, PLAYER_UUID, otherModelId));
        assertEquals(403, denied.statusCode());
        assertEquals("未获授权下载该模型", denied.getMessage());

        // 游戏目录：YSM 2.x custom + 平台逐玩家目录 + 玩家自有文件
        Path gameDir = tempDir.resolve("game");
        Path customRoot = gameDir.resolve("config/yes_steve_model/custom");
        Files.createDirectories(customRoot);
        Path playerOwnFile = customRoot.resolve("player-own-model.ysm");
        Files.writeString(playerOwnFile, "this file belongs to the player");
        Path managedDir = customRoot.resolve("ysm-platform").resolve(PLAYER_UUID);
        PlayerStateStore store = new PlayerStateStore(gameDir.resolve("ysm-platform/players"));
        PlayerState state = new PlayerState(PLAYER_UUID);
        AtomicInteger downloads = new AtomicInteger();

        // 首次同步：下载 → 校验 → 落位
        ModelSynchronizer.SyncOutcome first = runClientSync(api, token1, managedDir, state, store, downloads);
        assertTrue(first.failed.isEmpty(), "first sync failed: " + first.failed.size());
        assertTrue(first.installed.stream().anyMatch(m -> m.id() == modelId));
        assertTrue(first.installed.stream().noneMatch(m -> m.id() == otherModelId));
        Path installed = managedDir.resolve(fileName);
        assertTrue(Files.isRegularFile(installed));
        assertArrayEquals(v1, Files.readAllBytes(installed));
        assertEquals(1, downloads.get());
        assertEquals(1, ysmFiles(managedDir).size());
        assertTrue(Files.exists(playerOwnFile));

        // 再次同步：unchanged，不重复下载
        ModelSynchronizer.SyncOutcome second = runClientSync(api, token1, managedDir, state, store, downloads);
        assertTrue(second.failed.isEmpty());
        assertTrue(second.unchanged.stream().anyMatch(m -> m.id() == modelId));
        assertEquals(1, downloads.get());

        // 作者更新文件 → 客户端替换且旧版本不保留
        okBody(multipartPost(base + "/api/models/" + modelId + "/file", authorJwt,
                List.of(new String[] {"name", modelName}, new String[] {"version", "v2"}), v2), "更新模型文件");
        ModelSynchronizer.SyncOutcome third = runClientSync(api, token1, managedDir, state, store, downloads);
        assertTrue(third.failed.isEmpty(), "update sync failed: " + third.failed.size());
        assertTrue(third.updated.stream().anyMatch(m -> m.id() == modelId));
        assertEquals(2, downloads.get());
        assertArrayEquals(v2, Files.readAllBytes(installed));
        assertEquals(1, ysmFiles(managedDir).size(), "本地只保留当前生效版本");
        assertFalse(Files.exists(managedDir.resolve(PlayerState.TMP_DIR)));

        // 重新生成客户端令牌：旧令牌立即失效，新令牌可用且沿用标签
        HttpResponse<String> regeneratedResp = json("POST",
                base + "/api/auth/client-tokens/" + tokenId1 + "/regenerate", playerJwt, null);
        JsonObject regenerated = JsonParser.parseString(okBody(regeneratedResp, "重新生成令牌")).getAsJsonObject();
        String token2 = regenerated.get("token").getAsString();
        long tokenId2 = regenerated.get("id").getAsLong();
        assertFalse(token2.equals(token1));
        assertEquals("E2E 客户端", regenerated.get("label").getAsString());
        PlatformApiException oldToken = assertThrows(PlatformApiException.class,
                () -> api.clientMine(token1, PLAYER_UUID));
        assertEquals(401, oldToken.statusCode());
        assertEquals("client_token_invalid", oldToken.errorCode());

        // 撤销客户端令牌：后续同步 / 下载立即失败；本地旧模型文件保持不变（不能被自动清零）
        HttpResponse<String> revokedResp = json("DELETE", base + "/api/auth/client-tokens/" + tokenId2,
                playerJwt, null);
        okBody(revokedResp, "撤销客户端令牌");
        PlatformApiException revokedMine = assertThrows(PlatformApiException.class,
                () -> api.clientMine(token2, PLAYER_UUID));
        assertEquals(401, revokedMine.statusCode());
        assertEquals("client_token_invalid", revokedMine.errorCode());
        assertTrue(Files.isRegularFile(installed), "令牌撤销后客户端必须保留本地已下载模型");
        assertArrayEquals(v2, Files.readAllBytes(installed));

        // 重新生成一个全新的令牌后继续同步：旧模型文件仍是当前版本（unchanged）
        JsonObject thirdToken = issueClientToken(base, playerJwt, "E2E 客户端 2");
        String token3 = thirdToken.get("token").getAsString();
        ModelSynchronizer.SyncOutcome afterRelogin = runClientSync(api, token3, managedDir, state, store, downloads);
        assertTrue(afterRelogin.failed.isEmpty());
        assertTrue(afterRelogin.unchanged.stream().anyMatch(m -> m.id() == modelId));
        assertEquals(2, downloads.get());
        assertArrayEquals(v2, Files.readAllBytes(installed));

        // 作者立即撤销授权 → 客户端同步：只清理平台管理目录中的该模型，玩家自己的文件仍在
        String revokeBody = "{\"confirm\":true,\"confirm_text\":\"" + modelId
                + "\",\"acknowledge_immediate\":true}";
        HttpResponse<String> revoke = json("DELETE", base + "/api/models/" + modelId + "/authorizations/"
                + authorizationId + "?mode=immediate", authorJwt, revokeBody);
        okBody(revoke, "撤销授权");

        ModelSynchronizer.SyncOutcome afterAuthRevoke = runClientSync(api, token3, managedDir, state, store, downloads);
        assertTrue(afterAuthRevoke.failed.isEmpty());
        assertTrue(afterAuthRevoke.removed.stream().anyMatch(r -> r.modelId == modelId));
        assertTrue(ysmFiles(managedDir).isEmpty(), "授权撤销后平台管理目录中不应再留有该模型");
        assertTrue(Files.exists(playerOwnFile), "撤销只清理平台管理目录，绝不碰玩家自己放的文件");
        assertEquals(2, downloads.get(), "撤销只做清理，不下载");
        assertTrue(store.load(PLAYER_UUID).installed.values().stream().noneMatch(m -> m.modelId == modelId));
    }
}
