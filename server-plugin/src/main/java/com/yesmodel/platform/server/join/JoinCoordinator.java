package com.yesmodel.platform.server.join;

import com.yesmodel.platform.server.PlatformHost;
import com.yesmodel.platform.server.config.PluginSettings;
import com.yesmodel.platform.server.core.AuthorizedModel;
import com.yesmodel.platform.server.core.LookupGateway;
import com.yesmodel.platform.server.core.LookupResult;
import com.yesmodel.platform.server.core.TextSanitizer;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicBoolean;
import org.bukkit.Server;
import org.bukkit.command.CommandSender;
import org.bukkit.entity.Player;

/**
 * 玩家加入时的异步查询与主线程投递：只提示玩家本人、只执行服主显式配置的命令模板（默认空），
 * 任何后端失败都静默降级（不踢人、不阻止进服、不向玩家刷屏）。
 */
public final class JoinCoordinator {
    static final long THROTTLED_LOG_INTERVAL_MILLIS = 60_000L;
    static final int MAX_NOTICE_MODELS = 8;
    static final int MAX_NAME_LENGTH = 40;
    static final int MAX_VERSION_LENGTH = 24;

    private final PlatformHost host;
    private final ConcurrentHashMap<UUID, Long> lastThrottledLogAt = new ConcurrentHashMap<>();

    public JoinCoordinator(PlatformHost host) {
        this.host = host;
    }

    public void handleJoin(Player player) {
        LookupGateway gateway = host.gateway();
        if (gateway == null || !gateway.isRemoteEnabled()) {
            return;
        }
        UUID uuid = player.getUniqueId();
        gateway.lookup(uuid, false).whenComplete((result, error) -> {
            if (error != null) {
                logThrottled(uuid, "查询回调内部错误（类型 " + error.getClass().getSimpleName() + "）");
                return;
            }
            if (result == null) {
                logThrottled(uuid, "查询回调未返回结果");
                return;
            }
            if (!result.isSuccess()) {
                if (result.status() == LookupResult.Status.RATE_LIMITED || result.status() == LookupResult.Status.SHUTDOWN) {
                    logThrottled(uuid, result.message());
                }
                // 其它网络失败已在 LookupService 记录一次（缓存命中 / 失败不重复刷日志）；不通知玩家、不踢人。
                return;
            }
            lastThrottledLogAt.remove(uuid);
            if (!host.isRunning()) {
                return;
            }
            try {
                host.runSync(() -> deliver(uuid, result));
            } catch (RuntimeException ex) {
                logThrottled(uuid, "主线程投递失败（类型 " + ex.getClass().getSimpleName() + "）");
            }
        });
    }

    private void deliver(UUID uuid, LookupResult result) {
        PluginSettings settings = host.settings();
        Server server = host.server();
        Player online = server.getPlayer(uuid);
        if (online == null || !online.isOnline()) {
            return;
        }
        if (settings.notifyPlayer()) {
            online.sendMessage(formatNotice(result.models()));
        }
        if (result.models().isEmpty() || settings.commandTemplates().isEmpty()) {
            return;
        }
        CommandSender console = server.getConsoleSender();
        String playerName = online.getName();
        for (String template : settings.commandTemplates()) {
            String command = renderTemplate(template, playerName, uuid);
            try {
                server.dispatchCommand(console, command);
            } catch (RuntimeException ex) {
                host.logger().warning("外部命令模板执行异常（模板内容不写入日志）：" + ex.getClass().getSimpleName());
            }
        }
    }

    private void logThrottled(UUID uuid, String reason) {
        long now = System.currentTimeMillis();
        AtomicBoolean shouldLog = new AtomicBoolean(false);
        lastThrottledLogAt.compute(uuid, (key, last) -> {
            if (last == null || now - last >= THROTTLED_LOG_INTERVAL_MILLIS) {
                shouldLog.set(true);
                return now;
            }
            return last;
        });
        if (shouldLog.get()) {
            host.logger().warning("玩家加入授权查询已降级 uuid=" + uuid + " 原因=" + reason);
        }
    }

    /** 只向玩家本人显示的提示，含其已授权模型名称 / 版本；截断且清理控制字符与 § 格式符。 */
    public static String formatNotice(List<AuthorizedModel> models) {
        if (models.isEmpty()) {
            return "[YSM 平台] 当前账号没有已授权的模型。";
        }
        StringBuilder builder = new StringBuilder("[YSM 平台] 当前账号已授权 ")
                .append(models.size())
                .append(" 个模型：");
        int limit = Math.min(models.size(), MAX_NOTICE_MODELS);
        for (int i = 0; i < limit; i++) {
            if (i > 0) {
                builder.append("、");
            }
            AuthorizedModel model = models.get(i);
            String name = TextSanitizer.clean(model.name(), MAX_NAME_LENGTH);
            if (name.isEmpty()) {
                name = "模型#" + model.id();
            }
            builder.append(name);
            String version = TextSanitizer.clean(model.version(), MAX_VERSION_LENGTH);
            if (!version.isEmpty()) {
                builder.append("（").append(version).append("）");
            }
        }
        if (models.size() > limit) {
            builder.append(" 等");
        }
        return builder.toString();
    }

    /**
     * 仅替换 {player}（服务端在线玩家名）与 {uuid}（服务端 UUID）；不提供任何模型名 / API Key 占位符。
     */
    public static String renderTemplate(String template, String playerName, UUID uuid) {
        return template.replace("{player}", playerName).replace("{uuid}", uuid.toString());
    }
}
