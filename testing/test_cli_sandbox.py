"""Milestone 8 tests for CLI sandbox execution and tester economic routing."""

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
from shack.economy import PrimaryTesterSandbox
from shack.quest_board import QuestBoard, TestingSubmission


def _build_quest(quest_id: str, reward: float = 6.0) -> Quest:
    return Quest(
        id=quest_id,
        title=f"Implement {quest_id}",
        description="Execute the task requirements and produce a working Python result.",
        reward=reward,
        required_skills=["python", "testing"],
        difficulty=2,
        max_participants=1,
        created_by="Aria",
        expires_at=datetime.now() + timedelta(days=2),
    )


async def _build_submission(
    programmer: Agent,
    quest: Quest,
    source_code: str,
    staked_amount: float,
) -> TestingSubmission:
    await programmer.lock_stake(staked_amount)
    return TestingSubmission(
        quest=quest,
        programmer_name=programmer.name,
        claim_signature=f"claim_{quest.id}",
        staked_amount=staked_amount,
        generated_code=source_code,
    )


def _extract_bard_event(prompt: str) -> dict:
    marker = "Raw JSON event:\n"
    if marker not in prompt:
        return {}

    payload = prompt.split(marker, 1)[1].strip()
    try:
        return json.loads(payload)
    except json.JSONDecodeError:
        return {}


def _extract_exit_code(prompt: str) -> int:
    match = re.search(r"Exit code:\s*(-?\d+)", prompt)
    if match is None:
        return 1
    return int(match.group(1))


async def _handle_generate(request):
    payload = await request.json()
    prompt = payload.get("prompt", "")

    if "Primary Tester Audit Task" in prompt and payload.get("format") == "json":
        exit_code = _extract_exit_code(prompt)
        timed_out = "Timed out: True" in prompt

        if exit_code == 0 and not timed_out:
            return web.json_response(
                {
                    "response": (
                        '```json\n'
                        '{"verdict": "pass", "reason": "Sandbox execution completed without runtime errors."}\n'
                        '```'
                    )
                }
            )

        return web.json_response(
            {
                "response": (
                    '```json\n'
                    '{"verdict": "fail", "reason": "Sandbox execution produced objective failure evidence."}\n'
                    '```'
                )
            }
        )

    if "Task: translate this raw Shack event into a single, punchy paragraph" in prompt:
        event_payload = _extract_bard_event(prompt)
        event_name = event_payload.get("event")
        if event_name == "quest_verified":
            return web.json_response(
                {
                    "response": (
                        f"Verification succeeds: {event_payload.get('agent')} clears "
                        f"{event_payload.get('quest_id')} and earns the reward."
                    )
                }
            )
        if event_name == "quest_failed":
            return web.json_response(
                {
                    "response": (
                        f"Verification fails: {event_payload.get('agent')} collapses on "
                        f"{event_payload.get('quest_id')} and loses the staked coins."
                    )
                }
            )
        return web.json_response({"response": "The tester's judgment echoes through the Shack."})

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


async def test_cli_sandbox_execution():
    """Verify milestone 8 sandbox execution, audit logic, and economy routing."""
    print("Testing CLI sandbox execution milestone...")

    runner, endpoint = await _start_test_server()
    created_agents: list[Agent] = []
    bard = None

    try:
        primary_tester = Agent(
            name="Tessa",
            expertise=["testing", "qa", "audit"],
            endpoint=endpoint,
            model="sandbox-model",
        )
        primary_tester.assign_role(Agent.ROLE_PRIMARY_TESTER)

        programmer_pass = Agent(
            name="Borin",
            expertise=["python", "api"],
            endpoint=endpoint,
            model="sandbox-model",
        )
        programmer_fail = Agent(
            name="Mira",
            expertise=["python", "debugging"],
            endpoint=endpoint,
            model="sandbox-model",
        )
        programmer_hallucinated = Agent(
            name="Kade",
            expertise=["python", "automation"],
            endpoint=endpoint,
            model="sandbox-model",
        )

        for programmer in (programmer_pass, programmer_fail, programmer_hallucinated):
            programmer.assign_role(Agent.ROLE_PROGRAMMER)

        created_agents.extend(
            [primary_tester, programmer_pass, programmer_fail, programmer_hallucinated]
        )

        sandbox = PrimaryTesterSandbox(
            execution_timeout_seconds=1.0,
            poll_interval_seconds=0.01,
            max_idle_polls=3,
        )

        sandbox_probe_code = (
            "import time\n"
            "print('probe-start', flush=True)\n"
            "time.sleep(0.03)\n"
            "print('probe-end', flush=True)\n"
        )
        sandbox_probe = await sandbox.run_in_sandbox(sandbox_probe_code)
        assert sandbox_probe.succeeded is True
        assert sandbox_probe.exit_code == 0
        assert "probe-start" in sandbox_probe.stdout
        assert "probe-end" in sandbox_probe.stdout
        assert sandbox_probe.stderr == ""
        assert os.path.exists(sandbox_probe.sandbox_path) is False
        print("✓ Sandbox environment executes code in isolated temporary directories and cleans them")
        print("✓ Subprocess bridge captures stdout/stderr from terminal execution")

        pass_quest = _build_quest("sandbox_pass_001", reward=4.0)
        pass_submission = await _build_submission(
            programmer_pass,
            pass_quest,
            "print('quest_pass')",
            staked_amount=0.8,
        )

        pass_run = await sandbox.run_in_sandbox(pass_submission.generated_code)
        audit_prompt = sandbox.build_audit_prompt(pass_submission, pass_run)
        assert "Primary Tester Audit Task" in audit_prompt
        assert '"verdict": "pass|fail"' in audit_prompt
        assert "Programmer Submission Code" in audit_prompt
        assert "Sandbox Execution Evidence" in audit_prompt

        pass_decision = await sandbox.audit_submission(primary_tester, pass_submission, pass_run)
        assert pass_decision.verdict == "pass"
        print("✓ Audit cognitive prompt judges pass/fail using quest context and execution evidence")

        board = QuestBoard()
        fail_submission = await _build_submission(
            programmer_fail,
            _build_quest("sandbox_fail_001", reward=3.5),
            "def broken(:\n    pass",
            staked_amount=1.0,
        )
        board.needs_testing.extend([pass_submission, fail_submission])

        bard = TheBard(endpoint=endpoint, model="sandbox-bard")
        programmers_by_name = {
            programmer_pass.name: programmer_pass,
            programmer_fail.name: programmer_fail,
            programmer_hallucinated.name: programmer_hallucinated,
        }

        pass_judgment = await sandbox.evaluate_next_submission(
            primary_tester,
            board,
            programmers_by_name,
            bard=bard,
        )
        assert pass_judgment is not None
        assert pass_judgment.decision.verdict == "pass"
        assert pass_judgment.bug_fix_quest is None
        assert programmer_pass.wallet_balance == 9.0
        assert programmer_pass.escrow_balance == 0.0
        assert len(board.verified_quests) == 1
        assert board.verified_quests[0].id == "sandbox_pass_001"

        fail_judgment = await sandbox.evaluate_next_submission(
            primary_tester,
            board,
            programmers_by_name,
            bard=bard,
        )
        assert fail_judgment is not None
        assert fail_judgment.decision.verdict == "fail"
        assert fail_judgment.bug_fix_quest is not None
        assert programmer_fail.wallet_balance == 4.0
        assert programmer_fail.escrow_balance == 0.0
        assert len(board.bug_fixing_queue) == 1
        assert "SyntaxError" in board.bug_fixing_queue[0].description
        assert "def broken(:" in board.bug_fixing_queue[0].description
        assert len(board.needs_testing) == 0
        print("✓ Financial router pays rewards on pass and seizes staked coins on fail")
        print("✓ Failed code and traceback details are pushed into bug_fixing_queue")

        staged_lines = []
        for _ in range(bard.pending_event_count()):
            staged_lines.append(await bard.stage_next_observed_event())
        assert len(staged_lines) == 2
        assert any("Verification succeeds" in line for line in staged_lines)
        assert any("Verification fails" in line for line in staged_lines)

        stress_board = QuestBoard()
        stress_submissions = [
            await _build_submission(
                programmer_hallucinated,
                _build_quest("stress_fail_001", reward=2.5),
                "def run():\n    return missing_value\n\nprint(run())",
                staked_amount=0.4,
            ),
            await _build_submission(
                programmer_hallucinated,
                _build_quest("stress_fail_002", reward=2.0),
                "print(undefined_symbol)",
                staked_amount=0.3,
            ),
            await _build_submission(
                programmer_fail,
                _build_quest("stress_fail_003", reward=2.0),
                "def nope(:\n    pass",
                staked_amount=0.4,
            ),
            await _build_submission(
                programmer_fail,
                _build_quest("stress_fail_004", reward=2.0),
                "print(unknown_variable)",
                staked_amount=0.3,
            ),
        ]
        stress_board.needs_testing.extend(stress_submissions)

        expected_balances = {
            programmer_hallucinated.name: programmer_hallucinated.wallet_balance,
            programmer_fail.name: programmer_fail.wallet_balance,
        }

        for queued_submission in stress_submissions:
            expected_balances[queued_submission.programmer_name] = round(
                expected_balances[queued_submission.programmer_name] - queued_submission.staked_amount,
                2,
            )
            judgment = await sandbox.evaluate_next_submission(
                primary_tester,
                stress_board,
                programmers_by_name,
                bard=bard,
            )
            assert judgment is not None
            assert judgment.decision.verdict == "fail"

            updated_programmer = programmers_by_name[queued_submission.programmer_name]
            assert updated_programmer.wallet_balance == expected_balances[queued_submission.programmer_name]

        assert len(stress_board.needs_testing) == 0
        assert len(stress_board.bug_fixing_queue) == len(stress_submissions)
        print("✓ Sandbox stress run catches broken and hallucinated code reliably")
        print("✓ Failure penalties apply instantly as each bad submission is judged")

        loop_board = QuestBoard()
        loop_board.needs_testing.extend(
            [
                await _build_submission(
                    programmer_hallucinated,
                    _build_quest("loop_fail_001", reward=2.0),
                    "print(undefined_loop_symbol)",
                    staked_amount=0.2,
                ),
                await _build_submission(
                    programmer_pass,
                    _build_quest("loop_pass_001", reward=2.0),
                    "print('loop_ok')",
                    staked_amount=0.2,
                ),
            ]
        )

        loop_result = await sandbox.run_primary_tester_loop(
            primary_tester,
            loop_board,
            programmers_by_name,
            bard=bard,
            max_judgments=2,
        )
        assert len(loop_result.judgments) == 2
        assert {judgment.decision.verdict for judgment in loop_result.judgments} == {"pass", "fail"}
        assert len(loop_board.needs_testing) == 0
        print("✓ Primary tester loop drains the testing queue continuously until configured limits")
    finally:
        await asyncio.gather(*[agent.close() for agent in created_agents])
        if bard is not None:
            await bard.close()
        await runner.cleanup()


def main():
    asyncio.run(test_cli_sandbox_execution())


if __name__ == "__main__":
    main()
