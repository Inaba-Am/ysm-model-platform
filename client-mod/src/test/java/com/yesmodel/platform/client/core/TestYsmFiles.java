package com.yesmodel.platform.client.core;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;

/** 测试用 YSM（YSGP）样本生成器。 */
public final class TestYsmFiles {
    private TestYsmFiles() {
    }

    /** YSGP v1 / v2：'YSGP' + 4 字节大端 crypto 版本 + 填充，至少 24 字节。 */
    public static byte[] v12(int version, int totalSize, int seed) {
        if (totalSize < 24) {
            throw new IllegalArgumentException("totalSize must be >= 24");
        }
        byte[] data = new byte[totalSize];
        data[0] = 'Y';
        data[1] = 'S';
        data[2] = 'G';
        data[3] = 'P';
        data[4] = (byte) ((version >>> 24) & 0xFF);
        data[5] = (byte) ((version >>> 16) & 0xFF);
        data[6] = (byte) ((version >>> 8) & 0xFF);
        data[7] = (byte) (version & 0xFF);
        for (int i = 12; i < totalSize; i++) {
            data[i] = (byte) ((seed * 31 + i * 17) & 0xFF);
        }
        return data;
    }

    public static byte[] valid(int totalSize, int seed) {
        return v12(1, totalSize, seed);
    }

    public static byte[] v3(int tailSize, boolean correctCryptoVersion) {
        String header = "YSGP<format>1</format><crypto>3</crypto>";
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        out.writeBytes(new byte[] {(byte) 0xEF, (byte) 0xBB, (byte) 0xBF});
        out.writeBytes(header.getBytes(StandardCharsets.UTF_8));
        out.write(0);
        int cryptoVersion = correctCryptoVersion ? 3 : 4;
        out.write(cryptoVersion & 0xFF);
        out.write((cryptoVersion >>> 8) & 0xFF);
        out.write((cryptoVersion >>> 16) & 0xFF);
        out.write((cryptoVersion >>> 24) & 0xFF);
        for (int i = 0; i < tailSize; i++) {
            out.write((i * 13 + 7) & 0xFF);
        }
        return out.toByteArray();
    }

    public static Path write(Path dir, String fileName, byte[] data) throws IOException {
        Files.createDirectories(dir);
        Path file = dir.resolve(fileName);
        Files.write(file, data);
        return file;
    }

    public static byte[] corruptSameSize(byte[] data, int delta) {
        byte[] copy = Arrays.copyOf(data, data.length);
        copy[copy.length - 1] = (byte) (copy[copy.length - 1] ^ (delta == 0 ? 1 : delta));
        return copy;
    }
}
