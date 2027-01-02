"""后台私有封面加载竞态回归：取消 / 重渲染 / object URL 回收的前端契约。"""

from __future__ import annotations


def test_admin_cover_loading_cancels_stale_requests_and_recovers(client):
    js = client.get("/admin/app.js").text

    assert "const coverLoads = new Map()" in js
    assert "function hydrateAuthImages(root = document)" in js
    assert "new AbortController()" in js
    assert "signal: controller.signal" in js
    assert 'cache: "no-store"' in js
    # 旧列表的响应 / 取消 / 脱离文档的 img 不能覆盖新 DOM
    assert "coverLoads.get(img) === record && img.isConnected && !controller.signal.aborted" in js
    assert "if (!current()) return;" in js
    assert "controller.signal.aborted || (error && error.name === \"AbortError\")" in js
    # 取消 / 失败都释放记录，重新 hydrate 或重新渲染时能再次请求
    assert "function cleanupCoverLoads()" in js
    assert "record.controller.abort()" in js
    assert "URL.revokeObjectURL(record.objectUrl)" in js
    assert "coverLoads.delete(img)" in js
    assert "coverLoads.clear()" in js
    assert 'img.dataset.coverLoading = "1"' in js
    assert 'img.dataset.coverLoading = "0"' in js
    # 旧请求列表渲染也要丢弃，避免旧列表 DOM 覆盖新列表
    assert "state.modelsRequestSeq" in js
    assert "seq !== state.modelsRequestSeq" in js
    # 全局 error 回退不处理脱离文档 / 正在 fetch 的图片
    assert "if (!target.isConnected || target.dataset.coverLoading === \"1\") return;" in js
    # 现有真实失败回退与公开市场封面路径保持不变
    assert "img.src = COVER_PLACEHOLDER" in js
    assert 'coverImageHtml(item, "market-cover")' in js
    assert 'coverImageHtml(model, "model-cover", { auth: true })' in js

    # 页面切换 / 重新渲染 / 退出登录都会清理旧封面请求与 object URL
    for marker in (
        "function navigate(view) {\n    if (!VIEW_META[view]) return;\n    if (!navItems().some((item) => item.id === view)) return;\n    cleanupCoverLoads();",
        "function renderViewLoading(message) {\n    cleanupCoverLoads();",
        "function renderModels() {\n    cleanupCoverLoads();",
        "function clearAuth() {\n    cleanupCoverLoads();",
    ):
        assert marker in js, marker
