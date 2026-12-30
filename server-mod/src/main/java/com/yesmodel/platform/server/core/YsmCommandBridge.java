package com.yesmodel.platform.server.core;

import java.util.List;

/**
 * Dispatches YSM native commands through a server-console-level CommandSourceStack (permission 4, not a player OP).
 * Implementations must be called on the server thread. Feedback messages are appended to the thread-safe list,
 * including asynchronous YSM reload completion / failure messages.
 */
public interface YsmCommandBridge {
    boolean isAvailable();

    String version();

    /** Returns the Brigadier command result; feedback messages are appended asynchronously when YSM sends them. */
    int dispatch(String command, List<String> feedback);
}
