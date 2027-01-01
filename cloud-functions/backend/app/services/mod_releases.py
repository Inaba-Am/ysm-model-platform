"""从 GitHub Releases 获取最新可下载的客户端 / 服务端模组 JAR。

- 公开只读 GitHub API；GITHUB_TOKEN 仅用于提高 API 限额（只放请求头，不写日志 / 不返回前端）。
- 短时内存缓存默认 10 分钟；Release / 资产缺失或网络失败时优雅返回 available=false。
"""

from __future__ import annotations

import logging
import time

import httpx

from ..config import Settings
from ..schemas import ModDownloadsOut

logger = logging.getLogger(__name__)

CACHE_TTL_SECONDS = 600
DEFAULT_GITHUB_REPO = "Inaba-Am/ysm-model-platform"
_RELEASE_CACHE: dict[str, tuple[float, ModDownloadsOut]] = {}


def clear_release_cache() -> None:
    _RELEASE_CACHE.clear()


def _normalize_repo(value: str | None) -> str:
    repo = (value or "").strip().strip("/")
    if not repo or repo.count("/") != 1 or any(ch in repo for ch in " \t\r\n?&#"):
        return DEFAULT_GITHUB_REPO
    return repo


def releases_page_url(repo: str) -> str:
    return f"https://github.com/{repo}/releases"


def _unavailable(repo: str, message: str) -> ModDownloadsOut:
    return ModDownloadsOut(
        available=False,
        releases_url=releases_page_url(repo),
        message=message,
    )


def _pick_asset(assets: list[dict], kind: str) -> dict | None:
    candidates: list[dict] = []
    for asset in assets:
        if not isinstance(asset, dict):
            continue
        name = str(asset.get("name") or "").strip()
        lower = name.lower()
        if not lower.endswith(".jar") or "sources" in lower or "javadoc" in lower:
            continue
        if kind == "client" and "ysm-client" in lower:
            candidates.append(asset)
        elif kind == "server" and ("ysm-server" in lower or "ysm-platform-server" in lower):
            candidates.append(asset)
    if not candidates:
        return None
    # 优先不含 sources/javadoc 且浏览器下载链接存在的资产
    for asset in candidates:
        if str(asset.get("browser_download_url") or "").startswith(("http://", "https://")):
            return asset
    return None


def _parse_release(repo: str, data: dict) -> ModDownloadsOut:
    assets = data.get("assets") if isinstance(data, dict) else None
    if not isinstance(assets, list):
        return _unavailable(repo, "Release 暂无可用构建资产")
    client = _pick_asset(assets, "client")
    server = _pick_asset(assets, "server")
    if client is None or server is None:
        return _unavailable(repo, "最新 Release 缺少客户端或服务端模组 JAR")
    version = str(data.get("tag_name") or data.get("name") or "").strip() or None
    updated_at = str(data.get("updated_at") or data.get("published_at") or "").strip() or None
    release_url = str(data.get("html_url") or f"https://github.com/{repo}/releases/latest")
    return ModDownloadsOut(
        available=True,
        client_url=str(client.get("browser_download_url")),
        server_url=str(server.get("browser_download_url")),
        version=version,
        updated_at=updated_at,
        release_url=release_url,
        releases_url=releases_page_url(repo),
    )


async def get_latest_mod_downloads(
    settings: Settings,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
    force_refresh: bool = False,
) -> ModDownloadsOut:
    repo = _normalize_repo(getattr(settings, "github_repo", ""))
    now = time.monotonic()
    cached = _RELEASE_CACHE.get(repo)
    if cached is not None and not force_refresh and (now - cached[0]) < CACHE_TTL_SECONDS:
        return cached[1]

    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "YSM-Platform/0.1",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    token = (getattr(settings, "github_token", "") or "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    result: ModDownloadsOut
    try:
        async with httpx.AsyncClient(transport=transport, timeout=8.0) as client:
            response = await client.get(f"https://api.github.com/repos/{repo}/releases/latest", headers=headers)
        if response.status_code == 404:
            result = _unavailable(repo, "暂无可用构建（仓库还没有 Release）")
        elif response.status_code == 403 and response.headers.get("x-ratelimit-remaining") == "0":
            result = _unavailable(repo, "GitHub API 访问受限，请稍后重试或前往 Releases 页面下载")
        elif response.status_code >= 400:
            result = _unavailable(repo, "暂时无法获取 GitHub Release 信息，请前往 Releases 页面查看")
            logger.warning("GitHub release lookup failed repo=%s status=%s", repo, response.status_code)
        else:
            try:
                payload = response.json()
            except ValueError:
                payload = None
            if not isinstance(payload, dict):
                result = _unavailable(repo, "GitHub Release 返回格式无法解析")
            else:
                result = _parse_release(repo, payload)
    except (httpx.HTTPError, OSError, ValueError) as exc:
        logger.warning("GitHub release lookup error repo=%s error=%s", repo, type(exc).__name__)
        result = _unavailable(repo, "暂时无法连接 GitHub Releases，请前往 Releases 页面下载")
    _RELEASE_CACHE[repo] = (now, result)
    return result
