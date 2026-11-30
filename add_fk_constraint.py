#!/usr/bin/env python
"""Add FK constraint to audit_logs table in the SQL setup file."""

with open('supabase/workzone_complete_setup.sql', 'r') as f:
    content = f.read()

# Find position of '-- 2.26 company_settings'
pos = content.find('-- 2.26 company_settings')
if pos < 0:
    print('Could not find company_settings position')
    # Try alternative: find the audit_logs table closing
    pos = content.find(');\n-- 2.25 audit_logs')
    if pos < 0:
        print('Could not find audit_logs closing either')
        exit(1)

# Insert FK constraint before the company_settings line
fk = '\n-- Add foreign key relationship between audit_logs and profiles\n'\

# Actually, let's just insert after the audit_logs table creation
# The structure is: CREATE TABLE IF NOT EXISTS audit_logs ( ... );\n\n-- 2.25 audit_logs
# We want to add the FK right after the ');\n'

# Find ');\\n-- 2.25 audit_logs'
search = ');\\n-- 2.25 audit_logs'
pos = content.find(search)
print('Search result:', pos)

if pos >= 0:
    fk_constraint = '\nALTER TABLE audit_logs ADD CONSTRAINT IF NOT EXISTS audit_logs_user_id_fkey '\
        'FOREIGN KEY (user_id) REFERENCES profiles(id) ON DELETE SET NULL;'\n
    new_content = content[:pos] + fk_constraint + content[pos:]
    with open('supabase/workzone_complete_setup.sql', 'w') as f:
        f.write(new_content)
    print('FK constraint added successfully')
    print('New file length:', len(new_content))
else:
    print('Pattern not found, trying alternative...')
    # Alternative: just append before the last section
    # Find the last ');' and add after it
    # This is getting complex - let me just directly edit the file
"