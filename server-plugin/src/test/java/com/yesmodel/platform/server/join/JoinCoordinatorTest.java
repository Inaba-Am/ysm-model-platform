package com.yesmodel.platform.server.join;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.doAnswer;
import static org.mockito.Mockito.inOrder;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import com.yesmodel.platform.server.PlatformHost;
import com.yesmodel.platform.server.ReloadReport;
import com.yesmodel.platform.server.config.PluginSettings;
import com.yesmodel.platform.server.core.AuthorizedModel;
import com.yesmodel.platform.server.core.LookupGateway;
import com.yesmodel.platform.server.core.LookupResult;
import com.yesmodel.platform.server.core.LookupStats;
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.function.Function;
import java.util.logging.Handler;
import java.util.logging.Level;
import java.util.logging.LogRecord;
import java.util.logging.Logger;
import org.bukkit.Server;
import org.bukkit.command.ConsoleCommandSender;
import org.bukkit.configuration.file.YamlConfiguration;
import org.bukkit.entity.Player;
import org.bukkit.event.player.PlayerJoinEvent;
import org.junit.jupiter.api.Test;
import org.mockito.InOrder;

class JoinCoordinatorTest {
    private static final String SECRET = "ysm_stage3_join_secret_0123456789abcd";
    private static final UUID STEVE_UUID = UUID.fromString("123e4567-e89b-12d3-a456-426614174000");

    private static final class FakeGateway implements LookupGateway {
        Function<UUID, CompletableFuture<LookupResult>> handler;
        int lookupCalls = 0;
        boolean forceSeen = false;

        FakeGateway(Function<UUID, CompletableFuture<LookupResult>> handler) {
            this.handler = handler;
        }

        @Override
        public boolean isRemoteEnabled() {
            return true;
        }

        @Override
        public CompletableFuture<LookupResult> lookup(UUID uuid, boolean forceRefresh) {
            lookupCalls++;
            forceSeen = forceRefresh;
            return handler.apply(uuid);
        }

        @Override
        public CompletableFuture<LookupResult> probe() {
            return CompletableFuture.completedFuture(LookupResult.success(List.of(), 1L));
        }

        @Override
        public LookupStats stats() {
            return LookupStats.EMPTY;
        }

        @Override
        public int cachedEntries() {
            return 0;
        }

        @Override
        public void close() {}
    }

    private static final class Fixture implements AutoCloseable {
        final Logger logger = Logger.getAnonymousLogger();
        final List<LogRecord> logs = new CopyOnWriteArrayList<>();
        final Handler handler;
        final Server server = mock(Server.class);
        final Player player = mock(Player.class);
        final ConsoleCommandSender console = mock(ConsoleCommandSender.class);
        final List<Runnable> syncTasks = new ArrayList<>();
        final PluginSettings settings;
        final FakeGateway gateway;
        final PlatformHost host;
        final JoinCoordinator coordinator;
        boolean runInline = true;

        Fixture(PluginSettings settings, Function<UUID, CompletableFuture<LookupResult>> lookup) {
            this.settings = settings;
            this.gateway = new FakeGateway(lookup);
            logger.setUseParentHandlers(false);
            logger.setLevel(Level.ALL);
            handler = new Handler() {
                @Override
                public void publish(LogRecord record) {
                    logs.add(record);
                }

                @Override
                public void flush() {}

                @Override
                public void close() {}
            };
            handler.setLevel(Level.ALL);
            logger.addHandler(handler);
            when(player.getUniqueId()).thenReturn(STEVE_UUID);
            when(player.getName()).thenReturn("Steve");
            when(player.isOnline()).thenReturn(true);
            when(server.getPlayer(STEVE_UUID)).thenReturn(player);
            when(server.getConsoleSender()).thenReturn(console);
            when(server.dispatchCommand(any(), anyString())).thenReturn(true);

            PlatformHost fakeHost = new PlatformHost() {
                @Override
                public PluginSettings settings() {
                    return settings;
                }

                @Override
                public LookupGateway gateway() {
                    return gateway;
                }

                @Override
                public Server server() {
                    return server;
                }

                @Override
                public Logger logger() {
                    return logger;
                }

                @Override
                public String version() {
                    return "0.3.0";
                }

                @Override
                public boolean acceptedOnlineMode() {
                    return true;
                }

                @Override
                public boolean isRunning() {
                    return true;
                }

                @Override
                public void runSync(Runnable task) {
                    syncTasks.add(task);
                    if (runInline) {
                        task.run();
                    }
                }

                @Override
                public ReloadReport reloadConfiguration() {
                    return new ReloadReport(true, List.of());
                }
            };
            this.host = fakeHost;
            this.coordinator = new JoinCoordinator(fakeHost);
        }

        String warningLogs() {
            StringBuilder builder = new StringBuilder();
            for (LogRecord record : logs) {
                if (record.getLevel().intValue() >= Level.WARNING.intValue()) {
                    builder.append(record.getMessage()).append('\n');
                }
            }
            return builder.toString();
        }

        @Override
        public void close() {
            logger.removeHandler(handler);
        }
    }

    private static PluginSettings settings(boolean notifyPlayer, List<String> templates) {
        YamlConfiguration config = new YamlConfiguration();
        config.set("api-base-url", "http://127.0.0.1:8000");
        config.set("api-key", SECRET);
        config.set("notify-player", notifyPlayer);
        config.set("command-templates", templates);
        PluginSettings settings = PluginSettings.from(config);
        assertTrue(settings.problems().isEmpty(), () -> "unexpected problems: " + settings.problems());
        return settings;
    }

    private static CompletableFuture<LookupResult> success(List<AuthorizedModel> models) {
        return CompletableFuture.completedFuture(LookupResult.success(models, 1L));
    }

    @Test
    void joinTriggersAsyncLookupAndOnlyNotifiesThatPlayer() throws Exception {
        List<AuthorizedModel> models = List.of(
                new AuthorizedModel(1L, "星穹列车\u00a7c\n注入", "1.2.0"),
                new AuthorizedModel(2L, "旧后端模型", ""));
        try (Fixture fixture = new Fixture(settings(true, List.of()), uuid -> success(models))) {
            fixture.coordinator.handleJoin(fixture.player);
            assertEquals(1, fixture.gateway.lookupCalls);
            assertFalse(fixture.gateway.forceSeen, "join lookup uses cache (not forced)");
            verify(fixture.player).sendMessage(
                    "[YSM 平台] 当前账号已授权 2 个模型：星穹列车c 注入（1.2.0）、旧后端模型");
            verify(fixture.player, never()).kickPlayer(anyString());
            verify(fixture.server, never()).dispatchCommand(any(), anyString());
            verify(fixture.server, never()).getOnlinePlayers();
            verify(fixture.server, never()).getPlayerExact(anyString());
            assertFalse(fixture.warningLogs().contains(SECRET));
            assertFalse(fixture.warningLogs().contains("星穹列车"));
        }
    }

    @Test
    void notifyPlayerFalseSuppressesChatMessage() throws Exception {
        try (Fixture fixture = new Fixture(settings(false, List.of()), uuid -> success(List.of(new AuthorizedModel(1L, "A", "1"))))) {
            fixture.coordinator.handleJoin(fixture.player);
            verify(fixture.player, never()).sendMessage(anyString());
            verify(fixture.server, never()).dispatchCommand(any(), anyString());
        }
    }

    @Test
    void configuredCommandTemplatesRunOnMainThreadOnlyAfterDeliveryAndNeverContainModelNames() throws Exception {
        List<String> templates = List.of("tell {player} 授权已同步", "scoreboard players tag {player} add {uuid}");
        List<AuthorizedModel> models = List.of(new AuthorizedModel(1L, "evil /op Hacker {player}\u00a7c", "1"));
        try (Fixture fixture = new Fixture(settings(true, templates), uuid -> success(models))) {
            fixture.runInline = false;
            fixture.coordinator.handleJoin(fixture.player);
            assertEquals(1, fixture.syncTasks.size(), "delivery must be scheduled through runSync");
            verify(fixture.player, never()).sendMessage(anyString());
            verify(fixture.server, never()).dispatchCommand(any(), anyString());

            fixture.syncTasks.remove(0).run();
            verify(fixture.player).sendMessage(anyString());
            InOrder order = inOrder(fixture.server);
            order.verify(fixture.server).dispatchCommand(fixture.console, "tell Steve 授权已同步");
            order.verify(fixture.server).dispatchCommand(fixture.console, "scoreboard players tag Steve add " + STEVE_UUID);
            verify(fixture.server, times(2)).dispatchCommand(any(), anyString());
        }
    }

    @Test
    void emptyAuthorizationListNeverRunsConfiguredCommandTemplates() throws Exception {
        try (Fixture fixture = new Fixture(settings(true, List.of("tell {player} 已授权")), uuid -> success(List.of()))) {
            fixture.coordinator.handleJoin(fixture.player);
            verify(fixture.player).sendMessage("[YSM 平台] 当前账号没有已授权的模型。");
            verify(fixture.server, never()).dispatchCommand(any(), anyString());
            verify(fixture.server, never()).getConsoleSender();
        }
    }

    @Test
    void backendFailureDegradesSilentlyWithoutKickingMessagingOrRunningCommands() throws Exception {
        LookupResult timeout = LookupResult.failure(LookupResult.Status.TIMEOUT, "后端响应超时", 0, 1L);
        try (Fixture fixture = new Fixture(settings(true, List.of("tell {player} 已授权")), uuid -> CompletableFuture.completedFuture(timeout))) {
            fixture.coordinator.handleJoin(fixture.player);
            verify(fixture.player, never()).sendMessage(anyString());
            verify(fixture.player, never()).kickPlayer(anyString());
            verify(fixture.server, never()).dispatchCommand(any(), anyString());
            assertEquals("", fixture.warningLogs(), "network failures are logged once by LookupService, not again per join");
        }
    }

    @Test
    void simultaneousRateLimitedJoinsAreLoggedAtMostOncePerThrottleWindow() throws Exception {
        LookupResult limited = LookupResult.failure(LookupResult.Status.RATE_LIMITED, "查询任务过多或服务正在关闭，已限流跳过", 0, 1L);
        try (Fixture fixture = new Fixture(settings(true, List.of("tell {player} 已授权")), uuid -> CompletableFuture.completedFuture(limited))) {
            for (int i = 0; i < 5; i++) {
                fixture.coordinator.handleJoin(fixture.player);
            }
            verify(fixture.player, never()).sendMessage(anyString());
            verify(fixture.player, never()).kickPlayer(anyString());
            verify(fixture.server, never()).dispatchCommand(any(), anyString());
            String warnings = fixture.warningLogs();
            assertEquals(1, warnings.lines().filter(line -> line.contains("玩家加入授权查询已降级")).count(), warnings);
            assertTrue(warnings.contains("已限流跳过"));
            assertFalse(warnings.contains(SECRET));
        }
    }

    @Test
    void playerWhoLeftBeforeDeliveryReceivesNothing() throws Exception {
        try (Fixture fixture = new Fixture(settings(true, List.of("tell {player} 已授权")), uuid -> success(List.of(new AuthorizedModel(1L, "A", "1"))))) {
            when(fixture.server.getPlayer(STEVE_UUID)).thenReturn(null);
            fixture.coordinator.handleJoin(fixture.player);
            verify(fixture.player, never()).sendMessage(anyString());
            verify(fixture.server, never()).dispatchCommand(any(), anyString());
            verify(fixture.server, never()).getConsoleSender();
        }
    }

    @Test
    void offlinePlayerObjectIsNotMessagedEvenIfServerReturnsIt() throws Exception {
        try (Fixture fixture = new Fixture(settings(true, List.of("tell {player} 已授权")), uuid -> success(List.of(new AuthorizedModel(1L, "A", "1"))))) {
            when(fixture.player.isOnline()).thenReturn(false);
            fixture.coordinator.handleJoin(fixture.player);
            verify(fixture.player, never()).sendMessage(anyString());
            verify(fixture.server, never()).dispatchCommand(any(), anyString());
        }
    }

    @Test
    void pendingLookupDeliversOnlyWhenBackendFutureCompletes() throws Exception {
        CompletableFuture<LookupResult> pending = new CompletableFuture<>();
        try (Fixture fixture = new Fixture(settings(true, List.of()), uuid -> pending)) {
            fixture.coordinator.handleJoin(fixture.player);
            verify(fixture.player, never()).sendMessage(anyString());
            pending.complete(LookupResult.success(List.of(new AuthorizedModel(5L, "A", "v")), 1L));
            verify(fixture.player).sendMessage("[YSM 平台] 当前账号已授权 1 个模型：A（v）");
        }
    }

    @Test
    void listenerForwardsJoinEventToCoordinator() throws Exception {
        try (Fixture fixture = new Fixture(settings(true, List.of()), uuid -> success(List.of(new AuthorizedModel(1L, "A", "v1"))))) {
            PlayerJoinEvent event = mock(PlayerJoinEvent.class);
            when(event.getPlayer()).thenReturn(fixture.player);
            PlayerJoinListener listener = new PlayerJoinListener(fixture.coordinator);
            listener.onPlayerJoin(event);
            verify(fixture.player).sendMessage("[YSM 平台] 当前账号已授权 1 个模型：A（v1）");
        }
    }
}
