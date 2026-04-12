import re
import json
from typing import Any, Dict, Optional

def strip_markdown_backticks(text: str) -> str:
    """
    Strip markdown backticks and excess whitespace from AI responses.
    
    Args:
        text (str): The raw AI response text that may contain markdown formatting
        
    Returns:
        str: Cleaned text with markdown backticks removed and whitespace stripped
    """
    if not text:
        return ""
    
    # Remove triple backticks with optional language specifier
    # Matches ```language\ncontent``` or ```\ncontent```
    text = re.sub(r'```[^\n]*\n?(.*?)\n?```', r'\1', text, flags=re.DOTALL)
    
    # Remove single backticks
    # Matches `content`
    text = re.sub(r'`([^`]*)`', r'\1', text)
    
    # Strip leading and trailing whitespace
    text = text.strip()
    
    return text

def format_api_payload_for_json(
    prompt: str, 
    model: str, 
    temperature: float = 0.7,
    max_tokens: Optional[int] = None,
    **kwargs
) -> Dict[str, Any]:
    """
    Format API payload to force JSON structural output from local engine.
    
    Args:
        prompt (str): The prompt to send to the AI model
        model (str): The model name to use
        temperature (float): Sampling temperature (default: 0.7)
        max_tokens (Optional[int]): Maximum tokens to generate
        **kwargs: Additional parameters to include in the payload
        
    Returns:
        Dict[str, Any]: Formatted payload with JSON format flag
    """
    payload = {
        "model": model,
        "prompt": prompt,
        "temperature": temperature,
        "stream": False
    }
    
    if max_tokens is not None:
        payload["max_tokens"] = max_tokens
    
    # Add JSON format flag to force structural output
    # This follows the format used by Ollama and similar local engines
    payload["format"] = "json"
    
    # Add any additional parameters
    payload.update(kwargs)
    
    return payload

def parse_ai_response(response_text: str) -> Dict[str, Any]:
    """
    Parse and clean AI response, attempting to extract valid JSON.
    
    Args:
        response_text (str): Raw response from AI model
        
    Returns:
        Dict[str, Any]: Parsed JSON object or empty dict if parsing fails
    """
    # First strip markdown formatting
    cleaned_text = strip_markdown_backticks(response_text)
    
    # Try to parse as JSON
    try:
        return json.loads(cleaned_text)
    except json.JSONDecodeError:
        # If direct parsing fails, try to find JSON-like content
        # Look for content between curly braces
        json_match = re.search(r'\{.*\}', cleaned_text, re.DOTALL)
        if json_match:
            try:
                return json.loads(json_match.group(0))
            except json.JSONDecodeError:
                pass
        
        # Return empty dict if all parsing attempts fail
        return {}

# Example usage
if __name__ == "__main__":
    # Test the markdown stripping
    test_input = """
    Here is the JSON response:
    
    ```json
    {
        "name": "John Doe",
        "age": 30,
        "city": "New York"
    }
    ```
    """
    
    print("Original:")
    print(test_input)
    print("\nCleaned:")
    print(strip_markdown_backticks(test_input))
    
    # Test API payload formatting
    print("\nAPI Payload:")
    payload = format_api_payload_for_json(
        prompt="What is the capital of France?",
        model="llama2",
        temperature=0.5
    )
    print(json.dumps(payload, indent=2))