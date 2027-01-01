"""Collect the daily US Treasury par yield curve and write it as JSON.

Runs in GitHub Actions on a schedule, because browsers cannot read the
Treasury's own feed from another site. Source order:
  1. home.treasury.gov, which posts each business day's curve that evening.
  2. FRED's copy of the same series, if the Treasury feed fails or has gone
     quiet. It is a business day behind and has no 2- or 4-month yields.
"""
import csv, io, json, re, sys, time, urllib.request
import xml.etree.ElementTree as ET
from datetime import date, timedelta

TERMS = ["1M", "2M", "3M", "4M", "6M", "1Y", "2Y", "3Y", "5Y", "7Y", "10Y", "20Y", "30Y"]
TSY_TAGS = ["BC_1MONTH", "BC_2MONTH", "BC_3MONTH", "BC_4MONTH", "BC_6MONTH", "BC_1YEAR", "BC_2YEAR",
            "BC_3YEAR", "BC_5YEAR", "BC_7YEAR", "BC_10YEAR", "BC_20YEAR", "BC_30YEAR"]
FRED_IDS = {"DGS1MO": "1M", "DGS3MO": "3M", "DGS6MO": "6M", "DGS1": "1Y", "DGS2": "2Y", "DGS3": "3Y", "DGS5": "5Y",
            "DGS7": "7Y", "DGS10": "10Y", "DGS20": "20Y", "DGS30": "30Y"}
TSY_URL = ("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/xml"
           "?data=daily_treasury_yield_curve&field_tdr_date_value=%d")
UA = "Mozilla/5.0 (compatible; KestrelYields/1.0; +https://github.com/panman93/kestrel)"
KEEP_DAYS = 400  # enough for the "year ago" comparison


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=30) as r:
        return r.read()


def num(s):
    try:
        v = float(s)
    except (TypeError, ValueError):
        return None
    return v if -5 < v < 30 else None


def usable(y):
    return y[TERMS.index("2Y")] is not None and y[TERMS.index("10Y")] is not None


def parse_treasury(data):
    rows = {}
    for el in ET.fromstring(data).iter():
        if el.tag.rsplit("}", 1)[-1] != "properties":
            continue
        f = {c.tag.rsplit("}", 1)[-1]: c.text for c in el}
        day = (f.get("NEW_DATE") or "")[:10]
        y = [num(f.get(t)) for t in TSY_TAGS]
        if re.fullmatch(r"\d{4}-\d\d-\d\d", day) and usable(y):
            rows[day] = {"d": day, "s": "treasury", "y": y}
    return rows


def parse_fred(data):
    rows = {}
    for r in csv.DictReader(io.StringIO(data.decode("utf-8"))):
        by_term = {term: num(r[sid]) for sid, term in FRED_IDS.items()}
        y = [by_term.get(t) for t in TERMS]
        if usable(y):  # holidays are blank rows
            rows[r["observation_date"]] = {"d": r["observation_date"], "s": "fred", "y": y}
    return rows


def main(path):
    today = date.today()
    start = (today - timedelta(days=KEEP_DAYS)).isoformat()
    tsy, fred, status, whole = {}, {}, {}, True
    for year in range(int(start[:4]), today.year + 1):
        try:
            got = parse_treasury(get(TSY_URL % year))
            tsy.update(got)
            status[f"treasury {year}"] = f"ok, {len(got)} days"
        except Exception as e:
            whole = False
            status[f"treasury {year}"] = f"error: {type(e).__name__}: {e}"[:200]
    if not whole or not tsy or max(tsy) < (today - timedelta(days=5)).isoformat():
        try:
            # FRED wants one start date per series, or it sends everything since 1962
            fred = parse_fred(get("https://fred.stlouisfed.org/graph/fredgraph.csv?id=" + ",".join(FRED_IDS)
                                  + "&cosd=" + ",".join([start] * len(FRED_IDS))))
            status["fred"] = f"ok, {len(fred)} days"
        except Exception as e:
            status["fred"] = f"error: {type(e).__name__}: {e}"[:200]
    print(json.dumps(status, indent=1))
    rows = [r for d, r in sorted({**fred, **tsy}.items()) if d >= start]
    if not rows:
        sys.exit("no yields from any source")
    with open(path, "w") as f:
        json.dump({"updated": int(time.time() * 1000), "sources": status, "terms": TERMS, "rows": rows}, f,
                  separators=(",", ":"))
    print(f"{len(rows)} days written, newest {rows[-1]['d']} from {rows[-1]['s']}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "yields.json")
