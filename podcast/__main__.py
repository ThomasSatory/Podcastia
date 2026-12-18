"""Point d'entrée.

  python -m podcast daily              # épisode quotidien (papiers du jour)
  python -m podcast weekly             # épisode de la semaine (le meilleur des papiers de la semaine)
  python -m podcast course --episode 1 # un épisode de la saison 0
  python -m podcast course --all       # toute la saison 0
  python -m podcast feed               # régénère le flux RSS
Option --script-only : écrit le script sans générer l'audio (pour juger le ton).
"""
from __future__ import annotations

import argparse
import logging
import sys
from datetime import date, datetime, timedelta

from . import config as C
from .feed import add_episode, build_feed
from .fetch import fetch_candidates, fetch_fulltext
from .script import to_markdown, write_course, write_daily
from .select import decide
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
    chosen, journal = decide(candidates, cfg, fetch_fulltext)
    C.write_json(C.STATE_DIR / "decisions" / f"{today.isoformat()}.json", journal)
    if not args.script_only:
        # Un papier relu et écarté ne sera pas relu les jours suivants.
        C.mark_covered([j["id"] for j in journal if not j.get("retenu")])
    if not chosen:
        log.info("Rien d'assez utile et solide aujourd'hui : pas d'épisode.")
        return 0
    papers = [(p, text, s) for p, s, text in chosen]
    script = write_daily(papers, C.known_concepts(), cfg)
    _publish(script, f"{today.isoformat()}-quotidien", cfg, args.script_only)
    # L'état n'est mis à jour qu'après réussite, pour pouvoir relancer en cas d'erreur.
    if not args.script_only:
        C.mark_covered([p.id for p, *_ in chosen])
        publies = C.STATE_DIR / "publies.json"  # papiers déjà racontés : l'épisode de la semaine ne les reprend pas
        C.write_json(publies, sorted(set(C.read_json(publies, [])) | {p.id for p, *_ in chosen}))
        C.add_concepts(script["new_concepts"])
    return 0


MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
        "septembre", "octobre", "novembre", "décembre"]


def _periode(debut: date, fin: date) -> str:
    if debut.month == fin.month:
        return f"du {debut.day} au {fin.day} {MOIS[fin.month - 1]}"
    return f"du {debut.day} {MOIS[debut.month - 1]} au {fin.day} {MOIS[fin.month - 1]}"


def cmd_weekly(args, cfg) -> int:
    """Épisode de la semaine : les papiers les plus marquants du lundi à aujourd'hui, en un seul épisode.
    Même agent éditorial que le quotidien, sur une fenêtre plus large ; les notes minimales sont celles de
    selection.weekly_* : un récapitulatif garde les meilleurs papiers de la semaine, même si aucun ne valait
    un épisode du jour à lui seul."""
    today = date.fromisoformat(args.date) if args.date else date.today()
    lundi = today - timedelta(days=today.weekday())
    fin = min(today, lundi + timedelta(days=4))
    sel = dict(cfg["selection"])
    sel["min_score"] = sel.get("weekly_min_score", sel["min_score"])
    sel["shortlist_min_score"] = sel.get("weekly_shortlist_min_score", sel["shortlist_min_score"])
    sel["shortlist_size"] = sel.get("weekly_shortlist_size", sel["shortlist_size"])
    sel["max_papers"] = sel.get("weekly_max_papers", sel["max_papers"])
    wcfg = {**cfg, "selection": sel}
    exclus = set(C.read_json(C.STATE_DIR / "publies.json", []))
    periode, slug = _periode(lundi, fin), f"{lundi.isoformat()}-semaine"
    journal_f = C.STATE_DIR / "decisions" / f"semaine-{lundi.isoformat()}.json"
    if args.audio_only:
        # Script déjà écrit (par exemple quand Gradium était occupé) : seulement l'audio et la publication.
        fichier = C.SCRIPTS_DIR / f"{slug}.json"
        if not fichier.exists():
            log.error("Pas de script pour la semaine %s : lance d'abord sans --audio-only", periode)
            return 1
        script = C.read_json(fichier, {})
        ids = [j["id"] for j in C.read_json(journal_f, []) if j.get("retenu")]
        return _publier_semaine(script, slug, periode, fin, ids, exclus, cfg, False)
    # Les papiers relus et écartés ces derniers jours restent candidats : la barre de la semaine est différente.
    candidates = fetch_candidates(fin, (fin - lundi).days + 2, exclus, sel.get("weekly_max_candidates", 60))
    log.info("Semaine %s : %d papiers candidats", _periode(lundi, fin), len(candidates))
    chosen, journal = decide(candidates, wcfg, fetch_fulltext)
    C.write_json(C.STATE_DIR / "decisions" / f"semaine-{lundi.isoformat()}.json", journal)
    if not chosen:
        log.info("Rien d'assez solide cette semaine : pas d'épisode.")
        return 0
    papers = [(p, text, s) for p, s, text in chosen]
    script = write_daily(papers, C.known_concepts(), cfg, semaine=periode)
    return _publier_semaine(script, slug, periode, fin, [p.id for p, *_ in chosen], exclus, cfg, args.script_only)


def _publier_semaine(script, slug, periode, fin, ids, exclus, cfg, script_only) -> int:
    titre = f"La semaine {periode} · {script.get('title', '')}".rstrip(" ·")
    stamp = datetime.combine(fin, datetime.now().time()).replace(microsecond=0).isoformat()
    if _publish(script, slug, cfg, script_only, {"title": titre, "date": stamp}):
        C.mark_covered(ids)
        C.write_json(C.STATE_DIR / "publies.json", sorted(exclus | set(ids)))
        C.add_concepts(script.get("new_concepts", []))
    return 0


def cmd_course(args, cfg) -> int:
    curriculum = C.load_curriculum()
    eps = curriculum if args.all else [e for e in curriculum if e["number"] == args.episode]
    if not eps:
        log.error("Épisode introuvable. Utilise --episode N ou --all.")
        return 1
    for ep in eps:
        n = ep["number"]
        slug = f"s00e{n:02d}"
        log.info("Les bases, épisode %d : %s", n, ep["title"])
        if args.audio_only:
            fichier = C.SCRIPTS_DIR / f"{slug}.json"
            if not fichier.exists():
                log.error("Pas de script pour l'épisode %d : lance d'abord --script-only", n)
                return 1
            script = C.read_json(fichier, {})
        else:
            # Notions déjà vues = celles des épisodes précédents du programme : les scripts
            # peuvent s'écrire à l'avance, dans l'ordre d'écoute.
            known = [t for e in curriculum if e["number"] < n for t in e["topics"]]
            script = write_course(ep, known, cfg)
        # Les bases forment un catalogue à écouter dans l'ordre : datées avant les épisodes
        # quotidiens (l'épisode du jour reste le plus récent) et numérotées.
        base = cfg["episode"].get("course_date", "2026-12-01")
        extra = {"date": f"{base}T{6 + n // 60:02d}:{n % 60:02d}:00", "episode": n,
                 "title": f"Les bases {n}/{len(curriculum)} · {script.get('title') or ep['title']}"}
        _publish(script, slug, cfg, args.script_only, extra)
        if not args.script_only:
            C.add_concepts(ep["topics"] + script.get("new_concepts", []))
    return 0


def cmd_idees(args, cfg) -> int:
    """Boîte à idées : liste les propositions, ou change le statut de l'une d'elles."""
    fichier = C.STATE_DIR / "idees.json"
    idees = C.read_json(fichier, [])
    if args.id is not None:
        idee = next((i for i in idees if i["id"] == args.id), None)
        if not idee:
            log.error("Idée %s introuvable", args.id)
            return 1
        idee["statut"] = args.statut
        C.write_json(fichier, idees)
    for i in sorted(idees, key=lambda i: -i.get("votes", 0)):
        print(f"#{i['id']:<3} {i.get('votes', 0):>3} votes  [{i.get('statut')}]  {i['sujet']}"
              + (f"  — {i['details']}" if i.get("details") else "") + (f"  ({i['prenom']})" if i.get("prenom") else ""))
    return 0


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    ap = argparse.ArgumentParser(prog="podcast")
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("daily", help="épisode quotidien")
    d.add_argument("--date", help="AAAA-MM-JJ (par défaut : aujourd'hui)")
    d.add_argument("--force", action="store_true", help="tourner même le week-end")
    d.add_argument("--script-only", action="store_true")
    w = sub.add_parser("weekly", help="épisode de la semaine")
    w.add_argument("--date", help="un jour de la semaine voulue, AAAA-MM-JJ (par défaut : aujourd'hui)")
    w.add_argument("--script-only", action="store_true")
    w.add_argument("--audio-only", action="store_true", help="synthétise l'audio du script de la semaine déjà écrit")
    c = sub.add_parser("course", help="saison 0")
    c.add_argument("--episode", type=int)
    c.add_argument("--all", action="store_true")
    c.add_argument("--script-only", action="store_true")
    c.add_argument("--audio-only", action="store_true", help="synthétise l'audio à partir des scripts déjà écrits")
    sub.add_parser("feed", help="régénère le flux RSS")
    i = sub.add_parser("idees", help="boîte à idées : liste, ou change un statut")
    i.add_argument("id", type=int, nargs="?")
    i.add_argument("statut", nargs="?", choices=["proposée", "retenue", "publiée", "écartée"], default="retenue")
    args = ap.parse_args()
    cfg = C.load_config()
    if args.cmd == "daily":
        return cmd_daily(args, cfg)
    if args.cmd == "weekly":
        return cmd_weekly(args, cfg)
    if args.cmd == "course":
        return cmd_course(args, cfg)
    if args.cmd == "idees":
        return cmd_idees(args, cfg)
    build_feed(cfg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
