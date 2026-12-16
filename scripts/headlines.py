"""Fetch market headlines from public RSS feeds and write them as JSON.

Runs in GitHub Actions on a schedule, so the browser app can read one
same-origin-friendly file instead of calling feeds that block browsers.
Only headline, link, source and time are kept.
"""
import json, sys, time, urllib.request, email.utils, re, html
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

FEEDS = [
    ("CNBC", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=100003114"),
    ("CNBC", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=20910258"),
    ("MarketWatch", "https://feeds.content.dowjones.io/public/rss/mw_topstories"),
    ("MarketWatch", "https://feeds.content.dowjones.io/public/rss/mw_marketpulse"),
    ("Yahoo Finance", "https://finance.yahoo.com/news/rssindex"),
    ("Federal Reserve", "https://www.federalreserve.gov/feeds/press_all.xml"),
    ("Nasdaq", "https://www.nasdaq.com/feed/rssoutbound?category=Markets"),
    ("Investing.com", "https://www.investing.com/rss/news_25.rss"),
]
UA = "Mozilla/5.0 (compatible; KestrelHeadlines/1.0; +https://github.com/panman93/kestrel)"


def parse_time(s):
    if not s:
        return None
    s = s.strip()
    try:
        return email.utils.parsedate_to_datetime(s).timestamp()
    except Exception:
        pass
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
    except Exception:
        return None


def local(tag):
    return tag.rsplit("}", 1)[-1]


def fetch(name, url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/rss+xml, application/xml, text/xml"})
    with urllib.request.urlopen(req, timeout=20) as r:
        data = r.read()
    root = ET.fromstring(data)
    out = []
    for el in root.iter():
        if local(el.tag) not in ("item", "entry"):
            continue
        f = {}
        for c in el:
            k = local(c.tag)
            if k == "link" and c.get("href"):
                f.setdefault("link", c.get("href"))
            elif c.text:
                f.setdefault(k, c.text.strip())
        title = html.unescape(re.sub(r"<[^>]+>", "", f.get("title", ""))).strip()
        link = f.get("link", "")
        t = parse_time(f.get("pubDate") or f.get("published") or f.get("updated") or f.get("date"))
        if title and link.startswith("https://") and t:
            out.append({"title": title[:240], "url": link, "src": name, "t": int(t * 1000)})
    return out


def main(path):
    items, status = [], {}
    for name, url in FEEDS:
        try:
            got = fetch(name, url)
            items += got
            status[url] = f"ok, {len(got)} items"
        except Exception as e:  # keep going if one feed fails
            status[url] = f"error: {type(e).__name__}: {e}"[:200]
    cutoff = (time.time() - 3 * 86400) * 1000
    seen, keep = set(), []
    for it in sorted(items, key=lambda x: -x["t"]):
        key = re.sub(r"\W+", "", it["title"].lower())[:80]
        if it["t"] < cutoff or key in seen:
            continue
        seen.add(key)
        keep.append(it)
    doc = {"updated": int(time.time() * 1000), "feeds": status, "items": keep[:80]}
    with open(path, "w") as f:
        json.dump(doc, f, ensure_ascii=False, indent=0)
    print(json.dumps(status, indent=1))
    print(f"{len(keep[:80])} headlines written")
    if not keep:
        sys.exit("no headlines from any feed")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "headlines.json")
