package com.yesmodel.platform.server.core;

/** Cumulative counters for admin status output. */
public record LookupStats(long requests, long successes, long failures, long cacheHits, long deduplicated, long rejected) {
    public static final LookupStats EMPTY = new LookupStats(0, 0, 0, 0, 0, 0);
}
