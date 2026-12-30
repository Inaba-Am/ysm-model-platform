package com.yesmodel.platform.server.core;

import static java.nio.charset.StandardCharsets.UTF_8;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertSame;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpHandler;
import com.sun.net.httpserver.HttpServer;
import com.yesmodel.platform.server.config.PluginSettings;
import java.io.IOException;
import java.io.OutputStream;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.ServerSocket;
import java.time.Clock;
import java.time.Instant;
import java.time.ZoneId;
import java.time.ZoneOffset;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicLong;
import java.util.concurrent.atomic.AtomicReference;
import java.util.function.Function;
import java.util.logging.Handler;
import java.util.logging.Level;
import java.util.logging.LogRecord;
import java.util.logging.Logger;
import org.bukkit.configuration.file.YamlConfiguration;
import org.junit.jupiter.api.Test;

class LookupServiceTest {
    private static final String SECRET = "ysm_stage3_lookup_secret_0123456789abcdef";
    private static final UUID PLAYER = UUID.fromString("123e4567-e89b-12d3-a456-426614174000");
    private static final UUID PLAYER2 = UUID.fromString("223e4567-e89b-12d3-a456-426614174001");

    // ---------------------------------------------------------------- helpers

    private static final class StubServer implements AutoCloseable {
        private final HttpServer server;
        private final ExecutorService executor;

        StubServer(HttpHandler handler) throws IOException {
            this.server = HttpServer.create(new InetSocketAddress(InetAddress.getByName("127.0.0.1"), 0), 0);
            this.server.createContext("/", handler);
            this.executor = Executors.newCachedThreadPool(runnable -> {
                Thread thread = new Thread(runnable, "stub-backend-http");
                thread.setDaemon(true);
                return thread;
            });
            this.server.setExecutor(executor);
            this.server.start();
        }

        String baseUrl() {
            return "http://127.0.0.1:" + server.getAddress().getPort();
        }

        @Override
        public void close() {
            server.stop(0);
            executor.shutdownNow();
        }
    }

    private static final class CapturingLog implements AutoCloseable {
        private final Logger logger = Logger.getAnonymousLogger();
        private final List<LogRecord> records = new CopyOnWriteArrayList<>();
        private final Handler handler;

        CapturingLog() {
            logger.setUseParentHandlers(false);
            logger.setLevel(Level.ALL);
            handler = new Handler() {
                @Override
                public void publish(LogRecord record) {
                    records.add(record);
                }

                @Override
                public void flush() {}

                @Override
                public void close() {}
            };
            handler.setLevel(Level.ALL);
            logger.addHandler(handler);
        }

        Logger logger() {
            return logger;
        }

        String allText() {
            StringBuilder builder = new StringBuilder();
            for (LogRecord record : records) {
                builder.append(record.getLevel()).append(' ').append(record.getMessage()).append('\n');
            }
            return builder.toString();
        }

        long warningCount() {
            return records.stream().filter(r -> r.getLevel().intValue() >= Level.WARNING.intValue()).count();
        }

        @Override
        public void close() {
            logger.removeHandler(handler);
        }
    }

    private static final class MutableClock extends Clock {
        private final AtomicLong millis = new AtomicLong(1_700_000_000_000L);

        void advance(long deltaMillis) {
            millis.addAndGet(deltaMillis);
        }

        @Override
        public ZoneId getZone() {
            return ZoneOffset.UTC;
        }

        @Override
        public Clock withZone(ZoneId zone) {
            return this;
        }

        @Override
        public Instant instant() {
            return Instant.ofEpochMilli(millis.get());
        }

        @Override
        public long millis() {
            return millis.get();
        }
    }

    private static PluginSettings settings(
            String baseUrl, String key, int timeout, int cacheSeconds, int failureCacheSeconds, int maxConcurrent, int maxQueued) {
        YamlConfiguration config = new YamlConfiguration();
        config.set("api-base-url", baseUrl);
        config.set("api-key", key);
        config.set("lookup-timeout-seconds", timeout);
        config.set("cache-seconds", cacheSeconds);
        config.set("failure-cache-seconds", failureCacheSeconds);
        config.set("max-concurrent-requests", maxConcurrent);
        config.set("max-queued-requests", maxQueued);
        PluginSettings settings = PluginSettings.from(config);
        assertTrue(settings.problems().isEmpty(), () -> "unexpected config problems: " + settings.problems());
        return settings;
    }

    private static PluginSettings defaults(String baseUrl) {
        return settings(baseUrl, SECRET, 2, 60, 0, 2, 32);
    }

    private static void respondJson(HttpExchange exchange, int status, String body) throws IOException {
        byte[] bytes = body.getBytes(UTF_8);
        exchange.getResponseHeaders().set("Content-Type", "application/json; charset=utf-8");
        exchange.sendResponseHeaders(status, bytes.length);
        try (OutputStream out = exchange.getResponseBody()) {
            out.write(bytes);
        }
        exchange.close();
    }

    private static String requestedUuid(HttpExchange exchange) {
        String path = exchange.getRequestURI().getPath();
        String prefix = "/api/users/lookup/";
        int index = path.indexOf(prefix);
        return index < 0 ? "" : path.substring(index + prefix.length());
    }

    private static String jsonFor(String uuid, String... models) {
        return "{\"uuid\":\"" + uuid + "\",\"models\":[" + String.join(",", models) + "]}";
    }

    // ---------------------------------------------------------------- tests

    @Test
    void successfulLookupSendsGetWithApiKeyAndParsesModelsIncludingVersion() throws Exception {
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
                    respondJson(exchange, 200, jsonFor(
                            PLAYER.toString(),
                            "{\"id\":7,\"name\":\"星穹列车\",\"version\":\"1.2.0\"}",
                            "{\"id\":8,\"name\":\"旧后端模型\"}",
                            "{\"id\":9,\"name\":\"空版本\",\"version\":null}"));
                });
                LookupService service = new LookupService(defaults(server.baseUrl()), log.logger())) {
            LookupResult result = service.lookup(PLAYER, false).get(5, TimeUnit.SECONDS);
            assertTrue(result.isSuccess());
            assertEquals(LookupResult.Status.SUCCESS, result.status());
            assertEquals(200, result.httpStatus());
            assertEquals(List.of(
                    new AuthorizedModel(7L, "星穹列车", "1.2.0"),
                    new AuthorizedModel(8L, "旧后端模型", ""),
                    new AuthorizedModel(9L, "空版本", "")), result.models());
            assertEquals("GET", method.get());
            assertEquals("/api/users/lookup/" + PLAYER, rawPath.get());
            assertEquals("include=version", rawQuery.get());
            assertEquals(SECRET, keyHeader.get());
            assertNotNull(userAgent.get());
            assertTrue(userAgent.get().startsWith("ysm-platform-server/"));
            assertEquals("application/json", accept.get());
            LookupStats stats = service.stats();
            assertEquals(1, stats.requests());
            assertEquals(1, stats.successes());
            assertEquals(0, stats.failures());
            assertEquals(1, service.cachedEntries());
            assertFalse(log.allText().contains(SECRET), "API key must never be logged");
            assertTrue(log.allText().contains("授权查询成功"));
        }
    }

    @Test
    void unauthorizedAndServerErrorsDegradeWithoutLeakingKeyOrResponseBody() throws Exception {
        AtomicInteger calls = new AtomicInteger();
        try (CapturingLog log = new CapturingLog();
                StubServer server = new StubServer(exchange -> {
                    int call = calls.incrementAndGet();
                    if (call == 1) {
                        respondJson(exchange, 401, "{\"detail\":\"无效或已禁用的 API Key " + SECRET + "\"}");
                    } else {
                        respondJson(exchange, 500, "internal error " + SECRET);
                    }
                });
                LookupService service = new LookupService(defaults(server.baseUrl()), log.logger())) {
            LookupResult unauthorized = service.lookup(PLAYER, false).get(5, TimeUnit.SECONDS);
            assertFalse(unauthorized.isSuccess());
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

            LookupStats stats = service.stats();
            assertEquals(2, stats.requests());
            assertEquals(2, stats.failures());
            assertEquals(0, stats.successes());
            assertEquals(2, log.warningCount(), "each fresh network failure is logged once");
            String logs = log.allText();
            assertTrue(logs.contains("授权查询失败"));
            assertTrue(logs.contains("已降级"));
            assertFalse(logs.contains(SECRET), "API key or raw backend body must never be logged");
            assertFalse(logs.contains("无效或已禁用的 API Key"));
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
                        respondJson(exchange, 200, jsonFor(PLAYER.toString()));
                    } catch (IOException ignored) {
                        exchange.close();
                    }
                });
                LookupService service = new LookupService(
                        settings(server.baseUrl(), SECRET, 1, 60, 0, 2, 32), log.logger())) {
            long begin = System.nanoTime();
            CompletableFuture<LookupResult> future = service.lookup(PLAYER, false);
            long returnMillis = TimeUnit.NANOSECONDS.toMillis(System.nanoTime() - begin);
            assertTrue(returnMillis < 800, "lookup() must return immediately, took " + returnMillis + " ms");
            assertTrue(started.await(2, TimeUnit.SECONDS), "HTTP request should run on a worker thread");
            assertFalse(future.isDone());
            LookupResult result = future.get(5, TimeUnit.SECONDS);
            long totalMillis = TimeUnit.NANOSECONDS.toMillis(System.nanoTime() - begin);
            assertEquals(LookupResult.Status.TIMEOUT, result.status());
            assertFalse(result.isSuccess());
            assertTrue(result.models().isEmpty());
            assertTrue(result.message().contains("超时"));
            assertTrue(totalMillis >= 900, "should wait roughly the configured 1s timeout, was " + totalMillis);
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
                LookupService service = new LookupService(
                        defaults("http://127.0.0.1:" + closedPort), log.logger())) {
            LookupResult result = service.lookup(PLAYER, false).get(5, TimeUnit.SECONDS);
            assertEquals(LookupResult.Status.UNREACHABLE, result.status());
            assertTrue(result.message().contains("无法连接后端"));
            assertTrue(result.models().isEmpty());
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
                    String uuid = requestedUuid(exchange);
                    respondJson(exchange, 200, bodyFactory.get().apply(uuid));
                });
                LookupService service = new LookupService(defaults(server.baseUrl()), log.logger())) {
            List<Function<String, String>> invalidBodies = new ArrayList<>();
            invalidBodies.add(uuid -> "not json");
            invalidBodies.add(uuid -> "[]");
            invalidBodies.add(uuid -> "{}");
            invalidBodies.add(uuid -> jsonFor(PLAYER2.toString(), "{\"id\":1,\"name\":\"wrong uuid\"}"));
            invalidBodies.add(uuid -> "{\"uuid\":\"" + uuid + "\",\"models\":[{\"id\":1,\"name\":\"A\"}");
            invalidBodies.add(uuid -> "{\"uuid\":\"" + uuid + "\",\"models\":{}}");
            invalidBodies.add(uuid -> jsonFor(uuid, "{\"id\":\"1\",\"name\":\"A\"}"));
            invalidBodies.add(uuid -> jsonFor(uuid, "{\"id\":0,\"name\":\"A\"}"));
            invalidBodies.add(uuid -> jsonFor(uuid, "{\"id\":1,\"name\":\"\"}"));
            invalidBodies.add(uuid -> jsonFor(uuid, "{\"id\":1,\"name\":\"A\",\"version\":5}"));
            invalidBodies.add(uuid -> jsonFor(uuid, "null"));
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
        try (CapturingLog log = new CapturingLog();
                StubServer server = new StubServer(exchange -> {
                    int call = requests.incrementAndGet();
                    String uuid = requestedUuid(exchange);
                    if (uuid.equals(new UUID(0L, 0L).toString())) {
                        respondJson(exchange, 200, jsonFor(uuid));
                    } else {
                        respondJson(exchange, 200, jsonFor(uuid, "{\"id\":" + call + ",\"name\":\"M" + call + "\",\"version\":\"v1\"}"));
                    }
                });
                LookupService service = new LookupService(defaults(server.baseUrl()), log.logger(), clock)) {
            LookupResult first = service.lookup(PLAYER, false).get(5, TimeUnit.SECONDS);
            assertEquals("M1", first.models().get(0).name());
            assertEquals(1, requests.get());

            LookupResult second = service.lookup(PLAYER, false).get(5, TimeUnit.SECONDS);
            assertSame(first, second, "fresh cache hit returns cached result without new HTTP request");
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

            LookupResult probe1 = service.probe().get(5, TimeUnit.SECONDS);
            LookupResult probe2 = service.probe().get(5, TimeUnit.SECONDS);
            assertTrue(probe1.isSuccess());
            assertTrue(probe2.isSuccess());
            assertEquals(5, requests.get(), "each probe performs a fresh request");
            assertEquals(1, service.cachedEntries(), "probe result is not stored; only PLAYER entry remains");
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
                    respondJson(exchange, 503, "unavailable");
                });
                LookupService service = new LookupService(
                        settings(server.baseUrl(), SECRET, 2, 60, 10, 2, 32), log.logger(), clock)) {
            LookupResult first = service.lookup(PLAYER, false).get(5, TimeUnit.SECONDS);
            assertEquals(LookupResult.Status.HTTP_ERROR, first.status());
            assertEquals(503, first.httpStatus());
            assertEquals(1, requests.get());
            assertEquals(1, log.warningCount());

            LookupResult cached = service.lookup(PLAYER, false).get(5, TimeUnit.SECONDS);
            assertEquals(LookupResult.Status.HTTP_ERROR, cached.status());
            assertEquals(503, cached.httpStatus());
            assertEquals(1, requests.get());
            assertEquals(1, log.warningCount(), "cached failure must not log again");
            LookupStats stats = service.stats();
            assertEquals(1, stats.requests());
            assertEquals(1, stats.failures());
            assertEquals(1, stats.cacheHits());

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
                    respondJson(exchange, 200, jsonFor(PLAYER.toString(), "{\"id\":1,\"name\":\"dedupe\",\"version\":\"1\"}"));
                });
                LookupService service = new LookupService(defaults(server.baseUrl()), log.logger())) {
            CompletableFuture<LookupResult> first = service.lookup(PLAYER, false);
            assertTrue(started.await(2, TimeUnit.SECONDS));
            CompletableFuture<LookupResult> second = service.lookup(PLAYER, false);
            CompletableFuture<LookupResult> third = service.lookup(PLAYER, true);
            assertSame(first, second);
            assertSame(first, third);
            assertFalse(first.isDone());
            assertEquals(1, requests.get(), "only one HTTP request while first is in-flight");
            assertEquals(2, service.stats().deduplicated());
            assertEquals(1, service.stats().requests());
            release.countDown();
            LookupResult result = first.get(5, TimeUnit.SECONDS);
            assertTrue(result.isSuccess());
            assertEquals(List.of(new AuthorizedModel(1L, "dedupe", "1")), second.get(5, TimeUnit.SECONDS).models());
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
                    String uuid = requestedUuid(exchange);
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
                    respondJson(exchange, 200, jsonFor(uuid, "{\"id\":" + call + ",\"name\":\"ok" + call + "\"}"));
                });
                LookupService service = new LookupService(
                        settings(server.baseUrl(), SECRET, 3, 60, 10, 1, 0), log.logger())) {
            CompletableFuture<LookupResult> first = service.lookup(PLAYER, false);
            assertTrue(started.await(2, TimeUnit.SECONDS));
            LookupResult rejected1 = service.lookup(PLAYER2, false).get(2, TimeUnit.SECONDS);
            LookupResult rejected2 = service.lookup(PLAYER2, false).get(2, TimeUnit.SECONDS);
            assertEquals(LookupResult.Status.RATE_LIMITED, rejected1.status());
            assertEquals(LookupResult.Status.RATE_LIMITED, rejected2.status());
            assertTrue(rejected1.message().contains("限流"));
            assertEquals(2, service.stats().rejected());
            assertEquals(1, requests.get());
            assertEquals(0, service.cachedEntries(), "rejections must not be cached");

            release.countDown();
            assertTrue(first.get(5, TimeUnit.SECONDS).isSuccess());
            LookupResult second = service.lookup(PLAYER2, false).get(5, TimeUnit.SECONDS);
            assertTrue(second.isSuccess(), "after capacity frees up the same UUID can be queried again");
            assertEquals("ok2", second.models().get(0).name());
            assertEquals(2, requests.get());
            assertEquals(2, service.stats().rejected(), "rejections counter keeps cumulative total");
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
                        respondJson(exchange, 200, jsonFor(PLAYER.toString()));
                        return;
                    }
                    exchange.getResponseHeaders().set("Location", base.get() + "/redirect-target");
                    exchange.sendResponseHeaders(302, -1);
                    exchange.close();
                });
                LookupService service = new LookupService(defaults(server.baseUrl()), log.logger())) {
            base.set(server.baseUrl());
            LookupResult result = service.lookup(PLAYER, false).get(5, TimeUnit.SECONDS);
            assertEquals(LookupResult.Status.HTTP_ERROR, result.status());
            assertEquals(302, result.httpStatus());
            assertEquals(0, followed.get(), "redirect target must never be contacted");
            assertFalse(log.allText().contains(SECRET));
        }
    }

    @Test
    void oversizedResponseIsRejected() throws Exception {
        char[] huge = new char[1024 * 1024 + 64];
        java.util.Arrays.fill(huge, 'a');
        String body = "{\"uuid\":\"" + PLAYER + "\",\"models\":[],\"pad\":\"" + new String(huge) + "\"}";
        try (CapturingLog log = new CapturingLog();
                StubServer server = new StubServer(exchange -> respondJson(exchange, 200, body));
                LookupService service = new LookupService(defaults(server.baseUrl()), log.logger())) {
            LookupResult result = service.lookup(PLAYER, false).get(5, TimeUnit.SECONDS);
            assertEquals(LookupResult.Status.INVALID_RESPONSE, result.status());
            assertTrue(result.message().contains("过大"));
            assertEquals(200, result.httpStatus());
            assertFalse(log.allText().contains(SECRET));
        }
    }

    @Test
    void missingConfigurationDisablesRemoteLookupWithoutAnyRequest() throws Exception {
        try (CapturingLog log = new CapturingLog();
                LookupService noUrl = new LookupService(settings("", SECRET, 2, 60, 0, 2, 32), log.logger());
                LookupService noKey = new LookupService(settings("http://127.0.0.1:9", "", 2, 60, 0, 2, 32), log.logger())) {
            assertFalse(noUrl.isRemoteEnabled());
            assertFalse(noKey.isRemoteEnabled());
            for (LookupService service : List.of(noUrl, noKey)) {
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
            LookupService service = new LookupService(defaults(server.baseUrl()), log.logger());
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
    void noticeFormattingAndTemplateRenderingStayBoundedAndInjectionSafe() {
        List<AuthorizedModel> models = new ArrayList<>();
        for (int i = 1; i <= 10; i++) {
            models.add(new AuthorizedModel(i, "模型" + i + "\u00a7c\n注入", "v" + i));
        }
        String notice = com.yesmodel.platform.server.join.JoinCoordinator.formatNotice(models);
        assertTrue(notice.startsWith("[YSM 平台] 当前账号已授权 10 个模型："));
        assertFalse(notice.contains("\u00a7"));
        assertFalse(notice.contains("\n"));
        assertTrue(notice.contains("模型1"));
        assertTrue(notice.contains("等"));
        assertFalse(notice.contains("模型9"));
        assertTrue(notice.length() < 500);
        assertTrue(com.yesmodel.platform.server.join.JoinCoordinator.formatNotice(List.of()).contains("没有已授权"));

        String template = "say {player} {uuid} {models}";
        String rendered = com.yesmodel.platform.server.join.JoinCoordinator.renderTemplate(template, "Steve", PLAYER);
        assertEquals("say Steve " + PLAYER + " {models}", rendered);
        assertNotEquals(rendered, com.yesmodel.platform.server.join.JoinCoordinator.renderTemplate(template, "Alex", PLAYER));
    }
}
