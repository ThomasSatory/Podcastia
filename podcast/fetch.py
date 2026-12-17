"""Récupération des papiers : Hugging Face Daily Papers + texte intégral arXiv."""
from __future__ import annotations

import io
import logging
from dataclasses import dataclass, field
from datetime import date, timedelta

import requests

log = logging.getLogger(__name__)

HF_DAILY = "https://huggingface.co/api/daily_papers"
ARXIV_PDF = "https://arxiv.org/pdf/{id}"
HEADERS = {"User-Agent": "podcast-papiers-ia/1.0 (usage personnel)"}


@dataclass
class Paper:
    id: str
    title: str
    abstract: str
    upvotes: int = 0
    authors: list[str] = field(default_factory=list)
    ai_summary: str | None = None
    github: str | None = None
    published: str | None = None

    @property
    def url(self) -> str:
        return f"https://huggingface.co/papers/{self.id}"


def fetch_daily(day: date) -> list[Paper]:
    r = requests.get(HF_DAILY, params={"date": day.isoformat(), "limit": 100}, headers=HEADERS, timeout=30)
    r.raise_for_status()
    papers = []
    for item in r.json():
        p = item.get("paper", item)
        if not p.get("id"):
            continue
        papers.append(
            Paper(
                id=p["id"],
                title=(p.get("title") or item.get("title") or "").strip(),
                abstract=(p.get("summary") or item.get("summary") or "").strip(),
                upvotes=int(p.get("upvotes") or 0),
                authors=[a.get("name", "") for a in p.get("authors", []) if a.get("name")],
                ai_summary=p.get("ai_summary"),
                github=p.get("githubRepo"),
                published=p.get("publishedAt") or item.get("publishedAt"),
            )
        )
    return papers


def fetch_candidates(today: date, lookback_days: int, exclude: set[str], limit: int) -> list[Paper]:
    """Papiers des derniers jours, sans doublons ni papiers déjà traités, triés par votes."""
    found: dict[str, Paper] = {}
    for delta in range(lookback_days + 1):
        day = today - timedelta(days=delta)
        try:
            for p in fetch_daily(day):
                if p.id not in exclude and p.id not in found:
                    found[p.id] = p
        except requests.RequestException as e:
            log.warning("Daily papers %s indisponible : %s", day, e)
    return sorted(found.values(), key=lambda p: p.upvotes, reverse=True)[:limit]


def fetch_fulltext(paper: Paper, max_chars: int) -> str:
    """Texte intégral depuis le PDF arXiv ; repli sur l'abstract en cas d'échec."""
    try:
        from pypdf import PdfReader

        r = requests.get(ARXIV_PDF.format(id=paper.id), headers=HEADERS, timeout=60)
        r.raise_for_status()
        reader = PdfReader(io.BytesIO(r.content))
        chunks, total = [], 0
        for page in reader.pages:
            t = page.extract_text() or ""
            chunks.append(t)
            total += len(t)
            if total >= max_chars:
                break
        text = "\n".join(chunks)[:max_chars]
        if len(text) > 2000:
            return text
    except Exception as e:  # noqa: BLE001 — le repli suffit
        log.warning("Texte intégral indisponible pour %s : %s", paper.id, e)
    return paper.abstract
