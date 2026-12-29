package com.yesmodel.platform.client.core;

/**
 * 客户端登录会话：独立客户端令牌 + 其绑定的已验证正版账号 + 平台地址。
 *
 * <p>按当前游戏玩家正版 UUID 分文件保存（{@code ysm-platform/sessions/<uuid>.json}）；
 * {@code baseUrl} 与会话绑定：平台地址被修改后旧令牌不会被发往新地址，必须重新登录绑定。
 * 会话中只保存令牌明文（模组访问平台必需）与令牌摘要（id / label / prefix，仅用于展示），
 * 任何提示、日志都不会回显完整令牌。</p>
 */
public record Session(String baseUrl, String token, AccountInfo account, long tokenId, String tokenLabel,
                      String tokenPrefix, long savedAt) {
    public boolean matchesBaseUrl(String normalizedBaseUrl) {
        return baseUrl != null && baseUrl.equals(normalizedBaseUrl);
    }
}
