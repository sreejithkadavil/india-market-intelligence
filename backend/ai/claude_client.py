"""Anthropic Claude AI client wrapper with caching and retry logic."""
import hashlib
import time
from datetime import datetime, timedelta
from typing import Optional
from backend.utils.config import settings
from backend.utils.logger import logger
from backend.data.cache.memory_cache import cache


class ClaudeClient:
    """Wrapper for Anthropic Claude API with caching and error handling."""

    def __init__(self):
        self.api_key = settings.ANTHROPIC_API_KEY
        self.client = None
        self._init_client()

    def _init_client(self):
        """Initialize the Anthropic client."""
        if not self.api_key or self.api_key == "sk-ant-xxx":
            logger.warning("ANTHROPIC_API_KEY not set - AI features will return placeholder responses")
            self.client = None
            return
        try:
            import anthropic
            self.client = anthropic.Anthropic(api_key=self.api_key)
            logger.info("Claude AI client initialized")
        except Exception as e:
            logger.error(f"Failed to init Claude client: {e}")
            self.client = None

    def analyze(
        self,
        prompt: str,
        system: str = "You are an expert Indian stock market analyst helping retail investors.",
        max_tokens: int = 2000,
        temperature: float = 0.0,
        cache_ttl: int = 3600,
    ) -> str:
        """Send a prompt to Claude and return the response.

        Args:
            prompt: The user prompt/question.
            system: System prompt for context.
            max_tokens: Max response tokens.
            temperature: 0 for consistent, higher for creative.
            cache_ttl: Cache response for N seconds (0 to disable).

        Returns:
            Claude's response text or a fallback message.
        """
        # Check cache first
        prompt_hash = hashlib.md5((system + prompt).encode()).hexdigest()
        cache_key = f"ai:{prompt_hash}"

        if cache_ttl > 0:
            cached = cache.get(cache_key)
            if cached:
                logger.debug("AI response served from cache")
                return cached

        if not self.client:
            return self._fallback_response(prompt)

        # Retry with exponential backoff
        for attempt in range(3):
            try:
                response = self.client.messages.create(
                    model="claude-sonnet-4-20250514",
                    max_tokens=max_tokens,
                    temperature=temperature,
                    system=system,
                    messages=[{"role": "user", "content": prompt}],
                )

                text = response.content[0].text

                # Cache the response
                if cache_ttl > 0:
                    cache.set(cache_key, text, ttl=cache_ttl)

                return text

            except Exception as e:
                logger.warning(f"Claude API attempt {attempt + 1} failed: {e}")
                if attempt < 2:
                    time.sleep(2 ** attempt)

        return self._fallback_response(prompt)

    def _fallback_response(self, prompt: str) -> str:
        """Generate a fallback response when Claude is unavailable."""
        return (
            "AI analysis is currently unavailable. "
            "Please check your ANTHROPIC_API_KEY configuration. "
            "The data shown is based on quantitative metrics only."
        )


# Global client instance
claude = ClaudeClient()
