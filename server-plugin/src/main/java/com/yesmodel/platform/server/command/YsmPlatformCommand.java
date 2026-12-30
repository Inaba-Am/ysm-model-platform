package com.yesmodel.platform.server.command;

import com.yesmodel.platform.server.PlatformHost;
import com.yesmodel.platform.server.ReloadReport;
import com.yesmodel.platform.server.config.PluginSettings;
import com.yesmodel.platform.server.core.AuthorizedModel;
import com.yesmodel.platform.server.core.LookupGateway;
import com.yesmodel.platform.server.core.LookupResult;
import com.yesmodel.platform.server.core.LookupStats;
import com.yesmodel.platform.server.core.TextSanitizer;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Locale;
import java.util.UUID;
import java.util.concurrent.TimeUnit;
import org.bukkit.command.Command;
import org.bukkit.command.CommandExecutor;
import org.bukkit.command.CommandSender;
import org.bukkit.command.TabCompleter;
import org.bukkit.entity.Player;

/**
 * /ysmplatform lookup <player> | reload | status（仅 OP 权限 ysmplatform.admin）。
 *
 * <p>命令输出永不包含 API Key；lookup / status 的异步结果通过 {@link PlatformHost#runSync(Runnable)} 回到主线程发送。</p>
 */
public final class YsmPlatformCommand implements CommandExecutor, TabCompleter {
    public static final String PERMISSION = "ysmplatform.admin";
    private static final String PREFIX = "[YSM 平台] ";
    private static final List<String> SUBCOMMANDS = List.of("lookup", "reload", "status");

    private final PlatformHost host;

    public YsmPlatformCommand(PlatformHost host) {
        this.host = host;
    }

    @Override
    public boolean onCommand(CommandSender sender, Command command, String label, String[] args) {
        // plugin.yml 已声明 permission，这里再做一次防御性校验。
        if (!sender.hasPermission(PERMISSION)) {
            sender.sendMessage(PREFIX + "你没有权限使用此命令（需要 " + PERMISSION + "）。");
            return true;
        }
        if (args == null || args.length == 0) {
            sendHelp(sender, label);
            return true;
        }
        switch (args[0].toLowerCase(Locale.ROOT)) {
            case "lookup":
                handleLookup(sender, args);
                return true;
            case "reload":
                handleReload(sender);
                return true;
            case "status":
                handleStatus(sender);
                return true;
            default:
                sendHelp(sender, label);
                return true;
        }
    }

    private void sendHelp(CommandSender sender, String label) {
        String root = (label == null || label.isBlank()) ? "ysmplatform" : label;
        sender.sendMessage(PREFIX + "可用命令：");
        sender.sendMessage("/" + root + " lookup <在线玩家名> - 实时查询该玩家的已授权模型");
        sender.sendMessage("/" + root + " reload - 重载 config.yml 并清空缓存");
        sender.sendMessage("/" + root + " status - 查看插件状态并探测后端可达性");
    }

    private void handleLookup(CommandSender sender, String[] args) {
        if (args.length != 2) {
            sender.sendMessage(PREFIX + "用法：/ysmplatform lookup <在线玩家名>");
            return;
        }
        Player target = host.server().getPlayerExact(args[1]);
        if (target == null) {
            sender.sendMessage(PREFIX + "该玩家当前不在线，无法查询实时授权结果。");
            return;
        }
        LookupGateway gateway = host.gateway();
        if (gateway == null || !gateway.isRemoteEnabled()) {
            PluginSettings settings = host.settings();
            sender.sendMessage(PREFIX + "后端查询未启用：" + settings.remoteDisabledReason() + "（请检查 config.yml）。");
            return;
        }
        UUID uuid = target.getUniqueId();
        String playerName = target.getName();
        sender.sendMessage(PREFIX + "正在查询玩家 " + TextSanitizer.clean(playerName, 32) + " 的已授权模型（实时请求后端）...");
        long startedNanos = System.nanoTime();
        try {
            gateway.lookup(uuid, true).whenComplete((result, error) -> {
                try {
                    host.runSync(() -> deliverLookup(sender, uuid, playerName, result, error, startedNanos));
                } catch (RuntimeException ignored) {
                    // 插件停用后调度器拒绝任务，忽略即可。
                }
            });
        } catch (RuntimeException ex) {
            sender.sendMessage(PREFIX + "查询失败：" + ex.getClass().getSimpleName());
        }
    }

    private void deliverLookup(
            CommandSender sender,
            UUID uuid,
            String playerName,
            LookupResult result,
            Throwable error,
            long startedNanos) {
        long elapsedMs = TimeUnit.NANOSECONDS.toMillis(System.nanoTime() - startedNanos);
        if (error != null || result == null) {
            sender.sendMessage(PREFIX + "查询失败：内部错误（已降级，不影响玩家在线）。");
            return;
        }
        if (!result.isSuccess()) {
            sender.sendMessage(PREFIX + "查询失败：" + result.message() + "（已降级，不影响玩家在线）。");
            return;
        }
        List<AuthorizedModel> models = result.models();
        sender.sendMessage(PREFIX + "玩家 " + TextSanitizer.clean(playerName, 32) + "（" + uuid + "）授权查询成功，耗时 " + elapsedMs + " ms：");
        sender.sendMessage("已授权模型（" + models.size() + " 个）：");
        if (models.isEmpty()) {
            sender.sendMessage(" - （无有效授权模型）");
            return;
        }
        for (AuthorizedModel model : models) {
            String name = TextSanitizer.clean(model.name(), 64);
            if (name.isEmpty()) {
                name = "（名称为空）";
            }
            String version = TextSanitizer.clean(model.version(), 48);
            sender.sendMessage(" - #" + model.id() + " " + name + (version.isEmpty() ? "" : "（版本 " + version + "）"));
        }
    }

    private void handleReload(CommandSender sender) {
        ReloadReport report;
        try {
            report = host.reloadConfiguration();
        } catch (RuntimeException ex) {
            report = new ReloadReport(false, List.of(PREFIX + "重载失败：内部错误，已保留原配置。"));
        }
        for (String message : report.messages()) {
            sender.sendMessage(message);
        }
    }

    private void handleStatus(CommandSender sender) {
        PluginSettings settings = host.settings();
        LookupGateway gateway = host.gateway();
        sender.sendMessage(PREFIX + "YsmPlatformBridge v" + host.version() + " 状态");
        sender.sendMessage("正版在线校验（online-mode=true）：" + (host.acceptedOnlineMode() ? "已通过，UUID 来自服务端" : "未通过"));
        boolean remoteEnabled = gateway != null && gateway.isRemoteEnabled();
        sender.sendMessage("后端查询：" + (remoteEnabled ? "已启用" : "未启用（" + settings.remoteDisabledReason() + "）"));
        sender.sendMessage("API 地址：" + (settings.apiBaseUrl().isEmpty() ? "（未配置）" : settings.apiBaseUrl()));
        sender.sendMessage("API Key：" + (settings.apiKeyConfigured() ? "已配置（已脱敏，不显示）" : "未配置"));
        sender.sendMessage("超时：" + settings.lookupTimeoutSeconds() + " 秒 | 成功缓存：" + settings.cacheSeconds() + " 秒 | 失败短缓存：" + settings.failureCacheSeconds() + " 秒");
        sender.sendMessage("进服自动查询：已启用 | 提示玩家本人：" + onOff(settings.notifyPlayer())
                + " | 外部命令模板：" + (settings.commandTemplates().isEmpty() ? "未配置（默认不执行任何外部命令）" : settings.commandTemplates().size() + " 条"));
        sender.sendMessage("客户端同步触发（trigger-client-sync）：" + (settings.triggerClientSync()
                ? "配置为 true，但本版本未实现自有客户端 payload，已忽略（不发送任何频道消息）"
                : "关闭（本版本未实现自有客户端 payload）"));
        if (gateway != null) {
            LookupStats stats = gateway.stats();
            sender.sendMessage("缓存条目：" + gateway.cachedEntries()
                    + " | 统计：请求 " + stats.requests() + " / 成功 " + stats.successes() + " / 失败 " + stats.failures()
                    + " / 缓存命中 " + stats.cacheHits() + " / 并发去重 " + stats.deduplicated() + " / 限流丢弃 " + stats.rejected());
        }
        for (String problem : settings.problems()) {
            sender.sendMessage(PREFIX + "配置提示：" + problem);
        }
        if (!remoteEnabled) {
            return;
        }
        sender.sendMessage(PREFIX + "正在探测后端可达性...");
        long startedNanos = System.nanoTime();
        try {
            gateway.probe().whenComplete((result, error) -> {
                try {
                    host.runSync(() -> deliverProbe(sender, result, error, startedNanos));
                } catch (RuntimeException ignored) {
                    // 插件停用后忽略。
                }
            });
        } catch (RuntimeException ex) {
            sender.sendMessage(PREFIX + "后端探测：失败 —— " + ex.getClass().getSimpleName());
        }
    }

    private void deliverProbe(CommandSender sender, LookupResult result, Throwable error, long startedNanos) {
        long elapsedMs = TimeUnit.NANOSECONDS.toMillis(System.nanoTime() - startedNanos);
        if (error != null || result == null) {
            sender.sendMessage(PREFIX + "后端探测：失败 —— 内部错误（耗时 " + elapsedMs + " ms）。插件已降级：不踢人、不阻止进服。");
            return;
        }
        if (result.isSuccess()) {
            sender.sendMessage(PREFIX + "后端探测：可达，API Key 有效（HTTP 200，耗时 " + elapsedMs + " ms）。");
            return;
        }
        sender.sendMessage(PREFIX + "后端探测：失败 —— " + result.message() + "（耗时 " + elapsedMs + " ms）。插件已降级：不踢人、不阻止进服。");
    }

    private static String onOff(boolean value) {
        return value ? "开启" : "关闭";
    }

    @Override
    public List<String> onTabComplete(CommandSender sender, Command command, String alias, String[] args) {
        if (!sender.hasPermission(PERMISSION) || args == null || args.length == 0) {
            return Collections.emptyList();
        }
        if (args.length == 1) {
            return filterPrefix(SUBCOMMANDS, args[0]);
        }
        if (args.length == 2 && "lookup".equalsIgnoreCase(args[0])) {
            List<String> names = new ArrayList<>();
            for (Player player : host.server().getOnlinePlayers()) {
                if (player != null && player.getName() != null) {
                    names.add(player.getName());
                }
            }
            return filterPrefix(names, args[1]);
        }
        return Collections.emptyList();
    }

    private static List<String> filterPrefix(List<String> options, String prefix) {
        String lowered = prefix == null ? "" : prefix.toLowerCase(Locale.ROOT);
        List<String> result = new ArrayList<>();
        for (String option : options) {
            if (option.toLowerCase(Locale.ROOT).startsWith(lowered)) {
                result.add(option);
            }
        }
        return result;
    }
}
