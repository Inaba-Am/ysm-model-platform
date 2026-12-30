package com.yesmodel.platform.server.core;

import java.util.UUID;
import java.util.concurrent.CompletableFuture;

/** 查询能力的抽象，便于命令 / 加入事件与 HTTP 实现解耦测试。 */
public interface LookupGateway extends AutoCloseable {
    boolean isRemoteEnabled();

    /**
     * 异步查询指定 UUID 的有效授权模型。
     *
     * @param forceRefresh true 时跳过新鲜缓存重新请求后端（并发去重仍然生效）
     */
    CompletableFuture<LookupResult> lookup(UUID uuid, boolean forceRefresh);

    /** 使用保留的 nil UUID 做一次不写缓存的后端可达性 / API Key 探测。 */
    CompletableFuture<LookupResult> probe();

    LookupStats stats();

    int cachedEntries();

    @Override
    void close();
}
