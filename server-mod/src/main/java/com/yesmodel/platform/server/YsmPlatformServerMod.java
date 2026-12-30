package com.yesmodel.platform.server;

import com.yesmodel.platform.server.config.SettingsStore;
import com.yesmodel.platform.server.core.AdminCommandHandler;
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
 * YES Model Platform — Forge 1.20.1 dedicated-server mod (Phase 3A MVP).
 *
 * <p>Only active on a physical dedicated server. It asynchronously queries the platform backend for the joining
 * player's authorized models using the server-trusted UUID and an API key, caches results, logs safely, optionally
 * notifies online operators, and exposes /ysmplatform lookup|status|reload. It does not download/place model files,
 * does not run /ysm commands, does not register any network channel, does not forge YSM protocol and does not
 * implement DRM.</p>
 */
@Mod(YsmPlatformServerMod.MOD_ID)
public final class YsmPlatformServerMod {
    public static final String MOD_ID = "ysm_platform_server";
    public static final String VERSION = "0.1.0";
    private static final Logger LOGGER = LoggerFactory.getLogger(MOD_ID);

    private final boolean dedicatedServer;
    private final ForgeServerHost host;
    private final PlatformRuntime runtime;

    public YsmPlatformServerMod() {
        this.dedicatedServer = FMLEnvironment.dist == Dist.DEDICATED_SERVER;
        if (!dedicatedServer) {
            this.host = null;
            this.runtime = null;
            LOGGER.info("ysm_platform_server 仅在 Forge 专用服务器启用；当前不是专用服务器（客户端/集成环境），已禁用全部功能。");
            return;
        }
        this.host = new ForgeServerHost();
        Path configPath = FMLPaths.CONFIGDIR.get().resolve("ysm_platform_server.toml");
        this.runtime = new PlatformRuntime(new SettingsStore(configPath), new Slf4jPlatformLog(LOGGER), host);
        MinecraftForge.EVENT_BUS.register(this);
        LOGGER.info("ysm_platform_server v{} 专用服务器模组已加载（Phase 3A：仅查询/缓存/日志/管理员命令）", VERSION);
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
    public void onRegisterCommands(RegisterCommandsEvent event) {
        if (!dedicatedServer || runtime == null) {
            return;
        }
        BrigadierCommands.register(event.getDispatcher(), new AdminCommandHandler(runtime));
    }
}
