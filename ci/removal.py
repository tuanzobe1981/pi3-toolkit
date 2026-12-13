"""R4 source check only. Does not query any device."""
from pathlib import Path
import json
import hashlib

m = json.loads(Path("MANIFEST.json").read_text())
assert m["version"] == "09.1-R4"
assert "chromium-headless-shell" in m["remove"]
for name in ("mobile.py", "pi3browse", "pi3browse.socket", "pi3browse@.service", "chromium-headless-shell"):
    assert not list(Path("p91").rglob(name)), name
api = Path("p91/connect/api.py").read_bytes()
print("API", hashlib.sha256(api).hexdigest())
for marker in (b"pi3browse", b"chromium", b"/web/", b"import mobile"):
    assert marker not in api.lower(), marker
print("PASS no Pi browser payload or browser API")
