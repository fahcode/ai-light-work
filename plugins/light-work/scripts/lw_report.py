"""Offline review rendering; this module has no Git or filesystem side effects."""
import argparse
from html import escape
import re
import unicodedata

REPORT_FENCE = re.compile(r"^```([^\n]*)\n(.*?)^```[ \t]*$", re.M | re.S)

# Only renderer-owned labels are translated. The caller supplies the authored report.
REPORT_ZH = {
    "%s (current round)": "%s 的本轮改动",
    "%s (%d completed round)": "%s 的 %d 轮已收尾改动",
    "%s (%d completed rounds)": "%s 的 %d 轮已收尾改动",
    "All recorded changes (%d entries, %d rounds)": "全部已记录改动（%d 条，%d 轮）",
    "Missing checkpoints: %s": "缺少收尾点：%s",
    "%s..worktree": "%s..工作区",
    "Full branch (%s merge base %s..worktree)": "全分支（%s 合并基点 %s..工作区）",
    "Cannot find %s. Using HEAD..worktree.": "找不到 %s，使用 HEAD..工作区。",
    "Change review": "改动审阅",
    "Report navigation": "报告导航",
    "Original change record": "原始改动记录",
    "Recorded intent and verification": "记录中的意图与验证",
    "Intent": "意图",
    "Verification": "验证",
    "Review summary": "审阅结论",
    "Code evidence": "代码证据",
    "Back to review": "返回审阅",
    "No file changes in this scope.": "所选范围没有文件改动。",
    "Browse files": "按文件浏览",
    "Filter files": "筛选文件",
    "No matching files": "没有匹配的文件",
    "%d file": "%d 个文件",
    "%d files": "%d 个文件",
    "Binary file": "二进制文件",
    "Patch omitted. File totals are available above.": "已省略补丁，上方可查看文件统计。",
    "Omitted %d lines": "省略 %d 行",
    "Omitted %d trailing lines": "省略末尾 %d 行",
    "Line truncated": "此行已截断",
    "Old and new line numbers and patch": "新旧行号和补丁",
    "No text patch.": "无文本补丁。",
    "%d more hunks. Use Git for the full diff.": "另有 %d 个改动片段，可用 Git 查看完整 diff。",
    "Points to": "指向",
    "Flowchart": "流程图",
    "Sequence diagram": "时序图",
    "Dependency diagram": "依赖图",
    "Mermaid source": "Mermaid 源码",
    "Relationships in text": "文字关系",
    "Message sequence": "消息顺序",
    "Line not shown in this diff excerpt; link opens the file.": "该行未包含在当前差异片段中，链接将定位到文件。",
    "Show all evidence": "展开全部证据",
    "Hide all evidence": "收起全部证据",
}


def language_tag(value):
    if not re.fullmatch(r"(?:[A-Za-z]{2,8}(?:-[A-Za-z0-9]{1,8})*|[ix](?:-[A-Za-z0-9]{1,8})+)", value, re.I):
        raise argparse.ArgumentTypeError("Use a language tag such as en, zh-Hans or fr-CA.")
    return value


def report_locale(lang):
    parts = lang.lower().split("-")
    if parts[0] == "zh":
        if len(parts) == 1 or parts[1] not in ("hant", "tw", "hk", "mo"):
            return "zh-Hans", lambda message: REPORT_ZH.get(message, message)
    return "en", str


VIEW_HTML = """<!doctype html>
<html lang="{lang}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title{title_attr}>{title}</title>
<style>
:root {{
  color-scheme: light dark;
  --background: #f3f3ef; --panel: #fff; --surface: #f7f8f5; --text: #172321;
  --muted: #505e58; --border: #d8dfd9; --link: #136354; --accent: #e5f3ed;
  --add: #e7f6ec; --del: #fbeae8;
  --flow-ink: #145e50; --flow-wash: #eef7f3; --flow-rule: #adcfc3;
  --sequence-ink: #4e4786; --sequence-wash: #f4f1fb; --sequence-rule: #cdc4e6;
  --architecture-ink: #2b537a; --architecture-wash: #eff5fb; --architecture-rule: #b7cde1;
}}
@media (prefers-color-scheme: dark) {{
  :root {{
    --background: #131209; --panel: #181818; --surface: #1f1f1f; --text: #f0f3ee;
    --muted: #b3bcb5; --border: #414943; --link: #a1dfc9; --accent: #203b31;
    --add: #20362a; --del: #432a29;
    --flow-ink: #a1dfc9; --flow-wash: #1d3028; --flow-rule: #466b5d;
    --sequence-ink: #ddd4fc; --sequence-wash: #2f2a3d; --sequence-rule: #655981;
    --architecture-ink: #bfddfa; --architecture-wash: #233244; --architecture-rule: #4b6380;
  }}
}}
* {{ box-sizing: border-box }}
[hidden] {{ display: none !important }}
body {{ margin: 0; background: var(--background); color: var(--text); font: 1rem/1.5 Geist, system-ui, sans-serif }}
.layout {{ max-width: 86rem; margin-inline: auto; padding: 2.5rem 2rem; display: grid;
  grid-template-columns: 14rem minmax(0, 1fr); gap: 2rem }}
main {{ min-width: 0 }}
nav {{ position: sticky; top: 2rem; max-height: calc(100vh - 4rem); overflow: auto;
  align-self: start; padding: 1rem; background: var(--panel); border: 1px solid var(--border);
  border-radius: 1rem; font-size: .875rem; line-height: 1.25rem }}
nav a {{ display: block; padding: .5rem; color: var(--text); overflow-wrap: anywhere;
  border-radius: .5rem; text-decoration: none }}
nav a[aria-current], nav a:hover {{ background: var(--accent); color: var(--link) }}
nav .nav-section {{ font-weight: 600 }}
nav .nav-file strong, nav .nav-file small {{ display: block }}
nav .nav-file small {{ font-size: .75rem; line-height: 1rem }}
.file-nav {{ border-top: 1px solid var(--border); margin-top: .75rem; padding-top: .75rem }}
.file-nav summary {{ padding: .5rem }}
.file-nav input {{ color: var(--text); background: var(--surface); width: 100%; padding: .5rem;
  margin: .25rem 0; border: 1px solid var(--border); border-radius: .5rem; font: inherit }}
.file-nav p {{ padding: 0 .5rem; margin: .5rem 0 }}
a {{ color: var(--link); text-underline-offset: .2em }}
a:focus-visible, summary:focus-visible, input:focus-visible, button:focus-visible {{ outline: 2px solid var(--link); outline-offset: 2px }}
.overview, .panel {{ background: var(--panel); border: 1px solid var(--border);
  border-radius: 1rem; padding: clamp(1rem, 3vw, 2rem); margin-bottom: 1rem }}
.overview {{ background: var(--accent) }}
h1, h2, h3 {{ text-wrap: balance }}
h1 {{ font-size: clamp(1.5rem, 4vw, 2.25rem); line-height: 1.15; margin: .25rem 0 .75rem }}
h2 {{ font-size: 1.25rem; line-height: 1.75rem; margin: 0 0 .75rem }}
h3 {{ font-size: 1.125rem; line-height: 1.75rem; margin: 0 }}
p, li {{ text-wrap: pretty }}
p, li, th, td, dd, .meta, h1, h2, h3 {{ overflow-wrap: anywhere }}
.meta, small {{ color: var(--muted) }}
.meta {{ font-size: .875rem; line-height: 1.25rem }}
.facts {{ display: flex; gap: .5rem 1rem; flex-wrap: wrap; margin: 0; padding: 0;
  color: var(--muted); font-size: .875rem; line-height: 1.25rem; font-variant-numeric: tabular-nums }}
.facts li {{ list-style: none }}
.record-summary dl {{ margin: 1rem 0 0; display: grid;
  grid-template-columns: max-content minmax(0, 1fr); gap: .25rem 1rem }}
dt {{ font-weight: 600 }} dd {{ margin: 0 }}
.report > * {{ margin-block: 0 .75rem }}
.report > h2:not(:first-child) {{ margin-block-start: 1.5rem; padding-block-start: 1rem; border-top: 1px solid var(--border) }}
.report > :first-child + p {{ font-size: 1.125rem; line-height: 1.75rem }}
.report > :last-child {{ margin-bottom: 0 }}
blockquote {{ padding: .75rem; background: var(--accent); border-radius: .5rem }}
code, pre, .numbers {{ font-family: ui-monospace, SFMono-Regular, Consolas, monospace }}
pre {{ margin: 0; overflow: auto; white-space: pre; tab-size: 4 }}
.report pre, #ledger-raw pre {{ background: var(--surface); padding: .75rem }}
.table {{ overflow: auto; border: 1px solid var(--border); border-radius: .5rem }}
table {{ width: 100%; border-collapse: collapse }}
th, td {{ text-align: left; vertical-align: top; padding: .5rem .75rem; border-bottom: 1px solid var(--border) }}
th {{ background: var(--surface) }}
tr:last-child td {{ border-bottom: 0 }}
summary {{ cursor: pointer; font-weight: 600; overflow-wrap: anywhere }}
.evidence-heading {{ display: flex; align-items: center; justify-content: space-between; gap: .75rem; flex-wrap: wrap }}
.evidence-actions {{ display: flex; gap: .75rem; align-items: center; flex-wrap: wrap }}
button {{ color: var(--link); background: var(--surface); border: 1px solid var(--border); border-radius: .5rem; padding: .5rem .75rem; font: inherit; cursor: pointer }}
button:hover {{ background: var(--accent) }}
.reference-note {{ font-size: .75rem; color: var(--muted); margin-inline-start: .25rem }}
.file {{ margin: .75rem 0; border: 1px solid var(--border); border-radius: .5rem }}
.file summary {{ padding: .75rem }}
.file[open] summary {{ background: var(--surface); border-bottom: 1px solid var(--border) }}
.file > p {{ padding-inline: .75rem }}
.file .meta {{ font-weight: 400; margin-inline-start: .75rem }}
.file-note {{ display: block; margin-block-start: .25rem; font-weight: 400 }}
.hunk {{ padding-block: .5rem }}
.hunk + .hunk {{ border-top: 1px solid var(--border) }}
.hunk header {{ font: .875rem/1.25rem ui-monospace, monospace; padding: .5rem .75rem;
  background: var(--surface); overflow-wrap: anywhere }}
.hunk pre {{ font-size: .875rem; line-height: 1.25rem }}
.line {{ display: block; min-width: max-content; padding-inline-end: 1rem }}
.line.add {{ background: var(--add) }} .line.del {{ background: var(--del) }}
.omitted {{ padding: .5rem .75rem; color: var(--muted); background: var(--surface) }}
.numbers {{ display: inline-block; min-width: 12ch; padding-inline: .5rem; color: var(--muted); user-select: none }}
:target {{ outline: 2px solid var(--link); outline-offset: 2px; scroll-margin-block: 1rem }}
.flow {{ display: flex; gap: .75rem; flex-wrap: wrap; padding: 0; list-style: none; counter-reset: step }}
.flow li {{ padding: .5rem .75rem; border-radius: .5rem; background: var(--accent); counter-increment: step }}
.flow li::before {{ content: counter(step) ". "; color: var(--link); font-weight: 600 }}
.diagram {{ --diagram-ink: var(--flow-ink); --diagram-wash: var(--flow-wash); --diagram-rule: var(--flow-rule);
  margin: 0 0 1rem; padding: 1rem; border: 1px solid var(--diagram-rule);
  border-radius: .75rem; background: var(--diagram-wash) }}
.diagram.sequence {{ --diagram-ink: var(--sequence-ink); --diagram-wash: var(--sequence-wash);
  --diagram-rule: var(--sequence-rule) }}
.diagram.architecture {{ --diagram-ink: var(--architecture-ink); --diagram-wash: var(--architecture-wash);
  --diagram-rule: var(--architecture-rule) }}
.graph-scroll {{ overflow: auto; padding-bottom: .5rem }}
.graph-scroll svg {{ display: block; width: 100%; height: auto; font: 14px/1.4 Geist, system-ui, sans-serif }}
.graph-scroll .graph-node {{ fill: var(--panel); stroke: var(--diagram-rule) }}
.graph-scroll .graph-text {{ fill: var(--text); font-weight: 600 }}
.graph-scroll .graph-edge {{ stroke: var(--diagram-ink); fill: none; stroke-width: 1.5 }}
.graph-scroll .graph-label-bg {{ fill: var(--diagram-wash) }}
.graph-scroll .graph-label {{ fill: var(--diagram-ink); font-size: 12px }}
.diagram details {{ margin-top: .75rem }}
.diagram figcaption {{ margin-bottom: .75rem; color: var(--diagram-ink); font-weight: 600 }}
.diagram ol, .diagram ul {{ display: grid; gap: .5rem; margin: 0; padding: 0; list-style: none }}
.diagram .edge {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: .5rem;
  align-items: center; overflow-wrap: anywhere }}
.diagram .node {{ background: var(--panel); border: 1px solid var(--diagram-rule);
  border-radius: .5rem; padding: .5rem .75rem; font-weight: 600 }}
.diagram .connector {{ color: var(--diagram-ink); text-align: center; font-size: .875rem; line-height: 1.25rem }}
.diagram .arrow {{ display: flex; align-items: center; gap: .25rem; font-size: 1.25rem; line-height: 1.25rem }}
.diagram .arrow::before {{ content: ""; flex: 1; border-top: 1px solid currentColor }}
.sequence ol {{ counter-reset: message }}
.sequence .edge {{ counter-increment: message }}
.sequence .connector::before {{ content: counter(message) ". "; font-weight: 600 }}
.flowchart .group {{ display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 2fr); gap: .5rem; align-items: center }}
.diagram .group .node {{ min-width: 0; overflow-wrap: anywhere }}
.diagram .group .edge {{ grid-template-columns: repeat(2, minmax(0, 1fr)) }}
.architecture .group {{ border: 1px solid var(--diagram-rule); background: var(--panel);
  border-radius: .5rem; padding: .75rem }}
.architecture h3 {{ margin-bottom: .5rem; color: var(--diagram-ink) }}
@media (max-width: 48rem) {{
  .layout {{ display: block; padding: .75rem }}
  nav {{ position: static; max-height: 14rem; margin-bottom: .75rem }}
  .nav-sections {{ display: flex; flex-wrap: wrap; gap: .25rem }}
  .flowchart .group {{ grid-template-columns: minmax(0, 1fr); gap: .25rem }}
  .flowchart .group + .group {{ margin-top: .5rem }}
  .table th, .table td {{ min-width: 7rem }}
}}
</style></head>
<body><div class="layout">
<nav aria-label="{navigation}"{ui_attr}>{nav}</nav>
<main>
<header class="overview"><div class="meta"{ui_attr}>{scope}</div><h1{title_attr}>{title}</h1>{facts}</header>
{report}
{evidence}
{overview}
<details class="panel" id="ledger-raw"><summary{ui_attr}>{record_label}</summary><pre translate="no">{ledger}</pre></details>
</main></div>
<script>
function reveal() {{
  const hash = location.hash || (document.getElementById('report') ? '#report' : '#evidence');
  const target = document.getElementById(hash.slice(1));
  const file = target?.closest('.file');
  const section = target?.id === 'report' ? target.querySelector('h2[id]') : target;
  const active = '#' + (file?.id || section?.id || target?.id);
  document.querySelectorAll('nav a').forEach(link => {{
    if (link.hash === active) link.setAttribute('aria-current', 'location');
    else link.removeAttribute('aria-current');
  }});
  if (!location.hash) return;
  if (!target) return;
  const details = target.closest('details');
  if (details) details.open = true;
  target.setAttribute('tabindex', '-1');
  target.focus({{preventScroll: true}});
  target.scrollIntoView();
}}
const filter = document.getElementById('file-filter');
if (filter) {{
  const links = Array.from(document.querySelectorAll('.nav-file'));
  const empty = document.getElementById('file-filter-empty');
  filter.hidden = false;
  if (matchMedia('(max-width: 48rem)').matches) filter.closest('details').open = false;
  function filterFiles() {{
    const query = filter.value.trim().toLowerCase();
    let matches = 0;
    links.forEach(link => {{
      link.hidden = !link.getAttribute('aria-label').toLowerCase().includes(query);
      if (!link.hidden) matches++;
    }});
    empty.hidden = matches !== 0;
  }}
  filter.addEventListener('input', filterFiles);
  filterFiles();
}}
const evidenceToggle = document.getElementById('evidence-toggle');
if (evidenceToggle) {{
  evidenceToggle.hidden = false;
  const files = Array.from(document.querySelectorAll('#evidence .file'));
  function updateToggle() {{
    const allOpen = files.every(file => file.open);
    evidenceToggle.textContent = allOpen ? evidenceToggle.dataset.hide : evidenceToggle.dataset.show;
    evidenceToggle.setAttribute('aria-expanded', String(allOpen));
  }}
  evidenceToggle.addEventListener('click', () => {{
    const open = !files.every(file => file.open);
    files.forEach(file => file.open = open);
    updateToggle();
  }});
  files.forEach(file => file.addEventListener('toggle', updateToggle));
  updateToggle();
}}
const observedHeadings = Array.from(document.querySelectorAll('.report h2[id], #evidence'));
if ('IntersectionObserver' in window) {{
  const observer = new IntersectionObserver(entries => {{
    const visible = entries.filter(entry => entry.isIntersecting).sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top)[0];
    if (!visible) return;
    document.querySelectorAll('nav a.nav-section').forEach(link => {{
      if (link.hash === '#' + visible.target.id) link.setAttribute('aria-current', 'location');
      else link.removeAttribute('aria-current');
    }});
  }}, {{rootMargin: '0px 0px -75% 0px'}});
  observedHeadings.forEach(heading => observer.observe(heading));
}}
window.addEventListener('hashchange', reveal);
document.addEventListener('click', event => {{
  const link = event.target.closest('a');
  if (link && link.closest('.report') && link.hash.startsWith('#file-')) {{
    const back = document.getElementById('back-to-review');
    if (back) {{
      document.querySelectorAll('.report a[data-return-point]').forEach(item => item.removeAttribute('id'));
      link.id = 'report-return-point';
      link.dataset.returnPoint = 'true';
      back.href = '#report-return-point';
    }}
  }}
  if (link && link.hash && link.hash === location.hash) reveal();
}});
reveal();
</script>
</body></html>
"""


def diff_rows(hunk):
    old, new = hunk["old_start"], hunk["new_start"]
    for text in hunk["body"]:
        kind = {"-": "del", "+": "add"}.get(text[:1], "")
        if text.startswith("\\"):
            yield "", None, None, text
            continue
        old_line = old if kind != "add" else None
        new_line = new if kind != "del" else None
        yield kind, old_line, new_line, text
        old += old_line is not None
        new += new_line is not None


def report_references(report):
    references = {}
    for path, line in re.findall(r"`([^`\n]+?):(\d+)(?:-\d+)?`", report):
        references.setdefault(path, set()).add(int(line))
    return references


def patch_excerpt(hunk, references, limit=40):
    rows = list(diff_rows(hunk))
    if len(rows) <= limit:
        return list(enumerate(rows, 1))
    matches = [i for i, (_, old, new, _) in enumerate(rows) if old in references or new in references]
    selected = set(matches[:limit])
    # Keep cited lines and nearby context first, then the beginning of the hunk.
    for indexes in ([i + distance for i in matches for distance in (-1, 1, -2, 2)], range(limit)):
        for i in indexes:
            if len(selected) == limit:
                break
            if 0 <= i < len(rows):
                selected.add(i)
    return [(i + 1, rows[i]) for i in sorted(selected)]


def render_evidence(files, skipped, references, notes, text):
    nav, panels, locations = [], [], {}
    for i, (path, diff) in enumerate(sorted(files.items()), 1):
        file_id = "file-%d" % i
        label = escape(path)
        folder, _, name = path.rpartition("/")
        directory = f"<small>{escape(folder)}</small>" if folder else ""
        nav.append(f'<a class="nav-file" href="#{file_id}" aria-label="{label}" translate="no">'
                   f'<strong>{escape(name)}</strong>{directory}</a>')
        locations[path] = (file_id, {})
        counts = text("Binary file") if diff["binary"] else "+%d / −%d" % (diff["add"], diff["del"])
        note = f'<span class="file-note">{escape(notes[path])}</span>' if path in notes else ""
        summary = (f'<summary><code translate="no">{label}</code>'
                   f'<span class="meta">{counts}</span>{note}</summary>')
        if path in skipped:
            panels.append(f'<details class="file" id="{file_id}">{summary}'
                          f'<p>{text("Patch omitted. File totals are available above.")}</p></details>')
            continue
        cited = references.get(path, set())
        indexed = list(enumerate(diff["hunks"], 1))
        def has_reference(item):
            hunk = item[1]
            return any(hunk[side + "_start"] <= line < hunk[side + "_start"] + hunk[side + "_len"]
                       for line in cited for side in ("new", "old"))
        selected = sorted(sorted(indexed, key=lambda item: not has_reference(item))[:6], key=lambda item: item[0])
        hunks = []
        for j, hunk in selected:
            hunk_id = "%s-hunk-%d" % (file_id, j)
            rows = []
            preceding = 0
            for n, (kind, old, new, line) in patch_excerpt(hunk, cited):
                if n > preceding + 1:
                    rows.append('<span class="line omitted">%s</span>' % (text("Omitted %d lines") % (n - preceding - 1)))
                preceding = n
                row_id = "%s-line-%d" % (hunk_id, n)
                if old is not None:
                    locations[path][1].setdefault(old, []).append((False, j, row_id))
                if new is not None:
                    locations[path][1].setdefault(new, []).append((True, j, row_id))
                numbers = "%s %s" % (str(old or "").rjust(5), str(new or "").rjust(5))
                tail = f'<span class="meta"> … ({text("Line truncated")})</span>' if len(line) > 600 else ""
                rows.append(f'<span class="line {kind}" id="{row_id}"><span class="numbers">{numbers}</span>{escape(line[:600])}{tail}</span>')
            if preceding < len(hunk["body"]):
                rows.append('<span class="line omitted">%s</span>' %
                            (text("Omitted %d trailing lines") % (len(hunk["body"]) - preceding)))
            body = "".join(rows)
            header = escape(hunk["revision"] + "  " + hunk["header"])
            patch_label = text("Old and new line numbers and patch")
            hunks.append(f'<section class="hunk" id="{hunk_id}"><header>{header}</header>'
                         f'<pre translate="no" aria-label="{patch_label}">{body}</pre></section>')
        body = "".join(hunks) or f'<p>{text("No text patch.")}</p>'
        if len(selected) < len(indexed):
            body += '<p class="meta">%s</p>' % (
                text("%d more hunks. Use Git for the full diff.") % (len(indexed) - len(selected)))
        panels.append(f'<details class="file" id="{file_id}">{summary}{body}</details>')
    return "".join(nav), "".join(panels), locations


def report_inline(text, locations, ui_text=str):
    parts = re.split(r'(`[^`\n]+`|\*\*[^*\n]+\*\*)', text)
    for i, part in enumerate(parts):
        if part.startswith("`") and part.endswith("`") and len(part) > 1:
            value = part[1:-1]
            code = '<code translate="no">' + escape(value) + "</code>"
            match = re.fullmatch(r"(.+?):(\d+)(?:-\d+)?", value)
            path = match[1] if match else value
            if path in locations:
                file_id, lines = locations[path]
                candidates = lines.get(int(match[2]), []) if match else []
                # Prefer new line numbers and the latest matching hunk.
                target = max(candidates)[2] if candidates else file_id
                code = f'<a href="#{target}">{code}</a>'
                if match and not candidates:
                    note = escape(ui_text('Line not shown in this diff excerpt; link opens the file.'))
                    code += f'<span class="reference-note">（{note}）</span>'
            parts[i] = code
        elif part.startswith("**") and part.endswith("**") and len(part) > 4:
            parts[i] = "<strong>" + escape(part[2:-2]) + "</strong>"
        else:
            parts[i] = escape(part)
    return "".join(parts)


def graph_diagram(edges):
    """Lay out small acyclic graphs by dependency level; use text for cycles or large graphs."""
    nodes = list(dict.fromkeys(node for origin, target, _ in edges for node in (origin, target)))
    if len(nodes) > 18 or len(edges) > 24:
        return ""
    incoming = {node: 0 for node in nodes}
    outgoing = {node: [] for node in nodes}
    for origin, target, _ in edges:
        incoming[target] += 1
        outgoing[origin].append(target)
    queue = [node for node in nodes if not incoming[node]]
    rank = {node: 0 for node in nodes}
    ordered = []
    while queue:
        node = queue.pop(0)
        ordered.append(node)
        for target in outgoing[node]:
            rank[target] = max(rank[target], rank[node] + 1)
            incoming[target] -= 1
            if not incoming[target]:
                queue.append(target)
    if len(ordered) != len(nodes):
        return ""
    # Long or parallel edges can obscure intermediate nodes in this simple layout.
    pairs = [(origin, target) for origin, target, _ in edges]
    if len(set(pairs)) != len(pairs) or any(rank[target] != rank[origin] + 1 for origin, target in pairs):
        return ""
    # Fixed-size nodes keep the SVG readable and give each edge a stable endpoint.
    columns = {}
    for node in nodes:
        columns.setdefault(rank[node], []).append(node)
    width = max(len(column) for column in columns.values()) * 260 + 20
    height = (max(columns) + 1) * 140 + 20
    positions = {}
    for level, column in columns.items():
        for row, node in enumerate(column):
            positions[node] = ((width - len(column) * 260) / 2 + row * 260 + 25, level * 140 + 20)
    parts = [f'<svg viewBox="0 0 {width} {height}" role="img" aria-hidden="true" xmlns="http://www.w3.org/2000/svg">',
             '<defs><marker id="arrowhead" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><path d="M0,0 L8,4 L0,8 z" fill="currentColor"/></marker></defs>']
    for origin, target, label in edges:
        x1, y1 = positions[origin]; x2, y2 = positions[target]
        x1 += 105; x2 += 105; y1 += 64
        mid = (y1 + y2) / 2
        parts.append(f'<path class="graph-edge" d="M{x1} {y1} C{x1} {mid} {x2} {mid} {x2} {y2}" marker-end="url(#arrowhead)"/>')
        if label:
            # Labels remain available in full in the relationship list below.
            short = label if len(label) <= 16 else label[:15] + "…"
            lx = (x1 + x2) / 2; ly = mid - 5
            parts.append(f'<text class="graph-label" x="{lx}" y="{ly}" text-anchor="middle" paint-order="stroke" stroke="var(--diagram-wash)" stroke-width="5">{escape(short)}</text>')
    for node, (x, y) in positions.items():
        plain = re.sub(r"`|\*\*", "", node)
        lines, line, line_width = [], "", 0
        for char in plain:
            char_width = 2 if unicodedata.east_asian_width(char) in ("W", "F") else 1
            if line_width + char_width > 23:
                lines.append(line)
                line, line_width = "", 0
            line += char
            line_width += char_width
        if line:
            lines.append(line)
        if len(lines) > 2:
            lines = [lines[0], lines[1][:21] + "…"]
        parts.append(f'<rect class="graph-node" x="{x}" y="{y}" width="210" height="64" rx="8"/>')
        for i, line in enumerate(lines):
            parts.append(f'<text class="graph-text" x="{x + 12}" y="{y + 26 + i * 20}">{escape(line)}</text>')
    parts.append('</svg>')
    return f'<div class="graph-scroll"><div style="width: {width}px; margin-inline: auto">' + ''.join(parts) + '</div></div>'


def render_diagram(kind, source, inline, text, ui_attr):
    lines = [line.strip() for line in source.splitlines() if line.strip()]
    if kind == "flow" and not any(" -> " in line for line in lines):
        return '<ol class="flow">' + "".join("<li>" + inline(line) + "</li>" for line in lines) + "</ol>"
    edges = []
    for line in lines:
        relation, _, label = line.partition(" | ")
        origin, arrow, target = relation.partition(" -> ")
        if not arrow or not origin.strip() or not target.strip():
            return "<pre><code>" + escape(source) + "</code></pre>"
        edges.append((origin.strip(), target.strip(), label.strip()))
    if not edges:
        return ""
    def edge(origin, target, label):
        direction = '<span class="connector">' + inline(label) + f'<span class="arrow" aria-label="{text("Points to")}"{ui_attr}>→</span></span>'
        return '<li class="edge"><span class="node">' + inline(origin) + '</span>' + direction + '<span class="node">' + inline(target) + '</span></li>'
    relations = '<ol>' + ''.join(edge(*item) for item in edges) + '</ol>'
    graph = graph_diagram(edges) if kind in ("flow", "architecture") else ""
    if graph:
        body = graph + f'<details><summary{ui_attr}>{text("Relationships in text")}</summary>' + relations + '</details>'
    else:
        body = relations
    caption = {"flow": "Flowchart", "sequence": "Message sequence", "architecture": "Dependency diagram"}[kind]
    variant = "flowchart" if kind == "flow" else kind
    return f'<figure class="diagram {variant}"><figcaption{ui_attr}>{text(caption)}</figcaption>{body}</figure>'


def render_report(parts, locations, text, ui_attr):
    """Render the report's Markdown subset, escaping raw HTML."""
    def inline(value):
        return report_inline(value, locations, text)

    blocks, headings = [], []
    for i, part in enumerate(parts):
        if i % 3 == 1:
            language = part.strip()
        elif i % 3 == 2:
            if language == "file-notes":
                continue
            if language in ("flow", "sequence", "architecture"):
                blocks.append(render_diagram(language, part, inline, text, ui_attr))
            elif language == "mermaid":
                blocks.append(f'<details><summary{ui_attr}>{text("Mermaid source")}</summary>'
                              + '<pre translate="no">' + escape(part) + "</pre></details>")
            elif language == "diff":
                rows = []
                for line in part.splitlines():
                    kind = {"+": "add", "-": "del"}.get(line[:1], "")
                    rows.append(f'<span class="line {kind}">{escape(line)}</span>')
                blocks.append('<pre translate="no"><code>' + "".join(rows) + "</code></pre>")
            else:
                blocks.append('<pre translate="no"><code>' + escape(part) + "</code></pre>")
        else:
            for paragraph in re.split(r"\n[ \t]*\n", part.strip()):
                lines = paragraph.splitlines()
                if not lines:
                    continue
                heading = re.match(r"^#{1,6} (.+)$", lines[0])
                if heading:
                    section_id = "section-%d" % (len(headings) + 1)
                    headings.append((section_id, re.sub(r"`|\*\*", "", heading[1])))
                    blocks.append(f'<h2 id="{section_id}">' + inline(heading[1]) + "</h2>")
                    lines = lines[1:]
                if not lines:
                    continue
                if all(line.startswith(">") for line in lines):
                    blocks.append("<blockquote>" + "<br>".join(inline(line[1:].strip()) for line in lines) + "</blockquote>")
                elif all(re.match(r"^(?:[-*]|\d+\.) ", line) for line in lines):
                    tag = "ol" if lines[0][0].isdigit() else "ul"
                    items = "".join("<li>" + inline(line.split(" ", 1)[1]) + "</li>" for line in lines)
                    blocks.append("<" + tag + ">" + items + "</" + tag + ">")
                elif len(lines) > 1 and all(line.startswith("|") for line in lines) and re.fullmatch(r"[|:\- ]+", lines[1]):
                    table = []
                    for n, line in enumerate(lines[:1] + lines[2:]):
                        tag = "th" if n == 0 else "td"
                        cells = "".join(f"<{tag}>{inline(cell.strip())}</{tag}>" for cell in line.strip("|").split("|"))
                        table.append("<tr>" + cells + "</tr>")
                    blocks.append('<div class="table"><table>' + "".join(table) + "</table></div>")
                else:
                    blocks.append("<p>" + "<br>".join(inline(line) for line in lines) + "</p>")
    return "\n".join(blocks), headings


def review_page(title, branch, report, ledger, analysis, lang="en"):
    ui_language, text = report_locale(lang)
    ui_attr = f' lang="{ui_language}"' if ui_language.split("-")[0] != lang.lower().split("-")[0] else ""
    title_attr = ui_attr if not title else ""
    title = title or text("Change review")
    files = analysis["evidence"] if analysis else {}
    skipped = set(analysis["skipped"]) if analysis else set()
    parts = REPORT_FENCE.split(report)
    notes = {}
    for language, source in zip(parts[1::3], parts[2::3]):
        if language.strip() == "file-notes":
            for line in source.splitlines():
                match = re.fullmatch(r"- `([^`]+)`[ \t]+(\S.*)", line.strip())
                if match and match[1] in files:
                    notes.setdefault(match[1], match[2])
    file_nav, panels, locations = render_evidence(files, skipped, report_references(report), notes, text)
    sections = []
    facts = overview = ""
    scope = branch
    if analysis:
        scope += " · " + analysis["range"]
        added = sum(file_diff["add"] for file_diff in files.values())
        deleted = sum(file_diff["del"] for file_diff in files.values())
        file_count = text("%d file" if len(files) == 1 else "%d files") % len(files)
        facts = '<ul class="facts"%s><li>L%d</li><li>%s</li><li>+%d / −%d</li></ul>' % (
            ui_attr, analysis["level"], file_count, added, deleted)
        if len(analysis["entries"]) == 1:
            entry = analysis["entries"][0]
            fields = {"Intent": entry["fields"].get("Intent"), "Verification": " ｜ ".join(entry["verification_results"])}
            values = [f'<dt{ui_attr}>{text(key)}</dt><dd translate="no">{escape(value)}</dd>' for key, value in fields.items() if value]
            if values:
                overview = ('<details class="panel record-summary" id="record-summary">'
                            f'<summary{ui_attr}>{text("Recorded intent and verification")}</summary><dl>'
                            + "".join(values) + "</dl></details>")
    content, headings = render_report(parts, locations, text, ui_attr)
    report = ""
    if content:
        sections.extend(headings or [("report", text("Review summary"))])
        report = '<section class="panel report" id="report">' + content + "</section>"
    evidence = ""
    if analysis:
        sections.append(("evidence", text("Code evidence")))
        back = f'<a id="back-to-review" href="#report">{text("Back to review")}</a>' if report else ""
        toggle = (f'<button id="evidence-toggle" type="button" hidden aria-expanded="false" '
                  f'data-show="{text("Show all evidence")}" data-hide="{text("Hide all evidence")}">'
                  f'{text("Show all evidence")}</button>') if panels else ''
        evidence = (f'<section class="panel" id="evidence"{ui_attr}><div class="evidence-heading"><h2>{text("Code evidence")}</h2>'
                    + '<div class="evidence-actions">' + toggle + back + '</div></div>') + (
            panels or f'<p>{text("No file changes in this scope.")}</p>') + "</section>"
    authored = {section_id for section_id, _ in headings}
    nav = '<div class="nav-sections">' + "".join(
        '<a class="nav-section" href="#%s"%s>%s</a>' % (
            section_id, f' lang="{escape(lang)}"' if ui_attr and section_id in authored else "", escape(label))
        for section_id, label in sections
    ) + '</div>'
    if file_nav:
        filter_label = text("Filter files")
        nav += (f'<details class="file-nav" open><summary>{text("Browse files")}</summary>'
                f'<input id="file-filter" type="search" aria-label="{filter_label}" placeholder="{filter_label}" hidden>'
                f'<p id="file-filter-empty" class="meta" role="status" hidden>{text("No matching files")}</p>'
                + file_nav + "</details>")
    return VIEW_HTML.format(title=escape(title), scope=escape(scope), facts=facts, overview=overview,
                            nav=nav, report=report, evidence=evidence, ledger=escape(ledger), lang=escape(lang),
                            navigation=text("Report navigation"), record_label=text("Original change record"),
                            ui_attr=ui_attr, title_attr=title_attr)
