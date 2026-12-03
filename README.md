# ai-light-work

English · [简体中文](README.zh-CN.md)

Light Work keeps track of what you asked an AI coding assistant to change and what must still work afterward. It records intent per Git branch, checks the relevant constraints before editing, and gives you a review that explains the behavior and links to the actual diff.

| Plugin | Version | Hosts |
|---|---|---|
| [light-work](plugins/light-work) | 0.6.16 | Claude Code, Codex, and CodeBuddy Code / WorkBuddy |

Requires Python 3.8+ available as `python3`, and Git. The plugin works across languages and frameworks and uses the project's own verification commands. The current hooks and smoke tests use a POSIX-style shell. Native Windows host and Git Bash integration have not yet been verified; ensure the host can run `python3` and Git before using them.

![An offline Light Work review with a behavior diagram and code evidence navigation](docs/review-demo.png)

*Example from the 0.6.9 Review. Later versions refined the report navigation and file summaries.*

## Install

All three hosts use the same GitHub marketplace and plugin. Your Git client needs access to `fahcode/ai-light-work`.

### Claude Code

Run these commands in Claude Code:

```text
/plugin marketplace add fahcode/ai-light-work
/plugin install light-work@ai-light-work
/reload-plugins
```

From a terminal, use `claude plugin marketplace add fahcode/ai-light-work` and `claude plugin install light-work@ai-light-work`, then start a new session. To update the marketplace, run `/plugin marketplace update ai-light-work` and restart Claude Code.

### Codex

```bash
codex plugin marketplace add fahcode/ai-light-work
```

Open `/plugins` in Codex and install `light-work` from the `ai-light-work` marketplace. Start a new session and trust the plugin's hooks in `/hooks` to enable the automatic workflow. The skills can also be invoked manually.

To update, run `codex plugin marketplace upgrade ai-light-work` and start a new session. Review the hook trust prompt if Codex reports a change to the hooks.

### CodeBuddy Code / WorkBuddy

```bash
codebuddy plugin marketplace add fahcode/ai-light-work
codebuddy plugin install light-work@ai-light-work
```

The CodeBuddy CLI bundled with WorkBuddy can validate and install the plugin from a local marketplace. Hook dispatch inside an interactive CodeBuddy Code or WorkBuddy session still needs live verification.

## Daily workflow

The automatic `lw-develop` skill carries out the three steps below with one set of instructions. It reads constraints for the planned files, reuses constraint text already shown in the round, and starts Review with a concise summary of the actual Git diff. The assistant still verifies each affected constraint. The detailed skills remain available when more guidance or evidence is needed.

| Skill | What it does |
|---|---|
| `lw-record` | Captures intent and testable constraints before an edit. Revisions to the same open intent stay in one entry, with a fresh snapshot for each round. |
| `lw-edit` | Finds the root cause, applies a focused fix, checks affected callers and runs a relevant verification. An edit that clearly conflicts with an established constraint is raised with the user. |
| `lw-review` | Compares the round with its starting snapshot, explains what changed and what still holds, then records a checkpoint. |

The assistant starts the workflow for authorized project development changes. Questions, read-only investigations and unrelated writing leave it idle, even inside a Git repository. You control commits and pushes. Light Work records the development round and its review evidence independently of Git commits.

The Review is written for someone seeing the change for the first time. It explains what changed, what happens now, and any material impact or risk, with evidence. Small changes get a short chat card. Complex behavior gets a diagram when it makes decisions, ordering, state changes, or dependencies easier to follow. L3 and branch reviews link to a self-contained HTML report. The report includes section navigation, a file filter, and links from the explanation or diagram to the scoped Git diff.

## When to use Check and Review

| Situation | What to use |
|---|---|
| The assistant just finished an edit and you want to know what changed, why, and what it affects. | The automatic workflow delivers a Review. Use `lw-review C-xxx` to revisit a specific change later. |
| You suspect a regression or want to know whether an important scenario was tested. | Use `lw-check` for the latest entry or `lw-check C-xxx` for a specific one. Use `lw-check all` to look for regressions or conflicts across recorded changes. For small edits, the automatic Review is usually enough. |
| You are preparing to merge a branch and want to see the full diff and its impact. | Use `lw-review branch` for an HTML merge report with links to the diff. If you also want a focused look for regressions or test gaps, run `lw-check branch` first. |

Both skills accept the same scope:

| Argument | Scope |
|---|---|
| Omitted | Latest recorded entry |
| `C-xxx` | Completed rounds of that entry |
| `all` or `a` | All recorded completed rounds |
| `branch` or `b` | Full diff from the merge base, including initial development and worktree changes |

To check entry C-012, enter `/light-work:lw-check C-012` in Claude Code or `$light-work:lw-check C-012` in Codex. For a merge report, use `/light-work:lw-review branch` or `$light-work:lw-review branch`. During editing, the workflow uses the starting snapshot to review the current round.

To trace why a line changed:

```bash
python3 ~/.light-work/lw.py why src/example.py:42
```

`why` shows the Git blame result and can link it to a legacy entry that already records the commit SHA. Use Check or Review with an entry ID to inspect newer rounds through their checkpoints.

## Diagnose recurring failures

Use `lw-systemic-fix` when fixes keep failing or affect other paths, when the cause may span modules or model stages, or when an expensive end-to-end rerun could be replaced by a focused comparison. Use `lw-check` to check a recorded change for regressions or missing verification.

In Codex, select `light-work:lw-systemic-fix` from `/skills` or use `$light-work:lw-systemic-fix`. In Claude Code and CodeBuddy Code / WorkBuddy, use `/light-work:lw-systemic-fix`.

Only the user can start this skill. It does not run in the automatic development workflow or from other Light Work skills. It starts with read-only diagnosis and gives you the evidence, where to fix the issue, and the smallest useful verification. If you authorize an edit, the usual development workflow records and reviews it.

## Local data and compatibility

- `.light-work/<branch>.md` holds the branch's change record. The plugin adds this directory to the repository's local Git exclude file.
- `.light-work/<branch>.html` is the latest generated report for the branch. Open it directly from disk.
- `refs/light-work/start/` and `refs/light-work/cp/` retain the starting tree and each completed round. They are local refs.
- New records use English field labels. Existing Chinese records and mixed-language records remain readable. When updating an existing entry, keep its field labels and the language of its content.
- The assistant chooses the language of its Review and Check from the conversation. Offline report labels support English and Simplified Chinese, with English as the fallback. Source evidence stays as supplied.
- The Stop hook reminds the assistant about unfinished edits and allows the session to end. Shell writes can bypass pre-edit constraint prompts. The Stop hook still detects their diff in an active development round. Reference matching and complexity levels are heuristics. Real tests and human review still establish whether the change is ready.

## Development

```bash
bash tests/smoke.sh
claude plugin validate ./plugins/light-work
```

The smoke suite uses temporary Git repositories and a temporary home directory. [Technical design and CLI reference](docs/design.md) describes the record format, hooks, and offline renderer. See the [changelog](CHANGELOG.md) for released changes.

[MIT License](LICENSE)
