"""Shared helpers: product classification, language detection, parsers and grouping."""
import html
import json
import re
import unicodedata
from itertools import chain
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
    r"protector|acrilic|metacrilato|acrylic|cartas deportivas|sport cards|"
    r"fundas?\b|sleeves|toploader|binder|carpeta|album|archivador|deck ?box|tapete|playmat|dados?\b",
)
# A magazine may include a real booster. Empty packaging can also name a full set.
NON_SEALED = re.compile(
    r"\b(?:revistas?|magazines?|fasciculos?|zeitschrift(?:en)?|riviste|rivista|"
    r"empty|vaci[oa]s?)\b|\bsobres? de cromos\b"
)
TCG_HINT = re.compile(
    r"tcg|jcc|cartas|card|sobre|booster|caja de entrenador|elite trainer|etb|blister|"
    r"\b(?:mini[ -]?)?(?:latas?|tins?)\b|coleccion|collection|mazo|deck|display|bundle|premium|build ?& ?battle|"
    r"elite trainer box|build (?:&|and) battle|estadio combina y combate|coffret dresseur|"
    r"caja de refuerzo|pack|baraja|\b(?:spc|upc)\b",
)

TYPES = [
    ("etb", r"(caja )?(de )?entrenador (de )?elite|elite trainer box|\betb\b"),
    # Explicit outer packaging takes priority over counts and generic "display".
    ("upc", r"ultra[ -]?premium|\b(?:upc|spc)\b|super[ -]?premium"),
    ("tin", r"\b(?:mini[ -]?)?(?:latas?|tins?)\b"),
    ("deck", r"\b(?:mazos?|decks?|barajas?)\b|build ?& ?battle|caja de combate"),
    ("blister", r"blister|checklane|\btri[ -]?pack\b"),
    ("bundle", r"\bbooster[ -]?bundles?\b"),
    ("booster_box", r"\bbooster[ -]?box(?:es)?\b|caja de (?:36|30|24|20|18) sobres|caja de sobres|caja de refuerzo"),
    ("collection", r"\b(?:coleccion|collection|collector chest|estuche)\b"),
    ("collection", r"\bcard display\b"),
    ("booster_box", r"\b(?:36|30|24|20|18) sobres\b|\bdisplay\b"),
    ("bundle", r"\b6 sobres\b|lote de sobres"),
    ("blister", r"\b3[ -]?packs?\b|\b3 sobres\b"),
    ("collection", r"caja\b|box\b|premium"),
    ("other", r"\bmystery\b|\bmisterio(?:s[oa]s?)?\b|\bsorpresa\b|\bpromo(?:cional)?s?\b"),
    ("bundle", r"\b(?:[2-9]|\d{2})[ -]?(?:sobres?|(?:booster[ -]?)?packs?|boosters?)\b|"
               r"\b(?:x(?:[2-9]|\d{2})|(?:[2-9]|\d{2})x)\s*(?:sobre|booster)|\b(?:sobre|booster pack)s?\s+x(?:[2-9]|\d{2})\b"),
    ("pack", r"\bsobre\b|\bbooster[ -]?pack\b|\bbooster\b"),
]
TYPE_LABELS = {
    "etb": "Caja de Entrenador Élite", "booster_box": "Caja de sobres", "bundle": "Booster Bundle",
    "upc": "Colección Ultra Premium", "blister": "Blíster", "tin": "Lata", "deck": "Mazo",
    "collection": "Colección / caja", "pack": "Sobre suelto", "other": "Otros",
}

LANGS = [
    ("lat", r"latino|latam|latinoamerica|\blat\b|[(\[]\s*lat\s*[)\]]|mexic"),  # Latin American Spanish: another print run
    ("ja", r"japones|japonesa|japanese|japonais|japanisch|\bjapans\b|giapponese|\bjp\b|\bjap\b|\bjpn\b|japon\b"),
    ("ko", r"coreana?|coreano|korean|coreen|koreanisch|\bkr\b|\bkor\b"),
    ("zh", r"chino|chinese|chinois|chinesisch|\bcinese\b|\bcn\b|\bchn\b|s-chinese|t-chinese|[(\[]\s*ch\s*[)\]]"),
    ("en", r"ingles|inglese|english|englisch|\bengels\b|\beng\b|[(\[]\s*en\s*[)\]]|\ben\s*$"),
    ("fr", r"frances|french|francais|[(\[]\s*fr\s*[)\]]|-\s*fr\s*$"),
    ("it", r"italiano|italian|\bita\b|[(\[]\s*it\s*[)\]]|-\s*it\s*$"),
    ("de", r"aleman|german|deutsch|\bde\b(?= ?\))|-\s*de\s*$"),
    ("pt", r"portugues|portuguese|\bpt\b"),
    ("es", r"espanol|castellano|spanish|[(\[]\s*es\s*[)\]]|\bes\s*$|\besp\b"),
]


OTHER_GAMES = re.compile(
    r"\b(?:bushiroad|wei[ßs]s? schwarz|panini|fifa|adrenalyn|sanrio|blind box|topps|football|nba|nfl|match attax)\b|"
    r"yu-?gi-?oh|one piece|magic|mtg\b|lorcana|dragon ball|digimon|union arena|flesh (and|&) blood|"
    r"star wars unlimited|riftbound|weiss|vanguard|naruto|gundam|altered|sorcery|metazoo|grand archive|"
    r"final fantasy|\bopus\b|battle spirits|shadowverse|hololive|duel masters|universus|yu yu hakusho|\bop\d{2}-\d{3}\b"
)
SINGLES = re.compile(r"\b\d{1,3}/\d{2,3}\b|\bpsa ?\d|\bcgc\b|\bbgs\b|graded|gradead|slab|\bsar\b|\bsir\b|full art")


def is_pokemon_tcg(title, pokemon_only=False):
    """Sealed Pokémon TCG product? `pokemon_only` stores don't always write 'Pokémon' in titles."""
    t = strip_accents(title)
    if not pokemon_only and "pokemon" not in t:
        return False
    if partial_product(t) or NON_SEALED.search(t) or EXCLUDE.search(t) or OTHER_GAMES.search(t) or SINGLES.search(t):
        return False
    return bool(TCG_HINT.search(t))


DAY_2026 = re.compile(r"\b(?:dia (?:de )?pokemon|pokemon day) 2026\b")


def product_type(title, fallback="other"):
    t = strip_accents(title)
    if NON_SEALED.search(t):
        return "other"
    if DAY_2026.search(t) and ("collection" in t or "coleccion" in t):
        return "collection"
    if re.match(r"^(?:lote (?:de )?)?3 sobres (?:pokemon )?30[.º°o ]*aniversario (?:espanol|es)$", t):
        return "bundle"
    if re.match(r"^(?:pokemon )?sobres? emblistados?\b", t):
        return "blister"
    if re.search(r"\b(?:half booster(?: box)?|media caja de sobres)\b", t):
        return "booster_box"
    if re.search(r"\b(?:fun pack|sobre (?:de )?3 cartas)\b", t) and not re.search(r"\b(?:caja|display|box)\b", t):
        return "pack"
    if re.match(r"^sobres (?!de |x\d|\d|emblistados|1st partner)", t) and not re.search(
            r"\b(?:caja|box|pack|display|lote|bundle|blister|x\d+|[2-9] sobres|[0-9]+ unidades)\b", t):
        return "pack"
    if "sleeved booster" in t and "display" not in t and "box" not in t:
        return "blister"
    if re.search(r"\b30(?:th|[.º°o ]*aniversario)|celebra(?:tion|cion)\w* 30\b", t):
        if re.search(r"\b(?:coleccion ex|coleccion con poster)\b", t):
            return "collection"
        if re.search(r"\b(?:tech sticker|coleccion con pegatinas)\b", t):
            return "blister"
        if re.search(r"\bbundle\b", t) and not re.search(r"\b(?:display|case|box|caja)\b", t):
            return "bundle"
    for key, pattern in TYPES:
        if re.search(pattern, t):
            # A generic "booster" in the name can refer to an entire box.
            if key == "pack" and fallback not in {"other", "pack"}:
                return fallback
            return key
    return fallback


# Official Spanish product wording: a title with these and no other language mark is Spanish.
SPANISH_WORDING = re.compile(
    r"sobres? de mejora|juego de cartas coleccionables|baraja|caja de entrenador|megaevolucion|escarlata y purpura|"
    r"espada y escudo|coleccion (premium|especial|de)|blister de|lata de|estuche|mazo de combate"
)


# Product wording that only one language uses, for titles without a language mark
WORDING = [
    ("es", SPANISH_WORDING),
    ("de", re.compile(r"entwicklung|kollektion|karmesin|sammelkarten|top-trainer")),
    ("fr", re.compile(r"\bcoffret|dresseur|ecarlate|\bpokebox\b")),
    ("it", re.compile(r"\bbustin[ae]\b|collezione|scarlatto|megaevoluzione|allenatore")),
]
# Set codes that only Japanese releases use (SV3a, M1S, M5, S12a…)
JAPANESE_CODE = re.compile(r"\b(sv\d{1,2}[akmsvlbw]|s\d{1,2}[aw]|m1[ls]|m[2-6]a?)\b")
# Stores in these countries write in their own language what is in that language; unmarked English names are English
ENGLISH_BY_DEFAULT = {"NL", "DE", "GB", "PT", "BE", "AT", "DK", "SE", "FI", "PL", "IE", "US"}


def plain(text):
    return " " + re.sub(r"[^a-z0-9]+", " ", strip_accents(html.unescape(text or ""))).strip() + " "


def guess_language(title, url="", set_info=None, country=None):
    """Language of an offer: explicit mark (title, then URL), wording, set name, set code, store country."""
    lang = language(title)
    if lang != "?":
        return lang
    lang = language(re.sub(r"[-_]+", " ", url.split("?")[0].rstrip("/").rsplit("/", 1)[-1].removesuffix(".html")))
    if lang != "?":
        return lang
    t = strip_accents(title)
    for key, rx in WORDING:
        if rx.search(t):
            return key
    names = {k: plain((set_info or {}).get(k)) for k in ("es", "en")}
    text = plain(title)
    if names["es"].strip() and names["es"] != names["en"] and names["es"] in text:
        return "es"
    if JAPANESE_CODE.search(t):
        return "ja"
    if country in ENGLISH_BY_DEFAULT and ((names["en"].strip() and names["en"] in text) or "elite trainer" in t):
        return "en"
    return "?"


def language(title, default="?"):
    t = strip_accents(title)
    for key, pattern in LANGS:
        if re.search(pattern, t):
            return key
    if SPANISH_WORDING.search(t):
        return "es"
    return default


# --- Normalisation and grouping -------------------------------------------

STOP = set(
    "pokemon tcg jcc juego de cartas coleccionables cartas card cards game trading the la el los las del y en con "
    "caja entrenador elite trainer box etb sobre sobres booster pack bundle blister lata tin mazo deck coleccion "
    "collection premium ultra super display version edicion idioma espanol castellano spanish ingles english "
    "japones japonesa japanese jp jap en es eng esp ita fr de pt nuevo sellado precintado oferta preventa reserva "
    "pre order preorder unidad unidades x1 1 2 3 a para of new sealed aniversario celebracion celebraciones "
    "celebration 30th 30 especial boxes dia noche ed".split()
)

# Pokémon names (EN + ES): two premium collections of different Pokémon are never the same product
_POKE_FILE = Path(__file__).with_name("pokemon.json")
POKEMON = set(json.loads(_POKE_FILE.read_text(encoding="utf-8"))) if _POKE_FILE.exists() else set()
POKEMON -= {"mega", "elite", "box"}


def pokemon_in(title):
    text = " " + re.sub(r"[^a-z0-9]+", " ", strip_accents(html.unescape(title or ""))) + " "
    found = {n for n in POKEMON if f" {n} " in text}
    return frozenset(n for n in found if not any(n != m and f" {n} " in f" {m} " for m in found))


# Words that make two otherwise identical titles different products
VARIANTS = {
    "danado": r"\bdanad[oa]s?\b|\bdamaged\b|\bgolpe|\btara\b|\bdesprecintad",
    "mega": r"\bmega\b(?![ -]?evolu)",
    "ultra": r"\bultra|\bupc\b",
    "super": r"\bsuper[ -]?premium|\bspc\b",
    "mystery": r"\b(?:mystery|misterio|sorpresa)\b",
    "multipack": r"\b(?:pack|lote|set)\s+(?:de |of )?(?:[2-9]|\d{2})\s+(?:super|ultra|cajas|etb|latas|mini|colecciones|blisters|mazos)\b",
    "case": r"\b(?:case|caja master|carton sellado|(?:[2-9]|\d{2}) (?:cajas|boxes|etbs|bundles))\b",
    "center": r"\bpokemon cent(?:er|re)\b",
    "opened": r"\b(?:abiert[oa]s?|opened|unsealed|sin precinto)\b",
    "mini": r"\bmini[ -]?(?:latas?|tins?)\b",
    "display": r"\bdisplay\b.*\b(?:bundles?|tins?|latas?|blisters?)\b|\b(?:bundles?|tins?|latas?|blisters?)\b.*\bdisplay\b",
    "day": r"\b(?:dia|day)\b",
    "night": r"\b(?:noche|night)\b",
    "kids": r"\bkids\b|\bnino",
}


def variants(title):
    t = strip_accents(html.unescape(title or ""))
    return frozenset(k for k, rx in VARIANTS.items() if re.search(rx, t))


def tokens(title, hint=""):
    t = strip_accents(html.unescape(f"{title} {hint}"))
    t = re.sub(r"[^a-z0-9]+", " ", t)
    return {w for w in t.split() if w not in STOP and len(w) > 1}


def similarity(a, b):
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


SET_UNIQUE_TYPES = {"etb", "booster_box", "bundle", "pack"}


def pack_count(title):
    t = strip_accents(title)
    match = re.search(r"\b(?:pack|lote|set)\s+(?:de |of )?(\d{1,2})\s+(?:super|ultra|cajas|etb|latas|mini|colecciones|blisters|mazos)\b", t)
    if match:
        return int(match[1])
    match = re.search(r"\b(?:case (?:of )?|lote de |pack de |x)?(\d{1,2})\s*(?:cajas|boxes|etbs|bundles|blisters|unidades|uds)\b", t)
    if match:
        return int(match[1])
    match = re.search(r"\b(?:sobre|booster pack)s?\s+x(\d{1,2})\b", t)
    if match:
        return int(match[1])
    match = re.search(r"\bx?(\d{1,2})x?[ -]?(?:sobres?|(?:booster[ -]?)?packs?|boosters?|(?:mini[ -]?)?(?:tins?|latas?))\b", t)
    return int(match[1]) if match else None


def set_aliases():
    aliases = {}
    for entry in load_json(DATA / "sets.json", {}).get("sets", []):
        names = {plain(entry[k]) for k in ("es", "en") if entry.get(k)}
        aliases[entry["id"]] = sorted((n for n in names if len(n.strip()) >= 4
                                       and n.strip() not in GENERIC_SET_NAMES), key=len, reverse=True)
    return aliases


def gtin_fields(record):
    """Keep only validated GTINs. Store-specific SKU numbers are not global IDs."""
    for field in ("gtin14", "gtin13", "gtin12", "gtin8", "gtin", "barcode", "global_unique_id", "ean"):
        code = str(record.get(field) or "").strip()
        if not re.fullmatch(r"[0-9]{8}|[0-9]{12,14}", code) or len(set(code)) == 1:
            continue
        if sum(int(d) * (3 if i % 2 else 1) for i, d in enumerate(reversed(code))) % 10 == 0:
            return {"gtin": code.zfill(14)}
    return {}


def offer_too_ambiguous(o, title):
    # A plural title with no unit count can also be a set of tins. Never infer a lot size from price.
    return o["price"] >= 45 and bool(re.search(r"\b(?:mini ?)?(?:latas|tins)\b", title))


DESIGN_TYPES = {"upc", "deck", "collection", "etb", "tin", "blister"}


def outer_quantity(title):
    """An explicit lot of products is different from the booster count inside."""
    match = re.search(r"\b(?:x ?([2-9])|([2-9])x|(?:pack|lote) de ([2-9])|"
                      r"([2-9]) (?:mazos|decks|upcs|uds|unidades))\b(?! (?:sobres?|boosters?|packs?|cartas?|cards?))",
                      plain(title))
    return int(next(filter(None, match.groups()))) if match else None


# Verified contents for listings whose title omits both count and design.
BLISTER_CONTENTS = {
    "miceliongames.com/juegos/juegos-tcg/pokemon/blister-seel-dominio-delta-esp-pokemon-tcg": (3, "seel"),
    "kamehousecards.com/products/blister-30th": (2, "eevee"),
    "kamehousecards.com/products/blister-caos-creciente-y-chaos-rising": (3, "charmeleon"),
    "1001tcg.com/products/blister-caos-creciente-es": (3, "charmeleon"),
    "darizard9.com/products/blister-oscuridad-absoluta": (1, ""),
    "darizard9.com/products/blister-caos-creciente": (1, ""),
}


def blister_family(o, poke, t):
    sid = o["set"]
    if re.search(r"\b(?:display|expositor|case|lote|duo|doble|ambos|both|pair|premium|dual|"
                 r"checklane|jumbo|poster|[2-9] blisters?|pack de [2-9] blisters?)\b", t) or ("+" in o["title"] and len(poke) > 1):
        return None
    path = re.sub(r"^https?://(?:www\.)?", "", o["url"].split("?")[0]).rstrip("/")
    count, model = BLISTER_CONTENTS.get(path, (None, ""))
    qty = re.search(r"\b([123]) ?(?:sobres?|(?:booster )?packs?|boosters?)\b"
                    r"|\bblister (?:de )?([123])\b", t)
    if qty:
        count = int(qty[1] or qty[2])
    elif re.search(r"\b(?:tri ?pack|triple)\b", t):
        count = 3
    elif re.search(r"\b(?:individual|sleeved booster|sobres? emblistados?|sobre suelto|blister sobre|sobre blister)\b", t):
        count = 1
    elif pack_count(t) and pack_count(t) > 3:
        return None
    if sid == "30th":
        if poke <= {"exeggutor", "lucario"} and (poke or re.search(r"\b(?:stickers?|pegatinas)\b", t)):
            if count not in (None, 3):
                return None
            return ("sticker", next(iter(poke)) if len(poke) == 1 else "unknown")
        if poke <= {"eevee"} and (count == 2 or (not count and (poke or " moneda " in t))):
            return ("two-pack", "eevee")
        return None
    if re.search(r"\b(?:tech sticker|pegatinas especiales|coin|moneda|pin|carpeta|mini portfolio)\b", t):
        return None
    if sid == "me04":
        if " chamaleon " in t or " charmeleon " in plain(path) or " charmeleon " in plain(o.get("image")):
            model = "charmeleon"
        if model == "charmeleon" or poke == {"charmeleon"}:
            count = count or 3
        if count == 3 and poke <= {"charmeleon"}:
            return ("standard", 3, frozenset({"charmeleon"}))
    if sid == "me02" and poke in ({"sneasel"}, {"weavile"}) and count is None:
        count = 3
    if sid == "me02" and count == 3 and not poke and path.startswith("tierkards.com/") and " sneasel " in plain(path):
        poke = frozenset({"sneasel"})
    if count in (1, 3) and len(poke) <= 1:
        return ("standard", count, poke)
    return None


def product_family(o, poke):
    """Match recurring product lines by set, treating outer quantity separately from contents."""
    t = plain(o["title"])
    kind, sid = o["type"], o.get("set")
    if kind == "collection" and " first partner " in t:
        series = re.search(r"\b(?:series?|volumen|vol|wave) (\d+)\b", t)
        return ("partner", series[1] if series else "?", poke)
    if not sid:
        return None
    if kind == "pack" and re.search(r"\b(?:fun pack|sobre (?:de )?3 cartas)\b", t):
        return ("fun-pack", poke)
    if kind == "bundle" and pack_count(t) not in (None, 6) and " bundle " not in t:
        return ("loose", pack_count(t), poke)
    if kind == "blister":
        return blister_family(o, poke, t)
    if kind == "collection" and DAY_2026.search(t):
        return ("pokemon-day", 2026)
    if kind == "tin" and (MINI_TIN.search(t)
                          or (sid == "30th" and not poke and " latas " in t and " ex " not in t)):
        qty = re.search(r"\b(?:x ?)?(\d{1,2}) ?x? ?(?:mini ?)?(?:latas?|tins?)\b"
                        r"|\b(?:pack|lote|set|caja|display|case) (?:de |of )?(\d{1,2})\b"
                        r"|\b(?:latas?|tins?) x ?(\d{1,2})\b", t)
        n = int(next(filter(None, qty.groups()))) if qty else None
        pack = re.search(r"\b(\d{1,2}) pack mini ?(?:tin|lata)s?\b|\b(\d{1,2})x\b", t)
        if pack:
            n = int(pack[1] or pack[2])
        if n == 30 and sid == "30th":
            n = None
        if not n and re.search(r"\b(?:display|case|expositor|caja|completo|completa|full set)\b", t):
            size = re.search(r"\b(?:display|expositor|case)(?: precintado)? (?:de |of |x )?(\d{1,2})\b", t)
            n = int(size[1]) if size else "display"
        design = re.search(r"\b(?:modelo|design|diseno|artwork) ([a-z0-9])\b", t)
        color = re.search(r"\b(morado|verde|purple|green|azul|blue|red|rojo)\b", t)
        detail = design[1] if design else color[1] if color else ""
        if not n and sid == "30th" and offer_too_ambiguous(o, t):
            n = "unknown"
        return ("mini", n or 1, poke, detail)
    if sid != "30th":
        return None
    if kind in {"upc", "deck"}:
        # The old deck codenames do not identify UPCs or other expansions.
        aliases = {"espeon": "espeon", "umbreon": "umbreon"}
        if kind == "deck":
            aliases.update(victini="espeon", zeraora="umbreon")
        elif not re.search(r"\b(?:ultra ?premium|upc)\b", t):
            return None
        else:
            aliases.update(dia="espeon", day="espeon", noche="umbreon", night="umbreon")
        models = {aliases[w] for w in t.split() if w in aliases}
        if poke - aliases.keys() or outer_quantity(t) or re.search(
                r"\b(?:lote|duo|pair|ambos|both|doble|[2-9] cajas|aleatorio|random|surtido)\b", t):
            return None
        if len(models) == 1:
            return (kind, next(iter(models)))
        if not models and kind == "upc":
            return ("upc", "unknown")
        if not models and kind == "deck" and re.search(r"\b(?:battle decks?|mazo de combate|baraja combate)\b", t):
            return ("deck", "unknown")
    if kind == "collection":
        if re.search(r"\bposter(?:es|s)?\b", t) and poke <= {"articuno", "moltres", "zapdos"}:
            return ("poster",)
        if " ex " in t and poke <= {"sylveon", "greninja"}:
            if len(poke) == 1:
                return ("ex", next(iter(poke)))
            if re.search(r"\b(?:pack|lote|ambas|pair|duo|2 cajas|dos cajas|both)\b|\+", o["title"], re.I):
                return ("ex", "pair")
            return ("ex", "assorted")
        if " figure " in t or (" ex box " in t and poke in ({"mew"}, {"mewtwo"})):
            return ("figure", poke)
    return None


def section_identity(offer, aliases=None):
    """Compare equivalent title spellings independently of a store's category tags."""
    title = plain(offer["title"])
    kind, sid = offer["type"], offer.get("set")
    if kind == "upc" and sid == "sv08.5" and re.search(r"\b(?:super ?premium|spc)\b", title):
        # This set has one Super Premium Collection, sometimes marketed with Eevee's name.
        if pokemon_in(title) <= {"eevee"}:
            return ("spc", sid)
    for alias in (aliases or {}).get(sid, ()):
        title = title.replace(alias, " ")
    words = title.split()
    # Do not discard numbers, X/Y, or day/night, which distinguish actual SKUs.
    ignored = (STOP - {"1", "2", "3", "30", "dia", "noche"}) | {
        "superpremium", "ultrapremium", "upc", "spc", "espanola", "espana",
        "castellana", "idiomas", "juegos", "sobres", "packs", "boosters",
    }
    signature = tuple(sorted(set(words) - ignored))
    return (kind, sid, signature) if signature else None


def clean_listing_title(title):
    """Remove store markup and membership banners, never extract a price from a title."""
    if "<" in title or "&lt;" in title:
        title = re.sub(r"<[^>]+>", " ", html.unescape(title))
        title = " ".join(title.split())
    title = re.sub(r"^precio pro\s*:\s*[\d.,]+\s*€\s*", "", title, flags=re.I)
    return re.sub(r"^pro sin l[ií]mites\s*[-–—|:]+\s*", "", title, flags=re.I)


def group_offers(offers, threshold=None, overrides=None, profiles=False):
    """Cluster offers from different stores that are the same product.

    Offers only join a group with the same type and language. Within that, they join the
    group whose token set is most similar (Jaccard) above the threshold.
    `overrides` maps an offer URL to a fixed group key (manual corrections).
    """
    threshold = CONFIG["group_threshold"] if threshold is None else threshold
    overrides = overrides or {}
    groups = []
    # A store may be present in both a direct feed and an affiliate feed.
    aliases = set_aliases()
    unique = {}
    for o in offers:
        # Historical snapshots contain only the parent title, not the accessory option.
        if o["url"].split("#")[0] == "https://www.pokemillon.com/products/super-prismatic?variant=55145905389891":
            continue
        if (o.get("price") or 0) <= 0:
            continue
        title = clean_listing_title(o["title"])
        # Madrid Norte describes one blister containing three packs in this listing.
        if o["url"].split("?")[0].rstrip("/") == "https://madridnortetcg.com/products/pack-3-blister-oscuridad-absoluta-espanol-pokemon-tcg":
            title = re.sub(r"\bpack 3 bl[ií]ster\b", "Blíster 3 sobres", title, flags=re.I)
        if title and title != o["title"]:
            o = dict(o, title=title)
        old = unique.get(o["url"])
        if old is None or (old.get("viejo") and not o.get("viejo")):
            unique[o["url"]] = o
    exact = {}
    for offer in sorted(unique.values(), key=lambda o: o["title"]):
        forced = overrides.get(offer["url"])
        tok = tokens(offer["title"], offer.get("hint", ""))
        poke, var = pokemon_in(offer["title"]), variants(offer["title"])
        count = pack_count(offer["title"])
        if offer["type"] == "booster_box" and offer["lang"] in ("es", "en"):
            # "1 booster box" describes a unit of sale, not a one-pack display.
            if count == 1:
                size = re.search(r"\b(18|24|30|36) (?:sobres|(?:booster )?packs)\b", plain(offer["title"]))
                count = int(size[1]) if size else None
            if re.search(r"\b(?:half booster|media caja de sobres)\b", plain(offer["title"])):
                count = 18
            # Never let a generic box title bridge half and full displays.
            if count == 18 and offer.get("set") and (offer["set"].startswith("me") or offer["set"] in ("sv08", "sv10")):
                var = var | {"half"}
        if offer["type"] in DESIGN_TYPES and not MINI_TIN.search(plain(offer["title"])):
            size = outer_quantity(offer["title"])
            if size:
                count = size
                var = var | {"multipack"}
        family = product_family(offer, poke)
        if family and family[0] in {"standard", "sticker", "two-pack"}:
            if family[0] == "standard":
                count = family[1]
            else:
                count = 3 if family[0] == "sticker" else 2
            if re.search(r"\bmega evolution\b", plain(offer["title"])):
                var = var - {"mega"}
        if family and family[0] == "pokemon-day":
            var = var - {"day"}
        if family and family[0] in {"upc", "deck"}:
            var = var - {"day", "night", "ultra"}
        if family and family[0] == "mini":
            count = family[1]
            var = var - {"mini", "display", "case", "multipack"}
        if family and family[0] == "poster":
            poke = frozenset()
        gtin = offer.get("gtin")
        identity = section_identity(offer, aliases)
        if identity and identity[0] == "spc":
            poke = frozenset({"eevee"})
        name = " ".join(strip_accents(offer["title"]).split())
        best, best_score = None, 0.0
        name_key = (offer["type"], offer["lang"], offer.get("set"), name)
        previous_match = exact.get(name_key)
        candidates = ([previous_match] if previous_match and not forced else [])
        for g in chain(candidates, groups):
            if forced:
                if g["key"] == forced:
                    best = g
                    break
                continue
            if g["type"] != offer["type"] or g["lang"] != offer["lang"] or g.get("forced"):
                continue
            if g.get("set") and offer.get("set") and g["set"] != offer["set"]:
                continue
            if g["family"] != family:
                continue
            if gtin and g["gtin"] and gtin != g["gtin"]:
                continue
            if count and g["count"] and count != g["count"]:
                continue
            if g["var"] != var and not (offer["type"] in SET_UNIQUE_TYPES and g["var"] - {"mega", "ultra", "super"} == var - {"mega", "ultra", "super"}):
                continue  # damaged, Latin American, Mega, Ultra vs Super Premium…
            if offer["type"] == "etb" and poke and g["poke"] and poke != g["poke"]:
                continue  # Koraidon and Miraidon, even if a generic ETB was listed first
            if family or (gtin and gtin == g["gtin"] and g["poke"] == poke):
                if family and family[0] != "partner" and g["set"] != offer.get("set"):
                    continue
                reference = next((o["price"] for o in g["offers"] if o["available"]), None)
                historical_lot = (family and family[0] == "mini" and isinstance(count, int)
                                  and count > 1 and (not offer["available"] or reference is None))
                reference = reference or g["offers"][0]["price"]
                if historical_lot or reference / 2.2 <= offer["price"] <= reference * 2.2:
                    best, best_score = g, 1.0
                    break
                if family:
                    continue
            if offer["type"] not in SET_UNIQUE_TYPES and g["poke"] != poke:
                continue  # Espeon and Umbreon collections are different products
            if identity and identity in g["identities"] and g["set"] == offer.get("set"):
                reference = next((o["price"] for o in g["offers"] if o["available"]), g["offers"][0]["price"])
                # A sold-out historical quote cannot lower the current best price.
                historical_spc = identity[0] == "spc" and (
                    not offer["available"] or not any(o["available"] for o in g["offers"]))
                if historical_spc or reference / 2.2 <= offer["price"] <= reference * 2.2:
                    best, best_score = g, 1.0
                    break
            # Identical titles can have widely different prices, especially when sold out.
            if name in g["names"] and g["set"] == offer.get("set"):
                best, best_score = g, 1.0
                break
            if offer["type"] not in SET_UNIQUE_TYPES and any(
                    o["store"] == offer["store"] and o["title"] != offer["title"] for o in g["offers"]):
                continue  # one store listing two titles: they are variants, not the same product
            prices = sorted(o["price"] for o in g["offers"])
            mid = prices[len(prices) // 2]
            if mid and not (mid / 2.2 <= offer["price"] <= mid * 2.2):
                continue  # same words but a very different price: a pack of 10 is not one tin
            score = similarity(tok, g["tokens"])
            if offer["type"] in SET_UNIQUE_TYPES and g.get("set") and g["set"] == offer.get("set"):
                score = max(score, 0.99)  # one ETB / booster box / bundle / pack per set and language
            elif poke and g["poke"] == poke:
                if g.get("set") and g["set"] == offer.get("set"):
                    score = max(score, 0.9)  # same set, same Pokémon, same variant: same collection
                elif offer["type"] == "upc":
                    score = max(score, 0.6)  # one Ultra Premium Collection per Pokémon and variant
            if score > best_score:
                best, best_score = g, score
        if best is not None and (forced or best_score >= threshold):
            best["offers"].append(offer)
            best["gtin"] = best["gtin"] or gtin
            if not forced:
                exact[name_key] = best
            best["names"].add(name)
            best["identities"].add(identity)
            best["set"] = best["set"] or offer.get("set")
            best["count"] = best["count"] or count
            if offer["type"] == "etb" and not best["poke"]:
                best["poke"] = poke
            best["tokens"] |= tok if not forced else set()
            continue
        key = forced or slug(f"{offer['type']}-{offer['lang']}-{'-'.join(sorted(tok))[:60]}")
        groups.append({"key": key, "type": offer["type"], "lang": offer["lang"], "tokens": set(tok),
                       "offers": [offer], "forced": bool(forced), "set": offer.get("set"),
                       "family": family, "gtin": gtin, "poke": poke, "var": var, "count": count, "names": {name}, "identities": {identity}})
        if not forced:
            exact[name_key] = groups[-1]
    out = []
    for g in groups:
        offs = sorted(g["offers"], key=lambda o: (not o["available"], bool(o.get("viejo")), o["price"]))
        name = min((o["title"] for o in offs), key=len)
        if ("spc", "sv08.5") in g["identities"] and g["lang"] == "es":
            if not g["var"] - {"super"}:
                name = "Evoluciones Prismáticas · Colección Superprémium (1 caja)"
            elif (g["var"] <= {"super", "multipack", "case"} and g["count"]
                  and ("multipack" in g["var"] or re.search(r"\d+ (?:cajas|boxes)\b", plain(name)))):
                name = f"Lote de {g['count']} cajas · Evoluciones Prismáticas Superprémium"
        family = g["family"]
        if family == ("loose", 3, frozenset()) and g["lang"] == "es" and g["set"] == "30th" and not g["var"]:
            name = "30.º Aniversario · Lote de 3 sobres"
        if family and family[0] == "standard" and g["lang"] == "es" and not g["var"]:
            expansion = {"me04": "Caos Creciente", "me02": "Fuegos Fantasmales",
                         "me05": "Oscuridad Absoluta", "me06": "Dominio Delta"}.get(g["set"])
            if expansion:
                units = "1 sobre" if family[1] == 1 else "3 sobres"
                promo = next(iter(family[2])).capitalize() if family[2] else "promo por confirmar"
                name = f"{expansion} · Blíster de {units}"
                if family[1] > 1 or family[2]:
                    name += f" · {promo}"
        if g["lang"] == "es" and g["type"] == "booster_box" and g["count"] in (18, 36) and not g["var"] - {"half"}:
            if g["set"] in ("me02", "me04", "me05", "me06", "sv08", "sv10"):
                expansion = {"me02": "Fuegos Fantasmales", "me04": "Caos Creciente", "me05": "Oscuridad Absoluta",
                             "me06": "Dominio Delta", "sv08": "Chispas Fulgurantes", "sv10": "Rivales Predestinados"}[g["set"]]
                name = f"{expansion} · Caja de {g['count']} sobres"
        if family and g["set"] == "30th" and g["lang"] == "es" and not g["var"]:
            label = {("pokemon-day", 2026): "Colección Día de Pokémon 2026",
                     ("two-pack", "eevee"): "Blíster de 2 sobres · Eevee y moneda",
                     ("sticker", "unknown"): "Tech Sticker · 3 sobres · promo por confirmar",
                     ("sticker", "lucario"): "Tech Sticker · 3 sobres · Lucario",
                     ("sticker", "exeggutor"): "Tech Sticker · 3 sobres · Exeggutor de Alola",
                     ("upc", "unknown"): "Colección Ultraprémium · modelo por confirmar",
                     ("upc", "espeon"): "Colección Ultraprémium Día (Espeon ex)",
                     ("upc", "umbreon"): "Colección Ultraprémium Noche (Umbreon ex)",
                     ("deck", "espeon"): "Mazo de combate Espeon ex (Victini)",
                     ("deck", "umbreon"): "Mazo de combate Umbreon ex (Zeraora)",
                     ("deck", "unknown"): "Mazo de combate · modelo por confirmar",
                     ("poster",): "Colección con póster", ("ex", "assorted"): "Caja ex · modelo por confirmar",
                     ("ex", "sylveon"): "Caja Sylveon ex", ("ex", "greninja"): "Caja Greninja ex",
                     ("mini", 1, frozenset(), ""): "Minilata · 1 unidad (diseño según tienda)"}.get(family)
            if family[0] == "mini" and not family[2] and not family[3]:
                if isinstance(family[1], int) and family[1] > 1:
                    label = f"Lote de {family[1]} minilatas"
                elif family[1] == "display":
                    label = "Expositor de minilatas · cantidad por confirmar"
                elif family[1] == "unknown":
                    label = None
            if label:
                name = f"30.º Aniversario · {label}"
        in_stock = [o for o in offs if o["available"]]
        set_id = next((o.get("set") for o in offs if o.get("set")), None)
        out.append({
            "key": g["key"], "name": name, "type": g["type"], "lang": g["lang"], "set": set_id,
            "best": in_stock[0]["price"] if in_stock else None,
            "stores": len({o["store"] for o in offs}),
            "offers": offs,
        })
        if profiles:
            out[-1]["_profile"] = {
                "count": g["count"], "flags": sorted(g["var"]), "pokemon": sorted(g["poke"]),
                "family": [sorted(x) if isinstance(x, (set, frozenset)) else x for x in g["family"]] if g["family"] else None,
                "gtin": g["gtin"], "forced": g["forced"],
            }
    return sorted(out, key=lambda g: (g["best"] is None, -g["stores"], g["name"]))


def stable_keys(groups, previous, forced=()):
    """Keep each product's key across runs, so its history and alerts survive.

    A group takes the key that most of its offers had last time (biggest claim first). Keys are unique:
    a second group with the same computed key gets a suffix. `forced` keys (manual grouping) never change.
    """
    before = {o["url"]: g["key"] for g in previous for o in g["offers"]}
    claims = []
    for i, g in enumerate(groups):
        votes = {}
        for o in g["offers"]:
            key = before.get(o["url"])
            if key:
                votes[key] = votes.get(key, 0) + 1
        claims += [(-n, key != g["key"], key, i) for key, n in votes.items()]
    taken, done = set(), set()
    for i, g in enumerate(groups):
        if g["key"] in forced:
            taken.add(g["key"])
            done.add(i)
    for _, _, key, i in sorted(claims):
        if i not in done and key not in taken:
            groups[i]["key"] = key
            taken.add(key)
            done.add(i)
    for i, g in enumerate(groups):
        if i in done:
            continue
        key, n = g["key"], 2
        while key in taken:
            key, n = f"{g['key']}-{n}", n + 1
        g["key"] = key
        taken.add(key)
    return groups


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


LANG_WORDS = {"latino": "Español latino (LAT)", "latam": "Español latino (LAT)", "english": "Inglés", "ingles": "Inglés", "spanish": "Español", "espanol": "Español",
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


# Some shops list accessories under the language selector of the sealed product.
PART_ONLY = re.compile(
    r"\b(?:solo|solamente|only|uniquement)\s+(?:el |la |las |los |the )?"
    r"(?:tapetes?|play ?mats?|fundas?|sleeves?|promo|cartas?|caja|box|accesorios?|contenido|dados?|moneda)\b"
    r"|\b(?:play ?mats?|sleeves?|promo|cards?|box|accessories|dice|coin)\s+only\b"
    r"|\b(?:sin sobres|sin cartas|no packs|without (?:booster )?packs|empty box|caja vacia|"
    r"reserva parcial|pago parcial|deposit only|solo reserva)\b"
)


def partial_product(text):
    return bool(PART_ONLY.search(plain(text)))


BOX_OR_PACK = re.compile(
    r"\b(?:caja(?: de)?(?: \d+)? sobres?|booster box|display|booster packs?|sobre suelto|sobre)\b", re.I
)


def shopify_format(variant):
    """Only treat explicit packaging options as format selectors."""
    options = [variant.get(k) or "" for k in ("option1", "option2", "option3")]
    value = plain(" ".join(options) if any(options) else variant.get("title"))
    if re.search(r"\b(?:etb|elite trainer|caja (?:de )?entrenador)\b", value):
        return "etb"
    if re.search(r"\b(?:blisters?|tripack|checklane)\b", value):
        return "blister"
    if re.search(r"\b(?:bundle|6 sobres)\b", value):
        return "bundle"
    if re.search(r"\b(?:caja|display|booster box|box)\b", value):
        return "booster_box"
    if re.search(r"\b(?:sobre|booster pack|single pack)\b", value) or value.strip() == "pack":
        if not re.search(r"\b(?:[2-9]|\d{2})\s*(?:x|sobre|booster)", value):
            return "pack"
    return None


FORMAT_LABELS = {"etb": "ETB", "blister": "Blíster", "bundle": "Booster Bundle",
                 "pack": "Sobre", "booster_box": "Booster Box"}


def format_title(title, kind, option=""):
    if product_type(title) == kind and kind != "blister" and not (kind == "booster_box" and pack_count(option)):
        return title
    base = BOX_OR_PACK.sub(" ", title).strip(" –-|/")
    if kind == "booster_box":
        base = re.sub(r"^sobres +", "", base, flags=re.I)
    base = re.sub(r"\b(?:etb|elite trainer box|booster bundle|bl[ií]ster)\b", " ", base, flags=re.I)
    label = FORMAT_LABELS[kind]
    n = pack_count(option)
    if n and kind in ("blister", "booster_box"):
        label += f" {n} sobres"
    return f"{label} {base.strip()}"


MINI_TIN = re.compile(r"\bmini ?(?:latas?|tins?)\b")


def tin_option(v):
    """Keep the selected artwork and display size on shops sharing one parent URL."""
    options = [v.get(f"option{i}") or "" for i in range(1, 4)]
    if not any(options):
        options = [v.get("title") or ""]
    for option in options:
        value = plain(option)
        if re.search(r"\b(?:display|case|expositor|caja completa|set completo|full set|[2-9] pack|10 mini tins)\b", value):
            return option
        if re.search(r"\b(?:aleatori[oa]|random|surtid[oa]|unidad|single)\b", value):
            return "Unidad"
        if pokemon_in(option) or re.search(r"\b(?:modelo|design|diseno|artwork) [a-z0-9]\b", value):
            return option
    return ""


MODEL_CHOICE = re.compile(r"\b(\w+)(?: ex)?(?:\s*[/&]\s*|\s+(?:o|or|y|and)\s+)(\w+)(?: ex)?\b", re.I)


def design_title(title, model, choices):
    """Only remove both names if the shop actually offers both separately."""
    selected = set(plain(model).split())

    def drop_choice(match):
        words = {strip_accents(w) for w in match.groups()}
        if len(words) != 2 or not (words <= POKEMON or words <= {"dia", "day", "noche", "night"}):
            return match[0]
        if len(words & selected) != 1:
            return match[0]
        offered = {w for choice in choices if len(words & choice) == 1 for w in words & choice}
        if offered != words:
            return match[0]
        return "ex" if " ex " in plain(match[0]) and "ex" not in selected else ""

    return MODEL_CHOICE.sub(drop_choice, title).strip(" –-|")


def selected_design(v):
    """Read model and outer quantity together, regardless of option order."""
    options = [v.get(f"option{i}") for i in range(1, 4)]
    parts = []
    for option in options if any(options) else [v.get("title")]:
        if not option or plain(option) == " default title ":
            continue
        if re.search(r"\b(?:case|display|expositor|caja master|carton sellado|[1-9]\d+ unidades)\b", plain(option)):
            parts.append(option)
        elif pokemon_in(option) or outer_quantity(option) or re.search(r"\b(?:dia|noche|day|night)\b", plain(option)):
            parts.append(option)
    return " – ".join(parts)


def parse_shopify(payload, base_url):
    """Compare prices within the same language and packaging only."""
    out = []
    for p in payload.get("products", []):
        variants = p.get("variants") or []
        if not variants:
            continue
        names = [o.get("name", "") if isinstance(o, dict) else str(o) for o in (p.get("options") or [])]
        by_variant = {}
        mini = MINI_TIN.search(plain(p.get("title")))
        designs = product_type(p.get("title") or "") in DESIGN_TYPES
        formats = {shopify_format(v) for v in variants} if len(variants) > 1 else set()
        split = len(formats - {None}) >= 2 and not mini
        if not split and formats == {"booster_box"}:
            split = len({pack_count(v.get("title") or v.get("option1") or "") for v in variants} - {None}) > 1
        has_partial = False
        for v in variants:
            if any(partial_product(v.get(field)) for field in ("title", "option1", "option2", "option3")):
                has_partial = True
                continue
            price = parse_price(v.get("price"))
            if price is None:
                continue
            kind = shopify_format(v) if split else None
            if split and not kind:
                # A deposit, accessory or unknown format cannot supply the sealed price.
                continue
            lang = variant_language(v, names)
            if split and not lang:
                options = plain(" ".join(v.get(k) or "" for k in ("title", "option1", "option2", "option3")))
                lang = next((label for word, label in LANG_WORDS.items() if f" {word} " in options), None)
            model = tin_option(v) if mini else selected_design(v) if designs else ""
            if not mini and not model and product_type(p.get("title") or "") in {"booster_box", "pack", "bundle"}:
                for option in (v.get("option1"), v.get("option2"), v.get("option3")):
                    if re.search(r"\b(?:case|caja master|carton sellado)\b", plain(option)):
                        model = option
                        break
            size = pack_count(v.get("title") or v.get("option1") or "") if kind in ("blister", "booster_box") else None
            by_variant.setdefault((lang, kind, model, size), []).append((price, v))
        img = (p.get("images") or [{}])[0].get("src") if p.get("images") else None
        tags = p.get("tags") or []
        tags = tags if isinstance(tags, list) else str(tags).split(",")
        sets = [t.split(":", 1)[1].strip() for t in tags if str(t).lower().startswith("set:")]
        hint = " ".join([p.get("product_type") or ""] + [f"set{s}" for s in sets])
        choices = [set(plain(model).split()) for _, _, model, _ in by_variant if model]
        for (lang, kind, model, size), items in by_variant.items():
            avail = [x for x in items if x[1].get("available")]
            price, v = min(avail or items, key=lambda x: x[0])
            title = p.get("title", "")
            if kind:
                title = format_title(title, kind, v.get("title") or v.get("option1") or "")
            if product_type(title) == "blister" and not pack_count(title) and not split:
                # A description can establish the number of packs even if the
                # generic product title omits it. Skip contradictory counts.
                contents = plain(re.sub(r"<[^>]*>", " ", p.get("body_html") or ""))
                sizes = set(re.findall(r"\b(\d{1,2}) (?:sobres?|booster packs?)\b", contents))
                if len(sizes) == 1 and sizes <= {"1", "2", "3"}:
                    n = next(iter(sizes))
                    title = re.sub(r"\b(bl[ií]sters?)\b", lambda m: m[0] + (" 1 sobre" if n == "1" else f" {n} sobres"), title, count=1, flags=re.I)
            if model and not mini:
                title = design_title(title, model, choices)
            if model and mini and not re.search(r"\b(?:display|case|expositor|caja|set)\b", plain(model)):
                # Shopify can name the parent after the whole display and sell single designs below it.
                title = re.sub(r"\b(?:sealed )?(?:display|case|expositor)(?: precintado)?"
                               r"(?:\s*[\[(]?(?:de |of )?\d{1,2}(?:x| (?:mini )?(?:tins?|latas?))?[\])]?)?",
                               " ", title, flags=re.I).strip(" –-|")
            if model and plain(model) not in plain(title):
                # Keep a trailing language code in the position the detector expects.
                suffix = re.search(r"\s+(?:es|en|de|it|fr|pt)$", title, re.I)
                if suffix:
                    title = f"{title[:suffix.start()]} – {model}{suffix[0]}"
                else:
                    title += f" – {model}"
            title += f" ({lang})" if lang else ""
            url = f"{base_url.rstrip('/')}/products/{p.get('handle')}"
            if (len(by_variant) > 1 or has_partial or model) and v.get("id") is not None:
                url += f"?variant={v.get('id')}"
            selected = v.get("featured_image")
            image = selected.get("src") if isinstance(selected, dict) else None
            out.append({"title": title, "price": price, "available": bool(avail), "url": url,
                        "image": image or img, **gtin_fields(v), "hint": " ".join(f"set{s}" for s in sets) if kind else hint})
    return out


def woo_formats(product):
    """The Store API parent price is the minimum across all variants."""
    if product_type(html.unescape(product.get("name", ""))) not in ("pack", "booster_box"):
        return {}
    result = {}
    for v in product.get("variations") or []:
        if not isinstance(v, dict) or not v.get("id"):
            continue
        options = [a.get("value", "") for a in v.get("attributes", [])]
        for option in options:
            kind = shopify_format({"title": option})
            if kind:
                result[v["id"]] = kind
                break
    return result if {"pack", "booster_box"} <= set(result.values()) else {}


def parse_woocommerce(payload, variants=None):
    """Parse the WooCommerce Store API (/wp-json/wc/store/v1/products)."""
    out = []
    for p in payload:
        formats = woo_formats(p)
        if formats:
            for vid, kind in formats.items():
                child = (variants or {}).get(vid)
                if not child or not child.get("permalink") or child.get("parent") not in (None, p.get("id")):
                    continue
                row = dict(child, name=format_title(html.unescape(p["name"]), kind), variations=[],
                           images=child.get("images") or p.get("images"))
                out.extend(parse_woocommerce([row]))
            continue
        prices = p.get("prices") or {}
        bounds = prices.get("price_range") or {}
        if product_type(p.get("name", "")) == "booster_box" and isinstance(bounds, dict):
            low, high = parse_price(bounds.get("min_amount")), parse_price(bounds.get("max_amount"))
            if low and high and high > 5 * low:
                # Missing variant labels. A parent minimum is not a box quote.
                continue
        minor = int(prices.get("currency_minor_unit", 2))
        raw = prices.get("price")
        if raw in (None, ""):
            continue
        price = round(int(raw) / (10 ** minor), 2)
        img = (p.get("images") or [{}])[0].get("src") if p.get("images") else None
        out.append({"title": html.unescape(p.get("name", "")), "price": price,
                    "available": bool(p.get("is_in_stock")), "url": p.get("permalink"), "image": img, **gtin_fields(p)})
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
            out.append({"title": html.unescape(node.get("name", "")), "url": url, "image": img, **gtin_fields(node), **best})
    return out


def load_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def save_json(path, data):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


# --- Sets (TCGdex) ----------------------------------------------------------

GENERIC_SET_NAMES = {"promos", "black star promos", "energia", "energy", "pokemon go", "base"}


class SetIndex:
    """Finds the TCGdex set of a product from tag codes, a code in brackets or the set name."""

    def __init__(self, sets):
        # sets_extra.json: sets TCGdex doesn't list yet (pre-orders) and other names stores use (e.g. LAT names)
        extra = json.loads(Path(__file__).with_name("sets_extra.json").read_text(encoding="utf-8")) \
            if Path(__file__).with_name("sets_extra.json").exists() else {"sets": [], "alias": {}}
        known = {x["id"] for x in sets}
        sets = list(sets) + [x for x in extra.get("sets", []) if x["id"] not in known]
        self.by_id = {s["id"].lower(): s for s in sets}
        names = []
        for alias, sid in extra.get("alias", {}).items():
            if sid.lower() in self.by_id:
                names.append((re.sub(r"[^a-z0-9]+", " ", strip_accents(alias)).strip(), self.by_id[sid.lower()]))
        for s in sets:
            for key in ("es", "en"):
                n = s.get(key)
                if not n:
                    continue
                norm = re.sub(r"[^a-z0-9]+", " ", strip_accents(n)).strip()
                if len(norm) < 4 or norm in GENERIC_SET_NAMES:
                    continue
                names.append((norm, s))
        self.names = names
        self.serie_names = {re.sub(r"[^a-z0-9]+", " ", strip_accents(s.get(k) or "")).strip()
                            for s in sets for k in ("serie_es", "serie_en")} - {""}

    def match(self, title, hint=""):
        if DAY_2026.search(strip_accents(title)) and "30th" in self.by_id:
            return self.by_id["30th"]
        for code in re.findall(r"set([a-z0-9.\-]+)", strip_accents(hint)):
            if code in self.by_id:
                return self.by_id[code]
        for code in re.findall(r"\(([A-Za-z0-9.\-]{2,8})\)", title or ""):
            s = self.by_id.get(code.lower())
            if s:
                return s
        text = " " + re.sub(r"[^a-z0-9]+", " ", strip_accents(html.unescape(title or ""))) + " "
        hits = [(norm, s) for norm, s in self.names if f" {norm} " in text]
        if not re.search(r" (wotc|wizards|vintage|1999|20(0\d|10)|1st|primera edicion|base set|edicion basica|unlimited) ", text):
            # "Team Rocket", "Jungle", "Platinum"… are also words in modern titles: old sets need a vintage hint
            hits = [h for h in hits if (h[1].get("release") or "9999") >= "2011"]
        if re.search(r" 30 ?(th|o|aniversario)? | 30 aniversario ", text) and "30th" in self.by_id:
            hits = [h for h in hits if h[1]["id"] != "cel25"] or [("30th", self.by_id["30th"])]
        if not hits:
            return None
        # "Megaevolución Dominio Delta": the series' first set shares the series name, so prefer the other hit
        specific = [h for h in hits if h[0] not in self.serie_names] or hits
        return max(specific, key=lambda h: len(h[0]))[1]


def set_brief(s):
    """Small bilingual set record for the web."""
    def asset(url):
        return f"{url}.webp" if url else None
    return {"id": s["id"], "es": s.get("es"), "en": s.get("en"), "ja": s.get("ja"), "serie": s.get("serie"),
            "serie_es": s.get("serie_es"), "serie_en": s.get("serie_en"),
            "logo_es": asset(s.get("logo_es")), "logo_en": asset(s.get("logo")),
            "symbol": asset(s.get("symbol")), "order": s.get("order", 0)}
