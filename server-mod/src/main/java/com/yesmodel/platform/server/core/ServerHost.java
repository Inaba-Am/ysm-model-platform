package com.yesmodel.platform.server.core;

/** Server-side capabilities needed by the platform runtime (implemented by the Forge dedicated-server adapter). */
public interface ServerHost {
    boolean isOnlineMode();

    void executeOnServerThread(Runnable task);

    /** Sends a concise private notice to online operators (permission level >= 2) only. */
    void notifyOps(String message);

    /** Returns the online player matching the server-side game profile name (case-insensitive), or null. */
    OnlinePlayer findOnlinePlayer(String name);
}
