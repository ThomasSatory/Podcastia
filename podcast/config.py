from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
STATE_DIR = ROOT / "state"
OUTPUT_DIR = ROOT / "output"
PUBLIC_DIR = ROOT / "public"
EPISODES_DIR = PUBLIC_DIR / "episodes"
SCRIPTS_DIR = OUTPUT_DIR / "scripts"
TRANSCRIPTS_DIR = PUBLIC_DIR / "transcripts"
REVISION_DIR = PUBLIC_DIR / "revision"      # résumés publiés (parcours : mis en page depuis web/revision ; hebdo : « L'essentiel »)
WEB_DIR = ROOT / "web"
DOCS_DIR = ROOT / "docs"
LANGS = ("fr", "en")


def suffixe(lang: str) -> str:
    """Suffixe des fichiers d'une langue : rien pour le français (noms historiques), « .en » pour l'anglais."""
    return "" if lang == "fr" else f".{lang}"


def par_langue(valeur: Any, lang: str) -> Any:
    """Réglage qui peut être unique (chaîne) ou décliné par langue ({fr: ..., en: ...})."""
    if isinstance(valeur, dict):
        return valeur.get(lang) or valeur.get("fr") or next(iter(valeur.values()), None)
    return valeur


def load_config() -> dict[str, Any]:
    with open(ROOT / "config.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_curriculum(parcours: str | None = None) -> list[dict[str, Any]]:
    """Programme d'un parcours : les bases (défaut, curriculum.yaml) ou un parcours de config.yaml → parcours."""
    nom = "curriculum.yaml"
    if parcours and parcours != BASES:
        nom = load_config()["parcours"][parcours]["curriculum"]
    with open(ROOT / nom, encoding="utf-8") as f:
        return yaml.safe_load(f)["episodes"]


# --- Parcours ------------------------------------------------------------------
# « bases » : le parcours d'origine, pour débutants (épisodes s00eNN). Les autres parcours (config.yaml → parcours)
# ont leur programme, leur profil d'auditeurs, les rôles de leurs personnages et leur durée ; épisodes <prefixe>NN.

BASES = "bases"


def noms_parcours(cfg: dict[str, Any]) -> list[str]:
    return [BASES, *(cfg.get("parcours") or {})]


def episode_id(parcours: str | None, n: int, cfg: dict[str, Any] | None = None) -> str:
    if not parcours or parcours == BASES:
        return f"s00e{n:02d}"
    cfg = cfg or load_config()
    return f"{cfg['parcours'][parcours]['prefixe']}{n:02d}"


def parcours_de(eid: str, cfg: dict[str, Any]) -> str | None:
    """Parcours d'un identifiant d'épisode (None : épisode de la semaine)."""
    if eid.startswith("s00e"):
        return BASES
    for nom, p in (cfg.get("parcours") or {}).items():
        reste = eid[len(p["prefixe"]):]
        if eid.startswith(p["prefixe"]) and reste.isdigit():
            return nom
    return None


def config_parcours(cfg: dict[str, Any], parcours: str | None) -> dict[str, Any]:
    """Configuration vue par l'écriture d'un parcours : profil, rôles des personnages et réglages propres
    (cfg["track"]). Les bases gardent la configuration telle quelle (cfg["track"] absent)."""
    if not parcours or parcours == BASES:
        return cfg
    p = cfg["parcours"][parcours]
    roles = p.get("roles") or {}
    speakers = [{**s, "role": roles.get(s["name"], s["role"])} for s in cfg["speakers"]]
    return {**cfg, "profile": p["profile"], "speakers": speakers, "track": {"nom": parcours, **p}}


def read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    tmp.replace(path)


# --- État persistant ---------------------------------------------------------

CONCEPTS_FILE = STATE_DIR / "concepts.json"   # notions déjà expliquées
COVERED_FILE = STATE_DIR / "covered.json"     # papiers déjà traités
EPISODES_FILE = STATE_DIR / "episodes.json"   # épisodes publiés (pour le RSS)


def known_concepts() -> list[str]:
    return read_json(CONCEPTS_FILE, [])


def add_concepts(new: list[str]) -> None:
    current = known_concepts()
    seen = {c.lower() for c in current}
    for c in new:
        c = c.strip()
        if c and c.lower() not in seen:
            current.append(c)
            seen.add(c.lower())
    write_json(CONCEPTS_FILE, current)


def covered_ids() -> set[str]:
    return set(read_json(COVERED_FILE, []))


def mark_covered(ids: list[str]) -> None:
    write_json(COVERED_FILE, sorted(covered_ids() | set(ids)))
