package com.yesmodel.platform.client.client;

import com.mojang.brigadier.CommandDispatcher;
import com.mojang.brigadier.arguments.StringArgumentType;
import com.mojang.brigadier.builder.LiteralArgumentBuilder;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;

/**
 * 客户端命令：{@code /ysmplatform}，并提供等价别名 {@code /model-platform}。
 * 均为 Forge RegisterClientCommandsEvent 注册的本机命令，不发送到服务器。
 */
public final class ClientCommands {
    private ClientCommands() {
    }

    public static void register(CommandDispatcher<CommandSourceStack> dispatcher) {
        dispatcher.register(tree("ysmplatform"));
        dispatcher.register(tree("model-platform"));
    }

    private static LiteralArgumentBuilder<CommandSourceStack> tree(String name) {
        return Commands.literal(name)
                .executes(context -> {
                    ClientSyncService.get().sendHelp();
                    return 1;
                })
                .then(Commands.literal("help").executes(context -> {
                    ClientSyncService.get().sendHelp();
                    return 1;
                }))
                .then(Commands.literal("set-url")
                        .then(Commands.argument("url", StringArgumentType.greedyString())
                                .executes(context -> {
                                    ClientSyncService.get().setPlatformUrl(
                                            StringArgumentType.getString(context, "url"));
                                    return 1;
                                }))
                        .executes(context -> {
                            ClientSyncService.get().sendErrorHint("用法：/" + name + " set-url <平台地址>，例如 https://mc.example.com");
                            return 1;
                        }))
                .then(Commands.literal("login")
                        .executes(context -> {
                            ClientSyncService.get().loginFromClipboard();
                            return 1;
                        })
                        .then(Commands.argument("token", StringArgumentType.greedyString())
                                .executes(context -> {
                                    ClientSyncService.get().loginWithToken(
                                            StringArgumentType.getString(context, "token"));
                                    return 1;
                                })))
                .then(Commands.literal("sync").executes(context -> {
                    ClientSyncService.get().manualSync();
                    return 1;
                }))
                .then(Commands.literal("status").executes(context -> {
                    ClientSyncService.get().showStatus();
                    return 1;
                }))
                .then(Commands.literal("browser").executes(context -> {
                    ClientSyncService.get().openBrowser();
                    return 1;
                }))
                .then(Commands.literal("logout").executes(context -> {
                    ClientSyncService.get().logout();
                    return 1;
                }));
    }
}
