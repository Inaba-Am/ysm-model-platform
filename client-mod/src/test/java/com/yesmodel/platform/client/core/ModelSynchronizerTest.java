package com.yesmodel.platform.client.core;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.stream.Stream;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

class ModelSynchronizerTest {
    private static final String UUID = "11111111-1111-4111-8111-111111111111";
    private static final long MAX = 256L * 1024 * 1024;
    private static final long NOW = 1_700_000_000_000L;

    @TempDir
    Path root;
    private Path managedDir;
    private PlayerStateStore store;
    private PlayerState state;
    private final List<Long> downloadCalls = new ArrayList<>();

    @BeforeEach
    void setUp() {
        managedDir = root.resolve("game/config/yes_steve_model/custom/ysm-platform").resolve(UUID);
        store = new PlayerStateStore(root.resolve("platform-data/players"));
        state = new PlayerState(UUID);
        downloadCalls.clear();
    }

    private static RemoteModel remote(long id, String name, byte[] data) {
        return new RemoteModel(id, name, "upload", "https://platform.example/api/models/" + id + "/download",
                Sha256.ofBytes(data), data.length);
    }

    private ModelSynchronizer.Downloader writing(byte[] data) {
        return (model, tempFile, progress) -> {
            downloadCalls.add(model.id());
            Files.createDirectories(tempFile.getParent());
            Files.write(tempFile, data);
            if (progress != null) {
                progress.onProgress(data.length / 2, data.length);
                progress.onProgress(data.length, data.length);
            }
        };
    }

    private ModelSynchronizer.SyncOutcome sync(List<RemoteModel> models, ModelSynchronizer.Downloader downloader)
            throws IOException {
        return ModelSynchronizer.sync(managedDir, state, store, models, downloader, null, NOW, MAX);
    }

    private List<Path> ysmFiles() throws IOException {
        if (!Files.isDirectory(managedDir)) {
            return List.of();
        }
        try (Stream<Path> files = Files.list(managedDir)) {
            return files.filter(Files::isRegularFile).filter(p -> p.getFileName().toString().endsWith(".ysm")).sorted()
                    .toList();
        }
    }

    private List<Path> partFiles() throws IOException {
        Path tmp = managedDir.resolve(PlayerState.TMP_DIR);
        if (!Files.isDirectory(tmp)) {
            return List.of();
        }
        try (Stream<Path> files = Files.list(tmp)) {
            return files.filter(p -> p.getFileName().toString().endsWith(".part")).toList();
        }
    }

    @Test
    void freshInstallWritesVerifiedFilesAndSecondSyncIsUnchanged() throws Exception {
        byte[] first = TestYsmFiles.valid(512, 1);
        byte[] second = TestYsmFiles.valid(1024, 2);
        List<RemoteModel> models = List.of(remote(1, "Alpha Model", first), remote(2, "测试 模型", second));

        ModelSynchronizer.Downloader byId = (model, tempFile, progress) -> {
            downloadCalls.add(model.id());
            Files.createDirectories(tempFile.getParent());
            Files.write(tempFile, model.id() == 1 ? first : second);
        };
        ModelSynchronizer.SyncOutcome ok = sync(models, byId);
        assertTrue(ok.failed.isEmpty(), "unexpected failures: " + ok.failed.size());
        assertEquals(2, ok.installed.size());
        assertEquals(0, ok.updated.size());
        assertEquals(List.of(1L, 2L), downloadCalls);
        assertEquals(2, ysmFiles().size());
        Path file1 = managedDir.resolve(SafeFiles.managedFileName(1, "Alpha Model"));
        Path file2 = managedDir.resolve(SafeFiles.managedFileName(2, "测试 模型"));
        assertTrue(Files.exists(file1));
        assertTrue(Files.exists(file2));
        assertTrue(java.util.Arrays.equals(first, Files.readAllBytes(file1)));
        assertTrue(java.util.Arrays.equals(second, Files.readAllBytes(file2)));
        assertEquals(2, state.installed.size());
        assertEquals(Sha256.ofBytes(first), state.installed.get(1L).sha256Hash);
        assertTrue(partFiles().isEmpty());
        assertFalse(Files.exists(managedDir.resolve(PlayerState.TMP_DIR)), ".tmp 目录应清理为空并移除");

        // 已持久化：重新从磁盘读状态
        PlayerState reloaded = store.load(UUID);
        assertEquals(2, reloaded.installed.size());
        assertEquals(Sha256.ofBytes(second), reloaded.installed.get(2L).sha256Hash);

        // 第二次同步：全部 unchanged，不重复下载
        downloadCalls.clear();
        ModelSynchronizer.SyncOutcome again = sync(models, byId);
        assertEquals(0, again.installed.size());
        assertEquals(0, again.updated.size());
        assertEquals(2, again.unchanged.size());
        assertTrue(again.failed.isEmpty());
        assertTrue(downloadCalls.isEmpty());
        assertEquals(2, ysmFiles().size());
    }

    @Test
    void updateReplacesContentAndKeepsOnlyCurrentVersion() throws Exception {
        byte[] v1 = TestYsmFiles.valid(400, 10);
        byte[] v2 = TestYsmFiles.valid(600, 11);
        byte[] v3 = TestYsmFiles.valid(800, 12);
        RemoteModel oldModel = remote(7, "Alpha", v1);
        assertEquals(1, sync(List.of(oldModel), writing(v1)).installed.size());
        Path oldFile = managedDir.resolve("7-Alpha.ysm");
        assertTrue(Files.exists(oldFile));

        // 同名内容更新
        ModelSynchronizer.SyncOutcome update = sync(List.of(remote(7, "Alpha", v2)), writing(v2));
        assertEquals(1, update.updated.size());
        assertTrue(update.installed.isEmpty());
        assertTrue(update.failed.isEmpty());
        assertTrue(java.util.Arrays.equals(v2, Files.readAllBytes(oldFile)));
        assertEquals(1, ysmFiles().size());
        assertTrue(partFiles().isEmpty());
        assertEquals(Sha256.ofBytes(v2), store.load(UUID).installed.get(7L).sha256Hash);

        // 同时改名 + 更新内容：旧文件名被删除，只留当前版本
        ModelSynchronizer.SyncOutcome renamedUpdate = sync(List.of(remote(7, "Beta", v3)), writing(v3));
        assertEquals(1, renamedUpdate.updated.size());
        assertTrue(renamedUpdate.failed.isEmpty());
        assertFalse(Files.exists(oldFile));
        Path newFile = managedDir.resolve("7-Beta.ysm");
        assertTrue(Files.exists(newFile));
        assertTrue(java.util.Arrays.equals(v3, Files.readAllBytes(newFile)));
        assertEquals(List.of(newFile), ysmFiles());
        assertEquals("7-Beta.ysm", store.load(UUID).installed.get(7L).fileName);
        assertFalse(Files.exists(managedDir.resolve(PlayerState.TMP_DIR)), "旧版本备份不应残留");
    }

    @Test
    void metadataOnlyRenameDoesNotRedownload() throws Exception {
        byte[] data = TestYsmFiles.valid(300, 20);
        sync(List.of(remote(3, "Old Name", data)), writing(data));
        assertEquals(1, downloadCalls.size());
        downloadCalls.clear();

        ModelSynchronizer.SyncOutcome outcome = sync(List.of(remote(3, "New Name", data)), writing(data));
        assertTrue(outcome.failed.isEmpty());
        assertEquals(1, outcome.updated.size());
        assertTrue(downloadCalls.isEmpty(), "内容未变时只做本地重命名，不应重新下载");
        assertFalse(Files.exists(managedDir.resolve("3-Old_Name.ysm")));
        Path renamed = managedDir.resolve("3-New_Name.ysm");
        assertTrue(Files.exists(renamed));
        assertTrue(java.util.Arrays.equals(data, Files.readAllBytes(renamed)));
        assertEquals(List.of(renamed), ysmFiles());
        assertEquals("New Name", store.load(UUID).installed.get(3L).name);
    }

    @Test
    void hashMismatchKeepsOldModelAndOldManifest() throws Exception {
        byte[] oldData = TestYsmFiles.valid(300, 30);
        byte[] newData = TestYsmFiles.valid(300, 31);
        byte[] corrupted = TestYsmFiles.corruptSameSize(newData, 0x5A);
        sync(List.of(remote(1, "Model", oldData)), writing(oldData));
        Path file = managedDir.resolve("1-Model.ysm");

        ModelSynchronizer.SyncOutcome outcome = sync(List.of(remote(1, "Model", newData)), writing(corrupted));
        assertEquals(1, outcome.failed.size());
        assertTrue(outcome.failed.get(0).reason.contains("SHA-256"), outcome.failed.get(0).reason);
        assertTrue(outcome.failed.get(0).oldVersionKept);
        assertTrue(outcome.updated.isEmpty());
        assertTrue(java.util.Arrays.equals(oldData, Files.readAllBytes(file)), "校验失败必须保留旧模型文件");
        PlayerState reloaded = store.load(UUID);
        assertEquals(Sha256.ofBytes(oldData), reloaded.installed.get(1L).sha256Hash, "旧清单必须保持不变");
        assertEquals("1-Model.ysm", reloaded.installed.get(1L).fileName);
        assertEquals(List.of(file), ysmFiles());
        assertTrue(partFiles().isEmpty(), "失败后临时文件必须清理");
    }

    @Test
    void sizeMismatchKeepsOldModel() throws Exception {
        byte[] oldData = TestYsmFiles.valid(300, 40);
        byte[] newData = TestYsmFiles.valid(500, 41);
        byte[] truncated = java.util.Arrays.copyOf(newData, newData.length - 8);
        sync(List.of(remote(2, "Model", oldData)), writing(oldData));
        Path file = managedDir.resolve("2-Model.ysm");

        ModelSynchronizer.SyncOutcome outcome = sync(List.of(remote(2, "Model", newData)), writing(truncated));
        assertEquals(1, outcome.failed.size());
        assertTrue(outcome.failed.get(0).reason.contains("大小"), outcome.failed.get(0).reason);
        assertTrue(outcome.failed.get(0).oldVersionKept);
        assertTrue(java.util.Arrays.equals(oldData, Files.readAllBytes(file)));
        assertEquals(Sha256.ofBytes(oldData), store.load(UUID).installed.get(2L).sha256Hash);
        assertTrue(partFiles().isEmpty());
    }

    @Test
    void invalidYsmTypeIsRejectedEvenWhenHashAndSizeMatch() throws Exception {
        byte[] zip = new byte[128];
        zip[0] = 'P';
        zip[1] = 'K';
        zip[2] = 3;
        zip[3] = 4;
        ModelSynchronizer.SyncOutcome outcome = sync(List.of(remote(5, "Fake", zip)), writing(zip));
        assertEquals(1, outcome.failed.size());
        assertTrue(outcome.failed.get(0).reason.contains("YSGP"), outcome.failed.get(0).reason);
        assertFalse(outcome.failed.get(0).oldVersionKept);
        assertTrue(ysmFiles().isEmpty());
        assertTrue(state.installed.isEmpty());
        assertTrue(store.load(UUID).installed.isEmpty());
        assertTrue(partFiles().isEmpty());
    }

    @Test
    void downloadFailureKeepsOldModelAndCleansTempFile() throws Exception {
        byte[] oldData = TestYsmFiles.valid(300, 50);
        sync(List.of(remote(1, "Model", oldData)), writing(oldData));
        Path file = managedDir.resolve("1-Model.ysm");

        ModelSynchronizer.Downloader failing = (model, tempFile, progress) -> {
            Files.write(tempFile, new byte[] {1, 2, 3}, java.nio.file.StandardOpenOption.CREATE,
                    java.nio.file.StandardOpenOption.TRUNCATE_EXISTING);
            throw new IOException("boom");
        };
        byte[] newData = TestYsmFiles.valid(400, 51);
        ModelSynchronizer.SyncOutcome outcome = sync(List.of(remote(1, "Model", newData)), failing);
        assertEquals(1, outcome.failed.size());
        assertTrue(outcome.failed.get(0).reason.contains("下载失败"), outcome.failed.get(0).reason);
        assertTrue(outcome.failed.get(0).oldVersionKept);
        assertTrue(java.util.Arrays.equals(oldData, Files.readAllBytes(file)));
        assertEquals(Sha256.ofBytes(oldData), store.load(UUID).installed.get(1L).sha256Hash);
        assertTrue(partFiles().isEmpty());
    }

    @Test
    void revokedOrDeletedModelsAreRemovedButPlayerOwnedFilesAreUntouched() throws Exception {
        byte[] d1 = TestYsmFiles.valid(300, 60);
        byte[] d2 = TestYsmFiles.valid(320, 61);
        ModelSynchronizer.Downloader byId = (model, tempFile, progress) -> {
            Files.createDirectories(tempFile.getParent());
            Files.write(tempFile, model.id() == 1 ? d1 : d2);
        };
        sync(List.of(remote(1, "Keep", d1), remote(2, "Revoke", d2)), byId);
        assertEquals(2, ysmFiles().size());

        // 玩家自己放在 YSM custom 目录（平台管理目录之外）的文件
        Path customRoot = managedDir.getParent().getParent();
        Path own = customRoot.resolve("my-own-model.ysm");
        Files.write(own, "player owned".getBytes(StandardCharsets.UTF_8));
        // 平台管理目录内但不在平台清单里的未知文件也不删除
        Path unknown = managedDir.resolve("notes.txt");
        Files.writeString(unknown, "not managed by platform");

        ModelSynchronizer.SyncOutcome outcome = sync(List.of(remote(1, "Keep", d1)), byId);
        assertTrue(outcome.failed.isEmpty());
        assertEquals(1, outcome.removed.size());
        assertEquals("Revoke", outcome.removed.get(0).name);
        assertFalse(Files.exists(managedDir.resolve("2-Revoke.ysm")));
        assertTrue(Files.exists(managedDir.resolve("1-Keep.ysm")));
        assertEquals(List.of(1L), new ArrayList<>(store.load(UUID).installed.keySet()));
        assertTrue(Files.exists(own), "平台绝不能删除玩家自己放在 YSM 目录里的文件");
        assertTrue(Files.exists(unknown), "平台只删除自己清单记录过的文件");
        assertTrue(java.util.Arrays.equals(d1, Files.readAllBytes(managedDir.resolve("1-Keep.ysm"))));
    }

    @Test
    void invalidMetadataIsReportedWithoutDownloadOrDeletion() throws Exception {
        byte[] oldData = TestYsmFiles.valid(300, 70);
        sync(List.of(remote(1, "Keep", oldData)), writing(oldData));
        downloadCalls.clear();

        RemoteModel missingHash = new RemoteModel(1, "Keep", "upload", "https://p/1", "not-a-sha", oldData.length);
        RemoteModel tooBig = new RemoteModel(2, "Huge", "url", "https://p/2", Sha256.ofBytes(oldData), MAX + 1);
        ModelSynchronizer.Downloader mustNotBeCalled = (model, tempFile, progress) -> {
            throw new AssertionError("invalid metadata must not trigger a download");
        };
        ModelSynchronizer.SyncOutcome outcome = sync(List.of(missingHash, tooBig), mustNotBeCalled);
        assertEquals(2, outcome.failed.size());
        assertTrue(outcome.failed.get(0).reason.contains("SHA-256"), outcome.failed.get(0).reason);
        assertTrue(outcome.failed.get(0).oldVersionKept);
        assertTrue(outcome.failed.get(1).reason.contains("超过客户端上限"), outcome.failed.get(1).reason);
        // 模型 1 仍在远端列表（元数据不合法）→ 不删除本地旧模型
        assertTrue(Files.exists(managedDir.resolve("1-Keep.ysm")));
        assertEquals(1, store.load(UUID).installed.size());
        assertTrue(downloadCalls.isEmpty());
    }

    @Test
    void missingLocalFileIsRedownloaded() throws Exception {
        byte[] data = TestYsmFiles.valid(300, 80);
        sync(List.of(remote(4, "Model", data)), writing(data));
        Path file = managedDir.resolve("4-Model.ysm");
        Files.delete(file);
        downloadCalls.clear();

        ModelSynchronizer.SyncOutcome outcome = sync(List.of(remote(4, "Model", data)), writing(data));
        assertEquals(1, outcome.updated.size());
        assertEquals(List.of(4L), downloadCalls);
        assertTrue(Files.exists(file));
        assertTrue(java.util.Arrays.equals(data, Files.readAllBytes(file)));
    }

    @Test
    void staleFilesFromPreviousFailedCleanupAreRetried() throws Exception {
        byte[] data = TestYsmFiles.valid(300, 90);
        sync(List.of(remote(1, "Model", data)), writing(data));
        Path stale = managedDir.resolve("1-OldName.ysm");
        Files.write(stale, data);
        state.staleFiles.add("1-OldName.ysm");
        store.save(state);

        ModelSynchronizer.SyncOutcome outcome = sync(List.of(remote(1, "Model", data)), writing(data));
        assertTrue(outcome.failed.isEmpty());
        assertFalse(Files.exists(stale));
        assertTrue(store.load(UUID).staleFiles.isEmpty());
        assertEquals(1, ysmFiles().size());
    }

    @Test
    void progressAndDuplicateIdsAreHandled() throws Exception {
        byte[] data = TestYsmFiles.valid(300, 100);
        RemoteModel model = remote(8, "Progress", data);
        List<Long> progressValues = new ArrayList<>();
        AtomicInteger calls = new AtomicInteger();
        ModelSynchronizer.Downloader downloader = (m, tempFile, progress) -> {
            calls.incrementAndGet();
            Files.write(tempFile, data);
            progress.onProgress(100, data.length);
            progress.onProgress(data.length, data.length);
        };
        ModelSynchronizer.SyncOutcome outcome = ModelSynchronizer.sync(managedDir, state, store,
                List.of(model, model), downloader, (downloaded, total) -> progressValues.add(downloaded),
                1000L, MAX);
        assertEquals(1, outcome.installed.size());
        assertEquals(1, outcome.failed.size());
        assertTrue(outcome.failed.get(0).reason.contains("重复"));
        assertEquals(1, calls.get());
        assertEquals(List.of(100L, (long) data.length), progressValues);
        assertNotEquals(0, ysmFiles().size());
    }
}
