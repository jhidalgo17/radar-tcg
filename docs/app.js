/* Radar TCG — static front end. Data comes from docs/data/*.json, written by the robots. */
const REPO = "jhidalgo17/radar-tcg";
const TYPES = [
  ["etb", "ETB", "Caja de Entrenador Élite"], ["booster_box", "Caja de sobres", "Caja de sobres (booster box)"],
  ["bundle", "Bundle", "Booster Bundle"], ["pack", "Sobres", "Sobre suelto"], ["blister", "Blíster", "Blíster"],
  ["tin", "Latas", "Lata"], ["collection", "Cajas especiales", "Caja especial (colección)"], ["upc", "Premium", "Colección Ultra Premium"],
  ["deck", "Mazos", "Mazo"], ["other", "Otros", "Otros"],
];
const TYPE = Object.fromEntries(TYPES.map(([k, s, l]) => [k, { short: s, label: l }]));
const TYPE_WORDS = { etb: "etb elite trainer box caja entrenador elite", booster_box: "booster box caja sobres display", bundle: "booster bundle", pack: "sobre booster pack", blister: "blister", tin: "lata tin", collection: "coleccion collection caja", upc: "ultra premium upc", deck: "mazo deck baraja" };
const LANGS = [["", "Todos"], ["es", "Español"], ["lat", "Latino"], ["en", "Inglés"], ["ja", "Japonés"], ["otros", "Otros"]];
const icon = (n) => `<svg class="i" aria-hidden="true"><use href="#i-${n}"/></svg>`;
// Flag emojis don't render on Windows, so flags are small images (flagcdn.com, free)
const CC = { lat: "mx", es: "es", en: "gb", ja: "jp", ko: "kr", zh: "cn", fr: "fr", it: "it", de: "de", pt: "pt" };
const FLAG = new Proxy({}, { get: (_, l) => CC[l] ? `<img class="fl" src="https://flagcdn.com/w40/${CC[l]}.png" alt="${String(l).toUpperCase()}" title="${LANG_NAME[l] || l}" data-alt="${String(l).toUpperCase()}">` : `<b class="flt" title="Idioma sin indicar">?</b>` });
const LANG_NAME = { lat: "español latino (LAT)", es: "español de España", en: "inglés", ja: "japonés", ko: "coreano", zh: "chino", fr: "francés", it: "italiano", de: "alemán", pt: "portugués", "?": "idioma sin indicar" };
const MAIN_LANGS = ["es", "lat", "en", "ja"];
const NEW_DAYS = 3;
const $ = (s, el = document) => el.querySelector(s);
const eur = (n) => n == null ? "—" : n.toLocaleString("es-ES", { style: "currency", currency: "EUR" });
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const norm = (s) => String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
const host = (u) => { try { return new URL(u).hostname; } catch { return ""; } };
const favicon = (u) => `https://www.google.com/s2/favicons?domain=${host(u)}&sz=64`;
const daysAgo = (iso) => iso ? (Date.now() - new Date(iso).getTime()) / 864e5 : Infinity;
function ago(iso) {
  const m = Math.round((Date.now() - new Date(iso).getTime()) / 6e4);
  if (!isFinite(m)) return "";
  if (m < 60) return `hace ${Math.max(1, m)} min`;
  if (m < 1440) return `hace ${Math.round(m / 60)} h`;
  return `hace ${Math.round(m / 1440)} d`;
}

const store = {
  get(k, d) { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* private mode */ } },
};

let DATA = { envios: { tiendas: {} }, precios: { grupos: [], tiendas: {}, sets: {} }, historial: {}, cambios: { cambios: [] }, tiendas: { tiendas: [] }, estado: {} };
let alerts = store.get("radar.alerts", []);
let prefs = Object.assign({ lang: "es", type: "", set: "", store: "", sort: "precio", stock: true, deal: false, ship: false, exclude: "", muted: [] }, store.get("radar.prefs", {}));
let byKey = {};
const savePrefs = () => store.set("radar.prefs", prefs);

async function loadJSON(name, fallback) {
  try {
    const r = await fetch(`data/${name}.json?v=${Date.now() / 3e5 | 0}`);
    return r.ok ? await r.json() : fallback;
  } catch { return fallback; }
}

/* ---------- helpers on groups ---------- */
function setOf(g) { return g.set ? DATA.precios.sets?.[g.set] : null; }
function setName(s, lang) { if (!s) return ""; return ((lang === "es" || lang === "lat") && s.es) || s.en || s.es || s.ja || s.id; }
function setLogo(s, lang) { if (!s) return null; return ((lang === "es" || lang === "lat") && s.logo_es) || s.logo_en || s.logo_es || null; }
function storeInfo(id) { return DATA.precios.tiendas?.[id] || { nombre: id }; }
const EU = "AT BE BG CY CZ DE DK EE ES FI FR GR HR HU IE IT LT LU LV MT NL PL PT RO SE SI SK".split(" ");
function originNote(id) {
  const p = storeInfo(id).pais;
  if (!p || p === "ES") return "";
  return EU.includes(p) ? ` · envía desde ${p}` : ` · envía desde ${p}, posibles aduanas`;
}
function storeUrl(id, offer) { return offer?.url || ""; }
function liveOffers(g) { return g.offers.filter((o) => !prefs.muted.includes(o.store)); }
/* shipping: null when the store does not say clearly */
function shipInfo(id) { return DATA.envios.tiendas?.[id] || null; }
function shipCost(o) {
  const e = shipInfo(o.store);
  if (!e) return null;
  if (e.gratis != null && o.price >= e.gratis) return 0;
  return e.coste ?? null;
}
/* a store not refreshed only counts if no other has it */
function inStock(g) { const all = liveOffers(g).filter((o) => o.available && !o.priceReview), fresh = all.filter((o) => !o.viejo); return fresh.length ? fresh : all; }
const total = (o) => o.price + (shipCost(o) ?? 0);
function cheapest(offers, by) { return offers.length ? offers.reduce((a, b) => (by(b) < by(a) ? b : a)) : null; }
/* cheapest offer on shelf price: what alerts and "chollos" are about */
function bestPriceOf(g) { return cheapest(inStock(g), (o) => o.price); }
/* what the visitor sees: with "Sumar envío", delivered price where the store says it, shelf price (and
   a note) where it does not, so an unpublished rate never hides a cheaper offer. Ties go to the known one. */
function bestOf(g) {
  if (!prefs.ship) return bestPriceOf(g);
  return cheapest(inStock(g), (o) => total(o) + (shipCost(o) == null ? 0.001 : 0));
}
function shipNote(o) {
  const e = shipInfo(o.store), c = shipCost(o);
  if (c === 0) return "envío gratis";
  const free = e?.gratis != null ? `gratis desde ${eur(e.gratis)}` : "";
  if (c != null) return [`+${eur(c)} envío`, free].filter(Boolean).join(", ");
  return free || "envío sin datos";
}
// A shop may use the same parent photo for several different designs.
// Prefer a photo unique to the model. Never merge products on this evidence.
const sharedPhotos = new Set();
const photoId = (url) => url.split("?")[0];
function indexPhotos(groups) {
  sharedPhotos.clear();
  const owner = new Map();
  for (const g of groups) for (const o of g.offers) {
    if (!o.image) continue;
    const id = photoId(o.image);
    if (owner.has(id) && owner.get(id) !== g.key) sharedPhotos.add(id);
    owner.set(id, g.key);
  }
}
function imageOf(g) {
  const photos = liveOffers(g).filter(o => o.image);
  const specific = photos.filter(o => !sharedPhotos.has(photoId(o.image)));
  return (specific.find(o => o.available && !o.viejo) || specific[0] || photos[0])?.image || null;
}
function storeCount(g) {
  const offers = prefs.stock ? inStock(g) : liveOffers(g);
  return new Set(offers.map(o => o.store)).size;
}
function dealPct(g) {
  if (g.confidence === "baja" || /por confirmar/i.test(g.name)) return 0;
  // One current price per shop. Repeated offers cannot skew the reference.
  const shops = new Map();
  for (const o of inStock(g)) {
    if (o.viejo || !(o.price > 0)) continue;
    shops.set(o.store, Math.min(shops.get(o.store) ?? Infinity, o.price));
  }
  if (shops.size < 3) return 0;
  const prices = [...shops.values()].sort((a, b) => a - b);
  const mid = Math.floor(prices.length / 2);
  const ref = prices.length % 2 ? prices[mid] : (prices[mid-1] + prices[mid]) / 2;
  const ratio = prices[0] / ref;
  return ratio >= 0.30 && ratio <= 0.90 ? Math.round((1 - ratio) * 100) : 0;
}
function badgesOf(g) {
  const b = [];
  if (!bestOf(g) && g.offers.some(o => o.priceReview && o.available)) b.push(`<span class="badge out">Revisar precio</span>`);
  else if (!bestOf(g)) b.push(`<span class="badge out">Agotado</span>`);
  else if (daysAgo(g.repuesto) < 2) b.push(`<span class="badge restock">Repuesto</span>`);
  if (daysAgo(g.visto) < NEW_DAYS && DATA.primera !== g.visto?.slice(0, 10)) b.push(`<span class="badge new">Nuevo</span>`);
  const d = dealPct(g); if (d) b.push(`<span class="badge deal" title="Ahorro frente a la mediana de al menos tres tiendas con stock, sin envío">-${d}%</span>`);
  return b.join("");
}
function thumb(g, big = false) {
  const img = imageOf(g), s = setOf(g), logo = setLogo(s, g.lang);
  const kind = esc(TYPE[g.type]?.short || "Pokémon");
  const fb = logo ? `<img class="logo" src="${esc(logo)}" alt="" loading="lazy" data-icon="${kind}">` : `<span class="fallback">${kind}</span>`;
  return `<div class="thumb">${img ? `<img class="prod" src="${esc(img)}" alt="" loading="${big ? "eager" : "lazy"}" referrerpolicy="no-referrer" data-fb="${esc(logo || "")}" data-icon="${kind}">` : fb}</div>`;
}
document.addEventListener("error", (e) => {
  const im = e.target;
  if (im.tagName !== "IMG") return;
  if (im.classList.contains("fl")) { im.replaceWith(Object.assign(document.createElement("b"), { className: "flt", textContent: im.dataset.alt })); return; }
  if (im.dataset.code) { // set logo: try the other language's logo, then show the set code
    if (im.dataset.fb && !im.dataset.failed) { im.dataset.failed = 1; im.src = im.dataset.fb; return; }
    im.replaceWith(Object.assign(document.createElement("span"), { className: "code", textContent: im.dataset.code })); return;
  }
  if (!im.dataset.icon) { im.style.visibility = "hidden"; return; } // favicons and small logos: just hide
  if (im.dataset.fb && !im.dataset.failed) { im.dataset.failed = 1; im.className = "logo"; im.src = im.dataset.fb; return; }
  im.replaceWith(Object.assign(document.createElement("span"), { className: "fallback", textContent: im.dataset.icon }));
}, true);

/* ---------- tabs ---------- */
function showTab(name) {
  document.querySelectorAll("[data-tab]").forEach((b) => b.setAttribute("aria-selected", b.dataset.tab === name));
  document.querySelectorAll(".tab").forEach((s) => s.classList.toggle("hidden", s.id !== `tab-${name}`));
  if (name === "mapa") initMap();
  if (name === "alertas") renderAlerts();
  if (name === "novedades") { renderFeed(); store.set("radar.feedSeen", DATA.cambios.cambios[0]?.fecha || null); renderNewCount(); }
  history.replaceState(null, "", `#${name}`);
  window.scrollTo(0, 0);
}
document.querySelectorAll("[data-tab]").forEach((b) => b.addEventListener("click", () => showTab(b.dataset.tab)));
document.addEventListener("click", (e) => { const g = e.target.closest("[data-goto]"); if (g) { e.preventDefault(); showTab(g.dataset.goto); } });

/* ---------- filters ---------- */
function renderChips() {
  const counts = {};
  DATA.precios.grupos.forEach((g) => { counts[g.lang] = (counts[g.lang] || 0) + 1; });
  const otros = Object.entries(counts).filter(([k]) => !MAIN_LANGS.includes(k)).reduce((a, [, n]) => a + n, 0);
  $("#langChips").innerHTML = LANGS.map(([k, l]) => {
    const n = k === "" ? DATA.precios.grupos.length : k === "otros" ? otros : counts[k] || 0;
    return `<button class="chip ${prefs.lang === k ? "on" : ""}" data-lang="${k}">${CC[k] ? FLAG[k] : ""} ${l}<span class="n">${n}</span></button>`;
  }).join("");
  $("#typeChips").innerHTML = `<button class="chip ${!prefs.type ? "on" : ""}" data-type="">Todo</button>` +
    TYPES.filter(([k]) => k !== "other").map(([k, s]) => `<button class="chip ${prefs.type === k ? "on" : ""}" data-type="${k}">${s}</button>`).join("");
  const s = DATA.precios.sets?.[prefs.set];
  const logo = setLogo(s, prefs.lang || "es");
  $("#setPickLabel").innerHTML = s ? `${logo ? `<img src="${esc(logo)}" alt="">` : ""}${esc(setName(s, prefs.lang || "es"))}` : `${icon("cards")} Todas las colecciones`;
  $("#fShip").checked = prefs.ship;
  $("#fSort").value = prefs.sort; $("#fStock").checked = prefs.stock; $("#fDeal").checked = prefs.deal;
  $("#clearFilters").classList.toggle("hidden", !(prefs.type || prefs.set || prefs.store || prefs.deal || $("#q").value));
}
$("#langChips").addEventListener("click", (e) => { const c = e.target.closest("[data-lang]"); if (!c) return; prefs.lang = c.dataset.lang; savePrefs(); renderChips(); renderList(); });
$("#typeChips").addEventListener("click", (e) => { const c = e.target.closest("[data-type]"); if (!c) return; prefs.type = c.dataset.type; savePrefs(); renderChips(); renderList(); });
$("#fStore").addEventListener("input", () => { prefs.store = $("#fStore").value; savePrefs(); renderChips(); renderList(); });
$("#fSort").addEventListener("input", () => { prefs.sort = $("#fSort").value; savePrefs(); renderList(); });
$("#fStock").addEventListener("input", () => { prefs.stock = $("#fStock").checked; savePrefs(); renderList(); });
$("#fShip").addEventListener("input", () => { prefs.ship = $("#fShip").checked; savePrefs(); renderList(); });
$("#fDeal").addEventListener("input", () => { prefs.deal = $("#fDeal").checked; savePrefs(); renderChips(); renderList(); });
let qTimer; $("#q").addEventListener("input", () => { clearTimeout(qTimer); qTimer = setTimeout(() => { renderChips(); renderList(); }, 120); });
$("#clearFilters").addEventListener("click", () => { Object.assign(prefs, { type: "", set: "", store: "", deal: false }); $("#q").value = ""; $("#fStore").value = ""; savePrefs(); renderChips(); renderList(); });

function searchText(g) {
  if (g._t) return g._t;
  const s = setOf(g);
  g._t = norm([g.name, ...g.offers.map((o) => o.title), s?.es, s?.en, s?.ja, s?.id, s?.serie_es, s?.serie_en, TYPE[g.type]?.label, TYPE_WORDS[g.type]].join(" "));
  return g._t;
}
function filtered() {
  const q = norm($("#q").value).split(/\s+/).filter(Boolean);
  const excl = norm(prefs.exclude).split(",").map((w) => w.trim()).filter(Boolean);
  const list = DATA.precios.grupos.filter((g) => {
    if (prefs.lang === "otros" ? MAIN_LANGS.includes(g.lang) : prefs.lang && g.lang !== prefs.lang) return false;
    if (prefs.type && g.type !== prefs.type) return false;
    if (prefs.set && g.set !== prefs.set) return false;
    const live = liveOffers(g); if (!live.length) return false;
    if (prefs.store && !live.some((o) => o.store === prefs.store && (!prefs.stock || o.available))) return false;
    if (prefs.stock && !bestOf(g)) return false;
    if (prefs.deal && !dealPct(g)) return false;
    const t = searchText(g);
    if (excl.some((w) => t.includes(w))) return false;
    return q.every((w) => t.includes(w));
  });
  const price = (g) => { const b = bestOf(g); return !b ? 1e9 : prefs.ship ? total(b) : b.price; };
  const cmp = {
    precio: (a, b) => price(a) - price(b),
    recientes: (a, b) => (b.visto || "").localeCompare(a.visto || "") || price(a) - price(b),
    repuesto: (a, b) => (b.repuesto || "").localeCompare(a.repuesto || "") || price(a) - price(b),
    chollo: (a, b) => dealPct(b) - dealPct(a) || price(a) - price(b),
    tiendas: (a, b) => storeCount(b) - storeCount(a) || price(a) - price(b),
    nombre: (a, b) => a.name.localeCompare(b.name, "es"),
  }[prefs.sort] || ((a, b) => price(a) - price(b));
  return list.sort(cmp);
}

/* ---------- product grid ---------- */
function tile(g) {
  const best = bestOf(g), s = setOf(g);
  const hasAlert = alerts.some((a) => a.key === g.key);
  const nStores = storeCount(g);
  const st = best ? storeInfo(best.store) : null;
  return `<article class="tile${hasAlert ? " watched" : ""}" data-key="${esc(g.key)}" tabindex="0">
    ${thumb(g)}
    <div class="badges">${badgesOf(g)}</div>
    <button class="bellbtn" data-alert="${esc(g.key)}" aria-pressed="${hasAlert}" aria-label="${hasAlert ? "Editar alerta" : "Crear alerta"}" title="${hasAlert ? "Editar alerta" : "Crear alerta"}">${icon("bell")}</button>
    <div class="info">
      <div class="meta kind">${g.lang === "?" ? "" : `<span class="flag">${FLAG[g.lang]}</span>`}<span>${esc(TYPE[g.type]?.short || "")}</span>${s ? `<span>${esc(setName(s, g.lang))}</span>` : ""}</div>
      <h3>${esc(g.name)}</h3>
      <div class="priceRow">${best ? `<b class="price">${eur(prefs.ship ? total(best) : best.price)}</b>` : `<span class="none">Agotado</span>`}<span class="muted small">${nStores} tienda${nStores === 1 ? "" : "s"}</span></div>
      ${best && prefs.ship ? `<div class="meta">${shipCost(best) == null ? "sin contar el envío" : "con envío"}</div>` : ""}
      ${best ? `<div class="meta shop"><img src="${favicon(best.url)}" alt="" loading="lazy">${esc(st.nombre)}</div>` : ""}
    </div>
  </article>`;
}
/* Latest restocks and price drops, shown above the grid while nothing is being searched */
function renderHot() {
  const busy = $("#q").value || prefs.type || prefs.set || prefs.store || prefs.deal;
  const seen = new Set();
  const excl = norm(prefs.exclude).split(",").map((w) => w.trim()).filter(Boolean);
  const items = busy ? [] : (DATA.cambios.cambios || []).filter((c) => {
    const g = byKey[c.key];
    if (!g || seen.has(c.key) || c.tipo === "nuevo" || prefs.muted.includes(c.tienda) || !bestOf(g)) return false;
    if (prefs.lang === "otros" ? MAIN_LANGS.includes(g.lang) : prefs.lang && g.lang !== prefs.lang) return false;
    if (excl.some((w) => searchText(g).includes(w))) return false;
    return seen.add(c.key);
  }).slice(0, 10);
  $("#hot").classList.toggle("hidden", !items.length);
  $("#hot").innerHTML = items.length ? `<h2>Recién salido</h2><div class="hot-row">${items.map((c) => {
    const g = byKey[c.key], img = imageOf(g) || setLogo(setOf(g), g.lang), kind = esc(TYPE[g.type]?.short || "");
    return `<button class="hot-item" data-key="${esc(g.key)}">
      <span class="him">${img ? `<img src="${esc(img)}" alt="" loading="lazy" referrerpolicy="no-referrer" data-icon="${kind}">` : `<span class="fallback">${kind}</span>`}</span>
      <span class="hot-txt"><span class="k ${c.tipo}">${c.tipo === "bajada" ? "Baja de precio" : "Vuelve a haber"}${c.fecha ? ` · ${ago(c.fecha)}` : ""}</span><span class="t">${esc(g.name)}</span>
      <span class="price">${c.antes ? `<s>${eur(c.antes)}</s> ` : ""}${eur(c.precio)}</span></span></button>`;
  }).join("")}</div>` : "";
}
$("#hot").addEventListener("click", (e) => { const h = e.target.closest("[data-key]"); if (h) openDetail(h.dataset.key); });
let shown = 40;
function renderList(reset = true) {
  if (reset) { shown = 40; renderHot(); }
  const list = filtered();
  const upd = DATA.estado.actualizado ? ago(DATA.estado.actualizado) : null;
  $("#meta").textContent = DATA.precios.grupos.length
    ? `${list.length} producto${list.length === 1 ? "" : "s"}${upd ? ` · revisado ${upd}` : ""}`
    : "";
  $("#list").innerHTML = list.length ? list.slice(0, shown).map(tile).join("") +
    (list.length > shown ? `<button class="ghost more" id="more">Ver ${Math.min(40, list.length - shown)} más</button>` : "")
    : DATA.precios.grupos.length
      ? `<div class="empty more"><b class="big">Aquí no hay nada</b>Con estos filtros no sale ningún producto.<br><button class="link" id="emptyClear">Quitar filtros</button>${prefs.stock ? ` · <button class="link" id="emptyStock">Ver también agotados</button>` : ""}</div>`
      : `<div class="empty more"><b class="big">Calentando motores</b>Todavía no hay precios: el robot los rellenará en su primera pasada.</div>`;
}
$("#list").addEventListener("click", (e) => {
  if (e.target.id === "more") { shown += 40; renderList(false); return; }
  if (e.target.id === "emptyClear") { $("#clearFilters").click(); prefs.lang = ""; savePrefs(); renderChips(); renderList(); return; }
  if (e.target.id === "emptyStock") { prefs.stock = false; savePrefs(); renderChips(); renderList(); return; }
  const bell = e.target.closest("[data-alert]"); if (bell) { e.stopPropagation(); openAlertDialog(bell.dataset.alert); return; }
  const t = e.target.closest(".tile"); if (t) openDetail(t.dataset.key);
});
$("#list").addEventListener("keydown", (e) => { if (e.key === "Enter" && e.target.classList.contains("tile")) openDetail(e.target.dataset.key); });

/* ---------- detail ---------- */
function sparkline(key) {
  const h = DATA.historial[key];
  if (!h || h.length < 2) return `<p class="muted small spark">El historial de precio aparecerá cuando el robot lleve unos días mirándolo.</p>`;
  const vals = h.map((p) => p[1]); const min = Math.min(...vals), max = Math.max(...vals);
  const w = 300, hgt = 56, span = max - min || 1;
  const pts = vals.map((v, i) => `${(i / (vals.length - 1)) * w},${hgt - 6 - ((v - min) / span) * (hgt - 12)}`).join(" ");
  return `<div class="spark"><svg viewBox="0 0 ${w} ${hgt}" preserveAspectRatio="none" role="img" aria-label="Historial del precio mínimo">
    <polyline fill="none" stroke="var(--red)" stroke-width="3" vector-effect="non-scaling-stroke" points="${pts}"/></svg>
    <div class="muted small">Mínimo ${eur(min)} · máximo ${eur(max)} · desde ${h[0][0]}</div></div>`;
}
function duplicateReport(g) {
  const title = "Revisar duplicado · " + g.name.slice(0, 100);
  const body = ["Ficha de Radar TCG", g.name, "Identificador " + g.key,
    [g.lang, g.set, g.type].filter(Boolean).join(" · "),
    "", "Otra ficha o tienda", "", "Qué coincide o qué está mal", ""].join("\n");
  return "https://github.com/" + REPO + "/issues/new?" + new URLSearchParams({ title, body });
}
function openDetail(key) {
  const g = byKey[key]; if (!g) return;
  const s = setOf(g), logo = setLogo(s, g.lang), best = bestOf(g);
  const known = (o) => !prefs.ship || shipCost(o) != null;
  const value = (o) => (prefs.ship ? total(o) : o.price);
  const offers = [...liveOffers(g)].sort((a, b) => (b.available - a.available) || Number(!!a.priceReview) - Number(!!b.priceReview) || value(a) - value(b) || (known(b) - known(a))).map((o) => `
    <div class="offer ${best && o === best ? "best" : ""}">
      <img src="${favicon(o.url)}" alt="" loading="lazy">
      <span class="who"><b>${esc(storeInfo(o.store).nombre)}</b><br><span class="st ${o.available ? "in" : "out"}">${o.available ? "En stock" : "Sin stock"}${o.priceReview ? " · Precio atípico, excluido del mínimo" : ""}${o.viejo ? " · sin actualizar" : ""}</span><span class="small muted">${originNote(o.store)}</span><br><span class="small muted ship">${shipNote(o)}${shipInfo(o.store)?.fuente ? ` · <a href="${esc(shipInfo(o.store).fuente)}" target="_blank" rel="noopener" title="${esc(shipInfo(o.store).texto || "")}">según su web</a>` : ""}</span></span>
      <span class="cost"><b class="price">${eur(value(o))}</b>${best && o === best ? `<small class="win">la más barata</small>` : best && o.available && value(o) > value(best) ? `<small>+${eur(value(o) - value(best))}</small>` : ""}</span>
      <a class="btn ${o.available ? "primary" : ""} go" href="${esc(o.url)}" target="_blank" rel="noopener">Ir ${icon("out")}</a>
    </div>`).join("");
  $("#detailBody").innerHTML = `
    <div class="sheethead"><span class="muted small">${esc(TYPE[g.type]?.label || "")} · ${FLAG[g.lang] || ""} ${esc(LANG_NAME[g.lang] || "")}</span><button class="iconbtn" data-close aria-label="Cerrar">${icon("close")}</button></div>
    <div class="dhead">${thumb(g, true)}<div><h3>${esc(g.name)}</h3>
      ${s ? `<div class="setline">${logo ? `<img src="${esc(logo)}" alt="">` : ""}<span>${esc(setName(s, g.lang))}${s.serie_es || s.serie_en ? ` · ${esc(((g.lang === "es" || g.lang === "lat") && s.serie_es) || s.serie_en || "")}` : ""}</span></div>` : ""}
      <div class="badges inline">${badgesOf(g)}</div>
      <div class="dprice">${best ? `<b class="price">${eur(value(best))}</b> <span class="muted small">en ${esc(storeInfo(best.store).nombre)}${prefs.ship ? (known(best) ? ", con envío" : ", sin contar el envío") : ""}</span>` : `<b class="out">${g.offers.some(o => o.priceReview && o.available) ? "Precio por confirmar" : "Agotado en todas"}</b>`}</div>
    </div></div>
    <details class="card">
      <summary><b>Comparar con TikTok Shop u otra oferta</b></summary>
      <p class="small">Introduce el total final de una unidad con cupón y envío. Compara la misma edición, idioma, cantidad y formato sellado. No se consultan cuentas ni se guardan precios personalizados.</p>
      <label>Total de la oferta (€)<input type="number" id="outsideTotal" inputmode="decimal" min="0.01" step="0.01"></label>
      <p id="outsideResult" aria-live="polite"></p>
    </details>
    ${g.confidence ? `<details class="card">
      <summary><b>Identificación del producto · confianza ${esc(g.confidence)}</b></summary>
      <p class="small">Se comparan la expansión, el formato, el idioma y las variantes indicadas por las tiendas. La confianza se refiere a la agrupación de ofertas.</p>
      <p class="small">${g.photosChecked ? "Ofertas con imagen analizada · " + Number(g.photosChecked) : "Sin imágenes analizadas todavía"}${g.visualMatch ? " · Coincidencia visual y de contenido" : ""}</p>
      <p class="small muted">ID · ${esc(g.key)}</p>
    </details>` : ""}
    <div class="offers">${offers}</div>
    ${sparkline(g.key)}
    <p class="small"><a data-report href="${esc(duplicateReport(g))}" target="_blank" rel="noopener noreferrer">Reportar duplicado</a> · Se abrirá un borrador en GitHub. Si lo envías, será público.</p>
    <div class="dactions">
      <button class="primary" data-alert="${esc(g.key)}">${icon("bell")} ${alerts.some((a) => a.key === g.key) ? "Editar alerta" : "Crear alerta"}</button>
      ${s ? `<button class="ghost" data-filterset="${esc(s.id)}">${icon("cards")} Ver toda la colección</button>` : ""}
      <a class="btn" href="https://www.cardmarket.com/es/Pokemon/Products/Search?searchString=${encodeURIComponent(g.name.replace(/\(.*?\)/g, ""))}" target="_blank" rel="noopener">Cardmarket ${icon("out")}</a>
    </div>`;
  const delivered = cheapest(liveOffers(g).filter(o => o.available && !o.priceReview && !o.viejo && shipCost(o) != null), total);
  $("#outsideTotal").addEventListener("input", e => {
    const price = e.target.valueAsNumber, output = $("#outsideResult");
    if (!e.target.value) { output.textContent = ""; return; }
    if (!e.target.validity.valid || !Number.isFinite(price)) { output.textContent = "Revisa el importe."; return; }
    if (!delivered) { output.textContent = "Sin referencias actualizadas con stock y envío conocido."; return; }
    const cents = Math.round(total(delivered)*100) - Math.round(price*100);
    const diff = cents ? `La oferta externa cuesta ${eur(Math.abs(cents)/100)} ${cents > 0 ? "menos" : "más"}.` : "El precio coincide.";
    output.textContent = `${storeInfo(delivered.store).nombre} · ${eur(total(delivered))} con envío estimado. ${diff} Solo se comparan ofertas actualizadas con portes conocidos.`;
  });
  $("#detail").showModal();
}
$("#detail").addEventListener("click", (e) => {
  if (e.target === $("#detail") || e.target.closest("[data-close]")) { $("#detail").close(); return; }
  const a = e.target.closest("[data-alert]"); if (a) { $("#detail").close(); openAlertDialog(a.dataset.alert); return; }
  const f = e.target.closest("[data-filterset]"); if (f) { $("#detail").close(); prefs.set = f.dataset.filterset; savePrefs(); showTab("precios"); renderChips(); renderList(); }
});

/* ---------- set picker ---------- */
function renderSetGrid() {
  const counts = {};
  DATA.precios.grupos.forEach((g) => {
    if (!g.set) return;
    if (prefs.lang === "otros" ? MAIN_LANGS.includes(g.lang) : prefs.lang && g.lang !== prefs.lang) return;
    counts[g.set] = (counts[g.set] || 0) + 1;
  });
  const q = norm($("#setSearch").value);
  const lang = prefs.lang || "es";
  const sets = Object.values(DATA.precios.sets || {}).filter((s) => counts[s.id] && (!q || norm([s.es, s.en, s.ja, s.id, s.serie_es, s.serie_en].join(" ")).includes(q)));
  const series = {};
  sets.forEach((s) => { const k = s.serie || "otros"; (series[k] ||= { name: (lang === "es" && s.serie_es) || s.serie_en || s.serie || "Otras", order: 0, sets: [] }).sets.push(s); series[k].order = Math.max(series[k].order, s.order || 0); });
  const blocks = Object.entries(series).sort(([ka, a], [kb, b]) => (ka === "ja") - (kb === "ja") || b.order - a.order).map(([, se]) => `
    <div class="serie">${esc(se.name)}</div>
    <div class="sets">${se.sets.sort((a, b) => (b.order || 0) - (a.order || 0)).map((s) => {
      const logo = setLogo(s, lang);
      return `<button class="setcard ${prefs.set === s.id ? "on" : ""}" data-set="${esc(s.id)}">
        <span class="lg">${logo ? `<img src="${esc(logo)}" alt="" loading="lazy" data-code="${esc(s.id)}" data-fb="${esc([s.logo_es, s.logo_en].find((u) => u && u !== logo) || "")}">` : `<span class="code">${esc(s.id)}</span>`}</span>
        <span>${esc(setName(s, lang))}</span><span class="n">${counts[s.id]} producto${counts[s.id] === 1 ? "" : "s"}</span></button>`;
    }).join("")}</div>`).join("");
  $("#setGrid").innerHTML = `<button class="setcard ${!prefs.set ? "on" : ""}" data-set="" data-all>Todas las colecciones</button>` +
    (blocks || `<p class="empty">No hay colecciones con productos para este idioma.</p>`);
}
$("#setPicker").addEventListener("click", () => { $("#setSearch").value = ""; renderSetGrid(); $("#setDialog").showModal(); });
$("#setSearch").addEventListener("input", renderSetGrid);
$("#setDialog").addEventListener("click", (e) => {
  if (e.target === $("#setDialog") || e.target.closest("[data-close]")) { $("#setDialog").close(); return; }
  const c = e.target.closest("[data-set]"); if (!c) return;
  prefs.set = c.dataset.set; savePrefs(); $("#setDialog").close(); renderChips(); renderList();
});

/* ---------- settings ---------- */
$("#openSettings").addEventListener("click", () => {
  $("#excludeWords").value = prefs.exclude;
  $("#muteList").innerHTML = Object.entries(DATA.precios.tiendas || {}).filter(([, s]) => s.ok || s.productos)
    .map(([id, s]) => `<button type="button" class="chip ${prefs.muted.includes(id) ? "on" : ""}" data-mute="${id}">${esc(s.nombre)}</button>`).join("") || `<span class="muted small">Sin tiendas todavía.</span>`;
  $("#settings").showModal();
});
$("#muteList").addEventListener("click", (e) => {
  const c = e.target.closest("[data-mute]"); if (!c) return;
  const id = c.dataset.mute;
  prefs.muted = prefs.muted.includes(id) ? prefs.muted.filter((x) => x !== id) : [...prefs.muted, id];
  c.classList.toggle("on"); c.textContent = storeInfo(id).nombre;
});
$("#settings").addEventListener("close", () => { prefs.exclude = $("#excludeWords").value; savePrefs(); fillStores(); renderChips(); renderList(); });

/* ---------- alerts ---------- */
let dialogKey = null;
function openAlertDialog(key) {
  const g = byKey[key]; if (!g) return;
  dialogKey = key;
  const existing = alerts.find((a) => a.key === key);
  const best = bestPriceOf(g);
  $("#adTitle").textContent = g.name;
  $("#adPrice").value = existing?.max ?? (best ? Math.floor(best.price * 0.9) : "");
  $("#adRestock").checked = existing ? existing.restock : true;
  $("#adCap").checked = existing ? !!existing.cap : true;
  $("#adCap").disabled = !$("#adRestock").checked;
  $("#adRestock").onchange = () => { $("#adCap").disabled = !$("#adRestock").checked; };
  $("#alertDialog").showModal();
}
$("#alertDialog").addEventListener("close", () => {
  if ($("#alertDialog").returnValue !== "ok" || !dialogKey) return;
  const g = byKey[dialogKey];
  const max = parseFloat(String($("#adPrice").value).replace(",", "."));
  alerts = alerts.filter((a) => a.key !== dialogKey);
  alerts.push({ key: dialogKey, name: g.name, lang: g.lang, type: g.type, set: g.set, max: Number.isFinite(max) && max > 0 ? max : null, restock: $("#adRestock").checked, cap: $("#adCap").checked, created: new Date().toISOString().slice(0, 10) });
  store.set("radar.alerts", alerts);
  renderList(false); renderAlertCount();
});
function groupForAlert(a) {
  if (byKey[a.key]) return byKey[a.key];
  // Do not move an old alert to a different model in the same set.
  const matches = DATA.precios.grupos.filter(g => g.name === a.name && (!a.lang || g.lang === a.lang)
    && (!a.type || g.type === a.type) && (!a.set || g.set === a.set));
  return matches.length === 1 ? matches[0] : null;
}
function alertMet(a, g) {
  const best = g && bestPriceOf(g); if (!best) return false;
  return a.max != null ? best.price <= a.max : !!a.restock;
}
function issueUrl(a, g) {
  const p = new URLSearchParams({
    template: "alerta.yml", labels: "alerta", title: `Alerta: ${a.name}`,
    clave: g?.key || a.key, precio: a.max ?? "", avisar: a.restock ? (a.max != null ? (a.cap ? "Bajada de precio y reposición dentro del límite" : "Bajada de precio y reposición") : "Solo reposición") : "Solo bajada de precio",
  });
  return `https://github.com/${REPO}/issues/new?${p}`;
}
function renderAlertCount() {
  const n = alerts.filter((a) => alertMet(a, groupForAlert(a))).length;
  $("#alertCount").textContent = n; $("#alertCount").classList.toggle("hidden", !n);
}
function renderAlerts() {
  $("#alertList").innerHTML = alerts.length ? alerts.map((a, i) => {
    const g = groupForAlert(a); const met = alertMet(a, g); const best = g && bestPriceOf(g);
    return `<div class="card ${met ? "met" : ""}"><b>${FLAG[a.lang] || ""} ${esc(a.name)}</b><div class="small muted">
      ${a.max != null ? `Límite ${eur(a.max)}` : "Sin límite de precio"}${a.restock ? (a.cap && a.max != null ? " · reposición dentro del límite" : " · y reposición") : ""} · ahora ${g ? (best ? eur(best.price) : "agotado") : "no encontrado hoy"}</div>
      ${met ? `<p class="in"><b>Se cumple</b> en ${esc(storeInfo(best.store).nombre)}: <a href="${esc(best.url)}" target="_blank" rel="noopener">ir a la tienda ↗</a></p>` : ""}
      <div class="row"><a class="btn" href="${issueUrl(a, g)}" target="_blank" rel="noopener">Avisarme en el móvil</a>
      ${g ? `<button class="ghost" data-open="${esc(g.key)}">Ver</button>` : ""}<button class="ghost" data-del="${i}">Borrar</button></div></div>`;
  }).join("") : `<div class="empty"><b class="big">Ninguna todavía</b>Aún no tienes alertas. Pulsa la campana de un producto.</div>`;
}
$("#alertList").addEventListener("click", (e) => {
  const o = e.target.closest("[data-open]"); if (o) { openDetail(o.dataset.open); return; }
  const i = e.target.dataset.del; if (i === undefined) return;
  alerts.splice(+i, 1); store.set("radar.alerts", alerts); renderAlerts(); renderAlertCount(); renderList(false);
});

/* ---------- feed ---------- */
let feedKind = "";
const KIND = { reposicion: "Vuelve a haber stock", nuevo: "Nuevo en tienda", bajada: "Baja de precio" };
function dayName(iso) {
  if (!iso) return "Antes";
  const d = new Date(iso), diff = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(iso).setHours(0, 0, 0, 0)) / 864e5);
  return diff <= 0 ? "Hoy" : diff === 1 ? "Ayer" : d.toLocaleDateString("es-ES", { weekday: "long", day: "numeric", month: "long" });
}
function renderFeed() {
  const excl = norm(prefs.exclude).split(",").map((w) => w.trim()).filter(Boolean);
  const items = (DATA.cambios.cambios || []).filter((c) => {
    const g = byKey[c.key]; if (!g) return false;
    if (feedKind && c.tipo !== feedKind) return false;
    if (prefs.muted.includes(c.tienda)) return false;
    if (prefs.lang === "otros" ? MAIN_LANGS.includes(g.lang) : prefs.lang && g.lang !== prefs.lang) return false;
    return !excl.some((w) => searchText(g).includes(w));
  }).slice(0, 150);
  let day = "";
  $("#feed").innerHTML = items.length ? items.map((c) => {
    const g = byKey[c.key]; const label = KIND[c.tipo] || c.tipo;
    const head = dayName(c.fecha) === day ? "" : `<h2 class="day">${(day = dayName(c.fecha))}</h2>`;
    const kind = esc(TYPE[g.type]?.short || "");
    const img = imageOf(g) || setLogo(setOf(g), g.lang);
    return `${head}<div class="ev ${esc(c.tipo)}" data-key="${esc(g.key)}"><div class="im">${img ? `<img src="${esc(img)}" alt="" loading="lazy" referrerpolicy="no-referrer" data-icon="${kind}">` : `<span class="fallback">${kind}</span>`}</div>
      <div><b class="k">${label}</b> · <span class="small muted">${esc(storeInfo(c.tienda).nombre)}</span><div class="t">${FLAG[g.lang] || ""} ${esc(g.name)}</div></div>
      <div class="p">${c.antes ? `<s class="muted small">${eur(c.antes)}</s><br>` : ""}<b class="price">${eur(c.precio)}</b><span class="ago">${c.fecha ? ago(c.fecha) : ""}</span></div></div>`;
  }).join("") : `<div class="empty"><b class="big">Todo tranquilo</b>Nada nuevo con tus filtros${prefs.lang ? ` (idioma: ${esc(LANGS.find((l) => l[0] === prefs.lang)?.[2] || prefs.lang)})` : ""}. El robot avisa aquí en cuanto detecta algo.</div>`;
}
$("#feedChips").addEventListener("click", (e) => {
  const c = e.target.closest("[data-k]"); if (!c) return;
  feedKind = c.dataset.k; document.querySelectorAll("#feedChips .chip").forEach((x) => x.classList.toggle("on", x === c)); renderFeed();
});
$("#feed").addEventListener("click", (e) => { const ev = e.target.closest(".ev"); if (ev) openDetail(ev.dataset.key); });
function renderNewCount() {
  const seen = store.get("radar.feedSeen", null);
  const n = (DATA.cambios.cambios || []).filter((c) => byKey[c.key] && (!seen || (c.fecha || "") > seen)).length;
  $("#newCount").textContent = n > 99 ? "99+" : n; $("#newCount").classList.toggle("hidden", !n);
}

/* ---------- store status ---------- */
function renderStatus() {
  const rows = Object.entries(DATA.precios.tiendas || {}).map(([id, s]) => `<div class="st-row"><span>${s.url ? `<img src="${favicon(s.url)}" alt="">` : ""}${esc(s.nombre)}</span>
    <span class="${s.ok ? "in" : "out"}">${s.ok ? `✓ ${s.productos} productos` : `✗ ${esc(s.error || "sin datos")}`}</span></div>`);
  $("#storeStatus").innerHTML = rows.join("") || `<p class="muted small">Sin datos todavía.</p>`;
}
function fillStores() {
  const ids = new Set(DATA.precios.grupos.flatMap((g) => g.offers.map((o) => o.store)));
  $("#fStore").innerHTML = `<option value="">Todas las tiendas</option>` +
    [...ids].filter((id) => !prefs.muted.includes(id)).map((id) => [id, storeInfo(id).nombre]).sort((a, b) => a[1].localeCompare(b[1], "es"))
      .map(([id, n]) => `<option value="${id}">${esc(n)}</option>`).join("");
  $("#fStore").value = ids.has(prefs.store) && !prefs.muted.includes(prefs.store) ? prefs.store : "";
  prefs.store = $("#fStore").value;
}

/* ---------- map ---------- */
let map, layer, here = null;
const mapFilters = new Set(["especializada", "cadena"]);
const COLORS = { especializada: "#e0361b", cadena: "#2456c9", otra: "#8a8376" };
const CAT_LABEL = { especializada: "Tienda especializada", cadena: "Cadena (suele tener TCG)", otra: "Otra tienda (videojuegos, cómics…)" };
function km(a, b) {
  const R = 6371, r = Math.PI / 180, dLat = (b.lat - a.lat) * r, dLon = (b.lon - a.lon) * r;
  const x = Math.sin(dLat / 2) ** 2 + Math.cos(a.lat * r) * Math.cos(b.lat * r) * Math.sin(dLon / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(x));
}
function zoomFor(r) { return r <= 1 ? 15 : r <= 3 ? 14 : r <= 5 ? 13 : r <= 10 ? 12 : r <= 25 ? 10 : 8; }
function initMap() {
  if (map || here) { if (map) setTimeout(() => map.invalidateSize(), 50); return; }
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
  if (map) map.setView([p.lat, p.lon], zoomFor(+$("#radius").value));
  renderStores();
}
// Five stops fit the mobile Maps URL limit of three intermediate waypoints.
const savedWalk = store.get("radar.walk", []);
let walk = Array.isArray(savedWalk) ? [...new Set(savedWalk.filter(id => typeof id === "string"))].slice(0, 5) : [];
function renderWalk() {
  const panel = $("#walk");
  const stops = walk.map(id => DATA.tiendas.tiendas.find(s => s.id === id)).filter(Boolean);
  if (DATA.tiendas.tiendas.length) walk = stops.map(s => s.id);
  panel.hidden = !stops.length;
  if (!stops.length) return;
  const point = s => `${s.lat},${s.lon}`;
  const args = new URLSearchParams({api: "1", travelmode: "walking", destination: point(stops.at(-1))});
  if (stops.length > 1) args.set("origin", point(stops[0]));
  if (stops.length > 2) args.set("waypoints", stops.slice(1, -1).map(point).join("|"));
  panel.innerHTML = `<b>Mi ruta a pie · ${stops.length}/5</b>
    <ol>${stops.map((s,i) => `<li>${esc(s.nombre)}
      ${i ? `<button class="ghost" data-earlier="${i}" aria-label="Adelantar ${esc(s.nombre)}">↑</button>` : ""}
      <button class="ghost" data-stop="${esc(s.id)}" aria-label="Quitar ${esc(s.nombre)}">×</button></li>`).join("")}</ol>
    <a class="btn primary" target="_blank" rel="noopener" href="https://www.google.com/maps/dir/?${esc(args.toString())}">Abrir en Google Maps</a>
    <button class="ghost" data-reset-walk>Vaciar ruta</button>
    <p class="small muted">Se guarda en este dispositivo. Confirma la apertura y la preparación del pedido antes de salir.</p>`;
}
$("#tab-mapa").addEventListener("click", e => {
  const b = e.target.closest("[data-stop], [data-earlier], [data-reset-walk]");
  if (!b) return;
  if (b.hasAttribute("data-reset-walk")) walk = [];
  else if (b.hasAttribute("data-earlier")) {
    const i = Number(b.dataset.earlier);
    [walk[i-1],walk[i]] = [walk[i],walk[i-1]];
  } else {
    const id = b.dataset.stop;
    if (walk.includes(id)) walk = walk.filter(x => x !== id);
    else if (walk.length < 5) walk.push(id);
  }
  store.set("radar.walk", walk);
  renderStores();
});
function storeMatches(s) {
  const cats = ["especializada", "cadena", "otra"].filter((c) => mapFilters.has(c));
  if (cats.length && !cats.includes(s.categoria)) return false;
  if (mapFilters.has("pickup") && !s.recogida) return false;
  if (mapFilters.has("liga") && !s.liga) return false;
  for (const f of ["tcg", "vgc", "go"]) if (mapFilters.has(f) && !s.torneos?.[f]) return false;
  if (mapFilters.has("cp") && s.cp !== true) return false;
  return true;
}
function renderStores() {
  renderWalk();
  if (!here) return;
  const radius = +$("#radius").value;
  const list = DATA.tiendas.tiendas.map((s) => ({ ...s, d: km(here, s) }))
    .filter((s) => s.d <= radius && storeMatches(s)).sort((a, b) => a.d - b.d);
  if (layer) {
    layer.clearLayers();
    L.circle([here.lat, here.lon], { radius: radius * 1000, color: "#888", weight: 1, fillOpacity: 0.04 }).addTo(layer);
    if (here.acc > 300) L.circle([here.lat, here.lon], { radius: here.acc, color: "#2d6cdf", weight: 1, dashArray: "4 4", fillOpacity: 0.06 }).addTo(layer);
    L.circleMarker([here.lat, here.lon], { radius: 7, color: "#fff", weight: 2, fillColor: "#111", fillOpacity: 1 }).addTo(layer).bindPopup(esc(here.label || "Tú"));
    list.forEach((s) => L.circleMarker([s.lat, s.lon], { radius: s.liga || (s.torneos && Object.keys(s.torneos).length) ? 10 : 7, color: "#fff", weight: 2, fillColor: COLORS[s.categoria] || "#888", fillOpacity: 1 })
      .addTo(layer).bindPopup(`<b>${esc(s.nombre)}</b><br>${esc(CAT_LABEL[s.categoria])}<br>${s.d.toFixed(1)} km<br><a href="${gmaps(s)}" target="_blank" rel="noopener">Cómo llegar</a>`));
  }
  const total = DATA.tiendas.tiendas.length;
  const tournFilter = ["liga", "tcg", "vgc", "go", "cp"].some((f) => mapFilters.has(f));
  $("#mapMeta").textContent = total
    ? `${list.length} tienda${list.length === 1 ? "" : "s"} a menos de ${radius} km de ${here.label || "tu posición"}`
    : "Todavía no hay tiendas: el robot del mapa las rellenará en su primera pasada.";
  if (here.acc > 1500) {
    $("#mapMeta").innerHTML = `<b>Ojo:</b> tu navegador solo da una ubicación aproximada (±${(here.acc / 1000).toFixed(0)} km): en ordenadores sin GPS sale de la conexión a internet y puede marcar otro municipio. <b>Escribe tu barrio o ciudad</b> arriba para afinar. · ${list.length} tiendas a menos de ${radius} km`;
  }
  if (!list.length && total) {
    const near = DATA.tiendas.tiendas.map((s) => ({ ...s, d: km(here, s) })).filter(storeMatches).sort((a, b) => a.d - b.d).slice(0, 5);
    if (near.length) {
      $("#storeList").innerHTML = `<p class="muted small">No hay ninguna a menos de ${radius} km. Las más cercanas:</p>` + near.map(storeCard).join("");
      if (layer) near.forEach((s) => L.circleMarker([s.lat, s.lon], { radius: 8, color: "#fff", weight: 2, fillColor: COLORS[s.categoria] || "#888", fillOpacity: 1 }).addTo(layer).bindPopup(`<b>${esc(s.nombre)}</b><br>${s.d.toFixed(1)} km`));
      if (map) map.fitBounds([[here.lat, here.lon], ...near.map((s) => [s.lat, s.lon])], { padding: [30, 30] });
      return;
    }
  }
  $("#storeList").innerHTML = list.slice(0, 60).map(storeCard).join("") ||
    (total ? `<div class="empty"><b class="big">Zona sin tiendas</b>${tournFilter ? "Aún no hay tiendas con torneos verificados en esta zona. Si conoces una, <a href=\"" + storeIssue(null) + "\" target=\"_blank\" rel=\"noopener\">añádela</a> y amplía el radio." : "No hay tiendas con estos filtros. Prueba a ampliar el radio."}</div>` : "");
}
function gmaps(s) { return `https://www.google.com/maps/dir/?api=1&destination=${s.lat},${s.lon}`; }
function storeCard(s) {
  const t = s.torneos || {};
  const tags = [s.liga && "Liga Play! Pokémon", t.tcg && "Torneos TCG", t.vgc && "Torneos VGC", t.go && "Torneos GO", s.cp === true && "Da CP"].filter(Boolean);
  return `<div class="card store ${esc(s.categoria)}"><h3>${esc(s.nombre)}</h3>
    <div class="small muted">${s.d.toFixed(1)} km · ${esc(CAT_LABEL[s.categoria])}${s.direccion ? ` · ${esc(s.direccion)}` : ""}</div>
    ${tags.length ? `<div class="tags" style="margin-top:6px">${tags.map((x) => `<span class="tag">${x}</span>`).join("")}</div>` : ""}
    ${s.recogida ? `<p class="small"><b>Recogida</b> · ${esc(s.recogida)}</p>` : ""}
    ${s.horario ? `<p class="small">Horario publicado · ${esc(s.horario)}</p>` : ""}
    ${s.verificado ? `<div class="small muted" style="margin-top:4px">Fuente: ${esc(s.verificado)}</div>` : ""}
    <div class="actions"><a class="btn primary" href="${gmaps(s)}" target="_blank" rel="noopener">Cómo llegar</a>
    ${s.web ? `<a class="btn" href="${esc(s.web)}" target="_blank" rel="noopener">Web</a>` : ""}
    <button class="btn" data-stop="${esc(s.id)}" aria-pressed="${walk.includes(s.id)}" ${walk.length >= 5 && !walk.includes(s.id) ? "disabled" : ""}>${walk.includes(s.id) ? "Quitar de la ruta" : "Añadir a mi ruta"}</button>
    <a class="btn" href="${storeIssue(s)}" target="_blank" rel="noopener">Corregir</a></div></div>`;
}
function storeIssue(s) {
  const p = new URLSearchParams({ template: "tienda.yml", labels: "tienda", title: `Tienda: ${s?.nombre || ""}`, nombre: s?.nombre || "", direccion: s?.direccion || "" });
  return `https://github.com/${REPO}/issues/new?${p}`;
}
$("#mapChips").addEventListener("click", (e) => {
  const c = e.target.closest("[data-f]"); if (!c) return;
  const f = c.dataset.f;
  mapFilters.has(f) ? mapFilters.delete(f) : mapFilters.add(f);
  c.classList.toggle("on", mapFilters.has(f)); renderStores();
});
$("#radius").addEventListener("input", () => { if (map && here) map.setView([here.lat, here.lon], zoomFor(+$("#radius").value)); renderStores(); });
$("#locate").addEventListener("click", () => {
  const btn = $("#locate");
  if (!navigator.geolocation) { $("#mapMeta").textContent = "Tu navegador no permite la ubicación: escribe un sitio en el buscador."; return; }
  btn.textContent = "Buscando…"; btn.disabled = true;
  navigator.geolocation.getCurrentPosition(
    (p) => {
      btn.textContent = "Usar mi ubicación"; btn.disabled = false;
      const acc = Math.round(p.coords.accuracy || 0);
      setHere({ lat: p.coords.latitude, lon: p.coords.longitude, label: "tu ubicación", acc });
    },
    () => { btn.textContent = "Usar mi ubicación"; btn.disabled = false; $("#mapMeta").textContent = "No he podido obtener tu ubicación (permiso denegado o sin señal). Escribe un sitio en el buscador."; },
    { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 });
});
$("#placeForm").addEventListener("submit", async (e) => {
  e.preventDefault(); const q = $("#place").value.trim(); if (!q) return;
  try {
    const r = await fetch(`https://nominatim.openstreetmap.org/search?format=json&limit=1&countrycodes=es&q=${encodeURIComponent(q)}`);
    const hit = (await r.json())[0];
    if (!hit) { $("#mapMeta").textContent = `No encuentro «${q}». Prueba con calle y ciudad.`; return; }
    setHere({ lat: +hit.lat, lon: +hit.lon, label: q });
    $("#place").blur();
  } catch { $("#mapMeta").textContent = "No he podido buscar ese sitio ahora. Inténtalo de nuevo."; }
});

/* ---------- dialogs: close on backdrop ---------- */
["#alertDialog", "#settings"].forEach((id) => $(id).addEventListener("click", (e) => { if (e.target === $(id)) $(id).close(); }));

/* ---------- start ---------- */
(async function start() {
  $("#repoLink").href = `https://github.com/${REPO}`;
  $("#secretsLink").href = `https://github.com/${REPO}/settings/secrets/actions`;
  $("#addStore").href = storeIssue(null);
  const [precios, historial, cambios, tiendas, estado, envios] = await Promise.all([
    loadJSON("precios", DATA.precios), loadJSON("historial", {}), loadJSON("cambios", { cambios: [] }), loadJSON("tiendas", { tiendas: [] }), loadJSON("estado", {}), loadJSON("envios", DATA.envios)]);
  precios.sets ||= {}; precios.grupos ||= []; precios.tiendas ||= {}; cambios.cambios ||= [];
  DATA = { precios, historial, cambios, tiendas, estado, envios };
  // first day the robot saw anything: products seen that day are not "new", they were just the first scan
  DATA.primera = precios.grupos.reduce((m, g) => (g.visto && (!m || g.visto < m) ? g.visto : m), null)?.slice(0, 10);
  byKey = Object.fromEntries(precios.grupos.map((g) => [g.key, g]));
  for (const g of precios.grupos) for (const alias of g.aliases || []) byKey[alias] ??= g;
  indexPhotos(precios.grupos);
  fillStores(); renderChips(); renderList(); renderStatus(); renderAlertCount(); renderNewCount();
  const tab = location.hash.slice(1);
  if (["precios", "novedades", "mazo", "mapa", "alertas"].includes(tab)) showTab(tab);
})();
