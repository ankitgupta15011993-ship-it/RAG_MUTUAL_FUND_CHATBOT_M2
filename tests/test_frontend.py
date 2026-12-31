import json
import subprocess
from pathlib import Path

import yaml

from app.pipeline.pii import has_pii

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
CASES = yaml.safe_load((Path(__file__).parent / "fixtures" / "pii_cases.yaml").read_text(encoding="utf-8"))


def test_index_has_required_copy_and_accessibility_hooks():
    html = (WEB / "index.html").read_text(encoding="utf-8")
    assert "Facts-only. No investment advice." in html
    assert 'autocomplete="off"' in html
    assert 'aria-live="polite"' in html
    assert 'maxlength="300"' in html
    assert "/static/app.js" in html
    assert "/static/pii.js" in html
    assert "onclick=" not in html
    assert "<style" not in html


def test_frontend_scripts_use_text_content_and_local_pii_check():
    app_js = (WEB / "app.js").read_text(encoding="utf-8")
    assert "textContent" in app_js
    assert "innerHTML" not in app_js
    assert "hasPii" in app_js
    assert "noopener noreferrer" in app_js
    assert "/api/v1/ask" in app_js
    assert "/api/v1/config" in app_js


def test_browser_pii_matches_shared_fixture(tmp_path):
    payload = tmp_path / "cases.json"
    payload.write_text(json.dumps(CASES), encoding="utf-8")
    script = tmp_path / "check.js"
    script.write_text(
        """
const fs = require("fs");
const { hasPii } = require(process.argv[2]);
const cases = JSON.parse(fs.readFileSync(process.argv[3], "utf8"));
for (const text of cases.blocked) {
  if (!hasPii(text)) {
    console.error("allowed blocked case");
    process.exit(1);
  }
}
for (const text of cases.allowed) {
  if (hasPii(text)) {
    console.error("blocked allowed case");
    process.exit(1);
  }
}
""",
        encoding="utf-8",
    )
    result = subprocess.run(
        ["node", str(script), str(WEB / "pii.js"), str(payload)],
        check=False, capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr
    for text in CASES["blocked"]:
        assert has_pii(text)
    for text in CASES["allowed"]:
        assert not has_pii(text)
