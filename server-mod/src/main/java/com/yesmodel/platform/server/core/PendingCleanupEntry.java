package com.yesmodel.platform.server.core;

/** One platform-managed model waiting for cleanup grace expiry (safe status view, no journal paths / secrets). */
public record PendingCleanupEntry(
        long platformId,
        String name,
        String version,
        String ysmModelId,
        String relativePath,
        int knownReferenceCount,
        long zeroReferencedAtMillis,
        long cleanupDueAtMillis,
        long remainingMillis) {}
