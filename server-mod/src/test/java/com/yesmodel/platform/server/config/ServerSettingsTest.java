package com.yesmodel.platform.server.config;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

class ServerSettingsTest {
    private static final String SECRET = "ysm_server_config_secret_0123456789";

    @TempDir
    Path tempDir;

    private Path configPath() {
        return tempDir.resolve("config").resolve("ysm_platform_server.toml");
    }

    @Test
    void createsDefaultTomlWithCommentedSafeDefaults() throws Exception {
        Path path = configPath();
        SettingsStore store = new SettingsStore(path);
        ServerSettings settings = store.loadOrCreate();
        assertTrue(Files.isRegularFile(path));
        String text = Files.readString(path, StandardCharsets.UTF_8);
        for (String key : new String[] {
            "api_base_url", "api_key", "lookup_timeout_seconds", "cache_seconds", "failure_cache_seconds",
            "max_concurrent_requests", "max_queued_requests", "notify_ops", "require_online_mode",
            "auto_download_models", "auto_auth_enabled", "auto_reload_enabled", "keep_unreferenced_models",
            "download_timeout_seconds", "max_model_size_mb", "reload_debounce_ms", "reload_timeout_seconds",
            "auto_cleanup_enabled", "cleanup_grace_days", "cleanup_check_interval_hours", "cleanup_on_server_stop"
        }) {
            assertTrue(text.contains(key), key);
        }
        assertTrue(text.contains("#"), "generated file should contain comments");
        assertEquals("", settings.apiBaseUrl());
        assertEquals("", settings.apiKey());
        assertFalse(settings.apiKeyConfigured());
        assertFalse(settings.remoteEnabled());
        assertTrue(settings.remoteDisabledReason().contains("api_base_url"));
        assertEquals(3, settings.lookupTimeoutSeconds());
        assertEquals(300, settings.cacheSeconds());
        assertEquals(15, settings.failureCacheSeconds());
        assertEquals(2, settings.maxConcurrentRequests());
        assertEquals(32, settings.maxQueuedRequests());
        assertTrue(settings.notifyOps());
        assertTrue(settings.requireOnlineMode());
        assertTrue(settings.autoDownloadModels());
        assertTrue(settings.autoAuthEnabled());
        assertTrue(settings.autoReloadEnabled());
        assertFalse(settings.keepUnreferencedModels());
        assertEquals(60, settings.downloadTimeoutSeconds());
        assertEquals(100, settings.maxModelSizeMb());
        assertEquals(100L * 1024L * 1024L, settings.maxModelSizeBytes());
        assertEquals(1000, settings.reloadDebounceMs());
        assertEquals(30, settings.reloadTimeoutSeconds());
        assertTrue(settings.autoCleanupEnabled());
        assertEquals(3.0, settings.cleanupGraceDays());
        assertEquals(3L * 86_400_000L, settings.cleanupGraceMillis());
        assertEquals(6.0, settings.cleanupCheckIntervalHours());
        assertEquals(6L * 3_600_000L, settings.cleanupCheckIntervalMillis());
        assertFalse(settings.cleanupOnServerStop());
        assertTrue(settings.problems().isEmpty());
        assertFalse(settings.toString().contains(SECRET));
        assertTrue(settings.toString().contains("apiKey='***'"));
        // second load is idempotent and keeps the generated file readable
        ServerSettings again = store.reload();
        assertEquals(300, again.cacheSeconds());
        assertEquals(settings.toString(), again.toString());
    }

    @Test
    void loadsCustomValuesAndNeverPrintsApiKey() throws Exception {
        Path path = configPath();
        Files.createDirectories(path.getParent());
        Files.writeString(
                path,
                "api_base_url = \"https://platform.example.com/prefix///\"\n"
                        + "api_key = \"  " + SECRET + "  \"\n"
                        + "lookup_timeout_seconds = 7\n"
                        + "cache_seconds = 0\n"
                        + "failure_cache_seconds = 0\n"
                        + "max_concurrent_requests = 4\n"
                        + "max_queued_requests = 0\n"
                        + "notify_ops = false\n"
                        + "require_online_mode = false\n",
                StandardCharsets.UTF_8);
        ServerSettings settings = new SettingsStore(path).loadOrCreate();
        assertEquals("https://platform.example.com/prefix", settings.apiBaseUrl());
        assertEquals(SECRET, settings.apiKey());
        assertTrue(settings.apiKeyConfigured());
        assertTrue(settings.remoteEnabled());
        assertEquals(7, settings.lookupTimeoutSeconds());
        assertEquals(0, settings.cacheSeconds());
        assertEquals(0, settings.failureCacheSeconds());
        assertEquals(4, settings.maxConcurrentRequests());
        assertEquals(0, settings.maxQueuedRequests());
        assertFalse(settings.notifyOps());
        assertFalse(settings.requireOnlineMode());
        assertTrue(settings.problems().isEmpty());
        assertFalse(settings.toString().contains(SECRET));
        assertTrue(settings.toString().contains("apiKey='***'"));
        String fileText = Files.readString(path, StandardCharsets.UTF_8);
        assertTrue(fileText.contains(SECRET), "key stays in the local config file only");
    }

    @Test
    void invalidApiKeyAndUrlAreRejectedWithoutEchoingValues() throws Exception {
        Path path = configPath();
        Files.createDirectories(path.getParent());
        String badKey = "ysm_bad key with spaces";
        Files.writeString(
                path,
                "api_base_url = \"ftp://platform.example.com\"\napi_key = \"" + badKey + "\"\n",
                StandardCharsets.UTF_8);
        ServerSettings settings = new SettingsStore(path).loadOrCreate();
        assertEquals("", settings.apiBaseUrl());
        assertEquals("", settings.apiKey());
        assertFalse(settings.remoteEnabled());
        assertTrue(settings.problems().stream().anyMatch(p -> p.contains("api_base_url")));
        assertTrue(settings.problems().stream().anyMatch(p -> p.contains("api_key")));
        for (String problem : settings.problems()) {
            assertFalse(problem.contains("ysm_bad"));
            assertFalse(problem.contains("with spaces"));
            assertFalse(problem.contains("ftp://"));
        }
        assertFalse(settings.toString().contains(badKey));

        Files.writeString(path, "api_key = 123456789\n", StandardCharsets.UTF_8);
        ServerSettings numericKey = new SettingsStore(path).loadOrCreate();
        assertEquals("", numericKey.apiKey());
        assertTrue(numericKey.problems().stream().anyMatch(p -> p.contains("api_key")));
        assertFalse(numericKey.problems().toString().contains("123456789"));
    }

    @Test
    void invalidBaseUrlVariantsDisableRemoteLookup() throws Exception {
        Path path = configPath();
        Files.createDirectories(path.getParent());
        for (String url : new String[] {
            "platform.example.com",
            "http://user:pass@platform.example.com",
            "https://platform.example.com/path?x=1",
            "https://platform.example.com/#frag"
        }) {
            Files.writeString(
                    path,
                    "api_base_url = \"" + url + "\"\napi_key = \"" + SECRET + "\"\n",
                    StandardCharsets.UTF_8);
            ServerSettings settings = new SettingsStore(path).loadOrCreate();
            assertEquals("", settings.apiBaseUrl(), url);
            assertFalse(settings.remoteEnabled(), url);
            assertTrue(settings.problems().stream().anyMatch(p -> p.contains("api_base_url")), url);
            assertFalse(settings.problems().toString().contains("pass@"), url);
        }
        Files.writeString(
                path,
                "api_base_url = \"http://127.0.0.1:8000/\"\napi_key = \"" + SECRET + "\"\n",
                StandardCharsets.UTF_8);
        ServerSettings local = new SettingsStore(path).loadOrCreate();
        assertEquals("http://127.0.0.1:8000", local.apiBaseUrl());
        assertTrue(local.remoteEnabled());
    }

    @Test
    void outOfRangeOrWrongTypedValuesFallBackToSafeDefaults() throws Exception {
        Path path = configPath();
        Files.createDirectories(path.getParent());
        Files.writeString(
                path,
                "lookup_timeout_seconds = 0\n"
                        + "cache_seconds = -1\n"
                        + "failure_cache_seconds = 99999\n"
                        + "max_concurrent_requests = \"nope\"\n"
                        + "max_queued_requests = 1.5\n"
                        + "notify_ops = \"maybe\"\n"
                        + "require_online_mode = 1\n",
                StandardCharsets.UTF_8);
        ServerSettings settings = new SettingsStore(path).loadOrCreate();
        assertEquals(3, settings.lookupTimeoutSeconds());
        assertEquals(300, settings.cacheSeconds());
        assertEquals(15, settings.failureCacheSeconds());
        assertEquals(2, settings.maxConcurrentRequests());
        assertEquals(32, settings.maxQueuedRequests());
        assertTrue(settings.notifyOps());
        assertTrue(settings.requireOnlineMode());
        for (String key : new String[] {
            "lookup_timeout_seconds", "cache_seconds", "failure_cache_seconds", "max_concurrent_requests",
            "max_queued_requests", "notify_ops", "require_online_mode"
        }) {
            assertTrue(settings.problems().stream().anyMatch(p -> p.contains(key)), key);
        }
    }

    @Test
    void missingKeysAreAppendedWithoutOverwritingExistingValuesAndReloadPicksChanges() throws Exception {
        Path path = configPath();
        Files.createDirectories(path.getParent());
        Files.writeString(
                path,
                "api_base_url = \"http://127.0.0.1:8123\"\napi_key = \"" + SECRET + "\"\nnotify_ops = false\n",
                StandardCharsets.UTF_8);
        SettingsStore store = new SettingsStore(path);
        ServerSettings first = store.loadOrCreate();
        assertEquals("http://127.0.0.1:8123", first.apiBaseUrl());
        assertEquals(SECRET, first.apiKey());
        assertFalse(first.notifyOps());
        assertEquals(300, first.cacheSeconds());
        String text = Files.readString(path, StandardCharsets.UTF_8);
        assertTrue(text.contains("cache_seconds"));
        assertTrue(text.contains("require_online_mode"));
        assertTrue(text.contains("notify_ops = false"), "existing value preserved");

        Files.writeString(
                path,
                "api_base_url = \"http://127.0.0.1:8123\"\napi_key = \"" + SECRET + "\"\nnotify_ops = true\ncache_seconds = 42\nrequire_online_mode = true\n",
                StandardCharsets.UTF_8);
        ServerSettings reloaded = store.reload();
        assertTrue(reloaded.notifyOps());
        assertEquals(42, reloaded.cacheSeconds());
        assertEquals(SECRET, reloaded.apiKey());
    }

    @Test
    void malformedTomlThrowsGenericExceptionWithoutLeakingApiKey() throws Exception {
        Path path = configPath();
        Files.createDirectories(path.getParent());
        String secret = "ysm_super_secret_unterminated";
        Files.writeString(path, "api_key = \"" + secret + "\nthis is not toml [[[", StandardCharsets.UTF_8);
        ConfigLoadException error = assertThrows(ConfigLoadException.class, () -> new SettingsStore(path).loadOrCreate());
        assertNotNull(error.getMessage());
        assertFalse(error.getMessage().contains(secret));
        assertTrue(error.getMessage().contains("ConfigLoadException") || error.getMessage().contains("Toml") || error.getMessage().contains("无法读取"));
        // reload also fails with the generic message; caller keeps old settings
        ConfigLoadException reloadError = assertThrows(ConfigLoadException.class, () -> new SettingsStore(path).reload());
        assertFalse(reloadError.getMessage().contains(secret));
    }

    @Test
    void loadsCleanupSettingsIncludingFractionalGraceAndIntervalForTestsAndRejectsInvalidValues() throws Exception {
        Path path = configPath();
        Files.createDirectories(path.getParent());
        Files.writeString(
                path,
                "auto_cleanup_enabled = false\n"
                        + "cleanup_grace_days = 0.001\n"
                        + "cleanup_check_interval_hours = 0.0001\n"
                        + "cleanup_on_server_stop = true\n",
                StandardCharsets.UTF_8);
        ServerSettings settings = new SettingsStore(path).loadOrCreate();
        assertFalse(settings.autoCleanupEnabled());
        assertEquals(0.001, settings.cleanupGraceDays());
        assertEquals(86_400L, settings.cleanupGraceMillis(), "0.001 day = 86.4 seconds rounded to 86400 ms");
        assertEquals(0.0001, settings.cleanupCheckIntervalHours());
        assertEquals(360L, settings.cleanupCheckIntervalMillis());
        assertTrue(settings.cleanupOnServerStop());
        assertTrue(settings.problems().isEmpty());

        Files.writeString(
                path,
                "auto_cleanup_enabled = \"maybe\"\n"
                        + "cleanup_grace_days = -1\n"
                        + "cleanup_check_interval_hours = 0\n"
                        + "cleanup_on_server_stop = 1\n",
                StandardCharsets.UTF_8);
        ServerSettings fallback = new SettingsStore(path).loadOrCreate();
        assertTrue(fallback.autoCleanupEnabled());
        assertEquals(3.0, fallback.cleanupGraceDays());
        assertEquals(6.0, fallback.cleanupCheckIntervalHours());
        assertFalse(fallback.cleanupOnServerStop());
        for (String key : new String[] {
            "auto_cleanup_enabled", "cleanup_grace_days", "cleanup_check_interval_hours", "cleanup_on_server_stop"
        }) {
            assertTrue(fallback.problems().stream().anyMatch(problem -> problem.contains(key)), key);
        }
        assertTrue(fallback.toString().contains("autoCleanupEnabled=true"));
        assertFalse(fallback.toString().contains(SECRET));
    }
}
