package com.yesmodel.platform.server.core;

/** 查询服务的累计计数快照（用于 /ysmplatform status）。 */
public record LookupStats(long requests, long successes, long failures, long cacheHits, long deduplicated, long rejected) {
    public static final LookupStats EMPTY = new LookupStats(0, 0, 0, 0, 0, 0);
}
