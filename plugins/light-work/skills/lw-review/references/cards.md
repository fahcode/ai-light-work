# Review card template

Use `Review · C-xxx · Lx` for a single entry or round. Write for someone seeing the change for the first time. Give the entry point or trigger when it helps them understand the result.

| Level | Content | Delivery |
|---|---|---|
| L0 | Change, observable result, and verification in one short statement | Chat |
| L1 | Brief outcome and verification with one key source location | Chat |
| L2 | Before and after behavior by key scenario, with evidence | Chat, with HTML if useful |
| L3 | Key paths, cross-module effects, evidence, and where to start reading | Verified HTML with a short chat summary and link |

Branch merge reviews also use HTML and a link. If HTML generation or verification fails, give the full review in chat and explain the failure.

## What the Review should answer

1. **What changed?** Name the behavior, rule, or component that changed.
2. **What happens now?** Describe the observable result. Use the selected diff for before and after comparisons.
3. **What does it affect, and what could go wrong?** At any level, mention material effects on callers, users, or data. For a material risk or verification gap, name the condition and the consequence or behavior that remains unverified.

Lead with the result and surface any decision the reader needs to make. Combine answers when one sentence is enough. Cover failure, cancellation, retry, compatibility, or shared state when it affects the result. State what was actually verified and put evidence near each claim. Use backticks around real `PATH:LINE` references so the HTML can link to scoped Git diff rows.

## Diagrams

Prefer one main diagram immediately after the short conclusion when it explains substantial branches, ordering, state changes, or dependencies more clearly than prose. Use this for L2 when helpful and prioritize it for complex L3 and branch reviews. Keep L0 and L1 concise. Let the diagram carry the main explanation and use prose for material effects, risks, and verification the reader still needs. Trace nodes and transitions against actual callers, state and data. Label transitions with actual conditions and cite `PATH:LINE` where useful. Use a flow for paths, a sequence for ordered messages, and architecture for dependencies. Cyclic, large, or hard-to-route graphs can appear as relationship lists.

Each relationship uses one line in the form `Source -> Target | Optional label`. A flow with no branches can also use one step per line.

```flow
Process a task -> Acknowledge task | Write succeeded
Process a task -> Retain task | Write failed
```

```sequence
Worker -> Store | Write result
Store -> Worker | Confirm write
Worker -> Queue | Acknowledge task
```

```architecture
Worker -> Store | Persist results
Worker -> Queue | Claim and acknowledge tasks
```

## HTML navigation and file evidence

Lead with the conclusion, then the key path or before-and-after behavior, then material impact and verification. Use headings only for sections with content. The page puts code evidence after the review and keeps the original record folded at the end.

Add one short description per meaningfully changed file to a `file-notes` block. Use a backticked repo-relative path followed by plain text. Say what changed and mention a material impact or risk when specific to that file. Explain shared risks once in the review. A short description of their role is enough for tests and docs.

```file-notes
- `src/worker.py` Acknowledges tasks after the write succeeds, so failed writes remain eligible for retry.
- `tests/test_worker.py` Covers a failed write followed by a successful retry.
```
