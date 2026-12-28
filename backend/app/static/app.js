/* ============================================================
   YES Model Platform · 阶段一 Web 后台（原生 JS，无外部依赖）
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
    return (user && (user.minecraft_name || user.username)) || "";
  }
  function statusBadge(status) {
    return status === "active"
      ? '<span class="badge is-success"><span class="badge-dot"></span>已通过</span>'
      : '<span class="badge is-pending"><span class="badge-dot"></span>待审批</span>';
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
    state.token = null;
    state.user = null;
    state.models = [];
    state.authors = [];
    state.apiKeys = [];
    state.settings = null;
    state.activeModel = null;
    state.activeAuths = [];
    state.newApiKey = null;
    state.newApiKeyName = "";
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

  // ----------------------------- 认证 -----------------------------
  function switchAuthTab(mode) {
    const isLogin = mode !== "register";
    $("tab-login").classList.toggle("is-active", isLogin);
    $("tab-register").classList.toggle("is-active", !isLogin);
    $("tab-login").setAttribute("aria-selected", String(isLogin));
    $("tab-register").setAttribute("aria-selected", String(!isLogin));
    $("login-form").classList.toggle("hidden", !isLogin);
    $("register-form").classList.toggle("hidden", isLogin);
    $("auth-title").textContent = isLogin ? "欢迎回来" : "使用 Microsoft 账号注册";
    $("auth-subtitle").textContent = isLogin
      ? "管理员与已有本地账号使用密码登录；玩家、作者也可使用 Microsoft 账号。"
      : "不再手填 Minecraft UUID，正版身份验证通过后自动绑定并标记已验证。";
    setAuthNotice("");
  }

  function renderMicrosoftAvailability() {
    const enabled = state.microsoftEnabled === true;
    $("oauth-login-area").classList.toggle("hidden", !enabled);
    $("oauth-login-unavailable").classList.toggle("hidden", enabled);
    $("oauth-register-area").classList.toggle("hidden", !enabled);
    $("oauth-register-unavailable").classList.toggle("hidden", enabled);
  }

  async function refreshMicrosoftStatus() {
    try {
      const data = await api("/api/auth/microsoft/status", { auth: false });
      state.microsoftEnabled = Boolean(data && data.enabled);
    } catch (_) {
      state.microsoftEnabled = false;
    }
    renderMicrosoftAvailability();
  }

  function showAuth() {
    closeAllModals();
    $("app-screen").classList.add("hidden");
    $("auth-screen").classList.remove("hidden");
    state.view = null;
    $("login-form").reset();
    $("register-form").reset();
    switchAuthTab("login");
    void refreshMicrosoftStatus();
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
    $("user-avatar").textContent = (displayName(user) || "?").slice(0, 1).toUpperCase();
  }

  async function onLoginSubmit(event) {
    event.preventDefault();
    setAuthNotice("");
    const btn = $("login-submit");
    const username = $("login-username").value.trim();
    const password = $("login-password").value;
    if (!username || !password) {
      setAuthNotice("请输入用户名和密码", "error");
      return;
    }
    setBusy(btn, true, "正在登录…");
    try {
      const res = await api("/api/auth/login", { method: "POST", body: { username, password }, auth: false });
      persistAuth(res.access_token, res.user);
      $("login-form").reset();
      toast(`欢迎回来，${displayName(res.user)}`, "success");
      enterApp();
    } catch (err) {
      if (!err.handled) setAuthNotice(err.message, "error");
    } finally {
      setBusy(btn, false);
    }
  }

  function startMicrosoftOAuth(role) {
    setAuthNotice("");
    if (!state.microsoftEnabled) {
      setAuthNotice("Microsoft OAuth 尚未启用或配置不完整，请联系管理员在后台系统设置中配置。", "warning");
      return;
    }
    const safeRole = role === "author" ? "author" : "player";
    window.location.assign(`/api/auth/microsoft/login?role=${encodeURIComponent(safeRole)}`);
  }

  function onMicrosoftLoginClick() {
    startMicrosoftOAuth("player");
  }

  function onMicrosoftRegisterClick() {
    startMicrosoftOAuth($("reg-role").value);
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
    authors: { eyebrow: "管理后台", title: "作者审批", subtitle: "审核作者注册申请；通过后作者即可登录并登记模型、给玩家授权。" },
    apikeys: { eyebrow: "管理后台", title: "API Key", subtitle: "为后续阶段的服务端插件签发查询凭证；明文只显示一次，禁用立即生效。" },
    settings: { eyebrow: "管理后台", title: "系统设置", subtitle: "管理作者审批策略、Microsoft OAuth 与文件存储根目录；仅管理员可查看 / 修改。" },
    my: { eyebrow: "玩家中心", title: "我的授权", subtitle: "查看当前账号已获授权的模型列表。" },
  };

  function navItems() {
    const role = state.user ? state.user.role : "player";
    if (role === "admin") {
      return [
        { id: "models", label: "模型管理", iconName: "cube" },
        { id: "authors", label: "作者审批", iconName: "userCheck", badge: true },
        { id: "apikeys", label: "API Key", iconName: "key" },
        { id: "settings", label: "系统设置", iconName: "sliders" },
      ];
    }
    if (role === "author") {
      return [{ id: "models", label: "我的模型", iconName: "cube" }];
    }
    return [{ id: "my", label: "我的授权", iconName: "shield" }];
  }

  function buildNav() {
    const items = navItems();
    const role = state.user ? state.user.role : "player";
    const groupLabel = role === "admin" ? "管理后台" : role === "author" ? "作者工作台" : "玩家中心";
    $("nav").innerHTML = `<div class="nav-label">${groupLabel}</div>` + items.map((item) => {
      const badge = item.badge ? `<span class="nav-badge${state.pendingCount > 0 ? "" : " hidden"}">${state.pendingCount}</span>` : "";
      return `<button type="button" class="nav-item${state.view === item.id ? " is-active" : ""}" data-view="${item.id}">${icon(item.iconName, 18)}<span>${item.label}</span>${badge}</button>`;
    }).join("");
  }
  function setPendingBadge(count) {
    state.pendingCount = count;
    const badge = document.querySelector('#nav [data-view="authors"] .nav-badge');
    if (badge) {
      badge.textContent = String(count);
      badge.classList.toggle("hidden", count === 0);
    }
  }
  async function refreshPendingCount() {
    try {
      const pending = await api("/api/admin/users?role=author&status=pending");
      if (state.user && state.user.role === "admin") setPendingBadge(pending.length);
    } catch (_) { /* 静默失败，不打断主流程 */ }
  }

  function enterApp() {
    $("auth-screen").classList.add("hidden");
    $("app-screen").classList.remove("hidden");
    state.view = null;
    state.pendingCount = 0;
    renderUser();
    buildNav();
    const start = state.user.role === "player" ? "my" : "models";
    navigate(start);
    if (state.user.role === "admin") refreshPendingCount();
  }

  function navigate(view) {
    if (!VIEW_META[view]) return;
    if (!navItems().some((item) => item.id === view)) return;
    state.view = view;
    document.querySelectorAll("#nav .nav-item").forEach((btn) => btn.classList.toggle("is-active", btn.dataset.view === view));
    $("page-eyebrow").textContent = VIEW_META[view].eyebrow;
    $("page-title").textContent = VIEW_META[view].title;
    $("page-subtitle").textContent = VIEW_META[view].subtitle;
    window.scrollTo(0, 0);
    if (view === "models") loadModels();
    else if (view === "authors") loadAuthors();
    else if (view === "apikeys") loadApiKeys();
    else if (view === "settings") loadSettings();
    else if (view === "my") loadMyModels();
  }

  function renderViewLoading(message) {
    $("view-root").innerHTML = `<div class="view view-enter"><div class="loading-state"><span class="spinner"></span>${esc(message)}</div></div>`;
  }
  function renderViewError(err) {
    $("view-root").innerHTML = `<div class="view view-enter"><div class="empty-state"><div class="empty-icon">${icon("alert", 26)}</div><h3>加载失败</h3><p>${esc(err.message || "未知错误")}</p><button type="button" class="btn btn-ghost" data-action="retry-view">${icon("clock", 16)}重试</button></div></div>`;
  }

  // ----------------------------- 模型管理 -----------------------------
  async function loadModels() {
    renderViewLoading("正在加载模型库…");
    try {
      const models = await api("/api/models");
      if (state.view !== "models") return;
      state.models = models;
      renderModels();
    } catch (err) {
      if (!err.handled && state.view === "models") renderViewError(err);
    }
  }

  function renderModels() {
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
  }

  function modelCardHtml(model) {
    const isUrl = model.source_type === "url";
    const sourceTitle = isUrl ? (model.download_url || "") : "后端受控存储";
    const sourceText = isUrl ? truncateMiddle(model.download_url || "—", 34) : "后端受控存储";
    return `<article class="model-card">
      <div class="model-card-top">
        <div class="model-icon ${isUrl ? "url" : "upload"}">${icon(isUrl ? "link" : "upload", 21)}</div>
        <div class="model-title">
          <h3>${esc(model.name)}</h3>
          <div class="badge-row">
            <span class="badge ${isUrl ? "is-url" : "is-upload"}">${sourceLabel(model.source_type)}</span>
            <span class="badge">#${esc(model.id)}</span>
            <span class="badge">作者 #${esc(model.author_id)}</span>
          </div>
        </div>
      </div>
      <dl class="model-meta">
        <div><dt>文件大小</dt><dd>${esc(fmtBytes(model.file_size))}</dd></div>
        <div><dt>来源</dt><dd title="${esc(sourceTitle)}">${esc(sourceText)}</dd></div>
        <div class="wide"><dt>SHA-256</dt><dd class="hash-line"><code title="${esc(model.sha256_hash)}">${esc(shortSha(model.sha256_hash))}</code><button type="button" class="icon-btn" data-copy="${esc(model.sha256_hash)}" title="复制完整 SHA-256" aria-label="复制完整 SHA-256">${icon("copy", 14)}</button></dd></div>
      </dl>
      <div class="model-foot">
        <div class="model-foot-meta"><span>登记于 ${esc(fmtDate(model.created_at))}</span></div>
        <div class="card-actions">
          <button type="button" class="btn btn-sm btn-soft" data-action="manage-authz" data-id="${esc(model.id)}">${icon("shield", 14)}授权管理</button>
          <button type="button" class="btn btn-sm btn-ghost-danger" data-action="delete-model" data-id="${esc(model.id)}" title="删除模型">${icon("trash", 14)}删除</button>
        </div>
      </div>
    </article>`;
  }

  // ---------- 登记模型弹窗 ----------
  const FILE_HINT_DEFAULT = "文件本体将保存到后端受控存储，SHA-256 在接收时自动计算";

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
      $("file-pick-meta").textContent = `${fmtBytes(file.size)} · 上传后由后端计算 SHA-256 并校验实际大小`;
      drop.classList.add("has-file");
    } else {
      $("file-pick-label").textContent = "点击选择文件";
      $("file-pick-meta").textContent = FILE_HINT_DEFAULT;
      drop.classList.remove("has-file");
    }
  }
  function resetModelForm() {
    $("model-form").reset();
    showFormError($("model-form-error"), "");
    const advanced = document.querySelector("#model-form .advanced");
    if (advanced) advanced.open = false;
    updateFileLabel();
    setSourceType("url");
    const checked = document.querySelector('#model-form input[name="source_type"]:checked');
    if (checked) checked.checked = true;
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
    const btn = $("model-submit");
    let path;
    let body;
    let busyText;
    if (source === "url") {
      const url = $("model-url").value.trim();
      if (!/^https?:\/\/[^\s]+$/i.test(url)) {
        showFormError($("model-form-error"), "请输入合法的 http/https 下载地址");
        $("model-url").focus();
        return;
      }
      body = { name, url };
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
      const file = $("model-file").files && $("model-file").files[0];
      if (!file) {
        showFormError($("model-form-error"), "请选择要上传的模型文件");
        return;
      }
      body = new FormData();
      body.append("name", name);
      body.append("file", file);
      path = "/api/models/upload";
      busyText = "正在上传并计算 SHA-256…";
    }
    setBusy(btn, true, busyText);
    let created = null;
    try {
      created = await api(path, { method: "POST", body });
    } catch (err) {
      if (!err.handled) showFormError($("model-form-error"), err.message);
    } finally {
      setBusy(btn, false);
    }
    if (!created) return;
    closeModal("model-modal");
    resetModelForm();
    toast(`模型「${created.name}」已登记，SHA-256 已计算`, "success");
    if (state.view === "models") await loadModels();
  }

  async function handleDeleteModel(id, btn) {
    const model = state.models.find((m) => m.id === id);
    if (!model) return;
    const storedPart = model.source_type === "upload" ? "以及后端保存的文件本体" : "";
    const ok = await askConfirm({
      title: "删除这个模型？",
      message: `将永久删除模型「${model.name}」、它的全部授权记录${storedPart}。此操作不可撤销。`,
      confirmText: "确认删除",
    });
    if (!ok) return;
    setBusy(btn, true);
    try {
      await api(`/api/models/${id}`, { method: "DELETE" });
      toast(`模型「${model.name}」已删除`, "success");
      await loadModels();
    } catch (err) {
      if (!err.handled) toast(err.message, "error");
      setBusy(btn, false);
    }
  }

  // ---------- 授权管理弹窗 ----------
  async function openAuthzModal(model) {
    state.activeModel = model;
    state.activeAuths = [];
    $("authz-title").textContent = model.name;
    $("authz-sub").textContent = `模型 #${model.id} · ${sourceLabel(model.source_type)} · ${fmtBytes(model.file_size)} · ${shortSha(model.sha256_hash)}`;
    $("grant-uuid").value = "";
    showFormError($("grant-error"), "");
    $("authz-count").textContent = "0";
    $("authz-list").innerHTML = `<div class="loading-state"><span class="spinner"></span>正在读取授权列表…</div>`;
    openModal("authz-modal");
    window.setTimeout(() => $("grant-uuid").focus(), 40);
    await loadAuthorizations(model.id);
  }

  async function loadAuthorizations(modelId) {
    const list = $("authz-list");
    try {
      const auths = await api(`/api/models/${modelId}/authorizations`);
      if (!state.activeModel || state.activeModel.id !== modelId) return;
      state.activeAuths = auths;
      renderAuthzList();
    } catch (err) {
      if (!err.handled && state.activeModel && state.activeModel.id === modelId) {
        list.innerHTML = `<div class="empty-inline">${esc(err.message)}</div>`;
      }
    }
  }

  function renderAuthzList() {
    const auths = state.activeAuths;
    $("authz-count").textContent = String(auths.length);
    if (!auths.length) {
      $("authz-list").innerHTML = `<div class="empty-inline">尚未授权任何玩家。在上方输入正版 Minecraft UUID 即可授予访问权限。</div>`;
      return;
    }
    $("authz-list").innerHTML = auths.map((a) => `<div class="auth-row">
      <div class="auth-row-icon">${icon("user", 16)}</div>
      <div class="auth-row-info">
        <code class="auth-row-uuid">${esc(a.player_uuid)}</code>
        <div class="auth-row-sub">
          ${a.user_id ? `<span class="linked">已关联注册账号 #${esc(a.user_id)}</span>` : `<span class="unlinked">未关联已注册账号，玩家注册后按 UUID 自动匹配</span>`}
          <span class="sep"></span><span>授权于 ${esc(fmtDate(a.created_at))}</span>
        </div>
      </div>
      <button type="button" class="btn btn-xs btn-ghost-danger" data-revoke="${esc(a.id)}">撤销</button>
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
      if (!err.handled) showFormError($("grant-error"), err.message);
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
    const ok = await askConfirm({
      title: "撤销这条授权？",
      message: `撤销后，UUID ${auth.player_uuid} 将不再在 /api/models/mine 与查询接口中看到「${model.name}」。已经下载到玩家本地的文件不会被远程删除。`,
      confirmText: "确认撤销",
    });
    if (!ok) return;
    setBusy(btn, true);
    try {
      await api(`/api/models/${model.id}/authorizations/${authId}`, { method: "DELETE" });
      toast("授权已撤销", "success");
      await loadAuthorizations(model.id);
    } catch (err) {
      if (!err.handled) toast(err.message, "error");
      setBusy(btn, false);
    }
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
    const requests = pending.map((a) => `<div class="author-request">
      <div class="request-main">
        <div class="avatar" aria-hidden="true">${esc((displayName(a) || "?").slice(0, 1).toUpperCase())}</div>
        <div class="request-info">
          <p class="request-name">${esc(displayName(a))} <span class="badge">#${esc(a.id)}</span></p>
          <div class="request-meta"><span>UUID</span><code>${esc(a.minecraft_uuid || "未填写")}</code><span>申请于 ${esc(fmtDate(a.created_at))}</span></div>
        </div>
      </div>
      <div class="request-actions">
        <button type="button" class="btn btn-sm btn-success-soft" data-action="approve-author" data-id="${esc(a.id)}">${icon("check", 14)}通过</button>
        <button type="button" class="btn btn-sm btn-ghost-danger" data-action="reject-author" data-id="${esc(a.id)}">拒绝</button>
      </div>
    </div>`).join("");
    const table = authors.length ? `<div class="table-wrap"><table class="data-table">
      <thead><tr><th>作者</th><th>Minecraft UUID</th><th>状态</th><th>注册时间</th><th style="text-align:right">操作</th></tr></thead>
      <tbody>${authors.map((a) => `<tr>
        <td><span class="cell-main">${esc(displayName(a))}</span><span class="cell-sub">@${esc(a.username)} · ID #${esc(a.id)}</span></td>
        <td><code class="mono-text">${esc(a.minecraft_uuid || "—")}</code></td>
        <td>${statusBadge(a.status)}</td>
        <td class="nowrap">${esc(fmtDate(a.created_at))}</td>
        <td><div class="table-actions">${a.status === "pending"
          ? `<button type="button" class="btn btn-xs btn-success-soft" data-action="approve-author" data-id="${esc(a.id)}">通过</button><button type="button" class="btn btn-xs btn-ghost-danger" data-action="reject-author" data-id="${esc(a.id)}">拒绝</button>`
          : `<span class="cell-sub">审核已完成</span>`}</div></td>
      </tr>`).join("")}</tbody>
    </table></div>` : `<div class="empty-inline">暂无作者账号注册。新作者完成注册后会出现在这里。</div>`;
    $("view-root").innerHTML = `<div class="view view-enter">
      <div class="stats-grid">
        <div class="stat-card"><div class="stat-icon is-rose">${icon("clock", 19)}</div><div class="stat-copy"><small>待审批申请</small><strong>${pending.length}</strong></div></div>
        <div class="stat-card"><div class="stat-icon is-green">${icon("userCheck", 19)}</div><div class="stat-copy"><small>已通过作者</small><strong>${active.length}</strong></div></div>
        <div class="stat-card"><div class="stat-icon is-violet">${icon("user", 19)}</div><div class="stat-copy"><small>作者账号总数</small><strong>${authors.length}</strong></div></div>
      </div>
      <div class="panel">
        <div class="panel-head"><h2>${icon("clock", 17)}待审批申请 <span class="count-badge">${pending.length}</span></h2><p>通过后作者可立即登录并登记模型</p></div>
        ${pending.length ? `<div class="request-list">${requests}</div>` : `<div class="empty-ok"><span class="ok-icon">${icon("check", 16)}</span><span>当前没有待审批的作者申请，所有申请都已处理。</span></div>`}
      </div>
      <div class="panel">
        <div class="panel-head"><h2>${icon("userCheck", 17)}全部作者 <span class="count-badge">${authors.length}</span></h2><p>包含待审批与已通过的作者账号</p></div>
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
    const ok = await askConfirm({
      title: "拒绝这位作者？",
      message: `将拒绝并移除待审批账号「${author ? displayName(author) : "#" + id}」。该 Microsoft 账号之后可以重新注册，此操作不可撤销。`,
      confirmText: "确认拒绝",
    });
    if (!ok) return;
    setBusy(btn, true);
    let rejected = false;
    try {
      await api(`/api/admin/users/${id}/reject`, { method: "POST" });
      rejected = true;
    } catch (err) {
      if (!err.handled) toast(err.message, "error");
    } finally {
      setBusy(btn, false);
    }
    if (!rejected) return;
    toast(`已拒绝并移除账号「${author ? displayName(author) : "#" + id}」`, "info");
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
        <td><div class="table-actions"><button type="button" class="btn btn-sm ${k.enabled ? "btn-ghost-danger" : "btn-success-soft"}" data-action="toggle-key" data-id="${esc(k.id)}">${k.enabled ? "禁用" : "重新启用"}</button></div></td>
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
        <div class="panel-head"><h2>${icon("lock", 17)}已签发的 Key <span class="count-badge">${keys.length}</span></h2><p>禁用后立即失效</p></div>
        ${table}
      </div>
      <div class="info-strip">${icon("info", 16)}<span>后续阶段的服务端插件调用 <code>GET /api/users/lookup/{uuid}</code> 时，需要在请求头携带 <code>X-API-Key: &lt;明文 Key&gt;</code>。本阶段仅提供 Key 管理与查询接口。</span></div>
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

  // ----------------------------- 系统设置 -----------------------------
  async function loadSettings() {
    renderViewLoading("正在读取系统设置…");
    try {
      const settings = await api("/api/admin/settings");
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
  function renderSettings() {
    const s = state.settings || {};
    const on = Boolean(s.auto_approve_authors);
    const oauthOn = Boolean(s.microsoft_oauth_enabled);
    const hasSecret = Boolean(s.microsoft_has_client_secret);
    const storageInput = s.storage_root || "./storage";
    const storageEffective = s.storage_root_effective || "";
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
      </div>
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
      const models = await api("/api/models/mine");
      if (state.view !== "my") return;
      renderMyModels(models);
    } catch (err) {
      if (!err.handled && state.view === "my") renderViewError(err);
    }
  }
  function myCardHtml(model) {
    const isUrl = model.source_type === "url";
    return `<article class="my-card">
      <div class="model-icon ${isUrl ? "url" : "upload"}">${icon(isUrl ? "link" : "upload", 20)}</div>
      <div class="my-card-info">
        <h3>${esc(model.name)}</h3>
        <div class="badge-row"><span class="badge ${isUrl ? "is-url" : "is-upload"}">${sourceLabel(model.source_type)}</span><span class="badge">${esc(fmtBytes(model.file_size))}</span><span class="badge">#${esc(model.id)}</span></div>
        <div class="hash-line"><code title="${esc(model.sha256_hash)}">${esc(shortSha(model.sha256_hash))}</code><button type="button" class="icon-btn" data-copy="${esc(model.sha256_hash)}" title="复制完整 SHA-256" aria-label="复制完整 SHA-256">${icon("copy", 14)}</button></div>
      </div>
    </article>`;
  }
  function renderMyModels(models) {
    const hello = `你好，${esc(state.user ? displayName(state.user) : "")}`;
    const content = models.length
      ? `<div class="section-head"><h2>已授权模型 <span class="count-badge">${models.length}</span></h2><span class="section-note">列表由后端按你的正版 UUID 返回</span></div><div class="my-grid">${models.map(myCardHtml).join("")}</div>`
      : `<div class="empty-state"><div class="empty-icon">${icon("inbox", 27)}</div><h3>暂无授权模型</h3><p>当作者或管理员为你的 Minecraft UUID 授予模型后，它们会出现在这里。你无需进行任何操作。</p></div>`;
    $("view-root").innerHTML = `<div class="view view-enter">
      <div class="player-hero">
        <div><h2>${hello}</h2><p>这里展示你已获授权的模型列表。当前为阶段一，仅提供列表查询；客户端同步、下载与校验将在阶段二提供。平台只返回授权列表，不会自动切换你的当前模型。</p></div>
        <span class="badge is-violet">${icon("shield", 13)}${models.length} 个授权模型</span>
      </div>
      ${content}
    </div>`;
  }

  // ----------------------------- 事件绑定 -----------------------------
  async function onViewClick(event) {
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
    else if (action === "approve-author") await handleApproveAuthor(id, btn);
    else if (action === "reject-author") await handleRejectAuthor(id, btn);
    else if (action === "dismiss-key") {
      state.newApiKey = null;
      state.newApiKeyName = "";
      renderApiKeys();
    } else if (action === "toggle-key") await handleToggleKey(id, btn);
    else if (action === "save-settings") await handleSaveSettings(btn);
    else if (action === "save-oauth-settings") await handleSaveOAuthSettings(btn);
    else if (action === "save-storage-settings") await handleSaveStorageSettings(btn);
    else if (action === "migrate-legacy-storage") await handleMigrateLegacyStorage(btn);
  }

  function bindEvents() {
    $("tab-login").addEventListener("click", () => switchAuthTab("login"));
    $("tab-register").addEventListener("click", () => switchAuthTab("register"));
    $("login-form").addEventListener("submit", onLoginSubmit);
    $("register-form").addEventListener("submit", (event) => event.preventDefault());
    $("microsoft-login-btn").addEventListener("click", onMicrosoftLoginClick);
    $("microsoft-register-btn").addEventListener("click", onMicrosoftRegisterClick);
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

    $("model-form").addEventListener("submit", onModelSubmit);
    $("model-form").addEventListener("change", (event) => {
      const target = event.target;
      if (target.name === "source_type") setSourceType(target.value);
      if (target.id === "model-file") updateFileLabel();
    });
    $("grant-form").addEventListener("submit", onGrantSubmit);
    $("authz-list").addEventListener("click", (event) => {
      const btn = event.target.closest("[data-revoke]");
      if (btn) void handleRevokeAuthorization(Number(btn.dataset.revoke), btn);
    });
    // 动态渲染的 API Key 表单走文档级提交委托
    document.addEventListener("submit", (event) => {
      if (event.target && event.target.id === "key-form") {
        event.preventDefault();
        void handleCreateKey();
      }
    });

    document.addEventListener("click", (event) => {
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
