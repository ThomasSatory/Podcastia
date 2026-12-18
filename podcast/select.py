"""Notation des papiers par Claude : utilité, portée et solidité pour le public du podcast."""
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
    prompt = f"""Tu es l'éditeur exigeant d'un podcast quotidien sur la recherche en IA, partagé à toute une équipe.
Chaque épisode prend du temps à des gens occupés : ne retiens que ce qui le vaut vraiment.

Public :
{cfg['profile']}

Voici les papiers candidats du jour (déjà pré-triés par les votes de la communauté Hugging Face) :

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
Sois sévère : un jour sans papier à 7 ou plus est normal. Pénalise les gains de quelques points sur un benchmark,
les papiers de pure théorie, les évaluations faibles et ce qui n'intéresse qu'un sous-domaine.

Format : une liste JSON d'objets {{"id": "...", "score": 0-10, "raison": "une phrase sur ce que l'équipe en retire"}} pour TOUS les papiers."""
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
