package com.yesmodel.platform.server.core;

import java.util.Locale;
import java.util.Objects;

/**
 * One effectively authorized model returned by the Forge-server lookup endpoint.
 *
 * <p>The 2-arg constructor keeps the minimal Phase 3A shape for tests/backward parsing; Phase 3B artifact operations
 * require the full metadata and validate it through {@link #hasValidArtifactMetadata(long)}.</p>
 */
public record AuthorizedModel(
        long id,
        String name,
        String version,
        String sourceType,
        long fileSize,
        String sha256Hash,
        String downloadUrl,
        boolean requiresApiKey) {

    public AuthorizedModel {
        Objects.requireNonNull(name, "name");
        version = version == null ? "" : version;
        sourceType = sourceType == null ? "" : sourceType;
        sha256Hash = sha256Hash == null ? "" : sha256Hash.toLowerCase(Locale.ROOT);
        downloadUrl = downloadUrl == null ? "" : downloadUrl;
    }

    /** Minimal Phase 3A-compatible model descriptor (no artifact metadata). */
    public AuthorizedModel(long id, String name) {
        this(id, name, "", "", 0L, "", "", false);
    }

    public boolean hasValidArtifactMetadata(long maxBytes) {
        if (id <= 0 || name == null || name.isBlank()) {
            return false;
        }
        if (!"upload".equals(sourceType) && !"url".equals(sourceType)) {
            return false;
        }
        if (fileSize <= 0 || fileSize > maxBytes) {
            return false;
        }
        if (!sha256Hash.matches("[0-9a-f]{64}")) {
            return false;
        }
        if (downloadUrl.isBlank()) {
            return false;
        }
        return !"upload".equals(sourceType) || requiresApiKey;
    }

    /** Deterministic platform-owned filename and YSM model id (relative to YSM auth root, forward slashes). */
    public String platformFileName() {
        return "platform-" + id + ".ysm";
    }

    public String ysmModelId() {
        return "ysm-platform/" + platformFileName();
    }
}
