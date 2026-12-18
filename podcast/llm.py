"""Appels à Claude.

backend "auto" (défaut) : module commun `claude_appel` (dossier claude-appel/ de ce dépôt,
installé dans /opt/claude-appel sur le VPS) : API Anthropic d'abord, puis `claude -p` sur
l'abonnement si l'API échoue. Si le module n'est pas installé, on passe directement à `claude -p`.

backend "cli" : uniquement `claude -p`, avec l'abonnement Claude connecté sur la machine.
Le prompt est passé sur l'entrée standard pour éviter les limites de longueur de ligne de commande.
"""
from __future__ import annotations

import json
import logging
import re
import subprocess
from typing import Any

log = logging.getLogger(__name__)


class LLMError(RuntimeError):
    pass


INSTRUCTION = (
    "Le texte fourni sur l'entrée standard est une demande de rédaction. "
    "Exécute-la directement, sans utiliser d'outils, et renvoie uniquement le résultat demandé."
)


def ask(prompt: str, cfg: dict[str, Any]) -> str:
    llm = cfg["llm"]
    if llm.get("backend", "auto") in ("auto", "api"):
        # Module commun du VPS : API Anthropic d'abord, abonnement (claude -p) en secours.
        try:
            from claude_appel import ErreurClaude, demander
        except ImportError:
            log.warning("Module claude_appel absent : appel direct à claude -p")
        else:
            try:
                return demander(prompt, system=INSTRUCTION, modele=llm.get("api_model"), max_tokens=64000,
                                effort=llm.get("effort", "medium"), timeout=llm.get("timeout_seconds", 1200))
            except ErreurClaude as e:
                raise LLMError(str(e)) from e
    cmd = [llm.get("command", "claude"), "-p", INSTRUCTION, "--output-format", "text"]
    if llm.get("model"):
        cmd += ["--model", llm["model"]]
    try:
        res = subprocess.run(
            cmd,
            input=prompt,
            capture_output=True,
            text=True,
            timeout=llm.get("timeout_seconds", 1200),
        )
    except FileNotFoundError as e:
        raise LLMError(f"Commande introuvable : {cmd[0]} (installe Claude Code et connecte-toi)") from e
    if res.returncode != 0:
        raise LLMError(f"claude -p a échoué ({res.returncode}) : {res.stderr.strip()[:2000]}")
    return res.stdout.strip()


def _extract_json(text: str) -> Any:
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fenced:
        text = fenced.group(1)
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    starts = [i for i in (text.find("{"), text.find("[")) if i != -1]
    if not starts:
        raise LLMError("Aucun JSON dans la réponse")
    start = min(starts)
    end = max(text.rfind("}"), text.rfind("]"))
    return json.loads(text[start : end + 1])


def ask_json(prompt: str, cfg: dict[str, Any], retries: int = 1) -> Any:
    prompt = prompt + "\n\nRéponds UNIQUEMENT avec du JSON valide, sans texte autour et sans balises markdown."
    last: Exception | None = None
    for _ in range(retries + 1):
        out = ask(prompt, cfg)
        try:
            return _extract_json(out)
        except (json.JSONDecodeError, LLMError) as e:
            last = e
    raise LLMError(f"Réponse JSON invalide après {retries + 1} essais : {last}")
