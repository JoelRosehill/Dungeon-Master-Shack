"""Milestone 10 tests for DM final oversight and assembly orchestration."""

import asyncio
import json
import os
import re
import shutil
import sys
import tempfile
from datetime import datetime, timedelta

from aiohttp import web

# Add the project root to the path so we can import local packages
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from entities import Agent, Quest, TheBard
from quests.master_quest import DungeonMasterFinalOversight
from shack.quest_board import QuestBoard


def _build_verified_quest(
    quest_id: str,
    title: str,
    description: str,
    reward: float,
) -> Quest:
    return Quest(
        id=quest_id,
        title=title,
        description=description,
        reward=reward,
        required_skills=["python", "integration"],
        difficulty=3,
        max_participants=1,
        created_by="Aria",
        expires_at=datetime.now() + timedelta(days=3),
    )


def _build_workspace() -> str:
    workspace = tempfile.mkdtemp(prefix="dms_final_oversight_")
    os.makedirs(os.path.join(workspace, "app"), exist_ok=True)
    os.makedirs(os.path.join(workspace, "frontend"), exist_ok=True)

    with open(os.path.join(workspace, "app", "api.py"), "w", encoding="utf-8") as file_obj:
        file_obj.write(
            "def healthcheck():\n"
            "    return {'status': 'ok'}\n"
        )

    with open(os.path.join(workspace, "app", "service.py"), "w", encoding="utf-8") as file_obj:
        file_obj.write(
            "def run_service():\n"
            "    return 'service running'\n"
        )

    with open(
        os.path.join(workspace, "frontend", "index.html"),
        "w",
        encoding="utf-8",
    ) as file_obj:
        file_obj.write("<html><body><h1>Dungeon Master Shack</h1></body></html>\n")

    return workspace


def _extract_bard_event(prompt: str) -> dict:
    marker = "Raw JSON event:\n"
    if marker not in prompt:
        return {}

    payload = prompt.split(marker, 1)[1].strip()
    try:
        return json.loads(payload)
    except json.JSONDecodeError:
        return {}


async def _handle_generate(request):
    payload = await request.json()
    prompt = payload.get("prompt", "")

    if "Final Oversight Logical Audit" in prompt and payload.get("format") == "json":
        if "Emergency Oversight Scenario" in prompt:
            return web.json_response(
                {
                    "response": (
                        "```json\n"
                        "{"
                        '"status": "gap_found", '
                        '"summary": "Frontend flow references a route that is missing from the backend service map.", '
                        '"missing_links": ["frontend/index.html -> app/api.py missing /status route"], '
                        '"emergency_quest": {'
                        '"title": "Restore missing /status API route", '
                        '"description": "Implement the missing backend route and wire frontend integration checks.", '
                        '"required_skills": ["python", "api", "debugging"], '
                        '"complexity": 8'
                        "}"
                        "}\n"
                        "```"
                    )
                }
            )

        return web.json_response(
            {
                "response": (
                    "```json\n"
                    "{"
                    '"status": "ready", '
                    '"summary": "All verified modules are connected and no unresolved logical gaps remain.", '
                    '"missing_links": [], '
                    '"emergency_quest": null'
                    "}\n"
                    "```"
                )
            }
        )

    if "Final Assembly Task" in prompt and payload.get("format") == "json":
        return web.json_response(
            {
                "response": (
                    "```json\n"
                    "{"
                    '"readme_markdown": "# Quest Complete\\n\\n## Run\\npython3 main.py\\n", '
                    '"entrypoint_filename": "main.py", '
                    '"entrypoint_python": "def main():\\n    print(\\\"quest complete\\\")\\n\\nif __name__ == \\\"__main__\\\":\\n    main()"'
                    "}\n"
                    "```"
                )
            }
        )

    if "Task: translate this raw Shack event into a single, punchy paragraph" in prompt:
        event_payload = _extract_bard_event(prompt)
        event_name = event_payload.get("event", "unknown_event")
        return web.json_response({"response": f"The Bard announces {event_name}."})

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


async def test_dm_final_oversight_and_assembly():
    """Verify milestone 10 archive scan, emergency forge, assembly, and sign-off."""
    print("Testing DM final oversight and assembly...")

    runner, endpoint = await _start_test_server()
    workspace = _build_workspace()

    created_agents: list[Agent] = []
    bard = None

    try:
        dm_agent = Agent(
            name="Aria",
            expertise=["architecture", "python", "integration"],
            endpoint=endpoint,
            model="oversight-model",
        )
        dm_agent.assign_role(Agent.ROLE_DUNGEON_MASTER)
        created_agents.append(dm_agent)

        bard = TheBard(endpoint=endpoint, model="oversight-bard")

        verified_quests = [
            _build_verified_quest(
                "verified_001",
                "Implement backend health route",
                "Created app/api.py with healthcheck endpoint and output contract.",
                reward=8.0,
            ),
            _build_verified_quest(
                "verified_002",
                "Wire service bootstrap",
                "Created app/service.py and connected it to frontend/index.html rendering logic.",
                reward=6.5,
            ),
        ]

        oversight = DungeonMasterFinalOversight(max_file_bytes=6000, max_prompt_files=10)

        # 10.1 - Grand Archive Scan
        archive_scan = oversight.scan_grand_archive(workspace, verified_quests)
        assert "app/api.py" in archive_scan.file_tree
        assert "app/service.py" in archive_scan.file_tree
        assert "frontend/index.html" in archive_scan.file_tree

        api_snapshot = next(
            snapshot for snapshot in archive_scan.file_snapshots if snapshot.path == "app/api.py"
        )
        assert "def healthcheck" in api_snapshot.content
        assert archive_scan.verified_file_map["verified_001"] == ("app/api.py",)
        assert set(archive_scan.verified_file_map["verified_002"]) == {
            "app/service.py",
            "frontend/index.html",
        }
        print("✓ Grand archive scan maps project files and reads verified implementation artifacts")

        # 10.2 + 10.3 - Logical hole detection and emergency quest forging
        emergency_board = QuestBoard(verified_quests=list(verified_quests))
        emergency_result = await oversight.run_final_oversight(
            dm_agent,
            "Emergency Oversight Scenario: ensure frontend status route is fully connected.",
            emergency_board,
            workspace,
            bard=bard,
        )

        assert emergency_result.audit_result.status == "gap_found"
        assert emergency_result.emergency_quest is not None
        assert emergency_result.quest_complete is False
        assert emergency_result.assembly_result is None
        assert len(emergency_board.bug_fixing_queue) == 1
        assert emergency_board.bug_fixing_queue[0].id == emergency_result.emergency_quest.id
        assert emergency_result.emergency_quest.reward >= 25.0
        assert "frontend/index.html" in emergency_result.emergency_quest.description
        assert emergency_result.shutdown_signals == 0
        print("✓ Logical hole audit detects missing architecture links and forges emergency bug-fix quests")

        # 10.4 + 10.5 - Final assembly and sign-off with graceful shutdown signals
        ready_board = QuestBoard(verified_quests=list(verified_quests))
        stop_events = [asyncio.Event(), asyncio.Event(), asyncio.Event()]

        ready_result = await oversight.run_final_oversight(
            dm_agent,
            "Ready Oversight Scenario: validate final integration and finalize the project package.",
            ready_board,
            workspace,
            bard=bard,
            stop_events=stop_events,
        )

        assert ready_result.audit_result.status == "ready"
        assert ready_result.quest_complete is True
        assert ready_result.emergency_quest is None
        assert ready_result.assembly_result is not None
        assert ready_result.shutdown_signals == 3
        assert all(event.is_set() for event in stop_events)
        assert "Quest Complete" in ready_result.final_report

        readme_path = os.path.join(workspace, "README.md")
        main_path = os.path.join(workspace, "main.py")
        assert os.path.exists(readme_path)
        assert os.path.exists(main_path)

        with open(readme_path, "r", encoding="utf-8") as readme_file:
            readme_content = readme_file.read()
        with open(main_path, "r", encoding="utf-8") as main_file:
            main_content = main_file.read()

        assert "# Quest Complete" in readme_content
        assert "def main()" in main_content
        assert ready_result.bard_stage_lines
        assert all(line.startswith("\033[95m[BARD]\033[0m ") for line in ready_result.bard_stage_lines)
        print("✓ Final assembly writes README and runnable entrypoint artifacts for the completed quest")
        print("✓ Master quest sign-off emits final report, narrates completion, and signals loop shutdown")

        # Guardrail: oversight must refuse to run while queues are still active
        blocked_board = QuestBoard(verified_quests=list(verified_quests))
        blocked_board.pending_quests.append(_build_verified_quest(
            "blocked_001",
            "Still pending",
            "A pending quest should block final oversight.",
            reward=2.0,
        ))
        try:
            await oversight.run_final_oversight(
                dm_agent,
                "Ready Oversight Scenario",
                blocked_board,
                workspace,
            )
            print("✗ Oversight should have rejected non-empty pending queue")
        except ValueError:
            print("✓ Final oversight correctly blocks execution until active queues are empty")
    finally:
        await asyncio.gather(*[agent.close() for agent in created_agents])
        if bard is not None:
            await bard.close()
        shutil.rmtree(workspace, ignore_errors=True)
        await runner.cleanup()


def main():
    asyncio.run(test_dm_final_oversight_and_assembly())


if __name__ == "__main__":
    main()
