package com.yesmodel.platform.server;

import com.yesmodel.platform.server.core.PlatformLog;
import org.slf4j.Logger;

/** Adapts the mod's SLF4J logger to the testable PlatformLog abstraction. */
public final class Slf4jPlatformLog implements PlatformLog {
    private final Logger logger;

    public Slf4jPlatformLog(Logger logger) {
        this.logger = logger;
    }

    @Override
    public void info(String message) {
        logger.info(message);
    }

    @Override
    public void warn(String message) {
        logger.warn(message);
    }

    @Override
    public void debug(String message) {
        logger.debug(message);
    }

    @Override
    public void error(String message) {
        logger.error(message);
    }
}
