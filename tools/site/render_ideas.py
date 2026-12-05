"""Render the ideas index and the idea block on every idea page from front matter.

An idea page sits in catalog/ideas/<slug>/README.md and carries the `idea`
front-matter object (why, promote, optional merged_into). This tool writes two
kinds of generated block:

    <!-- generated:ideas start -->   in catalog/ideas/index.md: one table row per idea
    <!-- generated:idea start -->    on each idea page, in the closing "## Contribute"
                                     section: the banner, why it's an idea, and what
                                     would promote it

The block matters only to someone preparing a contribution, so it closes the
page instead of opening it. Only the text between a start and an end marker is
replaced. An idea page with no idea markers gets a "## Contribute" section with
the markers appended at the end of the page; a page whose markers sit outside a
Contribute section (the old place, after the H1) has them moved there. A
duplicated marker stops the run. With no idea pages and no
catalog/ideas/index.md, the run does nothing.

Usage:
    python -m tools.site.render_ideas          # rewrite every block
    python -m tools.site.render_ideas --check  # exit 1 if a block drifts
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from tools.bplint.ideas import IDEAS_DIR, is_idea
from tools.bplint.loader import split_front_matter
from tools.site.export_explorer import SKIPPED_DOMAINS

ROOT = Path(__file__).resolve().parents[2]
CATALOG = ROOT / "catalog"
INDEX_NAME = "ideas"
PAGE_NAME = "idea"
INDEX_COLUMNS = ("Idea", "Why it's an idea", "What would promote it")
BANNER = (
    "> **Exploration idea, not a recipe.** Try it, test it, and contribute back. "
    "[How to promote an idea](../index.md#promote-an-idea)."
)
SECTION = "Contribute"
SECTION_RE = re.compile(rf"^## {SECTION}[ \t]*$", re.M)


def _fail(msg: str) -> None:
    raise SystemExit(f"render_ideas: {msg}")


def _need(fm: dict, key: str, where: str):
    """fm[key], or a clear failure naming the page when the key is missing or empty."""
    value = fm.get(key)
    if value is None or value == "":
        _fail(f"{where}: front matter needs {key}")
    return value


def _cell(text: str) -> str:
    if "|" in text or "\n" in text:
        _fail(f"table cell cannot hold '|' or a newline: {text!r}")
    return text


def _line(text: str, where: str) -> str:
    if "\n" in text:
        _fail(f"{where}: idea text cannot hold a newline: {text!r}")
    return text


def ideas(catalog: Path = CATALOG) -> list[dict]:
    """Every idea page, sorted by id, with its merge host resolved (or None)."""
    pages = []
    for path in sorted(catalog.glob("*/*/README.md")):
        where = path.relative_to(catalog.parent).as_posix()
        # The block closes at the first line that is exactly "---", not at a "---" substring.
        fm, _, _ = split_front_matter(path.read_text(encoding="utf-8"))
        if fm is None:  # not a catalog page; the other generators skip it too
            continue
        if fm.get("type") != "use-case" or fm.get("domain") in SKIPPED_DOMAINS:
            continue
        pages.append((path, where, fm))
    hosts = {fm["id"]: (path, where, fm) for path, where, fm in pages if not is_idea(fm) and fm.get("id")}
    out = []
    for path, where, fm in pages:
        if not is_idea(fm):
            continue
        if path.parent.parent.name != IDEAS_DIR:
            _fail(f"{where}: an idea page must sit in catalog/{IDEAS_DIR}/")
        idea = fm["idea"]
        why = str(idea.get("why") or "").strip()
        promote = [str(p).strip() for p in idea.get("promote") or []]
        if not why or not promote:
            _fail(f"{where}: the idea object needs why and promote")
        host = None
        merged = idea.get("merged_into")
        if merged:
            if merged not in hosts:
                _fail(f"{where}: merged_into {merged} is not a front-page use case")
            host_path, host_where, host_fm = hosts[merged]
            host = {
                "id": merged,
                "title": _need(host_fm, "title", host_where),
                "rel": host_path.relative_to(catalog).as_posix(),
            }
        out.append(
            {
                "id": _need(fm, "id", where),
                "title": _need(fm, "title", where),
                "slug": path.parent.name,
                "why": why,
                "promote": promote,
                "host": host,
                "path": path,
                "where": where,
            }
        )
    return sorted(out, key=lambda i: i["id"])


def index_table(items: list[dict]) -> str:
    """The ideas index table: one row per idea, promote items joined with "; "."""
    lines = ["| " + " | ".join(INDEX_COLUMNS) + " |", "|" + "---|" * len(INDEX_COLUMNS)]
    for i in items:
        cells = [f"[{i['id']} {i['title']}]({i['slug']}/README.md)", i["why"], "; ".join(i["promote"])]
        lines.append("| " + " | ".join(_cell(c) for c in cells) + " |")
    return "\n".join(lines)


def idea_block(idea: dict, host: dict | None) -> str:
    """The idea page block body, with a blank line next to each marker."""
    where = idea.get("where", idea["id"])
    parts = [
        BANNER,
        f"**Why it's an idea.** {_line(idea['why'], where)}",
        "**What would promote it:**",
        "\n".join(f"- [ ] {_line(p, where)}" for p in idea["promote"]),
    ]
    if host:
        parts.append(f"Its scope now sits in [{host['id']} {host['title']}](../../{host['rel']}).")
    return "\n" + "\n\n".join(parts) + "\n\n"


def _marker(name: str, edge: str) -> re.Pattern[str]:
    return re.compile(rf"^<!-- generated:{re.escape(name)} {edge} -->[ \t]*\n", re.M)


def _replace(text: str, name: str, content: str, where: str) -> str:
    starts = list(_marker(name, "start").finditer(text))
    ends = list(_marker(name, "end").finditer(text))
    if len(starts) != 1 or len(ends) != 1:
        _fail(
            f"{where}: need exactly one start and one end marker for '{name}', "
            f"found {len(starts)} and {len(ends)}"
        )
    start, end = starts[0], ends[0]
    if end.start() < start.end():
        _fail(f"{where}: '{name}' end marker comes before its start")
    return text[: start.end()] + content + text[end.start() :]


def _block_span(text: str) -> re.Match[str] | None:
    """The marker pair with its content and the blank lines after it, when exactly one pair exists."""
    pat = re.compile(
        rf"^<!-- generated:{PAGE_NAME} start -->[ \t]*\n.*?^<!-- generated:{PAGE_NAME} end -->[ \t]*\n\n*",
        re.M | re.S,
    )
    one_pair = all(len(list(_marker(PAGE_NAME, edge).finditer(text))) == 1 for edge in ("start", "end"))
    hits = list(pat.finditer(text))
    return hits[0] if one_pair and len(hits) == 1 else None


def render_page(text: str, block: str, where: str = "page") -> str:
    """text with its idea block replaced in the closing Contribute section.

    With no markers, a Contribute section holding them is appended. Markers outside
    a Contribute section are moved into one at the end of the page.
    """
    has_start = bool(_marker(PAGE_NAME, "start").search(text))
    has_end = bool(_marker(PAGE_NAME, "end").search(text))
    section = SECTION_RE.search(text)
    if has_start and has_end and section is None:
        span = _block_span(text)
        if span is not None:
            text = text[: span.start()] + text[span.end() :]
            has_start = has_end = False
    if not has_start and not has_end:
        if section is not None:
            _fail(f"{where}: '## {SECTION}' has no idea markers")
        insert = f"## {SECTION}\n\n<!-- generated:{PAGE_NAME} start -->\n<!-- generated:{PAGE_NAME} end -->\n"
        text = text.rstrip("\n") + "\n\n" + insert
    return _replace(text, PAGE_NAME, block, where)


def render_index(text: str, items: list[dict], where: str = "index") -> str:
    """text with the ideas table replaced."""
    return _replace(text, INDEX_NAME, f"\n{index_table(items)}\n\n", where)


def main(argv: list[str] | None = None, catalog: Path = CATALOG) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="exit 1 if a block drifts")
    args = parser.parse_args(argv)
    items = ideas(catalog)
    index = catalog / IDEAS_DIR / "index.md"
    if not items and not index.exists():
        return 0
    if not index.exists():
        _fail(f"{catalog.name}/{IDEAS_DIR}/index.md is missing")
    # Render everything before writing anything, so a bad value leaves no half-written tree.
    changes: list[tuple[Path, str, str, str, str]] = []
    where = index.relative_to(catalog.parent).as_posix()
    old = index.read_text(encoding="utf-8")
    changes.append((index, where, INDEX_NAME, old, render_index(old, items, where)))
    for i in items:
        old = i["path"].read_text(encoding="utf-8")
        changes.append((i["path"], i["where"], PAGE_NAME, old, render_page(old, idea_block(i, i["host"]), i["where"])))
    stale = []
    for path, where, name, old, new in changes:
        if new == old:
            continue
        if args.check:
            stale.append((where, name))
        else:
            path.write_text(new, encoding="utf-8")
            print(f"rewrote {where}")
    for where, name in stale:
        print(f"{where}: generated block out of date ({name}); run `make render`", file=sys.stderr)
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main())
