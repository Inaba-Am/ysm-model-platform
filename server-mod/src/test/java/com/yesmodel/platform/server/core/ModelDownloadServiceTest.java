package com.yesmodel.platform.server.core;

import static com.yesmodel.platform.server.core.TestSupport.PLAYER;
import static com.yesmodel.platform.server.core.TestSupport.SECRET;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.yesmodel.platform.server.config.ServerSettings;
import com.yesmodel.platform.server.core.TestSupport.CapturingLog;
import com.yesmodel.platform.server.core.TestSupport.StubServer;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

class ModelDownloadServiceTest {
    @TempDir
    Path tempDir;

    private static ServerSettings settings(String baseUrl, int maxSizeMb, int timeoutSeconds) {
        return TestSupport.settings(
                ServerSettings.KEY_API_BASE_URL, baseUrl,
                ServerSettings.KEY_API_KEY, SECRET,
                ServerSettings.KEY_MAX_MODEL_SIZE_MB, maxSizeMb,
                ServerSettings.KEY_DOWNLOAD_TIMEOUT_SECONDS, timeoutSeconds);
    }

    @Test
    void downloadsPlatformUploadWithApiKeyVerifiesAndWritesOnlyTempFile() throws Exception {
        byte[] content = TestSupport.validYsmBytes("stage3b-upload-payload".getBytes(StandardCharsets.UTF_8));
        AuthorizedModel model = TestSupport.uploadArtifact(7L, "模型七", "1.2.3", content);
        AtomicReference<String> method = new AtomicReference<>();
        AtomicReference<String> path = new AtomicReference<>();
        AtomicReference<String> query = new AtomicReference<>();
        AtomicReference<String> key = new AtomicReference<>();
        AtomicReference<String> accept = new AtomicReference<>();
        try (CapturingLog log = new CapturingLog();
                StubServer server = new StubServer(exchange -> {
                    method.set(exchange.getRequestMethod());
                    path.set(exchange.getRequestURI().getPath());
                    query.set(exchange.getRequestURI().getRawQuery());
                    key.set(exchange.getRequestHeaders().getFirst("X-API-Key"));
                    accept.set(exchange.getRequestHeaders().getFirst("Accept"));
                    exchange.getResponseHeaders().set("Content-Type", "application/octet-stream");
                    exchange.sendResponseHeaders(200, content.length);
                    exchange.getResponseBody().write(content);
                    exchange.close();
                });
                ModelDownloadService service = new ModelDownloadService(log)) {
            Path target = tempDir.resolve("auth/ysm-platform/platform-7.ysm");
            Path temp = tempDir.resolve("auth/ysm-platform/.platform-7.ysm.test.part");
            DownloadOutcome outcome = service.download(model, target, temp, settings(server.baseUrl(), 10, 10))
                    .get(5, TimeUnit.SECONDS);
            assertTrue(outcome.success(), outcome.message());
            assertEquals(content.length, outcome.bytes());
            assertEquals("GET", method.get());
            assertEquals("/api/server/models/7/download", path.get());
            assertTrue(query.get().contains("player_uuid=" + PLAYER));
            assertEquals(SECRET, key.get(), "platform upload download carries X-API-Key only to configured backend");
            assertEquals("application/octet-stream", accept.get());
            assertTrue(Files.isRegularFile(temp));
            assertTrue(java.util.Arrays.equals(content, Files.readAllBytes(temp)));
            assertFalse(Files.exists(target), "downloader must not touch final target before main-thread atomic move");
            assertFalse(log.allText().contains(SECRET));
            assertTrue(log.allText().contains("模型下载并校验成功 modelId=7"));
        }
    }

    @Test
    void externalUrlDownloadNeverSendsApiKeyAndFollowsRedirect() throws Exception {
        byte[] content = TestSupport.validYsmBytes("external-ySM".getBytes(StandardCharsets.UTF_8));
        AuthorizedModel base = TestSupport.uploadArtifact(9L, "外链模型", "2.0", content);
        AtomicInteger calls = new AtomicInteger();
        AtomicReference<String> externalKeyHeader = new AtomicReference<>("unexpected");
        AtomicReference<String> baseUrl = new AtomicReference<>();
        try (CapturingLog log = new CapturingLog();
                StubServer server = new StubServer(exchange -> {
                    calls.incrementAndGet();
                    if (exchange.getRequestURI().getPath().endsWith("/redirect")) {
                        exchange.getResponseHeaders().set("Location", baseUrl.get() + "/file.ysm");
                        exchange.sendResponseHeaders(302, -1);
                        exchange.close();
                        return;
                    }
                    externalKeyHeader.set(exchange.getRequestHeaders().getFirst("X-API-Key"));
                    exchange.sendResponseHeaders(200, content.length);
                    exchange.getResponseBody().write(content);
                    exchange.close();
                });
                ModelDownloadService service = new ModelDownloadService(log)) {
            baseUrl.set(server.baseUrl());
            AuthorizedModel external = new AuthorizedModel(
                    9L, "外链模型", "2.0", "url", content.length, base.sha256Hash(),
                    server.baseUrl() + "/redirect", false);
            Path target = tempDir.resolve("auth/ysm-platform/platform-9.ysm");
            Path temp = tempDir.resolve("auth/ysm-platform/.platform-9.part");
            DownloadOutcome outcome = service.download(external, target, temp, settings("http://127.0.0.1:1", 10, 10))
                    .get(5, TimeUnit.SECONDS);
            assertTrue(outcome.success(), outcome.message());
            assertEquals(null, externalKeyHeader.get(), "external URL must never receive the platform API key");
            assertTrue(calls.get() >= 2, "redirect should be followed for external artifacts");
            assertTrue(Files.isRegularFile(temp));
            assertFalse(log.allText().contains(SECRET));
        }
    }

    @Test
    void rejectsWrongShaWrongHeaderWrongSizeAnd401WithoutTouchingOldTargetOrLeakingSecret() throws Exception {
        byte[] oldContent = TestSupport.validYsmBytes("old-model-version".getBytes(StandardCharsets.UTF_8));
        Path target = tempDir.resolve("auth/ysm-platform/platform-1.ysm");
        Files.createDirectories(target.getParent());
        Files.write(target, oldContent);
        byte[] good = TestSupport.validYsmBytes("new-model-version".getBytes(StandardCharsets.UTF_8));
        AuthorizedModel model = TestSupport.uploadArtifact(1L, "M", "new", good);
        byte[] wrongHashBody = java.util.Arrays.copyOf(good, good.length);
        wrongHashBody[wrongHashBody.length - 1] ^= 0x55; // same size + valid YSGP header, different SHA-256
        byte[] wrongHeaderBody = "NOT-A-REAL-YSM-FILE-BUT-CORRECT-HASH".getBytes(StandardCharsets.UTF_8);
        AuthorizedModel wrongHeaderModel = new AuthorizedModel(
                1L, "M", "new", "upload", wrongHeaderBody.length, TestSupport.sha256(wrongHeaderBody),
                "/api/server/models/1/download?player_uuid=" + PLAYER, true);
        try (CapturingLog log = new CapturingLog();
                StubServer server = new StubServer(exchange -> {
                    String path = exchange.getRequestURI().getPath();
                    if (path.contains("/models/1/")) {
                        exchange.sendResponseHeaders(200, wrongHashBody.length);
                        exchange.getResponseBody().write(wrongHashBody);
                    } else if (path.contains("/models/2/")) {
                        exchange.sendResponseHeaders(200, wrongHeaderBody.length);
                        exchange.getResponseBody().write(wrongHeaderBody);
                    } else if (path.contains("/models/3/")) {
                        exchange.sendResponseHeaders(200, good.length - 5);
                        exchange.getResponseBody().write(good, 0, good.length - 5);
                    } else if (path.contains("/models/4/")) {
                        exchange.sendResponseHeaders(200, good.length + 10);
                        exchange.getResponseBody().write(good);
                        exchange.getResponseBody().write(new byte[3]);
                    } else if (path.contains("/models/5/")) {
                        String body = "denied " + SECRET + " raw-backend-body";
                        byte[] bytes = body.getBytes(StandardCharsets.UTF_8);
                        exchange.sendResponseHeaders(401, bytes.length);
                        exchange.getResponseBody().write(bytes);
                    }
                    exchange.close();
                });
                ModelDownloadService service = new ModelDownloadService(log)) {
            ServerSettings settings = settings(server.baseUrl(), 10, 10);
            Path temp = tempDir.resolve("auth/ysm-platform/.platform-1.part");

            DownloadOutcome wrongSha = service.download(model, target, temp, settings).get(5, TimeUnit.SECONDS);
            assertFalse(wrongSha.success());
            assertTrue(wrongSha.message().contains("SHA-256"), wrongSha.message());
            assertFalse(Files.exists(temp));
            assertTrue(java.util.Arrays.equals(oldContent, Files.readAllBytes(target)));

            AuthorizedModel wrongHeader = new AuthorizedModel(
                    2L, "M", "new", "upload", wrongHeaderBody.length, wrongHeaderBodyModelHash(wrongHeaderBody),
                    "/api/server/models/2/download?player_uuid=" + PLAYER, true);
            DownloadOutcome badHeader = service.download(wrongHeader, target, temp, settings).get(5, TimeUnit.SECONDS);
            assertFalse(badHeader.success());
            assertTrue(badHeader.message().contains("YSGP") || badHeader.message().contains("YSM"), badHeader.message());
            assertFalse(Files.exists(temp));
            assertTrue(java.util.Arrays.equals(oldContent, Files.readAllBytes(target)));

            AuthorizedModel truncatedModel = new AuthorizedModel(
                    3L, "M", "new", "upload", good.length, TestSupport.sha256(good),
                    "/api/server/models/3/download?player_uuid=" + PLAYER, true);
            DownloadOutcome truncated = service.download(truncatedModel, target, temp, settings).get(5, TimeUnit.SECONDS);
            assertFalse(truncated.success());
            assertTrue(truncated.message().contains("大小") || truncated.message().contains("不一致"), truncated.message());
            assertFalse(Files.exists(temp));
            assertTrue(java.util.Arrays.equals(oldContent, Files.readAllBytes(target)));

            AuthorizedModel unauthorizedModel = new AuthorizedModel(
                    5L, "M", "new", "upload", good.length, TestSupport.sha256(good),
                    "/api/server/models/5/download?player_uuid=" + PLAYER, true);
            DownloadOutcome unauthorized = service.download(unauthorizedModel, target, temp, settings).get(5, TimeUnit.SECONDS);
            assertFalse(unauthorized.success());
            assertTrue(unauthorized.message().contains("401"), unauthorized.message());
            assertFalse(Files.exists(temp));
            assertTrue(java.util.Arrays.equals(oldContent, Files.readAllBytes(target)));
            assertFalse(log.allText().contains(SECRET));
            assertFalse(log.allText().contains("raw-backend-body"));
            assertFalse(unauthorized.toString().contains(SECRET));
        }
    }

    private static String wrongHeaderBodyModelHash(byte[] bytes) {
        return TestSupport.sha256(bytes);
    }

    @Test
    void rejectsOversizedMetadataWithoutStartingHttpRequest() throws Exception {
        try (CapturingLog log = new CapturingLog();
                StubServer server = new StubServer(exchange -> {
                    exchange.sendResponseHeaders(500, -1);
                    exchange.close();
                });
                ModelDownloadService service = new ModelDownloadService(log)) {
            byte[] content = TestSupport.validYsmBytes("too-big".getBytes(StandardCharsets.UTF_8));
            AuthorizedModel model = TestSupport.uploadArtifact(1L, "M", "1", content);
            ServerSettings tinyMax = TestSupport.settings(
                    ServerSettings.KEY_API_BASE_URL, server.baseUrl(),
                    ServerSettings.KEY_API_KEY, SECRET,
                    ServerSettings.KEY_MAX_MODEL_SIZE_MB, 1);
            AuthorizedModel tooLarge = new AuthorizedModel(
                    1L, "M", "1", "upload", 2L * 1024 * 1024, model.sha256Hash(), model.downloadUrl(), true);
            Path target = tempDir.resolve("auth/ysm-platform/platform-1.ysm");
            Path temp = tempDir.resolve("auth/ysm-platform/.part");
            DownloadOutcome outcome = service.download(tooLarge, target, temp, tinyMax).get(5, TimeUnit.SECONDS);
            assertFalse(outcome.success());
            assertTrue(outcome.message().contains("max_model_size_mb"), outcome.message());
            assertFalse(Files.exists(temp));
            assertFalse(Files.exists(target));
            assertFalse(log.allText().contains(SECRET));
        }
    }
}
