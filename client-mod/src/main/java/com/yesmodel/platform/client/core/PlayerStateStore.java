package com.yesmodel.platform.client.core;

import com.google.gson.Gson;
import com.google.gson.GsonBuilder;
import com.google.gson.JsonParseException;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.AtomicMoveNotSupportedException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.ArrayList;
import java.util.LinkedHashMap;

/** {@code <gameDir>/ysm-platform/players/<uuid>.json} 读写（逐 UUID 隔离）。 */
public final class PlayerStateStore {
    private final Path playersDir;
    private final Gson gson = new GsonBuilder().setPrettyPrinting().create();

    public PlayerStateStore(Path playersDir) {
        this.playersDir = playersDir;
    }

    public Path fileFor(String normalizedUuid) {
        if (normalizedUuid == null || !Uuids.isCanonical(normalizedUuid)) {
            throw new IllegalArgumentException("非法的玩家 UUID");
        }
        return playersDir.resolve(normalizedUuid + ".json");
    }

    public PlayerState load(String normalizedUuid) throws IOException {
        Path file = fileFor(normalizedUuid);
        if (!Files.isRegularFile(file)) {
            return new PlayerState(normalizedUuid);
        }
        PlayerState state;
        try {
            state = gson.fromJson(Files.readString(file, StandardCharsets.UTF_8), PlayerState.class);
        } catch (JsonParseException e) {
            throw new IOException("本地同步状态文件损坏：" + file.getFileName(), e);
        }
        if (state == null) {
            state = new PlayerState(normalizedUuid);
        }
        if (state.installed == null) {
            state.installed = new LinkedHashMap<>();
        }
        if (state.staleFiles == null) {
            state.staleFiles = new ArrayList<>();
        }
        state.playerUuid = normalizedUuid;
        return state;
    }

    public void save(PlayerState state) throws IOException {
        Path file = fileFor(state.playerUuid);
        Files.createDirectories(file.getParent());
        Path tmp = file.resolveSibling(file.getFileName().toString() + ".tmp");
        Files.writeString(tmp, gson.toJson(state), StandardCharsets.UTF_8);
        try {
            Files.move(tmp, file, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
        } catch (AtomicMoveNotSupportedException e) {
            Files.move(tmp, file, StandardCopyOption.REPLACE_EXISTING);
        }
    }
}
