"""Synthèse vocale multi-voix (edge-tts ou Piper) et montage avec ffmpeg."""
from __future__ import annotations

import asyncio
import logging
import subprocess
import sys
import tempfile
import wave
from pathlib import Path
from typing import Any

from .config import par_langue
from .script import clean_text

log = logging.getLogger(__name__)


def _ffmpeg(*args: str) -> None:
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *args], check=True)


async def _edge_line(text: str, voice: str, rate: str, out: Path, retries: int = 3) -> None:
    import edge_tts

    for attempt in range(retries):
        try:
            await edge_tts.Communicate(text, voice, rate=rate).save(str(out))
            if out.exists() and out.stat().st_size > 0:
                return
        except Exception as e:  # noqa: BLE001
            log.warning("edge-tts essai %d/%d : %s", attempt + 1, retries, e)
            await asyncio.sleep(2 * (attempt + 1))
    raise RuntimeError(f"edge-tts a échoué pour : {text[:60]}…")


def _piper_line(text: str, model: str, out: Path) -> None:
    subprocess.run(
        [sys.executable, "-m", "piper", "--model", model, "--output_file", str(out)],
        input=text, text=True, check=True, capture_output=True,
    )


async def _render_segments(lines: list[dict], cfg: dict[str, Any], workdir: Path, lang: str = "fr") -> list[Path]:
    voices = {s["name"]: s for s in cfg["speakers"]}
    engine = cfg["tts"]["engine"]
    segs: list[Path] = []
    sem = asyncio.Semaphore(4)

    async def one(i: int, line: dict) -> None:
        spk = voices[line["speaker"]]
        if engine == "piper":
            out = workdir / f"{i:04d}.wav"
            await asyncio.to_thread(_piper_line, clean_text(line["text"]), par_langue(spk["piper_model"], lang), out)
        else:
            out = workdir / f"{i:04d}.mp3"
            async with sem:
                await _edge_line(clean_text(line["text"]), par_langue(spk["voice"], lang), cfg["tts"].get("rate", "+0%"), out)
        segs.append(out)

    await asyncio.gather(*(one(i, l) for i, l in enumerate(lines)))
    return sorted(segs)


def synthesize(script: dict, cfg: dict[str, Any], out_mp3: Path, lang: str = "fr") -> list[float]:
    """Génère l'audio dans la langue voulue et renvoie le début (secondes) de chaque réplique."""
    if cfg["tts"]["engine"] == "gradium":
        from . import tts_gradium
        return tts_gradium.synthesize(script, cfg, out_mp3, lang)
    out_mp3.parent.mkdir(parents=True, exist_ok=True)
    starts, t = [], 0.0
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        raw = asyncio.run(_render_segments(script["lines"], cfg, work, lang))
        # Tout convertir au même format PCM pour que le concat de ffmpeg soit fiable.
        segs = []
        for r in raw:
            wav = r.with_name(r.stem + "_pcm.wav")
            _ffmpeg("-i", r.as_posix(), "-ar", "24000", "-ac", "1", "-c:a", "pcm_s16le", wav.as_posix())
            segs.append(wav)
        base = cfg["episode"]["pause_ms"] / 1000
        concat = work / "list.txt"
        with open(concat, "w") as f:
            for i, (s, line) in enumerate(zip(segs, script["lines"])):
                pause = max(base, min(float(line.get("pause") or 0), 2.0)) if i else 0.0
                if pause:
                    p = work / f"pause{i:04d}.wav"
                    with wave.open(str(p), "wb") as w:
                        w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(b"\0\0" * int(24000 * pause))
                    f.write(f"file '{p.as_posix()}'\n")
                    t += pause
                starts.append(round(t, 1))
                with wave.open(str(s)) as w:
                    t += w.getnframes() / w.getframerate()
                f.write(f"file '{s.as_posix()}'\n")
        # Ré-encodage : accepte des segments mp3/wav hétérogènes, normalise le volume.
        _ffmpeg("-f", "concat", "-safe", "0", "-i", concat.as_posix(),
                "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
                "-ar", "24000", "-ac", "1", "-c:a", "libmp3lame", "-b:a", cfg["tts"].get("bitrate", "96k"),
                out_mp3.as_posix())
    log.info("Audio : %s", out_mp3)
    return starts


def duration_seconds(mp3: Path) -> int:
    res = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(mp3)],
        capture_output=True, text=True, check=True,
    )
    return int(float(res.stdout.strip() or 0))
