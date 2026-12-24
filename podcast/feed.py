"""Publication : état des épisodes (state/episodes.json), flux RSS français et anglais, catalogue de la page
d'écoute, programme des bases, transcripts, et copie de la page et des résumés dans public/.

Une entrée de state/episodes.json :
  {"id": "s00e04" | "2026-12-14-semaine", "kind": "bases" | "semaine", "date": "...", "episode": 4,
   "papers": [{"id", "title", "url", "pdf"}],
   "actus": [{"title": {"fr", "en"}, "source", "url", "fellow"}], "langs": {"fr": {file, title, description, bytes, duration}, "en": {...}}}
Les anciennes entrées (une langue, champs à plat) sont migrées à la lecture.
"""
from __future__ import annotations

import logging
import shutil
from datetime import datetime, timezone
from email.utils import format_datetime
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from . import config as C

log = logging.getLogger(__name__)
CHAMPS_LANGUE = ("file", "title", "description", "bytes", "duration")


def paper_ref(pid: str, title: str) -> dict[str, str]:
    return {"id": pid, "title": title, "url": f"https://arxiv.org/abs/{pid}", "pdf": f"https://arxiv.org/pdf/{pid}"}


def actu_ref(a: dict[str, Any]) -> dict[str, Any]:
    """Actualité retenue (actus.py) → ce qu'on en publie : titres, source, lien d'origine et page Fellow News."""
    return {"title": a["titre"], "source": a.get("source") or "", "url": a["url"], "fellow": a.get("fellow")}


def _papiers_du_journal(eid: str) -> list[dict]:
    """Papiers d'un ancien épisode d'actualité, retrouvés dans le journal des décisions de l'agent éditorial."""
    nom = f"semaine-{eid[:10]}.json" if eid.endswith("-semaine") else f"{eid[:10]}.json"
    journal = C.read_json(C.STATE_DIR / "decisions" / nom, [])
    return [paper_ref(j["id"], j.get("titre", j["id"])) for j in journal if j.get("retenu")]


def migrate(e: dict[str, Any]) -> dict[str, Any]:
    """Ancienne entrée (sans "langs") → nouveau format, la version existante devenant le français."""
    if "langs" in e:
        return e
    eid = e.get("id") or Path(e["file"]).stem
    # Tout ce qui n'est pas un épisode des bases est de l'actualité : rangé avec l'épisode de la semaine.
    kind = "bases" if e.get("episode") else "semaine"
    out = {"id": eid, "kind": kind, "date": e["date"],
           "langs": {"fr": {k: e[k] for k in CHAMPS_LANGUE if k in e}}}
    if e.get("episode"):
        out["episode"] = int(e["episode"])
    if kind == "semaine":
        out["papers"] = e.get("papers") or _papiers_du_journal(eid)
    return out


def load_episodes() -> list[dict[str, Any]]:
    return [migrate(e) for e in C.read_json(C.EPISODES_FILE, [])]


def add_episode(eid: str, lang: str, version: dict[str, Any], **champs: Any) -> None:
    """Ajoute ou met à jour la version `lang` d'un épisode ; les autres langues sont conservées.
    champs : kind, date, episode, papers…"""
    eps = load_episodes()
    e = next((x for x in eps if x["id"] == eid), None)
    if e is None:
        e = {"id": eid, "langs": {}}
        eps.append(e)
    e.update({k: v for k, v in champs.items() if v is not None})
    e["langs"][lang] = version
    C.write_json(C.EPISODES_FILE, eps)


# --- Transcripts ---------------------------------------------------------------

def transcript_path(eid: str, lang: str) -> Path:
    return C.TRANSCRIPTS_DIR / f"{eid}.{lang}.json"


def write_transcript(eid: str, lang: str, title: str, script: dict, starts: list[float] | None = None) -> Path:
    from .script import clean_text

    lines = []
    for i, l in enumerate(script["lines"]):
        ligne = {"speaker": l["speaker"], "text": clean_text(l["text"])}
        if starts and i < len(starts):
            ligne["start"] = starts[i]
        lines.append(ligne)
    f = transcript_path(eid, lang)
    C.write_json(f, {"title": title, "lines": lines})
    return f


def _script(eid: str, lang: str) -> dict | None:
    return C.read_json(C.SCRIPTS_DIR / f"{eid}{C.suffixe(lang)}.json", None)


# --- Flux RSS ------------------------------------------------------------------

def _rss(cfg: dict[str, Any], eps: list[dict], lang: str, track: dict | None = None) -> str:
    pc = cfg["podcast"]
    base = pc["base_url"].rstrip("/")
    titre = pc["title"] if lang == "fr" else pc.get("title_en", pc["title"])
    desc = pc["description"] if lang == "fr" else pc.get("description_en", pc["description"])
    if track:
        titre = f"{titre} · {C.par_langue(track['nom'], lang)}"
        desc = C.par_langue(track.get("description") or desc, lang)
    items = []
    for e in eps:
        v = e["langs"].get(lang)
        if not v:
            continue
        dt = datetime.fromisoformat(e["date"]).replace(tzinfo=timezone.utc)
        h, rem = divmod(int(v.get("duration", 0)), 3600)
        m, s = divmod(rem, 60)
        items.append(f"""    <item>
      <title>{escape(v['title'])}</title>
      <description>{escape(v.get('description', ''))}</description>
      <guid isPermaLink="false">{escape(v['file'])}</guid>
      <pubDate>{format_datetime(dt)}</pubDate>
      <enclosure url="{base}/episodes/{escape(v['file'])}" length="{v.get('bytes', 0)}" type="audio/mpeg"/>
      <itunes:duration>{h:02d}:{m:02d}:{s:02d}</itunes:duration>{f"{chr(10)}      <itunes:episode>{e['episode']}</itunes:episode>" if e.get('episode') else ""}
    </item>""")
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd">
  <channel>
    <title>{escape(titre)}</title>
    <link>{base}</link>
    <description>{escape(desc)}</description>
    <language>{lang}</language>
    <itunes:author>{escape(pc.get('author', ''))}</itunes:author>
    <itunes:explicit>false</itunes:explicit>
{chr(10).join(items)}
  </channel>
</rss>
"""


# --- Construction du site ------------------------------------------------------

def _copier_web() -> None:
    """Page d'écoute (web/index.html) à la racine du site, résumés (web/revision/) mis en page dans public/revision/."""
    page = C.WEB_DIR / "index.html"
    if page.exists():
        shutil.copyfile(page, C.PUBLIC_DIR / "index.html")
    src = C.WEB_DIR / "revision"
    if src.is_dir():
        from .resume import publier
        publier(src, C.REVISION_DIR)


def build_feed(cfg: dict[str, Any]) -> None:
    from .config import load_curriculum

    eps = sorted(load_episodes(), key=lambda e: e["date"], reverse=True)
    C.write_json(C.EPISODES_FILE, eps)  # migration enregistrée
    C.PUBLIC_DIR.mkdir(parents=True, exist_ok=True)
    autres = cfg.get("parcours") or {}
    # Flux principal : les bases et l'actualité ; chaque autre parcours a ses flux (feed-<parcours>.xml, -en.xml).
    principaux = [e for e in eps if e.get("kind") not in autres]
    (C.PUBLIC_DIR / "feed.xml").write_text(_rss(cfg, principaux, "fr"), encoding="utf-8")
    (C.PUBLIC_DIR / "feed-en.xml").write_text(_rss(cfg, principaux, "en"), encoding="utf-8")
    for nom, track in autres.items():
        siens = [e for e in eps if e.get("kind") == nom]
        (C.PUBLIC_DIR / f"feed-{nom}.xml").write_text(_rss(cfg, siens, "fr", track), encoding="utf-8")
        (C.PUBLIC_DIR / f"feed-{nom}-en.xml").write_text(_rss(cfg, siens, "en", track), encoding="utf-8")
    _copier_web()

    programmes = {nom: load_curriculum(nom) for nom in C.noms_parcours(cfg)}
    parties = {(nom, c["number"]): c.get("part", "") for nom, cur in programmes.items() for c in cur}
    catalogue = []
    for e in eps:
        langs = {}
        for lang, v in e["langs"].items():
            # Transcript : écrit à la synthèse (avec les débuts de répliques) ; sinon depuis le script, sans timings.
            tr = transcript_path(e["id"], lang)
            if not tr.exists() and (s := _script(e["id"], lang)):
                write_transcript(e["id"], lang, v["title"], s)
            resume = C.REVISION_DIR / f"{e['id']}.{lang}.html"
            langs[lang] = {"title": v["title"], "description": v.get("description", ""),
                           "audio": f"episodes/{v['file']}", "duration": int(v.get("duration", 0)),
                           "transcript": f"transcripts/{tr.name}" if tr.exists() else None,
                           "revision": f"revision/{resume.name}" if resume.exists() else None}
        item = {"id": e["id"], "kind": e.get("kind", "semaine"), "date": e["date"]}
        if e.get("episode"):
            item["n"] = int(e["episode"])
            item["part"] = parties.get((item["kind"], int(e["episode"])), "")
        if e.get("kind") == "semaine":
            item["papers"] = [{k: p[k] for k in ("title", "url", "pdf") if k in p} for p in e.get("papers", [])]
            item["actus"] = e.get("actus", [])
        item["langs"] = langs
        catalogue.append(item)
    C.write_json(C.PUBLIC_DIR / "catalogue.json", catalogue)

    # Programme de chaque parcours (parties, titres, épisodes déjà publiés), lu par la page et le widget :
    # programme.json (les bases) et programme-<parcours>.json.
    for nom, curriculum in programmes.items():
        _programme(nom, curriculum, eps)
    # Liste des parcours pour la page : nom affiché, programme, flux.
    liste = [{"id": C.BASES, "nom": {"fr": "Débutant", "en": "Beginner"}, "programme": "programme.json",
              "flux": {"fr": "feed.xml", "en": "feed-en.xml"}}]
    for nom, track in autres.items():
        noms = track["nom"] if isinstance(track["nom"], dict) else {"fr": track["nom"], "en": track["nom"]}
        liste.append({"id": nom, "nom": noms, "programme": f"programme-{nom}.json",
                      "flux": {"fr": f"feed-{nom}.xml", "en": f"feed-{nom}-en.xml"}})
    C.write_json(C.PUBLIC_DIR / "parcours.json", liste)
    log.info("Site : %d épisodes, flux fr/en, catalogue et programmes à jour", len(eps))


def _programme(nom: str, curriculum: list[dict], eps: list[dict]) -> None:
    publies = {int(e["episode"]): e["langs"] for e in eps if e.get("episode") and e.get("kind", C.BASES) == nom}
    programme = []
    for c in curriculum:
        p = {"n": c["number"], "partie": c.get("part", ""), "titre": c["title"],
             "fichier": publies.get(c["number"], {}).get("fr", {}).get("file")}
        if c.get("title_en"):
            p["titre_en"] = c["title_en"]
        if c.get("part_en"):
            p["partie_en"] = c["part_en"]
        if en := publies.get(c["number"], {}).get("en"):
            p["fichier_en"] = en["file"]
        programme.append(p)
    fichier = "programme.json" if nom == C.BASES else f"programme-{nom}.json"
    C.write_json(C.PUBLIC_DIR / fichier, programme)
