package com.yesmodel.platform.server.core;

import com.yesmodel.platform.server.config.ServerSettings;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.TimeUnit;

/**
 * Platform admin command logic (/ysmplatform lookup|status|reload), decoupled from Brigadier for tests.
 * Every subcommand requires permission level 2 (OP); outputs never include the API key or sensitive fields.
 */
public final class AdminCommandHandler {
    public static final int REQUIRED_PERMISSION_LEVEL = 2;
    private static final String PREFIX = PlatformRuntime.PREFIX;

    private final PlatformRuntime runtime;

    public AdminCommandHandler(PlatformRuntime runtime) {
        this.runtime = runtime;
    }

    private boolean ensurePermission(CommandResponder sender) {
        if (sender == null || !sender.hasPermission(REQUIRED_PERMISSION_LEVEL)) {
            if (sender != null) {
                sender.reply(PREFIX + "你没有权限使用此命令（需要 OP 权限等级 " + REQUIRED_PERMISSION_LEVEL + "）。");
            }
            return false;
        }
        return true;
    }

    public void lookup(CommandResponder sender, String playerName) {
        if (!ensurePermission(sender)) {
            return;
        }
        if (!runtime.isActive()) {
            sender.reply(PREFIX + "模组尚未初始化。");
            return;
        }
        if (!runtime.isOnlineModeAccepted()) {
            sender.reply(PREFIX + "已拒绝查询：服务端 online-mode=false，不支持离线 UUID，仅正版在线（不会伪造玩家 UUID）。");
            return;
        }
        if (playerName == null || playerName.isBlank()) {
            sender.reply(PREFIX + "用法：/ysmplatform lookup <在线玩家名>");
            return;
        }
        OnlinePlayer target = runtime.host().findOnlinePlayer(playerName.trim());
        if (target == null) {
            sender.reply(PREFIX + "该玩家当前不在线，无法查询实时授权结果。");
            return;
        }
        LookupGateway gateway = runtime.gateway();
        if (gateway == null || !gateway.isRemoteEnabled()) {
            ServerSettings settings = runtime.settings();
            String reason = settings == null ? "查询服务未初始化" : settings.remoteDisabledReason();
            sender.reply(PREFIX + "后端查询未启用：" + reason + "（请检查 config/ysm_platform_server.toml）。");
            return;
        }
        String safeTargetName = TextSanitizer.clean(target.name(), 32);
        sender.reply(PREFIX + "正在查询玩家 " + safeTargetName + " 的已授权模型（实时请求后端）...");
        long startedNanos = System.nanoTime();
        try {
            gateway.lookup(target.uuid(), true).whenComplete((result, error) -> {
                try {
                    runtime.host().executeOnServerThread(() -> deliverLookup(sender, target, result, error, startedNanos));
                } catch (RuntimeException ignored) {
                    // Server stopping / scheduler unavailable; nothing to deliver.
                }
            });
        } catch (RuntimeException ex) {
            sender.reply(PREFIX + "查询失败：" + ex.getClass().getSimpleName());
        }
    }

    private void deliverLookup(
            CommandResponder sender, OnlinePlayer target, LookupResult result, Throwable error, long startedNanos) {
        long elapsedMs = TimeUnit.NANOSECONDS.toMillis(System.nanoTime() - startedNanos);
        if (!runtime.isOnlineModeAccepted()) {
            sender.reply(PREFIX + "查询已取消：正版在线校验未通过。");
            return;
        }
        if (error != null || result == null) {
            sender.reply(PREFIX + "查询失败：内部错误（已降级，不影响玩家在线）。");
            return;
        }
        if (!result.isSuccess()) {
            sender.reply(PREFIX + "查询失败：" + result.message() + "（已降级，不影响玩家在线）。");
            return;
        }
        List<AuthorizedModel> models = result.models();
        runtime.observeAuthorizations(target.uuid(), target.name(), models);
        sender.reply(PREFIX + "玩家 " + TextSanitizer.clean(target.name(), 32) + "（" + target.uuid()
                + "）授权查询成功，耗时 " + elapsedMs + " ms：");
        sender.reply("已授权模型（" + models.size() + " 个）：");
        if (models.isEmpty()) {
            sender.reply(" - （无有效授权模型）");
            return;
        }
        for (AuthorizedModel model : models) {
            String name = TextSanitizer.clean(model.name(), 64);
            if (name.isEmpty()) {
                name = "（名称为空）";
            }
            sender.reply(" - #" + model.id() + " " + name);
        }
    }

    public void status(CommandResponder sender) {
        if (!ensurePermission(sender)) {
            return;
        }
        if (!runtime.isActive()) {
            sender.reply(PREFIX + "模组尚未初始化。");
            return;
        }
        ServerSettings settings = runtime.settings();
        LookupGateway gateway = runtime.gateway();
        boolean remoteEnabled = gateway != null && gateway.isRemoteEnabled();
        sender.reply(PREFIX + "ysm_platform_server 0.3.0 状态（Forge 1.20.1 专用服务器 Phase 3B + 自动清理）");
        sender.reply("正版在线校验：" + onlineModeLine(settings));
        sender.reply("后端查询：" + (remoteEnabled ? "已启用" : "未启用（" + settings.remoteDisabledReason() + "）"));
        sender.reply("API 地址：" + (settings.apiBaseUrl().isEmpty() ? "（未配置）" : settings.apiBaseUrl()));
        sender.reply("API Key：" + (settings.apiKeyConfigured() ? "已配置（已脱敏，不显示）" : "未配置"));
        sender.reply("超时：" + settings.lookupTimeoutSeconds() + " 秒 | 成功缓存：" + settings.cacheSeconds()
                + " 秒 | 失败短缓存：" + settings.failureCacheSeconds() + " 秒 | 并发：" + settings.maxConcurrentRequests()
                + " | 队列：" + settings.maxQueuedRequests() + " | 通知 OP：" + (settings.notifyOps() ? "开启" : "关闭"));
        sender.reply("Phase 3B 开关：auto_download_models=" + settings.autoDownloadModels()
                + " | auto_auth_enabled=" + settings.autoAuthEnabled()
                + " | auto_reload_enabled=" + settings.autoReloadEnabled()
                + " | keep_unreferenced_models=" + settings.keepUnreferencedModels());
        CleanupStatus cleanupStatus = runtime.cleanupStatus();
        sender.reply("自动清理：auto_cleanup_enabled=" + settings.autoCleanupEnabled()
                + " | cleanup_grace_days=" + formatNumber(settings.cleanupGraceDays())
                + " | cleanup_check_interval_hours=" + formatNumber(settings.cleanupCheckIntervalHours())
                + " | cleanup_on_server_stop=" + settings.cleanupOnServerStop()
                + " | 待清理模型=" + cleanupStatus.pending().size());
        if (gateway != null) {
            LookupStats stats = gateway.stats();
            sender.reply("缓存条目：" + gateway.cachedEntries()
                    + " | 统计：请求 " + stats.requests() + " / 成功 " + stats.successes() + " / 失败 " + stats.failures()
                    + " / 缓存命中 " + stats.cacheHits() + " / 并发去重 " + stats.deduplicated()
                    + " / 限流丢弃 " + stats.rejected());
        }
        ModelSyncStatus syncStatus = runtime.modelSyncStatus();
        if (syncStatus != null) {
            sender.reply("YSM 模型同步：YSM 模组="
                    + (syncStatus.ysmAvailable() ? "已加载（" + TextSanitizer.clean(syncStatus.ysmVersion(), 40) + "）" : "未检测到")
                    + " | 平台管理模型=" + syncStatus.managedModels()
                    + " | 授权记录=" + syncStatus.totalGrants()
                    + " | 待/刷新中等待=" + syncStatus.pendingReloadWaiters()
                    + " | 重载进行中=" + syncStatus.reloadInProgress()
                    + " | 活动中同步=" + syncStatus.activeSyncSessions());
            int shown = 0;
            for (String error : syncStatus.recentErrors()) {
                if (shown++ >= 5) {
                    break;
                }
                sender.reply(PREFIX + "最近错误：" + error);
            }
        }
        for (String problem : settings.problems()) {
            sender.reply(PREFIX + "配置提示：" + problem);
        }
        if (!runtime.isOnlineModeAccepted()) {
            sender.reply(PREFIX + "正版在线校验未通过：已拒绝自动查询与后端探测（不会伪造 UUID）。");
            return;
        }
        if (!remoteEnabled) {
            return;
        }
        sender.reply(PREFIX + "正在探测后端可达性...");
        long startedNanos = System.nanoTime();
        try {
            gateway.probe().whenComplete((result, error) -> {
                try {
                    runtime.host().executeOnServerThread(() -> deliverProbe(sender, result, error, startedNanos));
                } catch (RuntimeException ignored) {
                    // Server stopping.
                }
            });
        } catch (RuntimeException ex) {
            sender.reply(PREFIX + "后端探测：失败 —— " + ex.getClass().getSimpleName());
        }
    }

    private String onlineModeLine(ServerSettings settings) {
        boolean actual = runtime.isServerOnlineMode();
        if (!settings.requireOnlineMode()) {
            return "检查已关闭（require_online_mode=false，不推荐）；服务端 online-mode=" + actual;
        }
        if (runtime.isOnlineModeAccepted()) {
            return "通过（require_online_mode=true，服务端 online-mode=true）";
        }
        return "未通过（require_online_mode=true，服务端 online-mode=false：不支持离线 UUID，仅正版在线；已拒绝自动查询与管理员查询）";
    }

    private void deliverProbe(CommandResponder sender, LookupResult result, Throwable error, long startedNanos) {
        long elapsedMs = TimeUnit.NANOSECONDS.toMillis(System.nanoTime() - startedNanos);
        if (!runtime.isOnlineModeAccepted()) {
            sender.reply(PREFIX + "后端探测已取消：正版在线校验未通过。");
            return;
        }
        if (error != null || result == null) {
            sender.reply(PREFIX + "后端探测：失败 —— 内部错误（耗时 " + elapsedMs + " ms）。已降级：不踢人、不阻止进服。");
            return;
        }
        if (result.isSuccess()) {
            sender.reply(PREFIX + "后端探测：可达，API Key 有效（HTTP 200，耗时 " + elapsedMs + " ms）。");
            return;
        }
        sender.reply(PREFIX + "后端探测：失败 —— " + result.message() + "（耗时 " + elapsedMs
                + " ms）。已降级：不踢人、不阻止进服。");
    }

    public void reload(CommandResponder sender) {
        if (!ensurePermission(sender)) {
            return;
        }
        ReloadReport report;
        try {
            report = runtime.reload();
        } catch (RuntimeException ex) {
            report = new ReloadReport(false, List.of(PREFIX + "重载失败：内部错误（" + ex.getClass().getSimpleName() + "），已保留原配置。"));
        }
        for (String message : report.messages()) {
            sender.reply(message);
        }
    }

    /** Phase 3C: pending cleanup queue, remaining grace and known reference counts. */
    public void cleanupStatus(CommandResponder sender) {
        if (!ensurePermission(sender)) {
            return;
        }
        if (!runtime.isActive()) {
            sender.reply(PREFIX + "模组尚未初始化。");
            return;
        }
        CleanupStatus status = runtime.cleanupStatus();
        sender.reply(PREFIX + "自动清理状态：auto_cleanup_enabled=" + status.autoCleanupEnabled()
                + " | keep_unreferenced_models=" + status.keepUnreferencedModels()
                + " | cleanup_grace_days=" + formatNumber(status.graceDays())
                + " | cleanup_check_interval_hours=" + formatNumber(status.checkIntervalHours()));
        sender.reply("平台管理模型=" + status.managedModels() + " | 已知玩家=" + status.knownPlayers()
                + " | 待清理模型=" + status.pending().size()
                + "（只追踪本服务器来过/查询过的玩家；0 引用不代表全站注册用户均无授权）");
        if (status.pending().isEmpty()) {
            sender.reply("当前没有待清理模型。");
            return;
        }
        for (PendingCleanupEntry entry : status.pending()) {
            sender.reply("- 模型 #" + entry.platformId() + " " + TextSanitizer.clean(entry.name(), 32)
                    + " | ysmId=" + entry.ysmModelId()
                    + " | 路径=" + entry.relativePath()
                    + " | 已知引用=" + entry.knownReferenceCount()
                    + " | 剩余宽限期=" + formatDuration(entry.remainingMillis())
                    + " | 0引用时间=" + java.time.Instant.ofEpochMilli(entry.zeroReferencedAtMillis())
                    + " | 到期时间=" + java.time.Instant.ofEpochMilli(entry.cleanupDueAtMillis()));
        }
    }

    public void cleanupRun(CommandResponder sender) {
        if (!ensurePermission(sender)) {
            return;
        }
        if (!runtime.isActive()) {
            sender.reply(PREFIX + "模组尚未初始化。");
            return;
        }
        sender.reply(PREFIX + "正在执行已到期平台管理模型清理（遵循宽限期；仅平台清单管理文件）...");
        try {
            runtime.requestCleanupRun().whenComplete((report, error) -> replyOnServer(sender, formatCleanupReport(report, error)));
        } catch (RuntimeException ex) {
            sender.reply(PREFIX + "清理失败：" + ex.getClass().getSimpleName());
        }
    }

    public void cleanupCancel(CommandResponder sender, String modelSelector) {
        if (!ensurePermission(sender)) {
            return;
        }
        if (!runtime.isActive()) {
            sender.reply(PREFIX + "模组尚未初始化。");
            return;
        }
        if (modelSelector == null || modelSelector.isBlank()) {
            sender.reply(PREFIX + "用法：/ysmplatform cleanup cancel <平台模型id|platform-<id>.ysm|YSM模型ID>");
            return;
        }
        String selector = modelSelector.trim();
        sender.reply(PREFIX + "正在取消模型 " + TextSanitizer.clean(selector, 80) + " 的待清理状态...");
        try {
            runtime.requestCleanupCancel(selector).whenComplete((report, error) -> replyOnServer(sender, formatCleanupReport(report, error)));
        } catch (RuntimeException ex) {
            sender.reply(PREFIX + "取消失败：" + ex.getClass().getSimpleName());
        }
    }

    private String formatCleanupReport(CleanupReport report, Throwable error) {
        if (error != null || report == null) {
            return PREFIX + "清理失败：" + (error == null ? "无结果" : error.getClass().getSimpleName());
        }
        StringBuilder out = new StringBuilder(PREFIX);
        out.append("模型清理").append(report.success() ? "完成" : (report.errors() > 0 ? "存在错误" : "未执行")).append("：")
                .append(report.summary());
        for (String errorMessage : report.errorMessages()) {
            out.append("；错误：").append(TextSanitizer.clean(errorMessage, 180));
        }
        return out.toString();
    }

    private static String formatNumber(double value) {
        if (value == Math.rint(value) && !Double.isInfinite(value)) {
            return String.valueOf((long) value);
        }
        return java.math.BigDecimal.valueOf(value).stripTrailingZeros().toPlainString();
    }

    private static String formatDuration(long millis) {
        long seconds = Math.max(0L, (millis + 999L) / 1000L);
        if (seconds == 0L) {
            return "0秒";
        }
        long days = seconds / 86400L;
        seconds %= 86400L;
        long hours = seconds / 3600L;
        seconds %= 3600L;
        long minutes = seconds / 60L;
        seconds %= 60L;
        StringBuilder out = new StringBuilder();
        if (days > 0) {
            out.append(days).append("天");
        }
        if (hours > 0) {
            out.append(hours).append("小时");
        }
        if (minutes > 0) {
            out.append(minutes).append("分");
        }
        if (seconds > 0 || out.length() == 0) {
            out.append(seconds).append("秒");
        }
        return out.toString();
    }

    /** Phase 3B manual full sync: realtime lookup -> download/verify/place -> YSM auth -> coalesced reload. */
    public void sync(CommandResponder sender, String playerName) {
        if (!ensurePermission(sender)) {
            return;
        }
        if (!runtime.isActive()) {
            sender.reply(PREFIX + "模组尚未初始化。");
            return;
        }
        if (!runtime.isOnlineModeAccepted()) {
            sender.reply(PREFIX + "已拒绝同步：服务端 online-mode=false，不支持离线 UUID，仅正版在线（不会伪造玩家 UUID）。");
            return;
        }
        if (playerName == null || playerName.isBlank()) {
            sender.reply(PREFIX + "用法：/ysmplatform sync <在线玩家名>");
            return;
        }
        OnlinePlayer target = runtime.host().findOnlinePlayer(playerName.trim());
        if (target == null) {
            sender.reply(PREFIX + "该玩家当前不在线，无法同步模型。");
            return;
        }
        LookupGateway gateway = runtime.gateway();
        if (gateway == null || !gateway.isRemoteEnabled()) {
            ServerSettings settings = runtime.settings();
            String reason = settings == null ? "查询服务未初始化" : settings.remoteDisabledReason();
            sender.reply(PREFIX + "后端查询未启用：" + reason + "（请检查 config/ysm_platform_server.toml）。");
            return;
        }
        String safeName = TextSanitizer.clean(target.name(), 32);
        sender.reply(PREFIX + "正在同步玩家 " + safeName + " 的授权模型（实时查询 → 下载校验 → YSM 授权 → 合并刷新）...");
        long startedNanos = System.nanoTime();
        try {
            gateway.lookup(target.uuid(), true).whenComplete((result, error) -> {
                if (error != null || result == null) {
                    replyOnServer(sender, PREFIX + "同步失败：内部错误（" + (error == null ? "无结果" : error.getClass().getSimpleName()) + "）。");
                    return;
                }
                if (!result.isSuccess()) {
                    replyOnServer(sender, PREFIX + "同步失败：" + result.message() + "。");
                    return;
                }
                runtime.requestModelSync(target.uuid(), target.name(), result.models()).whenComplete((report, syncError) -> {
                    long elapsedMs = TimeUnit.NANOSECONDS.toMillis(System.nanoTime() - startedNanos);
                    replyOnServer(sender, formatSyncReport(target.name(), "同步", elapsedMs, report, syncError));
                });
            });
        } catch (RuntimeException ex) {
            sender.reply(PREFIX + "同步失败：" + ex.getClass().getSimpleName());
        }
    }

    /** Phase 3B rescan/cleanup of platform-owned files only. */
    public void rescan(CommandResponder sender) {
        if (!ensurePermission(sender)) {
            return;
        }
        if (!runtime.isActive()) {
            sender.reply(PREFIX + "模组尚未初始化。");
            return;
        }
        sender.reply(PREFIX + "正在重扫平台管理的模型清单与文件（只操作平台管理文件，不触碰服主文件）...");
        long startedNanos = System.nanoTime();
        try {
            runtime.requestModelRescan().whenComplete((report, error) -> {
                long elapsedMs = TimeUnit.NANOSECONDS.toMillis(System.nanoTime() - startedNanos);
                replyOnServer(sender, formatSyncReport(null, "重扫", elapsedMs, report, error));
            });
        } catch (RuntimeException ex) {
            sender.reply(PREFIX + "重扫失败：" + ex.getClass().getSimpleName());
        }
    }

    private String formatSyncReport(String playerName, String action, long elapsedMs, SyncReport report, Throwable error) {
        if (error != null || report == null) {
            return PREFIX + action + "失败：" + (error == null ? "无结果" : error.getClass().getSimpleName());
        }
        StringBuilder out = new StringBuilder(PREFIX);
        if (playerName != null) {
            out.append("玩家 ").append(TextSanitizer.clean(playerName, 32)).append(" ");
        }
        out.append("模型").append(action).append(report.success() ? "完成" : "完成但有错误").append("（耗时 ")
                .append(elapsedMs).append(" ms）：").append(report.summary());
        for (String errorMessage : report.errorMessages()) {
            out.append("；错误：").append(TextSanitizer.clean(errorMessage, 180));
        }
        return out.toString();
    }

    private void replyOnServer(CommandResponder sender, String message) {
        try {
            runtime.host().executeOnServerThread(() -> sender.reply(message));
        } catch (RuntimeException ignored) {
            // Server stopping or scheduler unavailable.
        }
    }
}
