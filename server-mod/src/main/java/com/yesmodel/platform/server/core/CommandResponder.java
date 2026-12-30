package com.yesmodel.platform.server.core;

/** Admin command output abstraction decoupled from Brigadier for permission/message tests. */
public interface CommandResponder {
    boolean hasPermission(int level);

    void reply(String message);
}
