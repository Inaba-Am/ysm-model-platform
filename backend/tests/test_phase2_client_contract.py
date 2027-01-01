"""阶段二修订契约：Web 控制台「账号管理 → 客户端令牌」纯前端管理区 + client-mod 范围 / 安全约束。

只读取静态资源与 client-mod 源码文本，不启动 Gradle / 游戏客户端，也不改动后端 API 契约。
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CLIENT = ROOT / "client-mod"
MAIN_JAVA = CLIENT / "src/main/java/com/yesmodel/platform/client"


def _java_sources() -> dict[str, str]:
    return {
        path.relative_to(MAIN_JAVA).as_posix(): path.read_text(encoding="utf-8")
        for path in sorted(MAIN_JAVA.rglob("*.java"))
    }


def test_web_console_manages_client_tokens_without_copying_web_jwt(client):
    js = client.get("/admin/app.js").text
    # 账号管理 → 客户端令牌：生成（明文仅显示一次）/ 列表 / 撤销 / 重新生成
    for marker in (
        'id="client-token-section"',
        'id="generate-client-token"',
        'data-action="generate-client-token"',
        'data-action="revoke-client-token"',
        'data-action="regenerate-client-token"',
        'data-action="delete-client-token-permanent"',
        'id="new-client-token-value"',
        "仅显示这一次",
        "账号管理 → 客户端令牌",
        "/api/auth/client-tokens",
        "/api/auth/client-tokens/${id}",
        "/api/auth/client-tokens/${id}/regenerate",
        "/api/auth/client-tokens/${id}/permanent",
        "state.newClientToken",
        "确认永久删除令牌",
        "我确认永久删除此客户端令牌，删除后不可恢复，对应客户端令牌立即失效",
    ):
        assert marker in js, f"missing client-token UI marker: {marker}"
    # 旧实现：把网页登录 JWT (state.token) 通过复制按钮交给客户端 —— 必须已移除
    assert 'id="copy-client-token"' not in js
    assert 'data-copy="${esc(state.token' not in js
    assert "复制客户端令牌" not in js
    # 新 UI 不提供任何直接复制网页 JWT 的入口
    assert 'data-copy="${esc(state.token' not in js
    assert 'state.newClientToken.token' in js  # 只复制一次性生成的独立客户端令牌明文
    css = client.get("/admin/styles.css").text
    assert ".client-token-panel" in css and ".client-token-once" in css and ".client-token-plain" in css

    # 后端新增独立客户端令牌管理接口 + /api/client/* 专用接口；网页 JWT 接口保持不变
    paths = set(client.get("/openapi.json").json()["paths"])
    for path in (
        "/api/auth/client-tokens",
        "/api/auth/client-tokens/{token_id}",
        "/api/auth/client-tokens/{token_id}/regenerate",
        "/api/auth/client-tokens/{token_id}/permanent",
        "/api/client/me",
        "/api/client/models/mine",
        "/api/client/models/{model_id}/download",
    ):
        assert path in paths, f"missing backend path {path}"
    assert "/api/auth/me" in paths
    assert "/api/models/mine" in paths
    assert "/api/models/{model_id}/download" in paths
    assert not any(re.search(r"order|payment|purchase|price|checkout", path, re.I) for path in paths)
    # 客户端令牌永久删除：使用统一强确认弹窗（二次勾选 + 名称/ID 确认），取消不调用 API
    start = js.index("async function handleDeleteClientTokenPermanent(id, btn)")
    end = js.index("async function handleRegenerateClientToken", start)
    handler = js[start:end]
    assert "confirmDestructive({" in handler
    assert "if (!result) return;" in handler
    assert 'api(`/api/auth/client-tokens/${id}/permanent`, { method: "DELETE", body: result.confirmation })' in handler
    assert "requireName: true" in handler and "forceImmediate: true" in handler


def test_client_mod_uses_independent_client_token_and_keeps_stage2_scope():
    sources = _java_sources()
    assert sources, "client-mod Java sources are missing"
    all_source = "\n".join(sources.values())

    # 平台地址完全可配置：默认空字符串，主代码不出现任何写死的本机回环地址
    assert 'define("platformBaseUrl", "")' in sources["config/ClientConfig.java"]
    assert "localhost" not in all_source.lower()
    assert "127.0.0.1" not in all_source

    # 独立客户端令牌：客户端专用接口 + X-Minecraft-UUID 头 + ysm_client_ 前缀
    api = sources["core/PlatformApiClient.java"]
    for needle in (
        '"/api/client/me"',
        '"/api/client/models/mine"',
        '"/api/client/models/"',
        '"/download"',
        "X-Minecraft-UUID",
        "MINECRAFT_UUID_HEADER",
        'CLIENT_TOKEN_PREFIX = "ysm_client_"',
        "cleanClientToken",
        "clientMe",
        "clientMine",
        "clientDownload",
        "client_token_uuid_mismatch",
        "该令牌属于其他正版账号",
        "PlatformUrl.sameOrigin",
        "attachCredentials",
    ):
        assert needle in api, f"missing client-token API marker: {needle}"

    service = sources["client/ClientSyncService.java"]
    for needle in (
        "currentGameUuid",
        "currentGameName",
        "logCurrentPlayer",
        "getProfileId",
        "getName",
        "当前游戏玩家：",
        "sessions",
        "removeLegacySession",
        "setPlatformUrl",
        "ClientConfig.setPlatformBaseUrl",
        "clientMe(",
        "clientMine(",
        "clientDownload(",
        "SyncMessages.build(",
        "不执行任何 /ysm 指令",
        "该令牌属于其他正版账号，未保存令牌",
        "保留",
    ):
        assert needle in service, f"missing client sync marker: {needle}"

    # 完成提示统一由纯文本构造器 SyncMessages 生成：只给明确提示，不执行任何 YSM 指令 / 不自动重载 / 不自动切模
    messages = sources["core/SyncMessages.java"]
    for needle in (
        "模型「\" + modelName + \"」已下载，请重载 YSM（或执行 /ysm model reload / 重进世界）后自行切换",
        "模型「\" + modelName + \"」已更新，请重载/重启游戏后生效",
        "模型「\" + modelName + \"」授权已撤销/已清理，重载后生效",
        "模型「\" + failure.name + \"」同步失败：",
        "（旧版本已保留）",
        "只生成聊天栏提示文本",
        "不执行任何命令",
    ):
        assert needle in messages, f"missing sync message marker: {needle}"
    assert "performCommand" not in messages and "sendCommand" not in messages

    commands = sources["client/ClientCommands.java"]
    for needle in ('"set-url"', '"login"', '"sync"', '"status"', '"ysmplatform"', '"model-platform"'):
        assert needle in commands, f"missing command marker: {needle}"

    # 不再依赖网页登录：客户端源码里不得出现网页 JWT / dev-login 接口或复制网页令牌的引导
    assert "/api/auth/dev-login" not in all_source
    assert "/api/auth/me" not in all_source
    assert "dev-login" not in all_source
    assert "devLogin" not in all_source
    assert "登录注册" not in all_source

    # 阶段二范围：不做广播、不碰 YSM 协议、不使用任何网络频道 / payload 分发 API、不引用 YSM / GeckoLib 类
    for forbidden in (
        "SimpleChannel",
        "NetworkRegistry",
        "ChannelBuilder",
        "PacketDistributor",
        "RegisterPayloadHandlersEvent",
        "geckolib",
        "yesstevemodel",
        "com.elfmcys",
        # 不自动执行任何 YSM / 服务端 / 客户端命令
        "performCommand",
        "sendCommand",
        "runCommand(",
        "ClientCommandHandler",
        "executeCommand",
        # 不自动重载 YSM，也不存在自动重载配置项
        "autoReload",
        "auto_reload",
        "AUTO_RELOAD",
    ):
        assert forbidden not in all_source

    # 配置中没有任何 auto_reload / reload 相关键
    config_source = sources["config/ClientConfig.java"]
    assert "reload" not in config_source.lower()
    assert "performCommand" not in config_source and "sendCommand" not in config_source

    # 既有阶段二逻辑保留：进世界事件、YSM 目录探测、文件校验、逐玩家隔离目录、提示
    for needle in (
        "ClientPlayerNetworkEvent",
        "LoggingIn",
        "RegisterClientCommandsEvent",
        "/api/client/me",
        "/api/client/models/mine",
        "YsmFileValidator",
        "ysm-platform",
        "PlatformUrl.sameOrigin",
    ):
        assert needle in all_source, f"missing required client-mod behavior marker: {needle}"

    locator = sources["core/YsmDirectoryLocator.java"]
    assert 'LEGACY_MOD_ID = "yes_steve_model"' in locator
    assert 'MODERN_MOD_ID = "ysm"' in locator

    # 模组元数据 / 构建钉选：Forge 1.20.1 + ForgeGradle 6 + JDK 17 + reobfJar；不含本机 JDK 路径
    props = (CLIENT / "gradle.properties").read_text(encoding="utf-8")
    assert re.search(r"^mod_id=ysm_platform_client$", props, re.M)
    assert re.search(r"^minecraft_version=1\.20\.1$", props, re.M)
    assert re.search(r"^forge_version=47\.3\.0$", props, re.M)
    assert re.search(r"^mod_version=0\.2\.0$", props, re.M)
    # 项目 gradle.properties 不得包含未注释的 org.gradle.java.home（机器相关 JDK 路径只能放在仓库外 / 环境变量）
    assert all(
        line.lstrip().startswith("#") or "org.gradle.java.home" not in line
        for line in props.splitlines()
    ), "gradle.properties must not set org.gradle.java.home"
    ysm_client_java = (MAIN_JAVA / "YsmClient.java").read_text(encoding="utf-8")
    mod_id_in_java = re.search(r'MODID\s*=\s*"([^"]+)"', ysm_client_java)
    assert mod_id_in_java and mod_id_in_java.group(1) == "ysm_platform_client"
    build = (CLIENT / "build.gradle").read_text(encoding="utf-8")
    assert "id 'net.minecraftforge.gradle' version '6.0.54'" in build
    assert 'minecraft "net.minecraftforge:forge:1.20.1-47.3.0"' in build
    assert "finalizedBy 'reobfJar'" in build
    assert "JavaLanguageVersion.of(17)" in build
