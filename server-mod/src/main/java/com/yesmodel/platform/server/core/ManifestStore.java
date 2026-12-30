package com.yesmodel.platform.server.core;

import com.google.gson.Gson;
import com.google.gson.GsonBuilder;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import java.io.IOException;
import java.io.Writer;
import java.nio.charset.StandardCharsets;
import java.nio.file.AtomicMoveNotSupportedException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;

/** Loads/saves the platform-managed model manifest JSON atomically; corrupt files are backed up, never fatal. */
public final class ManifestStore {
    private final Path path;
    private final Gson gson = new GsonBuilder().setPrettyPrinting().disableHtmlEscaping().create();
    private PlatformManifest current;

    public ManifestStore(Path path) {
        this.path = path;
    }

    public Path path() {
        return path;
    }

    public synchronized PlatformManifest loadOrCreate(PlatformLog log) {
        if (!Files.exists(path)) {
            current = new PlatformManifest();
            return current;
        }
        try {
            String content = Files.readString(path, StandardCharsets.UTF_8);
            JsonElement parsed = JsonParser.parseString(content);
            if (!parsed.isJsonObject()) {
                throw new IllegalArgumentException("manifest root is not a JSON object");
            }
            JsonObject object = parsed.getAsJsonObject();
            // Old Phase 3B manifests have no knownAuthorizations property; only those are migrated from YSM grants.
            boolean legacyKnownAuthorizationsMissing = !object.has("knownAuthorizations");
            PlatformManifest loaded = gson.fromJson(object, PlatformManifest.class);
            if (loaded == null) {
                loaded = new PlatformManifest();
            }
            loaded.normalizeAfterLoad(legacyKnownAuthorizationsMissing);
            current = loaded;
            return current;
        } catch (Exception ex) {
            backupCorrupt(log, ex);
            current = new PlatformManifest();
            return current;
        }
    }

    private void backupCorrupt(PlatformLog log, Exception cause) {
        String suffix = ".corrupt-" + System.currentTimeMillis() + ".bak";
        try {
            if (Files.exists(path)) {
                Files.move(path, path.resolveSibling(path.getFileName() + suffix), StandardCopyOption.REPLACE_EXISTING);
            }
            log.warn("平台模型清单损坏或不可读（" + cause.getClass().getSimpleName() + "），已备份损坏文件并重建空清单；不会删除任何已有模型文件。");
        } catch (IOException ex) {
            log.warn("平台模型清单损坏且备份失败（" + ex.getClass().getSimpleName() + "），已使用内存空清单；不会删除任何已有模型文件。");
        }
    }

    public synchronized PlatformManifest current() {
        if (current == null) {
            current = new PlatformManifest();
        }
        return current;
    }

    public synchronized void save(PlatformManifest manifest) throws IOException {
        Path absolute = path.toAbsolutePath();
        Path parent = absolute.getParent();
        if (parent != null) {
            Files.createDirectories(parent);
        }
        Path temp = absolute.resolveSibling(absolute.getFileName() + ".tmp");
        try {
            try (Writer writer = Files.newBufferedWriter(temp, StandardCharsets.UTF_8)) {
                gson.toJson(manifest, writer);
            }
            try {
                Files.move(temp, absolute, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
            } catch (AtomicMoveNotSupportedException ex) {
                Files.move(temp, absolute, StandardCopyOption.REPLACE_EXISTING);
            }
            current = manifest;
        } catch (IOException ex) {
            try {
                Files.deleteIfExists(temp);
            } catch (IOException ignored) {
                // best effort
            }
            throw ex;
        }
    }
}
