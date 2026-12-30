package com.yesmodel.platform.server.core;

import java.util.List;

/** Result lines for /ysmplatform reload; messages never contain API keys. */
public record ReloadReport(boolean success, List<String> messages) {
    public ReloadReport {
        messages = List.copyOf(messages);
    }
}
