"""Point d'entrée.

  python -m podcast daily              # épisode quotidien (papiers du jour)
  python -m podcast course --episode 1 # un épisode de la saison 0
  python -m podcast course --all       # toute la saison 0
  python -m podcast feed               # régénère le flux RSS
Option --script-only : écrit le script sans générer l'audio (pour juger le ton).
"""
from __future__ import annotations

import argparse
import logging
import sys
from datetime import date, datetime

from . import config as C
from .feed import add_episode, build_feed
from .fetch import fetch_candidates, fetch_fulltext
from .script import to_markdown, write_course, write_daily
from .select import select_papers
from .tts import duration_seconds, synthesize

log = logging.getLogger("podcast")


def _publish(script: dict, slug: str, cfg: dict, script_only: bool, extra: dict | None = None) -> bool:
    """extra : champs de l'entrée du flux à imposer (date, titre, numéro d'épisode)."""
    C.SCRIPTS_DIR.mkdir(parents=True, exist_ok=True)
    C.write_json(C.SCRIPTS_DIR / f"{slug}.json", script)
    (C.SCRIPTS_DIR / f"{slug}.md").write_text(to_markdown(script), encoding="utf-8")
    log.info("Script : %s", C.SCRIPTS_DIR / f"{slug}.md")
    if script_only:
        return False
    mp3 = C.EPISODES_DIR / f"{slug}.mp3"
    synthesize(script, cfg, mp3)
    add_episode({
        "file": mp3.name,
        "title": script.get("title", slug),
        "description": script.get("description", ""),
        "date": datetime.now().replace(microsecond=0).isoformat(),
        "bytes": mp3.stat().st_size,
        "duration": duration_seconds(mp3),
        **(extra or {}),
    })
    build_feed(cfg)
    return True


def cmd_daily(args, cfg) -> int:
    today = date.fromisoformat(args.date) if args.date else date.today()
    if today.weekday() >= 5 and not args.force:
        log.info("Week-end : pas d'épisode.")
        return 0
    sel = cfg["selection"]
    candidates = fetch_candidates(today, sel["lookback_days"], C.covered_ids(), sel["max_candidates"])
    log.info("%d papiers candidats", len(candidates))
    chosen = select_papers(candidates, cfg)
    if not chosen:
        log.info("Rien d'assez pertinent aujourd'hui : pas d'épisode.")
        return 0
    papers = [(p, fetch_fulltext(p, sel["fulltext_chars"]), s) for p, s in chosen]
    script = write_daily(papers, C.known_concepts(), cfg)
    _publish(script, f"{today.isoformat()}-quotidien", cfg, args.script_only)
    # L'état n'est mis à jour qu'après réussite, pour pouvoir relancer en cas d'erreur.
    if not args.script_only:
        C.mark_covered([p.id for p, _ in chosen])
        C.add_concepts(script["new_concepts"])
    return 0


def cmd_course(args, cfg) -> int:
    curriculum = C.load_curriculum()
    eps = curriculum if args.all else [e for e in curriculum if e["number"] == args.episode]
    if not eps:
        log.error("Épisode introuvable. Utilise --episode N ou --all.")
        return 1
    for ep in eps:
        log.info("Saison 0, épisode %d : %s", ep["number"], ep["title"])
        script = write_course(ep, C.known_concepts(), cfg)
        n = ep["number"]
        # Les bases forment un catalogue à écouter dans l'ordre : datées avant les épisodes
        # quotidiens (l'épisode du jour reste le plus récent) et numérotées.
        base = cfg["episode"].get("course_date", "2026-12-01")
        extra = {"date": f"{base}T06:{n:02d}:00", "episode": n,
                 "title": f"Les bases {n}/{len(curriculum)} · {script.get('title') or ep['title']}"}
        _publish(script, f"s00e{n:02d}", cfg, args.script_only, extra)
        if not args.script_only:
            C.add_concepts(ep["topics"] + script["new_concepts"])
    return 0


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    ap = argparse.ArgumentParser(prog="podcast")
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("daily", help="épisode quotidien")
    d.add_argument("--date", help="AAAA-MM-JJ (par défaut : aujourd'hui)")
    d.add_argument("--force", action="store_true", help="tourner même le week-end")
    d.add_argument("--script-only", action="store_true")
    c = sub.add_parser("course", help="saison 0")
    c.add_argument("--episode", type=int)
    c.add_argument("--all", action="store_true")
    c.add_argument("--script-only", action="store_true")
    sub.add_parser("feed", help="régénère le flux RSS")
    args = ap.parse_args()
    cfg = C.load_config()
    if args.cmd == "daily":
        return cmd_daily(args, cfg)
    if args.cmd == "course":
        return cmd_course(args, cfg)
    build_feed(cfg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
