package com.yesmodel.platform.server.core;

import java.util.List;
import java.util.Objects;

/** 一次授权查询的结果或降级原因；message 为可展示的安全文案，不含 API Key / 原始响应体。 */
public record LookupResult(
        Status status,
        List<AuthorizedModel> models,
        String message,
        int httpStatus,
        long timestampMillis) {

    public enum Status {
        SUCCESS,
        NOT_CONFIGURED,
        UNAUTHORIZED,
        INVALID_RESPONSE,
        TIMEOUT,
        UNREACHABLE,
        HTTP_ERROR,
        RATE_LIMITED,
        INTERRUPTED,
        SHUTDOWN
    }

    public LookupResult {
        Objects.requireNonNull(status, "status");
        models = List.copyOf(models);
        Objects.requireNonNull(message, "message");
    }

    public static LookupResult success(List<AuthorizedModel> models, long timestampMillis) {
        return new LookupResult(Status.SUCCESS, models, "查询成功", 200, timestampMillis);
    }

    public static LookupResult failure(Status status, String message, int httpStatus, long timestampMillis) {
        if (status == Status.SUCCESS) {
            throw new IllegalArgumentException("failure() requires a non-success status");
        }
        return new LookupResult(status, List.of(), message, httpStatus, timestampMillis);
    }

    public boolean isSuccess() {
        return status == Status.SUCCESS;
    }
}
