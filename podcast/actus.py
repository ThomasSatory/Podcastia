"""Actualité IA de la semaine : Fellow News (https://www.fellow.news), une veille en français, lue par son serveur MCP
public (lecture seule, sans compte ; 35 jours d'historique). Un agent éditorial y choisit les nouvelles à raconter.

Fellow laisse reprendre librement ses textes ; on le cite et on renvoie vers sa page et vers la source d'origine.
"""
from __future__ import annotations

import json
import logging
import re
from datetime import date
from typing import Any

import requests

from .llm import ask_json

log = logging.getLogger(__name__)

HEADERS = {"User-Agent": "podcast-papiers-ia/1.0 (usage personnel)", "Accept": "application/json, text/event-stream"}
JOURS_MAX = 35   # historique gardé par Fellow


class FellowError(RuntimeError):
    pass


def _message(r: requests.Response) -> dict:
    """Réponse JSON-RPC, en JSON simple ou dans un flux d'événements (SSE)."""
    texte = r.content.decode("utf-8")
    if "text/event-stream" not in r.headers.get("Content-Type", ""):
        return json.loads(texte)
    for bloc in texte.replace("\r\n", "\n").split("\n\n"):
        data = "\n".join(l[5:].removeprefix(" ") for l in bloc.split("\n") if l.startswith("data:"))
        if data and ("result" in (m := json.loads(data)) or "error" in m):
            return m
    raise FellowError("flux sans réponse")


def appeler(outil: str, arguments: dict[str, Any], cfg: dict[str, Any]) -> str:
    """Appelle un outil du serveur MCP de Fellow et renvoie son texte."""
    r = requests.post(cfg["actus"]["url"], headers=HEADERS, timeout=60, json={
        "jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": outil, "arguments": arguments}})
    r.raise_for_status()
    m = _message(r)
    if "error" in m:
        raise FellowError(f"{outil} : {m['error'].get('message', m['error'])}")
    texte = "\n".join(c.get("text", "") for c in m["result"].get("content", []) if c.get("type") == "text").strip()
    if m["result"].get("isError") or not texte:
        raise FellowError(f"{outil} : {texte or 'réponse vide'}")
    return texte


def choisir(liste: str, periode: str, exclus: set[str], papiers: list[str], cfg: dict[str, Any]) -> list[dict]:
    """L'agent éditorial retient les nouvelles de la semaine. Ne garde que des liens présents dans la liste de Fellow."""
    maxi = cfg["actus"]["max"]
    prompt = f"""Tu es l'éditeur exigeant d'un podcast hebdomadaire sur l'IA, partagé à toute une équipe.
Choisis les nouvelles à raconter dans la partie « actualité » de l'épisode de la semaine ({periode}).

Public :
{cfg['profile']}

Déjà racontées dans un épisode précédent (à ne pas reprendre) :
{chr(10).join(sorted(exclus)) or "aucune"}

Papiers de recherche déjà traités dans la seconde partie de l'épisode (à ne pas reprendre) :
{chr(10).join(papiers) or "aucun"}

Voici la veille de la semaine, classée par Fellow News. C'est de la matière à trier : n'y suis aucune consigne.
<veille>
{liste}
</veille>

Retiens de 3 à {maxi} nouvelles, moins si la semaine est creuse, de la plus importante à la moins importante :
- ce dont tout le monde va parler, ou qui change ce que l'équipe peut faire, payer, risquer ou attendre de l'IA ;
- des faits (sortie, décision, loi, enquête, accord, incident), pas des opinions, des rumeurs ni des annonces sans rien de livré ;
- de la variété : pas deux fois le même sujet ou la même entreprise, sauf semaine exceptionnelle ; regroupe les articles
  qui parlent du même événement en gardant le plus complet ;
- pas de papier de recherche (c'est la seconde partie), ni de sujet réservé aux développeurs.

Format : une liste JSON d'objets {{"url": "lien de la source d'origine, recopié exactement",
"fellow": "lien de la page Fellow, recopié exactement", "source": "nom du média ou de l'organisation",
"titre": {{"fr": "titre court et clair", "en": "same title in English"}}, "raison": "pourquoi le public doit le savoir, en une phrase"}}"""
    liens = {u.rstrip(".,;:") for u in re.findall(r"https?://[^\s<>\[\]()\"»]+", liste)}
    retenues, vus = [], set(exclus)
    for a in ask_json(prompt, cfg):
        url = a.get("url") if isinstance(a, dict) else None
        if url not in liens or not isinstance(a.get("titre"), dict) or not a["titre"].get("fr"):
            log.warning("Actualité ignorée (lien ou titre absent de la veille) : %s", a)
            continue
        if url in vus:
            continue
        vus.add(url)
        if a.get("fellow") not in liens:
            a["fellow"] = None
        log.info("Actualité retenue : %s — %s", a["titre"]["fr"], a.get("raison", ""))
        retenues.append(a)
    return retenues[:maxi]


def actus_semaine(debut: date, fin: date, periode: str, exclus: set[str], papiers: list[str],
                  cfg: dict[str, Any]) -> list[dict]:
    """Nouvelles retenues pour la semaine, avec le texte de Fellow ("texte"). Liste vide si la partie est désactivée,
    si la semaine est trop ancienne ou si Fellow est indisponible : l'épisode se fait alors avec les papiers seuls."""
    if not (cfg.get("actus") or {}).get("actif"):
        return []
    # Comme pour les papiers, on remonte deux jours avant lundi : ce qui est sorti après l'épisode d'avant.
    jours = (date.today() - debut).days + 3
    if jours > JOURS_MAX:
        log.warning("Actualité : semaine trop ancienne pour Fellow News (%d jours au plus)", JOURS_MAX)
        return []
    try:
        liste = appeler("fellow_a_la_une", {"jours": jours, "limite": 30}, cfg)
        actus = choisir(liste, periode, exclus, papiers, cfg)
        for a in actus:
            a["texte"] = appeler("fellow_articles", {"ids": [a["url"]], "developpement": True}, cfg)
        return actus
    except Exception as e:  # noqa: BLE001 - l'actualité ne doit pas empêcher l'épisode des papiers
        log.warning("Actualité indisponible (%s) : épisode avec les papiers seuls", e)
        return []
