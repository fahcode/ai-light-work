"""Maintain the worktree-local active development round."""
import json
import os
import tempfile
from lw_git import current_branch, git
from lw_record import path_match

def state_path(root):
    # A worktree has one active round. Branch history lives in the separate ledger.
    path = git("rev-parse", "--git-path", "light-work/round.json", cwd=root).strip()
    return os.path.join(root, path)


def state_load(root):
    try:
        with open(state_path(root), encoding="utf-8") as file:
            state = json.load(file)
    except (FileNotFoundError, ValueError):
        return {}
    return state if state.get("branch") == current_branch() else {}


def state_save(root, state):
    path = state_path(root)
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(state, file, ensure_ascii=False)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def state_clear(root):
    try:
        os.unlink(state_path(root))
    except FileNotFoundError:
        pass


def constraint_updates(state, constraints, files):
    """Group each applicable rule by ID and report new text or newly covered paths."""
    shown = state.setdefault("shown_constraints", {})
    for constraint in constraints:
        key, body = constraint["id"], constraint["text"]
        paths = ["*"] if constraint["global"] else [
            path for path in files if path_match(path, constraint["files"])
        ]
        if not paths:
            continue
        previous = shown.get(key, {})
        same_text = previous.get("text") == body
        known_paths = set(previous.get("paths", [])) if same_text else set()
        new_paths = [path for path in paths if path not in known_paths]
        if new_paths:
            shown[key] = {"text": body, "paths": sorted(known_paths.union(paths))}
            yield constraint, not same_text, new_paths


def constraint_text(constraint, paths, full):
    label = constraint["id"] + ("[global]" if constraint["global"] else "")
    body = constraint["text"] if full else "(already shown this round)"
    suffix = "" if constraint["global"] else "  ⟵ " + ", ".join(paths)
    return "- %s %s%s" % (label, body, suffix)
