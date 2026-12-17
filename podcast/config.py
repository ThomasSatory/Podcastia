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


def load_config() -> dict[str, Any]:
    with open(ROOT / "config.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_curriculum() -> list[dict[str, Any]]:
    with open(ROOT / "curriculum.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)["episodes"]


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
