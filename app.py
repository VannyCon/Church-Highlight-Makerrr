"""WOLM Tools — Streamlit webapp entry point."""

from __future__ import annotations

import tempfile
import uuid
from datetime import datetime
from pathlib import Path

import streamlit as st

from wolm import __version__
from wolm.config import (
    LANGUAGE_OPTIONS,
    WHISPER_MODELS,
    AppConfig,
    DOWNLOADS_DIR,
    HIGHLIGHTS_DIR,
    TRIMS_DIR,
    TRANSCRIPTS_DIR,
    ensure_data_dirs,
)
from wolm.downloader import download_facebook_video, validate_facebook_url
from wolm.ffmpeg_util import ensure_ffmpeg_on_path, find_ffmpeg_executable
from wolm.highlighter import HighlightConfig, extract_highlights
from wolm.state import KEYS, file_badge, get_path, init_state, send_to_highlights, send_to_transcribe, send_to_trim, set_download
from wolm.transcriber import segments_to_txt, transcribe
from wolm.trimmer import FFmpegNotFoundError, format_timestamp, get_duration, trim_media

# ---------------------------------------------------------------------------
# Page config & global styles
# ---------------------------------------------------------------------------

st.set_page_config(
    page_title="WOLM Tools",
    page_icon="✝",
    layout="wide",
    initial_sidebar_state="expanded",
)

CUSTOM_CSS = """
<style>
    .block-container { padding-top: 1.5rem; max-width: 1100px; }
    h1 { font-weight: 600; letter-spacing: -0.02em; color: #1A1A2E; }
    .wolm-header { font-size: 0.95rem; color: #6B7280; margin-bottom: 1.5rem; }
    .wolm-card {
        background: #FFFFFF;
        border: 1px solid #E5E7EB;
        border-radius: 12px;
        padding: 1.25rem 1.5rem;
        margin-bottom: 1rem;
    }
    .wolm-badge {
        display: inline-block;
        background: #EEF2FF;
        color: #4A6FA5;
        padding: 0.2rem 0.65rem;
        border-radius: 999px;
        font-size: 0.8rem;
        font-weight: 500;
    }
    .stTabs [data-baseweb="tab-list"] { gap: 8px; }
    .stTabs [data-baseweb="tab"] {
        border-radius: 8px 8px 0 0;
        padding: 0.5rem 1.25rem;
        font-weight: 500;
    }
    div[data-testid="stSidebar"] { background: #F8F9FB; }
</style>
"""
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

ensure_data_dirs()
init_state()
app_config = AppConfig.from_env()

try:
    FFMPEG_BIN = ensure_ffmpeg_on_path()
except RuntimeError:
    FFMPEG_BIN = find_ffmpeg_executable()

# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------

with st.sidebar:
    st.markdown("### ⚙ Settings")
    st.caption(f"WOLM Tools v{__version__}")

    backend_options = ["gemini", "openai"]
    default_backend = (
        app_config.default_ai_backend
        if app_config.default_ai_backend in backend_options
        else "gemini"
    )
    ai_backend = st.selectbox(
        "AI Backend (Tab 4)",
        backend_options,
        index=backend_options.index(default_backend),
    )

    if ai_backend == "openai":
        ai_model = st.text_input("OpenAI Model", value=app_config.openai_model)
        if not app_config.openai_api_key:
            st.warning("Set OPENAI_API_KEY in `.env`")
    else:
        ai_model = st.text_input("Gemini Model", value=app_config.gemini_model)
        if not app_config.google_api_key:
            st.warning("Set GOOGLE_API_KEY in `.env`")

    default_whisper = st.selectbox(
        "Default Whisper Model",
        WHISPER_MODELS,
        index=WHISPER_MODELS.index(app_config.default_whisper_model)
        if app_config.default_whisper_model in WHISPER_MODELS
        else 1,
    )

    st.divider()
    if FFMPEG_BIN:
        st.caption(f"ffmpeg: `{Path(FFMPEG_BIN).parent.name}`")
    else:
        st.error("ffmpeg not found — install or set FFMPEG_PATH in .env")

    st.markdown("**Pipeline Status**")
    st.markdown(file_badge(get_path(KEYS["download_path"]), "Downloaded"))
    st.markdown(file_badge(get_path(KEYS["trimmed_path"]), "Trimmed"))
    tx_preview = st.session_state.get(KEYS["transcript"], "")
    if tx_preview:
        st.markdown(f"Transcript: {len(tx_preview):,} chars")
    else:
        st.markdown("Transcript: _none_")

# ---------------------------------------------------------------------------
# Header
# ---------------------------------------------------------------------------

st.title("WOLM Tools")
st.markdown(
    '<p class="wolm-header">Ministry workflow — Download → Trim → Transcribe → Highlights</p>',
    unsafe_allow_html=True,
)

tab_download, tab_trim, tab_transcribe, tab_highlights = st.tabs(
    ["① Download", "② Trim", "③ Transcribe", "④ Highlights"]
)

# ===========================================================================
# TAB 1 — Facebook Download
# ===========================================================================

with tab_download:
    st.markdown('<div class="wolm-card">', unsafe_allow_html=True)
    st.subheader("Facebook Video Download")
    st.caption("Paste a Facebook Live or video link to download locally.")

    fb_url = st.text_input(
        "Facebook URL",
        placeholder="https://www.facebook.com/.../videos/...",
        key="fb_url_input",
    )

    with st.expander("Advanced download options"):
        use_cookies = st.checkbox("Use browser cookies (for private/login-gated videos)")
        cookies_browser = None
        cookies_file = None
        impersonate = None
        if use_cookies:
            cookie_mode = st.radio("Cookie source", ["Browser", "cookies.txt file"])
            if cookie_mode == "Browser":
                cookies_browser = st.selectbox("Browser", ["chrome", "firefox", "edge", "brave"])
            else:
                cookies_upload = st.file_uploader("Upload cookies.txt", type=["txt"])
                if cookies_upload:
                    tmp = Path(tempfile.mkdtemp()) / "cookies.txt"
                    tmp.write_bytes(cookies_upload.read())
                    cookies_file = str(tmp)
            impersonate = st.selectbox(
                "Impersonate (optional)",
                [None, "chrome", "chrome-99", "firefox"],
                format_func=lambda x: "None" if x is None else x,
            )

    col_dl, col_send = st.columns([1, 1])
    with col_dl:
        download_btn = st.button("Download Video", type="primary", use_container_width=True)

    if download_btn:
        if not fb_url.strip():
            st.error("Please enter a Facebook URL.")
        elif not validate_facebook_url(fb_url):
            st.warning("URL may not be a Facebook video link. Attempting download anyway…")

        if fb_url.strip():
            progress = st.progress(0, text="Starting download…")
            status = st.empty()

            def on_progress(msg: str, frac: float) -> None:
                progress.progress(min(frac, 1.0), text=msg)
                status.caption(msg)

            try:
                path, title = download_facebook_video(
                    fb_url.strip(),
                    DOWNLOADS_DIR,
                    cookies_browser=cookies_browser,
                    cookies_file=cookies_file,
                    impersonate=impersonate,
                )
                set_download(path, title)
                progress.progress(1.0, text="Download complete!")
                st.success(f"Downloaded: **{title}**")
            except Exception as exc:
                progress.empty()
                err = str(exc)
                st.error(f"Download failed: {err}")
                if "Errno 22" in err or "Invalid argument" in err:
                    st.warning(
                        "Facebook often puts the full caption in the filename, which Windows rejects. "
                        "The app now downloads via a short temp path with trimmed names — please retry. "
                        "If it still fails, enable **browser cookies** under Advanced options."
                    )
                elif "Cannot parse data" in err or "login" in err.lower():
                    st.info(
                        "This video may require login. Enable **browser cookies** under Advanced options, "
                        "close Chrome/Edge if needed, then retry."
                    )
                else:
                    st.info(
                        "Tip: For private videos, enable browser cookies in Advanced options. "
                        "Ensure yt-dlp is up to date: `pip install -U yt-dlp`"
                    )

    download_path = get_path(KEYS["download_path"])
    if download_path:
        st.video(str(download_path))
        st.caption(f"`{download_path}`")

    with col_send:
        if st.button("Send to Trim →", use_container_width=True, disabled=not download_path):
            send_to_trim()
            st.toast("Sent to Trim tab!", icon="✂️")
            st.rerun()

    st.markdown("</div>", unsafe_allow_html=True)

# ===========================================================================
# TAB 2 — Trim
# ===========================================================================

with tab_trim:
    st.markdown('<div class="wolm-card">', unsafe_allow_html=True)
    st.subheader("Trim Video")
    st.caption("Use the downloaded video or upload a local file, then trim to the sermon segment.")

    source_mode = st.radio(
        "Source",
        ["From Download tab", "Upload local file"],
        horizontal=True,
    )

    trim_source: Path | None = None

    if source_mode == "From Download tab":
        trim_source = get_path(KEYS["trim_source_path"]) or get_path(KEYS["download_path"])
        if trim_source:
            st.success(f"Using: `{trim_source.name}`")
        else:
            st.info("No video from Download tab yet. Download a video or switch to local upload.")
    else:
        uploaded = st.file_uploader("Upload video", type=["mp4", "webm", "mkv", "mov", "avi"])
        if uploaded:
            local_path = TRIMS_DIR / f"upload_{uploaded.name}"
            local_path.write_bytes(uploaded.getvalue())
            trim_source = local_path
            st.session_state[KEYS["trim_source_path"]] = str(local_path)

    if trim_source and trim_source.exists():
        try:
            duration = get_duration(trim_source)
        except FFmpegNotFoundError as exc:
            st.error(str(exc))
            duration = 0.0
        except Exception as exc:
            st.error(f"Could not read video duration: {exc}")
            duration = 0.0

        if duration > 0:
            st.video(str(trim_source))
            st.caption(f"Duration: **{format_timestamp(duration)}** ({duration:.1f}s)")

            start_end = st.slider(
                "Trim range (seconds)",
                min_value=0.0,
                max_value=float(duration),
                value=(0.0, float(duration)),
                step=0.5,
                format="%.1f s",
            )
            start_sec, end_sec = start_end
            st.caption(
                f"Selection: {format_timestamp(start_sec)} → {format_timestamp(end_sec)} "
                f"({end_sec - start_sec:.1f}s)"
            )

            if st.button("Trim Video", type="primary"):
                if end_sec <= start_sec:
                    st.error("End time must be after start time.")
                else:
                    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
                    short = uuid.uuid4().hex[:10]
                    out_name = f"trim_{short}_{ts}.mp4"
                    out_path = TRIMS_DIR / out_name
                    try:
                        with st.spinner("Trimming…"):
                            trim_media(trim_source, start_sec, end_sec, out_path)
                        st.session_state[KEYS["trimmed_path"]] = str(out_path)
                        st.success(f"Trimmed to `{out_name}`")
                    except FFmpegNotFoundError as exc:
                        st.error(str(exc))
                    except Exception as exc:
                        st.error(f"Trim failed: {exc}")

    trimmed_path = get_path(KEYS["trimmed_path"])
    if trimmed_path:
        st.divider()
        st.markdown("**Trimmed preview**")
        st.video(str(trimmed_path))
        if st.button("Send to Transcribe →", type="primary"):
            send_to_transcribe(trimmed_path)
            st.toast("Sent to Transcribe tab!", icon="📝")
            st.rerun()
    elif trim_source and st.button("Skip trim — Send original to Transcribe →"):
        send_to_transcribe(trim_source)
        st.toast("Sent original video to Transcribe!", icon="📝")
        st.rerun()

    st.markdown("</div>", unsafe_allow_html=True)

# ===========================================================================
# TAB 3 — Transcribe
# ===========================================================================

with tab_transcribe:
    st.markdown('<div class="wolm-card">', unsafe_allow_html=True)
    st.subheader("Transcribe")
    st.caption(
        "Local transcription via whisper.cpp. "
        "**Hiligaynon** is prioritized (routed through Tagalog model — closest available)."
    )

    tx_source = get_path(KEYS["transcribe_source_path"]) or get_path(KEYS["trimmed_path"]) or get_path(
        KEYS["trim_source_path"]
    )

    if tx_source:
        st.success(f"Source: `{tx_source.name}`")
        st.video(str(tx_source))
    else:
        direct_upload = st.file_uploader(
            "Or upload audio/video directly",
            type=["mp4", "webm", "mkv", "mov", "mp3", "wav", "m4a"],
            key="tx_direct_upload",
        )
        if direct_upload:
            short = uuid.uuid4().hex[:10]
            ext = Path(direct_upload.name).suffix or ".mp4"
            direct_path = TRANSCRIPTS_DIR / f"direct_{short}{ext}"
            direct_path.write_bytes(direct_upload.getvalue())
            tx_source = direct_path
            st.session_state[KEYS["transcribe_source_path"]] = str(direct_path)

    col_lang, col_model = st.columns(2)
    with col_lang:
        language = st.radio(
            "Language",
            list(LANGUAGE_OPTIONS.keys()),
            index=0,
            horizontal=True,
            help="Hiligaynon uses Tagalog (tl) model internally.",
        )
    with col_model:
        whisper_model = st.selectbox("Whisper model", WHISPER_MODELS, index=WHISPER_MODELS.index(default_whisper))

    if st.button("Start Transcription", type="primary", disabled=not tx_source):
        status_box = st.empty()
        try:
            def on_tx_progress(msg: str) -> None:
                status_box.info(msg)

            with st.spinner("Transcribing locally… this may take a while on CPU."):
                full_text, segments = transcribe(
                    tx_source,
                    language,
                    model_name=whisper_model,
                    progress_callback=on_tx_progress,
                )
            st.session_state[KEYS["transcript"]] = full_text
            st.session_state[KEYS["transcript_language"]] = language
            st.session_state["_tx_segments"] = segments
            status_box.success("Transcription complete!")
        except Exception as exc:
            status_box.error(f"Transcription failed: {exc}")
            if "pywhispercpp" in str(exc).lower() or "No module named" in str(exc):
                st.info(
                    "Install pywhispercpp: `pip install pywhispercpp`. "
                    "On Python 3.14, use Python 3.11/3.12 if wheels are unavailable."
                )

    transcript = st.text_area(
        "Transcript",
        value=st.session_state.get(KEYS["transcript"], ""),
        height=280,
        placeholder="Transcription will appear here…",
    )
    st.session_state[KEYS["transcript"]] = transcript

    col_txt, col_hl = st.columns(2)
    segments = st.session_state.get("_tx_segments", [])
    txt_content = segments_to_txt(segments) if segments else transcript

    with col_txt:
        st.download_button(
            "Download .txt",
            data=txt_content,
            file_name=f"wolm_transcript_{datetime.now():%Y%m%d_%H%M%S}.txt",
            mime="text/plain",
            use_container_width=True,
            disabled=not transcript.strip(),
        )
    with col_hl:
        if st.button("Send to Highlights →", use_container_width=True, disabled=not transcript.strip()):
            send_to_highlights(transcript)
            st.toast("Sent to Highlights tab!", icon="✨")
            st.rerun()

    st.markdown("</div>", unsafe_allow_html=True)

# ===========================================================================
# TAB 4 — AI Highlights
# ===========================================================================

with tab_highlights:
    st.markdown('<div class="wolm-card">', unsafe_allow_html=True)
    st.subheader("AI Highlights")
    st.caption("Extract key sermon points, themes, quotes, and scripture references.")

    transcript_for_hl = st.session_state.get(KEYS["transcript"], "")
    hl_language = st.session_state.get(KEYS["transcript_language"], "Hiligaynon")

    if transcript_for_hl:
        with st.expander("View transcript", expanded=False):
            st.text(transcript_for_hl[:8000] + ("…" if len(transcript_for_hl) > 8000 else ""))
    else:
        st.info("No transcript yet. Complete Tab 3 first, or paste a transcript below.")
        transcript_for_hl = st.text_area("Paste transcript manually", height=150)
        hl_language = st.selectbox("Transcript language", list(LANGUAGE_OPTIONS.keys()), index=0)

    if st.button("Extract Highlights", type="primary", disabled=not transcript_for_hl.strip()):
        try:
            with st.spinner(f"Generating highlights via {ai_backend}…"):
                highlights = extract_highlights(
                    transcript_for_hl,
                    HighlightConfig(
                        backend=ai_backend,
                        model=ai_model,
                        language=hl_language,
                    ),
                    app_config,
                )
            st.session_state[KEYS["highlights"]] = highlights
            st.success("Highlights generated!")
        except Exception as exc:
            st.error(f"Highlight extraction failed: {exc}")
            if "quota" in str(exc).lower() or "429" in str(exc):
                st.info("Gemini quota exceeded for this API key. Check your plan/billing or use a different key.")
            elif "api_key" in str(exc).lower() or "API key" in str(exc):
                st.info("Set a valid GOOGLE_API_KEY in `.env`, then restart the app.")

    highlights_text = st.session_state.get(KEYS["highlights"], "")
    if highlights_text:
        st.markdown(highlights_text)
        st.divider()
        col_md, col_txt = st.columns(2)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        with col_md:
            st.download_button(
                "Download .md",
                data=highlights_text,
                file_name=f"wolm_highlights_{ts}.md",
                mime="text/markdown",
                use_container_width=True,
            )
        with col_txt:
            st.download_button(
                "Download .txt",
                data=highlights_text,
                file_name=f"wolm_highlights_{ts}.txt",
                mime="text/plain",
                use_container_width=True,
            )

    st.markdown("</div>", unsafe_allow_html=True)
