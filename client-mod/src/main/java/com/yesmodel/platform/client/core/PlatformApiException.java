package com.yesmodel.platform.client.core;

/** 平台 API 调用失败：携带 HTTP 状态码（网络错误为 0）与稳定错误码，消息可直接展示给玩家。 */
public class PlatformApiException extends Exception {
    private final int statusCode;
    private final String errorCode;

    public PlatformApiException(int statusCode, String errorCode, String message) {
        super(message);
        this.statusCode = statusCode;
        this.errorCode = errorCode;
    }

    public int statusCode() {
        return statusCode;
    }

    public String errorCode() {
        return errorCode;
    }

    public boolean isAuthFailure() {
        return statusCode == 401 || statusCode == 403;
    }
}
