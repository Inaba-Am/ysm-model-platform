package com.yesmodel.platform.server;

import com.yesmodel.platform.server.command.YsmPlatformCommand;
import com.yesmodel.platform.server.config.PluginSettings;
import com.yesmodel.platform.server.core.LookupGateway;
import com.yesmodel.platform.server.core.LookupService;
import com.yesmodel.platform.server.join.JoinCoordinator;
import com.yesmodel.platform.server.join.PlayerJoinListener;
import java.util.ArrayList;
import java.util.List;
import java.util.logging.Level;
import java.util.logging.Logger;
import org.bukkit.Server;
import org.bukkit.command.PluginCommand;
import org.bukkit.plugin.IllegalPluginAccessException;
import org.bukkit.plugin.java.JavaPlugin;

/**
 * YSM 模型平台服务端桥接插件（Paper/Spigot 1.20.1，仅正版在线独立服务器）。
 *
 * <p>只通过后端公开 API 查询授权模型并可选提示玩家 / 执行服主显式配置的命令模板；
 * 不实现、不发送任何 YSM 协议 / 频道 / payload，不假定服务端存在 /ysm 命令，不广播其他玩家数据。</p>
 */
public final class YsmPlatformPlugin extends JavaPlugin implements PlatformHost {
    private static final String PREFIX = "[YSM 平台] ";

    private Logger log;
    private volatile PluginSettings settings;
    private volatile LookupGateway gateway;
    private volatile JoinCoordinator joinCoordinator;
    private volatile boolean onlineModeAccepted;

    @Override
    public void onEnable() {
        this.log = getLogger();
        if (!getServer().getOnlineMode()) {
            this.onlineModeAccepted = false;
            log.severe("检测到 online-mode=false：不支持离线 UUID，仅正版在线。YsmPlatformBridge 已停用，不会伪造玩家 UUID。");
            getServer().getPluginManager().disablePlugin(this);
            return;
        }
        this.onlineModeAccepted = true;
        try {
            saveDefaultConfig();
        } catch (RuntimeException ex) {
            log.severe("无法生成 / 读取默认 config.yml，插件已停用：" + ex.getClass().getSimpleName());
            getServer().getPluginManager().disablePlugin(this);
            return;
        }
        PluginSettings loaded;
        try {
            loaded = PluginSettings.from(getConfig());
        } catch (RuntimeException ex) {
            log.severe("解析 config.yml 失败，插件已停用（未启动任何查询）：" + ex.getClass().getSimpleName());
            getServer().getPluginManager().disablePlugin(this);
            return;
        }
        this.settings = loaded;
        applyLogLevel(loaded);
        this.gateway = new LookupService(loaded, log);
        this.joinCoordinator = new JoinCoordinator(this);
        getServer().getPluginManager().registerEvents(new PlayerJoinListener(joinCoordinator), this);

        PluginCommand command = getCommand("ysmplatform");
        if (command != null) {
            YsmPlatformCommand executor = new YsmPlatformCommand(this);
            command.setExecutor(executor);
            command.setTabCompleter(executor);
        } else {
            log.warning("plugin.yml 中未声明 ysmplatform 命令，管理员命令不可用。");
        }
        log.info("YsmPlatformBridge v" + version() + " 已启用：" + describe(loaded));
        logProblems(loaded);
    }

    @Override
    public void onDisable() {
        LookupGateway current = this.gateway;
        if (current != null) {
            current.close();
        }
    }

    private void applyLogLevel(PluginSettings target) {
        if (log != null) {
            log.setLevel(target.logLevel());
        }
    }

    private void logProblems(PluginSettings target) {
        for (String problem : target.problems()) {
            log.warning("配置提示：" + problem);
        }
        if (target.triggerClientSync()) {
            log.warning("trigger-client-sync=true 但本版本未实现自有客户端 payload，已忽略；不会发送任何频道消息。");
        }
    }

    /** 不含 api-key 的安全摘要，用于启动日志、reload 回复与调试。 */
    static String describe(PluginSettings target) {
        String remote = target.remoteEnabled()
                ? "后端查询已启用（地址 " + target.apiBaseUrl() + "，API Key 已配置且不显示）"
                : "后端查询未启用（" + target.remoteDisabledReason() + "）";
        return remote
                + "，提示玩家本人=" + (target.notifyPlayer() ? "开启" : "关闭")
                + "，外部命令模板=" + (target.commandTemplates().isEmpty() ? "未配置（不执行任何外部命令）" : target.commandTemplates().size() + " 条")
                + "，trigger-client-sync=" + (target.triggerClientSync() ? "true（未实现，已忽略）" : "false")
                + "，超时=" + target.lookupTimeoutSeconds() + "s，成功缓存=" + target.cacheSeconds() + "s，失败短缓存=" + target.failureCacheSeconds() + "s";
    }

    @Override
    public ReloadReport reloadConfiguration() {
        if (!isEnabled()) {
            return new ReloadReport(false, List.of(PREFIX + "插件未启用，无法重载。"));
        }
        try {
            reloadConfig();
        } catch (RuntimeException ex) {
            log.warning("配置重载失败（config.yml 格式错误？），已保留原配置：" + ex.getClass().getSimpleName());
            return new ReloadReport(false, List.of(PREFIX + "重载失败：config.yml 格式错误，已保留原配置。"));
        }
        PluginSettings loaded;
        try {
            loaded = PluginSettings.from(getConfig());
        } catch (RuntimeException ex) {
            log.warning("配置解析失败，已保留原配置：" + ex.getClass().getSimpleName());
            return new ReloadReport(false, List.of(PREFIX + "重载失败：配置解析异常，已保留原配置。"));
        }
        this.settings = loaded;
        applyLogLevel(loaded);
        LookupGateway old = this.gateway;
        LookupGateway replacement = new LookupService(loaded, log);
        this.gateway = replacement;
        if (old != null) {
            old.close();
        }
        List<String> messages = new ArrayList<>();
        messages.add(PREFIX + "配置已重载：" + describe(loaded));
        messages.add(PREFIX + "缓存已清空，后续查询使用最新配置。");
        for (String problem : loaded.problems()) {
            messages.add(PREFIX + "配置提示：" + problem);
        }
        log.info("配置已重载：" + describe(loaded));
        logProblems(loaded);
        return new ReloadReport(true, messages);
    }

    @Override
    public PluginSettings settings() {
        return settings;
    }

    @Override
    public LookupGateway gateway() {
        return gateway;
    }

    @Override
    public Server server() {
        return getServer();
    }

    @Override
    public Logger logger() {
        return log;
    }

    @Override
    public String version() {
        return getDescription().getVersion();
    }

    @Override
    public boolean acceptedOnlineMode() {
        return onlineModeAccepted;
    }

    @Override
    public boolean isRunning() {
        return isEnabled();
    }

    @Override
    public void runSync(Runnable task) {
        if (!isEnabled()) {
            return;
        }
        try {
            getServer().getScheduler().runTask(this, task);
        } catch (IllegalPluginAccessException ex) {
            log.log(Level.FINE, "插件停用期间忽略主线程回调");
        }
    }
}
