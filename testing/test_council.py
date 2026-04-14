"""Test script to verify council candidate roster and election orchestration."""

import asyncio
import os
import sys
import time

# Add the project root to the path so we can import local packages
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from entities import Agent
from shack.council import crown_council_roles, format_candidate_roster, run_council_election


class ScriptedVotingAgent(Agent):
    """Agent test double that returns a deterministic ballot payload."""

    def __init__(
        self,
        name: str,
        expertise: list[str],
        scripted_ballot: dict[str, str],
        vote_delay: float = 0.0,
        wallet_balance: float = Agent.STARTING_WALLET_BALANCE,
    ):
        super().__init__(name=name, expertise=expertise, wallet_balance=wallet_balance)
        self.scripted_ballot = scripted_ballot
        self.vote_delay = vote_delay
        self.ballot_calls = 0
        self.last_master_quest: str | None = None
        self.last_candidate_roster: str | None = None

    async def cast_ballot(
        self,
        master_quest: str,
        candidate_roster: str,
        temperature: float = 0.2,
        max_tokens: int = 150,
    ) -> dict[str, str]:
        self.ballot_calls += 1
        self.last_master_quest = master_quest
        self.last_candidate_roster = candidate_roster
        if self.vote_delay > 0:
            await asyncio.sleep(self.vote_delay)
        return dict(self.scripted_ballot)


async def test_candidate_presentation():
    """Verify the candidate roster utility for election prompts."""
    print("Testing council candidate presentation...")

    created_agents: list[Agent] = []

    try:
        aria = Agent(name="Aria", expertise=["python", "testing"])
        borin = Agent(name="Borin", expertise=["frontend", "css"])
        nyx = Agent(name="Nyx", expertise=["devops"])
        lyra = Agent(name="Lyra", expertise=["security", "review"])
        created_agents.extend([aria, borin, nyx, lyra])

        nyx.in_council = False
        lyra.banished = True

        roster = format_candidate_roster(created_agents)
        assert roster == (
            "Candidate Roster\n"
            "================\n"
            "1. Aria | Expertise: python, testing\n"
            "2. Borin | Expertise: frontend, css"
        )
        print("✓ Candidate roster lists active council members with clean expertise lines")

        empty_roster = format_candidate_roster([nyx, lyra])
        assert empty_roster == (
            "Candidate Roster\n"
            "================\n"
            "No active candidates."
        )
        print("✓ Candidate roster reports when no active candidates remain")

        aria.expertise = [" python ", " ", "asyncio"]
        normalized_roster = format_candidate_roster([aria])
        assert "Expertise: python, asyncio" in normalized_roster
        print("✓ Candidate expertise is normalized for prompt readability")

        aria.expertise = [" ", "  "]
        try:
            format_candidate_roster([aria])
            print("✗ Blank expertise should have failed validation")
        except ValueError:
            print("✓ Blank expertise correctly rejected")

        duplicate_one = Agent(name="Mira", expertise=["testing"])
        duplicate_two = Agent(name="Mira", expertise=["python"])
        created_agents.extend([duplicate_one, duplicate_two])
        try:
            format_candidate_roster([duplicate_one, duplicate_two])
            print("✗ Duplicate candidate names should have failed validation")
        except ValueError:
            print("✓ Duplicate candidate names correctly rejected")
    finally:
        await asyncio.gather(*[agent.close() for agent in created_agents])


async def test_simultaneous_tallying_and_wallet_tie_breaker():
    """Verify gather-based concurrent voting and wallet tie-breaking."""
    print("\nTesting simultaneous tallying and wallet tie-breaker...")

    created_agents: list[Agent] = []

    try:
        aria = ScriptedVotingAgent(
            name="Aria",
            expertise=["python", "backend"],
            scripted_ballot={"candidate_name": "Aria"},
            vote_delay=0.06,
            wallet_balance=5.0,
        )
        borin = ScriptedVotingAgent(
            name="Borin",
            expertise=["architecture", "review"],
            scripted_ballot={"candidate_name": "Borin"},
            vote_delay=0.06,
            wallet_balance=8.0,
        )
        tessa = ScriptedVotingAgent(
            name="Tessa",
            expertise=["testing"],
            scripted_ballot={"candidate_name": "Aria"},
            vote_delay=0.06,
            wallet_balance=4.0,
        )
        mira = ScriptedVotingAgent(
            name="Mira",
            expertise=["frontend"],
            scripted_ballot={"candidate_name": "Borin"},
            vote_delay=0.06,
            wallet_balance=4.0,
        )
        nyx = ScriptedVotingAgent(
            name="Nyx",
            expertise=["devops"],
            scripted_ballot={"candidate_name": "Aria"},
            vote_delay=0.06,
            wallet_balance=7.0,
        )
        nyx.in_council = False
        created_agents.extend([aria, borin, tessa, mira, nyx])

        start_time = time.perf_counter()
        election_result = await run_council_election(
            "Build a resilient async API platform with strong architecture and testing.",
            created_agents,
        )
        elapsed_time = time.perf_counter() - start_time

        assert elapsed_time < 0.18
        assert election_result.winner_name == "Borin"
        assert election_result.winner is borin
        assert election_result.vote_counts["Aria"] == 2
        assert election_result.vote_counts["Borin"] == 2
        assert election_result.vote_counts["Tessa"] == 0
        assert election_result.vote_counts["Mira"] == 0
        assert election_result.tie_breaker == "wallet_balance"
        assert set(election_result.ballots_by_voter.keys()) == {"Aria", "Borin", "Tessa", "Mira"}
        assert set(election_result.ballots_by_voter.values()) == {"Aria", "Borin"}
        assert "Candidate Roster" in election_result.candidate_roster
        assert "Nyx" not in election_result.candidate_roster
        assert aria.ballot_calls == 1
        assert borin.ballot_calls == 1
        assert tessa.ballot_calls == 1
        assert mira.ballot_calls == 1
        assert nyx.ballot_calls == 0
        assert aria.last_master_quest is not None
        assert "resilient async API platform" in aria.last_master_quest
        assert aria.last_candidate_roster is not None
        assert "1. Aria | Expertise:" in aria.last_candidate_roster
        print("✓ Council orchestrator triggers all active votes concurrently with asyncio.gather")
        print("✓ Ballot box counts ballots and resolves vote ties using candidate wallet balances")
    finally:
        await asyncio.gather(*[agent.close() for agent in created_agents])


async def test_secondary_tie_breaker_is_deterministic():
    """Verify fallback ordering when vote and wallet tie-breakers are tied."""
    print("\nTesting deterministic secondary tie-breaker...")

    created_agents: list[Agent] = []

    try:
        aria = ScriptedVotingAgent(
            name="Aria",
            expertise=["python"],
            scripted_ballot={"candidate_name": "Aria"},
            wallet_balance=5.0,
        )
        borin = ScriptedVotingAgent(
            name="Borin",
            expertise=["python"],
            scripted_ballot={"candidate_name": "Borin"},
            wallet_balance=5.0,
        )
        created_agents.extend([aria, borin])

        election_result = await run_council_election(
            "Build a command-line utility.",
            created_agents,
        )

        assert election_result.vote_counts["Aria"] == 1
        assert election_result.vote_counts["Borin"] == 1
        assert election_result.tie_breaker == "wallet_balance_then_name"
        assert election_result.winner_name == "Aria"
        assert election_result.winner is aria
        print("✓ Name ordering provides a stable winner when vote and wallet balances remain tied")
    finally:
        await asyncio.gather(*[agent.close() for agent in created_agents])


async def test_invalid_ballots_fail_the_election():
    """Verify election failure when any voter submits an invalid ballot."""
    print("\nTesting invalid ballot rejection...")

    created_agents: list[Agent] = []

    try:
        aria = ScriptedVotingAgent(
            name="Aria",
            expertise=["python"],
            scripted_ballot={"candidate_name": "Aria"},
        )
        borin = ScriptedVotingAgent(
            name="Borin",
            expertise=["review"],
            scripted_ballot={"candidate_name": "Ghost"},
        )
        created_agents.extend([aria, borin])

        try:
            await run_council_election(
                "Unknown candidate quest",
                created_agents,
            )
            print("✗ Invalid ballot should have failed election validation")
        except RuntimeError as exc:
            assert "invalid ballots" in str(exc)
            assert "Borin" in str(exc)
            print("✓ Election raises an error when any ballot targets a non-roster candidate")
    finally:
        await asyncio.gather(*[agent.close() for agent in created_agents])


async def test_role_swapping_and_prompt_identity_updates():
    """Verify crowning, tester selection, and role-specific prompt identity updates."""
    print("\nTesting role swapping and state management...")

    created_agents: list[Agent] = []

    try:
        dm_candidate = ScriptedVotingAgent(
            name="Aria",
            expertise=["python", "architecture"],
            scripted_ballot={"candidate_name": "Aria"},
            wallet_balance=9.0,
        )
        tester_candidate = ScriptedVotingAgent(
            name="Tessa",
            expertise=["testing", "qa", "review"],
            scripted_ballot={"candidate_name": "Aria"},
            wallet_balance=4.0,
        )
        programmer_candidate = ScriptedVotingAgent(
            name="Mira",
            expertise=["frontend", "css"],
            scripted_ballot={"candidate_name": "Aria"},
            wallet_balance=7.0,
        )
        inactive_candidate = ScriptedVotingAgent(
            name="Nyx",
            expertise=["devops"],
            scripted_ballot={"candidate_name": "Aria"},
            wallet_balance=10.0,
        )
        inactive_candidate.in_council = False

        created_agents.extend(
            [dm_candidate, tester_candidate, programmer_candidate, inactive_candidate]
        )

        election_result = await run_council_election(
            "Design and orchestrate a large-scale API overhaul.",
            created_agents,
        )
        assert election_result.winner_name == "Aria"

        assignment = crown_council_roles(created_agents, election_result.winner_name)

        assert assignment.dungeon_master is dm_candidate
        assert assignment.primary_tester is tester_candidate
        assert assignment.programmers == (programmer_candidate,)

        assert dm_candidate.is_dm is True
        assert dm_candidate.is_primary_tester is False
        assert dm_candidate.is_programmer is False
        assert dm_candidate.role == Agent.ROLE_DUNGEON_MASTER

        assert tester_candidate.is_dm is False
        assert tester_candidate.is_primary_tester is True
        assert tester_candidate.is_programmer is False
        assert tester_candidate.role == Agent.ROLE_PRIMARY_TESTER

        assert programmer_candidate.is_dm is False
        assert programmer_candidate.is_primary_tester is False
        assert programmer_candidate.is_programmer is True
        assert programmer_candidate.role == Agent.ROLE_PROGRAMMER

        assert inactive_candidate.role == Agent.ROLE_ADVENTURER
        assert inactive_candidate.is_dm is False
        assert inactive_candidate.is_primary_tester is False
        assert inactive_candidate.is_programmer is False

        dm_prompt = dm_candidate.build_internal_prompt("Plan the roadmap")
        tester_prompt = tester_candidate.build_internal_prompt("Audit quest output")
        programmer_prompt = programmer_candidate.build_internal_prompt("Implement endpoint")

        assert "Current Shack role: Dungeon Master" in dm_prompt
        assert "Break master quests into atomic tasks" in dm_prompt
        assert "Current Shack role: Primary Tester" in tester_prompt
        assert "enforce pass/fail quality gates" in tester_prompt
        assert "Current Shack role: Programmer" in programmer_prompt
        assert "write clean implementation code" in programmer_prompt
        print("✓ Crowning assigns DM, Primary Tester, and Programmer states deterministically")
        print("✓ Role-aware prompt identity updates match each assigned responsibility")

        solo_dm = ScriptedVotingAgent(
            name="Solo",
            expertise=["python"],
            scripted_ballot={"candidate_name": "Solo"},
        )
        created_agents.append(solo_dm)
        try:
            crown_council_roles([solo_dm], "Solo")
            print("✗ Single-agent council should have failed role assignment")
        except ValueError:
            print("✓ Role assignment correctly rejects councils without a Primary Tester candidate")
    finally:
        await asyncio.gather(*[agent.close() for agent in created_agents])


async def run_all_tests():
    await test_candidate_presentation()
    await test_simultaneous_tallying_and_wallet_tie_breaker()
    await test_secondary_tie_breaker_is_deterministic()
    await test_invalid_ballots_fail_the_election()
    await test_role_swapping_and_prompt_identity_updates()


def main():
    asyncio.run(run_all_tests())


if __name__ == "__main__":
    main()
