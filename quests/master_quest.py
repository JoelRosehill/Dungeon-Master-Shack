"""Dungeon Master forge utilities for blueprinting and task shattering."""

import asyncio
import os
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Sequence
from uuid import uuid4

from entities.agent import Agent
from entities.models import Quest
from entities.the_bard import TheBard
from shack.quest_board import QuestBoard


@dataclass(frozen=True)
class ForgedQuestDraft:
    """Validated draft payload returned by the DM shattering prompt."""

    title: str
    description: str
    required_skills: tuple[str, ...]
    complexity: int


@dataclass(frozen=True)
class DungeonMasterForgeResult:
    """End-to-end forge output after quest generation and queue publishing."""

    architecture_plan: str
    drafts: tuple[ForgedQuestDraft, ...]
    forged_quests: tuple[Quest, ...]
    queued_count: int
    bard_stage_lines: tuple[str, ...]


class DungeonMasterForge:
    """Cognitive forge for converting a master quest into board-ready atomic quests."""

    MIN_COMPLEXITY = 1
    MAX_COMPLEXITY = 10

    def __init__(
        self,
        minimum_tasks: int = 3,
        maximum_tasks: int = 12,
        quest_expiration_days: int = 7,
    ):
        if minimum_tasks <= 0:
            raise ValueError("minimum_tasks must be greater than 0")
        if maximum_tasks < minimum_tasks:
            raise ValueError("maximum_tasks must be greater than or equal to minimum_tasks")
        if quest_expiration_days <= 0:
            raise ValueError("quest_expiration_days must be greater than 0")

        self.minimum_tasks = minimum_tasks
        self.maximum_tasks = maximum_tasks
        self.quest_expiration_days = quest_expiration_days

    @staticmethod
    def _normalize_master_quest(master_quest: str) -> str:
        if not isinstance(master_quest, str) or not master_quest.strip():
            raise ValueError("Master quest must be a non-empty string")
        return master_quest.strip()

    @staticmethod
    def _active_team_members(agents: Sequence[Agent]) -> list[Agent]:
        if not isinstance(agents, Sequence):
            raise ValueError("Agents must be provided as a sequence")

        active_agents: list[Agent] = []
        seen_names: set[str] = set()

        for agent in agents:
            if not isinstance(agent, Agent):
                raise ValueError("Each team member must be an Agent instance")
            if not agent.in_council or agent.banished:
                continue

            normalized_name = agent.name.strip()
            if normalized_name.lower() in seen_names:
                raise ValueError("Active team member names must be unique")

            seen_names.add(normalized_name.lower())
            active_agents.append(agent)

        if not active_agents:
            raise ValueError("At least one active council member is required")

        return active_agents

    @staticmethod
    def _assert_dungeon_master(dm_agent: Agent) -> None:
        if not isinstance(dm_agent, Agent):
            raise ValueError("Dungeon Master must be an Agent instance")
        if not dm_agent.is_dm:
            raise ValueError("Only the crowned Dungeon Master can run the forge")
        if not dm_agent.in_council or dm_agent.banished:
            raise ValueError("Dungeon Master must be an active council member")

    def build_team_skill_matrix(self, agents: Sequence[Agent]) -> str:
        """Format active team roles and expertise for DM planning prompts."""
        active_agents = self._active_team_members(agents)

        lines = ["Team Skill Matrix", "================="]
        for index, agent in enumerate(active_agents, start=1):
            expertise = ", ".join(skill.strip() for skill in agent.expertise if skill.strip())
            lines.append(
                f"{index}. {agent.name} | Role: {agent.role_label()} | Expertise: {expertise}"
            )
        return "\n".join(lines)

    def build_blueprint_analysis_prompt(
        self,
        master_quest: str,
        agents: Sequence[Agent],
    ) -> str:
        """Build the DM's architecture planning prompt before task shattering."""
        normalized_master_quest = self._normalize_master_quest(master_quest)
        team_skill_matrix = self.build_team_skill_matrix(agents)

        return (
            "Blueprint Analysis Task\n"
            "You are the Dungeon Master responsible for architecture planning before task generation.\n"
            "Analyze the master quest and available team skills, then produce a practical implementation blueprint.\n"
            "Your blueprint must include:\n"
            "1) A concrete folder/file map\n"
            "2) Dependency order between key components\n"
            "3) A short risk list for likely blockers\n"
            "Do not output implementation tasks yet; only output the architecture plan.\n\n"
            "Master Quest:\n"
            f"{normalized_master_quest}\n\n"
            f"{team_skill_matrix}"
        )

    def build_task_shattering_prompt(
        self,
        master_quest: str,
        architecture_plan: str,
        agents: Sequence[Agent],
    ) -> str:
        """Build the prompt that forces DM output into atomic JSON tasks."""
        normalized_master_quest = self._normalize_master_quest(master_quest)
        normalized_plan = architecture_plan.strip()
        if not normalized_plan:
            raise ValueError("Architecture plan must be a non-empty string")

        team_skill_matrix = self.build_team_skill_matrix(agents)

        return (
            "Task Shattering Instructions\n"
            "Break the architecture plan into atomic, independent implementation quests.\n"
            "Each quest must be small enough for one programmer to complete without waiting on unfinished files.\n"
            "Return valid JSON only using this schema:\n"
            "{\"tasks\": [\n"
            "  {\"title\": \"...\", \"description\": \"...\", \"required_skills\": [\"...\"], \"complexity\": 1-10}\n"
            "]}\n"
            f"Generate between {self.minimum_tasks} and {self.maximum_tasks} tasks.\n"
            "Complexity must be an integer between 1 and 10.\n"
            "Each task must include non-empty title, description, and required_skills.\n"
            "Do not include markdown or explanatory prose.\n\n"
            "Master Quest:\n"
            f"{normalized_master_quest}\n\n"
            "Architecture Plan:\n"
            f"{normalized_plan}\n\n"
            f"{team_skill_matrix}"
        )

    @staticmethod
    def _normalize_generation_error(response_payload: dict[str, Any]) -> RuntimeError:
        message = response_payload.get("message", "Unknown LocalLLM generation failure")
        return RuntimeError(f"Dungeon Master forge generation failed: {message}")

    async def generate_architecture_blueprint(
        self,
        dm_agent: Agent,
        master_quest: str,
        agents: Sequence[Agent],
        temperature: float = 0.2,
        max_tokens: int = 1200,
    ) -> str:
        """Use the DM brain prompt to produce an architecture blueprint."""
        self._assert_dungeon_master(dm_agent)
        prompt = self.build_blueprint_analysis_prompt(master_quest, agents)

        response = await dm_agent.generate(
            prompt,
            temperature=temperature,
            max_tokens=max_tokens,
            json_format=False,
        )

        if isinstance(response, dict) and response.get("success") is False:
            raise self._normalize_generation_error(response)
        if not isinstance(response, str) or not response.strip():
            raise ValueError("Dungeon Master blueprint response must be a non-empty string")

        return response.strip()

    @staticmethod
    def _extract_task_payloads(response_payload: dict[str, Any] | list[Any]) -> list[dict[str, Any]]:
        if isinstance(response_payload, list):
            tasks = response_payload
        elif isinstance(response_payload, dict):
            if response_payload.get("success") is False:
                raise DungeonMasterForge._normalize_generation_error(response_payload)
            if "tasks" in response_payload:
                tasks = response_payload["tasks"]
            elif "quests" in response_payload:
                tasks = response_payload["quests"]
            else:
                raise ValueError("Shattering response must include a 'tasks' array")
        else:
            raise ValueError("Shattering response must be a JSON object or array")

        if not isinstance(tasks, list) or not tasks:
            raise ValueError("Shattering response must include at least one task")

        normalized_tasks: list[dict[str, Any]] = []
        for task_payload in tasks:
            if not isinstance(task_payload, dict):
                raise ValueError("Each shattered task must be a JSON object")
            normalized_tasks.append(task_payload)

        return normalized_tasks

    @staticmethod
    def _normalize_required_skills(skills_payload: Any) -> tuple[str, ...]:
        if not isinstance(skills_payload, list):
            raise ValueError("Task required_skills must be a list")

        normalized_skills: list[str] = []
        seen_skills: set[str] = set()
        for skill in skills_payload:
            if not isinstance(skill, str):
                raise ValueError("Task required_skills must only contain strings")
            normalized_skill = skill.strip()
            if not normalized_skill:
                continue

            lookup_key = normalized_skill.lower()
            if lookup_key in seen_skills:
                continue

            seen_skills.add(lookup_key)
            normalized_skills.append(normalized_skill)

        if not normalized_skills:
            raise ValueError("Task required_skills must include at least one non-empty skill")

        return tuple(normalized_skills)

    def _build_draft(self, task_payload: dict[str, Any]) -> ForgedQuestDraft:
        title = task_payload.get("title")
        description = task_payload.get("description")
        complexity = task_payload.get("complexity")

        if not isinstance(title, str) or not title.strip():
            raise ValueError("Task title must be a non-empty string")
        if not isinstance(description, str) or not description.strip():
            raise ValueError("Task description must be a non-empty string")

        if isinstance(complexity, bool):
            raise ValueError("Task complexity must be an integer between 1 and 10")

        normalized_complexity: int | None = None
        if isinstance(complexity, (int, float)) and float(complexity).is_integer():
            normalized_complexity = int(complexity)
        elif isinstance(complexity, str) and complexity.strip().isdigit():
            normalized_complexity = int(complexity.strip())

        if normalized_complexity is None:
            raise ValueError("Task complexity must be an integer between 1 and 10")
        if not self.MIN_COMPLEXITY <= normalized_complexity <= self.MAX_COMPLEXITY:
            raise ValueError("Task complexity must be between 1 and 10")

        required_skills = self._normalize_required_skills(task_payload.get("required_skills"))

        return ForgedQuestDraft(
            title=title.strip(),
            description=description.strip(),
            required_skills=required_skills,
            complexity=normalized_complexity,
        )

    async def shatter_master_quest(
        self,
        dm_agent: Agent,
        master_quest: str,
        architecture_plan: str,
        agents: Sequence[Agent],
        temperature: float = 0.2,
        max_tokens: int = 2200,
    ) -> tuple[ForgedQuestDraft, ...]:
        """Generate atomic quest drafts from the architecture plan."""
        self._assert_dungeon_master(dm_agent)
        prompt = self.build_task_shattering_prompt(master_quest, architecture_plan, agents)

        response = await dm_agent.generate(
            prompt,
            temperature=temperature,
            max_tokens=max_tokens,
            json_format=True,
        )

        task_payloads = self._extract_task_payloads(response)
        if len(task_payloads) < self.minimum_tasks:
            raise ValueError(
                f"Shattering produced {len(task_payloads)} tasks, below minimum {self.minimum_tasks}"
            )
        if len(task_payloads) > self.maximum_tasks:
            raise ValueError(
                f"Shattering produced {len(task_payloads)} tasks, above maximum {self.maximum_tasks}"
            )

        drafts = tuple(self._build_draft(task_payload) for task_payload in task_payloads)

        seen_titles: set[str] = set()
        for draft in drafts:
            lookup_key = draft.title.lower()
            if lookup_key in seen_titles:
                raise ValueError("Shattering output must not contain duplicate task titles")
            seen_titles.add(lookup_key)

        return drafts

    def calculate_reward(self, complexity: int) -> float:
        """Calculate a balanced coin reward from complexity score (1-10)."""
        if not isinstance(complexity, int):
            raise ValueError("Complexity must be an integer between 1 and 10")
        if not self.MIN_COMPLEXITY <= complexity <= self.MAX_COMPLEXITY:
            raise ValueError("Complexity must be between 1 and 10")

        reward = 1.0 + (complexity * 0.6) + (complexity * complexity * 0.05)
        return round(reward, 2)

    @staticmethod
    def _difficulty_from_complexity(complexity: int) -> int:
        return min(5, max(1, (complexity + 1) // 2))

    def build_quests_from_drafts(
        self,
        dm_agent: Agent,
        drafts: Sequence[ForgedQuestDraft],
    ) -> tuple[Quest, ...]:
        """Convert validated drafts into strict Pydantic Quest objects."""
        self._assert_dungeon_master(dm_agent)
        if not isinstance(drafts, Sequence) or not drafts:
            raise ValueError("Forge drafts must be a non-empty sequence")

        expires_at = datetime.utcnow() + timedelta(days=self.quest_expiration_days)
        forged_quests: list[Quest] = []

        for index, draft in enumerate(drafts, start=1):
            if not isinstance(draft, ForgedQuestDraft):
                raise ValueError("Each draft must be a ForgedQuestDraft")

            reward = self.calculate_reward(draft.complexity)
            quest = Quest(
                id=f"forge_{index:03d}_{uuid4().hex[:8]}",
                title=draft.title,
                description=draft.description,
                reward=reward,
                required_skills=list(draft.required_skills),
                difficulty=self._difficulty_from_complexity(draft.complexity),
                max_participants=1,
                expires_at=expires_at,
                created_by=dm_agent.name,
            )
            forged_quests.append(quest)

        return tuple(forged_quests)

    @staticmethod
    def validate_forged_quests(quests: Sequence[Quest]) -> None:
        """Safety gate ensuring title, description, and reward are valid before queueing."""
        if not isinstance(quests, Sequence) or not quests:
            raise ValueError("Forge validation requires at least one quest")

        seen_ids: set[str] = set()
        for quest in quests:
            if not isinstance(quest, Quest):
                raise ValueError("All forged items must be Quest objects")

            if not quest.title.strip():
                raise ValueError("Forged quest must include a non-empty title")
            if not quest.description.strip():
                raise ValueError("Forged quest must include a non-empty description")
            if quest.reward <= 0:
                raise ValueError("Forged quest must include a positive coin reward")

            quest_id = quest.id.strip()
            if quest_id in seen_ids:
                raise ValueError("Forged quest IDs must be unique")
            seen_ids.add(quest_id)

    async def push_forged_quests_to_board(
        self,
        quest_board: QuestBoard,
        quests: Sequence[Quest],
    ) -> int:
        """Push forged quests into pending_quests queue under board locking."""
        if not isinstance(quest_board, QuestBoard):
            raise ValueError("quest_board must be a QuestBoard instance")

        self.validate_forged_quests(quests)

        for quest in quests:
            await quest_board.push_quest("pending_quests", quest)

        return len(quest_board.pending_quests)

    async def _announce_roadmap(
        self,
        bard: TheBard,
        dm_agent: Agent,
        master_quest: str,
        architecture_plan: str,
        forged_quests: Sequence[Quest],
        queued_count: int,
    ) -> tuple[str, ...]:
        blueprint_event = {
            "event": "dm_blueprint_forged",
            "dungeon_master": dm_agent.name,
            "master_quest": master_quest,
            "task_count": len(forged_quests),
            "blueprint_summary": architecture_plan,
        }
        roadmap_event = {
            "event": "dm_roadmap_forged",
            "dungeon_master": dm_agent.name,
            "task_count": len(forged_quests),
            "pending_queue_size": queued_count,
            "roadmap": [
                {
                    "id": quest.id,
                    "title": quest.title,
                    "reward": quest.reward,
                    "required_skills": quest.required_skills,
                }
                for quest in forged_quests
            ],
        }

        bard.observe_event(blueprint_event)
        first_line = await bard.stage_next_observed_event()

        bard.observe_event(roadmap_event)
        second_line = await bard.stage_next_observed_event()
        return (first_line, second_line)

    async def forge_and_queue_master_quest(
        self,
        dm_agent: Agent,
        master_quest: str,
        agents: Sequence[Agent],
        quest_board: QuestBoard,
        bard: TheBard | None = None,
    ) -> DungeonMasterForgeResult:
        """Run blueprinting, shattering, pricing, validation, and board publishing as one flow."""
        normalized_master_quest = self._normalize_master_quest(master_quest)

        architecture_plan = await self.generate_architecture_blueprint(
            dm_agent,
            normalized_master_quest,
            agents,
        )
        drafts = await self.shatter_master_quest(
            dm_agent,
            normalized_master_quest,
            architecture_plan,
            agents,
        )
        forged_quests = self.build_quests_from_drafts(dm_agent, drafts)
        self.validate_forged_quests(forged_quests)
        queued_count = await self.push_forged_quests_to_board(quest_board, forged_quests)

        bard_stage_lines: tuple[str, ...] = ()
        if bard is not None:
            bard_stage_lines = await self._announce_roadmap(
                bard,
                dm_agent,
                normalized_master_quest,
                architecture_plan,
                forged_quests,
                queued_count,
            )

        return DungeonMasterForgeResult(
            architecture_plan=architecture_plan,
            drafts=drafts,
            forged_quests=forged_quests,
            queued_count=queued_count,
            bard_stage_lines=bard_stage_lines,
        )


@dataclass(frozen=True)
class ArchiveFileSnapshot:
    """Single scanned file record from the final project archive map."""

    path: str
    content: str
    size_bytes: int
    truncated: bool


@dataclass(frozen=True)
class GrandArchiveScan:
    """Recursive project scan payload used for final oversight analysis."""

    project_root: str
    file_tree: tuple[str, ...]
    file_snapshots: tuple[ArchiveFileSnapshot, ...]
    verified_file_map: dict[str, tuple[str, ...]]


@dataclass(frozen=True)
class EmergencyQuestDraft:
    """Validated emergency quest draft produced by logical hole detection."""

    title: str
    description: str
    required_skills: tuple[str, ...]
    complexity: int


@dataclass(frozen=True)
class OversightAuditResult:
    """Logical gap audit verdict for final oversight."""

    status: str
    summary: str
    missing_links: tuple[str, ...]
    emergency_draft: EmergencyQuestDraft | None


@dataclass(frozen=True)
class FinalAssemblyResult:
    """Rendered final assembly artifacts written by the Dungeon Master."""

    readme_path: str
    entrypoint_path: str
    readme_content: str
    entrypoint_content: str


@dataclass(frozen=True)
class FinalOversightResult:
    """Complete output of the DM final oversight phase."""

    archive_scan: GrandArchiveScan
    audit_result: OversightAuditResult
    emergency_quest: Quest | None
    assembly_result: FinalAssemblyResult | None
    quest_complete: bool
    shutdown_signals: int
    final_report: str
    bard_stage_lines: tuple[str, ...]


class DungeonMasterFinalOversight:
    """Final DM review, emergency quest forging, and project sign-off orchestration."""

    AUDIT_STATUS_READY = "ready"
    AUDIT_STATUS_GAP_FOUND = "gap_found"
    DEFAULT_TEXT_EXTENSIONS = {
        ".py",
        ".md",
        ".txt",
        ".json",
        ".toml",
        ".yaml",
        ".yml",
        ".ini",
        ".cfg",
        ".csv",
        ".html",
        ".css",
        ".js",
        ".ts",
        ".tsx",
        ".jsx",
        ".sh",
    }
    IGNORED_DIRECTORIES = {
        ".git",
        "__pycache__",
        ".venv",
        "venv",
        ".mypy_cache",
        ".pytest_cache",
        ".idea",
        ".vscode",
    }
    FILE_REFERENCE_PATTERN = re.compile(r"([A-Za-z0-9_./-]+\.[A-Za-z0-9_]+)")

    def __init__(
        self,
        max_file_bytes: int = 20000,
        max_prompt_files: int = 18,
        emergency_expiration_days: int = 3,
    ):
        if max_file_bytes <= 0:
            raise ValueError("max_file_bytes must be greater than 0")
        if max_prompt_files <= 0:
            raise ValueError("max_prompt_files must be greater than 0")
        if emergency_expiration_days <= 0:
            raise ValueError("emergency_expiration_days must be greater than 0")

        self.max_file_bytes = max_file_bytes
        self.max_prompt_files = max_prompt_files
        self.emergency_expiration_days = emergency_expiration_days

    @staticmethod
    def _assert_dungeon_master(dm_agent: Agent) -> None:
        if not isinstance(dm_agent, Agent):
            raise ValueError("Dungeon Master must be an Agent instance")
        if not dm_agent.is_dm:
            raise ValueError("Only the crowned Dungeon Master can run final oversight")
        if not dm_agent.in_council or dm_agent.banished:
            raise ValueError("Dungeon Master must be active and non-banished")

    @staticmethod
    def _normalize_master_quest(master_quest: str) -> str:
        if not isinstance(master_quest, str) or not master_quest.strip():
            raise ValueError("Master quest must be a non-empty string")
        return master_quest.strip()

    @staticmethod
    def _normalize_project_root(project_root: str) -> str:
        if not isinstance(project_root, str) or not project_root.strip():
            raise ValueError("project_root must be a non-empty string")

        normalized_root = os.path.abspath(project_root)
        if not os.path.isdir(normalized_root):
            raise ValueError("project_root must point to an existing directory")
        return normalized_root

    @staticmethod
    def _assert_final_queue_state(quest_board: QuestBoard) -> None:
        if not isinstance(quest_board, QuestBoard):
            raise ValueError("quest_board must be a QuestBoard instance")
        if quest_board.pending_quests:
            raise ValueError("Final oversight requires pending_quests to be empty")
        if quest_board.needs_testing:
            raise ValueError("Final oversight requires needs_testing to be empty")
        if quest_board.bug_fixing_queue:
            raise ValueError("Final oversight requires bug_fixing_queue to be empty")

    def _is_text_snapshot_candidate(self, file_path: str) -> bool:
        extension = os.path.splitext(file_path)[1].lower()
        return extension in self.DEFAULT_TEXT_EXTENSIONS

    @staticmethod
    def _normalize_relative_path(path_value: str) -> str:
        normalized = path_value.replace("\\", "/").strip().strip(".,:;`\"'")
        if normalized.startswith("./"):
            normalized = normalized[2:]
        return normalized

    def _read_file_snapshot(self, file_path: str, relative_path: str) -> ArchiveFileSnapshot:
        with open(file_path, "rb") as source_file:
            raw_bytes = source_file.read(self.max_file_bytes + 1)

        truncated = len(raw_bytes) > self.max_file_bytes
        if truncated:
            raw_bytes = raw_bytes[: self.max_file_bytes]

        content = raw_bytes.decode("utf-8", errors="replace")
        size_bytes = os.path.getsize(file_path)
        return ArchiveFileSnapshot(
            path=relative_path,
            content=content,
            size_bytes=size_bytes,
            truncated=truncated,
        )

    def _walk_archive(
        self,
        project_root: str,
    ) -> tuple[list[str], list[ArchiveFileSnapshot]]:
        file_tree: list[str] = []
        snapshots: list[ArchiveFileSnapshot] = []

        for root, directories, files in os.walk(project_root):
            directories[:] = sorted(
                directory
                for directory in directories
                if directory not in self.IGNORED_DIRECTORIES
            )

            for filename in sorted(files):
                if filename.startswith("."):
                    continue

                absolute_path = os.path.join(root, filename)
                relative_path = os.path.relpath(absolute_path, project_root).replace(os.sep, "/")
                file_tree.append(relative_path)

                if self._is_text_snapshot_candidate(absolute_path):
                    snapshots.append(self._read_file_snapshot(absolute_path, relative_path))

        return file_tree, snapshots

    def _extract_file_references(self, text_value: str) -> set[str]:
        references: set[str] = set()
        for raw_reference in self.FILE_REFERENCE_PATTERN.findall(text_value):
            normalized_reference = self._normalize_relative_path(raw_reference)
            if not normalized_reference or ".." in normalized_reference:
                continue
            references.add(normalized_reference)
        return references

    def _map_verified_file_paths(
        self,
        verified_quests: Sequence[Quest],
        file_tree: Sequence[str],
    ) -> dict[str, tuple[str, ...]]:
        file_set = set(file_tree)
        verified_file_map: dict[str, tuple[str, ...]] = {}

        for quest in verified_quests:
            if not isinstance(quest, Quest):
                raise ValueError("verified_quests must contain Quest objects")

            references = self._extract_file_references(f"{quest.title}\n{quest.description}")
            existing_refs = tuple(sorted(reference for reference in references if reference in file_set))
            verified_file_map[quest.id] = existing_refs

        return verified_file_map

    def scan_grand_archive(
        self,
        project_root: str,
        verified_quests: Sequence[Quest],
    ) -> GrandArchiveScan:
        """Scan the project tree and collect content snapshots for DM review."""
        normalized_root = self._normalize_project_root(project_root)
        if not isinstance(verified_quests, Sequence):
            raise ValueError("verified_quests must be provided as a sequence")

        file_tree, snapshots = self._walk_archive(normalized_root)
        verified_file_map = self._map_verified_file_paths(verified_quests, file_tree)

        return GrandArchiveScan(
            project_root=normalized_root,
            file_tree=tuple(file_tree),
            file_snapshots=tuple(snapshots),
            verified_file_map=verified_file_map,
        )

    @staticmethod
    def _truncate(text_value: str, max_length: int) -> str:
        if len(text_value) <= max_length:
            return text_value
        return f"{text_value[: max_length - 3]}..."

    def _render_verified_summary(
        self,
        verified_quests: Sequence[Quest],
        archive_scan: GrandArchiveScan,
    ) -> str:
        if not verified_quests:
            return "No verified quests are available yet."

        lines: list[str] = []
        for quest in verified_quests:
            mapped_files = archive_scan.verified_file_map.get(quest.id, ())
            mapped_line = ", ".join(mapped_files) if mapped_files else "<no explicit file references>"
            lines.append(
                f"- {quest.id}: {quest.title} | reward={quest.reward} | files={mapped_line}"
            )
        return "\n".join(lines)

    def _render_snapshot_block(self, archive_scan: GrandArchiveScan) -> str:
        if not archive_scan.file_snapshots:
            return "No text snapshots were collected from the archive."

        blocks: list[str] = []
        for snapshot in archive_scan.file_snapshots[: self.max_prompt_files]:
            truncated_marker = " (truncated)" if snapshot.truncated else ""
            content_preview = self._truncate(snapshot.content, 1200)
            blocks.append(
                f"File: {snapshot.path} | bytes={snapshot.size_bytes}{truncated_marker}\n"
                f"{content_preview}"
            )

        return "\n\n".join(blocks)

    def build_logical_hole_prompt(
        self,
        master_quest: str,
        archive_scan: GrandArchiveScan,
        verified_quests: Sequence[Quest],
    ) -> str:
        """Build the final architectural audit prompt for logical hole detection."""
        normalized_master_quest = self._normalize_master_quest(master_quest)

        file_tree_lines = "\n".join(f"- {path}" for path in archive_scan.file_tree)
        if not file_tree_lines:
            file_tree_lines = "- <empty project tree>"

        verified_summary = self._render_verified_summary(verified_quests, archive_scan)
        snapshot_block = self._render_snapshot_block(archive_scan)

        return (
            "Final Oversight Logical Audit\n"
            "You are the Dungeon Master performing the final architectural audit.\n"
            "Compare the complete archive against the original master quest and detect logical gaps.\n"
            "Return valid JSON only with this exact schema:\n"
            "{\n"
            '  "status": "ready|gap_found",\n'
            '  "summary": "<short assessment>",\n'
            '  "missing_links": ["<connection gap>", "..."],\n'
            '  "emergency_quest": null OR {"title": "...", "description": "...", "required_skills": ["..."], "complexity": 1-10}\n'
            "}\n"
            "Rules:\n"
            "- If any required architecture link is missing, status must be gap_found.\n"
            "- If status is gap_found, emergency_quest must be a non-null object.\n"
            "- If status is ready, emergency_quest must be null.\n"
            "- Do not include markdown or any additional keys.\n\n"
            "Master Quest:\n"
            f"{normalized_master_quest}\n\n"
            "Project File Tree:\n"
            f"{file_tree_lines}\n\n"
            "Verified Quest Summary:\n"
            f"{verified_summary}\n\n"
            "Project Code Snapshots:\n"
            f"{snapshot_block}"
        )

    @staticmethod
    def _normalize_generation_error(response_payload: dict[str, Any]) -> RuntimeError:
        message = response_payload.get("message", "Unknown LocalLLM generation failure")
        return RuntimeError(f"Dungeon Master final oversight generation failed: {message}")

    @staticmethod
    def _normalize_skills(required_skills: Any) -> tuple[str, ...]:
        if not isinstance(required_skills, list):
            raise ValueError("Emergency quest required_skills must be a list")

        normalized: list[str] = []
        seen: set[str] = set()
        for skill in required_skills:
            if not isinstance(skill, str):
                raise ValueError("Emergency quest required_skills must only contain strings")
            normalized_skill = skill.strip()
            if not normalized_skill:
                continue

            lookup_key = normalized_skill.lower()
            if lookup_key in seen:
                continue
            seen.add(lookup_key)
            normalized.append(normalized_skill)

        if not normalized:
            raise ValueError("Emergency quest required_skills must include at least one skill")

        return tuple(normalized)

    @classmethod
    def _parse_emergency_draft(cls, emergency_payload: Any) -> EmergencyQuestDraft:
        if not isinstance(emergency_payload, dict):
            raise ValueError("Emergency quest payload must be a JSON object")
        if set(emergency_payload.keys()) != {
            "title",
            "description",
            "required_skills",
            "complexity",
        }:
            raise ValueError(
                "Emergency quest payload must include title, description, required_skills, and complexity"
            )

        title = emergency_payload.get("title")
        description = emergency_payload.get("description")
        complexity = emergency_payload.get("complexity")
        if not isinstance(title, str) or not title.strip():
            raise ValueError("Emergency quest title must be a non-empty string")
        if not isinstance(description, str) or not description.strip():
            raise ValueError("Emergency quest description must be a non-empty string")

        if isinstance(complexity, bool):
            raise ValueError("Emergency quest complexity must be an integer between 1 and 10")

        normalized_complexity: int | None = None
        if isinstance(complexity, (int, float)) and float(complexity).is_integer():
            normalized_complexity = int(complexity)
        elif isinstance(complexity, str) and complexity.strip().isdigit():
            normalized_complexity = int(complexity.strip())

        if normalized_complexity is None or not 1 <= normalized_complexity <= 10:
            raise ValueError("Emergency quest complexity must be between 1 and 10")

        required_skills = cls._normalize_skills(emergency_payload.get("required_skills"))
        return EmergencyQuestDraft(
            title=title.strip(),
            description=description.strip(),
            required_skills=required_skills,
            complexity=normalized_complexity,
        )

    @classmethod
    def _parse_audit_response(cls, response_payload: dict[str, Any]) -> OversightAuditResult:
        if response_payload.get("success") is False:
            raise cls._normalize_generation_error(response_payload)

        if set(response_payload.keys()) != {
            "status",
            "summary",
            "missing_links",
            "emergency_quest",
        }:
            raise ValueError(
                "Final oversight audit response must include status, summary, missing_links, and emergency_quest"
            )

        status = response_payload.get("status")
        summary = response_payload.get("summary")
        missing_links_payload = response_payload.get("missing_links")
        emergency_payload = response_payload.get("emergency_quest")

        if not isinstance(status, str) or not status.strip():
            raise ValueError("Audit status must be a non-empty string")
        normalized_status = status.strip().lower()
        if normalized_status not in {cls.AUDIT_STATUS_READY, cls.AUDIT_STATUS_GAP_FOUND}:
            raise ValueError("Audit status must be 'ready' or 'gap_found'")

        if not isinstance(summary, str) or not summary.strip():
            raise ValueError("Audit summary must be a non-empty string")

        if not isinstance(missing_links_payload, list):
            raise ValueError("Audit missing_links must be an array")
        missing_links: list[str] = []
        for link in missing_links_payload:
            if not isinstance(link, str) or not link.strip():
                raise ValueError("Audit missing_links must contain non-empty strings")
            missing_links.append(link.strip())

        emergency_draft: EmergencyQuestDraft | None = None
        if normalized_status == cls.AUDIT_STATUS_GAP_FOUND:
            emergency_draft = cls._parse_emergency_draft(emergency_payload)
        elif emergency_payload is not None:
            raise ValueError("Audit emergency_quest must be null when status is 'ready'")

        return OversightAuditResult(
            status=normalized_status,
            summary=summary.strip(),
            missing_links=tuple(missing_links),
            emergency_draft=emergency_draft,
        )

    async def detect_logical_holes(
        self,
        dm_agent: Agent,
        master_quest: str,
        archive_scan: GrandArchiveScan,
        verified_quests: Sequence[Quest],
        temperature: float = 0.15,
        max_tokens: int = 1200,
    ) -> OversightAuditResult:
        """Audit the full project map and return readiness or emergency gap data."""
        self._assert_dungeon_master(dm_agent)
        prompt = self.build_logical_hole_prompt(master_quest, archive_scan, verified_quests)
        response = await dm_agent.generate(
            prompt,
            temperature=temperature,
            max_tokens=max_tokens,
            json_format=True,
        )
        if not isinstance(response, dict):
            raise ValueError("Final oversight audit response must be a JSON object")
        return self._parse_audit_response(response)

    @staticmethod
    def _difficulty_from_complexity(complexity: int) -> int:
        return min(5, max(1, (complexity + 1) // 2))

    def calculate_emergency_reward(
        self,
        complexity: int,
        verified_quests: Sequence[Quest],
    ) -> float:
        """Calculate a high-priority reward that forces immediate bug-fix attention."""
        if not isinstance(complexity, int) or not 1 <= complexity <= 10:
            raise ValueError("Emergency complexity must be between 1 and 10")

        baseline_reward = 10.0
        if verified_quests:
            baseline_reward = sum(quest.reward for quest in verified_quests) / len(verified_quests)

        reward = (baseline_reward * 2.5) + (complexity * 4.0) + (complexity * complexity * 0.35)
        return round(max(25.0, reward), 2)

    async def forge_emergency_quest(
        self,
        dm_agent: Agent,
        master_quest: str,
        audit_result: OversightAuditResult,
        quest_board: QuestBoard,
        verified_quests: Sequence[Quest],
    ) -> Quest:
        """Forge and queue a high-priority emergency quest when a logical hole is detected."""
        self._assert_dungeon_master(dm_agent)
        if not isinstance(quest_board, QuestBoard):
            raise ValueError("quest_board must be a QuestBoard instance")
        if audit_result.status != self.AUDIT_STATUS_GAP_FOUND or audit_result.emergency_draft is None:
            raise ValueError("Emergency quest forging requires a gap_found audit with a valid draft")

        draft = audit_result.emergency_draft
        missing_links_block = "\n".join(f"- {link}" for link in audit_result.missing_links)
        if not missing_links_block:
            missing_links_block = "- <no explicit links reported>"

        required_skills = list(draft.required_skills)
        for fallback_skill in ("integration", "debugging", "testing"):
            if fallback_skill not in required_skills:
                required_skills.append(fallback_skill)

        reward = self.calculate_emergency_reward(draft.complexity, verified_quests)
        emergency_quest = Quest(
            id=f"emergency_{uuid4().hex[:10]}",
            title=draft.title,
            description=(
                f"MASTER QUEST CONTEXT:\n{master_quest}\n\n"
                f"AUDIT SUMMARY:\n{audit_result.summary}\n\n"
                "LOGICAL GAPS:\n"
                f"{missing_links_block}\n\n"
                "EMERGENCY IMPLEMENTATION DIRECTIVE:\n"
                f"{draft.description}"
            ),
            reward=reward,
            required_skills=required_skills,
            difficulty=min(5, max(3, self._difficulty_from_complexity(draft.complexity))),
            max_participants=1,
            created_by=dm_agent.name,
            expires_at=datetime.now() + timedelta(days=self.emergency_expiration_days),
        )

        await quest_board.push_quest("bug_fixing_queue", emergency_quest)
        return emergency_quest

    def build_final_assembly_prompt(
        self,
        master_quest: str,
        archive_scan: GrandArchiveScan,
        verified_quests: Sequence[Quest],
    ) -> str:
        """Build prompt that asks DM to stitch final README and executable entrypoint."""
        normalized_master_quest = self._normalize_master_quest(master_quest)
        verified_summary = self._render_verified_summary(verified_quests, archive_scan)
        file_tree_lines = "\n".join(f"- {path}" for path in archive_scan.file_tree)
        if not file_tree_lines:
            file_tree_lines = "- <empty project tree>"

        return (
            "Final Assembly Task\n"
            "Generate the final project assembly artifacts now that all queues are clear.\n"
            "Return valid JSON only with this exact schema:\n"
            "{\n"
            '  "readme_markdown": "<final README markdown>",\n'
            '  "entrypoint_filename": "main.py",\n'
            '  "entrypoint_python": "<runnable entrypoint code>"\n'
            "}\n"
            "Rules:\n"
            "- readme_markdown must describe architecture, run instructions, and key modules.\n"
            "- entrypoint_python must be runnable Python code (no markdown).\n"
            "- entrypoint_filename must end with .py and stay within project root.\n"
            "- Do not include extra keys.\n\n"
            "Master Quest:\n"
            f"{normalized_master_quest}\n\n"
            "Verified Quest Summary:\n"
            f"{verified_summary}\n\n"
            "Project File Tree:\n"
            f"{file_tree_lines}"
        )

    @staticmethod
    def _validate_entrypoint_filename(entrypoint_filename: str) -> str:
        if not isinstance(entrypoint_filename, str) or not entrypoint_filename.strip():
            raise ValueError("entrypoint_filename must be a non-empty string")

        normalized_filename = entrypoint_filename.strip()
        if os.path.isabs(normalized_filename):
            raise ValueError("entrypoint_filename must be relative to project root")
        if ".." in normalized_filename:
            raise ValueError("entrypoint_filename cannot contain parent directory traversals")
        if not normalized_filename.endswith(".py"):
            raise ValueError("entrypoint_filename must end with .py")
        return normalized_filename

    @classmethod
    def _parse_assembly_response(cls, response_payload: dict[str, Any]) -> tuple[str, str, str]:
        if response_payload.get("success") is False:
            raise cls._normalize_generation_error(response_payload)

        if set(response_payload.keys()) != {
            "readme_markdown",
            "entrypoint_filename",
            "entrypoint_python",
        }:
            raise ValueError(
                "Final assembly response must include readme_markdown, entrypoint_filename, and entrypoint_python"
            )

        readme_markdown = response_payload.get("readme_markdown")
        entrypoint_filename = response_payload.get("entrypoint_filename")
        entrypoint_python = response_payload.get("entrypoint_python")

        if not isinstance(readme_markdown, str) or not readme_markdown.strip():
            raise ValueError("readme_markdown must be a non-empty string")
        if not isinstance(entrypoint_python, str) or not entrypoint_python.strip():
            raise ValueError("entrypoint_python must be a non-empty string")

        normalized_filename = cls._validate_entrypoint_filename(entrypoint_filename)
        return readme_markdown.strip(), normalized_filename, entrypoint_python.strip()

    @staticmethod
    def _fallback_assembly(
        master_quest: str,
        verified_quests: Sequence[Quest],
    ) -> tuple[str, str, str]:
        verified_titles = "\n".join(f"- {quest.title}" for quest in verified_quests)
        if not verified_titles:
            verified_titles = "- No verified quests were recorded."

        readme_markdown = (
            "# Final Assembly\n\n"
            "## Master Quest\n"
            f"{master_quest}\n\n"
            "## Verified Deliverables\n"
            f"{verified_titles}\n\n"
            "## Run\n"
            "```bash\npython3 main.py\n```\n"
        )
        entrypoint_python = (
            "def main():\n"
            "    print('Dungeon Master Shack: final assembly ready.')\n\n"
            "if __name__ == '__main__':\n"
            "    main()\n"
        )
        return readme_markdown, "main.py", entrypoint_python

    async def generate_final_assembly(
        self,
        dm_agent: Agent,
        master_quest: str,
        archive_scan: GrandArchiveScan,
        verified_quests: Sequence[Quest],
        project_root: str,
        allow_fallback: bool = True,
        temperature: float = 0.2,
        max_tokens: int = 2200,
    ) -> FinalAssemblyResult:
        """Generate and write final README plus runnable entrypoint artifacts."""
        self._assert_dungeon_master(dm_agent)
        normalized_root = self._normalize_project_root(project_root)
        prompt = self.build_final_assembly_prompt(master_quest, archive_scan, verified_quests)

        readme_markdown: str
        entrypoint_filename: str
        entrypoint_python: str

        try:
            response = await dm_agent.generate(
                prompt,
                temperature=temperature,
                max_tokens=max_tokens,
                json_format=True,
            )
            if not isinstance(response, dict):
                raise ValueError("Final assembly response must be a JSON object")
            readme_markdown, entrypoint_filename, entrypoint_python = self._parse_assembly_response(
                response
            )
        except Exception:
            if not allow_fallback:
                raise
            readme_markdown, entrypoint_filename, entrypoint_python = self._fallback_assembly(
                master_quest,
                verified_quests,
            )

        readme_path = os.path.join(normalized_root, "README.md")
        entrypoint_path = os.path.join(normalized_root, entrypoint_filename)

        os.makedirs(os.path.dirname(entrypoint_path) or normalized_root, exist_ok=True)
        with open(readme_path, "w", encoding="utf-8") as readme_file:
            readme_file.write(readme_markdown)
            readme_file.write("\n")

        with open(entrypoint_path, "w", encoding="utf-8") as entrypoint_file:
            entrypoint_file.write(entrypoint_python)
            entrypoint_file.write("\n")

        return FinalAssemblyResult(
            readme_path=readme_path,
            entrypoint_path=entrypoint_path,
            readme_content=readme_markdown,
            entrypoint_content=entrypoint_python,
        )

    @staticmethod
    def signal_shutdown(stop_events: Sequence[asyncio.Event] | None) -> int:
        """Gracefully signal active async loops to terminate."""
        if stop_events is None:
            return 0
        if not isinstance(stop_events, Sequence):
            raise ValueError("stop_events must be provided as a sequence")

        triggered = 0
        for stop_event in stop_events:
            if not isinstance(stop_event, asyncio.Event):
                raise ValueError("Each stop event must be an asyncio.Event")
            if not stop_event.is_set():
                stop_event.set()
            triggered += 1
        return triggered

    @staticmethod
    def build_final_report(
        master_quest: str,
        archive_scan: GrandArchiveScan,
        audit_result: OversightAuditResult,
        verified_quests: Sequence[Quest],
        emergency_quest: Quest | None,
        assembly_result: FinalAssemblyResult | None,
        shutdown_signals: int,
    ) -> str:
        """Create a concise DM report for Bard narration and terminal output."""
        budget_spent = round(sum(quest.reward for quest in verified_quests), 2)
        file_count = len(archive_scan.file_tree)
        verified_count = len(verified_quests)

        if emergency_quest is not None:
            outcome_line = (
                f"Emergency quest forged: {emergency_quest.id} (reward {emergency_quest.reward})."
            )
        else:
            outcome_line = "Quest Complete: all final audits passed and assembly artifacts are written."

        assembly_line = "No final assembly artifacts were written."
        if assembly_result is not None:
            assembly_line = (
                f"Assembly written to {assembly_result.readme_path} and {assembly_result.entrypoint_path}."
            )

        return (
            "Dungeon Master Final Oversight Report\n"
            f"Master quest: {master_quest}\n"
            f"Audit status: {audit_result.status}\n"
            f"Audit summary: {audit_result.summary}\n"
            f"Verified quest count: {verified_count}\n"
            f"Total verified reward budget: {budget_spent}\n"
            f"Project file count scanned: {file_count}\n"
            f"{outcome_line}\n"
            f"{assembly_line}\n"
            f"Shutdown signals sent: {shutdown_signals}"
        )

    async def _announce_event(
        self,
        bard: TheBard,
        event_payload: dict[str, Any],
    ) -> str:
        bard.observe_event(event_payload)
        return await bard.stage_next_observed_event()

    async def run_final_oversight(
        self,
        dm_agent: Agent,
        master_quest: str,
        quest_board: QuestBoard,
        project_root: str,
        bard: TheBard | None = None,
        stop_events: Sequence[asyncio.Event] | None = None,
    ) -> FinalOversightResult:
        """Run the complete final oversight phase, including emergency fallback and sign-off."""
        self._assert_dungeon_master(dm_agent)
        self._assert_final_queue_state(quest_board)
        normalized_master_quest = self._normalize_master_quest(master_quest)

        verified_quests = tuple(quest_board.verified_quests)
        archive_scan = self.scan_grand_archive(project_root, verified_quests)
        audit_result = await self.detect_logical_holes(
            dm_agent,
            normalized_master_quest,
            archive_scan,
            verified_quests,
        )

        bard_stage_lines: list[str] = []
        emergency_quest: Quest | None = None
        assembly_result: FinalAssemblyResult | None = None
        shutdown_signals = 0

        if audit_result.status == self.AUDIT_STATUS_GAP_FOUND:
            emergency_quest = await self.forge_emergency_quest(
                dm_agent,
                normalized_master_quest,
                audit_result,
                quest_board,
                verified_quests,
            )

            if bard is not None:
                bard_stage_lines.append(
                    await self._announce_event(
                        bard,
                        {
                            "event": "dm_emergency_quest_forged",
                            "dungeon_master": dm_agent.name,
                            "master_quest": normalized_master_quest,
                            "summary": audit_result.summary,
                            "missing_links": list(audit_result.missing_links),
                            "emergency_quest_id": emergency_quest.id,
                            "reward": emergency_quest.reward,
                        },
                    )
                )
        else:
            assembly_result = await self.generate_final_assembly(
                dm_agent,
                normalized_master_quest,
                archive_scan,
                verified_quests,
                project_root,
            )
            shutdown_signals = self.signal_shutdown(stop_events)

            if bard is not None:
                bard_stage_lines.append(
                    await self._announce_event(
                        bard,
                        {
                            "event": "master_quest_complete",
                            "dungeon_master": dm_agent.name,
                            "master_quest": normalized_master_quest,
                            "audit_summary": audit_result.summary,
                            "verified_count": len(verified_quests),
                            "file_count": len(archive_scan.file_tree),
                            "readme_path": assembly_result.readme_path,
                            "entrypoint_path": assembly_result.entrypoint_path,
                            "shutdown_signals": shutdown_signals,
                        },
                    )
                )

        final_report = self.build_final_report(
            normalized_master_quest,
            archive_scan,
            audit_result,
            verified_quests,
            emergency_quest,
            assembly_result,
            shutdown_signals,
        )

        return FinalOversightResult(
            archive_scan=archive_scan,
            audit_result=audit_result,
            emergency_quest=emergency_quest,
            assembly_result=assembly_result,
            quest_complete=emergency_quest is None,
            shutdown_signals=shutdown_signals,
            final_report=final_report,
            bard_stage_lines=tuple(bard_stage_lines),
        )


__all__ = [
    "ArchiveFileSnapshot",
    "DungeonMasterForge",
    "DungeonMasterForgeResult",
    "DungeonMasterFinalOversight",
    "EmergencyQuestDraft",
    "FinalAssemblyResult",
    "FinalOversightResult",
    "ForgedQuestDraft",
    "GrandArchiveScan",
    "OversightAuditResult",
]
