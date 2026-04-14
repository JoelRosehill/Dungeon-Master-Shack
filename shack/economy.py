"""Primary tester sandbox execution and economic settlement utilities."""

import asyncio
import os
import shutil
import tempfile
from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import uuid4

from entities.agent import Agent
from entities.models import Quest
from entities.the_bard import TheBard
from shack.quest_board import QuestBoard, TestingSubmission


@dataclass(frozen=True)
class SandboxRunResult:
    """Captured execution results from a temporary CLI sandbox run."""

    command: tuple[str, ...]
    exit_code: int
    stdout: str
    stderr: str
    traceback: str
    timed_out: bool
    sandbox_path: str

    @property
    def succeeded(self) -> bool:
        """Return True when the submission exits cleanly within timeout."""
        return not self.timed_out and self.exit_code == 0


@dataclass(frozen=True)
class AuditDecision:
    """Primary tester verdict returned after LLM-assisted audit."""

    verdict: str
    reason: str


@dataclass(frozen=True)
class SandboxJudgment:
    """Final outcome for one tested submission after financial routing."""

    submission: TestingSubmission
    run_result: SandboxRunResult
    decision: AuditDecision
    bug_fix_quest: Quest | None


@dataclass(frozen=True)
class PrimaryTesterLoopResult:
    """Summary of a primary tester loop pass over needs_testing queue."""

    tester_name: str
    judgments: tuple[SandboxJudgment, ...]
    idle_polls: int


class PrimaryTesterSandbox:
    """Runs programmer submissions in isolated sandboxes and routes outcomes."""

    PASS_VERDICT = "pass"
    FAIL_VERDICT = "fail"

    def __init__(
        self,
        execution_timeout_seconds: float = 2.0,
        poll_interval_seconds: float = 0.02,
        max_idle_polls: int = 3,
        bug_fix_expiration_days: int = 7,
    ):
        if execution_timeout_seconds <= 0:
            raise ValueError("execution_timeout_seconds must be greater than 0")
        if poll_interval_seconds <= 0:
            raise ValueError("poll_interval_seconds must be greater than 0")
        if max_idle_polls <= 0:
            raise ValueError("max_idle_polls must be greater than 0")
        if bug_fix_expiration_days <= 0:
            raise ValueError("bug_fix_expiration_days must be greater than 0")

        self.execution_timeout_seconds = execution_timeout_seconds
        self.poll_interval_seconds = poll_interval_seconds
        self.max_idle_polls = max_idle_polls
        self.bug_fix_expiration_days = bug_fix_expiration_days

    @staticmethod
    def _assert_primary_tester(agent: Agent) -> None:
        if not isinstance(agent, Agent):
            raise ValueError("Primary tester must be an Agent instance")
        if not agent.in_council or agent.banished:
            raise ValueError("Primary tester must be an active, non-banished council member")
        if not agent.can_run_testing_loop():
            raise ValueError("Only tester-role agents may run sandbox verification")

    @staticmethod
    def _normalize_code(source_code: str) -> str:
        if not isinstance(source_code, str) or not source_code.strip():
            raise ValueError("Sandbox source code must be a non-empty string")
        return source_code.strip()

    @staticmethod
    async def _collect_stream(stream: asyncio.StreamReader, chunks: list[str]) -> None:
        while True:
            line = await stream.readline()
            if not line:
                break
            chunks.append(line.decode("utf-8", errors="replace"))

    async def run_in_sandbox(
        self,
        source_code: str,
        filename: str = "submission.py",
    ) -> SandboxRunResult:
        """Execute source code in a temporary directory and capture stdout/stderr."""
        normalized_code = self._normalize_code(source_code)
        normalized_filename = filename.strip()
        if not normalized_filename:
            raise ValueError("Sandbox filename must be a non-empty string")

        sandbox_path = tempfile.mkdtemp(prefix="dms_sandbox_")
        file_path = os.path.join(sandbox_path, normalized_filename)
        command = ("python3", normalized_filename)

        process = None
        stdout_chunks: list[str] = []
        stderr_chunks: list[str] = []
        timed_out = False

        try:
            with open(file_path, "w", encoding="utf-8") as sandbox_file:
                sandbox_file.write(normalized_code)
                sandbox_file.write("\n")

            process = await asyncio.create_subprocess_exec(
                *command,
                cwd=sandbox_path,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )

            stdout_task = asyncio.create_task(self._collect_stream(process.stdout, stdout_chunks))
            stderr_task = asyncio.create_task(self._collect_stream(process.stderr, stderr_chunks))

            try:
                await asyncio.wait_for(process.wait(), timeout=self.execution_timeout_seconds)
            except asyncio.TimeoutError:
                timed_out = True
                process.kill()
                await process.wait()
            finally:
                await asyncio.gather(stdout_task, stderr_task)

            stdout_text = "".join(stdout_chunks)
            stderr_text = "".join(stderr_chunks)
            if timed_out:
                timeout_message = (
                    f"Sandbox execution timed out after {self.execution_timeout_seconds} seconds"
                )
                stderr_text = f"{stderr_text}\n{timeout_message}".strip()

            traceback_text = stderr_text.strip()
            return SandboxRunResult(
                command=command,
                exit_code=process.returncode if process is not None else -1,
                stdout=stdout_text,
                stderr=stderr_text,
                traceback=traceback_text,
                timed_out=timed_out,
                sandbox_path=sandbox_path,
            )
        finally:
            shutil.rmtree(sandbox_path, ignore_errors=True)

    def build_audit_prompt(
        self,
        submission: TestingSubmission,
        run_result: SandboxRunResult,
    ) -> str:
        """Build the Primary Tester audit prompt for objective pass/fail judgment."""
        if not isinstance(submission, TestingSubmission):
            raise ValueError("Submission must be a TestingSubmission instance")
        if not isinstance(run_result, SandboxRunResult):
            raise ValueError("run_result must be a SandboxRunResult instance")

        return (
            "Primary Tester Audit Task\n"
            "You are the Primary Tester for Dungeon Master Shack.\n"
            "Decide whether this submission passes or fails based on objective execution evidence.\n"
            "Return valid JSON only with this exact schema:\n"
            '{"verdict": "pass|fail", "reason": "<concise objective rationale>"}\n'
            "Rules:\n"
            "- Any timeout, traceback, or non-zero exit code must be fail.\n"
            "- A pass requires evidence that code executed without runtime errors.\n"
            "- Do not include markdown or extra keys.\n\n"
            "Quest Requirements:\n"
            f"Quest ID: {submission.quest.id}\n"
            f"Title: {submission.quest.title}\n"
            f"Description: {submission.quest.description}\n"
            f"Reward: {submission.quest.reward}\n"
            f"Required Skills: {', '.join(submission.quest.required_skills)}\n\n"
            "Programmer Submission Code:\n"
            f"{submission.generated_code}\n\n"
            "Sandbox Execution Evidence:\n"
            f"Command: {' '.join(run_result.command)}\n"
            f"Exit code: {run_result.exit_code}\n"
            f"Timed out: {run_result.timed_out}\n"
            "STDOUT:\n"
            f"{run_result.stdout or '<empty>'}\n"
            "STDERR/Traceback:\n"
            f"{run_result.stderr or '<empty>'}"
        )

    @classmethod
    def _normalize_audit_decision(
        cls,
        raw_decision: dict,
        run_result: SandboxRunResult,
    ) -> AuditDecision:
        if raw_decision.get("success") is False:
            message = raw_decision.get("message", "Unknown audit generation failure")
            raise RuntimeError(f"Primary tester audit failed: {message}")

        if set(raw_decision.keys()) != {"verdict", "reason"}:
            raise ValueError("Audit response must include only 'verdict' and 'reason'")

        verdict = raw_decision.get("verdict")
        reason = raw_decision.get("reason")
        if not isinstance(verdict, str) or not verdict.strip():
            raise ValueError("Audit verdict must be a non-empty string")
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("Audit reason must be a non-empty string")

        normalized_verdict = verdict.strip().lower()
        if normalized_verdict not in {cls.PASS_VERDICT, cls.FAIL_VERDICT}:
            raise ValueError("Audit verdict must be either 'pass' or 'fail'")

        if not run_result.succeeded and normalized_verdict == cls.PASS_VERDICT:
            normalized_verdict = cls.FAIL_VERDICT
            reason = (
                f"Execution failed objectively (exit code {run_result.exit_code}); forced fail verdict."
            )

        return AuditDecision(verdict=normalized_verdict, reason=reason.strip())

    async def audit_submission(
        self,
        primary_tester: Agent,
        submission: TestingSubmission,
        run_result: SandboxRunResult,
        temperature: float = 0.1,
        max_tokens: int = 320,
    ) -> AuditDecision:
        """Run LLM-assisted pass/fail audit using the tester cognitive prompt."""
        self._assert_primary_tester(primary_tester)
        prompt = self.build_audit_prompt(submission, run_result)
        response = await primary_tester.generate(
            prompt,
            temperature=temperature,
            max_tokens=max_tokens,
            json_format=True,
        )

        if not isinstance(response, dict):
            raise ValueError("Audit response must be a JSON object")

        return self._normalize_audit_decision(response, run_result)

    @staticmethod
    def _truncate(text: str, max_length: int) -> str:
        if len(text) <= max_length:
            return text
        return f"{text[: max_length - 3]}..."

    def build_bug_fix_quest(
        self,
        primary_tester: Agent,
        submission: TestingSubmission,
        run_result: SandboxRunResult,
        reason: str,
    ) -> Quest:
        """Build a traceback-rich bug-fixing quest from a failed submission."""
        title = self._truncate(f"Fix failure: {submission.quest.title}", 200)

        description = (
            f"Original quest id: {submission.quest.id}\n"
            f"Original quest title: {submission.quest.title}\n"
            f"Programmer: {submission.programmer_name}\n"
            f"Primary tester verdict: {reason}\n"
            f"Command: {' '.join(run_result.command)}\n"
            f"Exit code: {run_result.exit_code}\n"
            f"Timed out: {run_result.timed_out}\n"
            "Traceback:\n"
            f"{run_result.traceback or '<empty>'}\n"
            "Failed code:\n"
            f"{submission.generated_code}"
        )
        normalized_description = self._truncate(description, 2000)

        required_skills = ["python", "debugging"]

        reward = round(submission.quest.reward + max(1.0, submission.staked_amount), 2)
        return Quest(
            id=f"bugfix_{submission.quest.id}_{uuid4().hex[:8]}",
            title=title,
            description=normalized_description,
            reward=reward,
            required_skills=required_skills,
            difficulty=min(5, max(1, submission.quest.difficulty + 1)),
            max_participants=1,
            created_by=primary_tester.name,
            expires_at=datetime.now() + timedelta(days=self.bug_fix_expiration_days),
        )

    async def route_economic_judgment(
        self,
        primary_tester: Agent,
        programmer: Agent,
        submission: TestingSubmission,
        decision: AuditDecision,
        run_result: SandboxRunResult,
        quest_board: QuestBoard,
    ) -> SandboxJudgment:
        """Route pass/fail outcomes into payouts, penalties, and board queues."""
        self._assert_primary_tester(primary_tester)
        if not isinstance(programmer, Agent):
            raise ValueError("programmer must be an Agent instance")
        if not isinstance(submission, TestingSubmission):
            raise ValueError("submission must be a TestingSubmission instance")
        if not isinstance(quest_board, QuestBoard):
            raise ValueError("quest_board must be a QuestBoard instance")
        if programmer.name != submission.programmer_name:
            raise ValueError("Submission programmer does not match the supplied programmer agent")

        if decision.verdict == self.PASS_VERDICT:
            await programmer.settle_pass_result(submission.staked_amount, submission.quest.reward)
            await quest_board.push_quest("verified_quests", submission.quest)
            bug_fix_quest = None
        else:
            await programmer.settle_fail_result(submission.staked_amount, penalty_amount=0.0)
            bug_fix_quest = self.build_bug_fix_quest(
                primary_tester,
                submission,
                run_result,
                decision.reason,
            )
            await quest_board.push_quest("bug_fixing_queue", bug_fix_quest)

        return SandboxJudgment(
            submission=submission,
            run_result=run_result,
            decision=decision,
            bug_fix_quest=bug_fix_quest,
        )

    @staticmethod
    def _verification_event(judgment: SandboxJudgment, tester_name: str) -> dict:
        if judgment.decision.verdict == PrimaryTesterSandbox.PASS_VERDICT:
            return {
                "event": "quest_verified",
                "agent": judgment.submission.programmer_name,
                "tester": tester_name,
                "quest_id": judgment.submission.quest.id,
                "reward_paid": judgment.submission.quest.reward,
                "stake_returned": judgment.submission.staked_amount,
            }

        return {
            "event": "quest_failed",
            "agent": judgment.submission.programmer_name,
            "tester": tester_name,
            "quest_id": judgment.submission.quest.id,
            "stake_seized": judgment.submission.staked_amount,
            "bug_fix_quest_id": judgment.bug_fix_quest.id if judgment.bug_fix_quest else None,
        }

    async def evaluate_next_submission(
        self,
        primary_tester: Agent,
        quest_board: QuestBoard,
        programmers_by_name: dict[str, Agent],
        bard: TheBard | None = None,
    ) -> SandboxJudgment | None:
        """Pull the next testing submission, execute sandbox run, and settle economics."""
        self._assert_primary_tester(primary_tester)
        if not isinstance(quest_board, QuestBoard):
            raise ValueError("quest_board must be a QuestBoard instance")

        queue_item = await quest_board.pull_quest("needs_testing")
        if queue_item is None:
            return None
        if not isinstance(queue_item, TestingSubmission):
            raise ValueError("needs_testing queue must contain TestingSubmission items")

        programmer = programmers_by_name.get(queue_item.programmer_name)
        if programmer is None:
            raise ValueError(
                f"No programmer agent registered for submission owner '{queue_item.programmer_name}'"
            )

        run_result = await self.run_in_sandbox(queue_item.generated_code)
        decision = await self.audit_submission(primary_tester, queue_item, run_result)
        judgment = await self.route_economic_judgment(
            primary_tester,
            programmer,
            queue_item,
            decision,
            run_result,
            quest_board,
        )

        if bard is not None:
            bard.observe_event(self._verification_event(judgment, primary_tester.name))

        return judgment

    async def run_primary_tester_loop(
        self,
        primary_tester: Agent,
        quest_board: QuestBoard,
        programmers_by_name: dict[str, Agent],
        bard: TheBard | None = None,
        max_judgments: int | None = None,
        pause_event: asyncio.Event | None = None,
    ) -> PrimaryTesterLoopResult:
        """Continuously drain needs_testing queue with sandbox verification."""
        self._assert_primary_tester(primary_tester)
        if not isinstance(quest_board, QuestBoard):
            raise ValueError("quest_board must be a QuestBoard instance")
        if max_judgments is not None and max_judgments <= 0:
            raise ValueError("max_judgments must be greater than 0 when provided")

        judgments: list[SandboxJudgment] = []
        idle_polls = 0

        while idle_polls < self.max_idle_polls:
            if pause_event is not None and pause_event.is_set():
                break

            if max_judgments is not None and len(judgments) >= max_judgments:
                break

            judgment = await self.evaluate_next_submission(
                primary_tester,
                quest_board,
                programmers_by_name,
                bard=bard,
            )
            if judgment is None:
                idle_polls += 1
                await asyncio.sleep(self.poll_interval_seconds)
                continue

            idle_polls = 0
            judgments.append(judgment)

        return PrimaryTesterLoopResult(
            tester_name=primary_tester.name,
            judgments=tuple(judgments),
            idle_polls=idle_polls,
        )


__all__ = [
    "AuditDecision",
    "PrimaryTesterLoopResult",
    "PrimaryTesterSandbox",
    "SandboxJudgment",
    "SandboxRunResult",
]
