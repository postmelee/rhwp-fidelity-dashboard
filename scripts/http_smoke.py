"""Exercise the generated page over HTTP without a browser dependency."""
import json
import time
import urllib.request
for attempt in range(30):
    try:
        with urllib.request.urlopen("http://127.0.0.1:8000/index.html", timeout=2) as r:
            page = r.read().decode()
        assert "rhwp fidelity dashboard" in page
        with urllib.request.urlopen("http://127.0.0.1:8000/dashboard.css", timeout=2) as r:
            assert "overflow-x:auto" in r.read().decode()
        with urllib.request.urlopen("http://127.0.0.1:8000/dashboard.js", timeout=2) as r:
            assert 'setAttribute("role", "tablist")' in r.read().decode()
        for panel in ("overview", "renderers", "documents", "history", "methods"):
            assert f'<section id="{panel}"' in page
        assert "Independent Hancom Print PDF" in page
        assert "Last recorded complete:" in page
        method_page = page.split('<section id="methods"', 1)[1].split("</section>", 1)[0]
        for label in ("Inventory coverage", "Print readiness", "Smoke check", "original measurement timestamps"):
            assert label in method_page, label
        with urllib.request.urlopen("http://127.0.0.1:8000/summary.json", timeout=2) as r:
            data = json.load(r)
        assert type(data["target_documents"]) is int and data["target_documents"] >= 0
        assert data["last_complete"] is None
        print("HTTP page smoke passed (no fabricated results)")
        break
    except OSError:
        time.sleep(0.1)
else:
    raise SystemExit("HTTP smoke failed")
