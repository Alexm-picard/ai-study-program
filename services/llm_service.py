"""
LLM service for generating responses using Cloudflare Workers AI.

Uses async httpx throughout so it never blocks the asyncio event loop —
previously the synchronous `requests` library stalled every uvicorn worker
thread for the full duration of each LLM call (~1–5 s).

Supports both single-shot and streaming (SSE) responses.
"""

import json
import re
from typing import AsyncIterator, List, Dict, Optional
import httpx
from api.config import settings


class LLMService:
    """Service for LLM response generation."""

    def __init__(
        self,
        model: str = "@cf/meta/llama-3.1-8b-instruct",
        temperature: float = 0.7,
        max_tokens: int = 500,
    ):
        """
        Initialize LLM service.

        Args:
            model: Cloudflare Workers AI model (default: llama-3.1-8b-instruct)
            temperature: Sampling temperature (default: 0.7)
            max_tokens: Max tokens in response (default: 500)
        """
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens

        self.account_id = settings.cloudflare_account_id
        self.api_token = settings.cloudflare_api_token

        if not self.account_id or not self.api_token:
            raise ValueError("Cloudflare Workers AI credentials not configured")

        self.api_endpoint = (
            f"https://api.cloudflare.com/client/v4/accounts/"
            f"{self.account_id}/ai/run/{self.model}"
        )
        self._headers = {
            "Authorization": f"Bearer {self.api_token}",
            "Content-Type": "application/json",
        }

    # ------------------------------------------------------------------
    # Core generation
    # ------------------------------------------------------------------

    async def generate_response(
        self,
        prompt: str,
        system_prompt: str = "",
        conversation_history: Optional[List[Dict[str, str]]] = None,
    ) -> str:
        """
        Generate a complete (non-streaming) LLM response.

        Args:
            prompt: User-facing prompt text.
            system_prompt: Optional system instruction.  Sent as a separate
                ``system`` message so LLaMA 3.1's instruction-following applies
                correctly.
            conversation_history: Optional list of prior turns as
                ``{"role": "user"|"assistant", "content": str}`` dicts.
                Inserted between the system message and the current user
                message so the LLM gets full conversational context.

        Returns:
            Generated response text.
        """
        messages = self._build_messages(prompt, system_prompt, conversation_history)
        payload = {
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }

        async with httpx.AsyncClient(timeout=30) as client:
            try:
                response = await client.post(self.api_endpoint, headers=self._headers, json=payload)
                response.raise_for_status()
            except httpx.HTTPStatusError as exc:
                raise Exception(f"LLM API HTTP error {exc.response.status_code}: {exc}")
            except httpx.RequestError as exc:
                raise Exception(f"LLM API request failed: {exc}")

        result = response.json()
        return self._extract_text(result)

    async def stream_response(
        self,
        prompt: str,
        system_prompt: str = "",
        conversation_history: Optional[List[Dict[str, str]]] = None,
    ) -> AsyncIterator[str]:
        """
        Stream an LLM response token-by-token via Cloudflare SSE.

        Cloudflare Workers AI returns SSE lines when ``stream: true`` is set:
            data: {"response": "Hello"}
            data: {"response": " world"}
            data: [DONE]

        Yields decoded text tokens so callers can forward them over HTTP SSE.

        Args:
            prompt: User-facing prompt text.
            system_prompt: Optional system instruction.
            conversation_history: Optional list of prior turns as
                ``{"role": "user"|"assistant", "content": str}`` dicts.
        """
        messages = self._build_messages(prompt, system_prompt, conversation_history)
        payload = {
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "stream": True,
        }

        async with httpx.AsyncClient(timeout=60) as client:
            async with client.stream(
                "POST", self.api_endpoint, headers=self._headers, json=payload
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line.startswith("data: "):
                        continue
                    raw = line[len("data: ") :]
                    if raw.strip() == "[DONE]":
                        break
                    try:
                        chunk = json.loads(raw)
                        token = chunk.get("response", "")
                        if token:
                            yield token
                    except json.JSONDecodeError:
                        continue

    # ------------------------------------------------------------------
    # Downstream helpers
    # ------------------------------------------------------------------

    async def generate_flashcards(
        self,
        question: str,
        answer: str,
        context: str,
    ) -> List[Dict[str, str]]:
        """
        Generate flashcards from a Q&A exchange and its source context.

        Returns a list of {question, answer} dicts.  Falls back to a single
        card derived from the original Q&A if generation or parsing fails.
        """
        system_prompt = (
            "You are a flashcard generator. Generate concise, high-quality flashcards. "
            "Format EACH flashcard exactly as:\nQ: <question>\nA: <answer>"
        )
        user_prompt = (
            f"Based on this Q&A and context, generate 3-5 flashcards.\n\n"
            f"Original Question: {question}\n\n"
            f"Answer: {answer}\n\n"
            f"Context (excerpt): {context[:500]}"
        )

        try:
            flashcard_text = await self.generate_response(user_prompt, system_prompt)
            flashcards = self._parse_flashcards(flashcard_text)
            if flashcards:
                return flashcards
        except Exception:
            pass

        # Fallback: one card from the original exchange
        return [
            {
                "question": question,
                "answer": answer[:200] + ("…" if len(answer) > 200 else ""),
            }
        ]

    async def generate_title(self, first_message: str) -> str:
        """
        Generate a 3-6 word session title summarising the user's first message.

        Falls back to the first 50 characters of the message if the LLM call fails.
        """
        system_prompt = (
            "You are a title generator. Given a question or statement, produce a "
            "short title of 3 to 6 words with no punctuation and no quotes. "
            "Output ONLY the title — nothing else."
        )
        user_prompt = f"Generate a title for: {first_message[:300]}"
        try:
            title = await self.generate_response(user_prompt, system_prompt=system_prompt)
            # Strip surrounding quotes/punctuation the model sometimes adds
            title = title.strip().strip("\"'").strip()
            # Cap at 80 chars in case the model ignores the word limit
            return title[:80] if title else first_message[:50]
        except Exception:
            return first_message[:50]

    def extract_follow_up_questions(self, response: str) -> List[str]:
        """
        Extract follow-up questions from an LLM response.

        Looks for explicit "follow-up questions:" sections first, then falls
        back to extracting question-mark sentences.
        """
        follow_ups: List[str] = []

        pattern = (
            r"(?:follow[- ]?up questions?|you might also (?:want to )?explore"
            r"|consider these questions?):\s*\n((?:[-•*\d.]+.+\n?)+)"
        )
        match = re.search(pattern, response, re.IGNORECASE)
        if match:
            question_lines = re.findall(r"[-•*\d.]+\s*(.+)", match.group(1))
            follow_ups.extend(q.strip() for q in question_lines if q.strip())

        if not follow_ups:
            questions = re.findall(r"([^.!?]+\?)", response)
            follow_ups = [q.strip() for q in questions[-3:]]

        return follow_ups

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _build_messages(
        prompt: str,
        system_prompt: str = "",
        conversation_history: Optional[List[Dict[str, str]]] = None,
    ) -> list:
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        if conversation_history:
            messages.extend(conversation_history)
        messages.append({"role": "user", "content": prompt})
        return messages

    @staticmethod
    def _extract_text(result: dict) -> str:
        """Extract the generated text from a Cloudflare Workers AI response."""
        if "result" in result and "response" in result["result"]:
            return result["result"]["response"]
        if "result" in result and isinstance(result["result"], str):
            return result["result"]
        raise Exception(f"Unexpected Cloudflare AI response format: {result}")

    @staticmethod
    def _parse_flashcards(text: str) -> List[Dict[str, str]]:
        """Parse Q: / A: formatted flashcards from raw text."""
        flashcards = []
        pattern = r"Q:\s*(.+?)\s*A:\s*(.+?)(?=Q:|$)"
        for question, answer in re.findall(pattern, text, re.DOTALL | re.IGNORECASE):
            flashcards.append({"question": question.strip(), "answer": answer.strip()})
        return flashcards


# Singleton — avoids rebuilding the endpoint URL and headers on every request.
_llm_service_instance: LLMService | None = None


def get_llm_service() -> LLMService:
    """Get singleton LLMService instance."""
    global _llm_service_instance
    if _llm_service_instance is None:
        _llm_service_instance = LLMService()
    return _llm_service_instance
