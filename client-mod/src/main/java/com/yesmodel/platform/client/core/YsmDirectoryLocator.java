package com.yesmodel.platform.client.core;

import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.Optional;
import java.util.function.Predicate;

/**
 * 运行时探测 YSM（Yes Steve Model）的模型目录，并给出平台管理的逐玩家隔离目录。
 *
 * <p>两种真实存在的 YSM 目录布局（依据官方 Wiki 与官方仓库 dev/1.20 快照说明，2026-12 核对）：</p>
 * <ul>
 *   <li>YSM 2.x（modId {@code yes_steve_model}）：{@code <gameDir>/config/yes_steve_model/custom/}
 *       自 2.2.1 起会递归扫描子目录（最多 16 层），因此平台子目录内下载的 .ysm 可被 YSM 识别；</li>
 *   <li>YSM 3.x 快照（modId {@code ysm}）：当前实例目录 {@code <gameDir>/ysm/model/}
 *       （旧版 custom/auth 目录已废弃且不再扫描）。</li>
 * </ul>
 *
 * <p>平台只写入 {@code <探测到的模型目录>/ysm-platform/<玩家UUID>/}，并在其中做下载、校验与替换；
 * 不读写 YSM 的任何配置或协议，也不触碰该目录之外的玩家自有文件。</p>
 */
public final class YsmDirectoryLocator {
    public static final String LEGACY_MOD_ID = "yes_steve_model";
    public static final String MODERN_MOD_ID = "ysm";

    public enum Layout {
        /** 配置里显式覆盖的目录。 */
        OVERRIDE,
        /** YSM 2.x：config/yes_steve_model/custom。 */
        LEGACY_CUSTOM,
        /** YSM 3.x 快照：ysm/model（当前实例目录）。 */
        MODERN_INSTANCE
    }

    /** 探测结果：YSM 模型根目录 + 该玩家专属的平台管理目录。 */
    public record YsmTarget(Path modelRoot, Path managedRoot, Layout layout, String playerUuid) {
    }

    private YsmDirectoryLocator() {
    }

    /**
     * @param gameDir    Minecraft 游戏目录（{@code Minecraft.getInstance().gameDirectory}）
     * @param override  配置的覆盖目录（空 / null 表示自动探测）；相对路径相对 gameDir 解析
     * @param modLoaded 模组是否已加载的判定（生产为 {@code ModList.get()::isLoaded}，测试可注入）
     */
    public static Optional<YsmTarget> locate(Path gameDir, String override, String normalizedPlayerUuid,
                                             Predicate<String> modLoaded) {
        if (gameDir == null || normalizedPlayerUuid == null || !Uuids.isCanonical(normalizedPlayerUuid)) {
            return Optional.empty();
        }
        Path base = gameDir.toAbsolutePath().normalize();
        if (override != null && !override.isBlank()) {
            Path configured;
            try {
                configured = Paths.get(override.trim());
            } catch (RuntimeException e) {
                return Optional.empty();
            }
            Path resolved = (configured.isAbsolute() ? configured : base.resolve(configured)).normalize();
            if (!Files.isDirectory(resolved)) {
                return Optional.empty();
            }
            return Optional.of(target(resolved, Layout.OVERRIDE, normalizedPlayerUuid));
        }

        Path modernRoot = base.resolve(MODERN_MOD_ID).resolve("model");
        Path legacyRoot = base.resolve("config").resolve(LEGACY_MOD_ID);
        Path legacyCustom = legacyRoot.resolve("custom");

        boolean modernLoaded = modLoaded.test(MODERN_MOD_ID);
        boolean legacyLoaded = modLoaded.test(LEGACY_MOD_ID);
        if (modernLoaded && !legacyLoaded) {
            return Optional.of(target(modernRoot, Layout.MODERN_INSTANCE, normalizedPlayerUuid));
        }
        if (legacyLoaded && !modernLoaded) {
            return Optional.of(target(legacyCustom, Layout.LEGACY_CUSTOM, normalizedPlayerUuid));
        }

        // 未加载或无法判断时的目录存在性启发：优先新版实例目录，再退回旧版目录。
        if (Files.isDirectory(modernRoot)) {
            return Optional.of(target(modernRoot, Layout.MODERN_INSTANCE, normalizedPlayerUuid));
        }
        if (Files.isDirectory(legacyRoot)) {
            return Optional.of(target(legacyCustom, Layout.LEGACY_CUSTOM, normalizedPlayerUuid));
        }
        return Optional.empty();
    }

    private static YsmTarget target(Path modelRoot, Layout layout, String playerUuid) {
        Path managed = modelRoot.resolve(SafeFiles.MANAGED_NAMESPACE).resolve(playerUuid).normalize();
        return new YsmTarget(modelRoot, managed, layout, playerUuid);
    }
}
