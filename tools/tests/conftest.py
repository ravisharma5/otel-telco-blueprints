"""Shared test helpers: run the linter, locate Vale, and list catalog pages.

Pages are read and parsed once per process (once per pytest-xdist worker):
read_page() and page_parts() cache on (path, mtime, ctime, size, inode), so a
file a test rewrites under tmp_path with a new size or timestamp is read again.
The limit: on a filesystem with coarse timestamps (one second on HFS+, ext3,
and some overlay or CI mounts), a same-size rewrite within one tick keeps the
key, and the old text is served. A test that rewrites a file in place within
one second must write it under a new name instead.

The default catalog page list (use_case_pages() with no argument) is computed
once per process and assumes the catalog does not gain or lose pages during a
session; pass a catalog path to list pages under a tree a test builds.
"""

from __future__ import annotations

import contextlib
import copy
import functools
import io
import json
import os
import pathlib
import shutil

import pytest
import yaml

from tools.bplint import cli
from tools.bplint.ideas import is_idea
from tools.bplint.loader import split_front_matter
from tools.site.export_explorer import SKIPPED_DOMAINS

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
FIXTURES = REPO_ROOT / "tools/tests/fixtures"
FIXED_TODAY = "2026-11-07"
CATALOG = REPO_ROOT / "catalog"


def _stat_key(path) -> tuple:
    p = pathlib.Path(path).resolve()
    st = p.stat()
    return (str(p), st.st_mtime_ns, st.st_ctime_ns, st.st_size, st.st_ino)


@functools.lru_cache(maxsize=None)
def _read_cached(key: tuple) -> str:
    return pathlib.Path(key[0]).read_text(encoding="utf-8")


def read_page(path) -> str:
    """The file's UTF-8 text, read once per process while the file is unchanged."""
    return _read_cached(_stat_key(path))


@functools.lru_cache(maxsize=None)
def _parts_cached(key: tuple):
    return split_front_matter(_read_cached(key))


def page_parts(path):
    """split_front_matter(read_page(path)): (front matter copy, body, offset).

    The front matter is a deep copy, so a test that mutates it cannot leak
    into another test. Parse errors are raised (and not cached) as before.
    """
    fm, text, offset = _parts_cached(_stat_key(path))
    return copy.deepcopy(fm), text, offset


@functools.lru_cache(maxsize=None)
def _catalog_fm_cached(key: tuple) -> dict:
    text = _read_cached(key)
    if not text.startswith("---"):
        return {}
    return yaml.safe_load(text.split("---", 2)[1]) or {}


def _catalog_fm(path: pathlib.Path) -> dict:
    return copy.deepcopy(_catalog_fm_cached(_stat_key(path)))


def use_case_pages(catalog: pathlib.Path = CATALOG) -> list[pathlib.Path]:
    """Every use-case page under catalog/*/*/, ideas included, demo skipped, sorted."""
    if catalog == CATALOG:
        return list(_default_use_case_pages())
    return _use_case_pages(catalog)


@functools.lru_cache(maxsize=1)
def _default_use_case_pages() -> tuple[pathlib.Path, ...]:
    """Computed once per process: the catalog is assumed fixed during a session."""
    return tuple(_use_case_pages(CATALOG))


def _use_case_pages(catalog: pathlib.Path) -> list[pathlib.Path]:
    out = []
    for path in sorted(catalog.glob("*/*/README.md")):
        fm = _catalog_fm(path)
        if fm.get("type") == "use-case" and fm.get("domain") not in SKIPPED_DOMAINS:
            out.append(path)
    return out


def front_page_pages(catalog: pathlib.Path = CATALOG) -> list[pathlib.Path]:
    """Use-case pages on the front page: not ideas, not demo (the shared is_idea rule)."""
    return [p for p in use_case_pages(catalog) if not is_idea(_catalog_fm(p))]


def idea_pages(catalog: pathlib.Path = CATALOG) -> list[pathlib.Path]:
    """Use-case pages that carry the idea object (the shared is_idea rule)."""
    return [p for p in use_case_pages(catalog) if is_idea(_catalog_fm(p))]


def run_bplint(
    *paths,
    today=FIXED_TODAY,
    config=FIXTURES / "config.yaml",
    extra=(),
):
    """Run bplint in-process and return (returncode, findings_list).

    Same argv as `python -m tools.bplint --config <cfg> --today <d> --format json
    *extra *paths` run from the repo root: relative paths are made absolute
    against REPO_ROOT, stdout and stderr are captured, and SystemExit (argparse)
    becomes the return code. tools/tests/test_cli.py still runs the real process.
    """

    def _abs(arg):
        s = str(arg)
        if s.startswith("-"):
            return s
        p = pathlib.Path(s)
        return str(p if p.is_absolute() else REPO_ROOT / p)

    argv = [
        "--config",
        _abs(config),
        "--today",
        today,
        "--format",
        "json",
        *map(str, extra),
        *map(_abs, paths),
    ]
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            rc = cli.main(argv)
        except SystemExit as exc:
            rc = exc.code if isinstance(exc.code, int) else (0 if exc.code is None else 2)
    text = out.getvalue().strip()
    findings = json.loads(text) if text else []
    return rc, findings


def vale_or_skip():
    """Return the vale binary path; skip if missing, or fail when REQUIRE_VALE=1."""
    vale = shutil.which("vale")
    if vale is None:
        if os.environ.get("REQUIRE_VALE") == "1":
            pytest.fail("vale not found on PATH and REQUIRE_VALE=1")
        pytest.skip("vale not installed")
    return vale


@pytest.fixture
def bplint():
    return run_bplint


@pytest.fixture
def vale_bin():
    return vale_or_skip()


EXPLORER_DIST = REPO_ROOT / "explorer/dist"
SITE_DIR = REPO_ROOT / "site"


@pytest.fixture
def explorer_dist():
    """Built explorer output; fails (never skips) when the build is missing."""
    if not EXPLORER_DIST.is_dir():
        pytest.fail("explorer/dist is missing: run make explorer first")
    return EXPLORER_DIST


@pytest.fixture
def site_dir():
    """Built docs site; fails (never skips) when the build is missing."""
    if not SITE_DIR.is_dir():
        pytest.fail("site/ is missing: run make site first")
    return SITE_DIR


def pdf_or_skip():
    """Skip unless REQUIRE_PDF=1; with it, fail when WeasyPrint or Pango cannot load.

    Only the Pages workflow (and make test-pdf) sets REQUIRE_PDF=1, so lint skips
    the PDF even on a runner where WeasyPrint happens to import.
    """
    if os.environ.get("REQUIRE_PDF") != "1":
        pytest.skip("PDF tests run only with REQUIRE_PDF=1 (make test-pdf, Pages workflow)")
    try:
        import weasyprint  # noqa: F401  (loads Pango through cffi)
    except (ImportError, OSError) as exc:
        pytest.fail(f"WeasyPrint cannot load ({exc}) and REQUIRE_PDF=1")


@pytest.fixture(autouse=True)
def _pdf_gate(request):
    """Every test marked pdf skips unless REQUIRE_PDF=1."""
    if request.node.get_closest_marker("pdf") is not None:
        pdf_or_skip()
