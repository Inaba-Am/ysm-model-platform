package com.yesmodel.platform.client.core;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.stream.Stream;

/**
 * 模型同步核心（与 Minecraft 解耦，可完整单元测试）：
 *
 * <ol>
 *   <li>拉取结果与本地清单对比：相同（SHA-256 + 大小）直接跳过，只改名的做本地重命名；</li>
 *   <li>新增 / 内容变化：下载到平台管理目录内的 {@code .tmp/*.part} 临时文件（非 .ysm 扩展名，
 *       YSM 递归扫描不会加载半成品）；</li>
 *   <li>校验类型（YSGP 文件头）、大小、SHA-256，任一失败：删除临时文件，保留旧模型与旧清单；</li>
 *   <li>校验通过才原子替换到最终 {@code <id>-<name>.ysm}，旧文件名不同则删除旧文件；</li>
 *   <li>平台下发列表中已不存在的模型（撤销 / 删除 / 过期）：只删除清单记录过的平台管理文件；</li>
 *   <li>每个玩家目录最终只保留各模型当前生效版本（旧版本文件不保留）。</li>
 * </ol>
 */
public final class ModelSynchronizer {
    private ModelSynchronizer() {
    }

    public interface Downloader {
        /**
         * 把模型下载到指定的临时文件。只有完整写入后才正常返回；任何失败抛异常。
         * 实现方不得直接写最终文件。
         */
        void download(RemoteModel model, Path tempFile, ProgressCallback progress) throws Exception;
    }

    public interface ProgressCallback {
        void onProgress(long downloaded, long total);
    }

    public static final class Failure {
        public final long modelId;
        public final String name;
        public final String reason;
        public final boolean oldVersionKept;

        public Failure(long modelId, String name, String reason, boolean oldVersionKept) {
            this.modelId = modelId;
            this.name = name;
            this.reason = reason;
            this.oldVersionKept = oldVersionKept;
        }
    }

    public static final class Removed {
        public final long modelId;
        public final String name;

        public Removed(long modelId, String name) {
            this.modelId = modelId;
            this.name = name;
        }
    }

    public static final class SyncOutcome {
        public final List<RemoteModel> installed = new ArrayList<>();
        public final List<RemoteModel> updated = new ArrayList<>();
        public final List<RemoteModel> unchanged = new ArrayList<>();
        public final List<Removed> removed = new ArrayList<>();
        public final List<Failure> failed = new ArrayList<>();

        public boolean changed() {
            return !installed.isEmpty() || !updated.isEmpty() || !removed.isEmpty();
        }
    }

    /**
     * 执行一次同步。单个模型的下载 / 校验失败只记入 {@link SyncOutcome#failed}，不影响其它模型；
     * 只有本地状态文件写入失败等致命问题才抛出 {@link IOException}。
     *
     * @param managedDir     该玩家的平台管理目录（{@code <YSM 模型目录>/ysm-platform/<uuid>}）
     * @param state          该玩家的同步状态（就地更新）
     * @param store          状态持久化
     * @param remoteModels   {@code GET /api/models/mine} 的结果
     * @param downloader     下载实现
     * @param progress       进度回调（可空）
     * @param now            当前时间 epoch 毫秒
     * @param maxDownloadBytes 允许的最大模型字节数
     */
    public static SyncOutcome sync(Path managedDir, PlayerState state, PlayerStateStore store,
                                   List<RemoteModel> remoteModels, Downloader downloader,
                                   ProgressCallback progress, long now, long maxDownloadBytes) throws IOException {
        SyncOutcome outcome = new SyncOutcome();
        Path dir = managedDir.toAbsolutePath().normalize();
        Files.createDirectories(dir);
        Path tmpDir = dir.resolve(PlayerState.TMP_DIR);
        Files.createDirectories(tmpDir);
        cleanTmpDir(tmpDir);

        // 先重试上次删除失败的旧文件（只针对平台自己记录的文件）
        if (!state.staleFiles.isEmpty()) {
            Iterator<String> staleIt = state.staleFiles.iterator();
            boolean changed = false;
            while (staleIt.hasNext()) {
                String relative = staleIt.next();
                try {
                    Files.deleteIfExists(SafeFiles.resolveInside(dir, relative));
                    staleIt.remove();
                    changed = true;
                } catch (IOException | RuntimeException ignored) {
                    // 仍被占用：保留记录，下次同步再试
                }
            }
            if (changed) {
                store.save(state);
            }
        }

        Map<Long, RemoteModel> remoteById = new LinkedHashMap<>();
        for (RemoteModel model : remoteModels) {
            if (model == null) {
                continue;
            }
            if (remoteById.containsKey(model.id())) {
                outcome.failed.add(new Failure(model.id(), model.displayName(), "平台返回了重复的模型 ID", false));
                continue;
            }
            remoteById.put(model.id(), model);
            synchronizeOne(dir, tmpDir, state, store, model, outcome, downloader, progress, now, maxDownloadBytes);
        }

        // 平台下发列表中已不存在的模型：撤销 / 删除 / 过期 → 只清理平台管理目录中记录过的文件
        Iterator<Map.Entry<Long, PlayerState.InstalledModel>> it = state.installed.entrySet().iterator();
        while (it.hasNext()) {
            Map.Entry<Long, PlayerState.InstalledModel> entry = it.next();
            if (remoteById.containsKey(entry.getKey())) {
                continue;
            }
            PlayerState.InstalledModel installed = entry.getValue();
            try {
                Path path = SafeFiles.resolveInside(dir, installed.fileName);
                Files.deleteIfExists(path);
                it.remove();
                outcome.removed.add(new Removed(installed.modelId, installed.name == null ? ("#" + installed.modelId) : installed.name));
                store.save(state);
            } catch (IOException | RuntimeException e) {
                outcome.failed.add(new Failure(installed.modelId,
                        installed.name == null ? ("#" + installed.modelId) : installed.name,
                        "已撤销 / 删除，但清理平台管理目录中的文件失败：" + PlatformApiClient.shortReason(e), true));
            }
        }

        deleteIfEmpty(tmpDir);
        return outcome;
    }

    private static void synchronizeOne(Path dir, Path tmpDir, PlayerState state, PlayerStateStore store,
                                       RemoteModel model, SyncOutcome outcome, Downloader downloader,
                                       ProgressCallback progress, long now, long maxDownloadBytes) throws IOException {
        PlayerState.InstalledModel previous = state.installed.get(model.id());
        boolean hadOldFile = false;
        if (previous != null && previous.fileName != null) {
            try {
                Path oldPath = SafeFiles.resolveInside(dir, previous.fileName);
                hadOldFile = Files.isRegularFile(oldPath) && Files.size(oldPath) == previous.fileSize;
            } catch (RuntimeException | IOException ignored) {
                hadOldFile = false;
            }
        }

        String metadataError = validateMetadata(model, maxDownloadBytes);
        if (metadataError != null) {
            outcome.failed.add(new Failure(model.id(), model.displayName(), metadataError, hadOldFile));
            return;
        }

        String finalName = SafeFiles.managedFileName(model.id(), model.name());
        Path finalPath = SafeFiles.resolveInside(dir, finalName);

        boolean contentMatches = previous != null
                && model.sha256Hash().equalsIgnoreCase(previous.sha256Hash)
                && model.fileSize() == previous.fileSize;
        if (contentMatches && hadOldFile) {
            if (finalName.equals(previous.fileName)) {
                if (!finalName.equals(previous.name)) {
                    previous.name = model.name();
                }
                outcome.unchanged.add(model);
                return;
            }
            // 内容没变、只是模型改名：本地重命名，无需重新下载
            try {
                Path oldPath = SafeFiles.resolveInside(dir, previous.fileName);
                SafeFiles.replaceFile(oldPath, finalPath, tmpDir);
                previous.fileName = finalName;
                previous.name = model.name();
                previous.installedAt = now;
                previous.sourceType = model.sourceType();
                store.save(state);
                outcome.updated.add(model);
            } catch (IOException | RuntimeException e) {
                outcome.failed.add(new Failure(model.id(), model.displayName(),
                        "重命名本地模型失败（旧版本已保留）：" + PlatformApiClient.shortReason(e), true));
            }
            return;
        }

        Path tempFile = tmpDir.resolve(model.id() + "-" + now + "-" + Long.toHexString(System.nanoTime()) + ".part");
        try {
            downloader.download(model, tempFile, progress);
        } catch (Exception e) {
            deleteQuietly(tempFile);
            outcome.failed.add(new Failure(model.id(), model.displayName(),
                    "下载失败：" + PlatformApiClient.shortReason(e), hadOldFile));
            return;
        }

        String verifyError = verifyDownloaded(tempFile, model, maxDownloadBytes);
        if (verifyError != null) {
            deleteQuietly(tempFile);
            outcome.failed.add(new Failure(model.id(), model.displayName(), verifyError, hadOldFile));
            return;
        }

        try {
            SafeFiles.replaceFile(tempFile, finalPath, tmpDir);
        } catch (IOException e) {
            deleteQuietly(tempFile);
            outcome.failed.add(new Failure(model.id(), model.displayName(),
                    "替换模型文件失败（旧版本已保留）：" + PlatformApiClient.shortReason(e), hadOldFile));
            return;
        }

        // 替换成功。旧文件名不同（内容更新且名称变化）时删除旧文件；删不掉就记入 staleFiles 下次重试。
        if (previous != null && previous.fileName != null && !previous.fileName.equals(finalName)) {
            try {
                Files.deleteIfExists(SafeFiles.resolveInside(dir, previous.fileName));
            } catch (IOException | RuntimeException e) {
                if (!state.staleFiles.contains(previous.fileName)) {
                    state.staleFiles.add(previous.fileName);
                }
            }
        }
        PlayerState.InstalledModel fresh = new PlayerState.InstalledModel(model.id(), finalName, model.name(),
                model.sha256Hash().toLowerCase(Locale.ROOT), model.fileSize(), model.sourceType(), now);
        state.installed.put(model.id(), fresh);
        store.save(state);
        if (previous == null) {
            outcome.installed.add(model);
        } else {
            outcome.updated.add(model);
        }
    }

    /** 校验元数据是否足以安全下载：必须有合法 SHA-256、正的大小、已知来源类型，且不超过客户端上限。 */
    public static String validateMetadata(RemoteModel model, long maxDownloadBytes) {
        if (model.id() <= 0) {
            return "平台返回的模型 ID 不合法";
        }
        String type = model.sourceType();
        if (!"upload".equals(type) && !"url".equals(type)) {
            return "不支持的模型来源类型：" + type;
        }
        if (!Sha256.isSha256Hex(model.sha256Hash())) {
            return "平台返回的模型元数据不完整（缺少有效的 SHA-256）";
        }
        if (model.fileSize() <= 0) {
            return "平台返回的模型元数据不完整（缺少文件大小）";
        }
        if (model.fileSize() > maxDownloadBytes) {
            return "模型大小（" + model.fileSize() + " 字节）超过客户端上限（" + maxDownloadBytes + " 字节）";
        }
        return null;
    }

    /**
     * 下载后校验：大小 → SHA-256 → 类型（YSGP 文件头）。
     *
     * @return null 表示全部通过；否则返回可展示的失败原因
     */
    public static String verifyDownloaded(Path file, RemoteModel model, long maxDownloadBytes) {
        if (!Files.isRegularFile(file)) {
            return "下载失败：未生成临时文件";
        }
        try {
            long size = Files.size(file);
            if (size <= 0) {
                return "下载校验失败：文件为空";
            }
            if (size > maxDownloadBytes) {
                return "下载校验失败：文件超过客户端大小上限";
            }
            if (size != model.fileSize()) {
                return "下载校验失败：文件大小不符（期望 " + model.fileSize() + " 字节，实际 " + size + " 字节）";
            }
            String actualHash = Sha256.ofFile(file);
            if (!actualHash.equalsIgnoreCase(model.sha256Hash())) {
                return "下载校验失败：SHA-256 不符";
            }
            if (!YsmFileValidator.isValid(file)) {
                return "下载校验失败：不是有效的 YSM 模型文件（YSGP 文件头校验未通过）";
            }
            return null;
        } catch (IOException e) {
            return "下载校验失败：读取临时文件出错（" + PlatformApiClient.shortReason(e) + "）";
        }
    }

    private static void cleanTmpDir(Path tmpDir) {
        if (!Files.isDirectory(tmpDir)) {
            return;
        }
        try (Stream<Path> entries = Files.list(tmpDir)) {
            entries.filter(Files::isRegularFile).forEach(ModelSynchronizer::deleteQuietly);
        } catch (IOException ignored) {
            // 清理临时目录失败不影响同步主流程
        }
    }

    private static void deleteIfEmpty(Path dir) {
        if (!Files.isDirectory(dir)) {
            return;
        }
        try (Stream<Path> entries = Files.list(dir)) {
            if (entries.findAny().isEmpty()) {
                Files.deleteIfExists(dir);
            }
        } catch (IOException ignored) {
            // 忽略：下次同步开始时再清理
        }
    }

    private static void deleteQuietly(Path file) {
        try {
            Files.deleteIfExists(file);
        } catch (IOException ignored) {
            // 忽略临时文件删除失败
        }
    }
}
