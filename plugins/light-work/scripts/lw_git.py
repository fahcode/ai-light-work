"""Git access and worktree snapshots."""
import codecs
import os
import re
import shutil
import subprocess
import sys
import tempfile

LEDGER_DIR = ".light-work"           # One record per branch under .light-work/.


def git(*args, env=None, check=True, cwd=None):
    p = subprocess.run(["git"] + list(args), capture_output=True, text=True, env=env, cwd=cwd)
    if check and p.returncode != 0:
        raise RuntimeError("git %s failed: %s" % (" ".join(args), p.stderr.strip()))
    return p.stdout


def git_ok(*args):
    return subprocess.run(["git"] + list(args), capture_output=True, text=True).returncode == 0


def repo_root():
    try:
        return git("rev-parse", "--show-toplevel").strip()
    except RuntimeError:
        die("Not in a Git repository.")


def current_branch():
    b = git("symbolic-ref", "--short", "-q", "HEAD", check=False).strip()
    if b in ("", "HEAD"):
        sha = git("rev-parse", "--short", "HEAD", check=False).strip() or "nohead"
        return "detached-" + sha
    return b


def slug(branch):
    return re.sub(r"[^A-Za-z0-9._-]+", "-", branch).strip("-")


def has_head():
    return git_ok("rev-parse", "--verify", "-q", "HEAD")


def empty_tree():
    return subprocess.run(["git", "hash-object", "-t", "tree", "--stdin"], input="",
                          capture_output=True, text=True).stdout.strip()


def worktree_tree(root):
    """Snapshot tracked and unignored untracked files without changing the real index."""
    idx = git("rev-parse", "--git-path", "index", cwd=root).strip()
    if not os.path.isabs(idx):
        idx = os.path.join(root, idx)
    fd, tmp = tempfile.mkstemp(prefix="lw-index-")
    os.close(fd)
    try:
        if os.path.exists(idx):
            # Preserve the index timestamp so Git detects racy same-size edits.
            shutil.copy2(idx, tmp)
        else:
            os.remove(tmp)
        env = dict(os.environ, GIT_INDEX_FILE=tmp)
        git("add", "-A", "--", ".", env=env, cwd=root)  # Exclude .light-work when computing diffs.
        return git("write-tree", env=env, cwd=root).strip()
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def detect_base(cfg=None):
    sym = git("symbolic-ref", "-q", "refs/remotes/origin/HEAD", check=False).strip()
    if sym:
        return sym.rsplit("/", 1)[-1]
    for b in ("main", "master", "develop"):
        if git_ok("rev-parse", "--verify", "-q", b) or git_ok("rev-parse", "--verify", "-q", "origin/" + b):
            return b
    return "main"


def merge_base(base):
    for ref in (base, "origin/" + base):
        if git_ok("rev-parse", "--verify", "-q", ref):
            mb = git("merge-base", "HEAD", ref, check=False).strip()
            if mb:
                return mb
    return None


def die(msg, code=2):
    print("✗ " + msg, file=sys.stderr)
    sys.exit(code)


def diff_header_path(value):
    value = value.rstrip("\t")
    if value.startswith('"') and value.endswith('"'):
        # Git uses C escapes for special characters in paths.
        value = codecs.escape_decode(value[1:-1].encode("utf-8"))[0].decode("utf-8", errors="replace")
    return value


def parse_diff(root, base, cur):
    """Return {path: {"add","del","lines":[(+/-, text)], "hunks":[...]}}"""
    files = {}
    num = git("diff", "--numstat", "-z", "--no-renames", base, cur, "--", ".", ":(exclude)%s" % LEDGER_DIR, cwd=root)
    for ln in num.split("\0"):
        parts = ln.split("\t", 2)
        if len(parts) < 3:
            continue
        a, d, p = parts[0], parts[1], parts[2]
        files[p] = {"add": int(a) if a.isdigit() else 0, "del": int(d) if d.isdigit() else 0,
                    "binary": a == "-", "lines": [], "hunks": []}
    if not files:
        return files
    raw = git("-c", "core.quotePath=false", "diff", "-U2", "--no-renames", "--no-color",
              base, cur, "--", ".", ":(exclude)%s" % LEDGER_DIR, cwd=root)
    curf, hunk = None, None
    for ln in raw.splitlines():
        if ln.startswith("diff --git"):
            curf, hunk = None, None
            continue
        if hunk is None and ln.startswith("+++ "):
            p = diff_header_path(ln[4:])
            if p.startswith("b/"):  # Deleted files use /dev/null here. Keep the old path.
                curf = p[2:]
            continue
        if hunk is None and ln.startswith("--- "):
            p = diff_header_path(ln[4:])
            if p.startswith("a/"):
                curf = p[2:]
            continue
        m = re.match(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(.*)$", ln)
        if m and curf in files:
            new_len = int(m.group(4) or 1)
            start, ln_ = (int(m.group(3)), new_len) if new_len else (int(m.group(1)), int(m.group(2) or 1))  # Use old line numbers for deletions.
            hunk = {"start": start, "len": ln_, "ctx": m.group(5).strip(), "header": ln,
                    "old_start": int(m.group(1)), "new_start": int(m.group(3)),
                    "old_len": int(m.group(2) or 1), "new_len": new_len,
                    "body": [], "changed": 0}
            files[curf]["hunks"].append(hunk)
            continue
        if hunk is None or curf not in files:
            continue
        hunk["body"].append(ln)
        if ln.startswith(("+", "-")):
            hunk["changed"] += 1
            files[curf]["lines"].append((ln[0], ln[1:]))
    return files
