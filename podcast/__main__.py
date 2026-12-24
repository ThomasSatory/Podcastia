"""Point d'entrée. Chaque épisode existe en français et en anglais (--lang fr|en|all, défaut all) :
le script français est écrit d'abord, puis adapté en anglais ; l'audio est généré dans chaque langue.

  python -m podcast weekly                     # épisode de la semaine (l'actualité IA et les meilleurs papiers)
  python -m podcast course --episode 1         # un épisode des bases
  python -m podcast course --all --jobs 4      # toutes les bases (scripts en parallèle, audio un par un)
  python -m podcast course --parcours ingenieur --all --jobs 3   # le parcours ingénieur (config.yaml → parcours)
  python -m podcast resume --all --jobs 4      # résumés animés des bases (web/revision/)
  python -m podcast feed                       # régénère flux RSS, catalogue, programme, transcripts
  python -m podcast daily                      # épisode quotidien (plus planifié)
Options : --script-only (scripts sans audio, pour juger le ton), --audio-only (audio des scripts déjà écrits).
"""
from __future__ import annotations

import argparse
import logging
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from typing import Any, Callable

from . import config as C
from .actus import actus_semaine
from .feed import actu_ref, add_episode, build_feed, load_episodes, paper_ref, write_transcript
from .fetch import fetch_candidates, fetch_fulltext
from .script import adapt_english, plan_examples, to_markdown, write_course, write_daily
from .select import decide
from .tts import duration_seconds, synthesize

log = logging.getLogger("podcast")


def _langs(arg: str) -> list[str]:
    return list(C.LANGS) if arg == "all" else [arg]


def _script_file(eid: str, lang: str):
    return C.SCRIPTS_DIR / f"{eid}{C.suffixe(lang)}.json"


def _sauver(script: dict, eid: str, lang: str) -> None:
    f = _script_file(eid, lang)
    C.write_json(f, script)
    f.with_suffix(".md").write_text(to_markdown(script), encoding="utf-8")
    log.info("Script %s : %s", lang, f.with_suffix(".md"))


def _scripts(eid: str, langs: list[str], audio_only: bool, ecrire_fr: Callable[[], dict], cfg: dict) -> dict[str, dict]:
    """Scripts de l'épisode dans les langues voulues. Le français est écrit par ecrire_fr() (ou relu s'il existe
    et que seul l'anglais est demandé) ; l'anglais est adapté du français. --audio-only : scripts relus seulement."""
    if audio_only:
        out = {l: C.read_json(_script_file(eid, l), None) for l in langs}
        if manquants := [l for l, s in out.items() if not s]:
            raise FileNotFoundError(f"pas de script {'/'.join(manquants)} pour {eid} : lance d'abord sans --audio-only")
        return out
    fr = C.read_json(_script_file(eid, "fr"), None) if "fr" not in langs else None
    if fr is None:
        fr = ecrire_fr()
        _sauver(fr, eid, "fr")
    out = {"fr": fr} if "fr" in langs else {}
    if "en" in langs:
        out["en"] = adapt_english(fr, cfg)
        _sauver(out["en"], eid, "en")
    return out


def _plan(eid: str, sujet: str, notions: list[str], cfg: dict, contexte: str = "") -> dict | None:
    """Concertation sur les exemples avant l'écriture ; plan gardé dans output/scripts/<id>.plan.json."""
    try:
        plan = plan_examples(sujet, notions, cfg, contexte)
    except Exception as e:  # noqa: BLE001 - sans plan, le scénariste choisit seul ses exemples
        log.warning("Concertation sur les exemples impossible (%s) : on écrit sans plan", e)
        return None
    C.write_json(C.SCRIPTS_DIR / f"{eid}.plan.json", plan)
    return plan


def _audio(eid: str, lang: str, script: dict, cfg: dict, titre: str, **champs: Any) -> None:
    """Synthèse d'une langue, transcript avec les débuts de répliques, entrée dans state/episodes.json."""
    mp3 = C.EPISODES_DIR / f"{eid}{C.suffixe(lang)}.mp3"
    starts = synthesize(script, cfg, mp3, lang)
    write_transcript(eid, lang, titre, script, starts)
    add_episode(eid, lang, {"file": mp3.name, "title": titre, "description": script.get("description", ""),
                            "bytes": mp3.stat().st_size, "duration": duration_seconds(mp3)}, **champs)


def cmd_daily(args, cfg) -> int:
    """Épisode quotidien : n'est plus planifié (un épisode par semaine suffit), gardé pour un besoin ponctuel."""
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
    slug, langs = f"{today.isoformat()}-quotidien", _langs(args.lang)
    def fr() -> dict:
        plan = _plan(slug, "les papiers du jour : " + " ; ".join(p.title for p, *_ in papers), [], cfg, _resumes(papers))
        return write_daily(papers, C.known_concepts(), cfg, plan=plan)
    scripts = _scripts(slug, langs, False, fr, cfg)
    if args.script_only:
        return 0
    refs = [paper_ref(p.id, p.title) for p, *_ in papers]
    stamp = datetime.now().replace(microsecond=0).isoformat()
    for lang, script in scripts.items():
        _audio(slug, lang, script, cfg, script.get("title", slug), kind="semaine", date=stamp, papers=refs)
    build_feed(cfg)
    # L'état n'est mis à jour qu'après réussite, pour pouvoir relancer en cas d'erreur.
    C.mark_covered([p.id for p, *_ in chosen])
    publies = C.STATE_DIR / "publies.json"  # papiers déjà racontés : l'épisode de la semaine ne les reprend pas
    C.write_json(publies, sorted(set(C.read_json(publies, [])) | {p.id for p, *_ in chosen}))
    C.add_concepts(_script_fr(slug).get("new_concepts", []))
    return 0


def _resumes(papers) -> str:
    """Contexte de la concertation sur les exemples : titres et résumés des papiers."""
    return "\nPapiers :\n" + "\n".join(f"- {p.title} : {p.abstract[:1500]}" for p, *_ in papers) + "\n"


def _script_fr(eid: str) -> dict:
    return C.read_json(_script_file(eid, "fr"), {})


MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
        "septembre", "octobre", "novembre", "décembre"]


MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December"]


def _periode(debut: date, fin: date) -> str:
    if debut.month == fin.month:
        return f"du {debut.day} au {fin.day} {MOIS[fin.month - 1]}"
    return f"du {debut.day} {MOIS[debut.month - 1]} au {fin.day} {MOIS[fin.month - 1]}"


def _period(debut: date, fin: date) -> str:
    if debut.month == fin.month:
        return f"{MONTHS[fin.month - 1]} {debut.day}–{fin.day}"
    return f"{MONTHS[debut.month - 1]} {debut.day} – {MONTHS[fin.month - 1]} {fin.day}"


def cmd_weekly(args, cfg) -> int:
    """Épisode de la semaine, publié le dimanche : l'actualité IA (actus.py) puis les papiers les plus marquants du
    lundi à aujourd'hui (dimanche compris), en un seul épisode, pour laisser toute la semaine suivante pour l'écouter.
    Une semaine sans papier assez solide garde son épisode si elle a de l'actualité, et inversement.
    Même agent éditorial que le quotidien, sur une fenêtre plus large ; les notes minimales sont celles de
    selection.weekly_* : un récapitulatif garde les meilleurs papiers de la semaine, même si aucun ne valait
    un épisode du jour à lui seul."""
    today = date.fromisoformat(args.date) if args.date else date.today()
    lundi = today - timedelta(days=today.weekday())
    fin = min(today, lundi + timedelta(days=6))
    sel = dict(cfg["selection"])
    sel["min_score"] = sel.get("weekly_min_score", sel["min_score"])
    sel["shortlist_min_score"] = sel.get("weekly_shortlist_min_score", sel["shortlist_min_score"])
    sel["shortlist_size"] = sel.get("weekly_shortlist_size", sel["shortlist_size"])
    sel["max_papers"] = sel.get("weekly_max_papers", sel["max_papers"])
    wcfg = {**cfg, "selection": sel}
    exclus = set(C.read_json(C.STATE_DIR / "publies.json", []))
    periode, slug, langs = _periode(lundi, fin), f"{lundi.isoformat()}-semaine", _langs(args.lang)
    journal_f = C.STATE_DIR / "decisions" / f"semaine-{lundi.isoformat()}.json"
    actus_f = C.STATE_DIR / "decisions" / f"actus-{lundi.isoformat()}.json"
    noms = {"fr": periode, "en": _period(lundi, fin)}
    if not args.audio_only and not args.force and any(e["id"] == slug for e in load_episodes()):
        # Une semaine déjà publiée (par exemple un vendredi, avant le passage au dimanche) n'est pas écrasée.
        log.info("Semaine %s : épisode déjà publié (--force pour le refaire).", periode)
        return 0
    if args.audio_only:
        # Scripts déjà écrits (par exemple quand Gradium était occupé) : seulement l'audio et la publication.
        try:
            scripts = _scripts(slug, langs, True, dict, cfg)
        except FileNotFoundError as e:
            log.error("Semaine %s : %s", periode, e)
            return 1
        refs = [paper_ref(j["id"], j.get("titre", j["id"])) for j in C.read_json(journal_f, []) if j.get("retenu")]
        actus = [actu_ref(a) for a in C.read_json(actus_f, [])]
        return _publier_semaine(scripts, slug, noms, fin, refs, actus, exclus, cfg)
    # Les papiers relus et écartés ces derniers jours restent candidats : la barre de la semaine est différente.
    candidates = fetch_candidates(fin, (fin - lundi).days + 2, exclus, sel.get("weekly_max_candidates", 60))
    log.info("Semaine %s : %d papiers candidats", periode, len(candidates))
    chosen, journal = decide(candidates, wcfg, fetch_fulltext)
    C.write_json(journal_f, journal)
    papers = [(p, text, s) for p, s, text in chosen]
    actus = actus_semaine(lundi, fin, periode, _actus_racontees(slug), [p.title for p, *_ in papers], cfg)
    C.write_json(actus_f, actus)
    if not papers and not actus:
        log.info("Rien d'assez solide cette semaine : pas d'épisode.")
        return 0
    refs, refs_actus = [paper_ref(p.id, p.title) for p, *_ in papers], [actu_ref(a) for a in actus]
    def fr() -> dict:
        # Les exemples servent à expliquer les notions des papiers ; l'actualité se raconte sans.
        plan = _plan(slug, f"les papiers de recherche IA de la semaine ({periode})", [], cfg, _resumes(papers)) if papers else None
        script = write_daily(papers, C.known_concepts(), cfg, semaine=periode, plan=plan, actus=actus)
        # « L'essentiel » d'un script précédent de la même semaine (un essai, --force) ne vaut plus.
        (C.SCRIPTS_DIR / f"{slug}.essentiel.json").unlink(missing_ok=True)
        return script
    scripts = _scripts(slug, langs, False, fr, cfg)
    if args.script_only:
        # « L'essentiel » aussi, pour relire l'ensemble avant l'audio (gardé et réutilisé ensuite).
        from .resume import publish_essentiel
        publish_essentiel(slug, refs, scripts.get("fr") or _script_fr(slug), cfg, list(scripts), refs_actus)
        return 0
    return _publier_semaine(scripts, slug, noms, fin, refs, refs_actus, exclus, cfg)


def _actus_racontees(slug: str) -> set[str]:
    """Liens des actualités déjà racontées dans les autres épisodes publiés."""
    return {a["url"] for e in load_episodes() if e["id"] != slug for a in e.get("actus", [])}


def _publier_semaine(scripts: dict[str, dict], slug: str, noms: dict[str, str], fin: date, refs: list[dict],
                     actus: list[dict], exclus: set[str], cfg: dict) -> int:
    from .resume import publish_essentiel

    stamp = datetime.combine(fin, datetime.now().time()).replace(microsecond=0).isoformat()
    for lang, script in scripts.items():
        prefixe = f"La semaine {noms['fr']}" if lang == "fr" else f"The week of {noms['en']}"
        titre = f"{prefixe} · {script.get('title', '')}".rstrip(" ·")
        _audio(slug, lang, script, cfg, titre, kind="semaine", date=stamp, papers=refs, actus=actus)
    # « L'essentiel » : l'actualité en bref, puis par papier, l'idée, les points clés, ce que ça change, les limites, et le lien.
    publish_essentiel(slug, refs, scripts.get("fr") or _script_fr(slug), cfg, list(scripts), actus)
    build_feed(cfg)
    C.mark_covered([r["id"] for r in refs])
    C.write_json(C.STATE_DIR / "publies.json", sorted(exclus | {r["id"] for r in refs}))
    C.add_concepts(_script_fr(slug).get("new_concepts", []))
    return 0


def _selection(args, cfg) -> tuple[str, list[dict], list[dict]]:
    """Parcours, programme complet et épisodes demandés (--episode N, --episodes 3,5-8 ou --all)."""
    parcours = args.parcours
    curriculum = C.load_curriculum(parcours)
    if args.all:
        return parcours, curriculum, curriculum
    voulus: set[int] = set()
    if args.episode:
        voulus.add(args.episode)
    for morceau in filter(None, (getattr(args, "episodes", None) or "").split(",")):
        a, _, b = morceau.partition("-")
        voulus.update(range(int(a), int(b or a) + 1))
    return parcours, curriculum, [e for e in curriculum if e["number"] in voulus]


def cmd_course(args, cfg) -> int:
    parcours, curriculum, eps = _selection(args, cfg)
    if not eps:
        log.error("Épisode introuvable. Utilise --episode N, --episodes 1,3-5 ou --all.")
        return 1
    tcfg = C.config_parcours(cfg, parcours)   # profil et rôles du parcours, pour l'écriture
    track = tcfg.get("track")
    langs, total = _langs(args.lang), len(curriculum)

    def ecrire(ep: dict) -> dict[str, dict] | None:
        n, slug = ep["number"], C.episode_id(parcours, ep["number"], cfg)
        log.info("Parcours %s, épisode %d : %s", parcours, n, ep["title"])
        # Notions déjà vues = celles des épisodes précédents du programme : les scripts
        # peuvent s'écrire à l'avance, dans l'ordre d'écoute, et en parallèle.
        known = [t for e in curriculum if e["number"] < n for t in e["topics"]]

        def fr() -> dict:
            plan = _plan(slug, f"{ep['title']} — {ep['hook']}", ep["topics"], tcfg)
            rappels = [e for e in curriculum if e["number"] in (ep.get("rappels") or []) and e["number"] < n]
            suivant = next((e for e in curriculum if e["number"] == n + 1), None)
            return write_course(ep, known, tcfg, plan, rappels, suivant, len(curriculum))
        try:
            return _scripts(slug, langs, args.audio_only, fr, tcfg)
        except Exception as e:  # noqa: BLE001 - un épisode en échec n'empêche pas les autres
            log.error("Épisode %d : %s", n, e)
            return None

    with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        resultats = list(pool.map(ecrire, eps))
    echecs = sum(r is None for r in resultats)
    if args.script_only:
        return 1 if echecs else 0
    # L'audio reste séquentiel : une seule session Gradium à la fois.
    base = track["date"] if track else cfg["episode"].get("course_date", "2026-12-01")
    for ep, scripts in zip(eps, resultats):
        if not scripts:
            continue
        n, eid = ep["number"], C.episode_id(parcours, ep["number"], cfg)
        # Un parcours forme un catalogue à écouter dans l'ordre : daté avant les épisodes de la semaine
        # (le dernier épisode d'actualité reste le plus récent) et numéroté.
        champs = {"kind": parcours, "episode": n, "date": f"{base}T{6 + n // 60:02d}:{n % 60:02d}:00"}
        for lang, script in scripts.items():
            nom = script.get("title") or (ep["title"] if lang == "fr" else ep.get("title_en", ep["title"]))
            prefixe = (_tr_court(track, lang) if track else ("Les bases" if lang == "fr" else "Basics"))
            titre = f"{prefixe} {n}/{total} · {nom}"
            try:
                _audio(eid, lang, script, cfg, titre, **champs)
            except Exception as e:  # noqa: BLE001
                log.error("Audio de l'épisode %d (%s) : %s", n, lang, e)
                echecs += 1
        build_feed(cfg)
        if not track:   # notions connues : celles du public des bases, qui sert aussi à l'épisode de la semaine
            C.add_concepts(ep["topics"] + _script_fr(eid).get("new_concepts", []))
    return 1 if echecs else 0


def _tr_court(track: dict, lang: str) -> str:
    return C.par_langue(track.get("titre_court") or track["nom"], lang)


def cmd_resume(args, cfg) -> int:
    """Résumés d'un parcours (web/revision/<id>.<lang>.json) : français d'après le script, puis anglais par traduction."""
    from .resume import translate_resume, write_resume

    parcours, curriculum, eps = _selection(args, cfg)
    if not eps:
        log.error("Épisode introuvable. Utilise --episode N, --episodes 1,3-5 ou --all.")
        return 1
    tcfg = C.config_parcours(cfg, parcours)
    langs, dossier = _langs(args.lang), C.WEB_DIR / "revision"
    dossier.mkdir(parents=True, exist_ok=True)

    def une(ep: dict) -> bool:
        slug = C.episode_id(parcours, ep["number"], cfg)
        fr_f, en_f = dossier / f"{slug}.fr.json", dossier / f"{slug}.en.json"
        try:
            if ("fr" in langs or not fr_f.exists()) and (args.force or not fr_f.exists()):
                script = _script_fr(slug)
                if not script.get("lines"):
                    raise FileNotFoundError("pas de script français : lance d'abord course --script-only")
                plan = C.read_json(C.SCRIPTS_DIR / f"{slug}.plan.json", None)
                C.write_json(fr_f, write_resume(ep, script, tcfg, plan, curriculum))
                log.info("Résumé : %s", fr_f)
            # Retraduit si le français a changé depuis ; une minute de marge, car git pull écrit les deux fichiers à la suite.
            if "en" in langs and (args.force or not en_f.exists() or en_f.stat().st_mtime + 60 < fr_f.stat().st_mtime):
                C.write_json(en_f, translate_resume(C.read_json(fr_f, {}), cfg))
                log.info("Résumé : %s", en_f)
            return True
        except Exception as e:  # noqa: BLE001
            log.error("Résumé de l'épisode %d : %s", ep["number"], e)
            return False

    with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        ok = list(pool.map(une, eps))
    if not args.no_feed:
        build_feed(cfg)
    return 0 if all(ok) else 1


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
    d.add_argument("--lang", choices=["fr", "en", "all"], default="all")
    w = sub.add_parser("weekly", help="épisode de la semaine (planifié le dimanche)")
    w.add_argument("--date", help="un jour de la semaine voulue, AAAA-MM-JJ (par défaut : aujourd'hui)")
    w.add_argument("--script-only", action="store_true")
    w.add_argument("--force", action="store_true", help="refaire une semaine déjà publiée")
    w.add_argument("--audio-only", action="store_true", help="synthétise l'audio du script de la semaine déjà écrit")
    w.add_argument("--lang", choices=["fr", "en", "all"], default="all")
    parcours = C.noms_parcours(C.load_config())
    c = sub.add_parser("course", help="les épisodes d'un parcours (les bases par défaut)")
    c.add_argument("--parcours", choices=parcours, default=C.BASES)
    c.add_argument("--episode", type=int)
    c.add_argument("--episodes", help="liste, par exemple 1,3-5")
    c.add_argument("--all", action="store_true")
    c.add_argument("--script-only", action="store_true")
    c.add_argument("--audio-only", action="store_true", help="synthétise l'audio à partir des scripts déjà écrits")
    c.add_argument("--lang", choices=["fr", "en", "all"], default="all")
    c.add_argument("--jobs", type=int, default=1, help="scripts écrits en parallèle (l'audio reste séquentiel)")
    r = sub.add_parser("resume", aliases=["revision"], help="résumés animés d'un parcours (web/revision/)")
    r.add_argument("--parcours", choices=parcours, default=C.BASES)
    r.add_argument("--episode", type=int)
    r.add_argument("--episodes", help="liste, par exemple 1,3-5")
    r.add_argument("--all", action="store_true")
    r.add_argument("--lang", choices=["fr", "en", "all"], default="all")
    r.add_argument("--jobs", type=int, default=1)
    r.add_argument("--force", action="store_true", help="réécrit les résumés existants")
    r.add_argument("--no-feed", action="store_true",
                   help="ne republie pas le site (la prochaine publication s'en chargera)")
    sub.add_parser("feed", help="régénère flux RSS, catalogue, programme et transcripts")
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
    if args.cmd in ("resume", "revision"):
        return cmd_resume(args, cfg)
    if args.cmd == "idees":
        return cmd_idees(args, cfg)
    build_feed(cfg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
