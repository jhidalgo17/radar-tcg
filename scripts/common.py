"""Shared helpers: product classification, language detection, parsers and grouping."""
import html
import json
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "docs" / "data"
CONFIG = json.loads((ROOT / "scripts" / "config.json").read_text(encoding="utf-8"))


def strip_accents(text):
    text = unicodedata.normalize("NFKD", text or "")
    return "".join(c for c in text if not unicodedata.combining(c)).lower()


# --- Classification -------------------------------------------------------

EXCLUDE = re.compile(
    r"peluche|plush|figura|funko|lego|mega construx|camiseta|taza|mochila|puzzle|"
    r"nintendo switch|videojuego|amiibo|llavero|gorra|calcetin|disfraz|"
    r"fundas?\b|sleeves|toploader|binder|carpeta|album|archivador|deck ?box|tapete|playmat|dados?\b",
)
TCG_HINT = re.compile(
    r"tcg|jcc|cartas|card|sobre|booster|caja de entrenador|elite trainer|etb|blister|"
    r"lata|tin\b|coleccion|collection|mazo|deck|display|bundle|premium|build ?& ?battle|"
    r"caja de refuerzo|pack",
)

TYPES = [
    ("etb", r"(caja )?(de )?entrenador (de )?elite|elite trainer box|\betb\b"),
    ("booster_box", r"booster box|caja de (36|30|24|20|18) sobres|\b(36|30|24|20|18) sobres|caja de sobres|caja de refuerzo|\bdisplay\b"),
    ("bundle", r"booster bundle|pack de 6 sobres|\b6 sobres\b|lote de sobres"),
    ("upc", r"ultra[ -]?premium|\bupc\b|super[ -]?premium"),
    ("blister", r"blister|checklane|3 ?pack|3 sobres"),
    ("tin", r"\blata\b|\btin\b|mini ?tin|minilata"),
    ("deck", r"mazo|\bdeck\b|battle deck|league battle|build ?& ?battle|caja de combate"),
    ("collection", r"coleccion|collection|caja\b|box\b|premium"),
    ("pack", r"\bsobre\b|booster pack|\bbooster\b"),
]
TYPE_LABELS = {
    "etb": "Caja de Entrenador Élite", "booster_box": "Caja de sobres", "bundle": "Booster Bundle",
    "upc": "Colección Ultra Premium", "blister": "Blíster", "tin": "Lata", "deck": "Mazo",
    "collection": "Colección / caja", "pack": "Sobre suelto", "other": "Otros",
}

LANGS = [
    ("ja", r"japones|japonesa|japanese|\bjp\b|\bjap\b|\bjpn\b|japon\b"),
    ("ko", r"coreano|korean|\bkr\b"),
    ("zh", r"chino|chinese|\bcn\b|s-chinese|t-chinese"),
    ("en", r"ingles|english|\beng\b|[(\[]\s*en\s*[)\]]|\ben\s*$"),
    ("fr", r"frances|french|francais|[(\[]\s*fr\s*[)\]]"),
    ("it", r"italiano|italian|[(\[]\s*it\s*[)\]]"),
    ("de", r"aleman|german|deutsch|\bde\b(?= ?\))"),
    ("pt", r"portugues|portuguese|\bpt\b"),
    ("es", r"espanol|castellano|spanish|[(\[]\s*es\s*[)\]]|\bes\s*$|\besp\b"),
]


def is_pokemon_tcg(title):
    t = strip_accents(title)
    if "pokemon" not in t and "pokémon" not in (title or "").lower():
        return False
    if EXCLUDE.search(t):
        return False
    return bool(TCG_HINT.search(t))


def product_type(title):
    t = strip_accents(title)
    for key, pattern in TYPES:
        if re.search(pattern, t):
            return key
    return "other"


def language(title, default="?"):
    t = strip_accents(title)
    for key, pattern in LANGS:
        if re.search(pattern, t):
            return key
    return default


# --- Normalisation and grouping -------------------------------------------

STOP = set(
    "pokemon tcg jcc juego de cartas coleccionables cartas card cards game trading the la el los las del y en con "
    "caja entrenador elite trainer box etb sobre sobres booster pack bundle blister lata tin mazo deck coleccion "
    "collection premium ultra super display version edicion idioma espanol castellano spanish ingles english "
    "japones japonesa japanese jp jap en es eng esp ita fr de pt nuevo sellado precintado oferta preventa reserva "
    "pre order preorder unidad unidades x1 1 2 3 a para of new sealed".split()
)


def tokens(title, hint=""):
    t = strip_accents(html.unescape(f"{title} {hint}"))
    t = re.sub(r"[^a-z0-9]+", " ", t)
    return {w for w in t.split() if w not in STOP and len(w) > 1}


def similarity(a, b):
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def group_offers(offers, threshold=None, overrides=None):
    """Cluster offers from different stores that are the same product.

    Offers only join a group with the same type and language. Within that, they join the
    group whose token set is most similar (Jaccard) above the threshold.
    `overrides` maps an offer URL to a fixed group key (manual corrections).
    """
    threshold = CONFIG["group_threshold"] if threshold is None else threshold
    overrides = overrides or {}
    groups = []
    for offer in sorted(offers, key=lambda o: o["title"]):
        forced = overrides.get(offer["url"])
        tok = tokens(offer["title"], offer.get("hint", ""))
        best, best_score = None, 0.0
        for g in groups:
            if forced:
                if g["key"] == forced:
                    best = g
                    break
                continue
            if g["type"] != offer["type"] or g["lang"] != offer["lang"] or g.get("forced"):
                continue
            score = similarity(tok, g["tokens"])
            if score > best_score:
                best, best_score = g, score
        if best is not None and (forced or best_score >= threshold):
            best["offers"].append(offer)
            best["tokens"] |= tok if not forced else set()
            continue
        key = forced or slug(f"{offer['type']}-{offer['lang']}-{'-'.join(sorted(tok))[:60]}")
        groups.append({"key": key, "type": offer["type"], "lang": offer["lang"], "tokens": set(tok),
                       "offers": [offer], "forced": bool(forced)})
    out = []
    for g in groups:
        offs = sorted(g["offers"], key=lambda o: (not o["available"], o["price"]))
        name = min((o["title"] for o in offs), key=len)
        in_stock = [o for o in offs if o["available"]]
        out.append({
            "key": g["key"], "name": name, "type": g["type"], "lang": g["lang"],
            "best": in_stock[0]["price"] if in_stock else None,
            "stores": len({o["store"] for o in offs}),
            "offers": offs,
        })
    return sorted(out, key=lambda g: (g["best"] is None, -g["stores"], g["name"]))


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", strip_accents(text)).strip("-")[:90]


# --- Parsers ----------------------------------------------------------------

def parse_price(value):
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return round(float(value), 2)
    s = str(value).strip().replace("\xa0", " ").replace("€", "").replace("EUR", "").strip()
    m = re.search(r"\d[\d.,]*", s)
    if not m:
        return None
    s = m.group(0)
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return round(float(s), 2)
    except ValueError:
        return None


LANG_WORDS = {"english": "Inglés", "ingles": "Inglés", "spanish": "Español", "espanol": "Español",
              "castellano": "Español", "japanese": "Japonés", "japones": "Japonés", "korean": "Coreano",
              "coreano": "Coreano", "chinese": "Chino", "chino": "Chino", "french": "Francés", "frances": "Francés",
              "italian": "Italiano", "italiano": "Italiano", "german": "Alemán", "aleman": "Alemán",
              "portuguese": "Portugués", "portugues": "Portugués"}


def variant_language(variant, option_names):
    """Language word of a Shopify variant if one of its options is a language, else None."""
    for i, name in enumerate(option_names, start=1):
        value = strip_accents(variant.get(f"option{i}") or "")
        if "lang" in strip_accents(name) or "idioma" in strip_accents(name) or value in LANG_WORDS:
            for word, label in LANG_WORDS.items():
                if word in value:
                    return label
    return None


def parse_shopify(payload, base_url):
    """Parse a Shopify /products.json page. Language variants become separate offers."""
    out = []
    for p in payload.get("products", []):
        variants = p.get("variants") or []
        if not variants:
            continue
        names = [o.get("name", "") if isinstance(o, dict) else str(o) for o in (p.get("options") or [])]
        by_lang = {}
        for v in variants:
            price = parse_price(v.get("price"))
            if price is None:
                continue
            by_lang.setdefault(variant_language(v, names), []).append((price, v))
        img = (p.get("images") or [{}])[0].get("src") if p.get("images") else None
        tags = p.get("tags") or []
        tags = tags if isinstance(tags, list) else str(tags).split(",")
        sets = [t.split(":", 1)[1].strip() for t in tags if str(t).lower().startswith("set:")]
        hint = " ".join([p.get("product_type") or ""] + [f"set{s}" for s in sets])
        for lang, items in by_lang.items():
            avail = [x for x in items if x[1].get("available")]
            price, v = min(avail or items, key=lambda x: x[0])
            title = p.get("title", "") + (f" ({lang})" if lang else "")
            url = f"{base_url.rstrip('/')}/products/{p.get('handle')}"
            if lang and len(by_lang) > 1:
                url += f"?variant={v.get('id')}"
            out.append({"title": title, "price": price, "available": bool(avail), "url": url,
                        "image": img, "hint": hint})
    return out


def parse_woocommerce(payload):
    """Parse the WooCommerce Store API (/wp-json/wc/store/v1/products)."""
    out = []
    for p in payload:
        prices = p.get("prices") or {}
        minor = int(prices.get("currency_minor_unit", 2))
        raw = prices.get("price")
        if raw in (None, ""):
            continue
        price = round(int(raw) / (10 ** minor), 2)
        img = (p.get("images") or [{}])[0].get("src") if p.get("images") else None
        out.append({"title": html.unescape(p.get("name", "")), "price": price,
                    "available": bool(p.get("is_in_stock")), "url": p.get("permalink"), "image": img})
    return out


JSONLD_RE = re.compile(r"<script[^>]+application/ld\+json[^>]*>(.*?)</script>", re.S | re.I)


def _walk(node):
    if isinstance(node, list):
        for x in node:
            yield from _walk(x)
    elif isinstance(node, dict):
        yield node
        for key in ("@graph", "itemListElement", "item", "mainEntity"):
            if key in node:
                yield from _walk(node[key])


def parse_jsonld(page_html, page_url):
    """Extract schema.org Product offers from JSON-LD blocks (works on many shop platforms)."""
    out = []
    for block in JSONLD_RE.findall(page_html or ""):
        try:
            data = json.loads(html.unescape(block.strip()))
        except ValueError:
            continue
        for node in _walk(data):
            types = node.get("@type")
            types = types if isinstance(types, list) else [types]
            if "Product" not in types:
                continue
            offers = node.get("offers") or {}
            offers = offers if isinstance(offers, list) else [offers]
            best = None
            for o in offers:
                price = parse_price(o.get("price") or o.get("lowPrice"))
                if price is None:
                    continue
                avail = str(o.get("availability", "")).lower()
                item = {"price": price, "available": "instock" in avail or "preorder" in avail or not avail}
                if best is None or price < best["price"]:
                    best = item
            if not best:
                continue
            img = node.get("image")
            if isinstance(img, list):
                img = img[0] if img else None
            if isinstance(img, dict):
                img = img.get("url")
            url = node.get("url") or (offers[0].get("url") if offers else None) or page_url
            out.append({"title": html.unescape(node.get("name", "")), "url": url, "image": img, **best})
    return out


def load_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def save_json(path, data):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
