package com.yesmodel.platform.server.core;

import com.yesmodel.platform.server.config.ServerSettings;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.URI;
import java.net.URISyntaxException;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.net.http.HttpTimeoutException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.time.Duration;
import java.util.HexFormat;
import java.util.Locale;
import java.util.Objects;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;

/**
 * Async HTTP downloader for platform-authorized .ysm artifacts.
 * Platform API URLs receive X-API-Key (only when requires_api_key=true); external URLs never receive the key.
 * Streams to a temporary sibling file, enforces expected size / max config size, verifies SHA-256 and YSGP header.
 * The final target is never touched here: the coordinator atomically moves the verified temp file on the server thread.
 */
public final class ModelDownloadService implements ModelArtifactDownloader {
    private static final String USER_AGENT = "ysm-platform-server-mod/0.2.0 (Forge 1.20.1)";
    private static final int BUFFER_SIZE = 16 * 1024;

    private final PlatformLog log;
    private final ExecutorService executor;
    private final HttpClient platformClient;
    private final HttpClient externalClient;
    private final AtomicBoolean closed = new AtomicBoolean(false);

    public ModelDownloadService(PlatformLog log) {
        this.log = Objects.requireNonNull(log, "log");
        AtomicInteger threadNumber = new AtomicInteger();
        this.executor = Executors.newFixedThreadPool(2, runnable -> {
            Thread thread = new Thread(runnable, "ysm-platform-download-" + threadNumber.incrementAndGet());
            thread.setDaemon(true);
            return thread;
        });
        this.platformClient = HttpClient.newBuilder()
                .followRedirects(HttpClient.Redirect.NEVER)
                .version(HttpClient.Version.HTTP_1_1)
                .build();
        this.externalClient = HttpClient.newBuilder()
                .followRedirects(HttpClient.Redirect.NORMAL)
                .version(HttpClient.Version.HTTP_1_1)
                .build();
    }

    @Override
    public CompletableFuture<DownloadOutcome> download(
            AuthorizedModel model, Path targetFile, Path tempFile, ServerSettings settings) {
        if (closed.get()) {
            return CompletableFuture.completedFuture(DownloadOutcome.failure("下载器已关闭"));
        }
        if (model == null || targetFile == null || tempFile == null || settings == null) {
            return CompletableFuture.completedFuture(DownloadOutcome.failure("下载参数无效"));
        }
        String targetName = targetFile.getFileName().toString().toLowerCase(Locale.ROOT);
        if (!targetName.endsWith(".ysm")) {
            return CompletableFuture.completedFuture(DownloadOutcome.failure("目标文件扩展名不是 .ysm"));
        }
        if (!model.hasValidArtifactMetadata(settings.maxModelSizeBytes())) {
            return CompletableFuture.completedFuture(DownloadOutcome.failure("模型元数据无效或文件超过 max_model_size_mb"));
        }
        try {
            return CompletableFuture.supplyAsync(() -> runDownload(model, targetFile, tempFile, settings), executor);
        } catch (RuntimeException ex) {
            return CompletableFuture.completedFuture(DownloadOutcome.failure("下载任务提交失败"));
        }
    }

    private DownloadOutcome runDownload(
            AuthorizedModel model, Path targetFile, Path tempFile, ServerSettings settings) {
        boolean success = false;
        try {
            URI uri = resolveUri(model, settings);
            if (uri == null) {
                return fail(model, tempFile, "下载地址无效");
            }
            Duration timeout = Duration.ofSeconds(settings.downloadTimeoutSeconds());
            HttpRequest.Builder builder = HttpRequest.newBuilder(uri)
                    .timeout(timeout)
                    .header("Accept", "application/octet-stream")
                    .header("User-Agent", USER_AGENT)
                    .GET();
            if (model.requiresApiKey()) {
                builder.header("X-API-Key", settings.apiKey());
            }
            HttpRequest request = builder.build();
            HttpClient client = model.requiresApiKey() ? platformClient : externalClient;
            Path parent = tempFile.toAbsolutePath().getParent();
            if (parent != null) {
                Files.createDirectories(parent);
            }
            Files.deleteIfExists(tempFile);
            HttpResponse<InputStream> response = client.send(request, HttpResponse.BodyHandlers.ofInputStream());
            int status = response.statusCode();
            try (InputStream body = response.body()) {
                if (status != 200) {
                    String reason = switch (status) {
                        case 401 -> "下载鉴权失败（HTTP 401）";
                        case 403 -> "下载被拒绝（HTTP 403）";
                        case 404 -> "模型不存在或下载授权已失效（HTTP 404）";
                        case 429 -> "下载源限流（HTTP 429）";
                        default -> "下载失败（HTTP " + status + "）";
                    };
                    return fail(model, tempFile, reason);
                }
                long expected = model.fileSize();
                long maxBytes = settings.maxModelSizeBytes();
                if (expected > maxBytes) {
                    return fail(model, tempFile, "后端声明的文件大小超过 max_model_size_mb");
                }
                String contentLength = response.headers().firstValue("Content-Length").orElse(null);
                if (contentLength != null && !contentLength.isBlank()) {
                    try {
                        long declared = Long.parseLong(contentLength.trim());
                        if (declared != expected) {
                            return fail(model, tempFile, "后端声明的文件大小与实际响应不一致");
                        }
                    } catch (NumberFormatException ignored) {
                        // A malformed header is ignored; actual bytes are still bounded and verified below.
                    }
                }
                MessageDigest digest = sha256Digest();
                long total = 0L;
                byte[] buffer = new byte[BUFFER_SIZE];
                try (OutputStream out = Files.newOutputStream(tempFile)) {
                    int read;
                    while ((read = body.read(buffer)) != -1) {
                        total += read;
                        if (total > expected || total > maxBytes) {
                            return fail(model, tempFile, "下载内容超过声明的文件大小或 max_model_size_mb");
                        }
                        digest.update(buffer, 0, read);
                        out.write(buffer, 0, read);
                    }
                }
                if (total != expected) {
                    return fail(model, tempFile, "下载文件大小校验失败");
                }
                String actualHash = HexFormat.of().formatHex(digest.digest());
                if (!actualHash.equalsIgnoreCase(model.sha256Hash())) {
                    return fail(model, tempFile, "下载文件 SHA-256 校验失败");
                }
                if (!YsmFileValidator.isValidYsmFile(tempFile)) {
                    return fail(model, tempFile, "下载文件不是有效的 YSM 模型（YSGP 文件头校验失败）");
                }
                success = true;
                log.debug("模型下载并校验成功 modelId=" + model.id() + " bytes=" + total);
                return DownloadOutcome.success(total);
            }
        } catch (HttpTimeoutException ex) {
            return fail(model, tempFile, "下载超时");
        } catch (InterruptedException ex) {
            Thread.currentThread().interrupt();
            return fail(model, tempFile, "下载被中断");
        } catch (IOException ex) {
            return fail(model, tempFile, "无法连接下载源或写入临时文件失败（" + ex.getClass().getSimpleName() + "）");
        } catch (RuntimeException ex) {
            return fail(model, tempFile, "下载处理异常（" + ex.getClass().getSimpleName() + "）");
        } finally {
            if (!success) {
                deleteTempQuietly(tempFile);
            }
        }
    }

    private URI resolveUri(AuthorizedModel model, ServerSettings settings) {
        String raw = model.downloadUrl() == null ? "" : model.downloadUrl().trim();
        if (raw.isEmpty()) {
            return null;
        }
        try {
            if (model.requiresApiKey()) {
                String base = settings.apiBaseUrl();
                if (base.isEmpty()) {
                    return null;
                }
                URI baseUri = new URI(base);
                URI target;
                if (raw.startsWith("/")) {
                    target = new URI(base + raw);
                } else {
                    target = new URI(raw);
                    if (!sameOrigin(baseUri, target)) {
                        // Never send X-API-Key to a different origin even if a backend response contains one.
                        return null;
                    }
                }
                if (!"http".equalsIgnoreCase(target.getScheme()) && !"https".equalsIgnoreCase(target.getScheme())) {
                    return null;
                }
                if (target.getHost() == null || !sameOrigin(baseUri, target)) {
                    return null;
                }
                return target;
            }
            URI target = new URI(raw);
            String scheme = target.getScheme();
            if (!("http".equalsIgnoreCase(scheme) || "https".equalsIgnoreCase(scheme))
                    || target.getHost() == null
                    || target.getRawUserInfo() != null) {
                return null;
            }
            return target;
        } catch (URISyntaxException | IllegalArgumentException ex) {
            return null;
        }
    }

    private static boolean sameOrigin(URI a, URI b) {
        return a.getScheme() != null
                && b.getScheme() != null
                && a.getScheme().equalsIgnoreCase(b.getScheme())
                && a.getHost() != null
                && a.getHost().equalsIgnoreCase(b.getHost())
                && effectivePort(a) == effectivePort(b);
    }

    private static int effectivePort(URI uri) {
        if (uri.getPort() != -1) {
            return uri.getPort();
        }
        return "https".equalsIgnoreCase(uri.getScheme()) ? 443 : 80;
    }

    private DownloadOutcome fail(AuthorizedModel model, Path tempFile, String message) {
        deleteTempQuietly(tempFile);
        log.warn("模型下载失败（已降级，不崩服） modelId=" + model.id() + " 原因=" + message);
        return DownloadOutcome.failure(message);
    }

    private static void deleteTempQuietly(Path tempFile) {
        if (tempFile == null) {
            return;
        }
        try {
            Files.deleteIfExists(tempFile);
        } catch (IOException ignored) {
            // Best effort cleanup; temp files never replace the final managed file.
        }
    }

    private static MessageDigest sha256Digest() {
        try {
            return MessageDigest.getInstance("SHA-256");
        } catch (NoSuchAlgorithmException ex) {
            throw new IllegalStateException("SHA-256 unavailable", ex);
        }
    }

    @Override
    public void close() {
        if (closed.compareAndSet(false, true)) {
            executor.shutdownNow();
        }
    }
}
