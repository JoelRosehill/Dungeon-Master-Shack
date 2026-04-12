import re

text = "Here's some code:\n```\nprint('hello')\n```\nThat's it."
pattern = r'```(?:\w+)?\s*\n?(.*?)\n?\s*```'

print(f"Text: {repr(text)}")
print(f"Pattern: {pattern}")

match = re.search(pattern, text, re.DOTALL)
if match:
    print(f"Match found!")
    print(f"Full match: {repr(match.group(0))}")
    print(f"Group 1: {repr(match.group(1))}")
else:
    print("No match found")

# Let's also see what we get without the non-capturing group
pattern2 = r'```\w*\s*\n?(.*?)\n?\s*```'
match2 = re.search(pattern2, text, re.DOTALL)
if match2:
    print(f"\nWith pattern2: {pattern2}")
    print(f"Match found!")
    print(f"Full match: {repr(match2.group(0))}")
    print(f"Group 1: {repr(match2.group(1))}")
else:
    print("No match found with pattern2")