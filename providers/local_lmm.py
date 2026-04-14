import asyncio
import aiohttp
import json
from typing import AsyncGenerator, Optional, Dict, Any, List
from .markdown_utils import enforce_json_format, process_llm_response


class LocalLLM:
    """
    Async network bridge for local LLM providers like Ollama or LM Studio.
    Uses aiohttp for non-blocking requests with persistent session management.
    """
    
    def __init__(
        self,
        endpoint: str = "http://localhost:11434",
        model: str = "llama2",
        request_timeout: float = 30.0,
    ):
        """
        Initialize the LocalLLM client.
        
        Args:
            endpoint: Base URL for the LLM service (Ollama/LM Studio)
            model: Default model name to use for generation
            request_timeout: Maximum seconds to wait for the provider before returning a fallback error
        """
        self.endpoint = endpoint.rstrip('/')
        self.model = model
        self.request_timeout = request_timeout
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

    def _is_lmstudio_endpoint(self) -> bool:
        """Treat the default LM Studio localhost port as an LM Studio endpoint."""
        normalized_endpoint = self.endpoint.lower()
        return "lmstudio" in normalized_endpoint or normalized_endpoint.endswith(":1234")

    def _build_error_response(
        self,
        error_type: str,
        message: str,
        model_to_use: str,
        raw_response: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Return a standardized provider fallback payload."""
        error_response = {
            "success": False,
            "error_type": error_type,
            "message": message,
            "model": model_to_use,
            "endpoint": self.endpoint,
        }
        if raw_response is not None:
            error_response["raw_response"] = raw_response
        return error_response

    async def _post_with_timeout(self, url: str, payload: Dict[str, Any]) -> aiohttp.ClientResponse:
        """Apply an asyncio timeout to the outbound provider request."""
        return await asyncio.wait_for(
            self.session.post(url, json=payload),
            timeout=self.request_timeout,
        )

    async def _read_text_with_timeout(self, response: aiohttp.ClientResponse) -> str:
        """Read response text with the configured timeout."""
        return await asyncio.wait_for(response.text(), timeout=self.request_timeout)

    async def _read_json_with_timeout(self, response: aiohttp.ClientResponse) -> Dict[str, Any]:
        """Read JSON response with the configured timeout."""
        return await asyncio.wait_for(response.json(), timeout=self.request_timeout)

    def _build_payload(
        self,
        prompt: str,
        model_to_use: str,
        temperature: float,
        max_tokens: Optional[int],
        stream: bool,
        json_format: bool,
    ) -> Dict[str, Any]:
        payload = {
            "model": model_to_use,
            "prompt": prompt,
            "temperature": temperature,
            "stream": stream,
        }

        if max_tokens is not None:
            payload["max_tokens"] = max_tokens

        if self._is_lmstudio_endpoint() and max_tokens is None:
            payload["max_tokens"] = -1

        if json_format:
            payload = enforce_json_format(payload)

        return payload

    def _process_response_text(
        self,
        response_text: str,
        json_format: bool,
        model_to_use: str,
    ) -> str | Dict[str, Any] | List[Any]:
        if json_format:
            processed = process_llm_response(response_text)
            if isinstance(processed, (dict, list)):
                return processed
            return self._build_error_response(
                "parse_error",
                "LLM returned an unparsable JSON response",
                model_to_use,
                raw_response=response_text,
            )
        return response_text

    async def _stream_response(
        self,
        url: str,
        payload: Dict[str, Any],
        json_format: bool,
        model_to_use: str,
    ) -> AsyncGenerator[str, None]:
        try:
            response = await self._post_with_timeout(url, payload)
            async with response:
                if response.status != 200:
                    error_text = await self._read_text_with_timeout(response)
                    yield json.dumps(
                        self._build_error_response(
                            "provider_error",
                            f"LLM generation failed: {response.status} - {error_text}",
                            model_to_use,
                            raw_response=error_text,
                        )
                    )
                    return

                iterator = response.content.__aiter__()
                while True:
                    try:
                        line = await asyncio.wait_for(
                            iterator.__anext__(),
                            timeout=self.request_timeout,
                        )
                    except StopAsyncIteration:
                        break

                    if not line:
                        continue

                    decoded_line = line.decode("utf-8").strip()
                    if not decoded_line:
                        continue

                    try:
                        data = json.loads(decoded_line)
                    except json.JSONDecodeError:
                        yield json.dumps(
                            self._build_error_response(
                                "parse_error",
                                "LLM returned an unparsable streamed response",
                                model_to_use,
                                raw_response=decoded_line,
                            )
                        )
                        return

                    if "error" in data:
                        yield json.dumps(
                            self._build_error_response(
                                "provider_error",
                                f"LLM error: {data['error']}",
                                model_to_use,
                                raw_response=decoded_line,
                            )
                        )
                        return
                    if "response" not in data:
                        yield json.dumps(
                            self._build_error_response(
                                "provider_error",
                                "LLM response did not include a 'response' field",
                                model_to_use,
                                raw_response=decoded_line,
                            )
                        )
                        return

                    processed = self._process_response_text(
                        data["response"],
                        json_format,
                        model_to_use,
                    )
                    if isinstance(processed, (dict, list)):
                        yield json.dumps(processed)
                        if isinstance(processed, dict) and processed.get("success") is False:
                            return
                    else:
                        yield processed
        except asyncio.TimeoutError:
            yield json.dumps(
                self._build_error_response(
                    "timeout",
                    f"LLM request timed out after {self.request_timeout} seconds",
                    model_to_use,
                )
            )
        except aiohttp.ClientError as exc:
            yield json.dumps(
                self._build_error_response(
                    "provider_error",
                    str(exc),
                    model_to_use,
                )
            )
        except Exception as exc:
            yield json.dumps(
                self._build_error_response(
                    "provider_error",
                    str(exc),
                    model_to_use,
                )
            )
    
    async def generate(
        self, 
        prompt: str, 
        model: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
        stream: bool = False,
        json_format: bool = False
    ) -> AsyncGenerator[str, None] | str | Dict[str, Any] | List[Any]:
        """
        Generate text from the local LLM.
        
        Args:
            prompt: Input prompt for text generation
            model: Model name to use (defaults to instance model)
            temperature: Sampling temperature (0.0 to 1.0)
            max_tokens: Maximum tokens to generate
            stream: Whether to stream the response
            json_format: Whether to enforce JSON output format
            
        Returns:
            Generated text, parsed JSON, or a standardized fallback error object on failure.
        """
        await self._ensure_session()
        
        model_to_use = model or self.model
        url = f"{self.endpoint}/api/generate"
        payload = self._build_payload(
            prompt=prompt,
            model_to_use=model_to_use,
            temperature=temperature,
            max_tokens=max_tokens,
            stream=stream,
            json_format=json_format,
        )

        if stream:
            return self._stream_response(url, payload, json_format, model_to_use)

        try:
            response = await self._post_with_timeout(url, payload)
            async with response:
                if response.status != 200:
                    error_text = await self._read_text_with_timeout(response)
                    return self._build_error_response(
                        "provider_error",
                        f"LLM generation failed: {response.status} - {error_text}",
                        model_to_use,
                        raw_response=error_text,
                    )

                try:
                    data = await self._read_json_with_timeout(response)
                except (aiohttp.ContentTypeError, json.JSONDecodeError):
                    raw_response = await self._read_text_with_timeout(response)
                    return self._build_error_response(
                        "parse_error",
                        "LLM returned an unparsable API response",
                        model_to_use,
                        raw_response=raw_response,
                    )

                if 'response' in data:
                    return self._process_response_text(data['response'], json_format, model_to_use)
                if 'error' in data:
                    return self._build_error_response(
                        "provider_error",
                        f"LLM error: {data['error']}",
                        model_to_use,
                        raw_response=json.dumps(data),
                    )

                return self._build_error_response(
                    "provider_error",
                    "LLM response did not include a 'response' field",
                    model_to_use,
                    raw_response=json.dumps(data),
                )
        except asyncio.TimeoutError:
            return self._build_error_response(
                "timeout",
                f"LLM request timed out after {self.request_timeout} seconds",
                model_to_use,
            )
        except aiohttp.ClientError as exc:
            return self._build_error_response(
                "provider_error",
                str(exc),
                model_to_use,
            )
        except Exception as exc:
            return self._build_error_response(
                "provider_error",
                str(exc),
                model_to_use,
            )
