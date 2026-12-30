package com.yesmodel.platform.server.core;

/** Backend model names are untrusted display text: strip control characters and formatting codes before showing them. */
public final class TextSanitizer {
    private TextSanitizer() {}

    public static String clean(String input, int maxCodePoints) {
        if (input == null || input.isEmpty()) {
            return "";
        }
        StringBuilder out = new StringBuilder();
        int count = 0;
        for (int i = 0; i < input.length() && count < maxCodePoints; ) {
            int cp = input.codePointAt(i);
            i += Character.charCount(cp);
            if (cp == '\u00a7') {
                continue;
            }
            if (Character.isISOControl(cp)) {
                if (cp == '\n' || cp == '\r' || cp == '\t') {
                    if (out.length() > 0 && out.charAt(out.length() - 1) != ' ') {
                        out.append(' ');
                        count++;
                    }
                }
                continue;
            }
            out.appendCodePoint(cp);
            count++;
        }
        String result = out.toString().trim();
        if (count >= maxCodePoints && input.codePointCount(0, input.length()) > maxCodePoints) {
            return result + "…";
        }
        return result;
    }
}
