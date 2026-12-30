package com.yesmodel.platform.server.core;

import static com.yesmodel.platform.server.core.TestSupport.PLAYER;
import static com.yesmodel.platform.server.core.TestSupport.SECRET;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertSame;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.yesmodel.platform.server.config.ServerSettings;
import com.yesmodel.platform.server.config.SettingsStore;
import com.yesmodel.platform.server.core.TestSupport.CapturingLog;
import com.yesmodel.platform.server.core.TestSupport.FakeGateway;
import com.yesmodel.platform.server.core.TestSupport.FakeHost;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.TimeUnit;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

class PlatformRuntimeTest {
    @TempDir
    Path tempDir;

    private static final class RecordingFactory implements PlatformRuntime.GatewayFactory {
        final List<FakeGateway> gateways = new ArrayList<>();
        final List<ServerSettings> settingsSeen = new ArrayList<>();

        @Override
        public LookupGateway create(ServerSettings settings, PlatformLog log) {
            FakeGateway gateway = new FakeGateway();
            gateway.remoteEnabled = settings.remoteEnabled();
            gateways.add(gateway);
            settingsSeen.add(settings);
            return gateway;
        }
    }

    private Path writeConfig(String content) throws Exception {
        Path path = tempDir.resolve("config").resolve("ysm_platform_server.toml");
        Files.createDirectories(path.getParent());
        Files.writeString(path, content, StandardCharsets.UTF_8);
        return path;
    }

    private static String remoteConfig(String extra) {
        return "api_base_url = \"http://127.0.0.1:8765\"\n"
                + "api_key = \"" + SECRET + "\"\n"
                + "cache_seconds = 60\n"
                + "failure_cache_seconds = 0\n"
                + (extra == null ? "" : extra);
    }

    private PlatformRuntime runtime(Path path, FakeHost host, CapturingLog log, RecordingFactory factory) {
        return new PlatformRuntime(new SettingsStore(path), log, host, factory);
    }

    @Test
    void initializesWithDefaultConfigAndLeavesRemoteLookupDisabledWithoutRequests() throws Exception {
        Path path = tempDir.resolve("config").resolve("ysm_platform_server.toml");
        FakeHost host = new FakeHost();
        CapturingLog log = new CapturingLog();
        RecordingFactory factory = new RecordingFactory();
        PlatformRuntime runtime = runtime(path, host, log, factory);
        runtime.initialize();
        assertTrue(runtime.isActive());
        assertTrue(runtime.isOnlineModeAccepted());
        assertTrue(Files.isRegularFile(path));
        assertEquals(1, factory.gateways.size());
        assertFalse(factory.gateways.get(0).remoteEnabled);
        assertTrue(log.allText().contains("后端查询=未启用"));
        assertTrue(log.allText().contains("notify_ops=true"));
        assertFalse(log.allText().contains(SECRET));

        runtime.onPlayerJoin(PLAYER, "Steve");
        assertEquals(0, factory.gateways.get(0).lookupCalls.size());
        assertEquals(0, host.notifyOpsCalls);
        runtime.close();
        assertFalse(runtime.isActive());
        runtime.close();
    }

    @Test
    void offlineServerLogsExplicitWarningAndRefusesAutomaticLookup() throws Exception {
        Path path = writeConfig(remoteConfig("require_online_mode = true\n"));
        FakeHost host = new FakeHost();
        host.onlineMode = false;
        CapturingLog log = new CapturingLog();
        RecordingFactory factory = new RecordingFactory();
        PlatformRuntime runtime = runtime(path, host, log, factory);
        runtime.initialize();
        assertTrue(runtime.isActive());
        assertFalse(runtime.isServerOnlineMode());
        assertFalse(runtime.isOnlineModeAccepted());
        String logs = log.allText();
        assertTrue(logs.contains("online-mode=false"));
        assertTrue(logs.contains("不支持离线 UUID，仅正版在线"));
        assertTrue(logs.contains("已拒绝自动查询"));
        assertFalse(logs.contains(SECRET));

        FakeGateway gateway = factory.gateways.get(0);
        assertTrue(gateway.remoteEnabled);
        runtime.onPlayerJoin(PLAYER, "Steve");
        assertEquals(0, gateway.lookupCalls.size(), "offline mode must not auto-query");
        assertEquals(0, host.notifyOpsCalls);
        runtime.close();
    }

    @Test
    void explicitlyDisablingOnlineModeCheckWarnsButAllowsLookup() throws Exception {
        Path path = writeConfig(remoteConfig("require_online_mode = false\n"));
        FakeHost host = new FakeHost();
        host.onlineMode = false;
        CapturingLog log = new CapturingLog();
        RecordingFactory factory = new RecordingFactory();
        PlatformRuntime runtime = runtime(path, host, log, factory);
        runtime.initialize();
        assertTrue(runtime.isOnlineModeAccepted());
        assertTrue(log.allText().contains("require_online_mode=false"));
        assertTrue(log.allText().contains("离线模式"));
        runtime.onPlayerJoin(PLAYER, "Steve");
        assertEquals(1, factory.gateways.get(0).lookupCalls.size());
        runtime.close();
    }

    @Test
    void joinSuccessNotifiesOpsWithSanitizedSummaryOnlyWhenEnabled() throws Exception {
        Path path = writeConfig(remoteConfig("notify_ops = true\n"));
        FakeHost host = new FakeHost();
        CapturingLog log = new CapturingLog();
        RecordingFactory factory = new RecordingFactory();
        PlatformRuntime runtime = runtime(path, host, log, factory);
        runtime.initialize();
        FakeGateway gateway = factory.gateways.get(0);
        gateway.lookupHandler = uuid -> CompletableFuture.completedFuture(LookupResult.success(List.of(
                new AuthorizedModel(11L, "星穹列车\u00a7c\n升级包"),
                new AuthorizedModel(12L, "旧后端模型")), 1L));
        runtime.onPlayerJoin(PLAYER, "Steve");
        assertEquals(List.of(PLAYER), gateway.lookupCalls);
        assertEquals(List.of(Boolean.FALSE), gateway.forceFlags);
        assertEquals(1, host.notifyOpsCalls);
        String notice = host.opsNotices.get(0);
        assertTrue(notice.startsWith("[YSM 平台] 玩家 Steve（" + PLAYER + "）进服查询成功：已授权 2 个模型："));
        assertTrue(notice.contains("星穹列车c 升级包"));
        assertTrue(notice.contains("旧后端模型"));
        assertFalse(notice.contains("\u00a7"));
        assertFalse(notice.contains("\n"));
        assertFalse(notice.contains(SECRET));
        assertTrue(log.allText().contains("玩家进服授权查询成功"));
        assertFalse(log.allText().contains(SECRET));
        runtime.close();

        // notify_ops=false suppresses chat notice entirely
        Path path2 = writeConfig(remoteConfig("notify_ops = false\n"));
        FakeHost host2 = new FakeHost();
        RecordingFactory factory2 = new RecordingFactory();
        PlatformRuntime runtime2 = runtime(path2, host2, new CapturingLog(), factory2);
        runtime2.initialize();
        factory2.gateways.get(0).lookupHandler = uuid -> CompletableFuture.completedFuture(
                LookupResult.success(List.of(new AuthorizedModel(1L, "A")), 1L));
        runtime2.onPlayerJoin(PLAYER, "Steve");
        assertEquals(0, host2.notifyOpsCalls);
        runtime2.close();
    }

    @Test
    void joinPendingLookupDoesNotNotifyUntilFutureCompletesAndRunsOnServerThread() throws Exception {
        Path path = writeConfig(remoteConfig("notify_ops = true\n"));
        FakeHost host = new FakeHost();
        host.runInline = false;
        RecordingFactory factory = new RecordingFactory();
        PlatformRuntime runtime = runtime(path, host, new CapturingLog(), factory);
        runtime.initialize();
        CompletableFuture<LookupResult> pending = new CompletableFuture<>();
        factory.gateways.get(0).lookupHandler = uuid -> pending;
        runtime.onPlayerJoin(PLAYER, "Steve");
        assertEquals(0, host.notifyOpsCalls);
        pending.complete(LookupResult.success(List.of(new AuthorizedModel(5L, "A")), 1L));
        assertEquals(0, host.notifyOpsCalls, "delivery must be scheduled to the server thread");
        assertEquals(1, host.pendingTasks.size());
        host.drainTasks();
        assertEquals(1, host.notifyOpsCalls);
        assertEquals("[YSM 平台] 玩家 Steve（" + PLAYER + "）进服查询成功：已授权 1 个模型：A", host.opsNotices.get(0));
        runtime.close();
    }

    @Test
    void joinFailureAndRateLimitDegradeSilentlyWithThrottledLogs() throws Exception {
        Path path = writeConfig(remoteConfig("notify_ops = true\n"));
        FakeHost host = new FakeHost();
        CapturingLog log = new CapturingLog();
        RecordingFactory factory = new RecordingFactory();
        PlatformRuntime runtime = runtime(path, host, log, factory);
        runtime.initialize();
        FakeGateway gateway = factory.gateways.get(0);
        gateway.lookupHandler = uuid -> CompletableFuture.completedFuture(
                LookupResult.failure(LookupResult.Status.TIMEOUT, "后端响应超时", 0, 1L));
        runtime.onPlayerJoin(PLAYER, "Steve");
        assertEquals(0, host.notifyOpsCalls);
        assertEquals(0, log.warningCount(), "LookupService logs fresh network failures once; runtime does not repeat");
        assertTrue(runtime.isActive());

        gateway.lookupHandler = uuid -> CompletableFuture.completedFuture(
                LookupResult.failure(LookupResult.Status.RATE_LIMITED, "查询任务过多或服务正在关闭，已限流跳过", 0, 1L));
        for (int i = 0; i < 5; i++) {
            runtime.onPlayerJoin(PLAYER, "Steve");
        }
        assertEquals(0, host.notifyOpsCalls);
        assertEquals(1, log.warningCount(), "rate-limited join logs are throttled per UUID");
        assertTrue(log.allText().contains("已限流跳过"));
        runtime.close();
    }

    @Test
    void joinWithEmptyModelsNotifiesOpsThatNoModelsAreAuthorized() throws Exception {
        Path path = writeConfig(remoteConfig("notify_ops = true\n"));
        FakeHost host = new FakeHost();
        RecordingFactory factory = new RecordingFactory();
        PlatformRuntime runtime = runtime(path, host, new CapturingLog(), factory);
        runtime.initialize();
        factory.gateways.get(0).lookupHandler = uuid -> CompletableFuture.completedFuture(LookupResult.success(List.of(), 1L));
        runtime.onPlayerJoin(PLAYER, "Steve");
        assertEquals(1, host.notifyOpsCalls);
        assertTrue(host.opsNotices.get(0).contains("当前没有已授权的模型"));
        runtime.close();
    }

    @Test
    void reloadSwapsSettingsClosesOldGatewayAndMalformedReloadKeepsOldConfig() throws Exception {
        Path path = writeConfig(remoteConfig("notify_ops = true\n"));
        FakeHost host = new FakeHost();
        CapturingLog log = new CapturingLog();
        RecordingFactory factory = new RecordingFactory();
        PlatformRuntime runtime = runtime(path, host, log, factory);
        runtime.initialize();
        FakeGateway first = factory.gateways.get(0);
        assertEquals(60, runtime.settings().cacheSeconds());
        assertTrue(runtime.settings().notifyOps());

        Files.writeString(
                path,
                "api_base_url = \"http://127.0.0.1:8765\"\n"
                        + "api_key = \"" + SECRET + "\"\n"
                        + "lookup_timeout_seconds = 5\n"
                        + "cache_seconds = 0\n"
                        + "notify_ops = false\n",
                StandardCharsets.UTF_8);
        ReloadReport report = runtime.reload();
        assertTrue(report.success());
        assertEquals(2, factory.gateways.size());
        FakeGateway second = factory.gateways.get(1);
        assertTrue(first.closed.get());
        assertSame(second, runtime.gateway());
        assertEquals(5, runtime.settings().lookupTimeoutSeconds());
        assertFalse(runtime.settings().notifyOps());
        String joined = String.join("\n", report.messages());
        assertTrue(joined.contains("配置已重载"));
        assertTrue(joined.contains("缓存已清空"));
        assertFalse(joined.contains(SECRET));
        assertFalse(log.allText().contains(SECRET));

        // Corrupt config containing the secret must fail reload without leaking it or changing active settings/gateway.
        Files.writeString(path, "api_key = \"" + SECRET + "\nbroken [[[ toml", StandardCharsets.UTF_8);
        ReloadReport failed = runtime.reload();
        assertFalse(failed.success());
        assertTrue(String.join("\n", failed.messages()).contains("已保留原配置"));
        assertFalse(String.join("\n", failed.messages()).contains(SECRET));
        assertSame(second, runtime.gateway());
        assertEquals(5, runtime.settings().lookupTimeoutSeconds());
        assertFalse(runtime.settings().notifyOps());
        assertFalse(second.closed.get(), "existing gateway must stay active after failed reload");
        assertFalse(log.allText().contains(SECRET));
        runtime.close();
        assertTrue(second.closed.get());
        assertTrue(log.allText().contains("已停用"));
    }

    @Test
    void malformedConfigAtStartupFallsBackToSafeDefaultsAndLogsGenericError() throws Exception {
        Path path = writeConfig("api_key = \"" + SECRET + "\nbroken [[[ toml");
        FakeHost host = new FakeHost();
        CapturingLog log = new CapturingLog();
        RecordingFactory factory = new RecordingFactory();
        PlatformRuntime runtime = runtime(path, host, log, factory);
        runtime.initialize();
        assertTrue(runtime.isActive());
        assertEquals("", runtime.settings().apiBaseUrl());
        assertEquals("", runtime.settings().apiKey());
        assertFalse(factory.gateways.get(0).remoteEnabled);
        assertTrue(log.errorCount() >= 1);
        assertTrue(log.allText().contains("已使用安全默认值"));
        assertFalse(log.allText().contains(SECRET));
        runtime.close();
    }

    @Test
    void opsNoticeFormattingIsBoundedAndSanitized() {
        List<AuthorizedModel> many = new ArrayList<>();
        for (int i = 1; i <= 10; i++) {
            many.add(new AuthorizedModel(i, "模型" + i + "\u00a7c\n注入"));
        }
        String notice = PlatformRuntime.formatOpsNotice("Steve", PLAYER, many);
        assertTrue(notice.startsWith("[YSM 平台] 玩家 Steve（" + PLAYER + "）进服查询成功：已授权 10 个模型："));
        assertFalse(notice.contains("\u00a7"));
        assertFalse(notice.contains("\n"));
        assertTrue(notice.contains("模型1c 注入"));
        assertTrue(notice.endsWith(" 等"));
        assertFalse(notice.contains("模型9"));
        assertTrue(notice.length() < 500);
        assertTrue(PlatformRuntime.formatOpsNotice("Steve", PLAYER, List.of()).contains("当前没有已授权的模型"));
        assertTrue(PlatformRuntime.formatOpsNotice("Bad\nName", PLAYER, List.of(new AuthorizedModel(1, "")))
                .contains("Bad Name"));
    }

    @Test
    void joinSuccessDelegatesToModelSyncHandlerEvenWhenOpsNoticeDisabledAndOfflineGuardPreventsBoth() throws Exception {
        Path path = writeConfig(remoteConfig("notify_ops = false\n"));
        FakeHost host = new FakeHost();
        CapturingLog log = new CapturingLog();
        RecordingFactory factory = new RecordingFactory();
        PlatformRuntime runtime = runtime(path, host, log, factory);
        final List<AuthorizedModel> received = new ArrayList<>();
        final java.util.concurrent.atomic.AtomicBoolean initialized = new java.util.concurrent.atomic.AtomicBoolean();
        final java.util.concurrent.atomic.AtomicBoolean closed = new java.util.concurrent.atomic.AtomicBoolean();
        runtime.setModelSyncHandler(new ModelSyncHandler() {
            @Override
            public void initialize() {
                initialized.set(true);
            }

            @Override
            public CompletableFuture<SyncReport> syncPlayer(UUID uuid, String playerName, List<AuthorizedModel> models) {
                received.addAll(models);
                return CompletableFuture.completedFuture(new SyncReport(
                        true, models.size(), models.size(), 0, models.size(), 0, 0, 0, 0, false, "ok", List.of()));
            }

            @Override
            public CompletableFuture<SyncReport> rescanManaged() {
                return CompletableFuture.completedFuture(new SyncReport(true, 0, 0, 0, 0, 0, 0, 0, 0, false, "", List.of()));
            }

            @Override
            public ModelSyncStatus statusSnapshot() {
                return new ModelSyncStatus(true, "2.6.5", 1, 2, 0, false, 0, List.of());
            }

            @Override
            public void close() {
                closed.set(true);
            }
        });
        runtime.initialize();
        assertTrue(initialized.get());
        AuthorizedModel model = new AuthorizedModel(5L, "A");
        factory.gateways.get(0).lookupHandler = uuid -> CompletableFuture.completedFuture(
                LookupResult.success(List.of(model), 1L));
        runtime.onPlayerJoin(PLAYER, "Steve");
        assertEquals(1, received.size());
        assertEquals(5L, received.get(0).id());
        assertEquals(0, host.notifyOpsCalls, "notify_ops=false suppresses chat but not model sync");
        assertTrue(runtime.requestModelSync(PLAYER, "Steve", List.of(model)).get(1, TimeUnit.SECONDS).success());
        assertTrue(runtime.requestModelRescan().get(1, TimeUnit.SECONDS).success());
        assertNotNull(runtime.modelSyncStatus());
        assertEquals(1, runtime.modelSyncStatus().managedModels());
        runtime.close();
        assertTrue(closed.get());

        // Offline server guard must prevent both lookup and sync handler invocation.
        Path offlinePath = writeConfig(remoteConfig("require_online_mode = true\n"));
        FakeHost offlineHost = new FakeHost();
        offlineHost.onlineMode = false;
        RecordingFactory offlineFactory = new RecordingFactory();
        PlatformRuntime offlineRuntime = runtime(offlinePath, offlineHost, new CapturingLog(), offlineFactory);
        final java.util.concurrent.atomic.AtomicInteger syncCalls = new java.util.concurrent.atomic.AtomicInteger();
        offlineRuntime.setModelSyncHandler(new ModelSyncHandler() {
            @Override
            public void initialize() {}

            @Override
            public CompletableFuture<SyncReport> syncPlayer(UUID uuid, String playerName, List<AuthorizedModel> models) {
                syncCalls.incrementAndGet();
                return CompletableFuture.completedFuture(SyncReport.failure("unexpected"));
            }

            @Override
            public CompletableFuture<SyncReport> rescanManaged() {
                return CompletableFuture.completedFuture(SyncReport.failure("unexpected"));
            }

            @Override
            public ModelSyncStatus statusSnapshot() {
                return new ModelSyncStatus(false, "", 0, 0, 0, false, 0, List.of());
            }

            @Override
            public void close() {}
        });
        offlineRuntime.initialize();
        offlineFactory.gateways.get(0).lookupHandler = uuid -> CompletableFuture.completedFuture(
                LookupResult.success(List.of(model), 1L));
        offlineRuntime.onPlayerJoin(PLAYER, "Steve");
        assertEquals(0, offlineFactory.gateways.get(0).lookupCalls.size(), "offline guard prevents lookup");
        assertEquals(0, syncCalls.get(), "offline guard prevents model sync handler");
        assertFalse(offlineRuntime.isOnlineModeAccepted());
        offlineRuntime.close();
    }

    @Test
    void runtimeDelegatesPresenceLogoutAuthorizationObservationCleanupStopAndReload() throws Exception {
        Path path = writeConfig(remoteConfig("auto_cleanup_enabled = true\ncleanup_grace_days = 0.5\ncleanup_check_interval_hours = 2\ncleanup_on_server_stop = true\n"));
        FakeHost host = new FakeHost();
        RecordingFactory factory = new RecordingFactory();
        PlatformRuntime runtime = runtime(path, host, new CapturingLog(), factory);
        final List<String> events = new ArrayList<>();
        final List<List<AuthorizedModel>> observed = new ArrayList<>();
        runtime.setModelSyncHandler(new ModelSyncHandler() {
            @Override
            public void initialize() {
                events.add("initialize");
            }

            @Override
            public CompletableFuture<SyncReport> syncPlayer(UUID uuid, String playerName, List<AuthorizedModel> models) {
                return CompletableFuture.completedFuture(SyncReport.failure("unused"));
            }

            @Override
            public CompletableFuture<SyncReport> rescanManaged() {
                return CompletableFuture.completedFuture(SyncReport.failure("unused"));
            }

            @Override
            public ModelSyncStatus statusSnapshot() {
                return new ModelSyncStatus(true, "2.6.5", 0, 0, 0, false, 0, List.of());
            }

            @Override
            public void observeAuthorizations(UUID uuid, String playerName, List<AuthorizedModel> models) {
                events.add("observe:" + uuid + ":" + playerName);
                observed.add(models);
            }

            @Override
            public void onPlayerPresence(UUID uuid, String playerName, boolean online) {
                events.add("presence:" + uuid + ":" + playerName + ":" + online);
            }

            @Override
            public void onConfigurationReloaded() {
                events.add("reloaded");
            }

            @Override
            public void onServerStopping() {
                events.add("stopping");
            }

            @Override
            public CompletableFuture<CleanupReport> cleanupRun() {
                return CompletableFuture.completedFuture(new CleanupReport(true, 0, 0, 0, 0, 0, 0, false, "run-ok", List.of()));
            }

            @Override
            public CompletableFuture<CleanupReport> cleanupCancel(String modelSelector) {
                events.add("cancel:" + modelSelector);
                return CompletableFuture.completedFuture(new CleanupReport(true, 0, 0, 0, 0, 0, 0, false, "cancel-ok", List.of()));
            }

            @Override
            public CleanupStatus cleanupStatus() {
                return new CleanupStatus(true, false, 0.5, 2.0, 123L, 4, 2, List.of());
            }

            @Override
            public void close() {
                events.add("close");
            }
        });
        runtime.initialize();
        assertTrue(events.contains("initialize"));
        assertTrue(PlatformRuntime.summary(runtime.settings()).contains("自动清理=true"));
        assertTrue(PlatformRuntime.summary(runtime.settings()).contains("清理宽限期(天)=0.5"));
        runtime.onPlayerJoin(PLAYER, "Steve");
        assertTrue(events.contains("presence:" + PLAYER + ":Steve:true"));
        runtime.onPlayerLogout(PLAYER, "Steve");
        assertTrue(events.contains("presence:" + PLAYER + ":Steve:false"));
        runtime.observeAuthorizations(PLAYER, "Steve", List.of(new AuthorizedModel(3L, "M")));
        assertEquals(1, observed.size());
        assertEquals(3L, observed.get(0).get(0).id());
        assertTrue(runtime.requestCleanupRun().get(1, TimeUnit.SECONDS).success());
        assertTrue(runtime.requestCleanupCancel("3").get(1, TimeUnit.SECONDS).message().contains("cancel-ok"));
        assertTrue(events.contains("cancel:3"));
        assertEquals(4, runtime.cleanupStatus().managedModels());
        assertEquals(2.0, runtime.cleanupStatus().checkIntervalHours());

        Files.writeString(path, remoteConfig("auto_cleanup_enabled = false\n"), java.nio.charset.StandardCharsets.UTF_8);
        assertTrue(runtime.reload().success());
        assertTrue(events.contains("reloaded"));
        assertFalse(runtime.settings().autoCleanupEnabled());
        runtime.close();
        int stoppingIndex = events.indexOf("stopping");
        int closeIndex = events.indexOf("close");
        assertTrue(stoppingIndex >= 0 && closeIndex > stoppingIndex, "onServerStopping must run before handler.close");
    }
}
