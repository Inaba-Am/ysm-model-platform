package com.yesmodel.platform.client.client;

import com.yesmodel.platform.client.YsmClient;
import net.minecraftforge.api.distmarker.Dist;
import net.minecraftforge.client.event.ClientPlayerNetworkEvent;
import net.minecraftforge.client.event.RegisterClientCommandsEvent;
import net.minecraftforge.eventbus.api.SubscribeEvent;
import net.minecraftforge.fml.common.Mod;

/**
 * 客户端游戏总线事件：
 * <ul>
 *   <li>{@code ClientPlayerNetworkEvent.LoggingIn}：进入世界 → 按 UUID 冷却触发同步；</li>
 *   <li>{@code RegisterClientCommandsEvent}：注册 /ysmplatform 客户端命令。</li>
 * </ul>
 * 没有任何服务端事件监听、没有网络频道、没有广播。
 */
@Mod.EventBusSubscriber(modid = YsmClient.MODID, value = Dist.CLIENT, bus = Mod.EventBusSubscriber.Bus.FORGE)
public final class ClientEvents {
    private ClientEvents() {
    }

    @SubscribeEvent
    public static void onLoggingIn(ClientPlayerNetworkEvent.LoggingIn event) {
        ClientSyncService.get().onWorldJoined();
    }

    @SubscribeEvent
    public static void onRegisterClientCommands(RegisterClientCommandsEvent event) {
        ClientCommands.register(event.getDispatcher());
    }
}
