"""Testing-major re-orchestration utilities for role-shift phase transitions."""

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass

from entities.agent import Agent
from entities.the_bard import TheBard
from shack.council import BallotBox
from shack.quest_board import QuestBoard


@dataclass(frozen=True)
class TestingMajorWorkload:
    """Snapshot of queue pressure used in the second council election."""

    pending_quests: int
    needs_testing: int
    bug_fixing: int
    verified: int


@dataclass(frozen=True)
class DepletionWatchdogResult:
    """Outcome payload from the pending-queue depletion watchdog."""

    triggered: bool
    pending_count: int
    needs_testing_count: int
    bug_fixing_count: int
    checks: int


@dataclass(frozen=True)
class TestingMajorElectionResult:
    """Second-election vote outcome for swarm-testers and elite fixers."""

    workload: TestingMajorWorkload
    candidate_roster: str
    ballots: dict[str, dict[str, str]]
    swarm_lead: Agent
    testers: tuple[Agent, ...]
    fixers: tuple[Agent, ...]
    lead_votes: dict[str, int]
    fixer_votes: dict[str, int]
    lead_tie_breaker: str | None
    fixer_tie_breaker: str | None


@dataclass(frozen=True)
class TestingMajorRoleShiftResult:
    """Role-swapped council state after the testing-major transition."""

    swarm_lead: Agent
    swarm_testers: tuple[Agent, ...]
    elite_fixers: tuple[Agent, ...]
    pause_cleared: bool


class TestingMajorOrchestrator:
    """Drives queue-depletion pause, second election, and role hot-swapping."""

    TESTER_AFFINITY_KEYWORDS = {
        "testing",
        "test",
        "qa",
        "audit",
        "review",
        "verification",
        "quality assurance",
    }
    FIXER_AFFINITY_KEYWORDS = {
        "debugging",
        "bug fixing",
        "fix",
        "patching",
        "traceback",
        "reconstruction",
        "repair",
    }

    def __init__(
        self,
        poll_interval_seconds: float = 0.02,
        min_fixers: int = 1,
    ):
        if poll_interval_seconds <= 0:
            raise ValueError("poll_interval_seconds must be greater than 0")
        if min_fixers <= 0:
            raise ValueError("min_fixers must be greater than 0")
        self.poll_interval_seconds = poll_interval_seconds
        self.min_fixers = min_fixers

    @staticmethod
    def _assert_dm(dm_agent: Agent) -> None:
        if not isinstance(dm_agent, Agent):
            raise ValueError("Dungeon Master must be an Agent instance")
        if not dm_agent.is_dm:
            raise ValueError("Testing major orchestration requires a crowned Dungeon Master")
        if not dm_agent.in_council or dm_agent.banished:
            raise ValueError("Dungeon Master must be active and non-banished")

    @staticmethod
    def _active_agents(agents: Sequence[Agent]) -> list[Agent]:
        if not isinstance(agents, Sequence):
            raise ValueError("Agents must be provided as a sequence")

        active_agents: list[Agent] = []
        seen_names: set[str] = set()
        for agent in agents:
            if not isinstance(agent, Agent):
                raise ValueError("Each council member must be an Agent instance")
            if not agent.in_council or agent.banished:
                continue

            normalized_name = agent.name.strip()
            lookup_key = normalized_name.lower()
            if lookup_key in seen_names:
                raise ValueError("Active council member names must be unique")
            seen_names.add(lookup_key)
            active_agents.append(agent)

        if not active_agents:
            raise ValueError("At least one active council member is required")
        return active_agents

    def _reorg_candidates(self, agents: Sequence[Agent], dm_agent: Agent) -> list[Agent]:
        active_agents = self._active_agents(agents)
        candidates = [agent for agent in active_agents if agent is not dm_agent]
        if len(candidates) < 2:
            raise ValueError("Testing major election requires at least two non-DM active candidates")
        return candidates

    @staticmethod
    def _summarize_workload(quest_board: QuestBoard) -> TestingMajorWorkload:
        if not isinstance(quest_board, QuestBoard):
            raise ValueError("quest_board must be a QuestBoard instance")
        return TestingMajorWorkload(
            pending_quests=len(quest_board.pending_quests),
            needs_testing=len(quest_board.needs_testing),
            bug_fixing=len(quest_board.bug_fixing_queue),
            verified=len(quest_board.verified_quests),
        )

    @staticmethod
    def _format_workload(workload: TestingMajorWorkload) -> str:
        return (
            "Testing Major Workload\n"
            "=====================\n"
            f"Pending quests: {workload.pending_quests}\n"
            f"Needs testing: {workload.needs_testing}\n"
            f"Bug fixing queue: {workload.bug_fixing}\n"
            f"Verified quests: {workload.verified}"
        )

    @staticmethod
    def _format_roster(candidates: Sequence[Agent]) -> str:
        lines = ["Testing Major Candidate Roster", "============================="]
        for index, agent in enumerate(candidates, start=1):
            expertise = ", ".join(skill.strip() for skill in agent.expertise if skill.strip())
            lines.append(
                f"{index}. {agent.name} | Current Role: {agent.role_label()} | Expertise: {expertise}"
            )
        return "\n".join(lines)

    @staticmethod
    def _candidate_lookup(candidates: Sequence[Agent]) -> dict[str, str]:
        lookup: dict[str, str] = {}
        for candidate in candidates:
            canonical_name = candidate.name.strip()
            lookup_key = canonical_name.lower()
            if lookup_key in lookup:
                raise ValueError("Candidate names must be unique case-insensitively")
            lookup[lookup_key] = canonical_name
        return lookup

    @staticmethod
    def _tester_affinity(agent: Agent) -> int:
        skills = {skill.strip().lower() for skill in agent.expertise if skill.strip()}
        return sum(1 for keyword in TestingMajorOrchestrator.TESTER_AFFINITY_KEYWORDS if keyword in skills)

    @staticmethod
    def _fixer_affinity(agent: Agent) -> int:
        skills = {skill.strip().lower() for skill in agent.expertise if skill.strip()}
        return sum(1 for keyword in TestingMajorOrchestrator.FIXER_AFFINITY_KEYWORDS if keyword in skills)

    def build_second_council_prompt(
        self,
        master_quest: str,
        workload: TestingMajorWorkload,
        candidate_roster: str,
    ) -> str:
        """Build the testing-major vote prompt for swarm/fixer role picks."""
        if not isinstance(master_quest, str) or not master_quest.strip():
            raise ValueError("Master quest must be a non-empty string")

        return (
            "Testing Major Re-Election Task\n"
            "The drafting phase is complete and pending_quests is depleted.\n"
            "Vote for one swarm testing lead and one elite fixer candidate based on workload pressure.\n"
            "Return valid JSON only with this exact schema:\n"
            '{"swarm_lead": "<candidate name>", "elite_fixer": "<candidate name>"}\n'
            "Rules:\n"
            "- Choose names exactly as listed in the roster.\n"
            "- Prefer audit/testing expertise for swarm_lead.\n"
            "- Prefer debugging/reconstruction expertise for elite_fixer.\n"
            "- Do not include markdown or extra keys.\n\n"
            "Master Quest:\n"
            f"{master_quest.strip()}\n\n"
            f"{self._format_workload(workload)}\n\n"
            f"{candidate_roster}"
        )

    @staticmethod
    def _validate_ballot(
        ballot_payload: dict,
        candidate_lookup: dict[str, str],
    ) -> dict[str, str]:
        if ballot_payload.get("success") is False:
            message = ballot_payload.get("message", "Unknown re-election generation failure")
            raise RuntimeError(f"Testing major ballot generation failed: {message}")

        if set(ballot_payload.keys()) != {"swarm_lead", "elite_fixer"}:
            raise ValueError("Testing major ballot must include only swarm_lead and elite_fixer")

        normalized_ballot: dict[str, str] = {}
        for field in ("swarm_lead", "elite_fixer"):
            choice = ballot_payload.get(field)
            if not isinstance(choice, str) or not choice.strip():
                raise ValueError(f"Ballot field '{field}' must be a non-empty string")

            canonical_name = candidate_lookup.get(choice.strip().lower())
            if canonical_name is None:
                raise ValueError(f"Ballot field '{field}' must match a roster candidate")
            normalized_ballot[field] = canonical_name

        return normalized_ballot

    async def _cast_second_ballot(
        self,
        voter: Agent,
        prompt: str,
        candidate_lookup: dict[str, str],
    ) -> dict[str, str]:
        response = await voter.generate(
            prompt,
            temperature=0.2,
            max_tokens=220,
            json_format=True,
        )
        if not isinstance(response, dict):
            raise ValueError("Testing major ballot response must be a JSON object")
        return self._validate_ballot(response, candidate_lookup)

    @staticmethod
    def _retry_timeout_for_voter(voter: Agent, minimum_timeout: float = 90.0) -> float:
        llm = getattr(voter, "llm", None)
        timeout_value = getattr(llm, "request_timeout", 30.0)
        try:
            base_timeout = float(timeout_value)
        except (TypeError, ValueError):
            base_timeout = 30.0

        if base_timeout <= 0:
            base_timeout = 30.0

        return max(base_timeout * 2.0, minimum_timeout)

    async def _retry_second_ballot(
        self,
        voter: Agent,
        prompt: str,
        candidate_lookup: dict[str, str],
    ) -> dict[str, str]:
        llm = getattr(voter, "llm", None)
        has_timeout_attr = llm is not None and hasattr(llm, "request_timeout")
        original_timeout = None

        if has_timeout_attr:
            original_timeout = llm.request_timeout
            llm.request_timeout = self._retry_timeout_for_voter(voter)

        try:
            response = await voter.generate(
                prompt,
                temperature=0.0,
                max_tokens=160,
                json_format=True,
            )
            if not isinstance(response, dict):
                raise ValueError("Testing major ballot response must be a JSON object")
            return self._validate_ballot(response, candidate_lookup)
        finally:
            if has_timeout_attr:
                llm.request_timeout = original_timeout

    def _calculate_fixer_count(
        self,
        workload: TestingMajorWorkload,
        candidate_count: int,
    ) -> int:
        if candidate_count < 2:
            raise ValueError("Fixer count calculation requires at least two candidates")

        total_backlog = workload.needs_testing + workload.bug_fixing
        if total_backlog <= 0:
            raw_count = self.min_fixers
        else:
            bug_pressure = workload.bug_fixing / total_backlog
            raw_count = round(candidate_count * bug_pressure)

        fixer_count = max(self.min_fixers, raw_count)
        fixer_count = min(candidate_count - 1, fixer_count)
        return fixer_count

    def _select_fixers(
        self,
        candidates: Sequence[Agent],
        swarm_lead_name: str,
        fixer_votes: dict[str, int],
        fixer_count: int,
    ) -> tuple[Agent, ...]:
        fixer_candidates = [agent for agent in candidates if agent.name != swarm_lead_name]
        ranked_fixers = sorted(
            fixer_candidates,
            key=lambda agent: (
                -fixer_votes.get(agent.name, 0),
                -self._fixer_affinity(agent),
                -agent.wallet_balance,
                agent.name,
            ),
        )
        return tuple(ranked_fixers[:fixer_count])

    async def watch_pending_depletion(
        self,
        dm_agent: Agent,
        quest_board: QuestBoard,
        pause_event: asyncio.Event,
        bard: TheBard | None = None,
        stop_event: asyncio.Event | None = None,
        max_checks: int | None = None,
    ) -> DepletionWatchdogResult:
        """Monitor pending_quests and trigger a system pause when it reaches zero."""
        self._assert_dm(dm_agent)
        if not isinstance(quest_board, QuestBoard):
            raise ValueError("quest_board must be a QuestBoard instance")

        checks = 0
        while True:
            if stop_event is not None and stop_event.is_set():
                break

            workload = self._summarize_workload(quest_board)
            checks += 1
            if workload.pending_quests == 0:
                pause_event.set()
                if bard is not None:
                    bard.observe_event(
                        {
                            "event": "system_pause_triggered",
                            "dungeon_master": dm_agent.name,
                            "pending_quests": workload.pending_quests,
                            "needs_testing": workload.needs_testing,
                            "bug_fixing_queue": workload.bug_fixing,
                        }
                    )
                return DepletionWatchdogResult(
                    triggered=True,
                    pending_count=workload.pending_quests,
                    needs_testing_count=workload.needs_testing,
                    bug_fixing_count=workload.bug_fixing,
                    checks=checks,
                )

            if max_checks is not None and checks >= max_checks:
                break

            await asyncio.sleep(self.poll_interval_seconds)

        final_workload = self._summarize_workload(quest_board)
        return DepletionWatchdogResult(
            triggered=False,
            pending_count=final_workload.pending_quests,
            needs_testing_count=final_workload.needs_testing,
            bug_fixing_count=final_workload.bug_fixing,
            checks=checks,
        )

    async def conduct_second_council_election(
        self,
        dm_agent: Agent,
        master_quest: str,
        agents: Sequence[Agent],
        quest_board: QuestBoard,
    ) -> TestingMajorElectionResult:
        """Run the testing-major vote to select swarm-testers and elite fixers."""
        self._assert_dm(dm_agent)
        if not isinstance(quest_board, QuestBoard):
            raise ValueError("quest_board must be a QuestBoard instance")

        active_agents = self._active_agents(agents)
        candidates = self._reorg_candidates(agents, dm_agent)
        workload = self._summarize_workload(quest_board)
        candidate_roster = self._format_roster(candidates)
        candidate_lookup = self._candidate_lookup(candidates)

        prompt = self.build_second_council_prompt(master_quest, workload, candidate_roster)
        ballot_results = await asyncio.gather(
            *[
                self._cast_second_ballot(voter, prompt, candidate_lookup)
                for voter in active_agents
            ],
            return_exceptions=True,
        )

        retry_voters: list[Agent] = []
        ballot_errors: list[str] = []
        normalized_ballots: dict[str, dict[str, str]] = {}
        lead_box = BallotBox(candidates)
        fixer_box = BallotBox(candidates)

        for voter, ballot_result in zip(active_agents, ballot_results):
            if isinstance(ballot_result, Exception):
                retry_voters.append(voter)
                continue

            if not isinstance(ballot_result, dict):
                retry_voters.append(voter)
                continue

            try:
                lead_box.submit_ballot(voter.name, ballot_result["swarm_lead"])
                fixer_box.submit_ballot(voter.name, ballot_result["elite_fixer"])
                normalized_ballots[voter.name] = ballot_result
            except (KeyError, ValueError):
                retry_voters.append(voter)

        for voter in retry_voters:
            try:
                retry_ballot = await self._retry_second_ballot(voter, prompt, candidate_lookup)
                lead_box.submit_ballot(voter.name, retry_ballot["swarm_lead"])
                fixer_box.submit_ballot(voter.name, retry_ballot["elite_fixer"])
                normalized_ballots[voter.name] = retry_ballot
            except Exception as exc:
                ballot_errors.append(f"{voter.name}: {exc}")

        if ballot_errors:
            error_block = "; ".join(ballot_errors)
            raise RuntimeError(f"Testing major election failed due to invalid ballots: {error_block}")

        swarm_lead_name, lead_tie_breaker = lead_box.declare_winner()
        _, fixer_tie_breaker = fixer_box.declare_winner()

        fixer_count = self._calculate_fixer_count(workload, len(candidates))
        fixers = self._select_fixers(
            candidates,
            swarm_lead_name,
            fixer_box.vote_counts,
            fixer_count,
        )
        fixer_names = {fixer.name for fixer in fixers}
        testers = tuple(candidate for candidate in candidates if candidate.name not in fixer_names)

        if not testers:
            raise ValueError("Testing major election must retain at least one tester")

        swarm_lead = lead_box.candidate_for_name(swarm_lead_name)
        if swarm_lead not in testers:
            raise ValueError("Swarm lead must remain in the tester group")

        return TestingMajorElectionResult(
            workload=workload,
            candidate_roster=candidate_roster,
            ballots=normalized_ballots,
            swarm_lead=swarm_lead,
            testers=testers,
            fixers=fixers,
            lead_votes=dict(lead_box.vote_counts),
            fixer_votes=dict(fixer_box.vote_counts),
            lead_tie_breaker=lead_tie_breaker,
            fixer_tie_breaker=fixer_tie_breaker,
        )

    def apply_testing_major_role_shift(
        self,
        dm_agent: Agent,
        election_result: TestingMajorElectionResult,
        pause_event: asyncio.Event,
        bard: TheBard | None = None,
    ) -> TestingMajorRoleShiftResult:
        """Hot-swap coder prompts into audit-swarm and elite-fixer identities."""
        self._assert_dm(dm_agent)
        if not isinstance(election_result, TestingMajorElectionResult):
            raise ValueError("election_result must be a TestingMajorElectionResult instance")

        dm_agent.assign_role(Agent.ROLE_DUNGEON_MASTER)
        election_result.swarm_lead.assign_role(Agent.ROLE_PRIMARY_TESTER)

        swarm_testers: list[Agent] = []
        for tester in election_result.testers:
            if tester is election_result.swarm_lead:
                swarm_testers.append(tester)
                continue
            tester.assign_role(Agent.ROLE_AUDIT_SWARM_TESTER)
            swarm_testers.append(tester)

        elite_fixers: list[Agent] = []
        for fixer in election_result.fixers:
            fixer.assign_role(Agent.ROLE_ELITE_FIXER)
            elite_fixers.append(fixer)

        if pause_event.is_set():
            pause_event.clear()

        if bard is not None:
            bard.observe_event(
                {
                    "event": "testing_major_role_shift",
                    "dungeon_master": dm_agent.name,
                    "swarm_lead": election_result.swarm_lead.name,
                    "swarm_testers": [agent.name for agent in swarm_testers],
                    "elite_fixers": [agent.name for agent in elite_fixers],
                }
            )

        return TestingMajorRoleShiftResult(
            swarm_lead=election_result.swarm_lead,
            swarm_testers=tuple(swarm_testers),
            elite_fixers=tuple(elite_fixers),
            pause_cleared=not pause_event.is_set(),
        )

    async def run_testing_major_transition(
        self,
        dm_agent: Agent,
        master_quest: str,
        agents: Sequence[Agent],
        quest_board: QuestBoard,
        pause_event: asyncio.Event,
        bard: TheBard | None = None,
    ) -> tuple[TestingMajorElectionResult, TestingMajorRoleShiftResult]:
        """Run re-election and prompt hot-swapping after depletion pause."""
        election_result = await self.conduct_second_council_election(
            dm_agent,
            master_quest,
            agents,
            quest_board,
        )
        role_shift_result = self.apply_testing_major_role_shift(
            dm_agent,
            election_result,
            pause_event,
            bard=bard,
        )
        return election_result, role_shift_result


__all__ = [
    "DepletionWatchdogResult",
    "TestingMajorElectionResult",
    "TestingMajorOrchestrator",
    "TestingMajorRoleShiftResult",
    "TestingMajorWorkload",
]
