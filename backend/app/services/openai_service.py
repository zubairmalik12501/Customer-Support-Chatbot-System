import json
import logging
import re
from collections.abc import Sequence

from openai import OpenAI

from backend.app.config import Settings


logger = logging.getLogger(__name__)


class OpenAIService:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.client = OpenAI(api_key=settings.openai_api_key) if settings.openai_api_key else None

    def _call_text(self, instructions: str, prompt: str) -> str | None:
        if not self.client:
            return None

        last_error: Exception | None = None
        for attempt in range(3):
            try:
                response = self.client.responses.create(
                    model=self.settings.openai_model,
                    instructions=instructions,
                    input=prompt,
                    max_output_tokens=300,
                )
                output_text = getattr(response, "output_text", None)
                if output_text:
                    return output_text.strip()
            except Exception as exc:  # pragma: no cover - network path
                last_error = exc
                logger.warning("OpenAI call failed on attempt %s: %s", attempt + 1, exc)

        if last_error:
            logger.error("OpenAI request failed after retries: %s", last_error)
        return None

    def classify_intent(self, message: str) -> str:
        normalized = message.lower()
        fallback = self._heuristic_intent(normalized)

        instructions = (
            "Classify the customer support message into exactly one label from this list: "
            "return_request, return_status, refund_query, order_lookup, human_escalation, general_support. "
            "Return only the label."
        )
        result = self._call_text(instructions, f"Customer message: {message}")
        if result:
            candidate = result.strip().lower()
            if candidate in {
                "return_request",
                "return_status",
                "refund_query",
                "order_lookup",
                "human_escalation",
                "general_support",
            }:
                return candidate
        return fallback

    def detect_reason_category(self, message: str) -> str | None:
        normalized = message.lower()
        if "damag" in normalized or "broken" in normalized or "defect" in normalized:
            return "damaged"
        if "wrong item" in normalized or "incorrect" in normalized or "different item" in normalized:
            return "wrong_item"
        if "change my mind" in normalized or "dont want" in normalized or "don't want" in normalized:
            return "change_of_mind"

        instructions = (
            "Read the message and return only one label from: damaged, wrong_item, change_of_mind, other. "
            "Do not add any explanation."
        )
        result = self._call_text(instructions, f"Return reason: {message}")
        if result:
            candidate = result.strip().lower()
            if candidate in {"damaged", "wrong_item", "change_of_mind", "other"}:
                return candidate
        return None

    def compose_response(self, *, customer_message: str, context_lines: Sequence[str], fallback: str) -> str:
        instructions = (
            "You are a returns support agent for an ecommerce store. Respond naturally, professionally, "
            "and concisely. Use the workflow context faithfully. Do not invent policy exceptions."
        )
        prompt = (
            f"Customer message: {customer_message}\n"
            f"Workflow context:\n- " + "\n- ".join(context_lines) + "\n"
            "Draft the final reply."
        )
        result = self._call_text(instructions, prompt)
        return result or fallback

    @staticmethod
    def extract_order_id(message: str) -> str | None:
        match = re.search(r"\bORD-\d{4,}\b", message.upper())
        return match.group(0) if match else None

    @staticmethod
    def _heuristic_intent(normalized: str) -> str:
        if "human" in normalized or "agent" in normalized or "escalat" in normalized:
            return "human_escalation"
        if "status" in normalized or "track" in normalized or "where is my return" in normalized:
            return "return_status"
        if "refund" in normalized:
            return "refund_query"
        if "return" in normalized or "replace" in normalized:
            return "return_request"
        if "order" in normalized:
            return "order_lookup"
        return "general_support"
