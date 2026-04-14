"""Thread-safe quest board data structure foundations."""

import asyncio
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import AsyncIterator, Literal
from uuid import uuid4

from entities.models import Quest


QueueName = Literal[
    "pending_quests",
    "needs_testing",
    "bug_fixing_queue",
    "verified_quests",
]

ClaimableQueueName = Literal["pending_quests", "bug_fixing_queue"]


@dataclass(frozen=True)
class TrackedQuest:
    """Quest claim record stored while an agent is actively working."""

    quest: Quest
    claimed_by: str
    claim_signature: str
    source_queue: ClaimableQueueName
    claimed_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass(frozen=True)
class TestingSubmission:
    """Code package submitted by a programmer for the testing queue."""

    quest: Quest
    programmer_name: str
    claim_signature: str
    staked_amount: float
    generated_code: str
    language: str = "python"
    submitted_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    @property
    def id(self) -> str:
        """Expose quest id for queue parity with raw Quest objects."""
        return self.quest.id


@dataclass
class QuestBoard:
    """Central in-memory board for quests moving through the Shack."""

    pending_quests: list[Quest] = field(default_factory=list)
    needs_testing: list[Quest | TestingSubmission] = field(default_factory=list)
    bug_fixing_queue: list[Quest] = field(default_factory=list)
    verified_quests: list[Quest] = field(default_factory=list)
    active_claims: dict[str, TrackedQuest] = field(default_factory=dict, init=False, repr=False)
    lock: asyncio.Lock = field(init=False, repr=False)

    def __post_init__(self):
        self.lock = asyncio.Lock()

    def _get_queue(self, queue_name: QueueName) -> list[Quest] | list[Quest | TestingSubmission]:
        return getattr(self, queue_name)

    def _get_claimable_queue(self, queue_name: ClaimableQueueName) -> list[Quest]:
        if queue_name not in {"pending_quests", "bug_fixing_queue"}:
            raise ValueError("Tasks can only be claimed from pending_quests or bug_fixing_queue")
        return self._get_queue(queue_name)

    @staticmethod
    def _normalize_skills(skills: list[str] | tuple[str, ...]) -> set[str]:
        return {skill.strip().lower() for skill in skills if skill.strip()}

    def _quest_matches_skills(self, quest: Quest, agent_skills: set[str]) -> bool:
        required_skills = self._normalize_skills(tuple(quest.required_skills))
        return required_skills.issubset(agent_skills)

    @asynccontextmanager
    async def locked(self) -> AsyncIterator["QuestBoard"]:
        """Freeze the board while an agent performs queue operations."""
        async with self.lock:
            yield self

    async def push_quest(self, queue_name: QueueName, quest: Quest) -> int:
        """Push a quest onto one of the board queues under the board lock."""
        async with self.lock:
            queue = self._get_queue(queue_name)
            queue.append(quest)
            return len(queue)

    async def pull_quest(self, queue_name: QueueName) -> Quest | TestingSubmission | None:
        """Pull the next quest from a queue under the board lock."""
        async with self.lock:
            queue = self._get_queue(queue_name)
            if not queue:
                return None
            return queue.pop(0)

    async def claim_next_task(
        self,
        agent_name: str,
        agent_skills: list[str] | tuple[str, ...],
        queue_name: ClaimableQueueName = "pending_quests",
    ) -> TrackedQuest | None:
        """Atomically claim the next skill-matching quest and move it into tracking."""
        normalized_agent_name = agent_name.strip()
        if not normalized_agent_name:
            raise ValueError("Agent name must be a non-empty string")

        normalized_skills = self._normalize_skills(agent_skills)
        if not normalized_skills:
            raise ValueError("Agent skills must contain at least one non-empty string")

        async with self.lock:
            queue = self._get_claimable_queue(queue_name)
            for index, quest in enumerate(queue):
                if not self._quest_matches_skills(quest, normalized_skills):
                    continue

                claimed_quest = queue.pop(index)
                tracked_quest = TrackedQuest(
                    quest=claimed_quest,
                    claimed_by=normalized_agent_name,
                    claim_signature=uuid4().hex,
                    source_queue=queue_name,
                )
                self.active_claims[claimed_quest.id] = tracked_quest
                return tracked_quest

            return None

    async def submit_result(
        self,
        quest_id: str,
        agent_signature: str,
        destination_queue: QueueName,
    ) -> Quest:
        """Atomically move a tracked quest into its next queue using a valid claim signature."""
        normalized_quest_id = quest_id.strip()
        normalized_signature = agent_signature.strip()
        if not normalized_quest_id:
            raise ValueError("Quest id must be a non-empty string")
        if not normalized_signature:
            raise ValueError("Agent signature must be a non-empty string")

        async with self.lock:
            tracked_quest = self.active_claims.get(normalized_quest_id)
            if tracked_quest is None:
                raise ValueError("Quest is not currently tracked by the board")
            if tracked_quest.claim_signature != normalized_signature:
                raise ValueError("Invalid agent signature for tracked quest")

            destination = self._get_queue(destination_queue)
            destination.append(tracked_quest.quest)
            del self.active_claims[normalized_quest_id]
            return tracked_quest.quest

    async def return_claim_to_queue(
        self,
        quest_id: str,
        agent_signature: str,
        destination_queue: ClaimableQueueName | None = None,
    ) -> Quest:
        """Return an active claim to a claimable queue after a failed work attempt."""
        normalized_quest_id = quest_id.strip()
        normalized_signature = agent_signature.strip()
        if not normalized_quest_id:
            raise ValueError("Quest id must be a non-empty string")
        if not normalized_signature:
            raise ValueError("Agent signature must be a non-empty string")

        async with self.lock:
            tracked_quest = self.active_claims.get(normalized_quest_id)
            if tracked_quest is None:
                raise ValueError("Quest is not currently tracked by the board")
            if tracked_quest.claim_signature != normalized_signature:
                raise ValueError("Invalid agent signature for tracked quest")

            queue_name = destination_queue or tracked_quest.source_queue
            destination = self._get_claimable_queue(queue_name)
            destination.insert(0, tracked_quest.quest)
            del self.active_claims[normalized_quest_id]
            return tracked_quest.quest

    async def submit_code_for_testing(
        self,
        quest_id: str,
        agent_signature: str,
        programmer_name: str,
        generated_code: str,
        staked_amount: float,
    ) -> TestingSubmission:
        """Move a claimed quest into needs_testing with the raw generated code payload."""
        normalized_quest_id = quest_id.strip()
        normalized_signature = agent_signature.strip()
        normalized_programmer_name = programmer_name.strip()
        normalized_generated_code = generated_code.strip()

        if not normalized_quest_id:
            raise ValueError("Quest id must be a non-empty string")
        if not normalized_signature:
            raise ValueError("Agent signature must be a non-empty string")
        if not normalized_programmer_name:
            raise ValueError("Programmer name must be a non-empty string")
        if not normalized_generated_code:
            raise ValueError("Generated code must be a non-empty string")

        stake = float(staked_amount)
        if stake <= 0:
            raise ValueError("Staked amount must be greater than 0")

        async with self.lock:
            tracked_quest = self.active_claims.get(normalized_quest_id)
            if tracked_quest is None:
                raise ValueError("Quest is not currently tracked by the board")
            if tracked_quest.claim_signature != normalized_signature:
                raise ValueError("Invalid agent signature for tracked quest")
            if tracked_quest.claimed_by != normalized_programmer_name:
                raise ValueError("Only the claiming programmer may submit generated code")

            submission = TestingSubmission(
                quest=tracked_quest.quest,
                programmer_name=normalized_programmer_name,
                claim_signature=normalized_signature,
                staked_amount=round(stake, 2),
                generated_code=normalized_generated_code,
            )
            self.needs_testing.append(submission)
            del self.active_claims[normalized_quest_id]
            return submission
