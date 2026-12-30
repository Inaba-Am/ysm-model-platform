package com.yesmodel.platform.server.command;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.doAnswer;
import static org.mockito.Mockito.doReturn;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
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
import java.util.function.Function;
import java.util.logging.Logger;
import org.bukkit.Server;
import org.bukkit.command.Command;
import org.bukkit.command.CommandSender;
import org.bukkit.configuration.file.YamlConfiguration;
import org.bukkit.entity.Player;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

class YsmPlatformCommandTest {
    private static final String SECRET = "ysm_stage3_command_secret_0123456789";
    private static final UUID STEVE_UUID = UUID.fromString("123e4567-e89b-12d3-a456-426614174000");

    private static final class FakeGateway implements LookupGateway {
        boolean remoteEnabled = true;
        Function<UUID, CompletableFuture<LookupResult>> lookupHandler =
                uuid -> CompletableFuture.completedFuture(LookupResult.success(List.of(), 1L));
        CompletableFuture<LookupResult> probeFuture =
                CompletableFuture.completedFuture(LookupResult.success(List.of(), 1L));
        LookupStats stats = LookupStats.EMPTY;
        int cached = 0;
        final List<UUID> lookupCalls = new ArrayList<>();
        final List<Boolean> forceFlags = new ArrayList<>();
        int probeCalls = 0;
        boolean closed = false;

        @Override
        public boolean isRemoteEnabled() {
            return remoteEnabled;
        }

        @Override
        public CompletableFuture<LookupResult> lookup(UUID uuid, boolean forceRefresh) {
            lookupCalls.add(uuid);
            forceFlags.add(forceRefresh);
            return lookupHandler.apply(uuid);
        }

        @Override
        public CompletableFuture<LookupResult> probe() {
            probeCalls++;
            return probeFuture;
        }

        @Override
        public LookupStats stats() {
            return stats;
        }

        @Override
        public int cachedEntries() {
            return cached;
        }

        @Override
        public void close() {
            closed = true;
        }
    }

    private static final class FakeHost implements PlatformHost {
        PluginSettings settings;
        LookupGateway gateway;
        Server server;
        final Logger logger = Logger.getAnonymousLogger();
        String version = "0.3.0";
        boolean acceptedOnlineMode = true;
        boolean running = true;
        ReloadReport reloadReport = new ReloadReport(true, List.of("[YSM 平台] 配置已重载：测试报告"));
        int reloadCalls = 0;

        FakeHost(PluginSettings settings, LookupGateway gateway, Server server) {
            this.settings = settings;
            this.gateway = gateway;
            this.server = server;
            logger.setUseParentHandlers(false);
        }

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
            return version;
        }

        @Override
        public boolean acceptedOnlineMode() {
            return acceptedOnlineMode;
        }

        @Override
        public boolean isRunning() {
            return running;
        }

        @Override
        public void runSync(Runnable task) {
            task.run();
        }

        @Override
        public ReloadReport reloadConfiguration() {
            reloadCalls++;
            return reloadReport;
        }
    }

    private CommandSender sender;
    private List<String> messages;
    private Server server;
    private FakeGateway gateway;
    private FakeHost host;
    private YsmPlatformCommand command;

    private static PluginSettings settings(String apiBaseUrl, String apiKey) {
        YamlConfiguration config = new YamlConfiguration();
        config.set("api-base-url", apiBaseUrl);
        config.set("api-key", apiKey);
        return PluginSettings.from(config);
    }

    private void setUpHost(PluginSettings settings, boolean grantPermission) {
        sender = mock(CommandSender.class);
        when(sender.hasPermission(YsmPlatformCommand.PERMISSION)).thenReturn(grantPermission);
        messages = new ArrayList<>();
        doAnswer(invocation -> {
            messages.add(invocation.getArgument(0));
            return null;
        }).when(sender).sendMessage(anyString());
        server = mock(Server.class);
        gateway = new FakeGateway();
        host = new FakeHost(settings, gateway, server);
        command = new YsmPlatformCommand(host);
    }

    @BeforeEach
    void defaults() {
        setUpHost(settings("http://127.0.0.1:8000", SECRET), true);
    }

    private Player mockPlayer(String name, UUID uuid) {
        Player player = mock(Player.class);
        when(player.getName()).thenReturn(name);
        when(player.getUniqueId()).thenReturn(uuid);
        when(player.isOnline()).thenReturn(true);
        return player;
    }

    private String joined() {
        return String.join("\n", messages);
    }

    @Test
    void commandWithoutPermissionIsDeniedAndDoesNothing() {
        setUpHost(settings("http://127.0.0.1:8000", SECRET), false);
        Command pluginCommand = mock(Command.class);
        boolean handled = command.onCommand(sender, pluginCommand, "ysmplatform", new String[] {"status"});
        assertTrue(handled);
        assertTrue(joined().contains("没有权限"));
        assertEquals(0, gateway.probeCalls);
        assertEquals(0, gateway.lookupCalls.size());
        assertEquals(0, host.reloadCalls);
        assertTrue(command.onTabComplete(sender, pluginCommand, "ysmplatform", new String[] {"st"}).isEmpty());
        assertFalse(joined().contains(SECRET));
    }

    @Test
    void helpIsShownForNoArgsOrUnknownSubcommand() {
        Command pluginCommand = mock(Command.class);
        assertTrue(command.onCommand(sender, pluginCommand, "ysmplatform", new String[0]));
        assertTrue(joined().contains("/ysmplatform lookup <在线玩家名>"));
        assertTrue(joined().contains("reload"));
        assertTrue(joined().contains("status"));

        messages.clear();
        assertTrue(command.onCommand(sender, pluginCommand, "ysmplatform", new String[] {"explode"}));
        assertTrue(joined().contains("可用命令"));
        assertEquals(0, gateway.lookupCalls.size());
        assertEquals(0, gateway.probeCalls);
        assertEquals(0, host.reloadCalls);
    }

    @Test
    void lookupValidatesArgumentsOnlinePlayerAndEnabledBackend() {
        Command pluginCommand = mock(Command.class);
        command.onCommand(sender, pluginCommand, "ysmplatform", new String[] {"lookup"});
        assertTrue(joined().contains("用法"));
        assertEquals(0, gateway.lookupCalls.size());

        messages.clear();
        when(server.getPlayerExact("Ghost")).thenReturn(null);
        command.onCommand(sender, pluginCommand, "ysmplatform", new String[] {"lookup", "Ghost"});
        assertTrue(joined().contains("不在线"));
        assertEquals(0, gateway.lookupCalls.size());

        messages.clear();
        Player steve = mockPlayer("Steve", STEVE_UUID);
        when(server.getPlayerExact("Steve")).thenReturn(steve);
        gateway.remoteEnabled = false;
        command.onCommand(sender, pluginCommand, "ysmplatform", new String[] {"lookup", "Steve"});
        assertTrue(joined().contains("后端查询未启用"));
        assertEquals(0, gateway.lookupCalls.size());
    }

    @Test
    void lookupSuccessIsDeliveredAfterCompletionWithSanitizedModelsAndNoSecret() {
        Command pluginCommand = mock(Command.class);
        Player steve = mockPlayer("Steve", STEVE_UUID);
        when(server.getPlayerExact("Steve")).thenReturn(steve);
        CompletableFuture<LookupResult> pending = new CompletableFuture<>();
        gateway.lookupHandler = uuid -> pending;

        command.onCommand(sender, pluginCommand, "ysmplatform", new String[] {"lookup", "Steve"});
        assertEquals(List.of(STEVE_UUID), gateway.lookupCalls);
        assertEquals(List.of(Boolean.TRUE), gateway.forceFlags);
        assertTrue(joined().contains("正在查询玩家 Steve"));
        assertFalse(joined().contains("授权查询成功"), "result must wait for the backend future");

        pending.complete(LookupResult.success(List.of(
                new AuthorizedModel(11L, "星穹列车\u00a7c\n升级包", "1.2.0"),
                new AuthorizedModel(12L, "旧后端模型", "")), 1234L));
        String output = joined();
        assertTrue(output.contains("授权查询成功"));
        assertTrue(output.contains("Steve"));
        assertTrue(output.contains(STEVE_UUID.toString()));
        assertTrue(output.contains("已授权模型（2 个）"));
        assertTrue(output.contains("#11 星穹列车c 升级包（版本 1.2.0）"));
        assertTrue(output.contains("#12 旧后端模型"));
        assertFalse(output.contains("\u00a7"));
        for (String line : messages) {
            assertFalse(line.contains("\n"));
        }
        assertFalse(output.contains(SECRET));
        verify(steve, never()).kickPlayer(anyString());
    }

    @Test
    void lookupEmptyResultAndFailureAreReportedSafely() {
        Command pluginCommand = mock(Command.class);
        Player steve = mockPlayer("Steve", STEVE_UUID);
        when(server.getPlayerExact("Steve")).thenReturn(steve);
        gateway.lookupHandler = uuid -> CompletableFuture.completedFuture(LookupResult.success(List.of(), 1L));
        command.onCommand(sender, pluginCommand, "ysmplatform", new String[] {"lookup", "Steve"});
        assertTrue(joined().contains("已授权模型（0 个）"));
        assertTrue(joined().contains("无有效授权模型"));

        messages.clear();
        gateway.lookupHandler = uuid -> CompletableFuture.completedFuture(LookupResult.failure(
                LookupResult.Status.TIMEOUT, "后端响应超时", 0, 1L));
        command.onCommand(sender, pluginCommand, "ysmplatform", new String[] {"lookup", "Steve"});
        String output = joined();
        assertTrue(output.contains("查询失败：后端响应超时"));
        assertTrue(output.contains("已降级"));
        assertFalse(output.contains(SECRET));
        verify(steve, never()).kickPlayer(anyString());
    }

    @Test
    void reloadDelegatesToHostAndForwardsReport() {
        Command pluginCommand = mock(Command.class);
        host.reloadReport = new ReloadReport(true, List.of(
                "[YSM 平台] 配置已重载：后端查询已启用（API Key 已配置且不显示）",
                "[YSM 平台] 缓存已清空，后续查询使用最新配置。"));
        command.onCommand(sender, pluginCommand, "ysmplatform", new String[] {"reload"});
        assertEquals(1, host.reloadCalls);
        assertEquals(host.reloadReport.messages(), messages);
        assertFalse(joined().contains(SECRET));

        messages.clear();
        host.reloadReport = new ReloadReport(false, List.of("[YSM 平台] 重载失败：config.yml 格式错误，已保留原配置。"));
        command.onCommand(sender, pluginCommand, "ysmplatform", new String[] {"reload"});
        assertEquals(2, host.reloadCalls);
        assertTrue(joined().contains("重载失败"));
        assertTrue(joined().contains("已保留原配置"));
    }

    @Test
    void statusShowsPluginStateAndAsyncProbeSuccessWithoutLeakingKey() {
        Command pluginCommand = mock(Command.class);
        gateway.stats = new LookupStats(5, 4, 1, 2, 1, 0);
        gateway.cached = 3;
        CompletableFuture<LookupResult> probe = new CompletableFuture<>();
        gateway.probeFuture = probe;

        command.onCommand(sender, pluginCommand, "ysmplatform", new String[] {"status"});
        String beforeProbe = joined();
        assertTrue(beforeProbe.contains("YsmPlatformBridge v0.3.0"));
        assertTrue(beforeProbe.contains("正版在线校验（online-mode=true）：已通过"));
        assertTrue(beforeProbe.contains("后端查询：已启用"));
        assertTrue(beforeProbe.contains("API 地址：http://127.0.0.1:8000"));
        assertTrue(beforeProbe.contains("API Key：已配置（已脱敏，不显示）"));
        assertTrue(beforeProbe.contains("缓存条目：3"));
        assertTrue(beforeProbe.contains("请求 5 / 成功 4 / 失败 1 / 缓存命中 2 / 并发去重 1 / 限流丢弃 0"));
        assertTrue(beforeProbe.contains("正在探测后端可达性"));
        assertFalse(beforeProbe.contains("后端探测：可达"));
        assertFalse(beforeProbe.contains(SECRET));
        assertEquals(1, gateway.probeCalls);

        probe.complete(LookupResult.success(List.of(), 1L));
        String afterProbe = joined();
        assertTrue(afterProbe.contains("后端探测：可达，API Key 有效"));
        assertFalse(afterProbe.contains(SECRET));
    }

    @Test
    void statusProbeFailureShowsDegradedState() {
        Command pluginCommand = mock(Command.class);
        gateway.probeFuture = CompletableFuture.completedFuture(LookupResult.failure(
                LookupResult.Status.UNAUTHORIZED, "后端鉴权失败（HTTP 401），请检查 api-key 是否正确且未禁用", 401, 1L));
        command.onCommand(sender, pluginCommand, "ysmplatform", new String[] {"status"});
        String output = joined();
        assertTrue(output.contains("后端探测：失败"));
        assertTrue(output.contains("HTTP 401"));
        assertTrue(output.contains("已降级：不踢人、不阻止进服"));
        assertFalse(output.contains(SECRET));
    }

    @Test
    void statusWhenRemoteDisabledDoesNotProbeAndRedactsInvalidKey() {
        String badSecret = "ysm_leaky_invalid key";
        setUpHost(settings("http://127.0.0.1:8000", badSecret), true);
        gateway.remoteEnabled = false;
        Command pluginCommand = mock(Command.class);
        command.onCommand(sender, pluginCommand, "ysmplatform", new String[] {"status"});
        String output = joined();
        assertTrue(output.contains("后端查询：未启用"));
        assertTrue(output.contains("API Key：未配置"));
        assertTrue(output.contains("配置提示：api-key 含空白或控制字符"));
        assertTrue(output.contains("客户端同步触发（trigger-client-sync）：关闭（本版本未实现自有客户端 payload）"));
        assertEquals(0, gateway.probeCalls);
        assertFalse(output.contains("ysm_leaky"));
        assertFalse(output.contains(badSecret));
    }

    @Test
    void statusReflectsTriggerClientSyncFlagButStatesItIsIgnored() {
        YamlConfiguration config = new YamlConfiguration();
        config.set("api-base-url", "http://127.0.0.1:8000");
        config.set("api-key", SECRET);
        config.set("notify-player", false);
        config.set("trigger-client-sync", true);
        setUpHost(PluginSettings.from(config), true);
        Command pluginCommand = mock(Command.class);
        command.onCommand(sender, pluginCommand, "ysmplatform", new String[] {"status"});
        String output = joined();
        assertTrue(output.contains("提示玩家本人：关闭"));
        assertTrue(output.contains("配置为 true，但本版本未实现自有客户端 payload，已忽略"));
        assertFalse(output.contains(SECRET));
    }

    @Test
    void tabCompletionSuggestsSubcommandsAndOnlinePlayersOnlyForAdmins() {
        Command pluginCommand = mock(Command.class);
        Player steve = mockPlayer("Steve", STEVE_UUID);
        Player alex = mockPlayer("Alex", UUID.randomUUID());
        doReturn(List.of(steve, alex)).when(server).getOnlinePlayers();

        assertEquals(List.of("lookup"), command.onTabComplete(sender, pluginCommand, "ysmplatform", new String[] {"lo"}));
        assertEquals(List.of("reload"), command.onTabComplete(sender, pluginCommand, "ysmplatform", new String[] {"r"}));
        assertEquals(List.of("status"), command.onTabComplete(sender, pluginCommand, "ysmplatform", new String[] {"s"}));
        assertEquals(List.of("Steve"), command.onTabComplete(sender, pluginCommand, "ysmplatform", new String[] {"lookup", "St"}));
        assertEquals(List.of("Steve", "Alex"), command.onTabComplete(sender, pluginCommand, "ysmplatform", new String[] {"lookup", ""}));
        assertTrue(command.onTabComplete(sender, pluginCommand, "ysmplatform", new String[] {"status", "x"}).isEmpty());
        assertTrue(command.onTabComplete(sender, pluginCommand, "ysmplatform", new String[] {"reload", "x"}).isEmpty());
    }
}
