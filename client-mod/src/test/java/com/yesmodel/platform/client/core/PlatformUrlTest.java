package com.yesmodel.platform.client.core;

import org.junit.jupiter.api.Test;

import java.net.URI;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

class PlatformUrlTest {
    @Test
    void platformAddressHasNoBuiltInLocalhostDefault() {
        assertThrows(IllegalArgumentException.class, () -> PlatformUrl.normalizeBaseUrl(null));
        assertThrows(IllegalArgumentException.class, () -> PlatformUrl.normalizeBaseUrl(""));
        assertThrows(IllegalArgumentException.class, () -> PlatformUrl.normalizeBaseUrl("   "));
    }

    @Test
    void acceptsConfiguredHttpAndHttpsAddresses() {
        assertEquals("https://mc.example.com", PlatformUrl.normalizeBaseUrl(" https://mc.example.com/ "));
        assertEquals("http://127.0.0.1:8000", PlatformUrl.normalizeBaseUrl("http://127.0.0.1:8000/"));
        assertEquals("https://example.com/platform/yes", PlatformUrl.normalizeBaseUrl("https://example.com/platform/yes"));
    }

    @Test
    void rejectsMalformedOrDangerousAddresses() {
        assertThrows(IllegalArgumentException.class, () -> PlatformUrl.normalizeBaseUrl("mc.example.com"));
        assertThrows(IllegalArgumentException.class, () -> PlatformUrl.normalizeBaseUrl("ftp://example.com"));
        assertThrows(IllegalArgumentException.class, () -> PlatformUrl.normalizeBaseUrl("file:///etc/passwd"));
        assertThrows(IllegalArgumentException.class, () -> PlatformUrl.normalizeBaseUrl("https://example.com/?a=1"));
        assertThrows(IllegalArgumentException.class, () -> PlatformUrl.normalizeBaseUrl("https://example.com/#frag"));
        assertThrows(IllegalArgumentException.class, () -> PlatformUrl.normalizeBaseUrl("https://user:pw@example.com"));
    }

    @Test
    void resolvesApiPathsAndComparesOrigins() {
        assertEquals(URI.create("https://mc.example.com/api/models/mine"),
                PlatformUrl.resolve("https://mc.example.com", "/api/models/mine"));
        assertTrue(PlatformUrl.sameOrigin(URI.create("https://a.example.com/x"), URI.create("https://a.example.com/y")));
        assertFalse(PlatformUrl.sameOrigin(URI.create("https://a.example.com/x"), URI.create("http://a.example.com/x")));
        assertFalse(PlatformUrl.sameOrigin(URI.create("https://a.example.com/x"), URI.create("https://b.example.com/x")));
        assertFalse(PlatformUrl.sameOrigin(URI.create("https://a.example.com/x"), URI.create("https://a.example.com:8443/x")));
        assertTrue(PlatformUrl.sameOrigin(URI.create("https://a.example.com/x"), URI.create("https://a.example.com:443/y")));
    }

    @Test
    void normalizesMinecraftUuids() {
        assertEquals("11111111-1111-4111-8111-111111111111",
                Uuids.normalize("11111111111141118111111111111111"));
        assertEquals("11111111-1111-4111-8111-111111111111",
                Uuids.normalize("11111111-1111-4111-8111-111111111111".toUpperCase()));
        assertNull(Uuids.normalize("not-a-uuid"));
        assertNull(Uuids.normalize(""));
        assertTrue(Uuids.isCanonical("11111111-1111-4111-8111-111111111111"));
        assertFalse(Uuids.isCanonical("11111111111141118111111111111111"));
    }
}
