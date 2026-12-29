package com.yesmodel.platform.client.core;

import java.io.IOException;
import java.nio.file.AtomicMoveNotSupportedException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.Locale;

/** 平台管理目录内的文件名清理与安全替换。只会在平台自己的管理目录里操作。 */
public final class SafeFiles {
    public static final String MANAGED_NAMESPACE = "ysm-platform";
    private static final int MAX_NAME_LENGTH = 64;

    private SafeFiles() {
    }

    /**
     * 把平台下发的模型名清理成可跨平台的文件名片段。
     * 去掉控制字符 / 路径分隔符 / Windows 保留符号，限制长度；空名称回退为 {@code model}。
     */
    public static String sanitizeModelName(String raw) {
        if (raw == null) {
            return "model";
        }
        StringBuilder sb = new StringBuilder();
        char previous = 0;
        for (int i = 0; i < raw.length() && sb.length() < MAX_NAME_LENGTH; i++) {
            char c = raw.charAt(i);
            if (Character.isISOControl(c) || c == '/' || c == '\\' || c == ':' || c == '*' || c == '?'
                    || c == '"' || c == '<' || c == '>' || c == '|') {
                c = '_';
            }
            if (Character.isWhitespace(c)) {
                c = '_';
            }
            if (c == '_' && previous == '_') {
                continue;
            }
            sb.append(c);
            previous = c;
        }
        String cleaned = sb.toString();
        while (cleaned.startsWith(".") || cleaned.startsWith("_")) {
            cleaned = cleaned.substring(1);
        }
        while (cleaned.endsWith(".") || cleaned.endsWith("_")) {
            cleaned = cleaned.substring(0, cleaned.length() - 1);
        }
        if (cleaned.isEmpty() || cleaned.equals(".") || cleaned.equals("..")) {
            return "model";
        }
        return cleaned;
    }

    /** 平台最终文件名：{@code <modelId>-<清理后的名称>.ysm}，同一模型名变化时文件名也会变化。 */
    public static String managedFileName(long modelId, String modelName) {
        return modelId + "-" + sanitizeModelName(modelName) + ".ysm";
    }

    /** 解析 dir 下的相对文件名，拒绝任何逃逸出 dir 的路径（路径穿越 / 绝对路径 / 盘符）。 */
    public static Path resolveInside(Path dir, String fileName) {
        if (fileName == null || fileName.isBlank()) {
            throw new IllegalArgumentException("文件名称为空");
        }
        String normalizedName = fileName.replace('\\', '/');
        if (normalizedName.startsWith("/") || normalizedName.contains(":")) {
            throw new IllegalArgumentException("拒绝绝对路径或盘符路径：" + fileName);
        }
        Path base = dir.toAbsolutePath().normalize();
        Path resolved = base.resolve(normalizedName.replace('/', java.io.File.separatorChar)).normalize();
        if (!resolved.startsWith(base) || resolved.equals(base)) {
            throw new IllegalArgumentException("拒绝越界路径：" + fileName);
        }
        return resolved;
    }

    /**
     * 用 source 替换 target：先把已有 target 移到 backupDir 下备份，再落位新文件；落位失败时恢复备份。
     * 备份只放在平台管理目录的 {@code .tmp/} 内，成功后删除，失败时尽量恢复旧模型。
     */
    public static void replaceFile(Path source, Path target, Path backupDir) throws IOException {
        Path parent = target.getParent();
        if (parent != null) {
            Files.createDirectories(parent);
        }
        Path backup = null;
        if (Files.exists(target)) {
            Files.createDirectories(backupDir);
            String backupName = target.getFileName().toString() + ".bak-" + System.nanoTime();
            backup = backupDir.resolve(backupName);
            move(target, backup, false);
        }
        try {
            move(source, target, true);
        } catch (IOException e) {
            if (backup != null && Files.exists(backup)) {
                try {
                    move(backup, target, true);
                } catch (IOException restoreError) {
                    e.addSuppressed(restoreError);
                }
            }
            throw e;
        }
        if (backup != null) {
            try {
                Files.deleteIfExists(backup);
            } catch (IOException ignored) {
                // 旧备份删除失败不影响新模型已经生效；.tmp 目录在下次同步开始时清理。
            }
        }
    }

    private static void move(Path from, Path to, boolean replaceTarget) throws IOException {
        try {
            if (replaceTarget) {
                Files.move(from, to, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
            } else {
                Files.move(from, to, StandardCopyOption.ATOMIC_MOVE);
            }
        } catch (AtomicMoveNotSupportedException e) {
            if (replaceTarget) {
                Files.move(from, to, StandardCopyOption.REPLACE_EXISTING);
            } else {
                Files.move(from, to);
            }
        }
    }

    public static String lower(String value) {
        return value == null ? "" : value.toLowerCase(Locale.ROOT);
    }
}
