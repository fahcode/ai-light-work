#!/usr/bin/env python3
"""Light Work: branch-local change records and evidence-based reviews.

Requires Python 3.8+ and Git. The CLI computes scope, changed files, constraint
matches and reference hints. The assistant records intent and judges behavior.

Commands used by skills:
  context [--files PATH ...]    Show active constraints.
  next-id [--baseline]         Allocate the next change ID.
  review [C-xxx | all | branch]   Inspect changes and evidence.
  check [C-xxx | all | branch]    Look for regressions and gaps.
  snapshot [--entry C-xxx]    Capture the worktree and optionally activate a round.
  checkpoint --entry C-xxx --base REF   Record a completed round.
  ask                          Suppress the closeout reminder while awaiting a decision.
  conflicts                    Inspect overlap and reversions.
  why PATH:LINE                Trace a line to a commit and recorded intent.
  lint | stats | backfill
  view [--scope SCOPE] < report.md   Render an offline HTML report.

Branch-local files live under .light-work/. Snapshots use private Git refs
under refs/light-work/. The plugin manages these files and refs automatically.
"""
import argparse
import datetime as _dt
import json
import os
import re
import subprocess
import sys


from lw_git import (LEDGER_DIR, current_branch, detect_base, die, git, git_ok,
                    merge_base, parse_diff, repo_root, worktree_tree)
from lw_record import (FIELD_ALIASES, FIELD_RE, HEADER_RE, active_constraints,
                       index_line, ledger_path, page_path, parse_ledger, path_match)
from lw_analysis import (analyze, change_entries, changed_symbols, checkpoint_chain,
                         cp_ref, glob_hit, resolve_range, start_ref)
from lw_state import constraint_text, constraint_updates, state_clear, state_load, state_save
from lw_hooks import cmd_hook, note_error, rel_to_root

DEFAULTS = {
    "module_depth": 2,
    "exclude": [
        "*.lock", "package-lock.json", "pnpm-lock.yaml", "yarn.lock", "go.sum", "Cargo.lock",
        "Podfile.lock", "*.min.js", "*.min.css", "*.map", "*.snap",
        "dist/*", "*/dist/*", "build/*", "*/build/*", "*/generated/*", "*.pb.go", "*.g.dart",
        "*.md", "*.png", "*.jpg", "*.jpeg", "*.gif", "*.svg", "*.webp", "*.ico", "*.ttf", "*.woff*",
    ],
    "test_regex": r"(^|/)(__tests__|tests?|spec|e2e)(/|$)|[._-](test|spec)\.[A-Za-z]+$|_test\.go$|Test\.(java|kt|swift)$",
    "schema": ["*migration*", "*migrate*", "*.sql", "*.proto", "*.graphql", "*.gql", "*schema.*",
               "*openapi*", "*swagger*", "*.prisma"],
    "config": ["*.yml", "*.yaml", "*.toml", "*.ini", ".env*", "*.env", "package.json",
               "*tsconfig*.json", "*.config.js", "*.config.ts", "*.config.mjs", "*.gradle",
               "*.gradle.kts", "Dockerfile", "*.properties"],
    # A trailing * matches a prefix. Plain words also match plural s. Chinese keywords use substring matching.
    "sensitive_high": ["auth*", "login", "logout", "token", "password", "passwd", "secret", "credential*",
                       "permission*", "payment*", "pay", "refund*", "balance", "wallet", "migrat*",
                       "transaction*", "webhook*", "concurren*", "mutex", "encrypt*", "decrypt*",
                       "signature", "支付", "退款", "鉴权", "权限", "迁移", "并发", "加密"],
    "sensitive_medium": ["cache*", "lock", "delete", "drop", "retry", "timeout", "cron", "schedul*",
                         "price", "amount", "order", "quota", "fallback", "debounce", "throttle",
                         "订单", "金额", "价格", "缓存", "重试", "降级"],
    "levels": {"l0_lines": 10, "l1_lines": 50, "l3_lines": 200,
               "l1_files": 3, "l3_files": 8, "l3_modules": 3, "notest_lines": 30},
}


def load_cfg(root):
    """Use built-in defaults without reading user configuration."""
    return json.loads(json.dumps(DEFAULTS))


def today():
    return _dt.date.today().isoformat()


# ───────────────────────── commands ─────────────────────────

LEDGER_HEAD = """# Change record · {branch}

> Base: {base} · Created: {date} · Maintained by ai-light-work for this branch.
> Extend open entries. Append new entries after settlement. To replace a constraint, use `Related: supersedes C-xxx.n`。

"""


def ensure_exclude(root):
    ex = git("rev-parse", "--git-path", "info/exclude", cwd=root).strip()
    if not os.path.isabs(ex):
        ex = os.path.join(root, ex)
    os.makedirs(os.path.dirname(ex), exist_ok=True)
    txt = open(ex, encoding="utf-8").read() if os.path.exists(ex) else ""
    if "/%s/" % LEDGER_DIR not in txt.split():
        with open(ex, "a", encoding="utf-8") as f:
            f.write("\n# ai-light-work (local change records)\n/%s/\n" % LEDGER_DIR)


HOOK_LINE = 'python3 "$HOME/.light-work/lw.py" backfill 2>/dev/null || true  # ai-light-work'


def install_hook(root):
    if git("config", "--get", "core.hooksPath", check=False).strip():
        print("  · Existing core.hooksPath detected. Git's post-commit hook was not installed.")
        return
    hp = git("rev-parse", "--git-path", "hooks/post-commit", cwd=root).strip()
    if not os.path.isabs(hp):
        hp = os.path.join(root, hp)
    txt = open(hp, encoding="utf-8").read() if os.path.exists(hp) else "#!/bin/sh\n"
    if "ai-light-work" in txt:
        return
    os.makedirs(os.path.dirname(hp), exist_ok=True)
    with open(hp, "w", encoding="utf-8") as f:
        f.write(txt.rstrip("\n") + "\n" + HOOK_LINE + "\n")
    os.chmod(hp, 0o755)
    print("  · Installed the post-commit hook to link commits to change records.")


def make_commit(tree, msg, *parents):
    args = ["commit-tree", tree, "-m", msg]
    for parent in parents:
        if parent:
            args += ["-p", parent]
    env = dict(os.environ)
    for k, v in (("GIT_AUTHOR_NAME", "ai-light-work"), ("GIT_AUTHOR_EMAIL", "light-work@local"),
                 ("GIT_COMMITTER_NAME", "ai-light-work"), ("GIT_COMMITTER_EMAIL", "light-work@local")):
        env.setdefault(k, v)
    return git(*args, env=env).strip()


def init_ledger(root, cfg, quiet=False, hook=True):
    """Create local storage, hook, branch record and initial snapshot if needed."""
    say = (lambda *x: None) if quiet else print
    br = current_branch()
    os.makedirs(os.path.join(root, LEDGER_DIR), exist_ok=True)
    ensure_exclude(root)
    if hook:
        try:
            import contextlib, io
            with contextlib.redirect_stdout(io.StringIO()):
                install_hook(root)
        except Exception as e:
            note_error("install post-commit hook", e)
    base = detect_base()
    lp = ledger_path(root, br)
    created = False
    if not os.path.exists(lp):
        with open(lp, "w", encoding="utf-8") as f:
            f.write(LEDGER_HEAD.format(branch=br, base=base, date=today()))
        created = True
        say("✓ Created %s (base: %s)" % (os.path.relpath(lp, root), base))
    else:
        say("Already exists: %s" % os.path.relpath(lp, root))
    if not git_ok("rev-parse", "--verify", "-q", start_ref(br)):
        tree = worktree_tree(root)
        git("update-ref", start_ref(br), make_commit(tree, "light-work start %s" % today()))
    return lp, created


def cmd_init(a):
    root = repo_root()
    init_ledger(root, load_cfg(root))


def cmd_context(a):
    root = repo_root()
    cfg = load_cfg(root)
    br = current_branch()
    base = detect_base(cfg)
    lp = ledger_path(root, br)
    print("Current branch handoff (generated from the change record)")
    print("Branch: %s  Base: %s  Change record: %s" % (br, base, os.path.relpath(lp, root)))
    if not os.path.exists(lp):
        print("No change record yet. Run lw-record for a development change or use init.")
        return
    entries, errors = parse_ledger(lp)
    if errors:
        print("⚠ %d record format issues. Run lint for details." % len(errors))
    files = a.files or []
    if a.brief:
        st = state_load(root)
        if files:
            act, _ = active_constraints(entries)
            print("\n## Constraints for %s" % ", ".join(files))
            messages = [constraint_text(c, paths, full) for c, full, paths in constraint_updates(st, act, files)]
            print("\n".join(messages) if messages else "No new constraint text or file matches.")
            if messages and st.get("entry"):
                state_save(root, st)
        else:
            if st:
                print("Active round: %s · Starting tree: %s" % (st["entry"], st["base"]))
            print("\n## Open entries")
            for entry in entries:
                if entry["status"] == "open":
                    print("- %s %s" % (entry["id"], entry["title"] or entry["fields"].get("Intent", "")))
        return
    act, _ = active_constraints(entries)
    if files:
        rel = [c for c in act if c["global"] or any(path_match(f, c["files"]) for f in files)]
        print("\n## Active constraints for %s (%d/%d)" % (", ".join(files), len(rel), len(act)))
    else:
        rel = act
        print("\n## Active constraints (%d)" % len(act))
    for c in rel[:a.limit]:
        tag = "[global]" if c["global"] else ""
        tent = " (open)" if c["status"] == "open" else ""
        print("- %s%s %s%s  ⟵ %s" % (c["id"], tag, c["text"], tent, ", ".join(c["files"][:3]) or "-"))
    if len(rel) > a.limit:
        print("… %d more. Use --files to narrow the scope." % (len(rel) - a.limit))
    opens = [e for e in entries if e["status"] == "open"]
    if opens:
        print("\n## Open entries (continue the existing entry when intent is the same)")
        for e in opens:
            print("- %s %s · Intent: %s" % (e["id"], e["title"], e["fields"].get("Intent", "")))
            if e["failed_checks"]:
                print("  Recorded validation failures: %s" % "；".join(e["failed_checks"]))
            if e["assumptions"]:
                print("  Assumptions: %s" % e["assumptions"])
    print("\n## Recent entries")
    for e in entries[-8:]:
        print("- " + index_line(e))


def cmd_next_id(a):
    root = repo_root()
    entries, _ = parse_ledger(ledger_path(root))
    pre = "B" if a.baseline else "C"
    nums = [int(e["id"].split("-")[1]) for e in entries if e["id"].startswith(pre)]
    start = 0 if pre == "B" else 1
    print("%s-%03d" % (pre, (max(nums) + 1) if nums else start))


def print_analysis(r, show_hunks=True, check_mode=False, shown=None):
    print("Scope: %s · Branch: %s" % (r["range"], r["branch"]))
    if not r["eff_files"] and not r["test_files"] and not r["skipped"]:
        print("No changes.")
        return
    print("Level: L%d (%d effective lines / %d files / modules: %s)" % (
        r["level"], r["eff_lines"], len(r["eff_files"]), ", ".join(r["modules"]) or "-"))
    for x in r["reasons"]:
        print("  · " + x)
    for x in r["flags"]:
        print("  ⚠ " + x)
    print("\nFiles: %s" % (", ".join(r["eff_files"]) or "-"))
    if r["test_files"]:
        print("Tests: %s" % ", ".join(r["test_files"]))
    if r["skipped"]:
        skipped = r["skipped"] if shown is not None else r["skipped"][:8]
        print("Skipped: %s" % ", ".join(skipped))
    if r["iface"]:
        print("\nInterface changes:")
        for x in r["iface"]:
            print("  " + x)
    if r.get("new_exports"):
        print("New exports: %s" % ", ".join(r["new_exports"]))
    if r.get("reference_tree") and (check_mode or r.get("impact") or r.get("callers")):
        print("\nReference snapshot: %s" % r["reference_tree"])
    if r.get("impact"):
        print("\nImpact (git grep, excluding definitions):")
        for it in r["impact"]:
            if it["kind"] != "Removed" and not it["refs"]:
                continue
            print("  - %s %s → %d references %s" % (it["kind"], it["name"], it["refs"], ", ".join(it["files"]) or ""))
    if r.get("callers"):
        print("\nPossible direct callers in unchanged files (name matches):")
        for c in r["callers"]:
            more = " (%d files total)" % c["n"] if c["n"] > len(c["files"]) else ""
            print("  - %s → %s%s" % (c["name"], ", ".join(c["files"]), more))
    tc = r["touched_constraints"]
    if tc or r["global_constraints"]:
        print("\nConstraints to verify (%d affected, %d global):" % (len(tc), len(r["global_constraints"])))
        if shown is None:
            for c in tc:
                print("  - %s %s  ⟵ %s%s" % (c["id"], c["text"], ", ".join(c["files"][:3]),
                                            " (open)" if c["status"] == "open" else ""))
            for c in r["global_constraints"]:
                print("  - %s[global] %s" % (c["id"], c["text"]))
        else:
            files = r["eff_files"] + r["test_files"] + r["skipped"]
            for c in tc + r["global_constraints"]:
                paths = [p for p in files if path_match(p, c["files"])]
                full = shown.get(c["id"], {}).get("text") != c["text"]
                print("  " + constraint_text(c, paths, full))
    if check_mode:
        ents = [e for e in r["entries"] if e["status"] != "dropped"]
        opens = [e for e in ents if e["status"] == "open"]
        failures = [(e["id"], result) for e in ents for result in e["failed_checks"]]
        nosha = [e["id"] for e in ents if e["type"] != "baseline" and not e["shas"]]
        asm = [(e["id"], e["assumptions"]) for e in ents if e["assumptions"] and e["assumptions"] not in ("None", "无", "-")]
        if opens:
            print("\nOpen entries: %s" % ", ".join("%s %s" % (e["id"], e["title"]) for e in opens))
        if failures:
            print("Recorded validation failures:")
            for i, result in failures:
                print("  - %s: %s" % (i, result))
        if asm:
            print("Unconfirmed assumptions:")
            for i, s in asm:
                print("  - %s: %s" % (i, s))
        if nosha:
            print("Entries without commits: %s" % ", ".join(nosha))
        if r["unregistered"]:
            print("Files outside the change records: %s" % ", ".join(r["unregistered"]))
    if show_hunks and r["hunks"]:
        print("\nSelected Git diff excerpts (largest first):")
        for h in r["hunks"]:
            print("\n▸ %s  %s (%d lines changed)" % (h["loc"], h["ctx"], h["changed"]))
            for b in h["body"]:
                print("    " + b)
            if h["truncated"]:
                print("    …")
    print("\nChange record: %s" % r["ledger"])


def strip_for_json(r):
    out = dict(r)
    out.pop("evidence", None)
    out["entries"] = [{k: e[k] for k in ("id", "type", "status", "title", "level", "shas", "unverified", "failed_checks", "files")}
                      for e in r["entries"]]
    return out


def parse_scope(value):
    if value in ("all", "a"):
        return "all_entries", None
    if value in ("branch", "b"):
        return "branch", None
    if re.fullmatch(r"C-\d{3,}", value):
        return "entry", value
    raise argparse.ArgumentTypeError("Scope must be C-xxx, all, or branch.")


def parse_view_scope(value):
    return ("entry", None) if value == "latest" else parse_scope(value)


def pick_mode(a, default):
    if getattr(a, "scope", None):
        return a.scope
    if getattr(a, "entry", None):
        return "entry", a.entry
    if getattr(a, "base", None):
        return "base", a.base
    if getattr(a, "latest_entry", False):
        return "entry", None
    for m in ("branch", "ledger", "since_checkpoint", "all_entries"):
        if getattr(a, m, False):
            return ("checkpoint" if m == "since_checkpoint" else m), None
    return default, None


def cmd_score(a):
    root = repo_root()
    cfg = load_cfg(root)
    mode, ref = pick_mode(a, "checkpoint" if a.cmd == "score" else "entry")
    brief = getattr(a, "brief", False)
    hunks = a.hunks if a.hunks is not None else (0 if brief else 4)
    r = analyze(root, cfg, mode, ref, hunks, a.current_entry)
    if a.json:
        print(json.dumps(strip_for_json(r), ensure_ascii=False, indent=1))
    else:
        shown = None
        if brief:
            st = state_load(root)
            shown = st.get("shown_constraints", {}) if (st.get("entry"), st.get("base")) == (a.current_entry, a.base) else {}
        print_analysis(r, show_hunks=hunks > 0, shown=shown)


def cmd_check(a):
    root = repo_root()
    cfg = load_cfg(root)
    mode, ref = pick_mode(a, "entry")
    r = analyze(root, cfg, mode, ref, a.hunks, a.current_entry)
    _, errors = parse_ledger(ledger_path(root))
    if a.json:
        print(json.dumps(strip_for_json(r), ensure_ascii=False, indent=1))
    else:
        print_analysis(r, show_hunks=a.hunks > 0, check_mode=True)
        if errors:
            print("\nChange record format issues:")
            for e in errors:
                print("  - " + e)


def cmd_checkpoint(a):
    root = repo_root()
    cfg = load_cfg(root)
    br = current_branch()
    segs, _ = resolve_range(root, cfg, "base" if a.base else "checkpoint", a.base)
    frm, tree = segs[0]
    frm_tree = git("rev-parse", frm + "^{tree}").strip()
    state = state_load(root)
    closes_round = state.get("entry") == a.entry and state.get("base") == frm_tree
    if frm_tree == tree and not a.force:
        print("No new changes. Checkpoint unchanged.")
        if closes_round:
            state_clear(root)
        return
    ref = cp_ref(br)
    parent = git("rev-parse", ref).strip() if git_ok("rev-parse", "--verify", "-q", ref) else None
    base_parent = None
    if a.base and (not parent or frm_tree != git("rev-parse", parent + "^{tree}").strip()):
        # Keep the starting tree for later entry-scoped diffs.
        base_parent = make_commit(frm_tree, "light-work round start")
    msg = "ledger checkpoint entry=%s from=%s at=%s" % (a.entry or "-", frm_tree,
                                                         _dt.datetime.now().isoformat(timespec="seconds"))
    git("update-ref", ref, make_commit(tree, msg, parent, base_parent))
    if closes_round:
        state_clear(root)
    print("✓ Checkpoint recorded (%s%s). Subsequent score starts here." % (
        tree[:7], ", entry " + a.entry if a.entry else ""))


def cmd_snapshot(a):
    root = repo_root()
    if not a.entry:
        if a.base:
            die("--base requires --entry.")
        print(worktree_tree(root))
        return
    entries, _ = parse_ledger(ledger_path(root))
    if not any(e["id"] == a.entry and e["status"] == "open" for e in change_entries(entries)):
        die("No open change record found for %s." % a.entry)
    base = git("rev-parse", "--verify", "--end-of-options", a.base + "^{tree}").strip() if a.base else worktree_tree(root)
    state_save(root, {"branch": current_branch(), "entry": a.entry, "base": base})
    print(base)


def cmd_lint(a):
    root = repo_root()
    lp = ledger_path(root)
    if not os.path.exists(lp):
        die("No change record: %s" % os.path.relpath(lp, root))
    entries, errors = parse_ledger(lp)
    ids = [e["id"] for e in entries]
    all_ids = set(ids) | {c["id"] for e in entries for c in e["constraints"]}
    seen = set()
    for e in entries:
        if e["id"] in seen:
            errors.append("Duplicate entry ID: %s" % e["id"])
        seen.add(e["id"])
        f = e["fields"]
        for need in ("Intent", "Verification"):
            if need not in f:
                errors.append("%s is missing %s." % (e["id"], need))
        if e["type"] != "baseline" and "Level" not in f:
            errors.append("%s is missing Level (use Pending when recording the intent)." % e["id"])
        if e["status"] == "settled" and e["type"] != "baseline" and e["level"] is None:
            errors.append("%s is settled but its level is pending." % e["id"])
        if e["status"] == "settled" and e["type"] != "baseline" and not e["files"]:
            errors.append("%s is settled but has no Files field." % e["id"])
        if e["level"] is not None and e["level"] >= 1 and not e["constraints"] and e["type"] != "chore":
            errors.append("%s is L%d and needs at least one testable constraint." % (e["id"], e["level"]))
        for c in e["constraints"]:
            if not c["id"].startswith(e["id"] + "."):
                errors.append("Constraint %s does not belong to %s." % (c["id"], e["id"]))
            if len(c["text"]) < 6 or re.search(r"(处理好|注意|优化|合理|正确处理)", c["text"]):
                errors.append("Constraint %s is too vague to verify: %s" % (c["id"], c["text"]))
        if e["type"] == "bug" and e["status"] == "settled" and f.get("Root cause", "").strip().lower() in ("", "pending", "待查"):
            errors.append("%s is a settled bug and needs a root cause." % e["id"])
        for v in e["verified"]:
            if re.search(r"(应该|理论上|估计|看起来|大概|should|probably|seems)", v, re.I):
                errors.append("%s verification is not evidence: %s. Record only executed checks and results." % (e["id"], v))
        for s in e["supersedes"] + e["related"]:
            if s not in all_ids:
                errors.append("%s links to missing entry or constraint %s." % (e["id"], s))
    if errors:
        print("✗ %d issues:" % len(errors))
        for x in errors:
            print("  - " + x)
        sys.exit(1)
    print("✓ Change record valid (%d entries)" % len(entries))


def cmd_backfill(a):
    root = repo_root()
    lp = ledger_path(root)
    if not os.path.exists(lp):
        return
    sha = git("rev-parse", "--short", a.commit).strip()
    files = set(git("diff-tree", "--root", "--no-commit-id", "--name-only", "--no-renames", "-r", "-z", a.commit).split("\0")) - {""}
    entries, _ = parse_ledger(lp)
    targets = [e for e in entries if e["type"] != "baseline" and e["status"] != "dropped"
               and (e["status"] == "open" or not e["shas"])
               and any(path_match(f, e["files"]) for f in files) and sha not in e["shas"]]
    if not targets:
        return
    expected = {e["id"]: {} for e in targets}
    for round_ in checkpoint_chain():
        if round_["entry"] not in expected:
            continue
        changed = git("diff", "--name-only", "--no-renames", "-z", round_["from"], round_["tree"]).split("\0")
        for path in filter(None, changed):
            expected[round_["entry"]][path] = round_["tree"]

    # Check the committed content against the checkpoint before linking an entry.
    differences = {}
    tid = set()
    for entry, paths in expected.items():
        if files.isdisjoint(paths):
            continue
        for path, tree in paths.items():
            if tree not in differences:
                differences[tree] = set(git("diff", "--name-only", "--no-renames", "-z", tree, a.commit).split("\0"))
            if path in differences[tree]:
                break
        else:
            tid.add(entry)

    if not tid:
        return
    lines = open(lp, encoding="utf-8").read().splitlines()
    settle = {e["id"] for e in targets if e["id"] in tid and e["status"] == "open" and e["level"] is not None}
    entries_with_commit_field = {e["id"]: "Commit" in e["fields"] for e in targets}
    out, cur, done = [], None, set()
    for ln in lines:
        m = HEADER_RE.match(ln.strip()) if ln.startswith("### ") else None
        if m:
            cur = m.group(1)
            # Settle reviewed entries whose checkpoint matches the commit.
            if cur in settle:
                ln = ln.replace(" · open", " · settled", 1)
        if cur in tid and cur not in done and FIELD_RE.match(ln):
            label = FIELD_RE.match(ln).group(1).strip()
            if FIELD_ALIASES.get(label, label) == "Commit":
                val = FIELD_RE.match(ln).group(2).strip()
                val = "" if val.startswith(("(", "（", "待")) else val
                ln = "- %s: %s" % (label, ", ".join(x for x in (val, sha) if x))
                done.add(cur)
        out.append(ln)
        # Insert a missing commit field after the files field, using the same language.
        field = FIELD_RE.match(ln)
        if cur in tid and cur not in done and field:
            label = field.group(1).strip()
            if FIELD_ALIASES.get(label, label) == "Files" and not entries_with_commit_field.get(cur):
                commit_label = "提交" if label in FIELD_ALIASES else "Commit"
                out.append("- %s: %s" % (commit_label, sha))
                done.add(cur)
    open(lp, "w", encoding="utf-8").write("\n".join(out) + "\n")
    print("ai-light-work: Linked %s to %s" % (sha, ", ".join(sorted(done))))


def cmd_stats(a):
    root = repo_root()
    entries, _ = parse_ledger(ledger_path(root))
    ch = [e for e in entries if e["type"] != "baseline"]
    if not ch:
        print("No change entries yet.")
        return
    cnt = {i: 0 for i in range(4)}
    for e in ch:
        if e["level"] is not None:
            cnt[e["level"]] += 1
    n = sum(cnt.values()) or 1
    print("%d entries · " % len(ch) + " · ".join("L%d %d" % (i, cnt[i]) for i in range(4)))
    by_type = {}
    for e in ch:
        by_type[e["type"]] = by_type.get(e["type"], 0) + 1
    print("Types: " + " · ".join("%s %d" % kv for kv in by_type.items()))
    print("%d open · %d recorded validation failures" % (sum(e["status"] == "open" for e in ch),
                                               sum(len(e["failed_checks"]) for e in ch)))
    if cnt[3] / n > 0.3:
        print("⚠ %.0f%% of entries are L3. Consider splitting the work into smaller changes." % (100.0 * cnt[3] / n))


def cmd_conflicts(a):
    """Find overlapping, reverted and frequently revised changes."""
    root = repo_root()
    cfg = load_cfg(root)
    lp = ledger_path(root)
    entries, _ = parse_ledger(lp)
    chain = checkpoint_chain()
    ids = None
    if a.recorded_only:
        ids = {e["id"] for e in change_entries(entries)}
        chain = [c for c in chain if c["entry"] in ids]
    by_id = {e["id"]: e for e in entries}
    test_re = re.compile(cfg["test_regex"])
    per = {}          # entry -> {"rounds", "keys", "added": {file: set}, "removed": {file: set}}
    order = []
    unowned = 0
    for c in chain:
        if not c["from"]:
            continue
        e = c["entry"] if c["entry"] and c["entry"] != "-" else None
        if e is None:
            unowned += 1
            e = "(unassigned)"
        if e not in per:
            per[e] = {"rounds": 0, "keys": set(), "added": {}, "removed": {}}
            order.append(e)
        per[e]["rounds"] += 1
        for path, v in parse_diff(root, c["from"], c["tree"]).items():
            if glob_hit(path, cfg["exclude"]) or v["binary"] or test_re.search(path):
                continue
            for n in changed_symbols(root, c["from"], c["tree"], path):
                per[e]["keys"].add((path, n))
            for sign, text in v["lines"]:
                t = text.strip()
                if len(t) < 8 or t in ("}", "});", "end"):
                    continue
                per[e]["added" if sign == "+" else "removed"].setdefault(path, set()).add(t)
    # Hotspots are file/symbol pairs shared by at least two entries.
    hot = {}
    for e in order:
        for k in per[e]["keys"]:
            hot.setdefault(k, [])
            if e not in hot[k]:
                hot[k].append(e)
    hotspots = sorted([(k, v) for k, v in hot.items() if len(v) >= 2], key=lambda x: -len(x[1]))
    # Find earlier additions that later entries removed.
    reverts = []
    for i, e1 in enumerate(order):
        for e2 in order[i + 1:]:
            if e1 == e2:
                continue
            for path, added in per[e1]["added"].items():
                gone = added & per[e2]["removed"].get(path, set())
                if gone:
                    reverts.append({"later": e2, "earlier": e1, "file": path, "n": len(gone),
                                    "sample": sorted(gone)[:2]})
    act, dead = active_constraints(entries)
    hot_files = sorted({k[0] for k, _ in hotspots})
    cons_on_hot = [c for c in act if c["global"] or any(path_match(f, c["files"]) for f in hot_files)]
    many_rounds = [(e, per[e]["rounds"]) for e in order if per[e]["rounds"] >= 3]
    sup = [(e["id"], e["supersedes"]) for e in entries
           if e["supersedes"] and (ids is None or e["id"] in ids)]
    # Pending changes
    pending = False
    if not a.recorded_only:
        segs, _ = resolve_range(root, cfg, "checkpoint")
        pending = git("rev-parse", segs[0][0] + "^{tree}").strip() != segs[0][1]

    res = {"entries_with_diff": order, "unowned_rounds": unowned,
           "hotspots": [{"file": k[0], "symbol": k[1], "entries": v} for k, v in hotspots],
           "reverts": reverts, "constraints_on_hotspots": [{"id": c["id"], "text": c["text"], "global": c["global"]} for c in cons_on_hot],
           "many_rounds": many_rounds, "supersedes": sup, "pending_changes": pending}
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
        return
    print("Change record: %s · %d entries with diffs (%s)" % (os.path.relpath(lp, root), len(order), ", ".join(order) or "-"))
    if not chain:
        print("No checkpoints yet. Record a closeout before checking conflicts between entries.")
    if pending:
        print("⚠ There are unclosed changes since the last checkpoint.")
    if unowned:
        print("⚠ %d rounds have no entry (checkpoint had no --entry)." % unowned)
    if reverts:
        print("\nReversions and rewrites (later entries removed earlier additions):")
        for r in reverts:
            print("  - %s removed or rewrote %d lines added by %s in %s. Example: %s" % (
                r["later"], r["n"], r["earlier"], r["file"], " | ".join(x[:60] for x in r["sample"])))
    if hotspots:
        print("\nHotspots (shared by multiple entries):")
        for h in res["hotspots"][:15]:
            print("  - %s · %s ← %s" % (h["file"], h["symbol"], " → ".join(h["entries"])))
    if many_rounds:
        print("\nFrequently revised entries (3+ rounds): %s" % ", ".join("%s×%d" % x for x in many_rounds))
    if sup:
        print("\nSuperseded constraints: %s" % "；".join("%s supersedes %s" % (i, ",".join(v)) for i, v in sup))
    if cons_on_hot:
        print("\nActive constraints to verify at hotspots:")
        for c in cons_on_hot:
            print("  - %s%s %s" % (c["id"], "[global]" if c["global"] else "", c["text"]))
    if not (reverts or hotspots or many_rounds):
        print("\nNo overlap or reversions found.")


# Codex apply_patch embeds file paths in the patch text.


def cmd_why(a):
    """Trace a line from Git blame to its commit and change record."""
    root = repo_root()
    entries, _ = parse_ledger(ledger_path(root))
    entries = [e for e in entries if e["status"] != "dropped"]
    _, dead = active_constraints(entries)
    later = {}
    for e in entries:
        for s_ in e["supersedes"]:
            later.setdefault(s_.split(".")[0], []).append(e["id"])
    cfg = load_cfg(root)
    mb = merge_base(detect_base(cfg))
    sr = start_ref()
    start_ct = int(git("log", "-1", "--format=%ct", sr, check=False).strip() or 0) if git_ok("rev-parse", "--verify", "-q", sr) else 0

    def show(e, path):
        print("  %s · %s · %s · %s" % (e["id"], e["type"], e["status"], e["title"]))
        f = e["fields"]
        for k in ("Intent", "Root cause"):
            if f.get(k) and f[k] not in ("Pending", "待查", "-", "None", "无"):
                print("    %s: %s" % (k, f[k]))
        for c in e["constraints"]:
            print("    %s %s%s" % (c["id"], c["text"], " (superseded)" if c["id"] in dead else ""))
        if later.get(e["id"]):
            print("    Later superseded or reworked by: %s" % ", ".join(later[e["id"]]))

    for spec in a.targets:
        m = re.match(r"^(.+?):(\d+)(?:-(\d+))?$", spec)
        if not m:
            die("Expected PATH:LINE or PATH:START-END, such as src/a.ts:42.")
        path = rel_to_root(root, m.group(1)) or m.group(1)
        lo, hi = int(m.group(2)), int(m.group(3) or m.group(2))
        raw = git("blame", "--porcelain", "-L", "%d,%d" % (lo, hi), "--", path, check=False, cwd=root)
        shas = []
        for ln in raw.splitlines():
            mm = re.match(r"^([0-9a-f]{40}) \d+ \d+", ln)
            if mm and mm.group(1) not in shas:
                shas.append(mm.group(1))
        if not shas:
            print("%s: git blame returned no results. Check the path and line numbers." % spec)
            continue
        by_file = [e for e in entries if e["type"] != "baseline" and path_match(path, e["files"])]
        for sha in shas:
            if set(sha) == {"0"}:
                print("%s ← Uncommitted change" % spec)
                hits = [e for e in by_file if e["status"] == "open"] or by_file[-1:]
                for e in hits:
                    show(e, path)
                if not hits:
                    print("  No change record lists this file.")
                continue
            info = git("log", "-1", "--date=short", "--format=%h %ad %s", sha, check=False, cwd=root).strip()
            print("%s ← %s" % (spec, info))
            hits = [e for e in entries if any(sha.startswith(x) for x in e["shas"])]
            narrowed = [e for e in hits if path_match(path, e["files"])]
            if narrowed or hits:
                for e in (narrowed or hits):
                    show(e, path)
                continue
            if mb and git_ok("merge-base", "--is-ancestor", sha, mb):
                print("  This line was already on the base branch.")
            elif start_ct and int(git("log", "-1", "--format=%ct", sha, check=False).strip() or 0) <= start_ct:
                print("  This commit predates the starting snapshot and has no per-entry record.")
            else:
                print("  This commit is not linked to a change record.")
                for e in by_file[-3:]:
                    print("  Entry for this file: %s %s" % (e["id"], e["title"]))


def cmd_ask(a):
    """Suppress this round's reminder while waiting for a conflict decision."""
    root = repo_root()
    st = state_load(root)
    if st:
        st["awaiting"] = True
        state_save(root, st)
        print("✓ Marked as awaiting a user decision")


def cmd_view(a):
    """Render offline HTML with the Git diff for the selected scope."""
    from lw_report import report_locale, review_page
    root = repo_root()
    br = current_branch()
    lp = ledger_path(root, br)
    if not os.path.exists(lp):
        die("No change record exists for the current branch.")
    report = "" if sys.stdin.isatty() else sys.stdin.read().strip()
    analysis = None
    if a.scope or a.base:
        mode, ref = pick_mode(a, "entry")
        _, text = report_locale(a.lang)
        analysis = analyze(root, load_cfg(root), mode, ref, 0, a.current_entry, evidence=True, scope_text=text)
    out = page_path(root, br)
    with open(lp, encoding="utf-8") as ledger:
        page = review_page(a.title, br, report, ledger.read(), analysis, lang=a.lang)
    with open(out, "w", encoding="utf-8") as output:
        output.write(page)
    print("✓ %s" % os.path.relpath(out, root))
    if a.open:
        open_report(out)


def open_report(path):
    """Open a local report through the platform's file handler when requested."""
    try:
        if os.name == "nt":
            os.startfile(os.path.abspath(path))
        else:
            opener = "open" if sys.platform == "darwin" else "xdg-open"
            subprocess.run([opener, path], check=True)
    except (OSError, subprocess.SubprocessError):
        print("  Could not open the report automatically. Open the file above.")


def report_language_tag(value):
    # Only report commands need to load the renderer and its HTML template.
    from lw_report import language_tag
    return language_tag(value)


def main():
    ap = argparse.ArgumentParser(prog="lw.py", description="ai-light-work branch-local change records")
    sp = ap.add_subparsers(dest="cmd")
    p = sp.add_parser("init"); p.add_argument("--force", action="store_true", help=argparse.SUPPRESS)
    p.set_defaults(fn=cmd_init)
    p = sp.add_parser("context"); p.add_argument("--files", nargs="*"); p.add_argument("--limit", type=int, default=30)
    p.add_argument("--brief", action="store_true", help="Find open entries or show new constraints for the specified files.")
    p.set_defaults(fn=cmd_context)
    p = sp.add_parser("next-id"); p.add_argument("--baseline", action="store_true"); p.set_defaults(fn=cmd_next_id)
    for name, fn, nh in (("review", cmd_score, None), ("check", cmd_check, 0), ("score", cmd_score, 4)):
        p = sp.add_parser(name)
        g = p.add_mutually_exclusive_group()
        if name != "score":
            g.add_argument("scope", nargs="?", type=parse_scope, metavar="[C-xxx | all | branch]",
                           help="Defaults to the latest entry. Use all/a or branch/b to widen the scope.")
        g.add_argument("--base", help="Compare the specified ref with the worktree.")
        p.add_argument("--current-entry", help="Label the current round when using --base.")
        g.add_argument("--branch", action="store_true", help="Full branch (merge base..worktree).")
        g.add_argument("--ledger", action="store_true", help="Change record (starting snapshot..worktree)")
        g.add_argument("--since-checkpoint", action="store_true", help="Last checkpoint..worktree")
        g.add_argument("--entry", help="All completed rounds of an entry, such as C-004.")
        if name == "score":
            g.add_argument("--latest-entry", action="store_true", help="The latest change record entry.")
        else:
            g.add_argument("--all-entries", action="store_true", help="All completed rounds of recorded entries.")
        p.add_argument("--hunks", type=int, default=nh)
        p.add_argument("--json", action="store_true")
        if name == "review":
            p.add_argument("--brief", action="store_true", help="Summarize a current round without default diff excerpts.")
        p.set_defaults(fn=fn)
    p = sp.add_parser("snapshot", help="Capture the worktree before editing.")
    p.add_argument("--entry", help="Activate a round for an open change entry.")
    p.add_argument("--base", help="Reuse the original starting tree of an unfinished round.")
    p.set_defaults(fn=cmd_snapshot)
    p = sp.add_parser("checkpoint"); p.add_argument("--entry"); p.add_argument("--base"); p.add_argument("--force", action="store_true")
    p.set_defaults(fn=cmd_checkpoint)
    p = sp.add_parser("conflicts"); p.add_argument("--json", action="store_true")
    p.add_argument("--recorded-only", action="store_true", help="Only analyze checkpoints assigned to change entries.")
    p.set_defaults(fn=cmd_conflicts)
    sp.add_parser("lint").set_defaults(fn=cmd_lint)
    sp.add_parser("ask", help="Call before asking the user to resolve a conflict.").set_defaults(fn=cmd_ask)
    p = sp.add_parser("why", help="Find the change record for a line."); p.add_argument("targets", nargs="+", metavar="PATH:LINE")
    p.set_defaults(fn=cmd_why)
    p = sp.add_parser("backfill"); p.add_argument("--commit", default="HEAD"); p.set_defaults(fn=cmd_backfill)
    sp.add_parser("stats").set_defaults(fn=cmd_stats)
    p = sp.add_parser("view"); p.add_argument("--open", action="store_true")
    p.add_argument("--lang", type=report_language_tag, default="en", help="Report language tag (default: en).")
    p.add_argument("--title", help="Report title, such as Branch review or C-004 review."); p.set_defaults(fn=cmd_view)
    g = p.add_mutually_exclusive_group()
    g.add_argument("--scope", type=parse_view_scope, metavar="SCOPE", help="Report scope: latest, C-xxx, all, or branch.")
    g.add_argument("--base", help="Starting snapshot for the current round.")
    p.add_argument("--current-entry", help="Label the current entry when using --base.")
    p = sp.add_parser("hook"); p.add_argument("event", choices=["session-start", "prompt", "pre-edit", "post-edit", "stop"])
    p.set_defaults(fn=cmd_hook)
    a = ap.parse_args()
    if getattr(a, "current_entry", None) and not a.base:
        ap.error("--current-entry requires --base")
    if a.cmd == "review" and a.brief and (not a.current_entry or a.json):
        ap.error("review --brief requires --base and --current-entry and cannot be combined with --json")
    if not getattr(a, "fn", None):
        ap.print_help()
        return
    try:
        a.fn(a)
    except RuntimeError as e:
        die(str(e))
