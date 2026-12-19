// App bootstrap: router, authentication views, desktop + mobile shells, live notifications.
import { $, $$, api, bindEyes, cart, debounce, esc, field, initials, inp, modal, popMenu, prefs, safe, savePrefs, toast, vals } from "./core.js";
import { PAGES } from "./pages.js";
import { MOBILE } from "./mobile.js";
import { SIMPLE } from "./simple.js";
import { LANGS, setLanguage, t } from "./i18n.js";

const app = $("#app");
const mq = matchMedia("(max-width: 860px)");
const QUESTIONS = ["What is the name of your first school?", "What city were you born in?", "What is your favourite teacher's name?",
  "What was the name of your first pet?", "What is your mother's maiden name?"];
const NAV = [
  ["nav.main", "dashboard", "nav.dashboard", "view-dashboard-outline"],
  ["nav.main", "inventory", "nav.inventory", "package-variant-closed"],
  ["nav.main", "add-item", "nav.addItem", "plus-box-outline"],
  ["nav.main", "categories", "nav.categories", "shape-outline"],
  ["nav.requests", "request", "nav.requestItems", "cart-plus"],
  ["nav.requests", "requests", "nav.requestsPage", "clipboard-check-outline"],
  ["nav.requests", "projects", "nav.projects", "briefcase-outline"],
  ["nav.requests", "history", "nav.history", "history"],
  ["nav.administration", "users", "nav.users", "account-group-outline"],
  ["nav.administration", "notifications", "nav.notifications", "bell-outline"],
  ["nav.system", "settings", "nav.settings", "cog-outline"],
  ["nav.system", "account", "nav.account", "account-circle-outline"],
  ["nav.system", "about", "nav.about", "information-outline"],
];
const USER_NAV = [
  ["nav.actions", "dashboard", "nav.home", "home-variant-outline"],
  ["nav.actions", "scan", "nav.scan", "qrcode-scan"],
  ["nav.actions", "request", "nav.requestItem", "cart-plus"],
  ["nav.actions", "return", "nav.returnItem", "keyboard-return"],
  ["nav.activity", "status", "nav.myActivity", "clipboard-text-outline"],
  ["nav.activity", "notifications", "nav.notifications", "bell-outline"],
  ["nav.system", "account", "nav.account", "account-circle-outline"],
  ["nav.system", "settings", "nav.settings", "cog-outline"],
];
const ROUTE_PERMISSION = { "add-item": "inventory", inventory: "inventory", categories: "inventory", projects: "projects", requests: "approvals", users: "accounts", history: "history" };
const ROUTE_TITLE_KEYS = {
  dashboard: "nav.dashboard", inventory: "nav.inventory", "add-item": "nav.addItem", categories: "nav.categories",
  request: "nav.requestItems", requests: "nav.requestsPage", projects: "nav.projects", history: "nav.history",
  users: "nav.users", notifications: "nav.notifications", settings: "nav.settings", account: "nav.account", about: "nav.about",
  return: "nav.returnItem", status: "nav.myActivity", scan: "nav.scan", cart: "nav.cart", more: "nav.more",
};
export const state = { unread: 0, pending: 0, latestId: null, current: null, info: null };

function pageTitle(page, route) {
  if (!ROUTE_TITLE_KEYS[route]) return page.title;
  if (route === "request" && !api.isAdmin) return t("nav.requestItem");
  if (route === "dashboard" && !api.isAdmin) return t("nav.home");
  return t(ROUTE_TITLE_KEYS[route]);
}

// ---------------- router ----------------
function parse() { const [path, qs] = location.hash.replace(/^#\/?/, "").split("?"); return { route: path || "", params: Object.fromEntries(new URLSearchParams(qs || "")) }; }
export function go(route, params) { const q = params ? "?" + new URLSearchParams(params) : ""; const h = "#/" + route + q; if (location.hash === h) { api.bust(); render(); } else location.hash = h; }
window.addEventListener("hashchange", () => render());
mq.addEventListener("change", () => { shellMode = null; render(); });
document.addEventListener("language", () => { shellMode = null; render(); });

// Warm a route's API endpoints before the user clicks, so navigation feels instant.
const PREFETCH = {
  inventory: [["/categories"], ["/items"]],
  "add-item": [["/categories"]],
  categories: [["/categories"]],
  request: [["/categories"], ["/auth/admins"], ["/projects"], ["/items"]],
  requests: [],
  projects: [["/projects"]],
  history: [["/history/requests"]],
  users: [["/users"]],
  notifications: [["/notifications"]],
  settings: [["/server-info"]],
  account: [["/auth/me"]],
  status: [["/requests", { scope: "all" }]],
  return: [["/projects"]],
};
function warm(route) {
  const spec = route === "dashboard"
    ? [["/dashboard"], ...(mq.matches ? [["/requests", { scope: api.isAdmin ? "pending" : "all" }]] : [])]
    : route === "requests"
      ? [["/requests", { scope: api.hasStaffAccess ? "pending" : "all" }]]
      : PREFETCH[route];
  (spec || []).forEach(([p, params]) => api.get(p, params).catch(() => {}));
}
const warmLink = e => { const a = e.target?.closest?.("a[href^='#/']"); if (a) warm(a.getAttribute("href").slice(2).split("?")[0]); };
document.addEventListener("pointerover", warmLink);
document.addEventListener("pointerdown", warmLink);
document.addEventListener("focusin", warmLink);

// Skeleton placeholders shown while a page waits for its first data paint.
let renderSeq = 0;
function skeletonFor(route, hasHead) {
  const lines = n => Array.from({ length: n }, () => `<div class="sk sk-line"></div>`).join("");
  if (route === "dashboard" && !hasHead) return `<div class="sk sk-hero"></div><div class="sk-kpis">${"<div class='sk sk-kpi'></div>".repeat(5)}</div><div class="sk-grid">${"<div class='sk sk-card'></div>".repeat(4)}</div>`;
  if (["request", "add-item", "settings", "account", "return", "scan", "about", "more", "cart"].includes(route)) return lines(6);
  return (hasHead ? "" : `<div class="sk sk-head"></div><div class="sk sk-bar"></div>`) + lines(8);
}

let shellMode = null, timer = null;
function render() {
  const seq = ++renderSeq;
  const { route, params } = parse();
  const authRoutes = { "": welcome, welcome, login, register, forgot };
  if (!api.token) { shellMode = null; stopPolling(); (authRoutes[route] || welcome)(params); return; }
  if (route in authRoutes) return go("dashboard");
  if (api.user?.must_change_password && route !== "account") return go("account");
  const simpleRoutes = new Set(["dashboard", "scan", "request", "return", "status", "notifications", "account", "settings", "about", "more"]);
  const neededPermission = ROUTE_PERMISSION[route];
  if (!api.isAdmin && !simpleRoutes.has(route) && (!neededPermission || !api.can(neededPermission))) return go("dashboard");
  const mobile = mq.matches;
  if (shellMode !== (mobile ? "m" : "d")) { shellMode = mobile ? "m" : "d"; mobile ? buildMobileShell() : buildDesktopShell(); startPolling(); }
  const page = (!api.hasStaffAccess && SIMPLE[route]) || (mobile && MOBILE[route]) || PAGES[route] || SIMPLE[route] || PAGES.dashboard;
  if (page.admin && !api.can(neededPermission || "accounts")) return go("dashboard");
  state.current = route;
  const host = mobile ? $(".m-body") : $(".content");
  host.innerHTML = `<div class="page"></div>`; host.scrollTop = 0; scrollTo(0, 0);
  const el = host.firstElementChild;
  setTimeout(() => {
    if (seq !== renderSeq) return;
    const body = el.querySelector(".body");
    if (body && !body.childElementCount) body.innerHTML = skeletonFor(route, true);
    else if (!el.childElementCount) el.innerHTML = skeletonFor(route, false);
  }, 140);
  const ctx = { params, go, mobile, refresh: render, state, logout };
  if (mobile) {
    $("#m-title").textContent = pageTitle(page, route);
    $$(".m-nav a").forEach(a => a.classList.toggle("on", a.dataset.r === (page.tab || route)));
    $("#m-back").classList.toggle("hidden", !page.back);
  } else {
    $("#crumb").innerHTML = `KII Central Store › <b>${esc(pageTitle(page, route))}</b>`;
    $$(".nav a").forEach(a => a.classList.toggle("on", a.dataset.r === (page.nav || route)));
    $("#undo").disabled = history.length < 2;
  }
  Promise.resolve(page.render(el, ctx)).catch(e => { el.innerHTML = `<div class="empty"><span class="mdi mdi-cloud-alert"></span>${esc(e.message)}</div>`; });
}

// ---------------- onboarding, offline warning and PWA install ----------------
let deferredInstall = null;
window.addEventListener("beforeinstallprompt", e => { e.preventDefault(); deferredInstall = e; document.dispatchEvent(new Event("pwa-install")); });
window.kiiPromptInstall = null;
export function isIOSDevice() {
  return /iPad|iPhone|iPod/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
}
export function isStandaloneApp() {
  return navigator.standalone === true || matchMedia("(display-mode: standalone)").matches;
}
export function showIOSInstallInstructions() {
  const steps = [
    ["export-variant", "1", t("settings.iosStep1")],
    ["plus-box-outline", "2", t("settings.iosStep2")],
    ["check-circle-outline", "3", t("settings.iosStep3")],
  ];
  modal({ title: t("settings.iosInstallTitle"), icon: "apple", color: "var(--primary)", wide: true,
    body: `<div class="onboard ios-install-guide">${steps.map(([ic, n, d]) => `<div class="onboard-step"><b>${n}</b><span class="mdi mdi-${ic}"></span><p>${d}</p></div>`).join("")}</div>
      <p class="muted small center" style="margin:12px 0 0">${t("settings.iosInstallNote")}</p>`,
    actions: [{ label: t("simple.done"), cls: "primary" }],
  });
  return true;
}
export async function promptInstall() {
  if (isIOSDevice()) {
    if (isStandaloneApp()) toast(t("feature.pwaInstall"), t("settings.iosInstalled"), "ok");
    else showIOSInstallInstructions();
    return true;
  }
  if (deferredInstall) { deferredInstall.prompt(); await deferredInstall.userChoice.catch(() => null); deferredInstall = null; return true; }
  toast(t("feature.pwaInstall"), t("feature.pwaUnavailable"), "info");
  return false;
}
window.kiiPromptInstall = promptInstall;
function showOnboarding() {
  if (!api.user || localStorage.getItem(`kii.onboarded.${api.user.id}`)) return;
  localStorage.setItem(`kii.onboarded.${api.user.id}`, "1");
  const steps = [
    ["qrcode-scan", "1", t("onboard.scan")],
    ["numeric-2-circle-outline", "2", t("onboard.qty")],
    ["send-check-outline", "3", t("onboard.send")],
  ];
  modal({ title: t("onboard.title"), icon: "hand-wave-outline", color: "var(--accent)", body: `<div class="onboard">${steps.map(([ic, n, d]) =>
    `<div class="onboard-step"><b>${n}</b><span class="mdi mdi-${ic}"></span><p>${d}</p></div>`).join("")}</div>
    <button class="btn gold lg block" id="ob-install" style="margin-top:12px"><span class="mdi mdi-cellphone-arrow-down"></span>${t("simple.install")}</button>`,
    actions: [{ label: t("simple.done"), cls: "primary" }],
    onMount: ov => { $("#ob-install", ov).onclick = promptInstall; const first = $(".onboard-step", ov); first?.focus?.(); },
  });
}
window.addEventListener("offline", () => toast(t("simple.offlineTitle"), t("simple.offlineBody"), "warn"));
window.addEventListener("online", () => toast(t("common.online"), location.host, "ok"));

// ---------------- auth views ----------------
function authFrame(inner) {
  app.innerHTML = `<div class="auth" style="--wp:url('../img/kiiwp.png')"><label class="auth-lang"><span class="mdi mdi-translate"></span><select id="lang" class="input" aria-label="${t("common.language")}">${LANGS.map(([v, n]) => `<option value="${v}" ${prefs.lang === v ? "selected" : ""}>${n}</option>`).join("")}</select></label>${inner}<div class="auth-foot">© Kurdistan Innovation Institute ${new Date().getFullYear()} · Central Store v3</div></div>`;
  bindEyes(app);
  $("#lang").onchange = e => { setLanguage(e.target.value); prefs.lang = e.target.value; savePrefs(); render(); };
}
function welcome() {
  authFrame(`<div class="welcome"><img class="logo-wide" src="img/kii-logo-wide.png" alt="Kurdistan Innovation Institute">
    <h1>${t("auth.welcomeTitle")}</h1><h2>${t("auth.systemTitle")}</h2>
    <p>${t("auth.tagline")}</p>
    <div class="row wrap" style="justify-content:center;gap:14px">
      <a class="btn gold lg" href="#/login"><span class="mdi mdi-login"></span>${t("auth.login")}</a>
      <a class="btn lg" href="#/register"><span class="mdi mdi-account-plus-outline"></span>${t("auth.register")}</a></div></div>`);
}
function login() {
  authFrame(`<form class="auth-card" id="f" autocomplete="on">
    <a href="#/welcome" class="icon-btn"><span class="mdi mdi-arrow-left"></span></a>
    <img class="logo logo-wide-card" src="img/kii-logo-wide.png" alt="Kurdistan Innovation Institute"><h2>${t("auth.signIn")}</h2><div class="sub">${t("auth.signInSub")}</div>
    <div class="col">${field(t("auth.emailOrUsername"), inp("u", { ph: "name@kii.krd", icon: "email-outline", attrs: 'autocomplete="username" autocapitalize="off" required' }), t("auth.emailHint"))}
    ${field(t("auth.password"), inp("p", { type: "password", ph: t("auth.password"), icon: "lock-outline", attrs: 'autocomplete="current-password" required' }), t("auth.passwordHint"))}
    <details class="otp-details"><summary><span class="mdi mdi-shield-key-outline"></span>${t("auth.otp")}</summary><div class="field">${inp("otp", { ph: "123456", icon: "shield-key-outline", attrs: 'inputmode="numeric" autocomplete="one-time-code"' })}<div class="hint">${t("auth.otpHint")}</div></div></details>
    <div class="row"><label class="check"><input type="checkbox" id="rem" checked>${t("auth.rememberMe")}</label><a class="right" href="#/forgot"><b>${t("auth.forgot")}</b></a></div>
    <button class="btn primary lg block" id="go"><span class="mdi mdi-login"></span>${t("auth.signIn")}</button>
    <div class="center muted">${t("auth.newHere")} <a href="#/register"><b>${t("auth.createAccount")}</b></a></div></div></form>`);
  const last = localStorage.getItem("kii.lastuser"); if (last) { $("#u").value = last; $("#p").focus(); } else $("#u").focus();
  $("#f").onsubmit = async e => {
    e.preventDefault(); const b = $("#go"), who = $("#u").value.trim(); b.disabled = true; b.innerHTML = `<span class="mdi mdi-loading mdi-spin"></span>${t("auth.signingIn")}`;
    try {
      const u = await api.login(who, $("#p").value, $("#rem").checked, $("#otp").value.trim());
      localStorage.setItem("kii.lastuser", who);
      if (u.language && u.language !== prefs.lang) { prefs.lang = u.language; savePrefs(); setLanguage(u.language); }
      toast(t("auth.welcomeUser", { name: u.full_name.split(" ")[0] }), u.role === "admin" ? t("auth.administrator") : t("auth.storeUser"));
      setTimeout(showOnboarding, 350);
      if (u.must_change_password) {
        toast(t("auth.passwordChangeRequired"), t("auth.passwordChangeMessage"), "warn");
        go("account");
      } else go("dashboard");
    } catch (err) { toast(t("auth.signInFailed"), err.message, "bad"); b.disabled = false; b.innerHTML = `<span class="mdi mdi-login"></span>${t("auth.signIn")}`; }
  };
}
function register() {
  authFrame(`<form class="auth-card wide" id="f"><a href="#/welcome" class="icon-btn"><span class="mdi mdi-arrow-left"></span></a>
    <img class="logo logo-wide-card" src="img/kii-logo-wide.png" alt="Kurdistan Innovation Institute"><h2>${t("auth.createAccount")}</h2><div class="sub">${t("auth.registerSub")}</div>
    <div class="grid2">${field(t("auth.fullName"), inp("full_name", { ph: "e.g. Karwan Omar", icon: "account-outline", attrs: "required" }))}
    ${field(t("auth.email"), inp("username", { type: "email", ph: "name@kii.krd", icon: "email-outline", attrs: "required autocapitalize=off" }))}
    ${field(t("auth.password") + " *", inp("password", { type: "password", ph: "At least 8 characters, letters and numbers", icon: "lock-outline", attrs: "required minlength=8" }))}
    ${field(t("auth.confirmPassword"), inp("password2", { type: "password", ph: "Repeat password", icon: "lock-check-outline", attrs: "required" }))}
    ${field(t("auth.department"), inp("department", { ph: "e.g. Robotics Lab", icon: "domain" }))}
    ${field(t("auth.phone"), inp("phone", { type: "tel", ph: "07xx xxx xxxx", icon: "phone-outline" }))}
    ${field(t("auth.recoveryQuestion"), `<select class="input" id="recovery_question">${QUESTIONS.map(q => `<option>${q}</option>`).join("")}</select>`, "", "span2")}
    ${field(t("auth.recoveryAnswer"), inp("recovery_answer", { ph: "Used if you forget your password", icon: "shield-key-outline", attrs: "required" }), "", "span2")}</div>
    <button class="btn primary lg block" style="margin-top:18px"><span class="mdi mdi-account-plus"></span>${t("auth.register")}</button>
    <div class="center muted" style="margin-top:12px">${t("auth.alreadyAccount")} <a href="#/login"><b>${t("auth.signIn")}</b></a></div></form>`);
  $("#f").onsubmit = async e => {
    e.preventDefault();
    const v = vals(app, ["full_name", "username", "password", "password2", "department", "phone", "recovery_question", "recovery_answer"]);
    if (v.password !== v.password2) return toast(t("auth.passwordsNoMatch"), "", "bad");
    delete v.password2;
    const r = await safe(() => api.post("/auth/register", v));
    if (r) { await modal({ title: t("auth.registrationReceived"), icon: "check-decagram", color: "var(--ok)", body: `<p>${esc(r.message)}</p>`, actions: [{ label: t("auth.goToSignIn"), cls: "primary" }] }); go("login"); }
  };
}
async function forgot() {
  authFrame(`<form class="auth-card" id="f"><a href="#/login" class="icon-btn"><span class="mdi mdi-arrow-left"></span></a>
    <img class="logo logo-wide-card" src="img/kii-logo-wide.png" alt="Kurdistan Innovation Institute"><h2>${t("auth.forgot").replace("?", "")}</h2><div class="sub">${t("auth.forgotSub")}</div>
    <div class="col">${field(t("auth.email").replace(" *", ""), inp("username", { ph: "name@kii.krd", icon: "email-outline", attrs: "required" }))}
    ${field(t("auth.recoveryQuestion"), `<select class="input" id="recovery_question">${QUESTIONS.map(q => `<option>${q}</option>`).join("")}</select>`)}
    ${field(t("auth.answer"), inp("recovery_answer", { icon: "shield-key-outline", attrs: "required" }))}
    ${field(t("auth.sendToAdmin"), `<select class="input" id="admin_id"></select>`)}
    ${field(t("auth.noteOptional"), inp("note", { ph: "e.g. please call me", icon: "note-text-outline" }))}
    <button class="btn primary lg block"><span class="mdi mdi-send"></span>${t("auth.sendReset")}</button></div></form>`);
  const admins = await safe(() => api.get("/auth/admins")) || [];
  $("#admin_id").innerHTML = admins.map(a => `<option value="${a.id}">${esc(a.full_name)}</option>`).join("");
  $("#f").onsubmit = async e => {
    e.preventDefault();
    const v = vals(app, ["username", "recovery_question", "recovery_answer", "admin_id", "note"]); v.admin_id = +v.admin_id;
    const r = await safe(() => api.post("/auth/forgot", v));
    if (r) { await modal({ title: t("auth.requestSent"), icon: "email-check-outline", color: "var(--ok)", body: `<p>${esc(r.message || "Your administrator has been notified.")}</p>`, actions: [{ label: t("auth.backToSignIn"), cls: "primary" }] }); go("login"); }
  };
}

// ---------------- desktop shell ----------------
function navHtml() {
  let sec = "", html = "";
  const items = api.hasStaffAccess ? NAV : USER_NAV;
  for (const [s, r, labelKey, ic, admin] of items) {
    if (admin && !api.isAdmin) continue;
    const needed = ROUTE_PERMISSION[r];
    if (needed && !api.can(needed)) continue;
    if (s !== sec) { html += `<h6>${t(s)}</h6>`; sec = s; }
    const label = t(labelKey);
    html += `<a href="#/${r}" data-r="${r}" title="${esc(label)}"><span class="mdi mdi-${ic}"></span><span class="nav-text">${esc(label)}</span><b class="badge hidden" data-badge="${r}"></b></a>`;
  }
  return html;
}
function buildDesktopShell() {
  const u = api.user;
  app.innerHTML = `<div class="shell ${prefs.collapsed ? "collapsed" : ""}">
    <aside class="side"><div class="brand"><img src="img/kiilogo.png" alt="KII emblem"><div><b>KII Central Store</b><small>STORE MANAGEMENT</small></div></div>
      <nav class="nav">${navHtml()}</nav>
      <div class="me"><div class="avatar">${initials(u.full_name)}</div><div class="grow" style="min-width:0"><b>${esc(u.full_name)}</b><small>${u.role === "admin" ? t("auth.administrator").toUpperCase() : t("auth.storeUser").toUpperCase()}</small></div>
      <button class="icon-btn" id="lo" title="${t("common.logout")}" style="color:var(--side-text)"><span class="mdi mdi-logout"></span></button></div></aside>
    <section class="main"><header class="top">
      <button class="icon-btn" id="tog" title="Collapse sidebar"><span class="mdi mdi-menu"></span></button>
      <button class="icon-btn" id="undo" title="Back (Alt+←)"><span class="mdi mdi-undo"></span></button>
      <button class="icon-btn" id="redo" title="Forward (Alt+→)"><span class="mdi mdi-redo"></span></button>
      <div class="crumbs" id="crumb"></div>
      ${api.isAdmin ? `<div class="input-ic gsearch"><span class="mdi mdi-magnify"></span><input class="input" id="gs" placeholder="Search items…  (Ctrl+K)"></div>` : ""}
      <div class="srv" id="srv" title="Server connection"><i></i><span>${t("common.online")}</span></div>
      <button class="icon-btn" id="fs" title="Full screen (F11)"><span class="mdi mdi-fullscreen"></span></button>
      <button class="icon-btn" id="bell" title="Notifications"><span class="mdi mdi-bell-outline"></span><b class="dot hidden" id="bdot"></b></button>
      <button class="icon-btn" id="um" style="width:auto;padding:0 4px"><div class="avatar" style="width:34px;height:34px">${initials(u.full_name)}</div></button>
    </header><main class="content"></main></section></div>`;
  $("#tog").onclick = () => { prefs.collapsed = !prefs.collapsed; savePrefs(); $(".shell").classList.toggle("collapsed", prefs.collapsed); };
  $("#undo").onclick = () => history.back();
  $("#redo").onclick = () => history.forward();
  $("#lo").onclick = logout;
  $("#bell").onclick = () => go("notifications");
  $("#fs").onclick = toggleFull;
  $("#um").onclick = e => popMenu(e.currentTarget, [
    { icon: "account-circle-outline", label: t("nav.account"), run: () => go("account") },
    { icon: "cog-outline", label: t("nav.settings"), run: () => go("settings") },
    { icon: "information-outline", label: t("nav.about"), run: () => go("about") }, "-",
    { icon: "logout", label: t("common.logout"), run: logout }]);
  $("#gs")?.addEventListener("keydown", e => { if (e.key === "Enter") go("inventory", { q: e.target.value.trim() }); });
}
function toggleFull() { document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen?.().catch(() => {}); }
document.addEventListener("fullscreenchange", () => { const b = $("#fs .mdi"); if (b) b.className = "mdi mdi-" + (document.fullscreenElement ? "fullscreen-exit" : "fullscreen"); });
document.addEventListener("keydown", e => {
  if (!api.token) return;
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); $("#gs")?.focus(); }
  if (e.key === "F5" && !e.ctrlKey) { e.preventDefault(); api.bust(); render(); }
  if ((e.ctrlKey || e.metaKey) && !e.target.closest("input, textarea")) {
    if (e.key.toLowerCase() === "z" && !e.shiftKey) { e.preventDefault(); history.back(); }
    if (e.key.toLowerCase() === "y" || (e.key.toLowerCase() === "z" && e.shiftKey)) { e.preventDefault(); history.forward(); }
  }
});

// ---------------- mobile shell ----------------
function buildMobileShell() {
  const nav = api.hasStaffAccess ? `
      <a href="#/dashboard" data-r="dashboard"><span class="mdi mdi-home-variant-outline"></span><span class="nav-label">${t("nav.home")}</span></a>
      <a href="#/requests" data-r="requests"><span class="mdi mdi-clipboard-text-outline"></span><span class="nav-label">${t("nav.approvals")}</span><b class="dot hidden" data-mbadge="requests"></b></a>
      <a href="#/scan" data-r="scan" class="fab" aria-label="${t("nav.scan")}"><span class="mdi mdi-qrcode-scan"></span></a>
      <a href="#/cart" data-r="cart"><span class="mdi mdi-cart-outline"></span><span class="nav-label">${t("nav.cart")}</span><b class="dot hidden" id="cdot"></b></a>
      <a href="#/more" data-r="more"><span class="mdi mdi-dots-grid"></span><span class="nav-label">${t("nav.more")}</span></a>` : `
      <a href="#/dashboard" data-r="dashboard"><span class="mdi mdi-home-variant-outline"></span><span class="nav-label">${t("nav.home")}</span></a>
      <a href="#/status" data-r="requests"><span class="mdi mdi-clipboard-text-outline"></span><span class="nav-label">${t("nav.status")}</span><b class="dot hidden" data-mbadge="requests"></b></a>
      <a href="#/scan" data-r="scan" class="fab" aria-label="${t("nav.scan")}"><span class="mdi mdi-qrcode-scan"></span></a>
      <a href="#/return" data-r="return"><span class="mdi mdi-keyboard-return"></span><span class="nav-label">${t("simple.return")}</span></a>
      <a href="#/more" data-r="more"><span class="mdi mdi-dots-grid"></span><span class="nav-label">${t("nav.more")}</span></a>`;
  app.innerHTML = `<div class="m-shell"><header class="m-top">
      <button class="icon-btn hidden" id="m-back"><span class="mdi mdi-arrow-left"></span></button>
      <img src="img/kiilogo.png" id="m-logo" alt="KII emblem"><div class="grow"><b id="m-title">KII Store</b><small>CENTRAL STORE</small></div>
      <button class="icon-btn" id="m-bell"><span class="mdi mdi-bell-outline"></span><b class="dot hidden" id="bdot"></b></button></header>
    <main class="m-body"></main>
    <nav class="m-nav">${nav}</nav></div>`;
  $("#m-back").onclick = () => history.back();
  $("#m-bell").onclick = () => go("notifications");
  updateCartDot();
}
function updateCartDot() { const d = $("#cdot"); if (d) { d.textContent = cart.count; d.classList.toggle("hidden", !cart.count); } }
document.addEventListener("cart", updateCartDot);

// ---------------- live notifications ----------------
function startPolling() { stopPolling(); poll(true); timer = setInterval(() => poll(false), 8000); }
function stopPolling() { clearInterval(timer); timer = null; state.latestId = null; }
async function poll(initial) {
  if (!api.token || api.user?.must_change_password) return;
  let d;
  try { d = await api.get("/notifications/unread"); setOnline(true); } catch (e) { setOnline(false); return; }
  state.unread = d.count; state.pending = d.pending_requests;
  const dot = $("#bdot"); if (dot) { dot.textContent = d.count > 99 ? "99+" : d.count; dot.classList.toggle("hidden", !d.count); }
  const nb = $('[data-badge="notifications"]'); if (nb) { nb.textContent = d.count; nb.classList.toggle("hidden", !d.count); }
  const rb = $('[data-badge="requests"]'); if (rb) { rb.textContent = d.pending_requests; rb.classList.toggle("hidden", !d.pending_requests); }
  const mb = $('[data-mbadge="requests"]'); if (mb) { mb.textContent = d.pending_requests; mb.classList.toggle("hidden", !d.pending_requests); }
  if (!initial && state.latestId !== null && d.latest_id > state.latestId && d.latest) {
    if (prefs.popups) toast(d.latest.title, d.latest.body.split("\n")[0], "info", () => go(d.latest.ref_type === "request" ? (api.can("approvals") ? "requests" : "status") : "notifications"));
    if (document.hidden && "Notification" in window && Notification.permission === "granted") new Notification(d.latest.title, { body: d.latest.body, icon: "img/icon-192.png" });
    if (["dashboard", "requests", "notifications", "home"].includes(state.current) && !$(".overlay") && !$(".sheet")) { api.bust(); render(); }
  }
  state.latestId = d.latest_id;
}
function setOnline(ok) { const s = $("#srv"); if (s) { s.classList.toggle("off", !ok); s.lastElementChild.textContent = ok ? location.host : t("common.offline"); } }

export async function logout() {
  if (!(await modal({ title: t("common.logout"), icon: "logout", body: `<p>${t("common.logoutConfirm")}</p>`, actions: [{ label: t("common.cancel"), value: false }, { label: t("common.logout"), cls: "primary", value: true }] }))) return;
  api.clear(); stopPolling(); shellMode = null; toast(t("common.signedOut"), t("common.seeYouSoon")); go("login");
}

// refresh the cached profile & start
(async () => {
  if (api.token) {
    try {
      api.user = await api.get("/auth/me");
      if (api.user.language && api.user.language !== prefs.lang) { prefs.lang = api.user.language; savePrefs(); setLanguage(api.user.language); }
      setTimeout(showOnboarding, 600);
      if (localStorage.getItem("kii.remember") !== "0" && localStorage.getItem("kii.token")) localStorage.setItem("kii.user", JSON.stringify(api.user));
    } catch (e) { if (e.status === 401) api.clear(); }
  }
  render();
  if ("serviceWorker" in navigator && (location.protocol === "https:" || location.hostname === "localhost")) navigator.serviceWorker.register("/sw.js").catch(() => {});
})();
