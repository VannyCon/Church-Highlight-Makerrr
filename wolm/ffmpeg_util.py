"""Locate ffmpeg/ffprobe on Windows and PATH."""

from __future__ import annotations

import os
import shutil
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


@lru_cache(maxsize=1)
def find_ffmpeg_executable() -> str | None:
    """Return absolute path to ffmpeg.exe, searching PATH and common install locations."""
    env_path = os.getenv("FFMPEG_PATH", "").strip().strip('"')
    if env_path:
        candidate = Path(env_path)
        if candidate.is_dir():
            candidate = candidate / "ffmpeg.exe"
        if candidate.exists():
            return str(candidate.resolve())

    found = shutil.which("ffmpeg")
    if found:
        return found

    local = os.environ.get("LOCALAPPDATA", "")
    candidates = [
        Path(local) / "Microsoft" / "WinGet" / "Links" / "ffmpeg.exe",
        Path("C:/ffmpeg/bin/ffmpeg.exe"),
        Path("C:/Program Files/ffmpeg/bin/ffmpeg.exe"),
        Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "ffmpeg" / "bin" / "ffmpeg.exe",
    ]
    for path in candidates:
        if path.exists():
            return str(path.resolve())

    winget_root = Path(local) / "Microsoft" / "WinGet" / "Packages"
    if winget_root.is_dir():
        for pkg in winget_root.iterdir():
            if "ffmpeg" not in pkg.name.lower():
                continue
            for exe in pkg.rglob("ffmpeg.exe"):
                return str(exe.resolve())

    return None


def find_ffmpeg_dir() -> str | None:
    exe = find_ffmpeg_executable()
    if exe:
        return str(Path(exe).parent)
    return None


def find_ffprobe_executable() -> str | None:
    ffmpeg = find_ffmpeg_executable()
    if not ffmpeg:
        return None
    probe = Path(ffmpeg).with_name("ffprobe.exe")
    return str(probe) if probe.exists() else None


def ensure_ffmpeg_on_path() -> str:
    """
    Resolve ffmpeg and prepend its directory to PATH for this process.
    Returns the ffmpeg executable path.
    """
    path = find_ffmpeg_executable()
    if not path:
        raise RuntimeError(
            "ffmpeg not found. Install with: winget install ffmpeg\n"
            "Or set FFMPEG_PATH in .env to the folder containing ffmpeg.exe"
        )
    bin_dir = str(Path(path).parent)
    current = os.environ.get("PATH", "")
    if bin_dir.lower() not in current.lower():
        os.environ["PATH"] = bin_dir + os.pathsep + current
    return path


def ffmpeg_env() -> dict[str, str]:
    """Environment dict with ffmpeg bin directory on PATH."""
    env = os.environ.copy()
    bin_dir = find_ffmpeg_dir()
    if bin_dir:
        env["PATH"] = bin_dir + os.pathsep + env.get("PATH", "")
    return env
