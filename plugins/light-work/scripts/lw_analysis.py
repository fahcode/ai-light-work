"""Analyze scoped Git changes and their recorded constraints."""
import fnmatch
import os
import re
import subprocess
from lw_git import (LEDGER_DIR, current_branch, detect_base, die, empty_tree, git,
                    git_ok, has_head, merge_base, parse_diff, slug, worktree_tree)
from lw_record import active_constraints, ledger_path, parse_ledger, path_match

CP_PREFIX = "refs/light-work/cp/"        # Each checkpoint links an entry to its starting tree.


START_PREFIX = "refs/light-work/start/"  # Initial worktree snapshot.


IFACE_RES = [re.compile(p) for p in [
    r"^\s*export\s", r"^\s*(public|protected|open)\s", r"^\s*(interface|type|enum)\s+\w",
    r"^\s*func\s+(\([^)]*\)\s*)?[A-Z]", r"module\.exports", r"^\s*@(Get|Post|Put|Delete|Patch|Request)Mapping",
    r"^\s*(message|service|rpc)\s+\w", r"^\s*(class|def)\s+[A-Za-z]",
]]


DEF_RE = re.compile(
    r"\b(?:function|def|func|class|fun|interface|type|enum)\s+(?:\([^)]*\)\s*)?([A-Za-z_]\w{2,})"
    r"|\b(?:const|let|var)\s+([A-Za-z_]\w{2,})\s*=\s*(?:async\s*)?(?:\(|function|[A-Za-z_]\w*\s*=>)")


def glob_hit(path, pats):
    base = os.path.basename(path)
    return any(fnmatch.fnmatch(path, p) or fnmatch.fnmatch(base, p) for p in pats)


def tokens(s):
    return [t.lower() for t in re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])", s)]


def kw_hits(text, kws):
    toks = set(tokens(text))
    hits = set()
    for k in kws:
        if re.search(r"[^\x00-\x7f]", k):
            if k in text:
                hits.add(k)
        elif k.endswith("*"):
            pre = k[:-1].lower()
            if any(t.startswith(pre) for t in toks):
                hits.add(k[:-1])
        else:
            kl = k.lower()
            if kl in toks or (kl + "s") in toks:
                hits.add(k)
    return hits


def cp_ref(br=None):
    return CP_PREFIX + slug(br or current_branch())


def start_ref(br=None):
    return START_PREFIX + slug(br or current_branch())


def checkpoint_chain(br=None):
    """Checkpoints in chronological order, with tree, entry and from."""
    ref = cp_ref(br)
    if not git_ok("rev-parse", "--verify", "-q", ref):
        return []
    out = git("log", "--first-parent", "--format=%T%x1f%s%x1e", ref)
    chain = []
    for rec in out.split("\x1e"):
        rec = rec.strip()
        if not rec:
            continue
        tree, subj = rec.split("\x1f", 1)
        m_e = re.search(r"entry=(\S+)", subj)
        m_f = re.search(r"from=([0-9a-f]+)", subj)
        if m_f:
            chain.append({"tree": tree, "entry": m_e.group(1) if m_e else None, "from": m_f.group(1)})
    chain.reverse()
    return chain


def head_or_empty():
    return git("rev-parse", "HEAD^{tree}").strip() if has_head() else empty_tree()


def change_entries(entries):
    return [e for e in entries if e["type"] != "baseline" and e["status"] != "dropped"]


def entry_ranges(entries, mode, ref, text=str):
    selected = change_entries(entries)
    if mode == "entry":
        if ref is None and selected:
            ref = selected[-1]["id"]
        if ref is None:
            die("No change records to inspect on this branch.")
        selected = [e for e in entries if e["id"] == ref and e["type"] != "baseline"]
        if not selected:
            die("No change record found for %s." % ref)
    ids = {e["id"] for e in selected}
    rounds = [c for c in checkpoint_chain() if c["entry"] in ids and c["from"]]
    recorded = {c["entry"] for c in rounds}
    missing = [e["id"] for e in selected if e["id"] not in recorded]
    if mode == "entry":
        if missing:
            die("%s has no checkpoint. Its diff is unavailable." % ref)
        count = len(rounds)
        label = text("%s (%d completed round)" if count == 1 else "%s (%d completed rounds)") % (ref, count)
    else:
        label = text("All recorded changes (%d entries, %d rounds)") % (len(recorded), len(rounds))
        if missing:
            label += " · " + text("Missing checkpoints: %s") % ", ".join(missing)
    return [(c["from"], c["tree"]) for c in rounds], label, selected


def resolve_range(root, cfg, mode, ref=None, text=str):
    """Return the ranges and label for the worktree diff."""
    br = current_branch()
    cur = worktree_tree(root)
    if mode == "base":
        if not git_ok("rev-parse", "--verify", "-q", ref):
            die("Cannot find ref: %s" % ref)
        return [(git("rev-parse", ref).strip(), cur)], text("%s..worktree") % ref
    if mode == "branch":
        base = detect_base(cfg)
        mb = merge_base(base)
        if mb:
            return [(mb, cur)], text("Full branch (%s merge base %s..worktree)") % (base, mb[:7])
        return [(head_or_empty(), cur)], text("Cannot find %s. Using HEAD..worktree.") % base
    if mode == "ledger":
        sr = start_ref(br)
        if git_ok("rev-parse", "--verify", "-q", sr):
            return [(git("rev-parse", sr + "^{tree}").strip(), cur)], "Change record (starting snapshot..worktree)"
        return resolve_range(root, cfg, "branch", text=text)[0], "No starting snapshot. Using the full branch."
    # Default checkpoint range.
    if git_ok("rev-parse", "--verify", "-q", cp_ref(br)):
        return [(git("rev-parse", cp_ref(br) + "^{tree}").strip(), cur)], "Last checkpoint..worktree"
    if git_ok("rev-parse", "--verify", "-q", start_ref(br)):
        return [(git("rev-parse", start_ref(br) + "^{tree}").strip(), cur)], "Starting snapshot..worktree"
    return [(head_or_empty(), cur)], "HEAD..worktree (no checkpoint yet)"


def merge_diffs(parts):
    out = {}
    for d in parts:
        for p, v in d.items():
            if p not in out:
                out[p] = v
            else:
                o = out[p]
                o["add"] += v["add"]; o["del"] += v["del"]
                o["lines"] += v["lines"]; o["hunks"] += v["hunks"]
    return out


def module_key(path, depth):
    parts = path.split("/")[:-1]
    return "/".join(parts[:depth]) if parts else "."


def analyze(root, cfg, mode="checkpoint", ref=None, nhunks=4, current_entry=None, evidence=False, scope_text=str):
    lp = ledger_path(root)
    entries, _ = parse_ledger(lp)
    scoped_entries = entries
    if mode in ("entry", "all_entries"):
        segs, label, scoped_entries = entry_ranges(entries, mode, ref, scope_text)
    else:
        segs, label = resolve_range(root, cfg, mode, ref, scope_text)
        if current_entry:
            scoped_entries = [e for e in change_entries(entries) if e["id"] == current_entry]
            if not scoped_entries:
                die("No active change record found for %s." % current_entry)
            label = scope_text("%s (current round)") % current_entry
    parts = []
    for base, end in segs:
        part = parse_diff(root, base, end)
        if evidence:
            for file_diff in part.values():
                for hunk in file_diff["hunks"]:
                    hunk["revision"] = "%s → %s" % (base[:8], end[:8])
        parts.append(part)
    diff = merge_diffs(parts)
    L = cfg["levels"]
    test_re = re.compile(cfg["test_regex"])
    eff_files, test_files, skipped = [], [], []
    for p, d in diff.items():
        if glob_hit(p, cfg["exclude"]) or d["binary"]:
            skipped.append(p)
        elif test_re.search(p):
            test_files.append(p)
        else:
            eff_files.append(p)
    eff_lines = sum(diff[p]["add"] + diff[p]["del"] for p in eff_files)
    eff_del = sum(diff[p]["del"] for p in eff_files)
    modules = sorted(set(module_key(p, cfg["module_depth"]) for p in eff_files))
    schema = [p for p in eff_files if glob_hit(p, cfg["schema"])]
    config = [p for p in eff_files if glob_hit(p, cfg["config"])]

    # Only removed exports and changed signatures count as interface changes.
    NAME_RE = re.compile(r"(?:function|class|interface|type|enum|const|let|var|def|func|fun|message|service|rpc)"
                         r"\s+(?:\([^)]*\)\s*)?(\w+)")

    def sig(text):
        t = text.strip()
        if "=>" in t:
            return re.sub(r"\s+", "", t.split("=>")[0])
        if "(" in t:
            return re.sub(r"\s+", "", t.split("{")[0].rstrip(":"))
        return re.sub(r"\s+", "", t.split("=")[0])

    groups = {}
    for p in eff_files:
        for sign, text in diff[p]["lines"]:
            if any(r.search(text) for r in IFACE_RES):
                m = NAME_RE.search(text)
                key = (p, m.group(1) if m else text.strip()[:40])
                groups.setdefault(key, {"-": [], "+": []})[sign].append(text)
    iface, new_exports = [], []
    for (p, name), g in groups.items():
        if g["-"] and not g["+"]:
            iface.append("Removed %s: %s" % (p, g["-"][0].strip()[:80]))
        elif g["+"] and not g["-"]:
            new_exports.append("%s: %s" % (p, name))
        elif set(map(sig, g["-"])) != set(map(sig, g["+"])):
            iface.append("Signature %s: %s → %s" % (p, g["-"][0].strip()[:60], g["+"][0].strip()[:60]))

    hi_path, hi_line, md_hits = set(), {}, set()
    for p in eff_files + schema:
        hi_path |= kw_hits(p, cfg["sensitive_high"])
        for _, text in diff.get(p, {}).get("lines", []):
            for k in kw_hits(text, cfg["sensitive_high"]):
                hi_line[k] = hi_line.get(k, 0) + 1
            md_hits |= kw_hits(text, cfg["sensitive_medium"])
        md_hits |= kw_hits(p, cfg["sensitive_medium"])
    hi_strong = sorted(hi_path | {k for k, n in hi_line.items() if n >= 2})
    hi_weak = sorted(set(hi_line) - set(hi_strong))

    # Match active constraints and registered paths.
    act, _ = active_constraints(entries)
    changed = list(diff.keys())
    touched = [c for c in act if not c["global"] and any(path_match(p, c["files"]) for p in changed)]
    globals_ = [c for c in act if c["global"]]
    registered = set()
    for e in entries:
        if e["status"] != "dropped":
            registered.update(e["files"])
    unregistered = [p for p in eff_files if not path_match(p, list(registered))]

    level, reasons = 0, []

    def bump(lv, why):
        nonlocal level
        level = max(level, lv)
        reasons.append("L%d ← %s" % (lv, why))

    if not diff:
        reasons.append("No changes")
    elif not eff_files:
        reasons.append("L0 ← Only tests, docs, lockfiles or assets changed")
    # Report each signal at the highest level it reaches.
    if eff_lines >= L["l3_lines"]:
        bump(3, "%d effective lines ≥ %d" % (eff_lines, L["l3_lines"]))
    elif eff_lines >= L["l1_lines"]:
        bump(2, "%d effective lines ≥ %d" % (eff_lines, L["l1_lines"]))
    elif eff_lines > L["l0_lines"]:
        bump(1, "%d effective lines > %d" % (eff_lines, L["l0_lines"]))
    nf = len(eff_files)
    if nf > L["l3_files"]:
        bump(3, "%d files changed > %d" % (nf, L["l3_files"]))
    elif nf > L["l1_files"]:
        bump(2, "%d files changed > %d" % (nf, L["l1_files"]))
    elif nf > 1:
        bump(1, "%d files changed" % nf)
    if len(modules) >= L["l3_modules"]:
        bump(3, "Across %d modules: %s" % (len(modules), ", ".join(modules)))
    elif len(modules) >= 2:
        bump(2, "Across 2 modules: %s" % ", ".join(modules))
    if iface:
        bump(2, "%d interface changes (removed exports or changed signatures)" % len(iface))
    if config:
        bump(2, "Changed configuration: %s" % ", ".join(config[:4]))
    if hi_strong:
        bump(3, "Sensitive areas: %s" % ", ".join(hi_strong[:6]))
    elif hi_weak:
        bump(2, "Isolated sensitive keywords: %s" % ", ".join(hi_weak))
    if md_hits:
        bump(2, "Relevant keywords: %s" % ", ".join(sorted(md_hits)[:6]))
    if schema:
        bump(3, "Schema, migrations or interfaces: %s" % ", ".join(schema[:4]))
    # Constraints require review at every level without increasing complexity.
    if touched:
        reasons.append("·· Affected constraints: %s (review each one)" % ", ".join(c["id"] for c in touched[:8]))

    # Use git grep to find references to removed or changed definitions.
    reference_tree = segs[-1][1] if segs else None

    def references(name, output_flag):
        out = git("grep", output_flag, "-w", "-I", "-e", name, reference_tree,
                  "--", ".", ":(exclude)%s" % LEDGER_DIR, check=False, cwd=root)
        prefix = reference_tree + ":"
        return [line[len(prefix):] for line in out.splitlines() if line.startswith(prefix)]

    minus, plus = {}, {}
    for p in eff_files:
        for sign, text in diff[p]["lines"]:
            for m in DEF_RE.finditer(text):
                name = m.group(1) or m.group(2)
                (minus if sign == "-" else plus).setdefault(name, set()).add(p)
    removed = sorted(n for n in minus if n not in plus)
    resig = sorted(n for n in minus if n in plus)
    impact = []
    for n in (removed + resig)[:8]:
        refs = [ln for ln in references(n, "-n") if not DEF_RE.search(ln.split(":", 2)[-1])]
        fset = sorted(set(ln.split(":", 1)[0] for ln in refs))
        impact.append({"name": n, "kind": "Removed" if n in removed else "Signature changed", "refs": len(refs),
                       "files": fset[:8], "sample": refs[:3]})

    # Find name matches in unchanged files for functions whose implementation changed.
    # Direct matches are hints and do not affect the level.
    callers = []
    skip = set(removed + resig) | {"for", "while", "switch", "catch", "return", "function", "constructor", "(file scope)"}
    syms = []
    for p in eff_files[:10]:
        for b, c in segs:
            for n in changed_symbols(root, b, c, p):
                if n and n not in skip and len(n) >= 4 and n not in syms:
                    syms.append(n)
    for n in syms[:8]:
        fs = [f for f in references(n, "-l") if f not in diff and not test_re.search(f)]
        if fs:
            callers.append({"name": n, "files": fs[:5], "n": len(fs)})

    flags = []
    for it in impact:
        if it["kind"] == "Removed" and it["refs"]:
            count = it["refs"]
            flags.append("Removed %s still has %d reference%s: %s" % (
                it["name"], count, "" if count == 1 else "s", ", ".join(it["files"][:4])))
    if eff_files and not test_files and eff_lines >= L["notest_lines"]:
        flags.append("%d lines changed without recognized test changes" % eff_lines)
    if eff_del >= 20 and eff_del > 2 * (eff_lines - eff_del):
        flags.append("Mostly deletions (%d lines). Check behavior that callers rely on." % eff_del)
    if unregistered and entries:
        flags.append("%d files are outside the change records" % len(unregistered))

    hunks = []
    for p in eff_files:
        for h in diff[p]["hunks"]:
            hunks.append((h["changed"], p, h))
    hunks.sort(key=lambda x: -x[0])
    top = []
    for _, p, h in hunks[:nhunks]:
        body = h["body"][:24]
        top.append({"loc": "%s:%d-%d" % (p, h["start"], h["start"] + max(h["len"], 1) - 1),
                    "ctx": h["ctx"], "changed": h["changed"], "body": body,
                    "truncated": len(h["body"]) > 24})

    return {
        "branch": current_branch(), "range": label, "level": level, "reasons": reasons, "flags": flags,
        "eff_lines": eff_lines, "eff_files": eff_files, "test_files": test_files, "skipped": skipped,
        "modules": modules, "iface": iface[:12], "new_exports": new_exports[:12], "schema": schema, "config": config,
        "sensitive": {"strong": hi_strong, "weak": hi_weak, "medium": sorted(md_hits)},
        "impact": impact, "callers": callers, "reference_tree": reference_tree,
        "touched_constraints": touched, "global_constraints": globals_, "unregistered": unregistered,
        "entries": scoped_entries, "hunks": top, "ledger": os.path.relpath(lp, root),
        "evidence": diff if evidence else None,
    }


def sym_of(text):
    m = DEF_RE.search(text or "")
    if m:
        return m.group(1) or m.group(2)
    m = re.search(r"([A-Za-z_]\w{2,})\s*\(", text or "")
    return m.group(1) if m else None


def blob_lines(root, tree, path):
    out = subprocess.run(["git", "show", "%s:%s" % (tree, path)], cwd=root,
                         capture_output=True, text=True, errors="replace")
    return out.stdout.splitlines() if out.returncode == 0 else []


def changed_symbols(root, frm, to, path):
    """Find enclosing symbols using each edit and the closest preceding definition."""
    raw = git("diff", "-U0", "--no-color", frm, to, "--", path, cwd=root, check=False)
    old, new = None, None
    syms = set()
    o_ln = n_ln = 0
    for ln in raw.splitlines():
        m = re.match(r"^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@(.*)$", ln)
        if m:
            o_ln, n_ln = int(m.group(1)), int(m.group(2))
            ctx_sym = sym_of(m.group(3))
            continue
        if ln.startswith(("+++", "---", "diff ", "index ")):
            continue
        if ln[:1] not in "+-":
            continue
        text = ln[1:]
        name = sym_of(text) if DEF_RE.search(text) else None
        if not name:
            if ln[0] == "-":
                old = old if old is not None else blob_lines(root, frm, path)
                src, at = old, o_ln
            else:
                new = new if new is not None else blob_lines(root, to, path)
                src, at = new, n_ln
            for i in range(min(at, len(src)) - 1, -1, -1):
                if DEF_RE.search(src[i]):
                    name = sym_of(src[i])
                    break
        syms.add(name or ctx_sym or "(file scope)")
        if ln[0] == "-":
            o_ln += 1
        else:
            n_ln += 1
    return syms
