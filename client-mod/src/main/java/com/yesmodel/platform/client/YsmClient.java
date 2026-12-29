package com.yesmodel.platform.client;

import com.yesmodel.platform.client.config.ClientConfig;
import net.minecraftforge.fml.IExtensionPoint;
import net.minecraftforge.fml.ModLoadingContext;
import net.minecraftforge.fml.common.Mod;
import net.minecraftforge.fml.config.ModConfig;

/**
 * YES 模型授权平台 · Forge 1.20.1 客户端基础模组（阶段二）。
 *
 * <p>只做客户端：登录 / 令牌、进入世界按已验证 UUID 冷却同步、拉取 /api/models/mine、
 * 动态探测 YSM 模型目录、逐玩家隔离目录、下载进度、临时下载校验通过后再替换、本地只留当前生效版本、
 * 完成后提示“模型已下载，可自行切换”。不做广播、不碰 YSM 协议、不创建服务端插件。</p>
 */
@Mod(YsmClient.MODID)
public class YsmClient {
    public static final String MODID = "ysm_platform_client";

    public YsmClient() {
        ModLoadingContext.get().registerConfig(ModConfig.Type.CLIENT, ClientConfig.SPEC);
        // 仅客户端模组：不要求服务端安装，也不与服务器校验版本。
        ModLoadingContext.get().registerExtensionPoint(IExtensionPoint.DisplayTest.class,
                () -> new IExtensionPoint.DisplayTest(() -> IExtensionPoint.DisplayTest.IGNORESERVERONLY,
                        (remoteVersion, isServer) -> true));
    }
}
