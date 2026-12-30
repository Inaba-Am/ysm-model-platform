package com.yesmodel.platform.server.core;

import java.util.List;

/** Snapshot for /ysmplatform cleanup status. */
public record CleanupStatus(
        boolean autoCleanupEnabled,
        boolean keepUnreferencedModels,
        double graceDays,
        double checkIntervalHours,
        long nowMillis,
        int managedModels,
        int knownPlayers,
        List<PendingCleanupEntry> pending) {
    public CleanupStatus {
        pending = pending == null ? List.of() : List.copyOf(pending);
    }
}
