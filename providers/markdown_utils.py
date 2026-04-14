"""
Utility functions for processing AI responses, including stripping markdown formatting
and enforcing JSON output format.
"""
import re
import json
from typing import Any, Dict, List, Optional, Union


StructuredJSON = Union[Dict[str, Any], List[Any]]


def strip_markdown(text: str) -> str:
    """
    Strip markdown backticks and surrounding whitespace from AI responses.
    
    Args:
        text: Raw AI response that may contain markdown formatting
        
    Returns:
        Cleaned text with markdown removed
    """
    if not text:
        return text
    
    # Remove triple backticks with optional language identifier.
    def _replace_triple_backticks(match):
        return match.group(1).strip()

    pattern = r'```(?:\w+)?\s*\n?(.*?)\n?\s*```'
    result = re.sub(pattern, _replace_triple_backticks, text, flags=re.DOTALL)
    
    # Remove single backticks
    result = re.sub(r'`([^`]+)`', r'\1', result)
    
    # If no markdown found, return stripped text
    return result.strip()


def extract_json_from_text(text: str) -> Optional[StructuredJSON]:
    """
    Attempt to extract valid JSON from text that may contain other content.
    
    Args:
        text: Text that may contain JSON
        
    Returns:
        Parsed JSON object if found, None otherwise
    """
    if not text:
        return None
    
    # First try to parse the entire text as JSON
    try:
        return json.loads(text.strip())
    except json.JSONDecodeError:
        pass
    
    # Look for JSON object patterns in the text
    # Match {...} patterns
    json_pattern = r'\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}'
    matches = re.findall(json_pattern, text, re.DOTALL)
    
    for match in matches:
        try:
            return json.loads(match)
        except json.JSONDecodeError:
            continue
    
    # Look for JSON array patterns
    array_pattern = r'\[[^\[\]]*(?:\[[^\[\]]*\][^\[\]]*)*\]'
    matches = re.findall(array_pattern, text, re.DOTALL)
    
    for match in matches:
        try:
            return json.loads(match)
        except json.JSONDecodeError:
            continue
    
    return None


def enforce_json_format(payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Add JSON format flag to API payload to force structural output from local engines.
    
    Args:
        payload: Original API payload
        
    Returns:
        Modified payload with JSON format enforcement
    """
    # Create a copy to avoid modifying the original
    modified_payload = payload.copy()
    if 'messages' in modified_payload:
        modified_payload['messages'] = [
            message.copy() if isinstance(message, dict) else message
            for message in modified_payload['messages']
        ]
    
    # Add parameters that encourage JSON output for different local LLM formats
    # Ollama format
    if 'format' not in modified_payload:
        modified_payload['format'] = 'json'
    
    # Some engines use different parameter names
    modified_payload['response_format'] = {'type': 'json_object'}
    
    # Add instruction to prompt if it exists
    if 'prompt' in modified_payload:
        modified_payload['prompt'] = (
            f"You must respond with valid JSON only. Do not include any explanatory text. "
            f"{modified_payload['prompt']}"
        )
    elif 'messages' in modified_payload:
        # For chat formats, add a system message
        system_msg = {
            "role": "system",
            "content": "You must respond with valid JSON only. Do not include any explanatory text."
        }
        # Insert at beginning of messages if not already present
        if not modified_payload['messages'] or modified_payload['messages'][0].get('role') != 'system':
            modified_payload['messages'].insert(0, system_msg)
        else:
            # Update existing system message
            modified_payload['messages'][0]['content'] = (
                "You must respond with valid JSON only. Do not include any explanatory text. "
                + modified_payload['messages'][0]['content']
            )
    
    return modified_payload


def clean_and_parse_ai_response(raw_response: str) -> Union[StructuredJSON, str]:
    """
    Clean an AI response by stripping markdown and attempting to parse as JSON.
    
    Args:
        raw_response: Raw response from the AI
        
    Returns:
        Parsed JSON object if successful, cleaned string otherwise
    """
    # Strip markdown formatting
    cleaned = strip_markdown(raw_response)
    
    # Try to extract JSON
    json_result = extract_json_from_text(cleaned)
    if json_result is not None:
        return json_result
    
    # Return cleaned text if no JSON found
    return cleaned


# Convenience functions for common use cases
def prepare_llm_payload(base_payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Prepare an LLM payload with JSON formatting enforcement.
    
    Args:
        base_payload: Base payload for the LLM request
        
    Returns:
        Payload configured to request JSON output
    """
    return enforce_json_format(base_payload)


def process_llm_response(raw_response: str) -> Union[StructuredJSON, str]:
    """
    Process a raw LLM response by cleaning and attempting JSON parsing.
    
    Args:
        raw_response: Raw response from the LLM
        
    Returns:
        Parsed JSON if valid JSON found, cleaned string otherwise
    """
    return clean_and_parse_ai_response(raw_response)
