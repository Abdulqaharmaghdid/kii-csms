// Core: API client, state, UI helpers (toast, modal, menu, tables, charts), downloads & printing.
import { applyDocumentLanguage, t } from "./i18n.js";
export const $ = (s, el = document) => el.querySelector(s);
export const $$ = (s, el = document) => [...el.querySelectorAll(s)];
export const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
export const money = v => "$" + Number(v || 0).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
export const num = v => Number(v || 0).toLocaleString();
export const initials = n => (n || "?").split(/\s+/).slice(0, 2).map(w => w[0]).join("").toUpperCase();
export const debounce = (fn, ms = 250) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; };

// ---------------- persistent prefs ----------------
export const prefs = Object.assign({ theme: "plum", density: "comfortable", fs: "normal", collapsed: false, popups: true,
  project: "", approver: null, lang: "en" }, JSON.parse(localStorage.getItem("kii.prefs") || "{}"));
export function savePrefs() {
  localStorage.setItem("kii.prefs", JSON.stringify(prefs));
  const d = document.documentElement; d.dataset.theme = prefs.theme; d.dataset.density = prefs.density; d.dataset.fs = prefs.fs; applyDocumentLanguage();
}

// ---------------- API ----------------
export class ApiError extends Error { constructor(msg, status) { super(msg); this.status = status; } }
// Short-lived cache for GET responses: revisiting a page within the TTL renders
// instantly from memory; any successful write clears everything. Volatile
// polling endpoints (notifications/unread) always hit the network.
const GET_TTL = 20000;
const _getCache = new Map(), _inflight = new Map();
export const api = {
  token: localStorage.getItem("kii.token") || "",
  user: JSON.parse(localStorage.getItem("kii.user") || "null"),
  online: true,
  get isAdmin() { return this.user?.role === "admin"; },
  can(permission) { return this.isAdmin || (this.user?.permissions || []).includes(permission); },
  get hasStaffAccess() { return this.isAdmin || !!(this.user?.permissions || []).length; },
  bust() { _getCache.clear(); },
  async _fetch(url, method, headers, body, raw, path) {
    let r;
    try { r = await fetch(url, { method, headers, body: body !== undefined ? JSON.stringify(body) : undefined }); this.online = true; }
    catch (e) { this.online = false; throw new ApiError("Cannot reach the store server. Check your Wi-Fi connection.", 0); }
    if (r.status === 401 && this.token && !path.startsWith("/auth/login")) { this.clear(); location.hash = "#/login"; throw new ApiError("Your session expired — please sign in again.", 401); }
    if (!r.ok) {
      let msg = r.statusText;
      try { const j = await r.json(); msg = typeof j.detail === "string" ? j.detail : (j.detail || []).map(d => d.msg).join(", ") || msg; } catch (e) {}
      throw new ApiError(msg, r.status);
    }
    return raw ? r.blob() : r.json();
  },
  async req(method, path, body, { raw = false, params } = {}) {
    let url = "/api" + path;
    if (params) {
      const q = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== ""));
      if ([...q].length) url += "?" + q;
    }
    const headers = {};
    if (this.token) headers.Authorization = "Bearer " + this.token;
    if (body !== undefined) headers["Content-Type"] = "application/json";
    const cacheable = method === "GET" && !raw && !path.startsWith("/notifications/unread");
    if (cacheable) {
      const hit = _getCache.get(url);
      if (hit && hit.until > Date.now()) return hit.data;
      let p = _inflight.get(url);
      if (!p) {
        p = this._fetch(url, method, headers, body, raw, path)
          .then(d => { _getCache.set(url, { until: Date.now() + GET_TTL, data: d }); return d; })
          .finally(() => _inflight.delete(url));
        _inflight.set(url, p);
      }
      return p;
    }
    const d = await this._fetch(url, method, headers, body, raw, path);
    if (method !== "GET") this.bust();
    return d;
  },
  get(p, params) { return this.req("GET", p, undefined, { params }); },
  post(p, b = {}) { return this.req("POST", p, b); },
  put(p, b = {}) { return this.req("PUT", p, b); },
  del(p) { return this.req("DELETE", p); },
  blob(p, params) { return this.req("GET", p, undefined, { raw: true, params }); },
  async upload(p, file) {
    const fd = new FormData(); fd.append("file", file);
    const r = await fetch("/api" + p, { method: "POST", headers: this.token ? { Authorization: "Bearer " + this.token } : {}, body: fd });
    if (!r.ok) { let msg = r.statusText; try { msg = (await r.json()).detail || msg; } catch (e) {} throw new ApiError(msg, r.status); }
    this.bust();
    return r.json();
  },
  async login(username, password, remember = true, otp = "") {
    const device = matchMedia("(max-width: 860px)").matches ? "mobile" : "pc";
    const d = await this.post("/auth/login", { username, password, otp, device });
    this.setSession(d.token, d.user, remember);
    return d.user;
  },
  setSession(token, user, remember = true) {
    this.bust();
    this.token = token; this.user = user;
    localStorage.setItem("kii.remember", remember ? "1" : "0");
    if (remember) {
      localStorage.setItem("kii.token", token);
      localStorage.setItem("kii.user", JSON.stringify(user));
      sessionStorage.removeItem("kii.token");
    } else {
      sessionStorage.setItem("kii.token", token);
      sessionStorage.setItem("kii.user", JSON.stringify(user));
      localStorage.removeItem("kii.token");
      localStorage.removeItem("kii.user");
    }
  },
  clear() { this.bust(); this.token = ""; this.user = null; localStorage.removeItem("kii.token"); localStorage.removeItem("kii.user"); localStorage.removeItem("kii.remember"); sessionStorage.removeItem("kii.token"); sessionStorage.removeItem("kii.user"); },
};
if (!api.token && sessionStorage.getItem("kii.token")) {
  api.token = sessionStorage.getItem("kii.token");
  api.user = JSON.parse(sessionStorage.getItem("kii.user") || "null");
}

// ---------------- shared request cart (PC + phone) ----------------
export const cart = {
  lines: JSON.parse(localStorage.getItem("kii.cart") || "[]"),
  save() { localStorage.setItem("kii.cart", JSON.stringify(this.lines)); document.dispatchEvent(new Event("cart")); },
  add(item, qty) {
    const ex = this.lines.find(l => l.id === item.id);
    if (ex) ex.qty = Math.min(ex.qty + qty, item.qty || ex.qty + qty);
    else this.lines.push({ id: item.id, name: item.name, part_number: item.part_number, location: item.location, max: item.qty, unit: item.unit, qty });
    this.save();
  },
  set(id, qty) { const l = this.lines.find(x => x.id === id); if (l) { l.qty = Math.max(1, Math.min(qty, l.max || qty)); this.save(); } },
  remove(id) { this.lines = this.lines.filter(l => l.id !== id); this.save(); },
  clear() { this.lines = []; this.save(); },
  get count() { return this.lines.length; },
  get units() { return this.lines.reduce((a, l) => a + l.qty, 0); },
};

// ---------------- toast ----------------
export function toast(title, body = "", kind = "ok", onClick) {
  const icons = { ok: "check-circle", bad: "alert-circle", warn: "alert", info: "bell-ring" };
  const el = document.createElement("div");
  el.className = "toast " + kind;
  el.innerHTML = `<span class="mdi mdi-${icons[kind] || "information"}"></span><div><b>${esc(title)}</b><div class="muted small">${esc(body)}</div></div>`;
  el.onclick = () => { el.remove(); onClick && onClick(); };
  $("#toasts").appendChild(el);
  setTimeout(() => { el.style.transition = ".3s"; el.style.opacity = "0"; el.style.transform = "translateX(30px)"; setTimeout(() => el.remove(), 300); }, kind === "bad" ? 6000 : 3800);
}
export async function safe(fn, okMsg) {
  try { const r = await fn(); if (okMsg) toast(okMsg); return r; }
  catch (e) { toast(e.status === 0 ? "Offline" : "Something went wrong", e.message, "bad"); return undefined; }
}

// ---------------- modal ----------------
export function modal({ title, icon = "information-outline", color, body = "", wide = false, actions = [], onMount }) {
  return new Promise(resolve => {
    const ov = document.createElement("div");
    ov.className = "overlay";
    ov.innerHTML = `<div class="modal ${wide ? "wide" : ""}" role="dialog" aria-modal="true" aria-label="${esc(title)}">
      <div class="modal-h"><div class="ibadge" style="--c:${color || "var(--primary)"}"><span class="mdi mdi-${icon}"></span></div><h3 class="grow">${esc(title)}</h3>
      <button class="icon-btn" data-x><span class="mdi mdi-close"></span></button></div>
      <div class="modal-b">${body}</div>
      <div class="modal-f">${actions.map((a, i) => `<button class="btn ${a.cls || ""}" data-i="${i}">${a.icon ? `<span class="mdi mdi-${a.icon}"></span>` : ""}${esc(a.label)}</button>`).join("")}</div></div>`;
    const close = v => { ov.remove(); document.removeEventListener("keydown", key); resolve(v); };
    const key = e => { if (e.key === "Escape") close(null); };
    document.addEventListener("keydown", key);
    ov.addEventListener("mousedown", e => { if (e.target === ov) close(null); });
    $("[data-x]", ov).onclick = () => close(null);
    actions.forEach((a, i) => {
      $(`[data-i="${i}"]`, ov).onclick = async () => {
        if (!a.onClick) return close(a.value ?? i);
        const btn = $(`[data-i="${i}"]`, ov); btn.disabled = true;
        try { const r = await a.onClick(ov); if (r !== false) close(r ?? a.value ?? i); } finally { btn.disabled = false; }
      };
    });
    document.body.appendChild(ov);
    onMount && onMount(ov, close);
    setTimeout(() => $("input, select, textarea", $(".modal-b", ov))?.focus(), 50);
  });
}
export const confirmBox = (title, text, { danger = false, ok = "Confirm", icon } = {}) => modal({
  title, icon: icon || (danger ? "alert-outline" : "help-circle-outline"), color: danger ? "var(--bad)" : undefined,
  body: `<p style="margin:0;line-height:1.55">${esc(text)}</p>`,
  actions: [{ label: "Cancel", value: false }, { label: ok, cls: danger ? "bad" : "primary", value: true }],
}).then(v => v === true);
export const promptBox = (title, label, { value = "", placeholder = "", ok = "OK", type = "text", icon = "pencil-outline" } = {}) => modal({
  title, icon, body: field(label, `<input class="input" id="pv" type="${type}" value="${esc(value)}" placeholder="${esc(placeholder)}">`),
  actions: [{ label: "Cancel", value: null }, { label: ok, cls: "primary", onClick: ov => $("#pv", ov).value }],
  onMount: (ov, close) => $("#pv", ov).addEventListener("keydown", e => { if (e.key === "Enter") close($("#pv", ov).value); }),
});
export const field = (label, control, hint = "", cls = "") => `<div class="field ${cls}"><label>${esc(label)}</label>${control}${hint ? `<span class="hint">${esc(hint)}</span>` : ""}</div>`;
export const inp = (id, { type = "text", value = "", ph = "", icon = "", attrs = "" } = {}) => {
  const i = `<input class="input" id="${id}" type="${type}" value="${esc(value)}" placeholder="${esc(ph)}" ${attrs}>`;
  return icon ? `<div class="input-ic"><span class="mdi mdi-${icon}"></span>${i}${type === "password" ? `<button type="button" class="icon-btn eye" data-eye="${id}"><span class="mdi mdi-eye-outline"></span></button>` : ""}</div>` : i;
};
export function bindEyes(root) {
  $$("[data-eye]", root).forEach(b => b.onclick = () => { const i = $("#" + b.dataset.eye, root); i.type = i.type === "password" ? "text" : "password"; b.firstElementChild.className = "mdi mdi-" + (i.type === "password" ? "eye-outline" : "eye-off-outline"); });
}
export const vals = (root, ids) => Object.fromEntries(ids.map(id => { const el = $("#" + id, root); return [id, el.type === "checkbox" ? el.checked : el.value.trim()]; }));

// ---------------- popup menu ----------------
export function popMenu(anchor, items) {
  $$(".menu").forEach(m => m.remove());
  const m = document.createElement("div");
  m.className = "menu";
  m.innerHTML = items.map((it, i) => it === "-" ? `<div class="divider"></div>` : `<button data-i="${i}"><span class="mdi mdi-${it.icon}"></span>${esc(it.label)}</button>`).join("");
  document.body.appendChild(m);
  const r = anchor.getBoundingClientRect();
  m.style.top = Math.min(r.bottom + 6, innerHeight - m.offsetHeight - 10) + "px";
  m.style.left = Math.max(10, Math.min(r.right - m.offsetWidth, innerWidth - m.offsetWidth - 10)) + "px";
  items.forEach((it, i) => it !== "-" && ($(`[data-i="${i}"]`, m).onclick = () => { m.remove(); it.run(); }));
  setTimeout(() => document.addEventListener("mousedown", function h(e) { if (!m.contains(e.target)) { m.remove(); document.removeEventListener("mousedown", h); } }), 0);
}

// ---------------- chips ----------------
export const chip = (text, kind = "") => `<span class="chip ${kind}">${esc(text)}</span>`;
export const statusChip = s => chip(t(`status.${s}`), { pending: "warn", approved: "ok", rejected: "bad", cancelled: "", active: "ok", closed: "", "on hold": "warn" }[s] || "info");
export const stockChip = it => it.qty <= 0 ? chip("Out of stock", "bad") : it.low_stock ? chip("Low stock", "warn") : chip("In stock", "ok");

// ---------------- data table ----------------
// cols: [{k, label, num, render(row), sort:false}]
export function table(el, cols, rows, { onRow, selectedId, empty = "Nothing to show yet", emptyIcon = "package-variant", cards = true } = {}) {
  const st = el._sort || { k: null, dir: 1 };
  const draw = () => {
    let data = rows.slice();
    if (st.k) {
      const col = cols.find(c => c.k === st.k);
      data.sort((a, b) => { const x = col.sortVal ? col.sortVal(a) : a[st.k], y = col.sortVal ? col.sortVal(b) : b[st.k];
        return (typeof x === "number" && typeof y === "number" ? x - y : String(x ?? "").localeCompare(String(y ?? ""), undefined, { numeric: true })) * st.dir; });
    }
    if (!data.length) { el.innerHTML = `<div class="empty"><span class="mdi mdi-${emptyIcon}"></span>${esc(empty)}</div>`; return; }
    el.innerHTML = `<div class="table-wrap"><table class="t ${cards ? "cards" : ""}"><thead><tr>${cols.map(c =>
      `<th class="${c.num ? "num " : ""}${c.sort === false ? "" : "sortable"}" data-k="${c.k}">${esc(c.label)}${st.k === c.k ? ` <span class="mdi mdi-arrow-${st.dir > 0 ? "up" : "down"}"></span>` : ""}</th>`).join("")}</tr></thead>
      <tbody>${data.map((r, i) => `<tr data-i="${i}" class="${onRow ? "click" : ""} ${selectedId != null && r.id === selectedId ? "sel" : ""}">${cols.map(c =>
        ((v) => `<td class="${c.num ? "num" : ""} ${c.strong ? "strong" : ""} ${String(v).replace(/<[^>]*>/g, "").trim() ? "" : "e"}" data-l="${esc(c.label)}" title="${c.render ? "" : esc(r[c.k])}"><span class="tv">${v}</span></td>`)(c.render ? c.render(r) : esc(r[c.k] ?? ""))).join("")}</tr>`).join("")}</tbody></table></div>`;
    $$("th.sortable", el).forEach(th => th.onclick = () => { st.dir = st.k === th.dataset.k ? -st.dir : 1; st.k = th.dataset.k; el._sort = st; draw(); });
    if (onRow) $$("tbody tr", el).forEach(tr => tr.onclick = e => {
      if (e.target.closest("button, a, input")) return;
      $$("tr.sel", el).forEach(x => x.classList.remove("sel")); tr.classList.add("sel"); onRow(data[+tr.dataset.i], tr);
    });
  };
  draw();
}

// ---------------- charts (SVG) ----------------
export function barChart(data, h = 220) {
  const max = Math.max(1, ...data.map(d => d[1]));
  const w = 640, pad = 28, bw = (w - pad * 2) / data.length;
  const ticks = [0, .25, .5, .75, 1].map(t => Math.round(max * t));
  return `<svg viewBox="0 0 ${w} ${h + 30}" width="100%" style="display:block">
    <defs><linearGradient id="bg1" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="var(--accent)"/><stop offset="1" stop-color="var(--primary)"/></linearGradient></defs>
    ${ticks.map(t => { const y = h - (t / max) * (h - 20); return `<line x1="${pad}" x2="${w - 6}" y1="${y}" y2="${y}" stroke="var(--line)" stroke-dasharray="3 4"/><text x="${pad - 8}" y="${y + 4}" font-size="11" text-anchor="end" fill="var(--muted)">${t}</text>`; }).join("")}
    ${data.map((d, i) => { const bh = (d[1] / max) * (h - 20), x = pad + i * bw + bw * .2;
      return `<rect x="${x}" y="${h - bh}" width="${bw * .6}" height="${Math.max(bh, 0)}" rx="6" fill="url(#bg1)"><title>${esc(d[0])}: ${d[1]}</title></rect>
      ${i % 2 === 0 ? `<text x="${x + bw * .3}" y="${h + 18}" font-size="10.5" text-anchor="middle" fill="var(--muted)">${esc(d[0])}</text>` : ""}`; }).join("")}
  </svg>`;
}
export const PALETTE = ["#0044D8", "#A6CE39", "#1E9E6A", "#2F7DD1", "#D9534F", "#8E6BBF", "#017E84", "#E07B39"];
export function donut(data, size = 190) {
  const total = data.reduce((a, d) => a + d[1], 0) || 1; let acc = 0; const r = 70, c = 2 * Math.PI * r;
  const arcs = data.map((d, i) => { const frac = d[1] / total, s = `<circle r="${r}" cx="95" cy="95" fill="none" stroke="${PALETTE[i % 8]}" stroke-width="26"
    stroke-dasharray="${frac * c} ${c}" stroke-dashoffset="${-acc * c}" transform="rotate(-90 95 95)"><title>${esc(d[0])}: ${d[1]}</title></circle>`; acc += frac; return s; }).join("");
  return `<div class="row wrap" style="gap:22px"><svg viewBox="0 0 190 190" width="${size}" height="${size}">${arcs}
    <text x="95" y="92" text-anchor="middle" font-size="26" font-weight="800" fill="var(--text)">${num(total)}</text><text x="95" y="114" text-anchor="middle" font-size="11" fill="var(--muted)">units</text></svg>
    <div class="legend grow">${data.map((d, i) => `<div><i style="background:${PALETTE[i % 8]}"></i>${esc(d[0])} <span class="muted">· ${num(d[1])} (${Math.round(d[1] / total * 100)}%)</span></div>`).join("")}</div></div>`;
}

// ---------------- downloads, exports & printing ----------------
export async function download(path, filename, params) {
  const b = await safe(() => api.blob(path, params));
  if (!b) return;
  const a = document.createElement("a"); a.href = URL.createObjectURL(b); a.download = filename; document.body.appendChild(a); a.click();
  setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1500);
  toast("Downloaded", filename);
}
export function printTable(title, headers, rows, totals = []) {
  const w = window.open("", "_blank");
  if (!w) return toast("Pop-up blocked", "Allow pop-ups to print", "warn");
  w.document.write(`<!doctype html><html><head><title>${esc(title)}</title><style>
    body{font-family:Segoe UI,Arial,sans-serif;color:#172033;margin:28px} .hd{display:flex;align-items:center;gap:16px;border-bottom:3px solid #A6CE39;padding-bottom:12px;margin-bottom:16px}
    .hd img{width:150px;max-width:34vw;height:auto} h1{font-size:20px;margin:0} small{color:#667085} table{width:100%;border-collapse:collapse;font-size:12px}
    th{background:#0044D8;color:#fff;text-align:left;padding:7px} td{padding:6px 7px;border-bottom:1px solid #E3E8F2} tr:nth-child(even) td{background:#F7F9FD}
    .tot{margin-top:14px;font-weight:600} .ft{margin-top:24px;color:#776C80;font-size:11px}</style></head><body>
    <div class="hd"><img src="${location.origin}/img/kii-logo-wide.png" alt="Kurdistan Innovation Institute"><div><h1>${esc(title)}</h1><small>Kurdistan Innovation Institute · Central Store · ${new Date().toLocaleString()}</small></div></div>
    <table><thead><tr>${headers.map(h => `<th>${esc(h)}</th>`).join("")}</tr></thead><tbody>${rows.map(r => `<tr>${r.map(c => `<td>${esc(c)}</td>`).join("")}</tr>`).join("")}</tbody></table>
    ${totals.map(t => `<div class="tot">${esc(t)}</div>`).join("")}<div class="ft">Printed by ${esc(api.user?.full_name || "")}</div>
    </body></html>`);
  w.document.close();
  w.onload = () => setTimeout(() => w.print(), 300);
}
export function exportMenu(btn, endpoint, base, paramsFn = () => ({}), printFn) {
  popMenu(btn, [
    { icon: "file-pdf-box", label: "PDF document", run: () => download(endpoint, base + ".pdf", { fmt: "pdf", ...paramsFn() }) },
    { icon: "microsoft-excel", label: "Excel workbook (.xlsx)", run: () => download(endpoint, base + ".xlsx", { fmt: "xlsx", ...paramsFn() }) },
    { icon: "file-delimited-outline", label: "CSV file", run: () => download(endpoint, base + ".csv", { fmt: "csv", ...paramsFn() }) },
    ...(printFn ? ["-", { icon: "printer-outline", label: "Print", run: printFn }] : []),
  ]);
}
export async function blobUrl(path) { const b = await api.blob(path); return URL.createObjectURL(b); }
export const vibrate = (ms = 25) => navigator.vibrate?.(ms);
