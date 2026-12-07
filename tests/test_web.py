"""End-to-end test of the web with fixture data (headless Chromium, no real store data)."""
import functools
import http.server
import json
import shutil
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "tests" / "out"

PRECIOS = {
    "actualizado": "2026-12-07T22:00:00+00:00",
    "tiendas": {"s1": {"nombre": "Tienda Uno", "tipo": "tcg", "ok": True, "metodo": "shopify", "productos": 3},
                "amazon": {"nombre": "Amazon.es", "tipo": "big", "ok": False, "error": "bloqueada (captcha o anti-bots)"}},
    "grupos": [
        {"key": "etb-es-mega", "name": "Pokémon Megaevolución Caja de Entrenador Élite (Español)", "type": "etb", "lang": "es",
         "best": 54.5, "stores": 2, "offers": [
             {"title": "ETB Mega ES", "price": 54.5, "available": True, "url": "https://a.es/1", "store": "s1", "image": None},
             {"title": "ETB Mega ES", "price": 59.95, "available": True, "url": "https://b.es/1", "store": "s2", "image": None}]},
        {"key": "etb-en-mega", "name": "Pokemon Mega Evolution Elite Trainer Box English", "type": "etb", "lang": "en",
         "best": 50.0, "stores": 1, "offers": [
             {"title": "ETB EN", "price": 50.0, "available": True, "url": "https://a.es/2", "store": "s1", "image": None}]},
        {"key": "bb-es-mega", "name": "Pokémon Megaevolución Caja de 36 sobres", "type": "booster_box", "lang": "es",
         "best": None, "stores": 1, "offers": [
             {"title": "BB", "price": 160.0, "available": False, "url": "https://a.es/3", "store": "s1", "image": None}]},
    ],
}
TIENDAS = {"actualizado": "2026-12-07", "tiendas": [
    {"id": "a", "nombre": "Gameria", "lat": 41.3925, "lon": 2.1795, "categoria": "especializada", "direccion": "Ausiàs Marc 52",
     "web": "", "torneos": {"tcg": True}, "cp": None, "verificado": "Limitless"},
    {"id": "b", "nombre": "Cadena Centro", "lat": 41.3870, "lon": 2.1700, "categoria": "cadena", "direccion": "", "web": "",
     "torneos": {}, "cp": None},
    {"id": "c", "nombre": "Tienda Lejana", "lat": 41.60, "lon": 2.30, "categoria": "especializada", "direccion": "", "web": "",
     "torneos": {"vgc": True}, "cp": True},
]}


@pytest.fixture(scope="module")
def site():
    if OUT.exists():
        shutil.rmtree(OUT)
    shutil.copytree(ROOT / "docs", OUT)
    (OUT / "data" / "precios.json").write_text(json.dumps(PRECIOS), encoding="utf-8")
    (OUT / "data" / "tiendas.json").write_text(json.dumps(TIENDAS), encoding="utf-8")
    (OUT / "data" / "historial.json").write_text(json.dumps({"etb-es-mega": [["2026-12-01", 62.0], ["2026-12-07", 54.5]]}))
    (OUT / "data" / "cambios.json").write_text(json.dumps({"cambios": [{"key": "etb-es-mega", "tipo": "bajada", "antes": 62.0, "precio": 54.5}]}))
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(OUT))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}/"
    server.shutdown()


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_flow(site, scheme):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 390, "height": 844}, color_scheme=scheme)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(site)
        page.wait_for_selector(".card.prod")
        # Spanish + in stock by default: only the Spanish ETB
        assert page.locator(".card.prod").count() == 1
        assert "54,50" in page.locator(".card.prod .price b").inner_text()
        page.select_option("#fLang", "")
        assert page.locator(".card.prod").count() == 2
        page.uncheck("#fStock")
        assert page.locator(".card.prod").count() == 3
        page.fill("#q", "36 sobres")
        assert page.locator(".card.prod").count() == 1
        assert "Agotado" in page.locator(".card.prod").inner_text()
        page.fill("#q", "")
        page.select_option("#fLang", "es")
        # offers + history
        page.locator(".card.prod").first.locator("[data-toggle]").click()
        assert page.locator(".card.prod").first.locator(".offer").count() == 2
        assert page.locator(".spark svg").count() == 1
        # store status shows the blocked store
        assert "bloqueada" in page.locator("#storeStatus").text_content()
        # create alert
        page.locator(".card.prod").first.locator(".bell").click()
        page.fill("#adPrice", "55")
        page.click("#alertForm button[value=ok]")
        page.wait_for_function("document.querySelector('#alertCount').textContent === '1'", timeout=3000)
        page.click("[data-tab=alertas]")
        assert "Se cumple" in page.locator("#alertList").inner_text()
        href = page.locator("#alertList a.btn").get_attribute("href")
        assert "template=alerta.yml" in href and "clave=etb-es-mega" in href and "precio=55" in href
        assert "Baja de precio" in page.locator("#changes").inner_text()
        # map list (works even if Leaflet's CDN is unreachable)
        page.click("[data-tab=mapa]")
        page.wait_for_selector(".card.store")
        names = page.locator(".card.store h3").all_inner_texts()
        assert names == ["Gameria", "Cadena Centro"]
        page.click("[data-f=tcg]")
        assert page.locator(".card.store h3").all_inner_texts() == ["Gameria"]
        page.click("[data-f=tcg]")
        page.select_option("#radius", "100")
        page.click("[data-f=cp]")
        assert page.locator(".card.store h3").all_inner_texts() == ["Tienda Lejana"]
        assert "google.com/maps/dir" in page.locator(".card.store a.btn.primary").get_attribute("href")
        page.screenshot(path=str(OUT / f"shot-{scheme}.png"), full_page=True)
        assert not errors, errors
        browser.close()
