"""Synthèse avec Gradium Full-Duplex TTS : chaque bloc de dialogue est généré d'un seul tenant,
avec les trois voix qui se répondent (enchaînements, réactions et rythme viennent du modèle).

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
    return t[:1].upper() + t[1:]


def _blocs(lignes: list[dict], max_mots: int) -> list[list[dict]]:
    blocs, cur, n = [], [], 0
    for l in lignes:
        m = len(l["text"].split())
        if cur and n + m > max_mots:
            blocs.append(cur); cur, n = [], 0
        cur.append(l); n += m
    if cur:
        blocs.append(cur)
    return blocs


async def _session(lignes: list[dict], voix: list[str], places: dict[str, int], g: dict) -> bytes:
    import websockets

    setup = {"type": "setup", "model_name": "full-duplex-tts", "voice_id": voix[0], "additional_voice_ids": voix[1:],
             "output_format": "pcm", "json_config": {"padding_bonus": g.get("padding_bonus", -0.75)}}
    audio = bytearray()
    async with websockets.connect(URL, additional_headers={"x-api-key": _cle()}, max_size=None, open_timeout=30) as ws:
        await ws.send(json.dumps(setup))
        while True:
            msg = json.loads(await ws.recv())
            if msg.get("type") == "error":
                raise RuntimeError(msg.get("message"))
            if msg.get("type") == "ready":
                break
        for l in lignes:
            await ws.send(json.dumps({"type": "text", "text": _texte(l["text"]), "speaker_id": places[l["speaker"]]}))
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


def synthesize(script: dict, cfg: dict[str, Any], out_mp3: Path) -> None:
    g = cfg["tts"].get("gradium", {})
    noms = [s["name"] for s in cfg["speakers"]]
    voix = [s["gradium_voice"] for s in cfg["speakers"]]
    places = {n: i for i, n in enumerate(noms)}
    blocs = _blocs(script["lines"], g.get("max_words_per_session", 300))
    out_mp3.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        fichiers = []
        for i, bloc in enumerate(blocs):
            for essai in range(1, 4):
                try:
                    pcm = asyncio.run(_session(bloc, voix, places, g))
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
            log.info("Gradium : bloc %d/%d (%.0f s)", i + 1, len(blocs), len(pcm) / 96000)
        pause = work / "pause.wav"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono",
                        "-t", str(g.get("pause_between_blocks_ms", 250) / 1000), "-c:a", "pcm_s16le", str(pause)], check=True)
        liste = work / "liste.txt"
        liste.write_text("".join(f"file '{f.as_posix()}'\nfile '{pause.as_posix()}'\n" for f in fichiers))
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(liste),
                        "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", "44100", "-ac", "1", "-c:a", "libmp3lame",
                        "-b:a", cfg["tts"].get("bitrate", "96k"), str(out_mp3)], check=True)
    log.info("Audio : %s", out_mp3)
