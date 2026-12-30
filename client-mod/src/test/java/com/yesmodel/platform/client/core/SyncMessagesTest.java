package com.yesmodel.platform.client.core;

import com.yesmodel.platform.client.core.ModelSynchronizer.Failure;
import com.yesmodel.platform.client.core.ModelSynchronizer.Removed;
import com.yesmodel.platform.client.core.ModelSynchronizer.SyncOutcome;
import org.junit.jupiter.api.Test;

import java.util.List;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * 完成提示文案测试：客户端只输出明确提示文本，不执行任何 YSM 指令、不自动重载、不自动切模。
 */
class SyncMessagesTest {
    private static RemoteModel model(long id, String name) {
        return new RemoteModel(id, name, "upload", "https://platform.example/api/client/models/" + id + "/download",
                "a".repeat(64), 24L);
    }

    @Test
    void installedModelPromptTellsPlayerToReloadAndSwitchManually() {
        SyncOutcome outcome = new SyncOutcome();
        outcome.installed.add(model(1, "Alpha"));
        List<SyncMessages.Line> lines = SyncMessages.build(outcome, false);
        assertEquals(1, lines.size());
        assertEquals(SyncMessages.Level.SUCCESS, lines.get(0).level());
        assertEquals("模型「Alpha」已下载，请重载 YSM（或执行 /ysm model reload / 重进世界）后自行切换",
                lines.get(0).text());
        // 提示只是文本：明确让玩家自行切换，不含任何令牌字段
        assertTrue(lines.get(0).text().contains("自行切换"));
        assertFalse(lines.get(0).text().contains("已自动切换"));
        assertFalse(lines.get(0).text().contains("ysm_client_"));
    }

    @Test
    void updatedModelPromptTellsPlayerToReloadOrRestart() {
        SyncOutcome outcome = new SyncOutcome();
        outcome.updated.add(model(2, "Beta"));
        List<SyncMessages.Line> lines = SyncMessages.build(outcome, false);
        assertEquals(1, lines.size());
        assertEquals(SyncMessages.Level.UPDATE, lines.get(0).level());
        assertEquals("模型「Beta」已更新，请重载/重启游戏后生效", lines.get(0).text());
    }

    @Test
    void removedModelPromptExplainsCleanupAndReload() {
        SyncOutcome outcome = new SyncOutcome();
        outcome.removed.add(new Removed(3L, "Gamma"));
        List<SyncMessages.Line> lines = SyncMessages.build(outcome, false);
        assertEquals(1, lines.size());
        assertEquals(SyncMessages.Level.CLEANUP, lines.get(0).level());
        assertEquals("模型「Gamma」授权已撤销/已清理，重载后生效", lines.get(0).text());
    }

    @Test
    void failedValidationKeepsOldVersionNoticeAndReason() {
        SyncOutcome outcome = new SyncOutcome();
        outcome.failed.add(new Failure(1, "Delta", "下载校验失败：SHA-256 不符", true));
        outcome.failed.add(new Failure(2, "Epsilon", "下载校验失败：文件大小不符（旧版本已保留）", true));
        outcome.failed.add(new Failure(3, "Zeta", "平台返回的模型元数据不完整", false));
        List<SyncMessages.Line> lines = SyncMessages.build(outcome, false);
        assertEquals(3, lines.size());
        assertEquals(SyncMessages.Level.ERROR, lines.get(0).level());
        assertEquals("模型「Delta」同步失败：下载校验失败：SHA-256 不符（旧版本已保留）", lines.get(0).text());
        // 原因里已经写明“已保留”时不重复追加
        assertEquals("模型「Epsilon」同步失败：下载校验失败：文件大小不符（旧版本已保留）", lines.get(1).text());
        assertEquals("模型「Zeta」同步失败：平台返回的模型元数据不完整", lines.get(2).text());
        assertFalse(lines.get(2).text().contains("旧版本已保留"));
    }

    @Test
    void multipleModelsInOneBatchAreEachIdentifiable() {
        SyncOutcome outcome = new SyncOutcome();
        outcome.installed.addAll(List.of(model(1, "Alpha"), model(2, "Beta")));
        outcome.updated.addAll(List.of(model(3, "Gamma"), model(4, "Delta")));
        outcome.removed.addAll(List.of(new Removed(5L, "Old1"), new Removed(6L, "Old2")));
        outcome.failed.add(new Failure(7, "Bad", "下载失败：boom", true));
        List<SyncMessages.Line> lines = SyncMessages.build(outcome, false);
        assertEquals(7, lines.size());
        assertTrue(lines.get(0).text().equals(SyncMessages.installedText("Alpha")));
        assertTrue(lines.get(1).text().equals(SyncMessages.installedText("Beta")));
        assertTrue(lines.get(2).text().equals(SyncMessages.updatedText("Gamma")));
        assertTrue(lines.get(3).text().equals(SyncMessages.updatedText("Delta")));
        assertTrue(lines.get(4).text().equals(SyncMessages.removedText("Old1")));
        assertTrue(lines.get(5).text().equals(SyncMessages.removedText("Old2")));
        assertEquals("模型「Bad」同步失败：下载失败：boom（旧版本已保留）", lines.get(6).text());
        // 每条都带具体模型名，同批多模型不会丢失可识别性
        for (String name : List.of("Alpha", "Beta", "Gamma", "Delta", "Old1", "Old2", "Bad")) {
            assertTrue(lines.stream().anyMatch(line -> line.text().contains("「" + name + "」")), name);
        }
    }

    @Test
    void manualUnchangedReportsCountAndAutoUnchangedIsSilent() {
        SyncOutcome outcome = new SyncOutcome();
        outcome.unchanged.add(model(1, "Alpha"));
        List<SyncMessages.Line> manual = SyncMessages.build(outcome, true);
        assertEquals(1, manual.size());
        assertEquals(SyncMessages.Level.INFO, manual.get(0).level());
        assertEquals("同步完成：已是最新（1 个授权模型）", manual.get(0).text());
        assertTrue(SyncMessages.build(outcome, false).isEmpty(), "自动同步无变化不应打扰玩家");
    }

    @Test
    void noPromptMentionsExecutingCommandsOrClientToken() {
        SyncOutcome outcome = new SyncOutcome();
        outcome.installed.add(model(1, "Alpha"));
        outcome.updated.add(model(2, "Beta"));
        outcome.removed.add(new Removed(3L, "Gamma"));
        outcome.failed.add(new Failure(4, "Delta", "下载失败：boom", true));
        for (SyncMessages.Line line : SyncMessages.build(outcome, true)) {
            assertFalse(line.text().contains("ysm_client_"), "提示不能包含客户端令牌");
            assertFalse(line.text().contains("performCommand"), "提示只是文本，不应包含命令执行");
            assertFalse(line.text().contains("已自动重载"), "客户端不自动重载");
        }
    }
}
