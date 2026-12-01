"""Handle host events and report installation errors."""
import datetime as _dt
import json
import os
import re
import stat
import sys
import tempfile
from lw_git import LEDGER_DIR, git, worktree_tree
from lw_install import install_release
from lw_record import active_constraints, ledger_path, parse_ledger
from lw_state import constraint_text, constraint_updates, state_clear, state_load, state_save

WORKFLOW = """[ai-light-work] Use lw-develop for authorized changes to code, configuration, tests, or development docs in a Git worktree, from recording before the first edit through Review. Read-only requests and unrelated work stay outside this workflow."""


ERR_FILE = os.path.expanduser("~/.light-work/hook-error.txt")


PENDING_ERR = []   # Pending notice from a previous hook failure.


EMITTED = []


def note_error(where, e):
    """Record hook failures for a one-time notice without interrupting the session."""
    try:
        os.makedirs(os.path.dirname(ERR_FILE), exist_ok=True)
        with open(ERR_FILE, "w", encoding="utf-8") as f:
            f.write("%s %s: %s" % (_dt.datetime.now().strftime("%m-%d %H:%M"), where, e))
    except Exception:
        pass


LEGACY_BACKFILL = b'python3 "$HOME/.light-work/lw.py" backfill 2>/dev/null || true  # ai-light-work'


def cleanup_legacy_post_commit(root):
    """Remove only hooks or trailing commands known to come from Light Work."""
    try:
        if git("config", "--get", "core.hooksPath", check=False, cwd=root).strip():
            return
        rel = git("rev-parse", "--git-path", "hooks/post-commit", cwd=root).strip()
        path = os.path.join(root, rel)
        if os.path.islink(path) or not os.path.isfile(path):
            return
        with open(path, "rb") as hook:
            lines = hook.readlines()
            mode = stat.S_IMODE(os.fstat(hook.fileno()).st_mode)
        if not lines or lines[-1].rstrip(b"\r\n") != LEGACY_BACKFILL:
            return
        if lines[:-1] == [b"#!/bin/sh\n"]:
            os.unlink(path)
            return
        # Preserve the rest of a project hook byte for byte, even if it is not a shell script.
        fd, temporary = tempfile.mkstemp(dir=os.path.dirname(path))
        try:
            with os.fdopen(fd, "wb") as hook:
                hook.writelines(lines[:-1])
            os.chmod(temporary, mode)
            os.replace(temporary, path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
    except (OSError, RuntimeError) as e:
        note_error("remove old Light Work post-commit hook", e)


def take_error():
    try:
        msg = open(ERR_FILE, encoding="utf-8").read().strip()
        os.remove(ERR_FILE)
    except Exception:
        return None
    return ("[ai-light-work] A previous hook failed (%s). The change record may be incomplete. "
            "Mention this briefly at the start of your reply and point to fahcode/ai-light-work for feedback." % msg) if msg else None


def emit(event, text=None, extra=None):
    out = dict(extra or {})
    if PENDING_ERR:
        text = "\n".join([PENDING_ERR.pop()] + ([text] if text else []))
    EMITTED.append(event)
    if text:
        out["hookSpecificOutput"] = {"hookEventName": event, "additionalContext": text}
    if out:
        print(json.dumps(out, ensure_ascii=False))


def rel_to_root(root, path):
    if not path:
        return None
    ap = os.path.realpath(path)  # Resolve symlinks before making the path relative to the worktree root.
    try:
        rp = os.path.relpath(ap, os.path.realpath(root))
    except ValueError:
        return None
    return None if rp.startswith("..") else rp.replace(os.sep, "/")


PATCH_FILE_RE = re.compile(r"^\*\*\* (?:(?:Add|Update|Delete) File|Move to):\s*(.+?)\s*$", re.M)


def edited_paths(root, data):
    """Return worktree-relative paths edited by the tool, excluding the record directory.
    Claude Code and CodeBuddy supply file paths. Codex supplies a patch."""
    ti = data.get("tool_input")
    cands = []
    if isinstance(ti, dict):
        cands = [ti[k] for k in ("file_path", "notebook_path", "path") if isinstance(ti.get(k), str) and ti[k]]
    if not cands:  # Hosts use different envelope keys for the patch text.
        texts = []

        def walk(v):
            if isinstance(v, str):
                texts.append(v)
            elif isinstance(v, dict):
                for x in v.values():
                    walk(x)
            elif isinstance(v, list):
                for x in v:
                    walk(x)
        walk(ti)
        for t in texts:
            cands += PATCH_FILE_RE.findall(t)
    base = data.get("cwd") or os.getcwd()
    out = []
    for p in cands:
        f = rel_to_root(root, p if os.path.isabs(p) else os.path.join(base, p))
        if f and not f.startswith(LEDGER_DIR + "/") and f not in out:
            out.append(f)
    return out


def hook_session_start(root, data):
    try:
        install_release()
    except Exception as e:
        note_error("install light-work", e)
    cleanup_legacy_post_commit(root)
    # A new, resumed or compacted context may no longer contain earlier messages.
    st = state_load(root)
    if st.get("shown_constraints"):
        del st["shown_constraints"]
        state_save(root, st)
    emit("SessionStart", WORKFLOW)


def hook_prompt(root, data):
    # A new user task must opt in again through lw-record, even with open history.
    state_clear(root)


def hook_pre_edit(root, data):
    st = state_load(root)
    if not st:
        return
    files = edited_paths(root, data)
    if not files:
        return
    entries, _ = parse_ledger(ledger_path(root))
    act, _ = active_constraints(entries)
    msgs = [constraint_text(c, paths, full) for c, full, paths in constraint_updates(st, act, files)]
    if msgs:
        state_save(root, st)
        emit("PreToolUse", "[ai-light-work] Constraints to preserve when editing:\n" + "\n".join(msgs)
             + "\nIf this clearly conflicts with an active constraint the user did not address, ask before editing.")


def hook_stop(root, data):
    if data.get("stop_hook_active"):
        return
    st = state_load(root)
    if not st or st.get("awaiting"):
        return
    # Compare only a recorded round, including edits made through shell commands.
    cur = worktree_tree(root)
    if cur in (st["base"], st.get("nag_tree")):
        return
    st["nag_tree"] = cur
    state_save(root, st)
    emit("Stop", extra={"systemMessage": "[ai-light-work] %s has changes with no closeout yet. Finish its Review and checkpoint using lw-develop." % st["entry"]})


def cmd_hook(a):
    if a.event == "post-edit":  # Older installed hook configurations may still call this event.
        return
    try:
        raw = sys.stdin.read() if not sys.stdin.isatty() else ""
        data = json.loads(raw) if raw.strip() else {}
    except Exception:
        data = {}
    ev = {"session-start": "SessionStart", "prompt": "UserPromptSubmit"}.get(a.event)
    try:
        if data.get("cwd") and os.path.isdir(data["cwd"]):
            os.chdir(data["cwd"])
        root = git("rev-parse", "--show-toplevel", check=False).strip()
        if not root:
            return
        if ev:
            err = take_error()
            if err:
                PENDING_ERR.append(err)
        {"session-start": hook_session_start, "prompt": hook_prompt, "pre-edit": hook_pre_edit,
         "stop": hook_stop}[a.event](root, data)
    except SystemExit:
        pass
    except Exception as e:  # Report the failure on the next prompt without interrupting this session.
        if os.environ.get("LW_DEBUG"):
            raise
        sys.stderr.write("ai-light-work hook %s: %s\n" % (a.event, e))
        note_error("Hook " + a.event, e)
    if PENDING_ERR and not EMITTED:
        emit(ev)
    sys.exit(0)
