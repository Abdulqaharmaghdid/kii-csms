// Simple mobile-first experience for normal store users: request, return and status.
import { $, $$, api, debounce, esc, modal, prefs, safe, savePrefs, statusChip, toast, vibrate } from "./core.js";
import { t } from "./i18n.js";

const FORMATS = () => window.Html5QrcodeSupportedFormats ? [
  Html5QrcodeSupportedFormats.QR_CODE, Html5QrcodeSupportedFormats.CODE_128, Html5QrcodeSupportedFormats.CODE_39,
  Html5QrcodeSupportedFormats.EAN_13, Html5QrcodeSupportedFormats.EAN_8, Html5QrcodeSupportedFormats.UPC_A,
  Html5QrcodeSupportedFormats.DATA_MATRIX] : undefined;
const cleanCode = code => String(code || "").trim().replace(/^KII:/i, "");
const draftKey = kind => `kii.simple.${kind}.lines`;
const loadDraft = kind => { try { return JSON.parse(localStorage.getItem(draftKey(kind)) || "[]"); } catch (e) { return []; } };
const saveDraft = (kind, lines) => localStorage.setItem(draftKey(kind), JSON.stringify(lines));
const clearDraft = kind => localStorage.removeItem(draftKey(kind));

async function stopScanner(scanner) {
  if (!scanner) return;
  try { await scanner.stop(); } catch (e) {}
  try { scanner.clear(); } catch (e) {}
}

let userScanner = null;
async function stopUserScanner() {
  if (!userScanner) return;
  const scanner = userScanner;
  userScanner = null;
  await stopScanner(scanner);
}
window.addEventListener("hashchange", () => { if (!location.hash.startsWith("#/scan")) stopUserScanner(); });
document.addEventListener("visibilitychange", () => { if (document.hidden) stopUserScanner(); });

function scanWithCamera(input) {
  if (!window.Html5Qrcode) return toast(t("scan.notLoaded"), t("scan.refresh"), "bad");
  if (!window.isSecureContext) return toast(t("scan.needsHttps"), t("scan.useSecure"), "warn");
  const id = `scan-${Date.now()}`;
  let scanner = null, done = false, closed = false;
  const finished = modal({
    title: t("scan.title"), icon: "qrcode-scan", body: `<div class="mini-scan" id="${id}"></div><p class="muted small center">${t("scan.point")}</p>`,
    actions: [{ label: t("common.cancel"), value: false }],
    onMount: async (ov, close) => {
      scanner = new Html5Qrcode(id, { formatsToSupport: FORMATS(), verbose: false, experimentalFeatures: { useBarCodeDetectorIfSupported: true } });
      try {
        await scanner.start({ facingMode: "environment" }, { fps: 10, qrbox: (w, h) => ({ width: Math.floor(w * .78), height: Math.floor(h * .58) }) },
          code => { if (!done && !closed) { done = true; vibrate(45); input.value = cleanCode(code); input.dispatchEvent(new Event("input")); close(true); } }, () => {});
        if (closed) stopScanner(scanner);
      } catch (e) {
        toast(t("scan.cameraUnavailable"), t("scan.usePhoto"), "bad");
        close(false);
      }
    },
  });
  finished.finally(() => { closed = true; stopScanner(scanner); });
}

function scanWithPhoto(input) {
  if (!window.Html5Qrcode) return toast(t("scan.notLoaded"), t("scan.refresh"), "bad");
  const picker = document.createElement("input");
  picker.type = "file"; picker.accept = "image/*";
  picker.onchange = async () => {
    const file = picker.files[0]; if (!file) return;
    const host = document.createElement("div");
    host.id = `photo-scan-${Date.now()}`; host.style.display = "none"; document.body.appendChild(host);
    try {
      const scanner = new Html5Qrcode(host.id, { formatsToSupport: FORMATS(), verbose: false });
      const code = await scanner.scanFile(file, false);
      scanner.clear();
      input.value = cleanCode(code);
      input.dispatchEvent(new Event("input"));
      vibrate(45); toast(t("scan.codeDetected"), input.value);
    } catch (e) {
      toast(t("scan.noCode"), t("scan.tryClearer"), "warn");
    } finally {
      host.remove();
    }
  };
  picker.click();
}

function scanButtons(inputId) {
  return `<div class="scan-tools">
    <button type="button" class="icon-btn" data-cam="${inputId}" title="${t("scan.cameraTitle")}"><span class="mdi mdi-qrcode-scan"></span></button>
    <button type="button" class="icon-btn" data-photo="${inputId}" title="${t("scan.photoTitle")}"><span class="mdi mdi-camera-image"></span></button>
  </div>`;
}

function bindScanButtons(root) {
  $$("[data-cam]", root).forEach(b => b.onclick = () => scanWithCamera($("#" + b.dataset.cam, root)));
  $$("[data-photo]", root).forEach(b => b.onclick = () => scanWithPhoto($("#" + b.dataset.photo, root)));
}

function starsHtml() {
  return `<div class="stars" id="stars">${[1, 2, 3, 4, 5].map(v => `<button type="button" data-star="${v}" aria-label="${v} star"><span class="mdi mdi-star"></span></button>`).join("")}</div>`;
}

function bindStars(root, initial = 0) {
  let value = initial;
  const paint = () => $$("[data-star]", root).forEach(b => b.classList.toggle("on", +b.dataset.star <= value));
  $$("[data-star]", root).forEach(b => b.onclick = () => { value = +b.dataset.star; paint(); });
  paint();
  return { get: () => value, set: v => { value = v; paint(); } };
}

async function projectDatalist(id = "project-list") {
  const projects = await safe(() => api.get("/projects")) || [];
  return `<datalist id="${id}">${projects.filter(p => p.status === "active").map(p => `<option value="${esc(p.code)}">${esc(p.name)}</option><option value="${esc(p.name)}">${esc(p.code)}</option>`).join("")}</datalist>`;
}

async function simpleHome(el) {
  const first = esc((api.user?.full_name || "").split(" ")[0] || "there");
  el.innerHTML = `<div class="simple-home">
    <div class="simple-welcome"><img src="img/kiilogo.png" alt="KII"><h1>${t("simple.welcome", { name: first })}</h1><p>${t("simple.whatToDo")}</p></div>
    <div class="simple-actions">
      <a href="#/request" class="simple-action request"><span class="mdi mdi-cart-plus"></span><b>${t("nav.requestItem")}</b><small>${t("simple.requestDesc")}</small></a>
      <a href="#/return" class="simple-action return"><span class="mdi mdi-keyboard-return"></span><b>${t("nav.returnItem")}</b><small>${t("simple.returnDesc")}</small></a>
    </div>
    <a class="simple-status-link" href="#/status"><span class="mdi mdi-clipboard-text-outline"></span>${t("simple.viewStatus")}</a>
    <div class="card simple-card"><div class="row"><h3 class="grow">${t("simple.frequent")}</h3><button class="btn sm gold" id="install"><span class="mdi mdi-cellphone-arrow-down"></span>${t("simple.install")}</button></div>
      <div id="frequent"><span class="muted small">${t("feature.frequentEmpty")}</span></div></div>
  </div>`;
  $("#install", el).onclick = () => window.kiiPromptInstall?.();
  const frequent = await safe(() => api.get("/frequent-items")) || [];
  if (frequent.length) $("#frequent", el).innerHTML = `<div class="frequent-grid">${frequent.map(it => `<button class="frequent-item" data-pn="${esc(it.part_number)}">
    ${it.photo_url ? `<img src="${it.photo_url}" alt="">` : `<span class="mdi mdi-cube-outline"></span>`}<b>${esc(it.name)}</b><small class="mono">${esc(it.part_number)}</small></button>`).join("")}</div>`;
  $$(".frequent-item", el).forEach(b => b.onclick = () => { localStorage.setItem("kii.prefillPart", b.dataset.pn); vibrate(20); location.hash = "#/request"; });
}

async function simpleScan(el, { go }) {
  const secure = window.isSecureContext;
  const requestedTarget = localStorage.getItem("kii.scanTarget");
  const target = requestedTarget === "return" ? "return" : "request";
  localStorage.removeItem("kii.scanTarget");
  let currentItem = null, accepting = false, lookupSeq = 0;
  el.innerHTML = `<div class="simple-form-page scan-page">
    <div class="simple-head"><div class="ibadge"><span class="mdi mdi-qrcode-scan"></span></div>
      <div><h1>${t("simple.scanItem")}</h1><p>${t("simple.scanItemDesc")}</p></div></div>
    <div class="scanner simple-live-scan" id="simple-sc"><div id="reader"></div>
      <div class="scan-off" id="scan-off"><div><span class="mdi mdi-${secure ? "camera-outline" : "lock-alert-outline"}"></span>
        <h3 style="margin:10px 0 6px">${secure ? t("simple.startCamera") : t("scan.needsHttps")}</h3>
        <p class="small" style="opacity:.78;margin:0 0 16px">${secure ? t("scan.point") : t("scan.useSecure")}</p>
        ${secure ? `<button class="btn gold lg" id="start-scan"><span class="mdi mdi-camera"></span>${t("simple.startCamera")}</button>` : ""}</div></div>
    </div>
    <div class="simple-actions two scan-actions">
      <label class="btn lg scan-photo-btn"><span class="mdi mdi-camera-image"></span>${t("scan.photo")}<input type="file" accept="image/*" capture="environment" id="photo-input"></label>
      <button class="btn lg" id="manual-focus"><span class="mdi mdi-keyboard-outline"></span>${t("scan.type")}</button>
    </div>
    <div class="card simple-card">
      <div class="field"><label>${t("simple.manualCode")}</label><input class="input" id="scan-code" placeholder="${t("simple.partPlaceholder")}" autocomplete="off"></div>
      <div class="scan-result" id="scan-result"><span class="muted small">${t("simple.scanWaiting")}</span></div>
      <button class="btn gold lg block" id="use-item" disabled><span class="mdi mdi-arrow-right-circle-outline"></span>${t("simple.useScannedItem")}</button>
    </div>
  </div>`;
  const input = $("#scan-code", el), result = $("#scan-result", el), use = $("#use-item", el);
  const drawItem = it => {
    currentItem = it;
    result.innerHTML = it ? `<div class="item-preview-row">${it.photo_url ? `<img src="${it.photo_url}" alt="${t("simple.photo")}">` : ""}<span><b>${esc(it.name)}</b><br><span class="mono">${esc(it.part_number)}</span> · ${t("simple.available")} ${esc(it.qty)} ${esc(it.unit)} · ${esc(it.location || t("simple.noLocation"))}</span></div>`
      : `<span class="muted small">${t("simple.itemNotFound")}</span>`;
    use.disabled = !it;
  };
  const lookup = debounce(async () => {
    const code = cleanCode(input.value);
    const seq = ++lookupSeq;
    if (!code) { currentItem = null; use.disabled = true; result.innerHTML = `<span class="muted small">${t("simple.scanWaiting")}</span>`; return; }
    let it = null;
    try { it = await api.get(`/items/by-code/${encodeURIComponent(code)}`); } catch (e) {}
    if (seq === lookupSeq) drawItem(it);
  }, 220);
  input.oninput = lookup;
  const accept = async raw => {
    const code = cleanCode(raw);
    if (!code || accepting) return;
    accepting = true;
    vibrate(55);
    input.value = code;
    input.dispatchEvent(new Event("input"));
    await stopUserScanner();
    toast(t("scan.codeDetected"), code);
    setTimeout(() => { accepting = false; }, 700);
  };
  const start = async () => {
    if (!window.Html5Qrcode) return toast(t("scan.notLoaded"), t("scan.refresh"), "bad");
    if (!secure) return toast(t("scan.needsHttps"), t("scan.useSecure"), "warn");
    $("#scan-off", el).classList.add("hidden");
    $$(".scan-frame, .scan-line, .scan-msg", el).forEach(x => x.remove());
    $("#simple-sc", el).insertAdjacentHTML("beforeend", `<div class="scan-frame"></div><div class="scan-line"></div><div class="scan-msg">${t("simple.scanWaiting")}</div>`);
    await stopUserScanner();
    const instance = new Html5Qrcode("reader", { formatsToSupport: FORMATS(), verbose: false, experimentalFeatures: { useBarCodeDetectorIfSupported: true } });
    userScanner = instance;
    try {
      await instance.start({ facingMode: "environment" }, { fps: 12, qrbox: (w, h) => ({ width: Math.floor(w * .78), height: Math.floor(h * .58) }), aspectRatio: 0.75 }, code => accept(code), () => {});
      if (userScanner !== instance) await stopScanner(instance);
    } catch (err) {
      if (userScanner === instance) userScanner = null;
      $("#scan-off", el).classList.remove("hidden");
      $$(".scan-frame, .scan-line, .scan-msg", el).forEach(x => x.remove());
      toast(t("scan.cameraUnavailable"), String(err).slice(0, 140), "bad");
    }
  };
  if (secure) $("#start-scan", el).onclick = start;
  $("#manual-focus", el).onclick = () => input.focus();
  $("#photo-input", el).onchange = async e => {
    const file = e.target.files[0]; if (!file) return;
    const host = document.createElement("div");
    host.id = `simple-photo-scan-${Date.now()}`; host.style.display = "none"; document.body.appendChild(host);
    try {
      const scanner = new Html5Qrcode(host.id, { formatsToSupport: FORMATS(), verbose: false });
      const code = await scanner.scanFile(file, false);
      scanner.clear();
      accept(code);
    } catch (err) {
      toast(t("scan.noCode"), t("scan.tryClearer"), "warn");
    } finally {
      host.remove(); e.target.value = "";
    }
  };
  use.onclick = () => {
    if (!currentItem) return;
    localStorage.setItem("kii.prefillPart", currentItem.part_number);
    vibrate(30);
    go(target);
  };
}

function lineProject(line) { return line.project_code ? `<span class="chip pri">${esc(line.project_code)}</span>` : ""; }
function lineRating(line) { return line.rating ? `<span class="line-stars">${"★".repeat(line.rating)}${"☆".repeat(5 - line.rating)}</span>` : ""; }

async function itemFlow(el, kind, { go, mobile }) {
  const isReturn = kind === "return";
  let lines = loadDraft(kind);
  let ratingControl = null;
  const projectValue = prefs.project || "";
  el.innerHTML = `<div class="simple-form-page">
    <div class="simple-head"><div class="ibadge"><span class="mdi mdi-${isReturn ? "keyboard-return" : "cart-plus"}"></span></div>
      <div><h1>${isReturn ? t("nav.returnItem") : t("nav.requestItem")}</h1><p>${isReturn ? t("simple.returnHead") : t("simple.requestHead")}</p></div></div>
    <div class="card simple-card">
      <div class="field"><label>${t("simple.partNumber")}</label><div class="scan-input"><input class="input" id="part" placeholder="${t("simple.partPlaceholder")}" autocomplete="off">${scanButtons("part")}</div><span class="hint" id="item-preview">${t("simple.scanHint")}</span></div>
      <div class="grid2 simple-grid">
        <div class="field"><label>${t("simple.quantity")}</label><input class="input" id="qty" type="number" min="1" value="1" inputmode="numeric" placeholder="${t("simple.quantity").replace(" *", "")}"></div>
        <div class="field"><label>${t("simple.project")}</label><div class="scan-input"><input class="input" id="project" list="simple-projects" value="${esc(projectValue)}" placeholder="${t("simple.projectPlaceholder")}" autocomplete="off">${scanButtons("project")}</div>${await projectDatalist()}</div>
      </div>
      ${isReturn ? "" : `<div class="field"><label>${t("simple.itemRating")}</label>${starsHtml()}<span class="hint">${t("simple.ratingHint")}</span></div>`}
      <button class="btn primary lg block" id="add"><span class="mdi mdi-plus-circle-outline"></span>${isReturn ? t("simple.addToReturn") : t("simple.addToRequest")}</button>
    </div>
    <div class="card simple-card"><div class="row"><h3 class="grow">${isReturn ? t("simple.returnList") : t("simple.requestList")}</h3><span class="chip pri" id="count"></span></div><div id="lines"></div></div>
    <div class="card simple-card"><div class="field"><label>${isReturn ? t("simple.submitReason") : t("simple.noteForAdmin")}</label><textarea class="input" id="note" placeholder="${isReturn ? t("simple.reasonPlaceholder") : t("simple.optionalNote")}"></textarea></div>
      <button class="btn gold lg block" id="submit"><span class="mdi mdi-send"></span>${isReturn ? t("simple.submitReturn") : t("simple.submitRequest")}</button></div>
  </div>`;
  bindScanButtons(el);
  const partCamera = $(`[data-cam="part"]`, el);
  if (partCamera) partCamera.onclick = () => { localStorage.setItem("kii.scanTarget", kind); go("scan"); };
  if (!isReturn) ratingControl = bindStars(el);
  const part = $("#part", el), qty = $("#qty", el), project = $("#project", el), note = $("#note", el);
  project.onchange = () => { prefs.project = project.value.trim(); savePrefs(); };
  const preview = debounce(async () => {
    const code = part.value.trim();
    if (!code) { $("#item-preview", el).textContent = t("simple.scanHint"); return; }
    let it = null;
    try { it = await api.get(`/items/by-code/${encodeURIComponent(code)}`); } catch (e) {}
    $("#item-preview", el).innerHTML = it ? `<div class="item-preview-row">${it.photo_url ? `<img src="${it.photo_url}" alt="${t("simple.photo")}">` : ""}<span><b>${esc(it.name)}</b> · ${t("simple.available")} ${esc(it.qty)} ${esc(it.unit)} · ${esc(it.location || t("simple.noLocation"))}</span></div>` : t("simple.itemNotFound");
  }, 250);
  part.oninput = preview;
  const prefill = localStorage.getItem("kii.prefillPart");
  if (prefill) { part.value = prefill; localStorage.removeItem("kii.prefillPart"); preview(); qty.focus(); }

  const drawLines = () => {
    $("#count", el).textContent = t("simple.itemsCount", { count: lines.length });
    $("#lines", el).innerHTML = lines.length ? lines.map((l, i) => `<div class="simple-line">
      <div class="grow"><b>${esc(l.name)}</b><div class="muted small mono">${esc(l.part_number)} · ${esc(l.location || "—")}</div>
      <div class="pill-row">${lineProject(l)}${lineRating(l)}</div></div><div class="simple-qty">× ${l.qty}</div>
      <button class="icon-btn" data-rm="${i}" title="${t("common.remove")}"><span class="mdi mdi-close" style="color:var(--bad)"></span></button></div>`).join("")
      : `<div class="empty"><span class="mdi mdi-cart-outline"></span>${t("simple.noItems")}</div>`;
    $$("[data-rm]", el).forEach(b => b.onclick = () => { lines.splice(+b.dataset.rm, 1); saveDraft(kind, lines); drawLines(); });
  };

  $("#add", el).onclick = async () => {
    const code = part.value.trim();
    const quantity = Math.max(1, +qty.value || 1);
    const proj = project.value.trim();
    const rating = isReturn ? null : ratingControl.get();
    if (!code) return toast(t("simple.partRequired"), t("simple.partRequiredBody"), "warn");
    if (!proj) return toast(t("simple.projectRequired"), t("simple.projectRequiredBody"), "warn");
    if (!isReturn && !rating) return toast(t("simple.ratingRequired"), t("simple.ratingRequiredBody"), "warn");
    const it = await safe(() => api.get(`/items/by-code/${encodeURIComponent(code)}`));
    if (!it) return;
    if (!isReturn && quantity > it.qty) return toast(t("simple.notEnoughStock"), t("simple.onlyAvailable", { qty: it.qty, unit: it.unit }), "warn");
    const same = lines.find(l => l.item_id === it.id && l.project_code === proj && l.rating === rating);
    if (same) same.qty += quantity;
    else lines.push({ item_id: it.id, part_number: it.part_number, name: it.name, location: it.location, qty: quantity, project_code: proj, rating });
    saveDraft(kind, lines);
    part.value = ""; qty.value = 1; if (ratingControl) ratingControl.set(0);
    $("#item-preview", el).textContent = t("simple.itemAddedNext");
    drawLines(); part.focus();
    vibrate(35); toast(t("simple.itemAdded"), `${it.name} × ${quantity}`);
  };

  $("#submit", el).onclick = async () => {
    if (!lines.length) return toast(t("simple.listEmpty"), t("simple.listEmptyBody"), "warn");
    if (isReturn && !note.value.trim()) return toast(t("simple.reasonRequired"), t("simple.reasonRequiredBody"), "warn");
    const btn = $("#submit", el); btn.disabled = true;
    const r = await safe(() => api.post("/requests", {
      kind, note: note.value.trim(), source: mobile ? "mobile" : "pc",
      lines: lines.map(l => ({ item_id: l.item_id, qty: l.qty, project_code: l.project_code || null, rating: l.rating }))
    }));
    btn.disabled = false;
    if (r) {
      clearDraft(kind); vibrate([40, 50, 40]);
      await modal({ title: t("simple.success"), icon: "check-decagram", color: "var(--ok)", body: `<div class="success-box"><span class="mdi mdi-check-circle"></span><h2>${esc(r.code)}</h2><p>${t("simple.successBody", { code: r.code })}</p></div>`,
        actions: [{ label: t("simple.done"), cls: "primary" }] });
      go("status");
    }
  };
  drawLines();
  part.focus();
}

async function statusPage(el) {
  const rows = await safe(() => api.get("/requests", { scope: "all" })) || [];
  el.innerHTML = `<div class="simple-form-page"><div class="simple-head"><div class="ibadge"><span class="mdi mdi-clipboard-text-outline"></span></div>
    <div><h1>${t("nav.myActivity")}</h1><p>${t("simple.trackActivity")}</p></div></div>
    <div class="simple-actions two"><a class="btn primary lg" href="#/request"><span class="mdi mdi-cart-plus"></span>${t("nav.requestItem")}</a><a class="btn lg" href="#/return"><span class="mdi mdi-keyboard-return"></span>${t("nav.returnItem")}</a></div>
    <div class="col">${rows.length ? rows.map(r => `<div class="simple-status-card"><div class="row"><b>${esc(r.code)}</b><span class="chip ${r.kind === "return" ? "info" : "pri"}">${r.kind === "return" ? t("simple.return") : t("simple.request")}</span><span class="right">${statusChip(r.status)}</span></div>
      <div style="margin-top:8px">${esc(r.summary)}</div><div class="muted small" style="margin-top:5px">${esc(r.created_at)}${r.decision_note ? " · " + esc(r.decision_note) : ""}</div>
      ${r.kind === "request" ? `<button class="btn sm" data-repeat="${r.id}"><span class="mdi mdi-repeat"></span>${t("simple.repeat")}</button>` : ""}</div>`).join("")
      : `<div class="empty"><span class="mdi mdi-clipboard-check-outline"></span>${t("simple.noActivity")}</div>`}</div></div>`;
  $$("[data-repeat]", el).forEach(b => b.onclick = async () => {
    const source = rows.find(x => x.id == b.dataset.repeat); if (!source) return;
    vibrate(25); b.disabled = true;
    const r = await safe(() => api.post("/requests", { kind: "request", note: source.note || "Repeat request", source: "mobile",
      lines: source.lines.map(l => ({ item_id: l.item_id, qty: l.qty, project_code: l.project_code || null, rating: l.rating })) }));
    b.disabled = false;
    if (r) {
      await modal({ title: t("simple.success"), icon: "check-decagram", color: "var(--ok)", body: `<div class="success-box"><span class="mdi mdi-check-circle"></span><h2>${esc(r.code)}</h2><p>${t("simple.successBody", { code: r.code })}</p></div>`, actions: [{ label: t("simple.done"), cls: "primary" }] });
      statusPage(el);
    }
  });
}

export const SIMPLE = {
  dashboard: { title: t("nav.home"), mtitle: "KII Store", render: simpleHome, tab: "dashboard" },
  scan: { title: t("nav.scan"), mtitle: t("nav.scan"), render: simpleScan, tab: "scan", back: true },
  request: { title: t("nav.requestItem"), mtitle: t("nav.requestItem"), render: (el, ctx) => itemFlow(el, "request", ctx), tab: "request", back: true },
  return: { title: t("nav.returnItem"), mtitle: t("nav.returnItem"), render: (el, ctx) => itemFlow(el, "return", ctx), tab: "return", back: true },
  status: { title: t("nav.myActivity"), mtitle: t("nav.myActivity"), render: statusPage, tab: "requests", back: true },
};
