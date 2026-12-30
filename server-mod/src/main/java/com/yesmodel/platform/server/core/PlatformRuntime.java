package com.yesmodel.platform.server.core;

import com.yesmodel.platform.server.config.ConfigLoadException;
import com.yesmodel.platform.server.config.ServerSettings;
import com.yesmodel.platform.server.config.SettingsStore;
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicBoolean;

/**
 * Dedicated-server runtime orchestration (no Forge/Minecraft classes):
 * config lifecycle, online-mode guard, join lookup, optional OP notices, reload and shutdown.
 *
 * <p>Phase 3A deliberately only queries/caches/logs/notifies operators. It never downloads or places model
 * files, never runs YSM commands, never auto-switches models and never opens any custom network channel.</p>
 */
public final class PlatformRuntime implements AutoCloseable {
    public static final String PREFIX = "[YSM 平台] ";
    static final long THROTTLED_LOG_INTERVAL_MILLIS = 60_000L;
    static final int MAX_NOTICE_MODELS = 8;

    @FunctionalInterface
    public interface GatewayFactory {
        LookupGateway create(ServerSettings settings, PlatformLog log);
    }

    private final SettingsStore store;
    private final PlatformLog log;
    private final ServerHost host;
    private final GatewayFactory gatewayFactory;
    private final ConcurrentHashMap<UUID, Long> lastThrottledLogAt = new ConcurrentHashMap<>();
    private final AtomicBoolean active = new AtomicBoolean(false);
    private volatile ServerSettings settings;
    private volatile LookupGateway gateway;
    private volatile boolean serverOnlineMode;
    private volatile boolean onlineModeAccepted;
    private volatile ModelSyncHandler modelSyncHandler;

    public PlatformRuntime(SettingsStore store, PlatformLog log, ServerHost host) {
        this(store, log, host, LookupService::new);
    }

    public PlatformRuntime(SettingsStore store, PlatformLog log, ServerHost host, GatewayFactory gatewayFactory) {
        this.store = store;
        this.log = log;
        this.host = host;
        this.gatewayFactory = gatewayFactory;
    }

    /** Loads config (creating a commented default file if missing) and activates lookup services. */
    public synchronized void initialize() {
        if (active.get()) {
            return;
        }
        ServerSettings loaded;
        try {
            loaded = store.loadOrCreate();
        } catch (ConfigLoadException ex) {
            log.error("读取配置文件失败，已使用安全默认值（后端查询未启用）：" + ex.getMessage());
            List<String> extra = new ArrayList<>();
            extra.add("配置文件读取失败，已使用安全默认值（后端查询未启用）；请修复 config/ysm_platform_server.toml 后执行 reload");
            loaded = ServerSettings.safeDefaults(extra);
        }
        applySettings(loaded);
        active.set(true);
        ModelSyncHandler handler = modelSyncHandler;
        if (handler != null) {
            try {
                handler.initialize();
            } catch (RuntimeException ex) {
                log.error("初始化模型同步服务失败（" + ex.getClass().getSimpleName() + "），已保留 Phase 3A 查询能力。");
            }
        }
    }

    private void applySettings(ServerSettings loaded) {
        boolean online = host.isOnlineMode();
        boolean accepted = !loaded.requireOnlineMode() || online;
        LookupGateway replacement = gatewayFactory.create(loaded, log);
        LookupGateway old = this.gateway;
        this.settings = loaded;
        this.serverOnlineMode = online;
        this.onlineModeAccepted = accepted;
        this.gateway = replacement;
        if (old != null) {
            old.close();
        }
        if (!accepted) {
            log.warn("检测到服务端 online-mode=false：不支持离线 UUID，仅正版在线；已拒绝自动查询与管理员查询（不会伪造玩家 UUID）。");
        } else if (!loaded.requireOnlineMode()) {
            log.warn("正版在线检查已关闭（require_online_mode=false），不推荐"
                    + (online ? "。" : "；且服务端为离线模式，将使用服务端生成的离线 UUID。"));
        }
        log.info(summary(loaded));
        for (String problem : loaded.problems()) {
            log.warn("配置提示：" + problem);
        }
    }

    /** Safe one-line config summary; never contains api_key. */
    public static String summary(ServerSettings settings) {
        String remote = settings.remoteEnabled()
                ? "后端查询=已启用（地址 " + settings.apiBaseUrl() + "，API Key 已配置且不显示）"
                : "后端查询=未启用（" + settings.remoteDisabledReason() + "）";
        return "ysm_platform_server 配置：" + remote
                + "，超时=" + settings.lookupTimeoutSeconds() + "s"
                + "，成功缓存=" + settings.cacheSeconds() + "s"
                + "，失败短缓存=" + settings.failureCacheSeconds() + "s"
                + "，并发=" + settings.maxConcurrentRequests()
                + "，队列=" + settings.maxQueuedRequests()
                + "，notify_ops=" + settings.notifyOps()
                + "，正版在线检查=" + (settings.requireOnlineMode() ? "开启" : "关闭（不推荐）")
                + "，自动下载模型=" + settings.autoDownloadModels()
                + "，自动YSM授权=" + settings.autoAuthEnabled()
                + "，自动YSM刷新=" + settings.autoReloadEnabled()
                + "，保留无引用模型=" + settings.keepUnreferencedModels()
                + "，自动清理=" + settings.autoCleanupEnabled()
                + "，清理宽限期(天)=" + settings.cleanupGraceDays()
                + "，清理检查间隔(小时)=" + settings.cleanupCheckIntervalHours()
                + "，停止时清理=" + settings.cleanupOnServerStop();
    }

    /**
     * Called from the server's PlayerLoggedInEvent on the server thread. The lookup HTTP call is fully async.
     */
    public void onPlayerJoin(UUID uuid, String playerName) {
        if (!active.get() || uuid == null) {
            return;
        }
        ModelSyncHandler presenceHandler = modelSyncHandler;
        if (presenceHandler != null) {
            try {
                presenceHandler.onPlayerPresence(uuid, playerName, true);
            } catch (RuntimeException ex) {
                log.warn("更新玩家在线状态失败（" + ex.getClass().getSimpleName() + "）。");
            }
        }
        if (!onlineModeAccepted) {
            // Offline-mode guard refusal is logged once at initialize/reload; never query / never fake UUID.
            return;
        }
        LookupGateway current = gateway;
        if (current == null || !current.isRemoteEnabled()) {
            return;
        }
        try {
            current.lookup(uuid, false).whenComplete((result, error) -> handleJoinResult(uuid, playerName, result, error));
        } catch (RuntimeException ex) {
            logThrottled(uuid, "查询调度异常（类型 " + ex.getClass().getSimpleName() + "）");
        }
    }

    /** Called from PlayerEvent.PlayerLoggedOutEvent on the server thread. */
    public void onPlayerLogout(UUID uuid, String playerName) {
        if (!active.get() || uuid == null) {
            return;
        }
        ModelSyncHandler handler = modelSyncHandler;
        if (handler != null) {
            try {
                handler.onPlayerPresence(uuid, playerName, false);
            } catch (RuntimeException ex) {
                log.warn("更新玩家离线状态失败（" + ex.getClass().getSimpleName() + "）。");
            }
        }
    }

    private void handleJoinResult(UUID uuid, String playerName, LookupResult result, Throwable error) {
        if (error != null) {
            logThrottled(uuid, "查询回调异常（类型 " + error.getClass().getSimpleName() + "）");
            return;
        }
        if (result == null) {
            logThrottled(uuid, "查询回调未返回结果");
            return;
        }
        if (!result.isSuccess()) {
            if (result.status() == LookupResult.Status.RATE_LIMITED || result.status() == LookupResult.Status.SHUTDOWN) {
                logThrottled(uuid, result.message());
            }
            // Network failures are already logged once per fresh fetch by LookupService; never notify ops/player on failure.
            return;
        }
        lastThrottledLogAt.remove(uuid);
        String safeName = TextSanitizer.clean(playerName == null ? "" : playerName, 32);
        log.debug("玩家进服授权查询成功 player=" + safeName + " uuid=" + uuid + " 模型数=" + result.models().size());
        ModelSyncHandler synchronizer = modelSyncHandler;
        if (synchronizer != null) {
            try {
                synchronizer.syncPlayer(uuid, playerName, result.models());
            } catch (RuntimeException ex) {
                logThrottled(uuid, "模型同步调度异常（类型 " + ex.getClass().getSimpleName() + "）");
            }
        }
        try {
            host.executeOnServerThread(() -> {
                if (!active.get() || !onlineModeAccepted) {
                    return;
                }
                ServerSettings currentSettings = settings;
                if (currentSettings != null && currentSettings.notifyOps()) {
                    host.notifyOps(formatOpsNotice(playerName, uuid, result.models()));
                }
            });
        } catch (RuntimeException ex) {
            logThrottled(uuid, "主线程投递失败（类型 " + ex.getClass().getSimpleName() + "）");
        }
    }

    /** OP-only summary (never sent to non-OP players); model names are sanitized and bounded. */
    public static String formatOpsNotice(String playerName, UUID uuid, List<AuthorizedModel> models) {
        String name = TextSanitizer.clean(playerName == null ? "" : playerName, 32);
        if (name.isEmpty()) {
            name = "未知玩家";
        }
        String prefix = PREFIX + "玩家 " + name + "（" + uuid + "）进服查询成功：";
        if (models.isEmpty()) {
            return prefix + "当前没有已授权的模型。";
        }
        StringBuilder builder = new StringBuilder(prefix).append("已授权 ").append(models.size()).append(" 个模型：");
        int limit = Math.min(models.size(), MAX_NOTICE_MODELS);
        for (int i = 0; i < limit; i++) {
            if (i > 0) {
                builder.append("、");
            }
            AuthorizedModel model = models.get(i);
            String modelName = TextSanitizer.clean(model.name(), 40);
            builder.append(modelName.isEmpty() ? "模型#" + model.id() : modelName);
        }
        if (models.size() > limit) {
            builder.append(" 等");
        }
        return builder.toString();
    }

    /** Reloads config from disk; malformed config keeps previous settings/gateway untouched. */
    public synchronized ReloadReport reload() {
        if (!active.get()) {
            return new ReloadReport(false, List.of(PREFIX + "模组尚未初始化，无法重载。"));
        }
        ServerSettings loaded;
        try {
            loaded = store.reload();
        } catch (ConfigLoadException ex) {
            log.warn("配置重载失败，已保留原配置：" + ex.getMessage());
            return new ReloadReport(false, List.of(PREFIX + "重载失败：配置文件格式错误或不可读，已保留原配置。"));
        }
        try {
            applySettings(loaded);
        } catch (RuntimeException ex) {
            log.warn("应用新配置失败，已保留原配置：" + ex.getClass().getSimpleName());
            return new ReloadReport(false, List.of(PREFIX + "重载失败：应用配置异常，已保留原配置。"));
        }
        ModelSyncHandler handler = modelSyncHandler;
        if (handler != null) {
            try {
                handler.onConfigurationReloaded();
            } catch (RuntimeException ex) {
                log.warn("配置重载后重排清理任务异常（" + ex.getClass().getSimpleName() + "）。");
            }
        }
        List<String> messages = new ArrayList<>();
        messages.add(PREFIX + "配置已重载：" + summary(loaded));
        messages.add(PREFIX + "缓存已清空，后续查询使用最新配置。");
        if (!onlineModeAccepted) {
            messages.add(PREFIX + "警告：服务端 online-mode=false，不支持离线 UUID，仅正版在线；已拒绝自动查询与管理员查询。");
        } else if (!loaded.requireOnlineMode()) {
            messages.add(PREFIX + "警告：正版在线检查已关闭（require_online_mode=false），不推荐。");
        }
        for (String problem : loaded.problems()) {
            messages.add(PREFIX + "配置提示：" + problem);
        }
        return new ReloadReport(true, messages);
    }

    private void logThrottled(UUID uuid, String reason) {
        long now = System.currentTimeMillis();
        AtomicBoolean shouldLog = new AtomicBoolean(false);
        lastThrottledLogAt.compute(uuid, (key, last) -> {
            if (last == null || now - last >= THROTTLED_LOG_INTERVAL_MILLIS) {
                shouldLog.set(true);
                return now;
            }
            return last;
        });
        if (shouldLog.get()) {
            log.warn("玩家进服授权查询已降级 uuid=" + uuid + " 原因=" + reason);
        }
    }

    public ServerSettings settings() {
        return settings;
    }

    public LookupGateway gateway() {
        return gateway;
    }

    public boolean isActive() {
        return active.get();
    }

    public boolean isServerOnlineMode() {
        return serverOnlineMode;
    }

    /** True only when automatic/admin lookups are allowed (online-mode passed, or guard explicitly disabled). */
    public boolean isOnlineModeAccepted() {
        return onlineModeAccepted;
    }

    public ServerHost host() {
        return host;
    }

    public void setModelSyncHandler(ModelSyncHandler handler) {
        this.modelSyncHandler = handler;
    }

    /** Phase 3B: request query-complete models to be provisioned, authorized and refreshed. */
    public CompletableFuture<SyncReport> requestModelSync(UUID uuid, String playerName, List<AuthorizedModel> models) {
        ModelSyncHandler handler = modelSyncHandler;
        if (handler == null) {
            return CompletableFuture.completedFuture(SyncReport.failure("模型同步服务未启用"));
        }
        try {
            return handler.syncPlayer(uuid, playerName, models);
        } catch (RuntimeException ex) {
            return CompletableFuture.completedFuture(SyncReport.failure("模型同步调度异常（" + ex.getClass().getSimpleName() + "）"));
        }
    }

    public CompletableFuture<SyncReport> requestModelRescan() {
        ModelSyncHandler handler = modelSyncHandler;
        if (handler == null) {
            return CompletableFuture.completedFuture(SyncReport.failure("模型同步服务未启用"));
        }
        try {
            return handler.rescanManaged();
        } catch (RuntimeException ex) {
            return CompletableFuture.completedFuture(SyncReport.failure("模型重扫调度异常（" + ex.getClass().getSimpleName() + "）"));
        }
    }

    public ModelSyncStatus modelSyncStatus() {
        ModelSyncHandler handler = modelSyncHandler;
        if (handler == null) {
            return null;
        }
        try {
            return handler.statusSnapshot();
        } catch (RuntimeException ex) {
            return null;
        }
    }

    /** Admin /ysmplatform lookup result also refreshes known-player references and cleanup queue state. */
    public void observeAuthorizations(UUID uuid, String playerName, List<AuthorizedModel> models) {
        ModelSyncHandler handler = modelSyncHandler;
        if (handler == null || uuid == null || playerName == null) {
            return;
        }
        try {
            handler.observeAuthorizations(uuid, playerName, models == null ? List.of() : models);
        } catch (RuntimeException ex) {
            log.warn("更新授权引用失败（" + ex.getClass().getSimpleName() + "）。");
        }
    }

    public CompletableFuture<CleanupReport> requestCleanupRun() {
        ModelSyncHandler handler = modelSyncHandler;
        if (handler == null) {
            return CompletableFuture.completedFuture(CleanupReport.failure("自动清理服务未启用"));
        }
        try {
            return handler.cleanupRun();
        } catch (RuntimeException ex) {
            return CompletableFuture.completedFuture(CleanupReport.failure("清理调度异常（" + ex.getClass().getSimpleName() + "）"));
        }
    }

    public CompletableFuture<CleanupReport> requestCleanupCancel(String modelSelector) {
        ModelSyncHandler handler = modelSyncHandler;
        if (handler == null) {
            return CompletableFuture.completedFuture(CleanupReport.failure("自动清理服务未启用"));
        }
        try {
            return handler.cleanupCancel(modelSelector);
        } catch (RuntimeException ex) {
            return CompletableFuture.completedFuture(CleanupReport.failure("取消待清理异常（" + ex.getClass().getSimpleName() + "）"));
        }
    }

    public CleanupStatus cleanupStatus() {
        ModelSyncHandler handler = modelSyncHandler;
        if (handler == null) {
            return new CleanupStatus(false, false, 0, 0, System.currentTimeMillis(), 0, 0, List.of());
        }
        try {
            return handler.cleanupStatus();
        } catch (RuntimeException ex) {
            return new CleanupStatus(false, false, 0, 0, System.currentTimeMillis(), 0, 0, List.of());
        }
    }

    @Override
    public synchronized void close() {
        if (!active.compareAndSet(true, false)) {
            return;
        }
        ModelSyncHandler handler = modelSyncHandler;
        if (handler != null) {
            try {
                handler.onServerStopping();
            } catch (RuntimeException ex) {
                log.warn("停止时清理模型异常（" + ex.getClass().getSimpleName() + "）。");
            }
            try {
                handler.close();
            } catch (RuntimeException ex) {
                log.warn("关闭模型同步服务异常（" + ex.getClass().getSimpleName() + "）。");
            }
        }
        LookupGateway current = gateway;
        if (current != null) {
            current.close();
        }
        log.info("ysm_platform_server 已停用（缓存与后台查询已关闭）。");
    }
}
