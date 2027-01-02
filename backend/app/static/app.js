/* ============================================================
YSM PLATFORM · 模型授权与分发 Web 后台（原生 JS，无外部依赖）
   ============================================================ */
(() => {
  "use strict";

  const TOKEN_KEY = "yes.token";
  const USER_KEY = "yes.user";

  const state = {
    token: null,
    user: null,
    view: null,
    models: [],
    authors: [],
    apiKeys: [],
    settings: null,
    activeModel: null,
    activeAuths: [],
    newApiKey: null,
    newApiKeyName: "",
    pendingCount: 0,
    confirmResolver: null,
    microsoftEnabled: false,
    devTestLoginEnabled: false,
    devTestAccounts: [],
    devTestAccountAdmin: [],
    devTestAccountsAvailable: false,
    devSimSubmitting: false,
    profile: null,
    clientTokens: [],
    newClientToken: null,
    myAuthorizations: null,
    market: null,
    marketFilters: null,
    marketDetail: null,
    notifications: null,
    adminUsers: null,
    adminNotifications: null,
    queues: null,
    unreadCount: 0,
    editingModelId: null,
    modelsRequestSeq: 0,
    shareLink: null,
    modDownloads: null,
  };

  // ----------------------------- 图标（内联 SVG） -----------------------------
  const ICON_PATHS = {
    cube: '<path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"/><path d="m3.3 7 8.7 5 8.7-5"/><path d="M12 22V12"/>',
    userCheck: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="m16 11 2 2 4-4"/>',
    key: '<circle cx="7.5" cy="15.5" r="4.5"/><path d="m10.8 12.2 8.7-8.7"/><path d="m17 6 3 3"/><path d="m14 9 2 2"/>',
    sliders: '<path d="M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3"/><path d="M1 14h6M9 8h6M17 16h6"/>',
    user: '<path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/>',
    plus: '<path d="M12 5v14M5 12h14"/>',
    link: '<path d="M10 13a5 5 0 0 0 7.5.5l3-3a5 5 0 0 0-7-7l-1.7 1.7"/><path d="M14 11a5 5 0 0 0-7.5-.5l-3 3a5 5 0 0 0 7 7l1.7-1.7"/>',
    upload: '<path d="M12 16V4"/><path d="m7 9 5-5 5 5"/><path d="M4 16v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3"/>',
    trash: '<path d="M3 6h18"/><path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6M14 11v6"/>',
    shield: '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><path d="m9 12 2 2 4-4"/>',
    copy: '<rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>',
    check: '<path d="m20 6-11 11-5-5"/>',
    alert: '<circle cx="12" cy="12" r="10"/><path d="M12 8v4M12 16h.01"/>',
    info: '<circle cx="12" cy="12" r="10"/><path d="M12 16v-4M12 8h.01"/>',
    inbox: '<path d="M22 12h-6l-2 3h-4l-2-3H2"/><path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"/>',
    clock: '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>',
    file: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6"/><path d="M16 13H8M16 17H8M10 9H8"/>',
    folder: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    spark: '<path d="m12 3 1.9 5.8L20 10l-6.1 1.2L12 17l-1.9-5.8L4 10l6.1-1.2z"/><path d="m19 16 .8 2.2L22 19l-2.2.8L19 22l-.8-2.2L16 19l2.2-.8z"/>',
    lock: '<rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/>',
  };
  function icon(name, size = 18) {
    return `<svg viewBox="0 0 24 24" width="${size}" height="${size}" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICON_PATHS[name] || ""}</svg>`;
  }

  // ----------------------------- 基础工具 -----------------------------
  const $ = (id) => document.getElementById(id);
  const ESC_MAP = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
  function esc(value) {
    return String(value ?? "").replace(/[&<>"']/g, (ch) => ESC_MAP[ch]);
  }
  function fmtBytes(bytes) {
    const n = Number(bytes);
    if (!Number.isFinite(n) || n <= 0) return "0 B";
    const units = ["B", "KB", "MB", "GB", "TB"];
    const i = Math.min(Math.floor(Math.log(n) / Math.log(1024)), units.length - 1);
    const value = n / 1024 ** i;
    return `${i === 0 || value >= 100 ? value.toFixed(0) : value.toFixed(1)} ${units[i]}`;
  }
  function fmtDate(iso) {
    if (!iso) return "—";
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return "—";
    try {
      return new Intl.DateTimeFormat("zh-CN", { year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false }).format(d);
    } catch (_) {
      return d.toLocaleString();
    }
  }
  function shortSha(hash) {
    const h = String(hash || "");
    return h.length > 22 ? `${h.slice(0, 14)}…${h.slice(-8)}` : h;
  }
  function truncateMiddle(text, max = 36) {
    const s = String(text || "");
    if (s.length <= max) return s;
    return `${s.slice(0, max - 14)}…${s.slice(-10)}`;
  }
  function sourceLabel(type) {
    return type === "url" ? "外链" : "上传";
  }
  const ROLE_LABELS = { player: "玩家", author: "作者", admin: "管理员" };
  function displayName(user) {
    return (user && (user.display_name || user.minecraft_name || user.username)) || "";
  }
  function verifiedBadge(badge) {
    if (!badge) return "";
    return `<span class="verified-badge" title="正版验证标识 = Minecraft 正版名 · UUID 后 6 位，不随 display_name 改变">${icon("shield", 12)}正版验证 ${esc(badge)}</span>`;
  }
  function avatarInnerHtml(avatarUrl, name) {
    const letter = esc(String(name || "?").trim().slice(0, 1).toUpperCase() || "?");
    if (!avatarUrl) return `<span class="avatar-letter">${letter}</span>`;
    // 图片请求失败时由全局 capture error 监听移除 img 并显示字母占位，不抛 JS 错误
    return `<img class="avatar-img" src="${esc(avatarUrl)}" alt="" loading="lazy" decoding="async" data-avatar-img><span class="avatar-letter hidden">${letter}</span>`;
  }
  function avatarHtml(user, extraClass = "") {
    const name = displayName(user);
    return `<span class="avatar ${extraClass}" data-avatar-wrap aria-hidden="true">${avatarInnerHtml(user && user.avatar_url, name)}</span>`;
  }
  function statusBadge(status) {
    return status === "active"
      ? '<span class="badge is-success"><span class="badge-dot"></span>已通过</span>'
      : '<span class="badge is-pending"><span class="badge-dot"></span>待审批</span>';
  }

  const MODEL_STATUS_LABELS = {
    active: "正常",
    taken_down: "已下架",
    pending_delete: "删除缓冲中",
    deleted: "已删除",
    purged: "已清理",
  };
  function modelStatusBadge(status) {
    const label = MODEL_STATUS_LABELS[status] || status || "正常";
    const cls = status === "active" ? "is-success" : status === "pending_delete" || status === "taken_down" ? "is-pending" : "is-danger";
    return `<span class="badge ${cls}"><span class="badge-dot"></span>${esc(label)}</span>`;
  }
  function visibilityBadge(isPublic) {
    return isPublic
      ? '<span class="badge is-violet">公开</span>'
      : '<span class="badge">不公开</span>';
  }
  function authorizationStatusBadge(status) {
    if (status === "active") return '<span class="badge is-success"><span class="badge-dot"></span>有效</span>';
    if (status === "pending_revoke") return '<span class="badge is-pending"><span class="badge-dot"></span>7 天后撤销</span>';
    if (status === "revoked") return '<span class="badge is-danger"><span class="badge-dot"></span>已撤销</span>';
    return `<span class="badge">${esc(status || "—")}</span>`;
  }
  function userStatusLabel(status) {
    return { active: "正常", pending: "待审批", disabled: "已禁用", deleted: "已删除" }[status] || status;
  }
  const COVER_PLACEHOLDER = "/admin/cover-placeholder.svg";
  // 后台私有封面加载记录：img -> { controller, objectUrl }；用于取消旧请求并安全回收 object URL
  const coverLoads = new Map();
  function coverUrlFor(model) {
    const id = model && model.id;
    if (id === null || id === undefined) return COVER_PLACEHOLDER;
    const raw = String((model && (model.cover_url || model.cover_image_url)) || "").trim();
    const hasCover = Boolean(model && (model.cover_image_path || (raw && raw !== COVER_PLACEHOLDER)));
    if (!hasCover) return COVER_PLACEHOLDER;
    // 公开市场和后台统一走同源封面端点，避免云函数/反向代理生成错误主机绝对地址
    return `/api/models/${encodeURIComponent(id)}/cover`;
  }
  function coverImageHtml(model, cls = "cover-thumb", options = {}) {
    const id = model && model.id;
    const raw = String((model && (model.cover_url || model.cover_image_url)) || "").trim();
    const hasCover = Boolean(model && (model.cover_image_path || (raw && raw !== COVER_PLACEHOLDER)));
    if (!hasCover || id === null || id === undefined) {
      return `<img class="${cls}" alt="" src="${COVER_PLACEHOLDER}" data-cover-img>`;
    }
    const requireAuth = options.auth === true || (Boolean(model.cover_image_path) && options.auth !== false);
    if (requireAuth) {
      return `<img class="${cls}" alt="" src="${COVER_PLACEHOLDER}" data-auth-src="/api/models/${esc(id)}/cover" data-cover-img>`;
    }
    return `<img class="${cls}" alt="" src="${esc(coverUrlFor(model))}" loading="lazy" decoding="async" data-cover-img data-cover-fallback="${COVER_PLACEHOLDER}">`;
  }
  function hydrateAuthImages(root = document) {
    if (!root || typeof root.querySelectorAll !== "function") return;
    root.querySelectorAll("img[data-auth-src]").forEach((img) => {
      const src = img.dataset.authSrc;
      if (!src || img.dataset.loaded === "1" || img.dataset.coverLoading === "1" || coverLoads.has(img)) return;
      const controller = new AbortController();
      const record = { controller, objectUrl: null };
      coverLoads.set(img, record);
      img.dataset.coverLoading = "1";
      img.dataset.loaded = "0";
      delete img.dataset.coverFallbackApplied;
      img.style.visibility = "";
      const current = () => coverLoads.get(img) === record && img.isConnected && !controller.signal.aborted;
      fetch(src, {
        headers: state.token ? { Authorization: `Bearer ${state.token}` } : {},
        signal: controller.signal,
        cache: "no-store",
      })
        .then((response) => {
          if (!response.ok) throw new Error("cover");
          return response.blob();
        })
        .then((blob) => {
          // 旧列表的响应 / 已取消请求 / 已脱离文档的 img 一律不触碰新 DOM
          if (!current()) return;
          const objectUrl = URL.createObjectURL(blob);
          record.objectUrl = objectUrl;
          img.dataset.coverObjectUrl = objectUrl;
          img.dataset.coverLoading = "0";
          img.dataset.loaded = "1";
          img.src = objectUrl;
        })
        .catch((error) => {
          // 导航 / 重新渲染导致的 abort 不是封面失败：保留占位但保持可重试状态，不永久标记失败
          if (controller.signal.aborted || (error && error.name === "AbortError")) return;
          if (!current()) return;
          img.dataset.coverLoading = "0";
          img.dataset.loaded = "0";
          img.src = COVER_PLACEHOLDER;
        })
        .finally(() => {
          if (coverLoads.get(img) !== record) return;
          if (!record.objectUrl) {
            // 失败 / 取消：释放记录，下一次 hydrate 或重新渲染时可重新请求
            coverLoads.delete(img);
            if (img.isConnected) {
              img.dataset.coverLoading = "0";
              img.dataset.loaded = "0";
            }
          }
        });
    });
  }
  function cleanupCoverLoads() {
    coverLoads.forEach((record, img) => {
      try { record.controller.abort(); } catch (_) { /* ignore */ }
      if (record.objectUrl) {
        try { URL.revokeObjectURL(record.objectUrl); } catch (_) { /* ignore */ }
      }
      if (img && img.dataset) {
        img.dataset.coverLoading = "0";
        img.dataset.loaded = "0";
        delete img.dataset.coverObjectUrl;
      }
    });
    coverLoads.clear();
  }
  async function apiBlob(path) {
    let response;
    try {
      response = await fetch(path, { headers: state.token ? { Authorization: `Bearer ${state.token}` } : {} });
    } catch (_) {
      throw new ApiError("无法连接后端服务", 0);
    }
    if (!response.ok) {
      let data = null;
      try { data = await response.json(); } catch (_) { /* ignore */ }
      throw new ApiError(formatApiError(data, `下载失败（HTTP ${response.status}）`), response.status, false, data && data.detail);
    }
    return response.blob();
  }
  async function downloadWithAuth(path, filename) {
    try {
      const blob = await apiBlob(path);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename || "download";
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1500);
    } catch (err) {
      if (!err.handled) toast(err.message, "error");
    }
  }

  class ApiError extends Error {
    constructor(message, status = 0, handled = false, detail = null) {
      super(message);
      this.name = "ApiError";
      this.status = status;
      this.handled = handled;
      this.detail = detail;
    }
  }

  function formatApiError(data, fallback) {
    if (data && typeof data.detail === "string") return data.detail;
    if (data && data.detail && typeof data.detail === "object" && typeof data.detail.message === "string") return data.detail.message;
    if (data && Array.isArray(data.detail)) {
      const parts = data.detail.map((item) => {
        let msg = item && item.msg ? String(item.msg).replace(/^Value error,\s*/, "") : "参数不合法";
        const loc = Array.isArray(item && item.loc) ? item.loc : [];
        const field = [...loc].reverse().find((part) => typeof part === "string" && part !== "body");
        return field ? `${field}: ${msg}` : msg;
      });
      if (parts.length) return parts.join("；");
    }
    return fallback;
  }

  async function api(path, { method = "GET", body, auth = true } = {}) {
    const headers = { Accept: "application/json" };
    if (auth && state.token) headers.Authorization = `Bearer ${state.token}`;
    let payload;
    if (body instanceof FormData) {
      payload = body;
    } else if (body !== undefined) {
      headers["Content-Type"] = "application/json";
      payload = JSON.stringify(body);
    }
    let response;
    try {
      response = await fetch(path, { method, headers, body: payload, credentials: "same-origin" });
    } catch (_) {
      throw new ApiError("无法连接后端服务，请确认服务已启动后重试", 0);
    }
    let data = null;
    if (response.status !== 204) {
      const contentType = response.headers.get("content-type") || "";
      try {
        data = contentType.includes("application/json") ? await response.json() : await response.text();
      } catch (_) {
        data = null;
      }
    }
    if (!response.ok) {
      const err = new ApiError(formatApiError(data, `请求失败（HTTP ${response.status}）`), response.status, false, data && data.detail !== undefined ? data.detail : null);
      if (response.status === 401 && auth && state.token) {
        handleSessionExpired();
        err.handled = true;
      }
      throw err;
    }
    return data;
  }

  // ----------------------------- 同 SHA-256 重复提示 / 管理员疑似重复标记 -----------------------------
  function duplicateSummaryListHtml(models) {
    const list = Array.isArray(models) ? models : [];
    if (!list.length) return "";
    return `<ul class="duplicate-warning-list">${list.map((d) => {
      if (d.name) {
        return `<li>#${esc(d.id)}「${esc(d.name)}」· 作者 ${esc(d.author_display_name || "—")} ${d.author_verified_badge ? verifiedBadge(d.author_verified_badge) : ""} · 公开 · 创建 ${esc(fmtDate(d.created_at))}</li>`;
      }
      return `<li>#${esc(d.id)} · 非公开模型（不展示名称与作者信息） · 创建 ${esc(fmtDate(d.created_at))}</li>`;
    }).join("")}</ul>`;
  }
  function adminDuplicateDetailsHtml(model) {
    const list = Array.isArray(model && model.duplicate_models) ? model.duplicate_models : [];
    if (!list.length) return "";
    return `<details class="duplicate-details"><summary>疑似重复：同 SHA-256 其他模型 ${esc(list.length)} 个（点击展开摘要）</summary>${duplicateSummaryListHtml(list)}</details>`;
  }
  function hideDuplicateWarning(containerId) {
    const box = $(containerId);
    if (!box) return;
    box.classList.add("hidden");
    box.classList.remove("is-blocked");
    box.innerHTML = "";
  }
  function askDuplicateConfirm(containerId, detail, actionLabel = "登记") {
    return new Promise((resolve) => {
      const box = $(containerId);
      if (!box) { resolve(false); return; }
      const blocked = Boolean(detail && detail.blocked);
      const warning = (detail && (detail.duplicate_warning || detail.message)) || "平台已存在内容完全相同的模型，请确认是否为本人作品或有权重复登记。";
      const models = Array.isArray(detail && detail.duplicate_models) ? detail.duplicate_models : [];
      const checkId = `${containerId}-check`;
      const okId = `${containerId}-ok`;
      const cancelId = `${containerId}-cancel`;
      box.classList.toggle("is-blocked", blocked);
      box.innerHTML = `<div class="duplicate-warning-head">${icon("alert", 18)}<strong>发现相同 SHA-256 的已有模型</strong></div>
        <p>${esc(warning)}</p>
        ${models.length ? `<p class="field-hint">已有模型摘要（非公开模型不展示名称 / 作者）：</p>${duplicateSummaryListHtml(models)}` : ""}
        ${blocked
          ? `<p class="form-error">管理员已开启重复内容阻止上传（duplicate_sha256_block_upload=true），本次${esc(actionLabel)}已拒绝，确认后也不能继续。</p><div class="duplicate-warning-actions"><button type="button" class="btn btn-sm btn-ghost" id="${cancelId}">关闭提示</button></div>`
          : `<label class="confirm-check"><input type="checkbox" id="${checkId}"><span>我确认有权${esc(actionLabel)}该模型</span></label><div class="duplicate-warning-actions"><button type="button" class="btn btn-sm btn-primary" id="${okId}" disabled>确认并继续${esc(actionLabel)}</button><button type="button" class="btn btn-sm btn-ghost" id="${cancelId}">取消</button></div>`}
      `;
      box.classList.remove("hidden");
      const cancelBtn = $(cancelId);
      const cleanup = (value) => {
        box.classList.add("hidden");
        box.classList.remove("is-blocked");
        box.innerHTML = "";
        resolve(value);
      };
      if (blocked) {
        if (cancelBtn) cancelBtn.addEventListener("click", () => cleanup(false));
        resolve(false);
        return;
      }
      const check = $(checkId);
      const ok = $(okId);
      if (check && ok) check.addEventListener("change", () => { ok.disabled = !check.checked; });
      if (ok) ok.addEventListener("click", () => { if (check && check.checked) cleanup(true); });
      if (cancelBtn) cancelBtn.addEventListener("click", () => cleanup(false));
    });
  }
  async function submitWithDuplicateConfirm(path, { method = "POST", body, warningId, actionLabel = "登记" }) {
    let currentBody = body;
    while (true) {
      try {
        return await api(path, { method, body: currentBody });
      } catch (err) {
        const detail = err && err.status === 409 && err.detail && err.detail.duplicate_sha256 ? err.detail : null;
        if (!detail) throw err;
        const confirmed = await askDuplicateConfirm(warningId, detail, actionLabel);
        if (!confirmed) return null;
        if (currentBody instanceof FormData) {
          const retryBody = new FormData();
          for (const [key, value] of currentBody.entries()) retryBody.append(key, value);
          retryBody.set("confirm_duplicate", "true");
          currentBody = retryBody;
        } else {
          currentBody = { ...(currentBody || {}), confirm_duplicate: true };
        }
      }
    }
  }

  // ----------------------------- R2 预签名直传（大文件模型） -----------------------------
  async function sha256FileHex(file) {
    const subtle = window.crypto && window.crypto.subtle;
    if (!subtle) throw new Error("当前浏览器环境不支持本地 SHA-256，请使用 HTTPS 或 localhost 访问");
    const buffer = await file.arrayBuffer();
    const digest = await subtle.digest("SHA-256", buffer);
    return Array.from(new Uint8Array(digest)).map((byte) => byte.toString(16).padStart(2, "0")).join("");
  }

  async function cancelDirectUpload(uploadKey) {
    if (!uploadKey) return;
    try {
      await api("/api/models/upload-cancel", { method: "POST", body: { upload_key: uploadKey } });
    } catch (_) {
      // 清理是尽力而为：对象可能已过期 / 已被使用；不影响主流程错误提示
    }
  }

  async function directUploadModelFile(file, { modelId = null, completePayload, warningId, actionLabel = "登记", btn }) {
    if (!(window.crypto && window.crypto.subtle)) return { fallback: true };
    setBusy(btn, true, "正在计算 SHA-256…");
    const sha256 = await sha256FileHex(file);
    let ticket;
    try {
      setBusy(btn, true, "正在申请 R2 直传地址…");
      ticket = await api("/api/models/upload-url", {
        method: "POST",
        body: { filename: file.name, file_size: file.size, sha256, model_id: modelId },
      });
    } catch (err) {
      const detail = err && err.detail && typeof err.detail === "object" ? err.detail : null;
      if (err && err.status === 409 && detail && detail.code === "direct_upload_unavailable") {
        return { fallback: true };
      }
      throw err;
    }
    const uploadKey = ticket.upload_key;
    try {
      setBusy(btn, true, "正在直传 R2…");
      const put = await fetch(ticket.upload_url, { method: ticket.method || "PUT", body: file });
      if (!put.ok) throw new Error(`R2 直传失败（HTTP ${put.status}），请稍后重试`);
      const etag = put.headers.get("ETag");
      setBusy(btn, true, "正在校验上传文件…");
      const payload = {
        ...completePayload,
        upload_key: uploadKey,
        sha256,
        file_size: file.size,
      };
      if (etag) payload.etag = etag;
      const result = await submitWithDuplicateConfirm("/api/models/upload-complete", {
        method: "POST",
        body: payload,
        warningId,
        actionLabel,
      });
      if (!result) {
        await cancelDirectUpload(uploadKey);
        return { canceled: true };
      }
      return { model: result };
    } catch (err) {
      await cancelDirectUpload(uploadKey);
      throw err;
    }
  }

  // ----------------------------- 模组下载（GitHub Releases） -----------------------------
  function renderModDownloads(info) {
    const releasesUrl = (info && info.releases_url) || "https://github.com/Inaba-Am/ysm-model-platform/releases";
    const available = Boolean(info && info.available);
    const versionText = available ? `最新版 ${esc(info.version || "—")}` : "暂无可用构建";
    const updatedText = available && info.updated_at ? `更新 ${esc(fmtDate(info.updated_at))}` : "";
    const linkHtml = (url, label) => (available && url
      ? `<a class="mod-download-btn" href="${esc(url)}" target="_blank" rel="noopener">${label}</a>`
      : `<span class="mod-download-btn is-disabled" aria-disabled="true">${label}</span>`);
    const note = available
      ? `<span class="mod-download-meta">${versionText}${updatedText ? ` · ${updatedText}` : ""}</span>`
      : `<span class="mod-download-note">${esc((info && info.message) || "暂无可用构建")}</span><a class="mod-download-releases" href="${esc(releasesUrl)}" target="_blank" rel="noopener">前往 GitHub Releases</a>`;
    document.querySelectorAll("[data-mod-downloads]").forEach((box) => {
      box.innerHTML = `<div class="mod-download-head"><strong>模组下载</strong>${available ? `<span class="mod-download-meta">${versionText}${updatedText ? ` · ${updatedText}` : ""}</span>` : ""}</div>
        <div class="mod-download-links">${linkHtml(info && info.client_url, "客户端模组")}${linkHtml(info && info.server_url, "服务端模组")}</div>
        ${available ? `<div class="mod-download-foot">${versionText}${updatedText ? ` · ${updatedText}` : ""} · <a class="mod-download-releases" href="${esc(releasesUrl)}" target="_blank" rel="noopener">Releases</a></div>` : `<div class="mod-download-foot">${note}</div>`}`;
    });
  }
  async function loadModDownloads() {
    let info = null;
    try {
      info = await api("/api/mods/latest", { auth: false });
    } catch (_) {
      info = { available: false, message: "暂时无法获取模组下载信息，请前往 GitHub Releases 查看", releases_url: "https://github.com/Inaba-Am/ysm-model-platform/releases" };
    }
    state.modDownloads = info;
    renderModDownloads(info);
  }

  // ----------------------------- 本地存储 -----------------------------
  function persistAuth(token, user) {
    state.token = token;
    state.user = user;
    try {
      localStorage.setItem(TOKEN_KEY, token);
      localStorage.setItem(USER_KEY, JSON.stringify(user));
    } catch (_) { /* 隐私模式下仅内存保存 */ }
  }
  function clearAuth() {
    cleanupCoverLoads();
    state.token = null;
    state.user = null;
    state.models = [];
    state.authors = [];
    state.apiKeys = [];
    state.clientTokens = [];
    state.newClientToken = null;
    state.myAuthorizations = null;
    state.devTestAccountAdmin = [];
    state.devTestAccountsAvailable = false;
    state.devSimSubmitting = false;
    state.settings = null;
    state.activeModel = null;
    state.activeAuths = [];
    state.newApiKey = null;
    state.newApiKeyName = "";
    state.market = null;
    state.marketFilters = null;
    state.marketDetail = null;
    state.notifications = null;
    state.adminUsers = null;
    state.adminNotifications = null;
    state.queues = null;
    state.unreadCount = 0;
    state.editingModelId = null;
    state.editingUserId = null;
    state.tempPassword = null;
    state.versions = [];
    try {
      localStorage.removeItem(TOKEN_KEY);
      localStorage.removeItem(USER_KEY);
    } catch (_) { /* ignore */ }
  }
  function restoreToken() {
    try {
      const token = localStorage.getItem(TOKEN_KEY);
      if (token) state.token = token;
    } catch (_) { /* ignore */ }
  }

  // ----------------------------- Toast / 弹窗 -----------------------------
  function toast(message, type = "success", duration = 4200) {
    const root = $("toast-root");
    const node = document.createElement("div");
    node.className = `toast ${type}`;
    const iconName = type === "success" ? "check" : type === "error" ? "alert" : "info";
    node.innerHTML = `<span class="toast-icon">${icon(iconName, 17)}</span><span class="toast-msg"></span>`;
    node.querySelector(".toast-msg").textContent = message;
    root.appendChild(node);
    window.setTimeout(() => {
      node.classList.add("is-leaving");
      window.setTimeout(() => node.remove(), 230);
    }, duration);
  }

  function syncBodyScroll() {
    const anyOpen = document.querySelector(".modal-backdrop:not(.hidden)");
    document.body.style.overflow = anyOpen ? "hidden" : "";
  }
  function openModal(id) {
    const el = $(id);
    if (!el) return;
    el.classList.remove("hidden");
    syncBodyScroll();
  }
  function closeModal(id) {
    const el = $(id);
    if (!el) return;
    el.classList.add("hidden");
    if (id === "authz-modal") {
      state.activeModel = null;
      state.activeAuths = [];
    }
    syncBodyScroll();
  }
  function closeAllModals() {
    document.querySelectorAll(".modal-backdrop").forEach((el) => el.classList.add("hidden"));
    state.activeModel = null;
    state.activeAuths = [];
    syncBodyScroll();
  }
  function askConfirm({ title, message, confirmText = "确认" }) {
    return new Promise((resolve) => {
      state.confirmResolver = resolve;
      $("confirm-title").textContent = title;
      $("confirm-message").textContent = message;
      $("confirm-ok").textContent = confirmText;
      openModal("confirm-modal");
      $("confirm-cancel").focus();
    });
  }
  function resolveConfirm(value) {
    closeModal("confirm-modal");
    const resolve = state.confirmResolver;
    state.confirmResolver = null;
    if (resolve) resolve(Boolean(value));
  }

  function _dynamicDialogHtml({ title, message, bodyHtml, confirmText, cancelText = "取消" }) {
    return `<div class="modal modal-sm" role="dialog" aria-modal="true">
      <header class="modal-head"><div><p class="eyebrow">请选择</p><h2>${esc(title)}</h2></div></header>
      <div class="modal-body">
        <p class="confirm-message">${esc(message || "").replace(/\n/g, "<br>")}</p>
        ${bodyHtml || ""}
        <div class="modal-actions">
          <button type="button" class="btn btn-ghost" data-dyn-cancel>${esc(cancelText)}</button>
          <button type="button" class="btn btn-primary" data-dyn-ok>${esc(confirmText || "确认")}</button>
        </div>
      </div>
    </div>`;
  }
  function askChoice({ title, message, options, confirmText = "确认", cancelText = "取消" }) {
    return new Promise((resolve) => {
      const backdrop = document.createElement("div");
      backdrop.className = "modal-backdrop dynamic-modal";
      backdrop.innerHTML = _dynamicDialogHtml({
        title,
        message,
        confirmText,
        cancelText,
        bodyHtml: `<div class="choice-list">${options.map((opt, idx) => `<label class="choice-option"><input type="radio" name="dyn-choice" value="${esc(opt.value)}" ${idx === 0 ? "checked" : ""}><span><strong>${esc(opt.label)}</strong>${opt.desc ? `<small>${esc(opt.desc)}</small>` : ""}</span></label>`).join("")}</div>`,
      });
      document.body.appendChild(backdrop);
      const finish = (value) => {
        document.removeEventListener("keydown", onKey);
        backdrop.remove();
        syncBodyScroll();
        resolve(value);
      };
      const onKey = (event) => { if (event.key === "Escape") finish(null); };
      document.addEventListener("keydown", onKey);
      backdrop.querySelector("[data-dyn-cancel]").addEventListener("click", () => finish(null));
      backdrop.querySelector("[data-dyn-ok]").addEventListener("click", () => {
        const checked = backdrop.querySelector('input[name="dyn-choice"]:checked');
        finish(checked ? checked.value : null);
      });
      backdrop.addEventListener("click", (event) => { if (event.target === backdrop) finish(null); });
      syncBodyScroll();
    });
  }
  function askSelect({ title, message, options, confirmText = "确认", cancelText = "取消" }) {
    return new Promise((resolve) => {
      const backdrop = document.createElement("div");
      backdrop.className = "modal-backdrop dynamic-modal";
      backdrop.innerHTML = _dynamicDialogHtml({
        title,
        message,
        confirmText,
        cancelText,
        bodyHtml: `<div class="field"><label>请选择</label><select data-dyn-select>${options.map((opt) => `<option value="${esc(opt.value)}">${esc(opt.label)}</option>`).join("")}</select></div>`,
      });
      document.body.appendChild(backdrop);
      const finish = (value) => {
        document.removeEventListener("keydown", onKey);
        backdrop.remove();
        syncBodyScroll();
        resolve(value);
      };
      const onKey = (event) => { if (event.key === "Escape") finish(null); };
      document.addEventListener("keydown", onKey);
      backdrop.querySelector("[data-dyn-cancel]").addEventListener("click", () => finish(null));
      backdrop.querySelector("[data-dyn-ok]").addEventListener("click", () => finish(backdrop.querySelector("[data-dyn-select]").value));
      backdrop.addEventListener("click", (event) => { if (event.target === backdrop) finish(null); });
      syncBodyScroll();
    });
  }

  // ----------------------------- 统一删除 / 清空确认弹窗 -----------------------------
  // 所有删除类操作都必须经过这里：展示对象名称 / ID、授权数量、影响范围；
  // 立即操作需勾选“我确认立即删除”，模型 / 账号 / 清理还需输入对象名称或口令。
  // 取消、关闭、Esc、点击遮罩都 resolve(null)，调用方不得继续调用删除 API。
  function confirmDestructive(options) {
    const {
      title = "确认删除操作",
      objectName = "",
      objectId = "",
      objectMeta = "",
      authorizationCount = null,
      impacts = [],
      modeOptions = null,
      defaultMode = null,
      requireName = false,
      nameCandidates = null,
      nameHint = "",
      forceImmediate = false,
      confirmText = "确认删除",
      immediateText = "我确认立即删除",
      cancelText = "取消",
      notice = "",
    } = options;
    return new Promise((resolve) => {
      const candidates = (nameCandidates || [objectName, objectId])
        .filter((item) => item !== null && item !== undefined && String(item).trim() !== "")
        .map((item) => String(item).trim().toLowerCase());
      const modes = modeOptions && modeOptions.length ? modeOptions : null;
      const initialMode = modes
        ? (modes.find((opt) => opt.value === defaultMode) || modes[0]).value
        : null;
      const modeHtml = modes
        ? `<div class="confirm-modes"><div class="confirm-section-title">执行方式</div><div class="choice-list">${modes.map((opt) => `<label class="choice-option"><input type="radio" name="destructive-mode" value="${esc(opt.value)}" ${opt.value === initialMode ? "checked" : ""}><span><strong>${esc(opt.label)}</strong>${opt.desc ? `<small>${esc(opt.desc)}</small>` : ""}</span></label>`).join("")}</div></div>`
        : "";
      const facts = [
        `<div class="confirm-fact"><span>对象名称</span><strong>${esc(objectName || "—")}</strong></div>`,
        `<div class="confirm-fact"><span>对象 ID</span><code>${esc(objectId || "—")}</code></div>`,
      ];
      if (authorizationCount !== null && authorizationCount !== undefined) {
        facts.push(`<div class="confirm-fact"><span>授权数量</span><strong>${esc(authorizationCount)} 条</strong></div>`);
      }
      if (objectMeta) facts.push(`<div class="confirm-fact wide"><span>对象信息</span><strong>${esc(objectMeta)}</strong></div>`);
      const impactsHtml = impacts.length
        ? `<div class="confirm-impact"><div class="confirm-section-title">影响范围</div><ul>${impacts.map((line) => `<li>${esc(line)}</li>`).join("")}</ul></div>`
        : "";
      const nameHtml = requireName
        ? `<div class="field confirm-name-field"><label for="destructive-confirm-text">输入确认</label><input id="destructive-confirm-text" type="text" maxlength="255" autocomplete="off" spellcheck="false" placeholder="${esc(nameHint || "请输入对象名称 / ID 以确认")}"><p class="field-hint">${esc(nameHint || "请输入对象名称或 ID；完全匹配后确认按钮才可用")}</p></div>`
        : "";
      const backdrop = document.createElement("div");
      backdrop.className = "modal-backdrop dynamic-modal destructive-modal";
      backdrop.innerHTML = `<div class="modal modal-md" role="dialog" aria-modal="true" aria-labelledby="destructive-confirm-title">
        <header class="modal-head">
          <div><p class="eyebrow">二次确认 · 不可撤销</p><h2 id="destructive-confirm-title">${esc(title)}</h2></div>
          <button type="button" class="icon-btn" data-dyn-cancel aria-label="关闭">
            <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M18 6 6 18M6 6l12 12"/></svg>
          </button>
        </header>
        <div class="modal-body">
          ${notice ? `<div class="confirm-notice">${esc(notice)}</div>` : ""}
          <div class="confirm-facts">${facts.join("")}</div>
          ${impactsHtml}
          ${modeHtml}
          ${nameHtml}
          <label class="confirm-check"><input type="checkbox" data-confirm-read><span>我已阅读以上影响，确认执行此操作</span></label>
          <label class="confirm-check is-danger hidden" data-confirm-immediate-wrap><input type="checkbox" data-confirm-immediate><span>${esc(immediateText)}</span></label>
          <div class="form-error hidden" data-confirm-error role="alert"></div>
          <div class="confirm-hint" data-confirm-hint></div>
          <div class="modal-actions">
            <button type="button" class="btn btn-ghost" data-dyn-cancel>${esc(cancelText)}</button>
            <button type="button" class="btn btn-danger-solid" data-dyn-ok disabled>${esc(confirmText)}</button>
          </div>
        </div>
      </div>`;
      document.body.appendChild(backdrop);
      const readBox = backdrop.querySelector("[data-confirm-read]");
      const immediateWrap = backdrop.querySelector("[data-confirm-immediate-wrap]");
      const immediateBox = backdrop.querySelector("[data-confirm-immediate]");
      const nameInput = backdrop.querySelector("#destructive-confirm-text");
      const okBtn = backdrop.querySelector("[data-dyn-ok]");
      const hintEl = backdrop.querySelector("[data-confirm-hint]");
      const selectedMode = () => {
        if (!modes) return null;
        const checked = backdrop.querySelector('input[name="destructive-mode"]:checked');
        return modes.find((opt) => opt.value === (checked ? checked.value : initialMode)) || modes[0];
      };
      const behaviorOf = (opt) => {
        if (opt && opt.behavior) return opt.behavior;
        if (opt && (opt.value === "immediate" || opt.value === "buffer")) return opt.value;
        return forceImmediate ? "immediate" : "none";
      };
      const update = () => {
        const opt = selectedMode();
        const behavior = behaviorOf(opt);
        const needImmediate = behavior === "immediate";
        immediateWrap.classList.toggle("hidden", !needImmediate);
        if (!needImmediate) immediateBox.checked = false;
        const nameOk = !requireName || (nameInput && candidates.includes(nameInput.value.trim().toLowerCase()));
        okBtn.disabled = !(readBox.checked && (!needImmediate || immediateBox.checked) && nameOk);
        let hint = "";
        if (behavior === "buffer") hint = opt && opt.hint ? opt.hint : "进入 7 天待删除，期间可取消";
        else if (needImmediate) hint = `这是立即执行操作：立即生效并不可撤销；请勾选“${immediateText}”。`;
        hintEl.textContent = hint;
        hintEl.classList.toggle("is-buffer", behavior === "buffer");
        hintEl.classList.toggle("is-immediate", behavior === "immediate");
      };
      const finish = (value) => {
        document.removeEventListener("keydown", onKey);
        backdrop.remove();
        syncBodyScroll();
        resolve(value);
      };
      const onKey = (event) => { if (event.key === "Escape") finish(null); };
      document.addEventListener("keydown", onKey);
      backdrop.querySelectorAll("[data-dyn-cancel]").forEach((btn) => btn.addEventListener("click", () => finish(null)));
      backdrop.addEventListener("click", (event) => { if (event.target === backdrop) finish(null); });
      backdrop.querySelectorAll('input[name="destructive-mode"]').forEach((radio) => radio.addEventListener("change", update));
      readBox.addEventListener("change", update);
      immediateBox.addEventListener("change", update);
      if (nameInput) nameInput.addEventListener("input", update);
      okBtn.addEventListener("click", () => {
        if (okBtn.disabled) return;
        const opt = selectedMode();
        finish({
          mode: opt ? opt.value : null,
          behavior: behaviorOf(opt),
          confirmation: {
            confirm: true,
            confirm_text: nameInput ? nameInput.value.trim() : "",
            acknowledge_immediate: immediateBox.checked,
          },
        });
      });
      update();
      syncBodyScroll();
      window.setTimeout(() => readBox.focus(), 20);
    });
  }

  function setBusy(btn, busy, busyText) {
    if (!btn) return;
    if (busy) {
      if (btn.dataset.idleHtml === undefined) btn.dataset.idleHtml = btn.innerHTML;
      btn.classList.add("is-busy");
      btn.disabled = true;
      if (busyText) btn.textContent = busyText;
    } else {
      btn.classList.remove("is-busy");
      btn.disabled = false;
      if (btn.dataset.idleHtml !== undefined) {
        btn.innerHTML = btn.dataset.idleHtml;
        delete btn.dataset.idleHtml;
      }
    }
  }
  function showFormError(el, message) {
    if (!el) return;
    if (!message) {
      el.textContent = "";
      el.classList.add("hidden");
    } else {
      el.textContent = message;
      el.classList.remove("hidden");
    }
  }
  function setAuthNotice(message, kind = "") {
    const el = $("auth-notice");
    el.classList.remove("is-warning", "is-error");
    if (!message) {
      el.textContent = "";
      el.classList.add("hidden");
      return;
    }
    if (kind) el.classList.add(`is-${kind}`);
    el.textContent = message;
    el.classList.remove("hidden");
  }
  async function copyText(text) {
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(text);
      } else {
        const ta = document.createElement("textarea");
        ta.value = text;
        ta.setAttribute("readonly", "");
        ta.style.position = "fixed";
        ta.style.opacity = "0";
        document.body.appendChild(ta);
        ta.select();
        const ok = document.execCommand("copy");
        ta.remove();
        if (!ok) throw new Error("copy rejected");
      }
      toast("已复制到剪贴板", "success", 2200);
    } catch (_) {
      toast("复制失败，请手动选中文本复制", "error");
    }
  }

  // ----------------------------- 认证（生产仅 Microsoft；开发测试仅 Test* 快捷按钮） -----------------------------
  function renderAuthOptions() {
    const dev = state.devTestLoginEnabled === true;
    const oauth = state.microsoftEnabled === true;
    $("dev-login-area").classList.toggle("hidden", !dev);
    // 开发测试模式下：保留 Test* 快捷登录与模拟微软验证登录；若后台已启用 Microsoft OAuth 也同时显示真实按钮
    $("oauth-login-area").classList.toggle("hidden", !oauth);
    if ($("oauth-dev-hint")) $("oauth-dev-hint").classList.toggle("hidden", !(dev && oauth));
    $("oauth-login-unavailable").classList.toggle("hidden", dev || oauth);
    $("auth-title").textContent = "登录";
    $("auth-subtitle").textContent = dev
      ? (oauth
        ? "本地 / 自动化测试模式：可用测试账号快捷登录 / 模拟微软验证登录；已配置的 Microsoft 登录也可尝试（Mojang API 审批完成前最后一步可能 403）。"
        : "本地 / 自动化测试模式：请选择测试账号快捷登录，或填写真实正版 UUID / 玩家名进行模拟微软验证登录。")
      : (oauth ? "使用 Microsoft 账号登录；首次登录自动创建账号并绑定正版 UUID。" : "Microsoft 登录暂未启用，请联系管理员在后台「系统设置」中配置。");
    $("dev-login-buttons").innerHTML = dev
      ? state.devTestAccounts.map((account) => {
          const roleLabel = ROLE_LABELS[account.role] || account.role;
          return `<button type="button" class="btn btn-ghost dev-login-btn" data-dev-login="${esc(account.key)}"><strong>${esc(account.label)}</strong><small>${esc(roleLabel)}</small></button>`;
        }).join("")
      : "";
  }

  async function refreshMicrosoftStatus() {
    try {
      const data = await api("/api/auth/microsoft/status", { auth: false });
      state.microsoftEnabled = Boolean(data && data.enabled);
    } catch (_) {
      state.microsoftEnabled = false;
    }
    renderAuthOptions();
  }

  async function refreshDevLoginOptions() {
    try {
      const data = await api("/api/auth/dev-login/options", { auth: false });
      state.devTestLoginEnabled = Boolean(data && data.enabled);
      state.devTestAccounts = Array.isArray(data && data.accounts) ? data.accounts : [];
    } catch (_) {
      state.devTestLoginEnabled = false;
      state.devTestAccounts = [];
    }
    renderAuthOptions();
  }

  async function refreshAuthStatus() {
    await Promise.all([refreshMicrosoftStatus(), refreshDevLoginOptions()]);
    renderAuthOptions();
  }

  function showAuth() {
    closeAllModals();
    $("app-screen").classList.add("hidden");
    $("public-screen").classList.add("hidden");
    $("auth-screen").classList.remove("hidden");
    state.view = null;
    setAuthNotice("");
    void refreshAuthStatus();
  }

  function handleSessionExpired() {
    if (!state.token && $("app-screen").classList.contains("hidden")) return;
    clearAuth();
    showAuth();
    toast("登录状态已失效，请重新登录", "info");
  }

  function renderUser() {
    const user = state.user;
    if (!user) return;
    $("user-name").textContent = displayName(user);
    $("user-role").textContent = ROLE_LABELS[user.role] || user.role;
    $("user-role").className = `role-tag role-${user.role}`;
    $("user-avatar").setAttribute("data-avatar-wrap", "");
    $("user-avatar").setAttribute("aria-hidden", "true");
    $("user-avatar").innerHTML = avatarInnerHtml(user.avatar_url, displayName(user));
  }

  async function onDevLoginClick(button) {
    const account = button && button.dataset ? button.dataset.devLogin : "";
    if (!account || !state.devTestLoginEnabled) return;
    setAuthNotice("");
    const buttons = document.querySelectorAll("#dev-login-buttons button");
    buttons.forEach((item) => { item.disabled = true; });
    try {
      const res = await api("/api/auth/dev-login", { method: "POST", body: { account }, auth: false });
      persistAuth(res.access_token, res.user);
      toast(`已使用开发测试账号 ${displayName(res.user)} 登录`, "success");
      enterApp();
    } catch (err) {
      if (!err.handled) setAuthNotice(err.message, "error");
    } finally {
      buttons.forEach((item) => { item.disabled = false; });
    }
  }

  async function onDevSimulatedLoginSubmit(event) {
    // 由 #dev-sim-login-btn 的 click 或表单 submit（回车）调用；始终阻止原生表单提交，避免整页刷新丢失登录结果
    if (event && typeof event.preventDefault === "function") event.preventDefault();
    if (!state.devTestLoginEnabled) return;
    if (state.devSimSubmitting) return;
    const uuidInput = $("dev-sim-uuid");
    const nameInput = $("dev-sim-name");
    const uuid = uuidInput ? uuidInput.value.trim() : "";
    const name = nameInput ? nameInput.value.trim() : "";
    setAuthNotice("");
    if (!uuid || !name) {
      setAuthNotice("请填写 Minecraft 正版 UUID 和正版玩家名（游戏内 /ysmplatform status 可查看）", "error");
      return;
    }
    const btn = $("dev-sim-login-btn");
    state.devSimSubmitting = true;
    if (btn) setBusy(btn, true, "正在模拟登录…");
    try {
      const res = await api("/api/auth/dev-login/simulate-microsoft", {
        method: "POST",
        auth: false,
        body: { minecraft_uuid: uuid, minecraft_name: name },
      });
      if (!res || !res.access_token || !res.user) throw new Error("模拟登录响应缺少令牌或用户信息");
      persistAuth(res.access_token, res.user);
      toast(`已使用模拟微软验证登录：${displayName(res.user)}`, "success");
      enterApp();
    } catch (err) {
      if (!err.handled) setAuthNotice(err.message || "模拟微软验证登录失败", "error");
    } finally {
      state.devSimSubmitting = false;
      if (btn) setBusy(btn, false);
    }
  }

  function startMicrosoftOAuth(role) {
    setAuthNotice("");
    if (!state.microsoftEnabled) return;
    const safeRole = role === "author" ? "author" : "player";
    window.location.assign(`/api/auth/microsoft/login?role=${encodeURIComponent(safeRole)}`);
  }

  function onMicrosoftLoginClick() {
    const role = $("oauth-role") ? $("oauth-role").value : "player";
    startMicrosoftOAuth(role);
  }

  const OAUTH_ERROR_MESSAGES = {
    oauth_not_configured: "Microsoft OAuth 未启用或配置不完整，请联系管理员在后台系统设置中配置。",
    oauth_config_error: "Microsoft OAuth 应用配置有误（Client ID / Tenant / Redirect URI / Client Secret），请联系管理员检查。",
    oauth_state_invalid: "Microsoft 登录请求已失效或安全校验失败，请重新点击 Microsoft 登录。",
    oauth_denied: "你已取消 Microsoft 授权或未同意所需权限，登录未完成。",
    oauth_callback_error: "Microsoft 登录返回了错误，请稍后重试或联系管理员。",
    oauth_token_exchange_failed: "Microsoft 授权码无效或已过期，请重新登录。",
    oauth_service_unavailable: "暂时无法连接 Microsoft 登录服务，请稍后重试。",
    author_pending: "作者账号已创建并等待管理员审批，通过后即可使用同一个 Microsoft 账号登录。",
    xbox_no_account: "该微软账号尚未创建 Xbox 档案，请先登录 Xbox 或 Minecraft 官网完成创建后再试。",
    xbox_banned: "该 Xbox 账号已被封禁，无法登录。",
    xbox_region_unavailable: "该账号所在国家或地区不支持 Xbox Live。",
    xbox_parental_restricted: "该账号需要完成 Xbox 成人验证或家长同意后才能登录。",
    xbox_child_account: "该账号是未成年人账号，需由成人将其加入 Microsoft Family 后才能登录。",
    xbox_auth_failed: "Xbox Live 身份验证失败，请稍后重试。",
    xsts_auth_failed: "Xbox 安全令牌（XSTS）授权失败，无法完成 Minecraft 登录。",
    xbox_service_unavailable: "暂时无法连接 Xbox Live 服务，请稍后重试。",
    minecraft_app_not_approved: "Minecraft Services 拒绝了本应用（403）：管理员可能尚未完成 Minecraft API 访问审批，或 Client ID 配置有误。",
    minecraft_no_profile: "该微软账号没有可用的 Minecraft Java Edition 正版档案（未购买、未创建角色，或 Game Pass 尚未初始化）。",
    minecraft_auth_failed: "Minecraft Services 登录失败，请稍后重试。",
    minecraft_service_unavailable: "暂时无法连接 Minecraft Services，请稍后重试。",
    minecraft_profile_invalid: "Minecraft 档案响应异常，未能取得正版 UUID 与玩家名，请稍后重试。",
    oauth_internal_error: "处理 Microsoft 登录时发生服务器内部错误，请稍后重试。",
  };
  function showOAuthError(code) {
    const message = OAUTH_ERROR_MESSAGES[code] || "Microsoft 登录失败，请重试或联系管理员。";
    const kind = code === "author_pending" || code === "oauth_denied" ? "warning" : "error";
    setAuthNotice(message, kind);
  }

  // ----------------------------- 控制台导航 -----------------------------
  const VIEW_META = {
    models: { eyebrow: "工作台", title: "模型管理", subtitle: "登记外链或上传模型本体，自动计算 SHA-256，并按正版 Minecraft UUID 精确授权。" },
    authors: { eyebrow: "管理后台", title: "作者管理", subtitle: "审核 / 禁用 / 修改 / 删除作者账号；作者有未处理模型时需先转移或下架。" },
    users: { eyebrow: "管理后台", title: "用户管理", subtitle: "查看已验证 UUID 与已授权模型，取消授权、禁用账号、重置密码或软删除账号。" },
    queues: { eyebrow: "管理后台", title: "删除 / 撤销队列", subtitle: "7 天缓冲与到期清理队列；可取消缓冲，也可手动执行一次到期清理。" },
    adminnotes: { eyebrow: "管理后台", title: "通知记录", subtitle: "平台发送的全部站内通知记录，用于审计取消授权、删除模型与缓冲事件。" },
    apikeys: { eyebrow: "管理后台", title: "API Key", subtitle: "为后续阶段的服务端插件签发查询凭证；明文只显示一次，禁用立即生效。" },
    settings: { eyebrow: "管理后台", title: "系统设置", subtitle: "管理作者审批策略、Microsoft OAuth 与文件存储根目录；仅管理员可查看 / 修改。" },
    market: { eyebrow: "模型市场", title: "公开模型市场", subtitle: "浏览公开模型、搜索并自助领取授权；领取要求当前登录账号的 Minecraft UUID 已验证。" },
    my: { eyebrow: "玩家中心", title: "我的授权", subtitle: "查看当前账号已获授权的模型列表，并可下载当前生效版本。" },
    notifications: { eyebrow: "消息中心", title: "消息通知", subtitle: "取消授权、删除模型与 7 天缓冲开始 / 到期 / 取消等事件会写入这里。" },
    profile: { eyebrow: "账号管理", title: "个人资料", subtitle: "查看正版验证身份，修改平台展示昵称 display_name；作者可编辑作者简介 bio。Minecraft 正版名与 UUID 不可手改。" },
  };

  function navItems() {
    const role = state.user ? state.user.role : "player";
    if (role === "admin") {
      return [
        { id: "models", label: "模型管理", iconName: "cube", group: "管理后台" },
        { id: "market", label: "公开市场", iconName: "spark", group: "管理后台" },
        { id: "authors", label: "作者管理", iconName: "userCheck", badge: true, group: "管理后台" },
        { id: "users", label: "用户管理", iconName: "user", group: "管理后台" },
        { id: "queues", label: "删除 / 撤销队列", iconName: "clock", group: "管理后台" },
        { id: "adminnotes", label: "通知记录", iconName: "inbox", group: "管理后台" },
        { id: "apikeys", label: "API Key", iconName: "key", group: "管理后台" },
        { id: "settings", label: "系统设置", iconName: "sliders", group: "管理后台" },
        { id: "profile", label: "账号管理", iconName: "user", group: "管理后台" },
      ];
    }
    if (role === "author") {
      // 作者同时拥有完整玩家功能：玩家中心 + 作者工作台两组菜单
      return [
        { id: "market", label: "模型市场", iconName: "spark", group: "玩家中心" },
        { id: "my", label: "我的授权", iconName: "shield", group: "玩家中心" },
        { id: "notifications", label: "消息通知", iconName: "inbox", badge: "unread", group: "玩家中心" },
        { id: "models", label: "我的模型", iconName: "cube", group: "作者工作台" },
        { id: "profile", label: "账号管理", iconName: "user", group: "作者工作台" },
      ];
    }
    return [
      { id: "market", label: "模型市场", iconName: "spark", group: "玩家中心" },
      { id: "my", label: "我的授权", iconName: "shield", group: "玩家中心" },
      { id: "notifications", label: "消息通知", iconName: "inbox", badge: "unread", group: "玩家中心" },
      { id: "profile", label: "账号管理", iconName: "user", group: "玩家中心" },
    ];
  }

  function buildNav() {
    const items = navItems();
    const groups = [];
    for (const item of items) {
      const groupName = item.group || "菜单";
      let group = groups.find((entry) => entry.label === groupName);
      if (!group) {
        group = { label: groupName, items: [] };
        groups.push(group);
      }
      group.items.push(item);
    }
    $("nav").innerHTML = groups.map((group) => `<div class="nav-label">${esc(group.label)}</div>` + group.items.map((item) => {
      const badgeCount = item.badge === "unread" ? state.unreadCount : state.pendingCount;
      const badge = item.badge ? `<span class="nav-badge${badgeCount > 0 ? "" : " hidden"}">${badgeCount}</span>` : "";
      return `<button type="button" class="nav-item${state.view === item.id ? " is-active" : ""}" data-view="${item.id}">${icon(item.iconName, 18)}<span>${item.label}</span>${badge}</button>`;
    }).join("")).join("");
  }
  function setPendingBadge(count) {
    state.pendingCount = count;
    const badge = document.querySelector('#nav [data-view="authors"] .nav-badge');
    if (badge) {
      badge.textContent = String(count);
      badge.classList.toggle("hidden", count === 0);
    }
  }
  function setUnreadBadge(count) {
    state.unreadCount = count;
    document.querySelectorAll('#nav [data-view="notifications"] .nav-badge').forEach((badge) => {
      badge.textContent = String(count);
      badge.classList.toggle("hidden", count === 0);
    });
  }
  async function refreshUnreadCount() {
    if (!state.token) return;
    try {
      const data = await api("/api/notifications/unread-count");
      setUnreadBadge(Number(data.unread_count || 0));
    } catch (_) { /* 静默失败 */ }
  }
  async function refreshPendingCount() {
    try {
      const pending = await api("/api/admin/users?role=author&status=pending");
      if (state.user && state.user.role === "admin") setPendingBadge(pending.length);
    } catch (_) { /* 静默失败，不打断主流程 */ }
  }

  function enterApp() {
    $("auth-screen").classList.add("hidden");
    $("public-screen").classList.add("hidden");
    $("app-screen").classList.remove("hidden");
    state.view = null;
    state.pendingCount = 0;
    state.unreadCount = 0;
    renderUser();
    buildNav();
    const start = state.user.role === "player" ? "my" : "models";
    navigate(start);
    if (state.user.role === "admin") refreshPendingCount();
    refreshUnreadCount();
  }

  function navigate(view) {
    if (!VIEW_META[view]) return;
    if (!navItems().some((item) => item.id === view)) return;
    cleanupCoverLoads();
    state.view = view;
    // 客户端令牌明文只在生成 / 重新生成后显示一次：离开账号管理页即从内存和 DOM 清除
    if (view !== "profile") state.newClientToken = null;
    document.querySelectorAll("#nav .nav-item").forEach((btn) => btn.classList.toggle("is-active", btn.dataset.view === view));
    $("page-eyebrow").textContent = VIEW_META[view].eyebrow;
    $("page-title").textContent = VIEW_META[view].title;
    $("page-subtitle").textContent = VIEW_META[view].subtitle;
    window.scrollTo(0, 0);
    if (view === "models") loadModels();
    else if (view === "authors") loadAuthors();
    else if (view === "users") loadAdminUsers();
    else if (view === "queues") loadQueues();
    else if (view === "adminnotes") loadAdminNotifications();
    else if (view === "apikeys") loadApiKeys();
    else if (view === "settings") loadSettings();
    else if (view === "my") loadMyModels();
    else if (view === "market") loadMarket();
    else if (view === "notifications") loadNotifications();
    else if (view === "profile") loadProfile();
  }

  function renderViewLoading(message) {
    cleanupCoverLoads();
    $("view-root").innerHTML = `<div class="view view-enter"><div class="loading-state"><span class="spinner"></span>${esc(message)}</div></div>`;
  }
  function renderViewError(err) {
    cleanupCoverLoads();
    $("view-root").innerHTML = `<div class="view view-enter"><div class="empty-state"><div class="empty-icon">${icon("alert", 26)}</div><h3>加载失败</h3><p>${esc(err.message || "未知错误")}</p><button type="button" class="btn btn-ghost" data-action="retry-view">${icon("clock", 16)}重试</button></div></div>`;
  }

  // ----------------------------- 模型管理 -----------------------------
  async function loadModels() {
    const seq = (state.modelsRequestSeq = (state.modelsRequestSeq || 0) + 1);
    renderViewLoading("正在加载模型库…");
    try {
      const models = await api("/api/models");
      if (state.view !== "models" || seq !== state.modelsRequestSeq) return;
      state.models = models;
      renderModels();
    } catch (err) {
      if (!err.handled && state.view === "models" && seq === state.modelsRequestSeq) renderViewError(err);
    }
  }

  function renderModels() {
    cleanupCoverLoads();
    const models = state.models;
    const urlCount = models.filter((m) => m.source_type === "url").length;
    const uploadCount = models.filter((m) => m.source_type === "upload").length;
    const scope = state.user.role === "admin" ? "平台全部模型" : "我登记的全部模型";
    const cards = models.length
      ? models.map(modelCardHtml).join("")
      : `<div class="empty-state"><div class="empty-icon">${icon("inbox", 27)}</div><h3>还没有登记任何模型</h3><p>登记一个外链地址，或直接上传模型文件本体。后端会自动计算 SHA-256 与文件大小，随后即可按玩家 UUID 授予访问权限。</p><button type="button" class="btn btn-primary" data-action="open-model-modal">${icon("plus", 16)}登记第一个模型</button></div>`;
    $("view-root").innerHTML = `<div class="view view-enter">
      <div class="stats-grid">
        <div class="stat-card"><div class="stat-icon">${icon("cube", 19)}</div><div class="stat-copy"><small>${scope}</small><strong>${models.length}</strong></div></div>
        <div class="stat-card"><div class="stat-icon is-teal">${icon("link", 19)}</div><div class="stat-copy"><small>外链模型</small><strong>${urlCount}</strong></div></div>
        <div class="stat-card"><div class="stat-icon is-violet">${icon("upload", 19)}</div><div class="stat-copy"><small>上传本体</small><strong>${uploadCount}</strong></div></div>
      </div>
      <div class="section-head"><h2>全部模型 <span class="count-badge">${models.length}</span></h2><div class="section-tools"><span class="section-note">按登记时间倒序 · SHA-256 在登记时自动计算</span><button type="button" class="btn btn-sm btn-primary" data-action="open-model-modal">${icon("plus", 15)}登记模型</button></div></div>
      <div class="model-grid">${cards}</div>
    </div>`;
    hydrateAuthImages($("view-root"));
  }

  // 模型元数据展示：模型作者（原作者）与模型出处；未填写统一显示“未标注”
  function modelCreditLinesHtml(item, options = {}) {
    const clickable = Boolean(options.clickable);
    const creator = String(item && item.model_creator || "").trim();
    const source = String(item && item.model_source || "").trim();
    const valueHtml = (kind, value) => {
      if (!value) return '<span class="meta-empty">未标注</span>';
      if (!clickable) return `<span class="meta-plain">${esc(value)}</span>`;
      return `<button type="button" class="meta-filter-link" data-action="market-filter-${kind}" data-value="${esc(value)}" title="点击按此筛选公开市场">${esc(value)}</button>`;
    };
    return `<div class="model-credit-lines">
      <p class="model-credit-line"><span class="model-credit-label">模型作者：</span>${valueHtml("creator", creator)}</p>
      <p class="model-credit-line"><span class="model-credit-label">模型出处：</span>${valueHtml("source", source)}</p>
    </div>`;
  }

  function modelCardHtml(model) {
    const isUrl = model.source_type === "url";
    const sourceTitle = isUrl ? (model.download_url || "") : "后端受控存储";
    const sourceText = isUrl ? truncateMiddle(model.download_url || "—", 34) : "后端受控存储";
    const isAdmin = state.user && state.user.role === "admin";
    const statusActions = [];
    if (model.status === "pending_delete") {
      statusActions.push(`<button type="button" class="btn btn-sm btn-success-soft" data-action="cancel-delete-model" data-id="${esc(model.id)}">取消删除</button>`);
    }
    if (isAdmin && model.status === "active") {
      statusActions.push(`<button type="button" class="btn btn-sm btn-soft" data-action="takedown-model" data-id="${esc(model.id)}">下架</button>`);
    }
    if (isAdmin && model.status === "taken_down") {
      statusActions.push(`<button type="button" class="btn btn-sm btn-success-soft" data-action="restore-takedown-model" data-id="${esc(model.id)}">恢复下架</button>`);
    }
    if (isAdmin) {
      statusActions.push(`<button type="button" class="btn btn-sm btn-soft" data-action="transfer-model" data-id="${esc(model.id)}">转移作者</button>`);
    }
    return `<article class="model-card">
      <div class="model-cover-wrap">${coverImageHtml(model, "model-cover", { auth: true })}<div class="model-cover-badges">${visibilityBadge(model.is_public)}${modelStatusBadge(model.status)}</div></div>
      <div class="model-card-top">
        <div class="model-icon ${isUrl ? "url" : "upload"}">${icon(isUrl ? "link" : "upload", 21)}</div>
        <div class="model-title">
          <h3>${esc(model.name)}</h3>
          <div class="badge-row">
            <span class="badge ${isUrl ? "is-url" : "is-upload"}">${sourceLabel(model.source_type)}</span>
            <span class="badge">#${esc(model.id)}</span>
            <a class="badge author-link" href="/authors/${encodeURIComponent(model.author_id)}" title="查看平台上传账号的公开资料">平台作者 ${esc(model.author_name || "#" + model.author_id)}</a>
            ${verifiedBadge(model.author_verified_badge)}
            <span class="badge is-violet">${esc(model.version || "未标注")}</span>
            <span class="badge">授权 ${esc(model.authorization_count ?? 0)}</span>
            ${isAdmin && Number(model.duplicate_count || 0) > 0 ? `<span class="badge duplicate-badge" title="存在其他相同 SHA-256 的模型，仅供人工判断">疑似重复 ${esc(model.duplicate_count)}</span>` : ""}
          </div>
        </div>
      </div>
      ${model.description ? `<p class="model-desc">${esc(model.description)}</p>` : ""}
      ${modelCreditLinesHtml(model)}
      ${isAdmin ? adminDuplicateDetailsHtml(model) : ""}
      <dl class="model-meta">
        <div><dt>文件大小</dt><dd>${esc(fmtBytes(model.file_size))}</dd></div>
        <div><dt>来源</dt><dd title="${esc(sourceTitle)}">${esc(sourceText)}</dd></div>
        <div><dt>登记于</dt><dd>${esc(fmtDate(model.created_at))}</dd></div>
        <div><dt>更新于</dt><dd>${esc(fmtDate(model.updated_at))}</dd></div>
        <div class="wide"><dt>SHA-256</dt><dd class="hash-line"><code title="${esc(model.sha256_hash)}">${esc(shortSha(model.sha256_hash))}</code><button type="button" class="icon-btn" data-copy="${esc(model.sha256_hash)}" title="复制完整 SHA-256" aria-label="复制完整 SHA-256">${icon("copy", 14)}</button></dd></div>
      </dl>
      <div class="model-foot">
        <div class="model-foot-meta"><span>最后更新 ${esc(fmtDate(model.updated_at))}</span></div>
        <div class="card-actions">
          <button type="button" class="btn btn-sm btn-soft" data-action="edit-model" data-id="${esc(model.id)}">${icon("sliders", 14)}更新模型</button>
          <button type="button" class="btn btn-sm btn-soft" data-action="view-versions" data-id="${esc(model.id)}">${icon("clock", 14)}版本记录</button>
          <button type="button" class="btn btn-sm btn-soft" data-action="manage-authz" data-id="${esc(model.id)}">${icon("shield", 14)}授权管理</button>
          ${statusActions.join("")}
          <button type="button" class="btn btn-sm btn-ghost-danger" data-action="delete-model" data-id="${esc(model.id)}" title="删除模型">${icon("trash", 14)}删除</button>
        </div>
      </div>
    </article>`;
  }

  // ---------- 登记模型弹窗 ----------
  const FILE_HINT_DEFAULT = "仅允许 .ysm（检查 YSGP 文件头）· 默认最大 20MB · 浏览器计算 SHA-256 并直传 R2（未启用时回退普通上传）";

  function setSourceType(type) {
    const isUrl = type === "url";
    $("fields-url").classList.toggle("hidden", !isUrl);
    $("fields-upload").classList.toggle("hidden", isUrl);
    $("model-url").required = isUrl;
    $("model-url").disabled = !isUrl;
    $("model-sha").disabled = !isUrl;
    $("model-size").disabled = !isUrl;
    $("model-file").required = !isUrl;
    $("model-file").disabled = isUrl;
    $("model-submit").textContent = isUrl ? "登记并计算 SHA-256" : "上传并登记模型";
  }
  function updateFileLabel() {
    const input = $("model-file");
    const file = input.files && input.files[0];
    const drop = input.closest(".file-drop");
    if (file) {
      $("file-pick-label").textContent = file.name;
      $("file-pick-meta").textContent = `${fmtBytes(file.size)} · 浏览器将计算 SHA-256 并直传 R2（未启用时回退普通上传）`;
      drop.classList.add("has-file");
    } else {
      $("file-pick-label").textContent = "点击选择文件";
      $("file-pick-meta").textContent = FILE_HINT_DEFAULT;
      drop.classList.remove("has-file");
    }
  }
  function updateCoverLabel(inputId, labelId) {
    const input = $(inputId);
    const label = $(labelId);
    if (!input || !label) return;
    const file = input.files && input.files[0];
    label.textContent = file ? file.name : "未选择文件";
    label.classList.toggle("has-file", Boolean(file));
  }
  function resetModelForm() {
    $("model-form").reset();
    showFormError($("model-form-error"), "");
    hideDuplicateWarning("model-duplicate-warning");
    const advanced = document.querySelector("#model-form .advanced");
    if (advanced) advanced.open = false;
    updateFileLabel();
    updateCoverLabel("model-cover", "model-cover-name");
    setSourceType("url");
    const checked = document.querySelector('#model-form input[name="source_type"]:checked');
    if (checked) checked.checked = true;
    const publicDefault = document.querySelector('#model-form input[name="is_public"][value="false"]');
    if (publicDefault) publicDefault.checked = true;
  }
  function openModelModal() {
    resetModelForm();
    openModal("model-modal");
    window.setTimeout(() => $("model-name").focus(), 30);
  }

  async function onModelSubmit(event) {
    event.preventDefault();
    showFormError($("model-form-error"), "");
    const name = $("model-name").value.trim();
    if (!name) {
      showFormError($("model-form-error"), "请输入模型名称");
      $("model-name").focus();
      return;
    }
    const source = document.querySelector('#model-form input[name="source_type"]:checked').value;
    const versionLabel = $("model-version") ? $("model-version").value.trim() : "";
    const description = $("model-description") ? $("model-description").value.trim() : "";
    const modelCreator = $("model-creator") ? $("model-creator").value.trim() : "";
    const modelSource = $("model-source") ? $("model-source").value.trim() : "";
    if (modelCreator.length > 100 || modelSource.length > 100) {
      showFormError($("model-form-error"), "模型作者与模型出处均不能超过 100 个字符");
      return;
    }
    const publicInput = document.querySelector('#model-form input[name="is_public"]:checked');
    if (!publicInput) {
      showFormError($("model-form-error"), "请选择公开或不公开");
      return;
    }
    const isPublic = publicInput.value === "true";
    const coverFile = $("model-cover") && $("model-cover").files ? $("model-cover").files[0] : null;
    const btn = $("model-submit");
    let path;
    let body;
    let busyText;
    let uploadFile = null;
    if (source === "url") {
      const url = $("model-url").value.trim();
      if (!/^https?:\/\/[^\s]+$/i.test(url)) {
        showFormError($("model-form-error"), "请输入合法的 http/https 下载地址");
        $("model-url").focus();
        return;
      }
      body = { name, url, is_public: isPublic, version: versionLabel, description, model_creator: modelCreator || null, model_source: modelSource || null };
      const sha = $("model-sha").value.trim();
      const sizeRaw = $("model-size").value.trim();
      if (sha) {
        if (!/^[0-9a-fA-F]{64}$/.test(sha)) {
          showFormError($("model-form-error"), "SHA-256 必须是 64 位十六进制字符串");
          $("model-sha").focus();
          return;
        }
        body.sha256_hash = sha;
      }
      if (sizeRaw !== "") {
        const size = Number(sizeRaw);
        if (!Number.isInteger(size) || size < 0) {
          showFormError($("model-form-error"), "文件大小必须是非负整数（字节）");
          $("model-size").focus();
          return;
        }
        body.file_size = size;
      }
      path = "/api/models";
      busyText = sha && sizeRaw !== "" ? "正在登记模型…" : "正在读取外链并计算 SHA-256…";
    } else {
      uploadFile = $("model-file").files && $("model-file").files[0];
      if (!uploadFile) {
        showFormError($("model-form-error"), "请选择要上传的模型文件");
        return;
      }
      if (!uploadFile.name.toLowerCase().endsWith(".ysm")) {
        showFormError($("model-form-error"), "模型文件仅允许 .ysm 格式");
        return;
      }
      busyText = "正在上传并计算 SHA-256…";
    }
    setBusy(btn, true, busyText);
    let created = null;
    try {
      if (source === "url") {
        created = await submitWithDuplicateConfirm(path, {
          method: "POST",
          body,
          warningId: "model-duplicate-warning",
          actionLabel: "登记",
        });
      } else {
        const completePayload = {
          name,
          is_public: isPublic,
          version: versionLabel,
          description,
          model_creator: modelCreator || null,
          model_source: modelSource || null,
        };
        const direct = await directUploadModelFile(uploadFile, {
          completePayload,
          warningId: "model-duplicate-warning",
          actionLabel: "登记",
          btn,
        });
        if (direct.fallback) {
          setBusy(btn, true, "正在上传并计算 SHA-256…");
          const formBody = new FormData();
          formBody.append("name", name);
          formBody.append("is_public", isPublic ? "true" : "false");
          formBody.append("version", versionLabel);
          formBody.append("description", description);
          formBody.append("model_creator", modelCreator);
          formBody.append("model_source", modelSource);
          formBody.append("file", uploadFile);
          created = await submitWithDuplicateConfirm("/api/models/upload", {
            method: "POST",
            body: formBody,
            warningId: "model-duplicate-warning",
            actionLabel: "登记",
          });
        } else if (direct.model) {
          created = direct.model;
        }
      }
    } catch (err) {
      if (!err.handled) showFormError($("model-form-error"), err.message);
    } finally {
      setBusy(btn, false);
    }
    if (!created) return;
    let coverError = "";
    if (coverFile) {
      const coverBody = new FormData();
      coverBody.append("file", coverFile);
      try {
        await api(`/api/models/${created.id}/cover`, { method: "POST", body: coverBody });
      } catch (err) {
        coverError = err.message;
      }
    }
    closeModal("model-modal");
    resetModelForm();
    if (coverError) toast(`模型已创建，但封面上传失败：${coverError}`, "error", 6000);
    else toast(`模型「${created.name}」已登记，SHA-256 已计算`, "success");
    if (state.view === "models") await loadModels();
  }

  async function handleDeleteModel(id, btn) {
    const model = state.models.find((m) => m.id === id);
    if (!model) return;
    const result = await confirmDestructive({
      title: `删除模型「${model.name}」？`,
      objectName: model.name,
      objectId: `模型 #${model.id}`,
      objectMeta: `平台作者：${model.author_name || "#" + model.author_id} · 来源：${sourceLabel(model.source_type)} · 大小：${fmtBytes(model.file_size)} · 版本：${model.version || "未标注"}`,
      authorizationCount: Number(model.authorization_count || 0),
      impacts: [
        "立即执行：立即撤销全部有效授权；向被授权用户发送站内通知；模型立即从市场 / 我的授权 / 下载中移除（软删除）；文件、封面与旧版本在 7 天后由清理任务物理删除。",
        "7 天缓冲：进入 7 天待删除，期间可取消；缓冲期内已有授权仍可访问但模型从市场隐藏；到期后删除模型、撤销授权并通知用户，随后物理清理文件。",
        "版本记录永久保留；该操作会写入站内通知。",
      ],
      modeOptions: [
        { value: "immediate", label: "立即执行（软删除 + 立即撤销授权）", desc: "立即生效并通知用户；文件 7 天后物理清理。", behavior: "immediate" },
        { value: "buffer", label: "7 天缓冲", desc: "进入 7 天待删除，期间可取消；到期后删除并通知用户。", behavior: "buffer", hint: "进入 7 天待删除，期间可取消" },
      ],
      defaultMode: "buffer",
      requireName: true,
      nameCandidates: [model.name, String(model.id)],
      nameHint: `请输入模型名称「${model.name}」或模型 ID「${model.id}」以确认`,
      confirmText: "确认删除模型",
    });
    if (!result) return;
    setBusy(btn, true);
    try {
      await api(`/api/models/${id}?mode=${result.mode}`, { method: "DELETE", body: result.confirmation });
      toast(result.mode === "buffer" ? `模型「${model.name}」已进入 7 天待删除，期间可取消` : `模型「${model.name}」已删除（软删除，文件 7 天后物理清理）`, "success");
      await loadModels();
      refreshUnreadCount();
    } catch (err) {
      if (!err.handled) toast(err.message, "error");
      setBusy(btn, false);
    }
  }

  // ---------- 授权管理弹窗 ----------
  async function loadShareLink(modelId) {
    const panel = $("share-link-panel");
    if (!panel) return;
    try {
      const data = await api(`/api/models/${modelId}/share-link`);
      if (!state.activeModel || state.activeModel.id !== modelId) return;
      state.shareLink = data;
      renderShareLinkPanel();
    } catch (err) {
      if (state.activeModel && state.activeModel.id === modelId) {
        panel.innerHTML = `<div class="share-link-card"><div class="share-link-head"><strong>分享 / 自动授权链接</strong></div><p class="form-error">${esc(err.message || "读取分享链接失败")}</p></div>`;
      }
    }
  }
  function toDateTimeLocalValue(value) {
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return "";
    const pad = (n) => String(n).padStart(2, "0");
    return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
  }
  function shareLinkSettingsHtml(link) {
    const hasExpiry = Boolean(link && link.expires_at);
    const expiryMode = hasExpiry ? "date" : "permanent";
    const maxClaims = Number(link && link.max_claims) > 0 ? Number(link.max_claims) : 0;
    const maxMode = maxClaims > 0 ? "limited" : "unlimited";
    return `<div class="share-link-settings">
      <div class="field">
        <label for="share-expiry-mode">有效期</label>
        <select id="share-expiry-mode">
          <option value="permanent" ${expiryMode === "permanent" ? "selected" : ""}>永久有效</option>
          <option value="days" ${expiryMode === "days" ? "selected" : ""}>指定天数</option>
          <option value="date" ${expiryMode === "date" ? "selected" : ""}>指定到期时间</option>
        </select>
      </div>
      <div class="field ${expiryMode === "days" ? "" : "hidden"}" id="share-expiry-days-field">
        <label for="share-expires-days">有效天数（1-3650）</label>
        <input id="share-expires-days" type="number" min="1" max="3650" step="1" value="7">
      </div>
      <div class="field ${expiryMode === "date" ? "" : "hidden"}" id="share-expiry-date-field">
        <label for="share-expires-at">到期时间（本地时间）</label>
        <input id="share-expires-at" type="datetime-local" value="${esc(hasExpiry ? toDateTimeLocalValue(link.expires_at) : "")}">
      </div>
      <div class="field">
        <label for="share-max-claims-mode">领取人数上限</label>
        <select id="share-max-claims-mode">
          <option value="unlimited" ${maxMode === "unlimited" ? "selected" : ""}>不限制</option>
          <option value="limited" ${maxMode === "limited" ? "selected" : ""}>指定人数</option>
        </select>
      </div>
      <div class="field ${maxMode === "limited" ? "" : "hidden"}" id="share-max-claims-field">
        <label for="share-max-claims">最大领取人数（1-1000000）</label>
        <input id="share-max-claims" type="number" min="1" max="1000000" step="1" value="${maxClaims || 100}">
      </div>
    </div>`;
  }
  function bindShareLinkSettings() {
    const panel = $("share-link-panel");
    if (!panel) return;
    const sync = () => {
      const expiryMode = $("share-expiry-mode") ? $("share-expiry-mode").value : "permanent";
      const maxMode = $("share-max-claims-mode") ? $("share-max-claims-mode").value : "unlimited";
      $("share-expiry-days-field").classList.toggle("hidden", expiryMode !== "days");
      $("share-expiry-date-field").classList.toggle("hidden", expiryMode !== "date");
      $("share-max-claims-field").classList.toggle("hidden", maxMode !== "limited");
    };
    ["share-expiry-mode", "share-max-claims-mode"].forEach((id) => {
      const el = $(id);
      if (el) el.addEventListener("change", sync);
    });
    sync();
  }
  function readShareLinkSettings() {
    const expiryMode = $("share-expiry-mode") ? $("share-expiry-mode").value : "permanent";
    const maxMode = $("share-max-claims-mode") ? $("share-max-claims-mode").value : "unlimited";
    const payload = {};
    if (expiryMode === "permanent") {
      payload.expires_at = null;
    } else if (expiryMode === "days") {
      const days = Number($("share-expires-days").value);
      if (!Number.isInteger(days) || days < 1 || days > 3650) throw new Error("有效天数必须是 1-3650 的整数");
      payload.expires_in_days = days;
    } else {
      const raw = $("share-expires-at").value;
      if (!raw) throw new Error("请选择到期时间");
      const date = new Date(raw);
      if (Number.isNaN(date.getTime())) throw new Error("到期时间格式不正确");
      payload.expires_at = date.toISOString();
    }
    if (maxMode === "unlimited") {
      payload.max_claims = null;
    } else {
      const maxClaims = Number($("share-max-claims").value);
      if (!Number.isInteger(maxClaims) || maxClaims < 1 || maxClaims > 1000000) throw new Error("最大领取人数必须是 1-1000000 的整数");
      payload.max_claims = maxClaims;
    }
    return payload;
  }
  function renderShareLinkPanel() {
    const panel = $("share-link-panel");
    const link = state.shareLink;
    if (!panel || !state.activeModel) return;
    if (!link) { panel.innerHTML = `<div class="share-link-card"><div class="share-link-head"><strong>分享 / 自动授权链接</strong><span class="badge">读取中…</span></div></div>`; return; }
    if (!link.public_base_url_configured) {
      panel.innerHTML = `<div class="share-link-card"><div class="share-link-head"><strong>分享 / 自动授权链接</strong><span class="badge is-pending">不可用</span></div>
        <input type="text" class="mono" disabled value="" placeholder="管理员尚未配置公网基础地址" aria-label="分享链接（不可用）">
        <p class="field-hint">管理员尚未配置公网基础地址，请联系管理员处理。配置后返回本弹窗即可生成 / 复制分享链接；未配置时不会使用当前请求域名拼接。</p></div>`;
      return;
    }
    if (!link.exists) {
      panel.innerHTML = `<div class="share-link-card"><div class="share-link-head"><strong>分享 / 自动授权链接</strong><span class="badge">未生成</span></div>
        <p class="field-hint">生成后可通过链接分享给玩家；未注册用户先经 Microsoft OAuth 登录并绑定正版 UUID，返回领取页后自动领取授权。模型可以不公开，凭有效链接即可领取；默认永久有效、不限领取人数，可在生成前配置有效期与领取人数上限。</p>
        ${shareLinkSettingsHtml(null)}
        <div class="share-link-actions"><button type="button" class="btn btn-sm btn-primary" data-share-action="generate">生成分享链接</button></div></div>`;
    } else {
      const statusBadge = link.enabled ? '<span class="badge is-success"><span class="badge-dot"></span>已启用</span>' : '<span class="badge is-danger"><span class="badge-dot"></span>已禁用</span>';
      const count = Number(link.claim_count || 0);
      const maxClaims = Number(link.max_claims) > 0 ? Number(link.max_claims) : null;
      const remaining = link.remaining_claims !== null && link.remaining_claims !== undefined
        ? Number(link.remaining_claims)
        : (maxClaims ? Math.max(0, maxClaims - count) : null);
      const quotaText = maxClaims ? `已领取 ${count} / ${maxClaims} 人 · 剩余 ${remaining} 人` : `已领取 ${count} 人 · 不限制`;
      const expiryText = link.expires_at ? `有效期至 ${fmtDate(link.expires_at)}${link.expired ? "（已过期）" : ""}` : "永久有效";
      const expiryBadge = link.expired ? '<span class="badge is-danger">已过期</span>' : "";
      const fullBadge = !link.expired && maxClaims && count >= maxClaims ? '<span class="badge is-pending">已满员</span>' : "";
      panel.innerHTML = `<div class="share-link-card"><div class="share-link-head"><strong>分享 / 自动授权链接</strong>${statusBadge}${expiryBadge}${fullBadge}<span class="badge">${esc(quotaText)}</span></div>
        <div class="share-link-row"><input id="share-link-url" type="text" class="mono" readonly value="${esc(link.share_url || "")}" placeholder="${link.share_url ? "" : "分享链接令牌无法解密，请重新生成"}"><button type="button" class="btn btn-sm btn-primary" data-copy="${esc(link.share_url || "")}" ${link.share_url ? "" : "disabled"}>复制链接</button></div>
        <p class="field-hint">${esc(expiryText)} · ${esc(quotaText)}</p>
        ${shareLinkSettingsHtml(link)}
        <div class="share-link-actions"><button type="button" class="btn btn-sm btn-primary" data-share-action="save-settings">保存有效期 / 上限</button><button type="button" class="btn btn-sm btn-ghost-danger" data-share-action="regenerate">重新生成（旧链接失效）</button><button type="button" class="btn btn-sm btn-soft" data-share-action="toggle">${link.enabled ? "禁用" : "启用"}</button></div>
        <p class="field-hint">令牌前缀 ${esc(link.token_prefix || "—")}… · 修改有效期 / 领取人数上限后立即生效；重置后旧链接立即失效（已领取的授权不受影响），新链接保留当前有效期 / 上限设置并从 0 重新统计领取人数。禁用后无法领取，可重新启用；再次生成使用当前后台配置的公网基础地址。</p>${link.message ? `<p class="field-hint">${esc(link.message)}</p>` : ""}</div>`;
    }
    panel.querySelectorAll("[data-share-action]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const action = btn.dataset.shareAction;
        if (action === "generate") void handleGenerateShareLink(btn);
        else if (action === "save-settings") void handleSaveShareLinkSettings(btn);
        else if (action === "regenerate") void handleRegenerateShareLink(btn);
        else if (action === "toggle") void handleToggleShareLink(btn);
      });
    });
    bindShareLinkSettings();
  }
  async function handleGenerateShareLink(btn) {
    const model = state.activeModel;
    if (!model) return;
    let settings;
    try {
      settings = readShareLinkSettings();
    } catch (err) {
      toast(err.message || "分享链接参数不合法", "error");
      return;
    }
    if (btn) setBusy(btn, true, "生成中…");
    try {
      const data = await api(`/api/models/${model.id}/share-link`, { method: "POST", body: settings });
      state.shareLink = data;
      renderShareLinkPanel();
      toast("分享链接已生成，可复制发送给玩家", "success");
    } catch (err) {
      if (!err.handled) toast(err.message || "生成分享链接失败", "error");
      if (btn) setBusy(btn, false);
    }
  }
  async function handleSaveShareLinkSettings(btn) {
    const model = state.activeModel;
    if (!model) return;
    let settings;
    try {
      settings = readShareLinkSettings();
    } catch (err) {
      toast(err.message || "分享链接参数不合法", "error");
      return;
    }
    if (btn) setBusy(btn, true, "保存中…");
    try {
      const data = await api(`/api/models/${model.id}/share-link`, { method: "PATCH", body: settings });
      state.shareLink = data;
      renderShareLinkPanel();
      toast("分享链接有效期 / 领取人数上限已保存并立即生效", "success");
    } catch (err) {
      if (!err.handled) toast(err.message || "保存分享链接设置失败", "error");
      if (btn) setBusy(btn, false);
    }
  }
  async function handleRegenerateShareLink(btn) {
    const model = state.activeModel;
    const link = state.shareLink;
    if (!model || !link) return;
    const result = await confirmDestructive({
      title: `重新生成「${model.name}」的分享链接？`,
      objectName: model.name,
      objectId: `模型 #${model.id}`,
      objectMeta: `当前链接已领取 ${link.claim_count ?? 0} 人 · 令牌前缀 ${link.token_prefix || "—"}…`,
      impacts: [
        "重新生成后旧分享链接立即失效，旧链接再也无法领取新授权；已通过旧链接领取的授权继续有效。",
        "新链接的领取人数从 0 重新统计；新链接立即启用，并使用当前系统设置中的 PUBLIC_BASE_URL。",
        "不会删除模型、已有授权、任何文件或历史领取记录。",
      ],
      requireName: true,
      nameCandidates: [model.name, String(model.id)],
      nameHint: `请输入模型名称「${model.name}」或模型 ID「${model.id}」以确认`,
      forceImmediate: true,
      immediateText: "我确认重新生成分享链接，旧链接立即失效",
      confirmText: "重新生成分享链接",
    });
    if (!result) return;
    if (btn) setBusy(btn, true, "生成中…");
    try {
      const data = await api(`/api/models/${model.id}/share-link/regenerate`, { method: "POST", body: result.confirmation });
      state.shareLink = data;
      renderShareLinkPanel();
      toast("分享链接已重新生成，旧链接已失效", "success", 5200);
    } catch (err) {
      if (!err.handled) toast(err.message || "重新生成分享链接失败", "error");
      if (btn) setBusy(btn, false);
    }
  }
  async function handleToggleShareLink(btn) {
    const model = state.activeModel;
    const link = state.shareLink;
    if (!model || !link) return;
    const nextEnabled = !link.enabled;
    if (btn) setBusy(btn, true, nextEnabled ? "启用中…" : "禁用中…");
    try {
      const data = await api(`/api/models/${model.id}/share-link`, { method: "PATCH", body: { enabled: nextEnabled } });
      state.shareLink = data;
      renderShareLinkPanel();
      toast(nextEnabled ? "分享链接已启用" : "分享链接已禁用", "success");
    } catch (err) {
      if (!err.handled) toast(err.message || "更新分享链接状态失败", "error");
      if (btn) setBusy(btn, false);
    }
  }
  async function openAuthzModal(model) {
    state.activeModel = model;
    state.activeAuths = [];
    state.shareLink = null;
    $("authz-title").textContent = model.name;
    $("authz-sub").textContent = `模型 #${model.id} · ${sourceLabel(model.source_type)} · ${fmtBytes(model.file_size)} · ${shortSha(model.sha256_hash)}`;
    $("grant-uuid").value = "";
    showFormError($("grant-error"), "");
    $("authz-count").textContent = "0";
    $("authz-list").innerHTML = `<div class="loading-state"><span class="spinner"></span>正在读取授权列表…</div>`;
    $("share-link-panel").innerHTML = `<div class="share-link-card"><div class="share-link-head"><strong>分享 / 自动授权链接</strong><span class="badge">读取中…</span></div></div>`;
    openModal("authz-modal");
    window.setTimeout(() => $("grant-uuid").focus(), 40);
    await Promise.all([loadAuthorizations(model.id), loadShareLink(model.id)]);
  }

  async function loadAuthorizations(modelId) {
    const list = $("authz-list");
    try {
      const auths = await api(`/api/models/${modelId}/authorizations`);
      if (!state.activeModel || state.activeModel.id !== modelId) return;
      // 只渲染当前有效授权：active 与未到期的 pending_revoke；已撤销 / 已过期 / 待清理记录不显示
      state.activeAuths = (Array.isArray(auths) ? auths : []).filter((a) =>
        a.status === "active"
        || (a.status === "pending_revoke" && a.revoke_after && new Date(a.revoke_after).getTime() > Date.now())
      );
      renderAuthzList();
    } catch (err) {
      if (!err.handled && state.activeModel && state.activeModel.id === modelId) {
        list.innerHTML = `<div class="empty-inline">${esc(err.message)}</div>`;
      }
    }
  }

  function renderAuthzList() {
    const auths = state.activeAuths;
    $("authz-count").textContent = String(auths.filter((a) => a.status === "active").length);
    if (!auths.length) {
      $("authz-list").innerHTML = `<div class="empty-inline">尚未授权任何玩家。可在上方手动填写 Minecraft UUID 授予访问权限（不要求已注册平台账号）。</div>`;
      return;
    }
    $("authz-list").innerHTML = auths.map((a) => `<div class="auth-row">
      <div class="auth-row-icon">${icon("user", 16)}</div>
      <div class="auth-row-info">
        <code class="auth-row-uuid">${esc(a.player_uuid)}</code>
        <div class="auth-row-sub">
          ${authorizationStatusBadge(a.status)}
          <span class="badge">来源：${a.source === "self_claim" ? "自助领取" : a.source === "share_link" ? "分享链接领取" : "手动 UUID 授权"}</span>
          <span class="${a.is_linked_user ? "linked" : "unlinked"}">已绑定平台账号：${a.is_linked_user ? "是" : "否"}</span>
          <span class="sep"></span><span>授权于 ${esc(fmtDate(a.created_at))}</span>
          ${a.revoke_after ? `<span class="sep"></span><span>计划撤销于 ${esc(fmtDate(a.revoke_after))}</span>` : ""}
        </div>
      </div>
      ${a.status === "active" ? `<button type="button" class="btn btn-xs btn-ghost-danger" data-revoke="${esc(a.id)}">撤销</button>` : ""}
      ${a.status === "pending_revoke" ? `<button type="button" class="btn btn-xs btn-success-soft" data-cancel-revoke="${esc(a.id)}">取消撤销</button>` : ""}
    </div>`).join("");
  }

  async function onGrantSubmit(event) {
    event.preventDefault();
    showFormError($("grant-error"), "");
    const model = state.activeModel;
    if (!model) return;
    const input = $("grant-uuid");
    const raw = input.value.trim();
    if (!raw) {
      showFormError($("grant-error"), "请输入玩家的 Minecraft UUID");
      input.focus();
      return;
    }
    const btn = $("grant-submit");
    setBusy(btn, true, "授予中…");
    let granted = false;
    try {
      await api(`/api/models/${model.id}/authorizations`, { method: "POST", body: { minecraft_uuid: raw } });
      granted = true;
    } catch (err) {
      const detail = err && err.detail && typeof err.detail === "object" ? err.detail : null;
      if (!err.handled) showFormError($("grant-error"), detail && detail.code === "authorization_limit_reached" ? (detail.message || err.message) : err.message);
    } finally {
      setBusy(btn, false);
    }
    if (!granted) return;
    input.value = "";
    toast("已授予访问权限", "success");
    await loadAuthorizations(model.id);
    input.focus();
  }

  async function handleRevokeAuthorization(authId, btn) {
    const model = state.activeModel;
    const auth = state.activeAuths.find((a) => a.id === authId);
    if (!model || !auth) return;
    const result = await confirmDestructive({
      title: `撤销「${model.name}」的授权？`,
      objectName: model.name,
      objectId: `授权 #${auth.id} · 模型 #${model.id}`,
      objectMeta: `玩家 UUID：${auth.player_uuid} · 当前状态：${auth.status || "active"} · 来源：${sourceLabel(model.source_type)}`,
      authorizationCount: 1,
      impacts: [
        "立即撤销：该玩家立即失去 /api/models/mine、lookup 与下载权限；向玩家发送站内通知；授权记录保留为 revoked 墓碑并在 7 天后标记清理。",
        "7 天缓冲：进入 7 天待撤销，期间可取消；缓冲期内玩家仍可访问；到期后撤销授权并通知玩家。",
        "已下载到本地的文件不会被平台远程删除。",
      ],
      modeOptions: [
        { value: "immediate", label: "立即撤销", desc: "立即失效并通知玩家；授权记录 7 天后清理。", behavior: "immediate" },
        { value: "buffer", label: "7 天缓冲", desc: "进入 7 天待撤销，期间可取消；到期后撤销并通知玩家。", behavior: "buffer", hint: "进入 7 天待撤销，期间可取消" },
      ],
      defaultMode: "buffer",
      confirmText: "确认撤销授权",
    });
    if (!result) return;
    setBusy(btn, true);
    try {
      await api(`/api/models/${model.id}/authorizations/${authId}?mode=${result.mode}`, { method: "DELETE", body: result.confirmation });
      toast(result.mode === "buffer" ? "已进入 7 天待撤销，期间可取消" : "授权已立即撤销并通知玩家", "success");
      await loadAuthorizations(model.id);
      refreshUnreadCount();
    } catch (err) {
      if (!err.handled) toast(err.message, "error");
      setBusy(btn, false);
    }
  }
  async function handleCancelAuthorizationRevoke(authId, btn) {
    const model = state.activeModel;
    if (!model) return;
    setBusy(btn, true);
    try {
      await api(`/api/models/${model.id}/authorizations/${authId}/cancel-revoke`, { method: "POST" });
      toast("已取消撤销缓冲，授权继续有效", "success");
      await loadAuthorizations(model.id);
    } catch (err) {
      if (!err.handled) toast(err.message, "error");
    } finally {
      setBusy(btn, false);
    }
  }

  // ----------------------------- 模型更新 / 版本记录 -----------------------------

  function findModel(id) {
    return (state.models || []).find((m) => m.id === id);
  }
  function setEditSourceFields() {
    const selected = document.querySelector('#edit-model-form input[name="edit-source"]:checked');
    const mode = selected ? selected.value : "keep";
    $("edit-model-url-fields").classList.toggle("hidden", mode !== "url");
    $("edit-model-file-fields").classList.toggle("hidden", mode !== "upload");
    $("edit-model-url").disabled = mode !== "url";
    $("edit-model-file").disabled = mode !== "upload";
  }
  function openEditModel(id) {
    const model = findModel(id);
    if (!model) return;
    state.editingModelId = id;
    $("edit-model-form").reset();
    updateCoverLabel("edit-model-cover", "edit-model-cover-name");
    showFormError($("edit-model-error"), "");
    $("edit-model-title").textContent = `更新模型 · ${model.name}`;
    $("edit-model-name").value = model.name || "";
    $("edit-model-version").value = model.version === "未标注" ? "" : (model.version || "");
    $("edit-model-description").value = model.description || "";
    $("edit-model-creator").value = model.model_creator || "";
    $("edit-model-source").value = model.model_source || "";
    const publicValue = model.is_public ? "true" : "false";
    const publicRadio = document.querySelector(`#edit-model-form input[name="edit-is-public"][value="${publicValue}"]`);
    if (publicRadio) publicRadio.checked = true;
    const keep = document.querySelector('#edit-model-form input[name="edit-source"][value="keep"]');
    if (keep) keep.checked = true;
    $("edit-model-url").value = "";
    $("edit-model-sha").value = "";
    $("edit-model-size").value = "";
    $("edit-model-unpublish-action").value = "keep";
    $("edit-model-unpublish-mode").value = "immediate";
    $("edit-model-remove-cover").checked = false;
    setEditSourceFields();
    hideDuplicateWarning("edit-model-duplicate-warning");
    const duplicateInfo = $("edit-model-duplicate-info");
    if (duplicateInfo) {
      if (state.user && state.user.role === "admin" && Number(model.duplicate_count || 0) > 0) {
        duplicateInfo.innerHTML = `<div class="duplicate-warning-head">${icon("alert", 18)}<strong>疑似重复：同 SHA-256 其他模型 ${esc(model.duplicate_count)} 个</strong></div>${duplicateSummaryListHtml(model.duplicate_models)}<p class="field-hint">仅提示管理员人工判断；不会自动下架、合并作者或共享授权。</p>`;
        duplicateInfo.classList.remove("hidden");
      } else {
        duplicateInfo.classList.add("hidden");
        duplicateInfo.innerHTML = "";
      }
    }
    openModal("edit-model-modal");
    window.setTimeout(() => $("edit-model-name").focus(), 30);
  }
  async function onEditModelSubmit(event) {
    event.preventDefault();
    showFormError($("edit-model-error"), "");
    const id = state.editingModelId;
    const model = findModel(id);
    if (!model) return;
    const name = $("edit-model-name").value.trim();
    if (!name) {
      showFormError($("edit-model-error"), "请输入模型名称");
      return;
    }
    const version = $("edit-model-version").value.trim();
    const description = $("edit-model-description").value.trim();
    const modelCreator = $("edit-model-creator").value.trim();
    const modelSource = $("edit-model-source").value.trim();
    if (modelCreator.length > 100 || modelSource.length > 100) {
      showFormError($("edit-model-error"), "模型作者与模型出处均不能超过 100 个字符");
      return;
    }
    const publicValue = document.querySelector('#edit-model-form input[name="edit-is-public"]:checked');
    if (!publicValue) {
      showFormError($("edit-model-error"), "请选择公开或不公开");
      return;
    }
    const isPublic = publicValue.value === "true";
    const unpublishAction = $("edit-model-unpublish-action").value;
    let unpublishMode = $("edit-model-unpublish-mode").value;
    const sourceChoice = (document.querySelector('#edit-model-form input[name="edit-source"]:checked') || {}).value || "keep";
    let revokeConfirm = null;
    if (model.is_public && !isPublic && unpublishAction === "revoke") {
      revokeConfirm = await confirmDestructive({
        title: `取消公开并撤销「${model.name}」的已有授权？`,
        objectName: model.name,
        objectId: `模型 #${model.id}`,
        objectMeta: `当前授权：${model.authorization_count ?? 0} 条 · 来源：${sourceLabel(model.source_type)} · 版本：${model.version || "未标注"}`,
        authorizationCount: Number(model.authorization_count || 0),
        impacts: [
          "取消公开：模型立即从公开市场隐藏，不再可被自助领取；不删除模型本体或文件。",
          "撤销已有授权：立即执行会立即撤销全部有效授权并通知用户，玩家立即失去 /api/models/mine、lookup 与下载权限；7 天缓冲则进入 7 天待撤销，期间可取消，到期后撤销并通知用户。",
          "保留已有授权选项不会撤销授权；本确认仅在选择撤销时出现。",
        ],
        modeOptions: [
          { value: "immediate", label: "立即撤销已有授权", desc: "立即失效并通知用户。", behavior: "immediate" },
          { value: "buffer", label: "7 天缓冲撤销已有授权", desc: "进入 7 天待撤销，期间可取消。", behavior: "buffer", hint: "进入 7 天待撤销，期间可取消" },
        ],
        defaultMode: unpublishMode === "buffer" ? "buffer" : "immediate",
        requireName: true,
        nameCandidates: [model.name, String(model.id)],
        nameHint: `请输入模型名称「${model.name}」或模型 ID「${model.id}」以确认`,
        confirmText: "确认取消公开并撤销授权",
      });
      if (!revokeConfirm) return;
      unpublishMode = revokeConfirm.mode;
    }
    let coverConfirm = null;
    if ($("edit-model-remove-cover").checked) {
      coverConfirm = await confirmDestructive({
        title: `移除模型「${model.name}」的封面？`,
        objectName: model.name,
        objectId: `模型 #${model.id}`,
        objectMeta: `当前封面：${model.cover_image_path || "无"}`,
        authorizationCount: Number(model.authorization_count || 0),
        impacts: [
          "立即物理删除当前封面图片文件（在模型更新成功后执行）；封面恢复为占位图。",
          "不撤销任何授权，不向用户发送通知；模型本体与版本记录保留。",
        ],
        requireName: false,
        forceImmediate: true,
        confirmText: "确认移除封面",
      });
      if (!coverConfirm) return;
    }
    const btn = $("edit-model-submit");
    setBusy(btn, true, "正在保存…");
    let saved = null;
    try {
      if (sourceChoice === "upload") {
        const file = $("edit-model-file").files && $("edit-model-file").files[0];
        if (!file) throw new Error("请选择要重新上传的 .ysm 文件");
        if (!file.name.toLowerCase().endsWith(".ysm")) throw new Error("模型文件仅允许 .ysm 格式");
        const completePayload = {
          model_id: id,
          name,
          version,
          description,
          is_public: isPublic,
          model_creator: modelCreator || null,
          model_source: modelSource || null,
        };
        if (model.is_public && !isPublic) {
          completePayload.unpublish_authorization_action = unpublishAction;
          completePayload.unpublish_revoke_mode = unpublishMode;
        }
        if (revokeConfirm) {
          completePayload.confirmation = revokeConfirm.confirmation;
        }
        const direct = await directUploadModelFile(file, {
          modelId: id,
          completePayload,
          warningId: "edit-model-duplicate-warning",
          actionLabel: "更新",
          btn,
        });
        if (direct.fallback) {
          setBusy(btn, true, "正在上传并计算 SHA-256…");
          const body = new FormData();
          body.append("name", name);
          body.append("version", version);
          body.append("description", description);
          body.append("model_creator", modelCreator);
          body.append("model_source", modelSource);
          body.append("is_public", isPublic ? "true" : "false");
          if (model.is_public && !isPublic) {
            body.append("unpublish_authorization_action", unpublishAction);
            body.append("unpublish_revoke_mode", unpublishMode);
          }
          if (revokeConfirm) {
            body.append("confirm", "true");
            body.append("confirm_text", revokeConfirm.confirmation.confirm_text);
            body.append("acknowledge_immediate", revokeConfirm.confirmation.acknowledge_immediate ? "true" : "false");
          }
          body.append("file", file);
          saved = await submitWithDuplicateConfirm(`/api/models/${id}/file`, {
            method: "POST",
            body,
            warningId: "edit-model-duplicate-warning",
            actionLabel: "更新",
          });
        } else if (direct.model) {
          saved = direct.model;
        }
      } else {
        const payload = {
          name,
          version,
          description,
          is_public: isPublic,
          model_creator: modelCreator || null,
          model_source: modelSource || null,
        };
        if (model.is_public && !isPublic) {
          payload.unpublish_authorization_action = unpublishAction;
          payload.unpublish_revoke_mode = unpublishMode;
        }
        if (revokeConfirm) payload.confirmation = revokeConfirm.confirmation;
        if (sourceChoice === "url") {
          const url = $("edit-model-url").value.trim();
          if (!/^https?:\/\/[^\s]+$/i.test(url)) throw new Error("请输入合法的 http/https 下载地址");
          payload.url = url;
          const sha = $("edit-model-sha").value.trim();
          const sizeRaw = $("edit-model-size").value.trim();
          if (sha) payload.sha256_hash = sha;
          if (sizeRaw !== "") payload.file_size = Number(sizeRaw);
        }
        saved = await submitWithDuplicateConfirm(`/api/models/${id}`, {
          method: "PATCH",
          body: payload,
          warningId: "edit-model-duplicate-warning",
          actionLabel: "更新",
        });
      }
      if (!saved) {
        setBusy(btn, false);
        return;
      }
      // 封面：移除或替换（在模型更新成功后执行）
      try {
        if (coverConfirm) {
          await api(`/api/models/${id}/cover`, { method: "DELETE", body: coverConfirm.confirmation });
        } else if ($("edit-model-cover").files && $("edit-model-cover").files[0]) {
          const coverBody = new FormData();
          coverBody.append("file", $("edit-model-cover").files[0]);
          await api(`/api/models/${id}/cover`, { method: "POST", body: coverBody });
        }
      } catch (coverErr) {
        if (!coverErr.handled) toast(`模型已保存，但封面更新失败：${coverErr.message}`, "error", 6000);
      }
    } catch (err) {
      if (!err.handled) showFormError($("edit-model-error"), err.message);
      setBusy(btn, false);
      return;
    }
    setBusy(btn, false);
    if (!saved) return;
    closeModal("edit-model-modal");
    state.editingModelId = null;
    toast(`模型「${saved.name}」已更新`, "success");
    await loadModels();
  }

  function renderVersionItem(version, model) {
    const action = version.source_type === "url"
      ? (version.file_available ? `<button type="button" class="btn btn-xs btn-soft" data-action="open-version-url" data-url="${esc(version.download_url || "")}">打开旧外链</button>` : "")
      : (version.file_available ? `<button type="button" class="btn btn-xs btn-soft" data-action="download-version" data-model="${esc(model.id)}" data-version="${esc(version.id)}">${icon("upload", 13)}下载此版本</button>` : "");
    return `<div class="version-row">
      <div class="version-main">
        <span class="badge ${version.is_current ? "is-success" : ""}">${version.is_current ? "当前版本" : "历史版本"}</span>
        <strong>${esc(version.version || "未标注")}</strong>
        <span class="version-meta">${esc(fmtDate(version.created_at))} · ${esc(fmtBytes(version.file_size))} · ${sourceLabel(version.source_type)}</span>
        <div class="version-sub">${version.description ? esc(version.description) : "（无简介）"}</div>
        <div class="version-sub mono">SHA-256：${esc(shortSha(version.sha256_hash))}${version.file_deleted_at ? ` · 文件已按保留策略清理（${esc(fmtDate(version.file_deleted_at))}）` : ""}</div>
      </div>
      <div class="version-actions">${action}</div>
    </div>`;
  }
  async function openVersionsModal(model) {
    state.versionsModel = model;
    $("versions-title").textContent = `版本记录 · ${model.name}`;
    $("versions-list").innerHTML = `<div class="loading-state"><span class="spinner"></span>正在读取版本记录…</div>`;
    openModal("versions-modal");
    try {
      const versions = await api(`/api/models/${model.id}/versions`);
      state.versions = versions;
      $("versions-list").innerHTML = versions.length
        ? versions.map((v) => renderVersionItem(v, model)).join("")
        : `<div class="empty-inline">暂无版本记录</div>`;
    } catch (err) {
      if (!err.handled) $("versions-list").innerHTML = `<div class="empty-inline">${esc(err.message)}</div>`;
    }
  }
  function handleDownloadVersion(btn) {
    const modelId = Number(btn.dataset.model);
    const versionId = Number(btn.dataset.version);
    const version = (state.versions || []).find((v) => v.id === versionId);
    const suffix = version && version.version ? `-${version.version}` : "";
    downloadWithAuth(`/api/models/${modelId}/versions/${versionId}/download`, `model-${modelId}${suffix}.ysm`);
  }
  async function handleCancelDeleteModel(id, btn) {
    setBusy(btn, true);
    try {
      await api(`/api/models/${id}/cancel-delete`, { method: "POST" });
      toast("已取消删除缓冲", "success");
      await loadModels();
    } catch (err) {
      if (!err.handled) toast(err.message, "error");
      setBusy(btn, false);
    }
  }

  // ----------------------------- 管理员：模型下架 / 恢复 / 转移 -----------------------------

  async function handleTakedownModel(id, btn) {
    const model = findModel(id);
    if (!model) return;
    const result = await confirmDestructive({
      title: `下架模型「${model.name}」？`,
      objectName: model.name,
      objectId: `模型 #${model.id}`,
      objectMeta: `平台作者：${model.author_name || "#" + model.author_id} · 当前公开：${model.is_public ? "是" : "否"} · 状态：${MODEL_STATUS_LABELS[model.status] || model.status}`,
      authorizationCount: Number(model.authorization_count || 0),
      impacts: [
        "下架后模型立即从公开市场隐藏，作者不能自行重新公开；管理员可在模型管理“恢复下架”（仍保持不公开）。",
        "仅下架：保留已有授权，已授权玩家仍可访问；不撤销授权；不向被授权用户发送撤销通知。",
        "下架并撤销授权：立即撤销或进入 7 天待撤销（期间可取消）；撤销时向被授权用户发送站内通知。",
      ],
      modeOptions: [
        { value: "keep", label: "仅下架（保留已有授权）", desc: "不撤销授权、不通知被授权用户。", behavior: "none" },
        { value: "revoke_immediate", label: "下架并立即撤销授权", desc: "立即撤销全部有效授权并通知用户。", behavior: "immediate" },
        { value: "revoke_buffer", label: "下架并 7 天缓冲撤销授权", desc: "通知用户，7 天后撤销；期间可取消撤销。", behavior: "buffer", hint: "进入 7 天待撤销，期间可取消" },
      ],
      defaultMode: "keep",
      requireName: true,
      nameCandidates: [model.name, String(model.id)],
      nameHint: `请输入模型名称「${model.name}」或模型 ID「${model.id}」以确认`,
      confirmText: "确认下架",
    });
    if (!result) return;
    setBusy(btn, true);
    try {
      const payload = {
        revoke_authorizations: result.mode !== "keep",
        revoke_mode: result.mode === "revoke_buffer" ? "buffer" : "immediate",
        confirmation: result.confirmation,
      };
      await api(`/api/admin/models/${id}/takedown`, { method: "POST", body: payload });
      toast(`模型「${model.name}」已下架`, "success");
      await loadModels();
    } catch (err) {
      if (!err.handled) toast(err.message, "error");
      setBusy(btn, false);
    }
  }
  async function handleRestoreTakedown(id, btn) {
    const model = findModel(id);
    if (!model) return;
    const ok = await askConfirm({
      title: "恢复下架模型？",
      message: `模型「${model.name}」将恢复为正常状态（仍保持不公开，可再次编辑公开状态）。`,
      confirmText: "确认恢复",
    });
    if (!ok) return;
    setBusy(btn, true);
    try {
      await api(`/api/admin/models/${id}/restore-takedown`, { method: "POST" });
      toast("模型已恢复", "success");
      await loadModels();
    } catch (err) {
      if (!err.handled) toast(err.message, "error");
      setBusy(btn, false);
    }
  }
  async function handleTransferModel(id, btn) {
    const model = findModel(id);
    if (!model) return;
    let candidates = [];
    try {
      const [authors, admins] = await Promise.all([
        api("/api/admin/users?role=author"),
        api("/api/admin/users?role=admin"),
      ]);
      candidates = [...authors, ...admins].filter((u) => u.status === "active" && !u.deleted_at && u.role !== "player");
    } catch (err) {
      if (!err.handled) toast(err.message, "error");
      return;
    }
    if (!candidates.length) {
      toast("没有可用的目标作者或管理员", "error");
      return;
    }
    const target = await askSelect({
      title: "转移模型作者",
      message: `把模型「${model.name}」转移给其他作者（删除作者前必须先转移或下架其模型）。`,
      options: candidates.map((u) => ({ value: String(u.id), label: `${displayName(u)} (@${u.username} · ${ROLE_LABELS[u.role] || u.role} · #${u.id})` })),
      confirmText: "转移作者",
    });
    if (!target) return;
    setBusy(btn, true);
    try {
      await api(`/api/admin/models/${id}/transfer`, { method: "POST", body: { author_id: Number(target) } });
      toast("已转移模型作者", "success");
      await loadModels();
    } catch (err) {
      if (!err.handled) toast(err.message, "error");
      setBusy(btn, false);
    }
  }

  // ----------------------------- 公开模型市场 -----------------------------

  function emptyMarketState() {
    return { items: [], total: 0, page: 1, pages: 0, q: "", sort: "updated", creator: "", source: "" };
  }
  function marketFilterOptions(values, current, allLabel) {
    const list = Array.isArray(values) ? values.slice() : [];
    if (current && !list.includes(current)) list.push(current);
    list.sort();
    return [`<option value="">${esc(allLabel)}</option>`]
      .concat(list.map((value) => `<option value="${esc(value)}" ${value === current ? "selected" : ""}>${esc(value)}</option>`))
      .join("");
  }
  async function loadMarket() {
    renderViewLoading("正在加载公开模型市场…");
    const m = state.market || (state.market = emptyMarketState());
    const seq = (state.marketRequestSeq = (state.marketRequestSeq || 0) + 1);
    const params = new URLSearchParams({ page: String(m.page || 1), page_size: "16", sort: m.sort || "updated" });
    if (m.q) params.set("q", m.q);
    if (m.creator) params.set("creator", m.creator);
    if (m.source) params.set("source", m.source);
    try {
      const [data, filters] = await Promise.all([
        api(`/api/market/models?${params.toString()}`),
        api("/api/market/filters", { auth: false }).catch(() => ({ creators: [], sources: [] })),
      ]);
      if (state.view !== "market" || seq !== state.marketRequestSeq) return;
      state.market = {
        ...emptyMarketState(),
        items: data.items,
        total: data.total,
        page: data.page,
        pages: data.pages,
        q: m.q || "",
        sort: m.sort || "updated",
        creator: m.creator || "",
        source: m.source || "",
      };
      state.marketFilters = {
        creators: Array.isArray(filters.creators) ? filters.creators : [],
        sources: Array.isArray(filters.sources) ? filters.sources : [],
      };
      renderMarket();
    } catch (err) {
      if (!err.handled && state.view === "market" && seq === state.marketRequestSeq) renderViewError(err);
    }
  }
  function marketCardHtml(item) {
    return `<article class="market-card" data-action="market-detail" data-id="${esc(item.id)}">
      <div class="market-cover-wrap">${coverImageHtml(item, "market-cover")}</div>
      <div class="market-card-body">
        <div class="badge-row"><span class="badge is-violet">${esc(item.version || "未标注")}</span><span class="badge">${esc(fmtBytes(item.file_size))}</span>${item.is_authorized ? '<span class="badge is-success">已领取</span>' : ""}</div>
        <h3>${esc(item.name)}</h3>
        <p class="market-author">平台作者：<a class="author-link" href="/authors/${encodeURIComponent(item.author_id)}" title="查看平台作者公开资料">${esc(item.author_display_name || item.author_name)}</a> ${verifiedBadge(item.author_verified_badge)}</p>
        ${modelCreditLinesHtml(item, { clickable: true })}
        <p class="market-desc">${esc(item.description || "暂无简介")}</p>
        <div class="market-dates"><span>上传 ${esc(fmtDate(item.created_at))}</span><span>更新 ${esc(fmtDate(item.updated_at))}</span></div>
        <button type="button" class="btn btn-sm btn-soft" data-action="market-detail" data-id="${esc(item.id)}">查看详情</button>
      </div>
    </article>`;
  }
  function renderMarket() {
    const m = state.market || emptyMarketState();
    const filters = state.marketFilters || { creators: [], sources: [] };
    const creatorOptions = marketFilterOptions(filters.creators, m.creator || "", "全部模型作者");
    const sourceOptions = marketFilterOptions(filters.sources, m.source || "", "全部模型出处");
    const cards = m.items.length
      ? m.items.map(marketCardHtml).join("")
      : `<div class="empty-state"><div class="empty-icon">${icon("inbox", 27)}</div><h3>没有找到符合条件的模型</h3><p>尝试调整搜索关键词、模型作者或模型出处筛选，或等待作者公开更多模型。</p></div>`;
    const pager = m.pages > 1
      ? `<div class="pager"><button type="button" class="btn btn-sm btn-ghost" data-action="market-page" data-page="${m.page - 1}" ${m.page <= 1 ? "disabled" : ""}>上一页</button><span class="pager-info">第 ${m.page} / ${m.pages} 页 · 共 ${m.total} 个</span><button type="button" class="btn btn-sm btn-ghost" data-action="market-page" data-page="${m.page + 1}" ${m.page >= m.pages ? "disabled" : ""}>下一页</button></div>`
      : "";
    const summaryParts = [];
    if (m.q) summaryParts.push(`搜索：${m.q}`);
    if (m.creator) summaryParts.push(`模型作者：${m.creator}`);
    if (m.source) summaryParts.push(`模型出处：${m.source}`);
    const summary = summaryParts.length ? esc(summaryParts.join(" · ")) : "全部公开模型";
    $("view-root").innerHTML = `<div class="view view-enter">
      <div class="panel market-toolbar">
        <form id="market-search-form" class="market-search-form" novalidate>
          <div class="market-search-row">
            <div class="field market-search-query"><label for="market-q">搜索公开模型</label><input id="market-q" type="search" maxlength="100" placeholder="名称、简介、版本、平台作者、模型作者或出处" value="${esc(m.q || "")}" autocomplete="off"></div>
            <div class="field market-search-sort"><label for="market-sort">排序</label><select id="market-sort"><option value="updated" ${m.sort === "updated" ? "selected" : ""}>最近更新</option><option value="newest" ${m.sort === "newest" ? "selected" : ""}>最新上传</option><option value="name" ${m.sort === "name" ? "selected" : ""}>名称</option></select></div>
            <button type="submit" class="btn btn-primary market-search-btn">${icon("spark", 15)}搜索</button>
          </div>
          <div class="market-filter-row">
            <div class="field"><label for="market-creator">模型作者筛选</label><select id="market-creator">${creatorOptions}</select></div>
            <div class="field"><label for="market-source">模型出处筛选</label><select id="market-source">${sourceOptions}</select></div>
            <button type="button" class="btn btn-sm btn-ghost market-filter-clear" data-action="market-clear-filters">清除筛选</button>
          </div>
        </form>
        <p class="market-search-hint">公开模型可被浏览；登录且 Minecraft UUID 已验证的用户可以点击「自助领取」直接获得授权，无需作者审批。下载仍需有效授权。</p>
      </div>
      <div class="section-head"><h2>公开模型 <span class="count-badge">${m.total}</span></h2><span class="section-note">${summary}</span></div>
      <div class="market-grid">${cards}</div>
      ${pager}
    </div>`;
  }
  function applyMarketFilter(kind, value) {
    if (!state.market) state.market = emptyMarketState();
    const key = kind === "source" ? "source" : "creator";
    state.market[key] = value;
    state.market.page = 1;
    if (state.view !== "market") navigate("market");
    else void loadMarket();
  }
  function applyMarketForm() {
    if (!state.market) state.market = emptyMarketState();
    state.market.q = $("market-q") ? $("market-q").value.trim() : "";
    state.market.sort = $("market-sort") ? $("market-sort").value : "updated";
    state.market.creator = $("market-creator") ? $("market-creator").value : "";
    state.market.source = $("market-source") ? $("market-source").value : "";
    state.market.page = 1;
    void loadMarket();
  }
  function clearMarketFilters() {
    if (!state.market) state.market = emptyMarketState();
    state.market.creator = "";
    state.market.source = "";
    state.market.page = 1;
    void loadMarket();
  }
  async function loadMarketDetail(id) {
    state.view = "marketDetail";
    renderViewLoading("正在加载模型详情…");
    window.scrollTo(0, 0);
    try {
      const item = await api(`/api/market/models/${id}`);
      state.marketDetail = item;
      renderMarketDetail();
    } catch (err) {
      if (!err.handled) {
        $("view-root").innerHTML = `<div class="view view-enter"><div class="empty-state"><div class="empty-icon">${icon("alert", 26)}</div><h3>模型不存在或已下架</h3><p>${esc(err.message)}</p><button type="button" class="btn btn-ghost" data-action="market-back">返回市场</button></div></div>`;
      }
    }
  }
  function renderMarketDetail() {
    const item = state.marketDetail;
    if (!item) return;
    const verified = Boolean(state.user && state.user.minecraft_verified);
    $("view-root").innerHTML = `<div class="view view-enter">
      <div class="detail-top-actions"><button type="button" class="btn btn-sm btn-ghost" data-action="market-back">← 返回市场</button></div>
      <div class="market-detail panel">
        <div class="market-detail-cover">${coverImageHtml(item, "market-detail-img")}</div>
        <div class="market-detail-body">
          <div class="badge-row"><span class="badge is-violet">版本 ${esc(item.version || "未标注")}</span><span class="badge">${sourceLabel(item.source_type)}</span><span class="badge">${esc(fmtBytes(item.file_size))}</span><span class="badge">#${esc(item.id)}</span></div>
          <h2>${esc(item.name)}</h2>
          <p class="market-author">平台作者：<a class="author-link" href="/authors/${encodeURIComponent(item.author_id)}" title="查看平台作者公开资料">${esc(item.author_display_name || item.author_name)}</a> ${verifiedBadge(item.author_verified_badge)}</p>
          ${modelCreditLinesHtml(item, { clickable: true })}
          <p class="market-author-bio"><span>作者简介</span>${esc(item.author_bio || "作者暂未填写简介")}</p>
          <p class="market-detail-desc">${esc(item.description || "暂无简介")}</p>
          <dl class="detail-meta">
            <div><dt>模型大小</dt><dd>${esc(fmtBytes(item.file_size))}</dd></div>
            <div><dt>模型版本</dt><dd>${esc(item.version || "未标注")}</dd></div>
            <div><dt>上传日期</dt><dd>${esc(fmtDate(item.created_at))}</dd></div>
            <div><dt>更新日期</dt><dd>${esc(fmtDate(item.updated_at))}</dd></div>
            <div class="wide"><dt>下载与校验信息</dt><dd>授权后可查看外链地址 / 下载地址与 SHA-256</dd></div>
          </dl>
          ${item.is_authorized
            ? `<button type="button" class="btn btn-primary btn-lg" disabled>${icon("check", 16)}已领取</button><p class="field-hint">你已拥有该模型的有效授权，可在「我的授权」中查看与下载。</p>`
            : verified
              ? `<button type="button" class="btn btn-primary btn-lg" data-action="claim-model" data-id="${esc(item.id)}">${icon("shield", 16)}自助领取授权</button><p class="field-hint">领取后将直接授权给当前已验证的 Minecraft UUID：<code>${esc(state.user.minecraft_uuid || "")}</code>，无需作者审批。</p>`
              : `<div class="oauth-status is-warning">${icon("alert", 17)}<div><strong>当前账号尚未验证正版 Minecraft UUID</strong><p>请使用 Microsoft 账号登录 / 注册并完成验证后，再回到市场领取公开模型。</p></div></div>`}
        </div>
      </div>
    </div>`;
  }
  async function handleClaimModel(id, btn) {
    setBusy(btn, true, "领取中…");
    try {
      const result = await api(`/api/market/models/${id}/claim`, { method: "POST" });
      toast(result.already_authorized ? "你已拥有该模型的授权，无需重复领取" : "授权已到账，可在「我的授权」中查看", "success");
      refreshUnreadCount();
      await loadMarketDetail(id);
    } catch (err) {
      const detail = err && err.detail && typeof err.detail === "object" ? err.detail : null;
      if (!err.handled) toast(detail && detail.code === "authorization_limit_reached" ? (detail.message || err.message) : err.message, "error");
      setBusy(btn, false);
    }
  }

  // ----------------------------- 站内通知 -----------------------------

  function notificationTypeLabel(type) {
    const labels = {
      authorization_granted: "授权已到账",
      authorization_revoke_scheduled: "授权撤销缓冲",
      authorization_revoked: "授权已撤销",
      authorization_revoke_cancelled: "授权撤销已取消",
      model_delete_scheduled: "模型删除缓冲",
      model_deleted: "模型已删除",
      model_delete_cancelled: "模型删除已取消",
      model_taken_down: "模型已下架",
      model_restored: "模型已恢复",
      model_transferred: "模型已转移",
      model_transferred_away: "模型已转出",
    };
    return labels[type] || type;
  }
  async function loadNotifications() {
    renderViewLoading("正在加载消息通知…");
    try {
      const data = await api("/api/notifications?limit=100");
      if (state.view !== "notifications") return;
      state.notifications = data;
      setUnreadBadge(data.unread_count || 0);
      renderNotifications();
    } catch (err) {
      if (!err.handled && state.view === "notifications") renderViewError(err);
    }
  }
  function renderNotifications() {
    const data = state.notifications || { items: [], total: 0, unread_count: 0 };
    const rows = data.items.length
      ? data.items.map((n) => `<div class="notification-row ${n.is_read ? "is-read" : "is-unread"}">
          <div class="notification-icon">${icon(n.is_read ? "check" : "inbox", 17)}</div>
          <div class="notification-main">
            <div class="notification-head"><strong>${esc(n.title)}</strong><span class="badge ${n.is_read ? "" : "is-pending"}">${n.is_read ? "已读" : "未读"}</span><span class="notification-type">${esc(notificationTypeLabel(n.type))}</span></div>
            <p>${esc(n.message)}</p>
            <small>${esc(fmtDate(n.created_at))}${n.model_id ? ` · 模型 #${esc(n.model_id)}` : ""}</small>
          </div>
          ${n.is_read ? "" : `<button type="button" class="btn btn-xs btn-soft" data-action="read-notification" data-id="${esc(n.id)}">标为已读</button>`}
        </div>`).join("")
      : `<div class="empty-inline">暂时没有通知。取消授权、删除模型或 7 天缓冲开始 / 到期 / 取消时会通知你。</div>`;
    $("view-root").innerHTML = `<div class="view view-enter">
      <div class="section-head"><h2>消息通知 <span class="count-badge">${data.unread_count} 未读</span></h2><div class="section-tools"><span class="section-note">共 ${data.total} 条</span><button type="button" class="btn btn-sm btn-soft" data-action="refresh-notifications">${icon("clock", 14)}刷新</button><button type="button" class="btn btn-sm btn-primary" data-action="read-all-notifications" ${data.unread_count ? "" : "disabled"}>全部标为已读</button></div></div>
      <div class="panel notification-list">${rows}</div>
    </div>`;
  }
  async function handleReadNotification(id, btn) {
    setBusy(btn, true);
    try {
      await api(`/api/notifications/${id}/read`, { method: "POST" });
      await loadNotifications();
    } catch (err) {
      if (!err.handled) toast(err.message, "error");
      setBusy(btn, false);
    }
  }
  async function handleReadAllNotifications(btn) {
    setBusy(btn, true, "处理中…");
    try {
      await api("/api/notifications/read-all", { method: "POST" });
      toast("全部通知已标为已读", "success");
      await loadNotifications();
    } catch (err) {
      if (!err.handled) toast(err.message, "error");
      setBusy(btn, false);
    }
  }

  // ----------------------------- 管理员：用户管理 -----------------------------

  function allKnownUsers() {
    return [...(state.adminUsers || []), ...(state.authors || [])];
  }
  function findKnownUser(id) {
    if (state.view === "authors") return (state.authors || []).find((u) => u.id === id);
    if (state.view === "users") return (state.adminUsers || []).find((u) => u.id === id);
    return allKnownUsers().find((u) => u.id === id);
  }
  async function loadAdminUsers() {
    renderViewLoading("正在加载用户列表…");
    try {
      const users = await api("/api/admin/users?include_deleted=true");
      if (state.view !== "users") return;
      state.adminUsers = users;
      renderAdminUsers();
    } catch (err) {
      if (!err.handled && state.view === "users") renderViewError(err);
    }
  }
  function renderAdminUsers() {
    const users = state.adminUsers || [];
    const liveUsers = users.filter((u) => !u.deleted_at && u.status !== "deleted");
    const deletedUsers = users.filter((u) => u.deleted_at || u.status === "deleted");
    const verifyBadge = (u) => u.minecraft_verified
      ? (verifiedBadge(u.verified_badge) || '<span class="badge is-success"><span class="badge-dot"></span>已验证</span>')
      : '<span class="badge is-pending">未验证</span>';
    const rows = users.length ? users.map((u) => {
      const authHtml = (u.authorized_models || []).length
        ? u.authorized_models.map((a) => `<div class="inline-auth"><span>${esc(a.model_name)} ${authorizationStatusBadge(a.status)}</span>${a.status === "pending_revoke" ? `<button type="button" class="btn btn-xs btn-success-soft" data-action="admin-cancel-auth-revoke" data-auth-id="${esc(a.id)}">取消撤销</button>` : `<button type="button" class="btn btn-xs btn-ghost-danger" data-action="admin-revoke-auth" data-auth-id="${esc(a.id)}">取消授权</button>`}</div>`).join("")
        : '<span class="cell-sub">无</span>';
      const active = u.status === "active";
      const isDeleted = Boolean(u.deleted_at) || u.status === "deleted";
      return `<tr>
        <td><div class="table-user">${avatarHtml(u, "avatar-sm")}<div><span class="cell-main">${esc(displayName(u))}</span><span class="cell-sub">@${esc(u.username)} · #${esc(u.id)} · ${esc(ROLE_LABELS[u.role] || u.role)}</span><span class="cell-sub">Minecraft 正版名：${esc(u.minecraft_name || "—（未验证）")}</span></div></div></td>
        <td><code class="mono-text">${esc(u.minecraft_uuid || "—")}</code></td>
        <td>${verifyBadge(u)}</td>
        <td>${authHtml}${u.model_count ? `<span class="cell-sub">名下模型 ${esc(u.model_count)} 个</span>` : ""}</td>
        <td>${isDeleted ? '<span class="badge is-danger"><span class="badge-dot"></span>已软删除（可恢复）</span>' : u.status === "active" ? '<span class="badge is-success"><span class="badge-dot"></span>正常</span>' : u.status === "disabled" ? '<span class="badge is-danger"><span class="badge-dot"></span>已禁用</span>' : `<span class="badge">${esc(userStatusLabel(u.status))}</span>`}</td>
        <td class="nowrap">${esc(fmtDate(u.created_at))}</td>
        <td><div class="table-actions">
          ${isDeleted ? `<button type="button" class="btn btn-xs btn-success-soft" data-action="restore-user" data-id="${esc(u.id)}">恢复账号</button>
          <button type="button" class="btn btn-xs btn-ghost-danger" data-action="permanent-delete-user" data-id="${esc(u.id)}">永久删除</button>` : `<button type="button" class="btn btn-xs btn-soft" data-action="edit-user" data-id="${esc(u.id)}">修改</button>
          <button type="button" class="btn btn-xs ${active ? "btn-ghost-danger" : "btn-success-soft"}" data-action="toggle-user-status" data-id="${esc(u.id)}">${active ? "禁用" : "启用"}</button>
          ${state.devTestLoginEnabled ? `<button type="button" class="btn btn-xs btn-soft" data-action="reset-password" data-id="${esc(u.id)}">重置密码（开发）</button>` : ""}
          <button type="button" class="btn btn-xs btn-ghost-danger" data-action="delete-user" data-id="${esc(u.id)}">软删除</button>
          <button type="button" class="btn btn-xs btn-ghost-danger" data-action="permanent-delete-user" data-id="${esc(u.id)}">永久删除</button>`}
        </div></td>
      </tr>`;
    }).join("") : `<tr><td colspan="7"><div class="empty-inline">暂无用户</div></td></tr>`;
    $("view-root").innerHTML = `<div class="view view-enter">
      <div class="stats-grid">
        <div class="stat-card"><div class="stat-icon">${icon("user", 19)}</div><div class="stat-copy"><small>未删除用户</small><strong>${liveUsers.length}</strong></div></div>
        <div class="stat-card"><div class="stat-icon is-teal">${icon("shield", 19)}</div><div class="stat-copy"><small>已验证正版 UUID（未删除）</small><strong>${liveUsers.filter((u) => u.minecraft_verified).length}</strong></div></div>
        <div class="stat-card"><div class="stat-icon is-rose">${icon("alert", 19)}</div><div class="stat-copy"><small>已禁用 / 已软删除</small><strong>${liveUsers.filter((u) => u.status === "disabled").length} / ${deletedUsers.length}</strong></div></div>
      </div>
      <div class="panel">
        <div class="panel-head"><h2>${icon("user", 17)}全部用户 <span class="count-badge">${users.length}</span></h2><p>管理员可查看 display_name、minecraft_name 与 UUID 验证状态，取消授权、修改显示名、禁用、软删除或永久删除账号；已软删除账号也在此列出，可恢复或永久删除（软删除不再占用 UUID）</p></div>
        <div class="table-wrap"><table class="data-table">
          <thead><tr><th>用户</th><th>Minecraft UUID</th><th>正版验证</th><th>已授权模型</th><th>状态</th><th>注册时间</th><th style="text-align:right">操作</th></tr></thead>
          <tbody>${rows}</tbody>
        </table></div>
      </div>
      <div class="info-strip">${icon("info", 16)}<span>「不能删除最后一个管理员」：禁用 / 降级 / 软删除 / 永久删除最后一个活跃管理员都会被拒绝；作者名下仍有未处理模型（或因审计外键保留的历史模型行）时禁止永久删除，需先转移作者。软删除保留数据库行 / 审计与通知，可恢复；永久删除会物理删除账号及其客户端令牌 / 通知，并释放用户名与 UUID（授权按 player_uuid 保留，之后同一 UUID 重新注册可能继承残留授权，请先在「已授权模型」中取消或撤销）。删除当前登录的管理员自己会立即退出登录，仅当还有其他活跃管理员时允许。</span></div>
    </div>`;
  }
  function findAdminAuthorization(authId) {
    for (const user of allKnownUsers()) {
      for (const auth of (user.authorized_models || [])) {
        if (auth.id === authId) return { auth, user };
      }
    }
    return { auth: null, user: null };
  }
  async function handleAdminRevokeAuth(authId, btn) {
    const found = findAdminAuthorization(authId);
    const auth = found.auth || { id: authId, model_name: "未知模型", model_id: null, player_uuid: "" };
    const user = found.user;
    const result = await confirmDestructive({
      title: `取消授权 #${authId}？`,
      objectName: auth.model_name || `模型 #${auth.model_id}`,
      objectId: `授权 #${authId} · 模型 #${auth.model_id ?? "?"}`,
      objectMeta: `被授权用户：${user ? (displayName(user) + " (@" + user.username + " #" + user.id + ")") : "未知用户"} · UUID：${auth.player_uuid || "未知"}`,
      authorizationCount: 1,
      impacts: [
        "立即撤销：该授权立即失效；玩家立即失去 /api/models/mine、lookup 与下载权限；向玩家发送站内通知；授权记录保留为 revoked 墓碑并在 7 天后标记清理。",
        "7 天缓冲：进入 7 天待撤销，期间可取消；缓冲期内仍有效；到期后撤销授权并通知玩家。",
        "不会物理删除玩家已下载到本地的文件。",
      ],
      modeOptions: [
        { value: "immediate", label: "立即撤销", desc: "立即失效并通知玩家。", behavior: "immediate" },
        { value: "buffer", label: "7 天缓冲", desc: "进入 7 天待撤销，期间可取消。", behavior: "buffer", hint: "进入 7 天待撤销，期间可取消" },
      ],
      defaultMode: "buffer",
      confirmText: "确认取消授权",
    });
    if (!result) return;
    setBusy(btn, true);
    try {
      await api(`/api/admin/authorizations/${authId}?mode=${result.mode}`, { method: "DELETE", body: result.confirmation });
      toast(result.mode === "buffer" ? "授权已进入 7 天待撤销，期间可取消" : "授权已立即撤销并通知玩家", "success");
      await reloadAdminUserView();
    } catch (err) {
      if (!err.handled) toast(err.message, "error");
      setBusy(btn, false);
    }
  }
  async function handleAdminCancelAuthRevoke(authId, btn) {
    setBusy(btn, true);
    try {
      await api(`/api/admin/authorizations/${authId}/cancel-revoke`, { method: "POST" });
      toast("已取消撤销缓冲", "success");
      await reloadAdminUserView();
    } catch (err) {
      if (!err.handled) toast(err.message, "error");
      setBusy(btn, false);
    }
  }
  async function reloadAdminUserView() {
    if (state.view === "authors") await loadAuthors();
    else if (state.view === "users") await loadAdminUsers();
    else if (state.view === "queues") await loadQueues();
  }
  async function handleToggleUserStatus(id, btn) {
    const user = findKnownUser(id);
    if (!user) return;
    const next = user.status === "active" ? "disabled" : "active";
    setBusy(btn, true);
    try {
      await api(`/api/admin/users/${id}`, { method: "PATCH", body: { status: next } });
      toast(next === "disabled" ? `已禁用账号 @${user.username}` : `已启用账号 @${user.username}`, "success");
      await reloadAdminUserView();
    } catch (err) {
      if (!err.handled) toast(err.message, "error");
      setBusy(btn, false);
    }
  }
  async function handleDeleteUser(id, btn) {
    const user = findKnownUser(id);
    if (!user) return;
    const result = await confirmDestructive({
      title: `软删除账号「${displayName(user)}」？`,
      objectName: displayName(user),
      objectId: `@${user.username} · 用户 #${user.id}`,
      objectMeta: `角色：${ROLE_LABELS[user.role] || user.role} · 状态：${userStatusLabel(user.status)} · 名下模型：${user.model_count ?? 0} 个 · 已授权模型：${(user.authorized_models || []).length} 个`,
      authorizationCount: (user.authorized_models || []).length,
      impacts: [
        "软删除账号：立即标记 deleted / deleted_at；账号不能登录，已有令牌立即失效；数据库行、审计记录与通知保留（非物理删除数据库行）。",
        "不撤销该用户已获得的模型授权记录，也不发送新的站内通知；被删除账号无法再访问。",
        "若该账号是最后一个 active 管理员，或作者仍有未处理模型（active / pending_delete），后端会拒绝删除，需先处理模型。",
        "不涉及模型文件清理；模型文件只在其所属模型被删除并到期清理时处理。",
      ],
      requireName: true,
      nameCandidates: [user.username, user.minecraft_name, String(user.id)],
      nameHint: `请输入用户名「${user.username}」或用户 ID「${user.id}」以确认`,
      forceImmediate: true,
      confirmText: "确认软删除账号",
    });
    if (!result) return;
    setBusy(btn, true);
    try {
      await api(`/api/admin/users/${id}`, { method: "DELETE", body: result.confirmation });
      toast(`账号 @${user.username} 已软删除（非物理删除，无法再登录）`, "success");
      await reloadAdminUserView();
    } catch (err) {
      if (!err.handled) toast(err.message, "error", 6000);
      setBusy(btn, false);
    }
  }
  async function handleRestoreUser(id, btn) {
    const user = findKnownUser(id);
    if (!user) return;
    setBusy(btn, true, "恢复中…");
    try {
      const restored = await api(`/api/admin/users/${id}/restore`, { method: "POST" });
      toast(`账号 @${user.username} 已恢复（状态 ${userStatusLabel(restored.status)}）`, "success", 5000);
      await reloadAdminUserView();
    } catch (err) {
      if (!err.handled) toast(err.message || "恢复账号失败", "error", 6000);
      setBusy(btn, false);
    }
  }
  async function handlePermanentDeleteUser(id, btn) {
    const user = findKnownUser(id);
    if (!user) return;
    const isSelf = Boolean(state.user && Number(state.user.id) === Number(user.id));
    const result = await confirmDestructive({
      title: `永久删除账号「${displayName(user)}」？`,
      notice: isSelf ? "警告：你正在永久删除当前登录的管理员账号（你自己）。操作成功后你的登录会立即失效并被退出，且不可恢复。" : "",
      objectName: displayName(user),
      objectId: `@${user.username} · 用户 #${user.id}`,
      objectMeta: `角色：${ROLE_LABELS[user.role] || user.role} · 状态：${userStatusLabel(user.status)} · 名下模型：${user.model_count ?? 0} 个 · 已授权模型：${(user.authorized_models || []).length} 个${isSelf ? " · 当前登录账号（自己）" : ""}`,
      authorizationCount: (user.authorized_models || []).length,
      impacts: [
        "永久删除（硬删除）：从 users 表物理删除该账号，不可恢复；用户名、显示名与该 Minecraft UUID 的占用立即释放，之后同一 UUID 可以重新注册 / 登录。",
        "同时物理删除该账号的 client_tokens（旧客户端令牌立即失效，客户端请求返回 401）、站内通知与 OAuth 登录兑换码；不会产生外键残留错误。",
        "模型授权记录按 player_uuid 保留（user_id 置空）：同一 UUID 重新注册后可能重新获得残留授权；如需彻底取消，请先在「已授权模型」中取消授权，或由作者 / 管理员在模型授权管理中撤销后再硬删除。",
        "若该账号是最后一个活跃管理员，或名下仍有未处理模型 / 受外键保护的历史模型行，后端会拒绝；管理员可删除自己，但仅当还有其他活跃管理员，成功后将被立即退出登录。",
        "不会删除模型文件、客户端本地文件或其他账号数据；软删除只是标记 deleted，本操作是真正的永久删除。",
      ],
      requireName: true,
      nameCandidates: [user.username, user.minecraft_name, String(user.id)],
      nameHint: `请输入用户名「${user.username}」或用户 ID「${user.id}」以确认永久删除`,
      forceImmediate: true,
      immediateText: "我确认永久删除，不可恢复",
      confirmText: "确认永久删除账号",
    });
    if (!result) return;
    setBusy(btn, true, "永久删除中…");
    try {
      await api(`/api/admin/users/${id}/permanent`, { method: "DELETE", body: result.confirmation });
      toast(`账号 @${user.username} 已永久删除${isSelf ? "，当前登录已失效" : ""}`, "success", 5000);
      if (isSelf) {
        clearAuth();
        showAuth();
        return;
      }
      await reloadAdminUserView();
    } catch (err) {
      if (!err.handled) toast(err.message || "永久删除账号失败", "error", 6500);
      setBusy(btn, false);
    }
  }
  function openEditUserModal(id) {
    const user = findKnownUser(id);
    if (!user) return;
    state.editingUserId = id;
    $("edit-user-form").reset();
    showFormError($("edit-user-error"), "");
    $("edit-user-title").textContent = `修改账号 · ${displayName(user)}`;
    $("edit-user-username").value = user.username;
    $("edit-user-role").value = user.role;
    $("edit-user-status").value = user.status === "pending" ? "pending" : (user.status === "active" ? "active" : "disabled");
    $("edit-user-displayname").value = user.display_name || user.minecraft_name || user.username || "";
    $("edit-user-identity").innerHTML = `<span>Minecraft 正版名：<code>${esc(user.minecraft_name || "未验证")}</code></span><br><span>UUID：<code>${esc(user.minecraft_uuid || "—")}</code></span><br><span>UUID 验证：${user.minecraft_verified ? "已验证" : "未验证"}${user.minecraft_verified && user.verified_badge ? " · " + esc(user.verified_badge) : ""}</span><br><small>由 Microsoft OAuth 自动同步，不能在此手改。</small>`;
    openModal("edit-user-modal");
  }
  async function onEditUserSubmit(event) {
    event.preventDefault();
    showFormError($("edit-user-error"), "");
    const id = state.editingUserId;
    if (!id) return;
    const btn = $("edit-user-submit");
    const payload = {
      role: $("edit-user-role").value,
      display_name: $("edit-user-displayname").value.trim(),
    };
    const statusValue = $("edit-user-status").value;
    if (statusValue !== "pending") payload.status = statusValue;
    setBusy(btn, true, "保存中…");
    try {
      await api(`/api/admin/users/${id}`, { method: "PATCH", body: payload });
      toast("账号信息已更新", "success");
      closeModal("edit-user-modal");
      state.editingUserId = null;
      await reloadAdminUserView();
    } catch (err) {
      if (!err.handled) showFormError($("edit-user-error"), err.message);
    } finally {
      setBusy(btn, false);
    }
  }
  async function handleResetPassword(id, btn) {
    const user = findKnownUser(id);
    if (!user) return;
    const ok = await askConfirm({
      title: "重置登录密码？",
      message: `将为账号 @${user.username} 生成一次临时密码并替换原有本地密码哈希。临时密码只在接下来弹窗中显示一次。`,
      confirmText: "生成临时密码",
    });
    if (!ok) return;
    setBusy(btn, true, "生成中…");
    try {
      const result = await api(`/api/admin/users/${id}/reset-password`, { method: "POST", body: {} });
      state.tempPassword = result.temporary_password;
      $("password-modal-title").textContent = `临时密码 · @${result.username}`;
      $("password-modal-value").textContent = result.temporary_password;
      $("password-modal-copy").dataset.copy = result.temporary_password;
      openModal("password-modal");
      toast("临时密码已生成，请立即复制", "success");
    } catch (err) {
      if (!err.handled) toast(err.message, "error");
    } finally {
      setBusy(btn, false);
    }
  }

  // ----------------------------- 管理员：删除 / 撤销队列与通知记录 -----------------------------

  async function loadQueues() {
    renderViewLoading("正在加载队列…");
    try {
      const data = await api("/api/admin/queues");
      if (state.view !== "queues") return;
      state.queues = data;
      renderQueues();
    } catch (err) {
      if (!err.handled && state.view === "queues") renderViewError(err);
    }
  }
  function renderQueueTable(items, emptyText, kind) {
    if (!items || !items.length) return `<div class="empty-inline">${esc(emptyText)}</div>`;
    const rows = items.map((item) => {
      const action = kind === "pendingModel"
        ? `<button type="button" class="btn btn-xs btn-success-soft" data-action="admin-cancel-model-delete" data-id="${esc(item.id)}">取消删除</button>`
        : kind === "pendingAuth"
          ? `<button type="button" class="btn btn-xs btn-success-soft" data-action="admin-cancel-auth-revoke" data-auth-id="${esc(item.id)}">取消撤销</button>`
          : "";
      return `<tr>
        <td>${esc(item.kind === "model_delete" ? "模型删除" : "授权撤销")}</td>
        <td><span class="cell-main">${esc(item.model_name || "—")}</span><span class="cell-sub">${esc(item.target || "—")} · #${esc(item.id)}</span></td>
        <td><span class="badge">${esc(item.mode === "buffer" ? "7 天缓冲" : "立即执行")}</span></td>
        <td>${esc(item.status)}</td>
        <td class="nowrap">${esc(fmtDate(item.execute_after || item.purge_after || item.created_at))}</td>
        <td>${action}</td>
      </tr>`;
    }).join("");
    return `<div class="table-wrap"><table class="data-table"><thead><tr><th>类型</th><th>模型 / 目标</th><th>方式</th><th>状态</th><th>执行 / 清理时间</th><th></th></tr></thead><tbody>${rows}</tbody></table></div>`;
  }
  function renderQueues() {
    const q = state.queues || { pending_model_deletions: [], pending_authorization_revocations: [], awaiting_purge_models: [], awaiting_purge_authorizations: [], history: [] };
    $("view-root").innerHTML = `<div class="view view-enter">
      <div class="panel">
        <div class="panel-head"><h2>${icon("clock", 17)}到期清理</h2><p>后台任务按清理间隔自动执行；也可手动立即执行一次</p></div>
        <p class="panel-lead">7 天缓冲到期后撤销授权 / 删除模型并发送通知；已删除模型与已撤销授权在清理宽限期结束后清理文件、保留版本与审计记录。</p>
        <button type="button" class="btn btn-primary" data-action="admin-run-cleanup">${icon("clock", 16)}立即执行到期清理</button>
      </div>
      <div class="panel"><div class="panel-head"><h2>待执行模型删除 <span class="count-badge">${q.pending_model_deletions.length}</span></h2></div>${renderQueueTable(q.pending_model_deletions, "没有处于 7 天删除缓冲的模型。", "pendingModel")}</div>
      <div class="panel"><div class="panel-head"><h2>待执行授权撤销 <span class="count-badge">${q.pending_authorization_revocations.length}</span></h2></div>${renderQueueTable(q.pending_authorization_revocations, "没有处于 7 天撤销缓冲的授权。", "pendingAuth")}</div>
      <div class="panel"><div class="panel-head"><h2>等待清理的已删除模型 <span class="count-badge">${q.awaiting_purge_models.length}</span></h2></div>${renderQueueTable(q.awaiting_purge_models, "没有等待清理的已删除模型。", "")}</div>
      <div class="panel"><div class="panel-head"><h2>等待清理的已撤销授权 <span class="count-badge">${q.awaiting_purge_authorizations.length}</span></h2></div>${renderQueueTable(q.awaiting_purge_authorizations, "没有等待清理的已撤销授权。", "")}</div>
      <div class="panel"><div class="panel-head"><h2>最近队列 / 历史 <span class="count-badge">${q.history.length}</span></h2><p>最多显示 100 条当前队列与已执行记录</p></div>${renderQueueTable(q.history, "暂无记录。", "")}</div>
    </div>`;
  }
  async function handleAdminRunCleanup(btn) {
    const q = state.queues || { pending_model_deletions: [], pending_authorization_revocations: [], awaiting_purge_models: [], awaiting_purge_authorizations: [], history: [] };
    const authCount = (q.pending_authorization_revocations || []).length + (q.awaiting_purge_authorizations || []).length;
    const result = await confirmDestructive({
      title: "立即执行到期清理（物理删除）？",
      objectName: "到期清理任务",
      objectId: "删除 / 撤销队列",
      objectMeta: `待执行模型删除 ${q.pending_model_deletions.length} 个 · 待执行授权撤销 ${q.pending_authorization_revocations.length} 条 · 等待清理模型 ${q.awaiting_purge_models.length} 个 · 等待清理授权 ${q.awaiting_purge_authorizations.length} 条`,
      authorizationCount: authCount,
      impacts: [
        "物理清理：立即执行全部到期的 7 天缓冲，删除已到期模型的本体 / 封面 / 旧版本文件，清理已撤销授权状态；不可撤销。",
        "会撤销到期授权、删除到期模型并通知相关用户；保留版本记录与审计墓碑行，仅物理删除文件。",
        "不处理尚未到期的缓冲项；旧版本文件也会按当前保留策略物理清理。",
      ],
      requireName: true,
      nameCandidates: ["清理", "立即清理", "cleanup"],
      nameHint: "请输入“清理”（或 cleanup）以确认物理清理",
      forceImmediate: true,
      confirmText: "确认立即清理",
    });
    if (!result) return;
    setBusy(btn, true, "清理中…");
    try {
      const summary = await api("/api/admin/cleanup/run", { method: "POST", body: result.confirmation });
      toast(`清理完成：撤销授权 ${summary.authorizations_revoked}、到期删除模型 ${summary.models_deleted}、清理模型 ${summary.models_purged}、清理旧版本文件 ${summary.version_files_deleted}`, "success", 6500);
      await loadQueues();
      refreshUnreadCount();
    } catch (err) {
      if (!err.handled) toast(err.message, "error");
      setBusy(btn, false);
    }
  }
  async function handleAdminCancelModelDelete(id, btn) {
    setBusy(btn, true);
    try {
      await api(`/api/admin/models/${id}/cancel-delete`, { method: "POST" });
      toast("已取消模型删除缓冲", "success");
      await loadQueues();
    } catch (err) {
      if (!err.handled) toast(err.message, "error");
      setBusy(btn, false);
    }
  }
  async function loadAdminNotifications() {
    renderViewLoading("正在加载通知记录…");
    try {
      const data = await api("/api/admin/notifications?limit=200");
      if (state.view !== "adminnotes") return;
      state.adminNotifications = data;
      renderAdminNotifications();
    } catch (err) {
      if (!err.handled && state.view === "adminnotes") renderViewError(err);
    }
  }
  function renderAdminNotifications() {
    const data = state.adminNotifications || { items: [], total: 0 };
    const rows = data.items.length ? data.items.map((n) => `<tr>
        <td class="nowrap">${esc(fmtDate(n.created_at))}</td>
        <td><span class="cell-main">${esc(n.username || (n.user_id ? `#${n.user_id}` : "未关联账号"))}</span><span class="cell-sub">${esc(n.player_uuid || "")}</span></td>
        <td><span class="badge">${esc(notificationTypeLabel(n.type))}</span></td>
        <td><span class="cell-main">${esc(n.title)}</span><span class="cell-sub">${esc(n.message)}</span></td>
        <td>${n.is_read ? "已读" : "未读"}</td>
      </tr>`).join("") : `<tr><td colspan="5"><div class="empty-inline">暂无通知记录</div></td></tr>`;
    $("view-root").innerHTML = `<div class="view view-enter">
      <div class="panel">
        <div class="panel-head"><h2>${icon("inbox", 17)}通知记录 <span class="count-badge">${data.total}</span></h2><p>最新 ${data.items.length} 条 · 仅管理员可查看</p></div>
        <div class="table-wrap"><table class="data-table">
          <thead><tr><th>时间</th><th>接收用户 / UUID</th><th>类型</th><th>标题与内容</th><th>状态</th></tr></thead>
          <tbody>${rows}</tbody>
        </table></div>
      </div>
    </div>`;
  }

  // ----------------------------- 作者审批 -----------------------------
  async function loadAuthors() {
    renderViewLoading("正在加载作者列表…");
    try {
      const authors = await api("/api/admin/users?role=author");
      if (state.view !== "authors") return;
      state.authors = authors;
      setPendingBadge(authors.filter((a) => a.status === "pending").length);
      renderAuthors();
    } catch (err) {
      if (!err.handled && state.view === "authors") renderViewError(err);
    }
  }

  function renderAuthors() {
    const authors = state.authors;
    const pending = authors.filter((a) => a.status === "pending");
    const active = authors.filter((a) => a.status === "active");
    const disabled = authors.filter((a) => a.status === "disabled");
    const requests = pending.map((a) => `<div class="author-request">
      <div class="request-main">
        ${avatarHtml(a)}
        <div class="request-info">
          <p class="request-name">${esc(displayName(a))} <span class="badge">#${esc(a.id)}</span> ${verifiedBadge(a.verified_badge)}</p>
          <div class="request-meta"><span>Minecraft 正版名</span><code>${esc(a.minecraft_name || "未验证")}</code><span>UUID</span><code>${esc(a.minecraft_uuid || "未填写")}</code><span>申请于 ${esc(fmtDate(a.created_at))}</span></div>
        </div>
      </div>
      <div class="request-actions">
        <button type="button" class="btn btn-sm btn-success-soft" data-action="approve-author" data-id="${esc(a.id)}">${icon("check", 14)}通过</button>
        <button type="button" class="btn btn-sm btn-ghost-danger" data-action="reject-author" data-id="${esc(a.id)}">拒绝</button>
      </div>
    </div>`).join("");
    const table = authors.length ? `<div class="table-wrap"><table class="data-table">
      <thead><tr><th>作者</th><th>Minecraft UUID</th><th>正版验证</th><th>状态</th><th>已上传模型</th><th>注册时间</th><th style="text-align:right">操作</th></tr></thead>
      <tbody>${authors.map((a) => `<tr>
        <td><div class="table-user">${avatarHtml(a, "avatar-sm")}<div><span class="cell-main">${a.status === "active" ? `<a class="author-link" href="/authors/${encodeURIComponent(a.id)}" title="查看作者公开资料">${esc(displayName(a))}</a>` : esc(displayName(a))}</span><span class="cell-sub">@${esc(a.username)} · ID #${esc(a.id)}</span><span class="cell-sub">Minecraft 正版名：${esc(a.minecraft_name || "—（未验证）")}</span></div></div></td>
        <td><code class="mono-text">${esc(a.minecraft_uuid || "—")}</code></td>
        <td>${a.minecraft_verified ? (verifiedBadge(a.verified_badge) || '<span class="badge is-success"><span class="badge-dot"></span>已验证</span>') : '<span class="badge is-pending">未验证</span>'}</td>
        <td>${a.status === "active" ? '<span class="badge is-success"><span class="badge-dot"></span>正常</span>' : a.status === "pending" ? '<span class="badge is-pending"><span class="badge-dot"></span>待审批</span>' : '<span class="badge is-danger"><span class="badge-dot"></span>已禁用</span>'}</td>
        <td>${esc(a.model_count ?? 0)}</td>
        <td class="nowrap">${esc(fmtDate(a.created_at))}</td>
        <td><div class="table-actions">${a.status === "pending"
          ? `<button type="button" class="btn btn-xs btn-success-soft" data-action="approve-author" data-id="${esc(a.id)}">通过</button><button type="button" class="btn btn-xs btn-ghost-danger" data-action="reject-author" data-id="${esc(a.id)}">拒绝</button>`
          : `<button type="button" class="btn btn-xs btn-soft" data-action="edit-user" data-id="${esc(a.id)}">修改</button><button type="button" class="btn btn-xs ${a.status === "active" ? "btn-ghost-danger" : "btn-success-soft"}" data-action="toggle-user-status" data-id="${esc(a.id)}">${a.status === "active" ? "禁用" : "启用"}</button><button type="button" class="btn btn-xs btn-ghost-danger" data-action="delete-user" data-id="${esc(a.id)}">删除</button>`}</div></td>
      </tr>`).join("")}</tbody>
    </table></div>` : `<div class="empty-inline">暂无作者账号注册。新作者完成注册后会出现在这里。</div>`;
    $("view-root").innerHTML = `<div class="view view-enter">
      <div class="stats-grid">
        <div class="stat-card"><div class="stat-icon is-rose">${icon("clock", 19)}</div><div class="stat-copy"><small>待审批申请</small><strong>${pending.length}</strong></div></div>
        <div class="stat-card"><div class="stat-icon is-green">${icon("userCheck", 19)}</div><div class="stat-copy"><small>已通过作者</small><strong>${active.length}</strong></div></div>
        <div class="stat-card"><div class="stat-icon is-violet">${icon("user", 19)}</div><div class="stat-copy"><small>已禁用 / 作者总数</small><strong>${disabled.length} / ${authors.length}</strong></div></div>
      </div>
      <div class="panel">
        <div class="panel-head"><h2>${icon("clock", 17)}待审批申请 <span class="count-badge">${pending.length}</span></h2><p>通过后作者可立即登录并登记模型</p></div>
        ${pending.length ? `<div class="request-list">${requests}</div>` : `<div class="empty-ok"><span class="ok-icon">${icon("check", 16)}</span><span>当前没有待审批的作者申请，所有申请都已处理。</span></div>`}
      </div>
      <div class="panel">
        <div class="panel-head"><h2>${icon("userCheck", 17)}全部作者 <span class="count-badge">${authors.length}</span></h2><p>包含待审批、正常与已禁用的作者账号；删除作者前需先转移或下架其未处理模型</p></div>
        ${table}
      </div>
    </div>`;
  }

  async function handleApproveAuthor(id, btn) {
    const author = state.authors.find((a) => a.id === id);
    setBusy(btn, true);
    let approved = false;
    try {
      await api(`/api/admin/users/${id}/approve`, { method: "POST" });
      approved = true;
    } catch (err) {
      if (!err.handled) toast(err.message, "error");
    } finally {
      setBusy(btn, false);
    }
    if (!approved) return;
    toast(`已通过作者「${author ? displayName(author) : "#" + id}」的申请`, "success");
    await loadAuthors();
  }

  async function handleRejectAuthor(id, btn) {
    const author = state.authors.find((a) => a.id === id);
    const result = await confirmDestructive({
      title: `拒绝并删除待审批作者「${author ? displayName(author) : "#" + id}」？`,
      objectName: author ? displayName(author) : `作者 #${id}`,
      objectId: author ? `@${author.username} · 用户 #${author.id}` : `用户 #${id}`,
      objectMeta: author ? `角色：作者 · 状态：待审批 · UUID：${author.minecraft_uuid || "未填写"}` : "待审批作者",
      authorizationCount: author ? (author.authorized_models || []).length : 0,
      impacts: [
        "将永久删除该待审批作者账号（物理删除这条待审批记录）；该 Microsoft 账号之后可以重新注册，此操作不可撤销。",
        "不撤销任何模型授权，不处理模型或文件，不发送站内通知。",
        "只有待审批作者可被拒绝；正常 / 已禁用作者后端会返回 409。",
      ],
      requireName: true,
      nameCandidates: author ? [author.username, author.minecraft_name, String(author.id)] : [String(id)],
      nameHint: author ? `请输入用户名「${author.username}」或用户 ID「${author.id}」以确认` : `请输入用户 ID「${id}」以确认`,
      forceImmediate: true,
      confirmText: "确认拒绝并删除",
    });
    if (!result) return;
    setBusy(btn, true);
    let rejected = false;
    try {
      await api(`/api/admin/users/${id}/reject`, { method: "POST", body: result.confirmation });
      rejected = true;
    } catch (err) {
      if (!err.handled) toast(err.message, "error");
    } finally {
      setBusy(btn, false);
    }
    if (!rejected) return;
    toast(`已拒绝并删除待审批账号「${author ? displayName(author) : "#" + id}」`, "info");
    await loadAuthors();
  }

  // ----------------------------- API Key -----------------------------
  async function loadApiKeys() {
    renderViewLoading("正在加载 API Key…");
    try {
      const keys = await api("/api/admin/api-keys");
      if (state.view !== "apikeys") return;
      state.apiKeys = keys;
      renderApiKeys();
    } catch (err) {
      if (!err.handled && state.view === "apikeys") renderViewError(err);
    }
  }

  function renderApiKeys() {
    const keys = state.apiKeys;
    const banner = state.newApiKey ? `<div class="secret-banner" role="status">
      <h3>${icon("shield", 18)}新 API Key 已生成 <span class="badge is-pending">仅显示一次</span></h3>
      <p>请立即复制并妥善保存。关闭此提示或离开页面后，明文不会再出现；服务端只保存不可逆的 SHA-256 哈希。</p>
      <div class="secret-row"><code class="secret-value" id="new-api-key-value">${esc(state.newApiKey)}</code><button type="button" class="btn btn-primary" data-copy="${esc(state.newApiKey)}">${icon("copy", 15)}复制 Key</button></div>
      <div class="secret-actions"><span class="section-note">名称：${esc(state.newApiKeyName || "未命名")}</span><span class="spacer"></span><button type="button" class="btn btn-sm btn-ghost" data-action="dismiss-key">我已保存，关闭提示</button></div>
    </div>` : "";
    const table = keys.length ? `<div class="table-wrap"><table class="data-table">
      <thead><tr><th>名称</th><th>Key 前缀</th><th>状态</th><th>创建时间</th><th style="text-align:right">操作</th></tr></thead>
      <tbody>${keys.map((k) => `<tr>
        <td><span class="cell-main">${esc(k.name)}</span><span class="cell-sub">ID #${esc(k.id)}</span></td>
        <td><span class="key-prefix"><code>${esc(k.prefix)}••••••••</code></span></td>
        <td>${k.enabled ? '<span class="badge is-success"><span class="badge-dot"></span>启用中</span>' : '<span class="badge is-danger"><span class="badge-dot"></span>已禁用</span>'}</td>
        <td class="nowrap">${esc(fmtDate(k.created_at))}</td>
        <td><div class="table-actions"><button type="button" class="btn btn-sm ${k.enabled ? "btn-ghost-danger" : "btn-success-soft"}" data-action="toggle-key" data-id="${esc(k.id)}">${k.enabled ? "禁用" : "重新启用"}</button><button type="button" class="btn btn-sm btn-ghost-danger" data-action="delete-key" data-id="${esc(k.id)}">删除</button></div></td>
      </tr>`).join("")}</tbody>
    </table></div>` : `<div class="empty-inline">还没有生成任何 API Key。在上方填写名称即可签发第一把 Key。</div>`;
    $("view-root").innerHTML = `<div class="view view-enter">
      ${banner}
      <div class="panel">
        <div class="panel-head"><h2>${icon("key", 17)}生成新的 API Key</h2></div>
        <p class="panel-lead">每把 Key 用于一台独立服务器或环境，便于单独禁用与审计。生成时明文只返回一次，数据库仅保存其哈希。</p>
        <form id="key-form" class="inline-form" novalidate>
          <div class="field"><label for="key-name">Key 名称</label><input id="key-name" type="text" maxlength="64" placeholder="例如：主服务器 / lobby-1" autocomplete="off" required></div>
          <button type="submit" id="key-submit" class="btn btn-primary">${icon("plus", 16)}生成 API Key</button>
        </form>
        <div id="key-form-error" class="form-error hidden" role="alert" style="margin-top:12px"></div>
      </div>
      <div class="panel">
        <div class="panel-head"><h2>${icon("lock", 17)}已签发的 Key <span class="count-badge">${keys.length}</span></h2><p>禁用或永久删除后立即失效</p></div>
        ${table}
      </div>
      <div class="info-strip">${icon("info", 16)}<span>服务端模组调用 <code>GET /api/server/lookup/{uuid}</code> 时需在请求头携带 <code>X-API-Key: &lt;明文 Key&gt;</code>。禁用会让 Key 临时失效并可重新启用；永久删除会从数据库移除不可恢复的哈希记录（启用中或已禁用均可删除），请确认后重新签发。</span></div>
    </div>`;
  }

  async function handleCreateKey() {
    const form = $("key-form");
    if (!form) return;
    const input = $("key-name");
    const btn = $("key-submit");
    const errorEl = $("key-form-error");
    showFormError(errorEl, "");
    const name = input.value.trim();
    if (!name) {
      showFormError(errorEl, "请输入 API Key 名称");
      input.focus();
      return;
    }
    setBusy(btn, true, "生成中…");
    let created = null;
    try {
      created = await api("/api/admin/api-keys", { method: "POST", body: { name } });
    } catch (err) {
      if (!err.handled) {
        if ($("key-form-error")) showFormError($("key-form-error"), err.message);
        else toast(err.message, "error");
      }
    } finally {
      setBusy(btn, false);
    }
    if (!created) return;
    state.newApiKey = created.api_key;
    state.newApiKeyName = created.name;
    state.apiKeys = [{ id: created.id, name: created.name, prefix: created.prefix, enabled: created.enabled, created_at: created.created_at }, ...state.apiKeys];
    renderApiKeys();
    toast("API Key 已生成，请立即保存明文", "success", 5000);
  }

  async function handleToggleKey(id, btn) {
    const key = state.apiKeys.find((k) => k.id === id);
    if (!key) return;
    const next = !key.enabled;
    setBusy(btn, true);
    let updated = null;
    try {
      updated = await api(`/api/admin/api-keys/${id}`, { method: "PATCH", body: { enabled: next } });
    } catch (err) {
      if (!err.handled) toast(err.message, "error");
    } finally {
      setBusy(btn, false);
    }
    if (!updated) return;
    state.apiKeys = state.apiKeys.map((k) => (k.id === id ? updated : k));
    renderApiKeys();
    toast(next ? `已启用 API Key「${updated.name}」` : `已禁用 API Key「${updated.name}」，使用它的查询将立即失败`, next ? "success" : "info");
  }

  async function handleDeleteKey(id, btn) {
    const key = state.apiKeys.find((k) => k.id === id);
    if (!key) return;
    const result = await confirmDestructive({
      title: `永久删除 API Key「${key.name}」？`,
      objectName: key.name,
      objectId: `API Key #${key.id} · 前缀 ${key.prefix}••••••••`,
      objectMeta: `状态：${key.enabled ? "启用中" : "已禁用"} · 创建时间：${fmtDate(key.created_at)}`,
      impacts: [
        "永久删除 API Key：数据库只保存不可逆哈希，删除后无法恢复或再次显示明文，列表中将不再出现该 Key。",
        "立即失效：删除后所有携带该明文 Key 的服务端 lookup / 受控下载 / 旧查询请求都会返回 401；与当前是启用中还是已禁用无关。",
        "不会自动删除其他 API Key；如仍需服务端访问，请重新生成新的 Key 并更新服务端模组配置。",
      ],
      requireName: true,
      nameCandidates: [key.name, key.prefix, String(key.id)],
      nameHint: `请输入 Key 名称「${key.name}」或 ID「${key.id}」以确认永久删除`,
      forceImmediate: true,
      immediateText: "我确认永久删除此 API Key，不可恢复",
      confirmText: "确认永久删除 API Key",
    });
    if (!result) return;
    setBusy(btn, true, "删除中…");
    try {
      await api(`/api/admin/api-keys/${id}`, { method: "DELETE", body: result.confirmation });
      state.apiKeys = state.apiKeys.filter((k) => k.id !== id);
      renderApiKeys();
      toast(`API Key「${key.name}」已永久删除并立即失效`, "success", 5000);
    } catch (err) {
      if (!err.handled) toast(err.message || "删除 API Key 失败", "error", 6000);
      setBusy(btn, false);
    }
  }

  // ----------------------------- 系统设置 -----------------------------
  async function loadSettings() {
    renderViewLoading("正在读取系统设置…");
    try {
      const settings = await api("/api/admin/settings");
      // 开发测试账号绑定面板是否可见由后端接口实际可用性决定：
      // 仅 DEV_TEST_LOGIN_ENABLED=true 时该接口对管理员返回 200；生产模式后端返回 403 → 面板完全隐藏
      if (state.user && state.user.role === "admin") {
        try {
          const rows = await api("/api/admin/dev-test-accounts");
          state.devTestAccountAdmin = Array.isArray(rows) ? rows : [];
          state.devTestAccountsAvailable = true;
        } catch (_) {
          state.devTestAccountAdmin = [];
          state.devTestAccountsAvailable = false;
        }
      } else {
        state.devTestAccountAdmin = [];
        state.devTestAccountsAvailable = false;
      }
      if (state.view !== "settings") return;
      state.settings = settings;
      renderSettings();
    } catch (err) {
      if (!err.handled && state.view === "settings") renderViewError(err);
    }
  }

  function settingPreviewHtml(on) {
    return on
      ? "开启后，<strong>新注册的作者</strong>无需人工审核，注册完成即可登录并登记模型。"
      : "关闭时，<strong>新注册的作者</strong>会得到 pending 状态，登录会被拒绝，直到管理员在「作者审批」中点击通过。";
  }
  function oauthStatusHtml(s) {
    const missing = [];
    if (!s.microsoft_client_id) missing.push("Client ID");
    if (!s.microsoft_tenant_id) missing.push("Tenant ID");
    if (!s.microsoft_redirect_uri) missing.push("Redirect URI");
    if (s.microsoft_oauth_ready) {
      return `<div class="oauth-status is-ready">${icon("check", 17)}<div><strong>Microsoft OAuth 已启用并生效</strong><p>登录页已显示 Microsoft 登录按钮；玩家与作者可通过微软正版账号登录或注册，保存后立即生效，无需重启。</p></div></div>`;
    }
    if (missing.length) {
      const title = s.microsoft_oauth_enabled ? "已打开开关，但配置尚不完整" : "未配置或配置不完整，前台已隐藏 Microsoft 登录按钮";
      return `<div class="oauth-status is-warning">${icon("alert", 17)}<div><strong>${title}</strong><p>尚缺：${esc(missing.join("、"))}。请填写下方配置并保存；只有三项齐全且开启开关后，前台才会显示 Microsoft 登录按钮。</p></div></div>`;
    }
    return `<div class="oauth-status is-warning">${icon("alert", 17)}<div><strong>基础配置已填写，但尚未启用</strong><p>打开下方“启用 Microsoft 账号登录 / 注册”开关并保存后，前台登录页才会显示 Microsoft 登录按钮。</p></div></div>`;
  }
  function renderDevTestAccountsPanel() {
    const rows = Array.isArray(state.devTestAccountAdmin) ? state.devTestAccountAdmin : [];
    const body = rows.map((a) => `<tr data-dev-test-account="${esc(a.key)}">
      <td><strong>${esc(a.label)}</strong><br><span class="field-hint">@${esc(a.username)} · ${esc(a.role)} · ${esc(a.status)}</span></td>
      <td><input id="dev-account-uuid-${esc(a.key)}" class="mono" type="text" maxlength="36" value="${esc(a.minecraft_uuid || "")}" placeholder="真实正版 UUID" autocomplete="off" spellcheck="false"></td>
      <td><input id="dev-account-name-${esc(a.key)}" type="text" maxlength="16" value="${esc(a.minecraft_name || "")}" placeholder="正版玩家名" autocomplete="off" spellcheck="false"></td>
      <td>${a.minecraft_verified ? '<span class="badge is-success"><span class="badge-dot"></span>已验证（仅开发）</span>' : '<span class="badge is-pending">未绑定</span>'}</td>
      <td class="table-actions"><button type="button" class="btn btn-sm btn-soft" data-action="save-dev-test-account" data-key="${esc(a.key)}">保存绑定</button></td>
    </tr>`).join("");
    return `<div class="panel setting-card" id="dev-test-accounts-card">
      <div class="panel-head"><h2>${icon("userCheck", 16)}开发测试账号绑定（仅本地测试）</h2><span class="admin-only-tag">${icon("lock", 12)}仅 DEV_TEST_LOGIN_ENABLED=true 可见 / 可用</span></div>
      <p class="panel-lead">把 TestAdmin / TestAuthor / TestUser 绑定到你的真实正版 UUID 与正版名，以便用真实 1.20.1 正版客户端本地联调。保存后测试账号会被标记为“已验证”，可生成绑定该 UUID 的独立客户端令牌；此前绑定其他 UUID 的客户端令牌会自动失效，需要重新生成。生产环境（DEV_TEST_LOGIN_ENABLED=false）此区域不渲染，相关接口返回 403。</p>
      <div class="table-wrap"><table class="dev-account-table">
        <thead><tr><th>测试账号</th><th>Minecraft 正版 UUID</th><th>Minecraft 正版玩家名</th><th>状态</th><th class="table-actions">操作</th></tr></thead>
        <tbody>${body || '<tr><td colspan="5">暂无测试账号数据；请刷新重试。</td></tr>'}</tbody>
      </table></div>
      <p class="field-hint">两个输入框都留空后点“保存绑定”= 清除绑定（回到未验证，不能生成客户端令牌）。游戏内 <code>/ysmplatform status</code> 可查看当前游戏读取到的玩家名与正版 UUID。</p>
    </div>`;
  }
  function renderSettings() {
    const s = state.settings || {};
    const on = Boolean(s.auto_approve_authors);
    const oauthOn = Boolean(s.microsoft_oauth_enabled);
    const hasSecret = Boolean(s.microsoft_has_client_secret);
    const storageInput = s.storage_root || "./storage";
    const storageEffective = s.storage_root_effective || "";
    const storageRemote = String(storageEffective).startsWith("r2://");
    const storageAvailable = s.storage_available_bytes === null || s.storage_available_bytes === undefined ? "暂不可用" : fmtBytes(s.storage_available_bytes);
    const storageUsed = fmtBytes(s.storage_used_bytes || 0);
    const storageLegacy = Number(s.storage_legacy_file_count || 0);
    const secretPlaceholder = hasSecret
      ? "••••••••••••（已保存，界面不回显；留空保持不变）"
      : "未配置。纯 PKCE 公开客户端可不填；Azure Web 平台机密客户端才需要填写";
    $("view-root").innerHTML = `<div class="view view-enter settings-layout">
      <div class="panel setting-card">
        <div class="panel-head"><h2>${icon("userCheck", 17)}作者审批</h2><p>平台级注册策略</p></div>
        <div class="setting-row">
          <div class="setting-copy">
            <h3>自动通过作者审批</h3>
            <p>开启后，新注册的作者账号会立即处于 <code>active</code> 状态并可登录；关闭时，新作者进入 <code>pending</code>，需要管理员在「作者审批」中通过后才能登录。该开关只影响之后的新注册，不会改变已有账号的状态。</p>
            <span id="setting-state" class="setting-state ${on ? "is-on" : "is-off"}"><span class="badge-dot"></span>${on ? "当前：自动通过已开启" : "当前：自动通过已关闭（安全默认）"}</span>
          </div>
          <label class="switch" title="切换自动通过作者审批">
            <input type="checkbox" id="setting-auto-approve" ${on ? "checked" : ""} aria-label="自动通过作者审批">
            <span class="slider"></span>
          </label>
        </div>
        <div class="setting-preview">${icon("info", 16)}<span id="setting-preview-text">${settingPreviewHtml(on)}</span></div>
        <div class="setting-actions"><button type="button" id="setting-save" class="btn btn-primary" data-action="save-settings">保存作者审批设置</button></div>
      </div>

      <div class="panel setting-card oauth-settings" id="oauth-settings-card">
        <div class="panel-head">
          <h2><span class="ms-tile" aria-hidden="true"><svg viewBox="0 0 21 21" width="15" height="15"><rect x="1" y="1" width="9" height="9" fill="#f25022"/><rect x="11" y="1" width="9" height="9" fill="#7fba00"/><rect x="1" y="11" width="9" height="9" fill="#00a4ef"/><rect x="11" y="11" width="9" height="9" fill="#ffb900"/></svg></span>Microsoft OAuth 配置</h2>
          <span class="admin-only-tag">${icon("lock", 12)}仅管理员可查看 / 修改</span>
        </div>
        ${oauthStatusHtml(s)}
        <p class="panel-lead">采用 OAuth 2.0 授权码 + PKCE（S256），依次经过 Microsoft → Xbox Live → XSTS → Minecraft Services 获取正版 UUID 与玩家名。配置保存在数据库 <code>system_settings</code>，保存后立即生效，无需重启；本页与 API 永不返回 Client Secret 明文或密文。</p>
        <div class="setting-row oauth-toggle-row">
          <div class="setting-copy">
            <h3>启用 Microsoft 账号登录 / 注册</h3>
            <p>关闭或配置不完整时，登录 / 注册页的 Microsoft 按钮会被隐藏；直接访问发起地址返回 503。开启并保存后按钮立即出现。</p>
          </div>
          <label class="switch" title="启用 Microsoft OAuth">
            <input type="checkbox" id="oauth-enabled" ${oauthOn ? "checked" : ""} aria-label="启用 Microsoft OAuth">
            <span class="slider"></span>
          </label>
        </div>
        <div class="oauth-form-grid">
          <div class="field">
            <label for="oauth-client-id">Client ID（Application (client) ID）</label>
            <input id="oauth-client-id" type="text" class="mono" value="${esc(s.microsoft_client_id || "")}" maxlength="64" placeholder="Azure 应用注册中的 Application (client) ID（GUID）" autocomplete="off" spellcheck="false">
            <p class="field-hint">Azure 门户 → 应用注册 → 概述中的“应用程序(客户端) ID”。</p>
          </div>
          <div class="field">
            <label for="oauth-tenant-id">Tenant ID（租户）</label>
            <input id="oauth-tenant-id" type="text" class="mono" value="${esc(s.microsoft_tenant_id || "")}" maxlength="64" placeholder="consumers 或租户 ID（GUID）" autocomplete="off" spellcheck="false">
            <p class="field-hint">个人微软账号 / Minecraft Java 推荐填 <code>consumers</code>；也支持租户 GUID、<code>organizations</code>、<code>common</code>。Minecraft 服务实际接受哪些账号类型由微软决定。</p>
          </div>
          <div class="field oauth-field-full">
            <label for="oauth-redirect-uri">Redirect URI（重定向 URI）</label>
            <input id="oauth-redirect-uri" type="text" class="mono" value="${esc(s.microsoft_redirect_uri || "")}" maxlength="256" placeholder="https://your-domain.example/api/auth/microsoft/callback" autocomplete="off" spellcheck="false">
            <p class="field-hint">必须与 Azure 应用注册「身份验证 → 重定向 URI」中的值<strong>逐字符完全一致</strong>（协议、主机、端口、路径、大小写）。回调路径固定为 <code>/api/auth/microsoft/callback</code>；本机 <code>localhost</code> / <code>127.0.0.1</code> 可用 http，其他地址必须 https，不能带 <code>?</code> 或 <code>#</code>。</p>
          </div>
          <div class="field oauth-field-full">
            <label for="oauth-client-secret">Client Secret（可选，仅 Azure Web 平台机密客户端需要）</label>
            <input id="oauth-client-secret" type="password" class="mono" value="" maxlength="512" placeholder="${esc(secretPlaceholder)}" autocomplete="new-password" spellcheck="false">
            <p class="field-hint">纯 PKCE 公开客户端不要填写 Secret，令牌交换请求也不会携带该字段；若 Azure 应用注册在“Web”平台下并签发了客户端密码，请在此填写。Secret 使用应用密钥经 Fernet 加密后存入数据库，界面掩码且不回显，不写日志；更换 <code>SECRET_KEY</code> 后需重新填写。当前状态：<strong class="${hasSecret ? "secret-on" : "secret-off"}">${hasSecret ? "已保存 Client Secret" : "未保存 Client Secret"}</strong>。</p>
            ${hasSecret ? `<label class="oauth-clear"><input type="checkbox" id="oauth-clear-secret"> 清除已保存的 Client Secret</label>` : ""}
          </div>
        </div>
        <div id="oauth-form-error" class="form-error hidden" role="alert" style="margin-top:14px"></div>
        <div class="setting-actions"><button type="button" id="oauth-save" class="btn btn-primary" data-action="save-oauth-settings">保存 Microsoft OAuth 配置</button></div>
      </div>

      <div class="panel setting-card storage-settings" id="storage-settings-card">
        <div class="panel-head">
          <h2><span class="storage-title-icon">${icon("folder", 16)}</span>存储设置</h2>
          <span class="admin-only-tag">${icon("lock", 12)}仅管理员可查看 / 修改</span>
        </div>
        ${storageRemote ? `
        <p class="panel-lead">当前使用 <strong>Cloudflare R2 私有对象存储</strong>（由 EdgeOne 环境变量 <code>R2_*</code> 配置）。平台管理的模型本体写入 <code>models/</code>、封面写入 <code>covers/</code> 对象 key；数据库 <code>local_path</code> / <code>cover_image_path</code> 只保存相对对象 key，不保存 R2 绝对 URL 或密钥。线上不依赖本地磁盘；外链模型仍只保存原始 URL，不写入 R2。</p>
        <div class="storage-current">
          <div class="storage-current-path"><span>当前生效存储后端</span><code id="storage-effective-path">${esc(storageEffective)}</code></div>
          <div class="storage-metrics"><span class="badge is-success">${icon("lock", 12)}R2 私有桶</span><span class="badge">短时预签名下载 / 服务端受控代理流</span></div>
        </div>
        <p class="field-hint">R2 开关与凭据只存 EdgeOne 环境变量：<code>R2_ENDPOINT</code>、<code>R2_ACCESS_KEY_ID</code>、<code>R2_SECRET_ACCESS_KEY</code>、<code>R2_BUCKET</code>（四项齐全才启用；缺失任一不会静默回退本地）。本页不显示密钥，也不允许在 R2 模式下修改或迁移本地 <code>storage_root</code>；本地开发保持四个 R2_* 留空即回退本地 <code>./storage</code>。</p>
        ` : `
        <p class="panel-lead">统一管理上传文件的存储根目录。其下固定使用 <code>models/</code>（.ysm 模型本体）、<code>covers/</code>（封面图片）、<code>tmp/</code>（临时下载文件）。数据库 <code>local_path</code> 只保存相对 <code>storage_root</code> 的路径，不保存绝对路径；数据库文件位置不在此处修改，继续由部署配置 <code>DATABASE_URL</code> 控制。</p>
        <div class="storage-current">
          <div class="storage-current-path"><span>当前生效根目录（规范化绝对路径）</span><code id="storage-effective-path">${esc(storageEffective)}</code></div>
          <div class="storage-metrics"><span class="badge">已用 ${esc(storageUsed)}</span><span class="badge is-success">可用空间 ${esc(storageAvailable)}</span></div>
        </div>
        <div class="oauth-form-grid">
          <div class="field oauth-field-full">
            <label for="storage-root">storage_root（文件存储根目录）</label>
            <input id="storage-root" type="text" class="mono" value="${esc(storageInput)}" maxlength="1024" placeholder="./storage" autocomplete="off" spellcheck="false">
            <p class="field-hint">未配置时默认 <code>./storage</code>（相对 <code>backend</code> 目录解析）；也可填写绝对路径。保存时自动创建并校验可写、规范化路径，拒绝 <code>..</code> 穿越、系统关键目录、应用源码与 Web 公开静态目录。若已有上传模型文件，系统会提示并走“复制 → SHA-256/大小校验 → 更新数据库相对路径 → 切换配置”的安全迁移；外链模型不迁移，失败保留旧配置与原文件。</p>
          </div>
        </div>
        ${storageLegacy > 0 ? `<div class="oauth-status is-warning storage-legacy-warning">${icon("alert", 17)}<div><strong>发现 ${storageLegacy} 个旧版上传文件仍位于历史 UPLOAD_DIR</strong><p>它们当前仍可正常下载。请迁移到当前存储根目录的 <code>models/</code> 下，将数据库 local_path 更新为相对路径；迁移只复制校验、不删除旧文件。 <button type="button" id="storage-migrate-legacy" class="btn btn-sm btn-soft storage-migrate-btn" data-action="migrate-legacy-storage">迁移旧版上传文件</button></p></div></div>` : ""}
        <div id="storage-form-error" class="form-error hidden" role="alert" style="margin-top:14px"></div>
        <div class="setting-actions"><button type="button" id="storage-save" class="btn btn-primary" data-action="save-storage-settings">保存存储设置</button></div>
        `}
      </div>

      <div class="panel setting-card" id="public-base-url-card">
        <div class="panel-head">
          <h2><span class="storage-title-icon">${icon("link", 16)}</span>分享链接公网基础地址</h2>
          <span class="admin-only-tag">${icon("lock", 12)}仅管理员可查看 / 修改</span>
        </div>
        <p class="panel-lead">用于拼装模型分享链接 <code>{PUBLIC_BASE_URL}/claim/&lt;token&gt;</code>。不要使用请求域名自动拼接；EdgeOne / 反向代理下不可靠。保存后新生成 / 重新生成的链接立即使用新地址；已生成旧链接仍指向旧域名，需作者在授权管理中重新生成。</p>
        <div class="oauth-form-grid">
          <div class="field oauth-field-full">
            <label for="setting-public-base-url">PUBLIC_BASE_URL（公网基础地址）</label>
            <input id="setting-public-base-url" type="url" class="mono" value="${esc(s.public_base_url || s.PUBLIC_BASE_URL || "")}" maxlength="512" placeholder="https://ysmmodelplatform.cn" autocomplete="off" spellcheck="false">
            <p class="field-hint">留空 = 未配置（作者端分享链接输入框 / 按钮置灰并提示联系管理员）；仅接受 http/https 绝对地址，可带路径前缀，不能包含查询参数、fragment 或用户名密码。建议填写正式 HTTPS 域名。</p>
          </div>
        </div>
        <div id="public-base-url-error" class="form-error hidden" role="alert" style="margin-top:14px"></div>
        <div class="setting-actions"><button type="button" id="public-base-url-save" class="btn btn-primary" data-action="save-public-base-url">保存公网基础地址</button></div>
      </div>

      <div class="panel setting-card" id="limits-settings-card">
        <div class="panel-head">
          <h2><span class="storage-title-icon">${icon("upload", 16)}</span>上传限制与版本保留</h2>
          <span class="admin-only-tag">${icon("lock", 12)}仅管理员可查看 / 修改</span>
        </div>
        <p class="panel-lead">模型文件只允许 <code>.ysm</code>（检查 YSGP 文件头），封面只允许 jpg / png / webp（检查文件头）。修改后立即生效；超限上传返回 413。</p>
        <div class="oauth-form-grid">
          <div class="field">
            <label for="setting-max-model-mb">模型文件最大大小（MB）</label>
            <input id="setting-max-model-mb" type="number" min="0.01" step="0.01" value="${esc(((Number(s.max_model_upload_bytes || 0)) / 1048576).toFixed(2))}">
            <p class="field-hint">默认 20 MB。同时用于外链自动哈希的大小上限。</p>
          </div>
          <div class="field">
            <label for="setting-max-cover-mb">封面图片最大大小（MB）</label>
            <input id="setting-max-cover-mb" type="number" min="0.01" step="0.01" value="${esc(((Number(s.max_cover_upload_bytes || 0)) / 1048576).toFixed(2))}">
            <p class="field-hint">默认 5 MB。单张封面保存到 <code>covers/</code>，替换时删除旧文件。</p>
          </div>
          <div class="field">
            <label for="setting-retention-mode">旧版本文件清理策略</label>
            <select id="setting-retention-mode">
              <option value="count" ${s.model_version_retention_mode !== "days" ? "selected" : ""}>按最近版本数量保留（默认最近 3 个旧版本）</option>
              <option value="days" ${s.model_version_retention_mode === "days" ? "selected" : ""}>按最近天数保留（默认最近 30 天）</option>
            </select>
            <p class="field-hint">版本记录永久保留；这里只决定旧版本文件是否清理，清理后旧版本记录仍可查看。</p>
          </div>
          <div class="field">
            <label for="setting-retention-count">保留旧版本数量（count 模式）</label>
            <input id="setting-retention-count" type="number" min="0" max="100" step="1" value="${esc(s.model_version_retention_count ?? 3)}">
          </div>
          <div class="field">
            <label for="setting-retention-days">保留旧版本天数（days 模式）</label>
            <input id="setting-retention-days" type="number" min="0" max="3650" step="1" value="${esc(s.model_version_retention_days ?? 30)}">
          </div>
          <div class="field oauth-field-full">
            <label for="setting-max-authorizations">每玩家最大有效授权数</label>
            <input id="setting-max-authorizations" type="number" min="0" max="1000000" step="1" value="${esc(s.max_authorizations_per_player ?? 10)}">
            <p class="field-hint">默认 10；0 表示不限制。按 Minecraft UUID 统计 status=active 的授权，只限制新增 / 重新激活授权，不自动撤销已有超限授权；保存后立即生效。</p>
          </div>
          <div class="field oauth-field-full">
            <label class="oauth-clear"><input type="checkbox" id="setting-duplicate-block" ${s.duplicate_sha256_block_upload ? "checked" : ""}> 阻止相同 SHA-256 的重复内容上传</label>
            <p class="field-hint">默认关闭：检测到相同 SHA-256 时先返回警告与已有模型摘要，作者勾选确认后可继续登记 / 更新（各自独立记录与对象，不合并作者 / 授权）。开启后拒绝任何重复 SHA-256 上传，即使带确认也会被拒绝。SHA-256 仅作重复提示，不用于判断版权归属，也不会自动下架或共享授权。</p>
          </div>
        </div>
        <div id="limits-form-error" class="form-error hidden" role="alert" style="margin-top:14px"></div>
        <div class="setting-actions"><button type="button" id="limits-save" class="btn btn-primary" data-action="save-limit-settings">保存上传限制与版本保留</button></div>
      </div>
      ${(state.devTestAccountsAvailable === true && state.user && state.user.role === "admin") ? renderDevTestAccountsPanel() : ""}
    </div>`;
    const toggle = $("setting-auto-approve");
    if (toggle) {
      toggle.addEventListener("change", () => {
        const checked = toggle.checked;
        const stateEl = $("setting-state");
        stateEl.className = `setting-state ${checked ? "is-on" : "is-off"}`;
        stateEl.innerHTML = `<span class="badge-dot"></span>${checked ? "当前：自动通过已开启" : "当前：自动通过已关闭（安全默认）"}`;
        $("setting-preview-text").innerHTML = settingPreviewHtml(checked);
      });
    }
  }

  async function handleSaveSettings(btn) {
    const toggle = $("setting-auto-approve");
    if (!toggle) return;
    const value = toggle.checked;
    setBusy(btn, true, "保存中…");
    let saved = null;
    try {
      saved = await api("/api/admin/settings", { method: "PUT", body: { auto_approve_authors: value } });
    } catch (err) {
      if (!err.handled) toast(err.message, "error");
    } finally {
      setBusy(btn, false);
    }
    if (!saved) return;
    state.settings = saved;
    toast(`系统设置已保存：自动通过作者审批已${saved.auto_approve_authors ? "开启" : "关闭"}`, "success");
    if (state.view === "settings") renderSettings();
  }

  async function handleSaveDevTestAccount(key, btn) {
    if (!(state.devTestLoginEnabled === true && state.user && state.user.role === "admin")) return;
    const uuidEl = $(`dev-account-uuid-${key}`);
    const nameEl = $(`dev-account-name-${key}`);
    if (!uuidEl || !nameEl) return;
    const uuid = uuidEl.value.trim();
    const name = nameEl.value.trim();
    if (Boolean(uuid) !== Boolean(name)) {
      toast("UUID 与正版玩家名需要同时填写，或同时留空以清除绑定", "error");
      return;
    }
    if (btn) setBusy(btn, true, "保存中…");
    try {
      const updated = await api(`/api/admin/dev-test-accounts/${encodeURIComponent(key)}`, {
        method: "PATCH",
        body: { minecraft_uuid: uuid || null, minecraft_name: name || null },
      });
      state.devTestAccountAdmin = (state.devTestAccountAdmin || []).map((a) => (a.key === updated.key ? updated : a));
      toast(`已更新 ${updated.label}：${updated.minecraft_verified ? `绑定 ${updated.minecraft_name} · ${String(updated.minecraft_uuid || "").slice(-6)}` : "已清除绑定"}`, "success", 4200);
      if (state.view === "settings") renderSettings();
    } catch (err) {
      if (!err.handled) toast(err.message || "保存测试账号绑定失败", "error");
    } finally {
      if (btn) setBusy(btn, false);
    }
  }

  async function handleSaveOAuthSettings(btn) {
    const errorEl = $("oauth-form-error");
    showFormError(errorEl, "");
    const enabled = $("oauth-enabled").checked;
    const clientId = $("oauth-client-id").value.trim();
    const tenantId = $("oauth-tenant-id").value.trim();
    const redirectUri = $("oauth-redirect-uri").value.trim();
    const secretInput = $("oauth-client-secret");
    const clearEl = $("oauth-clear-secret");
    const secret = secretInput ? secretInput.value : "";
    const clearSecret = Boolean(clearEl && clearEl.checked);
    if (clearSecret && secret.trim() !== "") {
      showFormError(errorEl, "不能同时输入新的 Client Secret 并勾选清除已保存的 Secret");
      return;
    }
    const payload = {
      microsoft_oauth_enabled: enabled,
      microsoft_client_id: clientId,
      microsoft_tenant_id: tenantId,
      microsoft_redirect_uri: redirectUri,
    };
    if (clearSecret) payload.microsoft_clear_client_secret = true;
    else if (secret.trim() !== "") payload.microsoft_client_secret = secret;
    setBusy(btn, true, "保存中…");
    let saved = null;
    try {
      saved = await api("/api/admin/settings", { method: "PUT", body: payload });
    } catch (err) {
      if (!err.handled) {
        if ($("oauth-form-error")) showFormError($("oauth-form-error"), err.message);
        else toast(err.message, "error");
      }
    } finally {
      setBusy(btn, false);
    }
    if (!saved) return;
    state.settings = saved;
    toast(saved.microsoft_oauth_ready ? "Microsoft OAuth 配置已保存并立即生效" : "Microsoft OAuth 配置已保存（当前未启用，前台不显示 Microsoft 登录按钮）", "success", 5200);
    if (state.view === "settings") renderSettings();
  }

  async function reloadSettingsView() {
    try {
      const fresh = await api("/api/admin/settings");
      state.settings = fresh;
      if (state.view === "settings") renderSettings();
      return true;
    } catch (err) {
      if (!err.handled) toast(`刷新系统设置失败：${err.message}`, "error");
      return false;
    }
  }

  async function handleSaveStorageSettings(btn) {
    const errorEl = $("storage-form-error");
    showFormError(errorEl, "");
    const input = $("storage-root");
    const raw = input.value.trim();
    if (!raw) {
      showFormError(errorEl, "请输入 storage_root 路径（默认 ./storage）");
      input.focus();
      return;
    }
    setBusy(btn, true, "正在校验存储目录…");
    let saved = null;
    let migrateDetail = null;
    try {
      saved = await api("/api/admin/settings", { method: "PUT", body: { storage_root: raw } });
    } catch (err) {
      if (err.handled) {
        setBusy(btn, false);
        return;
      }
      const detail = err.detail;
      if (err.status === 409 && detail && detail.code === "storage_migration_required") {
        migrateDetail = detail;
      } else {
        setBusy(btn, false);
        showFormError(errorEl, err.message);
        return;
      }
    }
    setBusy(btn, false);
    if (saved) {
      state.settings = saved;
      toast("存储设置已保存并立即生效：新上传将使用新的存储根目录", "success");
      if (state.view === "settings") renderSettings();
      return;
    }
    if (!migrateDetail) return;

    const d = migrateDetail;
    const confirmed = await askConfirm({
      title: "迁移存储目录？",
      message: `检测到已有 ${d.file_count} 个上传模型文件（约 ${fmtBytes(d.total_bytes)}）。\n\n当前目录：\n${d.current_root}\n\n目标目录：\n${d.target_root}\n\n迁移流程：复制到新目录 → 校验 SHA-256 与文件大小 → 更新数据库相对路径 → 成功后切换配置。\n失败会保留旧配置且不删除任何原文件；外链模型不迁移；旧目录副本会保留作为备份。\n\n现在迁移并切换吗？`,
      confirmText: "迁移并切换",
    });
    if (!confirmed) {
      showFormError(errorEl, `已取消迁移：存储配置未改动，仍使用当前根目录 ${d.current_root}`);
      toast("已取消迁移，仍使用旧存储目录", "info");
      if ($("storage-root")) $("storage-root").value = (state.settings && state.settings.storage_root) || raw;
      return;
    }
    setBusy(btn, true, "正在复制并校验文件…");
    let result = null;
    try {
      result = await api("/api/admin/storage/migrate", { method: "POST", body: { storage_root: d.target_root } });
    } catch (err) {
      if (!err.handled) {
        const refreshed = await reloadSettingsView();
        const el = $("storage-form-error");
        if (refreshed && el) showFormError(el, `迁移失败，旧配置与全部原文件保持不变：${err.message}`);
        else toast(`迁移失败：${err.message}`, "error", 6000);
      }
      return;
    } finally {
      setBusy(btn, false);
    }
    if (!result) return;
    await reloadSettingsView();
    toast(`存储迁移完成：复制并校验 ${result.files_copied} 个文件，复用 ${result.files_reused} 个，已切换到新目录`, "success", 6500);
  }

  async function handleSavePublicBaseUrl(btn) {
    const errorEl = $("public-base-url-error");
    showFormError(errorEl, "");
    const raw = ($("setting-public-base-url").value || "").trim();
    setBusy(btn, true, "保存中…");
    let saved = null;
    try {
      saved = await api("/api/admin/settings", { method: "PUT", body: { public_base_url: raw } });
    } catch (err) {
      if (!err.handled) showFormError(errorEl, err.message);
    } finally {
      setBusy(btn, false);
    }
    if (!saved) return;
    state.settings = saved;
    toast(raw ? "公网基础地址已保存，新生成 / 重新生成的分享链接立即使用新地址" : "公网基础地址已清空，分享链接功能将不可用", "success");
    if (state.view === "settings") renderSettings();
  }

  async function handleSaveLimitSettings(btn) {
    const errorEl = $("limits-form-error");
    showFormError(errorEl, "");
    const modelMb = Number($("setting-max-model-mb").value);
    const coverMb = Number($("setting-max-cover-mb").value);
    const count = Number($("setting-retention-count").value);
    const days = Number($("setting-retention-days").value);
    const maxAuthorizations = Number($("setting-max-authorizations").value);
    if (!Number.isFinite(modelMb) || modelMb <= 0) {
      showFormError(errorEl, "模型文件最大大小必须是大于 0 的数字（MB）");
      return;
    }
    if (!Number.isFinite(coverMb) || coverMb <= 0) {
      showFormError(errorEl, "封面图片最大大小必须是大于 0 的数字（MB）");
      return;
    }
    if (!Number.isInteger(count) || count < 0) {
      showFormError(errorEl, "保留旧版本数量必须是非负整数");
      return;
    }
    if (!Number.isInteger(days) || days < 0) {
      showFormError(errorEl, "保留旧版本天数必须是非负整数");
      return;
    }
    if (!Number.isInteger(maxAuthorizations) || maxAuthorizations < 0) {
      showFormError(errorEl, "每玩家最大有效授权数必须是非负整数（0 表示不限制）");
      return;
    }
    const payload = {
      max_model_upload_bytes: Math.max(1, Math.round(modelMb * 1024 * 1024)),
      max_cover_upload_bytes: Math.max(1, Math.round(coverMb * 1024 * 1024)),
      model_version_retention_mode: $("setting-retention-mode").value,
      model_version_retention_count: count,
      model_version_retention_days: days,
      max_authorizations_per_player: maxAuthorizations,
      duplicate_sha256_block_upload: Boolean($("setting-duplicate-block") && $("setting-duplicate-block").checked),
    };
    setBusy(btn, true, "保存中…");
    let saved = null;
    try {
      saved = await api("/api/admin/settings", { method: "PUT", body: payload });
    } catch (err) {
      if (!err.handled) showFormError(errorEl, err.message);
    } finally {
      setBusy(btn, false);
    }
    if (!saved) return;
    state.settings = saved;
    toast("上传限制与版本保留策略已保存并立即生效", "success");
    if (state.view === "settings") renderSettings();
  }

  async function handleMigrateLegacyStorage(btn) {
    const s = state.settings || {};
    const count = Number(s.storage_legacy_file_count || 0);
    const confirmed = await askConfirm({
      title: "迁移旧版上传文件？",
      message: `发现 ${count} 个旧版上传模型文件仍在历史 UPLOAD_DIR。\n\n将复制到当前存储根目录：\n${s.storage_root_effective || ""}\n下的 models/，逐个校验 SHA-256 与大小后，把数据库 local_path 更新为相对路径。\n失败会回滚并保留旧配置与全部原文件；外链模型不迁移；旧文件不会被删除。\n\n现在迁移吗？`,
      confirmText: "迁移旧版文件",
    });
    if (!confirmed) return;
    setBusy(btn, true, "正在迁移并校验…");
    let result = null;
    try {
      result = await api("/api/admin/storage/migrate", { method: "POST", body: {} });
    } catch (err) {
      if (!err.handled) {
        await reloadSettingsView();
        const el = $("storage-form-error");
        if (el) showFormError(el, `迁移失败，旧配置与全部原文件保持不变：${err.message}`);
        else toast(`迁移失败：${err.message}`, "error");
      }
      return;
    } finally {
      setBusy(btn, false);
    }
    if (!result) return;
    await reloadSettingsView();
    toast(`旧版上传文件迁移完成：${result.legacy_migrated} 个已转为 storage_root 相对路径，校验通过`, "success", 6000);
  }

  // ----------------------------- 玩家：我的授权 -----------------------------
  async function loadMyModels() {
    renderViewLoading("正在加载你的授权模型…");
    try {
      const authInfo = await api("/api/auth/my-authorizations");
      let models = [];
      if (authInfo && authInfo.verified !== false) {
        const cards = await api("/api/models/mine/cards");
        const activeIds = new Set((authInfo.items || []).map((item) => item.model_id));
        models = (Array.isArray(cards) ? cards : []).filter((model) => activeIds.has(model.id));
      }
      if (state.view !== "my") return;
      state.myAuthorizations = authInfo;
      renderMyModels(models, authInfo);
    } catch (err) {
      if (!err.handled && state.view === "my") renderViewError(err);
    }
  }
  function myCardHtml(model, authItem = null) {
    const isUrl = model.source_type === "url";
    const downloadBtn = isUrl
      ? `<button type="button" class="btn btn-sm btn-primary" data-action="open-model-url" data-url="${esc(model.download_url)}">打开下载外链</button>`
      : `<button type="button" class="btn btn-sm btn-primary" data-action="download-model" data-id="${esc(model.id)}" data-name="${esc(model.name)}">下载当前版本</button>`;
    const authBadges = authItem
      ? `<span class="badge is-success">${esc(authorizationSourceLabel(authItem.source))}</span><span class="badge">授权于 ${esc(fmtDate(authItem.created_at))}</span>`
      : "";
    return `<article class="my-card">
      <div class="model-icon ${isUrl ? "url" : "upload"}">${icon(isUrl ? "link" : "upload", 20)}</div>
      <div class="my-card-info">
        <h3>${esc(model.name)}</h3>
        <p class="my-card-author">平台作者：<a class="author-link" href="/authors/${encodeURIComponent(model.author_id)}" title="查看平台作者公开资料">${esc(model.author_display_name || "#" + model.author_id)}</a> ${verifiedBadge(model.author_verified_badge)}</p>
        <div class="badge-row"><span class="badge ${isUrl ? "is-url" : "is-upload"}">${sourceLabel(model.source_type)}</span><span class="badge">${esc(fmtBytes(model.file_size))}</span><span class="badge">#${esc(model.id)}</span>${authBadges}</div>
        <div class="hash-line"><code title="${esc(model.sha256_hash)}">${esc(shortSha(model.sha256_hash))}</code><button type="button" class="icon-btn" data-copy="${esc(model.sha256_hash)}" title="复制完整 SHA-256" aria-label="复制完整 SHA-256">${icon("copy", 14)}</button></div>
      </div>
      <div class="my-card-actions">${downloadBtn}<button type="button" class="btn btn-sm btn-ghost-danger" data-action="cancel-my-authorization" data-id="${esc(model.id)}" data-name="${esc(model.name)}">取消授权</button></div>
    </article>`;
  }
  function renderMyModels(models, authInfo = null) {
    const hello = `你好，${esc(state.user ? displayName(state.user) : "")}`;
    const authByModel = new Map(((authInfo && authInfo.items) || []).map((item) => [item.model_id, item]));
    const quota = authInfo ? authorizationQuotaText(authInfo) : `${models.length} 个授权模型`;
    const verified = !authInfo || authInfo.verified !== false;
    let content;
    if (!verified) {
      content = `<div class="inline-notice is-warning">${esc((authInfo && authInfo.message) || "请先完成正版 Minecraft UUID 验证后查看有效授权")}</div>`;
    } else if (models.length) {
      content = `<div class="section-head"><h2>已授权模型 <span class="count-badge">${models.length}</span></h2><span class="section-note">列表由后端按你的正版 UUID 返回 · ${esc(quota)}</span></div><div class="my-grid">${models.map((model) => myCardHtml(model, authByModel.get(model.id) || null)).join("")}</div>`;
    } else {
      content = `<div class="empty-state"><div class="empty-icon">${icon("inbox", 27)}</div><h3>暂无有效授权</h3><p>通过公开市场自助领取、分享链接或作者授权后，会出现在这里；可在「账号管理 → 我的授权」查看并取消。</p></div>`;
    }
    $("view-root").innerHTML = `<div class="view view-enter">
      <div class="player-hero">
        <div><h2>${hello}</h2><p>这里展示你已获授权的模型。可下载当前生效版本；客户端自动同步、临时文件校验替换与游戏内提示将在阶段二提供（见 SPEC 阶段二备注）。</p></div>
        <span class="badge is-violet">${icon("shield", 13)}${esc(quota)}</span>
      </div>
      ${content}
    </div>`;
  }

  // ----------------------------- 事件绑定 -----------------------------
  async function onViewClick(event) {
    // 作者名链接由浏览器原生命令跳转到 /authors/{id}；不要被市场卡片的 data-action 拦截
    if (event.target.closest("a.author-link")) return;
    const copyBtn = event.target.closest("[data-copy]");
    if (copyBtn) {
      await copyText(copyBtn.dataset.copy || "");
      return;
    }
    const btn = event.target.closest("[data-action]");
    if (!btn) return;
    const action = btn.dataset.action;
    const id = btn.dataset.id ? Number(btn.dataset.id) : null;
    if (action === "open-model-modal") openModelModal();
    else if (action === "retry-view") navigate(state.view);
    else if (action === "manage-authz") {
      const model = state.models.find((m) => m.id === id);
      if (model) await openAuthzModal(model);
    } else if (action === "delete-model") await handleDeleteModel(id, btn);
    else if (action === "edit-model") openEditModel(id);
    else if (action === "view-versions") {
      const model = findModel(id);
      if (model) await openVersionsModal(model);
    } else if (action === "download-version") handleDownloadVersion(btn);
    else if (action === "open-version-url" || action === "open-model-url") {
      if (btn.dataset.url) window.open(btn.dataset.url, "_blank", "noopener");
    } else if (action === "download-model") downloadWithAuth(`/api/models/${id}/download`, `${btn.dataset.name || "model"}.ysm`);
    else if (action === "cancel-delete-model") await handleCancelDeleteModel(id, btn);
    else if (action === "takedown-model") await handleTakedownModel(id, btn);
    else if (action === "restore-takedown-model") await handleRestoreTakedown(id, btn);
    else if (action === "transfer-model") await handleTransferModel(id, btn);
    else if (action === "market-filter-creator") applyMarketFilter("creator", btn.dataset.value || "");
    else if (action === "market-filter-source") applyMarketFilter("source", btn.dataset.value || "");
    else if (action === "market-clear-filters") clearMarketFilters();
    else if (action === "market-detail") await loadMarketDetail(id);
    else if (action === "market-back") navigate("market");
    else if (action === "market-page") {
      if (state.market) state.market.page = Number(btn.dataset.page || 1);
      await loadMarket();
    } else if (action === "claim-model") await handleClaimModel(id, btn);
    else if (action === "read-notification") await handleReadNotification(id, btn);
    else if (action === "read-all-notifications") await handleReadAllNotifications(btn);
    else if (action === "refresh-notifications") await loadNotifications();
    else if (action === "admin-revoke-auth") await handleAdminRevokeAuth(Number(btn.dataset.authId), btn);
    else if (action === "admin-cancel-auth-revoke") await handleAdminCancelAuthRevoke(Number(btn.dataset.authId), btn);
    else if (action === "admin-cancel-model-delete") await handleAdminCancelModelDelete(id, btn);
    else if (action === "admin-run-cleanup") await handleAdminRunCleanup(btn);
    else if (action === "edit-user") openEditUserModal(id);
    else if (action === "toggle-user-status") await handleToggleUserStatus(id, btn);
    else if (action === "delete-user") await handleDeleteUser(id, btn);
    else if (action === "permanent-delete-user") await handlePermanentDeleteUser(id, btn);
    else if (action === "restore-user") await handleRestoreUser(id, btn);
    else if (action === "reset-password") await handleResetPassword(id, btn);
    else if (action === "approve-author") await handleApproveAuthor(id, btn);
    else if (action === "reject-author") await handleRejectAuthor(id, btn);
    else if (action === "dismiss-key") {
      state.newApiKey = null;
      state.newApiKeyName = "";
      renderApiKeys();
    } else if (action === "toggle-key") await handleToggleKey(id, btn);
    else if (action === "delete-key") await handleDeleteKey(id, btn);
    else if (action === "save-settings") await handleSaveSettings(btn);
    else if (action === "save-oauth-settings") await handleSaveOAuthSettings(btn);
    else if (action === "save-storage-settings") await handleSaveStorageSettings(btn);
    else if (action === "save-limit-settings") await handleSaveLimitSettings(btn);
    else if (action === "save-public-base-url") await handleSavePublicBaseUrl(btn);
    else if (action === "migrate-legacy-storage") await handleMigrateLegacyStorage(btn);
    else if (action === "save-dev-test-account") await handleSaveDevTestAccount(btn.dataset.key || "", btn);
    else if (action === "cancel-my-authorization") await handleCancelMyAuthorization(id, btn);
    else if (action === "generate-client-token") await handleGenerateClientToken(btn);
    else if (action === "revoke-client-token") await handleRevokeClientToken(id, btn);
    else if (action === "regenerate-client-token") await handleRegenerateClientToken(id, btn);
    else if (action === "delete-client-token-permanent") await handleDeleteClientTokenPermanent(id, btn);
  }

  // ----------------------------- 账号管理 / 个人资料 -----------------------------
  function clientTokenSuffix(uuid) {
    const bare = String(uuid || "").replace(/-/g, "");
    return bare.length >= 6 ? bare.slice(-6) : "------";
  }

  function clientTokensSectionHtml(profile) {
    const verified = Boolean(profile.minecraft_verified && profile.minecraft_uuid);
    const ownerBadge = verified ? `${profile.minecraft_name || profile.username || ""} · ${clientTokenSuffix(profile.minecraft_uuid)}` : "";
    const fresh = state.newClientToken && state.newClientToken.token ? `
      <div class="client-token-once" id="new-client-token-box" role="status">
        <div class="panel-head"><h3>${icon("key", 16)}新客户端令牌（仅显示这一次）</h3><span class="badge is-pending">请立即复制保存</span></div>
        <p class="field-hint">归属正版账号：<strong>${esc(ownerBadge)}</strong>。关闭 / 刷新页面或离开本页后不会再次显示明文；平台只保存哈希，遗失后只能撤销并重新生成。</p>
        <div class="client-token-plain"><code id="new-client-token-value">${esc(state.newClientToken.token)}</code><button type="button" class="btn btn-primary btn-sm" data-copy="${esc(state.newClientToken.token)}">${icon("copy", 15)}复制令牌</button></div>
        <p class="field-hint">游戏内：<code>/ysmplatform set-url &lt;平台地址&gt;</code> → <code>/ysmplatform login &lt;客户端令牌&gt;</code>（或先复制令牌再执行 <code>/ysmplatform login</code> 读取剪贴板）。请勿把令牌发给他人。</p>
      </div>` : "";
    const issue = verified ? `
      <div class="client-token-generate">
        <div class="field">
          <label for="client-token-label">令牌名称 / 设备标签（可空，默认“客户端令牌”）</label>
          <input id="client-token-label" type="text" maxlength="64" autocomplete="off" placeholder="例如：家里的电脑">
          <p class="field-hint">生成后绑定当前已验证正版 UUID（<strong>${esc(ownerBadge)}</strong>）；每个令牌可单独撤销 / 重新生成。</p>
        </div>
        <button type="button" class="btn btn-soft" id="generate-client-token" data-action="generate-client-token">${icon("plus", 16)}生成客户端令牌</button>
      </div>` : `<div class="inline-notice is-warning">当前账号尚未完成正版 Minecraft UUID 验证，不能生成客户端令牌。请先用 Microsoft 账号完成验证。</div>`;
    const tokens = Array.isArray(state.clientTokens) ? state.clientTokens : [];
    const rows = tokens.map((t) => {
      const active = t.is_active === true || t.status === "active";
      const owner = `${profile.minecraft_name || profile.username || ""} · ${clientTokenSuffix(t.minecraft_uuid)}`;
      const permanentBtn = `<button type="button" class="btn btn-sm btn-ghost-danger" data-action="delete-client-token-permanent" data-id="${esc(t.id)}">永久删除</button>`;
      return `<tr data-client-token-id="${esc(t.id)}">
        <td><strong>${esc(t.label || "客户端令牌")}</strong></td>
        <td><code>${esc(t.prefix)}…</code></td>
        <td>${esc(owner)}</td>
        <td>${esc(fmtDate(t.created_at))}</td>
        <td>${t.last_used_at ? esc(fmtDate(t.last_used_at)) : "从未使用"}</td>
        <td>${active ? '<span class="badge is-success"><span class="badge-dot"></span>有效</span>' : '<span class="badge is-danger"><span class="badge-dot"></span>已撤销</span>'}</td>
        <td class="table-actions">${active ? `<button type="button" class="btn btn-sm btn-soft" data-action="regenerate-client-token" data-id="${esc(t.id)}">重新生成</button><button type="button" class="btn btn-sm btn-ghost-danger" data-action="revoke-client-token" data-id="${esc(t.id)}">撤销</button>${permanentBtn}` : permanentBtn}</td>
      </tr>`;
    }).join("");
    const table = tokens.length ? `
      <div class="table-wrap"><table class="client-token-table">
        <thead><tr><th>名称 / 标签</th><th>前缀</th><th>归属（正版名 · 后缀）</th><th>创建时间</th><th>最后使用</th><th>状态</th><th class="table-actions">操作</th></tr></thead>
        <tbody>${rows}</tbody>
      </table></div>` : `<div class="inline-notice">还没有客户端令牌。生成一个后，在游戏内用 <code>/ysmplatform login &lt;客户端令牌&gt;</code> 绑定即可同步已授权的模型。</div>`;
    return `<section class="panel client-token-panel" id="client-token-section">
      <div class="panel-head"><h2>${icon("key", 16)}客户端令牌（Forge 1.20.1 模组 /ysmplatform）</h2><p>独立于网页登录会话 · 仅本账号可管理</p></div>
      <p class="field-hint">生成流程：登录网页后台 → 「账号管理 → 客户端令牌」→ 生成并复制令牌 → 游戏内 <code>/ysmplatform login &lt;客户端令牌&gt;</code> 绑定。令牌专用于游戏模组登录：绑定当前已验证正版 UUID，可单独撤销 / 重新生成 / 永久删除；撤销或永久删除后立即失效，永久删除不可恢复。网页登录 JWT 不能作为客户端令牌；不要把网页登录凭据交给任何客户端。</p>
      ${fresh}
      ${issue}
      ${table}
    </section>`;
  }

  function authorizationSourceLabel(source) {
    return { self_claim: "自助领取", share_link: "分享链接领取", manual_uuid: "作者授权" }[source] || "作者授权";
  }
  function authorizationQuotaText(info) {
    const count = Number(info && info.active_count) || 0;
    const limit = Number(info && info.limit) || 0;
    return limit > 0 ? `已授权 ${count} / 上限 ${limit}` : `已授权 ${count} / 不限制`;
  }
  function myAuthorizationRowHtml(item) {
    const source = authorizationSourceLabel(item.source);
    const visibility = item.is_public ? '<span class="badge is-violet">公开</span>' : '<span class="badge">不公开</span>';
    return `<article class="my-authorization-row" data-my-authorization-model="${esc(item.model_id)}">
      <div class="my-authorization-info">
        <h3>${esc(item.model_name)}</h3>
        <p class="my-card-author">平台作者：${esc(item.author_display_name || "—")}</p>
        <div class="badge-row"><span class="badge is-success">${esc(source)}</span>${visibility}<span class="badge">授权于 ${esc(fmtDate(item.created_at))}</span></div>
      </div>
      <button type="button" class="btn btn-sm btn-ghost-danger" data-action="cancel-my-authorization" data-id="${esc(item.model_id)}" data-name="${esc(item.model_name)}">取消授权</button>
    </article>`;
  }
  function myAuthorizationsSectionHtml(info) {
    const data = info || { items: [], active_count: 0, limit: 0, verified: true };
    const items = Array.isArray(data.items) ? data.items : [];
    let body;
    if (data.verified === false) {
      body = `<div class="inline-notice is-warning">${esc(data.message || "请先完成正版 Minecraft UUID 验证后查看有效授权")}</div>`;
    } else if (!items.length) {
      body = `<div class="empty-state"><div class="empty-icon">${icon("shield", 27)}</div><h3>暂无有效授权</h3><p>通过公开市场自助领取、分享链接领取或作者手动授权后，会显示在这里。</p></div>`;
    } else {
      body = `<div class="my-authorization-list">${items.map(myAuthorizationRowHtml).join("")}</div>`;
    }
    return `<section class="panel my-authorizations-panel" id="my-authorizations-section">
      <div class="panel-head"><h2>${icon("shield", 16)}我的授权</h2><p>仅显示当前账号已验证正版 UUID 的有效授权 · 仅本账号可取消</p></div>
      <div class="my-authz-summary"><span class="badge is-violet">${esc(authorizationQuotaText(data))}</span><span class="field-hint">取消授权后立即释放名额；客户端下次同步会清理平台管理目录中对应模型，不会删除玩家自己放置的模型文件。取消后如需再次使用，可重新领取或联系作者授权。</span></div>
      ${body}
    </section>`;
  }
  async function handleCancelMyAuthorization(modelId, btn) {
    const info = state.myAuthorizations;
    const item = info && Array.isArray(info.items) ? info.items.find((entry) => entry.model_id === modelId) : null;
    const name = (item && item.model_name) || (btn && btn.dataset.name) || `模型 #${modelId}`;
    const result = await confirmDestructive({
      title: `取消模型「${name}」的授权？`,
      objectName: name,
      objectId: `模型 #${modelId}`,
      objectMeta: info ? authorizationQuotaText(info) : "仅取消当前登录账号自己的有效授权",
      authorizationCount: 1,
      impacts: [
        "立即取消当前账号对该模型的有效授权并释放一个名额；取消后无法继续下载 / 同步该模型，如需再次使用可重新领取或联系作者授权。",
        "客户端下次同步会清理平台管理目录中该模型的平台管理文件；不会删除玩家自己放置的模型文件，也不会影响模型本身、作者或其他玩家的授权。",
        "仅取消当前登录账号自己的授权，不影响其他账号。",
      ],
      requireName: false,
      forceImmediate: true,
      confirmText: "确认取消授权",
      immediateText: "我确认取消此授权并释放名额，取消后需要重新领取或联系作者授权",
    });
    if (!result) return;
    setBusy(btn, true, "正在取消…");
    try {
      const cancelled = await api(`/api/auth/my-authorizations/${modelId}`, { method: "DELETE" });
      toast(cancelled.already_cancelled ? "该授权已取消，无需重复操作" : (cancelled.message || "已取消授权，名额已释放"), "success");
      if (state.view === "profile") await loadProfile();
      else if (state.view === "my") await loadMyModels();
      else setBusy(btn, false);
    } catch (err) {
      if (!err.handled) toast(err.message || "取消授权失败，请稍后重试", "error");
      setBusy(btn, false);
    }
  }

  async function loadProfile() {
    renderViewLoading("正在加载个人资料…");
    try {
      const profile = await api("/api/profile");
      const tokens = await api("/api/auth/client-tokens");
      const myAuthorizations = await api("/api/auth/my-authorizations");
      state.clientTokens = Array.isArray(tokens) ? tokens : [];
      state.myAuthorizations = myAuthorizations;
      state.profile = profile;
      state.user = { ...(state.user || {}), ...profile };
      persistAuth(state.token, state.user);
      renderUser();
      const isAuthor = profile.role === "author" || profile.role === "admin";
      const roleLabel = ROLE_LABELS[profile.role] || profile.role;
      const verifiedText = profile.minecraft_verified
        ? verifiedBadge(profile.verified_badge) || "已验证"
        : '<span class="badge is-warning">未完成正版验证</span>';
      $("view-root").innerHTML = `<div class="view view-enter profile-grid">
        <section class="panel profile-card">
          <div class="profile-head">
          <div class="profile-avatar" data-avatar-wrap aria-hidden="true">${avatarInnerHtml(profile.avatar_url, displayName(profile))}</div>
            <div class="profile-title">
              <h2>${esc(displayName(profile))}</h2>
              <p>${esc(profile.username)} · ${esc(roleLabel)}</p>
              <div class="badge-row">${verifiedText}</div>
            </div>
          </div>
          <dl class="detail-meta profile-meta">
            <div class="wide"><dt>平台显示昵称 display_name</dt><dd>${esc(profile.display_name || displayName(profile))}</dd></div>
            <div><dt>Minecraft 正版名 minecraft_name</dt><dd>${esc(profile.minecraft_name || "—（尚未绑定）")}</dd></div>
            <div><dt>Minecraft UUID</dt><dd class="mono">${esc(profile.minecraft_uuid || "—（尚未绑定）")}</dd></div>
            <div><dt>UUID 验证状态</dt><dd>${profile.minecraft_verified ? "已验证 · OAuth 自动绑定" : "未验证"}</dd></div>
            <div><dt>平台角色</dt><dd>${esc(roleLabel)}（不可自行修改）</dd></div>
            ${isAuthor ? `<div class="wide"><dt>作者简介 bio</dt><dd>${esc(profile.bio || "尚未填写")}</dd></div>` : ""}
          </dl>
          <p class="field-hint profile-note">${icon("lock", 14)} 正版验证标识 <strong>${profile.minecraft_verified ? esc(profile.verified_badge || "") : "未验证"}</strong> 由 Minecraft Services 返回的 minecraft_name 与 UUID 后 6 位生成，修改 display_name 不会改变它。</p>
        </section>
        <section class="panel">
          <div class="panel-head"><h2>编辑个人资料</h2><p>只能修改当前登录账号自己的资料</p></div>
          <form id="profile-form" class="profile-form" novalidate>
            <div id="profile-form-error" class="form-error hidden" role="alert"></div>
            <div class="field">
              <label for="profile-display-name">平台显示昵称 display_name</label>
              <input id="profile-display-name" type="text" maxlength="32" autocomplete="off" placeholder="输入 2-32 个字符" value="${esc(profile.display_name || "")}" required>
              <p class="field-hint">用于侧边栏 / 顶部显示名、市场与作者信息；必须唯一，不能使用“管理员 / 官方”等保留词或特殊字符。</p>
            </div>
            ${isAuthor ? `<div class="field">
              <label for="profile-bio">作者简介 bio</label>
              <textarea id="profile-bio" rows="5" maxlength="1000" placeholder="向玩家介绍你的模型风格与创作经历（可留空）">${esc(profile.bio || "")}</textarea>
              <p class="field-hint">最多 1000 个字符；会显示在公开模型详情的作者信息中。</p>
            </div>` : `<div class="inline-notice">普通玩家仅可修改平台显示昵称；作者简介 bio 仅作者 / 管理员可编辑。</div>`}
            <div class="readonly-box">
              <strong>只读绑定</strong><br>
              minecraft_uuid：<code>${esc(profile.minecraft_uuid || "—")}</code><br>
              minecraft_name：<code>${esc(profile.minecraft_name || "—")}</code><br>
              角色：<code>${esc(profile.role)}</code><br>
              以上字段由 Microsoft OAuth 自动同步，账号管理接口不能修改。
            </div>
            <div class="modal-actions">
              <button type="submit" id="profile-submit" class="btn btn-primary">${icon("check", 16)}保存个人资料</button>
            </div>
          </form>
        </section>
        ${myAuthorizationsSectionHtml(myAuthorizations)}
        ${clientTokensSectionHtml(profile)}
      </div>`;
    } catch (err) {
      renderViewError(err);
    }
  }

  async function onProfileSubmit(event) {
    event.preventDefault();
    const form = event.target;
    const errorBox = $("profile-form-error");
    showFormError(errorBox, "");
    const displayInput = $("profile-display-name");
    const bioInput = $("profile-bio");
    if (!displayInput) return;
    const payload = { display_name: displayInput.value.trim() };
    if (bioInput) payload.bio = bioInput.value;
    const submit = $("profile-submit");
    if (submit) setBusy(submit, true, "正在保存…");
    try {
      const updated = await api("/api/profile", { method: "PATCH", body: payload });
      state.profile = updated;
      state.user = { ...(state.user || {}), ...updated };
      persistAuth(state.token, state.user);
      renderUser();
      toast("个人资料已保存", "success");
      await loadProfile();
    } catch (err) {
      if (!err.handled) showFormError(errorBox, err.message || "保存失败");
    } finally {
      if (submit) setBusy(submit, false);
    }
  }

  async function handleGenerateClientToken(btn) {
    const input = $("client-token-label");
    const label = input ? input.value.trim() : "";
    if (btn) setBusy(btn, true, "正在生成…");
    try {
      const created = await api("/api/auth/client-tokens", { method: "POST", body: label ? { label } : {} });
      state.newClientToken = created;
      toast("客户端令牌已生成，明文仅显示一次，请立即复制保存", "success", 5200);
      await loadProfile();
    } catch (err) {
      if (!err.handled) toast(err.message || "生成客户端令牌失败", "error");
    } finally {
      if (btn) setBusy(btn, false);
    }
  }

  async function handleRevokeClientToken(id, btn) {
    const token = (state.clientTokens || []).find((t) => t.id === id);
    const label = token ? token.label : `#${id}`;
    if (!window.confirm(`确定撤销客户端令牌“${label}”吗？该令牌会立即失效，使用它的游戏客户端将无法继续同步或下载（本地已下载模型不会自动删除），需要重新生成并绑定。`)) return;
    if (btn) setBusy(btn, true, "正在撤销…");
    try {
      await api(`/api/auth/client-tokens/${id}`, { method: "DELETE" });
      if (state.newClientToken && state.newClientToken.id === id) state.newClientToken = null;
      toast("客户端令牌已撤销", "success");
      await loadProfile();
    } catch (err) {
      if (!err.handled) toast(err.message || "撤销客户端令牌失败", "error");
    } finally {
      if (btn) setBusy(btn, false);
    }
  }

  async function handleDeleteClientTokenPermanent(id, btn) {
    const token = (state.clientTokens || []).find((t) => t.id === id);
    const label = token ? (token.label || "客户端令牌") : `#${id}`;
    const prefix = token && token.prefix ? `${token.prefix}…` : "未知前缀";
    const active = Boolean(token && (token.is_active === true || token.status === "active"));
    const result = await confirmDestructive({
      title: `永久删除客户端令牌「${label}」？`,
      objectName: label,
      objectId: `#${id}`,
      objectMeta: `前缀 ${prefix} · ${active ? "当前有效" : "已撤销"} · 归属当前账号`,
      impacts: [
        "删除后不可恢复，对应客户端令牌立即失效。",
        active
          ? "该令牌当前有效：使用它的游戏客户端将立即无法同步 / 下载（需要重新生成并绑定；本地已下载模型不会自动删除）。"
          : "该令牌已撤销，永久删除后仅移除历史记录，不可恢复。",
        "只删除当前登录账号自己的这一个客户端令牌；不影响其他令牌与账号。",
      ],
      requireName: true,
      nameCandidates: [label, String(id), token && token.prefix ? token.prefix : ""],
      nameHint: `请输入令牌名称「${label}」或 ID「${id}」以确认永久删除`,
      forceImmediate: true,
      immediateText: "我确认永久删除此客户端令牌，删除后不可恢复，对应客户端令牌立即失效",
      confirmText: "确认永久删除令牌",
    });
    if (!result) return;
    if (btn) setBusy(btn, true, "正在永久删除…");
    try {
      await api(`/api/auth/client-tokens/${id}/permanent`, { method: "DELETE", body: result.confirmation });
      if (state.newClientToken && state.newClientToken.id === id) state.newClientToken = null;
      toast("客户端令牌已永久删除，对应令牌立即失效", "success", 5200);
      await loadProfile();
    } catch (err) {
      if (!err.handled) toast(err.message || "永久删除客户端令牌失败", "error");
      if (btn) setBusy(btn, false);
    }
  }

  async function handleRegenerateClientToken(id, btn) {
    const token = (state.clientTokens || []).find((t) => t.id === id);
    const label = token ? token.label : `#${id}`;
    if (!window.confirm(`确定重新生成客户端令牌“${label}”吗？旧令牌会立即撤销失效，新令牌明文只显示一次；使用旧令牌的游戏客户端需要重新执行 /ysmplatform login。`)) return;
    if (btn) setBusy(btn, true, "正在重新生成…");
    try {
      const created = await api(`/api/auth/client-tokens/${id}/regenerate`, { method: "POST" });
      state.newClientToken = created;
      toast("已重新生成客户端令牌，旧令牌已失效；新令牌明文仅显示一次", "success", 5200);
      await loadProfile();
    } catch (err) {
      if (!err.handled) toast(err.message || "重新生成客户端令牌失败", "error");
    } finally {
      if (btn) setBusy(btn, false);
    }
  }

  // ----------------------------- 公开作者资料页 / 公开模型详情 -----------------------------
  function publicAuthorIdFromPath() {
    const match = window.location.pathname.match(/^\/authors\/(\d+)\/?$/);
    return match ? Number(match[1]) : null;
  }

  function setPublicScreen() {
    closeAllModals();
    $("auth-screen").classList.add("hidden");
    $("app-screen").classList.add("hidden");
    $("public-screen").classList.remove("hidden");
  }

  function publicModelCardHtml(item) {
    return `<article class="market-card public-model-card" data-public-model="${esc(item.id)}" tabindex="0" role="link" aria-label="查看模型 ${esc(item.name)} 的详情">
      <div class="market-cover-wrap">${coverImageHtml(item, "market-cover")}</div>
      <div class="market-card-body">
        <div class="badge-row"><span class="badge is-violet">版本 ${esc(item.version || "未标注")}</span><span class="badge">${esc(fmtBytes(item.file_size))}</span></div>
        <h3>${esc(item.name)}</h3>
        ${modelCreditLinesHtml(item)}
        <p class="market-desc">${esc(item.description || "暂无简介")}</p>
        <div class="market-dates"><span>更新 ${esc(fmtDate(item.updated_at))}</span></div>
        <span class="btn btn-sm btn-soft">查看模型详情</span>
      </div>
    </article>`;
  }

  function renderPublicAuthor(author) {
    const models = Array.isArray(author.models) ? author.models : [];
    const cards = models.length
      ? `<div class="market-grid">${models.map(publicModelCardHtml).join("")}</div>`
      : `<div class="empty-state"><div class="empty-icon">${icon("cube", 27)}</div><h3>该作者暂无公开模型</h3><p>作者尚未公开任何正常状态的模型；私有、下架或待删除的模型不会在这里展示。</p></div>`;
    const badge = author.minecraft_verified
      ? verifiedBadge(author.verified_badge)
      : '<span class="badge is-pending">未完成正版验证</span>';
    $("public-view-root").innerHTML = `<div class="view view-enter public-view">
      <div class="detail-top-actions"><a class="btn btn-sm btn-ghost" href="/admin/">${icon("spark", 14)}返回模型市场 / 登录</a></div>
      <section class="panel public-author-head">
        <div class="profile-head">
          <div class="profile-avatar" data-avatar-wrap aria-hidden="true">${avatarInnerHtml(author.avatar_url, author.display_name)}</div>
          <div class="profile-title">
            <p class="eyebrow">作者资料</p>
            <h2>${esc(author.display_name || "未知作者")}</h2>
            <div class="badge-row">${badge}</div>
          </div>
        </div>
        <div class="public-author-bio">${author.bio ? esc(author.bio) : '<span class="cell-sub">作者暂未填写简介</span>'}</div>
      </section>
      <div class="section-head"><h2>公开模型 <span class="count-badge">${models.length}</span></h2><span class="section-note">仅展示公开且正常状态的模型</span></div>
      ${cards}
      <div class="info-strip">${icon("shield", 16)}<span>正版验证标识由 minecraft_name 与 UUID 后 6 位组成，不随平台显示昵称变化。本页不展示完整 UUID、私有模型、下载地址或账号敏感信息。</span></div>
    </div>`;
    $("public-view-root").focus();
  }

  async function showPublicAuthorPage(authorId) {
    state.publicAuthorId = authorId;
    setPublicScreen();
    $("public-view-root").innerHTML = `<div class="view view-enter"><div class="loading-state"><span class="spinner"></span>正在加载作者资料…</div></div>`;
    try {
      const author = await api(`/api/authors/${authorId}`, { auth: false });
      document.title = `${author.display_name || "作者"} · 作者资料 · YSM PLATFORM`;
      renderPublicAuthor(author);
    } catch (err) {
      document.title = "作者不存在或暂不可用 · YSM PLATFORM";
      $("public-view-root").innerHTML = `<div class="view view-enter"><div class="empty-state"><div class="empty-icon">${icon("alert", 27)}</div><h3>作者不存在或暂不可用</h3><p>${esc(err.message || "该作者可能已被禁用、删除，或从未存在。")}</p><a class="btn btn-ghost" href="/admin/">返回模型市场 / 登录</a></div></div>`;
    }
  }

  async function showPublicModelDetail(modelId) {
    setPublicScreen();
    $("public-view-root").innerHTML = `<div class="view view-enter"><div class="loading-state"><span class="spinner"></span>正在加载模型详情…</div></div>`;
    try {
      const item = await api(`/api/market/models/${modelId}`, { auth: false });
      const authorHref = `/authors/${encodeURIComponent(item.author_id)}`;
      $("public-view-root").innerHTML = `<div class="view view-enter public-view">
        <div class="detail-top-actions"><button type="button" class="btn btn-sm btn-ghost" data-public-back-author="${esc(state.publicAuthorId || "")}">← 返回作者资料</button><a class="btn btn-sm btn-ghost" href="/admin/">进入控制台 / 登录</a></div>
        <div class="market-detail panel">
          <div class="market-detail-cover">${coverImageHtml(item, "market-detail-img")}</div>
          <div class="market-detail-body">
            <div class="badge-row"><span class="badge is-violet">版本 ${esc(item.version || "未标注")}</span><span class="badge">${sourceLabel(item.source_type)}</span><span class="badge">${esc(fmtBytes(item.file_size))}</span><span class="badge">#${esc(item.id)}</span></div>
            <h2>${esc(item.name)}</h2>
            <p class="market-author">平台作者：<a class="author-link" href="${authorHref}">${esc(item.author_display_name || item.author_name)}</a> ${verifiedBadge(item.author_verified_badge)}</p>
            ${modelCreditLinesHtml(item)}
            <p class="market-author-bio"><span>作者简介</span>${esc(item.author_bio || "作者暂未填写简介")}</p>
            <p class="market-detail-desc">${esc(item.description || "暂无简介")}</p>
            <dl class="detail-meta">
              <div><dt>模型大小</dt><dd>${esc(fmtBytes(item.file_size))}</dd></div>
              <div><dt>模型版本</dt><dd>${esc(item.version || "未标注")}</dd></div>
              <div><dt>上传日期</dt><dd>${esc(fmtDate(item.created_at))}</dd></div>
              <div><dt>更新日期</dt><dd>${esc(fmtDate(item.updated_at))}</dd></div>
              <div class="wide"><dt>下载与校验信息</dt><dd>登录并取得有效授权后，可在「我的授权」中查看下载地址与 SHA-256</dd></div>
            </dl>
            <div class="oauth-status is-warning">${icon("info", 17)}<div><strong>这是公开信息页</strong><p>查看模型无需登录；下载仍需登录并通过自助领取 / 作者授权取得有效授权。</p></div></div>
          </div>
        </div>
      </div>`;
      window.scrollTo(0, 0);
    } catch (err) {
      $("public-view-root").innerHTML = `<div class="view view-enter"><div class="empty-state"><div class="empty-icon">${icon("alert", 27)}</div><h3>模型不存在或已下架</h3><p>${esc(err.message || "该模型可能已取消公开、下架或删除。")}</p><button type="button" class="btn btn-ghost" data-public-back-author="${esc(state.publicAuthorId || "")}">返回作者资料</button><a class="btn btn-ghost" href="/admin/">进入控制台 / 登录</a></div></div>`;
    }
  }

  // ----------------------------- 分享 / 自动授权领取落地页（/claim/<token>） -----------------------------
  function claimTokenFromPath() {
    const match = window.location.pathname.match(/^\/claim\/([A-Za-z0-9_-]{20,128})\/?$/);
    return match ? match[1] : null;
  }
  function claimOAuthLoginUrl(token) {
    return `/api/auth/microsoft/login?role=player&return_to=${encodeURIComponent(`/claim/${token}`)}`;
  }
  function renderClaimPage(html) {
    closeAllModals();
    $("auth-screen").classList.add("hidden");
    $("app-screen").classList.add("hidden");
    $("public-screen").classList.remove("hidden");
    $("public-view-root").innerHTML = `<div class="view view-enter public-view claim-view">${html}</div>`;
  }
  function renderClaimError(message, token = "", hint = "") {
    document.title = "领取失败 · YSM · 模型授权平台";
    renderClaimPage(`<div class="empty-state"><div class="empty-icon">${icon("alert", 27)}</div><h3>${esc(message)}</h3><p>${esc(hint || "该分享链接可能已失效、被禁用或已被重置。如需重新获取模型授权，请联系分享者。")}</p><div class="modal-actions"><a class="btn btn-primary" href="/admin/">返回平台首页</a>${token ? `<a class="btn btn-ghost" href="${claimOAuthLoginUrl(token)}">重新登录并领取</a>` : ""}</div></div>`);
  }
  function claimPreviewHtml(preview, note = "") {
    const title = preview && preview.name ? `领取模型「${esc(preview.name)}」` : "领取模型授权";
    const description = preview && preview.description ? esc(preview.description) : "暂无简介";
    return `<div class="panel claim-card">
      <div class="claim-cover">${coverImageHtml(preview || {}, "market-detail-img")}</div>
      <div class="claim-body">
        <p class="eyebrow">YSM PLATFORM · 分享领取</p>
        <h2>${title}</h2>
        <p class="market-author">平台作者：${esc((preview && preview.author_display_name) || "—")} ${preview ? verifiedBadge(preview.author_verified_badge) : ""}</p>
        ${preview && preview.version ? `<div class="badge-row"><span class="badge is-violet">版本 ${esc(preview.version)}</span></div>` : ""}
        <p class="market-detail-desc">${description}</p>
        ${note ? `<div class="oauth-status is-warning">${icon("info", 17)}<div>${esc(note)}</div></div>` : ""}
      </div>
    </div>`;
  }
  async function redirectClaimToOAuth(token) {
    let preview = null;
    try {
      preview = await api(`/api/share/${encodeURIComponent(token)}`, { auth: false });
    } catch (err) {
      const detail = err && err.detail && typeof err.detail === "object" ? err.detail : null;
      if (detail && detail.code === "share_link_expired") {
        renderClaimError("链接已过期", token, "该分享链接已超过有效期，请联系分享者重新生成或调整有效期。");
      } else if (detail && detail.code === "share_link_claim_limit_reached") {
        renderClaimError("领取人数已达上限", token, "该分享链接的领取人数已达上限，请联系分享者调整上限或重新生成。");
      } else {
        renderClaimError("链接已失效");
      }
      return;
    }
    let oauthEnabled = false;
    try {
      const status = await api("/api/auth/microsoft/status", { auth: false });
      oauthEnabled = Boolean(status && status.enabled);
    } catch (_) { oauthEnabled = false; }
    if (oauthEnabled) {
      window.location.assign(claimOAuthLoginUrl(token));
      return;
    }
    renderClaimPage(`${claimPreviewHtml(preview, "Microsoft 登录暂未启用，请联系管理员配置 OAuth 后重新打开此分享链接领取授权。")}<div class="modal-actions"><a class="btn btn-primary" href="${claimOAuthLoginUrl(token)}">使用 Microsoft 登录并领取</a><a class="btn btn-ghost" href="/admin/">返回首页</a></div>`);
  }
  async function showClaimPage(token) {
    renderClaimPage(`<div class="loading-state"><span class="spinner"></span>正在验证分享链接并领取授权…</div>`);
    try {
      const result = await api(`/api/claim/${encodeURIComponent(token)}`, { method: "POST" });
      document.title = "领取成功 · YSM · 模型授权平台";
      const heading = result.already_authorized ? `已拥有模型「${result.name}」授权` : `已获得模型「${result.name}」授权`;
      renderClaimPage(`${claimPreviewHtml(result, "")}<div class="panel claim-result-panel"><div class="oauth-status is-ready">${icon("check", 18)}<div><strong>${esc(heading)}</strong><p>${esc(result.message || "")}</p></div></div>
        <p class="field-hint">下一步：前往「账号管理 → 客户端令牌」生成客户端令牌，在游戏内使用 <code>/ysmplatform set-url &lt;平台地址&gt;</code> → <code>/ysmplatform login &lt;令牌&gt;</code> → <code>/ysmplatform sync</code> 同步已授权模型；服务端服务器会自动按 UUID 同步。</p>
        <div class="modal-actions"><a class="btn btn-primary" href="/admin/">前往账号管理 / 客户端令牌</a><a class="btn btn-ghost" href="/admin/">进入平台</a></div></div>`);
    } catch (err) {
      if (err && err.status === 401) {
        clearAuth();
        await redirectClaimToOAuth(token);
        return;
      }
      const detail = err && err.detail && typeof err.detail === "object" ? err.detail : null;
      if (detail && (detail.code === "share_link_invalid" || err.status === 404)) {
        renderClaimError("链接已失效");
      } else if (detail && detail.code === "share_link_expired") {
        renderClaimError("链接已过期", token, "该分享链接已超过有效期，请联系分享者重新生成或调整有效期。");
      } else if (detail && detail.code === "share_link_claim_limit_reached") {
        renderClaimError("领取人数已达上限", token, "该分享链接的领取人数已达上限，请联系分享者调整上限或重新生成。");
      } else if (err && err.status === 429) {
        renderClaimError("请求过于频繁，请稍后重试");
      } else if (detail && detail.code === "minecraft_not_verified") {
        renderClaimError("当前账号尚未完成正版 Minecraft UUID 验证，无法领取");
      } else if (detail && detail.code === "authorization_limit_reached") {
        renderClaimError(
          detail.message || "已达到最大有效授权数，请先取消部分模型授权后再领取",
          token,
          "请先取消部分模型授权后再领取；已拥有的授权不受影响。",
        );
      } else {
        renderClaimError("领取失败，请稍后重试");
      }
    }
  }

  function bindEvents() {
    // 封面加载失败（无封面 / 404 / 401 / 403 / R2 失败等）→ 统一回退占位图，不显示裂图
    document.addEventListener("error", (event) => {
      const target = event.target;
      if (target && target.matches && target.matches("img[data-cover-img]")) {
        // 已脱离文档的旧卡片 / 正在 fetch 的占位图错误不参与回退，避免旧回调污染新列表
        if (!target.isConnected || target.dataset.coverLoading === "1") return;
        const fallback = target.dataset.coverFallback || COVER_PLACEHOLDER;
        if (target.dataset.coverFallbackApplied === "1" || target.getAttribute("src") === fallback) {
          // 连占位图自身都不可用时隐藏裂图（保留卡片深色背景），避免重复触发 error 循环
          target.dataset.coverFallbackApplied = "1";
          target.style.visibility = "hidden";
          return;
        }
        target.dataset.coverFallbackApplied = "1";
        target.src = fallback;
        return;
      }
      // 正版头像加载失败（第三方服务不可用 / 404）→ 回退到现有字母占位头像，不产生 JS 错误
      const img = target && target.matches && target.matches("img[data-avatar-img]") ? target : null;
      if (!img) return;
      const wrap = img.closest("[data-avatar-wrap]");
      if (!wrap) return;
      img.remove();
      const letter = wrap.querySelector(".avatar-letter");
      if (letter) letter.classList.remove("hidden");
    }, true);
    $("microsoft-login-btn").addEventListener("click", onMicrosoftLoginClick);
    $("dev-login-buttons").addEventListener("click", (event) => {
      const btn = event.target.closest("[data-dev-login]");
      if (btn) void onDevLoginClick(btn);
    });
    // 模拟微软验证登录：按钮为 type="button"（点击不会原生提交表单），同时保底拦截表单 submit（回车 / 浏览器默认行为）
    const devSimForm = $("dev-sim-login-form");
    if (devSimForm) {
      devSimForm.addEventListener("submit", (event) => {
        event.preventDefault();
        void onDevSimulatedLoginSubmit(event);
      });
    }
    const devSimBtn = $("dev-sim-login-btn");
    if (devSimBtn) {
      devSimBtn.addEventListener("click", (event) => {
        event.preventDefault();
        void onDevSimulatedLoginSubmit(event);
      });
    }
    $("logout-btn").addEventListener("click", () => {
      clearAuth();
      showAuth();
      toast("已退出登录", "info");
    });
    $("nav").addEventListener("click", (event) => {
      const btn = event.target.closest("[data-view]");
      if (btn) navigate(btn.dataset.view);
    });
    $("view-root").addEventListener("click", (event) => { void onViewClick(event); });
    $("public-view-root").addEventListener("click", (event) => {
      if (event.target.closest("a")) return;
      const back = event.target.closest("[data-public-back-author]");
      if (back) {
        void showPublicAuthorPage(Number(back.dataset.publicBackAuthor) || state.publicAuthorId || 0);
        return;
      }
      const card = event.target.closest("[data-public-model]");
      if (card) void showPublicModelDetail(Number(card.dataset.publicModel));
    });
    $("public-view-root").addEventListener("keydown", (event) => {
      if (event.key !== "Enter" && event.key !== " ") return;
      const card = event.target.closest("[data-public-model]");
      if (card) {
        event.preventDefault();
        void showPublicModelDetail(Number(card.dataset.publicModel));
      }
    });

    $("model-form").addEventListener("submit", onModelSubmit);
    $("model-form").addEventListener("change", (event) => {
      const target = event.target;
      if (target.name === "source_type") setSourceType(target.value);
      if (target.id === "model-file") updateFileLabel();
      if (target.id === "model-cover") updateCoverLabel("model-cover", "model-cover-name");
    });
    $("grant-form").addEventListener("submit", onGrantSubmit);
    $("authz-list").addEventListener("click", (event) => {
      const btn = event.target.closest("[data-revoke]");
      if (btn) void handleRevokeAuthorization(Number(btn.dataset.revoke), btn);
      const cancelBtn = event.target.closest("[data-cancel-revoke]");
      if (cancelBtn) void handleCancelAuthorizationRevoke(Number(cancelBtn.dataset.cancelRevoke), cancelBtn);
    });
    $("edit-model-form").addEventListener("submit", onEditModelSubmit);
    $("edit-model-form").addEventListener("change", (event) => {
      if (event.target.name === "edit-source") setEditSourceFields();
      if (event.target.id === "edit-model-cover") updateCoverLabel("edit-model-cover", "edit-model-cover-name");
    });
    $("edit-user-form").addEventListener("submit", onEditUserSubmit);
    // 动态渲染的 API Key 表单走文档级提交委托
    document.addEventListener("submit", (event) => {
      if (event.target && event.target.id === "key-form") {
        event.preventDefault();
        void handleCreateKey();
      } else if (event.target && event.target.id === "market-search-form") {
        event.preventDefault();
        applyMarketForm();
      } else if (event.target && event.target.id === "profile-form") {
        event.preventDefault();
        void onProfileSubmit(event);
      }
    });
    document.addEventListener("change", (event) => {
      if (event.target && (event.target.id === "market-creator" || event.target.id === "market-source")) {
        applyMarketForm();
      }
    });

    document.addEventListener("click", (event) => {
      const modalCopy = event.target.closest("[data-copy]");
      if (modalCopy && !event.target.closest("#view-root")) {
        void copyText(modalCopy.dataset.copy || "");
        return;
      }
      const closer = event.target.closest("[data-close-modal]");
      if (closer) {
        const backdrop = closer.closest(".modal-backdrop");
        if (backdrop) closeModal(backdrop.id);
        return;
      }
      if (event.target.classList && event.target.classList.contains("modal-backdrop")) {
        if (event.target.id === "confirm-modal") resolveConfirm(false);
        else closeModal(event.target.id);
      }
    });
    document.addEventListener("keydown", (event) => {
      if (event.key !== "Escape") return;
      if (!$("confirm-modal").classList.contains("hidden")) {
        resolveConfirm(false);
        return;
      }
      const open = [...document.querySelectorAll(".modal-backdrop:not(.hidden)")].pop();
      if (open) closeModal(open.id);
    });
    $("confirm-ok").addEventListener("click", () => resolveConfirm(true));
    $("confirm-cancel").addEventListener("click", () => resolveConfirm(false));
  }

  // ----------------------------- 启动 -----------------------------
  async function bootstrap() {
    bindEvents();
    restoreToken();
    void loadModDownloads();
    const claimToken = claimTokenFromPath();
    if (claimToken) {
      const claimParams = new URLSearchParams(window.location.search);
      const claimOAuthResult = claimParams.get("oauth");
      const claimOAuthError = claimParams.get("oauth_error");
      if (claimOAuthResult || claimOAuthError) {
        window.history.replaceState(null, "", window.location.pathname);
      }
      if (claimOAuthError) {
        clearAuth();
        renderClaimError("登录未完成或已取消，请重新登录后领取", claimToken);
        return;
      }
      if (claimOAuthResult === "success") {
        try {
          const res = await api("/api/auth/microsoft/exchange", { method: "POST", auth: false });
          persistAuth(res.access_token, res.user);
          toast(`Microsoft 登录成功，欢迎 ${displayName(res.user)}`, "success");
          await showClaimPage(claimToken);
        } catch (err) {
          clearAuth();
          renderClaimError("Microsoft 登录兑换失败，请重新登录后领取", claimToken);
        }
        return;
      }
      if (!state.token) {
        await redirectClaimToOAuth(claimToken);
        return;
      }
      await showClaimPage(claimToken);
      return;
    }
    const publicAuthorId = publicAuthorIdFromPath();
    if (publicAuthorId !== null) {
      await showPublicAuthorPage(publicAuthorId);
      return;
    }
    const params = new URLSearchParams(window.location.search);
    const oauthResult = params.get("oauth");
    const oauthError = params.get("oauth_error");
    if (oauthResult || oauthError) {
      // 一次性回调参数处理完立即从地址栏移除，刷新不会重复兑换
      window.history.replaceState(null, "", window.location.pathname);
    }
    if (oauthError) {
      clearAuth();
      showAuth();
      showOAuthError(oauthError);
      return;
    }
    if (oauthResult === "success") {
      try {
        const res = await api("/api/auth/microsoft/exchange", { method: "POST", auth: false });
        persistAuth(res.access_token, res.user);
        toast(`Microsoft 登录成功，欢迎 ${displayName(res.user)}`, "success");
        enterApp();
      } catch (err) {
        clearAuth();
        showAuth();
        setAuthNotice(err.handled ? "Microsoft 登录兑换失败，请重新登录。" : err.message, "error");
      }
      return;
    }
    if (state.token) {
      try {
        const user = await api("/api/auth/me");
        state.user = user;
        await refreshDevLoginOptions();
        enterApp();
        return;
      } catch (err) {
        if (!err.handled) {
          clearAuth();
          showAuth();
          setAuthNotice("登录状态已失效，请重新登录。", "warning");
        }
        return;
      }
    }
    showAuth();
  }

  bootstrap();
})();
