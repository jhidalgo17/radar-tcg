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
