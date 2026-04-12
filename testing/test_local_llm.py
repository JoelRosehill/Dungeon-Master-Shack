import asyncio
import sys
import os

# Add the project root to the path so we can import from providers
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from providers.local_lmm import LocalLLM


async def test_local_llm():
    """Test the LocalLLM class functionality."""
    
    # Test with default endpoint and model
    async with LocalLLM() as llm:
        print("Testing non-streaming generation...")
        try:
            # This will fail if no local LLM is running, but demonstrates the interface
            response = await llm.generate("Hello, how are you?", max_tokens=10)
            print(f"Response: {response}")
        except Exception as e:
            print(f"Expected error (no LLM running): {e}")
    
    # Test with custom endpoint and model
    llm_custom = LocalLLM(endpoint="http://localhost:1234", model="mistral")
    try:
        await llm_custom._ensure_session()
        print("\nTesting streaming generation...")
        try:
            # This will fail if no local LLM is running, but demonstrates the interface
            stream = await llm_custom.generate("Tell me a joke", stream=True, max_tokens=20)
            if hasattr(stream, '__aiter__'):
                print("Streaming response chunks:")
                async for chunk in stream:
                    print(f"Chunk: {chunk}")
            else:
                print(f"Non-stream response: {stream}")
        except Exception as e:
            print(f"Expected error (no LLM running): {e}")
        finally:
            await llm_custom.close()
    except Exception as e:
        print(f"Setup error: {e}")


if __name__ == "__main__":
    asyncio.run(test_local_llm())