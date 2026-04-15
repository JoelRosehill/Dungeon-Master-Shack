"""Council utilities for election-time orchestration."""

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass, field

from entities.agent import Agent


ROSTER_HEADER = "Candidate Roster"
WALLET_TIE_BREAKER = "wallet_balance"
WALLET_NAME_TIE_BREAKER = "wallet_balance_then_name"
TESTER_SKILL_KEYWORDS = {
    "testing",
    "test",
    "qa",
    "quality assurance",
    "audit",
    "review",
    "bug fixing",
    "debugging",
}


def _normalize_expertise(expertise: Sequence[str]) -> list[str]:
    """Normalize and filter expertise entries for roster output."""
    cleaned_expertise: list[str] = []
    for skill in expertise:
        if not isinstance(skill, str):
            raise ValueError("Candidate expertise entries must be strings")
        normalized_skill = skill.strip()
        if normalized_skill:
            cleaned_expertise.append(normalized_skill)
    return cleaned_expertise


def _is_active_candidate(agent: Agent) -> bool:
    """Return True when an agent can participate in the council vote."""
    return bool(agent.in_council) and not bool(agent.banished)


def _active_council_members(agents: Sequence[Agent]) -> list[Agent]:
    """Filter a sequence down to active election participants."""
    if not isinstance(agents, Sequence):
        raise ValueError("Agents must be provided as a sequence")

    active_agents: list[Agent] = []
    for agent in agents:
        if not isinstance(agent, Agent):
            raise ValueError("Each council member must be an Agent instance")
        if _is_active_candidate(agent):
            active_agents.append(agent)

    return active_agents


def format_candidate_roster(agents: Sequence[Agent]) -> str:
    """Render active council members and expertise for election prompts."""
    if not isinstance(agents, Sequence):
        raise ValueError("Agents must be provided as a sequence")

    candidate_lines: list[str] = []
    seen_names: set[str] = set()

    for agent in agents:
        if not isinstance(agent, Agent):
            raise ValueError("Each roster entry must be an Agent instance")
        if not _is_active_candidate(agent):
            continue

        candidate_name = agent.name.strip()
        if not candidate_name:
            raise ValueError("Candidate name must be a non-empty string")
        if candidate_name in seen_names:
            raise ValueError("Candidate names must be unique for voting")
        seen_names.add(candidate_name)

        candidate_expertise = _normalize_expertise(tuple(agent.expertise))
        if not candidate_expertise:
            raise ValueError(
                f"Candidate '{candidate_name}' must include at least one expertise"
            )

        candidate_lines.append(
            f"{len(candidate_lines) + 1}. {candidate_name} | Expertise: "
            f"{', '.join(candidate_expertise)}"
        )

    roster_lines = [ROSTER_HEADER, "=" * len(ROSTER_HEADER)]
    if not candidate_lines:
        roster_lines.append("No active candidates.")
        return "\n".join(roster_lines)

    roster_lines.extend(candidate_lines)
    return "\n".join(roster_lines)


@dataclass
class BallotBox:
    """Vote counter with tie-breaking logic for council elections."""

    candidates: Sequence[Agent]
    vote_counts: dict[str, int] = field(init=False)
    ballots_by_voter: dict[str, str] = field(default_factory=dict, init=False)
    _candidate_by_name: dict[str, Agent] = field(default_factory=dict, init=False, repr=False)
    _candidate_lookup: dict[str, str] = field(default_factory=dict, init=False, repr=False)

    def __post_init__(self):
        if not isinstance(self.candidates, Sequence):
            raise ValueError("BallotBox candidates must be provided as a sequence")
        if not self.candidates:
            raise ValueError("BallotBox requires at least one candidate")

        candidate_by_name: dict[str, Agent] = {}
        candidate_lookup: dict[str, str] = {}
        for candidate in self.candidates:
            if not isinstance(candidate, Agent):
                raise ValueError("BallotBox candidates must be Agent instances")

            normalized_name = candidate.name.strip()
            if not normalized_name:
                raise ValueError("Candidate name must be a non-empty string")
            if normalized_name in candidate_by_name:
                raise ValueError("Candidate names must be unique")

            lookup_key = normalized_name.lower()
            if lookup_key in candidate_lookup:
                raise ValueError("Candidate names must be unique case-insensitively")

            candidate_by_name[normalized_name] = candidate
            candidate_lookup[lookup_key] = normalized_name

        self._candidate_by_name = candidate_by_name
        self._candidate_lookup = candidate_lookup
        self.vote_counts = {name: 0 for name in candidate_by_name}

    def submit_ballot(self, voter_name: str, candidate_name: str) -> str:
        """Record one vote and return the canonical candidate name."""
        normalized_voter_name = voter_name.strip()
        if not normalized_voter_name:
            raise ValueError("Voter name must be a non-empty string")
        if normalized_voter_name in self.ballots_by_voter:
            raise ValueError("Each voter may submit only one ballot")

        if not isinstance(candidate_name, str) or not candidate_name.strip():
            raise ValueError("Ballot candidate_name must be a non-empty string")

        normalized_candidate = candidate_name.strip().lower()
        canonical_candidate = self._candidate_lookup.get(normalized_candidate)
        if canonical_candidate is None:
            raise ValueError("Ballot candidate_name must target a valid roster candidate")

        self.ballots_by_voter[normalized_voter_name] = canonical_candidate
        self.vote_counts[canonical_candidate] += 1
        return canonical_candidate

    def candidate_for_name(self, candidate_name: str) -> Agent:
        """Return the candidate object for a canonical candidate name."""
        return self._candidate_by_name[candidate_name]

    def declare_winner(self) -> tuple[str, str | None]:
        """Return the winning candidate name and optional tie-breaker metadata."""
        if not self.ballots_by_voter:
            raise ValueError("Cannot declare a winner without at least one ballot")

        highest_vote_count = max(self.vote_counts.values())
        vote_leaders = [
            candidate_name
            for candidate_name, vote_count in self.vote_counts.items()
            if vote_count == highest_vote_count
        ]

        if len(vote_leaders) == 1:
            return vote_leaders[0], None

        richest_wallet = max(
            self._candidate_by_name[candidate_name].wallet_balance
            for candidate_name in vote_leaders
        )
        richest_candidates = [
            candidate_name
            for candidate_name in vote_leaders
            if self._candidate_by_name[candidate_name].wallet_balance == richest_wallet
        ]

        if len(richest_candidates) == 1:
            return richest_candidates[0], WALLET_TIE_BREAKER

        return sorted(richest_candidates)[0], WALLET_NAME_TIE_BREAKER


@dataclass(frozen=True)
class CouncilElectionResult:
    """Election outcome payload returned by the council orchestrator."""

    winner_name: str
    winner: Agent
    vote_counts: dict[str, int]
    ballots_by_voter: dict[str, str]
    candidate_roster: str
    tie_breaker: str | None


@dataclass(frozen=True)
class CouncilRoleAssignment:
    """Role assignment payload emitted after crowning the election winner."""

    dungeon_master: Agent
    primary_tester: Agent
    programmers: tuple[Agent, ...]


def _normalize_winner_name(winner_name: str) -> str:
    if not isinstance(winner_name, str) or not winner_name.strip():
        raise ValueError("Winner name must be a non-empty string")
    return winner_name.strip()


def _find_winning_agent(active_agents: Sequence[Agent], winner_name: str) -> Agent:
    normalized_winner_lookup = winner_name.lower()
    matching_agents = [
        agent
        for agent in active_agents
        if agent.name.strip().lower() == normalized_winner_lookup
    ]
    if not matching_agents:
        raise ValueError("Winner must be an active council member")
    if len(matching_agents) > 1:
        raise ValueError("Winner name is ambiguous across active council members")
    return matching_agents[0]


def _testing_affinity(agent: Agent) -> int:
    normalized_skills = {skill.strip().lower() for skill in agent.expertise if skill.strip()}
    return sum(1 for keyword in TESTER_SKILL_KEYWORDS if keyword in normalized_skills)


def _select_primary_tester(eligible_agents: Sequence[Agent]) -> Agent:
    if not eligible_agents:
        raise ValueError("At least one non-DM active agent is required to assign a Primary Tester")

    ordered_agents = sorted(
        eligible_agents,
        key=lambda agent: (
            -_testing_affinity(agent),
            -agent.wallet_balance,
            agent.name.strip(),
        ),
    )
    return ordered_agents[0]


def _retry_timeout_for_agent(agent: Agent, minimum_timeout: float = 90.0) -> float:
    llm = getattr(agent, "llm", None)
    timeout_value = getattr(llm, "request_timeout", 30.0)
    try:
        base_timeout = float(timeout_value)
    except (TypeError, ValueError):
        base_timeout = 30.0

    if base_timeout <= 0:
        base_timeout = 30.0

    return max(base_timeout * 2.0, minimum_timeout)


async def _retry_ballot_with_extended_timeout(
    voter: Agent,
    master_quest: str,
    candidate_roster: str,
) -> dict[str, str]:
    llm = getattr(voter, "llm", None)
    has_timeout_attr = llm is not None and hasattr(llm, "request_timeout")
    original_timeout = None

    if has_timeout_attr:
        original_timeout = llm.request_timeout
        llm.request_timeout = _retry_timeout_for_agent(voter)

    try:
        return await voter.cast_ballot(
            master_quest,
            candidate_roster,
            temperature=0.0,
            max_tokens=90,
        )
    finally:
        if has_timeout_attr:
            llm.request_timeout = original_timeout


def crown_council_roles(
    agents: Sequence[Agent],
    winner_name: str,
) -> CouncilRoleAssignment:
    """Crown the winner as DM, assign one Primary Tester, and set remaining active agents as programmers."""
    active_agents = _active_council_members(agents)
    if len(active_agents) < 2:
        raise ValueError("Role assignment requires at least two active council members")

    normalized_winner_name = _normalize_winner_name(winner_name)
    dungeon_master = _find_winning_agent(active_agents, normalized_winner_name)

    remaining_active_agents = [agent for agent in active_agents if agent is not dungeon_master]
    primary_tester = _select_primary_tester(remaining_active_agents)
    programmers = tuple(
        agent for agent in remaining_active_agents if agent is not primary_tester
    )

    for agent in active_agents:
        if agent is dungeon_master:
            agent.assign_role(Agent.ROLE_DUNGEON_MASTER)
        elif agent is primary_tester:
            agent.assign_role(Agent.ROLE_PRIMARY_TESTER)
        else:
            agent.assign_role(Agent.ROLE_PROGRAMMER)

    return CouncilRoleAssignment(
        dungeon_master=dungeon_master,
        primary_tester=primary_tester,
        programmers=programmers,
    )


async def run_council_election(
    master_quest: str,
    agents: Sequence[Agent],
) -> CouncilElectionResult:
    """Trigger concurrent ballots, tally votes, and declare the elected DM."""
    normalized_master_quest = master_quest.strip()
    if not normalized_master_quest:
        raise ValueError("Master quest must be a non-empty string")

    active_agents = _active_council_members(agents)
    if not active_agents:
        raise ValueError("Council election requires at least one active agent")

    candidate_roster = format_candidate_roster(active_agents)
    ballot_box = BallotBox(active_agents)

    ballot_results = await asyncio.gather(
        *[
            agent.cast_ballot(normalized_master_quest, candidate_roster)
            for agent in active_agents
        ],
        return_exceptions=True,
    )

    retry_voters: list[Agent] = []
    ballot_errors: list[str] = []
    for voter, ballot_result in zip(active_agents, ballot_results):
        if isinstance(ballot_result, Exception):
            retry_voters.append(voter)
            continue

        if not isinstance(ballot_result, dict):
            retry_voters.append(voter)
            continue

        candidate_name = ballot_result.get(Agent.BALLOT_RESPONSE_KEY)
        try:
            ballot_box.submit_ballot(voter.name, candidate_name)
        except ValueError:
            retry_voters.append(voter)

    for voter in retry_voters:
        try:
            retry_ballot = await _retry_ballot_with_extended_timeout(
                voter,
                normalized_master_quest,
                candidate_roster,
            )
            if not isinstance(retry_ballot, dict):
                raise ValueError("ballot response must be a JSON object")

            candidate_name = retry_ballot.get(Agent.BALLOT_RESPONSE_KEY)
            ballot_box.submit_ballot(voter.name, candidate_name)
        except Exception as exc:
            ballot_errors.append(f"{voter.name}: {exc}")

    if ballot_errors:
        error_block = "; ".join(ballot_errors)
        raise RuntimeError(f"Council election failed due to invalid ballots: {error_block}")

    winner_name, tie_breaker = ballot_box.declare_winner()
    return CouncilElectionResult(
        winner_name=winner_name,
        winner=ballot_box.candidate_for_name(winner_name),
        vote_counts=dict(ballot_box.vote_counts),
        ballots_by_voter=dict(ballot_box.ballots_by_voter),
        candidate_roster=candidate_roster,
        tie_breaker=tie_breaker,
    )


__all__ = [
    "BallotBox",
    "CouncilElectionResult",
    "CouncilRoleAssignment",
    "crown_council_roles",
    "format_candidate_roster",
    "run_council_election",
]
