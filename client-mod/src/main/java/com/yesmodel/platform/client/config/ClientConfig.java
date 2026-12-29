package com.yesmodel.platform.client.config;

import net.minecraftforge.common.ForgeConfigSpec;

/**
 * 客户端配置（{@code config/ysm_platform_client-client.toml}）。
 *
 * <p>平台地址没有默认值，也不内建任何本机回环地址：必须由使用者显式填写，
 * 例如 {@code https://mc.example.com}（生产建议 HTTPS）；本地联调时按实际服务地址填写。</p>
 */
public final class ClientConfig {
    private static final ForgeConfigSpec.Builder BUILDER = new ForgeConfigSpec.Builder();

    public static final ForgeConfigSpec.ConfigValue<String> PLATFORM_BASE_URL = BUILDER
            .comment("平台根地址（必填，无默认值，不写死任何本机地址）。例如生产 https://mc.example.com；本地联调时按实际服务地址填写。",
                    "只接受 http/https 绝对地址，不能带查询参数或锚点；修改地址后需要重新 /ysmplatform login。")
            .define("platformBaseUrl", "");

    public static final ForgeConfigSpec.IntValue SYNC_COOLDOWN_SECONDS = BUILDER
            .comment("进入世界自动同步的冷却时间（秒），按已登录令牌的已验证 Minecraft UUID 分别计时；0 表示每次进入世界都尝试。",
                    "手动 /ysmplatform sync 不受冷却限制。")
            .defineInRange("syncCooldownSeconds", 300, 0, 86400);

    public static final ForgeConfigSpec.IntValue REQUEST_TIMEOUT_SECONDS = BUILDER
            .comment("连接平台 / 读取下载响应头的超时时间（秒）。")
            .defineInRange("requestTimeoutSeconds", 30, 5, 300);

    public static final ForgeConfigSpec.LongValue MAX_DOWNLOAD_BYTES = BUILDER
            .comment("单个模型允许下载的最大字节数（硬上限，防止异常外链耗尽磁盘）。默认 256 MiB。")
            .defineInRange("maxDownloadBytes", 256L * 1024L * 1024L, 1024L, 2L * 1024L * 1024L * 1024L);

    public static final ForgeConfigSpec.ConfigValue<String> YSM_MODEL_DIRECTORY_OVERRIDE = BUILDER
            .comment("YSM 模型目录覆盖（留空 = 自动探测）。应填写 YSM 扫描模型的根目录：",
                    "YSM 2.x 通常是 <游戏目录>/config/yes_steve_model/custom；YSM 3.x 快照通常是 <游戏目录>/ysm/model。",
                    "相对路径相对游戏目录解析；目录必须已存在。平台只会写入其下的 ysm-platform/<玩家UUID>/ 子目录。")
            .define("ysmModelDirectoryOverride", "");

    public static final ForgeConfigSpec SPEC = BUILDER.build();

    private ClientConfig() {
    }

    public static String platformBaseUrl() {
        String value = PLATFORM_BASE_URL.get();
        return value == null ? "" : value.trim();
    }

    /** 运行时保存平台地址（/ysmplatform set-url）：写入 config/ysm_platform_client-client.toml。 */
    public static void setPlatformBaseUrl(String normalizedBaseUrl) {
        PLATFORM_BASE_URL.set(normalizedBaseUrl);
        PLATFORM_BASE_URL.save();
    }

    public static int syncCooldownSeconds() {
        return SYNC_COOLDOWN_SECONDS.get();
    }

    public static int requestTimeoutSeconds() {
        return REQUEST_TIMEOUT_SECONDS.get();
    }

    public static long maxDownloadBytes() {
        return MAX_DOWNLOAD_BYTES.get();
    }

    public static String ysmModelDirectoryOverride() {
        String value = YSM_MODEL_DIRECTORY_OVERRIDE.get();
        return value == null ? "" : value.trim();
    }
}
