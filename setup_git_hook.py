# ============================================================
# ChummaQuery — setup_git_hook.py
# Run ONCE: python setup_git_hook.py
# Blocks accidental push of sensitive files!
# ============================================================

import os

HOOK_CONTENT = """#!/bin/sh
# ChummaQuery — Pre-commit security check

BLOCKED_FILES="session.json .env .chumma_key"

for file in $BLOCKED_FILES; do
    if git diff --cached --name-only | grep -q "^$file$"; then
        echo "🚨 SECURITY ALERT: You are trying to commit '$file'!"
        echo "   This file may contain API keys or DB passwords!"
        echo "   Remove it from staging: git reset HEAD $file"
        exit 1
    fi
done

exit 0
"""

hook_path = ".git/hooks/pre-commit"

if os.path.exists(".git"):
    with open(hook_path, "w") as f:
        f.write(HOOK_CONTENT)
    os.chmod(hook_path, 0o755)
    print("✅ Pre-commit hook installed!")
    print("   Will block accidental push of session.json, .env, .chumma_key")
else:
    print("❌ No .git folder found. Run: git init first!")