package com.yesmodel.platform.server;

import com.yesmodel.platform.server.core.ServerScheduler;
import java.util.concurrent.Executors;
import java.util.concurrent.RejectedExecutionException;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;

/** Single daemon timer thread that hops delayed tasks back onto the Minecraft server thread. */
final class ForgeServerScheduler implements ServerScheduler {
    private final ForgeServerHost host;
    private final AtomicBoolean closed = new AtomicBoolean(false);
    private final ScheduledExecutorService executor;

    ForgeServerScheduler(ForgeServerHost host) {
        this.host = host;
        AtomicInteger number = new AtomicInteger();
        this.executor = Executors.newSingleThreadScheduledExecutor(runnable -> {
            Thread thread = new Thread(runnable, "ysm-platform-scheduler-" + number.incrementAndGet());
            thread.setDaemon(true);
            return thread;
        });
    }

    @Override
    public void runOnServerThread(Runnable task) {
        if (closed.get()) {
            return;
        }
        host.executeOnServerThread(() -> {
            if (!closed.get()) {
                task.run();
            }
        });
    }

    @Override
    public void runLaterOnServerThread(Runnable task, long delayMillis) {
        if (closed.get()) {
            return;
        }
        try {
            executor.schedule(
                    () -> host.executeOnServerThread(() -> {
                        if (!closed.get()) {
                            task.run();
                        }
                    }),
                    Math.max(0L, delayMillis),
                    TimeUnit.MILLISECONDS);
        } catch (RejectedExecutionException ignored) {
            // closed concurrently
        }
    }

    @Override
    public void close() {
        if (closed.compareAndSet(false, true)) {
            executor.shutdownNow();
        }
    }
}
