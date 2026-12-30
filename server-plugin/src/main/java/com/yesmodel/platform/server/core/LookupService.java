package com.yesmodel.platform.server.core;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import com.google.gson.JsonPrimitive;
import com.yesmodel.platform.server.config.PluginSettings;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.math.BigDecimal;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.net.http.HttpTimeoutException;
import java.nio.charset.StandardCharsets;
import java.time.Clock;
import java.time.Duration;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.UUID;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.RejectedExecutionException;
import java.util.concurrent.SynchronousQueue;
import java.util.concurrent.ThreadFactory;
import java.util.concurrent.ThreadPoolExecutor;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.LongAdder;
import java.util.logging.Level;
import java.util.logging.Logger;

/**
 * 异步 lookup 客户端：GET {apiBaseUrl}/api/users/lookup/{uuid}?include=version，带 X-API-Key。
 *
 * <p>特性：成功 / 失败 TTL 缓存、按 UUID 的并发去重（in-flight 合并）、固定大小线程池 + 有界等待队列限流。
 * 任何日志、结果消息都不包含 API Key、请求头或后端原始响应体。所有 HTTP 工作都在守护线程池执行，调用线程不阻塞。</p>
 */
public final class LookupService implements LookupGateway {
    private static final int MAX_BODY_BYTES = 1024 * 1024;
    private static final int MAX_MODEL_COUNT = 10_000;
    private static final UUID PROBE_UUID = new UUID(0L, 0L);
    private static final String USER_AGENT = "ysm-platform-server/0.3.0";

    private record CacheEntry(LookupResult result, long expiresAtMillis) {}

    private final PluginSettings settings;
    private final Logger logger;
    private final Clock clock;
    private final boolean remoteEnabled;
    private final HttpClient httpClient;
    private final ThreadPoolExecutor executor;
    private final ConcurrentHashMap<UUID, CacheEntry> cache = new ConcurrentHashMap<>();
    private final ConcurrentHashMap<UUID, CompletableFuture<LookupResult>> inFlight = new ConcurrentHashMap<>();
    private final LongAdder requests = new LongAdder();
    private final LongAdder successes = new LongAdder();
    private final LongAdder failures = new LongAdder();
    private final LongAdder cacheHits = new LongAdder();
    private final LongAdder deduplicated = new LongAdder();
    private final LongAdder rejected = new LongAdder();
    private final AtomicBoolean closed = new AtomicBoolean(false);

    public LookupService(PluginSettings settings, Logger logger) {
        this(settings, logger, Clock.systemUTC());
    }

    LookupService(PluginSettings settings, Logger logger, Clock clock) {
        this.settings = Objects.requireNonNull(settings, "settings");
        this.logger = Objects.requireNonNull(logger, "logger");
        this.clock = Objects.requireNonNull(clock, "clock");
        this.remoteEnabled = settings.remoteEnabled();
        if (remoteEnabled) {
            Duration timeout = Duration.ofSeconds(settings.lookupTimeoutSeconds());
            this.httpClient = HttpClient.newBuilder()
                    .connectTimeout(timeout)
                    .followRedirects(HttpClient.Redirect.NEVER)
                    .version(HttpClient.Version.HTTP_1_1)
                    .build();
            AtomicInteger threadNumber = new AtomicInteger();
            ThreadFactory threadFactory = runnable -> {
                Thread thread = new Thread(runnable, "ysm-platform-http-" + threadNumber.incrementAndGet());
                thread.setDaemon(true);
                return thread;
            };
            int concurrency = settings.maxConcurrentRequests();
            this.executor = new ThreadPoolExecutor(
                    concurrency,
                    concurrency,
                    30L,
                    TimeUnit.SECONDS,
                    settings.maxQueuedRequests() == 0
                            ? new SynchronousQueue<>()
                            : new ArrayBlockingQueue<>(settings.maxQueuedRequests()),
                    threadFactory,
                    new ThreadPoolExecutor.AbortPolicy());
            this.executor.allowCoreThreadTimeOut(true);
        } else {
            this.httpClient = null;
            this.executor = null;
        }
    }

    @Override
    public boolean isRemoteEnabled() {
        return remoteEnabled;
    }

    @Override
    public CompletableFuture<LookupResult> lookup(UUID uuid, boolean forceRefresh) {
        return lookupInternal(uuid, forceRefresh, true);
    }

    @Override
    public CompletableFuture<LookupResult> probe() {
        return lookupInternal(PROBE_UUID, true, false);
    }

    private CompletableFuture<LookupResult> lookupInternal(UUID uuid, boolean forceRefresh, boolean storeInCache) {
        Objects.requireNonNull(uuid, "uuid");
        if (!remoteEnabled) {
            return CompletableFuture.completedFuture(notConfigured());
        }
        if (closed.get()) {
            return CompletableFuture.completedFuture(shutdownResult());
        }
        if (storeInCache && !forceRefresh) {
            CacheEntry cached = cache.get(uuid);
            if (cached != null) {
                if (clock.millis() < cached.expiresAtMillis) {
                    cacheHits.increment();
                    return CompletableFuture.completedFuture(cached.result);
                }
                cache.remove(uuid, cached);
            }
        }
        CompletableFuture<LookupResult> created = new CompletableFuture<>();
        CompletableFuture<LookupResult> existing = inFlight.putIfAbsent(uuid, created);
        if (existing != null) {
            deduplicated.increment();
            return existing;
        }
        try {
            executor.execute(() -> runFetch(uuid, created, storeInCache));
        } catch (RejectedExecutionException ex) {
            inFlight.remove(uuid, created);
            rejected.increment();
            created.complete(LookupResult.failure(
                    LookupResult.Status.RATE_LIMITED,
                    "查询任务过多或服务正在关闭，已限流跳过",
                    0,
                    clock.millis()));
        }
        return created;
    }

    private void runFetch(UUID uuid, CompletableFuture<LookupResult> future, boolean storeInCache) {
        LookupResult result;
        try {
            result = fetch(uuid);
            if (result.isSuccess()) {
                successes.increment();
                logger.fine("授权查询成功 uuid=" + uuid + " 模型数=" + result.models().size());
            } else {
                failures.increment();
                if (result.status() != LookupResult.Status.INTERRUPTED) {
                    logger.log(
                            Level.WARNING,
                            "授权查询失败（已降级，不踢人、不阻止进服） uuid=" + uuid + " 原因=" + result.message());
                }
            }
            if (storeInCache && cacheable(result.status())) {
                long ttlSeconds = result.isSuccess() ? settings.cacheSeconds() : settings.failureCacheSeconds();
                if (ttlSeconds > 0) {
                    cache.put(uuid, new CacheEntry(result, clock.millis() + ttlSeconds * 1000L));
                }
            }
        } catch (RuntimeException ex) {
            failures.increment();
            result = LookupResult.failure(
                    LookupResult.Status.INVALID_RESPONSE,
                    "查询处理异常（已降级）",
                    0,
                    clock.millis());
            logger.log(Level.WARNING, "授权查询处理异常（已降级） uuid=" + uuid + " 类型=" + ex.getClass().getSimpleName());
        } finally {
            inFlight.remove(uuid, future);
        }
        future.complete(result);
    }

    private static boolean cacheable(LookupResult.Status status) {
        return switch (status) {
            case SUCCESS, UNAUTHORIZED, INVALID_RESPONSE, TIMEOUT, UNREACHABLE, HTTP_ERROR -> true;
            case NOT_CONFIGURED, RATE_LIMITED, INTERRUPTED, SHUTDOWN -> false;
        };
    }

    private LookupResult fetch(UUID uuid) {
        requests.increment();
        HttpRequest request;
        try {
            URI uri = URI.create(settings.apiBaseUrl() + "/api/users/lookup/" + uuid + "?include=version");
            request = HttpRequest.newBuilder(uri)
                    .timeout(Duration.ofSeconds(settings.lookupTimeoutSeconds()))
                    .header("Accept", "application/json")
                    .header("X-API-Key", settings.apiKey())
                    .header("User-Agent", USER_AGENT)
                    .GET()
                    .build();
        } catch (IllegalArgumentException ex) {
            // 不记录异常消息，避免任何潜在请求头 / 配置值进入日志。
            return failure(LookupResult.Status.INVALID_RESPONSE, "请求构造失败，请检查 api-base-url 与 api-key", 0);
        }
        try {
            HttpResponse<InputStream> response = httpClient.send(request, HttpResponse.BodyHandlers.ofInputStream());
            int status = response.statusCode();
            try (InputStream body = response.body()) {
                if (status != 200) {
                    return httpFailure(status);
                }
                byte[] bytes = readLimited(body, MAX_BODY_BYTES);
                if (bytes == null) {
                    return failure(LookupResult.Status.INVALID_RESPONSE, "后端响应过大", status);
                }
                return parseSuccess(uuid, new String(bytes, StandardCharsets.UTF_8));
            }
        } catch (HttpTimeoutException ex) {
            return failure(LookupResult.Status.TIMEOUT, "后端响应超时", 0);
        } catch (InterruptedException ex) {
            Thread.currentThread().interrupt();
            return failure(LookupResult.Status.INTERRUPTED, "查询被中断", 0);
        } catch (IOException ex) {
            return failure(LookupResult.Status.UNREACHABLE, "无法连接后端", 0);
        }
    }

    private LookupResult httpFailure(int status) {
        return switch (status) {
            case 401 -> LookupResult.failure(
                    LookupResult.Status.UNAUTHORIZED, "后端鉴权失败（HTTP 401），请检查 api-key 是否正确且未禁用", status, clock.millis());
            case 403 -> LookupResult.failure(LookupResult.Status.HTTP_ERROR, "后端拒绝访问（HTTP 403）", status, clock.millis());
            case 429 -> LookupResult.failure(LookupResult.Status.HTTP_ERROR, "后端限流（HTTP 429）", status, clock.millis());
            default -> LookupResult.failure(LookupResult.Status.HTTP_ERROR, "后端返回 HTTP " + status, status, clock.millis());
        };
    }

    private LookupResult parseSuccess(UUID requestedUuid, String body) {
        try {
            JsonElement root = JsonParser.parseString(body);
            if (!root.isJsonObject()) {
                return invalidResponse();
            }
            JsonObject object = root.getAsJsonObject();
            JsonElement uuidElement = object.get("uuid");
            if (!isStringPrimitive(uuidElement)) {
                return invalidResponse();
            }
            UUID returnedUuid;
            try {
                returnedUuid = UUID.fromString(uuidElement.getAsString());
            } catch (IllegalArgumentException ex) {
                return invalidResponse();
            }
            if (!returnedUuid.equals(requestedUuid)) {
                return failure(LookupResult.Status.INVALID_RESPONSE, "后端返回的 UUID 与请求不一致", 200);
            }
            JsonElement modelsElement = object.get("models");
            if (modelsElement == null || !modelsElement.isJsonArray()) {
                return invalidResponse();
            }
            JsonArray array = modelsElement.getAsJsonArray();
            if (array.size() > MAX_MODEL_COUNT) {
                return invalidResponse();
            }
            List<AuthorizedModel> models = new ArrayList<>(array.size());
            for (JsonElement element : array) {
                if (element == null || !element.isJsonObject()) {
                    return invalidResponse();
                }
                JsonObject modelObject = element.getAsJsonObject();
                long id = parseModelId(modelObject.get("id"));
                String name = requiredString(modelObject.get("name"));
                if (id <= 0 || name == null || name.isBlank()) {
                    return invalidResponse();
                }
                String version = "";
                JsonElement versionElement = modelObject.get("version");
                if (versionElement != null && !versionElement.isJsonNull()) {
                    if (!isStringPrimitive(versionElement)) {
                        return invalidResponse();
                    }
                    version = versionElement.getAsString();
                }
                models.add(new AuthorizedModel(id, name, version));
            }
            return LookupResult.success(models, clock.millis());
        } catch (RuntimeException ex) {
            // 包含 JSON 语法错误 / 非预期结构；只返回固定文案，不回显响应体。
            return invalidResponse();
        }
    }

    private static boolean isStringPrimitive(JsonElement element) {
        return element != null && element.isJsonPrimitive() && element.getAsJsonPrimitive().isString();
    }

    private static String requiredString(JsonElement element) {
        return isStringPrimitive(element) ? element.getAsString() : null;
    }

    private static long parseModelId(JsonElement element) {
        if (element == null || !element.isJsonPrimitive()) {
            return -1;
        }
        JsonPrimitive primitive = element.getAsJsonPrimitive();
        if (!primitive.isNumber()) {
            return -1;
        }
        try {
            return new BigDecimal(primitive.getAsString()).longValueExact();
        } catch (NumberFormatException | ArithmeticException ex) {
            return -1;
        }
    }

    private static byte[] readLimited(InputStream input, int maxBytes) throws IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] buffer = new byte[8192];
        int total = 0;
        int read;
        while ((read = input.read(buffer)) != -1) {
            total += read;
            if (total > maxBytes) {
                return null;
            }
            out.write(buffer, 0, read);
        }
        return out.toByteArray();
    }

    private LookupResult invalidResponse() {
        return failure(LookupResult.Status.INVALID_RESPONSE, "后端响应格式无效", 200);
    }

    private LookupResult failure(LookupResult.Status status, String message, int httpStatus) {
        return LookupResult.failure(status, message, httpStatus, clock.millis());
    }

    private LookupResult notConfigured() {
        return LookupResult.failure(
                LookupResult.Status.NOT_CONFIGURED,
                "未配置 api-base-url 或 api-key，后端查询未启用",
                0,
                clock.millis());
    }

    private LookupResult shutdownResult() {
        return LookupResult.failure(
                LookupResult.Status.SHUTDOWN, "查询已取消（插件停用或重载）", 0, clock.millis());
    }

    @Override
    public LookupStats stats() {
        return new LookupStats(
                requests.sum(), successes.sum(), failures.sum(), cacheHits.sum(), deduplicated.sum(), rejected.sum());
    }

    @Override
    public int cachedEntries() {
        long now = clock.millis();
        cache.entrySet().removeIf(entry -> entry.getValue().expiresAtMillis <= now);
        return cache.size();
    }

    @Override
    public void close() {
        if (!closed.compareAndSet(false, true)) {
            return;
        }
        for (Map.Entry<UUID, CompletableFuture<LookupResult>> entry : inFlight.entrySet()) {
            entry.getValue().complete(shutdownResult());
        }
        inFlight.clear();
        cache.clear();
        if (executor != null) {
            executor.shutdownNow();
        }
    }
}
