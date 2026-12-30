"""Offline regression tests for the catalogue and its visual safety gates."""
from io import BytesIO
from pathlib import Path
import sys
import pytest
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from common import group_offers
from maestro import build
from visual import fingerprint, distance, photo_id, read_labels, collect


def product(name, store, price=20, **fields):
    return dict({"store": store, "title": name, "url": "https://shop/" + store,
                 "image": "https://photos/" + store, "type": "blister", "lang": "es",
                 "price": price, "available": True, "set": "me02"}, **fields)


def picture(size=240):
    im = Image.new("RGB", (size, size), "white")
    d = ImageDraw.Draw(im)
    d.rectangle((size//4, size//5, 3*size//4, 4*size//5), fill="red")
    d.ellipse((size//3, size//4, size//2, size//2), fill="blue")
    buf = BytesIO()
    im.save(buf, "JPEG")
    return buf.getvalue()


def test_real_pixels_and_ocr_filter():
    a, photo = fingerprint(picture())
    b, _ = fingerprint(picture(480))
    assert distance(a, b) <= 6
    def engine(image, **kwargs):
        return [[None, "BOOSTER BUNDLE", .98], [None, "Lucario", .2]], None
    assert read_labels(photo, engine) == ["booster bundle"]
    with pytest.raises(ValueError):
        fingerprint(picture(32))


def test_cache_no_repeat(monkeypatch):
    calls = []
    monkeypatch.setattr("visual.download", lambda url: calls.append(url) or picture())
    groups = group_offers([product("Blister Weavile", "one")])
    cache = {}
    for _ in range(2):
        collect(groups, cache, ocr_limit=0)
    assert len(calls) == 1 and len(cache) == 1


def test_identical_image_cannot_bridge_variants():
    for field in [dict(lang="en"), dict(set="me03"), dict(title="Blister 3 sobres Sneasel"),
                  dict(title="Blister 3 sobres Weavile dañado"), dict(title="Blister 1 sobre Weavile"),
                  dict(type="tin"), dict(gtin="different")]:
        offers = [product("Blister 3 sobres Weavile", "one", gtin="one"),
                  product("Blister 3 sobres Weavile", "two", **field)]
        cache = {photo_id(o["image"]): fingerprint(picture())[0] for o in offers}
        groups, _ = build(group_offers(offers, profiles=True), [], cache, {}, {})
        assert len(groups) == 2, field


def test_confirmed_visual_match_retains_offers_and_key():
    # Simulate previously split source records with reordered marketing words.
    offers = [product("Blister 3 sobres Weavile", "one"), product("Pokémon Weavile 3 sobres Blister", "two")]
    groups = [group_offers([o], profiles=True)[0] for o in offers]
    photos = {photo_id(o["image"]): fingerprint(picture())[0] for o in offers}
    result, master = build(groups, [{"key": "old", "offers": offers}], photos, {}, {})
    assert len(result) == 1 and result[0]["stores"] == 2 and result[0]["key"] == "old"
    assert master["review"][0]["merged"]
    changed = [product("Blister 3 sobres Weavile ESP", "new")]
    result, _ = build(group_offers(changed, profiles=True), [], {}, master["signatures"], {})
    assert result[0]["key"] == "old"


def test_abnormal_price_is_inspectable_but_not_best():
    offers = [product("ETB", str(i), price, type="etb") for i, price in enumerate([5, 55, 60, 59])]
    group = group_offers(offers[1:], profiles=True)[0]
    group["offers"].append(offers[0])
    groups, _ = build([group], [], {}, {}, {})
    assert groups[0]["best"] == 55 and offers[0]["priceReview"]


def test_split_price_outlier_and_old_key_aliases():
    offers = [product("ETB", str(i), price, type="etb") for i, price in enumerate([5, 55, 60, 59])]
    offers[0]["title"] = "ETB oferta"
    previous = [{"key": "old1", "offers": offers[1:3]}, {"key": "old2", "offers": offers[3:]}]
    groups, _ = build(group_offers(offers, profiles=True), previous, {}, {}, {})
    assert len(groups) == 2
    assert next(g for g in groups if g["key"] == "old1")["aliases"] == ["old2"]
    assert offers[0]["priceReview"] and {g["best"] for g in groups} == {None, 55}


def test_real_visual_review_volume_seel_and_fun_pack():
    from common import product_type, is_pokemon_tcg
    assert not is_pokemon_tcg("Pokémon Escarlata y Púrpura 02", True)
    assert is_pokemon_tcg("Pokémon MiniLata Escarlata y Púrpura", True)
    assert product_type("Half Booster Dominio Delta | Español | POKÉMON") == "booster_box"
    assert product_type("Sobres Caos Creciente | Español") == "pack"
    assert product_type("Sobres emblistados Dominio Delta") == "blister"
    offers = [product("Blíster Seel Dominio Delta ESP | Pokémon TCG", "a", set="me06",
                      url="https://miceliongames.com/juegos/juegos-tcg/pokemon/blister-seel-dominio-delta-esp-pokemon-tcg/"),
              product("Blíster 3 sobres Dominio Delta Seel", "b", set="me06")]
    assert len(group_offers(offers)) == 1
    packs = [product("Sobre 3 Cartas Fuegos Fantasmales Fun Pack", "a", type="pack"),
             product("Sobre Fuegos Fantasmales", "b", type="pack")]
    assert len(group_offers(packs)) == 2


def test_otakuya_case_and_elius_pack_box():
    from common import parse_shopify, parse_woocommerce
    listing = {"title": "Blister 3 sobres Oscuridad Absoluta Pokemon español", "handle": "x",
               "variants": [{"id": 1, "option1": "1 Unidad", "price": "18", "available": False},
                            {"id": 2, "option1": "Case de 24 unidades", "price": "699.99", "available": True}]}
    unit, case = parse_shopify({"products": [listing]}, "https://tcg.otakuya.es")
    assert not unit["available"] and case["available"] and "24 unidades" in case["title"]
    assert unit["url"] != case["url"]
    parent = {"name": "Sobres Pokemon Megaevolucion Caos Creciente", "prices": {"price": "23400"},
              "variations": [{"id": 1, "attributes": [{"value": "Sobre"}]},
                             {"id": 2, "attributes": [{"value": "Caja 36 sobres"}]}]}
    assert parse_woocommerce([parent]) == []


def test_reviewed_pokebank_retail_price_only_joins_same_art_and_content():
    rows = [product("Blister 3 Pack Oscuridad Absoluta", "other", 14.95, set="me05"),
            product("Blister 3 sobres – Oscuridad Absoluta – Español – Pokemon", "pb", 64.99,
                    set="me05", gtin="00196214142442")]
    cache = {photo_id(o["image"]): fingerprint(picture())[0] for o in rows}
    initial = group_offers(rows, profiles=True)
    assert len(initial) == 2
    merged, _ = build(initial, [], cache, {}, {})
    assert len(merged) == 1 and merged[0]["best"] == 14.95 and merged[0]["visualMatch"]
    assert {o["price"] for o in merged[0]["offers"]} == {14.95, 64.99}


def test_box_units_and_pack_count_do_not_collide():
    from common import is_pokemon_tcg
    rows = [product(t, str(i), 180, set="me05", type="booster_box") for i, t in enumerate(
        ["1 Booster Box Oscuridad Absoluta", "Caja 36 sobres Oscuridad Absoluta", "Half Booster Oscuridad Absoluta",
         "Booster Box 18 sobres Oscuridad Absoluta", "Caja de sobres Oscuridad Absoluta"])]
    assert sorted(g["stores"] for g in group_offers(rows)) == [2, 3]
    assert is_pokemon_tcg("Elite Trainer Box Escarlata y Púrpura", True)
    assert is_pokemon_tcg("Build & Battle Escarlata y Púrpura", True)
    assert not is_pokemon_tcg("Pokémon 05 Oro, Plata y Cristal 01", True)
