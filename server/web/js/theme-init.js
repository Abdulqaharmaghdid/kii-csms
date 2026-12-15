// Apply saved display preferences before the first paint to avoid theme flash.
(function () {
  try {
    const p = JSON.parse(localStorage.getItem("kii.prefs") || "{}");
    const d = document.documentElement;
    d.dataset.theme = p.theme || "plum";
    d.dataset.density = p.density || "comfortable";
    d.dataset.fs = p.fs || "normal";
    d.lang = p.lang || "en";
    d.dataset.lang = p.lang || "en";
    d.dir = (p.lang === "ar" || p.lang === "ckb") ? "rtl" : "ltr";
  } catch (e) {}
})();
