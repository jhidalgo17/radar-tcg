"""End-to-end tests of the web, one per kind of user (headless Chromium, fixture data)."""
import datetime as dt
import functools
import http.server
import json
import shutil
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "tests" / "out"
NOW = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
iso = lambda **kw: (NOW - dt.timedelta(**kw)).isoformat()  # noqa: E731
PIXEL = "data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7"

SETS = {
    "me06": {"id": "me06", "es": "Dominio Delta", "en": "Delta Reign", "serie": "me", "serie_es": "Megaevolución",
             "serie_en": "Mega Evolution", "logo_es": PIXEL, "logo_en": PIXEL, "order": 10},
    "me01": {"id": "me01", "es": "Megaevolución", "en": "Mega Evolution", "serie": "me", "serie_es": "Megaevolución",
             "serie_en": "Mega Evolution", "logo_es": PIXEL, "logo_en": PIXEL, "order": 5},
    "SV5a": {"id": "SV5a", "ja": "クリムゾンヘイズ", "serie": "ja", "serie_es": "Japón", "serie_en": "Japan", "order": 3},
}


def offer(store, price, avail=True, image="https://broken.invalid/x.jpg", url=None):
    return {"title": "t", "price": price, "available": avail, "url": url or f"https://{store}.es/{price}", "store": store, "image": image}


GROUPS = [
    {"key": "etb-es-me06", "name": "Pokémon Megaevolución Dominio Delta Caja de Entrenador Élite (Español)", "type": "etb", "lang": "es",
     "set": "me06", "best": 54.5, "stores": 2, "visto": iso(days=1), "repuesto": iso(hours=2),
     "offers": [offer("uno", 54.5), offer("dos", 64.95)]},
    {"key": "etb-en-me06", "name": "Pokemon Delta Reign Elite Trainer Box (Inglés)", "type": "etb", "lang": "en",
     "set": "me06", "best": 50.0, "stores": 1, "visto": iso(days=9), "offers": [offer("uno", 50.0, image=None)]},
    {"key": "bb-es-me01", "name": "Pokémon Megaevolución Caja de 36 sobres (Español)", "type": "booster_box", "lang": "es",
     "set": "me01", "best": None, "stores": 1, "visto": iso(days=9), "offers": [offer("uno", 160.0, avail=False)]},
    {"key": "pack-ja-sv5a", "name": "Pokémon TCG Crimson Haze (SV5a) Booster Pack (Japonés)", "type": "pack", "lang": "ja",
     "set": "SV5a", "best": 3.0, "stores": 1, "visto": iso(days=9), "offers": [offer("dos", 3.0)]},
    {"key": "tin-ko-x", "name": "Pokémon Lata (Coreano)", "type": "tin", "lang": "ko", "set": None, "best": 12.0, "stores": 1,
     "visto": iso(days=9), "offers": [offer("dos", 12.0)]},
]
PRECIOS = {
    "tiendas": {"uno": {"nombre": "Tienda Uno", "tipo": "tcg", "url": "https://uno.es", "ok": True, "productos": 4},
                "dos": {"nombre": "Tienda Dos", "tipo": "tcg", "url": "https://dos.es", "ok": True, "productos": 3},
                "amazon": {"nombre": "Amazon.es", "tipo": "big", "url": "https://www.amazon.es", "ok": False, "error": "HTTP 503"}},
    "sets": SETS, "grupos": GROUPS,
}
CAMBIOS = {"ultimos": 2, "cambios": [
    {"key": "etb-es-me06", "tienda": "uno", "url": "https://uno.es/54.5", "tipo": "reposicion", "precio": 54.5, "fecha": iso(hours=2)},
    {"key": "etb-en-me06", "tienda": "uno", "url": "https://uno.es/50.0", "tipo": "bajada", "antes": 59.0, "precio": 50.0, "fecha": iso(hours=3)},
    {"key": "pack-ja-sv5a", "tienda": "dos", "url": "https://dos.es/3.0", "tipo": "nuevo", "precio": 3.0, "fecha": iso(hours=5)}]}
HIST = {"etb-es-me06": [["2026-12-01", 62.0], ["2026-12-05", 58.0], ["2026-12-07", 54.5]]}
ENVIOS = {"tiendas": {"uno": {"gratis": 100, "coste": 12.0, "fuente": "https://uno.es/envios", "texto": "Envío gratis desde 100 €"},
                      "dos": {"gratis": 60, "coste": 3.0, "fuente": "https://dos.es/envios"}}}
SETS_FILE = {"sets": [{"id": "sv03", "serie": "sv", "abbr": ["OBF"]}, {"id": "sv01", "serie": "sv", "abbr": ["SVI"]}]}
TIENDAS = {"tiendas": [
    {"id": "a", "recogida": "Confirmar antes de ir", "nombre": "Gameria", "lat": 41.3925, "lon": 2.1795, "categoria": "especializada", "direccion": "Ausiàs Marc 52",
     "web": "", "torneos": {"tcg": True}, "cp": None, "verificado": "Limitless"},
    {"id": "b", "nombre": "Cadena Centro", "lat": 41.3870, "lon": 2.1700, "categoria": "cadena", "direccion": "", "web": "", "torneos": {}, "cp": None},
    {"id": "c", "nombre": "Tienda Lejana", "lat": 41.60, "lon": 2.30, "categoria": "especializada", "direccion": "", "web": "",
     "torneos": {"vgc": True}, "cp": True}]}


def build(folder, with_data=True):
    if folder.exists():
        shutil.rmtree(folder)
    shutil.copytree(ROOT / "docs", folder)
    if with_data:
        for name, data in {"precios": PRECIOS, "tiendas": TIENDAS, "historial": HIST, "cambios": CAMBIOS,
                           "estado": {"actualizado": iso(minutes=7)}, "envios": ENVIOS, "sets": SETS_FILE}.items():
            (folder / "data" / f"{name}.json").write_text(json.dumps(data), encoding="utf-8")
    else:
        for f in (folder / "data").glob("*.json"):
            f.unlink()


def serve(folder):
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass
    handler = functools.partial(Quiet, directory=str(folder))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}/"


@pytest.fixture(scope="module")
def site():
    build(OUT / "full")
    server, url = serve(OUT / "full")
    yield url
    server.shutdown()


@pytest.fixture(scope="module")
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def new_page(browser, url, scheme="light", geo=False):
    opts = {"viewport": {"width": 390, "height": 844}, "color_scheme": scheme}
    if geo:
        opts.update(permissions=["geolocation"], geolocation={"latitude": 41.39, "longitude": 2.18})
    page = browser.new_context(**opts).new_page()
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    # offline: only the local site and data: URLs (external images, CDN and favicons fail like a bad network)
    page.route("**/*", lambda r: r.continue_() if r.request.url.startswith(url) or r.request.url.startswith("data:") else r.abort())
    page.goto(url)
    return page


def names(page):
    page.wait_for_timeout(60)
    return page.locator(".tile h3").all_inner_texts()


def test_collector_spanish_default(site, browser):
    """Spanish collector: Spanish by default, picks a set with logos, opens a product, creates an alert."""
    page = new_page(browser, site)
    page.wait_for_selector(".tile")
    assert names(page) == ["Pokémon Megaevolución Dominio Delta Caja de Entrenador Élite (Español)"]
    tile = page.locator(".tile").first
    assert "Repuesto" in tile.inner_text()
    assert tile.locator(".badge.deal").count() == 0  # only two shops
    assert tile.locator(".flag .fl, .flag .flt").first.get_attribute("alt") in ("ES", None) or "ES" in tile.inner_text()
    page.wait_for_function("document.querySelector('.tile .thumb img')?.classList.contains('logo')", timeout=4000)
    page.click("#setPicker")
    assert page.locator("#setGrid .setcard[data-set]").count() == 3  # "all" + 2 Spanish sets
    page.click("#setGrid [data-set=me01]")
    assert "Megaevolución" in page.locator("#setPickLabel").inner_text()
    assert names(page) == []
    assert "Ver también agotados" in page.locator("#list").inner_text()
    page.click("#emptyStock")
    assert names(page) == ["Pokémon Megaevolución Caja de 36 sobres (Español)"]
    page.click("#clearFilters")
    page.check("#fStock")
    page.locator(".tile").first.click()
    assert page.locator("#detail[open]").count() == 1
    assert page.locator("#detail .offer").count() == 2 and "Mínimo" in page.locator("#detail").inner_text()
    page.click("#detail [data-alert]")
    page.fill("#adPrice", "55")
    page.click("#alertForm button[value=ok]")
    page.wait_for_function("document.querySelector('#alertCount').textContent === '1'", timeout=3000)
    page.click("[data-tab=alertas]")
    assert "Se cumple" in page.locator("#alertList").inner_text()
    href = page.locator("#alertList a.btn").get_attribute("href")
    assert "template=alerta.yml" in href and "clave=etb-es-me06" in href and "precio=55" in href
    assert not page.errors, page.errors


def test_player_searches_in_english_and_spanish(site, browser):
    """Player who mixes languages: 'delta reign' and 'etb' find the Spanish ETB too; 'Todos' shows every language."""
    page = new_page(browser, site)
    page.wait_for_selector(".tile")
    page.fill("#q", "delta reign")
    page.wait_for_timeout(250)
    assert len(names(page)) == 1
    page.click("[data-lang='']")
    assert len(names(page)) == 2
    page.fill("#q", "etb")
    page.wait_for_timeout(250)
    assert len(names(page)) == 2
    page.fill("#q", "")
    page.wait_for_timeout(250)
    page.click("[data-type=pack]")
    assert names(page) == ["Pokémon TCG Crimson Haze (SV5a) Booster Pack (Japonés)"]
    page.click("[data-lang=otros]")
    page.click("[data-type='']")
    assert names(page) == ["Pokémon Lata (Coreano)"]
    page.click("[data-lang=es]")
    page.check("#fDeal")
    assert names(page) == []
    page.evaluate("""offer => { byKey["etb-es-me06"].offers.push(offer); renderList(); }""", offer("tres", 85))
    assert len(names(page)) == 1
    assert page.locator(".tile .badge.deal").inner_text() == "-16%"  # 54.50 compared to median 64.95
    assert not page.errors, page.errors


def test_user_hides_store_and_words(site, browser):
    """User who never buys in one store and hides Korean products."""
    page = new_page(browser, site)
    page.wait_for_selector(".tile")
    page.click("[data-lang='']")
    page.click("#openSettings")
    page.click("[data-mute=uno]")
    page.fill("#excludeWords", "coreano")
    page.click("#settings button[value=ok]")
    got = names(page)
    assert "Pokémon Lata (Coreano)" not in got
    assert "Pokemon Delta Reign Elite Trainer Box (Inglés)" not in got  # only sold by the muted store
    first = page.locator(".tile").first.inner_text()
    assert "Tienda Dos" in first or "Tienda Dos" in " ".join(page.locator(".tile").all_inner_texts())
    assert "uno" not in [o.get_attribute("value") for o in page.locator("#fStore option").all()]
    page.reload()
    page.wait_for_selector(".tile")
    assert "Pokémon Lata (Coreano)" not in names(page)
    assert not page.errors, page.errors


def test_news_feed(site, browser):
    """Someone who only wants to know what's new: badge, kinds, opens the product."""
    page = new_page(browser, site)
    page.wait_for_selector(".tile")
    assert page.locator("#newCount").inner_text() == "3"
    page.click("[data-tab=novedades]")
    assert page.locator("#newCount").is_hidden()
    assert page.locator("#feed .ev").count() == 1  # language filter is shared with Explorar (Spanish)
    page.click("[data-tab=precios]")
    page.click("[data-lang='']")
    page.click("[data-tab=novedades]")
    assert page.locator("#feed .ev").count() == 3
    page.click("#feedChips [data-k=bajada]")
    assert page.locator("#feed .ev").count() == 1 and "59,00" in page.locator("#feed").inner_text()
    page.locator("#feed .ev").first.click()
    assert page.locator("#detail[open]").count() == 1
    assert not page.errors, page.errors


def test_map_without_location_permission(site, browser):
    """Phone user who denies location: no blocking alert(), clear message, list still works."""
    page = new_page(browser, site)
    dialogs = []
    page.on("dialog", lambda d: (dialogs.append(d.message), d.dismiss()))
    page.wait_for_selector(".tile")
    page.click("[data-tab=mapa]")
    page.wait_for_selector(".card.store")
    assert page.locator(".card.store h3").all_inner_texts() == ["Gameria", "Cadena Centro"]
    page.click("#locate")
    page.wait_for_function("document.querySelector('#mapMeta').textContent.includes('No he podido')", timeout=12000)
    page.click("[data-f=cp]")
    text = page.locator("#storeList").inner_text()
    assert "Las más cercanas" in text and "Tienda Lejana" in text  # nothing in range: nearest stores instead of a dead end
    page.select_option("#radius", "100")
    assert page.locator(".card.store h3").all_inner_texts() == ["Tienda Lejana"]
    assert not dialogs, dialogs
    assert not page.errors, page.errors


def test_map_imprecise_location_warns(site, browser):
    """Desktop browser without GPS: location from the IP, a few km off. The user is told to type a place."""
    page = new_page(browser, site, geo=True)
    page.wait_for_selector(".tile")
    page.click("[data-tab=mapa]")
    page.evaluate("setHere({lat: 41.39, lon: 2.18, label: 'tu ubicación', acc: 8000})")
    assert "aproximada" in page.locator("#mapMeta").inner_text()
    assert not page.errors, page.errors


def test_map_with_location(site, browser):
    page = new_page(browser, site, geo=True)
    page.wait_for_selector(".tile")
    page.click("[data-tab=mapa]")
    page.click("#locate")
    page.wait_for_function("document.querySelector('#mapMeta').textContent.includes('tu ubicación')", timeout=12000)
    assert page.locator(".card.store").count() == 2
    assert "google.com/maps/dir" in page.locator(".card.store a.btn.primary").first.get_attribute("href")


def test_old_alert_key_still_found(site, browser):
    """Alert saved before the grouping changed its key: found again by name."""
    page = new_page(browser, site)
    page.evaluate("""localStorage.setItem('radar.alerts', JSON.stringify([{key:'old-key', name:'Pokémon Megaevolución Dominio Delta Caja de Entrenador Élite (Español)', lang:'es', max:60, restock:true}]))""")
    page.reload()
    page.wait_for_selector(".tile")
    assert page.locator("#alertCount").inner_text() == "1"
    page.click("[data-tab=alertas]")
    assert "clave=etb-es-me06" in page.locator("#alertList a.btn").get_attribute("href")


def test_first_visit_without_data(browser):
    build(OUT / "empty", with_data=False)
    server, url = serve(OUT / "empty")
    try:
        page = new_page(browser, url)
        page.wait_for_selector(".empty")
        assert "primera pasada" in page.locator("#list").inner_text()
        for tab in ("novedades", "mapa", "alertas", "precios"):
            page.click(f"[data-tab={tab}]")
        page.click("#setPicker")
        assert "No hay colecciones" in page.locator("#setGrid").inner_text()
        assert not page.errors, page.errors
    finally:
        server.shutdown()


def test_price_with_shipping(site, browser):
    """Buyer who wants the real total: the cheapest shelf price is not the cheapest delivered."""
    page = new_page(browser, site)
    page.wait_for_selector(".tile")
    assert "54,50" in page.locator(".tile .price").first.inner_text()
    page.check("#fShip")
    page.wait_for_timeout(60)
    tile = page.locator(".tile").first.inner_text()
    assert "66,50" not in tile and "64,95" in tile and "con envío" in tile and "Tienda Dos" in tile  # 64,95 free beats 54,50 + 12
    page.locator(".tile").first.click()
    text = page.locator("#detail").inner_text()
    assert "envío gratis" in text and "+12,00" in text and "gratis desde 100,00" in text
    assert page.locator("#detail .offer").first.locator(".who b").inner_text() == "Tienda Dos"
    assert not page.errors, page.errors


def fake_tcgdex(route):
    path = route.request.url.split("/v2/en", 1)[1]
    cards = {"/sets/sv03": {"cards": [{"id": "sv03-125", "localId": "125", "name": "Charizard ex"}]},
             "/sets/sv01": {"cards": [{"id": "sv01-166", "localId": "166", "name": "Arven"}]},
             "/cards/sv03-125": {"name": "Charizard ex", "pricing": {"cardmarket": {"trend": 5.0, "low": 3.0}}},
             "/cards/sv01-166": {"name": "Arven", "pricing": {"cardmarket": None}}}
    if path in cards:
        route.fulfill(json=cards[path], headers={"Access-Control-Allow-Origin": "*"})
    else:
        route.fulfill(status=404, body="", headers={"Access-Control-Allow-Origin": "*"})


def test_deck_cost(site, browser):
    """TCG player: pastes a list, sees what is missing and what has no price, marks owned copies."""
    page = new_page(browser, site)
    page.route("https://api.tcgdex.net/**", fake_tcgdex)
    page.wait_for_selector(".tile")
    page.click("[data-tab=mazo]")
    page.fill("#deckText", "Pokémon: 7\n4 Charizard ex OBF 125\n2 Arven SVI 166\n8 Basic {R} Energy SVE 2\n1 Nada XYZ 9\nhola\nTotal Cards: 15")
    page.click("#deckForm button")
    page.wait_for_selector(".deckrow")
    total = page.locator("#deckTotal").inner_text()
    assert "20,00" in total and "3 sin precio" in total and "15 cartas" in total and "hola" in total
    assert "no reconozco la colección XYZ" in page.locator("#deckList").inner_text()
    assert "energía básica" in page.locator("#deckList").inner_text()
    page.fill("[data-have='OBF-125']", "3")
    assert "5,00" in page.locator("#deckTotal .price").inner_text()
    page.reload()
    page.click("[data-tab=mazo]")
    assert "Charizard" in page.input_value("#deckText")
    assert not page.errors, page.errors


def test_map_official_league(site, browser):
    page = new_page(browser, site)
    page.wait_for_selector(".tile")
    page.click("[data-tab=mapa]")
    page.click("[data-f=liga]")
    page.wait_for_timeout(100)
    assert not page.errors, page.errors


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_screenshots(site, browser, scheme):
    page = new_page(browser, site, scheme)
    page.wait_for_selector(".tile")
    page.click("[data-lang='']")
    page.screenshot(path=str(OUT / f"explorar-{scheme}.png"), full_page=True)
    page.locator(".tile").first.click()
    page.screenshot(path=str(OUT / f"detalle-{scheme}.png"))
    page.keyboard.press("Escape")
    page.click("#setPicker")
    page.screenshot(path=str(OUT / f"colecciones-{scheme}.png"))
    assert not page.errors, page.errors


def test_walk_and_pickup(site, browser):
    page = new_page(browser, site)
    page.wait_for_selector(".tile")
    page.click("[data-tab=mapa]")
    page.click("#storeList [data-stop=a]")
    page.click("#storeList [data-stop=b]")
    page.click("[data-earlier]")
    link = page.locator("#walk a").get_attribute("href")
    assert "origin=41.387%2C2.17" in link and "travelmode=walking" in link
    page.reload()
    page.click("[data-tab=mapa]")
    page.wait_for_selector("#walk a")
    assert page.locator("#walk a").get_attribute("href") == link
    page.click("[data-f=pickup]")
    assert page.locator("#storeList h3").all_inner_texts() == ["Gameria"]
    page.click("[data-reset-walk]")
    assert not page.locator("#walk").is_visible()
    assert not page.errors, page.errors


def test_external_price_includes_shipping(site, browser):
    page = new_page(browser, site)
    page.locator(".tile").first.click()
    page.locator("#detail summary").first.click()
    page.fill("#outsideTotal", "62.95")
    assert "2,00" in page.inner_text("#outsideResult") and "menos" in page.inner_text("#outsideResult")
    page.fill("#outsideTotal", "64.95")
    assert "coincide" in page.inner_text("#outsideResult")
    page.fill("#outsideTotal", "0")
    assert "Revisa" in page.inner_text("#outsideResult")
    assert not page.errors, page.errors


def test_master_details_and_duplicate_report(site, browser):
    page = new_page(browser, site)
    page.wait_for_selector(".tile")
    page.evaluate("""() => {
        const g = byKey['etb-es-me06'];
        g.confidence = 'alta';
        g.photosChecked = 2;
        g.offers[0].priceReview = true;
        renderList();
    }""")
    assert "64,95" in page.locator(".tile .price").first.inner_text()
    page.locator(".tile").first.click()
    href = page.locator("#detail a[data-report]").get_attribute("href")
    assert href.startswith("https://github.com/jhidalgo17/radar-tcg/issues/new?") and "etb-es-me06" in href
    assert "confianza alta" in page.locator("#detail").inner_text()
    assert "Precio atípico" in page.locator("#detail").inner_text()
    assert not page.errors
