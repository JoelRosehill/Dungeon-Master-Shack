"""Test script to verify Agent identity construction and LLM isolation."""
import asyncio
import os
import sys

from aiohttp import web

# Add the project root to the path so we can import from entities
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from entities import Agent
from shack.council import format_candidate_roster


def _first_candidate_from_roster(prompt: str) -> str | None:
    for line in prompt.splitlines():
        normalized_line = line.strip()
        if "| Expertise:" not in normalized_line:
            continue
        numbered_segment = normalized_line.split("| Expertise:", 1)[0].strip()
        if ". " not in numbered_segment:
            continue
        _, candidate_name = numbered_segment.split(". ", 1)
        normalized_name = candidate_name.strip()
        if normalized_name:
            return normalized_name
    return None


async def _handle_generate(request):
    payload = await request.json()
    prompt = payload.get("prompt", "")

    if payload.get("format") == "json":
        if "Broken ballot payload" in prompt:
            return web.json_response({"response": "not valid json"})
        if "Wrong key payload" in prompt:
            return web.json_response({"response": '{"winner": "Aria"}'})
        if "Unknown candidate quest" in prompt:
            return web.json_response({"response": '{"candidate_name": "Ghost"}'})

        default_candidate = _first_candidate_from_roster(prompt) or "Aria"
        return web.json_response(
            {"response": f'```json\n{{"candidate_name": "{default_candidate}"}}\n```'}
        )

    return web.json_response({"response": f"Handled: {prompt}"})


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


async def test_agent_identity_constructor():
    """Verify the base Agent identity constructor and LLM ownership."""
    print("Testing Agent identity constructor...")

    runner, endpoint = await _start_test_server()
    agent_one = None
    agent_two = None

    try:
        agent_one = Agent(
            name="  Aria  ",
            expertise=["python", " testing "],
            endpoint=endpoint,
            model="model-alpha",
        )
        agent_two = Agent(
            name="Borin",
            expertise=["review", "debugging"],
            endpoint=endpoint,
            model="model-beta",
        )

        assert agent_one.name == "Aria"
        assert agent_one.expertise == ["python", "testing"]
        assert agent_one.wallet_balance == 5.0
        print("✓ Agent identity fields initialized correctly")

        persona_prompt = agent_one.build_internal_prompt("Evaluate the quest reward")
        assert "Agent name: Aria" in persona_prompt
        assert "Core expertise: python, testing" in persona_prompt
        assert "Current wallet balance: 5.00 compute coins" in persona_prompt
        assert "Available balance: 5.00 compute coins" in persona_prompt
        assert "Escrowed balance: 0.00 compute coins" in persona_prompt
        assert "Current financial health: stable" in persona_prompt
        assert "Maximum allowed stake per bid: 1.25 compute coins" in persona_prompt
        assert "Current Shack role: Adventurer" in persona_prompt
        assert persona_prompt.endswith("Evaluate the quest reward")
        print("✓ Agent persona prompt includes identity, expertise, and wallet context")

        assert agent_one.max_stake_amount() == 1.25
        assert agent_one.calculate_stake(0) == 0.0
        assert agent_one.calculate_stake(50) == 0.62
        assert agent_one.calculate_stake(100) == 1.25
        print("✓ Stake calculation scales with confidence and respects the wallet cap")

        assert agent_one.llm is not agent_two.llm
        assert agent_one.llm.model == "model-alpha"
        assert agent_two.llm.model == "model-beta"
        print("✓ Each agent owns an independent LocalLLM instance")

        await agent_one.llm._ensure_session()
        assert agent_one.llm.session is not None
        assert agent_two.llm.session is None

        await agent_two.llm._ensure_session()
        assert agent_one.llm.session is not agent_two.llm.session
        print("✓ Agent sessions are not shared")

        agent_one.wallet_balance = 1.25
        responses = await asyncio.gather(
            agent_one.generate("quest breakdown"),
            agent_two.generate("bid evaluation"),
        )
        assert "Agent name: Aria" in responses[0]
        assert "Core expertise: python, testing" in responses[0]
        assert "Current wallet balance: 1.25 compute coins" in responses[0]
        assert "Available balance: 1.25 compute coins" in responses[0]
        assert "Escrowed balance: 0.00 compute coins" in responses[0]
        assert "Current financial health: cautious" in responses[0]
        assert "Maximum allowed stake per bid: 0.31 compute coins" in responses[0]
        assert responses[0].endswith("quest breakdown")

        assert "Agent name: Borin" in responses[1]
        assert "Core expertise: review, debugging" in responses[1]
        assert "Current wallet balance: 5.00 compute coins" in responses[1]
        assert "Available balance: 5.00 compute coins" in responses[1]
        assert "Escrowed balance: 0.00 compute coins" in responses[1]
        assert "Maximum allowed stake per bid: 1.25 compute coins" in responses[1]
        assert responses[1].endswith("bid evaluation")
        print("✓ Agents inject live persona context without shared-state interference")

        candidate_roster = format_candidate_roster([agent_one, agent_two])
        ballot = await agent_one.cast_ballot(
            "Build a scalable Python API with async I/O and robust testing.",
            candidate_roster,
        )
        assert ballot == {"candidate_name": "Aria"}
        print("✓ cast_ballot returns strict JSON with a roster-valid DM candidate")

        try:
            await agent_one.cast_ballot("   ", candidate_roster)
            print("✗ Blank master quest should have failed validation")
        except ValueError:
            print("✓ Blank master quest correctly rejected")

        try:
            await agent_one.cast_ballot(
                "Build an event bus",
                "Candidate Roster\n================\nNo active candidates.",
            )
            print("✗ Empty candidate roster should have failed validation")
        except ValueError:
            print("✓ Empty candidate roster correctly rejected")

        try:
            await agent_one.cast_ballot("Broken ballot payload", candidate_roster)
            print("✗ Unparsable ballot payload should have failed validation")
        except RuntimeError:
            print("✓ Unparsable ballot payload correctly rejected")

        try:
            await agent_one.cast_ballot("Wrong key payload", candidate_roster)
            print("✗ Ballot with unexpected keys should have failed validation")
        except ValueError:
            print("✓ Ballot with unexpected keys correctly rejected")

        try:
            await agent_one.cast_ballot("Unknown candidate quest", candidate_roster)
            print("✗ Ballot selecting a non-roster candidate should have failed validation")
        except ValueError:
            print("✓ Ballot selecting a non-roster candidate correctly rejected")

        wallet_agent = Agent(name="Tessa", expertise=["testing"], wallet_balance=5.0)
        try:
            assert wallet_agent.available_balance == 5.0
            await wallet_agent.lock_stake(1.0)
            assert wallet_agent.wallet_balance == 5.0
            assert wallet_agent.available_balance == 4.0
            assert wallet_agent.escrow_balance == 1.0

            await wallet_agent.release_stake(0.25)
            assert wallet_agent.available_balance == 4.25
            assert wallet_agent.escrow_balance == 0.75

            await wallet_agent.settle_pass_result(0.75, 2.0)
            assert wallet_agent.wallet_balance == 7.0
            assert wallet_agent.available_balance == 7.0
            assert wallet_agent.escrow_balance == 0.0

            await wallet_agent.debit(1.5)
            assert wallet_agent.wallet_balance == 5.5
            await wallet_agent.credit(0.5)
            assert wallet_agent.wallet_balance == 6.0

            await wallet_agent.lock_stake(1.0)
            await wallet_agent.settle_fail_result(1.0, 0.5)
            assert wallet_agent.wallet_balance == 4.5
            assert wallet_agent.available_balance == 4.5
            assert wallet_agent.escrow_balance == 0.0
            print("✓ Wallet credit, debit, escrow, and tester settlement operations work correctly")

            concurrent_agent = Agent(name="Locke", expertise=["python"], wallet_balance=6.0)
            try:
                await concurrent_agent.lock_stake(1.5)
                await asyncio.gather(
                    concurrent_agent.credit(1.0),
                    concurrent_agent.debit(0.5),
                    concurrent_agent.release_stake(0.5),
                )
                assert concurrent_agent.wallet_balance == 6.5
                assert concurrent_agent.escrow_balance == 1.0
                assert concurrent_agent.available_balance == 5.5
                print("✓ Wallet operations remain consistent under concurrent access")
            finally:
                await concurrent_agent.close()

            try:
                await wallet_agent.lock_stake(10)
                print("✗ Oversized escrow should have failed validation")
            except ValueError:
                print("✓ Oversized escrow correctly rejected")

            try:
                await wallet_agent.debit(10)
                print("✗ Oversized debit should have failed validation")
            except ValueError:
                print("✓ Oversized debit correctly rejected")
        finally:
            await wallet_agent.close()

        bard_events = []

        async def bard_notifier(notification):
            bard_events.append(notification)

        bankrupt_agent = Agent(
            name="Nyx",
            expertise=["bug fixing"],
            wallet_balance=1.0,
            bard_notifier=bard_notifier,
        )
        try:
            assert bankrupt_agent.banished is False
            assert bankrupt_agent.in_council is True

            await bankrupt_agent.debit(1.0)

            assert bankrupt_agent.wallet_balance == 0.0
            assert bankrupt_agent.available_balance == 0.0
            assert bankrupt_agent.banished is True
            assert bankrupt_agent.in_council is False
            assert len(bankrupt_agent.bard_notifications) == 1
            assert len(bard_events) == 1
            assert bard_events[0]["event"] == "agent_banished"
            assert bard_events[0]["agent_name"] == "Nyx"
            print("✓ Bankruptcy flips the banished flag and removes the agent from the council")
            print("✓ Bankruptcy triggers an immediate Bard notification")

            await bankrupt_agent.credit(0.5)
            assert bankrupt_agent.wallet_balance == 0.5
            assert bankrupt_agent.banished is True
            assert bankrupt_agent.in_council is False
            assert len(bard_events) == 1
            print("✓ Bankruptcy notification only fires once and banishment persists")
        finally:
            await bankrupt_agent.close()

        try:
            Agent(name=" ", expertise=["python"])
            print("✗ Blank agent name should have failed validation")
        except ValueError:
            print("✓ Blank agent name correctly rejected")

        try:
            Agent(name="Mira", expertise=["python", " "])
            print("✗ Blank expertise string should have failed validation")
        except ValueError:
            print("✓ Blank expertise string correctly rejected")

        try:
            agent_one.build_internal_prompt("   ")
            print("✗ Blank task prompt should have failed validation")
        except ValueError:
            print("✓ Blank task prompt correctly rejected")

        try:
            agent_one.calculate_stake(101)
            print("✗ Confidence above 100 should have failed validation")
        except ValueError:
            print("✓ Confidence above 100 correctly rejected")

        try:
            agent_one.calculate_stake(-1)
            print("✗ Confidence below 0 should have failed validation")
        except ValueError:
            print("✓ Confidence below 0 correctly rejected")
    finally:
        if agent_one is not None:
            await agent_one.close()
        if agent_two is not None:
            await agent_two.close()
        await runner.cleanup()


def main():
    asyncio.run(test_agent_identity_constructor())


if __name__ == "__main__":
    main()
