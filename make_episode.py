#!/usr/bin/env python3
"""Make one episode of a daily 1911 Encyclopaedia Britannica podcast.

Each run:
  1. picks a random, not-yet-used article from the 1911 Britannica on Wikisource,
  2. turns it into an MP3 with text-to-speech,
  3. adds it to the podcast feed (feed.xml) and drops the oldest episodes.

Everything it keeps lives in the --site folder, which the GitHub workflow
publishes to GitHub Pages.
"""
import argparse
import asyncio
import datetime as dt
import email.utils
import json
import random
import re
import shutil
import sys
import time
from html import escape
from pathlib import Path
from urllib.parse import quote

import edge_tts
import requests
from bs4 import BeautifulSoup
from mutagen.mp3 import MP3

API = "https://en.wikisource.org/w/api.php"
PREFIX = "1911 Encyclopædia Britannica/"
# Wikimedia asks every script to say who it is. Put your own contact in here.
USER_AGENT = "EB1911DailyPodcast/1.0 (personal podcast feed; https://github.com/CalvinSiler/eb1911-daily)"

# Front matter and navigation pages that aren't real articles.
SKIP = re.compile(
    r"^(Volume \d|Index|Contributors|Preface|Prefatory|Abbreviations|Editorial Introduction)",
    re.I,
)
# Wikisource page furniture to strip before reading the text aloud.
STRIP = [
    ".ws-noexport", ".noprint", "#headertemplate", ".wst-header", ".mw-editsection",
    "sup", ".reference", ".references", ".pagenum", ".ws-pagenum", "table", "img",
    "style", "script", ".mwe-math-element", ".sisterproject", ".wst-sister",
]

session = requests.Session()
session.headers["User-Agent"] = USER_AGENT


def api(**params):
    params.update(format="json", formatversion=2, maxlag=5)
    for attempt in range(6):
        try:
            r = session.get(API, params=params, timeout=60)
            if r.status_code == 200:
                data = r.json()
                if data.get("error", {}).get("code") != "maxlag":
                    return data
        except requests.RequestException:
            pass
        time.sleep(2 ** attempt)
    raise RuntimeError(f"Wikisource API kept failing for {params}")


def build_index():
    """List every article title in the 1911 Britannica (about 40,000)."""
    titles, cont = [], {}
    while True:
        data = api(action="query", list="allpages", apprefix=PREFIX, apnamespace=0,
                   aplimit="max", apfilterredir="nonredirects", **cont)
        titles += [p["title"] for p in data["query"]["allpages"]]
        if "continue" not in data:
            break
        cont = data["continue"]
        time.sleep(0.5)
    out = []
    for t in titles:
        name = t[len(PREFIX):]
        if name and "/" not in name and not SKIP.match(name):
            out.append(t)
    return out


def html_to_paragraphs(html):
    soup = BeautifulSoup(html, "html.parser")
    for sel in STRIP:
        for el in soup.select(sel):
            el.decompose()
    paras = []
    for p in soup.find_all("p"):
        t = p.get_text(" ", strip=True)
        t = re.sub(r"\[\s*\d+\s*\]", "", t)          # leftover [1] footnote marks
        t = re.sub(r"\s+", " ", t)
        t = re.sub(r"\s+([,.;:!?)\]])", r"\1", t)    # "abacus ," -> "abacus,"
        t = re.sub(r"([(\[])\s+", r"\1", t)          # "( Lat." -> "(Lat."
        if t:
            paras.append(t)
    return paras


def fetch_article(title):
    data = api(action="parse", page=title, prop="text", redirects=1,
               disablelimitreport=1, disableeditsection=1)
    if "error" in data:
        return []
    return html_to_paragraphs(data["parse"]["text"])


def short_name(title):
    return title[len(PREFIX):] if title.startswith(PREFIX) else title


def wikisource_url(title):
    return "https://en.wikisource.org/wiki/" + quote(title.replace(" ", "_"))


async def speak(text, path, voice, rate):
    await edge_tts.Communicate(text, voice, rate=rate).save(str(path))


def write_feed(site, state, args):
    base = args.base_url.rstrip("/")
    items = []
    for ep in reversed(state["episodes"]):          # newest first
        url = f"{base}/episodes/{ep['file']}"
        items.append(f"""    <item>
      <title>{escape(ep['title'])}</title>
      <description>{escape(ep['description'])}</description>
      <link>{escape(ep['link'])}</link>
      <guid isPermaLink="false">{escape(ep['guid'])}</guid>
      <pubDate>{ep['pubDate']}</pubDate>
      <enclosure url="{escape(url)}" length="{ep['bytes']}" type="audio/mpeg"/>
      <itunes:duration>{ep['duration']}</itunes:duration>
      <itunes:explicit>false</itunes:explicit>
    </item>""")
    image = ""
    if (site / "cover.jpg").exists():
        image = (f'    <itunes:image href="{escape(base)}/cover.jpg"/>\n'
                 f'    <image><url>{escape(base)}/cover.jpg</url>'
                 f'<title>{escape(args.title)}</title><link>{escape(base)}/</link></image>\n')
    feed = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd" xmlns:atom="http://www.w3.org/2005/Atom">
  <channel>
    <title>{escape(args.title)}</title>
    <link>{escape(base)}/</link>
    <atom:link href="{escape(base)}/feed.xml" rel="self" type="application/rss+xml"/>
    <description>{escape(args.description)}</description>
    <language>en</language>
    <itunes:author>{escape(args.author)}</itunes:author>
    <itunes:category text="Education"/>
    <itunes:explicit>false</itunes:explicit>
{image}{chr(10).join(items)}
  </channel>
</rss>
"""
    (site / "feed.xml").write_text(feed, encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--site", default="site", help="folder that gets published")
    ap.add_argument("--base-url", required=True, help="public URL of that folder")
    ap.add_argument("--title", default="The 1911 Britannica, Daily")
    ap.add_argument("--description", default="One article a day from the eleventh edition "
                    "of the Encyclopaedia Britannica (1910–1911), read aloud by a "
                    "text-to-speech voice. Text from Wikisource; public domain.")
    ap.add_argument("--author", default="Encyclopaedia Britannica, 11th ed.")
    ap.add_argument("--voice", default="en-GB-RyanNeural",
                    help="edge-tts voice; list them with: edge-tts --list-voices")
    ap.add_argument("--rate", default="+0%", help="speed, e.g. +10%% or -5%%")
    ap.add_argument("--min-words", type=int, default=300)
    ap.add_argument("--max-words", type=int, default=3500,
                    help="about 150 spoken words per minute, so 3500 is ~23 min")
    ap.add_argument("--keep", type=int, default=30, help="episodes kept in the feed")
    ap.add_argument("--cover", default="cover.jpg", help="optional square cover image")
    args = ap.parse_args()

    site = Path(args.site)
    (site / "episodes").mkdir(parents=True, exist_ok=True)
    if Path(args.cover).exists():
        shutil.copy(args.cover, site / "cover.jpg")

    state_path, index_path = site / "state.json", site / "index.json"
    state = (json.loads(state_path.read_text()) if state_path.exists()
             else {"played": [], "episodes": []})
    if index_path.exists():
        index = json.loads(index_path.read_text())
    else:
        print("Building the article index (first run only)...")
        index = build_index()
        index_path.write_text(json.dumps(index, ensure_ascii=False))
        print(f"  {len(index)} articles")

    played = set(state["played"])
    candidates = [t for t in index if t not in played]
    if not candidates:                     # every article used: start over
        state["played"], candidates = [], list(index)
    random.shuffle(candidates)

    title, paras = None, []
    for t in candidates[:60]:
        p = fetch_article(t)
        words = sum(len(x.split()) for x in p)
        if args.min_words <= words <= args.max_words:
            title, paras = t, p
            break
        time.sleep(0.5)
    if not title:
        sys.exit("No article of the right length found this run; try again.")

    name = short_name(title)
    today = dt.datetime.now(dt.timezone.utc)
    print(f"Today's article: {name}")
    script = (f"From the eleventh edition of the Encyclopaedia Britannica, "
              f"published in 1911: {name}.\n\n" + "\n\n".join(paras) +
              f"\n\nThat was the article {name}, from the 1911 Encyclopaedia Britannica.")

    slug = re.sub(r"[^A-Za-z0-9]+", "-", name).strip("-")[:60] or "article"
    filename = f"{today:%Y-%m-%d}-{slug}.mp3"
    path = site / "episodes" / filename
    asyncio.run(speak(script, path, args.voice, args.rate))

    secs = int(MP3(path).info.length)
    first = paras[0]
    blurb = first if len(first) <= 400 else first[:400].rsplit(" ", 1)[0] + "…"
    state["played"].append(title)
    state["episodes"].append({
        "title": name,
        "description": f"{blurb}\n\nFull text: {wikisource_url(title)}",
        "link": wikisource_url(title),
        "guid": f"eb1911-{today:%Y%m%d}-{slug}",
        "pubDate": email.utils.format_datetime(today),
        "file": filename,
        "bytes": path.stat().st_size,
        "duration": f"{secs // 3600}:{secs % 3600 // 60:02d}:{secs % 60:02d}",
    })

    # Drop the oldest episodes so the site stays small.
    while len(state["episodes"]) > args.keep:
        old = state["episodes"].pop(0)
        (site / "episodes" / old["file"]).unlink(missing_ok=True)

    state_path.write_text(json.dumps(state, ensure_ascii=False, indent=1))
    write_feed(site, state, args)
    print(f"Done: {filename} ({secs // 60} min)")


if __name__ == "__main__":
    main()
