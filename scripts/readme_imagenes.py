"""Build the README images (assets/*.webp + assets/banner.png) from the real site and data.

Runs in GitHub Actions (readme.yml), where store images, flags and map tiles load.
"""
import functools
import http.server
import json
import threading
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
DOCS, OUT = ROOT / "docs", ROOT / "assets"
TMP = Path("/tmp/shot.png")
ACCENT = "#e3350d"
FONTS = ["/usr/share/fonts/opentype/inter/Inter-{}.otf", "/usr/share/fonts/truetype/dejavu/DejaVuSans{}.ttf"]


def font(weight, size):
    for pattern in FONTS:
        name = pattern.format(weight if "inter" in pattern else {"Bold": "-Bold", "SemiBold": "-Bold"}.get(weight, ""))
        if Path(name).exists():
            return ImageFont.truetype(name, size)
    return ImageFont.load_default(size)


def save(path, max_h=None):
    im = Image.open(TMP).convert("RGB")
    if max_h and im.height > max_h:
        im = im.crop((0, 0, im.width, max_h))
    im.save(path, "WEBP", quality=82, method=6)


def serve():
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(DOCS)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}/"


def showcase_group():
    """A Spanish ETB/booster box sold in many stores, with image and set: the best detail example."""
    groups = json.loads((DOCS / "data" / "precios.json").read_text(encoding="utf-8"))["grupos"]
    ok = [g for g in groups if g["lang"] == "es" and g.get("set") and g["type"] in ("etb", "booster_box")
          and any(o.get("image") for o in g["offers"]) and sum(o["available"] for o in g["offers"]) >= 2]
    return max(ok, key=lambda g: (g["stores"], g["type"] == "etb"))


def shoot(url):
    g = showcase_group()
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, color_scheme="dark",
                            permissions=["geolocation"], geolocation={"latitude": 41.3911, "longitude": 2.1806})
        ctx.add_init_script("localStorage.setItem('radar.alerts', JSON.stringify(%s))" % json.dumps([
            {"key": g["key"], "name": g["name"], "lang": g["lang"], "type": g["type"], "set": g["set"],
             "max": int(min(o["price"] for o in g["offers"]) * 0.9), "restock": True, "created": "2026-12-08"}]))
        pg = ctx.new_page()
        pg.goto(url)
        pg.wait_for_selector(".tile")
        pg.wait_for_load_state("networkidle")
        pg.click("[data-lang='es']")
        pg.click("[data-type='etb']")
        pg.select_option("#fSort", "tiendas")
        pg.wait_for_timeout(1500)
        pg.screenshot(path=TMP); save(OUT / "explorar.webp")

        pg.evaluate("k => openDetail(k)", g["key"])
        pg.wait_for_timeout(1500)
        pg.screenshot(path=TMP); save(OUT / "detalle.webp")
        pg.keyboard.press("Escape")

        pg.click("#setPicker")
        pg.wait_for_timeout(2000)
        pg.screenshot(path=TMP); save(OUT / "colecciones.webp")
        pg.keyboard.press("Escape")

        pg.click("[data-tab='novedades']")
        pg.wait_for_timeout(2000)
        pg.screenshot(path=TMP); save(OUT / "novedades.webp")

        pg.click("[data-tab='mapa']")
        pg.wait_for_timeout(800)
        pg.click("#locate")
        pg.wait_for_timeout(4000)
        pg.screenshot(path=TMP); save(OUT / "mapa.webp")

        pg.click("[data-tab='alertas']")
        pg.wait_for_timeout(1500)
        pg.screenshot(path=TMP); save(OUT / "alertas.webp")
        b.close()


def phone(path, h):
    im = Image.open(path).convert("RGB")
    w = int(im.width * h / im.height)
    im = im.resize((w, h), Image.LANCZOS)
    m = Image.new("L", im.size, 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w - 1, h - 1), 28, fill=255)
    out = Image.new("RGBA", im.size)
    out.paste(im, (0, 0), m)
    return out


def banner(stats):
    W, H = 1280, 640
    bg = Image.new("RGB", (W, H), "#14161c")
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).ellipse((-320, -380, 760, 540), fill=170)
    bg = Image.composite(Image.new("RGB", (W, H), ACCENT), bg, mask.filter(ImageFilter.GaussianBlur(120)))
    d = ImageDraw.Draw(bg)
    # Poké Ball mark next to the title
    d.ellipse((64, 84, 124, 144), fill="white", outline="#14161c", width=5)
    d.pieslice((64, 84, 124, 144), 180, 360, fill=ACCENT, outline="#14161c", width=5)
    d.line((64, 114, 124, 114), fill="#14161c", width=5)
    d.ellipse((84, 104, 104, 124), fill="white", outline="#14161c", width=5)
    d.text((142, 70), "Radar TCG", font=font("Bold", 76), fill="white")
    y = 172
    for line in ("Precios de Pokémon TCG en España,", "con avisos al instante"):
        d.text((64, y), line, font=font("Medium", 30), fill="#ffd9cf"); y += 42
    y += 28
    for text in (f"{stats['tiendas']} tiendas, revisadas cada 10 min", "Filtra por idioma, colección y tipo",
                 "Avisos en Discord y Telegram", "Mapa de tiendas y torneos"):
        d.ellipse((66, y + 11, 80, y + 25), fill=ACCENT)
        d.text((96, y), text, font=font("Regular", 26), fill="#e8e9ee"); y += 46
    d.text((64, H - 70), "jhidalgo17.github.io/radar-tcg", font=font("SemiBold", 24), fill="#ffb3a1")
    for i, name in enumerate(("explorar", "detalle", "mapa")):
        ph = phone(OUT / f"{name}.webp", 560 if i == 1 else 520)
        sh = Image.new("RGBA", (ph.width + 60, ph.height + 60), (0, 0, 0, 0))
        ImageDraw.Draw(sh).rounded_rectangle((30, 40, ph.width + 30, ph.height + 30), 28, fill=(0, 0, 0, 150))
        sh = sh.filter(ImageFilter.GaussianBlur(14))
        x, yy = 640 + i * 205, (H - ph.height) // 2 + (0 if i == 1 else 18)
        bg.paste(sh, (x - 30, yy - 30), sh)
        bg.paste(ph, (x, yy), ph)
    bg.save(OUT / "banner.png", optimize=True)


def main():
    OUT.mkdir(exist_ok=True)
    server, url = serve()
    try:
        shoot(url)
    finally:
        server.shutdown()
    precios = json.loads((DOCS / "data" / "precios.json").read_text(encoding="utf-8"))
    ok = sum(1 for t in precios["tiendas"].values() if t.get("ok"))
    banner({"tiendas": f"+{ok // 10 * 10}"})


if __name__ == "__main__":
    main()
