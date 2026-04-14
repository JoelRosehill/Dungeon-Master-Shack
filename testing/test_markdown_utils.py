"""
Test script to verify markdown utility functions work correctly.
"""
import sys
import os

# Add the project root to the path so we can import from providers
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from providers.markdown_utils import (
    strip_markdown,
    extract_json_from_text,
    enforce_json_format,
    clean_and_parse_ai_response,
    prepare_llm_payload,
    process_llm_response
)


def test_strip_markdown():
    """Test the strip_markdown function."""
    print("Testing strip_markdown function...")
    
    # Test plain text (no markdown)
    assert strip_markdown("Hello world") == "Hello world"
    print("✓ Plain text unchanged")
    
    # Test text with surrounding whitespace
    assert strip_markdown("  Hello world  ") == "Hello world"
    print("✓ Surrounding whitespace stripped")
    
    # Test triple backticks without language
    assert strip_markdown("```\nprint('hello')\n```") == "print('hello')"
    print("✓ Triple backticks without language stripped")
    
    # Test triple backticks with language
    assert strip_markdown("```python\nprint('hello')\n```") == "print('hello')"
    print("✓ Triple backticks with language stripped")
    
    # Test single backticks
    assert strip_markdown("`print('hello')`") == "print('hello')"
    print("✓ Single backticks stripped")
    
    # Test mixed content with markdown
    assert strip_markdown("Here's some code:\n```\nprint('hello')\n```\nThat's it.") == "Here's some code:\nprint('hello')\nThat's it."
    print("✓ Mixed content handled correctly")
    
    # Test multiple code blocks (should preserve surrounding content while stripping fences)
    result = strip_markdown("```\nfirst\n```\nsome text\n```\nsecond\n```")
    assert result == "first\nsome text\nsecond"
    print("✓ Multiple code blocks handled correctly")


def test_extract_json_from_text():
    """Test the extract_json_from_text function."""
    print("\nTesting extract_json_from_text function...")
    
    # Test valid JSON
    assert extract_json_from_text('{"name": "test", "value": 42}') == {"name": "test", "value": 42}
    print("✓ Valid JSON extracted")
    
    # Test JSON with whitespace
    assert extract_json_from_text('  {"name": "test"}  ') == {"name": "test"}
    print("✓ JSON with whitespace extracted")
    
    # Test JSON embedded in text
    text = 'The result is {"status": "success", "data": [1, 2, 3]} and that\'s all.'
    assert extract_json_from_text(text) == {"status": "success", "data": [1, 2, 3]}
    print("✓ JSON embedded in text extracted")
    
    # Test invalid JSON
    assert extract_json_from_text('{"name": "test", "value":') is None
    print("✓ Invalid JSON correctly returns None")
    
    # Test no JSON
    assert extract_json_from_text('Just plain text here') is None
    print("✓ No JSON correctly returns None")
    
    # Test JSON array
    assert extract_json_from_text('[1, 2, {"name": "test"}]') == [1, 2, {"name": "test"}]
    print("✓ JSON array extracted")


def test_enforce_json_format():
    """Test the enforce_json_format function."""
    print("\nTesting enforce_json_format function...")
    
    # Test basic payload
    payload = {"model": "test", "prompt": "Hello world"}
    result = enforce_json_format(payload)
    assert result["format"] == "json"
    assert result["response_format"] == {"type": "json_object"}
    assert "You must respond with valid JSON only" in result["prompt"]
    print("✓ Basic payload formatted for JSON output")
    
    # Test payload with existing format
    payload = {"model": "test", "prompt": "Hello world", "format": "xml"}
    result = enforce_json_format(payload)
    assert result["format"] == "xml"  # Should not overwrite existing format
    assert result["response_format"] == {"type": "json_object"}
    print("✓ Existing format parameter preserved")
    
    # Test payload with messages (chat format)
    payload = {
        "model": "test",
        "messages": [
            {"role": "user", "content": "Hello"}
        ]
    }
    original_messages = [message.copy() for message in payload["messages"]]
    result = enforce_json_format(payload)
    assert result["messages"][0]["role"] == "system"
    assert "You must respond with valid JSON only" in result["messages"][0]["content"]
    assert result["messages"][1]["role"] == "user"
    assert payload["messages"] == original_messages
    print("✓ Chat format handled correctly")
    
    # Test payload with existing system message
    payload = {
        "model": "test",
        "messages": [
            {"role": "system", "content": "You are a helpful assistant"},
            {"role": "user", "content": "Hello"}
        ]
    }
    result = enforce_json_format(payload)
    assert "You must respond with valid JSON only" in result["messages"][0]["content"]
    assert "You are a helpful assistant" in result["messages"][0]["content"]
    print("✓ Existing system message updated correctly")


def test_clean_and_parse_ai_response():
    """Test the clean_and_parse_ai_response function."""
    print("\nTesting clean_and_parse_ai_response function...")
    
    # Test plain text response
    assert clean_and_parse_ai_response("Hello world") == "Hello world"
    print("✓ Plain text returned as-is")
    
    # Test markdown wrapped plain text
    assert clean_and_parse_ai_response("```\nHello world\n```") == "Hello world"
    print("✓ Markdown wrapped plain text cleaned")
    
    # Test valid JSON response
    assert clean_and_parse_ai_response('{"status": "complete"}') == {"status": "complete"}
    print("✓ Valid JSON response parsed")
    
    # Test markdown wrapped JSON
    response = '```\n{"status": "complete", "data": [1, 2, 3]}\n```'
    assert clean_and_parse_ai_response(response) == {"status": "complete", "data": [1, 2, 3]}
    print("✓ Markdown wrapped JSON parsed correctly")

    # Test markdown wrapped JSON array
    response = '```\n[1, 2, 3]\n```'
    assert clean_and_parse_ai_response(response) == [1, 2, 3]
    print("✓ Markdown wrapped JSON array parsed correctly")
    
    # Test JSON with extra text
    response = 'Here is the result:\n{"status": "complete"}\nEnd of response.'
    assert clean_and_parse_ai_response(response) == {"status": "complete"}
    print("✓ JSON with extra text extracted correctly")
    
    # Test invalid JSON (should return cleaned text)
    assert clean_and_parse_ai_response('{"status": "complete"') == '{"status": "complete"'
    print("✓ Invalid JSON returns cleaned text")


def test_prepare_llm_payload():
    """Test the prepare_llm_payload function."""
    print("\nTesting prepare_llm_payload function...")
    
    payload = {"model": "test", "prompt": "Generate code"}
    result = prepare_llm_payload(payload)
    
    assert result["format"] == "json"
    assert result["response_format"] == {"type": "json_object"}
    assert "You must respond with valid JSON only" in result["prompt"]
    print("✓ LLM payload prepared for JSON output")


def test_process_llm_response():
    """Test the process_llm_response function."""
    print("\nTesting process_llm_response function...")
    
    # Test with plain text
    assert process_llm_response("Hello world") == "Hello world"
    print("✓ Plain text processed correctly")
    
    # Test with JSON
    assert process_llm_response('{"status": "done"}') == {"status": "done"}
    print("✓ JSON processed correctly")
    
    # Test with markdown wrapped JSON
    response = '```\n{"status": "done", "percentage": 100}\n```'
    assert process_llm_response(response) == {"status": "done", "percentage": 100}
    print("✓ Markdown wrapped JSON processed correctly")

    # Test with JSON array
    assert process_llm_response('[1, 2, 3]') == [1, 2, 3]
    print("✓ JSON array processed correctly")


def main():
    """Run all tests."""
    print("Running markdown utility tests...\n")
    
    test_strip_markdown()
    test_extract_json_from_text()
    test_enforce_json_format()
    test_clean_and_parse_ai_response()
    test_prepare_llm_payload()
    test_process_llm_response()
    
    print("\n✅ All markdown utility tests passed!")


if __name__ == "__main__":
    main()
