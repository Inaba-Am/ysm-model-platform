package com.yesmodel.platform.server.core;

/** Result of an async artifact download into a temporary file; safe text only. */
public record DownloadOutcome(boolean success, String message, long bytes) {
    public static DownloadOutcome success(long bytes) {
        return new DownloadOutcome(true, "下载并校验成功", bytes);
    }

    public static DownloadOutcome failure(String message) {
        return new DownloadOutcome(false, message, 0L);
    }
}
