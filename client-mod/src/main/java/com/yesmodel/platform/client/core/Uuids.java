package com.yesmodel.platform.client.core;

import java.util.Locale;
import java.util.regex.Pattern;

/** Minecraft UUID 规范化（32 位无连字符 / 大写均可 → 标准小写 36 位带连字符）。 */
public final class Uuids {
    private static final Pattern CANONICAL = Pattern.compile(
            "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}");

    private Uuids() {
    }

    public static boolean isCanonical(String value) {
        return value != null && CANONICAL.matcher(value).matches();
    }

    public static String normalize(String raw) {
        if (raw == null) {
            return null;
        }
        String trimmed = raw.trim().toLowerCase(Locale.ROOT);
        String bare = trimmed.replace("-", "");
        if (bare.length() != 32) {
            return null;
        }
        for (int i = 0; i < bare.length(); i++) {
            char c = bare.charAt(i);
            if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'))) {
                return null;
            }
        }
        String canonical = bare.substring(0, 8) + "-" + bare.substring(8, 12) + "-" + bare.substring(12, 16)
                + "-" + bare.substring(16, 20) + "-" + bare.substring(20);
        return CANONICAL.matcher(canonical).matches() ? canonical : null;
    }
}
