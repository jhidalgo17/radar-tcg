"""Validate the discovery inputs offline, without contacting any store."""
import json
import re
from pathlib import Path


def test_candidate_domains_and_names():
    path = Path(__file__).resolve().parents[1] / "scripts" / "candidatas.json"
    candidates = json.loads(path.read_text(encoding="utf-8"))
    seen = set()
    for item in candidates:
        domain = item["dominio"]
        assert re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}", domain), domain
        assert not domain.startswith("www."), domain
        assert domain not in seen, domain
        seen.add(domain)
        assert item["nombre"].strip() and item["fuente"].strip(), domain
