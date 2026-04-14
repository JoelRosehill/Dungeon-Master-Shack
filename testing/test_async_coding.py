"""Milestone 7 tests for asynchronous coding loops and testing-queue submissions."""

import asyncio
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta

from aiohttp import web

# Add the project root to the path so we can import local packages
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from entities import Agent, Quest, TheBard
from quests.quest import AsyncProgrammerLoop
from shack.quest_board import QuestBoard, TestingSubmission


def _build_quest(quest_id: str, required_skills: list[str]) -> Quest:
    return Quest(
        id=quest_id,
        title=f"Implement {quest_id}",
        description="Write the Python implementation for the assigned atomic quest.",
        reward=6.5,
        required_skills=required_skills,
        difficulty=2,
        max_participants=1,
        created_by="Aria",
        expires_at=datetime.now() + timedelta(days=2),
    )


def _extract_quest_id(prompt: str) -> str:
    match = re.search(r"Quest ID:\s*([^\n]+)", prompt)
    if match is None:
        return "unknown_quest"
    return match.group(1).strip()


def _extract_bard_event(prompt: str) -> dict:
    marker = "Raw JSON event:\n"
    if marker not in prompt:
        return {}

    raw_event = prompt.split(marker, 1)[1].strip()
    try:
        return json.loads(raw_event)
    except json.JSONDecodeError:
        return {}


async def _handle_generate(request):
    payload = await request.json()
    prompt = payload.get("prompt", "")

    if "Task: translate this raw Shack event into a single, punchy paragraph" in prompt:
        event_payload = _extract_bard_event(prompt)
        if event_payload.get("event") == "coding_cycle_started":
            return web.json_response(
                {
                    "response": (
                        f"Cycle started: {event_payload.get('agent')} claims "
                        f"{event_payload.get('quest_id')} and stakes {event_payload.get('stake')} coins."
                    )
                }
            )
        if event_payload.get("event") == "coding_cycle_completed":
            return web.json_response(
                {
                    "response": (
                        f"Cycle completed: {event_payload.get('agent')} ships "
                        f"{event_payload.get('quest_id')} to the testing queue."
                    )
                }
            )
        return web.json_response({"response": "The Bard marks another quest cycle."})

    if "Coding Quest Execution" in prompt:
        await asyncio.sleep(0.08)
        quest_id = _extract_quest_id(prompt)
        code = (
            "```python\n"
            f"def solve_{quest_id.replace('-', '_')}():\n"
            f"    return \"{quest_id} complete\"\n"
            "```"
        )
        return web.json_response({"response": code})

    return web.json_response({"response": "Unhandled prompt"})


async def _start_test_server():
    app = web.Application()
    app.router.add_post("/api/generate", _handle_generate)

    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()

    sockets = site._server.sockets
    port = sockets[0].getsockname()[1]
    return runner, f"http://127.0.0.1:{port}"


async def test_async_coding_and_pull():
    """Verify Milestone 7 programmer loop behavior end to end."""
    print("Testing asynchronous coding and the pull...")

    runner, endpoint = await _start_test_server()
    created_agents: list[Agent] = []
    bard = None

    try:
        programming_loop = AsyncProgrammerLoop(
            poll_interval_seconds=0.01,
            max_idle_polls=4,
            minimum_stake=0.01,
        )

        ritual_board = QuestBoard()
        ritual_quest = _build_quest("ritual_quest_001", ["python", "asyncio"])
        ritual_board.pending_quests.append(ritual_quest)

        ritual_programmer = Agent(
            name="Rook",
            expertise=["python", "asyncio", "testing"],
            endpoint=endpoint,
            model="coding-model",
        )
        ritual_programmer.assign_role(Agent.ROLE_PROGRAMMER)
        created_agents.append(ritual_programmer)

        coding_prompt = programming_loop.build_coding_prompt(ritual_quest)
        assert "Coding Quest Execution" in coding_prompt
        assert "Return only runnable Python code" in coding_prompt
        assert "Do not include markdown fences" in coding_prompt
        assert f"Quest ID: {ritual_quest.id}" in coding_prompt
        print("✓ The coding cognitive prompt enforces pure Python output for atomic quest execution")

        claimed_stake = await programming_loop.claim_and_stake(ritual_programmer, ritual_board)
        assert claimed_stake is not None
        assert claimed_stake.tracked_quest.quest.id == ritual_quest.id
        assert claimed_stake.stake_amount > 0
        assert ritual_programmer.escrow_balance >= claimed_stake.stake_amount
        assert len(ritual_board.pending_quests) == 0
        assert ritual_quest.id in ritual_board.active_claims
        print("✓ Staking and claiming atomically moves the quest and locks programmer escrow")

        generated_code = await programming_loop.generate_python_code(
            ritual_programmer,
            claimed_stake.tracked_quest.quest,
        )
        assert generated_code.startswith("def solve_ritual_quest_001")
        assert "```" not in generated_code

        ritual_submission = await programming_loop.submit_for_testing(
            ritual_board,
            ritual_programmer,
            claimed_stake,
            generated_code,
        )
        assert isinstance(ritual_submission, TestingSubmission)
        assert ritual_submission.quest.id == ritual_quest.id
        assert ritual_submission.programmer_name == ritual_programmer.name
        assert ritual_submission.generated_code == generated_code
        assert ritual_quest.id not in ritual_board.active_claims
        assert len(ritual_board.needs_testing) == 1
        assert ritual_board.needs_testing[0].id == ritual_quest.id
        print("✓ Generated raw code is packaged and pushed directly into the needs_testing queue")

        production_board = QuestBoard()
        production_board.pending_quests.extend(
            [
                _build_quest("prod_quest_001", ["python"]),
                _build_quest("prod_quest_002", ["python", "asyncio"]),
                _build_quest("prod_quest_003", ["python", "testing"]),
                _build_quest("prod_quest_004", ["python"]),
                _build_quest("prod_quest_005", ["python", "api"]),
            ]
        )

        programmers = [
            Agent(
                name="Borin",
                expertise=["python", "api", "backend"],
                endpoint=endpoint,
                model="coding-model",
            ),
            Agent(
                name="Mira",
                expertise=["python", "asyncio", "testing"],
                endpoint=endpoint,
                model="coding-model",
            ),
            Agent(
                name="Kade",
                expertise=["python", "devops", "automation"],
                endpoint=endpoint,
                model="coding-model",
            ),
        ]
        for programmer in programmers:
            programmer.assign_role(Agent.ROLE_PROGRAMMER)
        created_agents.extend(programmers)

        bard = TheBard(endpoint=endpoint, model="coding-bard")

        started_at = time.perf_counter()
        loop_results = await asyncio.gather(
            *[
                programming_loop.run_programmer_loop(
                    programmer,
                    production_board,
                    bard=bard,
                )
                for programmer in programmers
            ]
        )
        elapsed = time.perf_counter() - started_at

        submissions = [
            submission
            for loop_result in loop_results
            for submission in loop_result.submissions
        ]
        submission_quest_ids = {submission.quest.id for submission in submissions}
        submission_agents = {submission.programmer_name for submission in submissions}

        assert elapsed < 0.35
        assert len(submissions) == 5
        assert len(submission_quest_ids) == 5
        assert len(submission_agents) >= 2
        assert len(production_board.pending_quests) == 0
        assert len(production_board.active_claims) == 0
        assert len(production_board.needs_testing) == 5
        assert all(submission.generated_code.startswith("def solve_prod_quest_") for submission in submissions)
        assert all(submission.staked_amount > 0 for submission in submissions)
        assert all(programmer.escrow_balance > 0 for programmer in programmers)
        print("✓ Persistent programmer loops asynchronously drain pending quests via concurrent pulls")
        print("✓ Board locking prevents duplicate claims while preserving valid staked submissions")

        started_events = [event for event in bard.event_log if event.get("event") == "coding_cycle_started"]
        completed_events = [event for event in bard.event_log if event.get("event") == "coding_cycle_completed"]
        assert len(started_events) == 5
        assert len(completed_events) == 5

        staged_lines = []
        for _ in range(bard.pending_event_count()):
            staged_lines.append(await bard.stage_next_observed_event())

        assert len(staged_lines) == 10
        assert all(line.startswith("\033[95m[BARD]\033[0m ") for line in staged_lines)
        assert any("Cycle started" in line for line in staged_lines)
        assert any("Cycle completed" in line for line in staged_lines)
        print("✓ The Bard narrates both start and completion of every programmer coding cycle")
    finally:
        await asyncio.gather(*[agent.close() for agent in created_agents])
        if bard is not None:
            await bard.close()
        await runner.cleanup()


def main():
    asyncio.run(test_async_coding_and_pull())


if __name__ == "__main__":
    main()
