"""Collect the daily history of two Treasury curve spreads and write it as JSON.

10-year minus 2-year (since 1976) and 10-year minus 3-month (since 1982), in
basis points, from FRED. FRED adds one value per business day and the page
fills in the newest days from yields.json, so a published copy is reused for
12 hours instead of downloading decades of data on every scheduled run.
"""
import csv, io, json, sys, time, urllib.request

URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=T10Y2Y,T10Y3M"
UA = "Mozilla/5.0 (compatible; KestrelYields/1.0; +https://github.com/panman93/kestrel)"
REUSE_SECONDS = 12 * 3600
MIN_ROWS = 10000  # about 12,600 in 2026; far fewer means a cut-off download


def bp(s):
    try:
        v = round(float(s) * 100)
    except (TypeError, ValueError):
        return None
    return v if -2000 < v < 2000 else None


def parse(data):
    rows = []
    for r in csv.DictReader(io.StringIO(data.decode("utf-8"))):
        a, b = bp(r["T10Y2Y"]), bp(r["T10Y3M"])
        if a is not None or b is not None:  # holidays are blank rows
            rows.append([r["observation_date"], a, b])
    return sorted(rows)


def recent(path):
    try:
        with open(path) as f:
            j = json.load(f)
        if len(j["rows"]) >= MIN_ROWS and 0 <= time.time() - j["updated"] / 1000 < REUSE_SECONDS:
            return j
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def main(path, published):
    out = recent(published)
    if out:
        print("published copy is recent; reusing it")
    else:
        with urllib.request.urlopen(urllib.request.Request(URL, headers={"User-Agent": UA}), timeout=60) as r:
            rows = parse(r.read())
        if len(rows) < MIN_ROWS:
            sys.exit(f"only {len(rows)} days from FRED")
        out = {"updated": int(time.time() * 1000), "cols": ["date", "10Y-2Y", "10Y-3M"], "rows": rows}
    with open(path, "w") as f:
        json.dump(out, f, separators=(",", ":"))
    print(f"{len(out['rows'])} days, {out['rows'][0][0]} to {out['rows'][-1][0]}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "spreads.json", sys.argv[2] if len(sys.argv) > 2 else "")
