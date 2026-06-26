"""Local transcription via whisper.cpp (pywhispercpp)."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Callable

from wolm.config import LANGUAGE_OPTIONS
from wolm.ffmpeg_util import ensure_ffmpeg_on_path, ffmpeg_env


ProgressCallback = Callable[[str], None]

_model_cache: dict[str, object] = {}


def language_to_whisper_code(language_label: str) -> str:
    return LANGUAGE_OPTIONS.get(language_label, "tl")


def _tx_work_dir() -> Path:
    work = Path(tempfile.gettempdir()) / "wolm_tx"
    work.mkdir(parents=True, exist_ok=True)
    return work


def _stage_media(media_path: Path) -> tuple[Path, Path]:
    """
    Copy media to a short ASCII path under %TEMP%.
    Avoids Windows [Errno 22] from long Facebook caption filenames / MAX_PATH.
  Returns (staged_path, work_dir).
    """
    source = media_path.resolve()
    if not source.exists():
        raise FileNotFoundError(f"Video file not found: {source}")

    work = _tx_work_dir()
    suffix = source.suffix.lower() if source.suffix else ".mp4"
    if suffix not in {".mp4", ".webm", ".mkv", ".mov", ".avi", ".m4a", ".mp3", ".wav"}:
        suffix = ".mp4"

    staged = work / f"in_{uuid.uuid4().hex[:10]}{suffix}"
    shutil.copy2(source, staged)
    return staged, work


def _require_ffmpeg() -> str:
    return ensure_ffmpeg_on_path()


def extract_audio_wav(media_path: Path, out_path: Path) -> Path:
    ffmpeg = _require_ffmpeg()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    cmd = [
        ffmpeg,
        "-nostdin",
        "-y",
        "-i",
        str(media_path),
        "-vn",
        "-ar",
        "16000",
        "-ac",
        "1",
        "-c:a",
        "pcm_s16le",
        str(out_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, env=ffmpeg_env())
    if result.returncode != 0:
        tail = (result.stderr or result.stdout or "unknown ffmpeg error")[-800:]
        raise RuntimeError(f"Audio extraction failed: {tail}")
    if not out_path.exists() or out_path.stat().st_size < 44:
        raise RuntimeError("Audio extraction produced an empty or invalid WAV file.")
    return out_path


def get_model(model_name: str):
    if model_name not in _model_cache:
        from pywhispercpp.model import Model

        _model_cache[model_name] = Model(model_name, n_threads=4, print_progress=False)
    return _model_cache[model_name]


def transcribe(
    media_path: Path,
    language_label: str,
    model_name: str = "base",
    progress_callback: ProgressCallback | None = None,
) -> tuple[str, list[dict]]:
    """
    Transcribe media file. Returns (full_text, segments).
    Hiligaynon is routed through Tagalog (tl) as whisper has no hil model.
    """
    staged_path: Path | None = None
    wav_path: Path | None = None
    segments: list[dict] = []
    full_text = ""

    try:
        if progress_callback:
            progress_callback("Preparing audio…")

        staged_path, work = _stage_media(media_path)
        wav_path = work / f"audio_{uuid.uuid4().hex[:10]}.wav"

        extract_audio_wav(staged_path, wav_path)

        if progress_callback:
            progress_callback("Loading whisper model…")

        model = get_model(model_name)
        lang_code = language_to_whisper_code(language_label)

        if progress_callback:
            progress_callback(f"Transcribing ({language_label})…")

        segments_raw = model.transcribe(
            str(wav_path),
            language=lang_code,
            translate=False,
            print_timestamps=False,
        )

        lines: list[str] = []
        for seg in segments_raw:
            text = (seg.text or "").strip()
            if not text:
                continue
            entry = {
                "start": getattr(seg, "t0", 0) / 100.0,
                "end": getattr(seg, "t1", 0) / 100.0,
                "text": text,
            }
            segments.append(entry)
            lines.append(text)

        full_text = " ".join(lines)

    except OSError as exc:
        if getattr(exc, "errno", None) == 22:
            raise RuntimeError(
                "Transcription failed: invalid file path on Windows. "
                "The video was re-staged to a short temp path; if this persists, "
                "re-download the video or re-trim with a shorter filename."
            ) from exc
        raise
    finally:
        for path in (wav_path, staged_path):
            if path is not None:
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    pass

    if progress_callback:
        progress_callback("Transcription complete.")

    return full_text, segments


def segments_to_txt(segments: list[dict], include_timestamps: bool = True) -> str:
    from wolm.trimmer import format_timestamp

    if not include_timestamps:
        return " ".join(s["text"] for s in segments)

    lines = []
    for seg in segments:
        start = format_timestamp(seg["start"])
        end = format_timestamp(seg["end"])
        lines.append(f"[{start} → {end}] {seg['text']}")
    return "\n".join(lines)
