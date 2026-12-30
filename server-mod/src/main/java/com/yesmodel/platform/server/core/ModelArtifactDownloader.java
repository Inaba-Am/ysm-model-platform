package com.yesmodel.platform.server.core;

import com.yesmodel.platform.server.config.ServerSettings;
import java.nio.file.Path;
import java.util.concurrent.CompletableFuture;

/**
 * Downloads one authorized artifact asynchronously and verifies extension/YSGP header/size/SHA-256 before resolving.
 * On success targetFile is untouched and tempFile exists, ready for the main-thread atomic move. On failure tempFile
 * must be removed and targetFile must remain untouched.
 */
public interface ModelArtifactDownloader extends AutoCloseable {
    CompletableFuture<DownloadOutcome> download(
            AuthorizedModel model, Path targetFile, Path tempFile, ServerSettings settings);

    @Override
    void close();
}
