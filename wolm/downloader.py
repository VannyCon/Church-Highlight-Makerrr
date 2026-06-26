"""Facebook video downloader using yt-dlp."""

from __future__ import annotations

import re
import shutil
import tempfile
import traceback
from pathlib import Path
from typing import Callable

import yt_dlp
from yt_dlp.utils import DownloadError

from wolm.ffmpeg_util import find_ffmpeg_dir


ProgressCallback = Callable[[str, float], None]


def _sanitize_filename(name: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\n\r\t]', "", name)
    cleaned = re.sub(r"\s+", " ", cleaned).strip().rstrip(".")
    return cleaned[:80] or "facebook_video"


def _short_download_dir() -> Path:
    """Use a short temp path to stay under Windows MAX_PATH limits."""
    base = Path(tempfile.gettempdir()) / "wolm_dl"
    base.mkdir(parents=True, exist_ok=True)
    return base


def _build_ydl_opts(
    work_dir: Path,
    *,
    cookies_browser: str | None = None,
    cookies_file: str | None = None,
    impersonate: str | None = None,
    progress_callback: ProgressCallback | None = None,
    aggressive: bool = False,
) -> dict:
    # Facebook often uses the full caption as the title. Even with a custom
    # outtmpl, yt-dlp may still build long intermediate .part filenames unless
    # trim_file_name + windowsfilenames are set (yt-dlp #11578).
    trim_len = 40 if aggressive else 66
    template = str(work_dir / "%(id).24s.%(ext)s")

    def hook(status: dict) -> None:
        if status.get("status") == "downloading" and progress_callback:
            total = status.get("total_bytes") or status.get("total_bytes_estimate") or 0
            downloaded = status.get("downloaded_bytes") or 0
            pct = (downloaded / total * 100) if total else 0.0
            speed = status.get("_speed_str", "")
            progress_callback(f"Downloading… {pct:.0f}% {speed}", pct / 100)

    opts: dict = {
        "outtmpl": {"default": template, "temp": template},
        "format": "best",
        "restrictfilenames": True,
        "windowsfilenames": True,
        "trim_file_name": trim_len,
        "noplaylist": True,
        "quiet": not aggressive,
        "no_warnings": not aggressive,
        "progress_hooks": [hook],
        "retries": 3,
        "fragment_retries": 3,
        "overwrites": True,
    }

    ffmpeg_dir = find_ffmpeg_dir()
    if ffmpeg_dir:
        opts["ffmpeg_location"] = ffmpeg_dir

    if cookies_browser:
        opts["cookiesfrombrowser"] = (cookies_browser,)
    if cookies_file:
        opts["cookiefile"] = cookies_file
    if impersonate:
        opts["impersonate"] = impersonate

    return opts


def _resolve_output_path(work_dir: Path, info: dict) -> Path:
    video_id = str(info.get("id") or "unknown")[:24]
    ext = info.get("ext") or "mp4"

    for pattern in (f"{video_id}.{ext}", f"{video_id}.*", f"*{video_id}*"):
        matches = sorted(work_dir.glob(pattern), key=lambda p: p.stat().st_mtime, reverse=True)
        for path in matches:
            if path.is_file() and not path.name.endswith((".part", ".ytdl")):
                return path

    raise FileNotFoundError("Download completed but output file was not found.")


def _run_download(url: str, ydl_opts: dict) -> dict:
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        return ydl.extract_info(url, download=True)


def download_facebook_video(
    url: str,
    out_dir: Path,
    *,
    cookies_browser: str | None = None,
    cookies_file: str | None = None,
    impersonate: str | None = None,
    progress_callback: ProgressCallback | None = None,
) -> tuple[Path, str]:
    """Download a Facebook video and return (file_path, title)."""
    out_dir = out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    work_dir = _short_download_dir()

    last_error: Exception | None = None
    info: dict | None = None

    for aggressive in (False, True):
        try:
            opts = _build_ydl_opts(
                work_dir,
                cookies_browser=cookies_browser,
                cookies_file=cookies_file,
                impersonate=impersonate,
                progress_callback=progress_callback,
                aggressive=aggressive,
            )
            info = _run_download(url, opts)
            break
        except DownloadError as exc:
            last_error = exc
            err = str(exc)
            if "Errno 22" not in err and "Invalid argument" not in err:
                raise
            # Retry with shorter filenames / simpler format.
            for stale in work_dir.glob("*"):
                try:
                    if stale.is_file():
                        stale.unlink()
                except OSError:
                    pass
        except OSError as exc:
            last_error = exc
            if getattr(exc, "errno", None) != 22:
                raise

    if info is None:
        detail = traceback.format_exception_only(type(last_error), last_error)[-1].strip() if last_error else "unknown"
        raise RuntimeError(
            f"Download failed after retries ({detail}). "
            "Facebook captions can produce filenames Windows rejects; "
            "if this persists, try enabling browser cookies or updating yt-dlp."
        ) from last_error

    title = info.get("title", "facebook_video")
    downloaded = _resolve_output_path(work_dir, info)

    video_id = re.sub(r"[^\w-]", "", str(info.get("id") or "unknown"))[:32]
    final_path = out_dir / f"fb_{video_id}{downloaded.suffix}"

    if final_path.exists():
        final_path.unlink()
    shutil.move(str(downloaded), str(final_path))

    # Clean leftover partials in temp work dir.
    vid = str(info.get("id") or "")[:24]
    for leftover in work_dir.glob(f"*{vid}*"):
        try:
            if leftover.is_file() and leftover != downloaded:
                leftover.unlink()
        except OSError:
            pass

    return final_path, title


def validate_facebook_url(url: str) -> bool:
    patterns = [
        r"facebook\.com/.+/videos/",
        r"facebook\.com/watch",
        r"facebook\.com/reel/",
        r"facebook\.com/share/",
        r"fb\.watch/",
        r"m\.facebook\.com/",
    ]
    return any(re.search(p, url, re.IGNORECASE) for p in patterns)
