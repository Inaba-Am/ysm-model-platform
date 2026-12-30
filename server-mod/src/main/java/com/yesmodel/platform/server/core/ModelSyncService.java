package com.yesmodel.platform.server.core;

import com.yesmodel.platform.server.config.ServerSettings;
import java.io.IOException;
import java.nio.file.AtomicMoveNotSupportedException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.time.Clock;
import java.time.Instant;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Collection;
import java.util.Deque;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Objects;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.function.Supplier;
import java.util.regex.Pattern;

/**
 * Phase 3B server-side model provisioning pipeline.
 *
 * <p>For each authorized player lookup result: ensure platform-managed files under
 * {@code config/yes_steve_model/auth/ysm-platform/platform-<id>.ysm} match the backend SHA-256/size (async download to a
 * temp sibling, YSGP header/size/SHA-256 verification, server-thread atomic move), then use the real YSM 2.6.5
 * commands through a server-console-level source: {@code ysm auth <player> add|remove "<model_id>"} and coalesced
 * {@code ysm model reload}. Actual YSM auth rejects model ids containing '/' unless quoted and only knows newly
 * placed files after a completed reload, so new/changed files are reloaded first (one merged reload), then auth runs.</p>
 *
 * <p>Only files and YSM auth entries recorded in {@link PlatformManifest} are modified; owner-placed files are never
 * overwritten or deleted. All state transitions and filesystem mutations happen on the server thread; HTTP download
 * and hashing run on daemon workers.</p>
 */
public final class ModelSyncService implements ModelSyncHandler {
    private static final int MAX_RECENT_ERRORS = 8;
    private static final Pattern PLAYER_NAME = Pattern.compile("[A-Za-z0-9_]{1,16}");
    private static final String PLATFORM_DIR_NAME = "ysm-platform";

    private record ProvisionResult(boolean ready, boolean downloaded, String message) {
        static ProvisionResult ready(boolean downloaded) {
            return new ProvisionResult(true, downloaded, downloaded ? "已下载并校验" : "复用已校验文件");
        }

        static ProvisionResult failure(String message) {
            return new ProvisionResult(false, false, message == null ? "准备失败" : message);
        }
    }

    private record AuthOutcome(boolean success, String message) {}

    private record ReloadOutcome(boolean success, String message) {}

    @FunctionalInterface
    private interface ReloadCallback {
        void onComplete(ReloadOutcome outcome);
    }

    private static final class PlayerSyncSession {
        final UUID uuid;
        final String playerName;
        final List<AuthorizedModel> requested = new ArrayList<>();
        final Map<Long, AuthorizedModel> desiredValid = new LinkedHashMap<>();
        final Set<String> desiredYsmIds = new LinkedHashSet<>();
        final SyncReport.Builder report = new SyncReport.Builder();
        final CompletableFuture<SyncReport> promise = new CompletableFuture<>();
        boolean changedFiles;
        boolean authChanged;
        boolean reloadBeforeAdds;
        boolean reloadRequestedBeforeAdds;
        List<String> currentGrants = new ArrayList<>();

        PlayerSyncSession(UUID uuid, String playerName) {
            this.uuid = uuid;
            this.playerName = playerName;
        }
    }

    private final ManifestStore manifestStore;
    private final Path ysmAuthRoot;
    private final Path managedDir;
    private final PlatformLog log;
    private final ServerHost host;
    private final ServerScheduler scheduler;
    private final ModelArtifactDownloader downloader;
    private final YsmCommandBridge ysm;
    private final Supplier<ServerSettings> settingsSupplier;
    private final Clock clock;
    private PlatformManifest manifest = new PlatformManifest();
    private final AtomicBoolean initialized = new AtomicBoolean(false);
    private final AtomicBoolean closed = new AtomicBoolean(false);
    private final ConcurrentHashMap<String, CompletableFuture<ProvisionResult>> inFlightDownloads = new ConcurrentHashMap<>();
    private final AtomicInteger activeSessions = new AtomicInteger(0);
    private final Set<CompletableFuture<SyncReport>> activePromises = ConcurrentHashMap.newKeySet();
    private final Deque<String> recentErrors = new ArrayDeque<>();
    private final ReloadCoordinator reloadCoordinator = new ReloadCoordinator();

    public ModelSyncService(
            ManifestStore manifestStore,
            Path ysmAuthRoot,
            PlatformLog log,
            ServerHost host,
            ServerScheduler scheduler,
            ModelArtifactDownloader downloader,
            YsmCommandBridge ysm,
            Supplier<ServerSettings> settingsSupplier) {
        this(manifestStore, ysmAuthRoot, log, host, scheduler, downloader, ysm, settingsSupplier, Clock.systemUTC());
    }

    ModelSyncService(
            ManifestStore manifestStore,
            Path ysmAuthRoot,
            PlatformLog log,
            ServerHost host,
            ServerScheduler scheduler,
            ModelArtifactDownloader downloader,
            YsmCommandBridge ysm,
            Supplier<ServerSettings> settingsSupplier,
            Clock clock) {
        this.manifestStore = Objects.requireNonNull(manifestStore, "manifestStore");
        this.ysmAuthRoot = Objects.requireNonNull(ysmAuthRoot, "ysmAuthRoot").toAbsolutePath().normalize();
        this.managedDir = this.ysmAuthRoot.resolve(PLATFORM_DIR_NAME).normalize();
        this.log = Objects.requireNonNull(log, "log");
        this.host = Objects.requireNonNull(host, "host");
        this.scheduler = Objects.requireNonNull(scheduler, "scheduler");
        this.downloader = Objects.requireNonNull(downloader, "downloader");
        this.ysm = Objects.requireNonNull(ysm, "ysm");
        this.settingsSupplier = Objects.requireNonNull(settingsSupplier, "settingsSupplier");
        this.clock = Objects.requireNonNull(clock, "clock");
    }

    @Override
    public void initialize() {
        if (!initialized.compareAndSet(false, true)) {
            return;
        }
        manifest = manifestStore.loadOrCreate(log);
        log.info("平台模型管理清单已加载：managedModels=" + manifest.modelCount() + " grants=" + manifest.totalGrants()
                + " ysmAvailable=" + ysm.isAvailable() + " ysmVersion=" + ysm.version());
    }

    private ServerSettings currentSettings() {
        ServerSettings settings = settingsSupplier.get();
        return settings == null ? ServerSettings.safeDefaults(List.of("配置尚未初始化")) : settings;
    }

    @Override
    public CompletableFuture<SyncReport> syncPlayer(UUID uuid, String playerName, List<AuthorizedModel> models) {
        if (closed.get()) {
            return CompletableFuture.completedFuture(SyncReport.failure("模型同步服务已停用"));
        }
        if (uuid == null || playerName == null || !PLAYER_NAME.matcher(playerName).matches()) {
            return CompletableFuture.completedFuture(SyncReport.failure("玩家 UUID 或名称无效，无法同步"));
        }
        List<AuthorizedModel> copy = models == null ? List.of() : List.copyOf(models);
        PlayerSyncSession session = new PlayerSyncSession(uuid, playerName);
        session.requested.addAll(copy);
        activePromises.add(session.promise);
        session.promise.whenComplete((report, error) -> activePromises.remove(session.promise));
        try {
            scheduler.runOnServerThread(() -> startPlayerSync(session));
        } catch (RuntimeException ex) {
            return CompletableFuture.completedFuture(SyncReport.failure("同步任务调度失败（" + ex.getClass().getSimpleName() + "）"));
        }
        return session.promise;
    }

    private void startPlayerSync(PlayerSyncSession session) {
        if (closed.get()) {
            session.promise.complete(SyncReport.failure("模型同步服务已停用"));
            return;
        }
        if (!initialized.get()) {
            initialize();
        }
        ServerSettings settings = currentSettings();
        if (!ysm.isAvailable()) {
            String message = "未检测到 YSM 模组（yes_steve_model 2.6.5），已跳过下载/授权/刷新";
            recordError(message);
            session.promise.complete(SyncReport.failure(message));
            return;
        }
        if (settings.requireOnlineMode() && !host.isOnlineMode()) {
            String message = "正版在线校验未通过（online-mode=false），已拒绝模型同步";
            recordError(message);
            session.promise.complete(SyncReport.failure(message));
            return;
        }
        activeSessions.incrementAndGet();
        session.report.desired(session.requested.size());
        List<AuthorizedModel> valid = new ArrayList<>();
        for (AuthorizedModel model : session.requested) {
            if (model == null || model.id() <= 0) {
                String msg = "模型元数据无效（缺少 id）";
                session.report.error(msg);
                recordError(msg);
                continue;
            }
            // Preserve any previously granted id for this desired model even if its artifact metadata is temporarily bad.
            session.desiredYsmIds.add(model.ysmModelId());
            if (!model.hasValidArtifactMetadata(settings.maxModelSizeBytes())) {
                String msg = "模型 #" + model.id() + " 元数据无效或超过 max_model_size_mb";
                session.report.error(msg);
                recordError(msg);
                continue;
            }
            if (session.desiredValid.putIfAbsent(model.id(), model) == null) {
                valid.add(model);
            }
        }
        if (valid.isEmpty()) {
            finishProvisioning(session, Map.of(), settings);
            return;
        }
        Map<Long, ProvisionResult> outcomes = new ConcurrentHashMap<>();
        AtomicInteger remaining = new AtomicInteger(valid.size());
        AtomicBoolean finished = new AtomicBoolean(false);
        for (AuthorizedModel model : valid) {
            CompletableFuture<ProvisionResult> future;
            try {
                future = ensureModelReady(model, settings);
            } catch (RuntimeException ex) {
                future = CompletableFuture.completedFuture(ProvisionResult.failure("准备异常（" + ex.getClass().getSimpleName() + "）"));
            }
            future.whenComplete((result, error) -> {
                ProvisionResult safe = error != null || result == null
                        ? ProvisionResult.failure("准备回调异常（" + (error == null ? "无结果" : error.getClass().getSimpleName()) + "）")
                        : result;
                outcomes.put(model.id(), safe);
                if (remaining.decrementAndGet() == 0 && finished.compareAndSet(false, true)) {
                    try {
                        scheduler.runOnServerThread(() -> finishProvisioning(session, outcomes, currentSettings()));
                    } catch (RuntimeException ex) {
                        failSession(session, "同步收尾调度失败（" + ex.getClass().getSimpleName() + "）");
                    }
                }
            });
        }
    }

    private CompletableFuture<ProvisionResult> ensureModelReady(AuthorizedModel model, ServerSettings settings) {
        if (closed.get()) {
            return CompletableFuture.completedFuture(ProvisionResult.failure("模型同步服务已停用"));
        }
        Path target = managedDir.resolve(model.platformFileName()).normalize();
        String relative = toRelativePosix(ysmAuthRoot, target);
        String ysmId = model.ysmModelId();
        if (!isInsideManagedDir(target) || !ysmId.equals(relative)) {
            return CompletableFuture.completedFuture(ProvisionResult.failure("平台模型目标路径非法"));
        }
        PlatformManifest.ManagedModel existing = manifest.model(model.id());
        if (existing != null) {
            if (!managedPathMatches(existing.relativePath()) || !ysmId.equals(existing.ysmModelId())) {
                return CompletableFuture.completedFuture(ProvisionResult.failure("平台清单路径非法，已拒绝覆盖或清理"));
            }
            if (isManagedFileValid(target, model, existing)) {
                if (!existing.name().equals(model.name()) || !existing.version().equals(model.version())) {
                    manifest.putModel(managedRecord(model, relative, ysmId));
                    try {
                        manifestStore.save(manifest);
                    } catch (IOException ex) {
                        recordError("保存平台模型清单失败（" + ex.getClass().getSimpleName() + "）");
                    }
                }
                return CompletableFuture.completedFuture(ProvisionResult.ready(false));
            }
        } else if (Files.exists(target)) {
            String msg = "目标路径已存在非平台管理的文件，拒绝覆盖（" + relative + "）";
            rememberError("模型 #" + model.id() + "：" + msg);
            log.warn("模型 #" + model.id() + " " + msg);
            return CompletableFuture.completedFuture(ProvisionResult.failure(msg));
        }
        if (!settings.autoDownloadModels()) {
            return CompletableFuture.completedFuture(ProvisionResult.failure("auto_download_models=false，未下载缺失或不一致的模型"));
        }
        String key = model.id() + ":" + model.sha256Hash() + ":" + model.fileSize();
        CompletableFuture<ProvisionResult> promise = new CompletableFuture<>();
        CompletableFuture<ProvisionResult> raced = inFlightDownloads.putIfAbsent(key, promise);
        if (raced != null) {
            return raced;
        }
        Path temp = managedDir.resolve("." + model.platformFileName() + "." + UUID.randomUUID() + ".part");
        CompletableFuture<DownloadOutcome> downloadFuture;
        try {
            downloadFuture = downloader.download(model, target, temp, settings);
            if (downloadFuture == null) {
                downloadFuture = CompletableFuture.completedFuture(DownloadOutcome.failure("下载器未返回结果"));
            }
        } catch (RuntimeException ex) {
            downloadFuture = CompletableFuture.completedFuture(DownloadOutcome.failure("下载启动异常（" + ex.getClass().getSimpleName() + "）"));
        }
        downloadFuture.whenComplete((outcome, error) -> {
            DownloadOutcome safeOutcome = outcome;
            Throwable safeError = error;
            try {
                scheduler.runOnServerThread(() -> completeDownload(key, model, target, relative, ysmId, temp, safeOutcome, safeError, promise));
            } catch (RuntimeException ex) {
                deleteTempQuietly(temp);
                inFlightDownloads.remove(key, promise);
                rememberError("模型 #" + model.id() + " 下载完成回调调度失败：" + ex.getClass().getSimpleName());
                promise.complete(ProvisionResult.failure("下载完成回调调度失败"));
            }
        });
        return promise;
    }

    private boolean isManagedFileValid(Path target, AuthorizedModel desired, PlatformManifest.ManagedModel existing) {
        try {
            if (!Files.isRegularFile(target) || Files.size(target) != desired.fileSize()) {
                return false;
            }
            if (!existing.sha256().equalsIgnoreCase(desired.sha256Hash()) || existing.fileSize() != desired.fileSize()) {
                return false;
            }
            return FileHashes.sha256(target).equalsIgnoreCase(desired.sha256Hash());
        } catch (IOException ex) {
            return false;
        }
    }

    private void completeDownload(
            String key,
            AuthorizedModel model,
            Path target,
            String relative,
            String ysmId,
            Path temp,
            DownloadOutcome outcome,
            Throwable error,
            CompletableFuture<ProvisionResult> promise) {
        boolean keepTemp = false;
        try {
            if (closed.get()) {
                promise.complete(ProvisionResult.failure("模型同步服务已停用"));
                return;
            }
            if (error != null || outcome == null) {
                String msg = "下载回调异常（" + (error == null ? "无结果" : error.getClass().getSimpleName()) + "）";
                recordError("模型 #" + model.id() + " 下载失败：" + msg);
                promise.complete(ProvisionResult.failure(msg));
                return;
            }
            if (!outcome.success()) {
                recordError("模型 #" + model.id() + " 下载失败：" + outcome.message());
                promise.complete(ProvisionResult.failure(outcome.message()));
                return;
            }
            // Defense in depth: re-verify the temp artifact on the server thread before atomically replacing.
            if (!Files.isRegularFile(temp)) {
                promise.complete(ProvisionResult.failure("临时模型文件不存在"));
                rememberError("模型 #" + model.id() + " 临时文件不存在");
                return;
            }
            long size = Files.size(temp);
            if (size != model.fileSize() || size > currentSettings().maxModelSizeBytes()) {
                promise.complete(ProvisionResult.failure("临时模型文件大小校验失败"));
                rememberError("模型 #" + model.id() + " 临时文件大小校验失败");
                return;
            }
            if (!FileHashes.sha256(temp).equalsIgnoreCase(model.sha256Hash())) {
                promise.complete(ProvisionResult.failure("临时模型文件 SHA-256 校验失败"));
                rememberError("模型 #" + model.id() + " 临时文件 SHA-256 校验失败");
                return;
            }
            if (!YsmFileValidator.isValidYsmFile(temp)) {
                promise.complete(ProvisionResult.failure("临时模型文件 YSGP 文件头校验失败"));
                rememberError("模型 #" + model.id() + " 临时文件 YSGP 文件头校验失败");
                return;
            }
            PlatformManifest.ManagedModel existing = manifest.model(model.id());
            if (existing == null && Files.exists(target)) {
                String msg = "目标路径已存在非平台管理的文件，拒绝覆盖（" + relative + "）";
                rememberError("模型 #" + model.id() + "：" + msg);
                promise.complete(ProvisionResult.failure(msg));
                return;
            }
            if (existing != null && (!managedPathMatches(existing.relativePath()) || !ysmId.equals(existing.ysmModelId()))) {
                rememberError("模型 #" + model.id() + " 平台清单路径非法，已拒绝覆盖");
                promise.complete(ProvisionResult.failure("平台清单路径非法，已拒绝覆盖"));
                return;
            }
            try {
                Files.createDirectories(managedDir);
                try {
                    Files.move(temp, target, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
                } catch (AtomicMoveNotSupportedException ex) {
                    Files.move(temp, target, StandardCopyOption.REPLACE_EXISTING);
                }
            } catch (IOException ex) {
                rememberError("模型 #" + model.id() + " 替换目标文件失败，已保留旧文件（" + ex.getClass().getSimpleName() + "）");
                promise.complete(ProvisionResult.failure("替换模型文件失败，已保留旧文件"));
                return;
            }
            manifest.putModel(managedRecord(model, relative, ysmId));
            try {
                manifestStore.save(manifest);
            } catch (IOException ex) {
                recordError("保存平台模型清单失败（" + ex.getClass().getSimpleName() + "）");
            }
            log.info("平台管理模型已就绪 modelId=" + model.id() + " version=" + safe(model.version(), 40)
                    + " ysmId=" + ysmId + " bytes=" + size);
            keepTemp = true; // moved away; temp no longer exists
            promise.complete(ProvisionResult.ready(true));
        } catch (IOException | RuntimeException ex) {
            rememberError("模型 #" + model.id() + " 应用临时文件异常（" + ex.getClass().getSimpleName() + "）");
            promise.complete(ProvisionResult.failure("应用模型文件异常（" + ex.getClass().getSimpleName() + "）"));
        } finally {
            if (!keepTemp) {
                deleteTempQuietly(temp);
            }
            inFlightDownloads.remove(key, promise);
        }
    }

    private PlatformManifest.ManagedModel managedRecord(AuthorizedModel model, String relative, String ysmId) {
        return new PlatformManifest.ManagedModel(
                model.id(),
                model.name(),
                model.version(),
                model.sourceType(),
                model.fileSize(),
                model.sha256Hash().toLowerCase(Locale.ROOT),
                relative,
                ysmId,
                Instant.ofEpochMilli(clock.millis()).toString());
    }

    private void finishProvisioning(PlayerSyncSession session, Map<Long, ProvisionResult> outcomes) {
        finishProvisioning(session, outcomes, currentSettings());
    }

    private void finishProvisioning(
            PlayerSyncSession session, Map<Long, ProvisionResult> outcomes, ServerSettings settings) {
        try {
            if (closed.get()) {
                failSession(session, "模型同步服务已停用");
                return;
            }
            List<AuthorizedModel> readyModels = new ArrayList<>();
            for (AuthorizedModel model : session.desiredValid.values()) {
                ProvisionResult result = outcomes.get(model.id());
                if (result != null && result.ready()) {
                    session.report.ready();
                    if (result.downloaded()) {
                        session.report.downloaded();
                        session.changedFiles = true;
                    } else {
                        session.report.reused();
                    }
                    readyModels.add(model);
                } else {
                    String msg = "模型 #" + model.id() + " 准备失败：" + (result == null ? "无结果" : result.message());
                    session.report.error(msg);
                    rememberError(msg);
                }
            }
            if (!playerStillOnline(session)) {
                String msg = "玩家 " + session.playerName + " 已离线，跳过 YSM 授权/撤销（下次进服或手动 sync 重试）";
                session.report.error(msg);
                rememberError(msg);
                completeWithoutAuth(session, settings);
                return;
            }
            if (!settings.autoAuthEnabled()) {
                session.report.message("auto_auth_enabled=false：跳过 YSM 授权命令");
                completeWithoutAuth(session, settings);
                return;
            }
            PlatformManifest.PlayerGrant grant = manifest.player(session.uuid, session.playerName);
            session.currentGrants = new ArrayList<>(grant.modelIds());
            List<String> stale = new ArrayList<>();
            for (String oldId : session.currentGrants) {
                if (!session.desiredYsmIds.contains(oldId)) {
                    stale.add(oldId);
                }
            }
            for (String oldId : stale) {
                String command = authCommand(session.playerName, "remove", oldId);
                AuthOutcome outcome = dispatchAuth(command);
                if (outcome.success()) {
                    grant.modelIds().remove(oldId);
                    session.report.removedGrant();
                    session.authChanged = true;
                    log.info("已撤销平台管理的 YSM 授权 player=" + session.playerName + " modelId=" + oldId);
                } else {
                    String msg = "撤销平台模型授权失败（" + oldId + "）：" + outcome.message();
                    session.report.error(msg);
                    rememberError(msg);
                }
            }
            if (session.changedFiles && settings.autoReloadEnabled()) {
                session.reloadBeforeAdds = true;
                session.reloadRequestedBeforeAdds = true;
                session.report.reloadRequested();
                reloadCoordinator.request(outcome -> onPreAuthReloadComplete(session, settings, readyModels, outcome));
                return;
            }
            if (session.changedFiles && !settings.autoReloadEnabled()) {
                String msg = "auto_reload_enabled=false：模型文件已写入/替换但未执行 YSM 重载，新模型需服主手动 /ysm model reload";
                session.report.message(msg);
                rememberError(msg);
            }
            performAddsAndFinalize(session, settings, readyModels);
        } catch (RuntimeException ex) {
            failSession(session, "模型同步处理异常（" + ex.getClass().getSimpleName() + "）");
        }
    }

    private void onPreAuthReloadComplete(
            PlayerSyncSession session, ServerSettings settings, List<AuthorizedModel> readyModels, ReloadOutcome outcome) {
        try {
            if (closed.get()) {
                failSession(session, "模型同步服务已停用");
                return;
            }
            if (!outcome.success()) {
                String msg = "YSM 重载失败，已跳过新模型授权：" + outcome.message();
                session.report.error(msg);
                rememberError(msg);
                finalizeSync(session, settings, true);
                return;
            }
            session.report.message("YSM 模型已刷新");
            performAddsAndFinalize(session, settings, readyModels);
        } catch (RuntimeException ex) {
            failSession(session, "模型同步收尾异常（" + ex.getClass().getSimpleName() + "）");
        }
    }

    private void performAddsAndFinalize(
            PlayerSyncSession session, ServerSettings settings, List<AuthorizedModel> readyModels) {
        if (!playerStillOnline(session)) {
            String msg = "玩家 " + session.playerName + " 在同步完成前离线，未执行 YSM 授权（下次进服或手动 sync 重试）";
            session.report.error(msg);
            rememberError(msg);
            finalizeSync(session, settings, false, false);
            return;
        }
        PlatformManifest.PlayerGrant grant = manifest.player(session.uuid, session.playerName);
        for (AuthorizedModel model : readyModels) {
            String ysmId = model.ysmModelId();
            String command = authCommand(session.playerName, "add", ysmId);
            AuthOutcome outcome = dispatchAuth(command);
            if (outcome.success()) {
                grant.modelIds().add(ysmId);
                session.report.addedGrant();
                session.authChanged = true;
                log.info("已自动授予平台管理的 YSM 授权 player=" + session.playerName + " modelId=" + ysmId);
            } else {
                String msg = "自动授权失败：模型 #" + model.id() + "（" + outcome.message() + "）";
                session.report.error(msg);
                rememberError(msg);
            }
        }
        finalizeSync(session, settings, session.reloadBeforeAdds);
    }

    private void finalizeSync(PlayerSyncSession session, ServerSettings settings, boolean reloadAlreadyDone) {
        finalizeSync(session, settings, reloadAlreadyDone, true);
    }

    private void finalizeSync(
            PlayerSyncSession session, ServerSettings settings, boolean reloadAlreadyDone, boolean allowCleanup) {
        boolean removedAny = allowCleanup ? cleanupUnreferenced(session.report, settings, session.desiredValid.keySet()) : false;
        manifest.removePlayerIfEmpty(session.uuid);
        try {
            manifestStore.save(manifest);
        } catch (IOException ex) {
            String msg = "保存平台模型清单失败（" + ex.getClass().getSimpleName() + "）";
            session.report.error(msg);
            recordError(msg);
        }
        boolean needReload = settings.autoReloadEnabled()
                && !reloadAlreadyDone
                && (removedAny || session.authChanged);
        if (needReload) {
            session.report.reloadRequested();
            reloadCoordinator.request(outcome -> {
                if (outcome.success()) {
                    session.report.message("YSM 模型已刷新");
                } else {
                    String msg = "YSM 重载失败：" + outcome.message();
                    session.report.error(msg);
                    rememberError(msg);
                }
                finishSession(session);
            });
        } else {
            finishSession(session);
        }
    }

    private void completeWithoutAuth(PlayerSyncSession session, ServerSettings settings) {
        if (session.changedFiles && !settings.autoReloadEnabled()) {
            String msg = "auto_reload_enabled=false：模型文件已写入/替换但未执行 YSM 重载，需服主手动 /ysm model reload";
            session.report.message(msg);
            rememberError(msg);
        }
        boolean needReload = session.changedFiles && settings.autoReloadEnabled();
        if (needReload) {
            session.reloadRequestedBeforeAdds = true;
            session.report.reloadRequested();
            reloadCoordinator.request(outcome -> {
                if (outcome.success()) {
                    session.report.message("YSM 模型已刷新");
                } else {
                    String msg = "YSM 重载失败：" + outcome.message();
                    session.report.error(msg);
                    rememberError(msg);
                }
                finishSession(session);
            });
        } else {
            finishSession(session);
        }
    }

    private void finishSession(PlayerSyncSession session) {
        activeSessions.decrementAndGet();
        SyncReport report = session.report.build();
        if (!report.success()) {
            log.warn("模型同步完成但存在错误 player=" + session.playerName + " " + report.summary());
        } else {
            log.info("模型同步完成 player=" + session.playerName + " " + report.summary());
        }
        session.promise.complete(report);
    }

    private void failSession(PlayerSyncSession session, String safeMessage) {
        activeSessions.updateAndGet(value -> Math.max(0, value - 1));
        rememberError(safeMessage);
        log.warn("模型同步失败 player=" + session.playerName + " 原因=" + safeMessage);
        session.promise.complete(new SyncReport(
                false,
                session.report.desiredCount(),
                session.report.readyCount(),
                session.report.downloadedCount(),
                session.report.reusedCount(),
                session.report.removedFilesCount(),
                session.report.addedGrantsCount(),
                session.report.removedGrantsCount(),
                session.report.errorCount() + 1,
                false,
                safeMessage,
                List.of(safeMessage)));
    }

    /** Removes only manifest-owned files under auth/ysm-platform/ that no platform grant references (unless configured to keep). */
    private boolean cleanupUnreferenced(SyncReport.Builder report, ServerSettings settings, Set<Long> protectedPlatformIds) {
        if (settings.keepUnreferencedModels()) {
            return false;
        }
        boolean removedAny = false;
        for (PlatformManifest.ManagedModel model : new ArrayList<>(manifest.models())) {
            if (protectedPlatformIds.contains(model.platformId())) {
                continue;
            }
            if (manifest.isReferenced(model.ysmModelId())) {
                continue;
            }
            if (!managedPathMatches(model.relativePath())) {
                String msg = "平台清单路径非法，已跳过清理 modelId=" + model.platformId();
                report.error(msg);
                recordError(msg);
                continue;
            }
            Path target = resolveManagedPath(model.relativePath());
            if (target == null) {
                String msg = "平台清单路径越界，已跳过清理 modelId=" + model.platformId();
                report.error(msg);
                recordError(msg);
                continue;
            }
            if (Files.exists(target)) {
                try {
                    Files.delete(target);
                    report.removedFile();
                    removedAny = true;
                    log.info("已清理无平台授权引用的管理模型文件 modelId=" + model.platformId() + " ysmId=" + model.ysmModelId());
                } catch (IOException ex) {
                    String msg = "清理平台管理模型文件失败 modelId=" + model.platformId() + "（" + ex.getClass().getSimpleName() + "）";
                    report.error(msg);
                    recordError(msg);
                    continue;
                }
            }
            manifest.removeModel(model.platformId());
        }
        return removedAny;
    }

    private boolean playerStillOnline(PlayerSyncSession session) {
        OnlinePlayer online = host.findOnlinePlayer(session.playerName);
        return online != null && session.uuid.equals(online.uuid());
    }

    private AuthOutcome dispatchAuth(String command) {
        List<String> feedback = new CopyOnWriteArrayList<>();
        int code;
        try {
            code = ysm.dispatch(command, feedback);
        } catch (RuntimeException ex) {
            return new AuthOutcome(false, "命令执行异常（" + ex.getClass().getSimpleName() + "）");
        }
        String text = formatFeedback(feedback);
        if (code <= 0) {
            return new AuthOutcome(false, text.isEmpty() ? "命令未执行（结果 0）" : text);
        }
        if (isErrorFeedback(text)) {
            return new AuthOutcome(false, text);
        }
        return new AuthOutcome(true, text);
    }

    private static String authCommand(String playerName, String action, String ysmModelId) {
        return "ysm auth " + playerName + " " + action + " " + quoteArgument(ysmModelId);
    }

    static String quoteArgument(String value) {
        return "\"" + value.replace("\\", "\\\\").replace("\"", "\\\"") + "\"";
    }

    private static boolean isErrorFeedback(String text) {
        if (text == null || text.isBlank()) {
            return false;
        }
        String lower = text.toLowerCase(Locale.ROOT);
        String[] markers = {
            "not exist",
            "不存在",
            "no player was found",
            "没有找到",
            "unknown or incomplete command",
            "unknown command",
            "incorrect argument",
            "expected whitespace",
            "incomplete command",
            "permission",
            "权限",
            "not allowed",
            "reloading task failed",
            "reload failed",
            "重载模型失败",
            "reloading task in progress",
            "已有其它重载任务",
            "exception",
            "invalid"
        };
        for (String marker : markers) {
            if (lower.contains(marker)) {
                return true;
            }
        }
        return false;
    }

    private static boolean isReloadSuccess(String text) {
        String lower = text.toLowerCase(Locale.ROOT);
        return lower.contains("all models have been reloaded")
                || lower.contains("successfully distributed models")
                || lower.contains("成功重载模型")
                || lower.contains("成功同步模型");
    }

    private static boolean isReloadBusy(String text) {
        String lower = text.toLowerCase(Locale.ROOT);
        return lower.contains("another reloading task in progress")
                || lower.contains("已有其它重载任务正在进行")
                || lower.contains("reloading task in progress");
    }

    private static boolean isReloadFailure(String text) {
        String lower = text.toLowerCase(Locale.ROOT);
        return lower.contains("reloading task failed")
                || lower.contains("reload failed")
                || lower.contains("重载模型失败")
                || lower.contains("synchronization task failed")
                || lower.contains("同步模型失败")
                || lower.contains("unknown or incomplete command")
                || lower.contains("unknown command");
    }

    static String formatFeedback(Collection<String> feedback) {
        StringBuilder joined = new StringBuilder();
        for (String line : feedback) {
            if (line == null || line.isBlank()) {
                continue;
            }
            if (joined.length() > 0) {
                joined.append(" | ");
            }
            joined.append(line.trim());
        }
        String noColors = joined.toString().replaceAll("(?i)§[0-9a-fk-or]", "");
        return TextSanitizer.clean(noColors, 300);
    }

    private Path resolveManagedPath(String relativePath) {
        if (!managedPathMatches(relativePath)) {
            return null;
        }
        Path resolved = ysmAuthRoot.resolve(relativePath).normalize();
        return isInsideManagedDir(resolved) ? resolved : null;
    }

    private boolean managedPathMatches(String relativePath) {
        if (relativePath == null || relativePath.isBlank() || relativePath.contains("\\") || relativePath.startsWith("/")) {
            return false;
        }
        if (relativePath.contains("..")) {
            return false;
        }
        // Only direct files in auth/ysm-platform/ named platform-<numeric id>.ysm are platform-managed.
        if (!relativePath.startsWith(PLATFORM_DIR_NAME + "/")) {
            return false;
        }
        String name = relativePath.substring(PLATFORM_DIR_NAME.length() + 1);
        if (!name.matches("platform-\\d+\\.ysm")) {
            return false;
        }
        Path resolved = ysmAuthRoot.resolve(relativePath).normalize();
        return isInsideManagedDir(resolved);
    }

    private boolean isInsideManagedDir(Path path) {
        return path != null && !path.equals(managedDir) && path.startsWith(managedDir);
    }

    private String toRelativePosix(Path root, Path path) {
        return root.relativize(path).toString().replace('\\', '/');
    }

    @Override
    public CompletableFuture<SyncReport> rescanManaged() {
        CompletableFuture<SyncReport> promise = new CompletableFuture<>();
        if (closed.get()) {
            promise.complete(SyncReport.failure("模型同步服务已停用"));
            return promise;
        }
        activePromises.add(promise);
        promise.whenComplete((report, error) -> activePromises.remove(promise));
        try {
            scheduler.runOnServerThread(() -> doRescan(promise));
        } catch (RuntimeException ex) {
            promise.complete(SyncReport.failure("重扫任务调度失败（" + ex.getClass().getSimpleName() + "）"));
        }
        return promise;
    }

    private void doRescan(CompletableFuture<SyncReport> promise) {
        if (closed.get()) {
            promise.complete(SyncReport.failure("模型同步服务已停用"));
            return;
        }
        if (!initialized.get()) {
            initialize();
        }
        ServerSettings settings = currentSettings();
        SyncReport.Builder report = new SyncReport.Builder();
        Collection<PlatformManifest.ManagedModel> snapshot = manifest.models();
        report.desired(snapshot.size());
        boolean manifestChanged = false;
        if (!ysm.isAvailable()) {
            report.message("未检测到 YSM 模组，仅重扫平台清单与文件");
        }
        for (PlatformManifest.ManagedModel managed : snapshot) {
            Path target = resolveManagedPath(managed.relativePath());
            if (target == null) {
                String msg = "平台清单路径非法，已跳过 modelId=" + managed.platformId();
                report.error(msg);
                recordError(msg);
                continue;
            }
            if (!Files.isRegularFile(target)) {
                String msg = "平台管理模型文件缺失 modelId=" + managed.platformId() + "（已移除清单项，下次同步可重新下载）";
                report.error(msg);
                rememberError(msg);
                manifest.removeModel(managed.platformId());
                manifestChanged = true;
                continue;
            }
            try {
                long size = Files.size(target);
                String hash = FileHashes.sha256(target);
                if (size != managed.fileSize() || !hash.equalsIgnoreCase(managed.sha256())) {
                    String msg = "平台管理模型文件校验失败（大小或 SHA-256 不一致） modelId=" + managed.platformId();
                    report.error(msg);
                    rememberError(msg);
                    continue;
                }
            } catch (IOException ex) {
                String msg = "无法校验平台管理模型文件 modelId=" + managed.platformId() + "（" + ex.getClass().getSimpleName() + "）";
                report.error(msg);
                rememberError(msg);
                continue;
            }
            report.ready();
            if (settings.keepUnreferencedModels() || manifest.isReferenced(managed.ysmModelId())) {
                continue;
            }
            try {
                Files.deleteIfExists(target);
                manifest.removeModel(managed.platformId());
                manifestChanged = true;
                report.removedFile();
                log.info("rescan 已清理无平台授权引用的管理模型文件 modelId=" + managed.platformId());
            } catch (IOException ex) {
                String msg = "清理平台管理模型文件失败 modelId=" + managed.platformId() + "（" + ex.getClass().getSimpleName() + "）";
                report.error(msg);
                rememberError(msg);
            }
        }
        if (manifestChanged) {
            try {
                manifestStore.save(manifest);
            } catch (IOException ex) {
                String msg = "保存平台模型清单失败（" + ex.getClass().getSimpleName() + "）";
                report.error(msg);
                recordError(msg);
            }
        }
        boolean removedAny = report.removedFilesCount() > 0;
        if (removedAny && settings.autoReloadEnabled() && ysm.isAvailable()) {
            report.reloadRequested();
            reloadCoordinator.request(outcome -> {
                if (outcome.success()) {
                    report.message("YSM 模型已刷新");
                } else {
                    String msg = "YSM 重载失败：" + outcome.message();
                    report.error(msg);
                    rememberError(msg);
                }
                SyncReport built = report.build();
                log.info("rescan 完成 " + built.summary());
                promise.complete(built);
            });
            return;
        }
        if (removedAny && !settings.autoReloadEnabled()) {
            report.message("auto_reload_enabled=false：已删除文件但未执行 YSM 重载，需服主手动 /ysm model reload");
        }
        if (removedAny && !ysm.isAvailable()) {
            report.message("YSM 未加载，无法执行 /ysm model reload；文件删除将在 YSM 加载/重载后生效");
        }
        SyncReport built = report.build();
        log.info("rescan 完成 " + built.summary());
        promise.complete(built);
    }

    @Override
    public ModelSyncStatus statusSnapshot() {
        List<String> errors;
        synchronized (recentErrors) {
            errors = new ArrayList<>(recentErrors);
        }
        return new ModelSyncStatus(
                ysm.isAvailable(),
                ysm.version(),
                manifest.modelCount(),
                manifest.totalGrants(),
                reloadCoordinator.pendingWaiterCount(),
                reloadCoordinator.isInProgress(),
                activeSessions.get(),
                errors);
    }

    private void rememberError(String message) {
        String safe = TextSanitizer.clean(message == null ? "未知错误" : message, 200);
        if (safe.isEmpty()) {
            safe = "未知错误";
        }
        synchronized (recentErrors) {
            recentErrors.addLast(safe);
            while (recentErrors.size() > MAX_RECENT_ERRORS) {
                recentErrors.removeFirst();
            }
        }
    }

    private void recordError(String message) {
        String safe = message == null ? "未知错误" : message;
        log.warn(safe);
        rememberError(safe);
    }

    private static String safe(String value, int max) {
        return TextSanitizer.clean(value == null ? "" : value, max);
    }

    private static void deleteTempQuietly(Path temp) {
        if (temp == null) {
            return;
        }
        try {
            Files.deleteIfExists(temp);
        } catch (IOException ignored) {
            // temp files are never treated as managed artifacts
        }
    }

    @Override
    public void close() {
        if (!closed.compareAndSet(false, true)) {
            return;
        }
        reloadCoordinator.close();
        for (CompletableFuture<SyncReport> promise : new ArrayList<>(activePromises)) {
            promise.complete(SyncReport.failure("模型同步服务已停用（模组关闭或配置重载）"));
        }
        activePromises.clear();
        for (Map.Entry<String, CompletableFuture<ProvisionResult>> entry : inFlightDownloads.entrySet()) {
            entry.getValue().complete(ProvisionResult.failure("模型同步服务已停用"));
        }
        inFlightDownloads.clear();
        try {
            downloader.close();
        } finally {
            scheduler.close();
        }
    }

    /**
     * Coalesces reload requests from multiple players/models/batches into one YSM /ysm model reload.
     * YSM 2.6.5 reload is asynchronous (starting feedback then completion later); auth commands are only run by
     * callers after completion so newly placed model ids exist in YSM's server model registry.
     */
    private final class ReloadCoordinator {
        private final List<ReloadCallback> pendingCallbacks = new ArrayList<>();
        private List<ReloadCallback> currentCallbacks = new ArrayList<>();
        private CopyOnWriteArrayList<String> currentFeedback;
        private boolean inProgress;
        private boolean debounceScheduled;
        private boolean pollScheduled;
        private long batchDeadlineMillis;
        private long reloadDeadlineMillis;
        private long pollToken;

        boolean isInProgress() {
            return inProgress;
        }

        int pendingWaiterCount() {
            return pendingCallbacks.size() + (inProgress ? currentCallbacks.size() : 0);
        }

        void request(ReloadCallback callback) {
            if (closed.get()) {
                callback.onComplete(new ReloadOutcome(false, "模型同步服务已停用"));
                return;
            }
            pendingCallbacks.add(callback);
            if (inProgress) {
                return;
            }
            scheduleDispatch();
        }

        private void scheduleDispatch() {
            if (debounceScheduled || inProgress || closed.get() || pendingCallbacks.isEmpty()) {
                return;
            }
            debounceScheduled = true;
            long delay = Math.max(0, currentSettings().reloadDebounceMs());
            try {
                scheduler.runLaterOnServerThread(this::dispatchPending, delay);
            } catch (RuntimeException ex) {
                debounceScheduled = false;
                failPending("无法调度 YSM 重载（" + ex.getClass().getSimpleName() + "）");
            }
        }

        private void dispatchPending() {
            debounceScheduled = false;
            if (closed.get()) {
                failPending("模型同步服务已停用");
                return;
            }
            if (inProgress || pendingCallbacks.isEmpty()) {
                return;
            }
            if (!ysm.isAvailable()) {
                failPending("未检测到 YSM 模组（yes_steve_model 2.6.5），无法刷新模型");
                return;
            }
            inProgress = true;
            currentCallbacks = new ArrayList<>(pendingCallbacks);
            pendingCallbacks.clear();
            currentFeedback = new CopyOnWriteArrayList<>();
            long now = clock.millis();
            long timeoutMs = Math.max(5, currentSettings().reloadTimeoutSeconds()) * 1000L;
            if (batchDeadlineMillis == 0L) {
                batchDeadlineMillis = now + timeoutMs;
            }
            reloadDeadlineMillis = now + timeoutMs;
            pollToken++;
            int code;
            try {
                code = ysm.dispatch("ysm model reload", currentFeedback);
            } catch (RuntimeException ex) {
                finishReload(false, "YSM 重载命令执行异常（" + ex.getClass().getSimpleName() + "）");
                return;
            }
            String feedback = formatFeedback(currentFeedback);
            if (isReloadBusy(feedback)) {
                handleBusy();
                return;
            }
            if (code <= 0 || isReloadFailure(feedback)) {
                finishReload(false, feedback.isEmpty() ? "YSM 重载命令未执行（结果 " + code + "）" : feedback);
                return;
            }
            if (isReloadSuccess(feedback)) {
                finishReload(true, feedback);
                return;
            }
            log.info("已请求 YSM 原生重载（ysm model reload）："
                    + (feedback.isEmpty() ? "等待完成反馈" : safe(feedback, 160)));
            schedulePoll();
        }

        private void schedulePoll() {
            if (pollScheduled || !inProgress) {
                return;
            }
            pollScheduled = true;
            long token = pollToken;
            try {
                scheduler.runLaterOnServerThread(() -> pollReload(token), 100L);
            } catch (RuntimeException ex) {
                pollScheduled = false;
                finishReload(false, "等待 YSM 重载反馈调度失败（" + ex.getClass().getSimpleName() + "）");
            }
        }

        private void pollReload(long token) {
            if (token != pollToken || !inProgress) {
                return;
            }
            pollScheduled = false;
            if (closed.get()) {
                finishReload(false, "模型同步服务已停用");
                return;
            }
            String feedback = formatFeedback(currentFeedback);
            if (isReloadBusy(feedback)) {
                handleBusy();
                return;
            }
            if (isReloadFailure(feedback)) {
                finishReload(false, feedback);
                return;
            }
            if (isReloadSuccess(feedback)) {
                finishReload(true, feedback);
                return;
            }
            if (clock.millis() >= reloadDeadlineMillis) {
                finishReload(false, "等待 YSM 重载完成反馈超时（" + currentSettings().reloadTimeoutSeconds() + "s）");
                return;
            }
            schedulePoll();
        }

        private void handleBusy() {
            // YSM has another reload running: merge these waiters back at the front and retry until batch deadline.
            pendingCallbacks.addAll(0, currentCallbacks);
            currentCallbacks = new ArrayList<>();
            currentFeedback = new CopyOnWriteArrayList<>();
            inProgress = false;
            pollScheduled = false;
            pollToken++;
            long now = clock.millis();
            if (now >= batchDeadlineMillis) {
                batchDeadlineMillis = 0L;
                reloadDeadlineMillis = 0L;
                failPending("YSM 正在执行其它重载任务，等待超时");
                return;
            }
            log.info("YSM 正在执行其它重载任务，稍后合并重试本次刷新");
            debounceScheduled = true;
            long retryDelay = Math.max(250L, Math.min(1000L, currentSettings().reloadDebounceMs()));
            try {
                scheduler.runLaterOnServerThread(this::dispatchPending, retryDelay);
            } catch (RuntimeException ex) {
                debounceScheduled = false;
                failPending("重试 YSM 重载调度失败（" + ex.getClass().getSimpleName() + "）");
            }
        }

        private void finishReload(boolean success, String message) {
            inProgress = false;
            pollScheduled = false;
            pollToken++;
            List<ReloadCallback> callbacks = currentCallbacks;
            currentCallbacks = new ArrayList<>();
            currentFeedback = null;
            batchDeadlineMillis = 0L;
            reloadDeadlineMillis = 0L;
            String safeMessage = safe(message, 240);
            if (safeMessage.isEmpty()) {
                safeMessage = success ? "YSM 重载完成" : "YSM 重载失败";
            }
            if (!success) {
                log.warn("YSM 重载未成功：" + safeMessage);
                rememberError("YSM 重载失败：" + safeMessage);
            } else {
                log.info("YSM 重载完成：" + safeMessage);
            }
            ReloadOutcome outcome = new ReloadOutcome(success, safeMessage);
            for (ReloadCallback callback : callbacks) {
                try {
                    callback.onComplete(outcome);
                } catch (RuntimeException ex) {
                    recordError("重载回调处理异常（" + ex.getClass().getSimpleName() + "）");
                }
            }
            if (!closed.get() && !pendingCallbacks.isEmpty()) {
                scheduleDispatch();
            }
        }

        private void failPending(String message) {
            List<ReloadCallback> callbacks = new ArrayList<>(pendingCallbacks);
            pendingCallbacks.clear();
            if (!currentCallbacks.isEmpty()) {
                callbacks.addAll(0, currentCallbacks);
                currentCallbacks = new ArrayList<>();
            }
            inProgress = false;
            debounceScheduled = false;
            pollScheduled = false;
            pollToken++;
            currentFeedback = null;
            batchDeadlineMillis = 0L;
            reloadDeadlineMillis = 0L;
            String safeMessage = safe(message, 240);
            ReloadOutcome outcome = new ReloadOutcome(false, safeMessage);
            for (ReloadCallback callback : callbacks) {
                try {
                    callback.onComplete(outcome);
                } catch (RuntimeException ex) {
                    recordError("重载失败回调处理异常（" + ex.getClass().getSimpleName() + "）");
                }
            }
        }

        void close() {
            failPending("模型同步服务已停用");
        }
    }
}
