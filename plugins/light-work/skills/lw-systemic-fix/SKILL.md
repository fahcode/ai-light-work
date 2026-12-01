---
name: lw-systemic-fix
description: Manually diagnose recurring or cross-module engineering failures and propose a fix with a focused verification plan. Use for repeated failed fixes, unclear responsibility across components or model stages, or costly end-to-end reruns.
disable-model-invocation: true
---

# Systemic diagnosis and fix planning

This is a standalone user-only skill. Begin only when the user explicitly invokes `lw-systemic-fix`. Never start it from `lw-develop`, `lw-edit`, `lw-check`, `lw-review`, a hook, or the model's own choice. If another skill or the model requests it, continue with the user's original task.

## When to use it

- A failure keeps returning after fixes, or fixing one path breaks another.
- The cause could be in shared state, component ownership, an interface, or a handoff. A prompt may be receiving the wrong facts or turning future plans into current restrictions.
- An end-to-end run is costly, and a smaller comparison could determine which layer to change or whether to run again.

Use the usual development workflow for a local bug with a known cause. Use `lw-check` when the question is whether a recorded change introduced a regression or left a verification gap.

Start from a real failure. Find the component or handoff responsible for the recurring behavior and propose the smallest change that addresses that cause. Follow the project's existing rules and the scope the user authorized.

- **Default to read-only diagnosis.** Inspect code, artifacts, tests, and prior records. Report the observed failure, the supported cause, where to fix it, and what evidence would verify the fix. Keep any diagnostic fixture or probe in an isolated copy or temporary directory.
- **Implement only with explicit authorization.** Apply the agreed change within scope and report the regression checks, before-and-after evidence, and remaining unknowns. For authorized edits in a Git worktree, use Light Work's [development workflow](../lw-develop/SKILL.md) from recording through Review.

## Find where to fix it

- **Define success first.** Describe what the user should observe, give one actual failure and one working example to preserve, and check what previous fixes assumed and verified. If the failure cannot be reproduced, identify the smallest probe that can distinguish plausible causes.
- **Trace the boundary where behavior diverges.** Follow both examples through their normal entry points. Compare the inputs, outputs, sources, and versions at each relevant boundary. For model stages, inspect the assembled request and actual output, then check what is projected, persisted, and consumed. State what result would disprove the leading explanation and vary one factor when practical. Trace an already-wrong input upstream, and trace a correct output that goes wrong downstream to its consumer.
- **Match the change to the cause.** A caller misusing an existing contract can be fixed at that caller. If several consumers duplicate a rule, one fix breaks another path, or the interface cannot express the required result, inspect shared ownership, the source of truth, and the handoff contract. Ask where the complexity would go if a proposed layer were removed. Verify through normal entry points and cover affected consumers, relevant existing state, and rollback where applicable.
- **Revisit the explanation after a failed check.** Return to the boundary where the expected difference failed to appear. If the same mechanism keeps failing, examine responsibility and data flow. Use a concrete example to show why the current architecture cannot meet the desired behavior before proposing an architectural change.

## Prompts and model workflows

Check whether the actual request gives the model the right task, enough facts, and consistent boundaries. Confirm that upstream stages can produce those facts and downstream stages use them as intended. If the prompt is the source, state the outcome that stage must produce, which facts and sources it may use, the relevant intent, and the genuine hard boundaries. Describe creative goals through observable choices, changes, and consequences while preserving room for the author's style.

Define acceptance independently of prompt wording. Use code to check deterministic facts such as version, scope, format, and protocol. Judge content from the actual artifact and the intended outcome, with model comparison or author judgment when needed. For shared inputs and acceptance rules, inspect what each consumer actually receives and check the effects on existing approvals and protections.

## Use evidence that can change the decision

- Start with existing runs, failed outputs, code, and tests. If those are insufficient, identify the shortest real path that exposes the failure. For model replay, retain the baseline and hold inputs, model, and parameters fixed while changing one factor where feasible. Define success, allowed variation, and behavior to preserve before replay. Use enough examples for the claim and, when practical, hide version labels and ground judgments in the outputs.
- Expand verification to answer a specific question. Code checks establish behavior in state, assembly, and protocols. A stage replay establishes what happened for that request and sample. Check handoffs with the shortest observable sequence. Use a longer run when the result depends on progression, style, or revision cost, with an observation point and a stopping condition.
- Report findings at the level the evidence supports. In diagnosis, state what is known, what remains a hypothesis, and the smallest check that would distinguish candidate fixes. After implementation, report the normal paths verified and any outcomes still unproven. A cleaner handoff supports an engineering claim. A quality claim needs evidence from the content users actually experience.

## Examples from AIBook

- **Drafts keep mentioning events that have yet to happen.** Compare the current outline, the chapter preparation output, and the assembled writer request. Find where future planning became a prohibition for this chapter. If assembly is responsible, give the writer the current task and genuine boundaries, with ordinary future plans scoped to the stages that need them. Replay the same outline and preceding text. Check whether the input is now correct, the chapter's choices and consequences appear, and real boundaries hold. If drafts still repeat their instructions, the replay supports the handoff improvement only.
- **Opening chapters change scenes while the plot stalls.** Compare the volume's planned outcomes, chapter assignments, and actual prose. If the volume outcomes already repeat, examine their purpose and causal order. If repetition starts with chapter assignments, trace that handoff. Compare a stalled sample with a slow-paced one where a choice, relationship, or risk changes. Read through the point where the promised result first becomes visible before judging pacing.

## Sources

- [Superpowers · Systematic Debugging](https://github.com/obra/superpowers/blob/main/skills/systematic-debugging/SKILL.md) for tracing boundaries and testing the leading explanation.
- [Matt Pocock · Improve Codebase Architecture](https://github.com/mattpocock/skills/blob/main/skills/engineering/improve-codebase-architecture/SKILL.md) for judging where complexity goes and verifying through module interfaces.
- [Promptfoo · Assertions and metrics](https://www.promptfoo.dev/docs/configuration/expected-outputs/) for comparative evaluation and programmatic or model-graded assertions.
