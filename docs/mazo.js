/* Cost of a deck list with Cardmarket prices, served by TCGdex (tcgdex.dev). Loaded after app.js. */
const TCGDEX = "https://api.tcgdex.net/v2/en";
const DAY = 864e5;
const BASIC_ENERGY = /^(basic\s+)?(\{[a-z]\}|grass|fire|water|lightning|psychic|fighting|darkness|metal|fairy|planta|fuego|agua|rayo|ps[ií]quic[ao]|lucha|oscur[ao]|met[aá]lic[ao])?\s*(basic\s+)?(energy|energ[ií]a)(\s+b[aá]sica)?(\s+(\{[a-z]\}|grass|fire|water|lightning|psychic|fighting|darkness|metal|planta|fuego|agua|rayo|ps[ií]quic[ao]|lucha|oscur[ao]|met[aá]lic[ao]))?$|^energ[ií]a b[aá]sica.*$|^basic .*energy$/i;
let deck = store.get("radar.deck", { text: "", have: {} });
let deckRun = 0, deckRows = [], setCodes = null;
const setCards = {};

/* "4 Charizard ex OBF 125": quantity, name, set code, number (the format Limitless and TCG Live export) */
function parseDeck(text) {
  const rows = new Map(), bad = [];
  for (const raw of String(text).split(/\r?\n/)) {
    const line = raw.trim().replace(/^[*•-]\s*/, "");
    if (!line || /^(pok[eé]mon|trainer|entrenador(es)?|energy|energ[ií]as?|total( cards)?)\b[^0-9]*:?\s*\d*$/i.test(line)) continue;
    const m = line.match(/^(\d{1,2})\s*x?\s+(.+?)(?:\s+([A-Za-z][A-Za-z0-9.-]{1,9})\s+([A-Za-z]{0,3}\d{1,3}[a-z]?))?(?:\s+(PH|FA))?$/);
    if (!m) { bad.push(raw.trim()); continue; }
    const [, qty, name, code, num] = m;
    const key = code ? `${code.toUpperCase()}-${num}` : norm(name);
    const row = rows.get(key) || { key, name, code: code?.toUpperCase() || "", num: num || "", qty: 0, basic: BASIC_ENERGY.test(name) };
    row.qty += +qty;
    rows.set(key, row);
  }
  return { rows: [...rows.values()], bad };
}

async function tcgdex(path) {
  const r = await fetch(`${TCGDEX}${path}`);
  if (r.status === 404) return null;
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

async function loadCodes() {
  if (setCodes) return setCodes;
  const data = await loadJSON("sets", { sets: [] });
  const codes = {};
  (data.sets || []).forEach((s) => {
    if (s.serie === "ja") return;
    (s.abbr || []).forEach((c) => { codes[c.toUpperCase()] ||= s.id; });
  });
  (data.sets || []).forEach((s) => { codes[s.id.toUpperCase()] ||= s.id; });
  return (setCodes = codes);
}

const sameNumber = (a, b) => String(a).toUpperCase().replace(/^([A-Z]*)0+(?=\d)/, "$1") === String(b).toUpperCase().replace(/^([A-Z]*)0+(?=\d)/, "$1");

function cardPrice(card) {
  const c = card?.pricing?.cardmarket;
  if (!c) return null;
  const pick = (suffix) => [c[`trend${suffix}`], c[`avg30${suffix}`], c[`avg${suffix}`], c[`low${suffix}`]].find((v) => v > 0);
  const price = pick("") ?? pick("-holo");
  return price == null ? null : { price, low: c.low > 0 ? c.low : null, updated: c.updated || null };
}

async function priceRow(row, codes, cache) {
  const setId = codes[row.code];
  if (!row.code) return { ...row, error: "falta la colección y el número" };
  if (!setId) return { ...row, error: `no reconozco la colección ${row.code}` };
  const cached = cache[row.key];
  if (cached && Date.now() - cached.at < DAY) return { ...row, ...cached.card };
  setCards[setId] ||= tcgdex(`/sets/${encodeURIComponent(setId)}`).catch((e) => { delete setCards[setId]; throw e; });
  const brief = (await setCards[setId])?.cards?.find((c) => sameNumber(c.localId, row.num));
  if (!brief) return { ...row, error: `no encuentro el número ${row.num} en ${row.code}` };
  const full = await tcgdex(`/cards/${encodeURIComponent(brief.id)}`);
  const card = { id: brief.id, official: full?.name || brief.name, image: brief.image || null, price: cardPrice(full)?.price ?? null, low: cardPrice(full)?.low ?? null, updated: cardPrice(full)?.updated ?? null };
  cache[row.key] = { at: Date.now(), card };
  return { ...row, ...card };
}

const need = (row) => Math.max(0, row.qty - Math.min(row.qty, deck.have[row.key] || 0));

function deckTotals() {
  let total = 0, all = 0, unknown = 0, cards = 0;
  for (const r of deckRows) {
    cards += r.qty;
    if (r.basic) continue;
    if (r.price == null) { unknown += need(r); continue; }
    total += r.price * need(r); all += r.price * r.qty;
  }
  return { total, all, unknown, cards };
}

function renderDeckTotal(bad) {
  const t = deckTotals();
  $("#deckTotal").innerHTML = `<span class="muted small">Te faltan por</span> <b class="price">${eur(t.total)}</b>
    <div class="small muted">Lista completa: ${eur(t.all)} · ${t.cards} cartas${t.cards !== 60 ? " (un mazo tiene 60)" : ""}${t.unknown ? ` · <b class="out">${t.unknown} sin precio, no sumadas</b>` : ""}</div>
    ${bad?.length ? `<div class="small out">No entiendo: ${bad.map(esc).join(" · ")}</div>` : ""}`;
}

function renderDeckRows() {
  const sorted = [...deckRows].sort((a, b) => (a.basic - b.basic) || (b.price || 0) * b.qty - (a.price || 0) * a.qty);
  $("#deckList").innerHTML = sorted.map((r) => `<div class="deckrow">
    <b class="qty">${r.qty}×</b>
    <span class="who"><b>${esc(r.official || r.name)}</b><br><span class="small muted">${esc(r.code)} ${esc(r.num)}${r.error ? ` · <span class="out">${esc(r.error)}</span>` : ""}${r.low ? ` · desde ${eur(r.low)}` : ""}</span></span>
    ${r.basic ? `<span class="small muted">energía básica, no se suma</span>` : `<label class="have small">Tengo <input type="number" min="0" max="${r.qty}" inputmode="numeric" data-have="${esc(r.key)}" value="${deck.have[r.key] || 0}"></label>
    <span class="cost"><b class="price">${r.price == null ? "?" : eur(r.price)}</b><small>${r.price == null ? "sin precio" : "por carta"}</small></span>
    <a class="small" href="https://www.cardmarket.com/es/Pokemon/Products/Search?searchString=${encodeURIComponent(r.official || r.name)}" target="_blank" rel="noopener" aria-label="Buscar en Cardmarket">${icon("out")}</a>`}
  </div>`).join("");
}

async function computeDeck() {
  const run = ++deckRun;
  deck.text = $("#deckText").value;
  store.set("radar.deck", deck);
  const { rows, bad } = parseDeck(deck.text);
  if (!rows.length) {
    deckRows = []; $("#deckList").innerHTML = "";
    $("#deckTotal").innerHTML = `<span class="small muted">${bad.length ? "No entiendo esas líneas. El formato es «4 Charizard ex OBF 125»." : "Pega una lista para calcular."}</span>`;
    return;
  }
  $("#deckTotal").innerHTML = `<span class="small muted">Buscando precios de ${rows.length} cartas…</span>`;
  const cache = store.get("radar.cm", {});
  let codes, failed = false;
  try { codes = await loadCodes(); } catch { codes = {}; }
  const out = [], queue = [...rows];
  const worker = async () => {
    for (let row; (row = queue.shift()) && run === deckRun;) {
      if (row.basic) { out.push(row); continue; }
      try { out.push(await priceRow(row, codes, cache)); }
      catch { failed = true; out.push({ ...row, error: "no se ha podido consultar TCGdex" }); }
    }
  };
  await Promise.all([worker(), worker(), worker(), worker()]);
  if (run !== deckRun) return;
  store.set("radar.cm", cache);
  deckRows = out;
  renderDeckRows(); renderDeckTotal(bad);
  if (failed) $("#deckTotal").insertAdjacentHTML("beforeend", `<div class="small out">Alguna consulta ha fallado: vuelve a pulsar Calcular.</div>`);
}

$("#deckForm").addEventListener("submit", (e) => { e.preventDefault(); computeDeck(); });
$("#deckList").addEventListener("input", (e) => {
  const key = e.target.dataset.have; if (key === undefined) return;
  deck.have[key] = Math.max(0, parseInt(e.target.value, 10) || 0);
  store.set("radar.deck", deck);
  renderDeckTotal(parseDeck(deck.text).bad);
});
$("#deckText").value = deck.text;
