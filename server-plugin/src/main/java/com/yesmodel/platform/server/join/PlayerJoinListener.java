package com.yesmodel.platform.server.join;

import org.bukkit.event.EventHandler;
import org.bukkit.event.Listener;
import org.bukkit.event.player.PlayerJoinEvent;

/** 监听 PlayerJoinEvent：只把服务端可信玩家对象交给异步协调器，绝不在主线程做 HTTP。 */
public final class PlayerJoinListener implements Listener {
    private final JoinCoordinator coordinator;

    public PlayerJoinListener(JoinCoordinator coordinator) {
        this.coordinator = coordinator;
    }

    @EventHandler
    public void onPlayerJoin(PlayerJoinEvent event) {
        coordinator.handleJoin(event.getPlayer());
    }
}
