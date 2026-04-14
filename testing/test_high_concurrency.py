"""
High-concurrency stress test for LocalLLM and the Shack economy models.
"""
import asyncio
import json
import os
import sys
from time import perf_counter

from aiohttp import web
from pydantic import ValidationError

# Add the project root to the path so we can import local packages
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from entities.models import Bid, BugReport, Quest
from providers.local_lmm import LocalLLM


TEST_CASES = [
    {
        "agent": "agent_001",
        "prompt": "agent_001 valid quest",
        "validator": Quest,
        "expected": "valid",
        "payload": {
            "id": "quest_101",
            "title": "Refactor the markdown parser",
            "description": "Clean up the markdown execution pipeline for the Shack.",
            "reward": 125.0,
            "required_skills": ["python", "testing"],
            "difficulty": 2,
            "max_participants": 2,
            "created_by": "agent_001",
            "expires_at": "2099-01-01T00:00:00",
        },
    },
    {
        "agent": "agent_002",
        "prompt": "agent_002 valid bid",
        "validator": Bid,
        "expected": "valid",
        "payload": {
            "id": "bid_201",
            "quest_id": "quest_101",
            "agent_id": "agent_002",
            "amount": 80.0,
            "proposal": "I can ship the parser update and verify the scripts.",
            "estimated_duration": 3.0,
        },
    },
    {
        "agent": "agent_003",
        "prompt": "agent_003 valid bug report",
        "validator": BugReport,
        "expected": "valid",
        "payload": {
            "id": "bug_301",
            "title": "Quest smoke test failed",
            "description": "The test queue captured a reproducible quest validation failure.",
            "entity_type": "quest",
            "entity_id": "quest_101",
            "failing_agent_id": "agent_003",
            "reported_by": "tester_001",
            "severity": "high",
            "failing_command": "python3 testing/test_pydantic_models.py",
            "stdout": "Running Pydantic model tests...",
            "stderr": "ValidationError: expired quest",
            "traceback": "Traceback (most recent call last): ValidationError: expired quest",
            "reproduction_steps": ["Create an expired quest", "Run the validation script"],
        },
    },
    {
        "agent": "agent_004",
        "prompt": "agent_004 garbage quest",
        "validator": Quest,
        "expected": "model_error",
        "payload": {
            "id": "   ",
            "title": "Broken quest",
            "description": "This payload should be rejected.",
            "reward": 40.0,
            "required_skills": ["python"],
            "difficulty": 2,
            "max_participants": 1,
            "created_by": "agent_004",
        },
    },
    {
        "agent": "agent_005",
        "prompt": "agent_005 garbage bid",
        "validator": Bid,
        "expected": "model_error",
        "payload": {
            "id": "bid_202",
            "quest_id": "quest_101",
            "agent_id": "agent_005",
            "amount": -10.0,
            "proposal": "This negative bid must fail.",
            "estimated_duration": 1.0,
        },
    },
    {
        "agent": "agent_006",
        "prompt": "agent_006 garbage bug report",
        "validator": BugReport,
        "expected": "model_error",
        "payload": {
            "id": "bug_302",
            "title": "Broken bug report",
            "description": "This should fail because the reporting metadata is incomplete.",
            "entity_type": "quest",
            "entity_id": "quest_101",
            "failing_agent_id": "agent_006",
            "reported_by": "   ",
            "severity": "medium",
            "failing_command": "python3 testing/test_local_llm.py",
            "traceback": "Traceback",
        },
    },
    {
        "agent": "agent_007",
        "prompt": "agent_007 valid quest",
        "validator": Quest,
        "expected": "valid",
        "payload": {
            "id": "quest_102",
            "title": "Add provider fallbacks",
            "description": "Protect the LocalLLM transport against failures.",
            "reward": 160.0,
            "required_skills": ["python", "aiohttp"],
            "difficulty": 3,
            "max_participants": 1,
            "created_by": "agent_007",
            "expires_at": "2099-06-01T00:00:00",
        },
    },
    {
        "agent": "agent_008",
        "prompt": "agent_008 expired quest",
        "validator": Quest,
        "expected": "model_error",
        "payload": {
            "id": "quest_103",
            "title": "Expired quest",
            "description": "This should be rejected because it is already expired.",
            "reward": 50.0,
            "required_skills": ["testing"],
            "difficulty": 1,
            "max_participants": 1,
            "created_by": "agent_008",
            "expires_at": "2000-01-01T00:00:00",
        },
    },
    {
        "agent": "agent_009",
        "prompt": "agent_009 valid bid",
        "validator": Bid,
        "expected": "valid",
        "payload": {
            "id": "bid_203",
            "quest_id": "quest_102",
            "agent_id": "agent_009",
            "amount": 95.0,
            "proposal": "I can harden the provider and keep the event loop responsive.",
            "estimated_duration": 4.5,
        },
    },
    {
        "agent": "agent_010",
        "prompt": "agent_010 unparsable json",
        "validator": None,
        "expected": "provider_parse_error",
        "payload": "not valid json at all",
    },
]

def _format_llm_response(payload):
    if isinstance(payload, str):
        return payload
    return f"```json\n{json.dumps(payload)}\n```"


async def _handle_generate(request):
    payload = await request.json()
    prompt = payload.get("prompt", "")
    case = next((candidate for candidate in TEST_CASES if candidate["prompt"] in prompt), None)
    if case is None:
        return web.Response(status=404, text="Unknown prompt")

    # Simulate real provider latency so concurrent overlap is measurable.
    await asyncio.sleep(0.05)
    return web.json_response({"response": _format_llm_response(case["payload"])})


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


async def _heartbeat(stop_event, ticks):
    while not stop_event.is_set():
        ticks.append(perf_counter())
        await asyncio.sleep(0.005)


async def _run_case(llm, case):
    response = await llm.generate(case["prompt"], json_format=True)

    if case["expected"] == "provider_parse_error":
        assert response["success"] is False
        assert response["error_type"] == "parse_error"
        return {
            "agent": case["agent"],
            "status": "provider_rejected",
            "detail": response["error_type"],
        }

    assert isinstance(response, dict)
    assert not (response.get("success") is False and "error_type" in response)

    try:
        case["validator"](**response)
    except ValidationError as exc:
        if case["expected"] != "model_error":
            raise
        return {
            "agent": case["agent"],
            "status": "model_rejected",
            "detail": f"{len(exc.errors())} validation errors",
        }

    if case["expected"] != "valid":
        raise AssertionError(f"{case['agent']} garbage payload unexpectedly validated")

    return {
        "agent": case["agent"],
        "status": "validated",
        "detail": case["validator"].__name__,
    }


async def test_high_concurrency():
    """Fire 10 simultaneous requests and validate mixed agent payloads."""
    print("Testing high-concurrency multi-agent traffic...")

    runner, endpoint = await _start_test_server()
    try:
        async with LocalLLM(endpoint=endpoint, model="stress-model", request_timeout=1.0) as llm:
            stop_event = asyncio.Event()
            ticks = []
            heartbeat_task = asyncio.create_task(_heartbeat(stop_event, ticks))

            started_at = perf_counter()
            try:
                results = await asyncio.gather(*[_run_case(llm, case) for case in TEST_CASES])
            finally:
                stop_event.set()
                await heartbeat_task

            elapsed = perf_counter() - started_at

            validated = [result for result in results if result["status"] == "validated"]
            model_rejected = [result for result in results if result["status"] == "model_rejected"]
            provider_rejected = [result for result in results if result["status"] == "provider_rejected"]

            assert len(results) == 10
            assert len(validated) == 5
            assert len(model_rejected) == 4
            assert len(provider_rejected) == 1
            assert elapsed < 0.35
            assert len(ticks) >= 5

            print(f"✓ Completed 10 simultaneous requests in {elapsed:.3f}s")
            print(f"✓ Event loop stayed responsive with {len(ticks)} heartbeat ticks")
            print(f"✓ Valid payloads accepted: {len(validated)}")
            print(f"✓ Garbage payloads rejected by models: {len(model_rejected)}")
            print(f"✓ Garbage payloads rejected by provider parsing: {len(provider_rejected)}")

            for result in results:
                print(f"  {result['agent']}: {result['status']} ({result['detail']})")

            print("\n✅ High-concurrency stress test passed!")
    finally:
        await runner.cleanup()


def main():
    asyncio.run(test_high_concurrency())


if __name__ == "__main__":
    main()
