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
import java.util.Optional;

/** {@code <gameDir>/ysm-platform/session.json} 读写。令牌只保存在本机文件中，不写日志。 */
public final class SessionStore {
    private final Path file;
    private final Gson gson = new GsonBuilder().setPrettyPrinting().create();

    public SessionStore(Path file) {
        this.file = file;
    }

    public Path file() {
        return file;
    }

    public Optional<Session> loadAny() throws IOException {
        if (!Files.isRegularFile(file)) {
            return Optional.empty();
        }
        try {
            String json = Files.readString(file, StandardCharsets.UTF_8);
            Session session = gson.fromJson(json, Session.class);
            if (session == null || session.token() == null || session.token().isBlank() || session.baseUrl() == null) {
                return Optional.empty();
            }
            return Optional.of(session);
        } catch (JsonParseException e) {
            throw new IOException("本地登录会话文件损坏，请重新登录", e);
        }
    }

    /** 仅当保存的会话属于当前配置的平台地址时才返回。 */
    public Optional<Session> loadForBaseUrl(String normalizedBaseUrl) throws IOException {
        Optional<Session> any = loadAny();
        if (any.isPresent() && any.get().matchesBaseUrl(normalizedBaseUrl)) {
            return any;
        }
        return Optional.empty();
    }

    public void save(Session session) throws IOException {
        Path parent = file.getParent();
        if (parent != null) {
            Files.createDirectories(parent);
        }
        Path tmp = file.resolveSibling(file.getFileName().toString() + ".tmp");
        Files.writeString(tmp, gson.toJson(session), StandardCharsets.UTF_8);
        try {
            Files.move(tmp, file, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
        } catch (AtomicMoveNotSupportedException e) {
            Files.move(tmp, file, StandardCopyOption.REPLACE_EXISTING);
        }
    }

    public void clear() throws IOException {
        Files.deleteIfExists(file);
    }
}
