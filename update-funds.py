#!/usr/bin/env python3
"""
Fetches daily NAV (VL) data for funds not covered by Yahoo Finance
and generates static HTML tables that Monize's html_table quote provider can scrape.

Sources:
  - Boursorama GetTicksEOD API (CamGestion, R-co OPAL, R-co Strategie Club)
  - Quantalys legal-doc (La Poste funds)

Output: one HTML file per fund in funds/ with <th>Date</th><th>Close</th> headers.
"""

import json
import os
import sys
import datetime
import urllib.error
import urllib.request
import re
from pathlib import Path

UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
FUNDS_DIR = Path(__file__).parent / "funds"
BOURSO_EPOCH = datetime.date(1970, 1, 1)

# ---------------------------------------------------------------------------
# Fund definitions
# ---------------------------------------------------------------------------

BOURSORAMA_FUNDS = [
    {"symbol": "MP-803231", "isin": "FR0007006929", "name": "CamGestion Active 100"},
    {"symbol": "MP-803544", "isin": "FR0007027404", "name": "R-co OPAL Absolu"},
    {"symbol": "MP-807155", "isin": "FR0010287094", "name": "R-co Strategie Club"},
]

QUANTALYS_FUNDS = [
    {"qid": 16910, "isin": "FR0010431205", "name": "La Poste ISR Obligations U"},
    {"qid": 16911, "isin": "FR0010431213", "name": "La Poste ISR Actions 100 U"},
    {"qid": 16912, "isin": "FR0010431304", "name": "La Poste ISR Actions 30 U"},
    {"qid": 16913, "isin": "FR0010431312", "name": "La Poste ISR Monetaire U"},
]

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def fetch_url(url, headers=None):
    hdrs = {"User-Agent": UA}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, headers=hdrs)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8", errors="replace")


def write_html(isin, name, rows, out_dir):
    """rows: list of (date_str, close_value)"""
    rows.sort()
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    lines = [
        "<!DOCTYPE html>",
        f'<html><head><meta charset="utf-8"><title>{name} ({isin})</title></head>',
        f'<body data-updated="{now}">',
        f"<h1>{name}</h1>",
        f"<p>ISIN: {isin}</p>",
        "<table>",
        "<thead><tr><th>Date</th><th>Close</th></tr></thead>",
        "<tbody>",
    ]
    for date_str, close in rows:
        lines.append(f"<tr><td>{date_str}</td><td>{close}</td></tr>")
    lines.extend(["</tbody>", "</table>", "</body>", "</html>"])

    path = out_dir / f"{isin}.html"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path, len(rows), rows[0][0], rows[-1][0]


# ---------------------------------------------------------------------------
# Boursorama source
# ---------------------------------------------------------------------------

def fetch_boursorama(fund, out_dir):
    symbol = fund["symbol"]
    isin = fund["isin"]
    name = fund["name"]

    url = (
        f"https://www.boursorama.com/bourse/action/graph/ws/GetTicksEOD"
        f"?symbol={symbol}&length=3650&period=0&guid="
    )
    raw = fetch_url(url, {"X-Requested-With": "XMLHttpRequest", "Accept": "application/json"})
    data = json.loads(raw)

    quotes = data.get("d", {}).get("QuoteTab", [])
    if not quotes:
        print(f"  SKIP {isin}: no data from Boursorama")
        return False

    rows = []
    for q in quotes:
        date = BOURSO_EPOCH + datetime.timedelta(days=q["d"])
        rows.append((date.isoformat(), q["c"]))

    path, count, first, last = write_html(isin, name, rows, out_dir)
    print(f"  OK {isin} ({name}): {count} rows [{first} .. {last}]")
    return True


# ---------------------------------------------------------------------------
# Quantalys source
# ---------------------------------------------------------------------------

def fetch_quantalys(fund, out_dir):
    qid = fund["qid"]
    isin = fund["isin"]
    name = fund["name"]

    import html as html_mod

    # 1. Get current VL from fund info page
    info_html = fetch_url(f"https://legal-doc.quantalys.com/Fonds/{qid}")

    vl_match = re.search(
        r'vl-box-devise-value[^>]*>\s*([\d]+[,.][\d]+)\s*([A-Z]{3})',
        info_html,
    )
    if not vl_match:
        print(f"  SKIP {isin}: cannot find VL on Quantalys page {qid}")
        return False

    current_vl = float(vl_match.group(1).replace(",", "."))

    # 2. Get chart data from data-chartconfig attribute (performance base 100)
    hist_html = fetch_url(f"https://legal-doc.quantalys.com/Fonds/Historique/{qid}")

    chart_match = re.search(r'data-chartconfig\s+value="([^"]+)"', hist_html)
    if not chart_match:
        print(f"  SKIP {isin}: no chart data on Quantalys history page {qid}")
        return False

    decoded = html_mod.unescape(chart_match.group(1))
    config = json.loads(decoded)
    dp = config["dataProvider"]

    last_indexed = dp[-1]["y_0"]
    if not last_indexed or last_indexed == 0:
        print(f"  SKIP {isin}: last indexed value is 0")
        return False

    base_vl = current_vl / (last_indexed / 100.0)

    rows = []
    for p in dp:
        y = p.get("y_0")
        if y is not None and y > 0:
            real_vl = round(base_vl * (y / 100.0), 2)
            rows.append((p["x"], real_vl))

    path, count, first, last = write_html(isin, name, rows, out_dir)
    print(f"  OK {isin} ({name}): {count} rows [{first} .. {last}], VL={current_vl}")
    return True


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    out_dir = FUNDS_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    total = len(BOURSORAMA_FUNDS) + len(QUANTALYS_FUNDS)
    ok = 0
    skipped = 0

    print("Boursorama funds:")
    for fund in BOURSORAMA_FUNDS:
        try:
            if fetch_boursorama(fund, out_dir):
                ok += 1
        except Exception as e:
            print(f"  ERROR {fund['isin']}: {e}")

    # Quantalys blocks datacenter IPs (GitHub Actions runners get 403).
    # On failure, existing HTML files stay untouched — they were seeded at
    # repo creation and can be refreshed by running the script locally.
    print("Quantalys funds:")
    for fund in QUANTALYS_FUNDS:
        try:
            if fetch_quantalys(fund, out_dir):
                ok += 1
            else:
                skipped += 1
        except urllib.error.HTTPError as e:
            if e.code == 403:
                print(f"  SKIP {fund['isin']}: Quantalys blocked (403) — keeping existing file")
                skipped += 1
            else:
                print(f"  ERROR {fund['isin']}: {e}")
        except Exception as e:
            print(f"  ERROR {fund['isin']}: {e}")

    errors = total - ok - skipped
    print(f"\nDone. {ok}/{total} updated, {skipped} skipped (kept existing), {errors} errors.")
    return 1 if errors > 0 else 0


if __name__ == "__main__":
    sys.exit(main())
