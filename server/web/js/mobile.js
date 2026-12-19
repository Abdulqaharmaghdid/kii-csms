// Phone-specific screens: home, scanner, cart and the "More" menu. Other screens reuse pages.js responsively.
import { $, $$, api, cart, chip, debounce, esc, initials, modal, num, prefs, safe, savePrefs, statusChip, stockChip, toast } from "./core.js";
import { appTiles, approverOptions, bindCart, cartHtml, projectList, requestActions, requestDetailHtml, bindRequestActions, showRequest, submitCart } from "./pages.js";
import { t } from "./i18n.js";

// ---------- home ----------
async function home(el, { go }) {
  const u = api.user;
  const [d, reqs] = await Promise.all([api.get("/dashboard"), api.get("/requests", { scope: api.isAdmin ? "pending" : "all" })]);
  el.innerHTML = `<div class="hero"><div class="row"><div class="avatar" style="background:rgba(255,255,255,.2)">${initials(u.full_name)}</div><div><div style="opacity:.8;font-size:.9em">Welcome back</div><b style="font-size:1.15em">${esc(u.full_name)}</b></div></div>
    <h2 style="margin-top:16px">${api.isAdmin ? `${d.pending} request${d.pending === 1 ? "" : "s"} waiting` : "Need something from the store?"}</h2>
    <p>${api.isAdmin ? "Approve on the go — stock updates instantly." : "Scan an item's QR code or barcode and send a request."}</p>
    <a class="btn gold lg block" href="#/${api.isAdmin && d.pending ? "requests" : "scan"}"><span class="mdi mdi-${api.isAdmin && d.pending ? "clipboard-check-outline" : "qrcode-scan"}"></span>${api.isAdmin && d.pending ? "Review requests" : "Scan & request"}</a></div>
    <div class="kpis" style="margin-bottom:16px">
      <div class="card kpi" style="--c:#D99A1E"><div class="lbl">Pending</div><div class="val">${d.pending}</div></div>
      <div class="card kpi" style="--c:#1E9E6A"><div class="lbl">Approved</div><div class="val">${d.approved}</div></div></div>
    <div class="m-tiles">${[["scan", "Scan", "qrcode-scan", "#A6CE39"], ["inventory", "Search", "magnify", "#0044D8"], ["cart", `Cart${cart.count ? ` (${cart.count})` : ""}`, "cart-outline", "#017E84"],
      ["projects", "Projects", "briefcase-outline", "#2F7DD1"], ["notifications", "Alerts", "bell-outline", "#D9534F"], ["account", "Profile", "account-circle-outline", "#8E6BBF"]].map(([r, l, i, c]) =>
      `<a class="m-tile" href="#/${r}"><div class="ibadge" style="--c:${c}"><span class="mdi mdi-${i}"></span></div>${l}</a>`).join("")}</div>
    <div class="row" style="margin:4px 2px 10px"><b style="font-size:1.1em">${api.isAdmin ? "Waiting for your approval" : "Recent requests"}</b><a class="right small" href="#/requests">See all</a></div>
    <div id="rl">${reqs.slice(0, 5).map(reqCard).join("") || `<div class="empty"><span class="mdi mdi-clipboard-text-outline"></span>${api.isAdmin ? "Nothing to approve 🎉" : "No requests yet"}</div>`}</div>`;
  bindReqCards(el, reqs, () => home(el, { go }));
}
export const reqCard = r => `<div class="m-card" data-req="${r.id}"><div class="row"><b>${esc(r.code)}</b><span class="right">${statusChip(r.status)}</span></div>
  <div style="margin:6px 0">${esc(r.summary)}</div><div class="muted small">${api.isAdmin ? esc(r.requester) + " · " : ""}${esc(r.project_code || "No project")} · ${esc(r.created_at)}</div>
  ${api.can("approvals") && r.status === "pending" ? `<div class="row" style="margin-top:10px"><button class="btn bad sm" data-qr="${r.id}"><span class="mdi mdi-close"></span>Reject</button><button class="btn ok sm grow" data-qa="${r.id}"><span class="mdi mdi-check"></span>Approve</button></div>` : ""}</div>`;
export function bindReqCards(root, rows, after) {
  $$("[data-req]", root).forEach(c => c.onclick = e => { if (e.target.closest("button")) return; showRequest(rows.find(r => r.id == c.dataset.req), after); });
  $$("[data-qa], [data-qr]", root).forEach(b => b.onclick = async () => {
    const r = rows.find(x => x.id == (b.dataset.qa || b.dataset.qr));
    const { decide } = await import("./pages.js"); if (await decide(r, !!b.dataset.qa)) after();
  });
}

// ---------- scanner ----------
let scanner = null, busy = false;
async function stopScanner() { if (scanner) { try { await scanner.stop(); } catch (e) {} try { scanner.clear(); } catch (e) {} scanner = null; } }
window.addEventListener("hashchange", () => { if (!location.hash.startsWith("#/scan")) stopScanner(); });
document.addEventListener("visibilitychange", () => { if (document.hidden) stopScanner(); });
const FORMATS = () => window.Html5QrcodeSupportedFormats ? [Html5QrcodeSupportedFormats.QR_CODE, Html5QrcodeSupportedFormats.CODE_128, Html5QrcodeSupportedFormats.CODE_39,
  Html5QrcodeSupportedFormats.EAN_13, Html5QrcodeSupportedFormats.EAN_8, Html5QrcodeSupportedFormats.UPC_A, Html5QrcodeSupportedFormats.DATA_MATRIX] : undefined;

async function scan(el, ctx) {
  const secure = window.isSecureContext;
  const projsP = api.get("/projects").catch(() => []);
  el.innerHTML = `<div class="scanner" id="sc"><div id="reader"></div>
      <div class="scan-off" id="off"><div><span class="mdi mdi-${secure ? "camera-outline" : "lock-alert-outline"}"></span>
      <h3 style="margin:10px 0 6px">${secure ? "Tap to start the camera" : "Live camera needs the secure (https) address"}</h3>
      <p class="small" style="opacity:.75;margin:0 0 16px">${secure ? "Point at the item's QR code or barcode" : "Ask the admin for the https:// address (Settings → Phone access), or use “Photo scan” below."}</p>
      ${secure ? `<button class="btn gold lg" id="start"><span class="mdi mdi-camera"></span>Start scanning</button>` : ""}</div></div></div>
    <div class="row" style="margin:14px 0"><label class="btn grow" style="position:relative"><span class="mdi mdi-camera-image"></span>Photo scan<input type="file" accept="image/*" capture="environment" id="file" style="position:absolute;inset:0;opacity:0"></label>
      <button class="btn grow" id="type"><span class="mdi mdi-keyboard-outline"></span>Type / search</button></div>
    <div class="m-card"><div class="row"><span class="mdi mdi-briefcase-outline" style="font-size:22px;color:var(--primary)"></span><div class="grow"><div class="muted small">Project ID (kept for next scans)</div>
      <input class="input" id="proj" list="projlist" value="${esc(prefs.project)}" placeholder="Optional · e.g. PRJ-001" style="height:36px;margin-top:4px"></div></div>${await projectList(await projsP)}</div>
    ${cart.count ? `<a class="btn primary lg block" href="#/cart"><span class="mdi mdi-cart-outline"></span>Review request · ${cart.count} item${cart.count > 1 ? "s" : ""}</a>` : ""}`;
  $("#proj").onchange = e => { prefs.project = e.target.value.trim(); savePrefs(); };
  $("#type").onclick = () => searchSheet();
  $("#file").onchange = async e => {
    const f = e.target.files[0]; if (!f) return;
    try { const h = new Html5Qrcode("reader", { formatsToSupport: FORMATS(), verbose: false }); const code = await h.scanFile(f, false); h.clear(); found(code); }
    catch (err) { toast("No code found", "Try again closer, with good light", "warn"); }
    e.target.value = "";
  };
  const start = async () => {
    if (!window.Html5Qrcode) return toast("Scanner not loaded", "Refresh the page", "bad");
    $("#off").classList.add("hidden");
    $("#sc").insertAdjacentHTML("beforeend", `<div class="scan-frame"></div><div class="scan-line"></div><div class="scan-msg">Point at a QR code or barcode</div>`);
    await stopScanner();
    scanner = new Html5Qrcode("reader", { formatsToSupport: FORMATS(), verbose: false, experimentalFeatures: { useBarCodeDetectorIfSupported: true } });
    try { await scanner.start({ facingMode: "environment" }, { fps: 12, qrbox: (w, h) => ({ width: Math.floor(w * .76), height: Math.floor(h * .6) }), aspectRatio: 0.75 }, code => found(code), () => {}); }
    catch (err) { $("#off").classList.remove("hidden"); $$(".scan-frame, .scan-line, .scan-msg").forEach(x => x.remove()); toast("Camera unavailable", String(err).slice(0, 120), "bad"); }
  };
  if (secure) { $("#start").onclick = start; if (sessionStorage.getItem("kii.cam") === "1") start(); }
  const found = async code => {
    if (busy) return; busy = true; sessionStorage.setItem("kii.cam", "1");
    navigator.vibrate?.(60);
    try { await scanner?.pause(true); } catch (e) {}
    const it = await safe(() => api.get(`/items/by-code/${encodeURIComponent(code.trim())}`));
    if (it) await itemSheet(it); else toast("Unknown code", code, "warn");
    busy = false;
    try { scanner?.resume(); } catch (e) {}
  };
}

// bottom sheet: quantity + project + add/submit
export function itemSheet(it) {
  return new Promise(async resolve => {
    const [ps, admins] = await Promise.all([api.get("/projects").catch(() => []), api.get("/auth/admins").catch(() => [])]);
    const ov = document.createElement("div"); ov.className = "overlay"; ov.style.background = "rgba(20,12,24,.5)";
    const sh = document.createElement("div"); sh.className = "sheet";
    sh.innerHTML = `<div class="row" style="align-items:flex-start"><div class="ibadge"><span class="mdi mdi-cube-outline"></span></div><div class="grow"><h3>${esc(it.name)}</h3>
      <div class="muted small mono">PN ${esc(it.part_number)}</div></div><button class="icon-btn" data-x><span class="mdi mdi-close"></span></button></div>
      <div class="pill-row">${chip(`Available: ${num(it.qty)} ${it.unit}`, it.qty > 0 ? "ok" : "bad")}${chip(it.location || "No location", "pri")}${it.category ? chip(it.category) : ""}${it.low_stock ? stockChip(it) : ""}</div>
      <div class="center" style="margin:18px 0 6px"><div class="muted small" style="margin-bottom:8px">Quantity</div><div class="stepper lg"><button data-s="-1">−</button><input id="q" value="1" inputmode="numeric"><button data-s="1">+</button></div></div>
      <div class="col" style="margin-top:14px"><div class="field"><label>Project ID</label><input class="input" id="sp" list="projlist2" value="${esc(prefs.project)}" placeholder="Optional · e.g. PRJ-001">${(await projectList(ps)).replace("projlist", "projlist2")}</div>
      <div class="field"><label>Approver</label><select class="input" id="sa">${await approverOptions(admins)}</select></div>
      <div class="field"><label>Note</label><input class="input" id="sn" placeholder="Optional"></div>
      <div class="row"><button class="btn lg grow" id="add"><span class="mdi mdi-cart-plus"></span>Add & scan next</button><button class="btn gold lg grow" id="send"><span class="mdi mdi-send"></span>Send now</button></div></div>`;
    const close = v => { ov.remove(); sh.remove(); resolve(v); };
    document.body.append(ov, sh);
    ov.onclick = () => close(null); $("[data-x]", sh).onclick = () => close(null);
    const q = $("#q", sh);
    $$("[data-s]", sh).forEach(b => b.onclick = () => { q.value = Math.max(1, Math.min(it.qty || 1, (+q.value || 1) + +b.dataset.s)); navigator.vibrate?.(10); });
    const take = () => { const n = Math.max(1, +q.value || 1); if (it.qty <= 0) { toast("Out of stock", it.name, "bad"); return false; } if (n > it.qty) { toast("Not enough stock", `Only ${it.qty} available`, "warn"); return false; }
      cart.add(it, n); prefs.project = $("#sp", sh).value.trim(); savePrefs(); const p = $("#proj"); if (p) p.value = prefs.project; return n; };
    $("#add", sh).onclick = () => { const n = take(); if (n) { toast("Added to request", `${it.name} × ${n}`); close("added"); } };
    $("#send", sh).onclick = async () => { if (!take()) return; const r = await submitCart(sh, { approverSel: "#sa", projectSel: "#sp", noteSel: "#sn", source: "mobile" }); if (r) { close("sent"); location.hash = "#/requests"; } };
  });
}
function searchSheet() {
  modal({ title: "Find an item", icon: "magnify", body: `<div class="input-ic"><span class="mdi mdi-magnify"></span><input class="input" id="sq" placeholder="Part number or name"></div><div id="sr" style="margin-top:10px"></div>`,
    actions: [{ label: "Close" }], onMount: (ov, close) => {
      const run = debounce(async () => {
        const rows = await safe(() => api.get("/items", { q: $("#sq", ov).value.trim() })) || [];
        $("#sr", ov).innerHTML = rows.slice(0, 30).map(r => `<div class="cart-line" data-id="${r.id}" style="cursor:pointer"><div class="grow"><b>${esc(r.name)}</b><div class="muted small"><span class="mono">${esc(r.part_number)}</span> · ${esc(r.location || "—")}</div></div>${chip(`${r.qty} ${r.unit}`, r.qty > 0 ? "ok" : "bad")}</div>`).join("") || `<div class="empty">No items</div>`;
        $$("[data-id]", ov).forEach(x => x.onclick = () => { close(); itemSheet(rows.find(r => r.id == x.dataset.id)); });
      });
      $("#sq", ov).oninput = run; run();
    } });
}

// ---------- cart ----------
async function cartPage(el, { go }) {
  const [admins, ps] = await Promise.all([api.get("/auth/admins").catch(() => []), api.get("/projects").catch(() => [])]);
  el.innerHTML = `<div class="m-card"><div class="row"><b style="font-size:1.15em">Your request</b><span class="chip pri right" id="cc"></span></div><div id="cart"></div>
    <a class="btn block" href="#/scan" style="margin-top:12px"><span class="mdi mdi-qrcode-scan"></span>Scan another item</a></div>
    <div class="m-card col"><div class="field"><label>Send to administrator</label><select class="input" id="appr">${await approverOptions(admins)}</select></div>
    <div class="field"><label>Project ID</label><input class="input" id="proj" list="projlist" value="${esc(prefs.project)}" placeholder="Optional · e.g. PRJ-001">${await projectList(ps)}</div>
    <div class="field"><label>Note</label><input class="input" id="note" placeholder="Purpose / note for the administrator"></div></div>
    <div class="row"><button class="btn lg" id="clr"><span class="mdi mdi-delete-sweep-outline"></span></button><button class="btn gold lg grow" id="send"><span class="mdi mdi-send"></span>Send request</button></div>`;
  const redraw = () => { $("#cart").innerHTML = cartHtml(); $("#cc").textContent = `${cart.count} items · ${cart.units} units`; bindCart(el, redraw); };
  $("#clr").onclick = () => { cart.clear(); redraw(); };
  $("#send").onclick = async () => { if (await submitCart(el, { source: "mobile" })) go("requests"); };
  redraw();
}

// ---------- requests (cards) ----------
async function mRequests(el, ctx) {
  const tabs = api.isAdmin ? [["pending", "Pending"], ["history", "History"], ["mine", "Mine"]] : [["all", "All"], ["pending", "Pending"], ["history", "Done"]];
  let tab = ctx.params.tab || tabs[0][0];
  el.innerHTML = `<div class="tabs" id="tabs" style="width:100%;margin-bottom:14px">${tabs.map(([k, l]) => `<button data-t="${k}" class="grow">${l}</button>`).join("")}</div><div id="rl"></div>`;
  const load = async () => {
    $$("#tabs button", el).forEach(b => b.classList.toggle("on", b.dataset.t === tab));
    const rows = await safe(() => api.get("/requests", { scope: tab })) || [];
    $("#rl").innerHTML = rows.map(reqCard).join("") || `<div class="empty"><span class="mdi mdi-clipboard-text-outline"></span>No requests here</div>`;
    bindReqCards(el, rows, load);
  };
  $$("#tabs button", el).forEach(b => b.onclick = () => { tab = b.dataset.t; load(); });
  await load();
}

// ---------- more ----------
function more(el, { logout }) {
  const u = api.user;
  const items = api.isAdmin ? [["inventory", t("nav.inventory"), "package-variant-closed"], ["projects", t("nav.projects"), "briefcase-outline"], ["categories", t("nav.categories"), "shape-outline"],
    ["history", t("nav.history"), "history"], ["notifications", t("nav.notifications"), "bell-outline"], ["add-item", t("nav.addItem"), "plus-box-outline"], ["users", t("nav.users"), "account-group-outline"],
    ["account", t("nav.account"), "account-circle-outline"], ["settings", t("nav.settings"), "cog-outline"], ["about", t("nav.about"), "information-outline"]] :
    [["dashboard", t("nav.home"), "home-variant-outline"], ["request", t("nav.requestItem"), "cart-plus"], ["return", t("nav.returnItem"), "keyboard-return"],
    ["status", t("nav.myActivity"), "clipboard-text-outline"], ["notifications", t("nav.notifications"), "bell-outline"], ["account", t("nav.account"), "account-circle-outline"], ["settings", t("nav.settings"), "cog-outline"]];
  el.innerHTML = `<div class="m-card row"><div class="avatar lg" style="width:58px;height:58px;font-size:20px">${initials(u.full_name)}</div><div class="grow"><b style="font-size:1.1em">${esc(u.full_name)}</b><div class="muted small">${esc(u.username)}</div>
    <div style="margin-top:4px">${chip(u.role === "admin" ? t("auth.administrator") : t("auth.storeUser"), u.role === "admin" ? "gold" : "info")}</div></div></div>
    <div class="m-card" style="padding:6px 0">${items.map(([r, l, i]) => `<a href="#/${r}" class="row" style="padding:13px 16px;color:var(--text);border-bottom:1px solid var(--line)"><span class="mdi mdi-${i}" style="font-size:22px;color:var(--primary)"></span><span class="grow">${l}</span><span class="mdi mdi-chevron-right muted"></span></a>`).join("")}
    <a class="row" id="lo" style="padding:13px 16px;color:var(--bad);cursor:pointer"><span class="mdi mdi-logout" style="font-size:22px"></span><span class="grow">${t("common.logout")}</span></a></div>
    <p class="center muted small">KII Central Store v3 · ${esc(location.host)}</p>`;
  $("#lo").onclick = logout;
}

export const MOBILE = {
  dashboard: { title: "Home", mtitle: "KII Store", render: home, tab: "dashboard" },
  scan: { title: t("nav.scan"), mtitle: t("nav.scan"), render: scan, tab: "scan" },
  cart: { title: t("nav.cart"), mtitle: t("nav.cart"), render: cartPage, tab: "cart" },
  request: { title: "Cart", mtitle: "Your request", render: cartPage, tab: "cart" },
  requests: { title: t("nav.requestsPage"), mtitle: t("nav.requestsPage"), render: mRequests, tab: "requests" },
  more: { title: t("nav.more"), mtitle: t("nav.more"), render: more, tab: "more" },
};
