package com.yesmodel.platform.server.core;

import java.util.UUID;

/** Minimal online-player view exposed by the server host to platform logic. */
public record OnlinePlayer(String name, UUID uuid) {}
