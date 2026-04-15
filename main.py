"""Runtime entry point for the complete Dungeon Master Shack lifecycle."""

import argparse
import asyncio
import json
import os
import re
import shutil
from dataclasses import dataclass
from typing import Any, Sequence

from aiohttp import web

from entities import Agent, TheBard
from providers.local_lmm import LocalLLM
from quests.master_quest import DungeonMasterFinalOversight, DungeonMasterForge
from quests.quest import AsyncProgrammerLoop, EliteFixerLoop
from shack.council import crown_council_roles, run_council_election
from shack.economy import PrimaryTesterSandbox
from shack.market import TestingMajorOrchestrator
from shack.quest_board import QuestBoard


@dataclass(frozen=True)
class PartyMemberSpec:
    """Identity bundle used when constructing council members."""

    name: str
    expertise: tuple[str, ...]
    wallet_balance: float = Agent.STARTING_WALLET_BALANCE


@dataclass(frozen=True)
class ShackRunConfig:
    """Configuration for executing a full Dungeon Master Shack run."""

    master_quest: str
    mode: str = "auto"
    endpoint: str = "http://localhost:11434"
    model: str = "llama2"
    output_root: str = "runtime_output/final_package"
    request_timeout: float = 90.0
    silent_bard: bool = False


@dataclass(frozen=True)
class ShackRunOutcome:
    """High-level result returned after the full orchestration run."""

    first_dungeon_master: str
    second_swarm_lead: str
    verified_count: int
    emergency_quest_id: str | None
    output_root: str
    quest_complete: bool
    final_report: str


class DemoLLMServer:
    """Deterministic local LLM provider for fully offline end-to-end runs."""

    TESTER_KEYWORDS = {"testing", "qa", "audit", "review", "verification"}
    FIXER_KEYWORDS = {"debugging", "bug fixing", "reconstruction", "patching", "repair"}

    def __init__(self):
        self.runner: web.AppRunner | None = None
        self.endpoint: str | None = None
        self._code_attempts: dict[str, int] = {}

    @staticmethod
    def _extract_section(prompt: str, start_marker: str, end_marker: str) -> str:
        if start_marker not in prompt or end_marker not in prompt:
            return ""
        start_index = prompt.index(start_marker) + len(start_marker)
        end_index = prompt.index(end_marker, start_index)
        return prompt[start_index:end_index].strip()

    @staticmethod
    def _extract_master_quest(prompt: str) -> str:
        if "\n\nCandidate Roster:\n" in prompt:
            return DemoLLMServer._extract_section(
                prompt,
                "Master Quest:\n",
                "\n\nCandidate Roster:\n",
            )
        if "\n\nTesting Major Workload" in prompt:
            return DemoLLMServer._extract_section(
                prompt,
                "Master Quest:\n",
                "\n\nTesting Major Workload",
            )
        if "\n\nArchitecture Plan:\n" in prompt:
            return DemoLLMServer._extract_section(
                prompt,
                "Master Quest:\n",
                "\n\nArchitecture Plan:\n",
            )
        if "\n\nTeam Skill Matrix" in prompt:
            return DemoLLMServer._extract_section(
                prompt,
                "Master Quest:\n",
                "\n\nTeam Skill Matrix",
            )
        return ""

    @staticmethod
    def _parse_roster(prompt: str) -> list[tuple[str, list[str]]]:
        entries: list[tuple[str, list[str]]] = []
        pattern = re.compile(r"^\d+\.\s*(.*?)\s*\|\s*Expertise:\s*(.*)$")

        for line in prompt.splitlines():
            match = pattern.match(line.strip())
            if match is None:
                continue
            name = match.group(1).strip()
            expertise = [skill.strip().lower() for skill in match.group(2).split(",") if skill.strip()]
            if name and expertise:
                entries.append((name, expertise))

        return entries

    @staticmethod
    def _parse_testing_major_roster(prompt: str) -> list[tuple[str, list[str]]]:
        entries: list[tuple[str, list[str]]] = []
        pattern = re.compile(
            r"^\d+\.\s*(.*?)\s*\|\s*Current Role:\s*.*?\|\s*Expertise:\s*(.*)$"
        )

        for line in prompt.splitlines():
            match = pattern.match(line.strip())
            if match is None:
                continue
            name = match.group(1).strip()
            expertise = [skill.strip().lower() for skill in match.group(2).split(",") if skill.strip()]
            if name and expertise:
                entries.append((name, expertise))

        return entries

    @staticmethod
    def _candidate_score(master_quest: str, expertise: list[str]) -> int:
        quest_text = master_quest.lower()
        score = 0
        for skill in expertise:
            if skill in quest_text:
                score += 3
            for token in re.findall(r"[a-z0-9_]+", skill):
                if token in quest_text:
                    score += 1
        return score

    @classmethod
    def _pick_candidate(cls, master_quest: str, entries: list[tuple[str, list[str]]]) -> str:
        ranked = sorted(
            entries,
            key=lambda entry: (-cls._candidate_score(master_quest, entry[1]), entry[0]),
        )
        return ranked[0][0]

    @staticmethod
    def _extract_quest_id(prompt: str) -> str:
        match = re.search(r"Quest ID:\s*([^\n]+)", prompt)
        if match is None:
            return "unknown_quest"
        return match.group(1).strip()

    @staticmethod
    def _extract_exit_code(prompt: str) -> int:
        match = re.search(r"Exit code:\s*(-?\d+)", prompt)
        if match is None:
            return 1
        return int(match.group(1))

    @staticmethod
    def _extract_bard_event(prompt: str) -> dict[str, Any]:
        marker = "Raw JSON event:\n"
        if marker not in prompt:
            return {}

        payload = prompt.split(marker, 1)[1].strip()
        try:
            return json.loads(payload)
        except json.JSONDecodeError:
            return {}

    async def _handle_generate(self, request: web.Request) -> web.StreamResponse:
        payload = await request.json()
        prompt = payload.get("prompt", "")
        wants_json = payload.get("format") == "json"

        if "Council election task" in prompt and wants_json:
            master_quest = self._extract_master_quest(prompt)
            roster_entries = self._parse_roster(prompt)
            candidate = self._pick_candidate(master_quest, roster_entries)
            return web.json_response({"response": json.dumps({"candidate_name": candidate})})

        if "Blueprint Analysis Task" in prompt:
            master_quest = self._extract_master_quest(prompt)
            blueprint = (
                "Architecture Plan:\n"
                "- app/api.py: async API routes and schema validation\n"
                "- app/runtime.py: orchestration lifecycle and queue wiring\n"
                "- app/tests.py: integration and regression checks\n"
                "Dependency order: schema contracts -> orchestration core -> API layer -> integration tests\n"
                "Primary risk: synchronization drift between queue transitions and role-swapped worker loops\n"
                f"Quest focus: {master_quest}"
            )
            return web.json_response({"response": blueprint})

        if "Task Shattering Instructions" in prompt and wants_json:
            tasks = {
                "tasks": [
                    {
                        "title": "Scaffold orchestration runtime module",
                        "description": (
                            "Create app/runtime.py with the session lifecycle shell and queue-phase checkpoints."
                        ),
                        "required_skills": ["python", "integration", "review"],
                        "complexity": 6,
                    },
                    {
                        "title": "Implement async API contract endpoint",
                        "description": (
                            "Build app/api.py with a health/status route and strict response contract handling."
                        ),
                        "required_skills": ["python", "api", "asyncio"],
                        "complexity": 7,
                    },
                    {
                        "title": "Add deterministic concurrency sentinel",
                        "description": (
                            "Create app/sentinel.py to assert queue lock behavior under concurrent worker churn."
                        ),
                        "required_skills": ["python", "asyncio", "testing"],
                        "complexity": 8,
                    },
                    {
                        "title": "Wire integration verification harness",
                        "description": (
                            "Create app/tests.py to validate role transitions, payouts, and queue draining behavior."
                        ),
                        "required_skills": ["python", "testing", "qa"],
                        "complexity": 6,
                    },
                    {
                        "title": "Document deployment and runbook",
                        "description": (
                            "Draft docs/runbook.md with runtime flow, startup command, and troubleshooting notes."
                        ),
                        "required_skills": ["python", "review", "integration"],
                        "complexity": 4,
                    },
                ]
            }
            return web.json_response({"response": json.dumps(tasks)})

        if "Testing Major Re-Election Task" in prompt and wants_json:
            roster_entries = self._parse_testing_major_roster(prompt)
            if not roster_entries:
                return web.json_response(
                    {"response": json.dumps({"swarm_lead": "Unknown", "elite_fixer": "Unknown"})}
                )

            swarm_lead = sorted(
                roster_entries,
                key=lambda entry: (
                    -sum(1 for keyword in self.TESTER_KEYWORDS if keyword in set(entry[1])),
                    entry[0],
                ),
            )[0][0]

            elite_fixer = sorted(
                [entry for entry in roster_entries if entry[0] != swarm_lead],
                key=lambda entry: (
                    -sum(1 for keyword in self.FIXER_KEYWORDS if keyword in set(entry[1])),
                    entry[0],
                ),
            )[0][0]

            return web.json_response(
                {
                    "response": json.dumps(
                        {
                            "swarm_lead": swarm_lead,
                            "elite_fixer": elite_fixer,
                        }
                    )
                }
            )

        if "Elite Fixer Patch Execution" in prompt:
            quest_id = self._extract_quest_id(prompt).replace("-", "_")
            patched_code = (
                f"def patch_{quest_id}():\n"
                "    return 'patched'\n\n"
                f"print(patch_{quest_id}())"
            )
            return web.json_response({"response": patched_code})

        if "Coding Quest Execution" in prompt:
            quest_id = self._extract_quest_id(prompt)
            attempt = self._code_attempts.get(quest_id, 0) + 1
            self._code_attempts[quest_id] = attempt

            if quest_id.startswith("forge_003_") and attempt == 1:
                broken_code = (
                    f"def solve_{quest_id.replace('-', '_')}():\n"
                    "    return missing_symbol\n\n"
                    f"print(solve_{quest_id.replace('-', '_')}())"
                )
                return web.json_response({"response": broken_code})

            code = (
                f"def solve_{quest_id.replace('-', '_')}():\n"
                f"    return '{quest_id} complete'\n\n"
                f"print(solve_{quest_id.replace('-', '_')}())"
            )
            return web.json_response({"response": code})

        if "Primary Tester Audit Task" in prompt and wants_json:
            exit_code = self._extract_exit_code(prompt)
            timed_out = "Timed out: True" in prompt
            verdict = "pass" if exit_code == 0 and not timed_out else "fail"
            reason = (
                "Sandbox execution completed without runtime errors."
                if verdict == "pass"
                else "Execution evidence shows runtime failure or timeout."
            )
            return web.json_response({"response": json.dumps({"verdict": verdict, "reason": reason})})

        if "Final Oversight Logical Audit" in prompt and wants_json:
            response = {
                "status": "ready",
                "summary": "Archive scan and verified map indicate all required links are present.",
                "missing_links": [],
                "emergency_quest": None,
            }
            return web.json_response({"response": json.dumps(response)})

        if "Final Assembly Task" in prompt and wants_json:
            assembly_payload = {
                "readme_markdown": (
                    "# Quest Complete\n\n"
                    "## Runtime\n"
                    "This package was assembled by Dungeon Master Shack final oversight.\n\n"
                    "## Run\n"
                    "```bash\npython3 main.py\n```\n"
                ),
                "entrypoint_filename": "main.py",
                "entrypoint_python": (
                    "def main():\n"
                    "    print('quest complete')\n\n"
                    "if __name__ == '__main__':\n"
                    "    main()"
                ),
            }
            return web.json_response({"response": json.dumps(assembly_payload)})

        if "Task: translate this raw Shack event into a single, punchy paragraph" in prompt:
            event_payload = self._extract_bard_event(prompt)
            event_name = event_payload.get("event", "unknown_event")
            if event_name == "dm_elected":
                winner = event_payload.get("winner", "Unknown")
                line = f"The ballots settle and {winner} takes the Dungeon Master throne."
            elif event_name == "roles_assigned":
                line = "The adventuring council snaps into focused operational roles."
            elif event_name == "quest_verified":
                line = "A submission survives the sandbox gauntlet and joins the verified archive."
            elif event_name == "quest_failed":
                line = "A failure collapses under testing pressure and is cast into the bug queue."
            elif event_name == "testing_major_role_shift":
                line = "The Testing Major begins as the shack shifts from builders to auditors and fixers."
            elif event_name == "master_quest_complete":
                line = "The final seal is stamped: the master quest stands complete."
            else:
                line = f"The Bard records {event_name} as the saga advances."
            return web.json_response({"response": line})

        return web.json_response({"response": "Acknowledged."})

    async def start(self) -> str:
        """Start the in-process demo provider and return its endpoint."""
        app = web.Application()
        app.router.add_post("/api/generate", self._handle_generate)

        self.runner = web.AppRunner(app)
        await self.runner.setup()
        site = web.TCPSite(self.runner, "127.0.0.1", 0)
        await site.start()

        sockets = site._server.sockets
        port = sockets[0].getsockname()[1]
        self.endpoint = f"http://127.0.0.1:{port}"
        return self.endpoint

    async def close(self) -> None:
        """Stop the in-process demo provider."""
        if self.runner is not None:
            await self.runner.cleanup()
            self.runner = None


class DungeonMasterShackRuntime:
    """Coordinates the entire lifecycle from first election to final sign-off."""

    def __init__(self, config: ShackRunConfig):
        self.config = config
        self.quest_board = QuestBoard()
        self.pause_event = asyncio.Event()

        self.dungeon_master_forge = DungeonMasterForge(minimum_tasks=5, maximum_tasks=10)
        self.programmer_loop = AsyncProgrammerLoop()
        self.elite_fixer_loop = EliteFixerLoop()
        self.primary_tester_sandbox = PrimaryTesterSandbox()
        self.testing_major_orchestrator = TestingMajorOrchestrator()
        self.final_oversight = DungeonMasterFinalOversight()

        self.demo_server: DemoLLMServer | None = None
        self.endpoint = config.endpoint
        self.agents: list[Agent] = []
        self.bard: TheBard | None = None

    @staticmethod
    def _default_party_specs() -> tuple[PartyMemberSpec, ...]:
        return (
            PartyMemberSpec(
                name="Aria",
                expertise=("python", "architecture", "orchestration", "integration", "planning"),
            ),
            PartyMemberSpec(
                name="Tessa",
                expertise=("testing", "qa", "audit", "review", "verification"),
            ),
            PartyMemberSpec(
                name="Mira",
                expertise=("python", "debugging", "patching", "reconstruction", "api"),
            ),
            PartyMemberSpec(
                name="Kade",
                expertise=("python", "asyncio", "backend", "api", "automation"),
            ),
            PartyMemberSpec(
                name="Lio",
                expertise=("python", "integration", "review", "frontend", "tooling"),
            ),
        )

    async def _can_reach_live_provider(self, endpoint: str, model: str) -> bool:
        try:
            async with LocalLLM(endpoint=endpoint, model=model, request_timeout=2.0) as llm:
                response = await llm.generate("Reply with the word ready.", max_tokens=10)
                if isinstance(response, dict) and response.get("success") is False:
                    return False
                if isinstance(response, str) and not response.strip():
                    return False
                return True
        except Exception:
            return False

    async def _resolve_endpoint(self) -> str:
        normalized_mode = self.config.mode.strip().lower()
        if normalized_mode not in {"auto", "live", "demo"}:
            raise ValueError("mode must be one of: auto, live, demo")

        if normalized_mode == "live":
            self.endpoint = self.config.endpoint
            return self.endpoint

        if normalized_mode == "demo":
            self.demo_server = DemoLLMServer()
            self.endpoint = await self.demo_server.start()
            return self.endpoint

        live_reachable = await self._can_reach_live_provider(
            self.config.endpoint,
            self.config.model,
        )
        if live_reachable:
            self.endpoint = self.config.endpoint
            return self.endpoint

        self.demo_server = DemoLLMServer()
        self.endpoint = await self.demo_server.start()
        return self.endpoint

    async def _build_party(self) -> None:
        self.agents = [
            Agent(
                name=spec.name,
                expertise=spec.expertise,
                wallet_balance=spec.wallet_balance,
                endpoint=self.endpoint,
                model=self.config.model,
                request_timeout=self.config.request_timeout,
            )
            for spec in self._default_party_specs()
        ]

        self.bard = TheBard(
            endpoint=self.endpoint,
            model=self.config.model,
            request_timeout=self.config.request_timeout,
        )

    async def _cleanup(self) -> None:
        if self.agents:
            await asyncio.gather(*[agent.close() for agent in self.agents])
            self.agents = []
        if self.bard is not None:
            await self.bard.close()
            self.bard = None
        if self.demo_server is not None:
            await self.demo_server.close()
            self.demo_server = None

    async def _drain_bard_stage(self) -> tuple[str, ...]:
        if self.bard is None:
            return ()

        lines: list[str] = []
        while self.bard.pending_event_count() > 0:
            staged_line = await self.bard.stage_next_observed_event()
            lines.append(staged_line)
            if not self.config.silent_bard:
                print(staged_line)
        return tuple(lines)

    async def _run_swarm_and_fixer_rounds(
        self,
        swarm_testers: Sequence[Agent],
        elite_fixers: Sequence[Agent],
    ) -> None:
        programmers_by_name = {agent.name: agent for agent in self.agents}

        stalled_rounds = 0
        max_rounds = 30
        rounds = 0

        while self.quest_board.needs_testing or self.quest_board.bug_fixing_queue:
            rounds += 1
            if rounds > max_rounds:
                raise RuntimeError("Re-orchestration exceeded maximum rounds without clearing queues")

            tester_tasks = [
                self.primary_tester_sandbox.run_primary_tester_loop(
                    tester,
                    self.quest_board,
                    programmers_by_name,
                    bard=self.bard,
                    max_judgments=2,
                    pause_event=self.pause_event,
                )
                for tester in swarm_testers
            ]
            fixer_tasks = [
                self.elite_fixer_loop.run_elite_fixer_loop(
                    fixer,
                    self.quest_board,
                    bard=self.bard,
                    max_successful_cycles=2,
                    pause_event=self.pause_event,
                )
                for fixer in elite_fixers
            ]

            tester_future = asyncio.gather(*tester_tasks) if tester_tasks else asyncio.sleep(0, result=[])
            fixer_future = asyncio.gather(*fixer_tasks) if fixer_tasks else asyncio.sleep(0, result=[])
            tester_results, fixer_results = await asyncio.gather(tester_future, fixer_future)

            tester_progress = sum(len(result.judgments) for result in tester_results)
            fixer_progress = sum(len(result.submissions) for result in fixer_results)
            progress = tester_progress + fixer_progress

            await self._drain_bard_stage()

            if progress == 0:
                stalled_rounds += 1
            else:
                stalled_rounds = 0

            if stalled_rounds >= 2:
                raise RuntimeError(
                    "Re-orchestration stalled while queues remain; check skill coverage and generated outputs"
                )

    async def _recover_unclaimed_pending(self, programmers: Sequence[Agent]) -> None:
        """Best-effort recovery when pending quests are left unmatched by strict skill filters."""
        if not programmers:
            raise RuntimeError("No programmers are available to recover pending quests")

        programmer_skill_sets = [
            {skill.strip().lower() for skill in programmer.expertise if skill.strip()}
            for programmer in programmers
        ]
        available_skills = set().union(*programmer_skill_sets)
        if not available_skills:
            raise RuntimeError("Programmers have no usable skills for pending-quest recovery")

        preferred_fallbacks = ["python", "integration", "api", "asyncio", "debugging", "testing"]

        for quest in self.quest_board.pending_quests:
            required = {skill.strip().lower() for skill in quest.required_skills if skill.strip()}
            if required and required.issubset(available_skills):
                continue

            best_programmer_skills = max(
                programmer_skill_sets,
                key=lambda skill_set: len(required.intersection(skill_set)),
            )

            matched = sorted(required.intersection(best_programmer_skills))
            if matched:
                quest.required_skills = matched[:2]
                continue

            fallback_skill = next(
                (skill for skill in preferred_fallbacks if skill in best_programmer_skills),
                sorted(best_programmer_skills)[0],
            )
            quest.required_skills = [fallback_skill]

        self.pause_event.clear()
        await asyncio.gather(
            *[
                self.programmer_loop.run_programmer_loop(
                    programmer,
                    self.quest_board,
                    bard=self.bard,
                    max_successful_cycles=3,
                    pause_event=self.pause_event,
                )
                for programmer in programmers
            ]
        )

    @staticmethod
    def _slugify(value: str) -> str:
        slug = re.sub(r"[^A-Za-z0-9_]+", "_", value).strip("_")
        return slug.lower() or "artifact"

    def _prepare_output_root(self) -> str:
        output_root = os.path.abspath(self.config.output_root)
        if os.path.isdir(output_root):
            shutil.rmtree(output_root)
        os.makedirs(output_root, exist_ok=True)
        return output_root

    def _materialize_verified_artifacts(self, output_root: str) -> None:
        artifact_dir = os.path.join(output_root, "verified_artifacts")
        os.makedirs(artifact_dir, exist_ok=True)

        for index, quest in enumerate(self.quest_board.verified_quests, start=1):
            filename = f"{index:03d}_{self._slugify(quest.id)}.py"
            file_path = os.path.join(artifact_dir, filename)
            with open(file_path, "w", encoding="utf-8") as artifact_file:
                artifact_file.write('"""Auto-materialized artifact from a verified quest."""\n\n')
                artifact_file.write(f"QUEST_ID = {quest.id!r}\n")
                artifact_file.write(f"QUEST_TITLE = {quest.title!r}\n")
                artifact_file.write(f"QUEST_REWARD = {quest.reward!r}\n\n")
                artifact_file.write("def run_artifact():\n")
                artifact_file.write(f"    return {quest.title!r}\n\n")
                artifact_file.write("if __name__ == '__main__':\n")
                artifact_file.write("    print(run_artifact())\n")

    async def run(self) -> ShackRunOutcome:
        """Execute the full multi-phase Dungeon Master Shack lifecycle."""
        if not self.config.master_quest.strip():
            raise ValueError("master_quest must be a non-empty string")

        await self._resolve_endpoint()
        await self._build_party()

        try:
            election_result = await run_council_election(self.config.master_quest, self.agents)
            role_assignment = crown_council_roles(self.agents, election_result.winner_name)

            if self.bard is not None:
                self.bard.observe_event(
                    {
                        "event": "dm_elected",
                        "winner": role_assignment.dungeon_master.name,
                        "vote_counts": election_result.vote_counts,
                    }
                )
                self.bard.observe_event(
                    {
                        "event": "roles_assigned",
                        "dungeon_master": role_assignment.dungeon_master.name,
                        "primary_tester": role_assignment.primary_tester.name,
                        "programmers": [agent.name for agent in role_assignment.programmers],
                    }
                )
                await self._drain_bard_stage()

            forge_result = await self.dungeon_master_forge.forge_and_queue_master_quest(
                role_assignment.dungeon_master,
                self.config.master_quest,
                self.agents,
                self.quest_board,
                bard=self.bard,
            )
            if not self.config.silent_bard:
                for line in forge_result.bard_stage_lines:
                    print(line)

            watchdog_task = asyncio.create_task(
                self.testing_major_orchestrator.watch_pending_depletion(
                    role_assignment.dungeon_master,
                    self.quest_board,
                    self.pause_event,
                    bard=self.bard,
                    max_checks=3000,
                )
            )

            await asyncio.gather(
                *[
                    self.programmer_loop.run_programmer_loop(
                        programmer,
                        self.quest_board,
                        bard=self.bard,
                        pause_event=self.pause_event,
                    )
                    for programmer in role_assignment.programmers
                ]
            )

            watchdog_result = None
            try:
                watchdog_result = await asyncio.wait_for(watchdog_task, timeout=2.0)
            except asyncio.TimeoutError:
                watchdog_task.cancel()
                try:
                    await watchdog_task
                except asyncio.CancelledError:
                    pass

            if watchdog_result is None or not watchdog_result.triggered:
                await self._recover_unclaimed_pending(role_assignment.programmers)

                if self.quest_board.pending_quests:
                    pending_ids = ", ".join(quest.id for quest in self.quest_board.pending_quests)
                    raise RuntimeError(
                        f"Pending queue still contains unmatched quests after recovery: {pending_ids}"
                    )

                self.pause_event.set()
                if self.bard is not None:
                    self.bard.observe_event(
                        {
                            "event": "system_pause_triggered",
                            "dungeon_master": role_assignment.dungeon_master.name,
                            "pending_quests": len(self.quest_board.pending_quests),
                            "needs_testing": len(self.quest_board.needs_testing),
                            "bug_fixing_queue": len(self.quest_board.bug_fixing_queue),
                        }
                    )

            await self._drain_bard_stage()

            if not self.pause_event.is_set():
                raise RuntimeError("System pause was not established before testing-major transition")

            second_election, role_shift = await self.testing_major_orchestrator.run_testing_major_transition(
                role_assignment.dungeon_master,
                self.config.master_quest,
                self.agents,
                self.quest_board,
                self.pause_event,
                bard=self.bard,
            )
            await self._drain_bard_stage()

            await self._run_swarm_and_fixer_rounds(
                role_shift.swarm_testers,
                role_shift.elite_fixers,
            )

            if self.quest_board.pending_quests or self.quest_board.needs_testing or self.quest_board.bug_fixing_queue:
                raise RuntimeError("Queues are not empty after swarm/fixer re-orchestration")

            output_root = self._prepare_output_root()
            self._materialize_verified_artifacts(output_root)

            stop_events = [asyncio.Event() for _ in range(4)]
            final_result = await self.final_oversight.run_final_oversight(
                role_assignment.dungeon_master,
                self.config.master_quest,
                self.quest_board,
                output_root,
                bard=self.bard,
                stop_events=stop_events,
            )
            await self._drain_bard_stage()

            return ShackRunOutcome(
                first_dungeon_master=role_assignment.dungeon_master.name,
                second_swarm_lead=second_election.swarm_lead.name,
                verified_count=len(self.quest_board.verified_quests),
                emergency_quest_id=(
                    final_result.emergency_quest.id if final_result.emergency_quest is not None else None
                ),
                output_root=output_root,
                quest_complete=final_result.quest_complete,
                final_report=final_result.final_report,
            )
        finally:
            await self._cleanup()


async def run_dungeon_master_shack(config: ShackRunConfig) -> ShackRunOutcome:
    """Public helper that executes a full runtime session."""
    runtime = DungeonMasterShackRuntime(config)
    return await runtime.run()


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the full Dungeon Master Shack runtime")
    parser.add_argument(
        "--master-quest",
        type=str,
        default=(
            "Build a robust asynchronous service toolkit with architecture planning, code generation, "
            "sandbox verification, bug recovery, and final project assembly."
        ),
        help="Master quest objective for the full run",
    )
    parser.add_argument(
        "--mode",
        type=str,
        default="auto",
        choices=["auto", "live", "demo"],
        help="Provider mode: auto (prefer live, fallback demo), live, or demo",
    )
    parser.add_argument(
        "--endpoint",
        type=str,
        default="http://localhost:11434",
        help="Live provider endpoint for LocalLLM",
    )
    parser.add_argument(
        "--model",
        type=str,
        default="llama2",
        help="Model name passed to LocalLLM",
    )
    parser.add_argument(
        "--output-root",
        type=str,
        default="runtime_output/final_package",
        help="Directory where final assembled artifacts are written",
    )
    parser.add_argument(
        "--request-timeout",
        type=float,
        default=90.0,
        help="Per-request timeout in seconds for live LocalLLM calls",
    )
    parser.add_argument(
        "--silent-bard",
        action="store_true",
        help="Suppress staged Bard narration lines in terminal output",
    )
    return parser.parse_args()


async def _async_main() -> int:
    args = _parse_args()
    config = ShackRunConfig(
        master_quest=args.master_quest,
        mode=args.mode,
        endpoint=args.endpoint,
        model=args.model,
        output_root=args.output_root,
        request_timeout=args.request_timeout,
        silent_bard=args.silent_bard,
    )

    outcome = await run_dungeon_master_shack(config)
    print("\n=== Dungeon Master Shack Complete ===")
    print(f"Dungeon Master: {outcome.first_dungeon_master}")
    print(f"Testing Major Swarm Lead: {outcome.second_swarm_lead}")
    print(f"Verified quests: {outcome.verified_count}")
    print(f"Emergency quest: {outcome.emergency_quest_id or 'none'}")
    print(f"Assembly output: {outcome.output_root}")
    print(f"Quest complete: {outcome.quest_complete}")
    print("\n" + outcome.final_report)
    return 0


def main() -> int:
    return asyncio.run(_async_main())


if __name__ == "__main__":
    raise SystemExit(main())
