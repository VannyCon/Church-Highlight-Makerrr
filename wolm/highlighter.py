"""AI highlight extraction for WOLM Ministry transcripts."""

from __future__ import annotations

from dataclasses import dataclass

from wolm.config import AppConfig

WOLM_SYSTEM_PROMPT = """You are an assistant for WOLM Ministry, a Christian ministry that broadcasts Facebook Live sermons and teachings.

Your task is to extract meaningful highlights from sermon transcripts. The content may be in Hiligaynon (Ilonggo), Tagalog, or English.

Produce a well-structured summary with these sections:

## Key Highlights
- 5-8 bullet points of the most important messages

## Main Themes
- 3-5 recurring spiritual themes

## Notable Quotes
- 3-5 direct or near-direct quotes worth remembering (preserve original language)

## Scripture References
- List any Bible verses mentioned or alluded to (book chapter:verse). If none detected, write "None detected."

## Prayer & Application Points
- Practical takeaways for listeners

Keep the tone respectful and ministry-focused. Use clear markdown formatting."""

USER_PROMPT_TEMPLATE = """Please extract highlights from this WOLM Ministry transcript.

Language context: {language}

---
{transcript}
---

Provide the structured highlight summary."""


@dataclass
class HighlightConfig:
    backend: str  # "gemini", "openai"
    model: str
    language: str = "Hiligaynon"


def _call_openai(transcript: str, config: HighlightConfig, app_config: AppConfig) -> str:
    from openai import OpenAI

    if not app_config.openai_api_key:
        raise ValueError("OPENAI_API_KEY is not set in .env")

    client = OpenAI(api_key=app_config.openai_api_key)
    response = client.chat.completions.create(
        model=config.model or app_config.openai_model,
        messages=[
            {"role": "system", "content": WOLM_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": USER_PROMPT_TEMPLATE.format(
                    language=config.language,
                    transcript=transcript,
                ),
            },
        ],
        temperature=0.4,
    )
    return response.choices[0].message.content or ""


def _call_gemini(transcript: str, config: HighlightConfig, app_config: AppConfig) -> str:
    import google.generativeai as genai

    if not app_config.google_api_key:
        raise ValueError("GOOGLE_API_KEY is not set in .env")

    genai.configure(api_key=app_config.google_api_key)
    model = genai.GenerativeModel(
        model_name=config.model or app_config.gemini_model,
        system_instruction=WOLM_SYSTEM_PROMPT,
    )
    response = model.generate_content(
        USER_PROMPT_TEMPLATE.format(language=config.language, transcript=transcript)
    )
    return response.text or ""


def extract_highlights(
    transcript: str,
    config: HighlightConfig,
    app_config: AppConfig,
) -> str:
    if not transcript.strip():
        raise ValueError("Transcript is empty. Transcribe a video first.")

    backend = config.backend.lower()
    if backend == "openai":
        return _call_openai(transcript, config, app_config)
    if backend == "gemini":
        return _call_gemini(transcript, config, app_config)
    raise ValueError(f"Unknown AI backend: {config.backend}")
