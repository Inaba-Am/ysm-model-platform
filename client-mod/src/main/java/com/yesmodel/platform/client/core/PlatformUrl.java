package com.yesmodel.platform.client.core;

import java.net.URI;
import java.net.URISyntaxException;
import java.util.Locale;

/**
 * 客户端平台地址校验与拼接。
 *
 * <p>阶段二硬性要求：平台地址完全可配置，代码里不内建任何本机回环地址默认值。
 * 默认配置为空字符串，由使用者在 {@code config/ysm_platform_client-client.toml} 里填写。</p>
 */
public final class PlatformUrl {
    private PlatformUrl() {
    }

    /**
     * 规范化并校验平台根地址：只接受绝对 http/https URL，不接受 query / fragment / userinfo。
     *
     * @throws IllegalArgumentException 地址为空或不合法
     */
    public static String normalizeBaseUrl(String raw) {
        if (raw == null) {
            throw new IllegalArgumentException("平台地址未配置");
        }
        String value = raw.trim();
        if (value.isEmpty()) {
            throw new IllegalArgumentException("平台地址未配置");
        }
        while (value.endsWith("/")) {
            value = value.substring(0, value.length() - 1);
        }
        URI uri;
        try {
            uri = new URI(value);
        } catch (URISyntaxException e) {
            throw new IllegalArgumentException("平台地址不是合法的 URL");
        }
        String scheme = uri.getScheme() == null ? "" : uri.getScheme().toLowerCase(Locale.ROOT);
        if (!scheme.equals("http") && !scheme.equals("https")) {
            throw new IllegalArgumentException("平台地址必须以 http:// 或 https:// 开头");
        }
        if (uri.isOpaque() || uri.getHost() == null || uri.getHost().isBlank()) {
            throw new IllegalArgumentException("平台地址缺少主机名");
        }
        if (uri.getRawQuery() != null || uri.getRawFragment() != null || uri.getRawUserInfo() != null) {
            throw new IllegalArgumentException("平台地址不能包含查询参数、锚点或用户信息");
        }
        return value;
    }

    /** 把以 `/` 开头的 API 路径拼接到已规范化的平台根地址上。 */
    public static URI resolve(String baseUrl, String absolutePath) {
        if (absolutePath == null || !absolutePath.startsWith("/")) {
            throw new IllegalArgumentException("API 路径必须以 / 开头");
        }
        return URI.create(normalizeBaseUrl(baseUrl) + absolutePath);
    }

    /** 判断两个 URI 是否同源（scheme + host + 有效端口）。 */
    public static boolean sameOrigin(URI a, URI b) {
        if (a == null || b == null || a.getScheme() == null || b.getScheme() == null) {
            return false;
        }
        if (!a.getScheme().equalsIgnoreCase(b.getScheme())) {
            return false;
        }
        String hostA = a.getHost();
        String hostB = b.getHost();
        if (hostA == null || hostB == null || !hostA.equalsIgnoreCase(hostB)) {
            return false;
        }
        return effectivePort(a) == effectivePort(b);
    }

    private static int effectivePort(URI uri) {
        if (uri.getPort() >= 0) {
            return uri.getPort();
        }
        return "https".equalsIgnoreCase(uri.getScheme()) ? 443 : 80;
    }
}
