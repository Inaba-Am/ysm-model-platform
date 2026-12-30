package com.yesmodel.platform.server.config;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.logging.Level;
import org.bukkit.configuration.file.YamlConfiguration;
import org.junit.jupiter.api.Test;

class PluginSettingsTest {
    private static final String SECRET = "ysm_stage3_secret_Key_0123456789";

    private static YamlConfiguration yaml(String text) throws Exception {
        YamlConfiguration config = new YamlConfiguration();
        config.loadFromString(text);
        return config;
    }

    @Test
    void packagedDefaultsAreSafeAndRequireExplicitConfiguration() throws Exception {
        try (InputStream in = PluginSettings.class.getClassLoader().getResourceAsStream("config.yml")) {
            assertNotNull(in, "config.yml should be on the test classpath");
            YamlConfiguration config = YamlConfiguration.loadConfiguration(new InputStreamReader(in, StandardCharsets.UTF_8));
            PluginSettings settings = PluginSettings.from(config);
            assertEquals("", settings.apiBaseUrl());
            assertEquals("", settings.apiKey());
            assertFalse(settings.apiKeyConfigured());
            assertFalse(settings.remoteEnabled());
            assertTrue(settings.remoteDisabledReason().contains("api-base-url"));
            assertEquals(3, settings.lookupTimeoutSeconds());
            assertEquals(300, settings.cacheSeconds());
            assertEquals(15, settings.failureCacheSeconds());
            assertTrue(settings.notifyPlayer());
            assertFalse(settings.triggerClientSync());
            assertEquals(2, settings.maxConcurrentRequests());
            assertEquals(32, settings.maxQueuedRequests());
            assertEquals(Level.INFO, settings.logLevel());
            assertTrue(settings.commandTemplates().isEmpty());
            assertTrue(settings.problems().isEmpty());
            assertFalse(settings.toString().contains(SECRET));
            assertTrue(settings.toString().contains("apiKey='***'"));
        }
    }

    @Test
    void customValuesAreParsedAndApiKeyIsNeverInToString() throws Exception {
        PluginSettings settings = PluginSettings.from(yaml(""
                + "api-base-url: 'https://platform.example.com/prefix///'\n"
                + "api-key: '  " + SECRET + "  '\n"
                + "lookup-timeout-seconds: 7\n"
                + "cache-seconds: 0\n"
                + "failure-cache-seconds: 0\n"
                + "notify-player: false\n"
                + "trigger-client-sync: true\n"
                + "max-concurrent-requests: 4\n"
                + "max-queued-requests: 0\n"
                + "log-level: debug\n"
                + "command-templates:\n"
                + "  - '  say welcome {player} {uuid}  '\n"
                + "  - '/tell {player} done'\n"
                + "  - '   '\n"));
        assertEquals("https://platform.example.com/prefix", settings.apiBaseUrl());
        assertEquals(SECRET, settings.apiKey());
        assertTrue(settings.apiKeyConfigured());
        assertTrue(settings.remoteEnabled());
        assertEquals(7, settings.lookupTimeoutSeconds());
        assertEquals(0, settings.cacheSeconds());
        assertEquals(0, settings.failureCacheSeconds());
        assertFalse(settings.notifyPlayer());
        assertTrue(settings.triggerClientSync());
        assertEquals(4, settings.maxConcurrentRequests());
        assertEquals(0, settings.maxQueuedRequests());
        assertEquals(Level.FINE, settings.logLevel());
        assertEquals(List.of("say welcome {player} {uuid}", "tell {player} done"), settings.commandTemplates());
        assertTrue(settings.problems().isEmpty());
        assertFalse(settings.toString().contains(SECRET));
        assertTrue(settings.toString().contains("apiKey='***'"));
    }

    @Test
    void invalidApiKeyIsRejectedWithoutEchoingItsValue() throws Exception {
        String badSecret = "ysm_bad key with spaces";
        YamlConfiguration config = yaml("api-base-url: 'https://platform.example.com'\napi-key: '" + badSecret + "'\n");
        PluginSettings settings = PluginSettings.from(config);
        assertEquals("", settings.apiKey());
        assertFalse(settings.apiKeyConfigured());
        assertFalse(settings.remoteEnabled());
        assertTrue(settings.problems().stream().anyMatch(p -> p.contains("api-key")));
        for (String problem : settings.problems()) {
            assertFalse(problem.contains("ysm_bad"));
            assertFalse(problem.contains("with spaces"));
        }
        assertFalse(settings.toString().contains(badSecret));

        YamlConfiguration nonString = new YamlConfiguration();
        nonString.set("api-key", 123456);
        PluginSettings numeric = PluginSettings.from(nonString);
        assertEquals("", numeric.apiKey());
        assertTrue(numeric.problems().stream().anyMatch(p -> p.contains("api-key")));
        assertFalse(numeric.problems().toString().contains("123456"));
    }

    @Test
    void invalidBaseUrlsAreRejectedAndDisableRemoteLookup() throws Exception {
        List<String> invalid = List.of(
                "ftp://platform.example.com",
                "platform.example.com",
                "http://user:pass@platform.example.com",
                "https://platform.example.com/path?x=1",
                "https://platform.example.com/#frag",
                "not a url");
        for (String url : invalid) {
            YamlConfiguration config = yaml("api-key: '" + SECRET + "'\n");
            config.set("api-base-url", url);
            PluginSettings settings = PluginSettings.from(config);
            assertEquals("", settings.apiBaseUrl(), url);
            assertFalse(settings.remoteEnabled(), url);
            assertTrue(settings.problems().stream().anyMatch(p -> p.contains("api-base-url")), url);
            assertFalse(settings.problems().toString().contains("pass@"), url);
            assertFalse(settings.toString().contains(SECRET), url);
        }

        PluginSettings httpLocal = PluginSettings.from(yaml(
                "api-base-url: 'http://127.0.0.1:8000/'\napi-key: '" + SECRET + "'\n"));
        assertEquals("http://127.0.0.1:8000", httpLocal.apiBaseUrl());
        assertTrue(httpLocal.remoteEnabled());
    }

    @Test
    void outOfRangeOrWrongTypedNumbersFallBackToSafeDefaults() throws Exception {
        PluginSettings settings = PluginSettings.from(yaml(""
                + "lookup-timeout-seconds: 0\n"
                + "cache-seconds: -1\n"
                + "failure-cache-seconds: 99999\n"
                + "max-concurrent-requests: nope\n"
                + "max-queued-requests: 1.5\n"
                + "notify-player: maybe\n"
                + "trigger-client-sync: 1\n"
                + "log-level: LOUD\n"));
        assertEquals(3, settings.lookupTimeoutSeconds());
        assertEquals(300, settings.cacheSeconds());
        assertEquals(15, settings.failureCacheSeconds());
        assertEquals(2, settings.maxConcurrentRequests());
        assertEquals(32, settings.maxQueuedRequests());
        assertTrue(settings.notifyPlayer());
        assertFalse(settings.triggerClientSync());
        assertEquals(Level.INFO, settings.logLevel());
        for (String key : List.of("lookup-timeout-seconds", "cache-seconds", "failure-cache-seconds",
                "max-concurrent-requests", "max-queued-requests", "notify-player", "trigger-client-sync", "log-level")) {
            assertTrue(settings.problems().stream().anyMatch(p -> p.contains(key)), key);
        }
    }

    @Test
    void commandTemplatesOnlyAllowPlayerAndUuidPlaceholders() throws Exception {
        YamlConfiguration config = new YamlConfiguration();
        config.set("command-templates", List.of(
                "say hello {player} {uuid}",
                "say {models}",
                "say {secret}",
                "say {player",
                "say player}",
                "say {player}\nop {player}",
                "  ",
                12345,
                "/tell {player} ok"));
        PluginSettings settings = PluginSettings.from(config);
        assertEquals(List.of("say hello {player} {uuid}", "tell {player} ok"), settings.commandTemplates());
        List<String> problems = settings.problems();
        assertTrue(problems.size() >= 6);
        for (String problem : problems) {
            assertTrue(problem.contains("command-templates"));
            assertFalse(problem.contains("{models}"));
            assertFalse(problem.contains("{secret}"));
            assertFalse(problem.contains("12345"));
        }

        YamlConfiguration nonList = new YamlConfiguration();
        nonList.set("command-templates", "say hi");
        PluginSettings disabled = PluginSettings.from(nonList);
        assertTrue(disabled.commandTemplates().isEmpty());
        assertTrue(disabled.problems().stream().anyMatch(p -> p.contains("command-templates")));
    }

    @Test
    void logLevelAliasesAndWhitespaceOnlyKey() throws Exception {
        assertEquals(Level.WARNING, PluginSettings.from(yaml("log-level: WARN\n")).logLevel());
        assertEquals(Level.FINEST, PluginSettings.from(yaml("log-level: TRACE\n")).logLevel());
        assertEquals(Level.SEVERE, PluginSettings.from(yaml("log-level: severe\n")).logLevel());
        PluginSettings blank = PluginSettings.from(yaml("api-base-url: 'https://platform.example.com'\napi-key: '   '\n"));
        assertFalse(blank.apiKeyConfigured());
        assertFalse(blank.remoteEnabled());
        assertTrue(blank.problems().isEmpty());
    }
}
