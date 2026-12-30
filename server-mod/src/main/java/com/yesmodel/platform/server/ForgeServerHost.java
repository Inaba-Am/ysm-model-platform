package com.yesmodel.platform.server;

import com.yesmodel.platform.server.core.AdminCommandHandler;
import com.yesmodel.platform.server.core.OnlinePlayer;
import com.yesmodel.platform.server.core.ServerHost;
import net.minecraft.network.chat.Component;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerPlayer;

/** Dedicated-server adapter: only uses common/server Minecraft classes and never client classes. */
public final class ForgeServerHost implements ServerHost {
    private volatile MinecraftServer server;

    void attach(MinecraftServer server) {
        this.server = server;
    }

    MinecraftServer server() {
        return server;
    }

    void detach() {
        this.server = null;
    }

    @Override
    public boolean isOnlineMode() {
        MinecraftServer current = server;
        return current != null && current.usesAuthentication();
    }

    @Override
    public void executeOnServerThread(Runnable task) {
        MinecraftServer current = server;
        if (current != null) {
            current.execute(task);
        }
    }

    @Override
    public void notifyOps(String message) {
        MinecraftServer current = server;
        if (current == null) {
            return;
        }
        Component component = Component.literal(message);
        for (ServerPlayer player : current.getPlayerList().getPlayers()) {
            if (player.hasPermissions(AdminCommandHandler.REQUIRED_PERMISSION_LEVEL)) {
                player.sendSystemMessage(component);
            }
        }
    }

    @Override
    public OnlinePlayer findOnlinePlayer(String name) {
        MinecraftServer current = server;
        if (current == null || name == null) {
            return null;
        }
        for (ServerPlayer player : current.getPlayerList().getPlayers()) {
            String profileName = player.getGameProfile().getName();
            if (profileName != null && profileName.equalsIgnoreCase(name)) {
                return new OnlinePlayer(profileName, player.getUUID());
            }
        }
        return null;
    }
}
