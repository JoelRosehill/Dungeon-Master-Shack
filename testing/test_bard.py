"""Test script to verify TheBard identity and narration persona."""
import asyncio
import os
import sys

from aiohttp import web

# Add the project root to the path so we can import local packages
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from entities import TheBard


async def _handle_generate(request):
    payload = await request.json()
    if "single, punchy paragraph" in payload.get("prompt", ""):
        return web.json_response({"response": "The torches flare.\nAria drives the quest through the gauntlet."})
    return web.json_response({"response": f"Narrated: {payload.get('prompt', '')}"})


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


async def test_bard_identity():
    """Verify TheBard initialization and persona prompt behavior."""
    print("Testing TheBard chronicler identity...")

    runner, endpoint = await _start_test_server()
    bard_one = None
    bard_two = None

    try:
        bard_one = TheBard(endpoint=endpoint, model="bard-alpha")
        bard_two = TheBard(name="Lyra", endpoint=endpoint, model="bard-beta", memory_window_size=2)

        assert bard_one.name == "The Bard"
        assert bard_one.expertise == ["narration", "log interpretation", "status reporting"]
        assert bard_one.wallet_balance == 5.0
        print("✓ TheBard initializes with the chronicler identity defaults")

        prompt = bard_one.build_internal_prompt('{"event":"quest_verified","agent":"Aria"}')
        assert "You are the Bard of the Dungeon Master Shack." in prompt
        assert "witty, observant narrator" in prompt
        assert "Never invent events" in prompt
        assert "Bard name: The Bard" in prompt
        assert "Bard expertise: narration, log interpretation, status reporting" in prompt
        assert prompt.endswith('{"event":"quest_verified","agent":"Aria"}')
        print("✓ The Bardic Persona prompt enforces faithful, story-driven narration")

        assert bard_one.llm is not bard_two.llm
        assert bard_one.llm.model == "bard-alpha"
        assert bard_two.llm.model == "bard-beta"
        print("✓ Each Bard owns a dedicated LocalLLM instance")

        await bard_one.llm._ensure_session()
        await bard_two.llm._ensure_session()
        assert bard_one.llm.session is not bard_two.llm.session
        print("✓ Bard sessions are isolated from one another")

        narration = await bard_one.narrate_log('{"event":"agent_banished","agent":"Nyx"}')
        assert "Narrated:" in narration
        assert "You are the Bard of the Dungeon Master Shack." in narration
        assert "Never invent events" in narration
        assert narration.endswith('{"event":"agent_banished","agent":"Nyx"}')
        print("✓ TheBard narrate_log routes log narration through the Bardic persona")

        raw_event = {
            "event": "bid_placed",
            "agent": "Aria",
            "quest_id": "quest_001",
            "stake": 0.75,
        }
        stored_event = bard_one.observe_event(raw_event)
        raw_event["stake"] = 99.0

        assert stored_event["stake"] == 0.75
        assert bard_one.event_log[0]["stake"] == 0.75
        assert bard_one.pending_event_count() == 1
        queued_event = await asyncio.wait_for(bard_one.next_event(), timeout=0.01)
        assert queued_event == stored_event
        assert bard_one.pending_event_count() == 0
        print("✓ TheBard passively captures raw JSON events without mutating producer data")

        bard_one.observe_event({"event": "quest_failed", "quest_id": "quest_002"})
        bard_one.observe_event({"event_type": "dm_elected", "agent": "Lyra"})
        assert bard_one.pending_event_count() == 2
        next_events = [
            await asyncio.wait_for(bard_one.next_event(), timeout=0.01),
            await asyncio.wait_for(bard_one.next_event(), timeout=0.01),
        ]
        assert [event.get("event") or event.get("event_type") for event in next_events] == [
            "quest_failed",
            "dm_elected",
        ]
        print("✓ The event listener queue preserves event order for the narration loop")

        event_prompt = bard_one.build_event_prompt(
            {"event": "quest_failed", "agent": "Aria", "quest_id": "quest_404"}
        )
        assert "single, punchy paragraph" in event_prompt
        assert "high-stakes dungeon crawl" in event_prompt
        assert '"agent": "Aria"' in event_prompt
        assert '"event": "quest_failed"' in event_prompt
        print("✓ The narrative translation prompt combines the Bard persona with raw JSON event data")

        event_narration = await bard_one.narrate_event(
            {"event": "quest_failed", "agent": "Aria", "quest_id": "quest_404"}
        )
        assert event_narration == "The torches flare. Aria drives the quest through the gauntlet."
        print("✓ narrate_event returns a single punchy paragraph for terminal narration")

        stage_output = bard_one.format_stage_output(event_narration)
        debug_output = bard_one.format_debug_log({"event": "quest_failed", "quest_id": "quest_404"})
        assert stage_output.startswith("\033[95m[BARD]\033[0m ")
        assert event_narration in stage_output
        assert debug_output.startswith("\033[90m[DEBUG]\033[0m ")
        assert '"event": "quest_failed"' in debug_output
        assert stage_output != debug_output
        print("✓ CLI stage formatting makes Bard narration visually distinct from raw debug logs")

        staged_event = await bard_one.stage_event(
            {"event": "quest_verified", "agent": "Tessa", "quest_id": "quest_200"}
        )
        assert staged_event.startswith("\033[95m[BARD]\033[0m ")
        assert "The torches flare. Aria drives the quest through the gauntlet." in staged_event
        print("✓ stage_event returns terminal-ready narrated output")

        bard_one.observe_event({"event": "bid_accepted", "agent": "Mira", "quest_id": "quest_201"})
        queued_stage_output = await bard_one.stage_next_observed_event()
        assert queued_stage_output.startswith("\033[95m[BARD]\033[0m ")
        assert bard_one.pending_event_count() == 0
        print("✓ stage_next_observed_event bridges the passive queue into staged terminal narration")

        assert bard_two.memory_window_size == 2
        first_event = {"event": "bid_placed", "agent": "Aria", "quest_id": "quest_101"}
        second_event = {"event": "quest_failed", "agent": "Borin", "quest_id": "quest_102"}
        third_event = {"event": "dm_elected", "agent": "Lyra"}
        fourth_event = {"event": "quest_verified", "agent": "Tessa", "quest_id": "quest_103"}

        await bard_two.narrate_event(first_event)
        second_prompt = bard_two.build_event_prompt(second_event)
        assert '"event": "bid_placed"' in second_prompt
        assert '"quest_id": "quest_101"' in second_prompt

        await bard_two.narrate_event(second_event)
        third_prompt = bard_two.build_event_prompt(third_event)
        assert '"event": "bid_placed"' in third_prompt
        assert '"event": "quest_failed"' in third_prompt

        await bard_two.narrate_event(third_event)
        fourth_prompt = bard_two.build_event_prompt(fourth_event)
        assert '"event": "bid_placed"' not in fourth_prompt
        assert '"event": "quest_failed"' in fourth_prompt
        assert '"event": "dm_elected"' in fourth_prompt
        print("✓ The Bard short-term memory window carries only the most recent narrated events")

        try:
            bard_one.build_internal_prompt("   ")
            print("✗ Blank log prompt should have failed validation")
        except ValueError:
            print("✓ Blank log prompt correctly rejected")

        try:
            bard_one.format_stage_output("   ")
            print("✗ Blank stage output should have failed validation")
        except ValueError:
            print("✓ Blank stage output correctly rejected")

        try:
            bard_one.format_debug_log({})
            print("✗ Empty debug log should have failed validation")
        except ValueError:
            print("✓ Empty debug log correctly rejected")

        try:
            bard_one.observe_event({})
            print("✗ Empty event should have failed validation")
        except ValueError:
            print("✓ Empty event correctly rejected")

        try:
            bard_one.observe_event({"quest_id": "quest_003"})
            print("✗ Event without a type should have failed validation")
        except ValueError:
            print("✓ Event without a type correctly rejected")

        try:
            TheBard(endpoint=endpoint, memory_window_size=0)
            print("✗ Non-positive memory window should have failed validation")
        except ValueError:
            print("✓ Non-positive memory window correctly rejected")

        try:
            bard_one.build_event_prompt({"quest_id": "quest_004"})
            print("✗ build_event_prompt without an event type should have failed validation")
        except ValueError:
            print("✓ build_event_prompt without an event type correctly rejected")
    finally:
        if bard_one is not None:
            await bard_one.close()
        if bard_two is not None:
            await bard_two.close()
        await runner.cleanup()


def main():
    asyncio.run(test_bard_identity())


if __name__ == "__main__":
    main()
