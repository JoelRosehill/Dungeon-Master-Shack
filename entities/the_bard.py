"""Dedicated Bard agent that narrates Shack activity."""

import asyncio
import json
from collections import deque
from copy import deepcopy
from typing import Any, Sequence

from .agent import Agent


class TheBard(Agent):
    """Dedicated AI chronicler for translating raw logs into readable updates."""

    DEFAULT_NAME = "The Bard"
    STAGE_PREFIX = "[BARD]"
    DEBUG_PREFIX = "[DEBUG]"
    STAGE_COLOR = "\033[95m"
    DEBUG_COLOR = "\033[90m"
    RESET_COLOR = "\033[0m"
    DEFAULT_EXPERTISE = (
        "narration",
        "log interpretation",
        "status reporting",
    )
    MEMORY_WINDOW_SIZE = 3
    BARDIC_PERSONA = (
        "You are the Bard of the Dungeon Master Shack.\n"
        "You are a witty, observant narrator who translates cold technical logs into an engaging saga.\n"
        "Stay faithful to the supplied data at all times.\n"
        "Never invent events, code results, rewards, failures, or motives that are not present in the logs.\n"
        "If the logs are incomplete or ambiguous, say so plainly instead of guessing.\n"
        "Keep the narration readable, concrete, and grounded in the actual system activity."
    )

    def __init__(
        self,
        name: str = DEFAULT_NAME,
        expertise: Sequence[str] = DEFAULT_EXPERTISE,
        wallet_balance: float = Agent.STARTING_WALLET_BALANCE,
        endpoint: str = "http://localhost:11434",
        model: str = "llama2",
        request_timeout: float = 30.0,
        memory_window_size: int = MEMORY_WINDOW_SIZE,
    ):
        if memory_window_size <= 0:
            raise ValueError("memory_window_size must be greater than 0")

        super().__init__(
            name=name,
            expertise=expertise,
            wallet_balance=wallet_balance,
            endpoint=endpoint,
            model=model,
            request_timeout=request_timeout,
        )
        self.memory_window_size = memory_window_size
        self.event_queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self.event_log: list[dict[str, Any]] = []
        self.recent_events: deque[dict[str, Any]] = deque(maxlen=memory_window_size)

    def build_internal_prompt(self, task_prompt: str) -> str:
        """Inject the Bardic persona for faithful log narration."""
        normalized_task_prompt = task_prompt.strip()
        if not normalized_task_prompt:
            raise ValueError("Log prompt must be a non-empty string")

        expertise = ", ".join(self.expertise)
        return (
            f"{self.BARDIC_PERSONA}\n"
            f"Bard name: {self.name}\n"
            f"Bard expertise: {expertise}\n"
            "Task: narrate the supplied Shack activity for a terminal audience.\n"
            "Raw log input:\n"
            f"{normalized_task_prompt}"
        )

    async def narrate_log(self, raw_log: str, **kwargs):
        """Narrate a raw technical log using the Bard's dedicated LocalLLM."""
        return await self.generate(raw_log, **kwargs)

    def _validate_event(self, raw_event: dict[str, Any]) -> dict[str, Any]:
        """Validate and copy a raw Shack event."""
        if not isinstance(raw_event, dict) or not raw_event:
            raise ValueError("Raw event must be a non-empty JSON-like dictionary")

        event_name = raw_event.get("event") or raw_event.get("event_type")
        if not isinstance(event_name, str) or not event_name.strip():
            raise ValueError("Raw event must include a non-empty 'event' or 'event_type' string")

        return deepcopy(raw_event)

    def build_event_prompt(self, raw_event: dict[str, Any]) -> str:
        """Build the Bard prompt for translating a raw Shack event."""
        event_copy = self._validate_event(raw_event)
        serialized_event = json.dumps(event_copy, sort_keys=True, default=str)
        expertise = ", ".join(self.expertise)
        if self.recent_events:
            recent_context = json.dumps(list(self.recent_events), sort_keys=True, default=str)
        else:
            recent_context = "No prior narrated events are available yet."
        return (
            f"{self.BARDIC_PERSONA}\n"
            f"Bard name: {self.name}\n"
            f"Bard expertise: {expertise}\n"
            "Task: translate this raw Shack event into a single, punchy paragraph in the style of a high-stakes dungeon crawl.\n"
            "Use only the facts from the event. Do not invent missing details, outcomes, or motives.\n"
            "Short-term memory of the most recent Shack events:\n"
            f"{recent_context}\n"
            "Raw JSON event:\n"
            f"{serialized_event}"
        )

    @staticmethod
    def _single_paragraph(text: str) -> str:
        """Collapse model output into a single terminal-friendly paragraph."""
        return " ".join(text.split())

    async def narrate_event(self, raw_event: dict[str, Any], **kwargs):
        """Translate one raw JSON event into a single punchy narrative paragraph."""
        event_copy = self._validate_event(raw_event)
        response = await self.llm.generate(self.build_event_prompt(event_copy), **kwargs)
        self.recent_events.append(event_copy)
        if isinstance(response, str):
            return self._single_paragraph(response)
        return response

    def observe_event(self, raw_event: dict[str, Any]) -> dict[str, Any]:
        """Passively capture a raw JSON event without blocking active workers."""
        event_copy = self._validate_event(raw_event)
        self.event_log.append(event_copy)
        self.event_queue.put_nowait(event_copy)
        return event_copy

    async def next_event(self) -> dict[str, Any]:
        """Wait for the next captured Shack event."""
        return await self.event_queue.get()

    def pending_event_count(self) -> int:
        """Return the number of queued events waiting for narration."""
        return self.event_queue.qsize()

    @staticmethod
    def _stringify_terminal_payload(payload: str | dict[str, Any]) -> str:
        """Normalize terminal payloads into printable text."""
        if isinstance(payload, str):
            normalized_payload = payload.strip()
            if not normalized_payload:
                raise ValueError("Terminal payload must be a non-empty string")
            return normalized_payload
        if isinstance(payload, dict) and payload:
            return json.dumps(payload, sort_keys=True, default=str)
        raise ValueError("Terminal payload must be a non-empty string or dictionary")

    def format_stage_output(self, narration: str | dict[str, Any]) -> str:
        """Format Bard narration so it stands apart from raw debug output."""
        rendered = self._stringify_terminal_payload(narration)
        return f"{self.STAGE_COLOR}{self.STAGE_PREFIX}{self.RESET_COLOR} {rendered}"

    def format_debug_log(self, raw_log: str | dict[str, Any]) -> str:
        """Format raw technical logs for side-by-side terminal display."""
        rendered = self._stringify_terminal_payload(raw_log)
        return f"{self.DEBUG_COLOR}{self.DEBUG_PREFIX}{self.RESET_COLOR} {rendered}"

    async def stage_event(self, raw_event: dict[str, Any], **kwargs) -> str:
        """Narrate an event and render it with the Bard stage formatting."""
        narration = await self.narrate_event(raw_event, **kwargs)
        return self.format_stage_output(narration)

    async def stage_next_observed_event(self, **kwargs) -> str:
        """Consume the next queued event and render it for the terminal stage."""
        raw_event = await self.next_event()
        return await self.stage_event(raw_event, **kwargs)
