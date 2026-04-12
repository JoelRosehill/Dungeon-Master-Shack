from providers.markdown_utils import strip_markdown

test_input = "Here's some code:\n```\nprint('hello')\n```\nThat's it."
result = strip_markdown(test_input)
print(f"Input: {repr(test_input)}")
print(f"Output: {repr(result)}")
print(f"Expected: {repr(\"Here's some code:\\nprint('hello')\\nThat's it.\")}")