"""Maintain the worktree-local active development round."""
import json
import os
import tempfile
from lw_git import current_branch, git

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
