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
        DEFAULTS.put(ServerSettings.KEY_AUTO_DOWNLOAD_MODELS, ServerSettings.DEFAULT_AUTO_DOWNLOAD_MODELS);
        COMMENTS.put(
                ServerSettings.KEY_AUTO_DOWNLOAD_MODELS,
                "Phase 3B 核心开关（独立服务器建议开启；可关闭降级为只查询/同步已有模型）：进服或手动 sync 后自动把该玩家被授权且平台管理的模型下载、校验（.ysm/YSGP 头/大小/SHA-256）、原子写入服务端 YSM auth/ysm-platform/ 目录。不会覆盖或删除服主自己放的文件。");
        DEFAULTS.put(ServerSettings.KEY_AUTO_AUTH_ENABLED, ServerSettings.DEFAULT_AUTO_AUTH_ENABLED);
        COMMENTS.put(
                ServerSettings.KEY_AUTO_AUTH_ENABLED,
                "Phase 3B 核心开关（独立服务器建议开启；可关闭）：模型就绪后以服务端控制台权限调用 YSM 原生命令 /ysm auth <玩家名> add|remove \"<YSM模型ID>\" 绑定或撤销平台管理的模型；只操作平台记录的授权，不执行 all/clear，不碰服主手动授权。");
        DEFAULTS.put(ServerSettings.KEY_AUTO_RELOAD_ENABLED, ServerSettings.DEFAULT_AUTO_RELOAD_ENABLED);
        COMMENTS.put(
                ServerSettings.KEY_AUTO_RELOAD_ENABLED,
                "Phase 3B 核心开关（独立服务器建议开启；可关闭）：平台管理的模型文件新增/替换/删除后按批合并触发 YSM 原生 /ysm model reload（服务端控制台源，OP 级权限）；新模型就绪并刷新后再自动授权。关闭后需服主自行重载 YSM。");
        DEFAULTS.put(ServerSettings.KEY_KEEP_UNREFERENCED_MODELS, ServerSettings.DEFAULT_KEEP_UNREFERENCED_MODELS);
        COMMENTS.put(
                ServerSettings.KEY_KEEP_UNREFERENCED_MODELS,
                "无任何平台授权玩家引用平台管理的模型文件时：false（默认）= 删除清单内且位于 auth/ysm-platform/ 的平台管理文件；true = 保留文件与清单供以后复用/手动处理。任何情况下都不会删除服主自己放的文件。");
        DEFAULTS.put(ServerSettings.KEY_DOWNLOAD_TIMEOUT_SECONDS, ServerSettings.DEFAULT_DOWNLOAD_TIMEOUT_SECONDS);
        COMMENTS.put(ServerSettings.KEY_DOWNLOAD_TIMEOUT_SECONDS, "模型下载单次 HTTP 超时（秒），允许 5..600；下载在异步守护线程执行，不阻塞服务器主线程。");
        DEFAULTS.put(ServerSettings.KEY_MAX_MODEL_SIZE_MB, ServerSettings.DEFAULT_MAX_MODEL_SIZE_MB);
        COMMENTS.put(ServerSettings.KEY_MAX_MODEL_SIZE_MB, "允许下载/准备的最大模型文件大小（MB），允许 1..1024；超过后端声明或实际字节数即拒绝并删除临时文件。");
        DEFAULTS.put(ServerSettings.KEY_RELOAD_DEBOUNCE_MS, ServerSettings.DEFAULT_RELOAD_DEBOUNCE_MS);
        COMMENTS.put(ServerSettings.KEY_RELOAD_DEBOUNCE_MS, "YSM 重载批合并等待（毫秒），允许 0..30000；同批多个玩家/模型及短时间连续批次合并为一次 /ysm model reload。");
        DEFAULTS.put(ServerSettings.KEY_RELOAD_TIMEOUT_SECONDS, ServerSettings.DEFAULT_RELOAD_TIMEOUT_SECONDS);
        COMMENTS.put(ServerSettings.KEY_RELOAD_TIMEOUT_SECONDS, "等待 YSM 重载完成反馈的超时（秒），允许 5..300；超时或失败仅记录错误并降级，不崩服、不误记授权。");
        DEFAULTS.put(ServerSettings.KEY_AUTO_CLEANUP_ENABLED, ServerSettings.DEFAULT_AUTO_CLEANUP_ENABLED);
        COMMENTS.put(
                ServerSettings.KEY_AUTO_CLEANUP_ENABLED,
                "无人授权平台管理模型自动清理开关（默认 true）。false 时不执行自动删除（定时检查、玩家进服/退出、停服清理与 /ysmplatform cleanup run 均不删除任何模型；零引用模型仍可能进入 pending_cleanup 供查看但不会删除），已下载模型保留。只追踪本服务器来过/查询过的玩家，不代表全站注册用户。");
        DEFAULTS.put(ServerSettings.KEY_CLEANUP_GRACE_DAYS, ServerSettings.DEFAULT_CLEANUP_GRACE_DAYS);
        COMMENTS.put(
                ServerSettings.KEY_CLEANUP_GRACE_DAYS,
                "引用数变为 0 后的清理宽限期（天，默认 3，允许 0..3650，支持小数如 0.001 ≈ 86 秒用于测试；0 = 下次清理检查即可删除，仍不会在变为 0 的同一刻立即删除）。宽限期内恢复授权引用会取消待清理。");
        DEFAULTS.put(ServerSettings.KEY_CLEANUP_CHECK_INTERVAL_HOURS, ServerSettings.DEFAULT_CLEANUP_CHECK_INTERVAL_HOURS);
        COMMENTS.put(
                ServerSettings.KEY_CLEANUP_CHECK_INTERVAL_HOURS,
                "定时清理检查间隔（小时，默认 6，允许 0.0001..168，支持小数用于测试）；玩家进服/退出与管理员 cleanup run 也会触发已到期检查。实际删除仍必须等待宽限期到期并再次确认引用为 0。");
        DEFAULTS.put(ServerSettings.KEY_CLEANUP_ON_SERVER_STOP, ServerSettings.DEFAULT_CLEANUP_ON_SERVER_STOP);
        COMMENTS.put(
                ServerSettings.KEY_CLEANUP_ON_SERVER_STOP,
                "服务器正常停止时是否执行一次已到期清理（默认 false）；仅清理宽限期已到期的平台管理模型，仍遵循清单/引用/在线玩家 YSM 残留保护，不自动重载 YSM（下次启动扫描生效）。");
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
