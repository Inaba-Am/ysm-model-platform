package com.yesmodel.platform.server;

import com.yesmodel.platform.server.config.SettingsStore;
import com.yesmodel.platform.server.core.AdminCommandHandler;
import com.yesmodel.platform.server.core.ManifestStore;
import com.yesmodel.platform.server.core.ModelDownloadService;
import com.yesmodel.platform.server.core.ModelSyncService;
import com.yesmodel.platform.server.core.PlatformRuntime;
import java.nio.file.Path;
import net.minecraft.server.level.ServerPlayer;
import net.minecraftforge.api.distmarker.Dist;
import net.minecraftforge.common.MinecraftForge;
import net.minecraftforge.event.RegisterCommandsEvent;
import net.minecraftforge.event.entity.player.PlayerEvent;
import net.minecraftforge.event.server.ServerAboutToStartEvent;
import net.minecraftforge.event.server.ServerStoppingEvent;
import net.minecraftforge.eventbus.api.SubscribeEvent;
import net.minecraftforge.fml.common.Mod;
import net.minecraftforge.fml.loading.FMLEnvironment;
import net.minecraftforge.fml.loading.FMLPaths;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

/**
 * YES Model Platform — Forge 1.20.1 dedicated-server mod (Phase 3B).
 *
 * <p>Only active on a physical dedicated server. It asynchronously queries the platform backend for the joining
 * player's authorized models using the server-trusted UUID and an API key, caches results, logs safely, optionally
 * notifies online operators, and exposes /ysmplatform lookup|status|sync|rescan|reload. After lookup success it
 * downloads/verifies platform-managed .ysm artifacts into the server YSM auth directory and uses YSM's real native
 * commands through a server-console-level source (/ysm auth &lt;player&gt; add|remove "&lt;model_id&gt;" and coalesced
 * /ysm model reload). It never registers any network channel, never forges YSM protocol and does not implement DRM.</p>
 */
@Mod(YsmPlatformServerMod.MOD_ID)
public final class YsmPlatformServerMod {
    public static final String MOD_ID = "ysm_platform_server";
    public static final String VERSION = "0.3.0";
    private static final Logger LOGGER = LoggerFactory.getLogger(MOD_ID);

    private final boolean dedicatedServer;
    private final ForgeServerHost host;
    private final PlatformRuntime runtime;
    private final ForgeYsmCommandBridge commandBridge;

    public YsmPlatformServerMod() {
        this.dedicatedServer = FMLEnvironment.dist == Dist.DEDICATED_SERVER;
        if (!dedicatedServer) {
            this.host = null;
            this.runtime = null;
            this.commandBridge = null;
            LOGGER.info("ysm_platform_server 仅在 Forge 专用服务器启用；当前不是专用服务器（客户端/集成环境），已禁用全部功能。");
            return;
        }
        this.host = new ForgeServerHost();
        Slf4jPlatformLog logAdapter = new Slf4jPlatformLog(LOGGER);
        Path configPath = FMLPaths.CONFIGDIR.get().resolve("ysm_platform_server.toml");
        this.runtime = new PlatformRuntime(new SettingsStore(configPath), logAdapter, host);
        ManifestStore manifestStore = new ManifestStore(FMLPaths.CONFIGDIR.get().resolve("ysm_platform_server_manifest.json"));
        Path ysmAuthRoot = FMLPaths.CONFIGDIR.get().resolve("yes_steve_model").resolve("auth");
        this.commandBridge = new ForgeYsmCommandBridge(host);
        ModelSyncService modelSync = new ModelSyncService(
                manifestStore,
                ysmAuthRoot,
                logAdapter,
                host,
                new ForgeServerScheduler(host),
                new ModelDownloadService(logAdapter),
                commandBridge,
                runtime::settings);
        runtime.setModelSyncHandler(modelSync);
        MinecraftForge.EVENT_BUS.register(this);
        LOGGER.info("ysm_platform_server v{} 专用服务器模组已加载（查询/下载校验/自动 YSM 授权与合并刷新/宽限期自动清理）", VERSION);
    }

    @SubscribeEvent
    public void onServerAboutToStart(ServerAboutToStartEvent event) {
        if (!dedicatedServer) {
            return;
        }
        host.attach(event.getServer());
        runtime.initialize();
    }

    @SubscribeEvent
    public void onServerStopping(ServerStoppingEvent event) {
        if (!dedicatedServer) {
            return;
        }
        runtime.close();
        if (commandBridge != null) {
            commandBridge.close();
        }
        host.detach();
    }

    @SubscribeEvent
    public void onPlayerLoggedIn(PlayerEvent.PlayerLoggedInEvent event) {
        if (!dedicatedServer || runtime == null) {
            return;
        }
        if (event.getEntity() instanceof ServerPlayer player) {
            runtime.onPlayerJoin(player.getUUID(), player.getGameProfile().getName());
        }
    }

    @SubscribeEvent
    public void onPlayerLoggedOut(PlayerEvent.PlayerLoggedOutEvent event) {
        if (!dedicatedServer || runtime == null) {
            return;
        }
        if (event.getEntity() instanceof ServerPlayer player) {
            runtime.onPlayerLogout(player.getUUID(), player.getGameProfile().getName());
        }
    }

    @SubscribeEvent
    public void onRegisterCommands(RegisterCommandsEvent event) {
        if (!dedicatedServer || runtime == null) {
            return;
        }
        BrigadierCommands.register(event.getDispatcher(), new AdminCommandHandler(runtime));
    }
}
