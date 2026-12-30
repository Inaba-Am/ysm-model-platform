package com.yesmodel.platform.server;

import com.yesmodel.platform.server.core.YsmCommandBridge;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;
import net.minecraft.commands.CommandSource;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.network.chat.Component;
import net.minecraft.server.MinecraftServer;
import net.minecraftforge.fml.ModList;
import org.apache.logging.log4j.Level;
import org.apache.logging.log4j.core.LogEvent;
import org.apache.logging.log4j.core.LoggerContext;
import org.apache.logging.log4j.core.appender.AbstractAppender;
import org.apache.logging.log4j.core.config.Configuration;
import org.apache.logging.log4j.core.config.LoggerConfig;
import org.apache.logging.log4j.core.config.Property;

/**
 * Dispatches YSM native commands through MinecraftServer#createCommandSourceStack (server console source, permission 4),
 * with a capturing CommandSource. Never impersonates a player OP, never fakes packets, and never references YSM classes.
 */
final class ForgeYsmCommandBridge implements YsmCommandBridge, AutoCloseable {
    private final ForgeServerHost host;
    private final AtomicInteger watcherSequence = new AtomicInteger();
    private final Object watcherLock = new Object();
    private YsmReloadLogAppender activeWatcher;

    ForgeYsmCommandBridge(ForgeServerHost host) {
        this.host = host;
    }

    @Override
    public boolean isAvailable() {
        return ModList.get().isLoaded("yes_steve_model");
    }

    @Override
    public String version() {
        try {
            return ModList.get()
                    .getModContainerById("yes_steve_model")
                    .map(container -> container.getModInfo().getVersion().toString())
                    .orElse("未加载");
        } catch (RuntimeException ex) {
            return "未知";
        }
    }

    @Override
    public int dispatch(String command, List<String> feedback) {
        MinecraftServer server = host.server();
        if (server == null) {
            feedback.add("服务器尚未就绪");
            return 0;
        }
        if (!isAvailable()) {
            feedback.add("未检测到 YSM 模组（yes_steve_model 2.6.5）");
            return 0;
        }
        String normalized = command == null ? "" : command.trim();
        if (normalized.startsWith("/")) {
            normalized = normalized.substring(1);
        }
        if ("ysm model reload".equals(normalized)) {
            attachReloadLogWatcher(feedback);
        }
        try {
            CommandSourceStack base = server.createCommandSourceStack();
            CommandSourceStack capturing = base.withSource(new CapturingCommandSource(feedback));
            return server.getCommands().performPrefixedCommand(capturing, normalized);
        } catch (RuntimeException ex) {
            feedback.add("命令执行异常（" + ex.getClass().getSimpleName() + "）");
            return 0;
        }
    }

    /**
     * Actual YSM 2.6.5 prints reload completion / failure through the server logger (e.g.
     * [Server thread/INFO] [minecraft/MinecraftServer]: 【YSM】All models have been reloaded ...), not through the
     * command source that initiated the reload. Watch root log events during this reload and forward the completion /
     * failure line into the same feedback list polled by the coordinator, so auth waits for the real reload end.
     */
    private void attachReloadLogWatcher(List<String> feedback) {
        synchronized (watcherLock) {
            detachActiveWatcherLocked();
            try {
                LoggerContext context = LoggerContext.getContext(false);
                Configuration configuration = context.getConfiguration();
                LoggerConfig root = configuration.getRootLogger();
                String name = "ysm-platform-reload-watch-" + watcherSequence.incrementAndGet();
                YsmReloadLogAppender watcher = new YsmReloadLogAppender(name, feedback, () -> detachWatcher(name));
                watcher.start();
                root.addAppender(watcher, Level.INFO, null);
                context.updateLoggers();
                activeWatcher = watcher;
            } catch (RuntimeException | LinkageError ex) {
                // Log observation is best-effort; coordinator still has timeout/failure degradation.
                activeWatcher = null;
            }
        }
    }

    private void detachWatcher(String name) {
        synchronized (watcherLock) {
            if (activeWatcher != null && activeWatcher.getName().equals(name)) {
                detachActiveWatcherLocked();
            }
        }
    }

    private void detachActiveWatcherLocked() {
        YsmReloadLogAppender watcher = activeWatcher;
        activeWatcher = null;
        if (watcher == null) {
            return;
        }
        try {
            LoggerContext context = LoggerContext.getContext(false);
            context.getConfiguration().getRootLogger().removeAppender(watcher.getName());
            context.updateLoggers();
            watcher.stop(0L, java.util.concurrent.TimeUnit.MILLISECONDS);
        } catch (RuntimeException | LinkageError ignored) {
            // server/logging context may already be shutting down
        }
    }

    @Override
    public void close() {
        synchronized (watcherLock) {
            detachActiveWatcherLocked();
        }
    }

    private static final class YsmReloadLogAppender extends AbstractAppender {
        private final List<String> feedback;
        private final Runnable onMatched;
        private final AtomicBoolean matched = new AtomicBoolean(false);

        private YsmReloadLogAppender(String name, List<String> feedback, Runnable onMatched) {
            super(name, null, null, true, Property.EMPTY_ARRAY);
            this.feedback = feedback;
            this.onMatched = onMatched;
        }

        @Override
        public void append(LogEvent event) {
            if (matched.get() || event == null || event.getMessage() == null) {
                return;
            }
            String message = event.getMessage().getFormattedMessage();
            if (message == null) {
                return;
            }
            String lower = message.toLowerCase(Locale.ROOT);
            boolean success = lower.contains("all models have been reloaded") || message.contains("成功重载模型");
            boolean failure = lower.contains("reloading task failed")
                    || lower.contains("synchronization task failed")
                    || message.contains("重载模型失败")
                    || message.contains("同步模型失败");
            if (!success && !failure) {
                return;
            }
            if (matched.compareAndSet(false, true)) {
                feedback.add(message);
                Thread cleanup = new Thread(() -> {
                    try {
                        Thread.sleep(50L);
                    } catch (InterruptedException ex) {
                        Thread.currentThread().interrupt();
                    }
                    onMatched.run();
                }, "ysm-platform-reload-unwatch");
                cleanup.setDaemon(true);
                cleanup.start();
            }
        }
    }

    private static final class CapturingCommandSource implements CommandSource {
        private final List<String> feedback;

        private CapturingCommandSource(List<String> feedback) {
            this.feedback = feedback;
        }

        @Override
        public void sendSystemMessage(Component component) {
            if (component != null) {
                feedback.add(component.getString());
            }
        }

        @Override
        public boolean acceptsSuccess() {
            return true;
        }

        @Override
        public boolean acceptsFailure() {
            return true;
        }

        @Override
        public boolean shouldInformAdmins() {
            return false;
        }

        @Override
        public boolean alwaysAccepts() {
            return true;
        }
    }
}
