#!/usr/bin/env python3
"""Holt Nachrichten-Feeds und wählt die wichtigsten Themen aus.

Ein Thema zählt als wichtig, wenn mehrere seriöse Quellen darüber berichten.
Ergebnis: docs/news.json (wird von der App gelesen).
"""
import html
import json
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

# Reihenfolge = Priorität bei der Anzeige der Schlagzeile
FEEDS = [
    ("Tagesschau", "https://www.tagesschau.de/index~rss2.xml"),
    ("ZDFheute", "https://www.zdf.de/rss/zdf/nachrichten"),
    ("Deutsche Welle", "https://rss.dw.com/rdf/rss-de-all"),
    ("BBC World", "https://feeds.bbci.co.uk/news/world/rss.xml"),
    ("The Guardian", "https://www.theguardian.com/world/rss"),
    ("NPR", "https://feeds.npr.org/1001/rss.xml"),
    ("Al Jazeera", "https://www.aljazeera.com/xml/rss/all.xml"),
    ("France 24", "https://www.france24.com/en/rss"),
]
TOP_N = 5
MAX_AGE = timedelta(hours=30)
PER_FEED = 30
OUT = Path(__file__).parent / "docs" / "news.json"

STOP = set("""
der die das und ist ein eine einen einem eines von mit für auf den dem des nicht auch nach über aus bei wie
wird wurde sind hat haben sich dass oder zum zur noch nur mehr gegen vor wegen unter
the and for with that this from have has are was were will its into over after about says said more than
their they been not but who what when how new
""".split())


def local(tag):
    return tag.rsplit("}", 1)[-1]


def clean(text):
    text = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def parse_date(text):
    if not text:
        return None
    try:
        d = parsedate_to_datetime(text)
    except (TypeError, ValueError):
        try:
            d = datetime.fromisoformat(text.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.astimezone(timezone.utc)


def parse_feed(xml_bytes, source):
    """Liest RSS, RDF und Atom."""
    root = ET.fromstring(xml_bytes)
    items = []
    for el in root.iter():
        if local(el.tag) not in ("item", "entry"):
            continue
        f = {}
        for c in el:
            name = local(c.tag)
            if name == "link":
                f.setdefault("link", c.get("href") or (c.text or "").strip())
            elif name in ("title", "description", "summary", "pubDate", "published", "updated", "date"):
                f.setdefault(name, c.text or "")
        title = clean(f.get("title"))
        link = f.get("link", "")
        if not title or not link:
            continue
        items.append({
            "source": source,
            "title": title,
            "link": link,
            "summary": clean(f.get("description") or f.get("summary")),
            "date": parse_date(f.get("pubDate") or f.get("published") or f.get("updated") or f.get("date")),
        })
    return items


def tokens(item):
    words = re.findall(r"[a-zäöüß0-9]{4,}", (item["title"] + " " + item["summary"][:160]).lower())
    return {w for w in words if w not in STOP}


def similar(a, b):
    common = len(a & b)
    return common >= 3 and common / min(len(a), len(b)) >= 0.35


def cluster(items):
    clusters = []
    for it in sorted(items, key=lambda i: i["date"], reverse=True):
        it["tok"] = tokens(it)
        for c in clusters:
            if similar(it["tok"], c["tok"]):
                c["items"].append(it)
                break
        else:
            clusters.append({"tok": it["tok"], "items": [it]})
    for c in clusters:
        c["sources"] = {i["source"] for i in c["items"]}
        c["newest"] = max(i["date"] for i in c["items"])
    return sorted(clusters, key=lambda c: (len(c["sources"]), c["newest"]), reverse=True)


def shorten(text, n=220):
    if len(text) <= n:
        return text
    return text[:n].rsplit(" ", 1)[0].rstrip(",;:") + "…"


def build(clusters):
    out = []
    for c in clusters[:TOP_N]:
        members = sorted(c["items"], key=lambda i: i["order"])
        lead = members[0]
        seen, links = set(), []
        for m in members:
            if m["source"] not in seen:
                seen.add(m["source"])
                links.append({"source": m["source"], "url": m["link"]})
        out.append({
            "title": lead["title"],
            "summary": shorten(lead["summary"]),
            "sources": [l["source"] for l in links],
            "links": links,
        })
    return out


def main():
    now = datetime.now(timezone.utc)
    items = []
    for order, (name, url) in enumerate(FEEDS):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (news-briefing)"})
            with urllib.request.urlopen(req, timeout=20) as r:
                got = parse_feed(r.read(), name)
        except Exception as e:  # ein kaputter Feed darf nicht alles stoppen
            print(f"Übersprungen: {name}: {e}")
            continue
        for i in got[:PER_FEED]:
            i["date"] = i["date"] or now
            if now - i["date"] <= MAX_AGE:
                i["order"] = order
                items.append(i)
        print(f"{name}: {len(got)} Meldungen")
    if not items:
        sys.exit("Keine Meldungen geladen, alte news.json bleibt bestehen.")
    data = {"updated": now.isoformat(timespec="seconds"), "items": build(cluster(items))}
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(data['items'])} Themen gespeichert.")


if __name__ == "__main__":
    main()
