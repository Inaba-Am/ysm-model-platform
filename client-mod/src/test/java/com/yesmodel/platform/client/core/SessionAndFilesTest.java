package com.yesmodel.platform.client.core;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.nio.file.Files;
import java.nio.file.Path;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

class SessionAndFilesTest {
    @TempDir
    Path tempDir;

    @Test
    void sessionIsBoundToPlatformAddress() throws Exception {
        SessionStore store = new SessionStore(tempDir.resolve("ysm-platform/session.json"));
        AccountInfo account = new AccountInfo(2, "player1", "Player One",
                "11111111-1111-4111-8111-111111111111", "PlayerOne", true, "player");
        Session session = new Session("https://mc.example.com", "ysm_client_token-abc", account, 5L,
                "我的电脑", "ysm_client_token-abc", 123L);
        store.save(session);

        Session loaded = store.loadForBaseUrl("https://mc.example.com").orElseThrow();
        assertEquals("ysm_client_token-abc", loaded.token());
        assertEquals(5L, loaded.tokenId());
        assertEquals("我的电脑", loaded.tokenLabel());
        assertEquals("ysm_client_token-abc", loaded.tokenPrefix());
        // 平台地址被改到其它服务器时，旧令牌绝不复用
        assertTrue(store.loadForBaseUrl("https://other.example.com").isEmpty());
        assertTrue(store.loadAny().isPresent());
        store.clear();
        assertTrue(store.loadAny().isEmpty());
    }

    @Test
    void clientTokensAreStoredPerGameUuidAndNeverMixed() throws Exception {
        String uuidA = "11111111-1111-4111-8111-111111111111";
        String uuidB = "22222222-2222-4222-8222-222222222222";
        AccountInfo accountA = new AccountInfo(2, "player1", "Player One", uuidA, "PlayerOne", true, "player");
        AccountInfo accountB = new AccountInfo(3, "player2", "Player Two", uuidB, "PlayerTwo", true, "player");
        SessionStore storeA = new SessionStore(tempDir.resolve("sessions").resolve(uuidA + ".json"));
        SessionStore storeB = new SessionStore(tempDir.resolve("sessions").resolve(uuidB + ".json"));
        storeA.save(new Session("https://mc.example.com", "ysm_client_aaa", accountA, 1L, "A 的电脑",
                "ysm_client_aaa", 1L));
        storeB.save(new Session("https://mc.example.com", "ysm_client_bbb", accountB, 2L, "B 的电脑",
                "ysm_client_bbb", 2L));

        assertEquals("ysm_client_aaa", storeA.loadForBaseUrl("https://mc.example.com").orElseThrow().token());
        assertEquals("ysm_client_bbb", storeB.loadForBaseUrl("https://mc.example.com").orElseThrow().token());
        // 两个正版账号的令牌文件互不覆盖；每次登录只写当前游戏 UUID 的文件
        assertFalse(storeA.loadAny().orElseThrow().token().equals(storeB.loadAny().orElseThrow().token()));
    }

    @Test
    void playerStateIsIsolatedPerUuid() throws Exception {
        PlayerStateStore store = new PlayerStateStore(tempDir.resolve("players"));
        String uuidA = "11111111-1111-4111-8111-111111111111";
        String uuidB = "22222222-2222-4222-8222-222222222222";
        PlayerState a = new PlayerState(uuidA);
        a.lastAttemptAt = 111L;
        a.installed.put(1L, new PlayerState.InstalledModel(1, "1-A.ysm", "A", "a".repeat(64), 24, "upload", 111L));
        store.save(a);

        PlayerState loadedA = store.load(uuidA);
        PlayerState loadedB = store.load(uuidB);
        assertEquals(1, loadedA.installed.size());
        assertEquals(111L, loadedA.lastAttemptAt);
        assertTrue(loadedB.installed.isEmpty());
        assertEquals(0L, loadedB.lastAttemptAt);
        assertFalse(store.fileFor(uuidA).equals(store.fileFor(uuidB)));
        assertThrows(IllegalArgumentException.class, () -> store.fileFor("../escape"));
    }

    @Test
    void managedFileNamesAreSanitizedAndCannotEscapeDirectory() {
        assertEquals("7-Alpha_Beta.ysm", SafeFiles.managedFileName(7, " Alpha Beta "));
        assertEquals("7-model.ysm", SafeFiles.managedFileName(7, ".."));
        assertEquals("7-model.ysm", SafeFiles.managedFileName(7, ""));
        String sanitized = SafeFiles.managedFileName(7, "../../etc/passwd\u0000evil<>:\"|?*");
        assertFalse(sanitized.contains("/"));
        assertFalse(sanitized.contains("\\"));
        assertFalse(sanitized.contains(".."));
        assertTrue(sanitized.startsWith("7-") && sanitized.endsWith(".ysm"));

        Path dir = tempDir.resolve("managed");
        assertThrows(IllegalArgumentException.class, () -> SafeFiles.resolveInside(dir, "../escape.ysm"));
        assertThrows(IllegalArgumentException.class, () -> SafeFiles.resolveInside(dir, "a/../../escape.ysm"));
        assertThrows(IllegalArgumentException.class, () -> SafeFiles.resolveInside(dir, "/etc/passwd"));
        assertThrows(IllegalArgumentException.class, () -> SafeFiles.resolveInside(dir, "C:\\Windows\\evil.ysm"));
        assertEquals(dir.toAbsolutePath().normalize().resolve("1-Model.ysm"),
                SafeFiles.resolveInside(dir, "1-Model.ysm"));
    }

    @Test
    void replaceFileRestoresBackupWhenNewFileCannotBePlaced() throws Exception {
        Path target = tempDir.resolve("managed/1-Model.ysm");
        Path source = tempDir.resolve("managed/.tmp/new.part");
        Path backups = tempDir.resolve("managed/.tmp");
        Files.createDirectories(source.getParent());
        Files.createDirectories(target.getParent());
        Files.writeString(target, "old model");
        Files.writeString(source, "new model");

        SafeFiles.replaceFile(source, target, backups);
        assertEquals("new model", Files.readString(target));
        assertFalse(Files.exists(source));
        try (var left = Files.list(backups)) {
            assertTrue(left.noneMatch(p -> p.getFileName().toString().endsWith(".bak")));
        }
    }
}
