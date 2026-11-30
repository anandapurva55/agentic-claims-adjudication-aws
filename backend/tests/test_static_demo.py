"""The interactive demo has no server, so it can only answer scans that were saved when the site was built. The saved keys must be exactly the text the
Security tab puts in the box when a sample attack is chosen, or every sample attack is answered with "can only scan the sample attacks"."""
import importlib.util
import re
from pathlib import Path

from app.api.main import app
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]


def _builder():
    spec = importlib.util.spec_from_file_location("build_static_demo", ROOT / "scripts" / "build_static_demo.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_every_sample_attack_has_a_saved_scan_for_the_text_the_page_actually_sends():
    page = (ROOT / "frontend" / "src" / "components" / "Security.tsx").read_text()
    sent = re.search(r"const LAB_PREFIX = '([^']*)'", page)
    assert sent and "setText(LAB_PREFIX + a.payload)" in page, "the Security tab no longer builds the text this way: update scripts/build_static_demo.py to match"
    client = TestClient(app)
    attacks = client.get("/api/security/attacks").json()
    scans = _builder().lab_scans(client, attacks)
    missing = [a["id"] for a in attacks if sent.group(1) + a["payload"] not in scans]
    assert not missing, f"no saved scan for {missing}"
    assert all("clean" in s and "alerts" in s for s in scans.values())


def test_the_saved_verdicts_add_up_to_the_red_team_table_shown_beside_them():
    client = TestClient(app)
    on = client.get("/api/security/report").json()["summary"]["defences_on"]["overall"]
    verdicts = [s["detected"] for s in _builder().lab_scans(client, client.get("/api/security/attacks").json()).values()]
    assert verdicts.count(True) == on["detected"]
    assert verdicts.count(True) + verdicts.count(False) == on["attacks"]
    assert verdicts.count(None) == on["errors"]
