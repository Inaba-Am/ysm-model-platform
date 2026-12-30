package com.yesmodel.platform.server.config;

import com.electronwill.nightconfig.core.CommentedConfig;
import com.electronwill.nightconfig.core.file.CommentedFileConfig;
import com.electronwill.nightconfig.toml.TomlFormat;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.LinkedHashMap;
import java.util.Map;

/**
 * Loads/creates/reloads the mod's TOML config (config/ysm_platform_server.toml).
 * Uses NightConfig bundled with Forge; no Forge bootstrap is required for parsing, so it is unit-testable.
 */
public final class SettingsStore {
    private static final Map<String, Object> DEFAULTS = new LinkedHashMap<>();
    private static final Map<String, String> COMMENTS = new LinkedHashMap<>();

    static {
        DEFAULTS.put(ServerSettings.KEY_API_BASE_URL, ServerSettings.DEFAULT_API_BASE_URL);
        COMMENTS.put(
                ServerSettings.KEY_API_BASE_URL,
                "平台后端根地址（http/https 绝对地址，可带路径前缀，不带 query/fragment/用户信息）。留空 = 不启用后端查询（安全默认）。");
        DEFAULTS.put(ServerSettings.KEY_API_KEY, ServerSettings.DEFAULT_API_KEY);
        COMMENTS.put(
                ServerSettings.KEY_API_KEY,
                "平台管理员后台生成的 API Key（ysm_ 开头）。仅保存在本服务端配置文件与 X-API-Key 请求头；日志/命令输出永不显示。留空 = 不启用后端查询。切勿提交或公开。");
        DEFAULTS.put(ServerSettings.KEY_LOOKUP_TIMEOUT_SECONDS, ServerSettings.DEFAULT_LOOKUP_TIMEOUT_SECONDS);
        COMMENTS.put(ServerSettings.KEY_LOOKUP_TIMEOUT_SECONDS, "单次后端查询超时（秒），允许 1..60。");
        DEFAULTS.put(ServerSettings.KEY_CACHE_SECONDS, ServerSettings.DEFAULT_CACHE_SECONDS);
        COMMENTS.put(ServerSettings.KEY_CACHE_SECONDS, "成功查询结果按 UUID 缓存时长（秒），允许 0..86400；0 = 不缓存。");
        DEFAULTS.put(ServerSettings.KEY_FAILURE_CACHE_SECONDS, ServerSettings.DEFAULT_FAILURE_CACHE_SECONDS);
        COMMENTS.put(ServerSettings.KEY_FAILURE_CACHE_SECONDS, "失败结果短缓存时长（秒），允许 0..3600；减少后端故障时重复请求与刷屏日志。");
        DEFAULTS.put(ServerSettings.KEY_MAX_CONCURRENT_REQUESTS, ServerSettings.DEFAULT_MAX_CONCURRENT_REQUESTS);
        COMMENTS.put(ServerSettings.KEY_MAX_CONCURRENT_REQUESTS, "异步 HTTP 最大并发线程数，允许 1..16。");
        DEFAULTS.put(ServerSettings.KEY_MAX_QUEUED_REQUESTS, ServerSettings.DEFAULT_MAX_QUEUED_REQUESTS);
        COMMENTS.put(ServerSettings.KEY_MAX_QUEUED_REQUESTS, "等待队列容量，允许 0..1024；超过队列直接降级限流跳过，不缓存拒绝结果。");
        DEFAULTS.put(ServerSettings.KEY_NOTIFY_OPS, ServerSettings.DEFAULT_NOTIFY_OPS);
        COMMENTS.put(ServerSettings.KEY_NOTIFY_OPS, "进服查询成功后是否在聊天栏提示在线 OP（权限等级 >= 2）授权模型摘要；仅 OP 可见，不发给普通玩家，不广播。");
        DEFAULTS.put(ServerSettings.KEY_REQUIRE_ONLINE_MODE, ServerSettings.DEFAULT_REQUIRE_ONLINE_MODE);
        COMMENTS.put(
                ServerSettings.KEY_REQUIRE_ONLINE_MODE,
                "正版在线检查开关（默认 true = 安全）。true 且服务端 online-mode=false 时：明确警告并拒绝全部自动查询/管理员查询（不会伪造 UUID）。仅测试环境可显式设为 false（不推荐）。");
    }

    private final Path path;

    public SettingsStore(Path path) {
        this.path = path;
    }

    public Path path() {
        return path;
    }

    /**
     * Loads the TOML file; creates it with commented safe defaults when missing, and appends missing default keys
     * without overwriting existing values.
     */
    public ServerSettings loadOrCreate() throws ConfigLoadException {
        try {
            Path parent = path.toAbsolutePath().getParent();
            if (parent != null) {
                Files.createDirectories(parent);
            }
            boolean existed = Files.exists(path);
            CommentedFileConfig config = CommentedFileConfig.of(path, TomlFormat.instance());
            try {
                if (existed) {
                    config.load();
                }
                boolean changed = false;
                for (Map.Entry<String, Object> entry : DEFAULTS.entrySet()) {
                    if (!config.contains(entry.getKey())) {
                        config.set(entry.getKey(), entry.getValue());
                        config.setComment(entry.getKey(), COMMENTS.get(entry.getKey()));
                        changed = true;
                    }
                }
                if (!existed || changed) {
                    config.save();
                }
                return ServerSettings.from(config);
            } finally {
                config.close();
            }
        } catch (IOException | RuntimeException ex) {
            // Never include exception message here: a broken TOML line could contain the plain API key.
            throw new ConfigLoadException("无法读取或写入配置文件（" + ex.getClass().getSimpleName() + "）");
        }
    }

    /** Reloads from disk; malformed files throw ConfigLoadException so the caller can keep previous settings. */
    public ServerSettings reload() throws ConfigLoadException {
        return loadOrCreate();
    }

    /** Package-private helper for tests inspecting generated config comments/keys. */
    static Map<String, Object> defaultValues() {
        return new LinkedHashMap<>(DEFAULTS);
    }
}
