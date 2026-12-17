from __future__ import annotations

import time
from typing import Any
from src.config.settings import Settings


class LLMConfigError(RuntimeError):
    """Raised when an LLM API key or provider configuration is missing."""


class LLMClient:
    """Unified LLM adapter supporting Gemini (primary) and Groq (1-line switch)."""

    def __init__(self, cfg: Settings):
        self.cfg = cfg
        self._gemini_clients: dict[str, Any] = {}
        self._groq_clients: dict[str, Any] = {}

    def generate(
        self,
        system_instruction: str,
        user_prompt: str,
        provider_override: str | None = None,
    ) -> dict[str, Any]:
        provider = (provider_override or self.cfg.llm_provider).lower().strip()
        start = time.perf_counter()

        if provider == "gemini":
            text, model_used = self._call_gemini(system_instruction, user_prompt)
        elif provider == "groq":
            text, model_used = self._call_groq(system_instruction, user_prompt)
        else:
            raise LLMConfigError(f"Unsupported LLM provider: {provider}")

        elapsed_ms = (time.perf_counter() - start) * 1000.0
        return {
            "text": text.strip(),
            "provider": provider,
            "model": model_used,
            "latency_ms": round(elapsed_ms, 2),
        }

    def _call_gemini(self, system_instruction: str, user_prompt: str) -> tuple[str, str]:
        api_key = self.cfg.gemini_api_key.strip()
        if not api_key or api_key == "your_gemini_api_key_here":
            raise LLMConfigError(
                "GEMINI_API_KEY is not configured. Add it in Settings or .env."
            )
        from google import genai
        from google.genai import types

        client = self._gemini_clients.get(api_key)
        if client is None:
            client = genai.Client(api_key=api_key)
            self._gemini_clients[api_key] = client

        sdk_version = str(getattr(genai, "__version__", "3.0.0"))
        if hasattr(client, "interactions") and not sdk_version.startswith(("0.", "1.", "2.")):
            interaction = client.interactions.create(
                model=self.cfg.gemini_model,
                input=user_prompt,
                system_instruction=system_instruction,
                generation_config={
                    "thinking_level": "low",
                    "max_output_tokens": max(self.cfg.llm_max_tokens, 2048),
                },
                store=False,
            )
            text = interaction.output_text or ""
            return text, self.cfg.gemini_model

        response = client.models.generate_content(
            model=self.cfg.gemini_model,
            contents=user_prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_instruction,
                temperature=self.cfg.llm_temperature,
                max_output_tokens=max(self.cfg.llm_max_tokens, 2048),
            ),
        )
        text = getattr(response, "text", None) or ""
        return text, self.cfg.gemini_model

    def _call_groq(self, system_instruction: str, user_prompt: str) -> tuple[str, str]:
        api_key = self.cfg.groq_api_key.strip()
        if not api_key or api_key == "your_groq_api_key_here":
            raise LLMConfigError(
                "GROQ_API_KEY is not configured. Add it in Settings or .env."
            )
        from groq import Groq

        client = self._groq_clients.get(api_key)
        if client is None:
            client = Groq(api_key=api_key)
            self._groq_clients[api_key] = client
        completion = client.chat.completions.create(
            model=self.cfg.groq_model,
            messages=[
                {"role": "system", "content": system_instruction},
                {"role": "user", "content": user_prompt},
            ],
            temperature=self.cfg.llm_temperature,
            max_tokens=self.cfg.llm_max_tokens,
        )
        text = completion.choices[0].message.content or ""
        return text, self.cfg.groq_model
