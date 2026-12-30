package com.yesmodel.platform.server.config;

import com.electronwill.nightconfig.core.UnmodifiableConfig;
import java.net.URI;
import java.net.URISyntaxException;
import java.util.ArrayList;
import java.util.List;

/**
 * Immutable server-mod configuration read from config/ysm_platform_server.toml.
 * {@link #toString()} never includes the API key.
 */
public final class ServerSettings {
    public static final String KEY_API_BASE_URL = "api_base_url";
    public static final String KEY_API_KEY = "api_key";
    public static final String KEY_LOOKUP_TIMEOUT_SECONDS = "lookup_timeout_seconds";
    public static final String KEY_CACHE_SECONDS = "cache_seconds";
    public static final String KEY_FAILURE_CACHE_SECONDS = "failure_cache_seconds";
    public static final String KEY_MAX_CONCURRENT_REQUESTS = "max_concurrent_requests";
    public static final String KEY_MAX_QUEUED_REQUESTS = "max_queued_requests";
    public static final String KEY_NOTIFY_OPS = "notify_ops";
    public static final String KEY_REQUIRE_ONLINE_MODE = "require_online_mode";
    public static final String KEY_AUTO_DOWNLOAD_MODELS = "auto_download_models";
    public static final String KEY_AUTO_AUTH_ENABLED = "auto_auth_enabled";
    public static final String KEY_AUTO_RELOAD_ENABLED = "auto_reload_enabled";
    public static final String KEY_KEEP_UNREFERENCED_MODELS = "keep_unreferenced_models";
    public static final String KEY_DOWNLOAD_TIMEOUT_SECONDS = "download_timeout_seconds";
    public static final String KEY_MAX_MODEL_SIZE_MB = "max_model_size_mb";
    public static final String KEY_RELOAD_DEBOUNCE_MS = "reload_debounce_ms";
    public static final String KEY_RELOAD_TIMEOUT_SECONDS = "reload_timeout_seconds";
    public static final String KEY_AUTO_CLEANUP_ENABLED = "auto_cleanup_enabled";
    public static final String KEY_CLEANUP_GRACE_DAYS = "cleanup_grace_days";
    public static final String KEY_CLEANUP_CHECK_INTERVAL_HOURS = "cleanup_check_interval_hours";
    public static final String KEY_CLEANUP_ON_SERVER_STOP = "cleanup_on_server_stop";

    public static final String DEFAULT_API_BASE_URL = "";
    public static final String DEFAULT_API_KEY = "";
    public static final int DEFAULT_LOOKUP_TIMEOUT_SECONDS = 3;
    public static final int DEFAULT_CACHE_SECONDS = 300;
    public static final int DEFAULT_FAILURE_CACHE_SECONDS = 15;
    public static final int DEFAULT_MAX_CONCURRENT_REQUESTS = 2;
    public static final int DEFAULT_MAX_QUEUED_REQUESTS = 32;
    public static final boolean DEFAULT_NOTIFY_OPS = true;
    public static final boolean DEFAULT_REQUIRE_ONLINE_MODE = true;
    public static final boolean DEFAULT_AUTO_DOWNLOAD_MODELS = true;
    public static final boolean DEFAULT_AUTO_AUTH_ENABLED = true;
    public static final boolean DEFAULT_AUTO_RELOAD_ENABLED = true;
    public static final boolean DEFAULT_KEEP_UNREFERENCED_MODELS = false;
    public static final int DEFAULT_DOWNLOAD_TIMEOUT_SECONDS = 60;
    public static final int DEFAULT_MAX_MODEL_SIZE_MB = 100;
    public static final int DEFAULT_RELOAD_DEBOUNCE_MS = 1000;
    public static final int DEFAULT_RELOAD_TIMEOUT_SECONDS = 30;
    public static final boolean DEFAULT_AUTO_CLEANUP_ENABLED = true;
    public static final double DEFAULT_CLEANUP_GRACE_DAYS = 3.0;
    public static final double DEFAULT_CLEANUP_CHECK_INTERVAL_HOURS = 6.0;
    public static final boolean DEFAULT_CLEANUP_ON_SERVER_STOP = false;

    private final String apiBaseUrl;
    private final String apiKey;
    private final int lookupTimeoutSeconds;
    private final int cacheSeconds;
    private final int failureCacheSeconds;
    private final int maxConcurrentRequests;
    private final int maxQueuedRequests;
    private final boolean notifyOps;
    private final boolean requireOnlineMode;
    private final boolean autoDownloadModels;
    private final boolean autoAuthEnabled;
    private final boolean autoReloadEnabled;
    private final boolean keepUnreferencedModels;
    private final int downloadTimeoutSeconds;
    private final int maxModelSizeMb;
    private final int reloadDebounceMs;
    private final int reloadTimeoutSeconds;
    private final boolean autoCleanupEnabled;
    private final double cleanupGraceDays;
    private final double cleanupCheckIntervalHours;
    private final boolean cleanupOnServerStop;
    private final List<String> problems;

    private ServerSettings(
            String apiBaseUrl,
            String apiKey,
            int lookupTimeoutSeconds,
            int cacheSeconds,
            int failureCacheSeconds,
            int maxConcurrentRequests,
            int maxQueuedRequests,
            boolean notifyOps,
            boolean requireOnlineMode,
            boolean autoDownloadModels,
            boolean autoAuthEnabled,
            boolean autoReloadEnabled,
            boolean keepUnreferencedModels,
            int downloadTimeoutSeconds,
            int maxModelSizeMb,
            int reloadDebounceMs,
            int reloadTimeoutSeconds,
            boolean autoCleanupEnabled,
            double cleanupGraceDays,
            double cleanupCheckIntervalHours,
            boolean cleanupOnServerStop,
            List<String> problems) {
        this.apiBaseUrl = apiBaseUrl;
        this.apiKey = apiKey;
        this.lookupTimeoutSeconds = lookupTimeoutSeconds;
        this.cacheSeconds = cacheSeconds;
        this.failureCacheSeconds = failureCacheSeconds;
        this.maxConcurrentRequests = maxConcurrentRequests;
        this.maxQueuedRequests = maxQueuedRequests;
        this.notifyOps = notifyOps;
        this.requireOnlineMode = requireOnlineMode;
        this.autoDownloadModels = autoDownloadModels;
        this.autoAuthEnabled = autoAuthEnabled;
        this.autoReloadEnabled = autoReloadEnabled;
        this.keepUnreferencedModels = keepUnreferencedModels;
        this.downloadTimeoutSeconds = downloadTimeoutSeconds;
        this.maxModelSizeMb = maxModelSizeMb;
        this.reloadDebounceMs = reloadDebounceMs;
        this.reloadTimeoutSeconds = reloadTimeoutSeconds;
        this.autoCleanupEnabled = autoCleanupEnabled;
        this.cleanupGraceDays = cleanupGraceDays;
        this.cleanupCheckIntervalHours = cleanupCheckIntervalHours;
        this.cleanupOnServerStop = cleanupOnServerStop;
        this.problems = List.copyOf(problems);
    }

    /** Safe defaults: remote lookup disabled, online-mode guard enabled, op notices enabled. */
    public static ServerSettings safeDefaults(List<String> extraProblems) {
        return new ServerSettings(
                DEFAULT_API_BASE_URL,
                DEFAULT_API_KEY,
                DEFAULT_LOOKUP_TIMEOUT_SECONDS,
                DEFAULT_CACHE_SECONDS,
                DEFAULT_FAILURE_CACHE_SECONDS,
                DEFAULT_MAX_CONCURRENT_REQUESTS,
                DEFAULT_MAX_QUEUED_REQUESTS,
                DEFAULT_NOTIFY_OPS,
                DEFAULT_REQUIRE_ONLINE_MODE,
                DEFAULT_AUTO_DOWNLOAD_MODELS,
                DEFAULT_AUTO_AUTH_ENABLED,
                DEFAULT_AUTO_RELOAD_ENABLED,
                DEFAULT_KEEP_UNREFERENCED_MODELS,
                DEFAULT_DOWNLOAD_TIMEOUT_SECONDS,
                DEFAULT_MAX_MODEL_SIZE_MB,
                DEFAULT_RELOAD_DEBOUNCE_MS,
                DEFAULT_RELOAD_TIMEOUT_SECONDS,
                DEFAULT_AUTO_CLEANUP_ENABLED,
                DEFAULT_CLEANUP_GRACE_DAYS,
                DEFAULT_CLEANUP_CHECK_INTERVAL_HOURS,
                DEFAULT_CLEANUP_ON_SERVER_STOP,
                extraProblems == null ? List.of() : extraProblems);
    }

    /** Parses settings from any NightConfig view; invalid values fall back safely and produce key-name-only problems. */
    public static ServerSettings from(UnmodifiableConfig config) {
        List<String> problems = new ArrayList<>();
        String apiBaseUrl = parseBaseUrl(config, problems);
        String apiKey = parseApiKey(config, problems);
        int timeout = readInt(config, KEY_LOOKUP_TIMEOUT_SECONDS, DEFAULT_LOOKUP_TIMEOUT_SECONDS, 1, 60, problems);
        int cache = readInt(config, KEY_CACHE_SECONDS, DEFAULT_CACHE_SECONDS, 0, 86400, problems);
        int failureCache = readInt(config, KEY_FAILURE_CACHE_SECONDS, DEFAULT_FAILURE_CACHE_SECONDS, 0, 3600, problems);
        int maxConcurrent = readInt(config, KEY_MAX_CONCURRENT_REQUESTS, DEFAULT_MAX_CONCURRENT_REQUESTS, 1, 16, problems);
        int maxQueued = readInt(config, KEY_MAX_QUEUED_REQUESTS, DEFAULT_MAX_QUEUED_REQUESTS, 0, 1024, problems);
        boolean notifyOps = readBoolean(config, KEY_NOTIFY_OPS, DEFAULT_NOTIFY_OPS, problems);
        boolean requireOnline = readBoolean(config, KEY_REQUIRE_ONLINE_MODE, DEFAULT_REQUIRE_ONLINE_MODE, problems);
        boolean autoDownload = readBoolean(config, KEY_AUTO_DOWNLOAD_MODELS, DEFAULT_AUTO_DOWNLOAD_MODELS, problems);
        boolean autoAuth = readBoolean(config, KEY_AUTO_AUTH_ENABLED, DEFAULT_AUTO_AUTH_ENABLED, problems);
        boolean autoReload = readBoolean(config, KEY_AUTO_RELOAD_ENABLED, DEFAULT_AUTO_RELOAD_ENABLED, problems);
        boolean keepUnreferenced = readBoolean(
                config, KEY_KEEP_UNREFERENCED_MODELS, DEFAULT_KEEP_UNREFERENCED_MODELS, problems);
        int downloadTimeout = readInt(
                config, KEY_DOWNLOAD_TIMEOUT_SECONDS, DEFAULT_DOWNLOAD_TIMEOUT_SECONDS, 5, 600, problems);
        int maxModelSize = readInt(config, KEY_MAX_MODEL_SIZE_MB, DEFAULT_MAX_MODEL_SIZE_MB, 1, 1024, problems);
        int reloadDebounce = readInt(config, KEY_RELOAD_DEBOUNCE_MS, DEFAULT_RELOAD_DEBOUNCE_MS, 0, 30000, problems);
        int reloadTimeout = readInt(
                config, KEY_RELOAD_TIMEOUT_SECONDS, DEFAULT_RELOAD_TIMEOUT_SECONDS, 5, 300, problems);
        boolean autoCleanup = readBoolean(config, KEY_AUTO_CLEANUP_ENABLED, DEFAULT_AUTO_CLEANUP_ENABLED, problems);
        double cleanupGraceDays = readDouble(
                config, KEY_CLEANUP_GRACE_DAYS, DEFAULT_CLEANUP_GRACE_DAYS, 0.0, 3650.0, problems);
        double cleanupCheckIntervalHours = readDouble(
                config, KEY_CLEANUP_CHECK_INTERVAL_HOURS, DEFAULT_CLEANUP_CHECK_INTERVAL_HOURS, 0.0001, 168.0, problems);
        boolean cleanupOnServerStop = readBoolean(
                config, KEY_CLEANUP_ON_SERVER_STOP, DEFAULT_CLEANUP_ON_SERVER_STOP, problems);
        return new ServerSettings(
                apiBaseUrl,
                apiKey,
                timeout,
                cache,
                failureCache,
                maxConcurrent,
                maxQueued,
                notifyOps,
                requireOnline,
                autoDownload,
                autoAuth,
                autoReload,
                keepUnreferenced,
                downloadTimeout,
                maxModelSize,
                reloadDebounce,
                reloadTimeout,
                autoCleanup,
                cleanupGraceDays,
                cleanupCheckIntervalHours,
                cleanupOnServerStop,
                problems);
    }

    private static String parseBaseUrl(UnmodifiableConfig config, List<String> problems) {
        Object raw = config.get(KEY_API_BASE_URL);
        if (raw == null) {
            return DEFAULT_API_BASE_URL;
        }
        if (!(raw instanceof String text)) {
            problems.add(KEY_API_BASE_URL + " 应为字符串，已禁用后端查询");
            return "";
        }
        String trimmed = text.trim();
        if (trimmed.isEmpty()) {
            return "";
        }
        if (trimmed.chars().anyMatch(c -> Character.isWhitespace(c) || Character.isISOControl(c))) {
            problems.add(KEY_API_BASE_URL + " 含空白或控制字符，已禁用后端查询");
            return "";
        }
        try {
            URI uri = new URI(trimmed);
            String scheme = uri.getScheme();
            boolean httpScheme = "http".equalsIgnoreCase(scheme) || "https".equalsIgnoreCase(scheme);
            if (!httpScheme
                    || uri.getHost() == null
                    || uri.getHost().isEmpty()
                    || uri.getRawUserInfo() != null
                    || uri.getRawQuery() != null
                    || uri.getRawFragment() != null) {
                problems.add(KEY_API_BASE_URL + " 非法（仅支持不带 query / fragment / 用户信息的 http/https 绝对地址），已禁用后端查询");
                return "";
            }
        } catch (URISyntaxException ex) {
            problems.add(KEY_API_BASE_URL + " 非法（仅支持不带 query / fragment / 用户信息的 http/https 绝对地址），已禁用后端查询");
            return "";
        }
        String normalized = trimmed;
        while (normalized.endsWith("/")) {
            normalized = normalized.substring(0, normalized.length() - 1);
        }
        return normalized;
    }

    private static String parseApiKey(UnmodifiableConfig config, List<String> problems) {
        Object raw = config.get(KEY_API_KEY);
        if (raw == null) {
            return DEFAULT_API_KEY;
        }
        if (!(raw instanceof String text)) {
            problems.add(KEY_API_KEY + " 应为字符串，已忽略并禁用后端查询");
            return "";
        }
        String trimmed = text.trim();
        if (trimmed.isEmpty()) {
            return "";
        }
        for (int i = 0; i < trimmed.length(); i++) {
            char c = trimmed.charAt(i);
            if (Character.isWhitespace(c) || Character.isISOControl(c)) {
                problems.add(KEY_API_KEY + " 含空白或控制字符，已忽略并禁用后端查询");
                return "";
            }
        }
        return trimmed;
    }

    private static int readInt(UnmodifiableConfig config, String key, int defaultValue, int min, int max, List<String> problems) {
        Object raw = config.get(key);
        if (raw == null) {
            return defaultValue;
        }
        Integer parsed = null;
        if (raw instanceof Number number) {
            double value = number.doubleValue();
            if (!Double.isNaN(value)
                    && !Double.isInfinite(value)
                    && value == Math.rint(value)
                    && value >= Integer.MIN_VALUE
                    && value <= Integer.MAX_VALUE) {
                parsed = (int) value;
            }
        } else if (raw instanceof String text) {
            try {
                parsed = Integer.parseInt(text.trim());
            } catch (NumberFormatException ignored) {
                parsed = null;
            }
        }
        if (parsed == null) {
            problems.add(key + " 不是整数，已使用默认值 " + defaultValue);
            return defaultValue;
        }
        if (parsed < min || parsed > max) {
            problems.add(key + " 超出允许范围 " + min + ".." + max + "，已使用默认值 " + defaultValue);
            return defaultValue;
        }
        return parsed;
    }

    private static boolean readBoolean(UnmodifiableConfig config, String key, boolean defaultValue, List<String> problems) {
        Object raw = config.get(key);
        if (raw == null) {
            return defaultValue;
        }
        if (raw instanceof Boolean value) {
            return value;
        }
        problems.add(key + " 应为 true / false，已使用默认值 " + defaultValue);
        return defaultValue;
    }

    private static double readDouble(
            UnmodifiableConfig config, String key, double defaultValue, double min, double max, List<String> problems) {
        Object raw = config.get(key);
        if (raw == null) {
            return defaultValue;
        }
        Double parsed = null;
        if (raw instanceof Number number) {
            double value = number.doubleValue();
            if (!Double.isNaN(value) && !Double.isInfinite(value)) {
                parsed = value;
            }
        } else if (raw instanceof String text) {
            try {
                double value = Double.parseDouble(text.trim());
                if (!Double.isNaN(value) && !Double.isInfinite(value)) {
                    parsed = value;
                }
            } catch (NumberFormatException ignored) {
                parsed = null;
            }
        }
        if (parsed == null) {
            problems.add(key + " 不是有效数字，已使用默认值 " + defaultValue);
            return defaultValue;
        }
        if (parsed < min || parsed > max) {
            problems.add(key + " 超出允许范围 " + min + ".." + max + "，已使用默认值 " + defaultValue);
            return defaultValue;
        }
        return parsed;
    }

    public String apiBaseUrl() {
        return apiBaseUrl;
    }

    /** Only for HTTP X-API-Key header construction; never log or include in toString. */
    public String apiKey() {
        return apiKey;
    }

    public boolean apiKeyConfigured() {
        return !apiKey.isEmpty();
    }

    public boolean remoteEnabled() {
        return !apiBaseUrl.isEmpty() && !apiKey.isEmpty();
    }

    public String remoteDisabledReason() {
        if (apiBaseUrl.isEmpty() && apiKey.isEmpty()) {
            return "未配置 api_base_url 与 api_key";
        }
        if (apiBaseUrl.isEmpty()) {
            return "api_base_url 未配置或非法";
        }
        if (apiKey.isEmpty()) {
            return "api_key 未配置或非法";
        }
        return "未启用";
    }

    public int lookupTimeoutSeconds() {
        return lookupTimeoutSeconds;
    }

    public int cacheSeconds() {
        return cacheSeconds;
    }

    public int failureCacheSeconds() {
        return failureCacheSeconds;
    }

    public int maxConcurrentRequests() {
        return maxConcurrentRequests;
    }

    public int maxQueuedRequests() {
        return maxQueuedRequests;
    }

    public boolean notifyOps() {
        return notifyOps;
    }

    public boolean requireOnlineMode() {
        return requireOnlineMode;
    }

    public boolean autoDownloadModels() {
        return autoDownloadModels;
    }

    public boolean autoAuthEnabled() {
        return autoAuthEnabled;
    }

    public boolean autoReloadEnabled() {
        return autoReloadEnabled;
    }

    public boolean keepUnreferencedModels() {
        return keepUnreferencedModels;
    }

    public int downloadTimeoutSeconds() {
        return downloadTimeoutSeconds;
    }

    public int maxModelSizeMb() {
        return maxModelSizeMb;
    }

    public long maxModelSizeBytes() {
        return maxModelSizeMb * 1024L * 1024L;
    }

    public int reloadDebounceMs() {
        return reloadDebounceMs;
    }

    public int reloadTimeoutSeconds() {
        return reloadTimeoutSeconds;
    }

    public boolean autoCleanupEnabled() {
        return autoCleanupEnabled;
    }

    public double cleanupGraceDays() {
        return cleanupGraceDays;
    }

    public long cleanupGraceMillis() {
        return Math.max(0L, Math.round(cleanupGraceDays * 86_400_000.0d));
    }

    public double cleanupCheckIntervalHours() {
        return cleanupCheckIntervalHours;
    }

    public long cleanupCheckIntervalMillis() {
        return Math.max(100L, Math.round(cleanupCheckIntervalHours * 3_600_000.0d));
    }

    public boolean cleanupOnServerStop() {
        return cleanupOnServerStop;
    }

    public List<String> problems() {
        return problems;
    }

    @Override
    public String toString() {
        return "ServerSettings{"
                + "apiBaseUrl='" + apiBaseUrl + '\''
                + ", apiKey='***'"
                + ", lookupTimeoutSeconds=" + lookupTimeoutSeconds
                + ", cacheSeconds=" + cacheSeconds
                + ", failureCacheSeconds=" + failureCacheSeconds
                + ", maxConcurrentRequests=" + maxConcurrentRequests
                + ", maxQueuedRequests=" + maxQueuedRequests
                + ", notifyOps=" + notifyOps
                + ", requireOnlineMode=" + requireOnlineMode
                + ", autoDownloadModels=" + autoDownloadModels
                + ", autoAuthEnabled=" + autoAuthEnabled
                + ", autoReloadEnabled=" + autoReloadEnabled
                + ", keepUnreferencedModels=" + keepUnreferencedModels
                + ", downloadTimeoutSeconds=" + downloadTimeoutSeconds
                + ", maxModelSizeMb=" + maxModelSizeMb
                + ", reloadDebounceMs=" + reloadDebounceMs
                + ", reloadTimeoutSeconds=" + reloadTimeoutSeconds
                + ", autoCleanupEnabled=" + autoCleanupEnabled
                + ", cleanupGraceDays=" + cleanupGraceDays
                + ", cleanupCheckIntervalHours=" + cleanupCheckIntervalHours
                + ", cleanupOnServerStop=" + cleanupOnServerStop
                + ", problems=" + problems.size()
                + '}';
    }
}
