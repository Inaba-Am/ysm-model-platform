package com.yesmodel.platform.server;

import com.yesmodel.platform.server.config.PluginSettings;
import com.yesmodel.platform.server.core.LookupGateway;
import java.util.logging.Logger;
import org.bukkit.Server;

/** 命令与加入事件依赖的运行环境抽象；生产实现为 {@link YsmPlatformPlugin}，测试使用轻量假实现。 */
public interface PlatformHost {
    PluginSettings settings();

    LookupGateway gateway();

    Server server();

    Logger logger();

    String version();

    /** 启用了正版在线校验并通过（online-mode=true）。 */
    boolean acceptedOnlineMode();

    boolean isRunning();

    /** 把任务切回服务器主线程执行；插件停用 / 调度器拒绝时安全忽略。 */
    void runSync(Runnable task);

    ReloadReport reloadConfiguration();
}
