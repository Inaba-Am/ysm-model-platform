package com.yesmodel.platform.server.config;

/** Config file could not be created, parsed or saved; message is generic and never includes secret values. */
public final class ConfigLoadException extends Exception {
    public ConfigLoadException(String message) {
        super(message);
    }
}
