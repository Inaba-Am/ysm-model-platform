package com.yesmodel.platform.server.core;

import static com.yesmodel.platform.server.core.TestSupport.PLAYER;
import static com.yesmodel.platform.server.core.TestSupport.PLAYER2;
import static com.yesmodel.platform.server.core.TestSupport.SECRET;
import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.yesmodel.platform.server.config.ServerSettings;
import com.yesmodel.platform.server.core.TestSupport.CapturingLog;
import com.yesmodel.platform.server.core.TestSupport.FakeHost;
import com.yesmodel.platform.server.core.TestSupport.FakeYsmBridge;
import com.yesmodel.platform.server.core.TestSupport.ManualScheduler;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Clock;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.TimeUnit;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

class ModelSyncServiceTest {
    @TempDir
    Path tempDir;

    private static ServerSettings syncSettings(boolean download, boolean auth, boolean reload, boolean keep, int debounceMs) {
        return TestSupport.settings(
                ServerSettings.KEY_API_BASE_URL, "http://127.0.0.1:8765",
                ServerSettings.KEY_API_KEY, SECRET,
                ServerSettings.KEY_MAX_MODEL_SIZE_MB, 10,
                ServerSettings.KEY_DOWNLOAD_TIMEOUT_SECONDS, 20,
                ServerSettings.KEY_AUTO_DOWNLOAD_MODELS, download,
                ServerSettings.KEY_AUTO_AUTH_ENABLED, auth,
                ServerSettings.KEY_AUTO_RELOAD_ENABLED, reload,
                ServerSettings.KEY_KEEP_UNREFERENCED_MODELS, keep,
                ServerSettings.KEY_RELOAD_DEBOUNCE_MS, debounceMs,
                ServerSettings.KEY_RELOAD_TIMEOUT_SECONDS, 10);
    }

    static final class FakeDownloader implements ModelArtifactDownloader {
        final Map<Long, byte[]> contents = new HashMap<>();
        final Map<Long, CompletableFuture<Void>> gates = new HashMap<>();
        final Set<Long> failIds = new HashSet<>();
        final Set<Long> corruptIds = new HashSet<>();
        final List<Long> calls = new ArrayList<>();
        boolean closed;

        @Override
        public CompletableFuture<DownloadOutcome> download(
                AuthorizedModel model, Path targetFile, Path tempFile, ServerSettings settings) {
            calls.add(model.id());
            CompletableFuture<Void> gate = gates.get(model.id());
            if (gate != null) {
                return gate.thenApply(ignored -> writeTemp(model, tempFile));
            }
            return CompletableFuture.completedFuture(writeTemp(model, tempFile));
        }

        private DownloadOutcome writeTemp(AuthorizedModel model, Path tempFile) {
            if (failIds.contains(model.id())) {
                return DownloadOutcome.failure("模拟下载失败");
            }
            byte[] content = corruptIds.contains(model.id())
                    ? new byte[] {1, 2, 3}
                    : contents.get(model.id());
            if (content == null) {
                return DownloadOutcome.failure("测试未提供内容");
            }
            try {
                Files.createDirectories(tempFile.getParent());
                Files.write(tempFile, content);
                return DownloadOutcome.success(content.length);
            } catch (IOException ex) {
                return DownloadOutcome.failure("模拟写入临时文件失败");
            }
        }

        @Override
        public void close() {
            closed = true;
        }
    }

    private final class Harness implements AutoCloseable {
        final Path authRoot;
        final Path manifestPath;
        final FakeHost host = new FakeHost();
        final ManualScheduler scheduler = new ManualScheduler();
        final FakeDownloader downloader = new FakeDownloader();
        final FakeYsmBridge ysm = new FakeYsmBridge();
        final CapturingLog log = new CapturingLog();
        final ManifestStore store;
        final ModelSyncService service;
        ServerSettings settings;

        Harness(ServerSettings settings) {
            this.settings = settings;
            this.authRoot = tempDir.resolve("config/yes_steve_model/auth");
            this.manifestPath = tempDir.resolve("config/ysm_platform_server_manifest.json");
            this.store = new ManifestStore(manifestPath);
            this.host.addPlayer(new OnlinePlayer("Steve", PLAYER));
            this.host.addPlayer(new OnlinePlayer("Alex", PLAYER2));
            this.service = new ModelSyncService(
                    store, authRoot, log, host, scheduler, downloader, ysm, () -> this.settings, Clock.systemUTC());
            this.service.initialize();
        }

        AuthorizedModel artifact(long id, String name, String version, String payload) {
            byte[] content = TestSupport.validYsmBytes(payload.getBytes(StandardCharsets.UTF_8));
            AuthorizedModel model = TestSupport.uploadArtifact(id, name, version, content);
            downloader.contents.put(id, content);
            return model;
        }

        Path target(long id) {
            return authRoot.resolve("ysm-platform").resolve("platform-" + id + ".ysm");
        }

        CompletableFuture<SyncReport> start(String player, UUID uuid, List<AuthorizedModel> models) {
            CompletableFuture<SyncReport> future = service.syncPlayer(uuid, player, models);
            scheduler.advance(0);
            return future;
        }

        @Override
        public void close() {
            service.close();
        }
    }

    private static String authAdd(String player, String ysmId) {
        return "ysm auth " + player + " add \"" + ysmId + "\"";
    }

    private static String authRemove(String player, String ysmId) {
        return "ysm auth " + player + " remove \"" + ysmId + "\"";
    }

    @Test
    void newModelDownloadsAtomicallyRegistersManifestAndAuthorizesOnlyAfterAsyncReloadCompletes() throws Exception {
        try (Harness h = new Harness(syncSettings(true, true, true, false, 0))) {
            h.ysm.autoCompleteReload = false;
            AuthorizedModel model = h.artifact(3, "星穹列车", "1.2.3", "new-model-content");
            CompletableFuture<SyncReport> future = h.start("Steve", PLAYER, List.of(model));
            assertEquals(List.of(3L), h.downloader.calls);
            assertTrue(Files.isRegularFile(h.target(3)));
            assertArrayEquals(h.downloader.contents.get(3L), Files.readAllBytes(h.target(3)));
            assertFalse(Files.exists(h.target(3).resolveSibling(".platform-3.ysm.test.part")));
            PlatformManifest.ManagedModel managed = h.store.current().model(3);
            assertNotNull(managed);
            assertEquals(model.sha256Hash(), managed.sha256());
            assertEquals("ysm-platform/platform-3.ysm", managed.ysmModelId());
            assertEquals(model.fileSize(), managed.fileSize());
            assertEquals(List.of("ysm model reload"), h.ysm.commands, "auth must wait for YSM reload completion");
            assertFalse(future.isDone());
            h.ysm.completePendingReload();
            h.scheduler.advance(100);
            SyncReport report = future.get(2, TimeUnit.SECONDS);
            assertTrue(report.success(), report.summary());
            assertEquals(1, report.readyModels());
            assertEquals(1, report.downloadedModels());
            assertEquals(1, report.addedGrants());
            assertTrue(report.reloadRequested());
            assertEquals(List.of("ysm model reload", authAdd("Steve", "ysm-platform/platform-3.ysm")), h.ysm.commands);
            assertEquals(1, h.ysm.reloadDispatches, "one batch reload, no redundant second reload");
            assertTrue(h.store.current().playerOrNull(PLAYER).modelIds().contains("ysm-platform/platform-3.ysm"));
            try (var files = Files.list(h.target(3).getParent())) {
                assertEquals(List.of(h.target(3)), files.toList(), "no temp files left after atomic move");
            }
            assertFalse(h.log.allText().contains(SECRET));
            assertFalse(Files.readString(h.manifestPath, StandardCharsets.UTF_8).contains(SECRET));
        }
    }

    @Test
    void validManagedFileIsReusedWithoutDownloadButStillAuthorizedAndRefreshedOnce() throws Exception {
        try (Harness h = new Harness(syncSettings(true, true, true, false, 0))) {
            AuthorizedModel model = h.artifact(3, "星穹列车", "1.0", "content-v1");
            assertTrue(h.start("Steve", PLAYER, List.of(model)).get(2, TimeUnit.SECONDS).success());
            h.downloader.calls.clear();
            h.ysm.commands.clear();
            h.ysm.reloadDispatches = 0;
            SyncReport report = h.start("Steve", PLAYER, List.of(model)).get(2, TimeUnit.SECONDS);
            assertTrue(report.success(), report.summary());
            assertEquals(0, report.downloadedModels());
            assertEquals(1, report.reusedModels());
            assertEquals(1, report.readyModels());
            assertTrue(h.downloader.calls.isEmpty(), "correct existing file should not be downloaded again");
            assertEquals(List.of(authAdd("Steve", "ysm-platform/platform-3.ysm"), "ysm model reload"), h.ysm.commands);
            assertEquals(1, h.ysm.reloadDispatches);
        }
    }

    @Test
    void authorUpdateReplacesAtomicallyAndRefreshesOnceWithNewContent() throws Exception {
        try (Harness h = new Harness(syncSettings(true, true, true, false, 0))) {
            AuthorizedModel v1 = h.artifact(3, "星穹列车", "1.0", "old-content");
            assertTrue(h.start("Steve", PLAYER, List.of(v1)).get(2, TimeUnit.SECONDS).success());
            byte[] oldBytes = Files.readAllBytes(h.target(3));
            String oldHash = h.store.current().model(3).sha256();
            h.downloader.calls.clear();
            h.ysm.commands.clear();
            h.ysm.reloadDispatches = 0;
            h.ysm.autoCompleteReload = false;
            AuthorizedModel v2 = h.artifact(3, "星穹列车", "2.0", "new-updated-content");
            CompletableFuture<SyncReport> future = h.start("Steve", PLAYER, List.of(v2));
            assertArrayEquals(h.downloader.contents.get(3L), Files.readAllBytes(h.target(3)), "file replaced before reload");
            assertFalse(java.util.Arrays.equals(oldBytes, Files.readAllBytes(h.target(3))));
            assertEquals(v2.sha256Hash(), h.store.current().model(3).sha256());
            assertEquals("2.0", h.store.current().model(3).version());
            assertFalse(oldHash.equals(v2.sha256Hash()));
            assertEquals(List.of("ysm model reload"), h.ysm.commands);
            assertFalse(future.isDone());
            h.ysm.completePendingReload();
            h.scheduler.advance(100);
            SyncReport report = future.get(2, TimeUnit.SECONDS);
            assertTrue(report.success(), report.summary());
            assertEquals(1, report.downloadedModels());
            assertEquals(1, report.addedGrants());
            assertEquals(List.of("ysm model reload", authAdd("Steve", "ysm-platform/platform-3.ysm")), h.ysm.commands);
            assertEquals(1, h.ysm.reloadDispatches);
            try (var files = Files.list(h.target(3).getParent())) {
                assertEquals(List.of(h.target(3)), files.toList());
            }
        }
    }

    @Test
    void downloadOrTempVerificationFailureKeepsOldModelAndDoesNotAuthorizeOrReload() throws Exception {
        try (Harness h = new Harness(syncSettings(true, true, true, false, 0))) {
            AuthorizedModel v1 = h.artifact(3, "星穹列车", "1.0", "stable-v1");
            assertTrue(h.start("Steve", PLAYER, List.of(v1)).get(2, TimeUnit.SECONDS).success());
            byte[] oldBytes = Files.readAllBytes(h.target(3));
            String oldHash = h.store.current().model(3).sha256();
            AuthorizedModel v2 = h.artifact(3, "星穹列车", "2.0", "will-fail");
            h.downloader.failIds.add(3L);
            h.downloader.calls.clear();
            h.ysm.commands.clear();
            SyncReport failed = h.start("Steve", PLAYER, List.of(v2)).get(2, TimeUnit.SECONDS);
            assertFalse(failed.success());
            assertEquals(0, failed.addedGrants());
            assertTrue(failed.errorMessages().stream().anyMatch(line -> line.contains("模拟下载失败")));
            assertArrayEquals(oldBytes, Files.readAllBytes(h.target(3)), "failed download must keep old model intact");
            assertEquals(oldHash, h.store.current().model(3).sha256());
            assertTrue(h.ysm.commands.isEmpty(), "failed provisioning must not authorize or reload");
            try (var files = Files.list(h.target(3).getParent())) {
                assertEquals(List.of(h.target(3)), files.toList(), "failed temp file must be cleaned");
            }

            h.downloader.failIds.clear();
            h.downloader.corruptIds.add(3L);
            h.ysm.commands.clear();
            SyncReport corrupt = h.start("Steve", PLAYER, List.of(v2)).get(2, TimeUnit.SECONDS);
            assertFalse(corrupt.success());
            assertTrue(corrupt.errorMessages().stream().anyMatch(line -> line.contains("大小校验失败") || line.contains("SHA-256")));
            assertArrayEquals(oldBytes, Files.readAllBytes(h.target(3)), "temp verification failure must keep old file");
            assertEquals(oldHash, h.store.current().model(3).sha256());
            assertTrue(h.ysm.commands.isEmpty());
            assertTrue(h.log.allText().contains("模拟下载失败"));
            assertFalse(h.log.allText().contains(SECRET));
        }
    }

    @Test
    void concurrentPlayersSameModelDownloadsOnceAndMergesReloadAndAuthorizesBoth() throws Exception {
        try (Harness h = new Harness(syncSettings(true, true, true, false, 0))) {
            h.ysm.autoCompleteReload = false;
            AuthorizedModel model = h.artifact(3, "并发模型", "1.0", "concurrent-content");
            CompletableFuture<Void> gate = new CompletableFuture<>();
            h.downloader.gates.put(3L, gate);
            CompletableFuture<SyncReport> first = h.start("Steve", PLAYER, List.of(model));
            CompletableFuture<SyncReport> second = h.start("Alex", PLAYER2, List.of(model));
            assertEquals(List.of(3L), h.downloader.calls, "same model download must be deduplicated");
            gate.complete(null);
            h.scheduler.advance(0);
            assertEquals(1, h.ysm.reloadDispatches, "multiple waiting players share one reload batch");
            assertEquals(List.of("ysm model reload"), h.ysm.commands, "no auth before reload completion");
            assertFalse(first.isDone());
            assertFalse(second.isDone());
            h.ysm.completePendingReload();
            h.scheduler.advance(100);
            assertTrue(first.get(2, TimeUnit.SECONDS).success());
            assertTrue(second.get(2, TimeUnit.SECONDS).success());
            assertEquals(List.of(3L), h.downloader.calls);
            assertEquals(1, h.ysm.reloadDispatches);
            assertTrue(h.ysm.commands.contains(authAdd("Steve", "ysm-platform/platform-3.ysm")));
            assertTrue(h.ysm.commands.contains(authAdd("Alex", "ysm-platform/platform-3.ysm")));
            assertEquals(3, h.ysm.commands.size(), "1 reload + 2 auth add commands");
            assertTrue(h.store.current().playerOrNull(PLAYER).modelIds().contains("ysm-platform/platform-3.ysm"));
            assertTrue(h.store.current().playerOrNull(PLAYER2).modelIds().contains("ysm-platform/platform-3.ysm"));
        }
    }

    @Test
    void multipleModelsInOneBatchAreAuthorizedTogetherAfterOneMergedReload() throws Exception {
        try (Harness h = new Harness(syncSettings(true, true, true, false, 500))) {
            AuthorizedModel a = h.artifact(1, "模型甲", "1.0", "model-a");
            AuthorizedModel b = h.artifact(2, "模型乙", "2.0", "model-b");
            AuthorizedModel c = h.artifact(3, "模型丙", "3.0", "model-c");
            CompletableFuture<SyncReport> future = h.start("Steve", PLAYER, List.of(a, b, c));
            assertEquals(List.of(1L, 2L, 3L), h.downloader.calls);
            h.scheduler.advance(499);
            assertEquals(0, h.ysm.reloadDispatches, "reload waits for debounce window to merge batches");
            assertFalse(future.isDone());
            h.scheduler.advance(1);
            SyncReport report = future.get(2, TimeUnit.SECONDS);
            assertTrue(report.success(), report.summary());
            assertEquals(3, report.downloadedModels());
            assertEquals(3, report.addedGrants());
            assertEquals(1, h.ysm.reloadDispatches, "three models must share one reload");
            assertEquals(4, h.ysm.commands.size());
            assertEquals("ysm model reload", h.ysm.commands.get(0));
            assertEquals(authAdd("Steve", "ysm-platform/platform-1.ysm"), h.ysm.commands.get(1));
            assertEquals(authAdd("Steve", "ysm-platform/platform-2.ysm"), h.ysm.commands.get(2));
            assertEquals(authAdd("Steve", "ysm-platform/platform-3.ysm"), h.ysm.commands.get(3));
        }
    }

    @Test
    void revocationRemovesOnlyTrackedPlatformGrantsThenCleansUnreferencedManagedFileAndReloads() throws Exception {
        try (Harness h = new Harness(syncSettings(true, true, true, false, 0))) {
            AuthorizedModel model = h.artifact(3, "待撤销", "1.0", "revoked-model");
            assertTrue(h.start("Steve", PLAYER, List.of(model)).get(2, TimeUnit.SECONDS).success());
            Path ownerFile = h.authRoot.resolve("owner-manual.ysm");
            Path ownerInPlatformDir = h.authRoot.resolve("ysm-platform/owner-note.txt");
            Files.createDirectories(ownerInPlatformDir.getParent());
            byte[] ownerBytes = "owner-owned-model".getBytes(StandardCharsets.UTF_8);
            Files.write(ownerFile, ownerBytes);
            Files.writeString(ownerInPlatformDir, "owner note", StandardCharsets.UTF_8);
            h.ysm.commands.clear();
            h.ysm.reloadDispatches = 0;
            SyncReport report = h.start("Steve", PLAYER, List.of()).get(2, TimeUnit.SECONDS);
            assertTrue(report.success(), report.summary());
            assertEquals(1, report.removedGrants());
            assertEquals(1, report.removedFiles());
            assertFalse(Files.exists(h.target(3)));
            assertArrayEquals(ownerBytes, Files.readAllBytes(ownerFile), "owner files must never be deleted");
            assertTrue(Files.exists(ownerInPlatformDir), "untracked file in platform dir must not be deleted");
            assertEquals(0, h.store.current().modelCount());
            assertEquals(0, h.store.current().totalGrants());
            assertEquals(List.of(authRemove("Steve", "ysm-platform/platform-3.ysm"), "ysm model reload"), h.ysm.commands);
            assertEquals(1, h.ysm.reloadDispatches);
            for (String command : h.ysm.commands) {
                assertFalse(command.contains(" clear") || command.contains(" all"), "must never clear owner-manual YSM auth");
            }
            assertFalse(h.log.allText().contains(SECRET));
        }
    }

    @Test
    void modelFileStaysWhileAnotherPlatformGrantReferencesItAndKeepModeRetainsUnreferencedFile() throws Exception {
        try (Harness h = new Harness(syncSettings(true, true, true, false, 0))) {
            AuthorizedModel model = h.artifact(3, "共享模型", "1.0", "shared-content");
            assertTrue(h.start("Steve", PLAYER, List.of(model)).get(2, TimeUnit.SECONDS).success());
            assertTrue(h.start("Alex", PLAYER2, List.of(model)).get(2, TimeUnit.SECONDS).success());
            h.ysm.commands.clear();
            SyncReport steveRevoked = h.start("Steve", PLAYER, List.of()).get(2, TimeUnit.SECONDS);
            assertTrue(steveRevoked.success(), steveRevoked.summary());
            assertEquals(1, steveRevoked.removedGrants());
            assertEquals(0, steveRevoked.removedFiles());
            assertTrue(Files.isRegularFile(h.target(3)), "model still referenced by Alex must stay");
            assertTrue(h.store.current().playerOrNull(PLAYER2).modelIds().contains("ysm-platform/platform-3.ysm"));
            assertTrue(h.store.current().playerOrNull(PLAYER) == null
                    || !h.store.current().playerOrNull(PLAYER).modelIds().contains("ysm-platform/platform-3.ysm"));

            h.settings = syncSettings(true, true, true, true, 0);
            h.ysm.commands.clear();
            h.ysm.reloadDispatches = 0;
            SyncReport alexRevokedKeep = h.start("Alex", PLAYER2, List.of()).get(2, TimeUnit.SECONDS);
            assertTrue(alexRevokedKeep.success(), alexRevokedKeep.summary());
            assertEquals(1, alexRevokedKeep.removedGrants());
            assertEquals(0, alexRevokedKeep.removedFiles());
            assertTrue(Files.isRegularFile(h.target(3)), "keep_unreferenced_models=true retains platform file");
            assertEquals(1, h.store.current().modelCount());
            assertEquals(0, h.store.current().totalGrants());
            assertEquals(1, h.ysm.reloadDispatches, "auth revocation still triggers one merged refresh");
        }
    }

    @Test
    void featureSwitchesIndependentlyControlDownloadAuthAndReload() throws Exception {
        // auto_download_models=false: no download/auth/reload, clear degraded error
        try (Harness noDownload = new Harness(syncSettings(false, true, true, false, 0))) {
            AuthorizedModel model = noDownload.artifact(4, "不下载", "1.0", "no-download");
            SyncReport report = noDownload.start("Steve", PLAYER, List.of(model)).get(2, TimeUnit.SECONDS);
            assertFalse(report.success());
            assertTrue(report.errorMessages().stream().anyMatch(line -> line.contains("auto_download_models=false")));
            assertTrue(noDownload.downloader.calls.isEmpty());
            assertFalse(Files.exists(noDownload.target(4)));
            assertTrue(noDownload.ysm.commands.isEmpty());
        }
        // auto_auth_enabled=false: download + reload, but no auth commands or manifest grants
        try (Harness noAuth = new Harness(syncSettings(true, false, true, false, 0))) {
            AuthorizedModel model = noAuth.artifact(5, "不授权", "1.0", "no-auth");
            SyncReport report = noAuth.start("Steve", PLAYER, List.of(model)).get(2, TimeUnit.SECONDS);
            assertTrue(report.success(), report.summary());
            assertTrue(Files.isRegularFile(noAuth.target(5)));
            assertEquals(List.of("ysm model reload"), noAuth.ysm.commands);
            assertEquals(0, report.addedGrants());
            assertEquals(0, noAuth.store.current().totalGrants());
            assertEquals(1, noAuth.store.current().modelCount(), "new file kept while awaiting manual auth");
            assertTrue(report.message().contains("auto_auth_enabled=false"));
        }
        // auto_reload_enabled=false: download + auth attempted, no reload command, explicit degraded warning
        try (Harness noReload = new Harness(syncSettings(true, true, false, false, 0))) {
            AuthorizedModel model = noReload.artifact(6, "不刷新", "1.0", "no-reload");
            SyncReport report = noReload.start("Steve", PLAYER, List.of(model)).get(2, TimeUnit.SECONDS);
            assertTrue(Files.isRegularFile(noReload.target(6)));
            assertEquals(List.of(authAdd("Steve", "ysm-platform/platform-6.ysm")), noReload.ysm.commands);
            assertEquals(0, noReload.ysm.reloadDispatches);
            assertTrue(report.message().contains("auto_reload_enabled=false"));
        }
    }

    @Test
    void ownerPlacedTargetIsNeverOverwrittenOrDeletedAndOwnerFilesSurviveRescan() throws Exception {
        try (Harness h = new Harness(syncSettings(true, true, true, false, 0))) {
            Path ownerTarget = h.target(3);
            Files.createDirectories(ownerTarget.getParent());
            byte[] ownerContent = "owner-manual-file".getBytes(StandardCharsets.UTF_8);
            Files.write(ownerTarget, ownerContent);
            Path ownerOther = h.authRoot.resolve("manual-pack/owner.ysm");
            Files.createDirectories(ownerOther.getParent());
            Files.write(ownerOther, ownerContent);
            AuthorizedModel model = h.artifact(3, "冲突模型", "1.0", "platform-model");
            SyncReport conflict = h.start("Steve", PLAYER, List.of(model)).get(2, TimeUnit.SECONDS);
            assertFalse(conflict.success());
            assertTrue(conflict.errorMessages().stream().anyMatch(line -> line.contains("非平台管理") || line.contains("拒绝覆盖")));
            assertArrayEquals(ownerContent, Files.readAllBytes(ownerTarget), "owner target must never be overwritten");
            assertTrue(h.downloader.calls.isEmpty());
            assertTrue(h.ysm.commands.isEmpty());
            assertEquals(0, h.store.current().modelCount());
            CompletableFuture<SyncReport> rescanFuture = h.service.rescanManaged();
            h.scheduler.advance(0);
            SyncReport rescan = rescanFuture.get(2, TimeUnit.SECONDS);
            assertTrue(rescan.success(), rescan.summary());
            assertArrayEquals(ownerContent, Files.readAllBytes(ownerTarget));
            assertArrayEquals(ownerContent, Files.readAllBytes(ownerOther));
            assertTrue(h.scheduler.executed > 0);
        }
    }

    @Test
    void rescanReportsCorruptFileThenCleansUnreferencedManagedFileOnlyWhenAllowed() throws Exception {
        try (Harness h = new Harness(syncSettings(true, true, true, true, 0))) {
            AuthorizedModel model = h.artifact(3, "重扫模型", "1.0", "rescan-content");
            assertTrue(h.start("Steve", PLAYER, List.of(model)).get(2, TimeUnit.SECONDS).success());
            SyncReport revokedKeep = h.start("Steve", PLAYER, List.of()).get(2, TimeUnit.SECONDS);
            assertTrue(revokedKeep.success());
            assertTrue(Files.isRegularFile(h.target(3)), "keep mode retains file/manifest");

            // Corrupt the retained managed file while no grants reference it: rescan reports error, keeps manifest entry.
            byte[] corrupt = "corrupted!".getBytes(StandardCharsets.UTF_8);
            Files.write(h.target(3), corrupt);
            CompletableFuture<SyncReport> corruptedFuture = h.service.rescanManaged();
            h.scheduler.advance(0);
            SyncReport corruptedRescan = corruptedFuture.get(2, TimeUnit.SECONDS);
            assertFalse(corruptedRescan.success());
            assertTrue(corruptedRescan.errorMessages().stream().anyMatch(line -> line.contains("校验失败")));
            assertTrue(Files.exists(h.target(3)));
            assertEquals(1, h.store.current().modelCount());

            // Restore valid content and disable keep: rescan cleans only manifest-owned unreferenced file and reloads once.
            Files.write(h.target(3), h.downloader.contents.get(3L));
            h.settings = syncSettings(true, true, true, false, 0);
            h.ysm.commands.clear();
            h.ysm.reloadDispatches = 0;
            CompletableFuture<SyncReport> rescanFuture = h.service.rescanManaged();
            h.scheduler.advance(0);
            SyncReport cleaned = rescanFuture.get(2, TimeUnit.SECONDS);
            assertTrue(cleaned.success(), cleaned.summary());
            assertEquals(1, cleaned.removedFiles());
            assertEquals(1, cleaned.readyModels());
            assertFalse(Files.exists(h.target(3)));
            assertEquals(0, h.store.current().modelCount());
            assertEquals(List.of("ysm model reload"), h.ysm.commands);
            assertEquals(1, h.ysm.reloadDispatches);
        }
    }

    @Test
    void reloadFailureDegradesWithoutGrantingNewModelOrCrashingAndBusyReloadIsRetried() throws Exception {
        try (Harness h = new Harness(syncSettings(true, true, true, false, 0))) {
            h.ysm.autoCompleteReload = false;
            AuthorizedModel model = h.artifact(8, "刷新失败模型", "1.0", "reload-failure");
            CompletableFuture<SyncReport> future = h.start("Steve", PLAYER, List.of(model));
            assertEquals(List.of("ysm model reload"), h.ysm.commands);
            h.ysm.failPendingReload();
            h.scheduler.advance(100);
            SyncReport failed = future.get(2, TimeUnit.SECONDS);
            assertFalse(failed.success());
            assertTrue(failed.errorMessages().stream().anyMatch(line -> line.contains("YSM 重载失败")));
            assertEquals(List.of("ysm model reload"), h.ysm.commands, "auth add skipped after failed pre-auth reload");
            assertTrue(h.store.current().playerOrNull(PLAYER) == null || h.store.current().playerOrNull(PLAYER).modelIds().isEmpty());
            assertTrue(Files.isRegularFile(h.target(8)));
            ModelSyncStatus status = h.service.statusSnapshot();
            assertFalse(status.reloadInProgress());
            assertTrue(status.recentErrors().stream().anyMatch(line -> line.contains("YSM 重载失败")));

            // Busy first reload is merged/retried, not reported as immediate success; auth runs only after retry succeeds.
            try (Harness busy = new Harness(syncSettings(true, true, true, false, 0))) {
                busy.ysm.busyFirstReload = true;
                AuthorizedModel bm = busy.artifact(9, "繁忙重试模型", "1.0", "busy-retry");
                CompletableFuture<SyncReport> busyFuture = busy.start("Steve", PLAYER, List.of(bm));
                assertEquals(1, busy.ysm.reloadDispatches);
                assertTrue(busy.ysm.commands.stream().noneMatch(command -> command.startsWith("ysm auth")));
                busy.scheduler.advance(249);
                assertEquals(1, busy.ysm.reloadDispatches);
                busy.scheduler.advance(1);
                SyncReport busyReport = busyFuture.get(2, TimeUnit.SECONDS);
                assertTrue(busyReport.success(), busyReport.summary());
                assertEquals(2, busy.ysm.reloadDispatches, "busy reload retried once");
                assertEquals(1, busy.ysm.commands.stream().filter(command -> command.startsWith("ysm auth")).count());
                assertTrue(busy.store.current().playerOrNull(PLAYER).modelIds().contains("ysm-platform/platform-9.ysm"));
            }
        }
    }

    @Test
    void unavailableYsmSkipsDownloadsAndReportsClearErrorAndInvalidMetadataDoesNotDestroyOldGrant() throws Exception {
        try (Harness h = new Harness(syncSettings(true, true, true, false, 0))) {
            h.ysm.available = false;
            AuthorizedModel model = h.artifact(3, "模型", "1.0", "no-ysm");
            SyncReport noYsm = h.start("Steve", PLAYER, List.of(model)).get(2, TimeUnit.SECONDS);
            assertFalse(noYsm.success());
            assertTrue(noYsm.message().contains("未检测到 YSM 模组"));
            assertTrue(h.downloader.calls.isEmpty());
            assertTrue(h.ysm.commands.isEmpty());
            assertFalse(h.service.statusSnapshot().ysmAvailable());
        }
        try (Harness h = new Harness(syncSettings(true, true, true, false, 0))) {
            AuthorizedModel good = h.artifact(3, "模型", "1.0", "valid-grant");
            assertTrue(h.start("Steve", PLAYER, List.of(good)).get(2, TimeUnit.SECONDS).success());
            h.ysm.commands.clear();
            AuthorizedModel badMetadata = new AuthorizedModel(3, "模型", "2.0", "", 0, "", "", false);
            SyncReport report = h.start("Steve", PLAYER, List.of(badMetadata)).get(2, TimeUnit.SECONDS);
            assertFalse(report.success());
            assertTrue(report.errorMessages().stream().anyMatch(line -> line.contains("元数据无效")));
            assertTrue(h.store.current().playerOrNull(PLAYER).modelIds().contains("ysm-platform/platform-3.ysm"),
                    "temporary invalid metadata must not remove existing platform grant");
            assertTrue(h.ysm.commands.stream().noneMatch(command -> command.contains("remove")));
            assertTrue(Files.isRegularFile(h.target(3)));
        }
    }

    @Test
    void commandArgumentQuotingHandlesSpacesQuotesAndBackslashes() {
        assertEquals("\"ysm-platform/platform-3.ysm\"", ModelSyncService.quoteArgument("ysm-platform/platform-3.ysm"));
        assertEquals("\"a b\\\"c\\\\d\"", ModelSyncService.quoteArgument("a b\"c\\d"));
    }
}
