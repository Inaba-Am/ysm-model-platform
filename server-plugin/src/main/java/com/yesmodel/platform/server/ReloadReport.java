package com.yesmodel.platform.server;

import java.util.List;

/** /ysmplatform reload 的结果；messages 为可直接发送给命令执行者的安全文案（永不含 API Key）。 */
public record ReloadReport(boolean success, List<String> messages) {
    public ReloadReport {
        messages = List.copyOf(messages);
    }
}
