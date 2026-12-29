"""Offline tests for the robots' parsing and grouping (no network)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from common import (group_offers, is_pokemon_tcg, language, parse_jsonld, parse_price, parse_shopify,  # noqa: E402
                    parse_woocommerce, product_type)
from precios import parse_amazon, parse_prestashop  # noqa: E402
from alertas import due, field  # noqa: E402


def test_price_formats():
    assert parse_price("54,95 €") == 54.95
    assert parse_price("1.299,00 €") == 1299.0
    assert parse_price("1,299.00") == 1299.0
    assert parse_price("49.9") == 49.9
    assert parse_price(12) == 12.0
    assert parse_price("Agotado") is None


def test_classification():
    assert is_pokemon_tcg("Pokémon JCC Caja de Entrenador Élite (Español)")
    assert is_pokemon_tcg("Pokemon TCG Booster Box Japanese")
    assert not is_pokemon_tcg("Peluche Pikachu Pokémon 30 cm")
    assert not is_pokemon_tcg("Fundas Ultra Pro Pokémon 65 unidades")
    assert not is_pokemon_tcg("Magic The Gathering Booster Box")
    assert product_type("Pokémon Caja de Entrenador Élite") == "etb"
    assert product_type("Pokemon Elite Trainer Box") == "etb"
    assert product_type("Pokémon caja de 36 sobres") == "booster_box"
    assert product_type("Pokémon Booster Bundle 6 sobres") == "bundle"
    assert product_type("Pokémon Lata Mini") == "tin"
    assert product_type("Pokémon Sobre suelto") == "pack"


def test_language():
    assert language("Pokémon ETB en español") == "es"
    assert language("Pokemon Booster Box (ES)") == "es"
    assert language("Pokémon Booster Box Japonés") == "ja"
    assert language("Pokemon Elite Trainer Box English") == "en"
    assert language("Pokemon Elite Trainer Box (EN)") == "en"
    assert language("Pokémon caja de sobres") == "?"


def test_shopify_and_woo():
    shop = {"products": [{"title": "Pokémon ETB Español", "handle": "etb-es", "images": [{"src": "i.jpg"}],
                          "variants": [{"price": "54.95", "available": False}, {"price": "52.00", "available": True}]}]}
    items = parse_shopify(shop, "https://tienda.es/")
    assert items == [{"title": "Pokémon ETB Español", "price": 52.0, "available": True,
                      "url": "https://tienda.es/products/etb-es", "image": "i.jpg", "hint": ""}]
    multi = {"products": [{"title": "Pokémon TCG: Crown Zenith Booster Pack", "handle": "cz", "product_type": "Booster Pack",
                           "tags": ["Pokemon", "set:SWSH12.5"], "options": [{"name": "Language"}],
                           "variants": [{"id": 1, "option1": "English", "price": "6.00", "available": True},
                                        {"id": 2, "option1": "Spanish", "price": "5.50", "available": False}]}]}
    items = parse_shopify(multi, "https://u.es")
    assert {i["title"] for i in items} == {"Pokémon TCG: Crown Zenith Booster Pack (Inglés)", "Pokémon TCG: Crown Zenith Booster Pack (Español)"}
    es = [i for i in items if "Español" in i["title"]][0]
    assert language(es["title"]) == "es" and not es["available"] and es["url"].endswith("variant=2")
    assert "setswsh12.5" in es["hint"].lower()
    woo = [{"name": "Pok&eacute;mon Blister", "prices": {"price": "1495", "currency_minor_unit": 2},
            "is_in_stock": True, "permalink": "https://w.es/p", "images": []}]
    assert parse_woocommerce(woo)[0]["title"] == "Pokémon Blister"
    assert parse_woocommerce(woo)[0]["price"] == 14.95


def test_jsonld_prestashop_amazon():
    page = ('<script type="application/ld+json">{"@context":"https://schema.org","@type":"Product",'
            '"name":"Pokémon Lata","image":["a.jpg"],"offers":{"@type":"Offer","price":"19.95",'
            '"availability":"https://schema.org/InStock","url":"https://x.es/lata"}}</script>')
    assert parse_jsonld(page, "https://x.es")[0]["price"] == 19.95
    ps = ('<article class="product-miniature js-product-miniature"><h3 class="h3 product-title">'
          '<a href="https://p.es/etb">Pokémon ETB</a></h3><span class="price" aria-label="Precio">49,95&nbsp;€</span>'
          '</article><article class="product-miniature"><h3 class="product-title"><a href="https://p.es/b">B</a></h3>'
          '<span class="price">9,95 €</span> Agotado</article>')
    items = parse_prestashop(ps, "https://p.es")
    trunc = ('<article class="product-miniature"><img src="x.jpg" alt="Pokémon Caja de Entrenador Élite (Español) | Juegos de Cartas | Gameria">'
             '<h2 class="h3 product-title"><a href="https://g.es/1">Pokémon Caja de...</a></h2><span class="price">49,95&nbsp;€</span></article>')
    assert parse_prestashop(trunc, "https://g.es")[0]["title"] == "Pokémon Caja de Entrenador Élite (Español)"
    assert items[0]["price"] == 49.95 and items[0]["available"] and not items[1]["available"]
    amz = ('<div data-component-type="s-search-result"><img class="s-image" src="m.jpg"><h2 class="a"><a href="/Pokemon-ETB/dp/B0ABCDEFGH/ref=1">'
           '<span>Pokémon ETB Español</span></a></h2><span class="a-price"><span class="a-offscreen">48,99 €</span></span></div>')
    a = parse_amazon(amz)
    assert a[0]["url"] == "https://www.amazon.es/Pokemon-ETB/dp/B0ABCDEFGH" and a[0]["price"] == 48.99


def test_grouping_across_stores():
    offers = [
        {"title": "Pokémon JCC Megaevolución Caja de Entrenador Élite (Español)", "price": 59.95, "available": True,
         "url": "a", "store": "s1"},
        {"title": "Caja Entrenador Elite Megaevolución Pokémon ES", "price": 54.5, "available": True,
         "url": "b", "store": "s2"},
        {"title": "Pokemon Mega Evolution Elite Trainer Box English", "price": 50.0, "available": True,
         "url": "c", "store": "s3"},
        {"title": "Pokémon Megaevolución Caja de 36 sobres (Español)", "price": 160.0, "available": False,
         "url": "d", "store": "s1"},
    ]
    for o in offers:
        o["type"], o["lang"] = product_type(o["title"]), language(o["title"])
    groups = group_offers(offers)
    etb_es = [g for g in groups if g["type"] == "etb" and g["lang"] == "es"]
    assert len(etb_es) == 1 and etb_es[0]["stores"] == 2 and etb_es[0]["best"] == 54.5
    assert any(g["lang"] == "en" for g in groups)
    box = [g for g in groups if g["type"] == "booster_box"][0]
    assert box["best"] is None  # out of stock everywhere


def test_alert_rules():
    body = "### Clave del producto\n\netb-es-x\n\n### Precio máximo (€)\n\n55\n\n### Avisar de\n\nBajada de precio y reposición"
    assert field(body, "Clave del producto") == "etb-es-x"
    alert = {"numero": 1, "key": "k", "max": 55.0, "tipo": "bajada de precio y reposición"}
    group = {"name": "ETB", "best": 54.5}
    assert due(alert, group, {}) is not None
    assert due(alert, group, {"precio": 54.5, "disponible": True}) is None
    assert "disponible" in due(alert, {"name": "ETB", "best": 60.0}, {"disponible": False})
    assert due(alert, {"name": "ETB", "best": None}, {}) is None


def test_store_classification_and_dedupe():
    from tiendas import classify, dedupe
    assert classify({"shop": "collector", "name": "Filatèlia Monge"}) is None
    assert classify({"shop": "collector", "name": "Col·leccions Omnia"}) is None
    assert classify({"shop": "games", "name": "Gameria"}) == "especializada"
    assert classify({"shop": "books", "brand": "Fnac", "name": "Fnac"}) == "cadena"
    a = {"nombre": "Gameria", "lat": 41.3925, "lon": 2.1795, "torneos": {"tcg": True}}
    b = {"nombre": "Gamería", "lat": 41.3926, "lon": 2.1796, "torneos": {}}
    assert dedupe([a, b]) == [a]


SETS = [
    {"id": "me01", "en": "Mega Evolution", "es": "Megaevolución", "serie": "me", "serie_es": "Megaevolución", "serie_en": "Mega Evolution", "logo": "L/me01", "logo_es": "L/es/me01", "symbol": "S/me01", "order": 1},
    {"id": "mee", "en": "Mega Evolution Energy", "es": "Megaevolución Energía", "serie": "me", "order": 2},
    {"id": "me06", "en": "Delta Reign", "es": "Dominio Delta", "serie": "me", "order": 3},
    {"id": "swsh12.5", "en": "Crown Zenith", "es": "Cénit Supremo", "serie": "swsh", "order": 4},
    {"id": "SV5a", "ja": "クリムゾンヘイズ", "serie": "ja", "order": 5},
]


def test_set_index():
    from common import SetIndex, set_brief
    idx = SetIndex(SETS)
    assert idx.match("Pokémon Megaevolución Dominio Delta Caja Entrenador Élite")["id"] == "me06"
    assert idx.match("Pokemon Delta Reign Elite Trainer Box (Inglés)")["id"] == "me06"
    assert idx.match("Pokémon Megaevolución Caja de Entrenador Élite")["id"] == "me01"
    assert idx.match("Pokémon TCG: Crown Zenith Booster Pack", "Booster Pack setSWSH12.5")["id"] == "swsh12.5"
    assert idx.match("Pokémon TCG Crimson Haze (SV5a) Booster Box (Japonés)")["id"] == "SV5a"
    assert idx.match("Pokémon caja misteriosa") is None
    b = set_brief(SETS[0])
    assert b["logo_es"] == "L/es/me01.webp" and b["es"] == "Megaevolución"


def test_more_exclusions():
    assert not is_pokemon_tcg("Pokemon Crystal Lugia Holo PSA 5")
    assert not is_pokemon_tcg("Pokémon Charizard ex 199/165 SIR")
    assert not is_pokemon_tcg("Yugioh! Seto Kaiba Structure Deck", pokemon_only=True)
    assert is_pokemon_tcg("Caja 36 Sobres Cielos Rugientes | Roaring Skies", pokemon_only=True)
    assert not is_pokemon_tcg("Caja 36 Sobres Cielos Rugientes")  # general store without the word Pokémon


def test_grouping_respects_sets():
    a = {"title": "Pokémon ETB Megaevolución (Español)", "price": 50, "available": True, "url": "a", "store": "s1",
         "type": "etb", "lang": "es", "set": "me01"}
    b = {"title": "Pokémon ETB Megaevolución Dominio Delta (Español)", "price": 55, "available": True, "url": "b",
         "store": "s2", "type": "etb", "lang": "es", "set": "me06"}
    assert len(group_offers([a, b], threshold=0.1)) == 2


def test_notify_text():
    from notify import text_of
    t = text_of({"tipo": "bajada", "nombre": "ETB Dominio Delta", "precio": 49.9, "antes": 59.95,
                 "tienda_nombre": "Universe TCG", "lang": "es", "set_nombre": "Dominio Delta", "url": "u"})
    assert "🇪🇸" in t and "49,90 €" in t and "antes 59,95 €" in t and "Universe TCG" in t


def test_feed_filters():
    import alertas
    precios = {"tiendas": {"s1": {"nombre": "Tienda"}}, "sets": {},
               "grupos": [{"key": "k1", "name": "ETB ES", "lang": "es", "set": None,
                           "offers": [{"url": "u1", "price": 50, "store": "s1", "available": True}]},
                          {"key": "k2", "name": "Box KO", "lang": "ko", "set": None,
                           "offers": [{"url": "u2", "price": 90, "store": "s1", "available": True}]}]}
    cambios = {"ultimos": 3, "cambios": [
        {"key": "k1", "url": "u1", "tipo": "reposicion", "precio": 50},
        {"key": "k2", "url": "u2", "tipo": "reposicion", "precio": 90},
        {"key": "k1", "url": "u1", "tipo": "nuevo", "precio": 50, "disponible": False}]}
    evs = alertas.feed_events(precios, cambios)
    assert [e["nombre"] for e in evs] == ["ETB ES"]


def test_quality_fixes():
    assert not is_pokemon_tcg("Final Fantasy TCG Booster Box 36 Sobres de OPUS 05 (Español)", pokemon_only=True)
    assert language("Pokémon: Blíster de 3 Sobres de Mejora de Megaevolución-Dominio Delta") == "es"
    assert language("Pokémon TCG: Mega Evolution—Pitch Black Booster Bundle") == "?"
    a = {"title": "Mini lata Fábula Sombría (Español)", "price": 19.9, "available": True, "url": "a", "store": "s1", "type": "tin", "lang": "es"}
    b = {"title": "10 Mini latas Fábula Sombría (Español)", "price": 134.5, "available": True, "url": "b", "store": "s2", "type": "tin", "lang": "es"}
    assert len(group_offers([a, b], threshold=0.1)) == 2


def test_same_set_same_type_groups_across_wording():
    a = {"title": "Sobre Dominio Delta | Delta Reign (Español)", "price": 5.95, "available": True, "url": "a", "store": "s1",
         "type": "pack", "lang": "es", "set": "me06"}
    b = {"title": "Sobre Pokémon Megaevolución Dominio Delta Surtido", "price": 5.5, "available": True, "url": "b", "store": "s2",
         "type": "pack", "lang": "es", "set": "me06"}
    c = {"title": "Lata Mega Charizard ex (Español)", "price": 25, "available": True, "url": "c", "store": "s1", "type": "tin", "lang": "es", "set": "me06"}
    d = {"title": "Lata Mega Clefable ex (Español)", "price": 25, "available": True, "url": "d", "store": "s2", "type": "tin", "lang": "es", "set": "me06"}
    groups = group_offers([a, b, c, d])
    assert sorted(g["stores"] for g in groups) == [1, 1, 2]


def test_discovery_slug_and_candidates():
    import json
    from pathlib import Path
    from descubrir import slug
    assert slug("Kame House Cards") == "kamehousecards"
    cands = json.loads((Path(__file__).resolve().parent.parent / "scripts" / "candidatas.json").read_text())
    doms = [c["dominio"] for c in cands]
    assert len(doms) == len(set(doms)) and len(doms) > 100
    assert all("/" not in d and " " not in d for d in doms)


def test_vtex_and_categories():
    from precios import parse_vtex
    payload = [{"productName": "Pokémon JCC Caja de Entrenador Élite Dominio Delta", "link": "https://master--x.myvtex.com/etb-1/p",
                "items": [{"images": [{"imageUrl": "i.jpg"}], "sellers": [{"commertialOffer": {"Price": 54.99, "AvailableQuantity": 0}}]}]}]
    o = parse_vtex(payload, "https://www.drim.es")[0]
    assert o["url"] == "https://www.drim.es/etb-1/p" and o["price"] == 54.99 and not o["available"]


def test_awin_feed_rows():
    from precios import parse_awin_feed
    rows = [{"product_name": "Pokémon JCC Caja de Entrenador Élite Dominio Delta", "search_price": "54.95", "in_stock": "1",
             "aw_deep_link": "https://www.awin1.com/pclick.php?p=1", "merchant_image_url": "i.jpg"},
            {"product_name": "Pokémon Sobre", "search_price": "5,95", "in_stock": "0", "aw_deep_link": "u2"},
            {"product_name": "", "search_price": "1"}]
    items = parse_awin_feed(rows)
    assert len(items) == 2 and items[0]["available"] and not items[1]["available"] and items[1]["price"] == 5.95


def test_ship_check():
    import descubrir

    class R:
        def __init__(self, status=200, text="", js=None):
            self.status_code, self.text, self._js = status, text, js
            self.headers = {"content-type": "application/json" if js is not None else "text/html"}

        def json(self):
            return self._js

    class S:
        def __init__(self, pages):
            self.pages = pages

        def get(self, url, **kw):
            for k, v in self.pages.items():
                if url.endswith(k):
                    return v
            return R(404)

    es = S({"/meta.json": R(js={"country": "ES"})})
    assert descubrir.ship_check(es, "https://a.com", "shopify") == ("ES", True)
    uk = S({"/meta.json": R(js={"country": "GB"}), "https://b.co.uk": R(text="home"),
            "/policies/shipping-policy": R(text="<p>We ship to all EU countries including Spain</p>")})
    assert descubrir.ship_check(uk, "https://b.co.uk", "shopify") == ("GB", True)
    us = S({"/meta.json": R(js={"country": "US"}), "https://c.com": R(text="home"),
            "/policies/shipping-policy": R(text="<p>United States only</p>")})
    assert descubrir.ship_check(us, "https://c.com", "shopify") == ("US", None)
    woo = S({"https://d.es": R(text="tienda")})
    assert descubrir.ship_check(woo, "https://d.es", "woocommerce") == ("ES", True)


def test_custom_readers():
    from precios import parse_magento, parse_prestashop16, parse_woo_html
    woo = ('<ul class="products"><li class="product type-product instock"><a href="https://w.es/etb" class="woocommerce-LoopProduct-link woocommerce-loop-product__link">'
           '<img src="i.jpg"><h2 class="woocommerce-loop-product__title">Pokémon ETB Dominio Delta (Español)</h2>'
           '<span class="price"><del><span class="woocommerce-Price-amount amount"><bdi>64,95&nbsp;<span>€</span></bdi></span></del> '
           '<ins><span class="woocommerce-Price-amount amount"><bdi>59,95&nbsp;<span>€</span></bdi></span></ins></span></a></li>'
           '<li class="product type-product outofstock"><a href="https://w.es/b" class="woocommerce-LoopProduct-link">'
           '<h2 class="woocommerce-loop-product__title">Pokémon Blíster</h2><span class="price"><span class="woocommerce-Price-amount amount"><bdi>14,95&nbsp;€</bdi></span></span></a></li></ul>')
    items = parse_woo_html(woo)
    assert [(i["price"], i["available"]) for i in items] == [(59.95, True), (14.95, False)]
    ps = ('<a class="product_img_link" href="https://j.es/p.html" title="Pokémon Sobre Caos Creciente"><img src="i.jpg">'
          '<span class="price product-price"> 5,95 € </span><span class="unvisible"> En stock </span></a>')
    assert parse_prestashop16(ps)[0]["price"] == 5.95
    mg = {"data": {"products": {"items": [{"name": "Pokémon ETB", "url_key": "etb", "url_suffix": ".html", "stock_status": "IN_STOCK",
                                           "small_image": {"url": "i"}, "price_range": {"minimum_price": {"final_price": {"value": 59.9}}}}]}}}
    assert parse_magento(mg, "https://m.es")[0]["url"] == "https://m.es/etb.html"


def test_fingerprint():
    from descubrir import fingerprint
    assert fingerprint('<link href="/wp-content/themes/x.css">') == "woocommerce"
    assert fingerprint('<script src="https://static.wixstatic.com/x.js">') == "wix"
    assert fingerprint("<html>hola</html>") == "desconocida"


def test_premium_collections_group_by_pokemon_and_variant():
    from common import group_offers
    def o(store, title, price, set_id="30th"):
        return {"store": store, "title": title, "price": price, "available": True, "url": f"https://{store}/{title}",
                "type": "upc", "lang": "es", "set": set_id}
    groups = group_offers([
        o("a", "30 Aniversario Ultra Premium Espeon [Español]", 399.9),
        o("b", "Celebración 30.º Aniversario: Espeon ex Ultra-Premium Collection | Español", 349.99),
        o("c", "Ultra Premium Espeon Celebraciones 30 Aniversario (Español)", 380.0),
        o("b", "Celebración 30.º Aniversario: Umbreon ex Ultra-Premium Collection | Español", 349.99),
        o("a", "30 Aniversario Ultra Premium Espeon *DAÑADA* [Español]", 379.9),
        o("d", "Mega Charizard X ex Ultra Premium Collection (ES)", 199.0, None),
        o("e", "Ultra Premium Collection Mega Charizard X Fuegos Fantasmales", 210.0, None),
        dict(o("f", "Colección Ultra Premium Mega Charizard X Español Latino", 249.0, None), lang="lat"),
    ])
    sizes = sorted((g["stores"], g["name"][:25]) for g in groups)
    assert [s for s, _ in sizes].count(3) == 1  # the three Espeon offers
    assert [s for s, _ in sizes].count(2) == 1  # the two Mega Charizard X offers (not the Latin American one)
    assert len(groups) == 5


def test_latin_american_spanish_is_its_own_language():
    assert language("Pokemon Ascenso Heroico Elite Trainer Box LAT (Español)") == "lat"
    assert language("Colección Ultra Premium Mega Charizard X Español Latino") == "lat"
    assert language("ETB Caos Creciente (ESP)") == "es"


def test_mega_evolution_series_name_is_not_a_mega_variant():
    from common import group_offers
    def o(store, title):
        return {"store": store, "title": title, "price": 55.0, "available": True, "url": f"https://{store}/{title}",
                "type": "etb", "lang": "es", "set": "me03"}
    groups = group_offers([o("a", "ETB Perfect Order (Español)"), o("b", "Pokémon TCG: Mega Evolution-Perfect Order Elite Trainer Box"),
                           o("a", "Equilibrio Perfecto ETB Preventa (Español)")])
    assert len(groups) == 1


def test_shipping_rates_only_when_clear():
    from envios import read_rates, shipping_links, text_of
    page = "<p>Envío gratis a partir de 60€ en Península.</p><p>Gastos de envío: 4,95 €</p><p>Envíos gratis a Portugal desde 90 €</p>"
    free, cost, proof = read_rates(text_of(page))
    assert (free, cost) == (60.0, 4.95) and "60" in proof
    assert read_rates(["Envío gratis desde 50 €", "Envíos gratuitos a partir de 80 €"])[0] is None  # contradicts itself
    assert read_rates(["Envío contra reembolso: gastos de envío 3 € de recargo"])[1] is None
    assert read_rates(["Envío gratis en pedidos superiores a 39,90 euros"])[0] == 39.9
    assert read_rates(["¡ENVÍO GRATIS A CANARIAS DESDE 70 € Y A PENÍNSULA DESDE 300 €!"])[0] == 300.0
    assert read_rates(["Si pagas con Bizum, el envío es gratis en pedidos de más de 200 €"])[0] is None
    home = '<a href="/pages/envios">Envíos</a><a href="https://otra.es/envios">x</a><a href="/carta">Carta</a>'
    assert shipping_links(home, "https://www.tienda.es") == ["https://www.tienda.es/pages/envios"]


def test_official_leagues_join_the_map():
    from tiendas import apply_extras
    base = {"direccion": "", "web": "", "torneos": {}, "cp": None, "categoria": "especializada"}
    stores = {"a": {**base, "id": "a", "nombre": "Va de Jocs", "lat": 41.5516, "lon": 2.4398},
              "b": {**base, "id": "b", "nombre": "Otra Cosa", "lat": 41.4000, "lon": 2.1000}}
    extras = [{"nombre": "Va de Jocs", "lat": 41.5517, "lon": 2.4399, "liga": True, "cp": True},
              {"nombre": "Lorcanos", "direccion": "Carrer X, Badalona", "liga": True}]
    apply_extras(stores, extras, locate=lambda _: (41.45, 2.24))
    assert stores["a"]["liga"] and stores["a"]["cp"] and not stores["b"].get("liga")
    assert stores["extra-lorcanos"]["lat"] == 41.45


def test_set_codes_are_fetched_once():
    from sets import add_codes
    asked = []

    def fetch(path):
        asked.append(path)
        return {"abbreviation": {"official": "OBF"}, "tcgOnline": "OBF"}
    sets = [{"id": "sv03", "serie": "sv"}, {"id": "sv01", "serie": "sv"}, {"id": "SV1a", "serie": "ja"}]
    add_codes(sets, [{"id": "sv01", "abbr": ["SVI"]}], fetch)
    assert asked == ["/en/sets/sv03"] and sets[0]["abbr"] == ["OBF"] and sets[1]["abbr"] == ["SVI"]


def test_guess_language_without_explicit_mark():
    from common import guess_language
    sv = {"es": "Llamas Obsidianas", "en": "Obsidian Flames"}
    assert guess_language("Pokémon Booster Display ITA") == "it"
    assert guess_language("Pokémon - Fusion Arts Booster Display - KOR") == "ko"
    assert guess_language("Pokémon - Mega-Entwicklung Bundle - DE") == "de"
    assert guess_language("Pokemon Booster Box Chinesisch") == "zh"
    assert guess_language("Booster Abyss Eyes Pokémon japonais") == "ja"
    assert guess_language("Display M1S Mega Symphonia Pokémon") == "ja"
    assert guess_language("Caja de sobres Pokémon", "https://t.es/products/caja-de-sobres-japones") == "ja"
    assert guess_language("Pokémon ETB Llamas Obsidianas", set_info=sv, country="ES") == "es"
    assert guess_language("Pokemon Obsidian Flames 3-Pack Blister", set_info=sv, country="NL") == "en"
    assert guess_language("Pokemon Obsidian Flames 3-Pack Blister", set_info=sv, country="ES") == "?"
    assert guess_language("Caja de Entrenador Elite de Pokémon") == "es"
    assert not is_pokemon_tcg("Protector Acrílico para Sobre Pokémon")
    assert not is_pokemon_tcg("UniVersus Yu Yu Hakusho 24 Sobres", True)


def test_keys_survive_regrouping_and_are_unique():
    from common import stable_keys
    offer = lambda url: {"url": url}
    before = [{"key": "viejo", "offers": [offer("a"), offer("b")]}]
    now = [{"key": "nuevo-nombre", "offers": [offer("b"), offer("a"), offer("c")]},
           {"key": "x", "offers": [offer("d")]}, {"key": "x", "offers": [offer("e")]}]
    assert [g["key"] for g in stable_keys(now, before)] == ["viejo", "x", "x-2"]
    split = [{"key": "p", "offers": [offer("a")]}, {"key": "viejo", "offers": [offer("z")]}]
    assert [g["key"] for g in stable_keys(split, before)] == ["viejo", "viejo-2"]


def test_failed_store_keeps_offers_for_three_days():
    from precios import keep_failed
    prev = {"u": {"url": "u", "store": "s", "title": "Pokémon ETB", "price": 50, "available": True}}
    status = {"s": {"ok": False, "error": "HTTP 503"}}
    kept = keep_failed(status, prev, {"s": {"ok": True}}, "2026-12-22T10:00:00+00:00")
    assert kept[0]["viejo"] and status["s"]["caida"] == "2026-12-22T10:00:00+00:00"
    again = {"s": {"ok": False, "error": "HTTP 503"}}
    assert keep_failed(again, prev, status, "2026-12-24T10:00:00+00:00") and again["s"]["caida"].startswith("2026-12-22")
    late = {"s": {"ok": False}}
    assert keep_failed(late, prev, again, "2026-12-26T10:00:00+00:00") == []


def test_channel_is_not_noisy():
    import datetime as dt
    from alertas import quiet
    now = dt.datetime(2026, 12, 22, tzinfo=dt.timezone.utc)
    groups = {"k": {"best": 50.0}}
    ev = lambda price, tipo="bajada": {"key": "k", "precio": price, "tipo": tipo}
    state = {}
    assert quiet([ev(70, "reposicion")], groups, state, now) == []  # much cheaper elsewhere
    assert [e["precio"] for e in quiet([ev(52), ev(50)], groups, state, now)] == [50]
    assert quiet([ev(50, "reposicion")], groups, state, now + dt.timedelta(hours=5)) == []
    groups["k"]["best"] = 45.0
    assert quiet([ev(45)], groups, state, now + dt.timedelta(hours=6))
    assert quiet([ev(45)], groups, state, now + dt.timedelta(hours=90))


def test_publications_and_empty_packaging_are_not_sealed_products():
    for title in (
        "Revista Pokémon número 11 - Sobre Tempestad Plateada",
        "Pokémon Magazine Megapack No. 12 + Booster Pack",
        "Pokémon JCC fascículo con sobre",
        "Pokémon Sobre de cromos",
        "Pokémon 151 ETB (empty)",
        "Pokémon Caja de Entrenador Élite vacía",
    ):
        assert not is_pokemon_tcg(title)
        assert not is_pokemon_tcg(title, pokemon_only=True)
        assert product_type(title) == "other"
    for title, expected in (
        ("Pokémon Sobre Tempestad Plateada", "pack"),
        ("Pokémon Blíster 3 sobres Tempestad Plateada", "blister"),
        ("Pokémon Tech Sticker Collection", "collection"),
        ("Pokémon 151 ETB", "etb"),
    ):
        assert is_pokemon_tcg(title)
        assert product_type(title) == expected


def test_failed_store_does_not_restore_magazine_as_a_pack():
    from precios import keep_failed
    pack = dict(store="s", title="Sobre Tempestad Plateada", price=6, url="pack", type="pack", available=True)
    magazine = dict(pack, title="Revista Pokémon número 11 - Sobre Tempestad Plateada", url="mag", price=4)
    kept = keep_failed({"s": {"ok": False}}, {"mag": magazine, "pack": pack}, {}, "2026-12-29T10:00:00+00:00")
    assert [offer["url"] for offer in kept] == ["pack"]
    assert group_offers(kept)[0]["offers"] == kept


def test_packaging_beats_contents_and_display():
    for title, expected in (
        ("Colección Pokémon con 3 sobres", "collection"),
        ("Lata con 3 sobres", "tin"),
        ("Pokémon 13 sobres", "bundle"),
        ("Pokémon Mini Latas Display", "tin"),
        ("Display Booster Bundle", "bundle"),
        ("Pokémon 2 Booster Packs", "bundle"),
        ("Sobre Promo", "other"),
        ("Mystery Booster Pack", "other"),
        ("Blíster sobre y carta promo", "blister"),
        ("Pokémon Booster Pack 151", "pack"),
        ("Pokémon Sobre de 10 cartas", "pack"),
    ):
        assert product_type(title) == expected, title


def listing(title, url, **data):
    return dict({"title": title, "url": url, "store": url, "price": 50, "available": True,
                 "type": product_type(title), "lang": "es", "set": "sv1"}, **data)


def test_same_set_cannot_override_quantity_or_condition():
    for titles in [
        ["Caja de 18 sobres", "Booster Box", "Caja de 36 sobres"],
        ["ETB", "Pokémon Center ETB", "ETB abierta"],
        ["Mini Lata Pokémon", "Lata Pokémon"],
        ["Booster Bundle", "Booster Bundle Display"],
    ]:
        groups = group_offers([listing(t, str(i)) for i, t in enumerate(titles)], threshold=0.01)
        assert len(groups) == (3 if "ETB" in titles else 2), titles


def test_unknown_set_cannot_bridge_two_known_sets():
    groups = group_offers([listing("A Sobre Pikachu", "a", set=None),
                           listing("B Sobre Pikachu", "b", set="sv1"),
                           listing("C Sobre Pikachu", "c", set="sv2")])
    assert len(groups) == 2


def test_repeated_offers_and_titles():
    a = listing("Pokémon Crown Zenith Elite Trainer Box", "shop?variant=1")
    b = listing("Pokemon Crown Zenith Elite Trainer Box", "shop?variant=2", price=160, available=False)
    groups = group_offers([dict(a, viejo=True), a, b, dict(a)])
    assert len(groups) == 1
    assert groups[0]["offers"] == [a, b]
    assert len(group_offers([a, dict(b, lang="en")])) == 2
    assert len(group_offers([a, dict(b, set="other")])) == 2


def test_explicit_format_overrules_generic_shop_category():
    assert product_type("Mini Tin Display (10 tins)", "booster_box") == "tin"
    assert product_type("Tripack ME03", "pack") == "blister"
    assert product_type("Pokémon Promo Pack", "pack") == "other"
    assert product_type("Pokémon Juntos de Aventuras", "pack") == "pack"
    assert product_type("Pokémon Booster", "booster_box") == "booster_box"
    assert product_type("Sobre x10") == "bundle"
    assert len(group_offers([listing("Sobre x10", "a"), listing("Sobre x5", "b")])) == 2


def test_etb_artwork_and_wholesale_cases():
    offers = [listing("ETB", "a"), listing("ETB Koraidon", "b"), listing("ETB Miraidon", "c"),
              listing("Pokémon Elite Trainer Box Miraidon", "d")]
    groups = group_offers(offers)
    assert len(groups) == 2
    assert all(not {"b", "c"} <= {o["url"] for o in g["offers"]} for g in groups)
    assert len(group_offers([listing("Booster Box", "e"), listing("Sealed Case of 6 Booster Boxes", "f")])) == 2


def test_status_counts_only_published_offers():
    from precios import catalog_status
    groups = group_offers([listing("Sobre", "a"), listing("Sobre", "a"), listing("Sobre", "b", price=0),
                           listing("Sobre", "c", available=False)])
    assert catalog_status(groups, "now") == {"ofertas": 2, "productos": 1, "actualizado": "now"}


def test_shopify_ignores_accessories_before_choosing_cheapest_language():
    product = {"title": "Super Premium Collection Evoluciones Prismáticas | Prismatic Evolutions",
               "options": [{"name": "Idioma"}], "handle": "super-prismatic",
               "variants": [{"id": 1, "option1": "Español", "price": "189.90", "available": True},
                            {"id": 2, "option1": "Inglés", "price": "399.90", "available": False},
                            {"id": 3, "option1": "Español - Solo Tapete", "price": "19.90", "available": True}]}
    def read():
        return parse_shopify({"products": [product]}, "https://www.pokemillon.com")
    es, en = read()
    assert es["url"].endswith("variant=1") and es["price"] == 189.9 and es["available"]
    assert not en["available"]
    product["variants"][0]["available"] = False
    assert not read()[0]["available"]
    product["variants"] = product["variants"][2:]
    assert read() == []
    product["variants"][0].update(option1="English", option2="Playmat only")
    assert read() == []


def test_prismatic_premium_merges_by_product_not_language_of_marketing():
    titles = ["Super Premium Collection Evoluciones Prismáticas | Prismatic Evolutions (Español)",
              "Pokémon Evoluciones Prismáticas · Colección Superprémium (español) (Español)",
              "Super Premium Collection Evoluciones Prismáticas",
              "Super Premium Collection Prismatic Evolutions y Evoluciones Prismáticas (Español)",
              "SUPER PREMIUM COLLECTION EVOLUCIONES PRISMÁTICAS SPC POKEMON (ESPAÑOL)",
              "Eevee SPC Prismatic Evolutions"]
    offers = [listing(t, str(i), set="sv08.5", price=179.95 + i * 8) for i, t in enumerate(titles)]
    offers += [dict(offers[0], url="case", title="Case 4 Cajas " + titles[0]),
               dict(offers[0], url="damaged", title=titles[0] + " dañada"),
               dict(offers[0], url="english", lang="en"),
               dict(offers[0], url="https://www.pokemillon.com/products/super-prismatic?variant=55145905389891", price=19.9)]
    groups = group_offers(offers)
    assert sorted(len(g["offers"]) for g in groups) == [1, 1, 1, 6]
    assert groups[0]["best"] == 179.95


def test_non_pokemon_in_mixed_shop_and_collection_displays():
    for title in ["Bushiroad Booster Box 20 Sobres", "Panini 24 Sobres Adrenalyn FIFA 365",
                  "Weiß Schwarz Booster Box", "Eevee Display Blind Box"]:
        assert not is_pokemon_tcg(title, pokemon_only=True)
    assert product_type("Premium Giratina Card Display (2 Sobres)") == "collection"


def test_shopify_pack_price_does_not_replace_booster_box():
    p = {"title": "Caja 30 Sobres Dynamax Clash - Flame (CS1bC)", "product_type": "Booster Box",
         "handle": "flame", "options": [{"name": "Formato"}],
         "variants": [{"id": 11, "option1": "Sobre Chino", "price": "3.90", "available": True},
                      {"id": 12, "option1": "Caja 30 Sobres Chino", "price": "99.90", "available": False}]}
    pack, box = parse_shopify({"products": [p]}, "https://example.org")
    assert product_type(pack["title"], product_type(pack["hint"])) == "pack"
    assert product_type(box["title"]) == "booster_box"
    assert pack["available"] and not box["available"] and box["price"] == 99.90
    assert pack["url"].endswith("variant=11") and box["url"].endswith("variant=12")
    assert language(pack["title"]) == language(box["title"]) == "zh"


def test_premium_single_is_not_a_two_or_four_box_lot():
    base = "Super Premium Evoluciones Prismáticas"
    offers = [listing(prefix + base, str(i), set="sv08.5", price=price) for i, (prefix, price) in
              enumerate([("", 190), ("Pack 2 ", 355), ("Case 4 Cajas ", 760)])]
    groups = group_offers(offers)
    assert len(groups) == 3
    assert {g["name"] for g in groups} == {
        "Evoluciones Prismáticas · Colección Superprémium (1 caja)",
        "Lote de 2 cajas · Evoluciones Prismáticas Superprémium",
        "Lote de 4 cajas · Evoluciones Prismáticas Superprémium",
    }


def test_bilingual_titles_across_sections(monkeypatch):
    import common
    monkeypatch.setattr(common, "set_aliases", lambda: {"sv08.5": [" evoluciones prismaticas ", " prismatic evolutions "]})
    for kind, label in [("blister", "Blíster"), ("tin", "Mini Lata"), ("deck", "Mazo"),
                        ("collection", "Colección"), ("other", "Estuche")]:
        a = listing(label + " Eevee Evoluciones Prismáticas Español", "a", type=kind, set="sv08.5")
        b = listing("Prismatic Evolutions " + label + " Eevee ES", "b", type=kind, set="sv08.5")
        c = dict(b, lang="en", url="c")
        assert len(group_offers([a, b, c], threshold=0.95)) == 2, kind


def test_sold_out_premium_stays_inside_the_live_listing():
    old = listing("Pokémon TCG: Prismatic Evolutions Super-Premium Collection (Español)", "old",
                  price=66, available=False, set="sv08.5")
    for title in ("Colección Superprémium Evoluciones Prismáticas", "Super Premium Prismatic Evolutions"):
        live = listing(title, "now", price=179.95, set="sv08.5")
        groups = group_offers([old, live])
        assert len(groups) == 1 and groups[0]["best"] == 179.95
        assert groups[0]["offers"] == [live, old]


def test_anniversary_mini_tins_in_one_listing():
    names = ["Minilata Celebración 30.º Aniversario", "Mini Lata Celebraciones 30 Aniversario | Celebrations 30th (Español)",
             "Pokémon 30th Celebration Mini Tin", "Pokémon 30 Aniversario - Mini latas (Español)",
             "POKEMON TCG 30th Mini Tins ESPAÑOL", "Pokemon Celebración 30Th Aniversario Latas (Español)",
             "Pokémon 30.º Aniversario – Minilata con 2 sobres en español"]
    offers = [listing(t, str(i), set="30th", price=18.8 + i) for i, t in enumerate(names)]
    for name in ("Caja 10 Mini Latas", "Pack de 2 minilatas", "Minilata Pikachu", "Sylveon ex Tin", "Minilata dañada"):
        offers.append(listing(name, name, set="30th", price=22))
    offers.append(dict(offers[0], url="uk", lang="en"))
    groups = group_offers(offers)
    assert len(groups) == 7
    assert groups[0]["stores"] == 7 and groups[0]["best"] == 18.8
    assert "1 unidad" in groups[0]["name"]


def test_anniversary_boxes_and_numbered_series():
    names = ["30 Aniversario ex Box Pokémon TCG", "Colección Sylveon o Greninja ex 30º Aniversario",
             "Caja Greninja ex", "Caja Sylveon ex", "Pack 2 cajas Sylveon y Greninja ex",
             "First Partner Illustration Collection Series 1", "First Partner Illustration Collection Series 2",
             "Pokémon TCG 30th First Partner Illustration Collection Serie 2",
             "30th Poster Collection", "Colección con póster 30 Aniversario (Articuno, Zapdos y Moltres)"]
    groups = group_offers([listing(t, str(i), set="30th") for i, t in enumerate(names)])
    assert sorted(sorted(o["url"] for o in g["offers"]) for g in groups) == [
        ["0", "1"], ["2"], ["3"], ["4"], ["5"], ["6", "7"], ["8", "9"]]


def test_barcode_check_and_compatible_groups():
    from common import gtin_fields
    assert gtin_fields({"barcode": "4006381333931"}) == {"gtin": "04006381333931"}
    assert gtin_fields({"gtin13": "4006381333930"}) == {}
    assert gtin_fields({"sku": "4006381333931"}) == {}
    a = listing("Colección Aventura", "a", gtin="04006381333931")
    b = listing("Caja de regalo", "b", gtin="04006381333931")
    c = dict(a, url="c", gtin="05901234123457")
    assert len(group_offers([a, b])) == 1
    assert len(group_offers([a, c])) == 2
    assert len(group_offers([a, dict(b, lang="en")])) == 2


def test_mini_tin_options_retain_variant_image_link_and_price():
    p = {"title": "30th Mini Tins", "handle": "mini", "options": [{"name": "Modelo"}],
         "variants": [{"id": i, "price": str(price), "option1": model, "available": True,
                       "featured_image": {"src": f"{i}.jpg"}}
                      for i, (model, price) in enumerate([("Pikachu (Day)", 20), ("Pikachu (Night)", 25),
                                                         ("Display de 10", 199), ("Aleatorio", 19)], 1)]}
    items = parse_shopify({"products": [p]}, "https://shop.example")
    assert len(items) == 4 and len({o["url"] for o in items}) == 4
    assert items[1]["image"] == "2.jpg" and items[1]["price"] == 25
    groups = group_offers([dict(o, set="30th", lang="es", store="s", type="tin") for o in items])
    assert len(groups) == 4
    assert any("10 minilatas" in g["name"] and g["best"] == 199 for g in groups)


def test_tin_five_packs_keep_colours_and_no_merging_with_contents():
    offers = [listing(t, str(i), set="30th", price=25) for i, t in enumerate([
        "30 Aniversario 5 Pack Mini Tin Morado", "30 Aniversario 5 Pack Mini Tin Verde",
        "Minilata con 2 sobres", "Pack de 2 minilatas", "10 Mini Tins Display", "30th Mini Tins CASE"])]
    assert len(group_offers(offers)) == 6


def test_shop_feeds_keep_valid_global_codes():
    code = "4006381333931"
    shop = parse_shopify({"products": [{"title": "ETB", "handle": "x",
                                       "variants": [{"price": 55, "barcode": code}]}]}, "https://shop.example")
    woo = parse_woocommerce([{"name": "ETB", "prices": {"price": "5500"}, "global_unique_id": code}])
    page = '<script type="application/ld+json">{"@type":"Product","gtin13":"4006381333931","offers":{"price":55}}</script>'
    assert [o["gtin"] for o in shop + woo + parse_jsonld(page, "url")] == ["04006381333931"] * 3


def test_display_parent_does_not_turn_selected_tin_into_ten():
    p = {"title": "30th Mini Tin Display (10 Mini Tins)", "handle": "mini",
         "variants": [{"id": 1, "option1": "Pikachu", "price": "16.95", "available": True},
                      {"id": 2, "option1": "Display de 10", "price": "209", "available": False}]}
    offers = parse_shopify({"products": [p]}, "https://shop.example")
    assert "Display" not in offers[0]["title"] and "10" not in offers[0]["title"]
    groups = group_offers([dict(o, set="30th", lang="es", store="s", type="tin") for o in offers])
    assert len(groups) == 2 and groups[1]["best"] is None
    assert "10 minilatas" in groups[1]["name"]


def test_cartadia_models_merge_with_day_night_aliases_and_keep_links():
    p = {"title": "Colección Ultra Premium Celebración 30 Aniversario - Español",
         "handle": "upc", "options": [{"name": "Diseño"}],
         "variants": [{"id": i, "price": "379.90", "option1": model, "available": True,
                       "featured_image": {"src": f"{i}.jpg"}}
                      for i, model in enumerate(["Umbreon EX", "Espeon EX"], 1)]}
    items = parse_shopify({"products": [p]}, "https://cartadia.com")
    offers = [dict(o, set="30th", lang="es", store="cartadia", type="upc") for o in items]
    for i, title in enumerate(["Ultra Premium Espeon", "Ultraprémium Día", "Ultra Premium Día Espeon ex",
                               "UPC Umbreon", "Ultra-Premium Collection Night", "Ultraprémium Noche"]):
        offers.append(listing("30 Aniversario " + title, str(i), set="30th", price=400))
    groups = group_offers(offers)
    assert len(groups) == 2
    for g in groups:
        day = "Día" in g["name"]
        assert ("Espeon" if day else "Noche (Umbreon") in g["name"]
        assert g["stores"] == 4 and g["best"] == 379.9
        first = g["offers"][0]
        assert first["url"].endswith("?variant=2" if day else "?variant=1")
        assert first["image"] == ("2.jpg" if day else "1.jpg")


def test_anniversary_deck_aliases_do_not_leak_into_other_formats():
    names = ["Victini", "Espeon ex", "Zeraora", "Umbreon ex", ""]
    offers = [listing("30th Battle Deck " + t, t, set="30th") for t in names]
    groups = group_offers(offers)
    assert sorted(g["stores"] for g in groups) == [1, 2, 2]
    assert any("por confirmar" in g["name"] and g["stores"] == 1 for g in groups)
    assert len(group_offers([dict(o, set="sv1") for o in offers])) == 5
    names = ["Espeon", "Noche", "Día dañada", "Día y Noche", "Día x2", "Victini", ""]
    assert len(group_offers([listing("30th UPC " + t, t, set="30th") for t in names])) == 7


def test_shopify_model_stock_is_not_shared_between_options():
    for parent, models in [("Caja ex Sylveon o Greninja", ["Sylveon", "Greninja"]),
                           ("Battle Deck", ["Espeon", "Umbreon"]), ("UPC Día/Noche", ["Día", "Noche"]),
                           ("ETB", ["Koraidon", "Miraidon"]), ("Blister", ["Pikachu", "Eevee"])]:
        p = {"title": parent, "handle": "x", "options": ["Idioma", "Diseño"],
             "variants": [{"id": i, "option1": "Español", "option2": model, "price": 30+i, "available": bool(i)}
                          for i, model in enumerate(models)]}
        items = parse_shopify({"products": [p]}, "https://shop.example")
        groups = group_offers([dict(o, set="30th", lang="es", store="s", type=product_type(parent)) for o in items])
        assert [g["best"] for g in groups] == [31, None], parent
        assert models[0] not in groups[0]["offers"][0]["title"]


def test_real_options_resolve_and_without_changing_parent_packs_or_language():
    p = {"title": "30th Battle Deck Espeon y Umbreon ES", "handle": "deck",
         "variants": [{"id": i, "price": price, "option1": model, "option2": size, "available": True}
                      for i, (model, size, price) in enumerate([
                          ("Espeon", "Unidad", 39), ("Umbreon", "Unidad", 45),
                          ("Espeon", "x2", 75), ("Espeon", "x3", 110)])]}
    items = parse_shopify({"products": [p]}, "https://shop.example")
    assert len(items) == 4 and all(language(o["title"]) == "es" for o in items)
    assert "Umbreon" not in items[0]["title"] and "Espeon" not in items[1]["title"]
    groups = group_offers([dict(o, set="30th", lang="es", store="s", type="deck") for o in items])
    assert sorted(g["best"] for g in groups) == [39, 45, 75, 110]
    p["variants"] = [{"price": 80, "option1": "Espeon y Umbreon", "available": True}]
    assert "Espeon y Umbreon" in parse_shopify({"products": [p]}, "https://shop.example")[0]["title"]


def test_membership_banner_does_not_create_a_second_product_or_change_price():
    banner = '<p style="color: red"><u>Precio PRO: 14.99€</u></p>'
    title = "Battle Deck Melmetal V – Pokemon GO – Español"
    offers = [listing(banner + prefix + title, str(i), store="pokebank", price=19.99)
              for i, prefix in enumerate(["", "PRO SIN LÍMITES – "])]
    group, = group_offers(offers)
    assert group["stores"] == 1 and group["name"] == title and group["best"] == 19.99
    assert len(group["offers"]) == 2


def test_factory_cards_five_formats_are_not_one_box():
    values = [("Caja sobres", 184), ("Bundle 6 sobres", 39), ("ETB caja Entrenador Pokemon", 60),
              ("Blister Caos Creciente 3 sobres", 16), ("Sobre Caos Creciente español", 6)]
    p = {"title": "POKEMON - Caos Creciente - Español", "handle": "x", "options": ["Producto"],
         "variants": [{"id": i, "price": price, "option1": label, "available": i != 0}
                      for i, (label, price) in enumerate(values)]}
    items = parse_shopify({"products": [p]}, "https://factorycardstcg.com")
    assert len(items) == 5
    assert {product_type(o["title"]): o["price"] for o in items} == {
        "booster_box": 184, "etb": 60, "pack": 6, "bundle": 39, "blister": 16}
    assert not items[0]["available"] and items[2]["url"].endswith("?variant=2")
    assert "3 sobres" in items[3]["title"]


def test_supercollectors_woocommerce_parent_minimum_never_prices_the_box():
    parent = {"name": "Pokémon Caos Creciente – Booster Box (Español)", "id": 100,
              "permalink": "https://example.org/product", "prices": {"price": "690"},
              "variations": [{"id": i, "attributes": [{"value": label}]} for i, label in [(1, "Pack"), (2, "Box")]]}
    assert parse_woocommerce([parent]) == []
    children = {i: {"id": i, "parent": 100, "prices": {"price": price}, "is_in_stock": i == 1,
                    "permalink": f"https://example.org/product?attribute={i}"} for i, price in [(1, "690"), (2, "18990")]}
    pack, box = parse_woocommerce([parent], children)
    assert product_type(pack["title"]) == "pack" and pack["price"] == 6.9 and pack["available"]
    assert product_type(box["title"]) == "booster_box" and box["price"] == 189.9 and not box["available"]


def test_blister_quantity_promo_and_set_are_independent():
    names = ["Blister 3 Sobre", "Blister 3 sobres Carto Promo Chamaleon", "3-Pack Blister Charmeleon",
             "1 Blister – 3 Sobres + Pegatina", "BLISTER SOBRE", "Blíster individual", "Blister 1 sobre"]
    offers = [listing(t + " Caos Creciente", str(i), set="me04", price=16 if i < 4 else 6)
              for i, t in enumerate(names)]
    groups = group_offers(offers)
    assert sorted(g["stores"] for g in groups) == [3, 4]
    assert "Charmeleon" in groups[0]["name"]
    assert len(group_offers([listing("Fuegos Fantasmales Blister 3 sobres " + t, t, set="me02")
                             for t in ("Sneasel", "Weavile", "")])) == 3
    assert len(group_offers([listing("Blister 3 sobres " + t, t, set="sv3")
                             for t in ("Eevee", "Pikachu", "Pikachu dañado", "Premium Pikachu")])) == 4


def test_anniversary_stickers_eevee_and_loose_packs():
    names = ["Blister 2 sobres", "Blister con moneda Eevee", "Tech Sticker 3 sobres",
             "Colección con pegatinas Exeggutor de Alola y Lucario", "Tech Sticker Lucario",
             "Tech Sticker Exeggutor", "Tech Sticker Exeggutor + Lucario"]
    groups = group_offers([listing(t + " 30 Aniversario", t, set="30th") for t in names])
    assert sorted(g["stores"] for g in groups) == [1, 1, 1, 2, 2]
    assert product_type("3 sobres Pokémon 30 aniversario español") == "bundle"
    title = "Blister cartas Special Collection Fuegos Fantasmales Pokemon español - Día de Pokémon 2026"
    assert product_type(title) == "collection"
    from common import SetIndex
    assert SetIndex([{"id": "30th"}, {"id": "me02", "es": "Fuegos Fantasmales"}]).match(title)["id"] == "30th"


def test_loose_packs_never_join_a_booster_bundle_and_half_boxes_keep_their_size():
    for titles in [("3 sobres Pokémon 30 aniversario español", "30 Aniversario Booster Bundle"),
                   ("Booster Box 18 sobres", "Booster Box")]:
        offers = [listing(t, str(i), set="me04") for i, t in enumerate(titles)]
        assert len(group_offers(offers)) == 2
    for model in ("Weavile", "Sneasel"):
        offers = [listing("Blisters Fuegos Fantasmales " + suffix + model, suffix, set="me02")
                  for suffix in ("3 sobres ", "")]
        assert len(group_offers(offers)) == 1
    assert parse_woocommerce([{"name": "Booster Box", "prices": {"price": "690", "price_range": {
        "min_amount": "690", "max_amount": "18990"}}}]) == []


def test_selector_sizes_and_unambiguous_description():
    box = {"title": "Booster Box Caos Creciente", "handle": "box",
           "variants": [{"id": n, "price": n*5, "option1": f"Caja de {n} sobres"} for n in (18, 36)]}
    blister = {"title": "Blíster Caos Creciente ES", "body_html": "<p>3 sobres de mejora</p>",
               "handle": "blister", "variants": [{"price": 16}]}
    items = parse_shopify({"products": [box, blister]}, "https://shop.example")
    assert len(items) == 3 and "18 sobres" in items[0]["title"] and "36 sobres" in items[1]["title"]
    assert "3 sobres" in items[2]["title"] and language(items[2]["title"]) == "es"
    blister["body_html"] += "<p>1 sobre</p>"
    assert parse_shopify({"products": [blister]}, "https://shop.example")[0]["title"] == blister["title"]
