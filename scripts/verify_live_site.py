"""Check that public Pages serves the exact site built from the validated ledger."""
from pathlib import Path
import time
import urllib.request

ROOT = Path("site")
BASE = "https://postmelee.github.io/rhwp-fidelity-dashboard/"
paths = ["pr-9024.html", "index.html", "summary.json", "dashboard.css", "dashboard.js"]
paths.extend(["cloud-print.html", "cloud-print-measurements.json"])
paths.extend(["print-acquisition.json", "print-acquisition.tsv", "historical-print-candidates.tsv"])
paths.extend(path.relative_to(ROOT).as_posix() for path in sorted((ROOT / "records").glob("*.json")))
paths.extend(["cohort-runs.json", "cohort.js", "receipt-status.js", "corpus-index.json", "corpus-index.html", "corpus-index.js"])
for pattern in ("cohort-*.html", "cohorts/*.json", "cohort-checkpoints/*.json",
                "stable-compatibility.html", "stable-compatibility.json",
                "devel-history.html", "devel-history.json", "source-inventories.html", "source-inventories.json", "source-inventories/*.json"):
    paths.extend(p.relative_to(ROOT).as_posix() for p in sorted(ROOT.glob(pattern)))
expected = {name: (ROOT / name).read_bytes() for name in paths}

for attempt in range(30):
    try:
        suffix = "?verify=" + str(time.time_ns())
        for name, data in expected.items():
            url_path = "" if name == "index.html" else name
            with urllib.request.urlopen(BASE + url_path + suffix, timeout=15) as response:
                if response.read() != data:
                    raise ValueError(f"public content differs for {name}")
        print(f"Verified public HTML, assets and every numeric record ({len(paths)} files): {BASE}")
        break
    except (OSError, ValueError) as error:
        if attempt == 29:
            raise SystemExit(f"Live Pages verification failed: {error}") from error
        time.sleep(5)
