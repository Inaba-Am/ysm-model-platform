package com.yesmodel.platform.client.client;

import com.yesmodel.platform.client.config.ClientConfig;
import com.yesmodel.platform.client.core.AccountInfo;
import com.yesmodel.platform.client.core.ModelSynchronizer;
import com.yesmodel.platform.client.core.PlatformApiClient;
import com.yesmodel.platform.client.core.PlatformApiException;
import com.yesmodel.platform.client.core.PlatformUrl;
import com.yesmodel.platform.client.core.PlayerState;
import com.yesmodel.platform.client.core.PlayerStateStore;
import com.yesmodel.platform.client.core.RemoteModel;
import com.yesmodel.platform.client.core.Session;
import com.yesmodel.platform.client.core.SessionStore;
import com.yesmodel.platform.client.core.Uuids;
import com.yesmodel.platform.client.core.YsmDirectoryLocator;
import com.yesmodel.platform.client.core.YsmDirectoryLocator.YsmTarget;
import net.minecraft.ChatFormatting;
import net.minecraft.Util;
import net.minecraft.client.Minecraft;
import net.minecraft.client.player.LocalPlayer;
import net.minecraft.network.chat.Component;
import net.minecraft.network.chat.MutableComponent;
import net.minecraftforge.fml.ModList;
import org.lwjgl.glfw.GLFW;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.time.Duration;
import java.time.Instant;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Optional;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicLong;

/**
 * 客户端同步调度：把独立客户端令牌绑定、进入世界按 UUID 冷却同步、下载校验、目录隔离与提示串起来。
 *
 * <p>认证：只使用网页「账号管理 → 客户端令牌」生成的 {@code ysm_client_...} 独立客户端令牌，
 * 每次请求同时携带当前游戏玩家正版 UUID（{@code X-Minecraft-UUID}），由后端校验
 * “令牌有效且绑定 UUID == 当前游戏 UUID”。网页登录 JWT 不再被读取、保存或发送。</p>
 *
 * <p>所有网络与磁盘 I/O 都在单独的守护线程执行；Minecraft 聊天栏 / 动作栏提示切回客户端主线程。
 * 本类不引用任何 YSM 类、不发任何 YSM 数据包、不做广播、不自动切换模型。</p>
 */
public final class ClientSyncService {
    private static final Logger LOGGER = LoggerFactory.getLogger("ysm_platform_client");
    private static final ClientSyncService INSTANCE = new ClientSyncService();
    private static final String CHAT_PREFIX = "[YSM 平台] ";
    private static final DateTimeFormatter TIME_FORMAT = DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm:ss")
            .withZone(ZoneId.systemDefault());

    private final ExecutorService executor = Executors.newSingleThreadExecutor(runnable -> {
        Thread thread = new Thread(runnable, "ysm-platform-sync");
        thread.setDaemon(true);
        return thread;
    });
    private final AtomicBoolean syncing = new AtomicBoolean(false);
    private final AtomicLong lastProgressAt = new AtomicLong(0L);
    /** 每个“游戏 UUID + 平台地址”只提醒一次绑定（避免每次进入世界重复提示）。 */
    private final Set<String> remindedAccounts = ConcurrentHashMap.newKeySet();

    private ClientSyncService() {
    }

    public static ClientSyncService get() {
        return INSTANCE;
    }

    // ------------------------------------------------------------------ 本地路径（游戏目录下属于平台自己的数据）

    private static Path gameDir() {
        return Minecraft.getInstance().gameDirectory.toPath();
    }

    private static Path dataRoot() {
        return gameDir().resolve("ysm-platform");
    }

    private static SessionStore sessionStoreFor(String gameUuid) {
        return new SessionStore(dataRoot().resolve("sessions").resolve(gameUuid + ".json"));
    }

    private static PlayerStateStore stateStore() {
        return new PlayerStateStore(dataRoot().resolve("players"));
    }

    /** 旧版本（复用网页 JWT 时期）的 session.json：不再读取，发现即删除，避免网页登录 JWT 继续留在客户端目录里。 */
    private static void removeLegacySession() {
        try {
            Files.deleteIfExists(dataRoot().resolve("session.json"));
        } catch (IOException e) {
            LOGGER.debug("清理旧版本会话文件失败：{}", PlatformApiClient.shortReason(e));
        }
    }

    /** 当前游戏玩家（启动器账号）的正版 UUID；无法读取时返回 null。 */
    private static String currentGameUuid() {
        Minecraft minecraft = Minecraft.getInstance();
        if (minecraft == null || minecraft.getUser() == null) {
            return null;
        }
        UUID profileId = minecraft.getUser().getProfileId();
        return profileId == null ? null : Uuids.normalize(profileId.toString());
    }

    /** 当前游戏账号读取到的玩家名（启动器登录档案名，仅用于展示 / 本地联调，不是秘密）。 */
    private static String currentGameName() {
        Minecraft minecraft = Minecraft.getInstance();
        if (minecraft == null || minecraft.getUser() == null) {
            return null;
        }
        return minecraft.getUser().getName();
    }

    /** 启动 / 进入世界 / 登录相关日志：只输出当前游戏玩家名与 UUID，绝不输出完整客户端令牌。 */
    private static void logCurrentPlayer(String event) {
        String name = currentGameName();
        String uuid = currentGameUuid();
        LOGGER.info("{}：当前游戏玩家 {} UUID {}", event, name == null ? "未知" : name, uuid == null ? "无法读取" : uuid);
    }

    private static PlatformApiClient newClient(String normalizedBaseUrl) {
        return new PlatformApiClient(normalizedBaseUrl,
                Duration.ofSeconds(ClientConfig.requestTimeoutSeconds()));
    }

    /**
     * 读取并校验配置的平台地址；未配置 / 不合法时抛 {@link IllegalArgumentException}（消息可直接展示）。
     */
    private static String requireConfiguredBaseUrl() {
        String raw = ClientConfig.platformBaseUrl();
        if (raw.isEmpty()) {
            throw new IllegalArgumentException(
                    "平台地址未配置：请先执行 /ysmplatform set-url <平台地址>（或编辑 config/ysm_platform_client-client.toml 的 platformBaseUrl）");
        }
        try {
            return PlatformUrl.normalizeBaseUrl(raw);
        } catch (IllegalArgumentException e) {
            throw new IllegalArgumentException("平台地址配置无效：" + e.getMessage() + "；可用 /ysmplatform set-url <平台地址> 重新设置");
        }
    }

    // ------------------------------------------------------------------ 进入世界自动同步（按当前游戏 UUID 冷却）

    /** 客户端进入世界（单人 / 多人 / 重生登录）时调用。 */
    public void onWorldJoined() {
        logCurrentPlayer("客户端进入世界");
        String rawBase = ClientConfig.platformBaseUrl();
        if (rawBase.isEmpty()) {
            LOGGER.debug("platformBaseUrl 未配置，跳过自动同步");
            return;
        }
        String baseUrl;
        try {
            baseUrl = PlatformUrl.normalizeBaseUrl(rawBase);
        } catch (IllegalArgumentException e) {
            sendError("平台地址配置无效：" + e.getMessage() + "；请执行 /ysmplatform set-url <平台地址>");
            return;
        }
        removeLegacySession();
        String gameUuid = currentGameUuid();
        if (gameUuid == null) {
            LOGGER.debug("无法读取当前游戏账号 UUID，跳过自动同步");
            return;
        }
        Session session;
        try {
            session = sessionStoreFor(gameUuid).loadForBaseUrl(baseUrl).orElse(null);
        } catch (IOException e) {
            sendError(e.getMessage());
            return;
        }
        if (session == null || session.account() == null || !gameUuid.equals(session.account().minecraftUuid())) {
            if (remindedAccounts.add(gameUuid + "|" + baseUrl)) {
                sendInfo("当前正版账号尚未绑定客户端令牌：请打开网页后台「账号管理 → 客户端令牌」生成令牌，再在游戏内执行 /ysmplatform login <客户端令牌>（先复制令牌可直接 /ysmplatform login 读取剪贴板）");
            }
            return;
        }

        long now = System.currentTimeMillis();
        long cooldownMillis = ClientConfig.syncCooldownSeconds() * 1000L;
        PlayerState state;
        try {
            state = stateStore().load(gameUuid);
        } catch (IOException e) {
            sendError(e.getMessage());
            return;
        }
        if (cooldownMillis > 0 && state.lastAttemptAt > 0 && now - state.lastAttemptAt < cooldownMillis) {
            LOGGER.debug("UUID {} 进入世界同步冷却中，剩余 {} 秒，跳过本次自动同步",
                    gameUuid, (cooldownMillis - (now - state.lastAttemptAt)) / 1000);
            return;
        }
        if (!syncing.compareAndSet(false, true)) {
            LOGGER.debug("已有同步进行中，跳过本次进入世界同步");
            return;
        }
        try {
            state.lastAttemptAt = now;
            stateStore().save(state);
        } catch (IOException e) {
            syncing.set(false);
            sendError("无法写入本地同步状态：" + PlatformApiClient.shortReason(e));
            return;
        }
        executor.submit(() -> {
            try {
                runSync(session, baseUrl, false, gameUuid);
            } catch (Throwable t) {
                LOGGER.warn("进入世界自动同步失败", t);
                sendError("同步失败：" + PlatformApiClient.shortReason(t));
            } finally {
                syncing.set(false);
            }
        });
    }

    // ------------------------------------------------------------------ 手动同步

    public void manualSync() {
        String baseUrl;
        try {
            baseUrl = requireConfiguredBaseUrl();
        } catch (IllegalArgumentException e) {
            sendError(e.getMessage());
            return;
        }
        removeLegacySession();
        String gameUuid = currentGameUuid();
        if (gameUuid == null) {
            sendError("无法读取当前游戏玩家的正版 UUID，无法同步");
            return;
        }
        Session session;
        try {
            session = sessionStoreFor(gameUuid).loadForBaseUrl(baseUrl).orElse(null);
        } catch (IOException e) {
            sendError(e.getMessage());
            return;
        }
        if (session == null || session.account() == null || !gameUuid.equals(session.account().minecraftUuid())) {
            sendError("当前正版账号尚未绑定客户端令牌（或平台地址已变更）：请到网页「账号管理 → 客户端令牌」生成令牌后执行 /ysmplatform login <客户端令牌>");
            return;
        }
        if (!syncing.compareAndSet(false, true)) {
            sendInfo("同步正在进行中，请稍候");
            return;
        }
        touchAttempt(gameUuid);
        sendInfo("开始同步授权模型…");
        executor.submit(() -> {
            try {
                runSync(session, baseUrl, true, gameUuid);
            } catch (Throwable t) {
                LOGGER.warn("手动同步失败", t);
                sendError("同步失败：" + PlatformApiClient.shortReason(t));
            } finally {
                syncing.set(false);
            }
        });
    }

    private void touchAttempt(String gameUuid) {
        try {
            PlayerState state = stateStore().load(gameUuid);
            state.lastAttemptAt = System.currentTimeMillis();
            stateStore().save(state);
        } catch (IOException | RuntimeException e) {
            LOGGER.warn("写入同步时间失败：{}", PlatformApiClient.shortReason(e));
        }
    }

    // ------------------------------------------------------------------ 平台地址 / 登录 / 登出 / 浏览器 / 状态

    /** /ysmplatform set-url <平台地址>：校验并写入 Forge CLIENT 配置。 */
    public void setPlatformUrl(String rawUrl) {
        String normalized;
        try {
            normalized = PlatformUrl.normalizeBaseUrl(rawUrl);
        } catch (IllegalArgumentException e) {
            sendError("平台地址无效：" + e.getMessage());
            return;
        }
        try {
            ClientConfig.setPlatformBaseUrl(normalized);
        } catch (Throwable t) {
            LOGGER.warn("保存平台地址失败", t);
            sendError("保存平台地址失败：" + PlatformApiClient.shortReason(t));
            return;
        }
        sendSuccess("平台地址已保存：" + normalized);
        sendInfo("请先在网页后台登录 → 「账号管理 → 客户端令牌」生成客户端令牌，再执行 /ysmplatform login <客户端令牌> 绑定当前正版账号（先复制令牌可直接 /ysmplatform login 读取剪贴板）");
    }

    /**
     * /ysmplatform login <客户端令牌>：读取当前游戏玩家正版 UUID，连同客户端令牌请求后端校验；
     * 后端要求令牌有效、未撤销、账号正常，且令牌绑定的 minecraft_uuid == 当前游戏玩家 UUID。
     * 校验通过后按当前玩家 UUID 保存；不匹配 / 无效令牌绝不保存。
     */
    public void loginWithToken(String rawToken) {
        String baseUrl;
        try {
            baseUrl = requireConfiguredBaseUrl();
        } catch (IllegalArgumentException e) {
            sendError(e.getMessage());
            return;
        }
        final String token;
        try {
            token = PlatformApiClient.cleanClientToken(rawToken);
        } catch (PlatformApiException e) {
            sendError("绑定失败：" + e.getMessage());
            return;
        }
        removeLegacySession();
        final String gameUuid = currentGameUuid();
        if (gameUuid == null) {
            sendError("无法读取当前游戏玩家的正版 UUID，无法绑定客户端令牌");
            return;
        }
        logCurrentPlayer("客户端令牌绑定请求");
        sendInfo("正在校验客户端令牌…");
        executor.submit(() -> {
            try {
                PlatformApiClient.ClientIdentity identity = newClient(baseUrl).clientMe(token, gameUuid);
                Session session = new Session(baseUrl, token, identity.account(), identity.tokenId(),
                        identity.tokenLabel(), identity.tokenPrefix(), System.currentTimeMillis());
                sessionStoreFor(gameUuid).save(session);
                remindedAccounts.remove(gameUuid + "|" + baseUrl);
                LOGGER.info("客户端令牌已绑定：user={} uuid={} tokenId={} tokenPrefix={}",
                        identity.account().username(), gameUuid, identity.tokenId(), identity.tokenPrefix());
                sendSuccess("客户端令牌已绑定：" + identity.account().displayNameOrUsername()
                        + "（已验证 Minecraft UUID " + identity.account().minecraftUuid()
                        + "；令牌「" + labelOf(identity.tokenLabel()) + "」，前缀 " + nonEmpty(identity.tokenPrefix(), "ysm_client_…") + "…）");
                startSyncAfterLogin(session, baseUrl, gameUuid);
            } catch (PlatformApiException e) {
                if ("client_token_uuid_mismatch".equals(e.errorCode())) {
                    sendError("该令牌属于其他正版账号，未保存令牌。请为当前正版账号重新生成并绑定属于它的客户端令牌");
                } else {
                    sendError("绑定失败：" + e.getMessage());
                }
            } catch (IOException e) {
                sendError("保存本地客户端令牌失败：" + PlatformApiClient.shortReason(e));
            } catch (RuntimeException e) {
                LOGGER.warn("绑定客户端令牌失败", e);
                sendError("绑定失败：" + PlatformApiClient.shortReason(e));
            }
        });
    }

    /** 读取剪贴板里的客户端令牌并绑定（配合网页「账号管理 → 客户端令牌 → 生成 → 复制令牌」）。 */
    public void loginFromClipboard() {
        String clipboard = null;
        try {
            clipboard = GLFW.glfwGetClipboardString(Minecraft.getInstance().getWindow().getWindow());
        } catch (Throwable t) {
            LOGGER.debug("读取剪贴板失败：{}", PlatformApiClient.shortReason(t));
        }
        if (clipboard == null || clipboard.isBlank()) {
            sendError("剪贴板为空。请先在网页后台「账号管理 → 客户端令牌」生成并复制客户端令牌，再执行 /ysmplatform login");
            return;
        }
        loginWithToken(clipboard.trim());
    }

    public void logout() {
        String gameUuid = currentGameUuid();
        try {
            if (gameUuid != null) {
                sessionStoreFor(gameUuid).clear();
                remindedAccounts.remove(gameUuid + "|" + ClientConfig.platformBaseUrl());
            }
            removeLegacySession();
            sendInfo("已解绑当前正版账号的本地客户端令牌（仅删除本地令牌文件）。平台上的令牌仍然有效，可在网页「账号管理 → 客户端令牌」撤销；已下载的模型文件保留。");
        } catch (IOException e) {
            sendError("清除本地客户端令牌失败：" + PlatformApiClient.shortReason(e));
        }
    }

    /** 在系统浏览器打开平台后台登录页。 */
    public void openBrowser() {
        String baseUrl;
        try {
            baseUrl = requireConfiguredBaseUrl();
        } catch (IllegalArgumentException e) {
            sendError(e.getMessage());
            return;
        }
        try {
            Util.getPlatform().openUri(baseUrl + "/admin/");
            sendInfo("已在浏览器打开 " + baseUrl + "/admin/：登录后进入「账号管理 → 客户端令牌」生成并复制令牌，再回游戏执行 /ysmplatform login（读取剪贴板）或 /ysmplatform login <客户端令牌>");
        } catch (Throwable t) {
            sendError("无法打开系统浏览器：" + PlatformApiClient.shortReason(t));
        }
    }

    public void showStatus() {
        List<String> lines = new ArrayList<>();
        String rawBase = ClientConfig.platformBaseUrl();
        lines.add("平台地址：" + (rawBase.isEmpty() ? "未配置（用 /ysmplatform set-url <平台地址> 设置）" : rawBase));
        String baseUrl = null;
        if (!rawBase.isEmpty()) {
            try {
                baseUrl = PlatformUrl.normalizeBaseUrl(rawBase);
            } catch (IllegalArgumentException e) {
                lines.add("平台地址无效：" + e.getMessage());
            }
        }
        String gameUuid = currentGameUuid();
        String gameName = currentGameName();
        lines.add("当前游戏玩家：" + nonEmpty(gameName, "未知") + "（Minecraft 正版 UUID：" + (gameUuid == null ? "无法读取" : gameUuid) + "）");
        Session session = null;
        if (gameUuid != null) {
            try {
                Optional<Session> any = sessionStoreFor(gameUuid).loadAny();
                if (any.isPresent()) {
                    if (baseUrl != null && any.get().matchesBaseUrl(baseUrl)) {
                        session = any.get();
                    } else {
                        lines.add("客户端令牌：本地绑定的平台地址与当前配置不一致，需要重新登录绑定");
                    }
                }
            } catch (IOException e) {
                lines.add("本地会话读取失败：" + e.getMessage());
            }
        }
        if (session != null) {
            AccountInfo account = session.account();
            lines.add("已绑定账号：" + account.displayNameOrUsername() + "（@" + account.username() + "，角色 " + account.role() + "）");
            lines.add("客户端令牌：「" + labelOf(session.tokenLabel()) + "」，前缀 " + nonEmpty(session.tokenPrefix(), "ysm_client_…")
                    + "…，令牌 ID " + session.tokenId() + "（完整令牌不在任何提示中显示）");
            if (gameUuid != null) {
                try {
                    PlayerState state = stateStore().load(gameUuid);
                    lines.add("本地平台管理的模型：" + state.installed.size() + " 个；最近成功同步："
                            + (state.lastSuccessAt > 0 ? TIME_FORMAT.format(Instant.ofEpochMilli(state.lastSuccessAt)) : "从未"));
                } catch (IOException e) {
                    lines.add("本地同步状态读取失败：" + e.getMessage());
                }
                Optional<YsmTarget> target = YsmDirectoryLocator.locate(gameDir(),
                        ClientConfig.ysmModelDirectoryOverride(), gameUuid, id -> ModList.get().isLoaded(id));
                if (target.isPresent()) {
                    YsmTarget t = target.get();
                    lines.add("YSM 模型目录（" + t.layout() + "）：" + t.modelRoot());
                    lines.add("平台管理目录（仅此目录由平台维护）：" + t.managedRoot());
                } else {
                    lines.add("YSM 模型目录：未探测到（已检查 ysm/model 与 config/yes_steve_model；可用 ysmModelDirectoryOverride 指定）");
                }
            }
        } else if (gameUuid != null) {
            lines.add("客户端令牌：当前正版账号尚未绑定（网页「账号管理 → 客户端令牌」生成后执行 /ysmplatform login <客户端令牌>）");
        }
        lines.add("自动同步冷却：" + ClientConfig.syncCooldownSeconds() + " 秒（按当前游戏 UUID 分别计时）；单模型下载上限："
                + (ClientConfig.maxDownloadBytes() / (1024 * 1024)) + " MiB");
        for (String line : lines) {
            sendInfo(line);
        }
    }

    /** 命令用法等错误提示（同样只走客户端本地聊天栏）。 */
    public void sendErrorHint(String text) {
        sendError(text);
    }

    public void sendHelp() {
        sendInfo("/ysmplatform set-url <平台地址> — 设置并保存平台根地址（也可用别名 /model-platform）");
        sendInfo("/ysmplatform login <客户端令牌> — 绑定当前正版账号；不带参数时读取剪贴板中的客户端令牌");
        sendInfo("/ysmplatform sync — 立即同步授权模型（不受冷却限制）");
        sendInfo("/ysmplatform status — 查看平台地址、当前游戏玩家名与正版 UUID、令牌绑定、YSM 目录与本地模型数量");
        sendInfo("/ysmplatform browser — 打开平台网页后台（登录后到「账号管理 → 客户端令牌」生成并复制令牌）");
        sendInfo("/ysmplatform logout — 解绑当前正版账号的本地客户端令牌");
        sendInfo("进入世界时会按当前游戏 UUID 自动冷却同步；只下载当前 UUID 有效授权的模型到 ysm-platform/<UUID>/，不会自动切换模型，也不做任何广播。");
    }

    private void startSyncAfterLogin(Session session, String baseUrl, String gameUuid) {
        if (!syncing.compareAndSet(false, true)) {
            sendInfo("绑定成功；已有同步在进行，可稍后执行 /ysmplatform sync");
            return;
        }
        touchAttempt(gameUuid);
        executor.submit(() -> {
            try {
                runSync(session, baseUrl, true, gameUuid);
            } catch (Throwable t) {
                LOGGER.warn("绑定后同步失败", t);
                sendError("同步失败：" + PlatformApiClient.shortReason(t));
            } finally {
                syncing.set(false);
            }
        });
    }

    // ------------------------------------------------------------------ 同步主流程（后台线程）

    private void runSync(Session session, String baseUrl, boolean manual, String gameUuid) {
        Minecraft minecraft = Minecraft.getInstance();
        PlatformApiClient api = newClient(baseUrl);

        // 1. 校验客户端令牌 + 当前游戏玩家 UUID（令牌撤销 / 失效 / UUID 不匹配都会在这里失败）
        AccountInfo account;
        try {
            account = api.clientMe(session.token(), gameUuid).account();
        } catch (PlatformApiException e) {
            // 认证失败：直接中止，不进入同步状态机 → 本地旧模型与清单保持不变，绝不会被清空
            sendError("客户端令牌校验失败：" + e.getMessage());
            return;
        }
        if (!account.minecraftVerified() || account.minecraftUuid() == null || !gameUuid.equals(account.minecraftUuid())) {
            sendError("客户端令牌与当前正版账号不匹配，请重新执行 /ysmplatform login 绑定");
            return;
        }

        // 2. 拉取当前 UUID 的有效授权模型
        List<RemoteModel> models;
        try {
            models = api.clientMine(session.token(), gameUuid);
        } catch (PlatformApiException e) {
            sendError("拉取授权模型失败：" + e.getMessage());
            return;
        }

        // 3. 运行时探测 YSM 模型目录 → 逐玩家隔离目录 <模型目录>/ysm-platform/<当前游戏 UUID>/
        Optional<YsmTarget> targetOpt = YsmDirectoryLocator.locate(minecraft.gameDirectory.toPath(),
                ClientConfig.ysmModelDirectoryOverride(), gameUuid, id -> ModList.get().isLoaded(id));
        if (targetOpt.isEmpty()) {
            sendError("未探测到 YSM 模型目录（已检查 ysm/model 与 config/yes_steve_model）。请确认已安装 YSM，或在配置中用 ysmModelDirectoryOverride 指定 YSM 的模型目录");
            return;
        }
        YsmTarget target = targetOpt.get();

        // 4. 下载 → 校验 → 替换（旧版本保留到新文件校验通过为止）
        PlayerStateStore store = stateStore();
        PlayerState state;
        try {
            state = store.load(gameUuid);
        } catch (IOException e) {
            sendError(e.getMessage());
            return;
        }
        long now = System.currentTimeMillis();
        ModelSynchronizer.SyncOutcome outcome;
        try {
            outcome = ModelSynchronizer.sync(target.managedRoot(), state, store, models,
                    (model, tempFile, progress) -> downloadModel(api, session.token(), gameUuid, model, tempFile),
                    null, now, ClientConfig.maxDownloadBytes());
        } catch (IOException e) {
            sendError("写入本地同步状态失败：" + PlatformApiClient.shortReason(e));
            return;
        }
        state.lastSuccessAt = System.currentTimeMillis();
        try {
            store.save(state);
        } catch (IOException e) {
            LOGGER.warn("写入同步完成时间失败：{}", PlatformApiClient.shortReason(e));
        }
        LOGGER.info("同步完成 uuid={} trigger={} installed={} updated={} unchanged={} removed={} failed={}",
                gameUuid, manual ? "manual" : "world_join", outcome.installed.size(), outcome.updated.size(),
                outcome.unchanged.size(), outcome.removed.size(), outcome.failed.size());
        deliverOutcome(outcome, manual);
    }

    /**
     * 通过平台受控下载接口取流（上传模型直接返回；外链模型 307 后不带令牌与 UUID 头继续），流式写入 .part 临时文件。
     */
    private void downloadModel(PlatformApiClient api, String token, String gameUuid, RemoteModel model, Path tempFile)
            throws Exception {
        long hardLimit = ClientConfig.maxDownloadBytes();
        long expected = model.fileSize();
        Files.createDirectories(tempFile.getParent());
        try (PlatformApiClient.DownloadStream stream = api.clientDownload(token, gameUuid, model.id());
             InputStream in = stream.body();
             OutputStream out = Files.newOutputStream(tempFile, StandardOpenOption.CREATE,
                     StandardOpenOption.TRUNCATE_EXISTING, StandardOpenOption.WRITE)) {
            byte[] buffer = new byte[64 * 1024];
            long written = 0L;
            long lastReport = 0L;
            int read;
            while ((read = in.read(buffer)) >= 0) {
                if (read == 0) {
                    continue;
                }
                written += read;
                if (written > hardLimit) {
                    throw new IOException("下载内容超过客户端大小上限（" + hardLimit + " 字节）");
                }
                if (expected > 0 && written > expected) {
                    throw new IOException("下载内容超过平台声明的文件大小");
                }
                out.write(buffer, 0, read);
                long nowMs = System.currentTimeMillis();
                if (nowMs - lastReport >= 150 || written == expected) {
                    lastReport = nowMs;
                    reportProgress(model, written, expected);
                }
            }
        }
    }

    private void reportProgress(RemoteModel model, long downloaded, long total) {
        long now = System.currentTimeMillis();
        if (total > 0 && downloaded < total && now - lastProgressAt.get() < 200) {
            return;
        }
        lastProgressAt.set(now);
        String percent = total > 0 ? Math.min(100, downloaded * 100 / total) + "%" : "";
        String text = "正在下载 " + model.displayName() + "：" + (percent.isEmpty() ? "" : percent + " ")
                + "(" + megabytes(downloaded) + (total > 0 ? " / " + megabytes(total) : "") + " MiB)";
        Minecraft minecraft = Minecraft.getInstance();
        minecraft.execute(() -> {
            LocalPlayer player = minecraft.player;
            if (player != null) {
                player.displayClientMessage(prefix().append(Component.literal(text).withStyle(ChatFormatting.AQUA)), true);
            }
        });
    }

    private void deliverOutcome(ModelSynchronizer.SyncOutcome outcome, boolean manual) {
        List<Component> lines = new ArrayList<>();
        if (!outcome.installed.isEmpty()) {
            lines.add(colored(ChatFormatting.GREEN, "模型已下载，可自行切换：" + joinNames(outcome.installed)));
        }
        if (!outcome.updated.isEmpty()) {
            lines.add(colored(ChatFormatting.GOLD, "模型已更新，重启游戏后生效：" + joinNames(outcome.updated)));
        }
        if (!outcome.removed.isEmpty()) {
            List<String> names = new ArrayList<>();
            for (ModelSynchronizer.Removed removed : outcome.removed) {
                names.add(removed.name);
            }
            lines.add(colored(ChatFormatting.GRAY, "授权已撤销或模型已删除，已清理平台管理目录中的模型：" + String.join("、", names)));
        }
        for (ModelSynchronizer.Failure failure : outcome.failed) {
            boolean mentionKept = failure.oldVersionKept && !failure.reason.contains("已保留");
            lines.add(colored(ChatFormatting.RED, "模型 " + failure.name + " 同步失败：" + failure.reason
                    + (mentionKept ? "（旧版本已保留）" : "")));
        }
        if (manual && !outcome.changed() && outcome.failed.isEmpty()) {
            lines.add(colored(ChatFormatting.GREEN, "同步完成：已是最新（" + outcome.unchanged.size() + " 个授权模型）"));
        }
        if (lines.isEmpty()) {
            LOGGER.debug("同步完成且无变化（unchanged={}），不打扰玩家", outcome.unchanged.size());
            return;
        }
        deliver(lines);
    }

    private static String joinNames(List<RemoteModel> models) {
        List<String> names = new ArrayList<>();
        for (RemoteModel model : models) {
            names.add(model.displayName());
        }
        return String.join("、", names);
    }

    private static String megabytes(long bytes) {
        return String.format(Locale.ROOT, "%.1f", bytes / (1024.0 * 1024.0));
    }

    private static String labelOf(String label) {
        return label == null || label.isBlank() ? "客户端令牌" : label;
    }

    private static String nonEmpty(String value, String fallback) {
        return value == null || value.isBlank() ? fallback : value;
    }

    // ------------------------------------------------------------------ 提示消息（客户端主线程）

    private static MutableComponent prefix() {
        return Component.literal(CHAT_PREFIX).withStyle(ChatFormatting.GOLD);
    }

    private static Component colored(ChatFormatting color, String text) {
        return prefix().append(Component.literal(text).withStyle(color));
    }

    private void deliver(List<Component> lines) {
        if (lines.isEmpty()) {
            return;
        }
        Minecraft minecraft = Minecraft.getInstance();
        minecraft.execute(() -> {
            LocalPlayer player = minecraft.player;
            if (player == null) {
                LOGGER.info("客户端提示（当前不在世界中）：{} 条", lines.size());
                return;
            }
            for (Component line : lines) {
                player.displayClientMessage(line, false);
            }
        });
    }

    private void sendInfo(String text) {
        deliver(List.of(colored(ChatFormatting.WHITE, text)));
    }

    private void sendSuccess(String text) {
        deliver(List.of(colored(ChatFormatting.GREEN, text)));
    }

    private void sendError(String text) {
        deliver(List.of(colored(ChatFormatting.RED, text)));
    }
}
