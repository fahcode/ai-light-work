"""Read change records and match their constraints."""
import fnmatch
import os
import re
from lw_git import LEDGER_DIR, current_branch, slug

HEADER_RE = re.compile(
    r"^###\s+([BC]-\d{3,})\s*·\s*(\d{4}-\d{2}-\d{2})\s*·\s*([a-z]+)\s*·\s*(open|settled|dropped)\s*(?:·\s*(.*))?$")


FIELD_RE = re.compile(r"^-\s*([^:：]+)[:：]\s*(.*)$")


CONS_RE = re.compile(r"^\s{2,}-\s*([BC]-\d{3,}\.\d+)\s*(\[(?:global|全局)\])?\s*(.*)$")


FIELD_ALIASES = {
    "意图": "Intent", "约束": "Constraints", "假设": "Assumptions",
    "文件": "Files", "定稿": "Files", "提交": "Commit", "级别": "Level",
    "关联": "Related", "验证": "Verification", "过程": "Rounds", "根因": "Root cause",
}


ID_RE = re.compile(r"[BC]-\d{3,}(?:\.\d+)?")


TYPES = {"baseline", "bug", "change", "refactor", "chore"}


def ledger_path(root, branch=None):
    return os.path.join(root, LEDGER_DIR, slug(branch or current_branch()) + ".md")


def page_path(root, branch=None):
    return os.path.join(root, LEDGER_DIR, slug(branch or current_branch()) + ".html")


def split_files(val):
    out = []
    for part in re.split(r"[,，;；]\s*", val or ""):
        part = part.strip().strip("`")
        if not part or part.startswith("(") or part.startswith("（"):
            continue
        part = part.split("|")[0].strip()
        part = re.split(r"[#:]", part)[0].strip()
        if part and ("/" in part or "." in part):
            out.append(part)
    return out


def verification_results(parts):
    """Keep unrun checks in the original record and show executed checks in summaries."""
    results = []
    for part in parts:
        if part.startswith("✓"):
            results.append(part)
        elif part.startswith("✗"):
            if re.search(r"未(?:做|跑|测|验|执行|运行|联调|核对)|没(?:做|跑|测|验|执行|运行)|待(?:验|联调)|\b(?:not (?:run|tested|verified|executed)|unverified|pending verification)\b", part, re.I):
                continue
            if re.search(r"→|失败|报错|未通过|\b(?:failed|failure|error)\b", part, re.I):
                results.append(part)
    return results


def parse_ledger(path):
    entries, errors = [], []
    if not os.path.exists(path):
        return entries, errors
    lines = open(path, encoding="utf-8").read().splitlines()
    cur, cur_field = None, None
    for i, line in enumerate(lines, 1):
        if line.startswith("### "):
            m = HEADER_RE.match(line.strip())
            if not m:
                errors.append("Invalid heading on line %d: %s" % (i, line.strip()))
                cur = None
                continue
            cur = {"id": m.group(1), "date": m.group(2), "type": m.group(3), "status": m.group(4),
                   "title": (m.group(5) or "").strip(), "fields": {}, "constraints": [], "line": i}
            if cur["type"] not in TYPES:
                errors.append("%s has invalid type %s. Expected one of %s." % (cur["id"], cur["type"], "/".join(sorted(TYPES))))
            entries.append(cur)
            cur_field = None
            continue
        if cur is None:
            continue
        cm = CONS_RE.match(line)
        if cm and cur_field == "Constraints":
            cur["constraints"].append({"id": cm.group(1), "global": bool(cm.group(2)),
                                       "text": cm.group(3).strip(), "entry": cur["id"]})
            continue
        fm = FIELD_RE.match(line)
        if fm:
            label = fm.group(1).strip()
            cur_field = FIELD_ALIASES.get(label, label)
            cur["fields"][cur_field] = fm.group(2).strip()
    for e in entries:
        f = e["fields"]
        e["files"] = split_files(f.get("Files", ""))  # Legacy field labels were normalized on read.
        e["shas"] = [s for s in re.findall(r"\b[0-9a-f]{7,40}\b", f.get("Commit", ""))]
        lv = re.search(r"L([0-3])", f.get("Level", ""))
        e["level"] = int(lv.group(1)) if lv else None
        rel = f.get("Related", "")
        sup = []
        for part in re.split(r"[;；]", rel):
            if "supersede" in part or "取代" in part:
                sup += ID_RE.findall(part)
        e["supersedes"] = sup
        e["related"] = [x for x in ID_RE.findall(rel) if x not in sup]
        ver = [s.strip() for s in re.split(r"[｜|]", f.get("Verification", ""))]
        # Preserve the legacy JSON field. Reports and summaries show only executed checks.
        e["unverified"] = [s.strip(" ✗") for s in ver if s.startswith("✗")]
        e["verification_results"] = verification_results(ver)
        e["failed_checks"] = [s[1:].strip() for s in e["verification_results"] if s.startswith("✗")]
        e["assumptions"] = f.get("Assumptions", "")
        e["rounds"] = len(set(re.findall(r"\bR(\d+)", f.get("Rounds", "")))) or (1 if f.get("Rounds") else 0)
        e["verified"] = [s[1:].strip() for s in e["verification_results"] if s.startswith("✓")]
        for c in e["constraints"]:
            c["files"] = e["files"]
            c["status"] = e["status"]
    return entries, errors


def active_constraints(entries):
    dead = set()
    by_id = {e["id"]: e for e in entries}
    for e in entries:
        for s in e["supersedes"]:
            if "." in s:
                dead.add(s)
            elif s in by_id:
                dead.update(c["id"] for c in by_id[s]["constraints"])
    out = []
    for e in entries:
        if e["status"] == "dropped":
            continue
        for c in e["constraints"]:
            if c["id"] not in dead:
                out.append(c)
    return out, dead


def path_match(path, files):
    """Whether a path matches the entry's files or directories."""
    for f in files:
        f = f.rstrip("/")
        if path == f or path.startswith(f + "/") or fnmatch.fnmatch(path, f):
            return True
        if "/" not in f and os.path.basename(path) == f:
            return True
    return False


def index_line(e):
    sha = e["shas"][-1][:7] if e["shas"] else "uncommitted"
    if e.get("rounds", 0) > 1:
        sha += " · %d rounds" % e["rounds"]
    lvl = "L%d" % e["level"] if e["level"] is not None else "--"
    return "%s | %s | %s | %s | %s | %s" % (e["id"], e["type"], lvl, e["status"], e["title"] or e["fields"].get("Intent", "")[:30], sha)
