package com.yesmodel.platform.server.core;

import java.util.List;

/** Read-only status snapshot for /ysmplatform status (all fields safe to print). */
public record ModelSyncStatus(
        boolean ysmAvailable,
        String ysmVersion,
        int managedModels,
        int totalGrants,
        int pendingReloadWaiters,
        boolean reloadInProgress,
        int activeSyncSessions,
        List<String> recentErrors) {
    public ModelSyncStatus {
        recentErrors = recentErrors == null ? List.of() : List.copyOf(recentErrors);
    }
}
