from __future__ import annotations
import os
from dotenv import load_dotenv
from langchain_core.language_models.chat_models import BaseChatModel

load_dotenv()


def get_llm() -> BaseChatModel:
    """Return configured Google Gemini chat model; fails loudly if GOOGLE_API_KEY is missing."""
    api_key = os.getenv("GOOGLE_API_KEY", "").strip()
    if not api_key or api_key == "your-google-ai-studio-api-key-here":
        raise RuntimeError(
            "GOOGLE_API_KEY is not configured. Set a valid GOOGLE_API_KEY in your .env file or environment."
        )

    from langchain_google_genai import ChatGoogleGenerativeAI

    return ChatGoogleGenerativeAI(
        model="gemini-2.5-flash",
        google_api_key=api_key,
        temperature=0.0,
    )
