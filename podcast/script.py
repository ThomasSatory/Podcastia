"""Écriture des scripts de dialogue (épisodes quotidiens et saison 0)."""
from __future__ import annotations

from typing import Any

from .fetch import Paper
from .llm import ask_json

OUTPUT_FORMAT = """Format de sortie (JSON) :
{
  "title": "titre de l'épisode",
  "description": "2-3 phrases pour la description du podcast",
  "new_concepts": ["notions de base expliquées dans cet épisode et pas encore connues de l'auditeur"],
  "lines": [ {"speaker": "<prénom exact d'un personnage>", "text": "réplique"} ]
}"""

STYLE_RULES = """Règles d'écriture (le texte sera lu par une synthèse vocale) :
- Français oral, naturel et vivant : relances, petites réactions ("Attends, tu veux dire que…"), humour léger, mais jamais de remplissage.
- Aucune mise en forme : pas de markdown, de listes, d'emojis, de parenthèses, d'URL, de formules mathématiques.
- Les nombres et sigles s'écrivent comme ils se prononcent quand c'est ambigu (« GPT-4 » → « GPT quatre », « 3,5 % » → « trois virgule cinq pour cent »).
- Les termes techniques anglais sont dits en anglais puis traduits ou expliqués la première fois.
- Répliques de 1 à 5 phrases ; alterner souvent les personnages.
- Utilise des analogies concrètes et des exemples tirés du développement logiciel et des assistants IA dans un produit.
- Termine par un récapitulatif rapide en trois idées à retenir."""


def _cast(cfg: dict[str, Any]) -> str:
    return "\n".join(f"- {s['name']} : {s['role']}" for s in cfg["speakers"])


def _known(known: list[str]) -> str:
    return ", ".join(known) if known else "aucune pour l'instant"


def _words(cfg: dict[str, Any], key: str) -> int:
    ep = cfg["episode"]
    return int(ep[key] * ep["words_per_minute"])


def _validate(script: dict, cfg: dict[str, Any]) -> dict:
    names = {s["name"] for s in cfg["speakers"]}
    first = cfg["speakers"][0]["name"]
    lines = []
    for line in script.get("lines", []):
        text = str(line.get("text", "")).strip()
        if not text:
            continue
        speaker = line.get("speaker") if line.get("speaker") in names else first
        lines.append({"speaker": speaker, "text": text})
    if not lines:
        raise ValueError("Script vide")
    script["lines"] = lines
    script.setdefault("new_concepts", [])
    return script


def write_daily(papers: list[tuple[Paper, str, dict]], known: list[str], cfg: dict[str, Any]) -> dict:
    """papers : liste de (Paper, texte intégral, notation)."""
    blocks = []
    for i, (p, text, score) in enumerate(papers, 1):
        blocks.append(
            f"=== PAPIER {i} ===\nTitre : {p.title}\nAuteurs : {', '.join(p.authors[:8])}\n"
            f"Pourquoi il a été retenu : {score.get('raison', '')}\n"
            f"Code : {p.github or 'non indiqué'}\n\nTexte :\n{text}"
        )
    prompt = f"""Écris le script de l'épisode quotidien d'un podcast qui explique la recherche en IA.

Auditeur : {cfg['profile']}

Notions déjà expliquées dans les épisodes précédents (ne les réexplique pas, un rappel d'une phrase suffit) :
{_known(known)}

Personnages :
{_cast(cfg)}

Déroulé :
1. Accroche courte et annonce des {len(papers)} papier(s).
2. Pour chaque papier : si une notion de base nécessaire n'est pas dans la liste des notions connues, l'expliquer d'abord simplement (1 à 3 minutes).
   Puis : le problème, l'idée clé, comment ça marche, les résultats, les limites (rôle du personnage sceptique),
   et ce que ça change concrètement pour quelqu'un qui intègre de l'IA dans un produit.
3. Conclusion.

Durée : aucune limite. Prends tout le temps nécessaire pour que chaque idée soit vraiment comprise, même si l'épisode dépasse trente minutes. Ne résume jamais et ne coupe jamais une explication pour tenir un format. Repère indicatif minimal : au moins {_words(cfg, 'daily_minutes')} mots, davantage dès que le sujet le demande.

{STYLE_RULES}

{OUTPUT_FORMAT}

Papiers :

{chr(10).join(blocks)}"""
    return _validate(ask_json(prompt, cfg), cfg)


def write_course(ep: dict[str, Any], known: list[str], cfg: dict[str, Any]) -> dict:
    prompt = f"""Écris le script de l'épisode {ep['number']} de la « saison 0 » d'un podcast qui enseigne les fondamentaux de l'IA moderne.

Titre : {ep['title']}
Notions à couvrir, dans un ordre logique : {', '.join(ep['topics'])}
Fil rouge : {ep['hook']}

Auditeur : {cfg['profile']}
Il a déjà entraîné un classifieur d'images et utilise RAG et MCP en pratique, mais ne connaît pas
le fonctionnement interne des modèles. Sers-toi de ce qu'il connaît comme point d'appui.

Notions déjà expliquées dans les épisodes précédents (rappel d'une phrase maximum) :
{_known(known)}

Personnages :
{_cast(cfg)}

Objectif : qu'à la fin, l'auditeur puisse expliquer chaque notion avec ses propres mots.
Construis progressivement, vérifie la compréhension par des questions du personnage candide,
et annonce en une phrase le sujet de l'épisode suivant s'il y en a un.

Durée : aucune limite. Prends tout le temps nécessaire pour que chaque idée soit vraiment comprise, même si l'épisode dépasse trente minutes. Ne résume jamais et ne coupe jamais une explication pour tenir un format. Repère indicatif minimal : au moins {_words(cfg, 'course_minutes')} mots, davantage dès que le sujet le demande.

{STYLE_RULES}

{OUTPUT_FORMAT}"""
    return _validate(ask_json(prompt, cfg), cfg)


def to_markdown(script: dict) -> str:
    out = [f"# {script.get('title', '')}", "", script.get("description", ""), ""]
    out += [f"**{l['speaker']}** : {l['text']}" for l in script["lines"]]
    return "\n\n".join(out) + "\n"
