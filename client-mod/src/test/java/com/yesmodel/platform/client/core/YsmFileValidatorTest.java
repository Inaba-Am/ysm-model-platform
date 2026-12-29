package com.yesmodel.platform.client.core;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

class YsmFileValidatorTest {
    @TempDir
    Path tempDir;

    private boolean valid(byte[] data) throws IOException {
        Path file = TestYsmFiles.write(tempDir, "sample.ysm", data);
        return YsmFileValidator.isValid(file);
    }

    @Test
    void acceptsYsgpV1AndV2AtOrAbove24Bytes() throws IOException {
        assertTrue(valid(TestYsmFiles.v12(1, 24, 1)));
        assertTrue(valid(TestYsmFiles.v12(2, 24, 2)));
        assertTrue(valid(TestYsmFiles.v12(1, 4096, 3)));
    }

    @Test
    void acceptsYsgpV3WithBomTextHeaderLittleEndianCryptoAndTail() throws IOException {
        assertTrue(valid(TestYsmFiles.v3(64, true)));
        assertTrue(valid(TestYsmFiles.v3(512, true)));
    }

    @Test
    void rejectsZipAndTextDisguisedAsYsm() throws IOException {
        assertFalse(valid(new byte[] {'P', 'K', 3, 4, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0}));
        assertFalse(valid("this is just a text file pretending to be a model, long enough to pass size checks"
                .getBytes(StandardCharsets.UTF_8)));
    }

    @Test
    void rejectsWrongOrTruncatedVersions() throws IOException {
        assertFalse(valid(TestYsmFiles.v12(3, 64, 4)));
        assertFalse(valid(TestYsmFiles.v12(0, 64, 5)));
        assertFalse(valid(Arrays.copyOf(TestYsmFiles.v12(1, 64, 6), 23)));
        assertFalse(valid(new byte[] {'Y', 'S', 'G', 'P', 0, 0, 0, 1}));
    }

    @Test
    void rejectsV3WithoutTailOrWithWrongCryptoVersion() throws IOException {
        assertFalse(valid(TestYsmFiles.v3(63, true)));
        assertFalse(valid(TestYsmFiles.v3(128, false)));
        // 缺 <format> 的 v3 文本头
        byte[] missingFormat = ("\uFEFFYSGP<crypto>3</crypto>\0").getBytes(StandardCharsets.UTF_8);
        byte[] data = Arrays.copyOf(missingFormat, missingFormat.length + 100);
        data[missingFormat.length] = 3;
        assertFalse(valid(data));
    }

    @Test
    void rejectsMissingFile() {
        assertFalse(YsmFileValidator.isValid(tempDir.resolve("nope.ysm")));
    }
}
