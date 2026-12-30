package com.yesmodel.platform.server.core;

import java.util.ArrayList;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;

/**
 * Persistent record of files/platform-auth grants owned by this mod. Used for revocation and cleanup so only
 * platform-managed artifacts and platform-granted YSM auth entries are ever touched.
 */
public final class PlatformManifest {
    private Map<String, ManagedModel> models = new LinkedHashMap<>();
    private Map<String, PlayerGrant> players = new LinkedHashMap<>();

    public static final class ManagedModel {
        private long platformId;
        private String name;
        private String version;
        private String sourceType;
        private long fileSize;
        private String sha256;
        /** Relative to YSM auth root, forward slashes; always inside the platform-owned subdirectory. */
        private String relativePath;
        private String ysmModelId;
        private String updatedAt;

        private ManagedModel() {}

        public ManagedModel(
                long platformId,
                String name,
                String version,
                String sourceType,
                long fileSize,
                String sha256,
                String relativePath,
                String ysmModelId,
                String updatedAt) {
            this.platformId = platformId;
            this.name = name;
            this.version = version;
            this.sourceType = sourceType;
            this.fileSize = fileSize;
            this.sha256 = sha256;
            this.relativePath = relativePath;
            this.ysmModelId = ysmModelId;
            this.updatedAt = updatedAt;
        }

        public long platformId() {
            return platformId;
        }

        public String name() {
            return name == null ? "" : name;
        }

        public String version() {
            return version == null ? "" : version;
        }

        public String sourceType() {
            return sourceType == null ? "" : sourceType;
        }

        public long fileSize() {
            return fileSize;
        }

        public String sha256() {
            return sha256 == null ? "" : sha256;
        }

        public String relativePath() {
            return relativePath == null ? "" : relativePath;
        }

        public String ysmModelId() {
            return ysmModelId == null ? "" : ysmModelId;
        }

        public String updatedAt() {
            return updatedAt == null ? "" : updatedAt;
        }
    }

    public static final class PlayerGrant {
        private String playerName;
        private Set<String> ysmModelIds = new LinkedHashSet<>();

        private PlayerGrant() {}

        public PlayerGrant(String playerName) {
            this.playerName = playerName;
        }

        public String playerName() {
            return playerName == null ? "" : playerName;
        }

        public Set<String> modelIds() {
            return ysmModelIds == null ? Set.of() : ysmModelIds;
        }
    }

    /** Gson may leave maps null for a partially empty JSON object; normalize after loading. */
    void normalizeAfterLoad() {
        if (models == null) {
            models = new LinkedHashMap<>();
        }
        if (players == null) {
            players = new LinkedHashMap<>();
        }
        models.entrySet().removeIf(entry -> entry.getValue() == null);
        players.entrySet().removeIf(entry -> entry.getValue() == null);
        for (ManagedModel model : models.values()) {
            if (model.sha256 == null) {
                model.sha256 = "";
            }
            if (model.ysmModelId == null) {
                model.ysmModelId = "";
            }
            if (model.relativePath == null) {
                model.relativePath = "";
            }
        }
        for (PlayerGrant grant : players.values()) {
            if (grant.ysmModelIds == null) {
                grant.ysmModelIds = new LinkedHashSet<>();
            }
        }
    }

    public ManagedModel model(long platformId) {
        return models.get(String.valueOf(platformId));
    }

    public void putModel(ManagedModel model) {
        models.put(String.valueOf(model.platformId()), model);
    }

    public ManagedModel removeModel(long platformId) {
        return models.remove(String.valueOf(platformId));
    }

    public Collection<ManagedModel> models() {
        return new ArrayList<>(models.values());
    }

    public int modelCount() {
        return models.size();
    }

    public PlayerGrant playerOrNull(UUID uuid) {
        return players.get(uuid.toString());
    }

    public PlayerGrant player(UUID uuid, String playerName) {
        PlayerGrant grant = players.computeIfAbsent(uuid.toString(), key -> new PlayerGrant(playerName));
        if (playerName != null && !playerName.isBlank()) {
            grant.playerName = playerName;
        }
        return grant;
    }

    public void removePlayerIfEmpty(UUID uuid) {
        PlayerGrant grant = players.get(uuid.toString());
        if (grant != null && grant.ysmModelIds.isEmpty()) {
            players.remove(uuid.toString());
        }
    }

    public int totalGrants() {
        int count = 0;
        for (PlayerGrant grant : players.values()) {
            count += grant.ysmModelIds.size();
        }
        return count;
    }

    public boolean isReferenced(String ysmModelId) {
        for (PlayerGrant grant : players.values()) {
            if (grant.ysmModelIds.contains(ysmModelId)) {
                return true;
            }
        }
        return false;
    }

    /** Snapshot for iteration/saving. */
    public Map<String, ManagedModel> modelMap() {
        return new LinkedHashMap<>(models);
    }

    public List<PlayerGrant> playerGrants() {
        return new ArrayList<>(players.values());
    }
}
