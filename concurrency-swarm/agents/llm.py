from __future__ import annotations
import os
from typing import Any
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage

def get_llm() -> BaseChatModel:
    """Return Google AI Studio Gemini model if GOOGLE_API_KEY is present, else a fallback simulator."""
    api_key = os.getenv("GOOGLE_API_KEY")
    if api_key and api_key != "your-google-ai-studio-api-key-here":
        try:
            from langchain_google_genai import ChatGoogleGenerativeAI
            # Default to gemini-2.5-flash or gemini-2.0-flash
            return ChatGoogleGenerativeAI(
                model="gemini-2.5-flash",
                google_api_key=api_key,
                temperature=0.0
            )
        except Exception as e:
            print(f"[Warning] Failed to initialize Gemini model: {e}. Falling back to internal engine.")
            
    # Fallback lightweight runner for offline / developer environments without API key
    class MockSwarmLLM(BaseChatModel):
        def _generate(self, messages: list[BaseMessage], stop: list[str] | None = None, **kwargs: Any):
            from langchain_core.outputs import ChatGeneration, ChatResult
            content = "Autonomous Council analysis complete: executing deterministic state transitions."
            return ChatResult(generations=[ChatGeneration(message=AIMessage(content=content))])
            
        @property
        def _llm_type(self) -> str:
            return "mock-swarm-gemini"
            
    return MockSwarmLLM()
