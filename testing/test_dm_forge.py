"""Integration-style tests for Milestone 6 Dungeon Master forge flows."""

import asyncio
import json
import os
import re
import sys
import time

from aiohttp import web

# Add the project root to the path so we can import local packages
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from entities import Agent, TheBard
from quests.master_quest import DungeonMasterForge
from shack.quest_board import QuestBoard


def _extract_section(prompt: str, start_marker: str, end_marker: str) -> str:
    if start_marker not in prompt or end_marker not in prompt:
        return ""
    start_index = prompt.index(start_marker) + len(start_marker)
    end_index = prompt.index(end_marker, start_index)
    return prompt[start_index:end_index].strip()


def _extract_master_quest(prompt: str) -> str:
    if "Architecture Plan:\n" in prompt:
        return _extract_section(prompt, "Master Quest:\n", "\n\nArchitecture Plan:\n")
    return _extract_section(prompt, "Master Quest:\n", "\n\nTeam Skill Matrix")


def _extract_team_matrix(prompt: str) -> list[tuple[str, list[str]]]:
    entries: list[tuple[str, list[str]]] = []
    pattern = re.compile(r"^\d+\.\s*(.*?)\s*\|\s*Role:\s*(.*?)\s*\|\s*Expertise:\s*(.*)$")

    for line in prompt.splitlines():
        match = pattern.match(line.strip())
        if match is None:
            continue
        name = match.group(1).strip()
        skills = [skill.strip() for skill in match.group(3).split(",") if skill.strip()]
        if name and skills:
            entries.append((name, skills))

    return entries


def _extract_bard_event(prompt: str) -> dict:
    marker = "Raw JSON event:\n"
    if marker not in prompt:
        return {}

    raw_payload = prompt.split(marker, 1)[1].strip()
    try:
        return json.loads(raw_payload)
    except json.JSONDecodeError:
        return {}


def _select_best_candidate(master_quest: str, candidates: list[tuple[str, list[str]]]) -> str:
    quest_text = master_quest.lower()
    best_name = candidates[0][0]
    best_score = -1

    for candidate_name, expertise in candidates:
        score = 0
        for skill in expertise:
            normalized_skill = skill.lower()
            if normalized_skill in quest_text:
                score += 3
            for token in re.findall(r"[a-z0-9_]+", normalized_skill):
                if token in quest_text:
                    score += 1

        if score > best_score:
            best_score = score
            best_name = candidate_name

    return best_name


def _build_shattered_tasks(master_quest: str, team_entries: list[tuple[str, list[str]]]) -> dict:
    dm_name = _select_best_candidate(master_quest, team_entries)

    if "Invalid Forge Payload" in master_quest:
        return {
            "tasks": [
                {
                    "title": "Broken task without description",
                    "required_skills": ["python"],
                    "complexity": 6,
                }
            ]
        }

    return {
        "tasks": [
            {
                "title": "Establish service skeleton and app entrypoint",
                "description": (
                    "Create the base project structure, initialize the core server module, "
                    "and expose the first runnable entrypoint."
                ),
                "required_skills": ["python", "backend architecture"],
                "complexity": 5,
            },
            {
                "title": "Implement asynchronous API layer",
                "description": (
                    "Build async endpoint handlers, route registration, and request/response "
                    "contracts for the main master-quest workflow."
                ),
                "required_skills": ["python", "asyncio", "api design"],
                "complexity": 8,
            },
            {
                "title": "Wire integration tests for service coordination",
                "description": (
                    "Create integration checks proving cross-service coordination and ensuring "
                    "the quest pipeline behaves correctly under expected flows."
                ),
                "required_skills": ["testing", "qa", "python"],
                "complexity": 6,
            },
            {
                "title": f"{dm_name} validates deployment-ready roadmap",
                "description": (
                    "Document rollout sequencing and validate that each forged task can ship independently "
                    "without waiting for unrelated modules."
                ),
                "required_skills": ["review", "architecture"],
                "complexity": 4,
            },
        ]
    }


def _narrate_bard_event(event_payload: dict) -> str:
    if event_payload.get("event") == "dm_blueprint_forged":
        dm_name = event_payload.get("dungeon_master", "Unknown")
        return f"The war-room maps unfold as {dm_name} forges the Dungeon Master blueprint."

    if event_payload.get("event") == "dm_roadmap_forged":
        dm_name = event_payload.get("dungeon_master", "Unknown")
        task_count = event_payload.get("task_count", 0)
        return (
            f"{dm_name} hammers {task_count} atomic quests onto the board, and the focused team surges into motion."
        )

    return "The Bard records the forge event and waits for the next command."


async def _handle_generate(request):
    payload = await request.json()
    prompt = payload.get("prompt", "")

    if "Task: translate this raw Shack event into a single, punchy paragraph" in prompt:
        return web.json_response({"response": _narrate_bard_event(_extract_bard_event(prompt))})

    if "Blueprint Analysis Task" in prompt:
        master_quest = _extract_master_quest(prompt)
        return web.json_response(
            {
                "response": (
                    "Architecture Plan:\n"
                    "- api/: async service routes and contracts\n"
                    "- core/: orchestration workflow and dependency wiring\n"
                    "- testing/: integration checks for end-to-end flow\n"
                    "Dependency order: core contracts -> API layer -> integration tests\n"
                    "Primary risk: cross-service contract drift during rapid iteration\n"
                    f"Quest focus: {master_quest}"
                )
            }
        )

    if payload.get("format") == "json" and "Task Shattering Instructions" in prompt:
        await asyncio.sleep(0.08)
        master_quest = _extract_master_quest(prompt)
        team_entries = _extract_team_matrix(prompt)
        task_payload = _build_shattered_tasks(master_quest, team_entries)
        return web.json_response({"response": json.dumps(task_payload)})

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


async def test_dungeon_master_forge():
    """Verify milestone 6 prompting, shattering, rewards, queueing, and narration."""
    print("Testing Dungeon Master forge milestone...")

    runner, endpoint = await _start_test_server()
    created_agents: list[Agent] = []
    bard = None

    try:
        dm_agent = Agent(
            name="Aria",
            expertise=["python", "asyncio", "backend architecture", "api design"],
            endpoint=endpoint,
            model="forge-model",
        )
        dm_agent.assign_role(Agent.ROLE_DUNGEON_MASTER)

        tester_agent = Agent(
            name="Tessa",
            expertise=["testing", "qa", "review"],
            endpoint=endpoint,
            model="forge-model",
        )
        programmer_agent = Agent(
            name="Mira",
            expertise=["frontend", "devops", "deployment"],
            endpoint=endpoint,
            model="forge-model",
        )
        created_agents.extend([dm_agent, tester_agent, programmer_agent])

        forge = DungeonMasterForge(minimum_tasks=3, maximum_tasks=6)
        quest_board = QuestBoard()

        master_quest = (
            "Build an asyncio-driven Python API platform with reliable architecture and integration coverage."
        )

        team_matrix = forge.build_team_skill_matrix(created_agents)
        blueprint_prompt = forge.build_blueprint_analysis_prompt(master_quest, created_agents)
        assert "Team Skill Matrix" in team_matrix
        assert "Aria" in team_matrix
        assert "Role: Dungeon Master" in team_matrix
        assert "Blueprint Analysis Task" in blueprint_prompt
        assert master_quest in blueprint_prompt
        print("✓ The DM blueprint prompt combines master quest context with team skill architecture")

        blueprint = await forge.generate_architecture_blueprint(
            dm_agent,
            master_quest,
            created_agents,
        )
        assert "Architecture Plan:" in blueprint
        assert "Dependency order" in blueprint
        print("✓ The DM blueprint analysis prompt returns a structured architecture plan")

        shatter_start = time.perf_counter()
        drafts = await forge.shatter_master_quest(
            dm_agent,
            master_quest,
            blueprint,
            created_agents,
        )
        shatter_elapsed = time.perf_counter() - shatter_start
        assert shatter_elapsed < 0.20
        assert len(drafts) == 4
        assert all(draft.title for draft in drafts)
        assert all(draft.description for draft in drafts)
        assert all(draft.required_skills for draft in drafts)
        assert all(1 <= draft.complexity <= 10 for draft in drafts)
        print("✓ The shattering engine produces atomic quest drafts with strict JSON fields")

        low_reward = forge.calculate_reward(1)
        medium_reward = forge.calculate_reward(5)
        high_reward = forge.calculate_reward(10)
        assert low_reward < medium_reward < high_reward
        print("✓ Complexity-to-reward pricing scales coin payouts for harder tasks")

        bard = TheBard(endpoint=endpoint, model="forge-bard")
        forge_result = await forge.forge_and_queue_master_quest(
            dm_agent,
            master_quest,
            created_agents,
            quest_board,
            bard=bard,
        )
        assert len(forge_result.forged_quests) == 4
        assert forge_result.queued_count == 4
        assert len(quest_board.pending_quests) == 4
        assert all(quest.created_by == dm_agent.name for quest in forge_result.forged_quests)
        assert all(quest.reward > 0 for quest in forge_result.forged_quests)
        assert len(forge_result.bard_stage_lines) == 2
        assert forge_result.bard_stage_lines[0].startswith("\033[95m[BARD]\033[0m ")
        assert "Dungeon Master blueprint" in forge_result.bard_stage_lines[0]
        assert "atomic quests" in forge_result.bard_stage_lines[1]
        print("✓ Forge-to-board pipeline queues priced quests and narrates the roadmap transition")

        invalid_board = QuestBoard()
        try:
            await forge.forge_and_queue_master_quest(
                dm_agent,
                "Invalid Forge Payload",
                created_agents,
                invalid_board,
            )
            print("✗ Invalid forge payload should have failed validation")
        except ValueError:
            assert len(invalid_board.pending_quests) == 0
            print("✓ Forge integrity validation blocks malformed tasks before queue insertion")
    finally:
        await asyncio.gather(*[agent.close() for agent in created_agents])
        if bard is not None:
            await bard.close()
        await runner.cleanup()


def main():
    asyncio.run(test_dungeon_master_forge())


if __name__ == "__main__":
    main()
