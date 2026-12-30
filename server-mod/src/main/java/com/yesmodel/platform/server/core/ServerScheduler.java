package com.yesmodel.platform.server.core;

/** Runs tasks on the Minecraft server thread immediately or after a delay; implementations are daemon/closeable. */
public interface ServerScheduler extends AutoCloseable {
    void runOnServerThread(Runnable task);

    void runLaterOnServerThread(Runnable task, long delayMillis);

    @Override
    void close();
}
