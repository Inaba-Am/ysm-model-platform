package com.yesmodel.platform.client.core;

/**
 * {@code GET /api/models/mine} 的精确契约字段：id, name, source_type, download_url, sha256_hash, file_size。
 */
public record RemoteModel(long id, String name, String sourceType, String downloadUrl, String sha256Hash,
                          long fileSize) {
    public String displayName() {
        return name == null || name.isBlank() ? ("#" + id) : name;
    }
}
