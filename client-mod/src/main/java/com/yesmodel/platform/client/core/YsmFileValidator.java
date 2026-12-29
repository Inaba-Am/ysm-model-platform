package com.yesmodel.platform.client.core;

import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * 客户端侧的 YSM（YSGP）文件头预检，规则与后端 {@code services/storage.py::is_valid_ysm_file} 保持一致。
 *
 * <p>只做结构预检：不解密、不执行、不反序列化模型内容。目的是拒绝仅改扩展名的伪装文件 /
 * 被截断的文件 / 版本不符的文件。真正渲染风险仍在 YSM 客户端自身。</p>
 */
public final class YsmFileValidator {
    /** 与后端一致的 v3 文本头扫描上限（256 KiB）。 */
    public static final int V3_HEADER_SCAN_BYTES = 256 * 1024;
    private static final Pattern CRYPTO_PATTERN = Pattern.compile("<crypto>\\s*(\\d+)");
    private static final Pattern FORMAT_PATTERN = Pattern.compile("<format>\\s*(\\d+)");

    private YsmFileValidator() {
    }

    /**
     * 校验一个 .ysm 文件：
     * <ul>
     *   <li>YSGP v1 / v2：偏移 0 是 ASCII {@code YSGP} + 4 字节大端 crypto 版本（1 或 2），且文件至少 24 字节；</li>
     *   <li>YSGP v3：UTF-8 BOM + {@code YSGP} 文本头（必须包含可解析的 {@code <format>N}（N>0）与
     *       {@code <crypto>3}），NUL 之后 4 字节小端 crypto 版本必须为 3，且文件还需有 64 字节尾部区域。</li>
     * </ul>
     */
    public static boolean isValid(Path path) {
        long size;
        byte[] prefix;
        try {
            size = Files.size(path);
            if (size < 24) {
                return false;
            }
            prefix = readPrefix(path, V3_HEADER_SCAN_BYTES);
        } catch (IOException e) {
            return false;
        }
        if (prefix.length < 8) {
            return false;
        }
        if (startsWith(prefix, new byte[] {'Y', 'S', 'G', 'P'})) {
            long version = ((long) (prefix[4] & 0xFF) << 24)
                    | ((long) (prefix[5] & 0xFF) << 16)
                    | ((long) (prefix[6] & 0xFF) << 8)
                    | (prefix[7] & 0xFFL);
            return version == 1L || version == 2L;
        }
        if (startsWith(prefix, new byte[] {(byte) 0xEF, (byte) 0xBB, (byte) 0xBF, 'Y', 'S', 'G', 'P'})) {
            int nul = indexOfNul(prefix, 3);
            if (nul < 0 || !looksLikeV3(prefix, nul)) {
                return false;
            }
            // 文本头 + NUL + 4 字节 crypto 版本 + 至少 64 字节尾部（key/iv/hash）
            return size >= (long) nul + 1 + 4 + 64;
        }
        return false;
    }

    private static boolean looksLikeV3(byte[] prefix, int nul) {
        String headerText;
        try {
            headerText = new String(prefix, 3, nul - 3, StandardCharsets.UTF_8);
        } catch (RuntimeException e) {
            return false;
        }
        Matcher crypto = CRYPTO_PATTERN.matcher(headerText);
        Matcher format = FORMAT_PATTERN.matcher(headerText);
        if (!crypto.find() || !format.find()) {
            return false;
        }
        long cryptoVersionText;
        long formatVersion;
        try {
            cryptoVersionText = Long.parseLong(crypto.group(1));
            formatVersion = Long.parseLong(format.group(1));
        } catch (NumberFormatException e) {
            return false;
        }
        if (cryptoVersionText != 3L || formatVersion <= 0L) {
            return false;
        }
        if (prefix.length < nul + 5) {
            return false;
        }
        long cryptoVersion = (prefix[nul + 1] & 0xFFL)
                | ((prefix[nul + 2] & 0xFFL) << 8)
                | ((prefix[nul + 3] & 0xFFL) << 16)
                | ((prefix[nul + 4] & 0xFFL) << 24);
        return cryptoVersion == 3L;
    }

    private static byte[] readPrefix(Path path, int limit) throws IOException {
        try (InputStream in = Files.newInputStream(path)) {
            return in.readNBytes(limit);
        }
    }

    private static boolean startsWith(byte[] data, byte[] magic) {
        if (data.length < magic.length) {
            return false;
        }
        for (int i = 0; i < magic.length; i++) {
            if (data[i] != magic[i]) {
                return false;
            }
        }
        return true;
    }

    private static int indexOfNul(byte[] data, int from) {
        for (int i = Math.max(0, from); i < data.length; i++) {
            if (data[i] == 0) {
                return i;
            }
        }
        return -1;
    }
}
