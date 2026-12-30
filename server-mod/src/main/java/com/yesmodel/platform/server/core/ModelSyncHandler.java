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

    @Override
    void close();
}
