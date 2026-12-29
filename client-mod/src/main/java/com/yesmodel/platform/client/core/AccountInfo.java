package com.yesmodel.platform.client.core;

/** 从 {@code GET /api/client/me} 响应的 {@code user} 里抽取的客户端所需账号信息。 */
public record AccountInfo(long id, String username, String displayName, String minecraftUuid, String minecraftName,
                          boolean minecraftVerified, String role) {
    public String displayNameOrUsername() {
        if (displayName != null && !displayName.isBlank()) {
            return displayName;
        }
        if (minecraftName != null && !minecraftName.isBlank()) {
            return minecraftName;
        }
        return username == null ? ("#" + id) : username;
    }
}
