package com.yesmodel.platform.server.core;

import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Platform-side structural pre-check for .ysm artifacts; does not decrypt or execute model content.
 * Mirrors the backend upload header rules: YSGP v1/v2 magic or BOM + YSGP v3 text header.
 */
public final class YsmFileValidator {
    private static final int HEADER_SCAN_BYTES = 256 * 1024;
    private static final Pattern CRYPTO = Pattern.compile("<crypto>\\s*(\\d+)");
    private static final Pattern FORMAT = Pattern.compile("<format>\\s*(\\d+)");

    private YsmFileValidator() {}

    public static boolean isValidYsmFile(Path path) {
        try {
            long size = Files.size(path);
            if (size < 24) {
                return false;
            }
            byte[] prefix;
            try (InputStream input = Files.newInputStream(path)) {
                prefix = input.readNBytes(HEADER_SCAN_BYTES);
            }
            return isValidPrefix(prefix, size);
        } catch (IOException ex) {
            return false;
        }
    }

    static boolean isValidPrefix(byte[] prefix, long size) {
        if (size < 24 || prefix.length < 8) {
            return false;
        }
        if (prefix[0] == 'Y' && prefix[1] == 'S' && prefix[2] == 'G' && prefix[3] == 'P') {
            int version = ((prefix[4] & 0xff) << 24)
                    | ((prefix[5] & 0xff) << 16)
                    | ((prefix[6] & 0xff) << 8)
                    | (prefix[7] & 0xff);
            return version == 1 || version == 2;
        }
        if (prefix.length >= 7
                && (prefix[0] & 0xff) == 0xef
                && (prefix[1] & 0xff) == 0xbb
                && (prefix[2] & 0xff) == 0xbf
                && prefix[3] == 'Y'
                && prefix[4] == 'S'
                && prefix[5] == 'G'
                && prefix[6] == 'P') {
            int nul = -1;
            for (int i = 3; i < prefix.length; i++) {
                if (prefix[i] == 0) {
                    nul = i;
                    break;
                }
            }
            if (nul < 0 || prefix.length < nul + 5) {
                return false;
            }
            String header = new String(prefix, 3, nul - 3, StandardCharsets.UTF_8);
            Matcher crypto = CRYPTO.matcher(header);
            Matcher format = FORMAT.matcher(header);
            if (!crypto.find() || !format.find()) {
                return false;
            }
            try {
                if (Integer.parseInt(crypto.group(1)) != 3 || Integer.parseInt(format.group(1)) <= 0) {
                    return false;
                }
            } catch (NumberFormatException ex) {
                return false;
            }
            int cryptoVersion = (prefix[nul + 1] & 0xff)
                    | ((prefix[nul + 2] & 0xff) << 8)
                    | ((prefix[nul + 3] & 0xff) << 16)
                    | ((prefix[nul + 4] & 0xff) << 24);
            return cryptoVersion == 3 && size >= nul + 1 + 4 + 64;
        }
        return false;
    }
}
