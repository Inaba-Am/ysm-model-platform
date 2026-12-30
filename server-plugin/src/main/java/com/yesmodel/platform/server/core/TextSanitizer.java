package com.yesmodel.platform.server.core;

/** 后端返回的模型名 / 版本属于不可信文本：展示到聊天栏或控制台前去掉控制字符与 § 格式符。 */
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
