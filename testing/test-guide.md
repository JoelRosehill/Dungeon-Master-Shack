# Testing Guide for Dungeon Master Shack

This document explains all test and debug files in the testing/ directory, what they test, and how to run them.

## Overview

The testing/ directory contains:
- Unit tests for core components
- Debug scripts for quick verification
- Test utilities and helpers

All tests are designed to be run independently and verify specific functionality of the Shack framework.

## Test Files

### 1. test_markdown_utils.py

**What it tests:** Markdown utility functions in `providers/markdown_utils.py`

**Functions tested:**
- `strip_markdown()` - Removes markdown backticks and excess whitespace
- `extract_json_from_text()` - Extracts JSON objects from text
- `enforce_json_format()` - Modifies API payloads to force JSON output
- `clean_and_parse_ai_response()` - Combines markdown stripping and JSON parsing
- `prepare_llm_payload()` - Prepares LLM payloads with JSON formatting
- `process_llm_response()` - Processes LLM responses through the full pipeline

**Test cases cover:**
- Plain text handling
- Various markdown formatting (triple/single backticks)
- JSON extraction from embedded text
- Payload modification for different LLM formats (Ollama/LM Studio)
- Error handling for invalid inputs
- Edge cases (multiple code blocks, empty strings, etc.)

**How to run:**
```bash
# From project root:
python testing/test_markdown_utils.py

# Expected output:
# Running markdown utility tests...
#
# Testing strip_markdown function...
# ✓ Plain text unchanged
# ✓ Surrounding whitespace stripped
# ✓ Triple backticks without language stripped
# ✓ Triple backticks with language stripped
# ✓ Single backticks stripped
# ✓ Mixed content handled correctly
# ✓ Multiple code blocks - returns first match
#
# Testing extract_json_from_text function...
# ✓ Valid JSON extracted
# ✓ JSON with whitespace extracted
# ✓ JSON embedded in text extracted
# ✓ Invalid JSON correctly returns None
# ✓ No JSON correctly returns None
# ✓ JSON array extracted
#
# Testing enforce_json_format function...
# ✓ Basic payload formatted for JSON output
# ✓ Existing format parameter preserved
# ✓ Chat format handled correctly
# ✓ Existing system message updated correctly
#
# Testing clean_and_parse_ai_response function...
# ✓ Plain text returned as-is
# ✓ Markdown wrapped plain text cleaned
# ✓ Valid JSON response parsed
# ✓ Markdown wrapped JSON parsed correctly
# ✓ JSON with extra text extracted correctly
# ✓ Invalid JSON returns cleaned text
#
# Testing prepare_llm_payload function...
# ✓ LLM payload prepared for JSON output
#
# Testing process_llm_response function...
# ✓ Plain text processed correctly
# ✓ JSON processed correctly
# ✓ Markdown wrapped JSON processed correctly
#
# ✅ All markdown utility tests passed!
```

### 2. test_pydantic_models.py

**What it tests:** Pydantic models in `entities/models.py`

**Models tested:**
- Quest, QuestCreate, QuestUpdate, QuestStatus
- Bid, BidCreate, BidUpdate, BidStatus  
- Audit, AuditCreate, AuditAction
- QuestResponse, BidResponse, PaginatedResponse

**Validation tests include:**
- Field type validation (strings, integers, floats, enumerations)
- Field constraints (min/max lengths, ranges)
- Required field validation
- Custom validator functions (expiration dates, etc.)
- Partial update model behavior
- Error handling for invalid inputs

**Test cases cover:**
- Valid object creation with correct data types
- Invalid data rejection (negative values, empty strings, out-of-range values)
- Enum validation for status/action types
- Partial update functionality
- Custom validation logic (e.g., expiration after creation)

**How to run:**
```bash
# From project root:
python testing/test_pydantic_models.py

# Expected output:
# Running Pydantic model tests for Shack economy entities...
#
# Testing Quest model...
# ✓ Valid quest created: Defeat the Goblin King
#   Status: pending
#   Reward: 150.0
# ✓ Negative reward correctly rejected: ValidationError
# ✓ Empty title correctly rejected: ValidationError
# ✓ Invalid difficulty correctly rejected: ValidationError
#
# Testing Bid model...
# ✓ Valid bid created: agent_002 bidding 75.0 on quest_001
#   Status: pending
# ✓ Negative amount correctly rejected: ValidationError
# ✓ Empty proposal correctly rejected: ValidationError
#
# Testing Audit model...
# ✓ Valid audit created: quest_created on quest quest_001
#   Performed by: agent_001
# ✓ Invalid action correctly rejected: ValidationError
#
# Testing QuestUpdate model...
# ✓ Valid quest update: Updated: Defeat the Goblin King, reward: 200.0
# ✓ Invalid difficulty in update correctly rejected: ValidationError
#
# Testing BidUpdate model...
# ✓ Valid bid update: amount: 100.0, status: accepted
# ✓ Negative amount in update correctly rejected: ValidationError
#
# ✅ All Pydantic model tests completed!
```

### 3. test_local_llm.py

**What it tests:** LocalLLM class in `providers/local_lmm.py`

**Functionality tested:**
- Async context manager (__aenter__, __aexit__)
- Session management (_ensure_session, close)
- Non-streaming text generation
- Streaming text generation (async generator)
- Error handling when LLM service unavailable
- Custom endpoint and model configuration
- JSON format enforcement integration

**How to run:**
```bash
# From project root:
python testing/test_local_llm.py

# Expected output (when no LLM is running):
# Testing non-streaming generation...
# Expected error (no LLM running): LLM generation failed: 500 - Internal Server Error: Post "http://localhost:11434/api/generate": dial tcp [::1]:11434: connect: connection refused
#
# Testing streaming generation...
# Expected error (no LLM running): LLM generation failed: 500 - Internal Server Error: Post "http://localhost:1234/api/generate": dial tcp [::1]:1234: connect: connection refused
# Setup error: 
#
# When a local LLM is running (Ollama/LM Studio), the test will show actual responses.
```

### 4. debug_strip.py

**What it does:** Simple debugging script for `strip_markdown()` function

**Purpose:** Quick verification of markdown stripping behavior

**How to run:**
```bash
# From project root:
python testing/debug_strip.py

# Expected output:
# Input: "Here's some code:\n```\nprint('hello')\n```\nThat's it."
# Output: "Here's some code:\nprint('hello')\nThat's it."
# Expected: "Here's some code:\nprint('hello')\nThat's it."
```

### 5. debug_strip2.py

**What it does:** Extended debugging script for `strip_markdown()` function with multiple test cases

**Test cases included:**
1. Plain text: "Hello world"
2. Text with surrounding whitespace: "  Hello world  "
3. Triple backticks without language: "```\nprint('hello')\n```"
4. Triple backticks with language: "```python\nprint('hello')\n```"
5. Single backticks: "`print('hello')`"
6. Mixed content with markdown: "Here's some code:\n```\nprint('hello')\n```\nThat's it."
7. Multiple code blocks: "```\nfirst\n```\nsome text\n```\nsecond\n```"

**How to run:**
```bash
# From project root:
python testing/debug_strip2.py

# Expected output shows each test case with input and output representations
```

## Running All Tests

To run all test files sequentially:

```bash
# From project root:
python testing/test_markdown_utils.py && \
python testing/test_pydantic_models.py && \
python testing/test_local_llm.py && \
echo "--- Debug Scripts ---" && \
python testing/debug_strip.py && \
python testing/debug_strip2.py
```

## Test Dependencies

All tests require:
- Python 3.7+
- Required packages (install via `pip install -r requirements.txt` if available)
  - pydantic
  - aiohttp (for LocalLLM tests)

Note: The LocalLLM tests will show connection errors if no LLM service (Ollama/LM Studio) is running locally, which is expected and demonstrates proper error handling.

## Adding New Tests

When adding new functionality:
1. Create a new test file in `testing/` with descriptive name
2. Follow the existing test structure with clear function names and docstrings
3. Include both positive and negative test cases
4. Provide clear console output with ✓/✗ indicators
5. Add a main() function that runs all tests when executed directly