package com.yesmodel.platform.server.core;

import java.time.Instant;
import java.util.ArrayList;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;

/**
 * Persistent record of platform-managed files, platform YSM auth grants and known-player authorization observations.
 *
 * <p>Known references only cover players whose successful backend lookup was observed by this server; "zero references"
 * never means zero registered users across the whole platform. Owner-placed files / owner-managed YSM auth are not
 * represented here and are never removed by cleanup.</p>
 */
public final class PlatformManifest {
    public static final String CLEANUP_ACTIVE = "active";
    public static final String CLEANUP_PENDING = "pending_cleanup";

    private Map<String, ManagedModel> models = new LinkedHashMap<>();
    private Map<String, PlayerGrant> players = new LinkedHashMap<>();
    /** Latest observed backend authorization model-id set per known player UUID (including not-yet-managed models). */
    private Map<String, KnownAuthorization> knownAuthorizations = new LinkedHashMap<>();

    public record ObservationResult(
            List<ManagedModel> newlyPending, List<ManagedModel> canceledPending, int referencesAdded, int referencesRemoved) {
        public ObservationResult {
            newlyPending = List.copyOf(newlyPending);
            canceledPending = List.copyOf(canceledPending);
        }
    }

    public static final class KnownAuthorization {
        private String playerName;
        private Set<Long> authorizedModelIds = new LinkedHashSet<>();
        private long updatedAtMillis;

        private KnownAuthorization() {}

        public KnownAuthorization(String playerName, Set<Long> authorizedModelIds, long updatedAtMillis) {
            this.playerName = playerName;
            this.authorizedModelIds = new LinkedHashSet<>(authorizedModelIds);
            this.updatedAtMillis = updatedAtMillis;
        }

        public String playerName() {
            return playerName == null ? "" : playerName;
        }

        public Set<Long> authorizedModelIds() {
            return authorizedModelIds == null ? Set.of() : authorizedModelIds;
        }

        public long updatedAtMillis() {
            return updatedAtMillis;
        }
    }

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
        private long downloadedAtMillis;
        private String cleanupState;
        private long zeroReferencedAtMillis;
        private long cleanupDueAtMillis;
        private long cleanupCanceledAtMillis;
        private Set<String> knownReferencingPlayerUuids = new LinkedHashSet<>();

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
            this(platformId, name, version, sourceType, fileSize, sha256, relativePath, ysmModelId, updatedAt, 0L);
        }

        public ManagedModel(
                long platformId,
                String name,
                String version,
                String sourceType,
                long fileSize,
                String sha256,
                String relativePath,
                String ysmModelId,
                String updatedAt,
                long downloadedAtMillis) {
            this.platformId = platformId;
            this.name = name;
            this.version = version;
            this.sourceType = sourceType;
            this.fileSize = fileSize;
            this.sha256 = sha256;
            this.relativePath = relativePath;
            this.ysmModelId = ysmModelId;
            this.updatedAt = updatedAt;
            this.downloadedAtMillis = downloadedAtMillis;
            this.cleanupState = CLEANUP_ACTIVE;
            this.knownReferencingPlayerUuids = new LinkedHashSet<>();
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

        public long downloadedAtMillis() {
            return downloadedAtMillis;
        }

        public String cleanupState() {
            return cleanupState == null ? CLEANUP_ACTIVE : cleanupState;
        }

        public boolean isPendingCleanup() {
            return CLEANUP_PENDING.equals(cleanupState);
        }

        public long zeroReferencedAtMillis() {
            return zeroReferencedAtMillis;
        }

        public long cleanupDueAtMillis() {
            return cleanupDueAtMillis;
        }

        public long cleanupCanceledAtMillis() {
            return cleanupCanceledAtMillis;
        }

        /** Snapshot of known player UUIDs whose latest backend lookup still includes this platform model id. */
        public Set<String> knownReferencingPlayerUuids() {
            return knownReferencingPlayerUuids == null ? Set.of() : Set.copyOf(knownReferencingPlayerUuids);
        }

        public int knownReferenceCount() {
            return knownReferencingPlayerUuids == null ? 0 : knownReferencingPlayerUuids.size();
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

    /** Gson may leave maps/fields null for old or partial JSON; migrate Phase 3B grants into known references. */
    void normalizeAfterLoad(boolean legacyKnownAuthorizationsMissing) {
        if (knownAuthorizations == null) {
            knownAuthorizations = new LinkedHashMap<>();
        }
        if (models == null) {
            models = new LinkedHashMap<>();
        }
        if (players == null) {
            players = new LinkedHashMap<>();
        }
        models.entrySet().removeIf(entry -> entry.getValue() == null);
        players.entrySet().removeIf(entry -> entry.getValue() == null);
        knownAuthorizations.entrySet().removeIf(entry -> entry.getValue() == null);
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
            if (model.cleanupState == null || model.cleanupState.isBlank()) {
                model.cleanupState = CLEANUP_ACTIVE;
            }
            if (model.knownReferencingPlayerUuids == null) {
                model.knownReferencingPlayerUuids = new LinkedHashSet<>();
            }
            if (model.downloadedAtMillis <= 0L) {
                model.downloadedAtMillis = parseInstantMillis(model.updatedAt);
            }
        }
        for (PlayerGrant grant : players.values()) {
            if (grant.ysmModelIds == null) {
                grant.ysmModelIds = new LinkedHashSet<>();
            }
        }
        for (KnownAuthorization authorization : knownAuthorizations.values()) {
            if (authorization.authorizedModelIds == null) {
                authorization.authorizedModelIds = new LinkedHashSet<>();
            }
        }
        // Migration only for legacy Phase 3B manifests that had no knownAuthorizations field at all.
        // After migration, knownAuthorizations is authoritative; platform YSM grants can remain as residuals without
        // counting as authorization references.
        if (legacyKnownAuthorizationsMissing) {
            for (Map.Entry<String, PlayerGrant> entry : players.entrySet()) {
                String uuid = entry.getKey();
                PlayerGrant grant = entry.getValue();
                if (grant.ysmModelIds.isEmpty()) {
                    continue;
                }
                for (ManagedModel model : models.values()) {
                    if (grant.ysmModelIds.contains(model.ysmModelId)) {
                        KnownAuthorization known = knownAuthorizations.computeIfAbsent(
                                uuid, key -> new KnownAuthorization(grant.playerName, Set.of(), 0L));
                        known.authorizedModelIds.add(model.platformId);
                    }
                }
            }
        }
        // Derive each managed model's persisted known-reference UUID set from the authoritative known observations.
        for (ManagedModel model : models.values()) {
            model.knownReferencingPlayerUuids = new LinkedHashSet<>();
        }
        for (Map.Entry<String, KnownAuthorization> entry : knownAuthorizations.entrySet()) {
            for (Long platformId : entry.getValue().authorizedModelIds) {
                ManagedModel model = models.get(String.valueOf(platformId));
                if (model != null) {
                    model.knownReferencingPlayerUuids.add(entry.getKey());
                }
            }
        }
    }

    private static long parseInstantMillis(String text) {
        if (text == null || text.isBlank()) {
            return 0L;
        }
        try {
            return Instant.parse(text).toEpochMilli();
        } catch (RuntimeException ex) {
            return 0L;
        }
    }

    public ManagedModel model(long platformId) {
        return models.get(String.valueOf(platformId));
    }

    /**
     * Adds or updates a managed model. For new models, seeds known references from latest known observations. For
     * existing models, preserves known references and cleanup flags except that observed references clear pending state.
     */
    public void putModel(ManagedModel model) {
        if (model.knownReferencingPlayerUuids == null) {
            model.knownReferencingPlayerUuids = new LinkedHashSet<>();
        }
        if (model.cleanupState == null || model.cleanupState.isBlank()) {
            model.cleanupState = CLEANUP_ACTIVE;
        }
        String key = String.valueOf(model.platformId);
        ManagedModel previous = models.get(key);
        if (previous != null) {
            model.knownReferencingPlayerUuids = new LinkedHashSet<>(previous.knownReferencingPlayerUuids);
            if (!model.knownReferencingPlayerUuids.isEmpty()) {
                model.cleanupState = CLEANUP_ACTIVE;
                model.zeroReferencedAtMillis = 0L;
                model.cleanupDueAtMillis = 0L;
                model.cleanupCanceledAtMillis = 0L;
            } else {
                model.cleanupState = previous.cleanupState;
                model.zeroReferencedAtMillis = previous.zeroReferencedAtMillis;
                model.cleanupDueAtMillis = previous.cleanupDueAtMillis;
                model.cleanupCanceledAtMillis = previous.cleanupCanceledAtMillis;
            }
            if (model.downloadedAtMillis <= 0L) {
                model.downloadedAtMillis = previous.downloadedAtMillis;
            }
        } else {
            for (Map.Entry<String, KnownAuthorization> entry : knownAuthorizations.entrySet()) {
                if (entry.getValue().authorizedModelIds.contains(model.platformId)) {
                    model.knownReferencingPlayerUuids.add(entry.getKey());
                }
            }
        }
        models.put(key, model);
    }

    public ManagedModel removeModel(long platformId) {
        return models.remove(String.valueOf(platformId));
    }

    public Collection<ManagedModel> models() {
        return new ArrayList<>(models.values());
    }

    public Map<String, ManagedModel> modelMap() {
        return new LinkedHashMap<>(models);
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

    public Map<UUID, PlayerGrant> playerGrantEntries() {
        Map<UUID, PlayerGrant> result = new LinkedHashMap<>();
        for (Map.Entry<String, PlayerGrant> entry : players.entrySet()) {
            try {
                result.put(UUID.fromString(entry.getKey()), entry.getValue());
            } catch (IllegalArgumentException ignored) {
                // corrupt UUID key is not actionable for native YSM player targets
            }
        }
        return result;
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

    public int knownPlayerCount() {
        return knownAuthorizations.size();
    }

    public boolean isReferenced(String ysmModelId) {
        for (PlayerGrant grant : players.values()) {
            if (grant.ysmModelIds.contains(ysmModelId)) {
                return true;
            }
        }
        return false;
    }

    public List<PlayerGrant> playerGrants() {
        return new ArrayList<>(players.values());
    }

    public Map<String, KnownAuthorization> knownAuthorizationsSnapshot() {
        return new LinkedHashMap<>(knownAuthorizations);
    }

    /**
     * Records one successful lookup's authorized platform model ids for a known player. Known references are only
     * ever added/removed for that UUID; zero references start a pending cleanup grace instead of deleting immediately.
     * keepUnreferencedModels is the legacy permanent-retain override; a manually canceled pending model stays active
     * until an observed reference is added again.
     */
    public ObservationResult recordObservedAuthorizations(
            UUID uuid, String playerName, Set<Long> authorizedIds, long nowMillis, long graceMillis, boolean keepUnreferencedModels) {
        String uuidText = uuid.toString();
        KnownAuthorization known = knownAuthorizations.computeIfAbsent(
                uuidText, key -> new KnownAuthorization(playerName, Set.of(), nowMillis));
        known.playerName = playerName == null ? "" : playerName;
        known.authorizedModelIds = new LinkedHashSet<>(authorizedIds);
        known.updatedAtMillis = nowMillis;
        List<ManagedModel> newlyPending = new ArrayList<>();
        List<ManagedModel> canceled = new ArrayList<>();
        int added = 0;
        int removed = 0;
        for (ManagedModel model : models.values()) {
            boolean authorized = authorizedIds.contains(model.platformId);
            if (authorized) {
                boolean wasNew = model.knownReferencingPlayerUuids.add(uuidText);
                if (wasNew) {
                    added++;
                }
                if (model.isPendingCleanup()) {
                    model.cleanupState = CLEANUP_ACTIVE;
                    model.zeroReferencedAtMillis = 0L;
                    model.cleanupDueAtMillis = 0L;
                    canceled.add(model);
                }
                // Any fresh authorized reference clears a manual cancel pin so a future zero transition can pend again.
                model.cleanupCanceledAtMillis = 0L;
            } else {
                if (model.knownReferencingPlayerUuids.remove(uuidText)) {
                    removed++;
                }
                if (model.knownReferencingPlayerUuids.isEmpty()
                        && !model.isPendingCleanup()
                        && model.cleanupCanceledAtMillis == 0L
                        && !keepUnreferencedModels) {
                    markPending(model, nowMillis, graceMillis);
                    newlyPending.add(model);
                }
            }
        }
        return new ObservationResult(newlyPending, canceled, added, removed);
    }

    public boolean markPendingIfEligible(ManagedModel model, long nowMillis, long graceMillis, boolean keepUnreferencedModels) {
        if (model == null || model.isPendingCleanup() || model.cleanupCanceledAtMillis != 0L) {
            return false;
        }
        if (keepUnreferencedModels || !model.knownReferencingPlayerUuids.isEmpty()) {
            return false;
        }
        markPending(model, nowMillis, graceMillis);
        return true;
    }

    private static void markPending(ManagedModel model, long nowMillis, long graceMillis) {
        model.cleanupState = CLEANUP_PENDING;
        model.zeroReferencedAtMillis = nowMillis;
        model.cleanupDueAtMillis = nowMillis + Math.max(0L, graceMillis);
    }

    public ManagedModel cancelPendingCleanup(long platformId, long nowMillis) {
        ManagedModel model = model(platformId);
        if (model == null || !model.isPendingCleanup()) {
            return null;
        }
        model.cleanupState = CLEANUP_ACTIVE;
        model.zeroReferencedAtMillis = 0L;
        model.cleanupDueAtMillis = 0L;
        model.cleanupCanceledAtMillis = nowMillis;
        return model;
    }
}
