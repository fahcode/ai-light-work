#!/usr/bin/env bash
# End-to-end smoke tests for hooks and commands in a temporary Git repository.
# Run with bash tests/smoke.sh. Requires Python 3 and Git.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SCRIPT="$ROOT/plugins/light-work/scripts/lw.py"
TMP="$(mktemp -d "${TMPDIR:-/tmp}/lw-smoke.XXXXXX")"
cleanup() { case "$TMP" in */lw-smoke.*) rm -rf "$TMP" ;; esac; }
trap cleanup EXIT

export HOME="$TMP/home"; mkdir -p "$HOME"
REPO="$TMP/repo"; mkdir -p "$REPO"
L="python3 $SCRIPT"
pass=0
ok()   { pass=$((pass + 1)); echo "  ✓ $1"; }
fail() { echo "  ✗ $1"; echo "$2" | sed 's/^/      /'; exit 1; }
expect() { # expect <name> <output> <expected text>
  if grep -qF -- "$3" <<<"$2"; then ok "$1"; else fail "$1 (missing: $3)" "$2"; fi
}
hook() { # hook <event> <json>
  printf '%s' "$2" | python3 "$SCRIPT" hook "$1"
}

echo "Manual diagnostic skill"
python3 - "$ROOT/plugins/light-work" "$TMP" <<'PYMANUAL'
import json
import os
import pathlib
import re
import subprocess
import sys

plugin = pathlib.Path(sys.argv[1])
manifest = json.loads((plugin / ".codebuddy-plugin/plugin.json").read_text())
matcher, = manifest["hooks"]["PreToolUse"]
assert re.fullmatch(matcher["matcher"], "Skill")
assert re.fullmatch(matcher["matcher"], "skill")
assert not re.fullmatch(matcher["matcher"], "Write")
command, = matcher["hooks"]

def call(tool_input):
    return subprocess.run(command["command"], shell=True, check=True, text=True,
                          input=json.dumps({"tool_name": "Skill", "tool_input": tool_input}),
                          capture_output=True, cwd=sys.argv[2],
                          env=dict(os.environ, CLAUDE_PLUGIN_ROOT=str(plugin))).stdout

for tool_input in ({"skill": "light-work:lw-systemic-fix"},
                   {"skill": "lw-systemic-fix"},
                   {"command": " /light-work:lw-systemic-fix\treproduce the failure"}):
    assert json.loads(call(tool_input))["hookSpecificOutput"]["permissionDecision"] == "deny"
for skill in ("light-work:lw-develop", "lw-check", "another-plugin:lw-systemic-fix"):
    assert call({"skill": skill}) == ""
PYMANUAL
ok "WorkBuddy denies model access to the manual skill and leaves other skills alone"

cd "$REPO"
git init -q -b main && git config user.email t@t && git config user.name t
mkdir -p src/search
cat > src/search/voice.ts <<'EOF'
export function handleResult(res) {
  if (res === null) return { ok: false, reason: "null" };
  return { ok: true, data: res };
}
export function legacyFallback(x) { return x }
EOF
mkdir -p src/ui
cat > src/ui/page.ts <<'EOF'
import { handleResult } from "../search/voice";
export function onVoice(res) { return handleResult(res); }
EOF
git add -A && git commit -qm init

echo "Hooks: Git worktree detection"
out=$(hook session-start "{\"cwd\":\"$TMP\"}")
[ -z "$out" ] && [ ! -e "$HOME/.light-work/lw.py" ] && ok "Skip initialization outside Git" || fail "Initialized outside Git" "$out"
out=$(hook session-start "{\"cwd\":\"$REPO\"}")
expect "Inject the development workflow on the base branch" "$out" "development docs"
expect "Route automatic development through one skill" "$out" "Use lw-develop"
[ ! -e .light-work ] && [ ! -e .git/hooks/post-commit ] &&
  [ -z "$(git for-each-ref refs/light-work)" ] && ok "Session start leaves the repository unchanged" || fail "Initialized during session start" "$out"
[ -f "$HOME/.light-work/lw.py" ] && ok "Install the CLI at the stable path" || fail "Missing stable CLI" ""
python3 -I "$HOME/.light-work/lw.py" --help >/dev/null && find "$HOME/.light-work/releases" -name lw_report.py | grep -q . && ok "Installed entry loads separate modules" || fail "Installed modules unavailable" ""
python3 - "$SCRIPT" "$TMP" <<'PYINSTALL'
import os, pathlib, sys
from concurrent.futures import ThreadPoolExecutor
from unittest import mock
script, tmp = sys.argv[1:]
sys.path.insert(0, str(pathlib.Path(script).parent))
import lw_install, lw_commands
test_home = pathlib.Path(tmp) / '安装 home'
test_home.mkdir()
with mock.patch.dict(os.environ, {'HOME': str(test_home)}):
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda _: lw_install.install_release(), range(8)))
    target = test_home / '.light-work' / 'lw.py'
    assert target.exists()
    compile(target.read_bytes(), str(target), 'exec')
    releases = test_home / '.light-work' / 'releases'
    release = next(p for p in releases.iterdir() if p.is_dir())
    assert all((release / name).is_file() for name in lw_install.MODULES)
    assert 'from lw_commands import main' in target.read_text(encoding='utf-8')
    target.write_text('previous version', encoding='utf-8')
    with mock.patch.object(lw_install.os, 'replace', side_effect=OSError('interrupted')):
        try:
            lw_install.install_release()
            raise AssertionError('installation unexpectedly succeeded')
        except OSError:
            pass
    assert target.read_text(encoding='utf-8') == 'previous version'
    assert not list(target.parent.glob('.launcher-*.tmp'))
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda _: lw_install.install_release(), range(8)))
    compile(target.read_bytes(), str(target), 'exec')
    assert 'previous version' not in target.read_text(encoding='utf-8')
    assert not list(target.parent.glob('.launcher-*.tmp'))
failed_home = pathlib.Path(tmp) / 'fresh failure'
failed_home.mkdir()
with mock.patch.dict(os.environ, {'HOME': str(failed_home)}), mock.patch.object(lw_install.os, 'replace', side_effect=OSError('interrupted')):
    try:
        lw_install.install_release()
        raise AssertionError('fresh installation unexpectedly succeeded')
    except OSError:
        pass
    assert not (failed_home / '.light-work' / 'lw.py').exists()
    assert not list((failed_home / '.light-work' / 'releases').glob('.install-*'))
with mock.patch.object(lw_commands.os, 'name', 'nt'), mock.patch.object(lw_commands.os, 'startfile', create=True) as startfile:
    lw_commands.open_report('a report.html')
    startfile.assert_called_once_with(os.path.abspath('a report.html'))
PYINSTALL
ok "Atomic installation survives failure and concurrency; Windows opener dispatches paths"
python3 - "$SCRIPT" <<'PYLAZY'
import pathlib, sys
sys.path.insert(0, str(pathlib.Path(sys.argv[1]).parent))
import lw_commands
assert 'lw_report' not in sys.modules
assert lw_commands.report_language_tag('zh-Hans') == 'zh-Hans'
assert 'lw_report' in sys.modules
PYLAZY
ok "Non-report commands do not load the report renderer"
printf '## 测试\n\n```flow\nA -> B | yes\n```\n' | $L view --title '中文 path' >/dev/null 2>&1 && fail "Rendered before the record was initialized" "" || ok "View still requires a change record"
out=$(cd src/search && $L init); expect "Allow initialization from a project subdirectory" "$out" ".light-work/main.md"
[ ! -e .git/hooks/post-commit ] && git check-ignore .light-work/main.md >/dev/null &&
  ok "Initialize local exclude without installing a commit hook" || fail "Initialization used the wrong Git directory" "$out"
(
  cd "$TMP"
  git init -q -b main existing-hook
  cd existing-hook
  git config user.email t@t
  git config user.name t
  post_commit=.git/hooks/post-commit
  legacy_backfill='python3 "$HOME/.light-work/lw.py" backfill 2>/dev/null || true  # ai-light-work'
  printf '%s\n' '#!/bin/sh' "$legacy_backfill" > "$post_commit"
  chmod +x "$post_commit"
  hook session-start "{\"cwd\":\"$PWD\"}" >/dev/null
  [ ! -e "$post_commit" ] && [ ! -e .light-work ]
  ok "Session start removes a standalone legacy hook without creating a record"
  cat > "$TMP/project-post-commit" <<'EOF'
#!/usr/bin/env node
require('fs').appendFileSync('project-hook-ran', 'ran\n')
EOF
  cp "$TMP/project-post-commit" "$post_commit"
  chmod 750 "$post_commit"
  $L init >/dev/null
  cmp "$TMP/project-post-commit" "$post_commit"
  ok "Initialization leaves an existing project hook intact"

  printf '%s\n' "$legacy_backfill" >> "$post_commit"
  $L init >/dev/null
  $L init >/dev/null
  cmp "$TMP/project-post-commit" "$post_commit"
  python3 -c 'import os, stat, sys; assert stat.S_IMODE(os.stat(sys.argv[1]).st_mode) == 0o750' "$post_commit"
  if command -v node >/dev/null; then
    git commit -qm "run the repaired project hook" --allow-empty
    [ "$(cat project-hook-ran)" = ran ]
  fi
  ok "Remove the old appended command and preserve the project hook"

  mkdir custom-hooks
  cp "$TMP/project-post-commit" custom-hooks/post-commit
  git config core.hooksPath custom-hooks
  $L init >/dev/null
  cmp "$TMP/project-post-commit" custom-hooks/post-commit
  cmp "$TMP/project-post-commit" "$post_commit"
  ok "Leave custom hook paths alone"
)
pass=$((pass + 4))
git checkout -q --detach
out=$($L init)
expect "Use the current commit to identify detached HEAD" "$out" ".light-work/detached-$(git rev-parse --short HEAD).md"
git checkout -qb feature/voice

echo "Hooks: idle prompts and writing in a Git repository"
out=$(hook prompt "{\"cwd\":\"$REPO\",\"prompt\":\"帮我修改这篇讲稿\"}")
[ -z "$out" ] && ok "Writing prompts stay quiet" || fail "A writing prompt triggered the workflow" "$out"
TALK="{\"cwd\":\"$REPO\",\"tool_name\":\"Write\",\"tool_input\":{\"file_path\":\"$REPO/talk.md\"}}"
out=$(hook pre-edit "$TALK")
[ -z "$out" ] && ok "An unrelated in-repo edit gets no instructions" || fail "An unrelated edit triggered the workflow" "$out"
printf '# 讲稿\n' > talk.md
out=$(hook stop "{\"cwd\":\"$REPO\"}")
[ -z "$out" ] && [ ! -e .light-work/feature-voice.md ] && ok "Writing creates no record or closeout reminder" || fail "Writing entered the development workflow" "$out"
rm talk.md

EDIT="{\"cwd\":\"$REPO\",\"tool_name\":\"Edit\",\"tool_input\":{\"file_path\":\"$REPO/src/search/voice.ts\"}}"
ln -s "$REPO" "$TMP/link"   # Cover worktrees opened through symlinks.
$L init >/dev/null
[ -f .light-work/feature-voice.md ] && ok "Initialize the record when development starts" || fail "Missing development record" ""
git rev-parse -q --verify refs/light-work/start/feature-voice >/dev/null && ok "Save the starting snapshot" || fail "Missing starting snapshot" ""
echo "Skill: record the intent"
cat >> .light-work/feature-voice.md <<'EOF'
### C-001 · 2026-11-19 · change · settled · null 返回失败
- 意图: 用户："识别失败要返回失败" → res 为 null 时返回失败；老客户端的 legacyFallback 要保留
- 约束:
  - C-001.1 legacyFallback 保留，不能删除
  - C-001.2 res 为 null 时返回 ok:false reason=null
  - C-001.3 [全局] 保留旧客户端支持的响应格式。
- 假设: 无
- 文件: src/search/voice.ts
- 提交: abc1234
- 验证: ✓ 手测 null → ok:false
- Level: L0

### C-002 · 2026-11-20 · bug · open · 空字符串不当成功
- 意图: 用户："没说话也显示成功" → 空字符串结果也返回失败
- 约束:
  - C-002.1 res 为空字符串时返回 ok:false reason=empty
- 假设: 无
- 根因: 待查
- 文件: src/search/voice.ts
- 验证: ✗ 未验证
- 过程: R1 用户提出
- 级别: 待定
EOF
out=$($L lint); expect "Lint accepts the record" "$out" "Change record valid"
out=$(hook pre-edit "$EDIT")
[ -z "$out" ] && ok "An open ledger entry alone leaves hooks idle" || fail "Open history caused activation" "$out"
out=$($L snapshot --entry C-001 2>&1) && fail "Activated a settled entry" "$out"
expect "Only an open entry can activate a round" "$out" "No open change record found"
first_round_base=$(cd src/search && $L snapshot --entry C-002)
out=$(hook stop "{\"cwd\":\"$REPO\"}")
[ -z "$out" ] && ok "A recorded round with no edits stays quiet" || fail "A clean round triggered closeout" "$out"
out=$(hook pre-edit "{\"cwd\":\"$TMP/link\",\"tool_name\":\"Edit\",\"tool_input\":{\"file_path\":\"$TMP/link/src/search/voice.ts\"}}")
expect "Inject constraints for a symlink path from an earlier entry" "$out" "C-001.1"
expect "Legacy global constraints are labeled" "$out" "C-001.3[global]"
expect "Inject file constraints before editing" "$out" "C-002.1"
out=$(hook pre-edit "$EDIT"); [ -z "$out" ] && ok "Deduplicate an unchanged constraint" || fail "Duplicate reminder" "$out"
sed -i.bak 's/C-001.1 legacyFallback 保留，不能删除/C-001.1 legacyFallback 继续供旧客户端使用/' .light-work/feature-voice.md
rm .light-work/feature-voice.md.bak
out=$(hook pre-edit "$EDIT"); expect "Show changed text for an existing constraint ID" "$out" "C-001.1 legacyFallback 继续供旧客户端使用"
out=$(hook pre-edit "$EDIT"); [ -z "$out" ] && ok "Deduplicate the new constraint text on the next edit" || fail "Duplicate reminder after updating the constraint" "$out"

echo "Skill: edit and finish"
python3 - <<'EOF'
p = "src/search/voice.ts"; s = open(p).read()
s = s.replace('  return { ok: true, data: res };',
              '  // 空字符串说明没识别到语音，不能当成功\n  if (res === "") return { ok: false, reason: "empty" };\n  return { ok: true, data: res };')
open(p, "w").write(s)
EOF
out=$(hook stop "{\"cwd\":\"$REPO\",\"stop_hook_active\":true}"); [ -z "$out" ] && ok "Skip a Stop continuation" || fail "Unexpected reminder on Stop continuation" "$out"
$L ask >/dev/null
out=$(hook stop "{\"cwd\":\"$REPO\"}"); [ -z "$out" ] && ok "Skip a reminder while waiting for a decision" || fail "Unexpected reminder while waiting" "$out"
hook prompt "{\"cwd\":\"$REPO\",\"prompt\":\"帮我润色文章\"}" >/dev/null
out=$(hook pre-edit "$TALK")
[ -z "$out" ] && ok "A new task stays outside unfinished development" || fail "An old round leaked into writing" "$out"
out=$(hook stop "{\"cwd\":\"$REPO\"}")
[ -z "$out" ] && ok "A new prompt ends the previous activation" || fail "A previous round remained active" "$out"
resumed_base=$($L snapshot --entry C-002 --base "$first_round_base")
[ "$resumed_base" = "$first_round_base" ] && ok "Resume the same round from its original snapshot" || fail "Resume lost the starting tree" "$resumed_base"
out=$(hook stop "{\"cwd\":\"$REPO\"}")
expect "Resume the reminder after reactivating the same round" "$out" "Finish its Review and checkpoint using lw-develop"
python3 -c 'import json, sys; assert set(json.loads(sys.argv[1])) == {"systemMessage"}' "$out" &&
  ok "Stop emits only the non-blocking message" || fail "Stop emitted extra control fields" "$out"
out=$(hook stop "{\"cwd\":\"$REPO\"}"); [ -z "$out" ] && ok "Remind once for the same worktree state" || fail "Duplicate closeout reminder" "$out"

echo "Skill: review"
out=$($L score --base "$first_round_base"); expect "Score reports the level" "$out" "Level: L"
expect "Report an unchanged direct caller" "$out" "handleResult → src/ui/page.ts"
expect "Score lists constraints to verify" "$out" "C-001.2"
python3 - <<'EOF'
p = ".light-work/feature-voice.md"; s = open(p).read()
s = s.replace("- 根因: 待查", "- 根因: 只判了 null，空字符串落到成功分支 voice.ts:2")
s = s.replace("- 级别: 待定", "- Level: L0").replace(
    "- 验证: ✗ 未验证",
    "- 验证: ✓ node 手测 '' → ok:false ｜ ✗ fixture-check → 断言失败 ｜ ✗ 未做真机媒体、支付与上报联调")
open(p, "w").write(s)
EOF
out=$($L lint); expect "Lint accepts the reviewed entry" "$out" "Change record valid"
out=$($L checkpoint --entry C-002 --base "$first_round_base"); expect "Checkpoint belongs to the reviewed entry" "$out" "entry C-002"
out=$($L context)
expect "Context retains executed failures" "$out" "fixture-check → 断言失败"
grep -qF "未做真机" <<<"$out" && fail "Context included unrun checks" "$out" || ok "Context omits unrun checks"
out=$($L check C-002)
expect "Check retains executed failures" "$out" "fixture-check → 断言失败"
grep -qF "未做真机" <<<"$out" && fail "Check reported an unrun check as a failure" "$out" || ok "Check omits unrun checks"
out=$(hook stop "{\"cwd\":\"$REPO\"}"); [ -z "$out" ] && ok "Skip reminders after closeout" || fail "Unexpected reminder after closeout" "$out"

echo "Edit a previous entry's changes"
cat >> .light-work/feature-voice.md <<'EOF'

### C-003 · 2026-11-20 · change · open · 失败统一 reason=fail
- 意图: 用户："后端要求 reason 统一成 fail" → 失败时 reason 一律为 fail
- 约束:
  - C-003.1 任何失败返回 ok:false reason=fail
- 假设: 无
- 文件: src/search/voice.ts
- 验证: ✗ 未验证
- 过程: R1 用户提出
- Level: L1
EOF
printf 'export const existingWork = 1;\n' > src/unrelated.ts
round_base=$($L snapshot --entry C-003)
cat > src/search/voice.ts <<'EOF'
export function handleResult(res) {
  if (res === null || res === "") return { ok: false, reason: "fail" };
  return { ok: true, data: res };
}
EOF
out=$($L review --base "$round_base" --current-entry C-003)
expect "A removed export is an interface change" "$out" "Removed src/search/voice.ts"
for command in review check; do
  out=$($L "$command" --base "$round_base" --current-entry C-003 --json)
  python3 -c 'import json, sys; d = json.loads(sys.argv[1]); assert d["range"] == "C-003 (current round)" and d["eff_files"] == ["src/search/voice.ts"] and [e["id"] for e in d["entries"]] == ["C-003"]' "$out" &&
    ok "$command internal scope is limited to the current round" || fail "$command mixed unrelated changes into the current round" "$out"
done
$L view --base "$round_base" --current-entry C-003 --title "本轮审阅" </dev/null >/dev/null
page=$(cat .light-work/feature-voice.html)
expect "Current report names the entry and scope" "$page" "C-003 (current round)"
expect "Current report contains Git diff evidence" "$page" 'reason: &quot;fail&quot;'
grep -qF 'src/unrelated.ts' <<<"$page" && fail "Current report included unrelated prior work" "" || ok "Current report contains only current-round evidence"
$L checkpoint --entry C-003 --base "$round_base" >/dev/null
git rev-list --objects refs/light-work/cp/feature-voice > "$TMP/checkpoint-objects"
grep -q "^$round_base " "$TMP/checkpoint-objects" && ok "Checkpoint retains the starting tree" || fail "Checkpoint did not retain the starting tree" ""

echo "Command: deterministic regression evidence"
out=$($L conflicts)
expect "Detect a reverted or rewritten change" "$out" "C-003 removed or rewrote"
expect "Detect a hotspot" "$out" "handleResult ← C-002 → C-003"
out=$($L check); expect "Check defaults to the latest entry" "$out" "C-003 (1 completed round)"
expect "Check shows only the selected entry status" "$out" "Open entries: C-003"
out=$($L check all); expect "All scope includes only assigned checkpoints" "$out" "All recorded changes (2 entries, 2 rounds)"
expect "All scope names entries without checkpoints" "$out" "Missing checkpoints: C-001"
for command in review check; do
  out=$($L "$command"); expect "$command defaults to the latest entry" "$out" "C-003 (1 completed round)"
  out=$($L "$command" C-002); expect "$command accepts an explicit entry" "$out" "C-002 (1 completed round)"
  all=$($L "$command" all --json)
  [ "$all" = "$($L "$command" a --json)" ] && ok "$command a matches all" || fail "$command all alias differs" "$all"
  grep -qF "src/unrelated.ts" <<<"$all" && fail "$command all included unregistered files" "$all" || ok "$command all omits unregistered files"
  branch=$($L "$command" branch --json)
  [ "$branch" = "$($L "$command" b --json)" ] && ok "$command b matches branch" || fail "$command branch alias differs" "$branch"
  expect "$command branch includes unregistered files" "$branch" "src/unrelated.ts"
  from_subdir=$(cd src/search && $L "$command" branch --json)
  [ "$branch" = "$from_subdir" ] && ok "$command branch covers the repository from a subdirectory" || fail "$command narrowed the scope from a subdirectory" "$from_subdir"
  for invalid_scope in brach 全部 全分支; do
    out=$($L "$command" "$invalid_scope" 2>&1) && fail "$command accepted invalid scope $invalid_scope" "$out"
    expect "$command rejects invalid scope $invalid_scope" "$out" "Scope must be C-xxx, all, or branch"
  done
done
out=$($L conflicts --recorded-only); expect "All scope can check reversions across completed entries" "$out" "C-003 removed or rewrote"
historical=$($L check C-003 --json)
printf 'legacyFallback(1);\nhandleResult("later");\n' > src/later.ts
[ "$historical" = "$($L check C-003 --json)" ] && ok "Historical check omits new worktree references" || fail "Worktree changes altered historical references" "$historical"
out=$($L check --base "$round_base" --current-entry C-003)
expect "Current round detects a new reference in the worktree" "$out" "Removed legacyFallback still has 1 reference: src/later.ts"
expect "Check reports the reference snapshot" "$out" "Reference snapshot"
rm src/later.ts
rm src/unrelated.ts

echo "Third-round guidance and verification lint"
python3 - <<'EOF'
p = ".light-work/feature-voice.md"; s = open(p).read()
s = s.replace("- 过程: R1 用户提出\n- Level: L1", "- 过程: R1 用户提出；R2 还是不对；R3 再改\n- Level: L1")
s = s.replace("- 验证: ✗ 未验证\n- 过程: R1 用户提出；R2", "- 验证: ✓ 应该没问题\n- 过程: R1 用户提出；R2")
open(p, "w").write(s)
EOF
out=$(hook prompt "{\"cwd\":\"$REPO\",\"prompt\":\"还是不对\"}")
[ -z "$out" ] && ok "Old third rounds do not inject prompt guidance" || fail "Recorded history influenced an idle prompt" "$out"
out=$($L lint || true); expect "Reject a claim without verification evidence" "$out" "is not evidence"

echo "Commits, historical links and reports"
sed -i.bak 's/- 验证: ✓ 应该没问题/- 验证: ✗ 未验证/' .light-work/feature-voice.md && rm -f .light-work/feature-voice.md.bak
cp .light-work/feature-voice.md "$TMP/before-commit.md"
git add -A && git commit -qm wip
cmp "$TMP/before-commit.md" .light-work/feature-voice.md &&
  ok "A matching commit leaves the reviewed record unchanged" || fail "Commit rewrote the record" ""
# Keep exercising evidence from older ledgers that already recorded a commit.
python3 - "$(git rev-parse --short HEAD)" <<'PYLEGACY'
from pathlib import Path
import sys

record = Path('.light-work/feature-voice.md')
before, entry = record.read_text().split('### C-003 ·', 1)
entry = entry.replace(' · open · ', ' · settled · ', 1)
entry = entry.replace('- 文件: src/search/voice.ts\n', '- 文件: src/search/voice.ts\n- 提交: ' + sys.argv[1] + '\n', 1)
record.write_text(before + '### C-003 ·' + entry)
PYLEGACY
out=$($L lint); expect "Lint accepts an existing settled entry" "$out" "Change record valid"
out=$($L why src/search/voice.ts:2); expect "Why links a line, commit and entry" "$out" "C-003"
expect "Why includes recorded intent" "$out" "Intent:"
out=$($L why src/ui/page.ts:2); expect "Why recognizes code already on the base branch" "$out" "already on the base branch"
out=$(printf '# 改动报告\n> 两次改动\n' | $L view --title "改动报告"); expect "Render the report from stdin" "$out" ".light-work/feature-voice.html"
grep -q "改动报告" .light-work/feature-voice.html && ok "Rendered page contains the report" || fail "Missing report content" ""
printf '## 中文报告\n\n```flow\n入口 -> 结果 | 成功\n```\n' > "$TMP/report.md"
$L view --scope C-002 --lang zh-Hans --title '中文报告' < "$TMP/report.md" >/dev/null
cp .light-work/feature-voice.html "$TMP/source-report.html"
python3 -I "$HOME/.light-work/lw.py" view --scope C-002 --lang zh-Hans --title '中文报告' < "$TMP/report.md" >/dev/null
cmp -s "$TMP/source-report.html" .light-work/feature-voice.html && ok "Installed and source reports match with Unicode and scoped diff" || fail "Installed report differs from source" ""
sed -i.bak '1s/Change record/变更台账/' .light-work/feature-voice.md && rm -f .light-work/feature-voice.md.bak
cat <<'LW_REPORT' | $L view --scope C-002 --title '审阅 <范围>' >/dev/null
## Key changes

- Inspect empty input at `src/search/voice.ts:3`
- <script>alert('raw')</script>

| Scenario | Before | After | Evidence |
|---|---|---|---|
| Empty input | Enter success branch | Return failure | `src/search/voice.ts:3` |

```flow
Read input
Check result
```

```flow
Check input -> Return empty result | Empty
Check input -> Load details | Valid
```

```sequence
Client -> Search service | Run query
Search service -> Client | Return result `src/search/voice.ts:3`
```

```architecture
Client -> Search service | Query
Search service -> Cache | Read
Search service -> API | Fetch
```

```file-notes
- `src/search/voice.ts` Keep <empty> inputs out of the success path.
- `missing.ts` This note is outside the selected range.
```
LW_REPORT
page=$(cat .light-work/feature-voice.html)
overview=${page#*id=\"record-summary\">}
overview=${overview%%</details>*}
expect "Report metadata includes executed results" "$overview" "fixture-check → 断言失败"
grep -qF "未做真机" <<<"$overview" && fail "Report metadata included unrun checks" "$overview" || ok "Report metadata omits unrun checks"
expect "Preserve the legacy heading in the raw record" "$page" "# 变更台账 · feature/voice"
grep -q '^# 变更台账' .light-work/feature-voice.md && ok "Keep the legacy file unchanged" || fail "The report modified the legacy record" ""
expect "Render before and after columns" "$page" "<th>Before</th><th>After</th>"
expect "An entry report displays its scope" "$page" 'C-002 (1 completed round)'
expect "Section navigation points to the title" "$page" '<a class="nav-section" href="#section-1">Key changes</a>'
expect "Review sections have distinct anchors" "$page" '<h2 id="section-1">Key changes</h2>'
expect "File evidence has an offline filter" "$page" 'id="file-filter" type="search"'
expect "A file note is escaped and visible in the collapsed summary" "$page" '<span class="file-note">Keep &lt;empty&gt; inputs out of the success path.</span></summary>'
python3 - .light-work/feature-voice.html <<'PYREPORT'
from pathlib import Path
import sys

page = Path(sys.argv[1]).read_text()
nav = page.split('</nav>', 1)[0].split('<nav ', 1)[1]
assert nav.index('href="#section-1"') < nav.index('href="#evidence"')
assert 'href="#ledger-raw"' not in nav and 'href="#record-summary"' not in nav
assert '<details class="file" id="file-1"><summary>' in page
assert 'This note is outside the selected range.' not in page
assert page.count('Keep &lt;empty&gt; inputs out of the success path.') == 1
PYREPORT
ok "Navigation prioritizes review and evidence, and notes stay in scope"
expect "Evidence links back to the review" "$page" '<a id="back-to-review" href="#report">Back to review</a>'
expect "A source reference points to a Git diff row" "$page" 'href="#file-1-hunk-1-line-3"><code translate="no">src/search/voice.ts:3</code>'
expect "The linked diff row exists" "$page" 'id="file-1-hunk-1-line-3"'
expect "Render steps offline" "$page" '<ol class="flow">'
expect "Render a branching flowchart offline" "$page" '<figure class="diagram flowchart">'
expect "Render connected nodes as an offline graph" "$page" '<div class="graph-scroll">'
expect "Keep full relationships accessible" "$page" '<summary>Relationships in text</summary>'
python3 - "$SCRIPT" <<'PYTEST'
import importlib.util
import sys
from pathlib import Path
sys.path.insert(0, str(Path(sys.argv[1]).parent))
import lw_report as lw
join = [('Start', 'Left', 'yes'), ('Start', 'Right', 'no'), ('Left', 'Done', ''), ('Right', 'Done', '')]
graph = lw.graph_diagram(join)
assert graph.count('class="graph-node"') == 4
assert graph.count('class="graph-edge"') == 4
assert not lw.graph_diagram([('A', 'B', ''), ('B', 'A', '')])
assert not lw.graph_diagram([('A', 'B', ''), ('B', 'C', ''), ('A', 'C', '')])
assert not lw.graph_diagram([('A', 'B', 'yes'), ('A', 'B', 'no')])
assert not lw.graph_diagram([(str(i), str(i + 1), '') for i in range(19)])
cycle = lw.render_diagram('flow', 'A -> B | next\nB -> A | retry', lambda s: s, str, '')
assert 'graph-scroll' not in cycle and 'retry' in cycle and 'A' in cycle
missing = lw.report_inline('`a.py:99`', {'a.py': ('file-1', {})})
assert 'href="#file-1"' in missing and 'Line not shown' in missing
exact = lw.report_inline('`a.py:2`', {'a.py': ('file-1', {2: [(True, 1, 'line-2')]})})
assert 'href="#line-2"' in exact and 'Line not shown' not in exact
PYTEST
ok "Connected graph, cycle fallback and reference precision"
expect "Render a sequence diagram offline" "$page" '<figure class="diagram sequence">'
expect "Render a dependency diagram offline" "$page" '<figure class="diagram architecture">'
expect "Collapse the original record by default" "$page" '<details class="panel" id="ledger-raw">'
expect "Escape HTML in report content" "$page" '&lt;script&gt;alert'
grep -q '<script src=' <<<"$page" && fail "The report used a remote script" "" || ok "The report has no remote scripts"
cat <<'LW_REPORT_ZH' | $L view --scope C-002 --lang zh-Hans --title '空输入审阅' >/dev/null
## 结论

空输入返回失败，见 `src/search/voice.ts:3`。

```flow
读取输入 -> 返回失败 | 为空
```
LW_REPORT_ZH
page=$(cat .light-work/feature-voice.html)
expect "The report declares its chosen language" "$page" '<html lang="zh-Hans">'
expect "Simplified Chinese labels and scope are localized" "$page" "C-002 的 1 轮已收尾改动"
expect "Accessibility labels are localized" "$page" 'aria-label="报告导航"'
expect "File filtering uses the same language" "$page" 'placeholder="筛选文件"'
expect "The diagram caption is localized" "$page" '<figcaption>流程图</figcaption>'
expect "Author text retains the same Git diff anchor" "$page" 'href="#file-1-hunk-1-line-3"><code translate="no">src/search/voice.ts:3</code>'
expect "Diff content stays in its original language" "$page" 'reason: &quot;empty&quot;'
python3 - <<'PY'
from html import unescape
from pathlib import Path
page = Path('.light-work/feature-voice.html').read_text()
record = page.split('id="ledger-raw">', 1)[1].split('<pre translate="no">', 1)[1].split('</pre>', 1)[0]
assert unescape(record) == Path('.light-work/feature-voice.md').read_text()
PY
ok "The original record is rendered verbatim"
$L view --scope all --lang zh-CN </dev/null >/dev/null
page=$(cat .light-work/feature-voice.html)
expect "The Simplified Chinese regional tag selects Chinese labels" "$page" 'placeholder="筛选文件"'
expect "The Simplified Chinese region uses the localized default title" "$page" '<title>改动审阅</title>'
for lang in zh-Hant zh-TW; do
  $L view --scope all --lang "$lang" </dev/null >/dev/null
  page=$(cat .light-work/feature-voice.html)
  expect "$lang retains the report language tag" "$page" "<html lang=\"$lang\">"
  expect "$lang uses the English default title" "$page" '<title lang="en">Change review</title>'
done
printf '## Résumé\n\nRésultat conservé.\n' | $L view --scope C-002 --lang fr-CA --title 'Vérification' >/dev/null
page=$(cat .light-work/feature-voice.html)
expect "Unsupported catalog keeps the authored language tag" "$page" '<html lang="fr-CA">'
expect "Unsupported catalog preserves authored content" "$page" 'Résultat conservé.'
expect "English fallback labels have their own language" "$page" 'aria-label="Report navigation" lang="en"'
previous_page=$(git hash-object .light-work/feature-voice.html)
out=$($L view --scope C-002 --lang 'zh_CN' </dev/null 2>&1) && fail "Malformed tag was accepted" "$out"
expect "Malformed language tags are rejected" "$out" 'Use a language tag'
[ "$previous_page" = "$(git hash-object .light-work/feature-voice.html)" ] && ok "Invalid language leaves the last report intact" || fail "Invalid language overwrote the report" ""
mkdir -p "src/显示"
printf 'let value = 1;\n' > "src/显示/中文 文件.ts"
printf 'const quotedFile = 1;\n' > 'src/显示/带"引号.ts'
mkdir -p dist
python3 - <<'PY'
from pathlib import Path
Path("dist/bundle.js").write_text("generatedOnly = true;\n" * 10000)
Path("src/long.ts").write_text("".join(f"const evidence{i:03d} = {i};\n" for i in range(1, 101)))
PY
printf '%s\n' '核对 `src/long.ts:90` 和 `src/显示/带"引号.ts:1`。' | $L view --scope branch >/dev/null
page=$(cat .light-work/feature-voice.html)
expect "Branch navigation displays Unicode paths" "$page" 'src/显示/中文 文件.ts'
expect "A Unicode path with spaces has diff evidence" "$page" '+let value = 1;'
expect "A quoted path has diff evidence" "$page" '+const quotedFile = 1;'
expect "Retain a cited anchor late in a long patch" "$page" '-line-90"><code translate="no">src/long.ts:90</code>'
expect "Mark omitted lines in long excerpts" "$page" 'Omitted'
expect "Show totals for generated files" "$page" '+10000 / −0'
grep -qF 'generatedOnly' <<<"$page" && fail "The report included a generated file's body" "" || ok "Generated files retain only statistics"
$L view --scope all </dev/null >/dev/null
page=$(cat .light-work/feature-voice.html)
expect "The all report retains recorded rounds" "$page" 'All recorded changes (2 entries, 2 rounds)'
grep -qF 'src/显示/中文 文件.ts' <<<"$page" && fail "The all report included unregistered files" "" || ok "The all report omits unregistered files"
rm "src/显示/中文 文件.ts" 'src/显示/带"引号.ts' "src/long.ts" "dist/bundle.js"
[ "$(find .light-work -type d | wc -l | tr -d ' ')" = "1" ] && ok "Keep .light-work flat" || fail "Unexpected .light-work subdirectory" "$(find .light-work)"
git status --porcelain | grep -q ".light-work" && fail "Change records appeared in git status" "$(git status --porcelain)" || ok "Local Git excludes .light-work"

echo "Branch switching follows the current record"
$L snapshot --entry C-002 >/dev/null
git checkout -qb feature/other
out=$(hook session-start "{\"cwd\":\"$REPO\"}")
[ ! -e .light-work/feature-other.md ] && ok "Opening another branch leaves it uninitialized" || fail "Initialized an idle branch" "$out"
out=$(hook pre-edit "$EDIT")
[ -z "$out" ] && ok "Do not carry constraints into another branch" || fail "Old branch constraints leaked" "$out"
git checkout -qb feature/third
out=$(hook prompt "{\"cwd\":\"$REPO\",\"prompt\":\"改一下\"}")
[ -z "$out" ] && [ ! -e .light-work/feature-third.md ] && ok "Prompt leaves a switched branch uninitialized" || fail "Prompt initialized another branch" "$out"
git checkout -q feature/voice
out=$($L context); expect "Restore the original record after switching back" "$out" "C-003"
out=$(hook pre-edit "$EDIT")
[ -z "$out" ] && ok "Switching back retains history without restoring activation" || fail "A previous activation leaked across a prompt" "$out"

echo "Codex patch constraints and shell edit closeout"
git checkout -qb feature/codex
$L init >/dev/null
cat >> .light-work/feature-codex.md <<'EOF'
### C-001 · 2026-11-20 · change · open · Handle missing input
- Intent: Handle an undefined result before calling handleResult.
- Constraints:
  - C-001.1 [global] Undefined input returns ok:false reason=none.
  - C-001.2 Defined values still reach handleResult.
- Assumptions: None
- Files: src/ui/page.ts, src/search/voice.ts
- Commit: (pending)
- Verification: ✓ fixture passed | ✗ Not run: error path | ✗ fixture → failed
- Rounds: R1 Requested
- Level: Pending
EOF
codex_edit() { # codex_edit <event> supplies a two-file patch with relative paths.
  python3 -c 'import json,sys; print(json.dumps({"cwd": sys.argv[1], "hook_event_name": "PreToolUse", "tool_name": "apply_patch",
    "tool_input": {"input": "*** Begin Patch\n*** Update File: src/search/voice.ts\n@@\n-x\n+y\n*** Update File: src/ui/page.ts\n@@\n-a\n+b\n*** End Patch\n"}}))' "$REPO" \
    | python3 "$SCRIPT" hook "$1"
}
out=$($L context --brief)
expect "Brief handoff finds the open entry" "$out" "C-001 Handle missing input"
grep -qF "Defined values still reach handleResult" <<<"$out" &&
  fail "Brief handoff dumped historical constraint text" "$out"
codex_base=$($L snapshot --entry C-001)
out=$(codex_edit pre-edit); expect "Inject constraints for apply_patch" "$out" "C-001.1"
expect "English global constraints are labeled" "$out" "C-001.1[global]"
expect "Group both paths under one local constraint" "$out" "Defined values still reach handleResult.  ⟵ src/search/voice.ts, src/ui/page.ts"
[ "$(grep -cF 'Defined values still reach handleResult' <<<"$out")" -eq 1 ] &&
  ok "A shared constraint appears once per patch" || fail "A patch repeated a shared constraint" "$out"
hook session-start "{\"cwd\":\"$REPO\",\"source\":\"compact\"}" >/dev/null
out=$($L context --brief)
expect "The active starting tree is recoverable after compaction" "$out" "Active round: C-001 · Starting tree: $codex_base"
out=$($L context --brief --files src/search/voice.ts)
expect "Compaction makes the constraint text available again" "$out" "C-001.2 Defined values still reach handleResult."
out=$(codex_edit pre-edit)
expect "Newly touched files are linked to the known rule before edits" "$out" "C-001.2 (already shown this round)  ⟵ src/ui/page.ts"
grep -qF 'Defined values still reach handleResult' <<<"$out" &&
  fail "A file expansion repeated text already supplied by context" "$out"
out=$(codex_edit pre-edit)
[ -z "$out" ] && ok "The expanded scope is remembered" || fail "Repeated an unchanged edit context" "$out"
out=$($L context)
expect "English verification retains executed failures" "$out" "fixture → failed"
grep -qF 'Not run: error path' <<<"$out" && fail "Unrun checks leaked into context" "$out" || ok "English verification omits unrun checks"
echo 'export function onVoice2(res) { return res ?? { ok: false, reason: "none" }; }' >> src/ui/page.ts
sed -i.bak '/^  - C-001.2 Defined values still reach handleResult\.$/a\
  - C-001.3 The missing result is observable in onVoice2.
' .light-work/feature-codex.md
rm .light-work/feature-codex.md.bak
out=$($L review --brief --base "$codex_base" --current-entry C-001)
expect "Brief Review keeps the actual current-round scope" "$out" "C-001 (current round)"
expect "Brief Review retains the reused constraint and its modified path" "$out" "C-001.2 (already shown this round)  ⟵ src/ui/page.ts"
expect "Brief Review expands a previously unseen constraint" "$out" "C-001.3 The missing result is observable in onVoice2."
grep -qF 'Selected Git diff excerpts' <<<"$out" && fail "Brief Review included default diff excerpts" "$out"
out=$($L review --brief --hunks 1 --base "$codex_base" --current-entry C-001)
expect "Brief Review can expand the diff on demand" "$out" "Selected Git diff excerpts"
out=$($L review --base "$codex_base" --current-entry C-001)
expect "Full Review still includes full constraint text" "$out" "C-001.2 Defined values still reach handleResult."
expect "Full Review still includes default Git excerpts" "$out" "Selected Git diff excerpts"
hook session-start "{\"cwd\":\"$REPO\",\"source\":\"resume\"}" >/dev/null
out=$($L review --brief --base "$codex_base" --current-entry C-001)
expect "A resumed Review redelivers text from the previous context" "$out" "C-001.2 Defined values still reach handleResult."
cp .light-work/feature-codex.md "$TMP/codex-record.md"
python3 - <<'PYCONSTRAINTS'
from pathlib import Path
record = Path(".light-work/feature-codex.md")
text = record.read_text()
rules = "".join("  - C-001.%d Keep fixture behavior %d.\n" % (i, i) for i in range(4, 16))
record.write_text(text.replace("- Assumptions: None", rules + "- Assumptions: None"))
PYCONSTRAINTS
out=$(codex_edit pre-edit)
expect "Show applicable rules beyond the former per-file limit" "$out" "C-001.15 Keep fixture behavior 15."
cp "$TMP/codex-record.md" .light-work/feature-codex.md
out=$(hook stop "{\"cwd\":\"$REPO\",\"last_assistant_message\":\"改好了，结果如下。\"}")
expect "Remind about unclosed changes made via the shell" "$out" '"systemMessage"'
echo '// 再改一点' >> src/ui/page.ts
out=$(hook stop "{\"cwd\":\"$REPO\"}")
expect "Remind again after another edit" "$out" '"systemMessage"'
out=$($L review 2>&1) && fail "Review used a different diff without a checkpoint" "$out"
expect "Explain why an entry diff is unavailable" "$out" "C-001 has no checkpoint"
out=$($L why src/ui/page.ts:3); expect "Why recognizes an uncommitted line" "$out" "Uncommitted change"
expect "Why finds the open entry" "$out" "C-001 · change · open"

echo "Edge cases: deleted files, lockfiles and hook failures"
git add -A && git commit -qm codex
git checkout -qb feature/edge
$L init >/dev/null
echo "lockfileVersion: 9" > pnpm-lock.yaml
out=$($L score); expect "A lockfile-only change is L0" "$out" "Level: L0"
grep -qF "Changed configuration" <<<"$out" && fail "A lockfile was treated as configuration" "$out" || ok "Do not classify a lockfile as configuration"
rm -f pnpm-lock.yaml
git rm -q src/search/voice.ts
out=$($L score); expect "Detect exports removed with an entire file" "$out" "Removed src/search/voice.ts"
expect "Find references to symbols in a removed file" "$out" "Removed handleResult still has"
expect "Use the old line number for a removed file" "$out" "src/search/voice.ts:1-"
git checkout -q HEAD -- src/search/voice.ts
python3 - "$SCRIPT" <<'EOF'
import sys, importlib.util
from pathlib import Path
sys.path.insert(0, str(Path(sys.argv[1]).parent))
import lw_hooks as lw
lw.note_error("Hook stop", RuntimeError("boom"))
EOF
out=$(hook prompt "{\"cwd\":\"$REPO\",\"prompt\":\"看看这个函数\"}"); expect "Report a previous hook failure at the next prompt" "$out" "A previous hook failed ("
expect "Include the source of the hook failure" "$out" "Hook stop: boom"
out=$(hook prompt "{\"cwd\":\"$REPO\",\"prompt\":\"看看这个函数\"}"); grep -qF "A previous hook failed" <<<"$out" && fail "The hook failure notice repeated" "$out" || ok "Report a hook failure once"

echo "Snapshot preserves staged and unstaged changes"
git checkout -qb feature/partial
$L init >/dev/null
shared='src/shared settings.ts'
printf 'export const label = "old";\nexport const timeout = 5;\n' > "$shared"
git add -- "$shared" && git commit -qm 'add shared settings'
for entry in C-001 C-002; do
  cat >> .light-work/feature-partial.md <<EOF

### $entry · 2026-11-20 · change · open · Update shared settings
- Intent: Adjust shared settings.
- Files: $shared
- Verification: —
- Level: L0
EOF
done
first_base=$($L snapshot)
git config core.trustctime false
python3 - "$shared" <<'PY'
import os
import sys
from pathlib import Path

path = Path(sys.argv[1])
stamp = path.stat().st_mtime_ns
path.write_text(path.read_text().replace('"old"', '"new"'))
# Simulate a same-size edit whose mtime matches the index timestamp.
os.utime(path, ns=(stamp, stamp))
os.utime('.git/index', ns=(stamp, stamp))
PY
out=$($L checkpoint --entry C-001 --base "$first_base")
expect "Snapshot picks up same-size edits at the index timestamp" "$out" "entry C-001"
out=$(git show ":$shared")
expect "Snapshot leaves the real index intact" "$out" 'label = "old"'
git config --unset core.trustctime
second_base=$($L snapshot)
git add -- "$shared"
printf 'export const label = "new";\nexport const timeout = 8;\n' > "$shared"
$L checkpoint --entry C-002 --base "$second_base" >/dev/null
cp .light-work/feature-partial.md "$TMP/before-partial-commits.md"
git commit -qm 'stage only label'
git add -- "$shared"
git commit -qm 'stage timeout'
cmp "$TMP/before-partial-commits.md" .light-work/feature-partial.md &&
  ok "Partial and later commits leave both records unchanged" || fail "A partial commit rewrote a record" ""

echo; echo "All $pass tests passed"
