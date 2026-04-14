"""Asynchronous programmer workflow for pulling quests and generating code."""

import asyncio
from dataclasses import dataclass

from entities.agent import Agent
from entities.models import Quest
from entities.the_bard import TheBard
from providers.markdown_utils import strip_markdown
from shack.quest_board import ClaimableQueueName, QuestBoard, TestingSubmission, TrackedQuest


@dataclass(frozen=True)
class ClaimedStake:
    """Claim and staking record captured at the start of a coding cycle."""

    tracked_quest: TrackedQuest
    confidence_score: float
    stake_amount: float


@dataclass(frozen=True)
class ProgrammerLoopResult:
    """Summary of one programmer's continuous pull-and-code session."""

    agent_name: str
    submissions: tuple[TestingSubmission, ...]
    idle_polls: int


class AsyncProgrammerLoop:
    """Persistent async loop for programmers to pull quests and submit raw code."""

    def __init__(
        self,
        poll_interval_seconds: float = 0.02,
        max_idle_polls: int = 3,
        minimum_stake: float = 0.01,
    ):
        if poll_interval_seconds <= 0:
            raise ValueError("poll_interval_seconds must be greater than 0")
        if max_idle_polls <= 0:
            raise ValueError("max_idle_polls must be greater than 0")
        if minimum_stake <= 0:
            raise ValueError("minimum_stake must be greater than 0")

        self.poll_interval_seconds = poll_interval_seconds
        self.max_idle_polls = max_idle_polls
        self.minimum_stake = minimum_stake

    @staticmethod
    def _assert_programmer(agent: Agent) -> None:
        if not isinstance(agent, Agent):
            raise ValueError("Coding loop requires an Agent instance")
        if not agent.in_council or agent.banished:
            raise ValueError("Coder must be an active, non-banished council member")
        if not agent.can_run_coding_loop():
            raise ValueError("Only Programmer or Elite Fixer roles may run coding loops")

    @staticmethod
    def _default_claim_queue(agent: Agent) -> ClaimableQueueName:
        if agent.is_elite_fixer:
            return "bug_fixing_queue"
        return "pending_quests"

    @staticmethod
    def _normalize_quest(quest: Quest) -> Quest:
        if not isinstance(quest, Quest):
            raise ValueError("Coding loop requires Quest objects")
        return quest

    @staticmethod
    def _normalize_generated_code(generated_payload: str | dict) -> str:
        if isinstance(generated_payload, dict):
            if generated_payload.get("success") is False:
                message = generated_payload.get("message", "Unknown code generation failure")
                raise RuntimeError(f"Code generation failed: {message}")
            raise ValueError("Code generation must return plain text code, not a JSON object")

        if not isinstance(generated_payload, str):
            raise ValueError("Code generation must return a non-empty string")

        cleaned_code = strip_markdown(generated_payload).strip()
        if not cleaned_code:
            raise ValueError("Generated code must be a non-empty string")

        return cleaned_code

    def build_coding_prompt(self, quest: Quest) -> str:
        """Build the specialized cognitive prompt for raw Python generation."""
        normalized_quest = self._normalize_quest(quest)
        required_skills = ", ".join(normalized_quest.required_skills)

        return (
            "Coding Quest Execution\n"
            "You are assigned to implement this atomic quest now.\n"
            "Return only runnable Python code that solves the quest requirements.\n"
            "Do not include markdown fences, explanations, bullet points, or commentary.\n"
            "If helper functions are needed, include them in the same response.\n"
            "Quest Details:\n"
            f"Quest ID: {normalized_quest.id}\n"
            f"Title: {normalized_quest.title}\n"
            f"Description: {normalized_quest.description}\n"
            f"Required Skills: {required_skills}\n"
            f"Difficulty: {normalized_quest.difficulty}\n"
            f"Reward: {normalized_quest.reward}"
        )

    @staticmethod
    def estimate_confidence(agent: Agent, quest: Quest) -> float:
        """Estimate confidence from skill overlap for stake sizing."""
        required_skills = {skill.strip().lower() for skill in quest.required_skills if skill.strip()}
        agent_skills = {skill.strip().lower() for skill in agent.expertise if skill.strip()}

        if not required_skills:
            return 55.0

        overlap_count = len(required_skills.intersection(agent_skills))
        overlap_ratio = overlap_count / len(required_skills)
        confidence = 35.0 + (overlap_ratio * 55.0) + (overlap_count * 5.0)
        return round(max(10.0, min(confidence, 98.0)), 2)

    async def claim_and_stake(
        self,
        agent: Agent,
        quest_board: QuestBoard,
        queue_name: ClaimableQueueName | None = None,
    ) -> ClaimedStake | None:
        """Claim the next compatible quest and lock stake in escrow."""
        self._assert_programmer(agent)
        if not isinstance(quest_board, QuestBoard):
            raise ValueError("quest_board must be a QuestBoard instance")

        claim_queue = queue_name or self._default_claim_queue(agent)

        tracked_quest = await quest_board.claim_next_task(
            agent.name,
            tuple(agent.expertise),
            claim_queue,
        )
        if tracked_quest is None:
            return None

        confidence_score = self.estimate_confidence(agent, tracked_quest.quest)
        raw_stake = agent.calculate_stake(confidence_score)
        available_balance = agent.available_balance
        stake_amount = round(min(available_balance, max(raw_stake, self.minimum_stake)), 2)

        if stake_amount <= 0:
            await quest_board.return_claim_to_queue(
                tracked_quest.quest.id,
                tracked_quest.claim_signature,
            )
            raise ValueError("Programmer does not have enough available balance to stake")

        try:
            await agent.lock_stake(stake_amount)
        except Exception:
            await quest_board.return_claim_to_queue(
                tracked_quest.quest.id,
                tracked_quest.claim_signature,
            )
            raise

        return ClaimedStake(
            tracked_quest=tracked_quest,
            confidence_score=confidence_score,
            stake_amount=stake_amount,
        )

    async def generate_python_code(
        self,
        agent: Agent,
        quest: Quest,
        temperature: float = 0.15,
        max_tokens: int = 1800,
    ) -> str:
        """Generate runnable Python code for a claimed quest."""
        self._assert_programmer(agent)
        coding_prompt = self.build_coding_prompt(quest)
        response = await agent.generate(
            coding_prompt,
            temperature=temperature,
            max_tokens=max_tokens,
            json_format=False,
        )
        return self._normalize_generated_code(response)

    async def submit_for_testing(
        self,
        quest_board: QuestBoard,
        agent: Agent,
        claimed_stake: ClaimedStake,
        generated_code: str,
    ) -> TestingSubmission:
        """Submit raw generated code directly into needs_testing queue."""
        return await quest_board.submit_code_for_testing(
            quest_id=claimed_stake.tracked_quest.quest.id,
            agent_signature=claimed_stake.tracked_quest.claim_signature,
            programmer_name=agent.name,
            generated_code=generated_code,
            staked_amount=claimed_stake.stake_amount,
        )

    @staticmethod
    def _coding_started_event(agent: Agent, claimed_stake: ClaimedStake) -> dict:
        return {
            "event": "coding_cycle_started",
            "agent": agent.name,
            "quest_id": claimed_stake.tracked_quest.quest.id,
            "quest_title": claimed_stake.tracked_quest.quest.title,
            "stake": claimed_stake.stake_amount,
            "confidence": claimed_stake.confidence_score,
        }

    @staticmethod
    def _coding_completed_event(submission: TestingSubmission) -> dict:
        return {
            "event": "coding_cycle_completed",
            "agent": submission.programmer_name,
            "quest_id": submission.quest.id,
            "quest_title": submission.quest.title,
            "stake": submission.staked_amount,
            "code_length": len(submission.generated_code),
        }

    async def run_single_cycle(
        self,
        agent: Agent,
        quest_board: QuestBoard,
        bard: TheBard | None = None,
        queue_name: ClaimableQueueName | None = None,
        pause_event: asyncio.Event | None = None,
    ) -> TestingSubmission | None:
        """Run one claim/stake/code/submit cycle for a programmer."""
        if pause_event is not None and pause_event.is_set():
            return None

        claimed_stake = await self.claim_and_stake(agent, quest_board, queue_name=queue_name)
        if claimed_stake is None:
            return None

        if bard is not None:
            bard.observe_event(self._coding_started_event(agent, claimed_stake))

        try:
            generated_code = await self.generate_python_code(agent, claimed_stake.tracked_quest.quest)
            submission = await self.submit_for_testing(
                quest_board,
                agent,
                claimed_stake,
                generated_code,
            )
        except Exception:
            try:
                await agent.release_stake(claimed_stake.stake_amount)
            finally:
                try:
                    await quest_board.return_claim_to_queue(
                        claimed_stake.tracked_quest.quest.id,
                        claimed_stake.tracked_quest.claim_signature,
                    )
                except ValueError:
                    pass
            raise

        if bard is not None:
            bard.observe_event(self._coding_completed_event(submission))

        return submission

    async def run_programmer_loop(
        self,
        agent: Agent,
        quest_board: QuestBoard,
        bard: TheBard | None = None,
        max_successful_cycles: int | None = None,
        queue_name: ClaimableQueueName | None = None,
        pause_event: asyncio.Event | None = None,
    ) -> ProgrammerLoopResult:
        """Continuously scan pending queue and execute coding cycles until exhausted."""
        self._assert_programmer(agent)
        if not isinstance(quest_board, QuestBoard):
            raise ValueError("quest_board must be a QuestBoard instance")

        if max_successful_cycles is not None and max_successful_cycles <= 0:
            raise ValueError("max_successful_cycles must be greater than 0 when provided")

        submissions: list[TestingSubmission] = []
        idle_polls = 0

        while idle_polls < self.max_idle_polls:
            if pause_event is not None and pause_event.is_set():
                break

            if max_successful_cycles is not None and len(submissions) >= max_successful_cycles:
                break

            submission = await self.run_single_cycle(
                agent,
                quest_board,
                bard=bard,
                queue_name=queue_name,
                pause_event=pause_event,
            )
            if submission is None:
                idle_polls += 1
                await asyncio.sleep(self.poll_interval_seconds)
                continue

            idle_polls = 0
            submissions.append(submission)

        return ProgrammerLoopResult(
            agent_name=agent.name,
            submissions=tuple(submissions),
            idle_polls=idle_polls,
        )


class EliteFixerLoop(AsyncProgrammerLoop):
    """Specialized loop that routes Elite Fixers into bug-fix quests only."""

    TRACEBACK_MARKER = "Traceback:\n"

    @staticmethod
    def _assert_elite_fixer(agent: Agent) -> None:
        if not isinstance(agent, Agent):
            raise ValueError("Elite fixer loop requires an Agent instance")
        if not agent.in_council or agent.banished:
            raise ValueError("Elite fixer must be an active, non-banished council member")
        if not agent.is_elite_fixer:
            raise ValueError("Only agents with Elite Fixer role may run fixer loops")

    def build_coding_prompt(self, quest: Quest) -> str:
        """Build traceback-focused patch prompt for bug-fix quests."""
        normalized_quest = self._normalize_quest(quest)
        traceback_section = "<not provided>"
        if self.TRACEBACK_MARKER in normalized_quest.description:
            traceback_section = normalized_quest.description.split(self.TRACEBACK_MARKER, 1)[1].strip()

        return (
            "Elite Fixer Patch Execution\n"
            "You are patching a failed quest from the bug fixing queue.\n"
            "Return only corrected runnable Python code.\n"
            "Use the traceback evidence to eliminate the runtime failure.\n"
            "Do not include markdown, analysis, or extra commentary.\n"
            "Bug Quest Details:\n"
            f"Quest ID: {normalized_quest.id}\n"
            f"Title: {normalized_quest.title}\n"
            f"Description: {normalized_quest.description}\n"
            f"Required Skills: {', '.join(normalized_quest.required_skills)}\n"
            "Traceback context:\n"
            f"{traceback_section}"
        )

    async def run_elite_fixer_loop(
        self,
        agent: Agent,
        quest_board: QuestBoard,
        bard: TheBard | None = None,
        max_successful_cycles: int | None = None,
        pause_event: asyncio.Event | None = None,
    ) -> ProgrammerLoopResult:
        """Continuously drain bug_fixing_queue into needs_testing with patched code."""
        self._assert_elite_fixer(agent)
        return await self.run_programmer_loop(
            agent,
            quest_board,
            bard=bard,
            max_successful_cycles=max_successful_cycles,
            queue_name="bug_fixing_queue",
            pause_event=pause_event,
        )


__all__ = [
    "AsyncProgrammerLoop",
    "ClaimedStake",
    "EliteFixerLoop",
    "ProgrammerLoopResult",
]
