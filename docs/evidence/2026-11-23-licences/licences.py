"""Print each installed distribution's licence metadata as JSON lines."""
import json
from importlib.metadata import distributions

for dist in sorted(distributions(), key=lambda d: d.metadata["Name"].lower()):
    m = dist.metadata
    files = [str(f) for f in (dist.files or []) if any(
        k in str(f).upper() for k in ("LICENSE", "LICENCE", "COPYING", "NOTICE"))]
    lic = m.get("License") or ""
    print(json.dumps({
        "name": m["Name"], "version": m["Version"],
        "license_expression": m.get("License-Expression"),
        "license": lic[:120],
        "classifiers": [c for c in m.get_all("Classifier") or [] if c.startswith("License")],
        "license_files": files[:4],
        "home": m.get("Home-page") or [u for u in (m.get_all("Project-URL") or [])][:2],
    }))
