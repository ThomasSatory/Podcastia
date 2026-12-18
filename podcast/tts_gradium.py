"""Synthèse avec Gradium Full-Duplex TTS : chaque bloc de dialogue est généré d'un seul tenant,
avec les trois voix qui se répondent (enchaînements, réactions et rythme viennent du modèle).
Rythme réglable (config.yaml → tts.gradium) : turn_gap (silence entre répliques), padding_bonus (pauses
dans une réplique), et pauses marquées par le scénariste ("pause" sur une réplique → balise <break/>).

Le script est découpé en blocs de quelques répliques (une session Gradium dure 3 minutes au plus
sur l'offre gratuite), générés l'un après l'autre avec les mêmes voix, puis raccordés.
Protocole : https://docs.gradium.ai/guides/full-duplex-tts.md
"""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import os
import re
import subprocess
import tempfile
import wave
from pathlib import Path
from typing import Any

from . import config as C
from .config import ROOT

log = logging.getLogger(__name__)
URL = "wss://api.gradium.ai/api/speech/tts"


def _cle() -> str:
    if os.getenv("GRADIUM_API_KEY"):
        return os.environ["GRADIUM_API_KEY"]
    env = ROOT / ".env"
    if env.exists():
        for ligne in env.read_text(encoding="utf-8").splitlines():
            if ligne.startswith("GRADIUM_API_KEY="):
                return ligne.split("=", 1)[1].strip().strip("\"'")
    raise RuntimeError("Clé Gradium absente : GRADIUM_API_KEY dans l'environnement ou dans .env")


def _texte(t: str) -> str:
    # Gradium déconseille les « euh » écrits : le modèle place lui-même ses hésitations.
    t = re.sub(r"\b[Ee]uh…?\s*", "", t)
    t = re.sub(r"\s{2,}", " ", t).strip(" ,")
    # Un tiret final fait couper la parole par la réplique suivante (chevauchement) : on termine la phrase.
    t = re.sub(r"\s*[-–—]+$", "…", t)
    return t[:1].upper() + t[1:]


def _blocs(lignes: list[dict], max_mots: int) -> list[list[dict]]:
    """Blocs d'au plus max_mots ; on coupe de préférence sur une pause marquée (changement de partie)."""
    blocs, cur, n = [], [], 0
    for l in lignes:
        m = len(l["text"].split())
        if cur and (n + m > max_mots or (l.get("pause") and n >= 0.6 * max_mots)):
            blocs.append(cur); cur, n = [], 0
        cur.append(l); n += m
    if cur:
        blocs.append(cur)
    return blocs


def _pauses(lignes: list[dict], g: dict, wpm: int) -> list[float]:
    """Pause retenue avant chaque réplique (0 = aucune).
    - Pause marquée par le scénariste : bornée à max_break_s, au plus une toutes les min_seconds_between_breaks
      secondes (estimées au nombre de mots), pour respirer sans traîner.
    - Changement de voix : au moins turn_break_s. Sans cette balise, Gradium fait souvent démarrer la réplique
      suivante avant la fin de la précédente (mesuré : chevauchements même avec turn_gap 20) ; avec 1,2 s,
      plus aucun chevauchement et un blanc de 0,6 à 1,2 s (médiane 1 s) entre deux tours."""
    maxi, ecart = float(g.get("max_break_s", 2.0)), float(g.get("min_seconds_between_breaks", 30))
    tour = float(g.get("turn_break_s", 0) or 0)
    out, depuis, prec = [], ecart, None  # la première pause marquée est toujours acceptée
    for l in lignes:
        p = min(float(l.get("pause") or 0), maxi)
        if p >= 0.1 and depuis >= ecart:
            depuis = 0.0
        else:
            p = 0.0
        if prec is not None and l["speaker"] != prec:
            p = max(p, tour)
        out.append(round(p, 1))
        prec = l["speaker"]
        depuis += len(l["text"].split()) / wpm * 60
    return out


async def _session(lignes: list[dict], pauses: list[float], voix: list[str], places: dict[str, int], g: dict) -> bytes:
    import websockets

    jc = {"padding_bonus": g.get("padding_bonus", -0.25)}
    if g.get("turn_gap") is not None:
        jc["turn_gap"] = int(g["turn_gap"])
    setup = {"type": "setup", "model_name": "full-duplex-tts", "voice_id": voix[0], "additional_voice_ids": voix[1:],
             "output_format": "pcm", "json_config": jc}
    audio = bytearray()
    async with websockets.connect(URL, additional_headers={"x-api-key": _cle()}, max_size=None, open_timeout=30) as ws:
        await ws.send(json.dumps(setup))
        while True:
            msg = json.loads(await ws.recv())
            if msg.get("type") == "error":
                raise RuntimeError(msg.get("message"))
            if msg.get("type") == "ready":
                break
        for l, p in zip(lignes, pauses):
            texte = _texte(l["text"])
            if p:  # balise en début de réplique : vraie pause avant qu'elle commence
                texte = f'<break time="{p:g}s"/> {texte}'
            await ws.send(json.dumps({"type": "text", "text": texte, "speaker_id": places[l["speaker"]]}))
        await ws.send(json.dumps({"type": "end_of_stream"}))
        async for brut in ws:
            msg = json.loads(brut)
            if msg.get("type") == "audio":
                audio += base64.b64decode(msg["audio"])
            elif msg.get("type") == "error":
                raise RuntimeError(msg.get("message"))
            elif msg.get("type") == "end_of_stream":
                break
    if not audio:
        raise RuntimeError("session Gradium sans audio")
    return bytes(audio)


def _silence(f: Path, secondes: float) -> None:
    with wave.open(str(f), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(48000); w.writeframes(b"\0\0" * int(48000 * secondes))


def debuts(bloc: list[dict], pauses: list[float], t0: float, duree: float) -> list[float]:
    """Début estimé de chaque réplique d'un bloc : la durée de parole (durée réelle moins les pauses marquées)
    est répartie au prorata des mots. Une balise <break> en début de réplique ne donne qu'environ 0,8 × sa durée
    de silence (le blanc habituel entre deux tours en fait déjà partie)."""
    mots = [max(1, len(l["text"].split())) for l in bloc]
    pauses = [0.85 * p for p in pauses]
    parole = max(duree - sum(pauses), duree * 0.5)
    out, t = [], t0
    for m, p in zip(mots, pauses):
        t += p
        out.append(round(t, 1))
        t += parole * m / sum(mots)
    return out


def synthesize(script: dict, cfg: dict[str, Any], out_mp3: Path, lang: str = "fr") -> list[float]:
    """Génère l'audio et renvoie le début estimé (secondes) de chaque réplique."""
    g = cfg["tts"].get("gradium", {})
    noms = [s["name"] for s in cfg["speakers"]]
    voix = [C.par_langue(s["gradium_voice"], lang) for s in cfg["speakers"]]
    places = {n: i for i, n in enumerate(noms)}
    pauses = _pauses(script["lines"], g, cfg["episode"].get("words_per_minute", 150))
    blocs = _blocs(script["lines"], g.get("max_words_per_session", 300))
    entre = g.get("pause_between_blocks_ms", 600) / 1000
    out_mp3.parent.mkdir(parents=True, exist_ok=True)
    starts: list[float] = []
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        fichiers, t, k = [], 0.0, 0
        for i, bloc in enumerate(blocs):
            p_bloc = pauses[k:k + len(bloc)]
            k += len(bloc)
            if i:
                # Entre deux blocs : le silence habituel, ou la pause marquée sur la première réplique si elle est plus longue.
                gap = max(entre, p_bloc[0])
                f = work / f"{i:03d}-pause.wav"
                _silence(f, gap)
                fichiers.append(f); t += gap
            p_bloc[0] = 0.0  # pas de balise en tout début de session : le silence est déjà là
            for essai in range(1, 4):
                try:
                    pcm = asyncio.run(_session(bloc, p_bloc, voix, places, g))
                    break
                except Exception as e:  # noqa: BLE001
                    log.warning("Gradium bloc %d/%d, essai %d/3 : %s", i + 1, len(blocs), essai, e)
                    if essai == 3:
                        raise
                    asyncio.run(asyncio.sleep(10 * essai))
            f = work / f"{i:03d}.wav"
            with wave.open(str(f), "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(48000); w.writeframes(pcm)
            fichiers.append(f)
            duree = len(pcm) / 96000
            starts += debuts(bloc, p_bloc, t, duree)
            t += duree
            log.info("Gradium %s : bloc %d/%d (%.0f s)", lang, i + 1, len(blocs), duree)
        liste = work / "liste.txt"
        liste.write_text("".join(f"file '{f.as_posix()}'\n" for f in fichiers))
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(liste),
                        "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", "44100", "-ac", "1", "-c:a", "libmp3lame",
                        "-b:a", cfg["tts"].get("bitrate", "96k"), str(out_mp3)], check=True)
    log.info("Audio : %s", out_mp3)
    return starts
