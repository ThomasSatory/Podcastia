"""Un seul point d'entrée pour appeler Claude depuis les projets du VPS.

    from claude_appel import demander
    texte = demander("Résume ce texte : ...")

Ordre d'essai :
1. l'API Anthropic (crédits API du plan) ;
2. si l'API échoue (crédits épuisés, clé refusée, panne, refus du modèle) :
   `claude -p` avec l'abonnement Claude connecté sur la machine.

Réglages, lus dans l'environnement puis dans les fichiers de CLAUDE_APPEL_FICHIERS
(par défaut /opt/claude-appel/.env puis /opt/pdj/.env) :
  ANTHROPIC_API_KEY        clé de l'API (absente : on passe directement par l'abonnement)
  CLAUDE_CODE_OAUTH_TOKEN  jeton longue durée de `claude setup-token` (facultatif)
  CLAUDE_BIN               chemin de la commande claude (défaut : trouvée dans le PATH)
  CLAUDE_APPEL_MODELE      modèle de l'API (défaut : claude-sonnet-5-5)
  CLAUDE_APPEL_MODE        "auto" (défaut), "api" (jamais l'abonnement) ou "abonnement"
"""
from __future__ import annotations

import logging
import os
import shutil
import subprocess
from typing import Any

log = logging.getLogger("claude_appel")

MODELE_DEFAUT = "claude-sonnet-5-5"
FICHIERS_DEFAUT = "/opt/claude-appel/.env:/opt/pdj/.env"


class ErreurClaude(RuntimeError):
    """Ni l'API ni l'abonnement n'ont pu répondre."""


def _reglage(nom: str, defaut: str | None = None) -> str | None:
    if os.getenv(nom):
        return os.environ[nom]
    for chemin in os.getenv("CLAUDE_APPEL_FICHIERS", FICHIERS_DEFAUT).split(":"):
        try:
            with open(chemin, encoding="utf-8") as f:
                for ligne in f:
                    if ligne.startswith(nom + "="):
                        valeur = ligne.split("=", 1)[1].strip().strip("\"'")
                        if valeur:
                            return valeur
        except OSError:
            continue
    return defaut


def _par_api(contenu: Any, system: str | None, modele: str, max_tokens: int, effort: str, reflexion: bool, timeout: float) -> str:
    import anthropic

    client = anthropic.Anthropic(api_key=_reglage("ANTHROPIC_API_KEY"), timeout=timeout, max_retries=2)
    params: dict[str, Any] = {
        "model": modele,
        "max_tokens": max_tokens,
        "output_config": {"effort": effort},
        "messages": [{"role": "user", "content": contenu}],
    }
    if system:
        params["system"] = system
    if not reflexion and modele == "claude-sonnet-5-5":
        params["thinking"] = {"type": "between_tools"}  # pas de jetons de réflexion à payer
    with client.messages.stream(**params) as flux:
        message = flux.get_final_message()
    if message.stop_reason == "refusal":
        raise _Refus("le modèle a refusé de répondre")
    if message.stop_reason == "max_tokens":
        raise ErreurClaude(f"réponse coupée : max_tokens ({max_tokens}) atteint")
    return "".join(b.text for b in message.content if b.type == "text").strip()


class _Refus(Exception):
    pass


def _par_abonnement(prompt: str, system: str | None, timeout: float, essais: int = 2) -> str:
    binaire = _reglage("CLAUDE_BIN") or shutil.which("claude") or "/usr/local/bin/claude"
    cmd = [binaire, "-p", "--output-format", "text"]
    if system:
        cmd += ["--append-system-prompt", system]
    env = dict(os.environ)
    jeton = _reglage("CLAUDE_CODE_OAUTH_TOKEN")
    if jeton:
        env["CLAUDE_CODE_OAUTH_TOKEN"] = jeton
    env.pop("ANTHROPIC_API_KEY", None)  # sinon claude -p utiliserait la clé API, pas l'abonnement
    for essai in range(1, essais + 1):
        try:
            res = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=timeout, env=env)
        except FileNotFoundError as e:
            raise ErreurClaude(f"commande claude introuvable : {binaire}") from e
        except subprocess.TimeoutExpired as e:
            raise ErreurClaude(f"claude -p n'a pas répondu en {timeout:.0f} s") from e
        sortie = res.stdout.strip()
        if res.returncode == 0 and sortie:
            return sortie
        detail = (res.stderr.strip() or sortie)[:500]
        if "authenticate" in detail.lower() or "login" in detail.lower():
            raise ErreurClaude("abonnement non connecté sur cette machine (lance `claude setup-token` ou `claude` puis /login) : " + detail)
        log.warning("claude -p, essai %d/%d sans réponse : %s", essai, essais, detail or "réponse vide")
    raise ErreurClaude(f"claude -p sans réponse après {essais} essais : {detail or 'réponse vide'}")


def demander(
    prompt: str | list,
    *,
    system: str | None = None,
    modele: str | None = None,
    max_tokens: int = 16000,
    effort: str = "medium",
    reflexion: bool = False,
    timeout: float = 900,
) -> str:
    """Envoie `prompt` à Claude et renvoie le texte de la réponse.

    prompt : texte, ou liste de blocs de contenu (images, PDF : API seulement).
    reflexion : True pour laisser le modèle réfléchir avant de répondre (plus cher, plus lent).
    """
    mode = _reglage("CLAUDE_APPEL_MODE", "auto")
    modele = modele or _reglage("CLAUDE_APPEL_MODELE", MODELE_DEFAUT)
    raison_api = None
    if mode != "abonnement" and _reglage("ANTHROPIC_API_KEY"):
        try:
            texte = _par_api(prompt, system, modele, max_tokens, effort, reflexion, timeout)
            log.info("Claude via l'API (%s)", modele)
            return texte
        except ErreurClaude:
            raise
        except Exception as e:  # noqa: BLE001 - crédits épuisés, clé refusée, panne, refus…
            raison_api = f"{type(e).__name__}: {str(e)[:300]}"
            if mode == "api":
                raise ErreurClaude("API en échec : " + raison_api) from e
            log.warning("API en échec, bascule sur l'abonnement : %s", raison_api)
    elif mode == "api":
        raise ErreurClaude("mode api, mais aucune ANTHROPIC_API_KEY")
    if not isinstance(prompt, str):
        raise ErreurClaude("contenu non textuel : impossible via l'abonnement" + (f" (API : {raison_api})" if raison_api else ""))
    try:
        texte = _par_abonnement(prompt, system, timeout)
    except ErreurClaude as e:
        if raison_api:
            raise ErreurClaude(f"API : {raison_api} ; abonnement : {e}") from e
        raise
    log.info("Claude via l'abonnement (claude -p)")
    return texte


def etat() -> dict[str, bool]:
    """Ce qui est configuré, sans rien afficher de secret."""
    binaire = _reglage("CLAUDE_BIN") or shutil.which("claude")
    return {"cle_api": bool(_reglage("ANTHROPIC_API_KEY")), "jeton_abonnement": bool(_reglage("CLAUDE_CODE_OAUTH_TOKEN")), "commande_claude": bool(binaire)}


if __name__ == "__main__":  # python -m claude_appel "question" [--abonnement]
    import sys

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if "--abonnement" in sys.argv:
        os.environ["CLAUDE_APPEL_MODE"] = "abonnement"
    if "--etat" in sys.argv:
        print(etat())
        sys.exit(0)
    print(demander(" ".join(args) or "Réponds uniquement : ok", max_tokens=200))
