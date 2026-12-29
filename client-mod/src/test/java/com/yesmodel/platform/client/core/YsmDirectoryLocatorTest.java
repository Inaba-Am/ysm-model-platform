package com.yesmodel.platform.client.core;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Optional;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

class YsmDirectoryLocatorTest {
    private static final String UUID = "11111111-1111-4111-8111-111111111111";
    @TempDir
    Path gameDir;

    @Test
    void legacyYsm2UsesConfigCustomAndPerUuidManagedDirectory() throws IOException {
        Files.createDirectories(gameDir.resolve("config/yes_steve_model/custom"));
        Optional<YsmDirectoryLocator.YsmTarget> target = YsmDirectoryLocator.locate(
                gameDir, "", UUID, "yes_steve_model"::equals);
        assertTrue(target.isPresent());
        assertEquals(YsmDirectoryLocator.Layout.LEGACY_CUSTOM, target.get().layout());
        assertEquals(gameDir.resolve("config/yes_steve_model/custom").toAbsolutePath().normalize(),
                target.get().modelRoot());
        assertEquals(target.get().modelRoot().resolve("ysm-platform").resolve(UUID), target.get().managedRoot());
    }

    @Test
    void modernYsm3UsesInstanceYsmModelDirectory() throws IOException {
        Files.createDirectories(gameDir.resolve("ysm/model"));
        Optional<YsmDirectoryLocator.YsmTarget> target = YsmDirectoryLocator.locate(
                gameDir, "", UUID, "ysm"::equals);
        assertTrue(target.isPresent());
        assertEquals(YsmDirectoryLocator.Layout.MODERN_INSTANCE, target.get().layout());
        assertEquals(gameDir.resolve("ysm/model").toAbsolutePath().normalize(), target.get().modelRoot());
        assertEquals(target.get().modelRoot().resolve("ysm-platform").resolve(UUID), target.get().managedRoot());
    }

    @Test
    void noYsmInstalledAndNoDirectoryReturnsEmpty() {
        assertTrue(YsmDirectoryLocator.locate(gameDir, "", UUID, id -> false).isEmpty());
    }

    @Test
    void fallsBackToExistingDirectoriesWhenModListIsUnknown() throws IOException {
        Files.createDirectories(gameDir.resolve("config/yes_steve_model"));
        var legacy = YsmDirectoryLocator.locate(gameDir, "", UUID, id -> false);
        assertTrue(legacy.isPresent());
        assertEquals(YsmDirectoryLocator.Layout.LEGACY_CUSTOM, legacy.get().layout());

        Files.createDirectories(gameDir.resolve("ysm/model"));
        var modern = YsmDirectoryLocator.locate(gameDir, "", UUID, id -> false);
        assertTrue(modern.isPresent());
        assertEquals(YsmDirectoryLocator.Layout.MODERN_INSTANCE, modern.get().layout());
    }

    @Test
    void overrideWinsWhenDirectoryExistsAndMustExist() throws IOException {
        Path custom = gameDir.resolve("my/custom-models");
        Files.createDirectories(custom);
        var target = YsmDirectoryLocator.locate(gameDir, "my/custom-models", UUID, id -> false);
        assertTrue(target.isPresent());
        assertEquals(YsmDirectoryLocator.Layout.OVERRIDE, target.get().layout());
        assertEquals(custom.toAbsolutePath().normalize(), target.get().modelRoot());
        assertEquals(custom.toAbsolutePath().normalize().resolve("ysm-platform").resolve(UUID),
                target.get().managedRoot());

        // 覆盖目录不存在时不静默回退到其它目录
        assertFalse(YsmDirectoryLocator.locate(gameDir, "does/not/exist", UUID, "yes_steve_model"::equals).isPresent());
    }

    @Test
    void rejectsInvalidUuid() {
        assertTrue(YsmDirectoryLocator.locate(gameDir, "", "not-a-uuid", id -> true).isEmpty());
        assertTrue(YsmDirectoryLocator.locate(null, "", UUID, id -> true).isEmpty());
    }
}
