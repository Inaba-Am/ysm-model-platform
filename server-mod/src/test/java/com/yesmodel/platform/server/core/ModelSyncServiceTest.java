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
import com.yesmodel.platform.server.core.TestSupport.MutableClock;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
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
        return syncSettings(download, auth, reload, keep, debounceMs, true, 3.0d, 6.0d, false);
    }

    private static ServerSettings syncSettings(
            boolean download,
            boolean auth,
            boolean reload,
            boolean keep,
            int debounceMs,
            boolean autoCleanup,
            double graceDays,
            double intervalHours,
            boolean cleanupOnStop) {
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
                ServerSettings.KEY_RELOAD_TIMEOUT_SECONDS, 10,
                ServerSettings.KEY_AUTO_CLEANUP_ENABLED, autoCleanup,
                ServerSettings.KEY_CLEANUP_GRACE_DAYS, graceDays,
                ServerSettings.KEY_CLEANUP_CHECK_INTERVAL_HOURS, intervalHours,
                ServerSettings.KEY_CLEANUP_ON_SERVER_STOP, cleanupOnStop);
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
        final MutableClock clock = new MutableClock();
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
                    store, authRoot, log, host, scheduler, downloader, ysm, () -> this.settings, clock);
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

        CleanupReport runCleanupNow() throws Exception {
            CompletableFuture<CleanupReport> future = service.cleanupRun();
            scheduler.advance(0);
            return future.get(2, TimeUnit.SECONDS);
        }

        CleanupReport cancelCleanup(String selector) throws Exception {
            CompletableFuture<CleanupReport> future = service.cleanupCancel(selector);
            scheduler.advance(0);
            return future.get(2, TimeUnit.SECONDS);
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
    void revocationRemovesOnlyTrackedPlatformGrantsThenQueuesPendingCleanupUntilGraceExpires() throws Exception {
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
            assertEquals(0, report.removedFiles(), "zero references must queue pending cleanup, never delete immediately");
            assertTrue(Files.isRegularFile(h.target(3)), "platform file survives during cleanup grace");
            assertArrayEquals(ownerBytes, Files.readAllBytes(ownerFile), "owner files must never be deleted");
            assertTrue(Files.exists(ownerInPlatformDir), "untracked file in platform dir must not be deleted");
            assertEquals(1, h.store.current().modelCount());
            assertEquals(0, h.store.current().totalGrants());
            PlatformManifest.ManagedModel pending = h.store.current().model(3);
            assertTrue(pending.isPendingCleanup());
            assertEquals(0, pending.knownReferenceCount());
            assertTrue(pending.zeroReferencedAtMillis() > 0);
            assertEquals(pending.zeroReferencedAtMillis() + 3L * 86_400_000L, pending.cleanupDueAtMillis());
            assertEquals(List.of(authRemove("Steve", "ysm-platform/platform-3.ysm"), "ysm model reload"), h.ysm.commands);
            assertEquals(1, h.ysm.reloadDispatches);
            for (String command : h.ysm.commands) {
                assertFalse(command.contains(" clear") || command.contains(" all"), "must never clear owner-manual YSM auth");
            }
            h.ysm.commands.clear();
            h.ysm.reloadDispatches = 0;
            CleanupReport notDue = h.runCleanupNow();
            assertTrue(notDue.success(), notDue.summary());
            assertEquals(1, notDue.pendingChecked());
            assertEquals(0, notDue.cleanedModels());
            assertEquals(0, notDue.removedFiles());
            assertTrue(Files.isRegularFile(h.target(3)), "cleanup run must respect remaining grace");
            assertTrue(h.ysm.commands.isEmpty());

            h.clock.advance(3L * 86_400_000L);
            CleanupReport due = h.runCleanupNow();
            assertTrue(due.success(), due.summary());
            assertEquals(1, due.cleanedModels());
            assertEquals(1, due.removedFiles());
            assertTrue(due.reloadRequested());
            assertFalse(Files.exists(h.target(3)));
            assertEquals(0, h.store.current().modelCount());
            assertEquals(List.of("ysm model reload"), h.ysm.commands, "one coalesced reload after cleanup deletes");
            assertEquals(1, h.ysm.reloadDispatches);
            assertArrayEquals(ownerBytes, Files.readAllBytes(ownerFile));
            assertTrue(Files.exists(ownerInPlatformDir));
            assertTrue(h.log.allText().contains("自动清理成功"));
            assertTrue(h.log.allText().contains("graceDays=3"));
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
    void rescanReportsCorruptFileAndQueuesUnreferencedManagedFileForGraceCleanup() throws Exception {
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

            // Restore valid content and disable keep: rescan now queues pending cleanup instead of deleting immediately.
            Files.write(h.target(3), h.downloader.contents.get(3L));
            h.settings = syncSettings(true, true, true, false, 0);
            h.ysm.commands.clear();
            h.ysm.reloadDispatches = 0;
            CompletableFuture<SyncReport> rescanFuture = h.service.rescanManaged();
            h.scheduler.advance(0);
            SyncReport cleaned = rescanFuture.get(2, TimeUnit.SECONDS);
            assertTrue(cleaned.success(), cleaned.summary());
            assertEquals(0, cleaned.removedFiles(), "rescan must not delete before grace");
            assertEquals(1, cleaned.readyModels());
            assertTrue(Files.exists(h.target(3)));
            assertEquals(1, h.store.current().modelCount());
            assertTrue(h.store.current().model(3).isPendingCleanup());
            assertTrue(cleaned.message().contains("待清理"));
            assertTrue(h.ysm.commands.isEmpty());
            h.clock.advance(3L * 86_400_000L);
            CleanupReport report = h.runCleanupNow();
            assertTrue(report.success(), report.summary());
            assertEquals(1, report.removedFiles());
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

    private static void observe(Harness h, String player, UUID uuid, List<AuthorizedModel> models) {
        h.service.observeAuthorizations(uuid, player, models);
        h.scheduler.advance(0);
    }

    @Test
    void referenceDropQueuesPendingRestoreInGraceCancelsAndDropsAgainResetGraceUntilDeletion() throws Exception {
        long day = 86_400_000L;
        try (Harness h = new Harness(syncSettings(true, true, true, false, 0))) {
            AuthorizedModel model = h.artifact(3, "引用模型", "1.0", "reference-transitions");
            assertTrue(h.start("Steve", PLAYER, List.of(model)).get(2, TimeUnit.SECONDS).success());
            h.service.onPlayerPresence(PLAYER, "Steve", true);
            h.scheduler.advance(0);
            PlatformManifest.ManagedModel active = h.store.current().model(3);
            assertEquals(Set.of(PLAYER.toString()), active.knownReferencingPlayerUuids());
            assertFalse(active.isPendingCleanup());
            long firstZero = h.clock.millis();

            observe(h, "Steve", PLAYER, List.of());
            PlatformManifest.ManagedModel pending = h.store.current().model(3);
            assertTrue(pending.isPendingCleanup());
            assertEquals(0, pending.knownReferenceCount());
            assertEquals(firstZero, pending.zeroReferencedAtMillis());
            assertEquals(firstZero + 3L * day, pending.cleanupDueAtMillis());
            assertTrue(h.log.allText().contains("state=pending_cleanup"));
            CleanupStatus status = h.service.cleanupStatus();
            assertEquals(1, status.pending().size());
            assertEquals(0, status.pending().get(0).knownReferenceCount());
            assertEquals(3L * day, status.pending().get(0).remainingMillis());
            assertTrue(Files.isRegularFile(h.target(3)));

            h.clock.advance(day);
            observe(h, "Steve", PLAYER, List.of(model));
            PlatformManifest.ManagedModel restored = h.store.current().model(3);
            assertFalse(restored.isPendingCleanup());
            assertEquals(0, restored.zeroReferencedAtMillis());
            assertEquals(0, restored.cleanupDueAtMillis());
            assertEquals(Set.of(PLAYER.toString()), restored.knownReferencingPlayerUuids());
            assertTrue(h.log.allText().contains("引用恢复，已取消待清理"));
            assertTrue(h.service.cleanupStatus().pending().isEmpty());
            CleanupReport nothingDue = h.runCleanupNow();
            assertTrue(nothingDue.success());
            assertEquals(0, nothingDue.cleanedModels());
            assertTrue(Files.isRegularFile(h.target(3)));

            long secondZero = h.clock.millis();
            observe(h, "Steve", PLAYER, List.of());
            PlatformManifest.ManagedModel pendingAgain = h.store.current().model(3);
            assertTrue(pendingAgain.isPendingCleanup());
            assertEquals(secondZero, pendingAgain.zeroReferencedAtMillis());
            assertEquals(secondZero + 3L * day, pendingAgain.cleanupDueAtMillis());
            h.clock.advance(2L * day); // one day left after the restored reference dropped again
            CleanupReport stillWaiting = h.runCleanupNow();
            assertTrue(stillWaiting.success());
            assertEquals(0, stillWaiting.cleanedModels());
            assertTrue(Files.isRegularFile(h.target(3)));
            h.clock.advance(day);
            CleanupReport deleted = h.runCleanupNow();
            assertTrue(deleted.success(), deleted.summary());
            assertEquals(1, deleted.cleanedModels());
            assertEquals(1, deleted.removedFiles());
            assertFalse(Files.exists(h.target(3)));
            assertEquals(0, h.store.current().modelCount());
        }
    }

    @Test
    void onlineResidualYsmAuthIsRemovedForAllExpiredModelsThenOneReloadAndFileCleanup() throws Exception {
        long day = 86_400_000L;
        try (Harness h = new Harness(syncSettings(true, true, true, false, 0))) {
            AuthorizedModel a = h.artifact(3, "模型甲", "1.0", "cleanup-a");
            AuthorizedModel b = h.artifact(4, "模型乙", "1.0", "cleanup-b");
            assertTrue(h.start("Steve", PLAYER, List.of(a, b)).get(2, TimeUnit.SECONDS).success());
            h.service.onPlayerPresence(PLAYER, "Steve", true);
            h.scheduler.advance(0);
            assertEquals(2, h.store.current().totalGrants(), "platform YSM grants exist as residuals before cleanup");
            h.ysm.commands.clear();
            h.ysm.reloadDispatches = 0;
            observe(h, "Steve", PLAYER, List.of());
            assertEquals(0, h.store.current().model(3).knownReferenceCount());
            assertEquals(0, h.store.current().model(4).knownReferenceCount());
            assertTrue(h.store.current().model(3).isPendingCleanup());
            assertTrue(h.store.current().model(4).isPendingCleanup());
            assertEquals(2, h.store.current().totalGrants(), "observation alone does not issue auth commands");
            assertTrue(h.ysm.commands.isEmpty());

            h.clock.advance(3L * day);
            CleanupReport report = h.runCleanupNow();
            assertTrue(report.success(), report.summary());
            assertEquals(2, report.cleanedModels());
            assertEquals(2, report.removedFiles());
            assertEquals(2, report.removedGrants());
            assertTrue(report.reloadRequested());
            assertFalse(Files.exists(h.target(3)));
            assertFalse(Files.exists(h.target(4)));
            assertEquals(0, h.store.current().modelCount());
            assertEquals(0, h.store.current().totalGrants());
            assertEquals(1, h.ysm.reloadDispatches, "multiple cleaned models share one YSM reload");
            assertTrue(h.ysm.commands.contains(authRemove("Steve", "ysm-platform/platform-3.ysm")));
            assertTrue(h.ysm.commands.contains(authRemove("Steve", "ysm-platform/platform-4.ysm")));
            assertEquals(1, h.ysm.commands.stream().filter(command -> command.equals("ysm model reload")).count());
            assertEquals(3, h.ysm.commands.size());
            for (String command : h.ysm.commands) {
                assertFalse(command.contains(" clear") || command.contains(" all"));
            }
            assertTrue(h.log.allText().contains("YSM auth 残留"));
            assertTrue(h.log.allText().contains("自动清理成功"));
        }
    }

    @Test
    void offlineResidualAuthDefersCleanupUntilPlayerJoinsThenCleansAndReloads() throws Exception {
        long day = 86_400_000L;
        try (Harness h = new Harness(syncSettings(true, true, true, false, 0))) {
            AuthorizedModel model = h.artifact(5, "离线残留模型", "1.0", "offline-residual");
            assertTrue(h.start("Steve", PLAYER, List.of(model)).get(2, TimeUnit.SECONDS).success());
            h.service.onPlayerPresence(PLAYER, "Steve", false);
            h.scheduler.advance(0);
            h.ysm.commands.clear();
            h.ysm.reloadDispatches = 0;
            observe(h, "Steve", PLAYER, List.of());
            assertTrue(h.store.current().model(5).isPendingCleanup());
            assertEquals(1, h.store.current().totalGrants());
            h.clock.advance(3L * day);
            CleanupReport deferred = h.runCleanupNow();
            assertTrue(deferred.success(), deferred.summary());
            assertTrue(deferred.deferred() >= 1);
            assertEquals(0, deferred.cleanedModels());
            assertEquals(0, deferred.removedFiles());
            assertEquals(0, deferred.removedGrants());
            assertTrue(Files.isRegularFile(h.target(5)));
            assertTrue(h.store.current().model(5).isPendingCleanup());
            assertEquals(1, h.store.current().totalGrants());
            assertTrue(h.ysm.commands.isEmpty(), "offline player cannot be targeted by YSM auth remove");
            assertTrue(h.log.allText().contains("result=deferred_offline_residual_auth"));

            // Player joins: presence triggers cleanup check, online residual auth can now be removed, file deleted, one reload.
            h.service.onPlayerPresence(PLAYER, "Steve", true);
            h.scheduler.advance(0);
            assertFalse(Files.exists(h.target(5)));
            assertEquals(0, h.store.current().modelCount());
            assertEquals(0, h.store.current().totalGrants());
            assertEquals(List.of(authRemove("Steve", "ysm-platform/platform-5.ysm"), "ysm model reload"), h.ysm.commands);
            assertEquals(1, h.ysm.reloadDispatches);
        }
    }

    @Test
    void deleteFailureKeepsPendingAndRetriesUntilSuccess() throws Exception {
        long day = 86_400_000L;
        try (Harness h = new Harness(syncSettings(true, true, true, false, 0))) {
            AuthorizedModel model = h.artifact(6, "删除失败模型", "1.0", "delete-failure");
            assertTrue(h.start("Steve", PLAYER, List.of(model)).get(2, TimeUnit.SECONDS).success());
            assertTrue(h.start("Steve", PLAYER, List.of()).get(2, TimeUnit.SECONDS).success());
            assertTrue(h.store.current().model(6).isPendingCleanup());
            byte[] original = Files.readAllBytes(h.target(6));
            // Replace managed file with a non-empty directory so Files.deleteIfExists throws DirectoryNotEmptyException.
            Files.delete(h.target(6));
            Files.createDirectory(h.target(6));
            Files.writeString(h.target(6).resolve("blocker"), "cannot delete non-empty directory", StandardCharsets.UTF_8);
            h.clock.advance(3L * day);
            h.ysm.commands.clear();
            h.ysm.reloadDispatches = 0;
            CleanupReport failed = h.runCleanupNow();
            assertFalse(failed.success());
            assertEquals(1, failed.errors());
            assertEquals(0, failed.cleanedModels());
            assertEquals(0, failed.removedFiles());
            assertTrue(h.store.current().model(6).isPendingCleanup(), "failed deletion keeps pending_cleanup for retry");
            assertTrue(Files.isDirectory(h.target(6)));
            assertTrue(h.ysm.commands.isEmpty(), "no reload when deletion failed");
            assertTrue(h.log.allText().contains("result=delete_failed"));

            Files.delete(h.target(6).resolve("blocker"));
            Files.delete(h.target(6));
            Files.write(h.target(6), original);
            CleanupReport retried = h.runCleanupNow();
            assertTrue(retried.success(), retried.summary());
            assertEquals(1, retried.cleanedModels());
            assertEquals(1, retried.removedFiles());
            assertFalse(Files.exists(h.target(6)));
            assertEquals(0, h.store.current().modelCount());
            assertEquals(List.of("ysm model reload"), h.ysm.commands);
            assertEquals(1, h.ysm.reloadDispatches);
        }
    }

    @Test
    void disabledCleanupAndKeepRetentionNeverDeleteAndStopCleanupHonoursSetting() throws Exception {
        long day = 86_400_000L;
        try (Harness disabled = new Harness(syncSettings(true, true, true, false, 0, false, 3.0, 6.0, true))) {
            AuthorizedModel model = disabled.artifact(7, "禁用清理", "1.0", "cleanup-disabled");
            assertTrue(disabled.start("Steve", PLAYER, List.of(model)).get(2, TimeUnit.SECONDS).success());
            assertTrue(disabled.start("Steve", PLAYER, List.of()).get(2, TimeUnit.SECONDS).success());
            assertTrue(disabled.store.current().model(7).isPendingCleanup());
            disabled.clock.advance(3L * day);
            disabled.ysm.commands.clear();
            CleanupReport report = disabled.runCleanupNow();
            assertFalse(report.success());
            assertTrue(report.message().contains("auto_cleanup_enabled=false"));
            assertEquals(0, report.cleanedModels());
            assertTrue(Files.isRegularFile(disabled.target(7)));
            disabled.service.onServerStopping();
            assertTrue(Files.isRegularFile(disabled.target(7)), "cleanup_on_server_stop must not bypass disabled cleanup");
            assertTrue(disabled.ysm.commands.isEmpty());
            assertFalse(disabled.service.cleanupStatus().autoCleanupEnabled());
        }
        try (Harness keep = new Harness(syncSettings(true, true, true, true, 0, true, 3.0, 6.0, true))) {
            AuthorizedModel model = keep.artifact(8, "永久保留", "1.0", "keep-forever");
            assertTrue(keep.start("Steve", PLAYER, List.of(model)).get(2, TimeUnit.SECONDS).success());
            assertTrue(keep.start("Steve", PLAYER, List.of()).get(2, TimeUnit.SECONDS).success());
            PlatformManifest.ManagedModel managed = keep.store.current().model(8);
            assertEquals(0, managed.knownReferenceCount());
            assertFalse(managed.isPendingCleanup(), "keep_unreferenced_models retains without pending cleanup");
            keep.clock.advance(10L * day);
            CleanupReport report = keep.runCleanupNow();
            assertTrue(report.success());
            assertTrue(report.message().contains("keep_unreferenced_models=true"));
            assertEquals(0, report.cleanedModels());
            assertTrue(Files.isRegularFile(keep.target(8)));
            keep.service.onServerStopping();
            assertTrue(Files.isRegularFile(keep.target(8)));
        }
        try (Harness stopFalse = new Harness(syncSettings(true, true, true, false, 0, true, 3.0, 6.0, false))) {
            AuthorizedModel model = stopFalse.artifact(9, "停止不清理", "1.0", "stop-false");
            assertTrue(stopFalse.start("Steve", PLAYER, List.of(model)).get(2, TimeUnit.SECONDS).success());
            assertTrue(stopFalse.start("Steve", PLAYER, List.of()).get(2, TimeUnit.SECONDS).success());
            stopFalse.clock.advance(3L * day);
            stopFalse.service.onServerStopping();
            assertTrue(Files.isRegularFile(stopFalse.target(9)), "cleanup_on_server_stop=false must not delete");
        }
        try (Harness stopTrue = new Harness(syncSettings(true, true, true, false, 0, true, 3.0, 6.0, true))) {
            AuthorizedModel model = stopTrue.artifact(10, "停止时清理", "1.0", "stop-true");
            assertTrue(stopTrue.start("Steve", PLAYER, List.of(model)).get(2, TimeUnit.SECONDS).success());
            assertTrue(stopTrue.start("Steve", PLAYER, List.of()).get(2, TimeUnit.SECONDS).success());
            stopTrue.clock.advance(3L * day);
            stopTrue.ysm.commands.clear();
            stopTrue.ysm.reloadDispatches = 0;
            stopTrue.service.onServerStopping();
            assertFalse(Files.exists(stopTrue.target(10)));
            assertEquals(0, stopTrue.store.current().modelCount());
            assertTrue(stopTrue.ysm.commands.isEmpty(), "server-stop cleanup does not issue reload; next startup scan handles it");
            assertEquals(0, stopTrue.ysm.reloadDispatches);
            assertTrue(stopTrue.log.allText().contains("服务器停止时清理完成"));
        }
    }

    @Test
    void periodicTimerAndJoinLogoutPresenceTriggerDueCleanup() throws Exception {
        long day = 86_400_000L;
        // Periodic timer: tiny interval and zero grace (test config) deletes when the scheduled check fires.
        try (Harness timer = new Harness(syncSettings(true, true, true, false, 0, true, 0.0, 0.0001, false))) {
            AuthorizedModel model = timer.artifact(11, "定时清理", "1.0", "timer-cleanup");
            assertTrue(timer.start("Steve", PLAYER, List.of(model)).get(2, TimeUnit.SECONDS).success());
            assertTrue(timer.start("Steve", PLAYER, List.of()).get(2, TimeUnit.SECONDS).success());
            assertTrue(timer.store.current().model(11).isPendingCleanup());
            timer.ysm.commands.clear();
            timer.ysm.reloadDispatches = 0;
            timer.clock.advance(1L);
            timer.scheduler.advance(359L);
            assertTrue(Files.isRegularFile(timer.target(11)), "timer not due yet");
            timer.scheduler.advance(1L); // 0.0001 hour = 360 ms
            assertFalse(Files.exists(timer.target(11)));
            assertEquals(0, timer.store.current().modelCount());
            assertEquals(1, timer.ysm.reloadDispatches);
            assertEquals(List.of("ysm model reload"), timer.ysm.commands);
            assertTrue(timer.log.allText().contains("自动清理成功"));
        }
        // Join and logout triggers both run cleanup due-checks.
        try (Harness presence = new Harness(syncSettings(true, true, true, false, 0, true, 0.0, 6.0, false))) {
            AuthorizedModel first = presence.artifact(12, "进服触发", "1.0", "join-trigger");
            assertTrue(presence.start("Steve", PLAYER, List.of(first)).get(2, TimeUnit.SECONDS).success());
            assertTrue(presence.start("Steve", PLAYER, List.of()).get(2, TimeUnit.SECONDS).success());
            assertTrue(Files.isRegularFile(presence.target(12)));
            presence.clock.advance(1L);
            presence.service.onPlayerPresence(PLAYER2, "Alex", true);
            presence.scheduler.advance(0);
            assertFalse(Files.exists(presence.target(12)), "join presence triggers due cleanup check");

            AuthorizedModel second = presence.artifact(13, "退出触发", "1.0", "logout-trigger");
            assertTrue(presence.start("Steve", PLAYER, List.of(second)).get(2, TimeUnit.SECONDS).success());
            assertTrue(presence.start("Steve", PLAYER, List.of()).get(2, TimeUnit.SECONDS).success());
            assertTrue(Files.isRegularFile(presence.target(13)));
            presence.clock.advance(1L);
            presence.service.onPlayerPresence(PLAYER2, "Alex", false);
            presence.scheduler.advance(0);
            assertFalse(Files.exists(presence.target(13)), "logout presence triggers due cleanup check");
        }
    }

    @Test
    void cleanupCancelPinsUntilNextReferenceCycleAndUnknownOrNonPendingSelectorsFail() throws Exception {
        long day = 86_400_000L;
        try (Harness h = new Harness(syncSettings(true, true, true, false, 0))) {
            AuthorizedModel model = h.artifact(14, "取消清理", "1.0", "cancel-cleanup");
            assertTrue(h.start("Steve", PLAYER, List.of(model)).get(2, TimeUnit.SECONDS).success());
            assertTrue(h.start("Steve", PLAYER, List.of()).get(2, TimeUnit.SECONDS).success());
            assertTrue(h.store.current().model(14).isPendingCleanup());
            CleanupReport canceled = h.cancelCleanup("ysm-platform/platform-14.ysm");
            assertTrue(canceled.success(), canceled.summary());
            PlatformManifest.ManagedModel pinned = h.store.current().model(14);
            assertFalse(pinned.isPendingCleanup());
            assertTrue(pinned.cleanupCanceledAtMillis() > 0);
            assertTrue(h.service.cleanupStatus().pending().isEmpty());
            h.clock.advance(10L * day);
            CleanupReport afterCancel = h.runCleanupNow();
            assertTrue(afterCancel.success());
            assertEquals(0, afterCancel.pendingChecked());
            assertTrue(Files.isRegularFile(h.target(14)), "canceled pending model must not be auto-deleted");

            assertFalse(h.cancelCleanup("platform-14.ysm").success(), "already active model is not pending");
            assertFalse(h.cancelCleanup("99999").success());
            assertFalse(h.cancelCleanup("not-a-model").success());

            // A new authorized reference clears the pin; a later zero transition can pend and clean normally.
            assertTrue(h.start("Steve", PLAYER, List.of(model)).get(2, TimeUnit.SECONDS).success());
            assertEquals(0, h.store.current().model(14).cleanupCanceledAtMillis());
            h.clock.advance(day);
            assertTrue(h.start("Steve", PLAYER, List.of()).get(2, TimeUnit.SECONDS).success());
            assertTrue(h.store.current().model(14).isPendingCleanup());
            h.clock.advance(3L * day);
            CleanupReport finalReport = h.runCleanupNow();
            assertTrue(finalReport.success(), finalReport.summary());
            assertEquals(1, finalReport.cleanedModels());
            assertFalse(Files.exists(h.target(14)));
        }
    }
}
