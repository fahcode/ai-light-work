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

For substantial branches, ordering, state changes, or dependencies in L2, L3 and branch reviews, use a main diagram after the conclusion. Add a focused diagram only when essential to explain an important path; otherwise use concise text. Trace nodes and transitions against actual callers, state and data; identify uncertain relationships in prose. Give each node a concise entry point, action, or outcome, and label transitions with actual conditions. Node and transition labels can cite `PATH:LINE`. Use a flow for paths, a sequence for ordered messages, and architecture for dependencies. Explain failures or shared state only when material to the change. The renderer falls back to a relationship list for cyclic, large, or hard-to-route graphs; do not imply it draws lifelines or a full topology in that case.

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
