package com.yesmodel.platform.server;

import com.mojang.brigadier.CommandDispatcher;
import com.mojang.brigadier.arguments.StringArgumentType;
import com.mojang.brigadier.builder.LiteralArgumentBuilder;
import com.yesmodel.platform.server.core.AdminCommandHandler;
import com.yesmodel.platform.server.core.CommandResponder;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.network.chat.Component;

/** Thin Brigadier adapter for /ysmplatform; all permission/message logic lives in AdminCommandHandler. */
public final class BrigadierCommands {
    private BrigadierCommands() {}

    public static void register(CommandDispatcher<CommandSourceStack> dispatcher, AdminCommandHandler handler) {
        LiteralArgumentBuilder<CommandSourceStack> root = Commands.literal("ysmplatform")
                .requires(source -> source.hasPermission(AdminCommandHandler.REQUIRED_PERMISSION_LEVEL));
        root.then(Commands.literal("lookup")
                .then(Commands.argument("player", StringArgumentType.word())
                        .executes(context -> {
                            handler.lookup(
                                    new SourceResponder(context.getSource()),
                                    StringArgumentType.getString(context, "player"));
                            return 1;
                        })));
        root.then(Commands.literal("status").executes(context -> {
            handler.status(new SourceResponder(context.getSource()));
            return 1;
        }));
        root.then(Commands.literal("sync")
                .then(Commands.argument("player", StringArgumentType.word())
                        .executes(context -> {
                            handler.sync(
                                    new SourceResponder(context.getSource()),
                                    StringArgumentType.getString(context, "player"));
                            return 1;
                        })));
        root.then(Commands.literal("rescan").executes(context -> {
            handler.rescan(new SourceResponder(context.getSource()));
            return 1;
        }));
        root.then(Commands.literal("cleanup")
                .then(Commands.literal("status").executes(context -> {
                    handler.cleanupStatus(new SourceResponder(context.getSource()));
                    return 1;
                }))
                .then(Commands.literal("run").executes(context -> {
                    handler.cleanupRun(new SourceResponder(context.getSource()));
                    return 1;
                }))
                .then(Commands.literal("cancel")
                        .then(Commands.argument("model", StringArgumentType.greedyString())
                                .executes(context -> {
                                    handler.cleanupCancel(
                                            new SourceResponder(context.getSource()),
                                            StringArgumentType.getString(context, "model"));
                                    return 1;
                                }))));
        root.then(Commands.literal("reload").executes(context -> {
            handler.reload(new SourceResponder(context.getSource()));
            return 1;
        }));
        dispatcher.register(root);
    }

    private static final class SourceResponder implements CommandResponder {
        private final CommandSourceStack source;

        private SourceResponder(CommandSourceStack source) {
            this.source = source;
        }

        @Override
        public boolean hasPermission(int level) {
            return source.hasPermission(level);
        }

        @Override
        public void reply(String message) {
            source.sendSuccess(() -> Component.literal(message), false);
        }
    }
}
