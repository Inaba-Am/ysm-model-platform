package com.yesmodel.platform.server.core;

import java.util.Objects;

/** One effectively authorized model returned by the backend lookup endpoint. */
public record AuthorizedModel(long id, String name) {
    public AuthorizedModel {
        Objects.requireNonNull(name, "name");
    }
}
