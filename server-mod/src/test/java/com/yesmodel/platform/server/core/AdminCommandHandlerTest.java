package com.yesmodel.platform.server.core;

import static com.yesmodel.platform.server.core.TestSupport.PLAYER;
import static com.yesmodel.platform.server.core.TestSupport.SECRET;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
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
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

class AdminCommandHandlerTest {
    @TempDir
    Path tempDir;

    private static final class RecordingFactory implements PlatformRuntime.GatewayFactory {
        final List<FakeGateway> gateways = new ArrayList<>();

        @Override
        public LookupGateway create(ServerSettings settings, PlatformLog log) {
            FakeGateway gateway = new FakeGateway();
            gateway.remoteEnabled = settings.remoteEnabled();
            gateways.add(gateway);
            return gateway;
        }
    }

    private static final class Sender implements CommandResponder {
        final boolean permission;
        final List<String> messages = new ArrayList<>();

        Sender(boolean permission) {
            this.permission = permission;
        }

        @Override
        public boolean hasPermission(int level) {
            return permission && level <= 2;
        }

        @Override
        public void reply(String message) {
            messages.add(message);
        }

        String joined() {
            return String.join("\n", messages);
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

    private static final class Fixture {
        final FakeHost host = new FakeHost();
        final CapturingLog log = new CapturingLog();
        final RecordingFactory factory = new RecordingFactory();
        final PlatformRuntime runtime;
        final AdminCommandHandler handler;

        Fixture(Path path) {
            runtime = new PlatformRuntime(new SettingsStore(path), log, host, factory);
            runtime.initialize();
            handler = new AdminCommandHandler(runtime);
        }

        FakeGateway gateway() {
            return factory.gateways.get(factory.gateways.size() - 1);
        }
    }

    @Test
    void deniesAllCommandsWithoutOpPermissionAndDoesNothing() throws Exception {
        Fixture fixture = new Fixture(writeConfig(remoteConfig("")));
        fixture.host.addPlayer(new OnlinePlayer("Steve", PLAYER));
        Sender denied = new Sender(false);
        fixture.handler.lookup(denied, "Steve");
        fixture.handler.status(denied);
        fixture.handler.reload(denied);
        assertEquals(3, denied.messages.size());
        for (String line : denied.messages) {
            assertTrue(line.contains("没有权限"));
            assertTrue(line.contains("OP"));
        }
        assertEquals(0, fixture.gateway().lookupCalls.size());
        assertEquals(0, fixture.gateway().probeCalls);
        assertEquals(1, fixture.factory.gateways.size(), "reload must not run without permission");
        assertFalse(denied.joined().contains(SECRET));
    }

    @Test
    void lookupValidatesRuntimePlayerAndBackendState() throws Exception {
        // Not initialized yet
        Path path = writeConfig(remoteConfig(""));
        FakeHost host = new FakeHost();
        RecordingFactory factory = new RecordingFactory();
        PlatformRuntime runtime = new PlatformRuntime(new SettingsStore(path), new CapturingLog(), host, factory);
        AdminCommandHandler handler = new AdminCommandHandler(runtime);
        Sender sender = new Sender(true);
        handler.lookup(sender, "Steve");
        assertTrue(sender.joined().contains("尚未初始化"));

        // Remote disabled by default config
        Path emptyPath = tempDir.resolve("default").resolve("ysm_platform_server.toml");
        Fixture disabled = new Fixture(emptyPath);
        disabled.host.addPlayer(new OnlinePlayer("Steve", PLAYER));
        Sender disabledSender = new Sender(true);
        disabled.handler.lookup(disabledSender, "Steve");
        assertTrue(disabledSender.joined().contains("后端查询未启用"));
        assertEquals(0, disabled.gateway().lookupCalls.size());

        // Online player missing
        Fixture fixture = new Fixture(writeConfig(remoteConfig("")));
        Sender missing = new Sender(true);
        fixture.handler.lookup(missing, "Ghost");
        assertTrue(missing.joined().contains("不在线"));
        assertEquals(0, fixture.gateway().lookupCalls.size());

        // Blank player name usage
        Sender blank = new Sender(true);
        fixture.handler.lookup(blank, "  ");
        assertTrue(blank.joined().contains("用法"));
        assertEquals(0, fixture.gateway().lookupCalls.size());
    }

    @Test
    void offlineServerRefusesLookupAndStatusProbeWithExplicitWarning() throws Exception {
        Fixture fixture = new Fixture(writeConfig(remoteConfig("require_online_mode = true\n")));
        fixture.host.onlineMode = false;
        fixture.runtime.reload(); // re-evaluate online-mode guard with updated file/host state
        fixture.host.addPlayer(new OnlinePlayer("Steve", PLAYER));
        assertFalse(fixture.runtime.isOnlineModeAccepted());
        Sender sender = new Sender(true);
        fixture.handler.lookup(sender, "Steve");
        String lookupText = sender.joined();
        assertTrue(lookupText.contains("已拒绝查询"));
        assertTrue(lookupText.contains("online-mode=false"));
        assertTrue(lookupText.contains("不支持离线 UUID，仅正版在线"));
        assertFalse(lookupText.contains(SECRET));
        assertEquals(0, fixture.gateway().lookupCalls.size());

        Sender statusSender = new Sender(true);
        fixture.handler.status(statusSender);
        String statusText = statusSender.joined();
        assertTrue(statusText.contains("正版在线校验：未通过"));
        assertTrue(statusText.contains("不支持离线 UUID，仅正版在线"));
        assertTrue(statusText.contains("已拒绝自动查询与后端探测"));
        assertEquals(0, fixture.gateway().probeCalls);
        assertFalse(statusText.contains(SECRET));
        assertFalse(statusText.contains("后端探测：可达"));
    }

    @Test
    void lookupSuccessIsDeliveredAfterFutureCompletesWithSanitizedModelsAndNoSecret() throws Exception {
        Fixture fixture = new Fixture(writeConfig(remoteConfig("")));
        fixture.host.addPlayer(new OnlinePlayer("Steve", PLAYER));
        CompletableFuture<LookupResult> pending = new CompletableFuture<>();
        fixture.gateway().lookupHandler = uuid -> pending;
        Sender sender = new Sender(true);
        fixture.handler.lookup(sender, "steve");
        assertEquals(List.of(PLAYER), fixture.gateway().lookupCalls);
        assertEquals(List.of(Boolean.TRUE), fixture.gateway().forceFlags);
        assertTrue(sender.joined().contains("正在查询玩家 Steve"));
        assertFalse(sender.joined().contains("授权查询成功"));
        pending.complete(LookupResult.success(List.of(
                new AuthorizedModel(11L, "星穹列车\u00a7c\n升级包"),
                new AuthorizedModel(12L, "旧后端模型")), 1L));
        String output = sender.joined();
        assertTrue(output.contains("授权查询成功"));
        assertTrue(output.contains("Steve"));
        assertTrue(output.contains(PLAYER.toString()));
        assertTrue(output.contains("已授权模型（2 个）"));
        assertTrue(output.contains("#11 星穹列车c 升级包"));
        assertTrue(output.contains("#12 旧后端模型"));
        assertFalse(output.contains("\u00a7"));
        for (String line : sender.messages) {
            assertFalse(line.contains("\n"));
        }
        assertFalse(output.contains(SECRET));
        assertEquals(0, fixture.host.notifyOpsCalls, "manual admin lookup must not broadcast to ops");
    }

    @Test
    void lookupEmptyAndFailureAreReportedSafely() throws Exception {
        Fixture fixture = new Fixture(writeConfig(remoteConfig("")));
        fixture.host.addPlayer(new OnlinePlayer("Steve", PLAYER));
        fixture.gateway().lookupHandler = uuid -> CompletableFuture.completedFuture(LookupResult.success(List.of(), 1L));
        Sender empty = new Sender(true);
        fixture.handler.lookup(empty, "Steve");
        assertTrue(empty.joined().contains("已授权模型（0 个）"));
        assertTrue(empty.joined().contains("无有效授权模型"));

        fixture.gateway().lookupHandler = uuid -> CompletableFuture.completedFuture(
                LookupResult.failure(LookupResult.Status.TIMEOUT, "后端响应超时", 0, 1L));
        Sender failed = new Sender(true);
        fixture.handler.lookup(failed, "Steve");
        String output = failed.joined();
        assertTrue(output.contains("查询失败：后端响应超时"));
        assertTrue(output.contains("已降级"));
        assertFalse(output.contains(SECRET));
    }

    @Test
    void statusShowsStateStatsAndAsyncProbeSuccessWithoutLeakingKey() throws Exception {
        Fixture fixture = new Fixture(writeConfig(remoteConfig("notify_ops = false\n")));
        fixture.gateway().stats = new LookupStats(5, 4, 1, 2, 1, 0);
        fixture.gateway().cached = 3;
        CompletableFuture<LookupResult> probe = new CompletableFuture<>();
        fixture.gateway().probeFuture = probe;
        Sender sender = new Sender(true);
        fixture.handler.status(sender);
        String before = sender.joined();
        assertTrue(before.contains("ysm_platform_server 0.3.0"));
        assertTrue(before.contains("正版在线校验：通过"));
        assertTrue(before.contains("后端查询：已启用"));
        assertTrue(before.contains("API 地址：http://127.0.0.1:8765"));
        assertTrue(before.contains("API Key：已配置（已脱敏，不显示）"));
        assertTrue(before.contains("通知 OP：关闭"));
        assertTrue(before.contains("缓存条目：3"));
        assertTrue(before.contains("请求 5 / 成功 4 / 失败 1 / 缓存命中 2 / 并发去重 1 / 限流丢弃 0"));
        assertTrue(before.contains("正在探测后端可达性"));
        assertFalse(before.contains("后端探测：可达"));
        assertFalse(before.contains(SECRET));
        assertEquals(1, fixture.gateway().probeCalls);

        probe.complete(LookupResult.success(List.of(), 1L));
        String after = sender.joined();
        assertTrue(after.contains("后端探测：可达，API Key 有效"));
        assertFalse(after.contains(SECRET));
    }

    @Test
    void statusProbeFailureShowsDegradedState() throws Exception {
        Fixture fixture = new Fixture(writeConfig(remoteConfig("")));
        fixture.gateway().probeFuture = CompletableFuture.completedFuture(LookupResult.failure(
                LookupResult.Status.UNAUTHORIZED, "后端鉴权失败（HTTP 401），请检查 api_key 是否正确且未禁用", 401, 1L));
        Sender sender = new Sender(true);
        fixture.handler.status(sender);
        String output = sender.joined();
        assertTrue(output.contains("后端探测：失败"));
        assertTrue(output.contains("HTTP 401"));
        assertTrue(output.contains("已降级：不踢人、不阻止进服"));
        assertFalse(output.contains(SECRET));
    }

    @Test
    void statusWhenRemoteDisabledDoesNotProbeAndRedactsInvalidKey() throws Exception {
        String badSecret = "ysm_leaky_invalid key";
        Path path = writeConfig("api_base_url = \"http://127.0.0.1:8765\"\napi_key = \"" + badSecret + "\"\n");
        Fixture fixture = new Fixture(path);
        Sender sender = new Sender(true);
        fixture.handler.status(sender);
        String output = sender.joined();
        assertTrue(output.contains("后端查询：未启用"));
        assertTrue(output.contains("API Key：未配置"));
        assertTrue(output.contains("配置提示：api_key 含空白或控制字符"));
        assertEquals(0, fixture.gateway().probeCalls);
        assertFalse(output.contains("ysm_leaky"));
        assertFalse(output.contains(badSecret));
        assertFalse(output.contains(SECRET));
    }

    @Test
    void reloadForwardsRuntimeReportAndKeepsOldConfigOnFailure() throws Exception {
        Path path = writeConfig(remoteConfig(""));
        Fixture fixture = new Fixture(path);
        FakeGateway first = fixture.gateway();
        Files.writeString(
                path,
                "api_base_url = \"http://127.0.0.1:8765\"\n"
                        + "api_key = \"" + SECRET + "\"\n"
                        + "lookup_timeout_seconds = 4\n"
                        + "cache_seconds = 0\n",
                StandardCharsets.UTF_8);
        Sender ok = new Sender(true);
        fixture.handler.reload(ok);
        assertTrue(ok.joined().contains("配置已重载"));
        assertTrue(ok.joined().contains("缓存已清空"));
        assertTrue(first.closed.get());
        assertEquals(2, fixture.factory.gateways.size());
        FakeGateway second = fixture.gateway();
        assertSame(second, fixture.runtime.gateway());
        assertEquals(4, fixture.runtime.settings().lookupTimeoutSeconds());
        assertFalse(ok.joined().contains(SECRET));

        Files.writeString(path, "api_key = \"" + SECRET + "\nbroken [[[ toml", StandardCharsets.UTF_8);
        Sender failed = new Sender(true);
        fixture.handler.reload(failed);
        assertTrue(failed.joined().contains("重载失败"));
        assertTrue(failed.joined().contains("已保留原配置"));
        assertFalse(failed.joined().contains(SECRET));
        assertSame(second, fixture.runtime.gateway());
        assertEquals(4, fixture.runtime.settings().lookupTimeoutSeconds());
    }

    private static final class RecordingSyncHandler implements ModelSyncHandler {
        final List<UUID> syncCalls = new ArrayList<>();
        final List<List<AuthorizedModel>> syncedModels = new ArrayList<>();
        CompletableFuture<SyncReport> nextSync = CompletableFuture.completedFuture(
                new SyncReport(true, 1, 1, 1, 0, 0, 1, 0, 0, true, "YSM 模型已刷新", List.of()));
        CompletableFuture<SyncReport> nextRescan = CompletableFuture.completedFuture(
                new SyncReport(true, 1, 1, 0, 1, 0, 0, 0, 0, false, "", List.of()));
        int rescanCalls;
        int cleanupRunCalls;
        final List<String> cancelSelectors = new ArrayList<>();
        final List<List<AuthorizedModel>> observedAuthorizations = new ArrayList<>();
        CompletableFuture<CleanupReport> nextCleanup = CompletableFuture.completedFuture(
                new CleanupReport(true, 1, 1, 1, 0, 0, 0, true, "YSM 模型已刷新", List.of()));
        CompletableFuture<CleanupReport> nextCancel = CompletableFuture.completedFuture(
                new CleanupReport(true, 0, 0, 0, 0, 0, 0, false, "已取消模型 #3 的待清理状态", List.of()));
        CleanupStatus cleanupStatus = new CleanupStatus(
                true,
                false,
                3.0,
                6.0,
                1_700_000_000_000L,
                2,
                1,
                List.of(new PendingCleanupEntry(
                        3L,
                        "待清理模型",
                        "1.0",
                        "ysm-platform/platform-3.ysm",
                        "ysm-platform/platform-3.ysm",
                        0,
                        1_700_000_000_000L,
                        1_700_000_001_500L,
                        1_500L)));
        ModelSyncStatus status = new ModelSyncStatus(true, "2.6.5-forge+mc1.20.1", 2, 3, 1, false, 1, List.of("模型 #3 下载失败：模拟"));

        @Override
        public void initialize() {}

        @Override
        public CompletableFuture<SyncReport> syncPlayer(UUID uuid, String playerName, List<AuthorizedModel> models) {
            syncCalls.add(uuid);
            syncedModels.add(models);
            return nextSync;
        }

        @Override
        public CompletableFuture<SyncReport> rescanManaged() {
            rescanCalls++;
            return nextRescan;
        }

        @Override
        public ModelSyncStatus statusSnapshot() {
            return status;
        }

        @Override
        public CompletableFuture<CleanupReport> cleanupRun() {
            cleanupRunCalls++;
            return nextCleanup;
        }

        @Override
        public CompletableFuture<CleanupReport> cleanupCancel(String modelSelector) {
            cancelSelectors.add(modelSelector);
            return nextCancel;
        }

        @Override
        public CleanupStatus cleanupStatus() {
            return cleanupStatus;
        }

        @Override
        public void observeAuthorizations(UUID uuid, String playerName, List<AuthorizedModel> models) {
            observedAuthorizations.add(models);
        }

        @Override
        public void close() {}
    }

    @Test
    void syncCommandTriggersRealtimeLookupThenModelSyncAndReportsSafelyOnServerThread() throws Exception {
        Fixture fixture = new Fixture(writeConfig(remoteConfig("")));
        fixture.host.addPlayer(new OnlinePlayer("Steve", PLAYER));
        RecordingSyncHandler sync = new RecordingSyncHandler();
        fixture.runtime.setModelSyncHandler(sync);
        CompletableFuture<SyncReport> pendingSync = new CompletableFuture<>();
        sync.nextSync = pendingSync;
        AuthorizedModel model = new AuthorizedModel(3L, "M");
        fixture.gateway().lookupHandler = uuid -> CompletableFuture.completedFuture(LookupResult.success(List.of(model), 1L));

        Sender denied = new Sender(false);
        fixture.handler.sync(denied, "Steve");
        assertTrue(denied.joined().contains("没有权限"));
        assertTrue(fixture.gateway().lookupCalls.isEmpty());
        assertEquals(0, sync.syncCalls.size());

        Sender sender = new Sender(true);
        fixture.handler.sync(sender, "Steve");
        assertEquals(List.of(PLAYER), fixture.gateway().lookupCalls);
        assertEquals(List.of(Boolean.TRUE), fixture.gateway().forceFlags);
        assertEquals(List.of(PLAYER), sync.syncCalls);
        assertEquals(List.of(model), sync.syncedModels.get(0));
        assertTrue(sender.joined().contains("正在同步玩家 Steve"));
        assertFalse(sender.joined().contains("模型同步完成"));
        pendingSync.complete(new SyncReport(true, 1, 1, 1, 0, 0, 1, 0, 0, true, "YSM 模型已刷新", List.of()));
        String output = sender.joined();
        assertTrue(output.contains("模型同步完成"));
        assertTrue(output.contains("downloaded=1"));
        assertTrue(output.contains("addedGrants=1"));
        assertFalse(output.contains(SECRET));

        // Blank name / offline player validation.
        Sender blank = new Sender(true);
        fixture.handler.sync(blank, " ");
        assertTrue(blank.joined().contains("用法"));
        Sender missing = new Sender(true);
        fixture.handler.sync(missing, "Ghost");
        assertTrue(missing.joined().contains("不在线"));
        assertEquals(1, sync.syncCalls.size());
    }

    @Test
    void rescanCommandAndStatusShowPhase3BSyncStateAndRecentErrorsWithoutKey() throws Exception {
        Fixture fixture = new Fixture(writeConfig(remoteConfig("")));
        RecordingSyncHandler sync = new RecordingSyncHandler();
        fixture.runtime.setModelSyncHandler(sync);
        Sender statusSender = new Sender(true);
        fixture.handler.status(statusSender);
        String status = statusSender.joined();
        assertTrue(status.contains("ysm_platform_server 0.3.0"));
        assertTrue(status.contains("auto_download_models=true"));
        assertTrue(status.contains("auto_auth_enabled=true"));
        assertTrue(status.contains("auto_reload_enabled=true"));
        assertTrue(status.contains("YSM 模组=已加载（2.6.5-forge+mc1.20.1）"));
        assertTrue(status.contains("平台管理模型=2"));
        assertTrue(status.contains("授权记录=3"));
        assertTrue(status.contains("最近错误：模型 #3 下载失败：模拟"));
        assertFalse(status.contains(SECRET));

        Sender denied = new Sender(false);
        fixture.handler.rescan(denied);
        assertTrue(denied.joined().contains("没有权限"));
        assertEquals(0, sync.rescanCalls);
        CompletableFuture<SyncReport> pendingRescan = new CompletableFuture<>();
        sync.nextRescan = pendingRescan;
        Sender sender = new Sender(true);
        fixture.handler.rescan(sender);
        assertEquals(1, sync.rescanCalls);
        assertTrue(sender.joined().contains("正在重扫平台管理的模型清单"));
        pendingRescan.complete(new SyncReport(true, 1, 1, 0, 1, 1, 0, 0, 0, true, "YSM 模型已刷新", List.of()));
        String output = sender.joined();
        assertTrue(output.contains("模型重扫完成"));
        assertTrue(output.contains("removedFiles=1"));
        assertFalse(output.contains(SECRET));
    }

    @Test
    void cleanupStatusRunAndCancelEnforcePermissionAndShowGraceReferencesWithoutKey() throws Exception {
        Fixture fixture = new Fixture(writeConfig(remoteConfig("")));
        RecordingSyncHandler sync = new RecordingSyncHandler();
        fixture.runtime.setModelSyncHandler(sync);

        Sender denied = new Sender(false);
        fixture.handler.cleanupStatus(denied);
        fixture.handler.cleanupRun(denied);
        fixture.handler.cleanupCancel(denied, "3");
        assertEquals(3, denied.messages.size());
        for (String line : denied.messages) {
            assertTrue(line.contains("没有权限"));
        }
        assertEquals(0, sync.cleanupRunCalls);
        assertTrue(sync.cancelSelectors.isEmpty());

        Sender statusSender = new Sender(true);
        fixture.handler.cleanupStatus(statusSender);
        String status = statusSender.joined();
        assertTrue(status.contains("自动清理状态：auto_cleanup_enabled=true"));
        assertTrue(status.contains("keep_unreferenced_models=false"));
        assertTrue(status.contains("cleanup_grace_days=3"));
        assertTrue(status.contains("cleanup_check_interval_hours=6"));
        assertTrue(status.contains("已知玩家=1"));
        assertTrue(status.contains("待清理模型=1"));
        assertTrue(status.contains("模型 #3 待清理模型"));
        assertTrue(status.contains("ysmId=ysm-platform/platform-3.ysm"));
        assertTrue(status.contains("路径=ysm-platform/platform-3.ysm"));
        assertTrue(status.contains("已知引用=0"));
        assertTrue(status.contains("剩余宽限期=2秒"));
        assertTrue(status.contains("只追踪本服务器来过/查询过的玩家"));
        assertFalse(status.contains(SECRET));

        CompletableFuture<CleanupReport> pendingRun = new CompletableFuture<>();
        sync.nextCleanup = pendingRun;
        Sender runSender = new Sender(true);
        fixture.handler.cleanupRun(runSender);
        assertEquals(1, sync.cleanupRunCalls);
        assertTrue(runSender.joined().contains("正在执行已到期平台管理模型清理"));
        pendingRun.complete(new CleanupReport(true, 1, 2, 2, 2, 0, 0, true, "YSM 模型已刷新", List.of()));
        String runOutput = runSender.joined();
        assertTrue(runOutput.contains("模型清理完成"));
        assertTrue(runOutput.contains("cleanedModels=2"));
        assertTrue(runOutput.contains("removedFiles=2"));
        assertTrue(runOutput.contains("removedGrants=2"));
        assertTrue(runOutput.contains("reloadRequested=true"));
        assertFalse(runOutput.contains(SECRET));

        Sender cancelSender = new Sender(true);
        fixture.handler.cleanupCancel(cancelSender, "ysm-platform/platform-3.ysm");
        assertEquals(List.of("ysm-platform/platform-3.ysm"), sync.cancelSelectors);
        assertTrue(cancelSender.joined().contains("正在取消模型 ysm-platform/platform-3.ysm"));
        assertTrue(cancelSender.joined().contains("已取消模型 #3 的待清理状态"));
        assertFalse(cancelSender.joined().contains(SECRET));

        Sender blank = new Sender(true);
        fixture.handler.cleanupCancel(blank, " ");
        assertTrue(blank.joined().contains("用法"));
        assertEquals(1, sync.cancelSelectors.size());
    }

    @Test
    void cleanupStatusShowsEmptyQueueAndDisabledFlagAndFailureReportIsReadable() throws Exception {
        Fixture fixture = new Fixture(writeConfig(remoteConfig("")));
        RecordingSyncHandler sync = new RecordingSyncHandler();
        sync.cleanupStatus = new CleanupStatus(false, false, 3.0, 6.0, 1_700_000_000_000L, 0, 0, List.of());
        sync.nextCleanup = CompletableFuture.completedFuture(new CleanupReport(
                false, 1, 0, 0, 0, 1, 0, false, "自动清理已关闭（auto_cleanup_enabled=false），未删除任何模型", List.of()));
        fixture.runtime.setModelSyncHandler(sync);
        Sender status = new Sender(true);
        fixture.handler.cleanupStatus(status);
        assertTrue(status.joined().contains("auto_cleanup_enabled=false"));
        assertTrue(status.joined().contains("当前没有待清理模型"));
        Sender run = new Sender(true);
        fixture.handler.cleanupRun(run);
        String output = run.joined();
        assertTrue(output.contains("模型清理未执行"));
        assertTrue(output.contains("auto_cleanup_enabled=false"));
        assertFalse(output.contains(SECRET));
    }

    @Test
    void manualLookupSuccessRecordsKnownAuthorizationObservationForCleanupReferences() throws Exception {
        Fixture fixture = new Fixture(writeConfig(remoteConfig("")));
        fixture.host.addPlayer(new OnlinePlayer("Steve", PLAYER));
        RecordingSyncHandler sync = new RecordingSyncHandler();
        fixture.runtime.setModelSyncHandler(sync);
        AuthorizedModel model = new AuthorizedModel(3L, "模型");
        fixture.gateway().lookupHandler = uuid -> CompletableFuture.completedFuture(LookupResult.success(List.of(model), 1L));
        Sender sender = new Sender(true);
        fixture.handler.lookup(sender, "Steve");
        assertTrue(sender.joined().contains("授权查询成功"));
        assertEquals(1, sync.observedAuthorizations.size());
        assertEquals(List.of(model), sync.observedAuthorizations.get(0));
    }
}
