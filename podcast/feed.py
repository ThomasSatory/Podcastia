"""Génération du flux RSS (à ajouter dans n'importe quelle appli de podcast)."""
from __future__ import annotations

import shutil
from datetime import datetime, timezone
from email.utils import format_datetime
from typing import Any
from xml.sax.saxutils import escape

from .config import EPISODES_FILE, PUBLIC_DIR, read_json, write_json


def add_episode(entry: dict[str, Any]) -> None:
    eps = [e for e in read_json(EPISODES_FILE, []) if e["file"] != entry["file"]]
    eps.append(entry)
    write_json(EPISODES_FILE, eps)


def build_feed(cfg: dict[str, Any]) -> None:
    pc = cfg["podcast"]
    base = pc["base_url"].rstrip("/")
    eps = sorted(read_json(EPISODES_FILE, []), key=lambda e: e["date"], reverse=True)
    items = []
    for e in eps:
        dt = datetime.fromisoformat(e["date"]).replace(tzinfo=timezone.utc)
        h, rem = divmod(e.get("duration", 0), 3600)
        m, s = divmod(rem, 60)
        items.append(f"""    <item>
      <title>{escape(e['title'])}</title>
      <description>{escape(e.get('description', ''))}</description>
      <guid isPermaLink="false">{escape(e['file'])}</guid>
      <pubDate>{format_datetime(dt)}</pubDate>
      <enclosure url="{base}/episodes/{escape(e['file'])}" length="{e.get('bytes', 0)}" type="audio/mpeg"/>
      <itunes:duration>{h:02d}:{m:02d}:{s:02d}</itunes:duration>{f"{chr(10)}      <itunes:episode>{e['episode']}</itunes:episode>" if e.get('episode') else ""}
    </item>""")
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd">
  <channel>
    <title>{escape(pc['title'])}</title>
    <link>{base}</link>
    <description>{escape(pc['description'])}</description>
    <language>{pc.get('language', 'fr')}</language>
    <itunes:author>{escape(pc.get('author', ''))}</itunes:author>
    <itunes:explicit>false</itunes:explicit>
{chr(10).join(items)}
  </channel>
</rss>
"""
    PUBLIC_DIR.mkdir(parents=True, exist_ok=True)
    (PUBLIC_DIR / "feed.xml").write_text(xml, encoding="utf-8")
    # Programme des bases (parties, titres, épisodes déjà publiés), lu par la page et le widget.
    from .config import load_curriculum
    publies = {int(e["episode"]): e["file"] for e in eps if e.get("episode")}
    programme = [{"n": c["number"], "partie": c.get("part", ""), "titre": c["title"], "fichier": publies.get(c["number"])}
                 for c in load_curriculum()]
    write_json(PUBLIC_DIR / "programme.json", programme)
    # Page d'écoute dans le navigateur (web/index.html), servie à la racine du site.
    page = PUBLIC_DIR.parent / "web" / "index.html"
    if page.exists():
        shutil.copyfile(page, PUBLIC_DIR / "index.html")
