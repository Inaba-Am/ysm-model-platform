package com.yesmodel.platform.server.core;

import java.util.Objects;

/** 后端 lookup 返回的单个有效授权模型（只含非敏感字段）。 */
public record AuthorizedModel(long id, String name, String version) {
    public AuthorizedModel {
        Objects.requireNonNull(name, "name");
        version = version == null ? "" : version;
    }
}
