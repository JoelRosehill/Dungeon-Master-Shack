"""Base AI agent entity for the Shack economy."""

import asyncio
import inspect
from typing import Any, Callable, Sequence

from providers.local_lmm import LocalLLM


class Agent:
    """Base adventurer identity with its own LLM transport and wallet."""

    STARTING_WALLET_BALANCE = 5.0
    MAX_STAKE_PERCENTAGE = 0.25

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
            "Use your strengths when evaluating work, and consider your current funds before risking coins.\n"
            "Current task:\n"
            f"{normalized_task_prompt}"
        )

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
