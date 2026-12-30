package com.yesmodel.platform.server.core;

import java.util.UUID;
import java.util.concurrent.CompletableFuture;

/** Abstraction over the asynchronous HTTP lookup client for runtime/command tests. */
public interface LookupGateway extends AutoCloseable {
    boolean isRemoteEnabled();

    /** Async lookup; forceRefresh bypasses fresh cache but still deduplicates in-flight work. */
    CompletableFuture<LookupResult> lookup(UUID uuid, boolean forceRefresh);

    /** Real-time backend reachability / API-key probe using the nil UUID; never cached. */
    CompletableFuture<LookupResult> probe();

    LookupStats stats();

    int cachedEntries();

    @Override
    void close();
}
