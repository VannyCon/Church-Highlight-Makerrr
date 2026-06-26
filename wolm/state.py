"""Streamlit session state helpers for cross-tab data handoff."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import streamlit as st

KEYS = {
    "download_path": "wolm_download_path",
    "download_title": "wolm_download_title",
    "trim_source_path": "wolm_trim_source_path",
    "trimmed_path": "wolm_trimmed_path",
    "transcribe_source_path": "wolm_transcribe_source_path",
    "transcript": "wolm_transcript",
    "transcript_language": "wolm_transcript_language",
    "highlights": "wolm_highlights",
    "active_tab_hint": "wolm_active_tab_hint",
}


def init_state() -> None:
    defaults: dict[str, Any] = {
        KEYS["download_path"]: None,
        KEYS["download_title"]: "",
        KEYS["trim_source_path"]: None,
        KEYS["trimmed_path"]: None,
        KEYS["transcribe_source_path"]: None,
        KEYS["transcript"]: "",
        KEYS["transcript_language"]: "Hiligaynon",
        KEYS["highlights"]: "",
        KEYS["active_tab_hint"]: None,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def set_download(path: str | Path, title: str = "") -> None:
    st.session_state[KEYS["download_path"]] = str(path)
    st.session_state[KEYS["download_title"]] = title
    st.session_state[KEYS["trim_source_path"]] = str(path)


def send_to_trim(path: str | Path | None = None) -> None:
    source = path or st.session_state.get(KEYS["download_path"])
    if source:
        st.session_state[KEYS["trim_source_path"]] = str(source)
    st.session_state[KEYS["active_tab_hint"]] = "trim"


def send_to_transcribe(path: str | Path | None = None) -> None:
    source = path or st.session_state.get(KEYS["trimmed_path"]) or st.session_state.get(
        KEYS["trim_source_path"]
    )
    if source:
        st.session_state[KEYS["transcribe_source_path"]] = str(source)
    st.session_state[KEYS["active_tab_hint"]] = "transcribe"


def send_to_highlights(transcript: str | None = None) -> None:
    if transcript is not None:
        st.session_state[KEYS["transcript"]] = transcript
    st.session_state[KEYS["active_tab_hint"]] = "highlights"


def get_path(key: str) -> Path | None:
    value = st.session_state.get(key)
    if value and Path(value).exists():
        return Path(value)
    return None


def file_badge(path: Path | None, label: str) -> str:
    if path and path.exists():
        size_mb = path.stat().st_size / (1024 * 1024)
        return f"{label}: `{path.name}` ({size_mb:.1f} MB)"
    return f"{label}: _none_"
