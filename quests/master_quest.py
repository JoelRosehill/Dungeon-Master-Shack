"""Dungeon Master forge utilities for blueprinting and task shattering."""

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


__all__ = [
    "DungeonMasterForge",
    "DungeonMasterForgeResult",
    "ForgedQuestDraft",
]
