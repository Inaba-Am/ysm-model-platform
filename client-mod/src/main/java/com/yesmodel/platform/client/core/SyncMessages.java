package com.yesmodel.platform.client.core;

import com.yesmodel.platform.client.core.ModelSynchronizer.Failure;
import com.yesmodel.platform.client.core.ModelSynchronizer.Removed;
import com.yesmodel.platform.client.core.ModelSynchronizer.SyncOutcome;

import java.util.ArrayList;
import java.util.List;

/**
 * 同步完成后的玩家提示文案（纯函数，与 Minecraft 解耦，便于单元测试）。
 *
 * <p><b>只生成聊天栏提示文本，不执行任何命令</b>：客户端在下载 / 校验 / 替换模型完成后，
 * 不会自动执行 {@code /ysm model reload}、{@code /ysm auth} 或任何其它 YSM 指令，
 * 也不会自动重载 YSM 或切换玩家当前模型；提示只是告诉玩家自行重载 / 重进世界并手动切换。</p>
 */
public final class SyncMessages {
    public enum Level {
        /** 新模型下载完成。 */
        SUCCESS,
        /** 模型更新完成。 */
        UPDATE,
        /** 授权撤销 / 模型删除清理完成。 */
        CLEANUP,
        /** 下载 / 校验 / 替换失败。 */
        ERROR,
        /** 一般信息（手动同步无变化）。 */
        INFO
    }

    public record Line(Level level, String text) {
    }

    private SyncMessages() {
    }

    /** 新模型下载完成的提示（每个模型一条，多个模型同批完成时逐条可识别）。 */
    public static String installedText(String modelName) {
        return "模型「" + modelName + "」已下载，请重载 YSM（或执行 /ysm model reload / 重进世界）后自行切换";
    }

    /** 已有模型更新完成的提示。 */
    public static String updatedText(String modelName) {
        return "模型「" + modelName + "」已更新，请重载/重启游戏后生效";
    }

    /** 授权撤销 / 模型被删除并清理平台管理目录后的提示。 */
    public static String removedText(String modelName) {
        return "模型「" + modelName + "」授权已撤销/已清理，重载后生效";
    }

    /** 下载 / 校验 / 替换失败的提示；旧版本保留时追加说明。 */
    public static String failedText(Failure failure) {
        boolean mentionKept = failure.oldVersionKept && !failure.reason.contains("已保留");
        return "模型「" + failure.name + "」同步失败：" + failure.reason + (mentionKept ? "（旧版本已保留）" : "");
    }

    /**
     * 把一次同步结果转换成要发到玩家聊天栏的提示行列表。
     *
     * <p>同一批完成的多个模型各占一行，保证每个受影响模型可识别；自动同步无变化时返回空列表（静默），
     * 手动同步无变化时返回“已是最新”。本方法只构造文本，不触发任何命令或模型切换。</p>
     */
    public static List<Line> build(SyncOutcome outcome, boolean manual) {
        List<Line> lines = new ArrayList<>();
        for (RemoteModel model : outcome.installed) {
            lines.add(new Line(Level.SUCCESS, installedText(model.displayName())));
        }
        for (RemoteModel model : outcome.updated) {
            lines.add(new Line(Level.UPDATE, updatedText(model.displayName())));
        }
        for (Removed removed : outcome.removed) {
            lines.add(new Line(Level.CLEANUP, removedText(removed.name)));
        }
        for (Failure failure : outcome.failed) {
            lines.add(new Line(Level.ERROR, failedText(failure)));
        }
        if (manual && !outcome.changed() && outcome.failed.isEmpty()) {
            lines.add(new Line(Level.INFO, "同步完成：已是最新（" + outcome.unchanged.size() + " 个授权模型）"));
        }
        return lines;
    }
}
