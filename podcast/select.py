"""Notation de la pertinence des papiers par Claude, selon le profil de l'auditeur."""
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
    prompt = f"""Tu es l'éditeur d'un podcast quotidien sur la recherche en IA, écouté par une seule personne.

Profil de l'auditeur :
{cfg['profile']}

Voici les papiers candidats du jour (déjà pré-triés par les votes de la communauté Hugging Face) :

{listing}

Note chaque papier de 0 à 10 selon son intérêt POUR CET AUDITEUR :
- 9-10 : change sa façon de construire des produits IA, ou avancée majeure dont tout le monde parlera
- 6-8 : idée utile ou importante à connaître
- 0-5 : trop niche, incrémental ou hors de ses centres d'intérêt
Pénalise les papiers qui ne font que gagner 0,5 point sur un benchmark.

Format : une liste JSON d'objets {{"id": "...", "score": 0-10, "raison": "une phrase"}} pour TOUS les papiers."""
    scores = {s["id"]: s for s in ask_json(prompt, cfg) if isinstance(s, dict) and "id" in s}
    ranked = []
    for p in candidates:
        s = scores.get(p.id)
        if s and float(s.get("score", 0)) >= sel["min_score"]:
            ranked.append((p, s))
    ranked.sort(key=lambda ps: float(ps[1]["score"]), reverse=True)
    chosen = ranked[: sel["max_papers"]]
    for p, s in chosen:
        log.info("Retenu %s (%s/10) : %s — %s", p.id, s["score"], p.title, s.get("raison", ""))
    return chosen
