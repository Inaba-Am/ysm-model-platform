package com.yesmodel.platform.server.core;

import static com.yesmodel.platform.server.core.TestSupport.PLAYER;
import static com.yesmodel.platform.server.core.TestSupport.PLAYER2;
import static com.yesmodel.platform.server.core.TestSupport.SECRET;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertSame;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.yesmodel.platform.server.config.ServerSettings;
import com.yesmodel.platform.server.core.TestSupport.CapturingLog;
import com.yesmodel.platform.server.core.TestSupport.MutableClock;
import com.yesmodel.platform.server.core.TestSupport.StubServer;
import java.io.IOException;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;
import java.util.function.Function;
import org.junit.jupiter.api.Test;

class LookupServiceTest {
    private static ServerSettings settings(
            String baseUrl, String key, int timeout, int cacheSeconds, int failureCacheSeconds, int maxConcurrent, int maxQueued) {
        return TestSupport.settings(
                ServerSettings.KEY_API_BASE_URL, baseUrl,
                ServerSettings.KEY_API_KEY, key,
                ServerSettings.KEY_LOOKUP_TIMEOUT_SECONDS, timeout,
                ServerSettings.KEY_CACHE_SECONDS, cacheSeconds,
                ServerSettings.KEY_FAILURE_CACHE_SECONDS, failureCacheSeconds,
                ServerSettings.KEY_MAX_CONCURRENT_REQUESTS, maxConcurrent,
                ServerSettings.KEY_MAX_QUEUED_REQUESTS, maxQueued);
    }

    private static ServerSettings defaults(String baseUrl) {
        return settings(baseUrl, SECRET, 2, 60, 0, 2, 32);
    }

    @Test
    void successfulLookupSendsGetWithApiKeyAndParsesModels() throws Exception {
        AtomicReference<String> method = new AtomicReference<>();
        AtomicReference<String> rawPath = new AtomicReference<>();
        AtomicReference<String> rawQuery = new AtomicReference<>();
        AtomicReference<String> keyHeader = new AtomicReference<>();
        AtomicReference<String> userAgent = new AtomicReference<>();
        AtomicReference<String> accept = new AtomicReference<>();
        try (CapturingLog log = new CapturingLog();
                StubServer server = new StubServer(exchange -> {
                    method.set(exchange.getRequestMethod());
                    rawPath.set(exchange.getRequestURI().getRawPath());
                    rawQuery.set(exchange.getRequestURI().getRawQuery());
                    keyHeader.set(exchange.getRequestHeaders().getFirst("X-API-Key"));
                    userAgent.set(exchange.getRequestHeaders().getFirst("User-Agent"));
                    accept.set(exchange.getRequestHeaders().getFirst("Accept"));
                    TestSupport.respondJson(exchange, 200, TestSupport.jsonFor(
                            PLAYER.toString(),
                            "{\"id\":7,\"name\":\"星穹列车\",\"version\":\"ignored\"}",
                            "{\"id\":8,\"name\":\"旧后端模型\"}"));
                });
                LookupService service = new LookupService(defaults(server.baseUrl()), log)) {
            LookupResult result = service.lookup(PLAYER, false).get(5, TimeUnit.SECONDS);
            assertTrue(result.isSuccess());
            assertEquals(200, result.httpStatus());
            assertEquals(
                    List.of(
                            new AuthorizedModel(7L, "星穹列车", "ignored", "", 0L, "", "", false),
                            new AuthorizedModel(8L, "旧后端模型")),
                    result.models());
            assertEquals("GET", method.get());
            assertEquals("/api/server/lookup/" + PLAYER, rawPath.get());
            assertEquals(null, rawQuery.get(), "Phase 3B calls the dedicated server lookup endpoint");
            assertEquals(SECRET, keyHeader.get());
            assertTrue(userAgent.get().startsWith("ysm-platform-server-mod/"));
            assertEquals("application/json", accept.get());
            LookupStats stats = service.stats();
            assertEquals(1, stats.requests());
            assertEquals(1, stats.successes());
            assertEquals(0, stats.failures());
            assertEquals(1, service.cachedEntries());
            assertFalse(log.allText().contains(SECRET));
            assertTrue(log.allText().contains("授权查询成功"));
        }
    }

    @Test
    void unauthorizedAndServerErrorsDegradeWithoutLeakingKeyOrBody() throws Exception {
        AtomicInteger calls = new AtomicInteger();
        try (CapturingLog log = new CapturingLog();
                StubServer server = new StubServer(exchange -> {
                    int call = calls.incrementAndGet();
                    if (call == 1) {
                        TestSupport.respondJson(exchange, 401, "{\"detail\":\"无效或已禁用的 API Key " + SECRET + "\"}");
                    } else {
                        TestSupport.respondJson(exchange, 500, "internal error " + SECRET);
                    }
                });
                LookupService service = new LookupService(defaults(server.baseUrl()), log)) {
            LookupResult unauthorized = service.lookup(PLAYER, false).get(5, TimeUnit.SECONDS);
            assertEquals(LookupResult.Status.UNAUTHORIZED, unauthorized.status());
            assertEquals(401, unauthorized.httpStatus());
            assertTrue(unauthorized.models().isEmpty());
            assertTrue(unauthorized.message().contains("401"));
            assertFalse(unauthorized.message().contains(SECRET));
            assertFalse(unauthorized.toString().contains(SECRET));

            LookupResult httpError = service.lookup(PLAYER2, false).get(5, TimeUnit.SECONDS);
            assertEquals(LookupResult.Status.HTTP_ERROR, httpError.status());
            assertEquals(500, httpError.httpStatus());
            assertTrue(httpError.message().contains("HTTP 500"));
            assertFalse(httpError.message().contains(SECRET));

            assertEquals(2, service.stats().requests());
            assertEquals(2, service.stats().failures());
            assertEquals(2, log.warningCount());
            assertTrue(log.allText().contains("授权查询失败"));
            assertTrue(log.allText().contains("已降级"));
            assertFalse(log.allText().contains(SECRET));
            assertFalse(log.allText().contains("无效或已禁用的 API Key"));
        }
    }

    @Test
    void timeoutReturnsFailureAfterConfiguredTimeoutAndLookupDoesNotBlockCaller() throws Exception {
        CountDownLatch started = new CountDownLatch(1);
        try (CapturingLog log = new CapturingLog();
                StubServer server = new StubServer(exchange -> {
                    started.countDown();
                    try {
                        Thread.sleep(1800);
                    } catch (InterruptedException ex) {
                        Thread.currentThread().interrupt();
                        exchange.close();
                        return;
                    }
                    try {
                        TestSupport.respondJson(exchange, 200, TestSupport.jsonFor(PLAYER.toString()));
                    } catch (IOException ignored) {
                        exchange.close();
                    }
                });
                LookupService service = new LookupService(
                        settings(server.baseUrl(), SECRET, 1, 60, 0, 2, 32), log)) {
            long begin = System.nanoTime();
            CompletableFuture<LookupResult> future = service.lookup(PLAYER, false);
            long returnMillis = TimeUnit.NANOSECONDS.toMillis(System.nanoTime() - begin);
            assertTrue(returnMillis < 800, "lookup must return immediately, took " + returnMillis + " ms");
            assertTrue(started.await(2, TimeUnit.SECONDS));
            assertFalse(future.isDone());
            LookupResult result = future.get(5, TimeUnit.SECONDS);
            long totalMillis = TimeUnit.NANOSECONDS.toMillis(System.nanoTime() - begin);
            assertEquals(LookupResult.Status.TIMEOUT, result.status());
            assertTrue(result.models().isEmpty());
            assertTrue(result.message().contains("超时"));
            assertTrue(totalMillis >= 900, "should wait roughly configured timeout, was " + totalMillis);
            assertEquals(1, service.stats().failures());
            assertTrue(log.allText().contains("后端响应超时"));
            assertFalse(log.allText().contains(SECRET));
        }
    }

    @Test
    void unreachableBackendReturnsUnreachableFailure() throws Exception {
        int closedPort;
        try (ServerSocket socket = new ServerSocket(0, 1, InetAddress.getByName("127.0.0.1"))) {
            closedPort = socket.getLocalPort();
        }
        try (CapturingLog log = new CapturingLog();
                LookupService service = new LookupService(defaults("http://127.0.0.1:" + closedPort), log)) {
            LookupResult result = service.lookup(PLAYER, false).get(5, TimeUnit.SECONDS);
            assertEquals(LookupResult.Status.UNREACHABLE, result.status());
            assertTrue(result.message().contains("无法连接后端"));
            assertEquals(1, service.stats().failures());
            assertTrue(log.allText().contains("无法连接后端"));
            assertFalse(log.allText().contains(SECRET));
        }
    }

    @Test
    void malformedOrMismatchedResponsesAreRejectedSafely() throws Exception {
        AtomicReference<Function<String, String>> bodyFactory = new AtomicReference<>();
        try (CapturingLog log = new CapturingLog();
                StubServer server = new StubServer(exchange -> {
                    String uuid = TestSupport.requestedUuid(exchange);
                    TestSupport.respondJson(exchange, 200, bodyFactory.get().apply(uuid));
                });
                LookupService service = new LookupService(defaults(server.baseUrl()), log)) {
            List<Function<String, String>> invalidBodies = new ArrayList<>();
            invalidBodies.add(uuid -> "not json");
            invalidBodies.add(uuid -> "[]");
            invalidBodies.add(uuid -> "{}");
            invalidBodies.add(uuid -> TestSupport.jsonFor(PLAYER2.toString(), "{\"id\":1,\"name\":\"wrong uuid\"}"));
            invalidBodies.add(uuid -> "{\"uuid\":\"" + uuid + "\",\"models\":{}}");
            invalidBodies.add(uuid -> "{\"uuid\":\"" + uuid + "\",\"models\":[{\"id\":1,\"name\":\"A\"}");
            invalidBodies.add(uuid -> TestSupport.jsonFor(uuid, "{\"id\":\"1\",\"name\":\"A\"}"));
            invalidBodies.add(uuid -> TestSupport.jsonFor(uuid, "{\"id\":0,\"name\":\"A\"}"));
            invalidBodies.add(uuid -> TestSupport.jsonFor(uuid, "{\"id\":1,\"name\":\"\"}"));
            invalidBodies.add(uuid -> TestSupport.jsonFor(uuid, "null"));
            for (Function<String, String> factory : invalidBodies) {
                bodyFactory.set(factory);
                UUID uuid = UUID.randomUUID();
                LookupResult result = service.lookup(uuid, false).get(5, TimeUnit.SECONDS);
                assertEquals(LookupResult.Status.INVALID_RESPONSE, result.status(), factory.apply(uuid.toString()));
                assertFalse(result.isSuccess());
                assertTrue(result.models().isEmpty());
                assertFalse(result.message().contains(SECRET));
            }
            assertEquals(invalidBodies.size(), service.stats().failures());
            assertEquals(0, service.stats().successes());
            assertFalse(log.allText().contains(SECRET));
            assertFalse(log.allText().contains("not json"));
        }
    }

    @Test
    void successCacheHonorsTtlForceRefreshAndProbeIsNeverCached() throws Exception {
        MutableClock clock = new MutableClock();
        AtomicInteger requests = new AtomicInteger();
        UUID nil = new UUID(0L, 0L);
        try (CapturingLog log = new CapturingLog();
                StubServer server = new StubServer(exchange -> {
                    int call = requests.incrementAndGet();
                    String uuid = TestSupport.requestedUuid(exchange);
                    if (uuid.equals(nil.toString())) {
                        TestSupport.respondJson(exchange, 200, TestSupport.jsonFor(uuid));
                    } else {
                        TestSupport.respondJson(exchange, 200, TestSupport.jsonFor(uuid, "{\"id\":" + call + ",\"name\":\"M" + call + "\"}"));
                    }
                });
                LookupService service = new LookupService(defaults(server.baseUrl()), log, clock)) {
            LookupResult first = service.lookup(PLAYER, false).get(5, TimeUnit.SECONDS);
            assertEquals("M1", first.models().get(0).name());
            assertEquals(1, requests.get());

            LookupResult second = service.lookup(PLAYER, false).get(5, TimeUnit.SECONDS);
            assertSame(first, second);
            assertEquals(1, requests.get());
            assertEquals(1, service.stats().cacheHits());
            assertEquals(1, service.stats().requests());

            clock.advance(59_999L);
            assertSame(first, service.lookup(PLAYER, false).get(5, TimeUnit.SECONDS));
            assertEquals(1, requests.get());
            assertEquals(2, service.stats().cacheHits());

            clock.advance(2L);
            LookupResult afterTtl = service.lookup(PLAYER, false).get(5, TimeUnit.SECONDS);
            assertEquals("M2", afterTtl.models().get(0).name());
            assertEquals(2, requests.get());
            assertEquals(2, service.stats().requests());
            assertEquals(2, service.stats().successes());
            assertEquals(2, service.stats().cacheHits());

            LookupResult forced = service.lookup(PLAYER, true).get(5, TimeUnit.SECONDS);
            assertEquals("M3", forced.models().get(0).name());
            assertEquals(3, requests.get());

            assertTrue(service.probe().get(5, TimeUnit.SECONDS).isSuccess());
            assertTrue(service.probe().get(5, TimeUnit.SECONDS).isSuccess());
            assertEquals(5, requests.get());
            assertEquals(1, service.cachedEntries());
            assertEquals(5, service.stats().requests());
            assertEquals(5, service.stats().successes());
            assertFalse(log.allText().contains(SECRET));
        }
    }

    @Test
    void failureCacheReducesRequestsAndRepeatedLogs() throws Exception {
        MutableClock clock = new MutableClock();
        AtomicInteger requests = new AtomicInteger();
        try (CapturingLog log = new CapturingLog();
                StubServer server = new StubServer(exchange -> {
                    requests.incrementAndGet();
                    TestSupport.respondJson(exchange, 503, "unavailable");
                });
                LookupService service = new LookupService(
                        settings(server.baseUrl(), SECRET, 2, 60, 10, 2, 32), log, clock)) {
            LookupResult first = service.lookup(PLAYER, false).get(5, TimeUnit.SECONDS);
            assertEquals(LookupResult.Status.HTTP_ERROR, first.status());
            assertEquals(503, first.httpStatus());
            assertEquals(1, requests.get());
            assertEquals(1, log.warningCount());

            LookupResult cached = service.lookup(PLAYER, false).get(5, TimeUnit.SECONDS);
            assertEquals(LookupResult.Status.HTTP_ERROR, cached.status());
            assertEquals(1, requests.get());
            assertEquals(1, log.warningCount(), "cached failure must not log again");
            assertEquals(1, service.stats().cacheHits());

            clock.advance(9_000L);
            service.lookup(PLAYER, false).get(5, TimeUnit.SECONDS);
            assertEquals(1, requests.get());

            clock.advance(2_000L);
            LookupResult refreshed = service.lookup(PLAYER, false).get(5, TimeUnit.SECONDS);
            assertEquals(LookupResult.Status.HTTP_ERROR, refreshed.status());
            assertEquals(2, requests.get());
            assertEquals(2, log.warningCount());
            assertEquals(2, service.stats().failures());
            assertEquals(1, service.cachedEntries());
            assertFalse(log.allText().contains(SECRET));
        }
    }

    @Test
    void concurrentLookupsForSameUuidShareOneInFlightRequest() throws Exception {
        CountDownLatch started = new CountDownLatch(1);
        CountDownLatch release = new CountDownLatch(1);
        AtomicInteger requests = new AtomicInteger();
        try (CapturingLog log = new CapturingLog();
                StubServer server = new StubServer(exchange -> {
                    requests.incrementAndGet();
                    started.countDown();
                    try {
                        if (!release.await(5, TimeUnit.SECONDS)) {
                            exchange.close();
                            return;
                        }
                    } catch (InterruptedException ex) {
                        Thread.currentThread().interrupt();
                        exchange.close();
                        return;
                    }
                    TestSupport.respondJson(exchange, 200, TestSupport.jsonFor(PLAYER.toString(), "{\"id\":1,\"name\":\"dedupe\"}"));
                });
                LookupService service = new LookupService(defaults(server.baseUrl()), log)) {
            CompletableFuture<LookupResult> first = service.lookup(PLAYER, false);
            assertTrue(started.await(2, TimeUnit.SECONDS));
            CompletableFuture<LookupResult> second = service.lookup(PLAYER, false);
            CompletableFuture<LookupResult> third = service.lookup(PLAYER, true);
            assertSame(first, second);
            assertSame(first, third);
            assertFalse(first.isDone());
            assertEquals(1, requests.get());
            assertEquals(2, service.stats().deduplicated());
            assertEquals(1, service.stats().requests());
            release.countDown();
            LookupResult result = first.get(5, TimeUnit.SECONDS);
            assertTrue(result.isSuccess());
            assertEquals(List.of(new AuthorizedModel(1L, "dedupe")), second.get(5, TimeUnit.SECONDS).models());
            assertEquals(1, requests.get());
            assertEquals(1, service.stats().successes());
            assertEquals(1, service.cachedEntries());
        }
    }

    @Test
    void boundedExecutorRejectsExcessLoadWithoutCachingRejections() throws Exception {
        CountDownLatch started = new CountDownLatch(1);
        CountDownLatch release = new CountDownLatch(1);
        AtomicInteger requests = new AtomicInteger();
        try (CapturingLog log = new CapturingLog();
                StubServer server = new StubServer(exchange -> {
                    int call = requests.incrementAndGet();
                    String uuid = TestSupport.requestedUuid(exchange);
                    if (call == 1) {
                        started.countDown();
                        try {
                            release.await(5, TimeUnit.SECONDS);
                        } catch (InterruptedException ex) {
                            Thread.currentThread().interrupt();
                            exchange.close();
                            return;
                        }
                    }
                    TestSupport.respondJson(exchange, 200, TestSupport.jsonFor(uuid, "{\"id\":" + call + ",\"name\":\"ok" + call + "\"}"));
                });
                LookupService service = new LookupService(
                        settings(server.baseUrl(), SECRET, 3, 60, 10, 1, 0), log)) {
            CompletableFuture<LookupResult> first = service.lookup(PLAYER, false);
            assertTrue(started.await(2, TimeUnit.SECONDS));
            LookupResult rejected1 = service.lookup(PLAYER2, false).get(2, TimeUnit.SECONDS);
            LookupResult rejected2 = service.lookup(PLAYER2, false).get(2, TimeUnit.SECONDS);
            assertEquals(LookupResult.Status.RATE_LIMITED, rejected1.status());
            assertEquals(LookupResult.Status.RATE_LIMITED, rejected2.status());
            assertTrue(rejected1.message().contains("限流"));
            assertEquals(2, service.stats().rejected());
            assertEquals(1, requests.get());
            assertEquals(0, service.cachedEntries());

            release.countDown();
            assertTrue(first.get(5, TimeUnit.SECONDS).isSuccess());
            LookupResult second = service.lookup(PLAYER2, false).get(5, TimeUnit.SECONDS);
            assertTrue(second.isSuccess());
            assertEquals("ok2", second.models().get(0).name());
            assertEquals(2, requests.get());
            assertEquals(2, service.stats().rejected());
            assertEquals(2, service.stats().successes());
            assertFalse(log.allText().contains(SECRET));
        }
    }

    @Test
    void redirectsAreNotFollowedSoApiKeyNeverLeaks() throws Exception {
        AtomicInteger followed = new AtomicInteger();
        AtomicReference<String> base = new AtomicReference<>();
        try (CapturingLog log = new CapturingLog();
                StubServer server = new StubServer(exchange -> {
                    String path = exchange.getRequestURI().getPath();
                    if (path.startsWith("/redirect-target")) {
                        followed.incrementAndGet();
                        TestSupport.respondJson(exchange, 200, TestSupport.jsonFor(PLAYER.toString()));
                        return;
                    }
                    exchange.getResponseHeaders().set("Location", base.get() + "/redirect-target");
                    exchange.sendResponseHeaders(302, -1);
                    exchange.close();
                });
                LookupService service = new LookupService(defaults(server.baseUrl()), log)) {
            base.set(server.baseUrl());
            LookupResult result = service.lookup(PLAYER, false).get(5, TimeUnit.SECONDS);
            assertEquals(LookupResult.Status.HTTP_ERROR, result.status());
            assertEquals(302, result.httpStatus());
            assertEquals(0, followed.get());
            assertFalse(log.allText().contains(SECRET));
        }
    }

    @Test
    void oversizedResponseIsRejected() throws Exception {
        char[] huge = new char[1024 * 1024 + 64];
        java.util.Arrays.fill(huge, 'a');
        String body = "{\"uuid\":\"" + PLAYER + "\",\"models\":[],\"pad\":\"" + new String(huge) + "\"}";
        try (CapturingLog log = new CapturingLog();
                StubServer server = new StubServer(exchange -> TestSupport.respondJson(exchange, 200, body));
                LookupService service = new LookupService(defaults(server.baseUrl()), log)) {
            LookupResult result = service.lookup(PLAYER, false).get(5, TimeUnit.SECONDS);
            assertEquals(LookupResult.Status.INVALID_RESPONSE, result.status());
            assertTrue(result.message().contains("过大"));
            assertFalse(log.allText().contains(SECRET));
        }
    }

    @Test
    void missingConfigurationDisablesRemoteLookupWithoutAnyRequest() throws Exception {
        try (CapturingLog log = new CapturingLog();
                LookupService noUrl = new LookupService(settings("", SECRET, 2, 60, 0, 2, 32), log);
                LookupService noKey = new LookupService(settings("http://127.0.0.1:9", "", 2, 60, 0, 2, 32), log)) {
            assertFalse(noUrl.isRemoteEnabled());
            assertFalse(noKey.isRemoteEnabled());
            for (LookupService service : new LookupService[] {noUrl, noKey}) {
                LookupResult lookup = service.lookup(PLAYER, false).get(1, TimeUnit.SECONDS);
                LookupResult probe = service.probe().get(1, TimeUnit.SECONDS);
                assertEquals(LookupResult.Status.NOT_CONFIGURED, lookup.status());
                assertEquals(LookupResult.Status.NOT_CONFIGURED, probe.status());
                assertTrue(lookup.message().contains("未配置"));
                assertEquals(LookupStats.EMPTY, service.stats());
                assertEquals(0, service.cachedEntries());
                service.close();
                service.close();
            }
            assertFalse(log.allText().contains(SECRET));
            assertFalse(log.allText().contains("后端查询失败"));
        }
    }

    @Test
    void closeCompletesPendingLookupsAsShutdownAndFurtherLookupsFailFast() throws Exception {
        CountDownLatch started = new CountDownLatch(1);
        CountDownLatch release = new CountDownLatch(1);
        try (CapturingLog log = new CapturingLog();
                StubServer server = new StubServer(exchange -> {
                    started.countDown();
                    try {
                        release.await(5, TimeUnit.SECONDS);
                    } catch (InterruptedException ex) {
                        Thread.currentThread().interrupt();
                    }
                })) {
            LookupService service = new LookupService(defaults(server.baseUrl()), log);
            CompletableFuture<LookupResult> pending = service.lookup(PLAYER, false);
            assertTrue(started.await(2, TimeUnit.SECONDS));
            service.close();
            LookupResult shutdown = pending.get(2, TimeUnit.SECONDS);
            assertEquals(LookupResult.Status.SHUTDOWN, shutdown.status());
            assertEquals(LookupResult.Status.SHUTDOWN, service.lookup(PLAYER2, false).get(2, TimeUnit.SECONDS).status());
            assertEquals(0, service.cachedEntries());
            release.countDown();
        }
    }

    @Test
    void serverLookupParsesArtifactMetadataStrictlyAndRejectsWrongTypedOrMissingFields() throws Exception {
        byte[] content = TestSupport.validYsmBytes("metadata-model".getBytes(java.nio.charset.StandardCharsets.UTF_8));
        AuthorizedModel expected = TestSupport.uploadArtifact(42L, "元数据模型", "3.1.4", content);
        AtomicReference<String> responseBody = new AtomicReference<>();
        try (CapturingLog log = new CapturingLog();
                StubServer server = new StubServer(exchange -> TestSupport.respondJson(
                        exchange, 200, responseBody.get().replace("__UUID__", TestSupport.requestedUuid(exchange))));
                LookupService service = new LookupService(defaults(server.baseUrl()), log)) {
            responseBody.set(TestSupport.jsonFor("__UUID__", TestSupport.artifactJson(expected)));
            LookupResult result = service.lookup(PLAYER, true).get(5, TimeUnit.SECONDS);
            assertTrue(result.isSuccess(), result.message());
            assertEquals(List.of(expected), result.models());
            AuthorizedModel parsed = result.models().get(0);
            assertEquals("3.1.4", parsed.version());
            assertEquals("upload", parsed.sourceType());
            assertEquals(content.length, parsed.fileSize());
            assertEquals(TestSupport.sha256(content), parsed.sha256Hash());
            assertEquals("/api/server/models/42/download?player_uuid=" + PLAYER, parsed.downloadUrl());
            assertTrue(parsed.requiresApiKey());
            assertTrue(parsed.hasValidArtifactMetadata(10L * 1024 * 1024));

            // Wrong types for optional Phase 3B fields make the whole response invalid (strict; never guessed).
            String[] malformed = {
                "{\"id\":42,\"name\":\"M\",\"file_size\":\"123\"}",
                "{\"id\":42,\"name\":\"M\",\"requires_api_key\":\"yes\"}",
                "{\"id\":42,\"name\":\"M\",\"source_type\":123}",
                "{\"id\":42,\"name\":\"M\",\"sha256_hash\":null}",
                "{\"id\":42,\"name\":\"M\",\"download_url\":false}"
            };
            for (String json : malformed) {
                responseBody.set(TestSupport.jsonFor("__UUID__", json));
                LookupResult invalid = service.lookup(UUID.randomUUID(), true).get(5, TimeUnit.SECONDS);
                assertEquals(LookupResult.Status.INVALID_RESPONSE, invalid.status(), json);
            }
            // Minimal Phase 3A-shaped model parses for display but cannot be used for artifact provisioning.
            assertFalse(new AuthorizedModel(1L, "legacy-only").hasValidArtifactMetadata(10L * 1024 * 1024));
            assertFalse(new AuthorizedModel(
                    1L, "M", "1", "upload", 10, "not-a-sha", "/download", true).hasValidArtifactMetadata(1024));
            assertFalse(new AuthorizedModel(
                    1L, "M", "1", "upload", 10, "a".repeat(64), "/download", false).hasValidArtifactMetadata(1024));
            assertFalse(log.allText().contains(SECRET));
        }
    }
}
