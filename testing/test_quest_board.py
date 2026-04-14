"""Test script to verify QuestBoard initialization and locking."""
import asyncio
import os
import sys
from datetime import datetime, timedelta

# Add the project root to the path so we can import local packages
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from entities.models import Quest
from entities import Agent
from shack.quest_board import QuestBoard


def _build_quest(quest_id: str) -> Quest:
    return Quest(
        id=quest_id,
        title="Implement the quest board",
        description="Create the central board queue structure.",
        reward=100.0,
        required_skills=["python", "asyncio"],
        difficulty=2,
        max_participants=1,
        created_by="dm_001",
        expires_at=datetime.utcnow() + timedelta(days=1),
    )


def test_quest_board():
    """Verify the QuestBoard central data structure."""
    print("Testing QuestBoard initialization...")

    board = QuestBoard()

    assert board.pending_quests == []
    assert board.needs_testing == []
    assert board.bug_fixing_queue == []
    assert board.verified_quests == []
    print("✓ QuestBoard initializes all four queues as empty lists")

    pending_quest = _build_quest("quest_board_001")
    testing_quest = _build_quest("quest_board_002")
    bugfix_quest = _build_quest("quest_board_003")
    verified_quest = _build_quest("quest_board_004")

    board.pending_quests.append(pending_quest)
    board.needs_testing.append(testing_quest)
    board.bug_fixing_queue.append(bugfix_quest)
    board.verified_quests.append(verified_quest)

    assert board.pending_quests[0].id == "quest_board_001"
    assert board.needs_testing[0].id == "quest_board_002"
    assert board.bug_fixing_queue[0].id == "quest_board_003"
    assert board.verified_quests[0].id == "quest_board_004"
    print("✓ QuestBoard queues accept Milestone 1 Quest objects")

    another_board = QuestBoard()
    assert another_board.pending_quests == []
    assert another_board.needs_testing == []
    assert another_board.bug_fixing_queue == []
    assert another_board.verified_quests == []
    print("✓ Each QuestBoard instance owns independent queue lists")


async def test_quest_board_locking():
    """Verify the QuestBoard async locking wrapper and queue operations."""
    print("\nTesting QuestBoard locking...")

    board = QuestBoard()
    quest = _build_quest("quest_board_lock_001")

    async with board.locked() as locked_board:
        assert locked_board is board
        assert board.lock.locked() is True
    assert board.lock.locked() is False
    print("✓ QuestBoard exposes an async locking context manager")

    await board.push_quest("pending_quests", quest)
    pulled_quest = await board.pull_quest("pending_quests")
    assert pulled_quest is not None
    assert pulled_quest.id == "quest_board_lock_001"
    assert await board.pull_quest("pending_quests") is None
    print("✓ Locked push/pull helpers move quests safely through queues")

    blocking_board = QuestBoard()
    gate_quest = _build_quest("quest_board_lock_002")
    push_started = asyncio.Event()
    push_finished = asyncio.Event()

    async def hold_board_lock():
        async with blocking_board.locked():
            await asyncio.sleep(0.05)

    async def push_while_locked():
        push_started.set()
        await blocking_board.push_quest("pending_quests", gate_quest)
        push_finished.set()

    holder = asyncio.create_task(hold_board_lock())
    await asyncio.sleep(0.01)
    pusher = asyncio.create_task(push_while_locked())
    await push_started.wait()
    await asyncio.sleep(0.01)
    assert push_finished.is_set() is False

    await asyncio.gather(holder, pusher)
    assert push_finished.is_set() is True
    assert len(blocking_board.pending_quests) == 1
    assert blocking_board.pending_quests[0].id == "quest_board_lock_002"
    print("✓ Board lock blocks competing push/pull attempts until the board is released")


async def test_quest_board_claim_and_submit():
    """Verify atomic claiming, tracking, and transactional result submission."""
    print("\nTesting QuestBoard claim and submit flow...")

    board = QuestBoard()
    python_quest = _build_quest("quest_board_claim_001")
    css_quest = _build_quest("quest_board_claim_002")
    css_quest.required_skills = ["css"]
    bugfix_quest = _build_quest("quest_board_claim_003")
    bugfix_quest.required_skills = ["python", "testing"]

    board.pending_quests.extend([css_quest, python_quest])
    board.bug_fixing_queue.append(bugfix_quest)

    agent = Agent(name="Aria", expertise=["python", "testing", "asyncio"])
    try:
        pending_claim = await board.claim_next_task(agent.name, tuple(agent.expertise), "pending_quests")
        assert pending_claim is not None
        assert pending_claim.quest.id == "quest_board_claim_001"
        assert pending_claim.claimed_by == "Aria"
        assert pending_claim.source_queue == "pending_quests"
        assert pending_claim.quest.id in board.active_claims
        assert [quest.id for quest in board.pending_quests] == ["quest_board_claim_002"]
        print("✓ claim_next_task atomically filters by agent skills and tracks the claimed quest")

        bugfix_claim = await board.claim_next_task(agent.name, tuple(agent.expertise), "bug_fixing_queue")
        assert bugfix_claim is not None
        assert bugfix_claim.quest.id == "quest_board_claim_003"
        assert bugfix_claim.quest.id in board.active_claims
        assert board.bug_fixing_queue == []
        print("✓ claim_next_task works for bug_fixing_queue as well as pending_quests")

        no_match = await board.claim_next_task("Borin", ("rust",), "pending_quests")
        assert no_match is None
        assert [quest.id for quest in board.pending_quests] == ["quest_board_claim_002"]
        print("✓ claim_next_task leaves unmatched quests untouched")

        try:
            await board.submit_result(
                pending_claim.quest.id,
                "bad_signature",
                "needs_testing",
            )
            print("✗ Invalid claim signature should have failed validation")
        except ValueError:
            print("✓ Invalid claim signature correctly rejected")

        submitted_quest = await board.submit_result(
            pending_claim.quest.id,
            pending_claim.claim_signature,
            "needs_testing",
        )
        assert submitted_quest.id == pending_claim.quest.id
        assert submitted_quest.id not in board.active_claims
        assert [quest.id for quest in board.needs_testing] == [pending_claim.quest.id]

        verified_quest = await board.submit_result(
            bugfix_claim.quest.id,
            bugfix_claim.claim_signature,
            "verified_quests",
        )
        assert verified_quest.id == bugfix_claim.quest.id
        assert verified_quest.id not in board.active_claims
        assert [quest.id for quest in board.verified_quests] == [bugfix_claim.quest.id]
        print("✓ submit_result moves tracked quests transactionally between board states")
    finally:
        await agent.close()


async def test_quest_board_integrity_stress():
    """Stress test simultaneous claims to verify lock-based board integrity."""
    print("\nTesting QuestBoard board-integrity stress case...")

    board = QuestBoard()
    for index in range(5):
        quest = _build_quest(f"stress_quest_{index}")
        quest.required_skills = ["python"]
        board.pending_quests.append(quest)

    agents = [
        Agent(name=f"Agent {index}", expertise=["python"])
        for index in range(10)
    ]

    try:
        claims = await asyncio.gather(
            *[
                board.claim_next_task(agent.name, tuple(agent.expertise), "pending_quests")
                for agent in agents
            ]
        )
    finally:
        await asyncio.gather(*[agent.close() for agent in agents])

    successful_claims = [claim for claim in claims if claim is not None]
    assert len(successful_claims) == 5
    assert len({claim.claimed_by for claim in successful_claims}) == 5
    assert len({claim.quest.id for claim in successful_claims}) == 5
    assert len(board.pending_quests) == 0
    assert len(board.active_claims) == 5
    assert set(board.active_claims.keys()) == {claim.quest.id for claim in successful_claims}
    print("✓ Exactly 5 quests are claimed by 5 unique agents under concurrent load")
    print("✓ The board remains synchronized with no duplicated or lost quests")


def main():
    test_quest_board()
    asyncio.run(test_quest_board_locking())
    asyncio.run(test_quest_board_claim_and_submit())
    asyncio.run(test_quest_board_integrity_stress())


if __name__ == "__main__":
    main()
