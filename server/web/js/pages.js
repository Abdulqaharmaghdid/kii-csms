// Pages shared by the desktop layout and (responsively) the phone layout.
import { $, $$, PALETTE, api, barChart, bindEyes, blobUrl, cart, chip, confirmBox, debounce, donut, download, esc, exportMenu, field, initials,
  inp, modal, money, num, prefs, printTable, promptBox, safe, savePrefs, statusChip, stockChip, table, toast, vals } from "./core.js";
import { LANGS, setLanguage, t } from "./i18n.js";

const head = (el, title, sub, actions = "") => {
  el.innerHTML = `<div class="page-h"><div><h1>${esc(title)}</h1><p>${esc(sub)}</p></div><div class="actions">${actions}</div></div><div class="body"></div>`;
  return $(".body", el);
};
const kpi = (label, value, sub, icon, color) => `<div class="card kpi" style="--c:${color}"><div class="lbl">${esc(label)}</div>
  <div class="ibadge" style="--c:${color}"><span class="mdi mdi-${icon}"></span></div><div class="val">${value}</div><div class="muted small">${esc(sub)}</div></div>`;
const greet = () => { const h = new Date().getHours(); return t(h < 12 ? "dash.goodMorning" : h < 18 ? "dash.goodAfternoon" : "dash.goodEvening"); };

// ================= DASHBOARD =================
const APPS = [
  ["inventory", "Inventory", "Browse & manage stock", "package-variant-closed", "#0044D8"],
  ["request", "Request Items", "Ask the store for items", "cart-plus", "#017E84"],
  ["requests", "Requests", "Approve or track requests", "clipboard-check-outline", "#D99A1E"],
  ["projects", "Projects", "Project inventories", "briefcase-outline", "#2F7DD1"],
  ["add-item", "Add Item", "Register new stock", "plus-box-outline", "#1E9E6A", true],
  ["categories", "Categories", "Organise your items", "shape-outline", "#B08A3E"],
  ["history", "History", "Audit trail & logs", "history", "#8E6BBF"],
  ["users", "Accounts", "Users & administrators", "account-group-outline", "#D9534F", true],
  ["notifications", "Notifications", "Alerts and updates", "bell-outline", "#4F5D75"],
  ["settings", "Settings", "Theme & phone access", "cog-outline", "#3B3346"],
];
export const appTiles = () => APPS.filter(a => !a[5] || api.isAdmin);
async function dashboard(el, { go }) {
  const d = await api.get("/dashboard");
  const firstName = api.user.full_name.split(" ")[0];
  const today = new Date().toLocaleDateString(document.documentElement.lang || undefined, { weekday: "long", day: "numeric", month: "long", year: "numeric" });
  el.innerHTML = `<section class="dash-hero"><div class="dash-hero-copy"><div class="dash-kicker"><span class="mdi mdi-shield-check-outline"></span>${t("dash.operations")}</div>
    <h1>${esc(greet())}, ${esc(firstName)}</h1><p>${t("dash.subtitle")}</p>
    <div class="dash-hero-meta"><span><span class="mdi mdi-calendar-month-outline"></span>${esc(today)}</span><span><span class="mdi mdi-clock-outline"></span>${t("dash.awaiting", { count: num(d.pending) })}</span><span><span class="mdi mdi-package-variant"></span>${t("dash.unitsInStore", { count: num(d.total_qty) })}</span></div></div>
    <div class="dash-hero-side"><div class="dash-logo-card"><img src="img/kii-logo-wide.png" alt="Kurdistan Innovation Institute"></div>
    <div class="dash-hero-actions"><button class="btn hero-btn" id="rf"><span class="mdi mdi-refresh"></span>${t("common.refresh")}</button>${api.isAdmin ? `<a class="btn hero-primary" href="#/requests"><span class="mdi mdi-clipboard-check-outline"></span>${t("dash.reviewRequests")}</a>` : `<a class="btn hero-primary" href="#/request"><span class="mdi mdi-cart-plus"></span>${t("nav.requestItems")}</a>`}</div></div>
  </section><div class="body"></div>`;
  $("#rf").onclick = () => { api.bust(); dashboard(el, { go }); };
  const body = $(".body", el);
  body.innerHTML = `<div class="kpis">
    ${kpi("Items in store", num(d.items), `${num(d.total_qty)} units total`, "cube-outline", "#0044D8")}
    ${kpi(api.isAdmin ? "Pending requests" : "My pending", num(d.pending), "Awaiting decision", "clock-outline", "#D99A1E")}
    ${kpi("Low stock", num(d.low_stock), "At or below minimum", "alert-outline", "#D9534F")}
    ${kpi(api.isAdmin ? "Approved" : "My approved", num(d.approved), `${d.approved_today} approved today`, "check-decagram-outline", "#1E9E6A")}
    ${api.isAdmin ? kpi("Stock value", money(d.stock_value), `${d.users} active users${d.inactive_users ? ` · ${d.inactive_users} awaiting activation` : ""}`, "cash-multiple", "#B08A3E")
      : kpi("Active projects", num(d.projects), "Project inventories", "briefcase-outline", "#2F7DD1")}</div>
    <h2 class="sec-title">Apps</h2>
    <div class="apps">${appTiles().map(a => `<a class="app" href="#/${a[0]}"><div class="ibadge" style="--c:${a[4]}"><span class="mdi mdi-${a[3]}"></span></div><b>${a[1]}</b><small>${a[2]}</small></a>`).join("")}</div>
    <div class="dash-grid">
      <div class="card"><div class="card-h"><h3>Requests · last 14 days</h3><span class="right muted small">${api.isAdmin ? "All users" : "Your requests"}</span></div>${barChart(d.trend.map(x => [x.day, x.count]))}</div>
      <div class="card"><div class="card-h"><h3>Stock by category</h3></div>${donut(d.by_category.map(x => [x.name, x.qty]))}</div>
      <div class="card"><div class="card-h"><h3>Low-stock alerts</h3><a class="right small" href="#/inventory?low=1">View all</a></div>
        ${d.low_items.length ? d.low_items.map(i => `<div class="list-row"><div class="ibadge" style="--c:${i.qty <= 0 ? "#D9534F" : "#D99A1E"};width:34px;height:34px;font-size:16px"><span class="mdi mdi-alert"></span></div>
          <div class="grow"><b>${esc(i.name)}</b><div class="muted small mono">${esc(i.part_number)}</div></div>${chip(`${i.qty} / min ${i.min_qty}`, i.qty <= 0 ? "bad" : "warn")}</div>`).join("") : `<div class="empty"><span class="mdi mdi-check-circle-outline"></span>All items are well stocked</div>`}</div>
      <div class="card"><div class="card-h"><h3>Recent activity</h3></div>
        ${d.recent.length ? d.recent.map(r => `<div class="list-row"><span class="mdi mdi-${{ request: "clipboard-text-outline", inventory: "package-variant", account: "account-outline" }[r.category] || "circle-small"}" style="font-size:20px;color:var(--primary)"></span>
          <div class="grow">${esc(r.text)}</div><span class="muted small">${esc(r.at)}</span></div>`).join("") : `<div class="empty">No activity yet</div>`}</div></div>`;
}

// ================= INVENTORY =================
let catCache = null;
export async function categories(force = false) { if (!catCache || force) catCache = await api.get("/categories"); return catCache; }
const itemCols = (rows = []) => [
  { k: "part_number", label: "Part number", strong: true, render: r => `<span class="mono">${esc(r.part_number)}</span>` },
  { k: "name", label: "Name" }, { k: "location", label: "Location" }, { k: "category", label: "Category" },
  { k: "qty", label: "Qty", num: true, render: r => `<b>${num(r.qty)}</b> <span class="muted small">${esc(r.unit)}</span>` },
  ...(api.can("inventory") ? [{ k: "supplier", label: "Supplier" }, { k: "cost", label: "Unit cost", num: true, render: r => money(r.cost) },
    { k: "value", label: "Value", num: true, render: r => money(r.value) }] : []),
  { k: "status", label: "Status", sortVal: r => r.qty - r.min_qty, render: stockChip },
  ...(rows.some(r => r.notes) ? [{ k: "notes", label: "Notes", render: r => `<span class="muted">${esc(r.notes)}</span>` }] : []),
];
async function inventory(el, { params, go, mobile }) {
  const body = head(el, "Inventory", "All items in the Central Store", `
    <button class="btn" id="exp"><span class="mdi mdi-tray-arrow-down"></span>Export</button>
    <button class="btn" id="cards"><span class="mdi mdi-card-account-details-outline"></span>${t("feature.printCards")}</button>
    <button class="btn" id="locmap"><span class="mdi mdi-map-marker-radius-outline"></span>${t("feature.locations")}</button>
    ${api.can("inventory") ? `<button class="btn" id="imp"><span class="mdi mdi-file-upload-outline"></span>${t("import.title")}</button>` : ""}
    ${api.can("inventory") ? `<button class="btn" id="stocktake"><span class="mdi mdi-clipboard-list-outline"></span>${t("feature.stockTake")}</button>` : ""}
    ${api.can("inventory") ? `<a class="btn primary" href="#/add-item"><span class="mdi mdi-plus"></span>Add item</a>` : ""}`);
  const catsP = categories(true);
  const firstItems = safe(() => api.get("/items", { q: params.q || "", category_id: params.cat || "", low: params.low ? "true" : "" })).then(r => r || []);
  const cats = await catsP;
  body.innerHTML = `<div class="toolbar"><div class="input-ic grow" style="min-width:220px"><span class="mdi mdi-magnify"></span><input class="input" id="q" placeholder="Search part number, name, location, category, notes…" value="${esc(params.q || "")}"></div>
    <select class="input" id="cat" style="width:200px"><option value="">All categories</option>${cats.map(c => `<option value="${c.id}" ${params.cat == c.id ? "selected" : ""}>${esc(c.name)}</option>`).join("")}</select>
    <label class="check"><input type="checkbox" id="low" ${params.low ? "checked" : ""}>Low stock only</label><span class="chip pri" id="sum"></span></div>
    <div class="card pad0 tablecard" id="tbl"></div>`;
  let rows = [];
  const drawRows = () => {
    const units = rows.reduce((a, r) => a + r.qty, 0);
    $("#sum").textContent = `${rows.length} items · ${num(units)} units${api.can("inventory") ? " · " + money(rows.reduce((a, r) => a + (r.value || 0), 0)) : ""}`;
    table($("#tbl"), itemCols(rows), rows, { onRow: r => itemDetail(r, () => load()), empty: "No items match your search" });
  };
  const load = async () => {
    rows = await safe(() => api.get("/items", { q: $("#q").value.trim(), category_id: $("#cat").value, low: $("#low").checked ? "true" : "" })) || [];
    drawRows();
  };
  $("#q").oninput = debounce(load); $("#cat").onchange = load; $("#low").onchange = load;
  $("#exp").onclick = e => exportMenu(e.currentTarget, "/items/export", "kii_inventory", () => ({ q: $("#q").value.trim(), category_id: $("#cat").value }),
    () => printTable("KII Inventory List", ["Part #", "Name", "Qty", "Location", "Category", ...(api.can("inventory") ? ["Supplier", "Cost", "Value"] : [])],
      rows.map(r => [r.part_number, r.name, `${r.qty} ${r.unit}`, r.location, r.category, ...(api.can("inventory") ? [r.supplier, money(r.cost), money(r.value)] : [])]),
      [`Total items: ${rows.length}`]));
  $("#cards").onclick = () => download("/inventory/cards.pdf", "inventory_cards.pdf");
  $("#locmap").onclick = async () => {
    const rows = await safe(() => api.get("/item-locations")) || [];
    modal({ title: t("feature.locations"), icon: "map-marker-radius-outline", wide: true, body: `<div class="location-map">${rows.map(r =>
      `<div class="location-bin"><b>${esc(r.location)}</b><div class="muted small">${r.items} items · ${num(r.units)} units</div></div>`).join("") || `<div class="empty">No locations yet</div>`}</div>`,
      actions: [{ label: t("common.close"), cls: "primary" }] });
  };
  const imp = $("#imp", body);
  if (imp) imp.onclick = () => {
    modal({ title: t("import.title"), icon: "file-upload-outline", wide: true, body: `
      <p class="muted" style="margin-top:0">${t("import.desc")}</p>
      <div class="row wrap" style="gap:10px">
        <button class="btn" id="imtpl"><span class="mdi mdi-microsoft-excel"></span>${t("import.template")}</button>
        <label class="btn primary"><span class="mdi mdi-upload"></span>${t("import.choose")}<input type="file" id="imfile" accept=".xlsx,.csv" hidden></label></div>
      <p class="muted small" style="margin:12px 0 0">${t("import.columns")}</p>
      <p class="muted small" style="margin:4px 0 0">${t("import.gsheets")}</p>
      <div id="imres"></div>`,
      actions: [{ label: t("common.close"), cls: "primary" }],
      onMount: ov => {
        $("#imtpl", ov).onclick = () => download("/items/import/template", "kii_item_import_template.xlsx");
        $("#imfile", ov).onchange = async e => {
          const f = e.target.files[0]; if (!f) return;
          $("#imres", ov).innerHTML = `<p class="muted small">${t("import.uploading")}</p>`;
          const r = await safe(() => api.upload("/items/import", f));
          if (!r) { $("#imres", ov).innerHTML = ""; return; }
          $("#imres", ov).innerHTML = `<div class="card" style="margin-top:10px"><b>${t("import.result", { created: r.created, skipped: r.skipped })}</b>
            ${r.errors && r.errors.length ? `<div style="max-height:200px;overflow:auto;margin-top:8px"><table class="t"><thead><tr><th>Row</th><th>Error</th></tr></thead>
              <tbody>${r.errors.map(x => `<tr><td class="num">${x.row}</td><td>${esc(x.detail)}</td></tr>`).join("")}</tbody></table></div>` : ""}</div>`;
          if (r.created) { await categories(true); load(); }
        };
      } });
  };
  const st = $("#stocktake", body);
  if (st) st.onclick = async () => {
    const items = await safe(() => api.get("/items", { limit: 1000 })) || [];
    modal({ title: t("feature.stockTake"), icon: "clipboard-list-outline", wide: true, body: `<p class="muted small">Enter physically counted quantities. Blank rows are ignored.</p>
      <div style="max-height:52vh;overflow:auto"><table class="t"><thead><tr><th>Item</th><th>System</th><th>${t("feature.counted")}</th><th>Note</th></tr></thead><tbody>
      ${items.map(i => `<tr><td><b>${esc(i.name)}</b><div class="muted small mono">${esc(i.part_number)} · ${esc(i.location || "")}</div></td><td class="num">${i.qty}</td>
        <td><input class="input" style="width:90px;height:34px" type="number" min="0" data-count="${i.id}"></td><td><input class="input" style="height:34px" data-note="${i.id}"></td></tr>`).join("")}</tbody></table></div>
      <label class="check"><input type="checkbox" id="adjust">${t("feature.adjust")}</label>`,
      actions: [{ label: t("common.cancel"), value: false }, { label: t("feature.runCount"), cls: "primary", onClick: async ov => {
        const lines = $$("[data-count]", ov).map(x => ({ item_id: +x.dataset.count, counted_qty: +x.value, note: $(`[data-note="${x.dataset.count}"]`, ov).value.trim() })).filter(x => x.counted_qty >= 0 && $(`[data-count="${x.item_id}"]`, ov).value !== "");
        if (!lines.length) { toast("No counts entered", "", "warn"); return false; }
        const r = await safe(() => api.post("/stock-counts", { lines, adjust: $("#adjust", ov).checked }), t("feature.countResult"));
        return !!r; } }] }).then(r => { if (r) load(); });
  };
  rows = await firstItems; drawRows();
}

export async function itemDetail(it, onChange) {
  const url = await blobUrl(`/items/${it.id}/label.png`).catch(() => "");
  const res = await modal({ title: it.name, icon: "cube-outline", wide: true, body: `
    <div class="grid2" style="align-items:start"><div class="col">
      <div class="pill-row">${stockChip(it)}${chip(it.category || "Uncategorised", "pri")}${chip(it.location || "No location")}</div>
      <div class="kv"><span>Part number</span><b class="mono">${esc(it.part_number)}</b><span>Available</span><b>${num(it.qty)} ${esc(it.unit)}</b>
        <span>Minimum</span><span>${num(it.min_qty)} ${esc(it.unit)}</span><span>Location</span><span>${esc(it.location || "—")}</span>
        ${api.can("inventory") ? `<span>Supplier</span><span>${esc(it.supplier || "—")}</span><span>Unit cost</span><span>${money(it.cost)}</span><span>Stock value</span><b>${money(it.value)}</b>
        <span>Added by</span><span>${esc(it.created_by || "—")} · ${esc(it.created_at || "")}</span>` : ""}
        <span>Updated</span><span>${esc(it.updated_at || "—")}</span><span>Notes</span><span>${esc(it.notes || "—")}</span></div>
      <div class="row" style="margin-top:6px"><span class="muted">Quantity</span><div class="stepper"><button data-s="-1">−</button><input id="rq" value="1" inputmode="numeric"><button data-s="1">+</button></div></div></div>
      <div class="col">${it.photo_url ? `<img class="item-photo-lg" src="${it.photo_url}" alt="Item photo">` : ""}
      ${api.can("inventory") ? `<label class="btn sm" style="align-self:flex-start"><span class="mdi mdi-camera-outline"></span>${t("feature.uploadPhoto")}<input type="file" accept="image/*" id="photo-file" hidden></label>` : ""}
      <div class="muted small">Barcode + QR label — print and stick on the shelf/bin</div>${url ? `<img class="label-img" src="${url}">` : ""}</div></div>`,
    actions: [
      ...(api.can("inventory") ? [{ label: "Delete", icon: "delete-outline", cls: "ghost", value: "del" }, { label: "Edit", icon: "pencil-outline", value: "edit" }] : []),
      { label: "Download label", icon: "qrcode", value: "label" },
      { label: "Add to request", icon: "cart-plus", cls: "primary", onClick: ov => { const q = Math.max(1, +$("#rq", ov).value || 1); if (q > it.qty) { toast("Not enough stock", `Only ${it.qty} available`, "warn"); return false; } cart.add(it, q); toast("Added to request", `${it.name} × ${q}`); return "cart"; } }],
    onMount: ov => {
      $$("[data-s]", ov).forEach(b => b.onclick = () => { const i = $("#rq", ov); i.value = Math.max(1, Math.min(it.qty || 1, (+i.value || 1) + +b.dataset.s)); });
      const pf = $("#photo-file", ov);
      if (pf) pf.onchange = async () => {
        if (!pf.files[0]) return;
        const r = await safe(() => api.upload(`/items/${it.id}/photo`, pf.files[0]), "Photo saved");
        if (r) { it.photo_url = r.photo_url; onChange && onChange(); }
      };
    },
  });
  if (res === "label") download(`/items/${it.id}/label.png`, `label_${it.part_number}.png`);
  if (res === "edit" && await itemForm(it)) onChange && onChange();
  if (res === "del" && await confirmBox("Delete item", `Delete ${it.name} (${it.part_number})? This cannot be undone.`, { danger: true, ok: "Delete" })) {
    if (await safe(() => api.del(`/items/${it.id}`), "Item deleted")) onChange && onChange();
  }
}
function itemFields(it = {}, cats = []) {
  return `<div class="grid2">
    ${field("Part number *", inp("part_number", { value: it.part_number, ph: "e.g. EL-ARD-UNO", attrs: "required" }), "Unique · used for barcode & QR code")}
    ${field("Item name *", inp("name", { value: it.name, ph: "e.g. Arduino Uno R3", attrs: "required" }))}
    ${field("Category", `<input class="input" id="category" list="catlist" value="${esc(it.category || "")}" placeholder="Choose or type a new category"><datalist id="catlist">${cats.map(c => `<option value="${esc(c.name)}">`).join("")}</datalist>`)}
    ${field("Location", inp("location", { value: it.location, ph: "e.g. Shelf A-3" }), "Where it is stored")}
    ${field("Quantity *", inp("qty", { type: "number", value: it.qty ?? 0, attrs: "min=0 required" }))}
    ${field("Unit", inp("unit", { value: it.unit || "pcs" }))}
    ${field("Minimum quantity", inp("min_qty", { type: "number", value: it.min_qty ?? 0, attrs: "min=0" }), "Low-stock alert threshold")}
    ${field("Supplier (admin only)", inp("supplier", { value: it.supplier, ph: "e.g. RoboShop Erbil" }))}
    ${field("Unit cost (admin only)", inp("cost", { type: "number", value: it.cost ?? 0, attrs: "min=0 step=0.01" }))}
    <div></div>${field("Notes", `<textarea class="input" id="notes" placeholder="Specifications, colour, version, remarks…">${esc(it.notes || "")}</textarea>`, "", "span2")}</div>`;
}
async function itemPayload(root) {
  const v = vals(root, ["part_number", "name", "category", "location", "qty", "unit", "min_qty", "supplier", "cost", "notes"]);
  if (!v.part_number || !v.name) { toast("Missing fields", "Part number and name are required", "warn"); return null; }
  const cats = await categories(true);
  let cat = cats.find(c => c.name.toLowerCase() === v.category.toLowerCase());
  if (v.category && !cat) cat = await api.post("/categories", { name: v.category }), await categories(true);
  const p = { ...v, qty: +v.qty || 0, min_qty: +v.min_qty || 0, cost: +v.cost || 0, category_id: cat ? cat.id : null };
  delete p.category; return p;
}
export async function itemForm(it) {
  const cats = await categories(true);
  return modal({ title: it ? `Edit ${it.name}` : "Add item", icon: it ? "pencil-outline" : "plus-box-outline", wide: true, body: itemFields(it, cats),
    actions: [{ label: "Cancel", value: false }, { label: "Save", icon: "content-save-outline", cls: "primary", onClick: async ov => {
      const p = await safe(() => itemPayload(ov)); if (!p) return false;
      const r = await safe(() => it ? api.put(`/items/${it.id}`, p) : api.post("/items", p), it ? "Item updated" : "Item added");
      return r ? true : false; } }] });
}
async function addItem(el) {
  const body = head(el, "Add Item", "Register a new item in the store. A barcode + QR label is generated automatically.");
  const cats = await categories(true);
  body.innerHTML = `<div class="split"><div class="card"><div class="card-h"><h3>Item details</h3></div><form id="f">${itemFields({}, cats)}
    <div class="row" style="justify-content:flex-end;margin-top:18px"><button type="reset" class="btn"><span class="mdi mdi-eraser"></span>Clear</button>
    <button class="btn primary" id="sv"><span class="mdi mdi-content-save-outline"></span>Save item</button></div></form></div>
    <div class="col"><div class="card"><div class="card-h"><h3>Tips</h3></div><ul class="muted" style="margin:0;padding-left:18px;line-height:1.9">
      <li>Part numbers must be unique — use a prefix such as EL- for electronics.</li><li>Type a new category name to create it on the fly.</li>
      <li>Minimum quantity triggers low-stock alerts.</li><li>Supplier and cost are visible to administrators only.</li><li>Every new item notifies all users.</li></ul></div>
      <div class="card"><div class="card-h"><h3>Added this session</h3></div><div id="added" class="col"><span class="muted small">Nothing yet</span></div></div></div></div>`;
  $("#f").onsubmit = async e => {
    e.preventDefault();
    const p = await safe(() => itemPayload(body)); if (!p) return;
    const r = await safe(() => api.post("/items", p), "Item added");
    if (!r) return;
    const url = await blobUrl(`/items/${r.id}/label.png`).catch(() => "");
    const box = $("#added"); if (box.querySelector(".muted")) box.innerHTML = "";
    box.insertAdjacentHTML("afterbegin", `<div class="row"><img src="${url}" style="width:90px;border-radius:8px;border:1px solid var(--line)"><div class="grow"><b>${esc(r.name)}</b><div class="muted small mono">${esc(r.part_number)}</div></div>
      <button class="btn sm" data-dl="${r.id}" data-pn="${esc(r.part_number)}"><span class="mdi mdi-download"></span>Label</button></div>`);
    $(`[data-dl="${r.id}"]`).onclick = e2 => download(`/items/${r.id}/label.png`, `label_${e2.currentTarget.dataset.pn}.png`);
    $("#f").reset(); $("#part_number").focus();
  };
}
async function categoriesPage(el) {
  const body = head(el, "Categories", "Organise items into categories", api.can("inventory") ? `<button class="btn primary" id="new"><span class="mdi mdi-plus"></span>New category</button>` : "");
  const edit = async c => {
    const r = await modal({ title: c ? "Edit category" : "New category", icon: "shape-outline", body: `<div class="col">${field("Name *", inp("name", { value: c?.name }))}
      ${field("Description", inp("description", { value: c?.description }))}${field("Colour", `<input type="color" class="input" id="color" value="${c?.color || "#0044D8"}" style="padding:4px;width:90px">`)}</div>`,
      actions: [{ label: "Cancel", value: false }, { label: "Save", cls: "primary", onClick: async ov => !!(await safe(() => c ? api.put(`/categories/${c.id}`, vals(ov, ["name", "description", "color"])) : api.post("/categories", vals(ov, ["name", "description", "color"])), "Category saved")) }] });
    if (r) categoriesPage(el);
  };
  if (api.can("inventory")) $("#new").onclick = () => edit();
  const cats = await categories(true);
  body.innerHTML = cats.length ? `<div class="apps" style="grid-template-columns:repeat(auto-fill,minmax(240px,1fr))">${cats.map((c, i) => `<div class="card cat-card" style="--c:${c.color || PALETTE[i % 8]}">
    <div class="row"><div class="ibadge" style="--c:${c.color || PALETTE[i % 8]}"><span class="mdi mdi-shape-outline"></span></div><div class="grow"><b style="font-size:1.1em">${esc(c.name)}</b><div class="muted small">${esc(c.description || "")}</div></div></div>
    <div class="row" style="margin-top:14px"><div><div class="muted small">Items</div><b style="font-size:1.4em">${c.item_count}</b></div><div style="margin-left:24px"><div class="muted small">Units</div><b style="font-size:1.4em">${num(c.total_qty)}</b></div>
    <div class="right row" style="gap:4px"><a class="icon-btn" href="#/inventory?cat=${c.id}" title="View items"><span class="mdi mdi-eye-outline"></span></a>
    ${api.can("inventory") ? `<button class="icon-btn" data-e="${c.id}" title="Edit"><span class="mdi mdi-pencil-outline"></span></button><button class="icon-btn" data-d="${c.id}" title="Delete"><span class="mdi mdi-delete-outline"></span></button>` : ""}</div></div></div>`).join("")}</div>`
    : `<div class="empty"><span class="mdi mdi-shape-outline"></span>No categories yet</div>`;
  $$("[data-e]", body).forEach(b => b.onclick = () => edit(cats.find(c => c.id == b.dataset.e)));
  $$("[data-d]", body).forEach(b => b.onclick = async () => { const c = cats.find(x => x.id == b.dataset.d);
    if (await confirmBox("Delete category", `Delete "${c.name}"? Items keep their data but become uncategorised.`, { danger: true, ok: "Delete" }) && await safe(() => api.del(`/categories/${c.id}`), "Category deleted")) categoriesPage(el); });
}

// ================= REQUEST ITEMS (cart) =================
export async function submitCart(root, { approverSel = "#appr", projectSel = "#proj", noteSel = "#note", source = "pc" } = {}) {
  if (!cart.count) { toast("Your request is empty", "Add at least one item", "warn"); return null; }
  const approver = $(approverSel, root).value, project = $(projectSel, root).value.trim();
  prefs.project = project; prefs.approver = approver; savePrefs();
  const r = await safe(() => api.post("/requests", { approver_id: approver ? +approver : null, project_code: project || null, note: $(noteSel, root).value.trim(), source,
    lines: cart.lines.map(l => ({ item_id: l.id, qty: l.qty })) }));
  if (r) { cart.clear(); toast(`Request ${r.code} sent`, `${r.total_qty} units · waiting for ${r.approver}`); }
  return r;
}
export async function approverOptions(list) {
  const admins = list || await api.get("/auth/admins");
  return `<option value="">Any administrator</option>` + admins.map(a => `<option value="${a.id}" ${String(prefs.approver) === String(a.id) ? "selected" : ""}>${esc(a.full_name)}</option>`).join("");
}
export async function projectList(list) { const ps = list || await api.get("/projects"); return `<datalist id="projlist">${ps.map(p => `<option value="${esc(p.code)}">${esc(p.name)}</option>`).join("")}</datalist>`; }
export function cartHtml() {
  return cart.count ? cart.lines.map(l => `<div class="cart-line"><div class="grow" style="min-width:0"><b>${esc(l.name)}</b><div class="muted small"><span class="mono">${esc(l.part_number)}</span> · ${esc(l.location || "—")} · max ${l.max}</div></div>
    <div class="stepper"><button data-cm="${l.id}" data-d="-1">−</button><input data-ci="${l.id}" value="${l.qty}" inputmode="numeric"><button data-cm="${l.id}" data-d="1">+</button></div>
    <button class="icon-btn" data-cr="${l.id}" title="Remove"><span class="mdi mdi-close" style="color:var(--bad)"></span></button></div>`).join("")
    : `<div class="empty"><span class="mdi mdi-cart-outline"></span>No items yet — search or scan to add</div>`;
}
export function bindCart(root, redraw) {
  $$("[data-cm]", root).forEach(b => b.onclick = () => { const l = cart.lines.find(x => x.id == b.dataset.cm); cart.set(l.id, l.qty + +b.dataset.d); redraw(); });
  $$("[data-ci]", root).forEach(i => i.onchange = () => { cart.set(+i.dataset.ci, +i.value || 1); redraw(); });
  $$("[data-cr]", root).forEach(b => b.onclick = () => { cart.remove(+b.dataset.cr); redraw(); });
}
async function requestPage(el, { go }) {
  const body = head(el, "Request Items", "Search the store, add one or more items, choose an approver and send.");
  const [cats, admins, projs, firstItems] = await Promise.all([
    categories(true), api.get("/auth/admins"), api.get("/projects"),
    safe(() => api.get("/items")).then(r => r || [])]);
  body.innerHTML = `<div class="split"><div class="card"><div class="toolbar"><div class="input-ic grow"><span class="mdi mdi-magnify"></span><input class="input" id="q" placeholder="Search part number, name, category, location…"></div>
    <select class="input" id="cat" style="width:180px"><option value="">All categories</option>${cats.map(c => `<option value="${c.id}">${esc(c.name)}</option>`).join("")}</select></div><div id="res"></div></div>
    <div class="card sticky"><div class="card-h"><h3>Your request</h3><span class="chip pri right" id="cc"></span></div><div id="cart"></div>
    <div class="col" style="margin-top:14px">${field("Preferred administrator", `<select class="input" id="appr">${await approverOptions(admins)}</select>`)}
    ${field("Project ID", `<input class="input" id="proj" list="projlist" value="${esc(prefs.project)}" placeholder="Optional · e.g. PRJ-001">${await projectList(projs)}`, "Items will be counted in this project's inventory")}
    ${field("Note", inp("note", { ph: "Purpose / note for the administrator" }))}
    <div class="row"><button class="btn" id="clr"><span class="mdi mdi-delete-sweep-outline"></span>Clear</button><button class="btn gold grow" id="send"><span class="mdi mdi-send"></span>Send request</button></div></div></div></div>`;
  const redraw = () => { $("#cart").innerHTML = cartHtml(); $("#cc").textContent = `${cart.count} items · ${cart.units} units`; bindCart(body, redraw); };
  const drawRows = rows => {
    table($("#res"), [{ k: "part_number", label: "Part number", strong: true, render: r => `<span class="mono">${esc(r.part_number)}</span>` }, { k: "name", label: "Name" },
      { k: "location", label: "Location" }, { k: "qty", label: "Available", num: true, render: r => chip(`${r.qty} ${r.unit}`, r.qty <= 0 ? "bad" : r.low_stock ? "warn" : "ok") },
      { k: "add", label: "", sort: false, render: r => `<button class="btn sm primary" data-add="${r.id}" ${r.qty <= 0 ? "disabled" : ""}><span class="mdi mdi-cart-plus"></span>Add</button>` }],
      rows, { onRow: r => itemDetail(r).then(redraw), empty: "No items found" });
    $$("[data-add]", body).forEach(b => b.onclick = () => { const it = rows.find(r => r.id == b.dataset.add); cart.add(it, 1); toast("Added to request", `${it.name} × 1`); redraw(); });
  };
  const load = async () => drawRows(await safe(() => api.get("/items", { q: $("#q").value.trim(), category_id: $("#cat").value })) || []);
  $("#q").oninput = debounce(load); $("#cat").onchange = load;
  $("#clr").onclick = () => { cart.clear(); redraw(); };
  $("#send").onclick = async () => { const r = await submitCart(body); if (r) go("requests", { tab: "mine" }); };
  redraw(); drawRows(firstItems);
}

// ================= REQUESTS =================
export function requestDetailHtml(r) {
  return `<div class="row" style="margin-bottom:10px"><h3 class="grow">${esc(r.code)}</h3>${chip(r.kind === "return" ? "Return" : "Request", r.kind === "return" ? "info" : "pri")}${statusChip(r.status)}</div>
    <div class="kv"><span>Requested by</span><span>${esc(r.requester)} <span class="muted">(${esc(r.requester_username)})</span></span><span>Sent to</span><span>${esc(r.approver)}</span>
      <span>Project</span><span>${esc(r.project || "—")}</span><span>Created</span><span>${esc(r.created_at)}</span><span>Source</span><span>${r.source === "mobile" ? "Phone" : "PC"}</span>
      <span>Note</span><span>${esc(r.note || "—")}</span>${r.decided_by ? `<span>Decided by</span><span>${esc(r.decided_by)} · ${esc(r.decided_at)}</span><span>Decision note</span><span>${esc(r.decision_note || "—")}</span>` : ""}</div>
    <div class="divider" style="margin:14px 0"></div>
    ${r.lines.map(l => `<div class="cart-line"><div class="grow"><b>${esc(l.name)}</b><div class="muted small"><span class="mono">${esc(l.part_number)}</span> · ${esc(l.location || "—")}${l.project_code ? " · " + esc(l.project_code) : ""}${l.rating ? ` · <span style="color:#E4B73F">${"★".repeat(l.rating)}${"☆".repeat(5 - l.rating)}</span>` : ""}</div></div>
      <div class="center"><b style="font-size:1.15em">× ${l.qty}</b>${r.status === "pending" ? `<div class="small" style="color:${l.available >= l.qty ? "var(--ok)" : "var(--bad)"}">${l.available} in stock</div>` : ""}</div>
      ${api.isAdmin ? `<div class="num" style="width:90px;text-align:right">${money(l.total)}</div>` : ""}</div>`).join("")}
    <div class="row" style="margin-top:10px;justify-content:flex-end"><b>Total: ${r.total_qty} units${api.isAdmin ? " · " + money(r.total_cost) : ""}</b></div>`;
}
export async function decide(r, approve) {
  const isReturn = r.kind === "return";
  const note = await promptBox(approve ? `Approve ${r.code}` : `Reject ${r.code}`, approve ? "Note for the user (optional)" : "Reason for rejection",
    { ok: approve ? (isReturn ? "Accept and restock" : "Approve and issue") : "Reject", icon: approve ? "check-decagram-outline" : "close-octagon-outline", placeholder: approve ? (isReturn ? "e.g. Items checked and returned to shelf" : "e.g. Collect from the store desk") : "e.g. Not enough stock" });
  if (note === null) return false;
  return !!(await safe(() => api.post(`/requests/${r.id}/${approve ? "approve" : "reject"}`, { note }), approve ? `${r.code} approved — stock updated` : `${r.code} rejected`));
}
export async function cancelReq(r) {
  return await confirmBox("Cancel request", `Cancel ${r.code}?`, { danger: true, ok: "Cancel request" }) && !!(await safe(() => api.post(`/requests/${r.id}/cancel`), "Request cancelled"));
}
export function requestActions(r) {
  return r.status !== "pending" ? "" : api.can("approvals") ? `<div class="row" style="margin-top:14px"><button class="btn bad" data-rej><span class="mdi mdi-close-circle-outline"></span>Reject</button>
    <button class="btn ok grow" data-app><span class="mdi mdi-check-circle-outline"></span>${r.kind === "return" ? "Accept and restock" : "Approve and issue"}</button></div>`
    : r.requester_username === api.user.username ? `<div class="row" style="margin-top:14px"><button class="btn" data-can><span class="mdi mdi-cancel"></span>Cancel ${r.kind === "return" ? "return" : "request"}</button></div>` : "";
}
export function bindRequestActions(root, r, after) {
  $("[data-app]", root) && ($("[data-app]", root).onclick = async () => { if (await decide(r, true)) after(); });
  $("[data-rej]", root) && ($("[data-rej]", root).onclick = async () => { if (await decide(r, false)) after(); });
  $("[data-can]", root) && ($("[data-can]", root).onclick = async () => { if (await cancelReq(r)) after(); });
}
export async function showRequest(r, after) {
  await modal({ title: `Request ${r.code}`, icon: "clipboard-text-outline", wide: true, body: requestDetailHtml(r) + requestActions(r), actions: [{ label: "Close" }],
    onMount: (ov, close) => bindRequestActions(ov, r, () => { close(); after && after(); }) });
}
async function requestsPage(el, { params, mobile }) {
  const tabs = api.can("approvals") ? [["pending", "Pending approval"], ["history", "History"], ["mine", "My requests"]] : [["pending", "Pending"], ["history", "History"], ["all", "All"]];
  let tab = params.tab || "pending";
  const body = head(el, api.can("approvals") ? "Requests" : "My Requests", api.can("approvals") ? "Approve or reject requests · stock is reduced automatically after approval" : "Track the status of your requests",
    `<div class="tabs" id="tabs">${tabs.map(([k, l]) => `<button data-t="${k}">${l}</button>`).join("")}</div><button class="btn" id="pr"><span class="mdi mdi-printer-outline"></span>Print</button>
     <a class="btn primary" href="#/${mobile ? "scan" : "request"}"><span class="mdi mdi-plus"></span>New request</a>`);
  const inlineDetail = !mobile && innerWidth > 1500;
  body.innerHTML = `<div class="toolbar"><div class="input-ic grow"><span class="mdi mdi-magnify"></span><input class="input" id="q" placeholder="Filter by code, requester, item, project…"></div><span class="chip pri" id="cnt"></span></div>
    <div class="${inlineDetail ? "split" : ""}"><div class="card pad0 tablecard" id="tbl"></div>${inlineDetail ? `<div class="card sticky" id="det"><div class="empty"><span class="mdi mdi-gesture-tap"></span>Select a request to see details</div></div>` : ""}</div>`;
  let rows = [], sel = null;
  const show = r => {
    sel = r.id;
    if (!inlineDetail) return showRequest(r, load);
    $("#det").innerHTML = requestDetailHtml(r) + requestActions(r); bindRequestActions($("#det"), r, load);
  };
  const draw = () => {
    const q = $("#q").value.toLowerCase();
    const f = rows.filter(r => !q || [r.code, r.requester, r.summary, r.project].join(" ").toLowerCase().includes(q));
    $("#cnt").textContent = `${f.length} requests`;
    table($("#tbl"), [{ k: "code", label: "Code", strong: true, render: r => `${esc(r.code)} <span class="chip ${r.kind === "return" ? "info" : "pri"}" style="font-size:.72em;padding:2px 6px">${r.kind === "return" ? "Return" : "Request"}</span>` }, ...(api.can("approvals") ? [{ k: "requester", label: "Requester" }] : []), { k: "summary", label: "Items" },
      { k: "total_qty", label: "Units", num: true }, { k: "project_code", label: "Project" }, { k: "status", label: "Status", render: r => statusChip(r.status) }, ...(inlineDetail ? [] : [{ k: "created_at", label: "Date" }])],
      f, { onRow: show, selectedId: sel, empty: tab === "pending" ? "No pending requests 🎉" : "No requests", emptyIcon: "clipboard-check-outline" });
  };
  const load = async () => {
    $$("#tabs button").forEach(b => b.classList.toggle("on", b.dataset.t === tab));
    rows = await safe(() => api.get("/requests", { scope: tab })) || [];
    draw();
    const cur = rows.find(r => r.id === sel) || (inlineDetail && rows[0]);
    if (cur && inlineDetail) show(cur); else if (inlineDetail) { sel = null; $("#det").innerHTML = `<div class="empty"><span class="mdi mdi-gesture-tap"></span>Select a request to see details</div>`; }
  };
  $$("#tabs button").forEach(b => b.onclick = () => { tab = b.dataset.t; sel = null; load(); });
  $("#q").oninput = draw;
  $("#pr").onclick = () => printTable(`KII Requests — ${tabs.find(t => t[0] === tab)[1]}`, ["Code", "Requester", "Items", "Units", "Project", "Status", "Date"],
    rows.map(r => [r.code, r.requester, r.summary, r.total_qty, r.project_code, r.status, r.created_at]));
  await load();
}

// ================= PROJECTS =================
async function projectsPage(el, { mobile }) {
  const body = head(el, "Project Inventories", "Items issued to each project, quantities and costs",
    `<button class="btn" id="exp"><span class="mdi mdi-tray-arrow-down"></span>Export</button>
    ${api.can("projects") ? `<button class="btn primary" id="new"><span class="mdi mdi-plus"></span>New project</button>` : ""}`);
  body.innerHTML = `<div class="col" style="gap:18px"><div class="card pad0 tablecard" id="tbl"></div><div id="det"></div></div>`;
  let rows = [], sel = null;
  const form = async p => {
    const r = await modal({ title: p ? `Edit ${p.code}` : "New project", icon: "briefcase-outline", body: `<div class="grid2">
      ${field("Project ID *", inp("code", { value: p?.code, ph: "PRJ-010" }))}${field("Name *", inp("name", { value: p?.name }))}
      ${field("Manager", inp("manager", { value: p?.manager }))}${field("Budget", inp("budget", { type: "number", value: p?.budget ?? 0 }))}
      ${field("Status", `<select class="input" id="status">${["active", "on hold", "closed"].map(s => `<option ${p?.status === s ? "selected" : ""}>${s}</option>`).join("")}</select>`)}<div></div>
      ${field("Description", `<textarea class="input" id="description">${esc(p?.description || "")}</textarea>`, "", "span2")}</div>`,
      actions: [{ label: "Cancel", value: false }, { label: "Save", cls: "primary", onClick: async ov => { const v = vals(ov, ["code", "name", "manager", "budget", "status", "description"]); v.budget = +v.budget || 0;
        return !!(await safe(() => p ? api.put(`/projects/${p.id}`, v) : api.post("/projects", v), "Project saved")); } }] });
    if (r) load();
  };
  const show = p => {
    sel = p.id;
    $("#det").innerHTML = `<div class="card"><div class="row"><h3 class="grow">${esc(p.code)} · ${esc(p.name)}</h3>${statusChip(p.status)}</div>
      <p class="muted">${esc(p.description || "")}${p.manager ? ` · Manager: ${esc(p.manager)}` : ""}</p>
      <div class="kpis" style="grid-template-columns:repeat(auto-fit,minmax(130px,1fr));margin-bottom:14px">
        ${[["Item lines", p.item_lines], ["Issued qty", p.total_issued], ["Pending qty", p.total_pending], ["Requests", p.requests], ...(api.can("projects") ? [["Total cost", money(p.total_cost)], ["Budget", money(p.budget)]] : [])]
          .map(([l, v]) => `<div class="card flat" style="padding:12px"><div class="muted small">${l}</div><b style="font-size:1.35em">${v}</b></div>`).join("")}</div>
      ${api.can("projects") && p.budget ? `<div class="muted small">Budget used ${p.budget_used_pct}%</div><div class="progress" style="margin:6px 0 14px"><i style="width:${Math.min(100, p.budget_used_pct)}%"></i></div>` : ""}
      <div class="row" style="margin-bottom:14px;align-items:flex-start"><img src="/api/qr.png?data=${encodeURIComponent(p.code)}" alt="Project QR code" style="width:96px;height:96px;border-radius:12px;border:1px solid var(--line);background:#fff">
        <div class="muted small">Project QR code — print or show this code so users can scan it in the request/return forms.</div></div>
      <div id="pit"></div>${api.can("projects") ? `<div class="row" style="margin-top:14px;justify-content:flex-end"><button class="btn" id="pd"><span class="mdi mdi-delete-outline"></span>Delete</button><button class="btn" id="pcards"><span class="mdi mdi-card-account-details-outline"></span>Cards</button><button class="btn" id="pe"><span class="mdi mdi-pencil-outline"></span>Edit</button></div>` : ""}</div>`;
    table($("#pit"), [{ k: "part_number", label: "Part #", strong: true }, { k: "name", label: "Item" }, { k: "issued_qty", label: "Issued", num: true }, { k: "pending_qty", label: "Pending", num: true },
      ...(api.can("projects") ? [{ k: "unit_cost", label: "Unit cost", num: true, render: r => money(r.unit_cost) }, { k: "total_cost", label: "Total", num: true, render: r => money(r.total_cost) }] : [])],
      p.items, { empty: "No items issued to this project yet" });
    if (api.can("projects")) { $("#pcards").onclick = () => download(`/projects/${p.id}/cards.pdf`, `project_${p.code}_cards.pdf`); $("#pe").onclick = () => form(p); $("#pd").onclick = async () => { if (await confirmBox("Delete project", `Delete ${p.code}? Only projects with no requests can be deleted; otherwise close the project instead.`, { danger: true, ok: "Delete" }) && await safe(() => api.del(`/projects/${p.id}`), "Project deleted")) { sel = null; load(); } }; }
    if (mobile) $("#det").scrollIntoView({ behavior: "smooth" });
  };
  const load = async () => {
    rows = await safe(() => api.get("/projects")) || [];
    table($("#tbl"), [{ k: "code", label: "Project ID", strong: true }, { k: "name", label: "Name" }, { k: "status", label: "Status", render: r => statusChip(r.status) },
      { k: "item_lines", label: "Items", num: true }, { k: "total_issued", label: "Issued", num: true }, ...(api.can("projects") ? [{ k: "total_cost", label: "Cost", num: true, render: r => money(r.total_cost) }] : [])],
      rows, { onRow: show, selectedId: sel, empty: "No projects yet", emptyIcon: "briefcase-outline" });
    const cur = rows.find(r => r.id === sel) || (!mobile && rows[0]); if (cur) show(cur); else $("#det").innerHTML = "";
  };
  if (api.can("projects")) $("#new").onclick = () => form();
  $("#exp").onclick = e => { const p = rows.find(r => r.id === sel); if (!p) return toast("Select a project first", "", "warn"); exportMenu(e.currentTarget, `/projects/${p.id}/export`, `project_${p.code}`); };
  await load();
}

// ================= HISTORY =================
async function historyPage(el) {
  const tabs = [["requests", "Requests"], ...(api.can("history") ? [["inventory", "Inventory"], ["accounts", "Accounts"], ["events", "Account events"]] : [])];
  let tab = "requests";
  const body = head(el, "History", "Complete audit trail of the store", `<div class="tabs" id="tabs">${tabs.map(([k, l]) => `<button data-t="${k}">${l}</button>`).join("")}</div><button class="btn" id="pr"><span class="mdi mdi-printer-outline"></span>Print</button>`);
  body.innerHTML = `<div class="toolbar"><div class="input-ic grow"><span class="mdi mdi-magnify"></span><input class="input" id="q" placeholder="Filter…"></div><span class="chip pri" id="cnt"></span></div><div class="card pad0 tablecard" id="tbl"></div>`;
  let rows = [], cols = [];
  const draw = () => { const q = $("#q").value.toLowerCase(); const f = rows.filter(r => !q || JSON.stringify(r).toLowerCase().includes(q)); $("#cnt").textContent = `${f.length} records`;
    table($("#tbl"), cols, f, { onRow: tab === "requests" ? r => showRequest(r) : null, empty: "No history yet", emptyIcon: "history" }); };
  const load = async () => {
    $$("#tabs button").forEach(b => b.classList.toggle("on", b.dataset.t === tab));
    if (tab === "requests") { rows = await api.get("/history/requests"); cols = [{ k: "code", label: "Code", strong: true }, { k: "requester", label: "Requester" }, { k: "summary", label: "Items" }, { k: "project_code", label: "Project" }, { k: "status", label: "Status", render: r => statusChip(r.status) }, { k: "decided_by", label: "Decided by" }, { k: "decided_at", label: "Date" }]; }
    else if (tab === "inventory") { rows = await api.get("/history/inventory"); cols = [{ k: "at", label: "Date", strong: true }, { k: "action", label: "Action", render: r => chip(r.action.replace(/_/g, " "), "pri") }, { k: "summary", label: "Summary" }, { k: "by", label: "By" }]; }
    else { const d = await api.get("/history/accounts");
      if (tab === "accounts") { rows = d.accounts; cols = [{ k: "full_name", label: "Name", strong: true }, { k: "username", label: "Email" }, { k: "role", label: "Role", render: r => chip(r.role, r.role === "admin" ? "gold" : "info") }, { k: "created_by", label: "Created by" }, { k: "created_at", label: "Created" }, { k: "last_login", label: "Last login" }]; }
      else { rows = d.events; cols = [{ k: "at", label: "Date", strong: true }, { k: "action", label: "Action", render: r => chip(r.action.replace(/_/g, " "), "pri") }, { k: "summary", label: "Summary" }, { k: "by", label: "By" }]; } }
    draw();
  };
  $$("#tabs button").forEach(b => b.onclick = () => { tab = b.dataset.t; load(); });
  $("#q").oninput = draw;
  $("#pr").onclick = () => printTable(`KII History — ${tabs.find(t => t[0] === tab)[1]}`, cols.map(c => c.label), rows.map(r => cols.map(c => r[c.k] ?? "")));
  await load();
}

// ================= USERS (admin) =================
async function usersPage(el) {
  let tab = "accounts";
  const body = head(el, "Accounts & Admin", "Create users and administrators, activate registrations, handle password resets",
    `<div class="tabs" id="tabs"><button data-t="accounts">Accounts</button><button data-t="resets">Password resets</button></div><button class="btn primary" id="new"><span class="mdi mdi-account-plus-outline"></span>New account</button>`);
  body.innerHTML = `<div class="toolbar"><div class="input-ic grow"><span class="mdi mdi-magnify"></span><input class="input" id="q" placeholder="Search name, email, department…"></div><span class="chip pri" id="cnt"></span></div><div class="card pad0 tablecard" id="tbl"></div>`;
  let rows = [];
  const form = async u => {
    const r = await modal({ title: u ? `Edit ${u.full_name}` : "New account", icon: "account-edit-outline", body: `<div class="grid2">
      ${field("Full name *", inp("full_name", { value: u?.full_name }))}${field("Email *", inp("username", { value: u?.username, attrs: u ? "disabled" : "" }))}
      ${field("Role", `<select class="input" id="role"><option value="user">User</option><option value="admin" ${u?.role === "admin" ? "selected" : ""}>Administrator</option></select>`)}
      ${field("Custom permissions", `<div class="row wrap" style="gap:8px;padding-top:7px">${[["inventory","Inventory"],["projects","Projects"],["approvals","Approvals"],["accounts","Accounts"],["history","History"]].map(([k,l]) => `<label class="check" style="min-height:30px"><input type="checkbox" data-perm="${k}" ${u?.permissions?.includes(k) ? "checked" : ""}>${l}</label>`).join("")}</div>`)}
      ${field(t("auth.department"), inp("department", { value: u?.department }))}${field(t("auth.phone"), inp("phone", { value: u?.phone }))}
      ${field(u ? "New password (optional)" : "Password *", inp("password", { type: "password", ph: "At least 8 characters, letters and numbers", icon: "lock-outline" }))}
      ${u ? field("Status", `<label class="check" style="height:42px"><input type="checkbox" id="is_active" ${u.is_active ? "checked" : ""}>Active (can sign in)</label>`) : ""}</div>`,
      actions: [{ label: "Cancel", value: false }, { label: "Save", cls: "primary", onClick: async ov => {
        const v = vals(ov, ["full_name", "username", "role", "department", "phone", "password", ...(u ? ["is_active"] : [])]);
        v.permissions = $$("[data-perm]", ov).filter(x => x.checked).map(x => x.dataset.perm);
        if (u) { const p = { full_name: v.full_name, role: v.role, department: v.department, phone: v.phone, is_active: v.is_active, permissions: v.permissions }; if (v.password) p.new_password = v.password;
          return !!(await safe(() => api.put(`/users/${u.id}`, p), "Account updated")); }
        return !!(await safe(() => api.post("/users", v), "Account created")); } }], onMount: ov => bindEyes(ov) });
    if (r) load();
  };
  const draw = () => {
    const q = $("#q").value.toLowerCase(); const f = rows.filter(r => !q || JSON.stringify(r).toLowerCase().includes(q)); $("#cnt").textContent = `${f.length} records`;
    if (tab === "accounts") table($("#tbl"), [{ k: "full_name", label: "Name", strong: true, render: r => `<div class="row"><div class="avatar" style="width:30px;height:30px;font-size:11px">${initials(r.full_name)}</div>${esc(r.full_name)}</div>` },
      { k: "username", label: "Email" }, { k: "role", label: "Role", render: r => `${chip(r.role === "admin" ? "Admin" : "User", r.role === "admin" ? "gold" : "info")}${(r.permissions || []).map(x => chip(x, "pri")).join(" ")}` },
      ...(innerWidth > 1500 || innerWidth <= 860 ? [{ k: "department", label: "Department" }, { k: "phone", label: "Phone" }] : []),
      { k: "is_active", label: "Status", render: r => r.is_active ? chip("Active", "ok") : chip("Awaiting activation", "warn") }, { k: "last_login", label: "Last login", render: r => esc(r.last_login || "never") },
      { k: "act", label: "", sort: false, render: r => `${r.is_active ? "" : `<button class="btn sm ok" data-act="${r.id}">Activate</button>`} <button class="btn sm" data-ed="${r.id}"><span class="mdi mdi-pencil-outline"></span></button> <button class="btn sm bad" data-del="${r.id}"><span class="mdi mdi-delete-outline"></span></button>` }], f, { empty: "No accounts" });
    else table($("#tbl"), [{ k: "full_name", label: "Name", strong: true }, { k: "username", label: "Email" }, { k: "question", label: "Question" },
      { k: "answer_matches", label: "Answer", render: r => r.answer_matches ? chip("Correct", "ok") : chip("Wrong", "bad") }, { k: "note", label: "Note" }, { k: "status", label: "Status", render: r => statusChip(r.status) }, { k: "created_at", label: "Date" },
      { k: "act", label: "", sort: false, render: r => ["pending", "open"].includes(r.status) ? `<button class="btn sm primary" data-rs="${r.id}">Set password</button> <button class="btn sm" data-dm="${r.id}">Dismiss</button>` : "" }], f, { empty: "No password reset requests", emptyIcon: "lock-reset" });
    $$("[data-ed]", body).forEach(b => b.onclick = () => form(rows.find(r => r.id == b.dataset.ed)));
    $$("[data-act]", body).forEach(b => b.onclick = async () => { if (await safe(() => api.put(`/users/${b.dataset.act}`, { is_active: true }), "Account activated")) load(); });
    $$("[data-del]", body).forEach(b => b.onclick = async () => { const u = rows.find(r => r.id == b.dataset.del);
      if (await confirmBox("Delete account", `Delete ${u.full_name}? Their history is preserved, but their personal access and profile data will be removed.`, { danger: true, ok: "Delete" })
        && await safe(() => api.del(`/users/${b.dataset.del}`), "Account deleted")) load(); });
    $$("[data-rs]", body).forEach(b => b.onclick = async () => { const pw = await promptBox("Set new password", "New password (tell the user privately)", { type: "password", ok: "Set password", icon: "lock-reset" });
      if (pw && await safe(() => api.post(`/password-resets/${b.dataset.rs}/resolve`, { new_password: pw }), "Password updated")) load(); });
    $$("[data-dm]", body).forEach(b => b.onclick = async () => { if (await safe(() => api.post(`/password-resets/${b.dataset.dm}/dismiss`), "Request dismissed")) load(); });
  };
  const load = async () => { $$("#tabs button").forEach(b => b.classList.toggle("on", b.dataset.t === tab)); rows = await safe(() => api.get(tab === "accounts" ? "/users" : "/password-resets")) || []; draw(); };
  $$("#tabs button").forEach(b => b.onclick = () => { tab = b.dataset.t; load(); });
  $("#new").onclick = () => form(); $("#q").oninput = draw;
  await load();
}

// ================= NOTIFICATIONS =================
async function notificationsPage(el, { go, refresh }) {
  let only = false;
  const body = head(el, t("nav.notifications"), t("notifications.subtitle"), `<div class="tabs" id="tabs"><button data-t="0">${t("notifications.all")}</button><button data-t="1">${t("notifications.unread")}</button></div>
    <button class="btn" id="ra"><span class="mdi mdi-email-open-multiple-outline"></span>${t("notifications.markAll")}</button><button class="btn" id="cr"><span class="mdi mdi-broom"></span>${t("notifications.clearRead")}</button>`);
  const colors = { request: "#D99A1E", approved: "#1E9E6A", rejected: "#D9534F", inventory: "#0044D8", stock: "#D9534F", account: "#2F7DD1", project: "#2F7DD1", password: "#8E6BBF" };
  const icons = { request: "clipboard-text-outline", approved: "check-decagram-outline", rejected: "close-octagon-outline", inventory: "package-variant", stock: "alert", account: "account-outline", project: "briefcase-outline", password: "lock-reset" };
  const load = async () => {
    $$("#tabs button").forEach(b => b.classList.toggle("on", b.dataset.t === (only ? "1" : "0")));
    const rows = (await api.get("/notifications")).filter(n => !only || !n.is_read);
    body.innerHTML = rows.length ? rows.map(n => `<div class="note ${n.is_read ? "" : "unread"}" style="--c:${colors[n.kind] || "var(--primary)"}">
      <div class="ibadge" style="--c:${colors[n.kind] || "var(--primary)"}"><span class="mdi mdi-${icons[n.kind] || "bell-outline"}"></span></div>
      <div class="grow" style="min-width:0"><b>${esc(n.title)}</b><p>${esc(n.body)}</p><span class="muted small">${esc(n.created_at)}</span></div>
      <div class="col" style="gap:4px">${n.ref_type === "request" ? `<button class="btn sm ghost" data-open="${n.id}"><span class="mdi mdi-open-in-new"></span>${t("notifications.open")}</button>` : ""}
      ${n.is_read ? "" : `<button class="btn sm ghost" data-rd="${n.id}"><span class="mdi mdi-check"></span>${t("notifications.read")}</button>`}</div></div>`).join("")
      : `<div class="empty"><span class="mdi mdi-bell-check-outline"></span>${t("notifications.caughtUp")}</div>`;
    $$("[data-rd]", body).forEach(b => b.onclick = async () => { await safe(() => api.post(`/notifications/${b.dataset.rd}/read`)); load(); });
    $$("[data-open]", body).forEach(b => b.onclick = async () => { await safe(() => api.post(`/notifications/${b.dataset.open}/read`)); api.can("approvals") ? go("requests", { tab: "pending" }) : go("status"); });
  };
  $$("#tabs button").forEach(b => b.onclick = () => { only = b.dataset.t === "1"; load(); });
  $("#ra").onclick = async () => { await safe(() => api.post("/notifications/read-all"), t("notifications.marked")); load(); };
  $("#cr").onclick = async () => { await safe(() => api.del("/notifications"), t("notifications.cleared")); load(); };
  await load();
}

// ================= SETTINGS =================
const THEMES = [["plum", "KII Institute", ["#071D49", "#0044D8", "#A6CE39", "#F3F6FB"]], ["midnight", "Midnight Gold · dark", ["#0B0A10", "#C9A24E", "#9B7BD1", "#1C1A26"]],
  ["teal", "Ivory Teal", ["#0D3134", "#017E84", "#C9A24E", "#F2F6F6"]], ["sapphire", "Sapphire Night · dark", ["#0A0F1C", "#4C7DFF", "#E6B85C", "#172038"]]];
async function settingsPage(el, { refresh }) {
  const body = head(el, t("settings.title"), t("settings.subtitle"));
  const info = await api.get("/server-info").catch(() => ({}));
  const phoneUrl = info.https_url || info.http_url || location.origin;
  const iosInstall = /iPad|iPhone|iPod/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
  const installLabel = iosInstall ? t("settings.installIosApp") : t("settings.installWebApp");
  body.innerHTML = `<div class="col" style="gap:18px"><div class="card"><div class="card-h"><h3>${t("settings.mobileApp")}</h3><span class="mdi mdi-cellphone-arrow-down" style="font-size:24px;color:var(--primary)"></span></div>
    <p class="muted" style="margin-top:0">${t("settings.mobileAppDesc")}</p>
    <div class="app-install-actions"><button class="btn gold" id="pwa"><span class="mdi mdi-cellphone-arrow-down"></span>${installLabel}</button>
      ${iosInstall ? "" : `<a class="btn primary" href="https://github.com/Abdulqaharmaghdid/kii-csms/releases/latest/download/kii-store.apk" target="_blank" rel="noopener"><span class="mdi mdi-android"></span>${t("settings.downloadApk")}</a>`}</div>
    <p class="muted small" style="margin:10px 0 0">${t("settings.mobileInstallHelp")}</p></div>
    <div class="card"><div class="card-h"><h3>${t("settings.appearance")}</h3></div>
    <div class="muted small" style="margin-bottom:8px">${t("settings.theme")}</div><div class="grid3" style="grid-template-columns:repeat(auto-fit,minmax(170px,1fr))">${THEMES.map(([k, l, sw]) =>
      `<div class="theme-opt ${prefs.theme === k ? "on" : ""}" data-th="${k}"><div class="sw">${sw.map(c => `<i style="background:${c}"></i>`).join("")}</div><b>${l}</b></div>`).join("")}</div>
    <div class="grid3" style="margin-top:16px">${field(t("common.language"), `<select class="input" id="langset">${LANGS.map(([k, l]) => `<option value="${k}" ${prefs.lang === k ? "selected" : ""}>${l}</option>`).join("")}</select>`)}
    ${field(t("settings.fontSize"), `<select class="input" id="fs">${[["small", t("settings.small")], ["normal", t("settings.normal")], ["large", t("settings.large")]].map(([k, l]) => `<option value="${k}" ${prefs.fs === k ? "selected" : ""}>${l}</option>`).join("")}</select>`)}
    ${field(t("settings.tableDensity"), `<select class="input" id="dn">${[["comfortable", t("settings.comfortable")], ["compact", t("settings.compact")]].map(([k, l]) => `<option value="${k}" ${prefs.density === k ? "selected" : ""}>${l}</option>`).join("")}</select>`)}
    ${field(t("settings.popups"), `<label class="check" style="height:42px"><input type="checkbox" id="pp" ${prefs.popups ? "checked" : ""}>${t("settings.popupsText")}</label>`)}</div>
    <div class="row" style="margin-top:12px"><button class="btn" id="bn"><span class="mdi mdi-bell-ring-outline"></span>${t("settings.enableNotifications")}</button></div></div>
    <div class="card"><div class="card-h"><h3>Phone access</h3></div><div class="row wrap" style="gap:24px;align-items:flex-start">
      <img src="/api/qr.png?data=${encodeURIComponent(phoneUrl)}" style="width:170px;height:170px;border-radius:14px;border:1px solid var(--line);background:#fff">
      <div class="col grow" style="min-width:240px"><p style="margin:0">Scan this QR code with a phone on the same Wi-Fi to open the store app. Sign in with the same account.</p>
      <div class="kv"><span>Phone address</span><b class="mono">${esc(phoneUrl)}</b><span>PC address</span><span class="mono">${esc(info.http_url || location.origin)}</span><span>This browser</span><span class="mono">${esc(location.origin)}</span><span>Version</span><span>${esc(info.version || "")}</span></div>
      <p class="muted small" style="margin:0">Use the <b>https://</b> address on phones so the camera scanner works. The first time, the browser warns about the certificate — tap <i>Advanced → Proceed</i>. Then use the browser menu → <i>Add to Home screen</i> to install it like an app.</p></div></div></div>${api.isAdmin ? `<div class="card"><div class="card-h"><h3>${t("backup.title")}</h3><span class="mdi mdi-database-sync-outline" style="font-size:24px;color:var(--primary)"></span></div><p class="muted" style="margin-top:0">${t("backup.desc")}</p><div class="row wrap" style="gap:10px"><button class="btn primary" id="bdl"><span class="mdi mdi-download"></span>${t("backup.download")}</button><button class="btn" id="bmk"><span class="mdi mdi-database-plus-outline"></span>${t("backup.create")}</button><button class="btn" id="btm"><span class="mdi mdi-email-fast-outline"></span>${t("backup.testEmail")}</button></div></div>` : ""}</div>`;
  $$("[data-th]", body).forEach(opt => opt.onclick = () => { prefs.theme = opt.dataset.th; savePrefs(); $$("[data-th]", body).forEach(x => x.classList.toggle("on", x === opt)); toast(t("settings.themeApplied"), opt.textContent.trim()); });
  $("#langset").onchange = async e => {
    prefs.lang = e.target.value; savePrefs(); setLanguage(e.target.value);
    if (api.token) await safe(() => api.put("/auth/me", { language: e.target.value }));
    toast(t("settings.languageChanged"), "", "ok");
  };
  $("#pwa").onclick = () => window.kiiPromptInstall?.();
  $("#fs").onchange = e => { prefs.fs = e.target.value; savePrefs(); };
  $("#dn").onchange = e => { prefs.density = e.target.value; savePrefs(); refresh(); };
  $("#pp").onchange = e => { prefs.popups = e.target.checked; savePrefs(); };
  $("#bn").onclick = async () => { if (!("Notification" in window)) return toast("Not supported", "This browser has no notification support", "warn");
    const p = await Notification.requestPermission(); toast(p === "granted" ? "Notifications enabled" : "Notifications blocked", "", p === "granted" ? "ok" : "warn"); };
  if (api.isAdmin) {
    $("#bdl").onclick = () => download("/backup/download", "kii-store-backup.db.enc");
    $("#bmk").onclick = async () => { const r = await safe(() => api.post("/backup")); if (r?.ok) toast(t("backup.created", { file: r.file }), "", "ok"); };
    $("#btm").onclick = async () => { const r = await safe(() => api.post("/test-email")); if (r?.ok) toast(t("backup.testEmailSent", { to: r.to }), "", "ok"); };
  }
}

// ================= ACCOUNT =================
async function accountPage(el, { logout }) {
  const u = api.user = await api.get("/auth/me");
  const body = head(el, t("nav.account"), t("account.subtitle"));
  const Q = ["What is the name of your first school?", "What city were you born in?", "What is your favourite teacher's name?", "What was the name of your first pet?", "What is your mother's maiden name?"];
  body.innerHTML = `<div class="split"><div class="col" style="gap:18px"><div class="card"><div class="card-h"><h3>${t("account.profile")}</h3></div><div class="grid2">
      ${field(t("auth.fullName").replace(" *", ""), inp("full_name", { value: u.full_name }))}${field(t("auth.email").replace(" *", ""), inp("em", { value: u.username, attrs: "disabled" }))}
      ${field(t("auth.department"), inp("department", { value: u.department }))}${field(t("auth.phone"), inp("phone", { value: u.phone }))}</div>
      <div class="row" style="justify-content:flex-end;margin-top:14px"><button class="btn primary" id="sp"><span class="mdi mdi-content-save-outline"></span>${t("account.saveProfile")}</button></div></div>
    <div class="card"><div class="card-h"><h3>${t("account.changePassword")}</h3></div><div class="grid2">${field(t("account.currentPassword"), inp("cur", { type: "password", icon: "lock-outline" }), "", "span2")}
      ${field(t("account.newPassword"), inp("np", { type: "password", ph: "Letters and numbers, 8+ characters", icon: "lock-plus-outline" }))}${field(t("account.confirmNew"), inp("np2", { type: "password", icon: "lock-check-outline" }))}</div>
      <div class="row" style="justify-content:flex-end;margin-top:14px"><button class="btn primary" id="cp"><span class="mdi mdi-key-change"></span>${t("account.changePassword")}</button></div></div>
    <div class="card"><div class="card-h"><h3>${t("auth.recoveryQuestion")}</h3></div><div class="grid2">${field(t("account.question"), `<select class="input" id="rq">${Q.map(q => `<option ${u.recovery_question === q ? "selected" : ""}>${q}</option>`).join("")}</select>`, "", "span2")}
      ${field(t("account.answer"), inp("ra"))}${field(t("account.currentPassword"), inp("rcur", { type: "password", icon: "lock-outline" }))}</div>
      <div class="row" style="justify-content:flex-end;margin-top:14px"><button class="btn primary" id="sr"><span class="mdi mdi-shield-key-outline"></span>${t("account.saveRecovery")}</button></div></div>
    ${api.isAdmin ? `<div class="card"><div class="card-h"><h3>${t("account.2fa")}</h3><span class="chip ${u.totp_enabled ? "ok" : "warn"}">${u.totp_enabled ? t("account.2faEnabled") : t("account.2faDisabled")}</span></div>
      <p class="muted" style="margin-top:0">${t("account.2faDesc")}</p>
      <button class="btn ${u.totp_enabled ? "bad" : "primary"}" id="tfa"><span class="mdi mdi-shield-key-outline"></span>${u.totp_enabled ? t("account.2faDisable") : t("account.2faSetup")}</button></div>` : ""}</div>
    <div class="card sticky center"><div class="avatar lg" style="margin:6px auto 12px">${initials(u.full_name)}</div><h3>${esc(u.full_name)}</h3><div class="muted">${esc(u.username)}</div>
      <div style="margin:10px 0">${chip(u.role === "admin" ? t("auth.administrator") : t("auth.storeUser"), u.role === "admin" ? "gold" : "info")}</div>
      <div class="kv" style="text-align:left;margin-top:14px"><span>${t("auth.department")}</span><span>${esc(u.department || "—")}</span><span>${t("account.memberSince")}</span><span>${esc(u.created_at)}</span><span>${t("account.lastLogin")}</span><span>${esc(u.last_login || "—")}</span></div>
      <button class="btn block" id="lo" style="margin-top:18px"><span class="mdi mdi-logout"></span>${t("common.logout")}</button></div></div>`;
  bindEyes(body);
  $("#sp").onclick = async () => { const r = await safe(() => api.put("/auth/me", vals(body, ["full_name", "department", "phone"])), t("account.profileSaved")); if (r) { api.user = { ...api.user, ...r }; localStorage.setItem("kii.user", JSON.stringify(api.user)); } };
  $("#cp").onclick = async () => { const v = vals(body, ["cur", "np", "np2"]); if (v.np !== v.np2) return toast(t("auth.passwordsNoMatch"), "", "bad");
    const r = await safe(() => api.put("/auth/me/password", { current_password: v.cur, new_password: v.np }), t("account.passwordChanged"));
    if (r) { if (r.token) api.setSession(r.token, { ...api.user, must_change_password: false }, !!localStorage.getItem("kii.token")); ["cur", "np", "np2"].forEach(i => $("#" + i).value = ""); } };
  $("#sr").onclick = () => safe(() => api.put("/auth/me/recovery", { current_password: $("#rcur").value, recovery_question: $("#rq").value, recovery_answer: $("#ra").value.trim() }), t("account.recoverySaved"));
  if ($("#tfa", body)) $("#tfa").onclick = async () => {
    if (!u.totp_enabled) {
      const setup = await safe(() => api.post("/auth/me/2fa/setup"));
      if (!setup) return;
      const ok = await modal({ title: t("account.2faSetup"), icon: "shield-key-outline", wide: true, body: `<div class="center">
        <img src="/api/qr.png?data=${encodeURIComponent(setup.otpauth_url)}" style="width:210px;height:210px;background:#fff;border-radius:12px;border:1px solid var(--line)">
        <p>${t("account.2faScan")}</p><div class="kv" style="text-align:left"><span>${t("account.2faSecret")}</span><b class="mono">${esc(setup.secret)}</b></div>
        ${field(t("account.2faCode"), inp("tcode", { ph: "123456", attrs: 'inputmode="numeric" autocomplete="one-time-code"' }))}</div>`,
        actions: [{ label: t("common.cancel"), value: false }, { label: t("account.2faEnable"), cls: "primary", onClick: async ov => {
          const r = await safe(() => api.post("/auth/me/2fa/enable", { code: $("#tcode", ov).value.trim() }));
          if (r) { api.setSession(r.token, { ...api.user, totp_enabled: true }, !!localStorage.getItem("kii.token")); toast(t("account.2faOn")); return true; } return false; } }] });
      if (ok) accountPage(el, { logout });
    } else {
      const ok = await modal({ title: t("account.2faDisable"), icon: "shield-off-outline", color: "var(--bad)", body: `<div class="col">
        ${field(t("account.currentPassword"), inp("tpw", { type: "password", icon: "lock-outline" }))}${field(t("account.2faCode"), inp("tcode", { ph: "123456", attrs: 'inputmode="numeric"' }))}</div>`,
        actions: [{ label: t("common.cancel"), value: false }, { label: t("account.2faDisable"), cls: "bad", onClick: async ov => {
          const r = await safe(() => api.post("/auth/me/2fa/disable", { password: $("#tpw", ov).value, code: $("#tcode", ov).value.trim() }));
          if (r) { api.setSession(r.token, { ...api.user, totp_enabled: false }, !!localStorage.getItem("kii.token")); toast(t("account.2faOff")); return true; } return false; } }] });
      if (ok) accountPage(el, { logout });
    }
  };
  $("#lo").onclick = logout;
}

// ================= ABOUT =================
function aboutPage(el) {
  head(el, "About", "Kurdistan Innovation Institute · Central Store Management System");
  $(".body", el).innerHTML = `<div class="card" style="max-width:900px"><div class="row" style="gap:20px"><img class="about-logo" src="img/kii-logo-wide.png" alt="Kurdistan Innovation Institute">
    <div><h2>KII Central Store</h2><p class="muted" style="margin:6px 0">One system for the institute's central store: PCs for administrators, phones for users — same accounts, same live data.</p>${chip("Version 3.0", "gold")}</div></div>
    <div class="divider" style="margin:20px 0"></div><div class="grid2">${[["qrcode-scan", "Scan & request", "Users scan item QR codes or barcodes with their phone and send requests in seconds."],
      ["check-decagram-outline", "Approvals", "Administrators approve or reject; stock is reduced automatically and users are notified."],
      ["briefcase-outline", "Project inventories", "Every request can carry a project ID, giving per-project issued quantities and costs."],
      ["file-chart-outline", "Reports", "Export inventory and project reports to PDF, Excel and CSV, or print directly."],
      ["shield-account-outline", "Roles & privacy", "Supplier and cost information is only visible to administrators."],
      ["history", "Full history", "Every request, stock change and account action is recorded."]].map(([i, t, d]) =>
      `<div class="row" style="align-items:flex-start"><div class="ibadge"><span class="mdi mdi-${i}"></span></div><div><b>${t}</b><div class="muted small">${d}</div></div></div>`).join("")}</div>
    <p class="muted small" style="margin-top:22px">Built with Python (FastAPI + SQLAlchemy) · © Kurdistan Innovation Institute</p></div>`;
}

export const PAGES = {
  dashboard: { title: "Dashboard", render: dashboard }, inventory: { title: "Inventory", render: inventory },
  "add-item": { title: "Add Item", admin: true, render: addItem }, categories: { title: "Categories", render: categoriesPage },
  request: { title: "Request Items", render: requestPage }, requests: { title: "Requests", render: requestsPage },
  projects: { title: "Project Inventories", render: projectsPage, back: true }, history: { title: "History", render: historyPage, back: true },
  users: { title: "Admin · Accounts", admin: true, render: usersPage, back: true }, notifications: { title: "Notifications", render: notificationsPage, back: true },
  settings: { title: t("settings.title"), render: settingsPage, back: true }, account: { title: t("nav.account"), render: accountPage, back: true },
  about: { title: "About", render: aboutPage, back: true },
};
