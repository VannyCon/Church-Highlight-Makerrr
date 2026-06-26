# WOLM Tools

A local Streamlit webapp for **WOLM Ministry** to process Facebook Live sermons:

1. **Download** — Fetch Facebook video via yt-dlp  
2. **Trim** — Cut to the sermon segment (or upload locally)  
3. **Transcribe** — Local whisper.cpp (Hiligaynon / Tagalog / English)  
4. **Highlights** — AI extracts key points, themes, quotes, and scripture  

## Requirements

- **Python 3.11 or 3.12** (recommended; 3.14 may lack pywhispercpp wheels)
- **ffmpeg** — required for trim + audio extraction  
  ```powershell
  winget install ffmpeg
  ```
- **Ollama** (optional, for local AI highlights) — [ollama.com](https://ollama.com)  
  ```powershell
  ollama pull llama3.2
  ```

## Setup

```powershell
cd "C:\Users\ivanc\Desktop\PYTHON WOLM  TOOLS"

# Create virtual environment (Python 3.12 recommended)
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1

pip install -r requirements.txt

# Copy and edit environment variables
copy .env.example .env
```

Edit `.env` with your API keys if using cloud AI (OpenAI or Gemini).

## Run

```powershell
streamlit run app.py
```

Open the URL shown in the terminal (usually `http://localhost:8501`).

## Workflow

| Tab | Action |
|-----|--------|
| ① Download | Paste Facebook URL → Download → **Send to Trim** |
| ② Trim | Adjust range slider → Trim → **Send to Transcribe** |
| ③ Transcribe | Pick language (Hiligaynon default) → Transcribe → Download `.txt` → **Send to Highlights** |
| ④ Highlights | Choose AI backend → Extract → Download `.md` / `.txt` |

## Language note (Hiligaynon)

Whisper does not have a dedicated Hiligaynon model. The app routes Hiligaynon through the **Tagalog (`tl`)** model as the closest supported language. Accuracy on pure Hiligaynon speech may vary.

## Facebook download tips

- **Public videos** usually work without extra setup.
- **Private / login-gated** videos: enable *Advanced download options* → use browser cookies (Chrome/Firefox/Edge).
- Update yt-dlp regularly: `pip install -U yt-dlp`
- Optional: `pip install curl-cffi` for impersonation support.

## Whisper models

Models download automatically on first use. Larger = more accurate but slower on CPU:

| Model | Size | Speed |
|-------|------|-------|
| tiny | ~75 MB | Fastest |
| base | ~142 MB | Good default |
| small | ~466 MB | Better |
| medium | ~1.5 GB | High accuracy |
| large-v3 | ~3 GB | Best |

## AI backends (Tab 4)

| Backend | Config |
|---------|--------|
| **Ollama** (default) | `OLLAMA_URL`, `OLLAMA_MODEL` — fully local |
| **OpenAI** | `OPENAI_API_KEY`, `OPENAI_MODEL` |
| **Gemini** | `GOOGLE_API_KEY`, `GEMINI_MODEL` |

## Project structure

```
app.py                 # Streamlit UI
wolm/
  config.py            # Settings & paths
  downloader.py        # yt-dlp Facebook download
  trimmer.py           # ffmpeg trim
  transcriber.py       # pywhispercpp
  highlighter.py       # OpenAI / Gemini / Ollama
  state.py             # Cross-tab session state
data/                  # Downloads, trims, transcripts (gitignored)
```

## License

MIT — for WOLM Ministry internal use.
