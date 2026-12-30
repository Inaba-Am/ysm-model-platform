package com.yesmodel.platform.server.core;

import java.util.List;
import java.util.UUID;
import java.util.concurrent.CompletableFuture;

/** Phase 3B model provisioning/auth/refresh service attached to PlatformRuntime. */
public interface ModelSyncHandler extends AutoCloseable {
    void initialize();

    CompletableFuture<SyncReport> syncPlayer(UUID uuid, String playerName, List<AuthorizedModel> models);

    CompletableFuture<SyncReport> rescanManaged();

    ModelSyncStatus statusSnapshot();

    /** Record latest successful backend lookup authorization list for known-player references / cleanup queue. */
    default void observeAuthorizations(UUID uuid, String playerName, List<AuthorizedModel> models) {}

    /** Online presence updates (join / leave) used for cleanup residual-auth safety and trigger checks. */
    default void onPlayerPresence(UUID uuid, String playerName, boolean online) {}

    /** Called after /ysmplatform reload applied new settings so timers can be rescheduled. */
    default void onConfigurationReloaded() {}

    /** Called once on server stopping before close(); honours cleanup_on_server_stop. */
    default void onServerStopping() {}

    default CompletableFuture<CleanupReport> cleanupRun() {
        return CompletableFuture.completedFuture(CleanupReport.failure("自动清理未启用"));
    }

    default CompletableFuture<CleanupReport> cleanupCancel(String modelSelector) {
        return CompletableFuture.completedFuture(CleanupReport.failure("自动清理未启用"));
    }

    default CleanupStatus cleanupStatus() {
        return new CleanupStatus(false, false, 0, 0, System.currentTimeMillis(), 0, 0, List.of());
    }

    @Override
    void close();
}
