/* Radar TCG — static front end. Data comes from docs/data/*.json, written by the robots. */
const REPO = "jhidalgo17/radar-tcg";
const TYPE_LABELS = {
  etb: "Caja de Entrenador Élite", booster_box: "Caja de sobres", bundle: "Booster Bundle",
  upc: "Colección Ultra Premium", blister: "Blíster", tin: "Lata", deck: "Mazo",
  collection: "Colección / caja", pack: "Sobre suelto", other: "Otros",
};
const LANG_LABELS = { es: "ES", en: "EN", ja: "JP", ko: "KO", zh: "CN", fr: "FR", it: "IT", de: "DE", pt: "PT", "?": "¿idioma?" };
const MAIN_LANGS = ["es", "en", "ja", "?"];
const $ = (s) => document.querySelector(s);
const eur = (n) => n == null ? "—" : n.toLocaleString("es-ES", { style: "currency", currency: "EUR" });
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const norm = (s) => String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();

const store = {
  get(k, d) { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* private mode */ } },
};

let DATA = { precios: { grupos: [], tiendas: {} }, historial: {}, cambios: { cambios: [] }, tiendas: { tiendas: [] } };
let alerts = store.get("radar.alerts", []);
const groupByKey = () => Object.fromEntries(DATA.precios.grupos.map((g) => [g.key, g]));

async function loadJSON(name, fallback) {
  try {
    const r = await fetch(`data/${name}.json?v=${Date.now() / 6e5 | 0}`);
    return r.ok ? await r.json() : fallback;
  } catch { return fallback; }
}

/* ---------- tabs ---------- */
function showTab(name) {
  document.querySelectorAll("[data-tab]").forEach((b) => b.setAttribute("aria-selected", b.dataset.tab === name));
  document.querySelectorAll(".tab").forEach((s) => s.classList.toggle("hidden", s.id !== `tab-${name}`));
  if (name === "mapa") initMap();
  if (name === "alertas") renderAlerts();
  history.replaceState(null, "", `#${name}`);
}
document.querySelectorAll("[data-tab]").forEach((b) => b.addEventListener("click", () => showTab(b.dataset.tab)));

/* ---------- prices ---------- */
function storeName(id) { return DATA.precios.tiendas?.[id]?.nombre || id; }

function drop(g) {
  const h = DATA.historial[g.key];
  if (!h || h.length < 2 || g.best == null) return 0;
  const max = Math.max(...h.slice(-30).map((p) => p[1]));
  return max - g.best;
}

function sparkline(key) {
  const h = DATA.historial[key];
  if (!h || h.length < 2) return "";
  const vals = h.map((p) => p[1]); const min = Math.min(...vals), max = Math.max(...vals);
  const w = 300, hgt = 36, span = max - min || 1;
  const pts = vals.map((v, i) => `${(i / (vals.length - 1)) * w},${hgt - 4 - ((v - min) / span) * (hgt - 8)}`).join(" ");
  return `<div class="spark" title="Precio mínimo: de ${eur(min)} a ${eur(max)} desde ${h[0][0]}">
    <svg viewBox="0 0 ${w} ${hgt}" preserveAspectRatio="none"><polyline fill="none" stroke="var(--accent)" stroke-width="2" points="${pts}"/></svg>
    <span class="muted small">Mínimo histórico ${eur(min)} · máximo ${eur(max)} (desde ${h[0][0]})</span></div>`;
}

function filtered() {
  const q = norm($("#q").value).split(/\s+/).filter(Boolean);
  const lang = $("#fLang").value, type = $("#fType").value, st = $("#fStore").value, stock = $("#fStock").checked;
  let list = DATA.precios.grupos.filter((g) => {
    if (lang === "otros" ? MAIN_LANGS.includes(g.lang) : lang && g.lang !== lang) return false;
    if (type && g.type !== type) return false;
    if (st && !g.offers.some((o) => o.store === st)) return false;
    if (stock && g.best == null) return false;
    const text = norm(g.name + " " + g.offers.map((o) => o.title).join(" "));
    return q.every((w) => text.includes(w));
  });
  const sort = $("#fSort").value;
  const cmp = {
    precio: (a, b) => (a.best ?? 1e9) - (b.best ?? 1e9),
    tiendas: (a, b) => b.stores - a.stores || (a.best ?? 1e9) - (b.best ?? 1e9),
    bajada: (a, b) => drop(b) - drop(a),
    nombre: (a, b) => a.name.localeCompare(b.name, "es"),
  }[sort];
  return list.sort(cmp);
}

function productCard(g) {
  const img = g.offers.find((o) => o.image)?.image;
  const offers = g.offers.map((o) => `<div class="offer">
      <span>${esc(storeName(o.store))}<br><span class="st ${o.available ? "in" : "out"}">${o.available ? "En stock" : "Sin stock"}</span></span>
      <b>${eur(o.price)}</b>
      <a href="${esc(o.url)}" target="_blank" rel="noopener">Ver ↗</a></div>`).join("");
  const hasAlert = alerts.some((a) => a.key === g.key);
  return `<article class="card prod" data-key="${esc(g.key)}">
    ${img ? `<img src="${esc(img)}" alt="" loading="lazy" referrerpolicy="no-referrer">` : `<div class="ph"></div>`}
    <div><h3>${esc(g.name)}</h3>
      <div class="tags"><span class="tag lang">${LANG_LABELS[g.lang] || g.lang}</span><span class="tag">${TYPE_LABELS[g.type] || g.type}</span>
      <span class="tag">${g.stores} tienda${g.stores > 1 ? "s" : ""}</span></div></div>
    <div class="price">${g.best != null ? `<b>${eur(g.best)}</b><span class="muted small">${esc(storeName(g.offers[0].store))}</span>` : `<span class="none">Agotado</span>`}
      <button class="bell" data-alert="${esc(g.key)}" title="Crear alerta" aria-label="Crear alerta">${hasAlert ? "🔔" : "🔕"}</button></div>
    <button class="toggle" data-toggle>Ver las ${g.offers.length} ofertas ▾</button>
    <div class="offers hidden">${offers}${sparkline(g.key)}</div>
  </article>`;
}

let shown = 40;
function renderList(reset = true) {
  if (reset) shown = 40;
  const list = filtered();
  const upd = DATA.precios.actualizado ? new Date(DATA.precios.actualizado).toLocaleString("es-ES", { dateStyle: "short", timeStyle: "short" }) : null;
  $("#meta").textContent = DATA.precios.grupos.length
    ? `${list.length} producto${list.length === 1 ? "" : "s"} · actualizado ${upd}`
    : "Todavía no hay precios: el robot los rellenará en su primera pasada.";
  $("#list").innerHTML = list.slice(0, shown).map(productCard).join("") +
    (list.length > shown ? `<button class="ghost" id="more">Ver ${Math.min(40, list.length - shown)} más</button>` : "");
}
$("#list").addEventListener("click", (e) => {
  const t = e.target;
  if (t.id === "more") { shown += 40; renderList(false); return; }
  if (t.dataset.toggle !== undefined) {
    const box = t.nextElementSibling; box.classList.toggle("hidden");
    t.textContent = box.classList.contains("hidden") ? t.textContent.replace("▴", "▾") : t.textContent.replace("▾", "▴");
  }
  if (t.dataset.alert) openAlertDialog(t.dataset.alert);
});
["#q", "#fLang", "#fType", "#fStore", "#fSort", "#fStock"].forEach((s) => $(s).addEventListener("input", () => {
  store.set("radar.filters", { lang: $("#fLang").value, type: $("#fType").value, store: $("#fStore").value, sort: $("#fSort").value, stock: $("#fStock").checked });
  renderList();
}));

function renderStatus() {
  const rows = Object.entries(DATA.precios.tiendas || {}).map(([id, s]) => `<div class="st-row"><span>${esc(s.nombre)}</span>
    <span class="${s.ok ? "in" : "out"}">${s.ok ? `✓ ${s.productos} productos` : `✗ ${esc(s.error || "sin datos")}`}</span></div>`);
  $("#storeStatus").innerHTML = rows.join("") || `<p class="muted small">Sin datos todavía.</p>`;
}

function fillSelects() {
  const types = [...new Set(DATA.precios.grupos.map((g) => g.type))];
  $("#fType").innerHTML = `<option value="">Todo tipo de producto</option>` +
    Object.keys(TYPE_LABELS).filter((t) => types.includes(t)).map((t) => `<option value="${t}">${TYPE_LABELS[t]}</option>`).join("");
  $("#fStore").innerHTML = `<option value="">Todas las tiendas</option>` +
    Object.entries(DATA.precios.tiendas || {}).filter(([, s]) => s.ok).map(([id, s]) => `<option value="${id}">${esc(s.nombre)}</option>`).join("");
  const f = store.get("radar.filters", null);
  if (f) { $("#fLang").value = f.lang; $("#fType").value = f.type; $("#fStore").value = f.store; $("#fSort").value = f.sort || "precio"; $("#fStock").checked = f.stock; }
}

/* ---------- alerts ---------- */
let dialogKey = null;
function openAlertDialog(key) {
  const g = groupByKey()[key]; if (!g) return;
  dialogKey = key;
  const existing = alerts.find((a) => a.key === key);
  $("#adTitle").textContent = g.name;
  $("#adPrice").value = existing?.max ?? (g.best ? Math.floor(g.best * 0.9) : "");
  $("#adRestock").checked = existing ? existing.restock : true;
  $("#alertDialog").showModal();
}
$("#alertDialog").addEventListener("close", () => {
  if ($("#alertDialog").returnValue !== "ok" || !dialogKey) return;
  const g = groupByKey()[dialogKey];
  const max = parseFloat(String($("#adPrice").value).replace(",", "."));
  alerts = alerts.filter((a) => a.key !== dialogKey);
  alerts.push({ key: dialogKey, name: g.name, max: Number.isFinite(max) ? max : null, restock: $("#adRestock").checked, created: new Date().toISOString().slice(0, 10) });
  store.set("radar.alerts", alerts);
  renderList(false); renderAlertCount();
});

function alertMet(a, g) {
  if (!g || g.best == null) return false;
  return a.max != null && g.best <= a.max;
}
function issueUrl(a) {
  const p = new URLSearchParams({
    template: "alerta.yml", labels: "alerta", title: `Alerta: ${a.name}`,
    clave: a.key, precio: a.max ?? "", avisar: a.restock ? (a.max != null ? "Bajada de precio y reposición" : "Solo reposición") : "Solo bajada de precio",
  });
  return `https://github.com/${REPO}/issues/new?${p}`;
}
function renderAlertCount() {
  const by = groupByKey(); const n = alerts.filter((a) => alertMet(a, by[a.key])).length;
  $("#alertCount").textContent = n; $("#alertCount").classList.toggle("hidden", !n);
}
function renderAlerts() {
  const by = groupByKey();
  $("#alertList").innerHTML = alerts.length ? alerts.map((a, i) => {
    const g = by[a.key]; const met = alertMet(a, g);
    return `<div class="card ${met ? "met" : ""}"><b>${esc(a.name)}</b><div class="small muted">
      ${a.max != null ? `Límite ${eur(a.max)}` : "Sin límite de precio"}${a.restock ? " · y reposición" : ""} · ahora ${g ? (g.best != null ? eur(g.best) : "agotado") : "no encontrado hoy"}</div>
      ${met ? `<p class="in"><b>✓ Se cumple</b> en ${esc(storeName(g.offers[0].store))}: <a href="${esc(g.offers[0].url)}" target="_blank" rel="noopener">ir a la tienda ↗</a></p>` : ""}
      <div class="row" style="margin-top:8px"><a class="btn" href="${issueUrl(a)}" target="_blank" rel="noopener">📲 Avisarme en el móvil</a>
      <button class="ghost" data-del="${i}">Borrar</button></div></div>`;
  }).join("") : `<p class="muted">Aún no tienes alertas.</p>`;
  const ch = DATA.cambios.cambios || [];
  const label = { bajada: "Baja de precio", reposicion: "Vuelve a haber stock", nuevo: "Nuevo producto" };
  $("#changes").innerHTML = ch.length ? ch.slice(0, 50).map((c) => {
    const g = by[c.key]; if (!g) return "";
    return `<div class="card"><b>${label[c.tipo] || c.tipo}</b> · ${esc(g.name)}<div class="small">${c.antes ? `${eur(c.antes)} → ` : ""}<b>${eur(c.precio)}</b> en ${esc(storeName(g.offers[0].store))}</div></div>`;
  }).join("") : `<p class="muted">Sin cambios en la última revisión.</p>`;
}
$("#alertList").addEventListener("click", (e) => {
  const i = e.target.dataset.del; if (i === undefined) return;
  alerts.splice(+i, 1); store.set("radar.alerts", alerts); renderAlerts(); renderAlertCount(); renderList(false);
});

/* ---------- map ---------- */
let map, layer, here = null;
const mapFilters = new Set(["especializada", "cadena"]);
const COLORS = { especializada: "#e3350d", cadena: "#2d6cdf", otra: "#8a8f98" };
const CAT_LABEL = { especializada: "Tienda especializada", cadena: "Cadena (suele tener TCG)", otra: "Otra tienda (videojuegos, cómics…)" };

function km(a, b) {
  const R = 6371, r = Math.PI / 180, dLat = (b.lat - a.lat) * r, dLon = (b.lon - a.lon) * r;
  const x = Math.sin(dLat / 2) ** 2 + Math.cos(a.lat * r) * Math.cos(b.lat * r) * Math.sin(dLon / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(x));
}
function initMap() {
  if (map || here) return;
  if (typeof L !== "undefined") {
    map = L.map("map", { zoomControl: true }).setView([41.3911, 2.1806], 14);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 19, attribution: "© OpenStreetMap" }).addTo(map);
    layer = L.layerGroup().addTo(map);
  } else {
    $("#map").innerHTML = `<p class="muted" style="padding:12px">No se ha podido cargar el mapa; la lista de abajo sí funciona.</p>`;
  }
  const saved = store.get("radar.here", null);
  setHere(saved || { lat: 41.3911, lon: 2.1806, label: "Arc de Triomf (ejemplo)" }, false);
}
function setHere(p, save = true) {
  here = p; if (save) store.set("radar.here", p);
  if (map) map.setView([p.lat, p.lon], +$("#radius").value <= 3 ? 14 : 12);
  renderStores();
}
function storeMatches(s) {
  const cats = ["especializada", "cadena", "otra"].filter((c) => mapFilters.has(c));
  if (cats.length && !cats.includes(s.categoria)) return false;
  for (const f of ["tcg", "vgc", "go"]) if (mapFilters.has(f) && !s.torneos?.[f]) return false;
  if (mapFilters.has("cp") && s.cp !== true) return false;
  return true;
}
function renderStores() {
  if (!here) return;
  const radius = +$("#radius").value;
  const list = DATA.tiendas.tiendas.map((s) => ({ ...s, d: km(here, s) }))
    .filter((s) => s.d <= radius && storeMatches(s)).sort((a, b) => a.d - b.d);
  if (layer) {
    layer.clearLayers();
    L.circle([here.lat, here.lon], { radius: radius * 1000, color: "#888", weight: 1, fillOpacity: 0.04 }).addTo(layer);
    L.circleMarker([here.lat, here.lon], { radius: 7, color: "#fff", weight: 2, fillColor: "#111", fillOpacity: 1 }).addTo(layer).bindPopup(esc(here.label || "Tú"));
    list.forEach((s) => L.circleMarker([s.lat, s.lon], { radius: s.torneos && Object.keys(s.torneos).length ? 9 : 7, color: "#fff", weight: 2, fillColor: COLORS[s.categoria] || "#888", fillOpacity: 1 })
      .addTo(layer).bindPopup(`<b>${esc(s.nombre)}</b><br>${esc(CAT_LABEL[s.categoria])}<br>${s.d.toFixed(1)} km<br><a href="${gmaps(s)}" target="_blank" rel="noopener">Cómo llegar</a>`));
  }
  const total = DATA.tiendas.tiendas.length;
  $("#mapMeta").textContent = total
    ? `${list.length} tienda${list.length === 1 ? "" : "s"} a menos de ${radius} km de ${here.label || "tu posición"}`
    : "Todavía no hay tiendas: el robot del mapa las rellenará en su primera pasada.";
  $("#storeList").innerHTML = list.slice(0, 60).map(storeCard).join("");
}
function gmaps(s) { return `https://www.google.com/maps/dir/?api=1&destination=${s.lat},${s.lon}`; }
function storeCard(s) {
  const t = s.torneos || {};
  const tags = [t.tcg && "Torneos TCG", t.vgc && "Torneos VGC", t.go && "Torneos GO", s.cp === true && "Da CP (League Challenge/Cup)"].filter(Boolean);
  return `<div class="card store"><h3>${esc(s.nombre)}</h3>
    <div class="small muted">${s.d.toFixed(1)} km · ${esc(CAT_LABEL[s.categoria])}${s.direccion ? ` · ${esc(s.direccion)}` : ""}</div>
    ${tags.length ? `<div class="tags" style="margin-top:6px">${tags.map((x) => `<span class="tag lang">${x}</span>`).join("")}</div>` : ""}
    ${s.verificado ? `<div class="small muted" style="margin-top:4px">Fuente: ${esc(s.verificado)}</div>` : ""}
    <div class="actions"><a class="btn primary" href="${gmaps(s)}" target="_blank" rel="noopener">Cómo llegar</a>
    ${s.web ? `<a class="btn" href="${esc(s.web)}" target="_blank" rel="noopener">Web</a>` : ""}
    <a class="btn" href="${storeIssue(s)}" target="_blank" rel="noopener">Corregir datos</a></div></div>`;
}
function storeIssue(s) {
  const p = new URLSearchParams({ template: "tienda.yml", labels: "tienda", title: `Tienda: ${s?.nombre || ""}`, nombre: s?.nombre || "", direccion: s?.direccion || "" });
  return `https://github.com/${REPO}/issues/new?${p}`;
}
$("#mapChips").addEventListener("click", (e) => {
  const f = e.target.dataset.f; if (!f) return;
  mapFilters.has(f) ? mapFilters.delete(f) : mapFilters.add(f);
  e.target.classList.toggle("on", mapFilters.has(f)); renderStores();
});
$("#radius").addEventListener("input", () => { if (map && here) map.setView([here.lat, here.lon], +$("#radius").value <= 3 ? 14 : +$("#radius").value <= 10 ? 12 : 9); renderStores(); });
$("#locate").addEventListener("click", () => {
  if (!navigator.geolocation) return alert("Tu navegador no permite la ubicación.");
  $("#locate").textContent = "Buscando…";
  navigator.geolocation.getCurrentPosition(
    (p) => { $("#locate").textContent = "📍 Usar mi ubicación"; setHere({ lat: p.coords.latitude, lon: p.coords.longitude, label: "tu ubicación" }); },
    () => { $("#locate").textContent = "📍 Usar mi ubicación"; alert("No he podido obtener tu ubicación. Escribe un sitio en el buscador."); },
    { enableHighAccuracy: true, timeout: 10000 });
});
$("#placeForm").addEventListener("submit", async (e) => {
  e.preventDefault(); const q = $("#place").value.trim(); if (!q) return;
  try {
    const r = await fetch(`https://nominatim.openstreetmap.org/search?format=json&limit=1&countrycodes=es&q=${encodeURIComponent(q)}`);
    const hit = (await r.json())[0];
    if (!hit) return alert("No encuentro ese sitio.");
    setHere({ lat: +hit.lat, lon: +hit.lon, label: q });
  } catch { alert("No he podido buscar ese sitio ahora."); }
});

/* ---------- start ---------- */
(async function start() {
  $("#repoLink").href = `https://github.com/${REPO}`;
  $("#addStore").href = storeIssue(null);
  const [precios, historial, cambios, tiendas] = await Promise.all([
    loadJSON("precios", DATA.precios), loadJSON("historial", {}), loadJSON("cambios", { cambios: [] }), loadJSON("tiendas", { tiendas: [] })]);
  DATA = { precios, historial, cambios, tiendas };
  fillSelects(); renderList(); renderStatus(); renderAlertCount();
  const tab = location.hash.slice(1);
  if (["precios", "mapa", "alertas"].includes(tab)) showTab(tab);
})();
