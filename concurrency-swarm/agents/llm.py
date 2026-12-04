from __future__ import annotations
import os
from typing import Any
from dotenv import load_dotenv
from langchain_core.language_models.chat_models import BaseChatModel

load_dotenv()

DEFAULT_GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")


def extract_text(content: Any) -> str:
    """Normalize LangChain message content (str or list of text/thinking blocks) into plain text."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                parts.append(str(item.get("text", "")))
            elif isinstance(item, str):
                parts.append(item)
        return "\n".join(p for p in parts if p).strip()
    return str(content)


def get_llm(model: str | None = None) -> BaseChatModel:
    """Return configured Google Gemini chat model; fails loudly if API key is missing."""
    api_key = (os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY") or "").strip()
    if not api_key or api_key == "your-google-ai-studio-api-key-here":
        raise RuntimeError(
            "GOOGLE_API_KEY is not configured. Set a valid GOOGLE_API_KEY in your .env file or environment."
        )

    from langchain_google_genai import ChatGoogleGenerativeAI

    return ChatGoogleGenerativeAI(
        model=model or DEFAULT_GEMINI_MODEL,
        google_api_key=api_key,
        temperature=0.0,
    )
