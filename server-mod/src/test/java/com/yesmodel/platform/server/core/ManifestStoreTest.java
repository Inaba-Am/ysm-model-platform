package com.yesmodel.platform.server.core;

import static com.yesmodel.platform.server.core.TestSupport.PLAYER;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.yesmodel.platform.server.core.TestSupport.CapturingLog;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.Set;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

class ManifestStoreTest {
    @TempDir
    Path tempDir;

    @Test
    void savesAndLoadsManagedModelsAndGrantsWithoutSecretsOrLeftoverTempFile() throws Exception {
        Path path = tempDir.resolve("config/ysm_platform_server_manifest.json");
        PlatformManifest manifest = new PlatformManifest();
        PlatformManifest.ManagedModel model = new PlatformManifest.ManagedModel(
                3L, "模型", "1.0", "upload", 123L, "a".repeat(64),
                "ysm-platform/platform-3.ysm", "ysm-platform/platform-3.ysm", "2026-12-30T00:00:00Z");
        manifest.putModel(model);
        manifest.player(PLAYER, "Steve").modelIds().add("ysm-platform/platform-3.ysm");
        ManifestStore store = new ManifestStore(path);
        store.save(manifest);
        assertTrue(Files.isRegularFile(path));
        assertFalse(Files.exists(path.resolveSibling(path.getFileName() + ".tmp")));
        assertTrue(manifest.isReferenced("ysm-platform/platform-3.ysm"));
        assertEquals(1, manifest.totalGrants());

        PlatformManifest loaded = new ManifestStore(path).loadOrCreate(new CapturingLog());
        assertEquals(1, loaded.modelCount());
        assertEquals(1, loaded.totalGrants());
        PlatformManifest.ManagedModel restored = loaded.model(3);
        assertEquals("模型", restored.name());
        assertEquals("ysm-platform/platform-3.ysm", restored.ysmModelId());
        assertEquals(123L, restored.fileSize());
        assertTrue(loaded.playerOrNull(PLAYER).modelIds().contains("ysm-platform/platform-3.ysm"));
        String json = Files.readString(path, StandardCharsets.UTF_8);
        assertFalse(json.contains(TestSupport.SECRET));
    }

    @Test
    void corruptManifestIsBackedUpAndSafeEmptyManifestIsReturnedWithoutTouchingModelFiles() throws Exception {
        Path path = tempDir.resolve("config/ysm_platform_server_manifest.json");
        Files.createDirectories(path.getParent());
        Files.writeString(path, "{broken json " + TestSupport.SECRET, StandardCharsets.UTF_8);
        Path ownerFile = tempDir.resolve("config/yes_steve_model/auth/owner.ysm");
        Files.createDirectories(ownerFile.getParent());
        Files.writeString(ownerFile, "owner", StandardCharsets.UTF_8);
        CapturingLog log = new CapturingLog();
        PlatformManifest loaded = new ManifestStore(path).loadOrCreate(log);
        assertEquals(0, loaded.modelCount());
        assertEquals(0, loaded.totalGrants());
        assertTrue(log.allText().contains("平台模型清单损坏"));
        assertFalse(log.allText().contains(TestSupport.SECRET));
        try (var files = Files.list(path.getParent())) {
            List<Path> backups = files.filter(item -> item.getFileName().toString().contains(".corrupt-")).toList();
            assertEquals(1, backups.size());
        }
        assertFalse(Files.exists(path));
        assertTrue(Files.isRegularFile(ownerFile));
    }

    @Test
    void loadsPartialJsonWithNullCollectionsAndEmptyPlayerSetsSafely() throws Exception {
        Path path = tempDir.resolve("config/manifest.json");
        Files.createDirectories(path.getParent());
        Files.writeString(
                path,
                "{\"models\":null,\"players\":{\"" + PLAYER + "\":{\"playerName\":\"Steve\",\"ysmModelIds\":null}}}",
                StandardCharsets.UTF_8);
        PlatformManifest loaded = new ManifestStore(path).loadOrCreate(new CapturingLog());
        assertEquals(0, loaded.modelCount());
        assertEquals(0, loaded.totalGrants());
        assertTrue(loaded.playerOrNull(PLAYER).modelIds().isEmpty());
        loaded.player(PLAYER, "Steve").modelIds().add("ysm-platform/platform-1.ysm");
        assertEquals(1, loaded.totalGrants());
        assertTrue(loaded.isReferenced("ysm-platform/platform-1.ysm"));
    }

    @Test
    void migratesPhase3BGrantsIntoKnownReferencesAndPersistsPendingCleanupTimestamps() throws Exception {
        Path path = tempDir.resolve("config/ysm_platform_server_manifest.json");
        Files.createDirectories(path.getParent());
        String legacy = "{\n"
                + "  \"models\": {\"1\": {\"platformId\":1,\"name\":\"旧模型\",\"version\":\"1.0\",\"sourceType\":\"upload\","
                + "\"fileSize\":100,\"sha256\":\"" + "a".repeat(64) + "\",\"relativePath\":\"ysm-platform/platform-1.ysm\","
                + "\"ysmModelId\":\"ysm-platform/platform-1.ysm\",\"updatedAt\":\"2026-12-30T00:00:00Z\"}},\n"
                + "  \"players\": {\"" + PLAYER + "\": {\"playerName\":\"Steve\",\"ysmModelIds\":[\"ysm-platform/platform-1.ysm\"]}}\n"
                + "}";
        Files.writeString(path, legacy, StandardCharsets.UTF_8);
        PlatformManifest loaded = new ManifestStore(path).loadOrCreate(new CapturingLog());
        PlatformManifest.ManagedModel model = loaded.model(1);
        assertEquals(Set.of(PLAYER.toString()), model.knownReferencingPlayerUuids());
        assertEquals(1, loaded.knownPlayerCount());
        assertEquals("active", model.cleanupState());
        assertTrue(model.downloadedAtMillis() > 0, "legacy updatedAt should seed downloadedAtMillis");

        long now = 1_700_000_000_000L;
        PlatformManifest.ObservationResult result = loaded.recordObservedAuthorizations(
                PLAYER, "Steve", Set.of(), now, 3L * 86_400_000L, false);
        assertEquals(1, result.newlyPending().size());
        assertEquals(0, model.knownReferenceCount());
        assertTrue(model.isPendingCleanup());
        assertEquals(now, model.zeroReferencedAtMillis());
        assertEquals(now + 3L * 86_400_000L, model.cleanupDueAtMillis());

        PlatformManifest.ObservationResult canceled = loaded.recordObservedAuthorizations(
                PLAYER, "Steve", Set.of(1L), now + 1000L, 3L * 86_400_000L, false);
        assertEquals(1, canceled.canceledPending().size());
        assertFalse(model.isPendingCleanup());
        assertEquals(Set.of(PLAYER.toString()), model.knownReferencingPlayerUuids());

        long zeroAt = now + 5000L;
        loaded.recordObservedAuthorizations(PLAYER, "Steve", Set.of(), zeroAt, 86_400_000L, false);
        assertTrue(model.isPendingCleanup());
        Path savedPath = tempDir.resolve("config/cleanup-roundtrip.json");
        ManifestStore store = new ManifestStore(savedPath);
        store.save(loaded);
        PlatformManifest reloaded = new ManifestStore(savedPath).loadOrCreate(new CapturingLog());
        PlatformManifest.ManagedModel restored = reloaded.model(1);
        assertTrue(restored.isPendingCleanup());
        assertEquals(zeroAt, restored.zeroReferencedAtMillis());
        assertEquals(zeroAt + 86_400_000L, restored.cleanupDueAtMillis());
        assertEquals(0, restored.knownReferenceCount());
        assertEquals(1, reloaded.knownPlayerCount());
        assertEquals(1, reloaded.totalGrants(), "legacy platform YSM grant remains as residual until cleanup removes it natively");
    }
}
