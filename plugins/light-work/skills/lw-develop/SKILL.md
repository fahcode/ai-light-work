---
name: lw-develop
description: Runs the automatic Light Work workflow for authorized development edits in a Git worktree, from recording through a visible Review.
---

# lw-develop

Use for authorized edits to code, configuration, tests, or development docs. Leave read-only requests and unrelated work outside this workflow. `LW = python3 ~/.light-work/lw.py`.

## Record before editing

Run `$LW context --brief` to locate the branch record and open entries. Initialize with `$LW init` if needed. To continue the same intent, read its entry, including recorded failures and assumptions. Otherwise use `$LW next-id`; for a related settled entry add `Related: relates C-xxx`.

```markdown
### C-005 · YYYY-MM-DD · change · open · Short title
- Intent: User's intent
- Constraints:
  - C-005.1 A testable behavior that must hold.
- Files: path/to/file
- Verification: —
- Rounds: R1 Requested
- Level: Pending
```

Use `bug`, `change`, `refactor`, or `chore`. Use the user's language for content and keep existing field labels in legacy entries. Include only material assumptions, and use `Root cause: Pending` for bugs. Run `$LW snapshot --entry C-xxx` before editing and keep its tree SHA. When continuing an active round, use the starting tree shown in the brief handoff. If a new user message deactivated that round, reactivate it with `--base TREE` when its original tree is known and the intervening edits belong to it.

## Edit within scope

Before writing, run `$LW context --brief --files PATH ...` with worktree-relative paths unless the edit hook has supplied the relevant rules. Refresh for new paths, including before shell writes. If output was truncated or a rule's text is missing from your context, read the relevant entries or use `$LW context --files PATH ...` for the full text.

When an edit clearly conflicts with an established constraint the user did not address, run `$LW ask` and ask one concise question. For a confirmed replacement, add `Related: supersedes C-xxx.n` in a new entry and preserve the old entry. A constraint under active revision in the same open entry may be updated there.

Fix bugs at the source. Revisit the diagnosis before a third attempt. Trace callers and the relevant success and failure paths, preserve existing contracts, and keep edits within the request. Explain important contracts or reasons in comments where the code alone is insufficient. Run a focused verification that exercises the changed behavior.

## Review and close

Run `$LW review --brief --base TREE --current-entry C-xxx`. Inspect the actual diff, including relevant files the classifier skipped, and verify each affected constraint even if listed by ID alone. Use the full diff or `--hunks N` when more evidence is needed. Follow material caller, retry, compatibility, or state changes even in a small diff. Fix regressions you introduced and recheck.

Update actual `Files`, executed `Verification`, `Rounds`, and the maximum `Level`. For bugs, add the confirmed root cause and source location. Run `$LW lint`. Prepare a visible `Review · C-xxx · Lx` in the user's language. L0 needs the outcome and verification. L1 adds one key source location and material risk. L2 explains before and after behavior, impact, and evidence. Use the [detailed review guidance](../lw-review/SKILL.md) for substantial behavior that needs a diagram, optional L2 HTML, or required L3 HTML. Verify the report uses this round's diff. Report material verification gaps.

After the card and any required report are ready, run `$LW checkpoint --entry C-xxx --base TREE` and deliver the Review. For manual regression checks or historical and branch reports, use `lw-check` or `lw-review`.
