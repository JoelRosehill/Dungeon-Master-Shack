"""Base AI agent entity for the Shack economy."""

import asyncio
import inspect
from typing import Any, Callable, Sequence

from providers.local_lmm import LocalLLM


class Agent:
    """Base adventurer identity with its own LLM transport and wallet."""

    STARTING_WALLET_BALANCE = 5.0
    MAX_STAKE_PERCENTAGE = 0.25
    BALLOT_RESPONSE_KEY = "candidate_name"
    ROLE_ADVENTURER = "adventurer"
    ROLE_DUNGEON_MASTER = "dungeon_master"
    ROLE_PRIMARY_TESTER = "primary_tester"
    ROLE_PROGRAMMER = "programmer"
    ROLE_AUDIT_SWARM_TESTER = "audit_swarm_tester"
    ROLE_ELITE_FIXER = "elite_fixer"

    ROLE_LABELS = {
        ROLE_ADVENTURER: "Adventurer",
        ROLE_DUNGEON_MASTER: "Dungeon Master",
        ROLE_PRIMARY_TESTER: "Primary Tester",
        ROLE_PROGRAMMER: "Programmer",
        ROLE_AUDIT_SWARM_TESTER: "Audit Swarm Tester",
        ROLE_ELITE_FIXER: "Elite Fixer",
    }

    ROLE_DIRECTIVES = {
        ROLE_ADVENTURER: (
            "You are an active council adventurer. Evaluate work honestly and prepare for role assignment."
        ),
        ROLE_DUNGEON_MASTER: (
            "You are the elected Dungeon Master. Break master quests into atomic tasks, manage priorities, and orchestrate the board."
        ),
        ROLE_PRIMARY_TESTER: (
            "You are the Primary Tester. Validate submissions with objective execution evidence and enforce pass/fail quality gates."
        ),
        ROLE_PROGRAMMER: (
            "You are a Shack programmer. Pull compatible quests, write clean implementation code, and submit work for testing."
        ),
        ROLE_AUDIT_SWARM_TESTER: (
            "You are part of the Testing Major audit swarm. Execute objective CLI validation and hunt runtime edge cases quickly."
        ),
        ROLE_ELITE_FIXER: (
            "You are an Elite Fixer. Pull bug-fix quests, use traceback evidence, and patch failures with minimal regressions."
        ),
    }

    def __init__(
        self,
        name: str,
        expertise: Sequence[str],
        wallet_balance: float = STARTING_WALLET_BALANCE,
        endpoint: str = "http://localhost:11434",
        model: str = "llama2",
        request_timeout: float = 30.0,
        bard_notifier: Callable[[dict[str, Any]], Any] | None = None,
    ):
        normalized_name = name.strip()
        normalized_expertise = [skill.strip() for skill in expertise]

        if not normalized_name:
            raise ValueError("Agent name must be a non-empty string")
        if not normalized_expertise or any(not skill for skill in normalized_expertise):
            raise ValueError("Agent expertise must contain non-empty strings")
        if wallet_balance <= 0:
            raise ValueError("Agent wallet balance must be greater than 0")

        self.name = normalized_name
        self.expertise = normalized_expertise
        self.wallet_balance = float(wallet_balance)
        self.escrow_balance = 0.0
        self.banished = False
        self.in_council = True
        self.role = self.ROLE_ADVENTURER
        self.is_dm = False
        self.is_primary_tester = False
        self.is_programmer = False
        self.is_audit_swarm_tester = False
        self.is_elite_fixer = False
        self.bard_notifier = bard_notifier
        self.bard_notifications: list[dict[str, Any]] = []
        self._wallet_lock = asyncio.Lock()
        self.llm = LocalLLM(
            endpoint=endpoint,
            model=model,
            request_timeout=request_timeout,
        )

    @property
    def available_balance(self) -> float:
        """Coins currently free to risk or spend."""
        return round(max(self.wallet_balance - self.escrow_balance, 0.0), 2)

    def financial_health(self) -> str:
        """Summarize how much risk the agent can currently afford."""
        if self.wallet_balance <= 1.0:
            return "critical"
        if self.wallet_balance <= 2.5:
            return "cautious"
        return "stable"

    def max_stake_amount(self) -> float:
        """Return the maximum amount this agent may risk on a single bid."""
        available_wallet = self.available_balance
        return round(available_wallet * self.MAX_STAKE_PERCENTAGE, 2)

    def _build_bankruptcy_notification(self) -> dict[str, Any]:
        """Create the Bard-facing bankruptcy event payload."""
        return {
            "event": "agent_banished",
            "agent_name": self.name,
            "wallet_balance": self.wallet_balance,
            "escrow_balance": self.escrow_balance,
            "message": (
                f"{self.name} has been banished from the Shack after reaching 0.0 compute coins."
            ),
        }

    def _apply_bankruptcy_rules_locked(self) -> dict[str, Any] | None:
        """Flip the banishment flags once when the wallet is exhausted."""
        if self.wallet_balance > 0 or self.banished:
            return None

        self.wallet_balance = 0.0
        self.banished = True
        self.in_council = False
        return self._build_bankruptcy_notification()

    async def _notify_bard(self, notification: dict[str, Any]) -> None:
        """Send a bankruptcy notification to the Bard hook, if present."""
        self.bard_notifications.append(notification)
        if self.bard_notifier is None:
            return

        result = self.bard_notifier(notification)
        if inspect.isawaitable(result):
            await result

    def calculate_stake(self, confidence_score: float) -> float:
        """Scale the bid stake by confidence while enforcing the wallet risk cap."""
        confidence = float(confidence_score)
        if confidence < 0 or confidence > 100:
            raise ValueError("Confidence score must be between 0 and 100")

        raw_max_stake = self.available_balance * self.MAX_STAKE_PERCENTAGE
        proposed_stake = raw_max_stake * (confidence / 100.0)
        return round(min(proposed_stake, raw_max_stake), 2)

    async def credit(self, amount: float) -> float:
        """Add coins to the wallet and return the updated balance."""
        amount = float(amount)
        if amount <= 0:
            raise ValueError("Credit amount must be greater than 0")

        async with self._wallet_lock:
            self.wallet_balance = round(self.wallet_balance + amount, 2)
            notification = self._apply_bankruptcy_rules_locked()
            balance = self.wallet_balance

        if notification is not None:
            await self._notify_bard(notification)
        return balance

    async def debit(self, amount: float) -> float:
        """Remove free coins from the wallet and return the updated balance."""
        amount = float(amount)
        if amount <= 0:
            raise ValueError("Debit amount must be greater than 0")

        async with self._wallet_lock:
            if amount > self.available_balance:
                raise ValueError("Cannot debit more than the available wallet balance")
            self.wallet_balance = round(self.wallet_balance - amount, 2)
            notification = self._apply_bankruptcy_rules_locked()
            balance = self.wallet_balance

        if notification is not None:
            await self._notify_bard(notification)
        return balance

    async def lock_stake(self, amount: float) -> float:
        """Move available coins into escrow for an active quest."""
        amount = float(amount)
        if amount <= 0:
            raise ValueError("Stake amount must be greater than 0")

        async with self._wallet_lock:
            if amount > self.available_balance:
                raise ValueError("Cannot escrow more than the available wallet balance")
            self.escrow_balance = round(self.escrow_balance + amount, 2)
            notification = self._apply_bankruptcy_rules_locked()
            escrow = self.escrow_balance

        if notification is not None:
            await self._notify_bard(notification)
        return escrow

    async def release_stake(self, amount: float) -> float:
        """Release escrowed coins back to the available wallet pool."""
        amount = float(amount)
        if amount <= 0:
            raise ValueError("Release amount must be greater than 0")

        async with self._wallet_lock:
            if amount > self.escrow_balance:
                raise ValueError("Cannot release more than the escrowed balance")
            self.escrow_balance = round(self.escrow_balance - amount, 2)
            notification = self._apply_bankruptcy_rules_locked()
            escrow = self.escrow_balance

        if notification is not None:
            await self._notify_bard(notification)
        return escrow

    async def settle_pass_result(self, stake_amount: float, reward_amount: float) -> float:
        """Resolve a successful quest by releasing escrow and crediting the reward."""
        stake_amount = float(stake_amount)
        reward_amount = float(reward_amount)
        if stake_amount <= 0:
            raise ValueError("Stake amount must be greater than 0")
        if reward_amount < 0:
            raise ValueError("Reward amount cannot be negative")

        async with self._wallet_lock:
            if stake_amount > self.escrow_balance:
                raise ValueError("Cannot settle more stake than is escrowed")
            self.escrow_balance = round(self.escrow_balance - stake_amount, 2)
            self.wallet_balance = round(self.wallet_balance + reward_amount, 2)
            notification = self._apply_bankruptcy_rules_locked()
            balance = self.wallet_balance

        if notification is not None:
            await self._notify_bard(notification)
        return balance

    async def settle_fail_result(self, stake_amount: float, penalty_amount: float = 0.0) -> float:
        """Resolve a failed quest by burning escrow and applying any extra penalty."""
        stake_amount = float(stake_amount)
        penalty_amount = float(penalty_amount)
        if stake_amount <= 0:
            raise ValueError("Stake amount must be greater than 0")
        if penalty_amount < 0:
            raise ValueError("Penalty amount cannot be negative")

        async with self._wallet_lock:
            if stake_amount > self.escrow_balance:
                raise ValueError("Cannot settle more stake than is escrowed")
            total_loss = stake_amount + penalty_amount
            if total_loss > self.wallet_balance:
                raise ValueError("Cannot remove more coins than remain in the wallet")
            self.escrow_balance = round(self.escrow_balance - stake_amount, 2)
            self.wallet_balance = round(self.wallet_balance - total_loss, 2)
            notification = self._apply_bankruptcy_rules_locked()
            balance = self.wallet_balance

        if notification is not None:
            await self._notify_bard(notification)
        return balance

    def build_internal_prompt(self, task_prompt: str) -> str:
        """Inject the agent persona into prompts sent to the local model."""
        normalized_task_prompt = task_prompt.strip()
        if not normalized_task_prompt:
            raise ValueError("Task prompt must be a non-empty string")

        expertise = ", ".join(self.expertise)
        return (
            "You are an autonomous Dungeon Master Shack agent.\n"
            f"Agent name: {self.name}\n"
            f"Core expertise: {expertise}\n"
            f"Current wallet balance: {self.wallet_balance:.2f} compute coins\n"
            f"Available balance: {self.available_balance:.2f} compute coins\n"
            f"Escrowed balance: {self.escrow_balance:.2f} compute coins\n"
            f"Current financial health: {self.financial_health()}\n"
            f"Maximum allowed stake per bid: {self.max_stake_amount():.2f} compute coins\n"
            f"Current Shack role: {self.role_label()}\n"
            f"Role directive: {self.role_directive()}\n"
            "Use your strengths when evaluating work, and consider your current funds before risking coins.\n"
            "Current task:\n"
            f"{normalized_task_prompt}"
        )

    def role_label(self) -> str:
        """Return the user-facing title for the agent's current role."""
        return self.ROLE_LABELS.get(self.role, "Adventurer")

    def role_directive(self) -> str:
        """Return behavioral guidance for the current role."""
        return self.ROLE_DIRECTIVES.get(self.role, self.ROLE_DIRECTIVES[self.ROLE_ADVENTURER])

    def can_run_testing_loop(self) -> bool:
        """Return True when this agent is eligible for tester-loop execution."""
        return bool(self.is_primary_tester or self.is_audit_swarm_tester)

    def can_run_coding_loop(self) -> bool:
        """Return True when this agent is eligible for coding-loop execution."""
        return bool(self.is_programmer or self.is_elite_fixer)

    def assign_role(self, role: str) -> None:
        """Assign a Shack role and synchronize role-state flags."""
        if not isinstance(role, str) or not role.strip():
            raise ValueError("Role must be a non-empty string")

        normalized_role = role.strip().lower()
        if normalized_role not in self.ROLE_LABELS:
            raise ValueError(f"Unknown agent role: {role}")

        self.role = normalized_role
        self.is_dm = normalized_role == self.ROLE_DUNGEON_MASTER
        self.is_primary_tester = normalized_role == self.ROLE_PRIMARY_TESTER
        self.is_programmer = normalized_role == self.ROLE_PROGRAMMER
        self.is_audit_swarm_tester = normalized_role == self.ROLE_AUDIT_SWARM_TESTER
        self.is_elite_fixer = normalized_role == self.ROLE_ELITE_FIXER

    @staticmethod
    def _extract_candidate_names(candidate_roster: str) -> list[str]:
        """Parse candidate names from the roster presentation block."""
        candidate_names: list[str] = []
        for line in candidate_roster.splitlines():
            normalized_line = line.strip()
            if "| Expertise:" not in normalized_line:
                continue

            numbered_segment = normalized_line.split("| Expertise:", 1)[0].strip()
            if ". " not in numbered_segment:
                continue

            _, candidate_name = numbered_segment.split(". ", 1)
            normalized_name = candidate_name.strip()
            if normalized_name:
                candidate_names.append(normalized_name)

        return candidate_names

    @classmethod
    def _validate_ballot_response(
        cls,
        ballot_response: dict[str, Any],
        candidate_names: list[str],
    ) -> dict[str, str]:
        """Enforce strict ballot schema and normalize the selected candidate name."""
        if ballot_response.get("success") is False:
            message = ballot_response.get("message", "Unknown ballot generation failure")
            raise RuntimeError(f"Ballot generation failed: {message}")

        if set(ballot_response.keys()) != {cls.BALLOT_RESPONSE_KEY}:
            raise ValueError(
                "Ballot response must include only the 'candidate_name' field"
            )

        candidate_choice = ballot_response.get(cls.BALLOT_RESPONSE_KEY)
        if not isinstance(candidate_choice, str) or not candidate_choice.strip():
            raise ValueError("Ballot candidate_name must be a non-empty string")

        candidate_lookup: dict[str, str] = {}
        for candidate_name in candidate_names:
            lookup_key = candidate_name.lower()
            if lookup_key in candidate_lookup and candidate_lookup[lookup_key] != candidate_name:
                raise ValueError("Candidate roster includes ambiguous names for ballot matching")
            candidate_lookup[lookup_key] = candidate_name

        canonical_candidate = candidate_lookup.get(candidate_choice.strip().lower())
        if canonical_candidate is None:
            raise ValueError(
                "Ballot candidate_name must match a candidate listed in the roster"
            )

        return {cls.BALLOT_RESPONSE_KEY: canonical_candidate}

    async def cast_ballot(
        self,
        master_quest: str,
        candidate_roster: str,
        temperature: float = 0.2,
        max_tokens: int = 150,
    ) -> dict[str, str]:
        """Cast a council ballot by choosing the best DM candidate from the roster."""
        normalized_master_quest = master_quest.strip()
        normalized_candidate_roster = candidate_roster.strip()

        if not normalized_master_quest:
            raise ValueError("Master quest must be a non-empty string")
        if not normalized_candidate_roster:
            raise ValueError("Candidate roster must be a non-empty string")

        candidate_names = self._extract_candidate_names(normalized_candidate_roster)
        if not candidate_names:
            raise ValueError("Candidate roster must include at least one candidate")

        ballot_task_prompt = (
            "Council election task: choose the best Dungeon Master candidate.\n"
            "Evaluate only the candidates listed in the roster against the master quest requirements.\n"
            "Return valid JSON only with this exact schema:\n"
            '{"candidate_name": "<exact candidate name from the roster>"}\n'
            "Do not include extra keys, markdown, or commentary.\n"
            "Master Quest:\n"
            f"{normalized_master_quest}\n\n"
            "Candidate Roster:\n"
            f"{normalized_candidate_roster}"
        )

        ballot_response = await self.generate(
            ballot_task_prompt,
            temperature=temperature,
            max_tokens=max_tokens,
            json_format=True,
        )

        if not isinstance(ballot_response, dict):
            raise ValueError("Ballot response must be a JSON object")

        return self._validate_ballot_response(ballot_response, candidate_names)

    async def __aenter__(self):
        await self.llm._ensure_session()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.close()

    async def close(self):
        """Close the agent-owned LocalLLM session."""
        await self.llm.close()

    async def generate(self, prompt: str, **kwargs):
        """Delegate generation to the agent-owned LocalLLM instance with persona context."""
        return await self.llm.generate(self.build_internal_prompt(prompt), **kwargs)
