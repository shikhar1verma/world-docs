#!/usr/bin/env python3
"""
Verify — OpenMetadata docs output looks sane.

On top of the standard checks:
  * completeness: the pages on disk must match what nav.json lists, sidebar
    plus unlisted (within a small tolerance), which catches a partially failed
    fetch that still clears MIN_PAGES;
  * links: every relative `*.md` link must resolve to a mirrored file. Refresh
    rewrites links to docs.open-metadata.org pages into local paths, and this
    is the detector for that rewrite going wrong.
"""

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # make `common` importable

from common import mintlify, paths, verify as cverify         # noqa: E402

NAME = Path(__file__).resolve().parent.name

MIN_PAGES = 800                        # currently ~1100 (v2.1.x)
REQUIRED_SECTIONS = ["quickstart", "deployment", "connectors"]
NAV_REFS = ["nav.json"]
MAX_MISSING_FRACTION = 0.01            # tolerate a page or two lost to a transient error

_LINK_RE = re.compile(r"\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
_KEEP_LINK_RE = re.compile(r"^(?:[a-z][a-z0-9+.-]*:|#|/)", re.IGNORECASE)
MAX_LINK_PROBLEMS = 10


def check_complete(docs_dir) -> list:
    """Pages on disk vs pages listed in the copied nav.json (sidebar + unlisted)."""
    nav_path = Path(docs_dir) / "nav.json"
    try:
        nav = json.loads(nav_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return [f"nav.json unreadable ({e})"] if nav_path.exists() else []
    expected = (sum(1 for _ in mintlify.iter_slugs(nav.get("tabs", [])))
                + len(nav.get("unlisted", [])))
    missing = expected - cverify.count_pages(docs_dir)
    if missing > MAX_MISSING_FRACTION * expected:
        return [f"{missing} of {expected} pages listed in nav.json are missing — "
                f"the fetch partially failed (re-run `wd refresh {NAME}`)"]
    return []


def check_links(docs_dir) -> list:
    """Every relative `*.md` link in the mirrored pages must point at a real file."""
    root = Path(docs_dir)
    broken = []
    for page in cverify.iter_pages(root):
        for target in _LINK_RE.findall(page.read_text(encoding="utf-8", errors="replace")):
            path = target.partition("#")[0]
            if _KEEP_LINK_RE.match(target) or not path.lower().endswith(".md"):
                continue
            if not (page.parent / path).is_file():
                broken.append(f"{page.relative_to(root)}: broken link -> {target}")
    if len(broken) > MAX_LINK_PROBLEMS:
        extra = len(broken) - MAX_LINK_PROBLEMS
        broken = broken[:MAX_LINK_PROBLEMS] + [f"… and {extra} more broken links"]
    return broken


def verify() -> list:
    docs_dir = paths.docs_dir(NAME)
    problems = cverify.run(
        NAME, docs_dir,
        min_pages=MIN_PAGES,
        required_sections=REQUIRED_SECTIONS,
        nav_refs=NAV_REFS,
    )
    if docs_dir.is_dir() and any(docs_dir.iterdir()):
        problems += check_complete(docs_dir)
        problems += check_links(docs_dir)
    return problems


def main() -> None:
    problems = verify()
    if problems:
        print(f"FAIL {NAME}:")
        for p in problems:
            print(f"  - {p}")
        sys.exit(1)
    print(f"PASS {NAME} ({cverify.count_pages(paths.docs_dir(NAME))} pages)")


if __name__ == "__main__":
    main()
