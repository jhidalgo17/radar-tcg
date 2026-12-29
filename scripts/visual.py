"""Incremental, bounded analysis of public product photos. No images are stored."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from io import BytesIO
from ipaddress import ip_address
import re
import socket
import time
from urllib.parse import urlsplit

import certifi
import numpy as np
from PIL import Image, ImageChops, ImageOps
import urllib3

from common import CONFIG, plain

COS = np.cos(np.pi / 32 * np.outer(np.arange(8), np.arange(32) + .5))
MAX_BYTES = 3_000_000


def photo_id(url):
    return sha256(url.encode()).hexdigest()[:24]


def download(url):
    u = urlsplit(url)
    if u.scheme != "https" or not u.hostname or u.username or u.password or u.port not in (443, None):
        raise ValueError("not a public HTTPS image")
    # Pin a public address, retain SNI and certificate checking, never follow redirects.
    ip = socket.getaddrinfo(u.hostname, 443, socket.AF_INET, socket.SOCK_STREAM)[0][4][0]
    if not ip_address(ip).is_global:
        raise ValueError("private destination")
    with urllib3.HTTPSConnectionPool(ip, port=443, server_hostname=u.hostname,
                                    assert_hostname=u.hostname, cert_reqs="CERT_REQUIRED",
                                    ca_certs=certifi.where()) as pool:
        r = pool.urlopen("GET", (u.path or "/") + ("?" + u.query if u.query else ""),
                         headers={"User-Agent": CONFIG["user_agent"], "Host": u.hostname},
                         redirect=False, retries=False, preload_content=False, timeout=4)
        try:
            if r.status != 200 or not r.headers.get("Content-Type", "").lower().startswith("image/"):
                raise ValueError("invalid image response")
            data = r.read(MAX_BYTES + 1, decode_content=False)
            if len(data) > MAX_BYTES:
                raise ValueError("oversized image")
            return data
        finally:
            r.close()


def fingerprint(data):
    with Image.open(BytesIO(data), formats=["JPEG", "PNG", "WEBP", "AVIF"]) as source:
        if min(source.size) < 70 or source.width * source.height > 10000000:
            raise ValueError("unsupported dimensions")
        source.thumbnail((720, 720))
        rgba = ImageOps.exif_transpose(source).convert("RGBA")
    rgb = Image.new("RGB", rgba.size, "white")
    rgb.paste(rgba, mask=rgba.getchannel("A"))
    bg = Image.new("RGB", rgb.size, "white")
    rect = ImageChops.difference(rgb, bg).convert("L").point(lambda x: 255 if x > 32 else 0).getbbox()
    if not rect or min(rect[2]-rect[0], rect[3]-rect[1]) < 40:
        raise ValueError("blank")
    rgb = rgb.crop(rect)
    gray = np.asarray(rgb.convert("L").resize((32, 32), Image.Resampling.LANCZOS), dtype=float)
    if gray.std() < 12:
        raise ValueError("low contrast")
    coeff = (COS @ gray @ COS.T).ravel()[1:]
    bits = np.packbits(coeff > np.median(coeff)).tobytes().hex()
    color = rgb.resize((1, 1), Image.Resampling.BOX).getpixel((0, 0))
    return {"h": bits, "rgb": color}, rgb


def read_labels(image, engine):
    result, _ = engine(np.asarray(image)[:, :, ::-1].copy(), use_cls=False)
    text = plain(" ".join(line[1] for line in result or [] if line[2] >= .83))
    # Keep only useful packaging evidence, not free-form text from a remote image.
    labels = set(re.findall(r"\b(?:elite trainer box|caja de entrenador elite|booster bundle|"
                            r"booster box|ultra premium|super premium|(?:18|36|6|3|2) (?:sobres|packs)|"
                            r"umbreon|espeon|sneasel|weavile|charmeleon|lucario|exeggutor|greninja|sylveon)\b", text))
    return sorted(labels)


def collect(groups, cache, limit=120, ocr_limit=10, seconds=38):
    now = int(time.time())
    until = time.monotonic() + seconds
    freq = Counter((g["lang"], g["set"], g["type"]) for g in groups if g["best"])
    candidates, active = {}, set()
    for g in groups:
        for i, o in enumerate(g["offers"]):
            url = o.get("image")
            if not url or not url.startswith("https://"):
                continue
            key = photo_id(url)
            active.add(key)
            prev = cache.get(key, {})
            ttl = 30 * 86400 if prev.get("h") else 86400
            if now - prev.get("ts", 0) < ttl:
                continue
            priority = (not o["available"], g["lang"] != "es", not g["set"],
                        freq[g["lang"], g["set"], g["type"]] < 2,
                        g["set"] not in ("me04", "me02", "30th", "sv08.5"), i, key)
            if key not in candidates or priority < candidates[key][0]:
                candidates[key] = (priority, url)
    for k in set(cache) - active:
        del cache[k]
    batch, hosts = [], Counter()
    for _, url in sorted(candidates.values()):
        host = url.split("/")[2]
        if hosts[host] >= (35 if host == "cdn.shopify.com" else 6):
            continue
        batch.append(url)
        hosts[host] += 1
        if len(batch) >= limit:
            break

    def work(url):
        if time.monotonic() >= until:
            return None
        try:
            return fingerprint(download(url))
        except Exception as exc:
            return {"error": type(exc).__name__}, None

    engine, scanned = None, 0
    with ThreadPoolExecutor(max_workers=4) as pool:
        for url, item in zip(batch, pool.map(work, batch)):
            if not item:
                continue
            record, image = item
            if image and scanned < ocr_limit and time.monotonic() < until:
                try:
                    if engine is None:
                        from rapidocr_onnxruntime import RapidOCR
                        engine = RapidOCR(intra_op_num_threads=1, inter_op_num_threads=1)
                    record["ocr"] = read_labels(image, engine)
                    scanned += 1
                except Exception as exc:
                    print("OCR unavailable", type(exc).__name__)
                    ocr_limit = 0
            key = photo_id(url)
            if image or not cache.get(key, {}).get("h"):
                cache[key] = dict(record, ts=now)
    print("VISUAL", len(batch), "queued", scanned, "OCR", sum("h" in r for r in cache.values()), "hashes",
          Counter(r.get("error") for r in cache.values() if "error" in r).most_common(4), flush=True)


def distance(a, b):
    if not a.get("h") or not b.get("h") or max(abs(x-y) for x, y in zip(a["rgb"], b["rgb"])) > 22:
        return 64
    return (int(a["h"], 16) ^ int(b["h"], 16)).bit_count()
