package com.yesmodel.platform.client.core;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * 每个已验证 Minecraft UUID 独立的同步状态：冷却时间戳 + 当前生效模型清单（由平台管理的文件）。
 */
public final class PlayerState {
    public static final String TMP_DIR = ".tmp";

    public String playerUuid;
    /** 最近一次触发同步（自动或手动）的时间，epoch 毫秒；用于按 UUID 的进入世界冷却。 */
    public long lastAttemptAt;
    /** 最近一次完整同步成功的时间，epoch 毫秒。 */
    public long lastSuccessAt;
    /** modelId → 当前生效版本文件。只记录平台自己下载并管理的文件。 */
    public Map<Long, InstalledModel> installed = new LinkedHashMap<>();
    /** 更新后旧文件删除失败时记下的相对文件名（位于平台管理目录内），下次同步重试删除。 */
    public List<String> staleFiles = new ArrayList<>();

    public PlayerState() {
    }

    public PlayerState(String playerUuid) {
        this.playerUuid = playerUuid;
    }

    public static final class InstalledModel {
        public long modelId;
        public String fileName;
        public String name;
        public String sha256Hash;
        public long fileSize;
        public String sourceType;
        public long installedAt;

        public InstalledModel() {
        }

        public InstalledModel(long modelId, String fileName, String name, String sha256Hash, long fileSize,
                              String sourceType, long installedAt) {
            this.modelId = modelId;
            this.fileName = fileName;
            this.name = name;
            this.sha256Hash = sha256Hash;
            this.fileSize = fileSize;
            this.sourceType = sourceType;
            this.installedAt = installedAt;
        }
    }
}
