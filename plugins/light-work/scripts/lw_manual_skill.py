"""Keep WorkBuddy model tool calls out of the user-only diagnostic skill."""

import json
import sys


if __name__ == "__main__":
    tool_input = json.load(sys.stdin).get("tool_input") or {}
    requested = tool_input.get("skill") or tool_input.get("command") or ""
    parts = requested.split(maxsplit=1)
    name = parts[0].lstrip("/").lower() if parts else ""
    # WorkBuddy hides the skill from the model but still resolves it by name.
    # User slash commands bypass the model's Skill tool and this hook.
    if name in {"lw-systemic-fix", "light-work:lw-systemic-fix"}:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": "Only the user can start /light-work:lw-systemic-fix.",
        }}))
