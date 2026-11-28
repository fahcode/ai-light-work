# Review card template

Use `Review · C-xxx · Lx` for a single entry or round. Adjust depth to what the next maintainer needs to understand the behavior.

| Level | Content | Delivery |
|---|---|---|
| L0 | Outcome and verification in one concise statement | Chat |
| L1 | Outcome and one key source location, plus any material risk | Chat |
| L2 | Before and after behavior, impact, and evidence | Chat, with HTML if useful |
| L3 | Key path, reading order, material risks, and evidence | Verified HTML with a short chat summary and link |

Branch merge reviews also use HTML and a link. If HTML generation or verification fails, give the full review in chat and explain the failure.

## Outcome and evidence

- Lead with what changed, what was verified, and any decision the user needs to make.
- For unfamiliar readers, briefly explain the purpose and entry point when needed. Focus on the important trigger, before and after behavior, observable result, and any material relationship with other functions. Mark uncertain claims; omit details that do not help explain the change.
- Put evidence near the claim. Use backticks around real `PATH:LINE` references so the HTML can link to scoped Git diff rows.
- State what was actually run. Mention unrun checks when they limit the conclusion.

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
