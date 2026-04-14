"""Milestone 9 tests for depletion trigger and testing-major role shifting."""

import asyncio
import json
import os
import re
import sys
from datetime import datetime, timedelta

from aiohttp import web

# Add the project root to the path so we can import local packages
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from entities import Agent, Quest, TheBard
from quests.quest import AsyncProgrammerLoop, EliteFixerLoop
from shack.economy import PrimaryTesterSandbox
from shack.market import TestingMajorOrchestrator
from shack.quest_board import QuestBoard, TestingSubmission


TESTER_KEYWORDS = {"testing", "qa", "audit", "review", "verification"}
FIXER_KEYWORDS = {"debugging", "bug fixing", "reconstruction", "patching", "repair"}


def _build_pending_quest(quest_id: str) -> Quest:
    return Quest(
        id=quest_id,
        title=f"Implement {quest_id}",
        description="Create a production-ready implementation artifact.",
        reward=4.0,
        required_skills=["python"],
        difficulty=2,
        max_participants=1,
        created_by="Aria",
        expires_at=datetime.now() + timedelta(days=2),
    )


def _build_bug_fix_quest(quest_id: str) -> Quest:
    return Quest(
        id=quest_id,
        title=f"Patch {quest_id}",
        description=(
            "Repair the runtime failure from the previous submission.\n"
            "Traceback:\n"
            "NameError: variable_not_defined"
        ),
        reward=5.5,
        required_skills=["python", "debugging"],
        difficulty=3,
        max_participants=1,
        created_by="Tessa",
        expires_at=datetime.now() + timedelta(days=2),
    )


async def _build_submission(
    programmer: Agent,
    quest: Quest,
    generated_code: str,
    staked_amount: float,
) -> TestingSubmission:
    await programmer.lock_stake(staked_amount)
    return TestingSubmission(
        quest=quest,
        programmer_name=programmer.name,
        claim_signature=f"claim_{quest.id}",
        staked_amount=staked_amount,
        generated_code=generated_code,
    )


def _extract_quest_id(prompt: str) -> str:
    match = re.search(r"Quest ID:\s*([^\n]+)", prompt)
    if match is None:
        return "unknown_quest"
    return match.group(1).strip()


def _extract_exit_code(prompt: str) -> int:
    match = re.search(r"Exit code:\s*(-?\d+)", prompt)
    if match is None:
        return 1
    return int(match.group(1))


def _extract_bard_event(prompt: str) -> dict:
    marker = "Raw JSON event:\n"
    if marker not in prompt:
        return {}
    payload = prompt.split(marker, 1)[1].strip()
    try:
        return json.loads(payload)
    except json.JSONDecodeError:
        return {}


def _parse_re_election_entries(prompt: str) -> list[tuple[str, list[str]]]:
    entries: list[tuple[str, list[str]]] = []
    pattern = re.compile(
        r"^\d+\.\s*(.*?)\s*\|\s*Current Role:\s*.*?\|\s*Expertise:\s*(.*)$"
    )
    for line in prompt.splitlines():
        match = pattern.match(line.strip())
        if match is None:
            continue
        candidate_name = match.group(1).strip()
        expertise = [skill.strip().lower() for skill in match.group(2).split(",") if skill.strip()]
        if candidate_name and expertise:
            entries.append((candidate_name, expertise))
    return entries


def _affinity_score(expertise: list[str], keywords: set[str]) -> int:
    return sum(1 for keyword in keywords if keyword in set(expertise))


def _pick_candidate(
    entries: list[tuple[str, list[str]]],
    keywords: set[str],
    excluded: set[str] | None = None,
) -> str:
    excluded_names = excluded or set()
    ranked = sorted(
        entries,
        key=lambda entry: (
            -(0 if entry[0] in excluded_names else _affinity_score(entry[1], keywords)),
            entry[0],
        ),
    )

    for candidate_name, _ in ranked:
        if candidate_name not in excluded_names:
            return candidate_name

    return ranked[0][0]


async def _handle_generate(request):
    payload = await request.json()
    prompt = payload.get("prompt", "")

    if "Testing Major Re-Election Task" in prompt and payload.get("format") == "json":
        entries = _parse_re_election_entries(prompt)
        swarm_lead = _pick_candidate(entries, TESTER_KEYWORDS)
        elite_fixer = _pick_candidate(entries, FIXER_KEYWORDS, excluded={swarm_lead})
        return web.json_response(
            {
                "response": (
                    "```json\n"
                    f'{{"swarm_lead": "{swarm_lead}", "elite_fixer": "{elite_fixer}"}}\n'
                    "```"
                )
            }
        )

    if "Elite Fixer Patch Execution" in prompt:
        quest_id = _extract_quest_id(prompt).replace("-", "_")
        patched_code = (
            "```python\n"
            f"def patch_{quest_id}():\n"
            "    return 'patched'\n\n"
            f"print(patch_{quest_id}())\n"
            "```"
        )
        return web.json_response({"response": patched_code})

    if "Primary Tester Audit Task" in prompt and payload.get("format") == "json":
        exit_code = _extract_exit_code(prompt)
        timed_out = "Timed out: True" in prompt
        if exit_code == 0 and not timed_out:
            response = '{"verdict": "pass", "reason": "Execution evidence is clean."}'
        else:
            response = '{"verdict": "fail", "reason": "Execution evidence contains failure conditions."}'
        return web.json_response({"response": f"```json\n{response}\n```"})

    if "Task: translate this raw Shack event into a single, punchy paragraph" in prompt:
        event_payload = _extract_bard_event(prompt)
        event_name = event_payload.get("event", "unknown_event")
        return web.json_response({"response": f"The Bard marks {event_name} in the war log."})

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


async def test_testing_major_role_shift():
    """Verify Milestone 9 depletion trigger, role swap, and re-orchestration loops."""
    print("Testing testing major and role shift milestone...")

    runner, endpoint = await _start_test_server()
    created_agents: list[Agent] = []
    bard = None

    try:
        dm_agent = Agent(
            name="Aria",
            expertise=["architecture", "python", "planning"],
            endpoint=endpoint,
            model="testing-major",
        )
        dm_agent.assign_role(Agent.ROLE_DUNGEON_MASTER)

        swarm_candidate = Agent(
            name="Tessa",
            expertise=["testing", "qa", "audit", "review"],
            endpoint=endpoint,
            model="testing-major",
        )
        swarm_candidate.assign_role(Agent.ROLE_PRIMARY_TESTER)

        fixer_candidate = Agent(
            name="Mira",
            expertise=["python", "debugging", "patching", "reconstruction"],
            endpoint=endpoint,
            model="testing-major",
        )
        fixer_candidate.assign_role(Agent.ROLE_PROGRAMMER)

        converted_programmer = Agent(
            name="Kade",
            expertise=["python", "api", "testing"],
            endpoint=endpoint,
            model="testing-major",
        )
        converted_programmer.assign_role(Agent.ROLE_PROGRAMMER)

        second_programmer = Agent(
            name="Lio",
            expertise=["python", "automation", "review"],
            endpoint=endpoint,
            model="testing-major",
        )
        second_programmer.assign_role(Agent.ROLE_PROGRAMMER)

        created_agents.extend(
            [dm_agent, swarm_candidate, fixer_candidate, converted_programmer, second_programmer]
        )

        orchestrator = TestingMajorOrchestrator(poll_interval_seconds=0.01)
        pause_event = asyncio.Event()
        bard = TheBard(endpoint=endpoint, model="testing-major-bard")

        depletion_board = QuestBoard()
        depletion_board.pending_quests.append(_build_pending_quest("depletion_pending_001"))

        watchdog_task = asyncio.create_task(
            orchestrator.watch_pending_depletion(
                dm_agent,
                depletion_board,
                pause_event,
                bard=bard,
                max_checks=80,
            )
        )

        await asyncio.sleep(0.03)
        assert pause_event.is_set() is False
        depletion_board.pending_quests.clear()
        watchdog_result = await watchdog_task

        assert watchdog_result.triggered is True
        assert pause_event.is_set() is True
        assert watchdog_result.pending_count == 0
        assert any(event.get("event") == "system_pause_triggered" for event in bard.event_log)

        frozen_board = QuestBoard()
        frozen_board.pending_quests.append(_build_pending_quest("freeze_pending_001"))
        frozen_loop = AsyncProgrammerLoop(poll_interval_seconds=0.01, max_idle_polls=2)
        frozen_result = await frozen_loop.run_programmer_loop(
            converted_programmer,
            frozen_board,
            max_successful_cycles=1,
            pause_event=pause_event,
        )
        assert len(frozen_result.submissions) == 0
        assert len(frozen_board.pending_quests) == 1
        print("✓ Depletion watchdog triggers a system pause as soon as pending_quests hits zero")

        election_board = QuestBoard()
        election_board.needs_testing.extend(
            [
                _build_pending_quest("election_needs_001"),
                _build_pending_quest("election_needs_002"),
                _build_pending_quest("election_needs_003"),
                _build_pending_quest("election_needs_004"),
            ]
        )
        election_board.bug_fixing_queue.extend(
            [_build_bug_fix_quest("election_bug_001"), _build_bug_fix_quest("election_bug_002")]
        )

        election_result = await orchestrator.conduct_second_council_election(
            dm_agent,
            "Finalize the product and clear all testing and bug backlogs.",
            created_agents,
            election_board,
        )

        assert election_result.swarm_lead is swarm_candidate
        assert fixer_candidate in election_result.fixers
        assert len(election_result.testers) >= 2
        assert len(election_result.fixers) >= 1
        print("✓ Second council election selects swarm-test and reconstruction leaders from workload context")

        role_shift = orchestrator.apply_testing_major_role_shift(
            dm_agent,
            election_result,
            pause_event,
            bard=bard,
        )

        assert role_shift.pause_cleared is True
        assert pause_event.is_set() is False
        assert role_shift.swarm_lead.is_primary_tester is True
        converted_swarm_testers = [
            agent for agent in role_shift.swarm_testers if agent is not role_shift.swarm_lead
        ]
        assert converted_swarm_testers
        assert all(agent.is_audit_swarm_tester for agent in converted_swarm_testers)
        assert all(agent.is_elite_fixer for agent in role_shift.elite_fixers)

        swarm_prompt = converted_swarm_testers[0].build_internal_prompt("Audit this submission")
        fixer_prompt = role_shift.elite_fixers[0].build_internal_prompt("Patch this traceback")
        assert "Current Shack role: Audit Swarm Tester" in swarm_prompt
        assert "Current Shack role: Elite Fixer" in fixer_prompt
        print("✓ Identity hot-swapping rewrites coder personas into audit-swarm and elite-fixer roles")

        fixer_board = QuestBoard()
        ignored_pending = _build_pending_quest("fixer_pending_ignored")
        target_bug_quest = _build_bug_fix_quest("fixer_bug_target")
        fixer_board.pending_quests.append(ignored_pending)
        fixer_board.bug_fixing_queue.append(target_bug_quest)

        elite_fixer = role_shift.elite_fixers[0]
        fixer_loop = EliteFixerLoop(poll_interval_seconds=0.01, max_idle_polls=4)

        fixer_coding_prompt = fixer_loop.build_coding_prompt(target_bug_quest)
        assert "Traceback context" in fixer_coding_prompt
        assert "NameError: variable_not_defined" in fixer_coding_prompt

        fixer_loop_result = await fixer_loop.run_elite_fixer_loop(
            elite_fixer,
            fixer_board,
            max_successful_cycles=1,
            pause_event=pause_event,
        )

        assert len(fixer_loop_result.submissions) == 1
        assert len(fixer_board.pending_quests) == 1
        assert fixer_board.pending_quests[0].id == ignored_pending.id
        assert len(fixer_board.bug_fixing_queue) == 0
        assert len(fixer_board.needs_testing) == 1
        assert fixer_board.needs_testing[0].programmer_name == elite_fixer.name
        print("✓ Elite fixer specialization pulls from bug_fixing_queue and ignores pending_quests")

        reorg_board = QuestBoard()
        reorg_board.needs_testing.extend(
            [
                await _build_submission(
                    converted_programmer,
                    _build_pending_quest("reorg_need_001"),
                    "print('need_001_ok')",
                    staked_amount=0.2,
                ),
                await _build_submission(
                    second_programmer,
                    _build_pending_quest("reorg_need_002"),
                    "print('need_002_ok')",
                    staked_amount=0.2,
                ),
            ]
        )
        reorg_board.bug_fixing_queue.extend(
            [_build_bug_fix_quest("reorg_bug_001"), _build_bug_fix_quest("reorg_bug_002")]
        )

        sandbox = PrimaryTesterSandbox(
            execution_timeout_seconds=1.0,
            poll_interval_seconds=0.01,
            max_idle_polls=8,
        )

        programmers_by_name = {
            agent.name: agent
            for agent in role_shift.swarm_testers + role_shift.elite_fixers
        }

        tester_tasks = [
            asyncio.create_task(
                sandbox.run_primary_tester_loop(
                    tester,
                    reorg_board,
                    programmers_by_name,
                    pause_event=pause_event,
                    max_judgments=4,
                )
            )
            for tester in role_shift.swarm_testers
        ]
        fixer_tasks = [
            asyncio.create_task(
                fixer_loop.run_elite_fixer_loop(
                    fixer,
                    reorg_board,
                    max_successful_cycles=2,
                    pause_event=pause_event,
                )
            )
            for fixer in role_shift.elite_fixers
        ]

        tester_results, fixer_results = await asyncio.gather(
            asyncio.gather(*tester_tasks),
            asyncio.gather(*fixer_tasks),
        )

        assert any(len(result.judgments) > 0 for result in tester_results)
        assert any(len(result.submissions) > 0 for result in fixer_results)
        assert len(reorg_board.active_claims) == 0
        assert len(reorg_board.bug_fixing_queue) == 0
        assert len(reorg_board.needs_testing) == 0
        print("✓ Re-orchestration drains testing and bug queues after role transition without deadlocks")
    finally:
        await asyncio.gather(*[agent.close() for agent in created_agents])
        if bard is not None:
            await bard.close()
        await runner.cleanup()


def main():
    asyncio.run(test_testing_major_role_shift())


if __name__ == "__main__":
    main()
