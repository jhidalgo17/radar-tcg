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


def test_incremental_discovery_only_checks_new_domains(monkeypatch, tmp_path):
    import sys
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import descubrir as d
    monkeypatch.setattr(d, "DATA", tmp_path)
    monkeypatch.setattr(d, "ROOT", tmp_path)
    monkeypatch.setattr(d, "CONFIG", {"stores": [{"url": "https://www.manual.es"}]})
    monkeypatch.setattr(sys, "argv", ["descubrir.py", "--new"])
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts/candidatas.json").write_text(json.dumps([
        {"nombre": n, "dominio": n} for n in ["manual.es", "old.es", "new.es"]]))
    snapshot = tmp_path / "descubiertas.json"
    snapshot.write_text(json.dumps({"tiendas": {"old.es": {"config": {"id": "old"}}},
                                    "configuradas": {"manual": {"pais": "ES"}}}))
    checked = []
    def probe(domain, *_):
        checked.append(domain)
        return None, {"error": "sin catálogo"}
    monkeypatch.setattr(d, "probe", probe)
    d.main()
    d.main()
    result = json.loads(snapshot.read_text())
    assert checked == ["new.es"]
    assert result["validas"] == 1 and result["candidatas"] == 2
    assert result["configuradas"]["manual"]["pais"] == "ES"
