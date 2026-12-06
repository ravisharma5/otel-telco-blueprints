"""The ideas index (catalog/ideas/index.md) and each idea page's idea block are generated.

tools/site/render_ideas.py writes a table of every idea page between the
generated:ideas markers, and a banner, reason, and promote checklist in the
closing "## Contribute" section of every idea page, between the generated:idea
markers. These
tests run the generator on small tmp catalogs and on the live repository.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tools.site import render_ideas
from tools.tests.conftest import REPO_ROOT, front_page_pages, idea_pages, use_case_pages

BANNER = (
    "> **Exploration idea, not a recipe.** Try it, test it, and contribute back. "
    "[How to promote an idea](../index.md#promote-an-idea)."
)
INDEX_TEXT = (
    "# Exploration ideas\n\nIntro.\n\n<!-- generated:ideas start -->\n<!-- generated:ideas end -->\n\n"
    "## Promote an idea\n\nSteps.\n"
)


def _page(uc_id: str, title: str, domain: str, idea: str = "", body: str = "", fit: str = "none") -> str:
    lines = [
        "---",
        f'id: "{uc_id}"',
        'type: "use-case"',
        f'title: "{title}"',
        f'domain: "{domain}"',
        'depth: "entry"',
        "sandbox:",
        f'  fit: "{fit}"',
        '  why: "Reads only"',
    ]
    if idea:
        lines.append(idea.rstrip("\n"))
    lines += ["---", "", f"# {title}", ""]
    return "\n".join(lines) + "\n" + (body or "Intro line.\n\n## Problem and value\n\nText.\n\n## Limitations\n\n- One limit.\n")


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


IDEA_MERGED = """idea:
  why: "Its scope now sits in the knowledge assistant"
  promote: ["A distinct operator need", "Measured gain over the host"]
  merged_into: "UC-OPS-01"
"""
IDEA_PLAIN = """idea:
  why: "Template mining is the usual baseline"
  promote: ["A measured comparison on your own logs"]
"""


@pytest.fixture
def catalog(tmp_path: Path) -> Path:
    cat = tmp_path / "catalog"
    _write(cat / "network-operations/host-page/README.md", _page("UC-OPS-01", "Host recipe", "network-operations"))
    _write(cat / "ideas/zeta-merged/README.md", _page("UC-OPS-12", "Merged idea", "network-operations", IDEA_MERGED))
    _write(cat / "ideas/alpha-log/README.md", _page("UC-AGOPS-09", "Site log reduction", "agentic-operations", IDEA_PLAIN))
    _write(cat / "ideas/index.md", INDEX_TEXT)
    return cat


def _block(text: str, name: str) -> str:
    start, end = f"<!-- generated:{name} start -->", f"<!-- generated:{name} end -->"
    assert text.count(start) == 1 and text.count(end) == 1, name
    return text.split(start, 1)[1].split(end, 1)[0]


# ---- live repository -------------------------------------------------------


def test_live_repo_has_no_drift():
    assert render_ideas.main(["--check"]) == 0


def test_live_ideas_index_matches_idea_pages():
    index = REPO_ROOT / "catalog/ideas/index.md"
    ideas = idea_pages()
    if not ideas:
        assert not index.exists()
        return
    table = _block(index.read_text(encoding="utf-8"), "ideas")
    for path in ideas:
        assert f"]({path.parent.name}/README.md)" in table
        assert BANNER in _block(path.read_text(encoding="utf-8"), "idea")


FRONT_PAGE_IDS = {
    "UC-KNOW-01", "UC-KNOW-03",
    *(f"UC-OPS-0{n}" for n in range(1, 10)),
    "UC-AGOPS-01", "UC-AGOPS-02", "UC-AGOPS-05",
    "UC-CARE-01", "UC-CARE-02", "UC-SEC-03",
}
IDEA_IDS = {
    "UC-OPS-10": "site-log-reduction",
    "UC-AGOPS-04": "site-change-risk-gate",
    "UC-SW-03": "oran-ric-xapp-assistant",
    "UC-SEC-02": "signalling-attack-classification",
    "UC-KNOW-02": "spec-summarisation",
    "UC-RES-02": "mobility-failure-analysis",
    "UC-RES-01": "kpi-rca-reasoning",
    "UC-SW-01": "ran-core-code-assistant",
    "UC-SW-02": "network-automation-review",
    "UC-BIZ-01": "churn-risk-explanation",
    "UC-BIZ-02": "revenue-assurance-triage",
    "UC-SEC-01": "security-triage",
}
MERGED_INTO = {
    "UC-SW-02": "UC-OPS-07",
    "UC-KNOW-02": "UC-KNOW-01",
    "UC-RES-02": "UC-OPS-02",
    "UC-RES-01": "UC-OPS-04",
}


def _fm(path: Path) -> dict:
    import yaml

    return yaml.safe_load(path.read_text(encoding="utf-8").split("---", 2)[1]) or {}


def test_live_front_page_has_the_17_kept_entries():
    ids = {_fm(p)["id"] for p in front_page_pages()}
    assert len(ids) == 17
    assert ids == FRONT_PAGE_IDS


def test_live_ideas_are_the_twelve_moved_entries():
    found = {_fm(p)["id"]: p for p in idea_pages()}
    assert {k: p.parent.name for k, p in found.items()} == IDEA_IDS
    for path in found.values():
        assert path.parent.parent.name == "ideas"
    assert not (REPO_ROOT / "catalog/research").exists()


def test_live_merged_into_values():
    merged = {}
    for path in idea_pages():
        fm = _fm(path)
        if fm["idea"].get("merged_into"):
            merged[fm["id"]] = fm["idea"]["merged_into"]
    assert merged == MERGED_INTO


def test_live_every_idea_page_has_the_banner():
    ideas = idea_pages()
    assert len(ideas) == 12
    for path in ideas:
        assert BANNER in _block(path.read_text(encoding="utf-8"), "idea"), path


def test_live_ideas_index_has_twelve_rows_and_the_contributing_note():
    text = (REPO_ROOT / "catalog/ideas/index.md").read_text(encoding="utf-8")
    rows = [line for line in _block(text, "ideas").splitlines() if line.startswith("| [UC-")]
    assert len(rows) == 12
    assert "\n## Promote an idea\n" in text
    note = text.split("\n## Promote an idea\n", 1)[1]
    assert "pull request" in note and "lint" in note and "clarity review" in note


def test_page_helpers_split_the_use_case_glob():
    front, ideas = front_page_pages(), idea_pages()
    assert not set(front) & set(ideas)
    assert sorted(front + ideas) == use_case_pages()


def test_page_helpers_on_tmp_catalog(catalog: Path):
    _write(catalog / "demo/x/README.md", _page("UC-DEMO-01", "Demo", "demo"))
    front = [p.parent.name for p in front_page_pages(catalog)]
    ideas = [p.parent.name for p in idea_pages(catalog)]
    assert front == ["host-page"]
    assert sorted(ideas) == ["alpha-log", "zeta-merged"]
    assert sorted(front_page_pages(catalog) + idea_pages(catalog)) == use_case_pages(catalog)


# ---- tmp catalogs ----------------------------------------------------------


def test_no_ideas_and_no_index_is_a_noop(tmp_path: Path):
    cat = tmp_path / "catalog"
    host = _write(cat / "network-operations/host-page/README.md", _page("UC-OPS-01", "Host", "network-operations"))
    before = host.read_text(encoding="utf-8")
    assert render_ideas.main(["--check"], catalog=cat) == 0
    assert render_ideas.main([], catalog=cat) == 0
    assert host.read_text(encoding="utf-8") == before
    assert not (cat / "ideas/index.md").exists()


def test_index_table_rows(catalog: Path):
    assert render_ideas.main([], catalog=catalog) == 0
    table = _block((catalog / "ideas/index.md").read_text(encoding="utf-8"), "ideas")
    rows = [line for line in table.splitlines() if line.startswith("|")]
    assert rows[0] == "| Idea | Why it's an idea | What would promote it |"
    assert rows[2] == (
        "| [UC-AGOPS-09 Site log reduction](alpha-log/README.md) | Template mining is the usual baseline "
        "| A measured comparison on your own logs |"
    )
    assert rows[3] == (
        "| [UC-OPS-12 Merged idea](zeta-merged/README.md) | Its scope now sits in the knowledge assistant "
        "| A distinct operator need; Measured gain over the host |"
    )
    assert len(rows) == 4


def test_idea_block_in_closing_contribute(catalog: Path):
    render_ideas.main([], catalog=catalog)
    plain = (catalog / "ideas/alpha-log/README.md").read_text(encoding="utf-8")
    assert "# Site log reduction\n\nIntro line." in plain
    assert "- One limit.\n\n## Contribute\n\n<!-- generated:idea start -->\n" in plain
    assert plain.endswith("<!-- generated:idea end -->\n")
    assert plain.index("## Limitations") < plain.index("## Contribute") < plain.index("<!-- generated:idea start -->")
    assert _block(plain, "idea") == (
        f"\n\n{BANNER}\n\n"
        "**Why it's an idea.** Template mining is the usual baseline\n\n"
        "**What would promote it:**\n\n"
        "- [ ] A measured comparison on your own logs\n\n"
    )
    merged = (catalog / "ideas/zeta-merged/README.md").read_text(encoding="utf-8")
    block = _block(merged, "idea")
    assert "- [ ] A distinct operator need\n- [ ] Measured gain over the host\n" in block
    assert block.endswith(
        "Its scope now sits in [UC-OPS-01 Host recipe](../../network-operations/host-page/README.md).\n\n"
    )
    assert "Its scope now sits in" not in _block(plain, "idea")


def test_old_block_after_h1_moves_to_contribute(catalog: Path):
    page = catalog / "ideas/alpha-log/README.md"
    old = page.read_text(encoding="utf-8").replace(
        "# Site log reduction\n\n",
        "# Site log reduction\n\n<!-- generated:idea start -->\n\nOld text.\n\n<!-- generated:idea end -->\n\n",
    )
    page.write_text(old, encoding="utf-8")
    assert render_ideas.main(["--check"], catalog=catalog) == 1
    render_ideas.main([], catalog=catalog)
    text = page.read_text(encoding="utf-8")
    assert "# Site log reduction\n\nIntro line." in text
    assert "Old text." not in text
    assert text.count("<!-- generated:idea start -->") == 1
    assert text.index("## Contribute") < text.index("<!-- generated:idea start -->")


def test_contribute_without_markers_fails(catalog: Path):
    page = catalog / "ideas/alpha-log/README.md"
    page.write_text(page.read_text(encoding="utf-8") + "\n## Contribute\n\nHand text.\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="has no idea markers"):
        render_ideas.main([], catalog=catalog)


def test_render_is_idempotent_and_check_catches_drift(catalog: Path, capsys):
    assert render_ideas.main(["--check"], catalog=catalog) == 1  # markers missing on first run
    assert "catalog/ideas/alpha-log/README.md" in capsys.readouterr().err
    render_ideas.main([], catalog=catalog)
    snapshot = {p: p.read_text(encoding="utf-8") for p in catalog.rglob("*.md")}
    render_ideas.main([], catalog=catalog)
    assert snapshot == {p: p.read_text(encoding="utf-8") for p in catalog.rglob("*.md")}
    assert render_ideas.main(["--check"], catalog=catalog) == 0

    page = catalog / "ideas/alpha-log/README.md"
    edited = page.read_text(encoding="utf-8").replace("idea.** Template mining", "idea.** Hand edit")
    page.write_text(edited, encoding="utf-8")
    assert render_ideas.main(["--check"], catalog=catalog) == 1
    assert "alpha-log/README.md: generated block out of date (idea)" in capsys.readouterr().err

    render_ideas.main([], catalog=catalog)
    index = catalog / "ideas/index.md"
    index.write_text(index.read_text(encoding="utf-8").replace("Merged idea]", "Edited]"), encoding="utf-8")
    assert render_ideas.main(["--check"], catalog=catalog) == 1
    assert "generated block out of date (ideas)" in capsys.readouterr().err


def test_check_does_not_write(catalog: Path):
    page = catalog / "ideas/alpha-log/README.md"
    before = page.read_text(encoding="utf-8")
    render_ideas.main(["--check"], catalog=catalog)
    assert page.read_text(encoding="utf-8") == before


def test_two_start_markers_fail(catalog: Path):
    page = catalog / "ideas/alpha-log/README.md"
    text = page.read_text(encoding="utf-8").replace(
        "Intro line.", "<!-- generated:idea start -->\n<!-- generated:idea start -->\n<!-- generated:idea end -->\nIntro line."
    )
    page.write_text(text, encoding="utf-8")
    with pytest.raises(SystemExit, match="exactly one start and one end marker"):
        render_ideas.main([], catalog=catalog)


def test_pipe_in_why_fails(catalog: Path):
    page = catalog / "ideas/alpha-log/README.md"
    page.write_text(page.read_text(encoding="utf-8").replace("usual baseline", "usual | baseline"), encoding="utf-8")
    before = (catalog / "ideas/zeta-merged/README.md").read_text(encoding="utf-8")
    with pytest.raises(SystemExit, match=r"cannot hold '\|'"):
        render_ideas.main([], catalog=catalog)
    assert (catalog / "ideas/zeta-merged/README.md").read_text(encoding="utf-8") == before


def test_missing_index_fails_when_ideas_exist(catalog: Path):
    (catalog / "ideas/index.md").unlink()
    with pytest.raises(SystemExit, match="catalog/ideas/index.md is missing"):
        render_ideas.main(["--check"], catalog=catalog)


def test_idea_outside_ideas_folder_fails(catalog: Path):
    _write(catalog / "security/stray/README.md", _page("UC-SEC-09", "Stray", "security", IDEA_PLAIN))
    with pytest.raises(SystemExit, match="catalog/ideas/"):
        render_ideas.main([], catalog=catalog)


def test_unknown_merge_host_fails(catalog: Path):
    page = catalog / "ideas/zeta-merged/README.md"
    page.write_text(page.read_text(encoding="utf-8").replace('"UC-OPS-01"\n', '"UC-OPS-99"\n'), encoding="utf-8")
    with pytest.raises(SystemExit, match="UC-OPS-99"):
        render_ideas.main([], catalog=catalog)


def test_page_without_front_matter_is_skipped(catalog: Path):
    _write(catalog / "security/notes/README.md", "# Notes\n\nNo front matter here.\n")
    assert [i["id"] for i in render_ideas.ideas(catalog)] == ["UC-AGOPS-09", "UC-OPS-12"]


def test_idea_without_title_fails_clearly(catalog: Path):
    page = catalog / "ideas/alpha-log/README.md"
    page.write_text(page.read_text(encoding="utf-8").replace('title: "Site log reduction"\n', ""), encoding="utf-8")
    with pytest.raises(SystemExit, match=r"render_ideas: catalog/ideas/alpha-log/README.md: front matter needs title"):
        render_ideas.ideas(catalog)


def test_merge_host_without_title_fails_clearly(catalog: Path):
    page = catalog / "network-operations/host-page/README.md"
    page.write_text(page.read_text(encoding="utf-8").replace('title: "Host recipe"\n', ""), encoding="utf-8")
    with pytest.raises(SystemExit, match=r"network-operations/host-page/README.md: front matter needs title"):
        render_ideas.ideas(catalog)


# ---- front-page outputs skip idea pages ------------------------------------

SANDBOX_BODY = "Intro line.\n\n### Sandbox\n\n<!-- generated:sandbox start -->\n<!-- generated:sandbox end -->\n"


@pytest.fixture
def one_idea(tmp_path: Path) -> Path:
    cat = tmp_path / "catalog"
    _write(
        cat / "ideas/alpha-log/README.md",
        _page("UC-AGOPS-09", "Site log reduction", "agentic-operations", IDEA_PLAIN, SANDBOX_BODY, fit="execution"),
    )
    return cat


def test_render_catalog_skips_ideas(one_idea: Path):
    from tools.site import render_catalog

    _write(one_idea / "network-operations/host-page/README.md", _page("UC-OPS-01", "Host recipe", "network-operations"))
    assert [u["id"] for u in render_catalog.use_cases(one_idea)] == ["UC-OPS-01"]


def test_render_serving_skips_ideas(one_idea: Path):
    from tools.site import render_serving

    _write(one_idea / "network-operations/host-page/README.md", _page("UC-OPS-01", "Host recipe", "network-operations"))
    assert list(render_serving._use_cases(one_idea)) == ["UC-OPS-01"]


def test_build_proposal_skips_ideas(one_idea: Path, monkeypatch):
    from tools.site import build_proposal

    monkeypatch.setattr(build_proposal, "ROOT", one_idea.parent)

    # The idea page has no Sources table, so reading it would fail the run.
    assert build_proposal.use_cases(one_idea) == []


def test_render_sandbox_keeps_idea_block_but_skips_pb08(one_idea: Path, monkeypatch):
    from tools.site import render_bring, render_sandbox

    root = one_idea.parent
    _write(
        one_idea / "network-operations/host-page/README.md",
        _page("UC-OPS-01", "Host recipe", "network-operations", body=SANDBOX_BODY, fit="execution"),
    )
    pb08 = _write(
        root / "platform/security-identity-sandbox/README.md",
        "# PB-08\n\n<!-- generated:sandbox-fit start -->\n<!-- generated:sandbox-fit end -->\n",
    )
    seen: list[list[str]] = []
    real_fit_table = render_sandbox.fit_table

    def spy(entries):
        seen.append([fm["id"] for fm, _ in entries])
        return real_fit_table(entries)

    monkeypatch.setattr(render_sandbox, "ROOT", root)
    monkeypatch.setattr(render_sandbox, "CATALOG", one_idea)
    monkeypatch.setattr(render_sandbox, "PB08", pb08)
    monkeypatch.setattr(render_sandbox, "pages", lambda: render_bring.pages(one_idea))
    monkeypatch.setattr(render_sandbox, "fit_table", spy)
    assert render_sandbox.main([]) == 0
    assert seen == [["UC-OPS-01"]]
    idea_text = (one_idea / "ideas/alpha-log/README.md").read_text(encoding="utf-8")
    assert "| Sandbox the tools and code" in _block(idea_text, "sandbox")
    assert "alpha-log" not in pb08.read_text(encoding="utf-8")


# ---- front matter ends at a delimiter line, not a "---" substring -----------

IDEA_DASHES = """# Ideas fields
idea:
  why: "Baseline --- template mining --- already does this"
  promote: ["A measured comparison"]
"""


def test_dashes_in_a_value_do_not_end_front_matter(tmp_path: Path):
    cat = tmp_path / "catalog"
    page = _write(cat / "ideas/dashes/README.md", _page("UC-OPS-13", "Dash idea", "network-operations", IDEA_DASHES))
    _write(cat / "ideas/index.md", INDEX_TEXT)
    assert [i["why"] for i in render_ideas.ideas(cat)] == [
        "Baseline --- template mining --- already does this"
    ]
    render_ideas.main([], catalog=cat)
    text = page.read_text(encoding="utf-8")
    fm, body = text.split("\n---\n", 1)
    assert "generated:idea" not in fm  # the YAML comment line is not taken for the H1
    assert body.lstrip("\n").startswith("# Dash idea\n\nIntro line.")
    assert "\n## Contribute\n\n<!-- generated:idea start -->\n" in body


def test_dashes_in_a_value_do_not_break_proposal_or_serving(tmp_path: Path):
    from tools.site import build_proposal, render_serving

    cat = tmp_path / "catalog"
    _write(cat / "network-operations/host/README.md", _page("UC-OPS-01", "Host --- recipe", "network-operations"))
    _write(cat / "ideas/dashes/README.md", _page("UC-OPS-13", "Dash idea", "network-operations", IDEA_DASHES))
    assert list(render_serving._use_cases(cat)) == ["UC-OPS-01"]
    assert render_serving._use_cases(cat)["UC-OPS-01"][0] == "Host --- recipe"
    assert build_proposal.ideas_line(cat).startswith("One more use case is")


def test_dashes_in_a_value_do_not_break_catalog_or_bring_front_matter(tmp_path: Path):
    from tools.site import render_bring, render_catalog

    text = _page("UC-OPS-01", "Host --- recipe", "network-operations")
    page = _write(tmp_path / "catalog/network-operations/host/README.md", text)
    assert render_catalog._front_matter(page)["title"] == "Host --- recipe"
    assert render_bring._front_matter(text, "host")["title"] == "Host --- recipe"
