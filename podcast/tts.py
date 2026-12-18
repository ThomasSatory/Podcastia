"""Synthèse vocale multi-voix (edge-tts ou Piper) et montage avec ffmpeg."""
from __future__ import annotations

import asyncio
import logging
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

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


async def _render_segments(lines: list[dict], cfg: dict[str, Any], workdir: Path) -> list[Path]:
    voices = {s["name"]: s for s in cfg["speakers"]}
    engine = cfg["tts"]["engine"]
    segs: list[Path] = []
    sem = asyncio.Semaphore(4)

    async def one(i: int, line: dict) -> None:
        spk = voices[line["speaker"]]
        if engine == "piper":
            out = workdir / f"{i:04d}.wav"
            await asyncio.to_thread(_piper_line, line["text"], spk["piper_model"], out)
        else:
            out = workdir / f"{i:04d}.mp3"
            async with sem:
                await _edge_line(line["text"], spk["voice"], cfg["tts"].get("rate", "+0%"), out)
        segs.append(out)

    await asyncio.gather(*(one(i, l) for i, l in enumerate(lines)))
    return sorted(segs)


def synthesize(script: dict, cfg: dict[str, Any], out_mp3: Path) -> None:
    if cfg["tts"]["engine"] == "gradium":
        from . import tts_gradium
        return tts_gradium.synthesize(script, cfg, out_mp3)
    out_mp3.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        raw = asyncio.run(_render_segments(script["lines"], cfg, work))
        # Tout convertir au même format PCM pour que le concat de ffmpeg soit fiable.
        segs = []
        for r in raw:
            wav = r.with_name(r.stem + "_pcm.wav")
            _ffmpeg("-i", r.as_posix(), "-ar", "24000", "-ac", "1", "-c:a", "pcm_s16le", wav.as_posix())
            segs.append(wav)
        pause = work / "pause.wav"
        _ffmpeg("-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono",
                "-t", str(cfg["episode"]["pause_ms"] / 1000), "-c:a", "pcm_s16le", pause.as_posix())
        concat = work / "list.txt"
        with open(concat, "w") as f:
            for s in segs:
                f.write(f"file '{s.as_posix()}'\nfile '{pause.as_posix()}'\n")
        # Ré-encodage : accepte des segments mp3/wav hétérogènes, normalise le volume.
        _ffmpeg("-f", "concat", "-safe", "0", "-i", concat.as_posix(),
                "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
                "-ar", "24000", "-ac", "1", "-c:a", "libmp3lame", "-b:a", cfg["tts"].get("bitrate", "96k"),
                out_mp3.as_posix())
    log.info("Audio : %s", out_mp3)


def duration_seconds(mp3: Path) -> int:
    res = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(mp3)],
        capture_output=True, text=True, check=True,
    )
    return int(float(res.stdout.strip() or 0))
