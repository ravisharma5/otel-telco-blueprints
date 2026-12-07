"""SC001, SC002, SC003, AG001: section order, declared stubs, and at-a-glance labels.

SC003: a use-case page that is not finished cannot have `doc_status: done`:
       its body holds the stub marker, or it lacks a section that budgets.yaml
       keeps at warning level during a roll-out (`missing: warning`, such as
       Data path and build). The roll-out warning applies to draft and review
       pages only, so a done page never escapes the section's contract checks.

The first section is the first title in the type's budgets.yaml section list:
At a glance on platform and reference pages, Problem and value on use-case
pages, which have no At a glance. A section with `only: idea` is expected on
idea pages only (the closing Contribute section) and is unexpected elsewhere.
AG001 runs only for types whose budgets.yaml entry lists at_a_glance_rows.
"""

from __future__ import annotations

from ..ideas import is_idea
from ..report import Finding
from . import structure_type

GLANCE = "At a glance"


def _lcs_keep(actual: list[str], expected: list[str]) -> set[int]:
    """Indexes in `actual` that form a longest subsequence in expected order."""
    n, m = len(actual), len(expected)
    dp = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            dp[i][j] = (
                dp[i + 1][j + 1] + 1
                if actual[i] == expected[j]
                else max(dp[i + 1][j], dp[i][j + 1])
            )
    keep, i, j = set(), 0, 0
    while i < n and j < m:
        if actual[i] == expected[j]:
            keep.add(i)
            i += 1
            j += 1
        elif dp[i + 1][j] >= dp[i][j + 1]:
            i += 1
        else:
            j += 1
    return keep


def _order_findings(doc, expected: list[str], missing: dict[str, str] | None = None) -> list[Finding]:
    """`missing` maps a title to the SC001 severity when it is absent (default error)."""
    missing = missing or {}
    out = []
    h2 = [s for s in doc.sections if s.level == 2]
    titles = [s.title for s in h2]
    expected_set = set(expected)

    seen = set()
    known = []  # (index into h2, title) for first occurrence of expected titles
    for idx, s in enumerate(h2):
        if s.title not in expected_set:
            out.append(Finding(doc.path, s.line, 1, "error", "SC001", f"unexpected section '{s.title}'"))
        elif s.title in seen:
            out.append(Finding(doc.path, s.line, 1, "error", "SC001", f"duplicate section '{s.title}'"))
        else:
            seen.add(s.title)
            known.append((idx, s.title))

    for title in expected:
        if title not in seen:
            sev = missing.get(title, "error")
            out.append(Finding(doc.path, 1, 1, sev, "SC001", f"missing section '{title}'"))

    first = expected[0] if expected else None
    if first and titles and titles[0] != first:
        out.append(
            Finding(doc.path, h2[0].line, 1, "error", "SC001", f"first section must be '{first}', found '{titles[0]}'")
        )

    keep = _lcs_keep([t for _, t in known], expected)
    for pos, (idx, title) in enumerate(known):
        if pos not in keep and title != first:
            out.append(
                Finding(doc.path, h2[idx].line, 1, "error", "SC001", f"section '{title}' is out of order")
            )
    return out


def _stub_findings(doc, ctx, btype, tcfg) -> list[Finding]:
    marker = ctx.budgets.get("stub_marker")
    if not marker:
        return []
    fm = doc.front_matter
    if btype == "use-case" and fm.get("depth") != "recipe":
        scope = set(tcfg.get("entry_required") or [])
        why = "catalog entries must fill it"
    else:
        scope = None  # every section
        why = "recipes and platform blueprints cannot stub sections"
    out = []
    for s in doc.sections:
        if s.level != 2 or not s.body_text.strip().startswith(marker):
            continue
        if scope is None or s.title in scope:
            out.append(
                Finding(doc.path, s.line, 1, "error", "SC002", f"section '{s.title}' is a stub; {why}")
            )
    return out


def _stub_status_findings(doc, ctx, btype, missing: dict[str, str]) -> list[Finding]:
    """SC003: a page that still holds a stub, or lacks a roll-out section, is not done."""
    marker = ctx.budgets.get("stub_marker")
    fm = doc.front_matter
    if btype != "use-case" or fm.get("doc_status") != "done":
        return []
    out = []
    present = {s.title for s in doc.sections if s.level == 2}
    for title in missing:
        if title not in present:
            text = (
                f"missing section '{title}', so doc_status cannot be 'done'; "
                "add the section or set 'draft'"
            )
            out.append(Finding(doc.path, 1, 1, "error", "SC003", text))
    stub = next((s for s in doc.sections if marker in s.body_text), None) if marker else None
    if stub is not None:
        text = f"section '{stub.title}' holds a stub ('{marker}'), so doc_status cannot be 'done'; fill it or set 'review'"
        out.append(Finding(doc.path, stub.line, 1, "error", "SC003", text))
    return out


def _glance_findings(doc, tcfg) -> list[Finding]:
    rows = tcfg.get("at_a_glance_rows") or []
    if not rows:
        return []  # this type has no At a glance section
    sec = doc.section(GLANCE)
    if sec is None:
        return []  # SC001 reports the missing section
    if not sec.tables:
        return [Finding(doc.path, sec.line, 1, "error", "AG001", f"'{GLANCE}' has no table")]
    table = sec.tables[0]
    labels = {r.cells[0].replace("**", "").strip() for r in table.rows if r.cells}
    return [
        Finding(doc.path, table.line, 1, "error", "AG001", f"'{GLANCE}' table is missing row '{label}'")
        for label in rows
        if label not in labels
    ]


def expected_sections(tcfg, fm) -> list[dict]:
    """The type's section budgets that apply to this page (`only: idea` needs an idea page)."""
    idea = isinstance(fm, dict) and is_idea(fm)
    return [s for s in tcfg.get("sections") or [] if s.get("only") != "idea" or idea]


def check(doc, ctx) -> list[Finding]:
    btype = structure_type(doc, ctx)
    if btype is None:
        return []
    tcfg = ctx.budgets["types"][btype]
    sections = expected_sections(tcfg, doc.front_matter)
    expected = [s["title"] for s in sections]
    missing = {s["title"]: s["missing"] for s in sections if "missing" in s}
    return (
        _order_findings(doc, expected, missing)
        + _stub_findings(doc, ctx, btype, tcfg)
        + _stub_status_findings(doc, ctx, btype, missing)
        + _glance_findings(doc, tcfg)
    )
