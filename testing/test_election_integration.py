"""Integration test script for council election, crowning, and Bard narration."""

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
from shack.council import crown_council_roles, run_council_election


def _parse_roster_entries(candidate_roster: str) -> list[tuple[str, list[str]]]:
    entries: list[tuple[str, list[str]]] = []
    roster_line_pattern = re.compile(r"^\d+\.\s*(.*?)\s*\|\s*Expertise:\s*(.*)$")

    for line in candidate_roster.splitlines():
        match = roster_line_pattern.match(line.strip())
        if match is None:
            continue

        candidate_name = match.group(1).strip()
        expertise = [skill.strip() for skill in match.group(2).split(",") if skill.strip()]
        if candidate_name and expertise:
            entries.append((candidate_name, expertise))

    return entries


def _extract_master_quest(prompt: str) -> str:
    start_marker = "Master Quest:\n"
    end_marker = "\n\nCandidate Roster:\n"
    if start_marker not in prompt or end_marker not in prompt:
        return ""

    start_index = prompt.index(start_marker) + len(start_marker)
    end_index = prompt.index(end_marker, start_index)
    return prompt[start_index:end_index].strip()


def _extract_candidate_roster(prompt: str) -> str:
    marker = "Candidate Roster:\n"
    if marker not in prompt:
        return ""
    return prompt.split(marker, 1)[1].strip()


def _score_candidate(master_quest: str, expertise: list[str]) -> int:
    quest_text = master_quest.lower()
    quest_tokens = set(re.findall(r"[a-z0-9_]+", quest_text))

    score = 0
    for skill in expertise:
        normalized_skill = skill.lower()
        if normalized_skill in quest_text:
            score += 3

        for token in re.findall(r"[a-z0-9_]+", normalized_skill):
            if token in quest_tokens:
                score += 1

    return score


def _choose_best_candidate(master_quest: str, candidate_roster: str) -> str:
    roster_entries = _parse_roster_entries(candidate_roster)
    if not roster_entries:
        return ""

    best_candidate = roster_entries[0][0]
    best_score = _score_candidate(master_quest, roster_entries[0][1])

    for candidate_name, expertise in roster_entries[1:]:
        candidate_score = _score_candidate(master_quest, expertise)
        if candidate_score > best_score:
            best_score = candidate_score
            best_candidate = candidate_name

    return best_candidate


def _extract_bard_event(prompt: str) -> dict:
    marker = "Raw JSON event:\n"
    if marker not in prompt:
        return {}

    raw_event = prompt.split(marker, 1)[1].strip()
    try:
        return json.loads(raw_event)
    except json.JSONDecodeError:
        return {}


def _narrate_transition(event_payload: dict) -> str:
    event_type = event_payload.get("event")
    if event_type == "dm_elected":
        winner = event_payload.get("winner", "Unknown")
        return f"Ballots slam onto the council table and {winner} rises as the new Dungeon Master."

    if event_type == "roles_assigned":
        dungeon_master = event_payload.get("dungeon_master", "Unknown")
        primary_tester = event_payload.get("primary_tester", "Unknown")
        programmers = event_payload.get("programmers", [])
        programmer_line = ", ".join(programmers) if programmers else "no remaining adventurers"
        return (
            "The tavern of adventurers hardens into a focused strike team: "
            f"{dungeon_master} wears the Dungeon Master crown, {primary_tester} takes the Primary Tester watch, "
            f"and {programmer_line} march as Programmers."
        )

    return "The Bard notes the council motion and waits for the next decisive turn."


async def _handle_generate(request):
    payload = await request.json()
    prompt = payload.get("prompt", "")

    if payload.get("format") == "json" and "Council election task" in prompt:
        await asyncio.sleep(0.08)
        master_quest = _extract_master_quest(prompt)
        candidate_roster = _extract_candidate_roster(prompt)
        winner = _choose_best_candidate(master_quest, candidate_roster)
        return web.json_response(
            {"response": f'```json\n{{"candidate_name": "{winner}"}}\n```'}
        )

    if "Task: translate this raw Shack event into a single, punchy paragraph" in prompt:
        event_payload = _extract_bard_event(prompt)
        return web.json_response({"response": _narrate_transition(event_payload)})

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


async def test_election_integration():
    """Verify asynchronous election flow, winner quality, and narrated role transition."""
    print("Testing election integration...")

    runner, endpoint = await _start_test_server()
    created_agents: list[Agent] = []
    bard = None

    try:
        master_quest = (
            "Design and orchestrate a Python asyncio backend architecture with robust API planning "
            "and cross-service coordination."
        )

        aria = Agent(
            name="Aria",
            expertise=["python", "asyncio", "backend architecture", "api design"],
            endpoint=endpoint,
            model="election-model",
        )
        borin = Agent(
            name="Borin",
            expertise=["frontend", "css", "ui"],
            endpoint=endpoint,
            model="election-model",
        )
        tessa = Agent(
            name="Tessa",
            expertise=["testing", "qa", "review"],
            endpoint=endpoint,
            model="election-model",
        )
        mira = Agent(
            name="Mira",
            expertise=["devops", "deployment", "monitoring"],
            endpoint=endpoint,
            model="election-model",
        )
        created_agents.extend([aria, borin, tessa, mira])

        election_start = time.perf_counter()
        election_result = await run_council_election(master_quest, created_agents)
        election_elapsed = time.perf_counter() - election_start

        assert election_elapsed < 0.20
        assert election_result.winner_name == "Aria"
        assert election_result.winner is aria
        assert election_result.vote_counts["Aria"] == 4
        print("✓ Election ballots run asynchronously across the full active council")
        print("✓ The candidate with the strongest quest-aligned expertise wins the council vote")

        role_assignment = crown_council_roles(created_agents, election_result.winner_name)
        assert role_assignment.dungeon_master is aria
        assert role_assignment.primary_tester is tessa
        assert {agent.name for agent in role_assignment.programmers} == {"Borin", "Mira"}

        assert aria.is_dm is True
        assert tessa.is_primary_tester is True
        assert borin.is_programmer is True
        assert mira.is_programmer is True

        bard = TheBard(endpoint=endpoint, model="bard-model")
        bard.observe_event(
            {
                "event": "dm_elected",
                "winner": role_assignment.dungeon_master.name,
                "vote_counts": election_result.vote_counts,
            }
        )
        bard.observe_event(
            {
                "event": "roles_assigned",
                "dungeon_master": role_assignment.dungeon_master.name,
                "primary_tester": role_assignment.primary_tester.name,
                "programmers": [agent.name for agent in role_assignment.programmers],
            }
        )

        first_stage_line = await bard.stage_next_observed_event()
        second_stage_line = await bard.stage_next_observed_event()

        assert first_stage_line.startswith("\033[95m[BARD]\033[0m ")
        assert "Aria" in first_stage_line
        assert "Dungeon Master" in first_stage_line

        assert second_stage_line.startswith("\033[95m[BARD]\033[0m ")
        assert "focused strike team" in second_stage_line
        assert "Primary Tester" in second_stage_line
        assert "Programmers" in second_stage_line
        print("✓ The Bard narrates the transition from adventurers into focused council roles")
    finally:
        await asyncio.gather(*[agent.close() for agent in created_agents])
        if bard is not None:
            await bard.close()
        await runner.cleanup()


def main():
    asyncio.run(test_election_integration())


if __name__ == "__main__":
    main()
