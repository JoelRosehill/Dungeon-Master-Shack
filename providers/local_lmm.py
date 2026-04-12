import aiohttp
import json
from typing import AsyncGenerator, Optional


class LocalLLM:
    """
    Async network bridge for local LLM providers like Ollama or LM Studio.
    Uses aiohttp for non-blocking requests with persistent session management.
    """
    
    def __init__(self, endpoint: str = "http://localhost:11434", model: str = "llama2"):
        """
        Initialize the LocalLLM client.
        
        Args:
            endpoint: Base URL for the LLM service (Ollama/LM Studio)
            model: Default model name to use for generation
        """
        self.endpoint = endpoint.rstrip('/')
        self.model = model
        self.session: Optional[aiohttp.ClientSession] = None
    
    async def __aenter__(self):
        """Async context manager entry - creates persistent session."""
        await self._ensure_session()
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit - closes session."""
        await self.close()
    
    async def _ensure_session(self):
        """Ensure aiohttp session exists."""
        if self.session is None or self.session.closed:
            self.session = aiohttp.ClientSession()
    
    async def close(self):
        """Close the aiohttp session."""
        if self.session and not self.session.closed:
            await self.session.close()
    
    async def generate(
        self, 
        prompt: str, 
        model: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
        stream: bool = False
    ) -> AsyncGenerator[str, None] | str:
        """
        Generate text from the local LLM.
        
        Args:
            prompt: Input prompt for text generation
            model: Model name to use (defaults to instance model)
            temperature: Sampling temperature (0.0 to 1.0)
            max_tokens: Maximum tokens to generate
            stream: Whether to stream the response
            
        Returns:
            Generated text (string) or async generator of chunks if streaming
        """
        await self._ensure_session()
        
        model_to_use = model or self.model
        url = f"{self.endpoint}/api/generate"
        
        payload = {
            "model": model_to_use,
            "prompt": prompt,
            "temperature": temperature,
            "stream": stream
        }
        
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        
        # Ollama/LM Studio compatible payload adjustment
        if "lmstudio" in self.endpoint.lower():
            payload = {
                "model": model_to_use,
                "prompt": prompt,
                "temperature": temperature,
                "max_tokens": max_tokens or -1,
                "stream": stream
            }
        
        async with self.session.post(url, json=payload) as response:
            if response.status != 200:
                error_text = await response.text()
                raise Exception(f"LLM generation failed: {response.status} - {error_text}")
            
            if stream:
                # Return async generator for streaming response
                async def stream_generator():
                    async for line in response.content:
                        if line:
                            try:
                                data = json.loads(line.decode('utf-8'))
                                if 'response' in data:
                                    yield data['response']
                                elif 'error' in data:
                                    raise Exception(f"LLM error: {data['error']}")
                            except json.JSONDecodeError:
                                # Skip invalid JSON lines
                                continue
                return stream_generator()
            else:
                # Return complete response
                data = await response.json()
                if 'response' in data:
                    return data['response']
                elif 'error' in data:
                    raise Exception(f"LLM error: {data['error']}")
                else:
                    # Fallback for different response formats
                    return str(data)