/* ==========================================================================
   SubHarbor 前端 · 原生 ES 模块，无外部依赖
   ========================================================================== */

// ------------------------------------------------------------------ icons
const ICONS = {
  grid: '<rect x="3" y="3" width="7.5" height="7.5" rx="1.8"/><rect x="13.5" y="3" width="7.5" height="7.5" rx="1.8"/><rect x="3" y="13.5" width="7.5" height="7.5" rx="1.8"/><rect x="13.5" y="13.5" width="7.5" height="7.5" rx="1.8"/>',
  list: '<path d="M8.5 6h12M8.5 12h12M8.5 18h12"/><path d="M3.6 6h.01M3.6 12h.01M3.6 18h.01" stroke-width="2.6"/>',
  film: '<rect x="3" y="3" width="18" height="18" rx="3"/><path d="M7.5 3v18M16.5 3v18M3 8h4.5M3 12h4.5M3 16h4.5M16.5 8H21M16.5 12H21M16.5 16H21"/>',
  cpu: '<rect x="6" y="6" width="12" height="12" rx="2.2"/><rect x="9.5" y="9.5" width="5" height="5" rx="1"/><path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4"/>',
  sliders: '<path d="M4 7h8M17 7h3M4 17h3M12 17h8"/><circle cx="14.5" cy="7" r="2.3"/><circle cx="9.5" cy="17" r="2.3"/>',
  scan: '<path d="M4 8V6a2 2 0 0 1 2-2h2M16 4h2a2 2 0 0 1 2 2v2M20 16v2a2 2 0 0 1-2 2h-2M8 20H6a2 2 0 0 1-2-2v-2"/><path d="M4 12h16"/>',
  refresh: '<path d="M20 11a8 8 0 0 0-14.3-4.3L4 8"/><path d="M4 4v4h4"/><path d="M4 13a8 8 0 0 0 14.3 4.3L20 16"/><path d="M20 20v-4h-4"/>',
  pause: '<rect x="6.5" y="5" width="4" height="14" rx="1.3" fill="currentColor" stroke="none"/><rect x="13.5" y="5" width="4" height="14" rx="1.3" fill="currentColor" stroke="none"/>',
  play: '<path d="M7 5.3v13.4a1 1 0 0 0 1.52.85l11-6.7a1 1 0 0 0 0-1.7l-11-6.7A1 1 0 0 0 7 5.3Z" fill="currentColor" stroke="none"/>',
  x: '<path d="M6 6l12 12M18 6 6 18"/>',
  ban: '<circle cx="12" cy="12" r="9"/><path d="m6 6 12 12"/>',
  retry: '<path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5"/>',
  trash: '<path d="M4 7h16M9.5 7V5.2A1.2 1.2 0 0 1 10.7 4h2.6a1.2 1.2 0 0 1 1.2 1.2V7M6 7l.9 11.6A2 2 0 0 0 8.9 20.5h6.2a2 2 0 0 0 2-1.9L18 7M10 11v5.5M14 11v5.5"/>',
  plus: '<path d="M12 5.5v13M5.5 12h13"/>',
  minus: '<path d="M5.5 12h13"/>',
  check: '<path d="m5 12.6 4.5 4.5L19 7.4"/>',
  chevronRight: '<path d="m9 6 6 6-6 6"/>',
  chevronDown: '<path d="m6 9 6 6 6-6"/>',
  alert: '<path d="M12 3.6 2.9 19a1.2 1.2 0 0 0 1 1.8h16.2a1.2 1.2 0 0 0 1-1.8L12 3.6Z"/><path d="M12 9.6v4.6M12 17.2h.01" stroke-width="2.2"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5.2M12 7.6h.01" stroke-width="2.2"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2.5V5M12 19v2.5M4.9 4.9l1.8 1.8M17.3 17.3l1.8 1.8M2.5 12H5M19 12h2.5M4.9 19.1l1.8-1.8M17.3 6.7l1.8-1.8"/>',
  moon: '<path d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5Z"/>',
  circleHalf: '<circle cx="12" cy="12" r="9"/><path d="M12 3a9 9 0 0 1 0 18Z" fill="currentColor" stroke="none"/>',
  folder: '<path d="M3 7.5A2.5 2.5 0 0 1 5.5 5h3.4a2 2 0 0 1 1.55.74l1.1 1.32a2 2 0 0 0 1.55.74h5.4A2.5 2.5 0 0 1 21 10.3v6.2a2.5 2.5 0 0 1-2.5 2.5h-13A2.5 2.5 0 0 1 3 16.5v-9Z"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7.2V12l3.2 2"/>',
  file: '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8l-5-5Z"/><path d="M14 3v5h5M9 13h6M9 17h4"/>',
  arrowUp: '<path d="M12 19V5.5M6 11.5l6-6 6 6"/>',
  server: '<rect x="3" y="4" width="18" height="7" rx="2.2"/><rect x="3" y="13" width="18" height="7" rx="2.2"/><path d="M7 7.5h.01M7 16.5h.01" stroke-width="2.4"/>',
  translate: '<path d="M4 5.5h8M8 3.5v2M5.6 5.5c.6 3.1 2.7 5.8 5.7 7.2M10.4 5.5c-.7 3.3-3 6.2-6.2 8.3"/><path d="m13 20 4-10 4 10M14.6 16.5h4.8"/>',
  waveform: '<path d="M4 10v4M8 6.5v11M12 3.5v17M16 7.5v9M20 10v4"/>',
  download: '<path d="M12 4v11M7.5 11 12 15.5 16.5 11M4 19.5h16"/>',
  eject: '<path d="M5 12.5 12 6l7 6.5H5ZM5 17h14"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.6-3.6"/>',
  bolt: '<path d="M13 2.5 4.5 13.5H11l-1 8 8.5-11H12l1-8Z"/>',
  person: '<circle cx="12" cy="8" r="3.6"/><path d="M5 19.6a7 7 0 0 1 14 0"/>',
  lock: '<rect x="5" y="10.5" width="14" height="10" rx="2.5"/><path d="M8.5 10.5V8a3.5 3.5 0 0 1 7 0v2.5"/><path d="M12 14.5v2.5"/>',
  logout: '<path d="M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3"/><path d="m10 8-4 4 4 4M6 12h9"/>',
  key: '<circle cx="8" cy="15" r="4"/><path d="m10.8 12.2 8.2-8.2M16 7l2.5 2.5M13.5 9.5 16 12"/>',
};

function icon(name, size = 18, cls = "") {
  return `<svg class="icon ${cls}" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[name] || ""}</svg>`;
}

const LOGO_SVG = `<svg viewBox="0 0 64 64" aria-hidden="true"><defs><linearGradient id="sb-logo-g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#4DA2FF"/><stop offset="1" stop-color="#0A5CFF"/></linearGradient></defs><rect width="64" height="64" rx="15" fill="url(#sb-logo-g)"/><rect x="13" y="20" width="10" height="15" rx="3" fill="#fff" opacity=".95"/><rect x="27" y="13" width="10" height="22" rx="3" fill="#fff"/><rect x="41" y="19" width="10" height="16" rx="3" fill="#fff" opacity=".95"/><rect x="13" y="43" width="38" height="5" rx="2.5" fill="#fff" opacity=".92"/><rect x="13" y="51" width="24" height="4" rx="2" fill="#fff" opacity=".62"/></svg>`;

// ------------------------------------------------------------------ constants
const NAV = [
  { id: "overview", label: "总览", tab: "总览", icon: "grid", hash: "#/overview" },
  { id: "tasks", label: "任务队列", tab: "任务", icon: "list", hash: "#/tasks" },
  { id: "library", label: "媒体库", tab: "媒体库", icon: "film", hash: "#/library" },
  { id: "engine", label: "引擎", tab: "引擎", icon: "cpu", hash: "#/engine" },
  { id: "settings", label: "设置", tab: "设置", icon: "sliders", hash: "#/settings" },
];

const STAGES = [
  { key: "probe", label: "探测" },
  { key: "audio", label: "音频" },
  { key: "transcribe", label: "识别" },
  { key: "translate", label: "翻译" },
  { key: "write", label: "写入" },
];

const WHISPER_CHOICES = [
  { value: "tiny", name: "Tiny", desc: "约 75 MB · 最快" },
  { value: "base", name: "Base", desc: "约 145 MB · 轻量" },
  { value: "small", name: "Small", desc: "约 460 MB · 通用推荐", rec: true },
  { value: "medium", name: "Medium", desc: "约 1.5 GB · 更准" },
  { value: "sensevoice", name: "SenseVoice", desc: "约 240 MB · 粤语/中文专用，快且准" },
];

const LANG_LABELS = {
  auto: "自动检测", zh: "中文（普通话）", yue: "粤语", en: "英语", ja: "日语", ko: "韩语",
  fr: "法语", de: "德语", es: "西班牙语", ru: "俄语",
};

const INTERVAL_OPTIONS = [
  [0, "关闭（仅手动扫描）"], [15, "每 15 分钟"], [30, "每 30 分钟"], [60, "每小时"],
  [180, "每 3 小时"], [360, "每 6 小时"], [720, "每 12 小时"], [1440, "每天"],
];

const BACKEND_LABELS = { ollama: "Ollama", llamacpp: "llama.cpp", none: "不翻译" };

const THEMES = ["auto", "light", "dark"];

// ------------------------------------------------------------------ state
const state = {
  ready: false,
  loadError: null,
  online: true,
  route: { name: "overview", taskId: null },
  auth: {
    enabled: true, authenticated: false, ready: false, user: null, hasUsers: false,
    mode: "login", username: "", password: "", password2: "", error: "", busy: false,
  },
  translatorModels: { key: "", loading: false, models: [], detail: "", error: "", seq: 0 },
  dashboard: null,
  overviewSig: "",
  tasks: { items: [], total: 0, counts: null, status: "all", q: "", limit: 30, loading: false, sig: "" },
  media: { items: [], total: 0, counts: null, status: "all", q: "", limit: 30, loading: false, sig: "" },
  scans: [],
  taskDetail: null,
  taskDetailSig: "",
  subtitle: { taskId: null, loading: false, content: null, error: null, path: "", size: 0 },
  settingsPayload: null,
  form: null,
  engines: null,
  enginesLoading: false,
  enginesAt: 0,
  busy: {},
  testText: "Welcome to the submarine. Hold your breath and don't make a sound.",
  testResult: null,
  prepareResult: null,
  newRoot: "",
  newExclude: "",
  confirm: null,
  theme: "auto",
  renderedView: "",
  tasksRenderedSig: "",
  mediaRenderedSig: "",
};

// ------------------------------------------------------------------ tiny utils
const $id = (id) => document.getElementById(id);
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const clone = (obj) => JSON.parse(JSON.stringify(obj));
const clamp = (n, min, max) => Math.min(max, Math.max(min, n));

function fmtBytes(n) {
  const v = Number(n || 0);
  if (v < 1024) return `${v} B`;
  const units = ["KB", "MB", "GB", "TB"];
  let x = v / 1024, i = 0;
  while (x >= 1024 && i < units.length - 1) { x /= 1024; i++; }
  return `${x >= 100 ? x.toFixed(0) : x.toFixed(1)} ${units[i]}`;
}

function fmtDuration(sec) {
  const s = Math.max(0, Math.round(Number(sec) || 0));
  if (s < 60) return `${s} 秒`;
  const m = Math.floor(s / 60), r = s % 60;
  if (m < 60) return r ? `${m} 分 ${r} 秒` : `${m} 分钟`;
  const h = Math.floor(m / 60), mm = m % 60;
  return mm ? `${h} 小时 ${mm} 分` : `${h} 小时`;
}

function fmtClock(sec) {
  const s = Math.max(0, Math.round(Number(sec) || 0));
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), ss = s % 60;
  const p = (n) => String(n).padStart(2, "0");
  return h > 0 ? `${h}:${p(m)}:${p(ss)}` : `${p(m)}:${p(ss)}`;
}

function fmtRelative(ts) {
  if (!ts) return "—";
  const diff = Date.now() / 1000 - ts;
  if (diff < 0) return "即将";
  if (diff < 45) return "刚刚";
  if (diff < 3600) return `${Math.max(1, Math.round(diff / 60))} 分钟前`;
  if (diff < 86400) return `${Math.floor(diff / 3600)} 小时前`;
  if (diff < 172800) return `昨天 ${fmtTime(ts)}`;
  return fmtDateTime(ts);
}

function fmtDateTime(ts) {
  if (!ts) return "—";
  const d = new Date(ts * 1000), now = new Date();
  const md = `${d.getMonth() + 1}月${d.getDate()}日`;
  const y = d.getFullYear() !== now.getFullYear() ? `${d.getFullYear()}年` : "";
  return `${y}${md} ${fmtTime(ts)}`;
}

function fmtTime(ts) {
  const d = new Date(ts * 1000), p = (n) => String(n).padStart(2, "0");
  return `${p(d.getHours())}:${p(d.getMinutes())}`;
}

function shortDir(dir) {
  const value = String(dir || "");
  return value.length > 58 ? `…${value.slice(-57)}` : value;
}

function stageIndex(stage) {
  if (stage === "done") return STAGES.length;
  return STAGES.findIndex((s) => s.key === stage);
}

function stageLabel(stage) {
  if (stage === "done") return "已完成";
  if (stage === "pending") return "等待中";
  const found = STAGES.find((s) => s.key === stage);
  return found ? found.label : stage || "—";
}

function statusInfo(status) {
  switch (status) {
    case "queued": return { label: "排队中", cls: "pill-orange", tone: "orange", icon: "clock" };
    case "running": return { label: "处理中", cls: "pill-blue pulse", tone: "blue", icon: "waveform" };
    case "done": return { label: "已完成", cls: "pill-green", tone: "green", icon: "check" };
    case "failed": return { label: "失败", cls: "pill-red", tone: "red", icon: "alert" };
    case "canceled": return { label: "已取消", cls: "pill-gray", tone: "gray", icon: "x" };
    default: return { label: status || "未知", cls: "pill-gray", tone: "gray", icon: "info" };
  }
}

function statusPill(status) {
  const info = statusInfo(status);
  const dot = (status === "running" || status === "queued") && info.cls.includes("pulse") ? '<span class="pill-dot"></span>' : icon(info.icon, 12);
  const exact = statusInfo(status);
  return `<span class="pill ${exact.cls}">${status === "running" ? '<span class="pill-dot"></span>' : icon(exact.icon, 12)}${esc(exact.label)}</span>`;
}

function plainPill(text, color = "gray") {
  return `<span class="pill pill-${color}">${esc(text)}</span>`;
}

function langLabel(code) {
  if (!code) return "未识别";
  return LANG_LABELS[code] || code;
}

function deepCloneSettings(settings) { return clone(settings); }

// ------------------------------------------------------------------ api / toast / theme
function setOnline(online) {
  state.online = online;
  const bar = $id("offline-bar");
  if (bar) bar.classList.toggle("hidden", online);
}

async function api(path, opts = {}) {
  const init = { method: opts.method || "GET", headers: {} };
  if (opts.body !== undefined) {
    init.headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(opts.body);
  }
  let resp;
  try {
    resp = await fetch(path, init);
  } catch (err) {
    setOnline(false);
    const error = new Error("无法连接到 SubHarbor 服务，请检查容器是否运行");
    error.network = true;
    throw error;
  }
  setOnline(true);
  const text = await resp.text();
  let data = null;
  if (text) { try { data = JSON.parse(text); } catch (err) { data = null; } }
  if (!resp.ok) {
    if (resp.status === 401 && data && data.code === "unauthorized") handleUnauthorized();
    let detail = data && data.detail !== undefined ? data.detail : null;
    if (detail && typeof detail !== "string") detail = JSON.stringify(detail);
    const error = new Error(detail || `请求失败（HTTP ${resp.status}）`);
    error.status = resp.status;
    error.unauthorized = resp.status === 401;
    throw error;
  }
  return data;
}

function toast(message, type = "info", ms = 3400) {
  const root = $id("toast-root");
  if (!root) return;
  while (root.children.length >= 3) root.removeChild(root.firstElementChild);
  const el = document.createElement("div");
  el.className = `toast ${type}`;
  const ic = type === "success" ? "check" : type === "error" ? "alert" : type === "info" ? "info" : "info";
  el.innerHTML = `${icon(ic, 16)}<span>${esc(message)}</span>`;
  root.appendChild(el);
  setTimeout(() => {
    el.classList.add("leaving");
    setTimeout(() => el.remove(), 200);
  }, ms);
}

function applyTheme() {
  document.documentElement.setAttribute("data-theme", state.theme);
  try { localStorage.setItem("subharbor.theme", state.theme); } catch (err) { /* ignore */ }
}

function themeIcon() { return state.theme === "light" ? "sun" : state.theme === "dark" ? "moon" : "circleHalf"; }
function themeShort() { return state.theme === "light" ? "浅色" : state.theme === "dark" ? "深色" : "跟随系统"; }
function themeLabel() { return `外观：${themeShort()}`; }

function cycleTheme() {
  state.theme = THEMES[(THEMES.indexOf(state.theme) + 1) % THEMES.length];
  applyTheme();
  renderShell();
  if (state.route.name === "settings") renderView(true);
}

// ------------------------------------------------------------------ shell
function sideEngineSummary() {
  const eng = state.dashboard && state.dashboard.engines;
  if (!eng) return { cls: "", title: "正在检测引擎…", sub: "加载中" };
  const w = eng.whisper || {}, t = eng.translator || {};
  const whisperReady = !!(w.loaded || w.present);
  const translatorReady = t.backend === "none" ? true : !!(t.ok && t.model_installed);
  const wText = w.loaded ? `Whisper ${w.model} · 已加载` : w.present ? `Whisper ${w.model} · 已下载` : `Whisper ${w.model} · 未下载`;
  let tText;
  if (t.backend === "none") tText = "翻译未启用";
  else if (!t.ok) tText = `${BACKEND_LABELS[t.backend] || t.backend} 未连接`;
  else if (!t.model_installed) tText = `${BACKEND_LABELS[t.backend] || t.backend} 缺少模型`;
  else tText = `${BACKEND_LABELS[t.backend] || t.backend} 已连接`;
  return { cls: whisperReady && translatorReady ? "ok" : "warn", title: wText, sub: tText };
}

function sidebarHtml() {
  const q = state.dashboard && state.dashboard.queue;
  const activeCount = q ? (q.queued || 0) + (q.running || 0) : 0;
  const nav = NAV.map((item) => {
    const active = state.route.name === item.id;
    const badge = item.id === "tasks" && activeCount > 0
      ? `<span class="side-badge ${q && q.running ? "running" : ""}">${activeCount > 99 ? "99+" : activeCount}</span>` : "";
    return `<a class="side-item ${active ? "active" : ""}" href="${item.hash}" ${active ? 'aria-current="page"' : ""}>${icon(item.icon, 18)}<span class="side-item-label">${item.label}</span>${badge}</a>`;
  }).join("");
  const eng = sideEngineSummary();
  const version = (state.dashboard && state.dashboard.version) || "1.1.11";
  const user = state.auth.enabled && state.auth.authenticated ? state.auth.user : null;
  const account = user
    ? `<div class="side-account">
        <div class="side-account-user">${icon("person", 15)}<span class="side-account-name" title="${esc(user.username)}">${esc(user.username)}</span></div>
        <button type="button" class="side-foot-btn" data-action="logout" title="退出登录" aria-label="退出登录">${icon("logout", 14)}<span>退出</span></button>
      </div>`
    : "";
  return `
    <div class="brand">
      <div class="brand-logo">${LOGO_SVG}</div>
      <div><div class="brand-name">SubHarbor</div><div class="brand-sub">NAS 字幕自动补全</div></div>
    </div>
    <div class="side-label">工作台</div>
    <nav class="side-nav">${nav}</nav>
    <div class="side-spacer"></div>
    <a class="side-engine" href="#/engine" title="查看引擎状态">
      <span class="side-engine-dot ${eng.cls}"></span>
      <span class="grow"><span class="side-engine-title" style="display:block">${esc(eng.title)}</span><span class="side-engine-sub" style="display:block">${esc(eng.sub)}</span></span>
    </a>
    ${account}
    <div class="side-foot">
      <span class="side-foot-version">v${esc(version)}</span>
      <button class="side-foot-btn" data-action="cycle-theme" title="切换外观（跟随系统 / 浅色 / 深色）">${icon(themeIcon(), 14)}<span>${themeShort()}</span></button>
    </div>`;
}

function pageTitle() {
  if (state.route.name === "tasks" && state.route.taskId) return "任务详情";
  const found = NAV.find((n) => n.id === state.route.name);
  return found ? found.label : "SubHarbor";
}

function topbarHtml() {
  const q = state.dashboard && state.dashboard.queue;
  const scanning = !!state.busy.scan;
  let queuePill = "";
  let pauseBtn = "";
  if (q) {
    const cls = q.paused ? "pill-orange" : q.running ? "pill-blue pulse" : "pill-gray";
    const dot = q.running && !q.paused ? '<span class="pill-dot"></span>' : "";
    const text = q.paused ? "队列已暂停" : q.running ? `处理中 ${q.running}` : q.queued ? `排队 ${q.queued}` : "队列空闲";
    queuePill = `<span class="pill ${cls} hide-mobile">${dot}${text}</span>`;
    const toggleLabel = q.paused ? "恢复队列" : "暂停队列";
    const toggleIcon = q.paused ? "play" : "pause";
    pauseBtn = `<button class="btn btn-sm btn-icon hide-mobile ${q.paused ? "btn-tinted" : "btn-ghost"}" data-action="toggle-queue" title="${toggleLabel}" aria-label="${toggleLabel}">${icon(toggleIcon, 15)}</button>`;
  }
  const scanLabel = scanning ? "正在扫描…" : "扫描";
  return `
    <div class="topbar-left"><span class="topbar-title">${esc(pageTitle())}</span><span class="topbar-mobile-title">${esc(pageTitle())}</span></div>
    <div class="topbar-actions">
      ${queuePill}
      ${pauseBtn}
      <button class="btn btn-sm hide-mobile ${q && q.paused ? "btn-tinted" : ""}" data-action="toggle-queue" ${q ? "" : "disabled"}>${q ? icon(q.paused ? "play" : "pause", 14) : ""}${q ? (q.paused ? "恢复队列" : "暂停队列") : "队列"}</button>
      <button class="btn btn-sm hide-mobile" data-action="scan" ${scanning ? "disabled" : ""}>${scanning ? '<span class="spinner"></span>' : icon("scan", 14)}${scanLabel}</button>
      <button class="btn btn-sm btn-icon btn-ghost hide-mobile" data-action="cycle-theme" title="${themeLabel()}" aria-label="${themeLabel()}">${icon(themeIcon(), 16)}</button>
      <button class="btn btn-icon btn-ghost show-mobile" data-action="scan" ${scanning ? "disabled" : ""} aria-label="扫描媒体库" title="扫描">${scanning ? '<span class="spinner"></span>' : icon("scan", 19)}</button>
      <button class="btn btn-icon btn-ghost show-mobile" data-action="cycle-theme" aria-label="${themeLabel()}" title="${themeLabel()}">${icon(themeIcon(), 19)}</button>
    </div>`;
}

function tabbarHtml() {
  const q = state.dashboard && state.dashboard.queue;
  const activeCount = q ? (q.queued || 0) + (q.running || 0) : 0;
  return NAV.map((item) => {
    const active = state.route.name === item.id;
    const badge = item.id === "tasks" && activeCount > 0
      ? `<span class="tab-badge">${activeCount > 99 ? "99+" : activeCount}</span>` : "";
    return `<a class="tab-item ${active ? "active" : ""}" href="${item.hash}" ${active ? 'aria-current="page"' : ""}>${icon(item.icon, 23)}<span>${esc(item.tab)}</span>${badge}</a>`;
  }).join("");
}

function setHtmlIfChanged(el, html) {
  if (!el) return;
  if (el.__sbHtml === html) return;
  el.__sbHtml = html;
  el.innerHTML = html;
}

function renderShell() {
  setHtmlIfChanged($id("sidebar"), sidebarHtml());
  setHtmlIfChanged($id("topbar"), topbarHtml());
  setHtmlIfChanged($id("tabbar"), tabbarHtml());
}

// ------------------------------------------------------------------ shared snippets
function renderSteps(stage, extra = "") {
  const current = stageIndex(stage);
  const doneAll = stage === "done";
  let html = `<div class="steps ${extra}">`;
  STAGES.forEach((s, i) => {
    const done = doneAll || (current > i);
    const cur = !doneAll && current === i;
    html += `<div class="step ${done ? "done" : ""} ${cur ? "current" : ""}"><div class="step-dot">${done ? icon("check", 11) : i + 1}</div><div class="step-label">${s.label}</div></div>`;
    if (i < STAGES.length - 1) html += `<div class="step-line ${done || (doneAll) ? "done" : ""}"></div>`;
  });
  return html + "</div>";
}

function progressRing(pct) {
  const value = clamp(Math.round(pct), 0, 100);
  const r = 46, c = 2 * Math.PI * r;
  const off = c * (1 - value / 100);
  return `<div class="hero-ring" aria-hidden="true">
    <svg viewBox="0 0 104 104"><circle class="hero-ring-track" cx="52" cy="52" r="${r}" fill="none" stroke-width="7"/><circle class="hero-ring-fill" cx="52" cy="52" r="${r}" fill="none" stroke-width="7" stroke-dasharray="${c.toFixed(1)}" stroke-dashoffset="${off.toFixed(1)}"/></svg>
    <div class="hero-ring-text">${value}%<small>进度</small></div>
  </div>`;
}

function loadingBlock(text) {
  return `<div class="loading-screen"><span class="spinner lg"></span><span>${esc(text)}</span></div>`;
}

function emptyBlock(iconName, title, sub, btnHtml = "") {
  return `<div class="empty"><div class="empty-icon">${icon(iconName, 26)}</div><div class="empty-title">${esc(title)}</div><div class="empty-sub">${esc(sub)}</div>${btnHtml}</div>`;
}

function backdropHtml(attr, inner = "") {
  return "";
}

// ------------------------------------------------------------------ overview
function taskRowHtml(t) {
  const info = statusInfo(t.status);
  const p = Math.round((t.progress || 0) * 100);
  const running = t.status === "running";
  let sub, subCls = "";
  if (running) sub = t.message || stageLabel(t.stage);
  else if (t.status === "failed" && t.error) { sub = t.error; subCls = " error"; }
  else if (t.status === "queued") sub = t.message || "等待处理";
  else if (t.status === "done") sub = `${t.output_path ? "已生成 " + shortDir(t.output_path) : "已完成"}${t.segment_total ? ` · ${t.segment_total} 条` : ""}`;
  else sub = t.message || shortDir(t.dir);
  const retry = t.status === "failed"
    ? `<button type="button" class="btn btn-sm task-row-retry" data-action="task-retry" data-id="${t.id}" title="重新加入队列">${icon("retry", 12)}重试</button>`
    : "";
  return `<div class="list-row task-row" role="button" tabindex="0" data-action="open-task" data-id="${t.id}">
    <div class="row-icon tone-${info.tone}">${icon(t.status === "done" ? "check" : t.status === "failed" ? "alert" : "film", 18)}</div>
    <div class="row-main">
      <div class="row-top">
        <div class="row-title" title="${esc(t.video_path)}">${esc(t.video_name)}</div>
        ${t.status === "queued" && t.priority > 0 ? '<span class="pill pill-purple">置顶</span>' : ""}
        ${statusPill(t.status)}
      </div>
      <div class="row-sub${subCls}">${esc(sub)}</div>
      ${running ? `<div class="task-progress"><div class="bar"><div class="bar-fill" style="width:${p}%"></div></div><span class="task-pct">${p}%</span></div>` : ""}
    </div>
    <div class="row-end">${retry}<span class="row-time">${fmtRelative(t.updated_at)}</span>${icon("chevronRight", 15)}</div>
  </div>`;
}

function coverageHtml(d) {
  const lib = d.library || {};
  const total = lib.total || 0;
  const cov = Math.round((lib.coverage || 0) * 100);
  const width = (n) => (total > 0 ? `${((n || 0) / total * 100).toFixed(2)}%` : "0%");
  const seg = (n, cls) => (total > 0 && n > 0 ? `<span class="cov-seg ${cls}" style="width:${width(n)}"></span>` : "");
  return `
    <div class="coverage-top">
      <div><div class="coverage-value">${cov}<small>%</small></div><div class="coverage-label">中文字幕覆盖率 · 共 ${total} 个视频</div></div>
      <a class="link-btn" href="#/library">媒体库${icon("chevronRight", 13)}</a>
    </div>
    <div class="cov-bar">${seg(lib.has_zh, "cov-has")}${seg(lib.tracked, "cov-tracked")}${seg(lib.missing, "cov-missing")}${seg(lib.ignored, "cov-ignored")}</div>
    <div class="legend">
      <div class="legend-item"><span class="legend-dot cov-has"></span><span>已有字幕</span><b>${lib.has_zh ?? 0}</b></div>
      <div class="legend-item"><span class="legend-dot cov-tracked"></span><span>待生成</span><b>${lib.tracked ?? 0}</b></div>
      <div class="legend-item"><span class="legend-dot cov-missing"></span><span>缺失字幕</span><b>${lib.missing ?? 0}</b></div>
      <div class="legend-item"><span class="legend-dot cov-ignored"></span><span>已忽略</span><b>${lib.ignored ?? 0}</b></div>
    </div>`;
}

function overviewSigOf(d) {
  if (!d) return "";
  return JSON.stringify({
    q: d.queue, lib: d.library, active: d.active, next: d.next, recent: d.recent,
    events: d.events.map((e) => e.id), scan: d.last_scan && d.last_scan.id,
    eng: d.engines, mem: d.system && d.system.memory && [d.system.memory.percent, d.system.memory.used], disk: d.system && d.system.disk && d.system.disk.free, load: d.system && d.system.load,
    busy: state.busy.scan,
  });
}

function viewOverview() {
  const d = state.dashboard;
  if (!d) return loadingBlock("正在加载总览…");
  const q = d.queue, lib = d.library, active = d.active || [], scanInfo = d.last_scan;
  const running = active[0];
  const scanBtn = (cls, label) => `<button class="btn ${cls}" data-action="scan" ${state.busy.scan ? "disabled" : ""}>${state.busy.scan ? '<span class="spinner"></span>正在扫描…' : icon("scan", 15) + label}</button>`;
  let hero;
  if (running) {
    const p = Math.round((running.progress || 0) * 100);
    const extra = active.length > 1 ? ` · 另有 ${active.length - 1} 个任务同时运行` : "";
    hero = `<section class="hero hero-active">
      <div class="hero-main">
        <div class="hero-eyebrow"><span class="pill-dot"></span>正在处理${extra}${q.paused ? " · 队列已暂停" : ""}</div>
        <div class="hero-title" title="${esc(running.video_name)}">${esc(running.video_name)}</div>
        <div class="hero-sub">${esc(running.message || "处理中…")}</div>
        <div class="hero-bar"><div class="hero-bar-fill" style="width:${p}%"></div></div>
        <div class="hero-progress-row">
          <span>${esc(stageLabel(running.stage))}${running.chunk_total ? ` · 音频 ${running.chunks_done}/${running.chunk_total} 段` : ""}${running.segment_total ? ` · 字幕 ${running.segments_translated}/${running.segment_total} 条` : ""}</span>
          <span class="mono">${p}%</span>
        </div>
        ${renderSteps(running.stage, "on-color")}
        <div class="hero-actions">
          <button class="btn btn-outline-white" data-action="task-cancel" data-id="${running.id}">${icon("x", 15)}取消任务</button>
          <button class="btn btn-white" data-action="open-task" data-id="${running.id}">${icon("info", 15)}查看详情</button>
        </div>
      </div>
      ${progressRing(p)}
    </section>`;
  } else if (q.paused) {
    hero = `<section class="hero hero-paused">
      <div class="hero-main">
        <div class="hero-eyebrow">${icon("pause", 13)}队列已暂停</div>
        <div class="hero-title">新任务暂不开始</div>
        <div class="hero-sub">正在运行的任务不受影响；恢复后按优先级继续处理${q.queued ? `，当前有 ${q.queued} 个任务排队中` : ""}。</div>
        <div class="hero-actions">
          <button class="btn btn-solid-white btn-lg" data-action="toggle-queue">${icon("play", 15)}恢复队列</button>
          ${scanBtn("btn-outline-white", "立即扫描")}
        </div>
      </div>
    </section>`;
  } else {
    const next = (d.next || [])[0];
    const idleSub = q.queued ? `有 ${q.queued} 个任务即将开始处理。`
      : scanInfo ? `上次扫描于 ${fmtRelative(scanInfo.finished_at || scanInfo.started_at)}，发现 ${scanInfo.videos_found} 个视频，新入队 ${scanInfo.queued} 个。`
      : "还没有扫描过媒体库。";
    hero = `<section class="hero">
      <div class="hero-idle-icon">${icon("waveform", 28)}</div>
      <div class="hero-main">
        <div class="hero-title">队列空闲</div>
        <div class="hero-sub">${esc(idleSub)}</div>
        <div class="hero-text">自动扫描媒体目录，发现缺少中文字幕的视频后，由本地 Whisper 识别语音，再用本地小模型翻译并写入同名 SRT 字幕。</div>
        <div class="hero-actions">
          ${scanBtn("btn-primary", "立即扫描媒体库")}
          ${next ? `<button class="btn" data-action="open-task" data-id="${next.id}">${icon("clock", 15)}查看排队任务</button>` : ""}
        </div>
      </div>
    </section>`;
  }

  const metrics = `
    <div class="metrics">
      <div class="metric"><div class="metric-icon tone-blue">${icon("film", 19)}</div><div class="metric-body"><div class="metric-value">${lib.total ?? 0}</div><div class="metric-label">媒体文件</div></div></div>
      <div class="metric"><div class="metric-icon tone-green">${icon("check", 19)}</div><div class="metric-body"><div class="metric-value">${q.done_24h ?? 0}</div><div class="metric-label">今日完成 · 累计 ${q.done ?? 0}</div></div></div>
      <div class="metric"><div class="metric-icon tone-orange">${icon("clock", 19)}</div><div class="metric-body"><div class="metric-value">${lib.missing ?? 0}</div><div class="metric-label">缺失字幕</div></div></div>
      <div class="metric"><div class="metric-icon tone-purple">${icon("list", 19)}</div><div class="metric-body"><div class="metric-value">${(q.queued || 0) + (q.running || 0)}</div><div class="metric-label">排队 ${q.queued ?? 0} · 处理中 ${q.running ?? 0}</div></div></div>
    </div>`;

  const recent = d.recent || [];
  const recentCard = `<div class="card">
    <div class="card-head"><div><div class="card-title">${icon("clock", 16)}最近任务</div></div><a class="link-btn" href="#/tasks">全部任务${icon("chevronRight", 13)}</a></div>
    <div class="list list-pad" style="margin-top:6px">${recent.length ? recent.map(taskRowHtml).join("") : emptyBlock("film", "还没有任务记录", "扫描媒体库后，缺失中文字幕的视频会自动排队处理。")}</div>
  </div>`;

  const sys = d.system || {}, mem = sys.memory || {}, disk = sys.disk;
  const memPct = Math.round(mem.percent || 0);
  const sysCard = `<div class="card">
    <div class="card-head"><div class="card-title">${icon("server", 16)}系统资源</div></div>
    <div class="card-body" style="padding-top:14px">
      <div class="kv-row"><div class="kv-head"><span>内存占用</span><b>${fmtBytes(mem.used)} / ${fmtBytes(mem.total)} · ${memPct}%</b></div><div class="bar"><div class="bar-fill ${memPct > 85 ? "orange" : ""}" style="width:${clamp(memPct, 0, 100)}%"></div></div></div>
      ${disk ? `<div class="kv-row"><div class="kv-head"><span>数据盘剩余</span><b>${fmtBytes(disk.free)} / ${fmtBytes(disk.total)} · 已用 ${disk.percent}%</b></div><div class="bar"><div class="bar-fill ${disk.percent > 88 ? "red" : "green"}" style="width:${clamp(disk.percent, 0, 100)}%"></div></div></div>` : ""}
      <div class="kv-row"><div class="kv-head"><span>CPU 负载（1 / 5 / 15 分钟）</span><b class="mono">${(sys.load || [0, 0, 0]).map((n) => Number(n).toFixed(2)).join("  ")}</b></div></div>
    </div>
  </div>`;

  const eng = d.engines || {}, w = eng.whisper || {}, t = eng.translator || {};
  const whisperPill = w.loaded ? plainPill("已加载", "green") : w.present ? plainPill("已下载", "blue") : plainPill("未下载", "orange");
  const trOk = t.ok && (t.backend === "none" || t.model_installed);
  const trPill = t.backend === "none" ? plainPill("未启用", "gray") : !t.ok ? plainPill("未连接", "red") : t.model_installed ? plainPill("已连接", "green") : plainPill("缺少模型", "orange");
  const engCard = `<div class="card">
    <div class="card-head"><div class="card-title">${icon("cpu", 16)}本地引擎</div><a class="link-btn" href="#/engine">配置${icon("chevronRight", 13)}</a></div>
    <div class="card-body" style="padding-top:10px">
      <div class="engine-mini">
        <div class="engine-mini-icon tone-blue">${icon("waveform", 17)}</div>
        <div class="engine-mini-body"><div class="engine-mini-title">Whisper · ${esc(w.model || "—")}</div><div class="engine-mini-sub">faster-whisper · ${esc(w.compute_type || "int8")} · ${w.cpu_threads ?? "—"} 线程 · CPU</div></div>
        ${whisperPill}
      </div>
      <div class="engine-mini">
        <div class="engine-mini-icon tone-purple">${icon("translate", 17)}</div>
        <div class="engine-mini-body"><div class="engine-mini-title">${t.backend === "none" ? "翻译未启用" : `${esc(BACKEND_LABELS[t.backend] || t.backend)} · ${esc(t.model || "—")}`}</div><div class="engine-mini-sub">${esc(t.detail || "—")}</div></div>
        ${trPill}
      </div>
    </div>
  </div>`;

  const events = d.events || [];
  const eventsCard = `<div class="card">
    <div class="card-head"><div class="card-title">${icon("bolt", 16)}最近动态</div></div>
    <div class="card-body" style="padding-top:10px">
      ${events.length ? `<div class="events">${events.map((e) => `<div class="event"><span class="event-dot ${esc(e.level || "info")}"></span><div class="event-body"><div class="event-msg">${esc(e.message)}</div><div class="event-time">${fmtRelative(e.ts)}</div></div></div>`).join("")}</div>` : `<div class="field-hint">暂无动态</div>`}
    </div>
  </div>`;

  const sub = scanInfo
    ? `上次扫描 ${fmtRelative(scanInfo.finished_at || scanInfo.started_at)} · 发现 ${scanInfo.videos_found} 个视频 · 新入队 ${scanInfo.queued} 个${scanInfo.errors ? " · 有目录异常" : ""}`
    : "还没有扫描过媒体库";

  return `
    <div class="page-head"><div><h1 class="page-title">总览</h1><p class="page-sub">${esc(sub)}</p></div></div>
    <div class="stack">
      <div class="grid grid-overview">
        ${hero}
        <section class="card coverage-card">${coverageHtml(d)}</section>
      </div>
      ${metrics}
      <div class="grid grid-main-side">
        ${recentCard}
        <div class="stack">${sysCard}${engCard}${eventsCard}</div>
      </div>
    </div>`;
}

// ------------------------------------------------------------------ tasks
function taskListBoxHtml() {
  const t = state.tasks;
  if (t.loading && !t.sig) return `<div class="list-pad">${[1, 2, 3].map(() => `<div class="list-row"><div class="skeleton" style="width:34px;height:34px;border-radius:9px"></div><div class="grow"><div class="skeleton" style="height:13px;width:46%"></div><div class="skeleton" style="height:11px;width:70%;margin-top:8px"></div></div></div>`).join("")}</div>`;
  if (!t.items.length) {
    const isFiltered = t.status !== "all" || t.q;
    return emptyBlock(isFiltered ? "search" : "list", isFiltered ? "没有符合条件的任务" : "队列是空的", isFiltered ? "试试更换筛选条件或清空搜索关键词。" : "扫描媒体库后，缺失中文字幕的视频会自动出现在这里。", isFiltered ? `<button class="btn" data-action="task-reset-filter">清除筛选</button>` : `<button class="btn btn-primary" data-action="scan" ${state.busy.scan ? "disabled" : ""}>${icon("scan", 15)}立即扫描</button>`);
  }
  const more = t.items.length < t.total ? `<div class="list-more"><button class="btn btn-sm" data-action="load-more-tasks">加载更多（还有 ${t.total - t.items.length} 个）</button></div>` : "";
  return `<div class="list list-pad">${t.items.map(taskRowHtml).join("")}</div>${more}`;
}

function patchTaskListLive() {
  const box = $id("task-list-box");
  if (!box || !state.tasks.items.length) return;
  const byId = new Map(state.tasks.items.map((item) => [item.id, item]));
  for (const row of box.querySelectorAll(".task-row[data-id]")) {
    const t = byId.get(Number(row.dataset.id));
    if (!t) continue;
    if (t.status === "running") {
      const sub = row.querySelector(".row-sub");
      if (sub) sub.textContent = t.message || stageLabel(t.stage);
      const p = Math.round((t.progress || 0) * 100);
      const fill = row.querySelector(".bar-fill");
      if (fill) fill.style.width = `${p}%`;
      const pct = row.querySelector(".task-pct");
      if (pct) pct.textContent = `${p}%`;
    }
    const time = row.querySelector(".row-time");
    if (time) time.textContent = fmtRelative(t.updated_at);
  }
}

function viewTasks() {
  const t = state.tasks;
  const counts = t.counts || (state.dashboard && state.dashboard.queue) || {};
  const filters = [
    ["all", "全部"], ["running", "处理中"], ["queued", "排队中"], ["done", "已完成"], ["failed", "失败"], ["canceled", "已取消"],
  ];
  const q = state.dashboard && state.dashboard.queue;
  const paused = !!(q && q.paused);
  const seg = filters.map(([v, label]) => `<button class="seg-item ${t.status === v ? "active" : ""}" data-action="task-filter" data-status="${v}">${label}<span class="seg-count">${counts[v] ?? 0}</span></button>`).join("");
  const total = counts.all ?? t.total;
  const failedCount = counts.failed || 0;
  const showRetryFailed = t.status === "failed" && failedCount > 0;
  const actions = `
    ${showRetryFailed ? `<button class="btn" data-action="retry-failed">${icon("retry", 15)}批量重试 (${failedCount})</button>` : ""}
    <button class="btn ${paused ? "btn-primary" : ""}" data-action="toggle-queue" ${q ? "" : "disabled"}>${icon(paused ? "play" : "pause", 15)}${paused ? "恢复队列" : "暂停队列"}</button>
    ${(counts.done || 0) > 0 ? `<button class="btn btn-ghost" data-action="clear-tasks" data-status="done">${icon("trash", 15)}清理已完成</button>` : ""}`;
  return `
    <div class="page-head">
      <div><h1 class="page-title">任务队列</h1><p class="page-sub">共 ${total} 个任务 · 并发上限 ${q ? q.limit : 1}${paused ? " · 已暂停" : ""}</p></div>
      <div class="page-actions">${actions}</div>
    </div>
    <div class="toolbar">
      <div class="segmented" role="tablist" aria-label="任务状态筛选">${seg}</div>
      <div class="toolbar-right">
        <label class="search-box">${icon("search", 15)}<input type="search" data-search="tasks" placeholder="搜索文件名或路径" value="${esc(t.q)}" aria-label="搜索任务" autocomplete="off"></label>
      </div>
    </div>
    <section class="card" id="task-list-card"><div id="task-list-box">${taskListBoxHtml()}</div></section>`;
}

// ------------------------------------------------------------------ library
function mediaRowHtml(m) {
  const taskStatus = m.task_status;
  const p = Math.round((m.task_progress || 0) * 100);
  let tone, pill, sub, actions = "";
  const fileName = (pth) => String(pth || "").split(/[\\/]/).pop();
  if (m.status === "has_zh") {
    tone = "green";
    const embedded = m.subtitle_kind === "embedded";
    const hard = m.subtitle_kind === "hard";
    pill = plainPill(m.subtitle_kind === "generated" ? "已生成" : embedded ? "内嵌字幕" : hard ? "画面字幕" : "已有字幕", "green");
    if (embedded) sub = `内嵌中文字幕 · ${shortDir(m.dir)}`;
    else if (hard) sub = `画面硬字幕（OCR 识别） · ${shortDir(m.dir)}`;
    else sub = m.subtitle_path
      ? `${m.subtitle_kind === "generated" ? "已生成" : "字幕"}：${fileName(m.subtitle_path)} · ${shortDir(m.dir)}`
      : shortDir(m.dir);
  } else if (m.status === "tracked") {
    tone = "blue";
    pill = taskStatus === "running" ? '<span class="pill pill-blue pulse"><span class="pill-dot"></span>处理中</span>' : plainPill("排队中", "blue");
    sub = taskStatus === "running" ? `正在处理 · ${p}%` : "等待处理";
    if (m.task_ref) actions += `<button class="btn btn-sm btn-tinted" data-action="open-task" data-id="${m.task_ref}">查看任务</button>`;
  } else if (m.status === "ignored") {
    tone = "gray";
    pill = plainPill("已忽略", "gray");
    sub = `已忽略 · ${shortDir(m.dir)}`;
    actions += `<button class="btn btn-sm btn-tinted" data-action="media-enqueue" data-id="${m.id}">加入队列</button>`;
  } else {
    tone = "orange";
    pill = plainPill("缺失字幕", "orange");
    const failed = taskStatus === "failed", canceled = taskStatus === "canceled";
    sub = failed ? `上次失败：${m.task_error || "未知错误"}` : canceled ? "上次处理已取消，可重新加入队列" : `缺少中文字幕 · ${shortDir(m.dir)}`;
    actions += `<button class="btn btn-sm btn-primary" data-action="media-enqueue" data-id="${m.id}">${failed ? "重试" : "加入队列"}</button>`;
    actions += `<button class="btn btn-sm btn-ghost" data-action="media-ignore" data-id="${m.id}">忽略</button>`;
  }
  return `<div class="list-row media-row">
    <div class="row-icon tone-${tone}">${icon("film", 18)}</div>
    <div class="row-body">
      <div class="row-title" title="${esc(m.path)}">${esc(m.name)}</div>
      <div class="row-sub ${m.status === "missing" && m.task_status === "failed" ? "error" : ""}" title="${esc(m.path)}">${esc(sub)}</div>
    </div>
    <div class="row-end">${pill}</div>
    ${actions ? `<div class="row-actions">${actions}</div>` : ""}
  </div>`;
}

function mediaListBoxHtml() {
  const m = state.media;
  if (m.loading && !m.sig) {
    return `<div class="list-pad">${[1, 2, 3].map(() => `<div class="list-row"><div class="skeleton" style="width:34px;height:34px;border-radius:9px"></div><div class="grow"><div class="skeleton" style="height:13px;width:42%"></div><div class="skeleton" style="height:11px;width:68%;margin-top:8px"></div></div></div>`).join("")}</div>`;
  }
  if (!m.items.length) {
    const map = {
      all: ["film", "媒体库还没有扫描记录", "点击右上角「立即扫描」开始扫描已配置的媒体目录。"],
      missing: ["check", "没有缺失字幕的视频", "当前筛选下的视频都已有中文字幕，或已加入队列处理。"],
      tracked: ["list", "没有待生成的媒体", "缺失字幕的视频入队后会显示在这里。"],
      ignored: ["x", "没有已忽略的视频", "忽略后的视频不会再被自动处理，可在这里重新加入队列。"],
      has_zh: ["check", "还没有中文字幕", "已有字幕或已生成字幕的视频会显示在这里。"],
    };
    const [ic, title, sub] = map[m.status] || map.all;
    const extra = m.q ? `<button class="btn" data-action="media-reset-filter">清除搜索</button>` : "";
    return emptyBlock(ic, title, m.q ? "换个关键词试试。" : sub, extra);
  }
  const more = m.items.length < m.total ? `<div class="list-more"><button class="btn btn-sm" data-action="load-more-media">加载更多（还有 ${m.total - m.items.length} 个）</button></div>` : "";
  return `<div class="list list-pad">${m.items.map(mediaRowHtml).join("")}</div>${more}`;
}

function scanRowHtml(s) {
  const labels = { manual: "手动", startup: "启动时", schedule: "定时" };
  const statusMap = { done: ["成功", "green"], done_with_errors: ["有异常", "orange"], failed: ["失败", "red"], running: ["进行中", "blue"] };
  const [label, color] = statusMap[s.status] || [s.status, "gray"];
  return `<div class="row" style="justify-content:space-between;padding:7px 0;gap:10px">
    <div class="grow"><div class="row-title" style="font-size:12.5px">${esc(labels[s.trigger] || s.trigger)}扫描 · 发现 ${s.videos_found} · 入队 ${s.queued}</div><div class="field-hint">${fmtDateTime(s.started_at)}${s.finished_at ? ` · 用时 ${fmtDuration(s.finished_at - s.started_at)}` : ""}</div></div>
    ${plainPill(label, color)}
  </div>`;
}

function viewLibrary() {
  const lib = (state.dashboard && state.dashboard.library) || state.media.counts || {};
  const m = state.media;
  const counts = m.counts || { all: 0, missing: 0, tracked: 0, has_zh: 0, ignored: 0 };
  const last = state.dashboard && state.dashboard.last_scan;
  const scans = state.scans || [];
  const total = counts.all ?? lib.total ?? 0;
  const cov = Math.round((lib.coverage || 0) * 100);
  const barTotal = (lib.total || total) || 1;
  const seg = (n, cls) => (n > 0 ? `<span class="cov-seg ${cls}" style="width:${(n / barTotal * 100).toFixed(2)}%"></span>` : "");
  const scanMeta = { manual: "手动扫描", startup: "启动时自动扫描", schedule: "定时扫描" };
  const scanStatus = last ? ({ done: ["扫描成功", "green"], done_with_errors: ["完成但有异常", "orange"], failed: ["扫描失败", "red"], running: ["扫描中", "blue"] }[last.status] || [last.status, "gray"]) : null;

  const summaryCard = `<div class="card card-pad">
    <div class="row-between"><div class="card-title">${icon("film", 16)}媒体库概况</div><a class="link-btn" href="#/settings">管理目录${icon("chevronRight", 13)}</a></div>
    <div class="row" style="align-items:baseline;gap:8px;margin-top:12px"><span class="coverage-value" style="font-size:30px">${cov}<small>%</small></span><span class="field-hint">中文字幕覆盖率</span></div>
    <div class="cov-bar">${seg(lib.has_zh, "cov-has")}${seg(lib.tracked, "cov-tracked")}${seg(lib.missing, "cov-missing")}${seg(lib.ignored, "cov-ignored")}</div>
    <div class="lib-summary">
      <div class="lib-stat"><b>${counts.has_zh ?? 0}</b><span>已有中文字幕</span></div>
      <div class="lib-stat"><b>${counts.tracked ?? 0}</b><span>待生成 / 处理中</span></div>
      <div class="lib-stat"><b>${counts.missing ?? 0}</b><span>缺失字幕</span></div>
      <div class="lib-stat"><b>${counts.ignored ?? 0}</b><span>已忽略</span></div>
    </div>
  </div>`;

  const lastCard = `<div class="card card-pad">
    <div class="row-between"><div class="card-title">${icon("clock", 16)}扫描记录</div>${scanStatus ? plainPill(scanStatus[0], scanStatus[1]) : ""}</div>
    ${last ? `
      <div style="margin-top:12px"><div class="row-title" style="font-size:14px">${esc(scanMeta[last.trigger] || last.trigger)} · ${fmtRelative(last.finished_at || last.started_at)}</div>
      <div class="scan-meta"><span>发现 ${last.videos_found} 个视频</span><span>新增 ${last.new_count}</span><span>变化 ${last.changed_count}</span><span>已有字幕 ${last.has_subtitle}</span><span>入队 ${last.queued}</span><span>移除 ${last.removed}</span>${last.finished_at ? `<span>用时 ${fmtDuration(last.finished_at - last.started_at)}</span>` : ""}</div>
      ${last.error ? `<div class="scan-errors">${last.error.split("; ").filter(Boolean).map((x) => `<span>${icon("alert", 13)} ${esc(x)}</span>`).join("")}</div>` : ""}</div>
      ${scans.length > 1 ? `<div style="margin-top:12px;border-top:1px solid var(--separator);padding-top:8px">${scans.slice(1, 4).map(scanRowHtml).join("")}</div>` : ""}
    ` : emptyBlock("scan", "还没有扫描记录", "配置好媒体目录后执行一次扫描，这里会显示结果。")}
  </div>`;

  const filters = [["all", "全部"], ["missing", "缺失字幕"], ["tracked", "待生成"], ["ignored", "已忽略"], ["has_zh", "已有字幕"]];
  const segHtml = filters.map(([v, label]) => `<button class="seg-item ${m.status === v ? "active" : ""}" data-action="media-filter" data-status="${v}">${label}<span class="seg-count">${counts[v] ?? 0}</span></button>`).join("");

  return `
    <div class="page-head">
      <div><h1 class="page-title">媒体库</h1><p class="page-sub">共 ${total} 个视频 · 扫描结果与字幕覆盖情况</p></div>
      <div class="page-actions">
        <button class="btn btn-primary" data-action="scan" ${state.busy.scan ? "disabled" : ""}>${state.busy.scan ? '<span class="spinner"></span>正在扫描…' : icon("scan", 15) + "立即扫描"}</button>
      </div>
    </div>
    <div class="stack">
      <div class="grid grid-2">${summaryCard}${lastCard}</div>
      <section class="card" style="padding-top:10px">
        <div class="toolbar" style="padding:0 14px;margin-bottom:6px">
          <div class="segmented" role="tablist" aria-label="媒体状态筛选">${segHtml}</div>
          <div class="toolbar-right">
            <label class="search-box">${icon("search", 15)}<input type="search" data-search="media" placeholder="搜索文件名或路径" value="${esc(m.q)}" aria-label="搜索媒体" autocomplete="off"></label>
          </div>
        </div>
        <div id="media-list-box">${mediaListBoxHtml()}</div>
      </section>
    </div>`;
}

// ------------------------------------------------------------------ form helpers
function locked(key) { return (state.settingsPayload && state.settingsPayload.env_locked || []).includes(key); }
function dis(key) { return locked(key) ? "disabled" : ""; }
function fmt(key) { return state.form ? state.form[key] : undefined; }

function switchControl(key, extra = "") {
  const on = !!fmt(key);
  return `<button type="button" class="switch ${on ? "on" : ""}" role="switch" aria-checked="${on}" data-action="set" data-key="${key}" data-value="${on ? "false" : "true"}" ${locked(key) ? "disabled" : ""} ${extra}><span class="switch-knob"></span></button>`;
}

function segControl(items, current, action, key = "") {
  return `<div class="segmented" role="tablist">${items.map(([value, label]) => `<button type="button" class="seg-item ${String(current) === String(value) ? "active" : ""}" data-action="${action}" data-key="${key}" data-value="${esc(value)}">${esc(label)}</button>`).join("")}</div>`;
}

function stepper(key, min, max, step = 1, width = 0) {
  const val = Number(fmt(key) ?? 0);
  return `<div class="stepper">
    <button type="button" class="stepper-btn" data-action="bump" data-key="${key}" data-delta="-1" aria-label="减少" ${val <= min || locked(key) ? "disabled" : ""}>${icon("minus", 14)}</button>
    <span class="stepper-val"${width ? ` style="min-width:${width}px"` : ""}>${val}</span>
    <button type="button" class="stepper-btn" data-action="bump" data-key="${key}" data-delta="1" aria-label="增加" ${val >= max || locked(key) ? "disabled" : ""}>${icon("plus", 14)}</button>
  </div>`;
}

function settingRow(title, desc, control, extraCls = "") {
  return `<div class="setting-row ${extraCls}"><div class="setting-info"><div class="setting-title">${title}</div><div class="setting-desc">${desc}</div></div><div class="setting-control">${control}</div></div>`;
}

function editableKeys() {
  const payload = state.settingsPayload;
  if (!payload) return [];
  const lockedSet = new Set(payload.env_locked || []);
  return Object.keys(payload.settings).filter((k) => !lockedSet.has(k));
}

function isDirty() {
  if (!state.form || !state.settingsPayload) return false;
  const base = state.settingsPayload.settings;
  return editableKeys().some((k) => JSON.stringify(state.form[k]) !== JSON.stringify(base[k]));
}

function saveBarHtml() {
  const dirty = isDirty(), saving = !!state.busy.save;
  return `<div class="save-bar">
    <div class="save-bar-text ${dirty ? "dirty" : ""}">${dirty ? '<span class="dirty-dot"></span>有未保存的更改' : `${icon("check", 14)}所有更改已保存`}</div>
    <div class="save-bar-actions">
      <button class="btn btn-ghost" data-action="reset-form" ${dirty && !saving ? "" : "disabled"}>还原</button>
      <button class="btn btn-primary" data-action="save-settings" ${dirty && !saving ? "" : "disabled"}>${saving ? '<span class="spinner"></span>正在保存…' : "保存更改"}</button>
    </div>
  </div>`;
}

function updateSaveBar() {
  const bar = document.querySelector(".save-bar");
  if (!bar) return;
  const dirty = isDirty(), saving = !!state.busy.save;
  const text = bar.querySelector(".save-bar-text");
  if (text) {
    const clean = dirty ? "dirty" : "clean";
    if (text.dataset.state !== clean) {
      text.dataset.state = clean;
      text.className = `save-bar-text${dirty ? " dirty" : ""}`;
      text.innerHTML = dirty ? '<span class="dirty-dot"></span>有未保存的更改' : `${icon("check", 14)}所有更改已保存`;
    }
  }
  const reset = bar.querySelector('[data-action="reset-form"]');
  if (reset) reset.disabled = !(dirty && !saving);
  const save = bar.querySelector('[data-action="save-settings"]');
  if (save) {
    save.disabled = !(dirty && !saving);
    const mode = saving ? "saving" : "idle";
    if (save.dataset.mode !== mode) {
      save.dataset.mode = mode;
      save.innerHTML = saving ? '<span class="spinner"></span>正在保存…' : "保存更改";
    }
  }
}

function syncForm(reset = false) {
  if (!state.settingsPayload) return;
  if (reset || !state.form) state.form = deepCloneSettings(state.settingsPayload.settings);
}

// ------------------------------------------------------------------ engine view
function enginesSignature() {
  // 仅用于调试展示
  return state.enginesAt;
}

function whisperStatusPill(w) {
  if (!w) return plainPill("检测中", "gray");
  if (w.loaded) return plainPill("已加载", "green");
  if (w.present) return plainPill("模型已下载", "blue");
  return plainPill("模型未下载", "orange");
}

function translatorStatusPill(t) {
  if (!t) return plainPill("检测中", "gray");
  if (t.backend === "none") return plainPill("未启用", "gray");
  if (!t.ok) return plainPill("未连接", "red");
  if (!t.model_installed) return plainPill("缺少模型", "orange");
  return plainPill("已连接", "green");
}

// ------------------------------------------------------------------ translator model detection
function translatorModelsKey() {
  if (!state.form) return "";
  const backend = state.form.translator_backend;
  const url = String(state.form.translator_base_url || "").trim().replace(/\/+$/, "");
  return backend === "none" ? "" : `${backend}|${url}`;
}

function modelDetectBoxHtml() {
  const f = state.form;
  if (!f || f.translator_backend === "none") return "";
  const retry = `<button type="button" class="btn btn-sm btn-ghost" data-action="detect-models">${icon("refresh", 13)}检测模型</button>`;
  const url = String(f.translator_base_url || "").trim().replace(/\/+$/, "");
  if (!/^https?:\/\//i.test(url)) {
    return `<div class="model-detect"><span class="field-hint">填入以 http:// 或 https:// 开头的服务地址后自动检测本地模型。</span></div>`;
  }
  const d = state.translatorModels;
  const key = translatorModelsKey();
  if (d.key !== key) {
    return `<div class="model-detect">${icon("info", 14)}<span class="grow">填入地址后会自动检测本地模型，也可以手动检测。</span>${retry}</div>`;
  }
  if (d.loading) {
    return `<div class="model-detect loading"><span class="spinner"></span><span>正在检测本地模型…</span></div>`;
  }
  if (d.error) {
    return `<div class="model-detect err">${icon("alert", 14)}<span class="grow">${esc(d.error)}</span>${retry}</div>`;
  }
  if (!d.models.length) {
    return `<div class="model-detect">${icon("info", 14)}<span class="grow">${esc(d.detail || "已连接，但未发现可用模型")}</span>${retry}</div>`;
  }
  const cur = f.translator_model || "";
  const opts = d.models.map((m) => {
    const selected = m === cur || (!d.models.includes(cur) && cur && m === `${cur}:latest`);
    return `<option value="${esc(m)}" ${selected ? "selected" : ""}>${esc(m)}</option>`;
  }).join("");
  return `<div class="model-detect ok">
    <div class="model-detect-head"><span>${icon("check", 13)}检测到 ${d.models.length} 个本地模型</span>${retry}</div>
    <select class="field-input model-select" data-action="pick-model" aria-label="选择本地模型">
      <option value="">选择模型并填入…</option>${opts}
    </select>
  </div>`;
}

function updateModelDetectBox() {
  const box = $id("model-detect-box");
  if (box) {
    const html = modelDetectBoxHtml();
    if (box.innerHTML !== html) box.innerHTML = html;
  }
  const list = $id("engine-models");
  const models = state.translatorModels.models || [];
  if (list && models.length) {
    list.innerHTML = models.map((m) => `<option value="${esc(m)}"></option>`).join("");
  }
}

function resetTranslatorModels() {
  state.translatorModels = {
    key: "", loading: false, models: [], detail: "", error: "",
    seq: (state.translatorModels.seq || 0) + 1,
  };
}

async function detectTranslatorModels(manual = false) {
  if (!state.form) return;
  const backend = state.form.translator_backend;
  const url = String(state.form.translator_base_url || "").trim().replace(/\/+$/, "");
  if (backend === "none") return;
  if (!/^https?:\/\//i.test(url)) {
    if (manual) toast("请先填写以 http:// 或 https:// 开头的服务地址", "info");
    return;
  }
  const key = `${backend}|${url}`;
  const cur = state.translatorModels;
  if (!manual) {
    if (cur.key === key && (cur.loading || cur.models.length || cur.detail || cur.error)) return;
    if (cur.key === key && cur.loading) return;
  }
  const seq = (cur.seq || 0) + 1;
  state.translatorModels = { key, loading: true, models: [], detail: "", error: "", seq };
  updateModelDetectBox();
  try {
    const res = await api("/api/engines/translator/models", {
      method: "POST", body: { backend, base_url: url },
    });
    if (state.translatorModels.seq !== seq) return;
    state.translatorModels = {
      key, loading: false, models: res.models || [], detail: res.detail || "",
      error: res.ok ? "" : (res.detail || "检测失败"), seq,
    };
  } catch (err) {
    if (state.translatorModels.seq !== seq) return;
    state.translatorModels = {
      key, loading: false, models: [], detail: "", error: err.message || "检测失败", seq,
    };
  }
  updateModelDetectBox();
  if (manual && state.translatorModels.error) toast(state.translatorModels.error, "error");
}

const debouncedDetectModels = debounce(() => { detectTranslatorModels(false); }, 650);

function whisperRepoId(model) {
  const m = String(model || "").trim();
  if (!m || m.startsWith("/") || m.startsWith(".") || /^[A-Za-z]:[\\/]/.test(m) || m.includes("\\")) return "";
  if (m.includes("/")) return /^[\w.-]+\/[\w.-]+$/.test(m) ? m : "";
  return `Systran/faster-whisper-${m}`;
}

function whisperDownloadLinks(model, modelDir) {
  if (String(model || "").toLowerCase() === "sensevoice") {
    const repo = "csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17";
    const base = `${modelDir.replace(/\/+$/, "")}/sensevoice`;
    return `<span class="download-links">手动下载：<a href="https://hf-mirror.com/${repo}" target="_blank" rel="noopener noreferrer">hf-mirror.com/${repo}</a> · <a href="https://huggingface.co/${repo}" target="_blank" rel="noopener noreferrer">huggingface.co/${repo}</a><br>把仓库里的 <code>model.int8.onnx</code> 与 <code>tokens.txt</code> 放到 <code>${esc(base)}</code>，刷新页面即可识别并加载。</span>`;
  }
  const repo = whisperRepoId(model);
  if (!repo) return "";
  const safe = esc(repo);
  const base = `${modelDir.replace(/\/+$/, "")}/faster-whisper-${esc(model)}`;
  const hint = String(model).includes("/") ? "" : `<br>下载后把仓库内全部文件放到 <code>${base}</code>，刷新页面即可识别并加载。`;
  return `<span class="download-links">手动下载：<a href="https://hf-mirror.com/${safe}" target="_blank" rel="noopener noreferrer">hf-mirror.com/${safe}</a> · <a href="https://huggingface.co/${safe}" target="_blank" rel="noopener noreferrer">huggingface.co/${safe}</a>${hint}</span>`;
}

function viewEngine() {
  syncForm();
  const f = state.form;
  if (!f) return loadingBlock("正在加载设置…");
  const eng = state.engines;
  const w = eng && eng.whisper;
  const t = eng && eng.translator;
  const res = state.settingsPayload.resolved || {};
  const options = state.settingsPayload.options || {};
  const modelDir = ((w && w.model_dir) || res.whisper_model_dir || "").replace(/\\/g, "/").replace(/\/+$/, "");
  const preparing = !!state.busy.prepare;

  // ---- Whisper 状态说明
  let whisperNote = "";
  let whisperAction = "";
  const prepareErr = state.prepareResult && !state.prepareResult.ok ? `<div class="error-box" style="margin-top:10px">${icon("alert", 16)}<span>${esc(state.prepareResult.error || "模型准备失败")}</span></div>` : "";
  if (w) {
    if (w.loaded) {
      whisperNote = `<div class="engine-note ok">${icon("check", 16)}<div><b>模型 ${esc(w.model)} 已加载到内存。</b> 空闲时可以卸载以释放内存，下次任务开始时会重新加载。<br><span class="field-hint">模型目录：<code>${esc(modelDir)}</code></span></div></div>`;
      whisperAction = `<button class="btn btn-sm" data-action="unload-whisper">${icon("eject", 14)}卸载释放内存</button>`;
    } else if (w.present) {
      whisperNote = `<div class="engine-note">${icon("info", 16)}<div><b>模型 ${esc(w.model)} 已下载，尚未加载到内存。</b> 开始处理任务时会自动加载。<br><span class="field-hint">模型目录：<code>${esc(modelDir)}</code></span></div></div>`;
      whisperAction = `<button class="btn btn-sm btn-tinted" data-action="prepare-whisper" ${preparing ? "disabled" : ""}>${preparing ? '<span class="spinner"></span>正在加载…' : icon("bolt", 14) + "立即加载"}</button>`;
    } else {
      const isSense = String(w.model || "").toLowerCase() === "sensevoice";
      const noteDesc = isSense
        ? `首次准备会从 hf-mirror / Hugging Face 下载 SenseVoice ONNX 模型${w.approx_download_mb ? `（约 ${w.approx_download_mb} MB）` : ""}到 <code>${esc(modelDir)}/sensevoice</code>，之后即可完全离线运行。`
        : `首次加载会从 Hugging Face 下载 CTranslate2 量化模型${w.approx_download_mb ? `（约 ${w.approx_download_mb} MB）` : ""}到 <code>${esc(modelDir)}</code>，之后即可完全离线运行。`;
      whisperNote = `<div class="engine-note warn">${icon("alert", 16)}<div><b>模型 ${esc(w.model)} 尚未下载。</b> ${noteDesc}${w.local_only ? " 当前已开启「仅使用本地模型」，请先手动放置模型文件或暂时关闭该选项。" : ""}${w.detail ? `<br><span class="field-hint">${esc(w.detail)}</span>` : ""}${whisperDownloadLinks(w.model, modelDir)}</div></div>`;
      whisperAction = `<button class="btn btn-sm btn-primary" data-action="prepare-whisper" ${preparing ? "disabled" : ""}>${preparing ? '<span class="spinner"></span>正在下载并加载…' : icon("download", 14) + "下载并加载模型"}</button>`;
    }
  }
  const choices = WHISPER_CHOICES.map((c) => `
    <button type="button" class="choice ${f.whisper_model === c.value ? "active" : ""} ${locked("whisper_model") ? "disabled" : ""}" data-action="set" data-key="whisper_model" data-value="${c.value}">
      <span class="choice-title">${c.name}${c.rec ? '<span class="badge-rec">推荐</span>' : ""}</span>
      <span class="choice-sub">${c.desc}</span>
      <span class="choice-check">${icon("check", 12)}</span>
    </button>`).join("");
  const computeTypes = [["int8", "int8 · 最省内存（推荐）"], ["int8_float32", "int8_float32 · 折中"], ["float32", "float32 · 最准、最占内存"]];
  const chunkOptions = options.chunk_options || [{ value: 300, label: "5 分钟" }, { value: 600, label: "10 分钟" }, { value: 900, label: "15 分钟" }, { value: 1800, label: "30 分钟" }];
  const langOptions = options.languages || Object.keys(LANG_LABELS).map((k) => ({ value: k, label: LANG_LABELS[k] }));

  const whisperCard = `<section class="card form-card">
    <div class="engine-head">
      <div class="engine-icon tone-blue">${icon("waveform", 24)}</div>
      <div class="engine-title-wrap"><div class="engine-title">语音识别</div><div class="engine-sub">faster-whisper · SenseVoice · int8 量化 · 纯 CPU 推理</div></div>
      <div class="row">${whisperStatusPill(w)}</div>
    </div>
    ${w ? whisperNote : ""}
    ${prepareErr}
    <div class="form-block">
      <div class="row-between" style="margin-bottom:8px"><div class="field-label">模型规模 ${locked("whisper_model") ? `<span class="locked-tag">${icon("info", 12)}由环境变量锁定</span>` : ""}</div>${whisperAction}</div>
      <div class="choice-grid">${choices}</div>
      <div class="field-hint" style="margin-top:8px">普通话/英语等通用场景选 Small；<b>粤语/粤语普通话混合对白请选 SenseVoice，识别语言选「粤语」（或「自动检测」）</b>，会自动整理并翻译成规范书面中文（需配置翻译引擎）。内存紧张的 NAS 可先用 Base 或 Tiny。</div>
      <div class="form-grid" style="margin-top:16px">
        <div class="field"><label class="field-label" for="sel-compute">计算精度</label><select id="sel-compute" class="field-input" data-setting="whisper_compute_type" ${dis("whisper_compute_type")}>${computeTypes.map(([v, l]) => `<option value="${v}" ${f.whisper_compute_type === v ? "selected" : ""}>${l}</option>`).join("")}</select></div>
        <div class="field"><div class="field-label">CPU 线程数 ${locked("whisper_cpu_threads") ? '<span class="locked-tag">已锁定</span>' : ""}</div><div class="row-between"><span class="field-hint">建议不超过物理核心数的一半</span>${stepper("whisper_cpu_threads", 1, 32)}</div></div>
        <div class="field"><label class="field-label" for="sel-lang">识别语言</label><select id="sel-lang" class="field-input" data-setting="whisper_language" ${dis("whisper_language")}>${langOptions.map((o) => `<option value="${esc(o.value)}" ${f.whisper_language === o.value ? "selected" : ""}>${esc(o.label)}</option>`).join("")}</select></div>
        <div class="field"><label class="field-label" for="sel-chunk">音频分段时长</label><select id="sel-chunk" class="field-input" data-setting="chunk_seconds" data-numeric="1" ${dis("chunk_seconds")}>${chunkOptions.map((o) => `<option value="${Number(o.value)}" ${Number(f.chunk_seconds) === Number(o.value) ? "selected" : ""}>${esc(o.label)}</option>`).join("")}</select><div class="field-hint">按段识别并保存检查点，断点续传与低内存的关键。</div></div>
        <div class="field"><div class="field-label">束搜索 Beam Size ${locked("whisper_beam_size") ? '<span class="locked-tag">已锁定</span>' : ""}</div><div class="row-between"><span class="field-hint">1 最快；2–5 略准但更慢</span>${stepper("whisper_beam_size", 1, 5)}</div></div>
      </div>
      <div style="margin-top:16px;border-top:1px solid var(--separator)">
        ${settingRow("VAD 静音过滤", "跳过静音片段，减少无声处的误识别并缩短处理时间。", switchControl("whisper_vad"))}
        ${settingRow("仅使用本地模型", "完全离线运行，不访问模型仓库；需要提前把模型放到模型目录。", switchControl("whisper_local_only"))}
      </div>
      <div class="field" style="margin-top:14px">
        <label class="field-label" for="ta-prompt">初始提示词 <span class="optional">可选</span></label>
        <textarea id="ta-prompt" class="field-input" data-setting="whisper_initial_prompt" placeholder="例：以下是普通话影视对话，请使用简体中文和标点。" ${dis("whisper_initial_prompt")}>${esc(f.whisper_initial_prompt || "")}</textarea>
        <div class="field-hint">填写人名、专有名词或节目背景，可以提升识别准确度；内容语言与目标语言一致时效果最明显。</div>
      </div>
    </div>
  </section>`;

  // ---- 翻译
  const backend = f.translator_backend;
  const backends = (options.backends || [["ollama", "Ollama"], ["llamacpp", "llama.cpp"], ["none", "不翻译"]]).map((o) => Array.isArray(o) ? o : [o.value, o.label]);
  let trNote = "";
  if (t) {
    if (backend === "none") {
      trNote = `<div class="engine-note">${icon("info", 16)}<div>当前保存的设置为「不翻译」，生成的 SRT 只包含语音识别出的原文，不调用任何翻译服务。</div></div>`;
    } else if (!t.ok) {
      trNote = `<div class="engine-note warn">${icon("alert", 16)}<div><b>无法连接 ${esc(BACKEND_LABELS[t.backend] || t.backend)}。</b> ${esc(t.detail || "")}<br>请先在 NAS 上启动 Ollama 或 llama.cpp，并填写容器内可访问的地址（例如 <code>http://host.docker.internal:11434</code>）。</div></div>`;
    } else if (!t.model_installed) {
      trNote = `<div class="engine-note warn">${icon("alert", 16)}<div><b>服务已连接，但还没有可用模型。</b> ${esc(t.detail || "")}</div></div>`;
    } else {
      trNote = `<div class="engine-note ok">${icon("check", 16)}<div><b>${esc(t.detail || "已连接")}</b>${t.latency_ms != null ? ` · ${t.latency_ms} ms` : ""}</div></div>`;
    }
  }
  const backendLabel = BACKEND_LABELS[backend] || backend;
  const urlPlaceholder = "http://host.docker.internal:11434";
  const modelPlaceholder = backend === "llamacpp" ? "例如 qwen2.5-1.5b-instruct-q4_k_m.gguf" : "qwen2.5:1.5b-instruct";

  const ctxOptions = [2048, 4096, 8192, 16384, 32768];
  if (!ctxOptions.includes(Number(f.translator_num_ctx))) ctxOptions.push(Number(f.translator_num_ctx));
  ctxOptions.sort((a, b) => a - b);
  const temp = Number(f.translator_temperature);

  const trFields = backend === "none" ? "" : `
    <div class="form-grid" style="margin-top:16px">
      <div class="field"><label class="field-label" for="in-url">服务地址</label><input id="in-url" class="field-input" type="url" inputmode="url" spellcheck="false" data-setting="translator_base_url" value="${esc(f.translator_base_url)}" placeholder="${urlPlaceholder}" ${dis("translator_base_url")}><div class="field-hint">${backend === "llamacpp" ? "llama.cpp server 地址，例如 http://host.docker.internal:8080" : "Ollama 地址，容器内可用 http://host.docker.internal:11434 或 compose 服务名"}</div></div>
      <div class="field"><label class="field-label" for="in-model">模型名称</label><input id="in-model" class="field-input" list="engine-models" spellcheck="false" data-setting="translator_model" value="${esc(f.translator_model)}" placeholder="${modelPlaceholder}" ${dis("translator_model")}><datalist id="engine-models">${(t && t.models || []).map((m) => `<option value="${esc(m)}"></option>`).join("")}</datalist><div id="model-detect-box" class="model-detect-wrap">${modelDetectBoxHtml()}</div><div class="field-hint">${backend === "llamacpp" ? "需与 llama-server 加载的模型名一致；单模型服务可保持默认" : `量化小模型即可，例如 qwen2.5:1.5b-instruct（约 1 GB 内存），拉取：<code>ollama pull ${esc(f.translator_model || "qwen2.5:1.5b-instruct")}</code>`}</div></div>
      <div class="field"><label class="field-label" for="sel-ctx">上下文长度 num_ctx</label><select id="sel-ctx" class="field-input" data-setting="translator_num_ctx" data-numeric="1" ${dis("translator_num_ctx")}>${ctxOptions.map((n) => `<option value="${n}" ${Number(f.translator_num_ctx) === n ? "selected" : ""}>${n} tokens</option>`).join("")}</select><div class="field-hint">必须大于单批字幕长度，4096 通常足够。</div></div>
      <div class="field"><label class="field-label" for="in-temp">温度 <span class="optional">越高越自由，字幕翻译建议 0–0.3</span></label><div class="range"><input id="in-temp" type="range" min="0" max="1" step="0.05" data-setting="translator_temperature" value="${Number.isFinite(temp) ? temp : 0.2}" ${dis("translator_temperature")}><span class="range-value" data-range-value="translator_temperature">${(Number.isFinite(temp) ? temp : 0.2).toFixed(2)}</span></div></div>
      <div class="field"><div class="field-label">批量条数 ${locked("translator_batch_size") ? '<span class="locked-tag">已锁定</span>' : ""}</div><div class="row-between"><span class="field-hint">每次请求翻译的字幕条数，小模型建议 8–16</span>${stepper("translator_batch_size", 1, 50)}</div></div>
      <div class="field"><label class="field-label" for="in-batchchars">单批最大字符数</label><input id="in-batchchars" class="field-input" type="number" min="100" max="4000" step="50" data-setting="translator_batch_chars" value="${Number(f.translator_batch_chars)}" ${dis("translator_batch_chars")}><div class="field-hint">超过任一限制就会拆成新的一批。</div></div>
      <div class="field"><div class="field-label">目标语言</div><div>${segControl([["简体中文", "简体中文"], ["繁体中文", "繁体中文"]].map(([v, l]) => [v, l]), f.translate_target, "set", "translate_target")}</div></div>
      <div class="field"><div class="field-label">字幕形式</div>${settingRow("输出双语字幕", "每一条字幕先显示原文，再显示译文。", switchControl("bilingual"))}</div>
      <div class="field full"><label class="field-label" for="ta-hint">术语与风格提示 <span class="optional">可选</span></label><textarea id="ta-hint" class="field-input" data-setting="translate_hint" placeholder="例：人名保持通行译法；NAS 不翻译；台词口语化、简短。" ${dis("translate_hint")}>${esc(f.translate_hint || "")}</textarea><div class="field-hint">会附加到系统提示词中；修改后翻译缓存会按新提示词重新计算。</div></div>
    </div>`;

  const testResult = state.testResult ? (state.testResult.ok
    ? `<div class="test-result ok"><div class="test-result-label">${icon("check", 13)}译文${state.testResult.elapsed_seconds != null ? ` · 用时 ${state.testResult.elapsed_seconds}s` : ""}</div><div>${esc(state.testResult.translation)}</div>${state.testResult.detail ? `<div class="field-hint" style="margin-top:4px">${esc(state.testResult.detail)}</div>` : ""}</div>`
    : `<div class="test-result err"><div class="test-result-label">${icon("alert", 13)}测试失败</div><div>${esc(state.testResult.error || "未知错误")}</div></div>`) : "";

  const translatorCard = `<section class="card form-card">
    <div class="engine-head">
      <div class="engine-icon tone-purple">${icon("translate", 24)}</div>
      <div class="engine-title-wrap"><div class="engine-title">本地翻译</div><div class="engine-sub">Ollama / llama.cpp · 量化小模型 · 不调用云端 API</div></div>
      <div class="row">${translatorStatusPill(t)}<button class="btn btn-sm btn-ghost btn-icon" data-action="refresh-engines" title="重新检测服务状态" aria-label="刷新引擎状态"><span class="${state.enginesLoading ? "spinner" : ""}">${state.enginesLoading ? "" : icon("refresh", 15)}</span></button></div>
    </div>
    ${trNote}
    <div class="form-block">
      <div class="row-between" style="flex-wrap:wrap;gap:10px">
        <div><div class="field-label">翻译后端</div><div class="field-hint" style="margin-top:3px">当前保存：${esc(backendLabel)}${backend !== "none" ? ` · ${esc(state.settingsPayload.settings.translator_model)}` : ""}</div></div>
        ${segControl(backends, backend, "set", "translator_backend")}
      </div>
      ${trFields}
      <div style="margin-top:18px;padding-top:16px;border-top:1px solid var(--separator)">
        <div class="field-label" style="margin-bottom:8px">测试翻译</div>
        <div class="row" style="align-items:stretch;flex-wrap:wrap">
          <textarea class="field-input grow" id="test-text" data-test-text placeholder="输入一句台词，测试当前保存的翻译配置…" style="min-height:64px;flex:1 1 260px">${esc(state.testText)}</textarea>
        </div>
        <div class="row" style="margin-top:10px;justify-content:flex-end"><button class="btn btn-tinted" data-action="test-translate" ${state.busy.test ? "disabled" : ""}>${state.busy.test ? '<span class="spinner"></span>正在翻译…' : icon("bolt", 14) + "测试翻译"}</button></div>
        ${state.testResult ? `<div class="field-hint" style="margin-top:2px">测试使用已保存的设置；修改后请先保存。</div>` : ""}
        ${testResult}
      </div>
    </div>
  </section>`;

  return `
    <div class="page-head">
      <div><h1 class="page-title">引擎</h1><p class="page-sub">语音识别与翻译全部在本地 CPU 上完成，不依赖独立显卡与云端 API。</p></div>
    </div>
    <div class="stack">${whisperCard}${translatorCard}${saveBarHtml()}</div>`;
}

// ------------------------------------------------------------------ settings view
function accountBlockHtml() {
  const a = state.auth;
  if (!a.enabled || !a.authenticated || !a.user) return "";
  const u = a.user;
  return `<div class="account-box">
    <div class="row-between" style="gap:10px;flex-wrap:wrap">
      <div class="row" style="gap:10px">
        <div class="row-icon tone-blue" style="width:32px;height:32px;border-radius:9px">${icon("person", 16)}</div>
        <div>
          <div class="row-title" style="font-size:13.5px">${esc(u.username)}</div>
          <div class="field-hint">${u.is_admin ? "管理员" : "成员"} · 当前已登录</div>
        </div>
      </div>
      <button type="button" class="btn btn-sm btn-ghost" data-action="logout">${icon("logout", 14)}退出登录</button>
    </div>
    <div class="account-pass">
      <input class="field-input" id="pw-old" type="password" autocomplete="current-password" placeholder="当前密码" aria-label="当前密码">
      <input class="field-input" id="pw-new" type="password" autocomplete="new-password" placeholder="新密码（至少 6 位）" aria-label="新密码">
      <button type="button" class="btn btn-sm" data-action="change-password">${icon("key", 14)}修改密码</button>
    </div>
  </div>`;
}

function viewSettings() {
  syncForm();
  const f = state.form;
  if (!f) return loadingBlock("正在加载设置…");
  const res = (state.settingsPayload && state.settingsPayload.resolved) || {};
  const version = (state.dashboard && state.dashboard.version) || "1.1.11";
  const rootsLocked = locked("media_roots");
  const roots = f.media_roots || [];
  const rootsHtml = roots.length
    ? roots.map((r, i) => `<div class="root-item">${icon("folder", 16)}<span class="root-path" title="${esc(r)}">${esc(r)}</span><button class="btn btn-sm btn-ghost btn-icon" data-action="remove-root" data-index="${i}" aria-label="移除 ${esc(r)}" title="移除" ${rootsLocked ? "disabled" : ""}>${icon("x", 15)}</button></div>`).join("")
    : `<div class="field-hint">还没有媒体目录，添加后保存并扫描。</div>`;
  const exLocked = locked("exclude_patterns");
  const excludes = f.exclude_patterns || [];
  const excludeHtml = excludes.length
    ? excludes.map((r, i) => `<div class="root-item">${icon("ban", 16)}<span class="root-path" title="${esc(r)}">${esc(r)}</span><button class="btn btn-sm btn-ghost btn-icon" data-action="remove-exclude" data-index="${i}" aria-label="移除 ${esc(r)}" title="移除" ${exLocked ? "disabled" : ""}>${icon("x", 15)}</button></div>`).join("")
    : `<div class="field-hint">还没有排除规则。</div>`;

  const interval = Number(f.scan_interval_minutes);
  const intervals = INTERVAL_OPTIONS.some(([v]) => v === interval) ? INTERVAL_OPTIONS : [...INTERVAL_OPTIONS, [interval, `每 ${interval} 分钟`]].sort((a, b) => a[0] - b[0]);
  const intervalOptions = intervals.map(([v, l]) => `<option value="${v}" ${interval === v ? "selected" : ""}>${esc(l)}</option>`).join("");

  const themeSeg = segControl([["auto", "跟随系统"], ["light", "浅色"], ["dark", "深色"]], state.theme, "set-theme");

  return `
    <div class="page-head">
      <div><h1 class="page-title">设置</h1><p class="page-sub">媒体目录、扫描策略与资源占用。引擎参数在「引擎」页面调整。</p></div>
    </div>
    <div class="stack">
      <section class="card">
        <div class="card-head"><div class="card-title">${icon("circleHalf", 16)}外观</div></div>
        <div class="card-body" style="padding-top:12px">
          <div class="row-between" style="flex-wrap:wrap;gap:10px">
            <div class="setting-desc" style="flex:1;min-width:180px">仅保存在当前浏览器。跟随系统时会自动适配浅色与深色外观。</div>
            ${themeSeg}
          </div>
        </div>
      </section>

      <section class="card form-card">
        <div class="card-head"><div class="card-title">${icon("folder", 16)}媒体与扫描</div></div>
        <div class="card-body" style="padding-top:14px;padding-bottom:14px">
          <div class="field-label" style="margin-bottom:8px">媒体目录 <span class="optional">容器内路径，对应 Docker 卷挂载${rootsLocked ? " · 由环境变量 SUBHARBOR_MEDIA_ROOTS 锁定" : ""}</span></div>
          <div class="root-list">${rootsHtml}</div>
          <div class="root-add">
            <input class="field-input" id="new-root-input" placeholder="/media/movies 或 /media/tv" value="${esc(state.newRoot || "")}" autocomplete="off" spellcheck="false" aria-label="新媒体目录" ${rootsLocked ? "disabled" : ""}>
            <button class="btn btn-tinted" data-action="add-root" ${rootsLocked ? "disabled" : ""}>${icon("plus", 14)}添加</button>
          </div>
          <div class="field-hint" style="margin-top:8px">目录变化保存后，点击「立即扫描」即可发现新目录中的视频。</div>
          <div class="field-label" style="margin:18px 0 8px">排除规则 <span class="optional">文件夹、文件名或通配符，不区分大小写${exLocked ? " · 由环境变量 SUBHARBOR_EXCLUDE_PATTERNS 锁定" : ""}</span></div>
          <div class="root-list">${excludeHtml}</div>
          <div class="root-add">
            <input class="field-input" id="new-exclude-input" placeholder="/media/movies/预告片、*sample.mkv、movies/Subs" value="${esc(state.newExclude || "")}" autocomplete="off" spellcheck="false" aria-label="排除规则" ${exLocked ? "disabled" : ""}>
            <button class="btn btn-tinted" data-action="add-exclude" ${exLocked ? "disabled" : ""}>${icon("plus", 14)}添加</button>
          </div>
          <div class="field-hint" style="margin-top:8px">匹配文件夹时其下全部视频跳过；可用绝对路径、相对媒体目录路径、* 与 ** 通配符。保存后立即取消并清理命中项。</div>
        </div>
        ${settingRow("输出字幕后缀", "默认 <code>.zh.srt</code>，与视频同名，例如 movie.mkv → movie.zh.srt。若后缀为 .srt 且已有英文同名文件，会自动改用 .zh.srt 避免覆盖。", `<input class="field-input" data-setting="output_suffix" value="${esc(f.output_suffix)}" ${dis("output_suffix")} style="width:128px" spellcheck="false">`, "stack-mobile")}
        ${settingRow("自动生成字幕", "扫描发现缺失中文字幕的视频后自动加入队列；关闭后只做记录，需要在媒体库手动加入。", switchControl("auto_generate"))}
        ${settingRow("画面硬字幕识别", "对没有外挂/内嵌字幕的视频抽帧识别画面上的中文硬字幕，命中后跳过语音识别与翻译。每部视频首次检测会额外占用一段时间 CPU。", switchControl("hard_subtitle_detect"))}
        ${settingRow("启动时自动扫描", "服务启动后自动扫描一次媒体库。", switchControl("scan_on_startup"))}
        ${settingRow("定时扫描间隔", "无人值守时按固定间隔增量扫描，只处理新增或变化的视频。", `<select class="field-input" data-setting="scan_interval_minutes" data-numeric="1" ${dis("scan_interval_minutes")} style="width:170px">${intervalOptions}</select>`, "stack-mobile")}
        ${settingRow("最小处理文件大小", "小于该大小的视频会被忽略，避免处理预告片或样本文件。", `<div class="row">${stepper("min_file_size_mb", 0, 102400)}<span class="field-hint">MB</span></div>`)}
      </section>

      <section class="card form-card">
        <div class="card-head"><div class="card-title">${icon("cpu", 16)}性能与队列</div></div>
        <div style="height:10px"></div>
        ${settingRow("并发任务数", "同时处理的任务数量。低配 NAS 建议保持 1，避免 CPU 与内存争抢。", stepper("max_concurrent_tasks", 1, 4))}
        ${settingRow("失败最大尝试次数", "翻译服务暂时不可用等可恢复错误会自动退避重试，超过次数后标记失败。", stepper("task_max_attempts", 1, 10))}
        ${settingRow("保留临时文件", "任务完成后保留音频分块与检查点，仅用于排查问题，日常请关闭。", switchControl("keep_temp_files"))}
      </section>

      <section class="card form-card">
        <div class="card-head"><div class="card-title">${icon("lock", 16)}访问与安全</div></div>
        <div style="height:10px"></div>
        ${settingRow("密码登录", "开启后必须先注册并登录账号才能使用界面与接口；关闭后局域网内可直接访问。", switchControl("auth_enabled"))}
        ${accountBlockHtml()}
      </section>

      <section class="card">
        <div class="card-head"><div class="card-title">${icon("info", 16)}关于</div></div>
        <div class="card-body" style="padding-top:12px">
          <div class="meta-grid">
            <div class="meta-item"><div class="meta-label">版本</div><div class="meta-value">SubHarbor ${esc(version)}</div></div>
            <div class="meta-item"><div class="meta-label">配置优先级</div><div class="meta-value">环境变量 SUBHARBOR_* 高于网页设置</div></div>
            <div class="meta-item"><div class="meta-label">数据目录</div><div class="meta-value mono">${esc(res.data_dir || "—")}</div></div>
            <div class="meta-item"><div class="meta-label">工作目录</div><div class="meta-value mono">${esc(res.work_dir || "—")}</div></div>
            <div class="meta-item"><div class="meta-label">Whisper 模型目录</div><div class="meta-value mono">${esc(res.whisper_model_dir || "—")}</div></div>
            <div class="meta-item"><div class="meta-label">接口文档</div><div class="meta-value"><a href="/api/docs" target="_blank" rel="noopener">/api/docs</a></div></div>
          </div>
        </div>
      </section>

      ${saveBarHtml()}
    </div>`;
}

// ------------------------------------------------------------------ sheet / alert
function subtitleSectionHtml(t) {
  if (t.status !== "done") return "";
  const sub = state.subtitle;
  let body;
  if (sub.taskId === t.id && sub.content !== null) {
    body = `<pre class="srt-preview" tabindex="0">${esc(sub.content)}</pre>
      <div class="field-hint" style="margin-top:6px">${esc(sub.path)} · ${fmtBytes(sub.size)}</div>`;
  } else if (sub.taskId === t.id && sub.error) {
    body = `<div class="error-box">${icon("alert", 16)}<span>${esc(sub.error)}</span></div>`;
  } else {
    body = `<div class="field-hint">正在读取字幕…</div>`;
  }
  return `<div><div class="sheet-section-title">字幕预览</div>${body}</div>`;
}

function sheetActionsHtml(t) {
  const btn = (action, cls, ic, label, extra = "") => `<button class="btn ${cls}" data-action="${action}" data-id="${t.id}" ${extra}>${icon(ic, 15)}${label}</button>`;
  if (t.status === "queued") return `${btn("task-priority", "", "arrowUp", "置顶")}${btn("task-cancel", "btn-danger", "x", "取消排队")}<span class="spacer"></span><button class="btn btn-primary" data-action="close-sheet">关闭</button>`;
  if (t.status === "running") return `<span class="spacer"></span>${btn("task-cancel", "btn-danger", "x", "取消任务")}<button class="btn" data-action="close-sheet">关闭</button>`;
  if (t.status === "failed" || t.status === "canceled") return `${btn("task-delete", "btn-ghost", "trash", "删除记录")}<span class="spacer"></span><button class="btn" data-action="close-sheet">关闭</button>${btn("task-retry", "btn-primary", t.status === "failed" ? "retry" : "play", t.status === "failed" ? "重试" : "继续处理")}`;
  return `${btn("task-delete", "btn-ghost", "trash", "删除记录")}<span class="spacer"></span><button class="btn btn-primary" data-action="close-sheet">完成</button>`;
}

function sheetMetaValues(t) {
  const now = Date.now() / 1000;
  const elapsed = t.started_at ? (t.finished_at || now) - t.started_at : null;
  return {
    status: esc(statusInfo(t.status).label),
    stage: esc(stageLabel(t.stage)),
    language: esc(langLabel(t.source_language)),
    duration: t.duration_seconds ? fmtClock(t.duration_seconds) : "—",
    chunks: t.chunk_total ? `${t.chunks_done} / ${t.chunk_total}` : "—",
    segments: t.segment_total ? `${t.segments_translated} / ${t.segment_total}` : "—",
    priority: String(t.priority ?? 0),
    elapsed: elapsed != null ? fmtDuration(elapsed) : "—",
    created: fmtDateTime(t.created_at),
    started: t.started_at ? fmtDateTime(t.started_at) : "—",
    finished: t.finished_at ? fmtDateTime(t.finished_at) : "—",
    work_dir: t.work_dir ? `<span class="mono" style="font-weight:400;font-size:11.5px">${esc(t.work_dir)}</span>` : "—",
    output: t.output_path ? esc(t.output_path) : "—",
    engine: t.engine ? esc(t.engine) : "—",
  };
}

function sheetParts(t) {
  const info = statusInfo(t.status);
  const p = Math.round((t.progress || 0) * 100);
  let notice = "";
  if (t.status === "failed" && t.error) notice = `<div class="error-box">${icon("alert", 16)}<span>${esc(t.error)}</span></div>`;
  else if (t.status === "failed") notice = `<div class="error-box">${icon("alert", 16)}<span>任务失败，暂无更多错误信息</span></div>`;
  else if (t.status === "canceled") notice = `<div class="info-box">${icon("info", 16)}<span>任务已取消。已完成的音频分块与翻译检查点已保留，重试时会从断点继续。</span></div>`;
  else if (t.status === "queued") notice = `<div class="info-box">${icon("clock", 16)}<span>${esc(t.message || "等待处理")}</span></div>`;
  const running = t.status === "running";
  const progress = running
    ? `<div><div class="task-progress"><div class="bar"><div class="bar-fill" style="width:${p}%"></div></div><span class="task-pct">${p}%</span></div><div class="task-msg" style="white-space:normal">${esc(t.message || "处理中…")}</div></div>`
    : "";
  const subtitle = subtitleSectionHtml(t);
  const mv = sheetMetaValues(t);
  const meta = (key, label, cls = "") => `<div class="meta-item ${cls}"><div class="meta-label">${label}</div><div class="meta-value ${cls.includes("mono") ? "mono" : ""}" data-meta="${key}">${mv[key]}</div></div>`;
  return {
    "head-icon": `<div class="row-icon tone-${info.tone}" data-part="head-icon">${icon(t.status === "done" ? "check" : "film", 18)}</div>`,
    status: `<div class="row-between" data-part="status" data-sig="${t.status}|${t.attempts || 0}" style="gap:8px;flex-wrap:wrap">
          <div class="row">${statusPill(t.status)}<span class="field-hint">${t.attempts ? `已尝试 ${t.attempts} 次` : "尚未开始"}</span></div>
          <span class="field-hint" data-field="updated">更新于 ${fmtRelative(t.updated_at)}</span>
        </div>`,
    steps: `<div data-part="steps">${renderSteps(t.stage)}</div>`,
    progress: `<div data-part="progress"${running ? "" : " hidden"}>${progress}</div>`,
    notice: `<div data-part="notice"${notice ? "" : " hidden"}>${notice}</div>`,
    meta: `<div data-part="meta">
          <div class="sheet-section-title">任务信息</div>
          <div class="meta-grid">
            ${meta("status", "状态")}
            ${meta("stage", "当前阶段")}
            ${meta("language", "识别语言")}
            ${meta("duration", "视频时长")}
            ${meta("chunks", "音频分段")}
            ${meta("segments", "字幕条数")}
            ${meta("priority", "优先级")}
            ${meta("elapsed", "耗时")}
            ${meta("created", "创建时间")}
            ${meta("started", "开始时间")}
            ${meta("finished", "完成时间")}
            ${meta("work_dir", "工作目录")}
            ${meta("output", "输出文件", "full")}
            ${meta("engine", "使用引擎", "full mono")}
          </div>
        </div>`,
    subtitle: `<div data-part="subtitle"${subtitle ? "" : " hidden"}>${subtitle}</div>`,
    actions: `<div class="sheet-actions" data-part="actions">${sheetActionsHtml(t)}</div>`,
  };
}

const SHEET_PART_KEYS = ["head-icon", "status", "steps", "progress", "notice", "meta", "subtitle", "actions"];

function replaceSheetPart(root, name, html) {
  const el = root.querySelector(`[data-part="${name}"]`);
  if (!el) return;
  el.outerHTML = html;
  const next = root.querySelector(`[data-part="${name}"]`);
  if (next) next.__sbPartHtml = html;
}

function syncSheetMeta(root, t, init = false) {
  const metaEl = root.querySelector('[data-part="meta"]');
  if (!metaEl) return;
  const values = sheetMetaValues(t);
  for (const [key, html] of Object.entries(values)) {
    const cell = metaEl.querySelector(`[data-meta="${key}"]`);
    if (!cell) continue;
    if (init) { cell.__sbMeta = html; continue; }
    if (cell.__sbMeta === html) continue;
    cell.__sbMeta = html;
    cell.innerHTML = html;
  }
}

function patchSheet(root, t, parts) {
  const partEl = (name) => root.querySelector(`[data-part="${name}"]`);
  // 运行中进度只改数值，保留宽度过渡，避免整块重建
  const oldProgress = partEl("progress");
  const live = t.status === "running" && oldProgress && !oldProgress.hidden && oldProgress.querySelector(".task-progress");
  if (live) {
    const p = Math.round((t.progress || 0) * 100);
    const fill = oldProgress.querySelector(".bar-fill");
    if (fill) fill.style.width = `${p}%`;
    const pct = oldProgress.querySelector(".task-pct");
    if (pct) pct.textContent = `${p}%`;
    const msg = oldProgress.querySelector(".task-msg");
    if (msg) msg.textContent = t.message || "处理中…";
  }
  // 状态区仅在状态或尝试次数变化时重建，否则只更新“更新于”文字
  const statusEl = partEl("status");
  if (statusEl) {
    const sig = `${t.status}|${t.attempts || 0}`;
    if (statusEl.dataset.sig !== sig) {
      replaceSheetPart(root, "status", parts.status);
    } else {
      const upd = statusEl.querySelector('[data-field="updated"]');
      const text = `更新于 ${fmtRelative(t.updated_at)}`;
      if (upd && upd.textContent !== text) upd.textContent = text;
    }
  }
  syncSheetMeta(root, t);
  for (const name of SHEET_PART_KEYS) {
    if (live && name === "progress") continue;
    if (name === "status" || name === "meta") continue;
    const el = partEl(name);
    if (!el || el.__sbPartHtml === parts[name]) continue;
    replaceSheetPart(root, name, parts[name]);
  }
}

function renderSheet() {
  const root = $id("sheet-root");
  if (!root) return;
  const t = state.taskDetail;
  if (!t || state.route.taskId !== t.id) {
    root.innerHTML = "";
    root.__sheetTaskId = null;
    return;
  }
  const prevBody = root.querySelector(".sheet-body");
  const prevScroll = prevBody ? prevBody.scrollTop : 0;
  const prevPre = root.querySelector(".srt-preview");
  const prevPreScroll = prevPre ? prevPre.scrollTop : 0;

  const parts = sheetParts(t);
  const existing = root.querySelector(".sheet");
  if (existing && root.__sheetTaskId === t.id) {
    patchSheet(root, t, parts);
  } else {
    root.__sheetTaskId = t.id;
    root.innerHTML = `<div class="sheet-backdrop" data-dismiss="sheet">
    <div class="sheet" role="dialog" aria-modal="true" aria-labelledby="sheet-title">
      <div class="sheet-grabber"></div>
      <div class="sheet-head">
        ${parts["head-icon"]}
        <div class="sheet-title-wrap">
          <div class="sheet-title" id="sheet-title">${esc(t.video_name)}</div>
          <div class="sheet-sub">${esc(t.dir)}</div>
        </div>
        <button class="sheet-close" data-action="close-sheet" aria-label="关闭">${icon("x", 16)}</button>
      </div>
      <div class="sheet-body">
        ${parts.status}
        ${parts.steps}
        ${parts.progress}
        ${parts.notice}
        ${parts.meta}
        ${parts.subtitle}
      </div>
      ${parts.actions}
    </div>
  </div>`;
    for (const name of SHEET_PART_KEYS) {
      const el = root.querySelector(`[data-part="${name}"]`);
      if (el) el.__sbPartHtml = parts[name];
    }
    syncSheetMeta(root, t, true);
  }

  const body = root.querySelector(".sheet-body");
  if (body && prevScroll) body.scrollTop = prevScroll;
  const pre = root.querySelector(".srt-preview");
  if (pre && prevPreScroll) pre.scrollTop = prevPreScroll;

  // 已完成但预览尚未加载
  if (t.status === "done" && state.subtitle.taskId === t.id && state.subtitle.content === null && !state.subtitle.loading && !state.subtitle.error) {
    loadSubtitle(t.id);
  }
}

function renderAlert() {
  const root = $id("alert-root");
  if (!root) return;
  const c = state.confirm;
  if (!c) { root.innerHTML = ""; return; }
  root.innerHTML = `<div class="alert-backdrop" data-dismiss="alert">
    <div class="alert" role="alertdialog" aria-modal="true" aria-labelledby="alert-title">
      <div class="alert-title" id="alert-title">${esc(c.title)}</div>
      <div class="alert-msg">${esc(c.message)}</div>
      <div class="alert-actions">
        <button class="btn" data-action="alert-cancel">取消</button>
        <button class="btn ${c.danger ? "danger" : "btn-primary"}" data-action="alert-ok">${esc(c.okLabel || "确定")}</button>
      </div>
    </div>
  </div>`;
}

function askConfirm({ title, message, okLabel = "确定", danger = false, run }) {
  state.confirm = { title, message, okLabel, danger, run };
  renderAlert();
}

function closeSheet() {
  if (state.route.taskId) {
    location.hash = "#/tasks";
  }
}

// ------------------------------------------------------------------ auth gate
function applyAuthStatus(st) {
  state.auth.enabled = !!st.enabled;
  state.auth.authenticated = !!st.authenticated;
  state.auth.hasUsers = !!st.has_users;
  state.auth.user = st.user || null;
  state.auth.ready = true;
}

function authLocked() {
  return !!(state.auth.enabled && state.auth.ready && !state.auth.authenticated);
}

function authGateHtml() {
  const a = state.auth;
  const register = a.mode === "register";
  const busy = !!a.busy;
  return `<div class="auth-gate">
    <div class="auth-card">
      <div class="auth-logo">${LOGO_SVG}</div>
      <div class="auth-name">SubHarbor</div>
      <div class="auth-sub">${register ? (a.hasUsers ? "添加新账号" : "首次使用，请先注册管理员账号") : "输入账号密码后继续"}</div>
      <form class="auth-form" id="auth-form" novalidate>
        <div class="field">
          <label class="field-label" for="auth-username">用户名</label>
          <input class="field-input" id="auth-username" name="username" autocomplete="username" autocapitalize="off" spellcheck="false" placeholder="${register ? "2–24 位字母、数字或中文" : "用户名"}" value="${esc(a.username)}" data-auth-field="username" ${busy ? "disabled" : ""}>
        </div>
        <div class="field">
          <label class="field-label" for="auth-password">密码</label>
          <input class="field-input" id="auth-password" name="password" type="password" autocomplete="${register ? "new-password" : "current-password"}" placeholder="${register ? "至少 6 位" : "密码"}" value="${esc(a.password)}" data-auth-field="password" ${busy ? "disabled" : ""}>
        </div>
        ${register ? `<div class="field">
          <label class="field-label" for="auth-password2">确认密码</label>
          <input class="field-input" id="auth-password2" name="password2" type="password" autocomplete="new-password" placeholder="再次输入密码" value="${esc(a.password2)}" data-auth-field="password2" ${busy ? "disabled" : ""}>
        </div>` : ""}
        ${a.error ? `<div class="error-box" role="alert">${icon("alert", 16)}<span>${esc(a.error)}</span></div>` : ""}
        <button type="submit" class="btn btn-primary btn-lg auth-submit" ${busy ? "disabled" : ""}>${busy ? `<span class="spinner"></span>${register ? "正在创建…" : "正在登录…"}` : (register ? "注册并登录" : "登录")}</button>
      </form>
      <div class="auth-hint">${register ? "账号保存在本机数据目录，首个注册的账号为管理员。" : "登录状态保存在当前浏览器，30 天内有效。"}</div>
    </div>
  </div>`;
}

async function submitAuth() {
  const a = state.auth;
  if (a.busy) return;
  const register = a.mode === "register";
  const username = (a.username || "").trim();
  const password = a.password || "";
  if (!username || !password) { a.error = "请输入用户名和密码"; renderView(false); return; }
  if (register) {
    if (password.length < 6) { a.error = "密码至少 6 位"; renderView(false); return; }
    if (password !== (a.password2 || "")) { a.error = "两次输入的密码不一致"; renderView(false); return; }
  }
  a.busy = true;
  a.error = "";
  renderView(false);
  try {
    const res = await api(register ? "/api/auth/register" : "/api/auth/login", {
      method: "POST", body: { username, password },
    });
    a.authenticated = true;
    a.user = res.user || null;
    a.hasUsers = true;
    a.error = "";
    a.password = "";
    a.password2 = "";
    a.busy = false;
    await init();
    toast(register ? "账号已创建，欢迎使用" : `欢迎回来，${(res.user && res.user.username) || username}`, "success");
  } catch (err) {
    a.busy = false;
    a.error = err.message || "操作失败";
    renderView(false);
    const pw = $id("auth-password");
    if (pw) pw.focus();
  }
}

function resetAppData() {
  state.ready = false;
  state.dashboard = null;
  state.settingsPayload = null;
  state.form = null;
  state.taskDetail = null;
  state.tasks.items = [];
  state.media.items = [];
  state.scans = [];
  state.testResult = null;
  state.prepareResult = null;
  resetTranslatorModels();
  if (pollTimer) { clearInterval(pollTimer); pollTimer = null; }
  const sheet = $id("sheet-root");
  if (sheet) sheet.innerHTML = "";
}

function handleUnauthorized() {
  if (!state.auth.enabled) return;
  if (!state.auth.authenticated && !state.ready) return;
  const wasReady = state.ready;
  state.auth.authenticated = false;
  state.auth.user = null;
  state.auth.busy = false;
  state.auth.mode = state.auth.hasUsers === false ? "register" : "login";
  state.auth.error = wasReady ? "登录已过期，请重新登录" : "";
  state.auth.password = "";
  state.auth.password2 = "";
  resetAppData();
  document.body.classList.add("auth-locked");
  renderShell();
  renderView(false);
}

async function logout() {
  try { await api("/api/auth/logout", { method: "POST" }); } catch (err) { /* ignore */ }
  state.auth.authenticated = false;
  state.auth.user = null;
  state.auth.error = "";
  state.auth.busy = false;
  state.auth.password = "";
  state.auth.password2 = "";
  state.auth.mode = state.auth.hasUsers ? "login" : "register";
  resetAppData();
  document.body.classList.add("auth-locked");
  renderShell();
  renderView(false);
  toast("已退出登录", "info");
}

async function changePassword() {
  if (state.busy.password) return;
  const oldEl = $id("pw-old"), newEl = $id("pw-new");
  const oldPw = oldEl ? oldEl.value : "";
  const newPw = newEl ? newEl.value : "";
  if (!oldPw || !newPw) { toast("请输入当前密码和新密码", "info"); return; }
  if (newPw.length < 6) { toast("新密码至少 6 位", "info"); return; }
  state.busy.password = true;
  try {
    await api("/api/auth/password", { method: "POST", body: { old_password: oldPw, new_password: newPw } });
    if (oldEl) oldEl.value = "";
    if (newEl) newEl.value = "";
    toast("密码已更新，其他设备上的登录已失效", "success");
  } catch (err) {
    toast(err.message, "error");
  } finally {
    state.busy.password = false;
  }
}

// ------------------------------------------------------------------ view rendering
const VIEWS = { overview: viewOverview, tasks: viewTasks, library: viewLibrary, engine: viewEngine, settings: viewSettings };

function currentViewHtml() {
  const fn = VIEWS[state.route.name] || viewOverview;
  return fn ? fn() : "";
}

function renderView(preserveScroll = false) {
  const el = $id("view");
  if (!el) return;
  const top = el.scrollTop;
  if (authLocked()) {
    el.innerHTML = authGateHtml();
    return;
  }
  if (state.loadError && !state.ready) {
    el.innerHTML = `<div class="content-inner"><div class="loading-screen"><div class="empty-icon" style="color:var(--red);background:var(--tint-red)">${icon("alert", 26)}</div><div class="empty-title">无法连接 SubHarbor 服务</div><div class="empty-sub">${esc(state.loadError)}</div><button class="btn btn-primary" data-action="retry-init">${icon("refresh", 15)}重试连接</button></div></div>`;
    return;
  }
  if (!state.ready) {
    el.innerHTML = `<div class="content-inner">${loadingBlock("正在连接 SubHarbor…")}</div>`;
    return;
  }
  el.innerHTML = `<div class="content-inner">${currentViewHtml()}</div>`;
  el.scrollTop = preserveScroll ? top : 0;
}

function renderViewIfChanged(kind) {
  let sig;
  if (kind === "overview") sig = overviewSigOf(state.dashboard);
  else if (kind === "tasks") sig = state.tasks.sig + "|" + JSON.stringify(state.tasks.counts) + "|" + state.busy.scan;
  else sig = state.media.sig + "|" + JSON.stringify(state.media.counts) + "|" + state.busy.scan + "|" + (state.scans[0] ? state.scans[0].id : "");
  const key = kind + "RenderedSig";
  if (state[key] === sig) return;
  state[key] = sig;
  renderView(true);
}

function isTyping() {
  const el = document.activeElement;
  if (!el) return false;
  const tag = el.tagName;
  return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || el.isContentEditable;
}

// ------------------------------------------------------------------ data loaders
async function loadDashboard() {
  try {
    const data = await api("/api/dashboard");
    state.dashboard = data;
    state.ready = true;
    state.loadError = null;
  } catch (err) {
    if (err.network) {
      if (!state.ready) state.loadError = err.message;
    }
    throw err;
  }
}

async function loadSettings() {
  const data = await api("/api/settings");
  state.settingsPayload = data;
  if (!state.form) syncForm();
}

async function loadTasks(silent = false) {
  const t = state.tasks;
  t.loading = true;
  const params = new URLSearchParams({ status: t.status, q: t.q, limit: String(t.limit), offset: "0" });
  try {
    const data = await api(`/api/tasks?${params.toString()}`);
    t.items = data.items;
    t.total = data.total;
    t.counts = data.counts;
    t.sig = JSON.stringify({
      total: data.total,
      items: data.items.map((i) => [i.id, i.status, i.attempts, i.priority, i.error, i.output_path, i.video_path]),
    });
  } catch (err) {
    if (!silent) toast(err.message, "error");
  } finally {
    t.loading = false;
  }
}

const MEDIA_STATUSES = ["all", "missing", "tracked", "ignored", "has_zh"];

async function loadMedia(silent = false) {
  const m = state.media;
  m.loading = true;
  const params = new URLSearchParams({ status: m.status, q: m.q, limit: String(m.limit), offset: "0" });
  try {
    const data = await api(`/api/media?${params.toString()}`);
    m.items = data.items;
    m.total = data.total;
    m.counts = data.counts;
    m.sig = JSON.stringify(data.items.map((i) => [i.id, i.status, i.task_status, i.task_progress, i.subtitle_path, i.task_error, i.last_seen]));
  } catch (err) {
    if (!silent) toast(err.message, "error");
  } finally {
    m.loading = false;
  }
}

async function loadScans() {
  try {
    const data = await api("/api/scans?limit=10");
    state.scans = data.items || [];
  } catch (err) { /* keep old */ }
}

async function loadEngines(force = false, silent = false) {
  if (state.enginesLoading) return;
  state.enginesLoading = true;
  try {
    state.engines = await api(`/api/engines/status${force ? "?refresh=1" : ""}`);
    state.enginesAt = Date.now();
  } catch (err) {
    if (!silent) toast(err.message, "error");
  } finally {
    state.enginesLoading = false;
  }
}

async function loadSubtitle(taskId) {
  state.subtitle = { taskId, loading: true, content: null, error: null, path: "", size: 0 };
  try {
    const res = await api(`/api/tasks/${taskId}/subtitle`);
    if (state.route.taskId !== taskId) return;
    state.subtitle = { taskId, loading: false, content: res.content, error: null, path: res.path, size: res.size };
  } catch (err) {
    if (state.route.taskId !== taskId) return;
    state.subtitle = { taskId, loading: false, content: null, error: err.message, path: "", size: 0 };
  }
  if (state.route.taskId === taskId) renderSheet();
}

function taskSigOf(t) {
  if (!t) return "";
  return [t.id, t.status, t.stage, t.progress, t.chunks_done, t.chunk_total, t.segments_translated, t.segment_total, t.attempts, t.priority, t.error, t.message, t.output_path, t.updated_at, t.next_run_at, t.finished_at, t.source_language, t.engine].join("|");
}

async function openTaskDetail(id) {
  state.taskDetail = null;
  state.taskDetailSig = "";
  state.subtitle = { taskId: id, loading: false, content: null, error: null, path: "", size: 0 };
  try {
    const t = await api(`/api/tasks/${id}`);
    if (state.route.taskId !== id) return;
    state.taskDetail = t;
    state.taskDetailSig = taskSigOf(t);
    if (t.status === "done") await loadSubtitle(id);
  } catch (err) {
    toast(err.message, "error");
    if (state.route.taskId === id) location.hash = "#/tasks";
  }
}

async function refreshTaskDetail() {
  const id = state.route.taskId;
  if (!id || !state.taskDetail) return;
  try {
    const t = await api(`/api/tasks/${id}`);
    if (state.route.taskId !== id) return;
    const sig = taskSigOf(t);
    if (sig !== state.taskDetailSig) {
      state.taskDetail = t;
      state.taskDetailSig = sig;
      renderSheet();
    }
  } catch (err) {
    if (/不存在/.test(err.message)) {
      state.taskDetail = null;
      location.hash = "#/tasks";
    }
  }
}

// ------------------------------------------------------------------ routing
function parseRoute() {
  const raw = (location.hash || "#/overview").replace(/^#\/?/, "");
  const [seg, id] = raw.split("/");
  const names = ["overview", "tasks", "library", "engine", "settings"];
  const name = names.includes(seg) ? seg : "overview";
  const taskId = name === "tasks" && id && /^\d+$/.test(id) ? Number(id) : null;
  return { name, taskId };
}

async function loadRouteData(route) {
  if (route.name === "overview") {
    await loadDashboard();
  } else if (route.name === "tasks") {
    await loadTasks(true);
  } else if (route.name === "library") {
    await Promise.all([loadMedia(true), loadScans()]);
  }
}

async function onRouteChange(isInitial = false) {
  const prevName = state.route.name;
  const next = parseRoute();
  state.route = next;
  state.confirm = null;
  renderAlert();
  renderShell();

  try {
    if (next.name === "engine" || next.name === "settings") {
      if (!state.settingsPayload) await loadSettings();
      syncForm();
      if (next.name === "engine") {
        await loadEngines(true, false);
        state.testResult = null;
        state.prepareResult = null;
        state.busy.test = false;
        state.busy.prepare = false;
      }
    }
    if (next.name === "tasks" && next.taskId) {
      await Promise.all([loadTasks(true), openTaskDetail(next.taskId), loadDashboard()]);
    } else {
      state.taskDetail = null;
      state.taskDetailSig = "";
      if (next.name !== "tasks") $id("sheet-root").innerHTML = "";
      else {
        await loadTasks(true);
        if (document.querySelector(".sheet-backdrop")) $id("sheet-root").innerHTML = "";
      }
      await loadDashboard();
    }
    if (next.name === "library") await Promise.all([loadMedia(true), loadScans()]);
  } catch (err) {
    if (!isInitial) toast(err.message, "error");
  }

  renderShell();
  renderView(false);
  if (prevName !== next.name) {
    const view = $id("view");
    if (view) view.scrollTop = 0;
  }
  renderSheet();
  if (next.name === "engine") detectTranslatorModels(false);
  // 记录当前签名，避免下一次轮询重复渲染
  if (next.name === "tasks") state.tasksRenderedSig = state.tasks.sig + "|" + JSON.stringify(state.tasks.counts) + "|" + state.busy.scan;
  if (next.name === "library") state.mediaRenderedSig = state.media.sig + "|" + JSON.stringify(state.media.counts) + "|" + state.busy.scan + "|" + (state.scans[0] ? state.scans[0].id : "");
  if (next.name === "overview") state.overviewRenderedSig = overviewSigOf(state.dashboard);
}

async function refreshAfterChange() {
  await loadDashboard().catch(() => {});
  const name = state.route.name;
  if (name === "tasks") {
    await loadTasks(true);
    if (state.route.taskId) await refreshTaskDetail();
  } else if (name === "library") {
    await Promise.all([loadMedia(true), loadScans()]);
  }
  renderShell();
  renderView(true);
  renderSheet();
}

// ------------------------------------------------------------------ polling
let ticking = false;

async function tick(force = false) {
  if (ticking) return;
  if (document.hidden && !force) return;
  ticking = true;
  try {
    await loadDashboard();
    if (state.loadError && state.ready) state.loadError = null;
    const name = state.route.name;
    if (name === "overview") {
      if (!isTyping()) renderViewIfChanged("overview");
    } else if (name === "tasks") {
      await loadTasks(true);
      if (state.route.taskId) await refreshTaskDetail();
      if (!isTyping()) {
        renderViewIfChanged("tasks");
        patchTaskListLive();
      }
    } else if (name === "library") {
      await loadMedia(true);
      if (!isTyping()) renderViewIfChanged("library");
    }
    renderShell();
  } catch (err) {
    if (!state.ready) renderView(false);
  } finally {
    ticking = false;
  }
}

// ------------------------------------------------------------------ actions
async function doScan() {
  if (state.busy.scan) return;
  state.busy.scan = true;
  renderShell();
  renderView(true);
  try {
    const res = await api("/api/scan", { method: "POST", body: {} });
    if (res && res.busy) toast("扫描正在进行中，请稍候", "info");
    else if (res && res.ok) {
      if (res.errors && res.errors.length) toast(`扫描完成，但有 ${res.errors.length} 个目录异常：${res.errors[0]}`, "error", 4800);
      else toast(`扫描完成：发现 ${res.videos_found} 个视频，新增 ${res.new}，入队 ${res.queued}，已有中文字幕 ${res.has_subtitle}`, "success", 4200);
    } else {
      const msg = (res && (res.error || (res.errors && res.errors[0]))) || "扫描失败";
      toast(msg, "error", 4500);
    }
  } catch (err) {
    toast(err.message, "error", 4500);
  } finally {
    state.busy.scan = false;
    await refreshAfterChange();
  }
}

async function doToggleQueue() {
  if (state.busy.queueToggle || !state.dashboard) return;
  state.busy.queueToggle = true;
  const paused = state.dashboard.queue.paused;
  try {
    await api(paused ? "/api/queue/resume" : "/api/queue/pause", { method: "POST" });
    toast(paused ? "队列已恢复" : "队列已暂停，正在运行的任务会继续完成", paused ? "success" : "info");
  } catch (err) {
    toast(err.message, "error");
  } finally {
    state.busy.queueToggle = false;
    await refreshAfterChange();
  }
}

async function doTaskAction(id, kind) {
  if (state.busy.taskAction) return;
  if (kind === "cancel") {
    try {
      const res = await api(`/api/tasks/${id}/cancel`, { method: "POST" });
      toast(res.result && res.result.status === "canceled" ? "已取消排队" : "正在取消任务…", "info");
    } catch (err) { toast(err.message, "error"); }
    await refreshAfterChange();
    return;
  }
  if (kind === "priority") {
    try {
      await api(`/api/tasks/${id}/priority`, { method: "POST", body: { priority: 10 } });
      toast("已置顶，队列恢复后会优先处理", "success");
    } catch (err) { toast(err.message, "error"); }
    await refreshAfterChange();
    return;
  }
  if (kind === "retry") {
    try {
      await api(`/api/tasks/${id}/retry`, { method: "POST" });
      toast("已重新加入队列，将从检查点继续", "success");
    } catch (err) { toast(err.message, "error"); }
    await refreshAfterChange();
    return;
  }
  if (kind === "delete") {
    const t = state.taskDetail && state.taskDetail.id === id ? state.taskDetail : null;
    askConfirm({
      title: "删除任务记录？",
      message: `将移除「${t ? t.video_name : "该视频"}」的任务记录与临时文件；该视频会被标记为已忽略，不再自动处理。`,
      okLabel: "删除",
      danger: true,
      run: async () => {
        try {
          await api(`/api/tasks/${id}`, { method: "DELETE" });
          toast("任务记录已删除", "success");
          if (state.route.taskId === id) location.hash = "#/tasks";
          await refreshAfterChange();
        } catch (err) { toast(err.message, "error"); }
      },
    });
  }
}

function doRetryFailed() {
  const failed = (state.tasks.counts && state.tasks.counts.failed) || (state.dashboard && state.dashboard.queue && state.dashboard.queue.failed) || 0;
  if (!failed) return;
  askConfirm({
    title: "批量重试失败任务？",
    message: `将把 ${failed} 个失败任务重新加入队列，已完成的音频分块与翻译检查点会保留。`,
    okLabel: `重试 ${failed} 个`,
    run: async () => {
      try {
        const res = await api("/api/tasks/retry-failed", { method: "POST", body: {} });
        const skipped = res.skipped || 0;
        const first = res.skipped_items && res.skipped_items[0];
        const extra = skipped ? `，跳过 ${skipped} 个${first ? `（${first.reason}）` : ""}` : "";
        if (res.queued > 0) toast(`已重新加入队列 ${res.queued} 个任务${extra}`, skipped ? "info" : "success", 4200);
        else toast(`没有可重试的任务${extra}`, "info", 4200);
      } catch (err) {
        toast(err.message, "error");
      }
      await refreshAfterChange();
    },
  });
}

function doClearTasks(status) {
  const labels = { done: "已完成", failed: "失败", canceled: "已取消" };
  askConfirm({
    title: `清理${labels[status] || ""}任务？`,
    message: `将删除所有「${labels[status] || status}」任务的记录与临时文件，对应视频会标记为已忽略。`,
    okLabel: "清理",
    danger: true,
    run: async () => {
      try {
        const res = await api("/api/tasks/clear", { method: "POST", body: { status } });
        toast(`已清理 ${res.removed} 条记录`, "success");
      } catch (err) { toast(err.message, "error"); }
      await refreshAfterChange();
    },
  });
}

async function doMediaAction(id, kind) {
  try {
    if (kind === "enqueue") {
      const res = await api(`/api/media/${id}/enqueue`, { method: "POST" });
      toast(res.created ? "已加入队列" : "该视频已在队列中", res.created ? "success" : "info");
    } else if (kind === "ignore") {
      await api(`/api/media/${id}/ignore`, { method: "POST" });
      toast("已忽略该视频，不再自动处理", "info");
    }
  } catch (err) {
    toast(err.message, "error");
  }
  await refreshAfterChange();
}

function setFormValue(key, raw) {
  if (!state.form || locked(key)) return;
  const cur = state.form[key];
  let value = raw;
  if (typeof cur === "boolean") value = raw === true || raw === "true";
  else if (typeof cur === "number") value = Number(raw);
  state.form[key] = value;
}

async function saveSettings() {
  if (!isDirty() || state.busy.save || !state.settingsPayload) return;
  state.busy.save = true;
  updateSaveBar();
  const payload = {};
  for (const k of editableKeys()) payload[k] = state.form[k];
  try {
    const res = await api("/api/settings", { method: "PUT", body: payload });
    state.settingsPayload = res;
    state.form = deepCloneSettings(res.settings);
    state.newRoot = "";
    state.newExclude = "";
    state.prepareResult = null;
    state.testResult = null;
    toast("设置已保存", "success");
    const authChanged = typeof res.settings.auth_enabled === "boolean" && res.settings.auth_enabled !== state.auth.enabled;
    if (authChanged) {
      try { applyAuthStatus(await api("/api/auth/status")); } catch (err) { /* ignore */ }
      if (authLocked()) {
        state.auth.mode = state.auth.hasUsers ? "login" : "register";
        state.auth.error = "";
        if (pollTimer) { clearInterval(pollTimer); pollTimer = null; }
        document.body.classList.add("auth-locked");
        renderShell();
        renderView(false);
        return;
      }
      document.body.classList.remove("auth-locked");
    }
    if (state.route.name === "engine") {
      await loadEngines(true, true);
      detectTranslatorModels(false);
    }
    await loadDashboard().catch(() => {});
  } catch (err) {
    toast(err.message, "error", 5200);
  } finally {
    state.busy.save = false;
    renderShell();
    renderView(true);
  }
}

async function prepareWhisper() {
  if (state.busy.prepare) return;
  if (isDirty()) { toast("请先保存更改，再加载模型", "info"); return; }
  state.busy.prepare = true;
  state.prepareResult = null;
  renderView(true);
  try {
    const res = await api("/api/engines/whisper/prepare", { method: "POST" });
    state.prepareResult = res;
    if (res.ok) toast(`Whisper ${res.model} 已就绪（用时 ${res.elapsed_seconds}s）`, "success");
    else toast(res.error || "模型加载失败", "error", 5600);
    await loadEngines(true, true);
    await loadDashboard().catch(() => {});
  } catch (err) {
    state.prepareResult = { ok: false, error: err.message };
    toast(err.message, "error", 5200);
  } finally {
    state.busy.prepare = false;
    renderShell();
    renderView(true);
  }
}

async function unloadWhisper() {
  if (state.busy.prepare) return;
  state.busy.prepare = true;
  renderView(true);
  try {
    const res = await api("/api/engines/whisper/unload", { method: "POST" });
    toast(res.unloaded ? "已卸载模型，内存已释放" : "当前没有已加载的模型", "info");
    await loadEngines(true, true);
    await loadDashboard().catch(() => {});
  } catch (err) {
    toast(err.message, "error");
  } finally {
    state.busy.prepare = false;
    renderShell();
    renderView(true);
  }
}

async function testTranslate() {
  if (state.busy.test) return;
  const text = (state.testText || "").trim();
  if (!text) { toast("请输入要测试的文本", "info"); return; }
  if (isDirty()) { toast("翻译配置有未保存的更改，已按保存的设置测试", "info"); }
  state.busy.test = true;
  state.testResult = null;
  renderView(true);
  try {
    state.testResult = await api("/api/engines/translator/test", { method: "POST", body: { text } });
    if (state.testResult.ok) toast("翻译成功", "success", 1800);
    else toast(state.testResult.error || "翻译失败", "error", 4200);
  } catch (err) {
    state.testResult = { ok: false, error: err.message };
    toast(err.message, "error");
  } finally {
    state.busy.test = false;
    renderView(true);
  }
}

async function refreshEngines() {
  state.enginesLoading = true;
  await loadEngines(true, false);
  state.enginesLoading = false;
  renderShell();
  renderView(true);
  if (state.engines) toast("引擎状态已刷新", "success", 1600);
}

function applySettingInput(el) {
  const key = el.dataset.setting;
  if (!key || !state.form || locked(key)) return;
  const cur = state.form[key];
  let value;
  if (el.type === "checkbox") value = el.checked;
  else if (typeof cur === "number") value = el.value === "" ? 0 : Number(el.value);
  else value = el.value;
  state.form[key] = value;
  if (el.type === "range") {
    const out = document.querySelector(`[data-range-value="${key}"]`);
    if (out) out.textContent = Number(value).toFixed(2);
  }
  updateSaveBar();
  if (key === "translator_base_url" || key === "translator_backend") {
    resetTranslatorModels();
    updateModelDetectBox();
    debouncedDetectModels();
  }
}

function debounce(fn, wait) {
  let timer = null;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), wait);
  };
}

const runTaskSearch = debounce(async () => {
  await loadTasks(true);
  const box = $id("task-list-box");
  if (box) box.innerHTML = taskListBoxHtml();
  state.tasksRenderedSig = state.tasks.sig + "|" + JSON.stringify(state.tasks.counts) + "|" + state.busy.scan;
}, 280);

const runMediaSearch = debounce(async () => {
  await loadMedia(true);
  const box = $id("media-list-box");
  if (box) box.innerHTML = mediaListBoxHtml();
  state.mediaRenderedSig = state.media.sig + "|" + JSON.stringify(state.media.counts) + "|" + state.busy.scan + "|" + (state.scans[0] ? state.scans[0].id : "");
}, 280);

async function reloadTasksAndRender() {
  await loadTasks(false);
  state.tasksRenderedSig = state.tasks.sig + "|" + JSON.stringify(state.tasks.counts) + "|" + state.busy.scan;
  renderView(true);
}

async function reloadMediaAndRender() {
  await loadMedia(false);
  state.mediaRenderedSig = state.media.sig + "|" + JSON.stringify(state.media.counts) + "|" + state.busy.scan + "|" + (state.scans[0] ? state.scans[0].id : "");
  renderView(true);
}

// ------------------------------------------------------------------ events
async function handleAction(action, el, event) {
  const key = el.dataset.key;
  const value = el.dataset.value;
  switch (action) {
    case "retry-init":
      state.loadError = null;
      await init();
      break;
    case "cycle-theme":
      cycleTheme();
      break;
    case "set-theme":
      if (THEMES.includes(value)) {
        state.theme = value;
        applyTheme();
        renderShell();
        if (state.route.name === "settings") renderView(true);
      }
      break;
    case "scan":
      await doScan();
      break;
    case "toggle-queue":
      await doToggleQueue();
      break;
    case "open-task":
      location.hash = `#/tasks/${el.dataset.id}`;
      break;
    case "close-sheet":
      closeSheet();
      break;
    case "task-cancel":
      await doTaskAction(el.dataset.id, "cancel");
      break;
    case "task-retry":
      await doTaskAction(el.dataset.id, "retry");
      break;
    case "task-priority":
      await doTaskAction(el.dataset.id, "priority");
      break;
    case "task-delete":
      await doTaskAction(el.dataset.id, "delete");
      break;
    case "clear-tasks":
      doClearTasks(el.dataset.status);
      break;
    case "retry-failed":
      doRetryFailed();
      break;
    case "task-filter":
      if (state.tasks.status === el.dataset.status) break;
      state.tasks.status = el.dataset.status;
      state.tasks.limit = 30;
      await reloadTasksAndRender();
      break;
    case "task-reset-filter":
      state.tasks.status = "all";
      state.tasks.q = "";
      state.tasks.limit = 30;
      await reloadTasksAndRender();
      break;
    case "media-filter":
      if (state.media.status === el.dataset.status) break;
      state.media.status = el.dataset.status;
      state.media.limit = 30;
      await reloadMediaAndRender();
      break;
    case "media-reset-filter":
      state.media.q = "";
      state.media.limit = 30;
      await reloadMediaAndRender();
      break;
    case "load-more-tasks":
      state.tasks.limit += 30;
      await reloadTasksAndRender();
      break;
    case "load-more-media":
      state.media.limit += 30;
      await reloadMediaAndRender();
      break;
    case "media-enqueue":
      await doMediaAction(el.dataset.id, "enqueue");
      break;
    case "media-ignore":
      await doMediaAction(el.dataset.id, "ignore");
      break;
    case "set":
      setFormValue(key, value);
      if (key === "translator_backend") {
        resetTranslatorModels();
        renderView(true);
        detectTranslatorModels(false);
      } else {
        renderView(true);
      }
      break;
    case "detect-models":
      await detectTranslatorModels(true);
      break;
    case "logout":
      await logout();
      break;
    case "change-password":
      await changePassword();
      break;
    case "set-text":
      if (key && state.form && !locked(key)) { state.form[key] = value || ""; renderView(true); }
      break;
    case "bump": {
      if (!state.form || locked(key)) break;
      const cur = Number(state.form[key] || 0);
      const delta = Number(el.dataset.delta || 0);
      const step = key === "min_file_size_mb" ? 100 : 1;
      const maxMap = { whisper_cpu_threads: 32, whisper_beam_size: 5, translator_batch_size: 50, min_file_size_mb: 102400, max_concurrent_tasks: 4, task_max_attempts: 10 };
      const minMap = { whisper_cpu_threads: 1, whisper_beam_size: 1, translator_batch_size: 1, min_file_size_mb: 0, max_concurrent_tasks: 1, task_max_attempts: 1 };
      state.form[key] = clamp(cur + delta * step, minMap[key] ?? 0, maxMap[key] ?? 999999);
      renderView(true);
      break;
    }
    case "add-root": {
      if (!state.form) break;
      const value = (state.newRoot || "").trim();
      if (!value) { toast("请输入媒体目录路径", "info"); break; }
      const roots = state.form.media_roots || (state.form.media_roots = []);
      if (roots.includes(value)) { toast("该目录已在列表中", "info"); break; }
      roots.push(value);
      state.newRoot = "";
      updateSaveBar();
      renderView(true);
      break;
    }
    case "remove-root": {
      if (!state.form) break;
      const idx = Number(el.dataset.index);
      if (Array.isArray(state.form.media_roots) && idx >= 0) {
        state.form.media_roots.splice(idx, 1);
        updateSaveBar();
        renderView(true);
      }
      break;
    }
    case "add-exclude": {
      if (!state.form || locked("exclude_patterns")) break;
      let value = (state.newExclude || "").trim().replace(/\\/g, "/");
      if (!value) { toast("请输入要排除的文件夹、文件或通配符", "info"); break; }
      if (value === "/" || value === ".") { toast("不能排除整个根目录", "error"); break; }
      value = value.replace(/\/+$/, "");
      const rules = state.form.exclude_patterns || (state.form.exclude_patterns = []);
      if (rules.some((r) => String(r).toLowerCase() === value.toLowerCase())) { toast("该规则已在列表中", "info"); break; }
      rules.push(value);
      state.newExclude = "";
      updateSaveBar();
      renderView(true);
      break;
    }
    case "remove-exclude": {
      if (!state.form || locked("exclude_patterns")) break;
      const idx = Number(el.dataset.index);
      if (Array.isArray(state.form.exclude_patterns) && idx >= 0) {
        state.form.exclude_patterns.splice(idx, 1);
        updateSaveBar();
        renderView(true);
      }
      break;
    }
    case "reset-form": {
      state.form = deepCloneSettings(state.settingsPayload.settings);
      state.newRoot = "";
      state.newExclude = "";
      state.prepareResult = null;
      state.testResult = null;
      resetTranslatorModels();
      renderView(true);
      detectTranslatorModels(false);
      break;
    }
    case "save-settings":
      await saveSettings();
      break;
    case "prepare-whisper":
      await prepareWhisper();
      break;
    case "unload-whisper":
      await unloadWhisper();
      break;
    case "refresh-engines":
      await refreshEngines();
      break;
    case "test-translate":
      await testTranslate();
      break;
    case "alert-cancel":
      state.confirm = null;
      renderAlert();
      break;
    case "alert-ok": {
      const c = state.confirm;
      state.confirm = null;
      renderAlert();
      if (c && typeof c.run === "function") await c.run();
      break;
    }
    default:
      break;
  }
}

document.addEventListener("click", async (e) => {
  const actionEl = e.target.closest("[data-action]");
  if (actionEl && !actionEl.disabled) {
    e.preventDefault();
    try {
      await handleAction(actionEl.dataset.action, actionEl, e);
    } catch (err) {
      toast(err.message || "操作失败", "error");
    }
    return;
  }
  const dismiss = e.target.closest("[data-dismiss]");
  if (dismiss && e.target === dismiss) {
    if (dismiss.dataset.dismiss === "sheet") closeSheet();
    else if (dismiss.dataset.dismiss === "alert") { state.confirm = null; renderAlert(); }
  }
});

document.addEventListener("input", (e) => {
  const el = e.target;
  if (!(el instanceof HTMLElement)) return;
  if (el.matches("[data-auth-field]")) { state.auth[el.dataset.authField] = el.value; return; }
  if (el.matches("[data-test-text]")) { state.testText = el.value; return; }
  if (el.id === "new-root-input") { state.newRoot = el.value; return; }
  if (el.id === "new-exclude-input") { state.newExclude = el.value; return; }
  if (el.matches("[data-search]")) {
    const which = el.dataset.search;
    if (which === "tasks") { state.tasks.q = el.value; state.tasks.limit = 30; runTaskSearch(); }
    else if (which === "media") { state.media.q = el.value; state.media.limit = 30; runMediaSearch(); }
    return;
  }
  if (el.matches("[data-setting]")) applySettingInput(el);
});

document.addEventListener("change", (e) => {
  const el = e.target;
  if (el instanceof HTMLElement && el.matches("[data-setting]")) applySettingInput(el);
  if (el instanceof HTMLSelectElement && el.dataset.action === "pick-model") {
    if (el.value && state.form && !locked("translator_model")) {
      state.form.translator_model = el.value;
      const input = $id("in-model");
      if (input) input.value = el.value;
      updateSaveBar();
    }
  }
});

document.addEventListener("submit", async (e) => {
  if (e.target instanceof HTMLElement && e.target.id === "auth-form") {
    e.preventDefault();
    await submitAuth();
  }
});

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") {
    if (state.confirm) { state.confirm = null; renderAlert(); }
    else if (state.route.taskId) closeSheet();
    return;
  }
  if ((e.key === "Enter" || e.key === " ") && e.target instanceof HTMLElement && e.target.matches('[role="button"][data-action]')) {
    e.preventDefault();
    e.target.click();
  }
  if (e.key === "Enter" && e.target instanceof HTMLElement && e.target.id === "new-root-input") {
    e.preventDefault();
    const btn = document.querySelector('[data-action="add-root"]');
    if (btn) btn.click();
  }
  if (e.key === "Enter" && e.target instanceof HTMLElement && e.target.id === "new-exclude-input") {
    e.preventDefault();
    const btn = document.querySelector('[data-action="add-exclude"]');
    if (btn) btn.click();
  }
});

window.addEventListener("hashchange", () => { onRouteChange(false); });
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) tick(true);
});

// ------------------------------------------------------------------ bootstrap
function ensureOfflineBar() {
  if ($id("offline-bar")) return;
  const bar = document.createElement("div");
  bar.id = "offline-bar";
  bar.className = "offline-bar hidden";
  bar.innerHTML = `${icon("alert", 15)}<span>与服务的连接已断开，正在自动重试…</span>`;
  const topbar = $id("topbar");
  if (topbar && topbar.parentNode) topbar.parentNode.insertBefore(bar, topbar.nextSibling);
}

let pollTimer = null;

async function init() {
  ensureOfflineBar();
  try { state.theme = localStorage.getItem("subharbor.theme") || "auto"; } catch (err) { state.theme = "auto"; }
  if (!THEMES.includes(state.theme)) state.theme = "auto";
  applyTheme();
  state.route = parseRoute();
  state.ready = false;
  state.loadError = null;
  state.form = null;
  state.testResult = null;
  state.prepareResult = null;
  resetTranslatorModels();
  if (pollTimer) { clearInterval(pollTimer); pollTimer = null; }
  renderShell();
  renderView(false);
  try {
    const st = await api("/api/auth/status");
    applyAuthStatus(st);
  } catch (err) {
    state.loadError = err.message || "无法连接服务";
    renderView(false);
    renderShell();
    return;
  }
  if (authLocked()) {
    state.auth.mode = state.auth.hasUsers ? "login" : "register";
    state.auth.error = "";
    state.auth.busy = false;
    document.body.classList.add("auth-locked");
    renderShell();
    renderView(false);
    return;
  }
  document.body.classList.remove("auth-locked");
  try {
    await Promise.all([loadDashboard(), loadSettings()]);
    state.ready = true;
  } catch (err) {
    if (err.unauthorized) return;
    state.loadError = err.message || "无法连接服务";
    renderView(false);
    renderShell();
    return;
  }
  await onRouteChange(true);
  if (pollTimer) clearInterval(pollTimer);
  pollTimer = setInterval(() => { tick(); }, 2000);
}

init();
