package com.yesmodel.platform.server.core;

/** Minimal logger abstraction so lookup/runtime logic can be unit-tested without Forge. */
public interface PlatformLog {
    void info(String message);

    void warn(String message);

    void debug(String message);

    void error(String message);
}
