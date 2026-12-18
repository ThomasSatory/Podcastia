"""Agent éditorial : présélection des papiers sur leur résumé, puis lecture complète et décision
(utilité, portée et solidité pour le public du podcast)."""
from __future__ import annotations

import logging
from typing import Any

from .fetch import Paper
from .llm import ask_json

log = logging.getLogger(__name__)


def select_papers(candidates: list[Paper], cfg: dict[str, Any]) -> list[tuple[Paper, dict]]:
    if not candidates:
        return []
    sel = cfg["selection"]
    listing = "\n\n".join(
        f"ID: {p.id}\nTitre: {p.title}\nVotes Hugging Face: {p.upvotes}\nRésumé: {p.abstract[:1200]}"
        for p in candidates
    )
    prompt = f"""Tu es l'éditeur exigeant d'un podcast sur la recherche en IA, partagé à toute une équipe.
Chaque épisode prend du temps à des gens occupés : ne retiens que ce qui le vaut vraiment.

Public :
{cfg['profile']}

Voici les papiers candidats (déjà pré-triés par les votes de la communauté Hugging Face) :

{listing}

Pour chaque papier, juge :
- l'utilité : l'équipe en retire-t-elle quelque chose de concret (une technique à appliquer, un piège à éviter,
  une façon de mieux évaluer ou de réduire les coûts) ou une compréhension importante de l'évolution du domaine ?
- la portée : est-ce une avancée qui compte au-delà d'un sous-domaine, dont on reparlera ?
- la solidité : méthode et évaluation crédibles, résultats nets, code ou données disponibles si possible.

Note de 0 à 10 :
- 9-10 : avancée majeure ou papier qui change la façon de construire avec l'IA ; tout le monde devrait le connaître
- 7-8 : clairement utile et solide pour la plupart des membres de l'équipe
- 4-6 : intéressant mais niche, incrémental, ou trop peu solide pour être recommandé
- 0-3 : hors sujet pour ce public
Sois sévère : une période sans papier à 7 ou plus est normale. Pénalise les gains de quelques points sur un benchmark,
les papiers de pure théorie, les évaluations faibles et ce qui n'intéresse qu'un sous-domaine.

Format : une liste JSON d'objets {{"id": "...", "score": 0-10, "raison": "une phrase sur ce que l'équipe en retire"}} pour TOUS les papiers."""
    scores = {s["id"]: s for s in ask_json(prompt, cfg) if isinstance(s, dict) and "id" in s}
    ranked = []
    for p in candidates:
        s = scores.get(p.id)
        if s and float(s.get("score", 0)) >= sel.get("shortlist_min_score", 6):
            ranked.append((p, s))
    ranked.sort(key=lambda ps: float(ps[1]["score"]), reverse=True)
    shortlist = ranked[: sel.get("shortlist_size", 6)]
    for p, s in shortlist:
        log.info("Présélection %s (%s/10) : %s — %s", p.id, s["score"], p.title, s.get("raison", ""))
    return shortlist


def review_paper(paper: Paper, text: str, first: dict, cfg: dict[str, Any]) -> dict:
    """Deuxième étape : l'agent éditorial lit le texte intégral et décide."""
    prompt = f"""Tu es l'éditeur en chef d'un podcast sur la recherche en IA, partagé à toute une équipe.
Un premier tri sur le résumé a donné {first.get("score")}/10 à ce papier ({first.get("raison", "")}).
Lis maintenant le papier en entier et décide s'il mérite un épisode.

Public :
{cfg['profile']}

Critères, à juger sur le texte et pas sur les promesses du résumé :
- utilité : qu'est-ce que l'équipe en retire concrètement (technique applicable, piège à éviter, meilleure évaluation, coût) ?
- portée : est-ce important au-delà d'un sous-domaine ? en reparlera-t-on ?
- solidité : la méthode et l'évaluation tiennent-elles ? comparaisons honnêtes, ablations, résultats nets, code ou données disponibles ?
Méfie-toi des gains marginaux sur un benchmark, des évaluations faites maison, des comparaisons à des bases faibles.

Titre : {paper.title}
Votes Hugging Face : {paper.upvotes}
Code : {paper.github or "non indiqué"}

Texte :
{text}

Réponds en JSON : {{"retenir": true/false, "score": 0-10, "apport": "ce que l'équipe en retire, en une phrase",
"points_faibles": "les limites ou doutes principaux, en une phrase", "raison": "pourquoi tu le retiens ou l'écartes"}}"""
    return ask_json(prompt, cfg)


def decide(candidates: list[Paper], cfg: dict[str, Any], fetch_text) -> tuple[list[tuple[Paper, dict, str]], list[dict]]:
    """Présélection sur les résumés, puis lecture complète et décision. Renvoie (retenus, journal des décisions)."""
    sel = cfg["selection"]
    chosen, journal = [], []
    for p, first in select_papers(candidates, cfg):
        text = fetch_text(p, sel["fulltext_chars"])
        try:
            r = review_paper(p, text, first, cfg)
        except Exception as e:  # noqa: BLE001 - un papier illisible n'arrête pas la journée
            log.warning("Relecture impossible pour %s : %s", p.id, e)
            continue
        ok = bool(r.get("retenir")) and float(r.get("score", 0)) >= sel["min_score"]
        journal.append({"id": p.id, "titre": p.title, "tri": first.get("score"), **r, "retenu": ok})
        log.info("%s %s (%s/10) : %s", "Retenu" if ok else "Écarté", p.id, r.get("score"), r.get("raison", ""))
        if ok:
            chosen.append((p, {"score": r.get("score"), "raison": r.get("apport", "")}, text))
    chosen.sort(key=lambda x: float(x[1]["score"]), reverse=True)
    chosen = chosen[: sel["max_papers"]]
    # Le journal reflète les papiers vraiment racontés (weekly --audio-only et la page en relisent les "retenu") :
    # un papier jugé bon mais hors quota est marqué comme tel.
    gardes = {p.id for p, *_ in chosen}
    for j in journal:
        if j["retenu"] and j["id"] not in gardes:
            j["retenu"], j["hors_quota"] = False, True
    return chosen, journal
