import asyncio
import json
import sys
import os
from aiohttp import ClientConnectionResetError, web

# Add the project root to the path so we can import from providers
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from providers.local_lmm import LocalLLM


async def _handle_generate(request):
    payload = await request.json()
    prompt = payload.get("prompt", "")

    if "Provider failure" in prompt:
        return web.Response(status=500, text="Simulated provider failure")
    if "Slow response" in prompt:
        await asyncio.sleep(0.05)

    if payload.get("stream"):
        if "Slow stream" in prompt:
            await asyncio.sleep(0.05)

        response = web.StreamResponse(
            status=200,
            headers={"Content-Type": "application/json"},
        )
        try:
            await response.prepare(request)
        except (ClientConnectionResetError, ConnectionResetError):
            return response

        chunks = [{"response": "Hello"}, {"response": " world"}]
        if payload.get("format") == "json":
            chunks = [{"response": '```json\n{"status": "streaming"}\n```'}]
            if "JSON Array" in prompt:
                chunks = [{"response": '```json\n[1, 2, 3]\n```'}]

        for chunk in chunks:
            try:
                await response.write(f"{json.dumps(chunk)}\n".encode("utf-8"))
            except (ClientConnectionResetError, ConnectionResetError):
                return response

        try:
            await response.write_eof()
        except (ClientConnectionResetError, ConnectionResetError):
            return response
        return response

    if payload.get("format") == "json":
        if "Unparsable JSON" in prompt:
            return web.json_response({"response": "not valid json"})
        if "JSON Array" in prompt:
            return web.json_response({"response": '```json\n[1, 2, 3]\n```'})
        return web.json_response({"response": '```json\n{"status": "ok"}\n```'})

    return web.json_response({"response": "Hello there"})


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


async def _run_embedded_server_tests():
    runner, endpoint = await _start_test_server()
    try:
        async with LocalLLM(endpoint=endpoint, model="test-model") as llm:
            print("Testing non-streaming generation...")
            response = await llm.generate("Hello, how are you?", max_tokens=10)
            assert response == "Hello there"
            print(f"Response: {response}")

            print("\nTesting JSON-formatted generation...")
            response = await llm.generate("Return JSON", json_format=True)
            assert response == {"status": "ok"}
            print(f"JSON response: {response}")

            print("\nTesting JSON array generation...")
            response = await llm.generate("JSON Array", json_format=True)
            assert response == [1, 2, 3]
            print(f"JSON array response: {response}")

            print("\nTesting provider failure fallback...")
            response = await llm.generate("Provider failure")
            assert response["success"] is False
            assert response["error_type"] == "provider_error"
            assert "Simulated provider failure" in response["message"]
            print(f"Failure fallback: {response}")

            print("\nTesting unparsable JSON fallback...")
            response = await llm.generate("Unparsable JSON", json_format=True)
            assert response["success"] is False
            assert response["error_type"] == "parse_error"
            assert response["raw_response"] == "not valid json"
            print(f"Parse fallback: {response}")

            print("\nTesting streaming generation...")
            stream = await llm.generate("Tell me a joke", stream=True, max_tokens=20)
            chunks = []
            async for chunk in stream:
                chunks.append(chunk)
                print(f"Chunk: {chunk}")
            assert chunks == ["Hello", " world"]

            print("\nTesting streaming JSON generation...")
            stream = await llm.generate("Return JSON", stream=True, json_format=True)
            chunks = []
            async for chunk in stream:
                chunks.append(chunk)
                print(f"JSON chunk: {chunk}")
            assert chunks == ['{"status": "streaming"}']

            print("\nTesting streaming JSON array generation...")
            stream = await llm.generate("JSON Array", stream=True, json_format=True)
            chunks = []
            async for chunk in stream:
                chunks.append(chunk)
                print(f"JSON array chunk: {chunk}")
            assert chunks == ['[1, 2, 3]']

        async with LocalLLM(endpoint=endpoint, model="test-model", request_timeout=0.01) as llm:
            print("\nTesting timeout fallback...")
            response = await llm.generate("Slow response")
            assert response["success"] is False
            assert response["error_type"] == "timeout"
            print(f"Timeout fallback: {response}")

            print("\nTesting streaming timeout fallback...")
            stream = await llm.generate("Slow stream", stream=True)
            chunks = []
            async for chunk in stream:
                chunks.append(json.loads(chunk))
                print(f"Timeout chunk: {chunk}")
            assert len(chunks) == 1
            assert chunks[0]["success"] is False
            assert chunks[0]["error_type"] == "timeout"
    finally:
        await runner.cleanup()


async def _run_smoke_tests():
    print("\nSmoke testing local endpoints...")

    async with LocalLLM() as llm:
        response = await llm.generate("Hello, how are you?", max_tokens=10)
        print(f"Ollama result: {response}")

    llm_custom = LocalLLM(endpoint="http://localhost:1234", model="mistral")
    try:
        await llm_custom._ensure_session()
        stream = await llm_custom.generate("Tell me a joke", stream=True, max_tokens=20)
        if hasattr(stream, '__aiter__'):
            print("Streaming response chunks:")
            async for chunk in stream:
                print(f"Chunk: {chunk}")
        else:
            print(f"Non-stream response: {stream}")
    except Exception as e:
        print(f"Setup error: {e}")
    finally:
        await llm_custom.close()


async def test_local_llm():
    """Test the LocalLLM class functionality."""
    await _run_embedded_server_tests()
    await _run_smoke_tests()


if __name__ == "__main__":
    asyncio.run(test_local_llm())
