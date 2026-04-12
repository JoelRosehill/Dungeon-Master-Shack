from providers.markdown_utils import strip_markdown

test_cases = [
    "Hello world",
    "  Hello world  ",
    "```\nprint('hello')\n```",
    "```python\nprint('hello')\n```",
    "`print('hello')`",
    "Here's some code:\n```\nprint('hello')\n```\nThat's it.",
    "```\nfirst\n```\nsome text\n```\nsecond\n```"
]

for test in test_cases:
    result = strip_markdown(test)
    print(f"Input: {repr(test)}")
    print(f"Output: {repr(result)}")
    print()