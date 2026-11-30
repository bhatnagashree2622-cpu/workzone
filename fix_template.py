#!/usr/bin/env python
import re

with open(r"D:\company projects\workzone\templates\supervisors\add.html", "r", encoding="utf-8") as f:
    content = f.read()

# Find and replace the anchor tag with url_for
# The old pattern has 'supervisors.supervisors_list' which causes the Jinja2 syntax error
# Replace with relative blueprint syntax .supervisors_list

# Use regex to find the anchor tag
pattern = r'(<a href=")\{\{ url_for\\(\'supervisors\\.supervisors_list\'\\"\\) (.*) Back</a>)'
replacement = r'\1{{ url_for(".supervisors_list") }}\3 Back</a>'

new_content = re.sub(pattern, replacement, content)

if new_content != content:
    with open(r"D:\company projects\workzone\templates\supervisors\add.html", "w", encoding="utf-8") as f:
        f.write(new_content)
    print("File fixed successfully")
else:
    print("Pattern not matched, trying simpler approach...")
    # Simpler: just replace the specific url_for call
    old_str = "{{ url_for('supervisors.supervisors_list') }}"
    new_str = "{{ url_for('.supervisors_list') }}"
    if old_str in content:
        content = content.replace(old_str, new_str)
        with open(r"D:\company projects\workzone\templates\supervisors\add.html", "w", encoding="utf-8") as f:
            f.write(content)
        print("Fixed with simple replace!")
    else:
        print("Simple replace also failed")
        # Show what url_for patterns exist
        matches = re.findall(r"url_for[^\"']*", content)
        print("url_for patterns found:", matches)