package com.yesmodel.platform.server.config;

import java.net.URI;
import java.net.URISyntaxException;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.logging.Level;
import org.bukkit.configuration.Configuration;

/**
 * 从 config.yml 读取并校验插件配置。不可变；{@link #toString()} 永不包含 api-key。
 */
public final class PluginSettings {
    public static final String DEFAULT_BASE_URL = "";
    public static final String DEFAULT_API_KEY = "";
    public static final int DEFAULT_LOOKUP_TIMEOUT_SECONDS = 3;
    public static final int DEFAULT_CACHE_SECONDS = 300;
    public static final int DEFAULT_FAILURE_CACHE_SECONDS = 15;
    public static final boolean DEFAULT_NOTIFY_PLAYER = true;
    public static final boolean DEFAULT_TRIGGER_CLIENT_SYNC = false;
    public static final int DEFAULT_MAX_CONCURRENT_REQUESTS = 2;
    public static final int DEFAULT_MAX_QUEUED_REQUESTS = 32;
    public static final String DEFAULT_LOG_LEVEL = "INFO";

    private final String apiBaseUrl;
    private final String apiKey;
    private final int lookupTimeoutSeconds;
    private final int cacheSeconds;
    private final int failureCacheSeconds;
    private final boolean notifyPlayer;
    private final boolean triggerClientSync;
    private final int maxConcurrentRequests;
    private final int maxQueuedRequests;
    private final Level logLevel;
    private final List<String> commandTemplates;
    private final List<String> problems;

    private PluginSettings(
            String apiBaseUrl,
            String apiKey,
            int lookupTimeoutSeconds,
            int cacheSeconds,
            int failureCacheSeconds,
            boolean notifyPlayer,
            boolean triggerClientSync,
            int maxConcurrentRequests,
            int maxQueuedRequests,
            Level logLevel,
            List<String> commandTemplates,
            List<String> problems) {
        this.apiBaseUrl = apiBaseUrl;
        this.apiKey = apiKey;
        this.lookupTimeoutSeconds = lookupTimeoutSeconds;
        this.cacheSeconds = cacheSeconds;
        this.failureCacheSeconds = failureCacheSeconds;
        this.notifyPlayer = notifyPlayer;
        this.triggerClientSync = triggerClientSync;
        this.maxConcurrentRequests = maxConcurrentRequests;
        this.maxQueuedRequests = maxQueuedRequests;
        this.logLevel = logLevel;
        this.commandTemplates = List.copyOf(commandTemplates);
        this.problems = List.copyOf(problems);
    }

    /** 解析配置；非法项回退到安全默认值并记录到 {@link #problems()}（不含任何密钥值）。 */
    public static PluginSettings from(Configuration config) {
        List<String> problems = new ArrayList<>();
        String apiBaseUrl = parseBaseUrl(config, problems);
        String apiKey = parseApiKey(config, problems);
        int timeout = readInt(config, "lookup-timeout-seconds", DEFAULT_LOOKUP_TIMEOUT_SECONDS, 1, 60, problems);
        int cacheSeconds = readInt(config, "cache-seconds", DEFAULT_CACHE_SECONDS, 0, 86400, problems);
        int failureCacheSeconds = readInt(config, "failure-cache-seconds", DEFAULT_FAILURE_CACHE_SECONDS, 0, 3600, problems);
        boolean notifyPlayer = readBoolean(config, "notify-player", DEFAULT_NOTIFY_PLAYER, problems);
        boolean triggerClientSync = readBoolean(config, "trigger-client-sync", DEFAULT_TRIGGER_CLIENT_SYNC, problems);
        int maxConcurrent = readInt(config, "max-concurrent-requests", DEFAULT_MAX_CONCURRENT_REQUESTS, 1, 16, problems);
        int maxQueued = readInt(config, "max-queued-requests", DEFAULT_MAX_QUEUED_REQUESTS, 0, 1024, problems);
        Level logLevel = parseLogLevel(config, problems);
        List<String> templates = parseCommandTemplates(config, problems);
        return new PluginSettings(
                apiBaseUrl,
                apiKey,
                timeout,
                cacheSeconds,
                failureCacheSeconds,
                notifyPlayer,
                triggerClientSync,
                maxConcurrent,
                maxQueued,
                logLevel,
                templates,
                problems);
    }

    private static String parseBaseUrl(Configuration config, List<String> problems) {
        Object raw = config.get("api-base-url");
        if (raw == null) {
            return DEFAULT_BASE_URL;
        }
        if (!(raw instanceof String text)) {
            problems.add("api-base-url 应为字符串，已禁用后端查询");
            return "";
        }
        String trimmed = text.trim();
        if (trimmed.isEmpty()) {
            return "";
        }
        if (trimmed.chars().anyMatch(c -> Character.isWhitespace(c) || Character.isISOControl(c))) {
            problems.add("api-base-url 含空白或控制字符，已禁用后端查询");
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
                problems.add("api-base-url 非法（仅支持不带 query / fragment / 用户信息的 http/https 绝对地址），已禁用后端查询");
                return "";
            }
        } catch (URISyntaxException ex) {
            problems.add("api-base-url 非法（仅支持不带 query / fragment / 用户信息的 http/https 绝对地址），已禁用后端查询");
            return "";
        }
        String normalized = trimmed;
        while (normalized.endsWith("/")) {
            normalized = normalized.substring(0, normalized.length() - 1);
        }
        return normalized;
    }

    private static String parseApiKey(Configuration config, List<String> problems) {
        Object raw = config.get("api-key");
        if (raw == null) {
            return DEFAULT_API_KEY;
        }
        if (!(raw instanceof String text)) {
            problems.add("api-key 应为字符串，已忽略并禁用后端查询");
            return "";
        }
        String trimmed = text.trim();
        if (trimmed.isEmpty()) {
            return "";
        }
        for (int i = 0; i < trimmed.length(); i++) {
            char c = trimmed.charAt(i);
            if (Character.isWhitespace(c) || Character.isISOControl(c)) {
                problems.add("api-key 含空白或控制字符，已忽略并禁用后端查询");
                return "";
            }
        }
        return trimmed;
    }

    private static int readInt(Configuration config, String key, int defaultValue, int min, int max, List<String> problems) {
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

    private static boolean readBoolean(Configuration config, String key, boolean defaultValue, List<String> problems) {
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

    private static Level parseLogLevel(Configuration config, List<String> problems) {
        Object raw = config.get("log-level");
        if (raw == null) {
            return Level.INFO;
        }
        if (!(raw instanceof String text)) {
            problems.add("log-level 应为字符串，已使用默认值 " + DEFAULT_LOG_LEVEL);
            return Level.INFO;
        }
        String normalized = text.trim().toUpperCase(Locale.ROOT);
        switch (normalized) {
            case "WARN":
                return Level.WARNING;
            case "DEBUG":
                return Level.FINE;
            case "TRACE":
                return Level.FINEST;
            default:
                break;
        }
        try {
            return Level.parse(normalized);
        } catch (IllegalArgumentException ex) {
            problems.add("log-level 非法，已使用默认值 " + DEFAULT_LOG_LEVEL);
            return Level.INFO;
        }
    }

    private static List<String> parseCommandTemplates(Configuration config, List<String> problems) {
        Object raw = config.get("command-templates");
        if (raw == null) {
            return List.of();
        }
        if (!(raw instanceof List<?> list)) {
            problems.add("command-templates 应为列表，已忽略（不执行任何外部命令）");
            return List.of();
        }
        List<String> result = new ArrayList<>();
        for (int index = 0; index < list.size(); index++) {
            Object item = list.get(index);
            if (!(item instanceof String text)) {
                problems.add("command-templates[" + index + "] 不是字符串，已忽略");
                continue;
            }
            String command = text.trim();
            while (command.startsWith("/")) {
                command = command.substring(1).trim();
            }
            if (command.isEmpty()) {
                continue;
            }
            if (!isAllowedTemplate(command)) {
                problems.add("command-templates[" + index + "] 含控制字符、超长或非法占位符（仅支持 {player} 与 {uuid}），已忽略");
                continue;
            }
            result.add(command);
        }
        return result;
    }

    private static boolean isAllowedTemplate(String command) {
        if (command.length() > 512) {
            return false;
        }
        for (int i = 0; i < command.length(); i++) {
            char c = command.charAt(i);
            if (Character.isISOControl(c) || c == '\u00a7') {
                return false;
            }
            if (c == '}') {
                return false;
            }
            if (c == '{') {
                int end = command.indexOf('}', i + 1);
                if (end < 0) {
                    return false;
                }
                String token = command.substring(i, end + 1);
                if (!token.equals("{player}") && !token.equals("{uuid}")) {
                    return false;
                }
                i = end;
            }
        }
        return true;
    }

    public String apiBaseUrl() {
        return apiBaseUrl;
    }

    /** 仅供 HTTP 客户端构造 X-API-Key 请求头；任何日志、命令输出、toString 都不得使用此值。 */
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
            return "未配置 api-base-url 与 api-key";
        }
        if (apiBaseUrl.isEmpty()) {
            return "api-base-url 未配置或非法";
        }
        if (apiKey.isEmpty()) {
            return "api-key 未配置或非法";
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

    public boolean notifyPlayer() {
        return notifyPlayer;
    }

    public boolean triggerClientSync() {
        return triggerClientSync;
    }

    public int maxConcurrentRequests() {
        return maxConcurrentRequests;
    }

    public int maxQueuedRequests() {
        return maxQueuedRequests;
    }

    public Level logLevel() {
        return logLevel;
    }

    public List<String> commandTemplates() {
        return commandTemplates;
    }

    /** 配置校验提示，按出现顺序；不含 api-key 原文。 */
    public List<String> problems() {
        return problems;
    }

    @Override
    public String toString() {
        return "PluginSettings{"
                + "apiBaseUrl='" + apiBaseUrl + '\''
                + ", apiKey='***'"
                + ", lookupTimeoutSeconds=" + lookupTimeoutSeconds
                + ", cacheSeconds=" + cacheSeconds
                + ", failureCacheSeconds=" + failureCacheSeconds
                + ", notifyPlayer=" + notifyPlayer
                + ", triggerClientSync=" + triggerClientSync
                + ", maxConcurrentRequests=" + maxConcurrentRequests
                + ", maxQueuedRequests=" + maxQueuedRequests
                + ", logLevel=" + logLevel.getName()
                + ", commandTemplateCount=" + commandTemplates.size()
                + ", problems=" + problems.size()
                + '}';
    }
}
