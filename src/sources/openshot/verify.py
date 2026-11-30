#!/usr/bin/env python3
"""
Verify — OpenShot user guide output looks sane.

On top of the standard checks: every relative `*.md` link and every
`#anchor` into a mirrored page must resolve (refresh turns :ref:/:doc: into
local links with <a id> anchors; this catches the converter going stale), no
page may still contain reStructuredText directives or Sphinx roles, every code
fence must be closed, and the page about OpenShot's command line for AI agents
must be present.
"""

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # make `common` importable

from common import paths, verify as cverify                   # noqa: E402

NAME = Path(__file__).resolve().parent.name

MIN_PAGES = 25                          # currently 28 (front page + 27 toctree pages)
REQUIRED_SECTIONS = ["index.md", "introduction.md", "timeline.md", "agent-cli.md"]
NAV_REFS = ["index.rst"]

_LINK_RE = re.compile(r"\]\(([^)\s]*)\)")
_KEEP_LINK_RE = re.compile(r"^(?:https?:|mailto:|/)")
_RST_LEFTOVER_RE = re.compile(r"^\s*\.\. [\w-]+::|:(?:ref|doc|guilabel|kbd|menuselection):`", re.M)
MAX_PROBLEMS = 10


def check_links_and_markup(docs_dir) -> list:
    root = Path(docs_dir)
    pages = list(cverify.iter_pages(root))
    ids = {p.name: set(re.findall(r'<a id="([^"]+)"></a>', p.read_text(encoding="utf-8"))) for p in pages}
    problems = []
    for page in pages:
        text = page.read_text(encoding="utf-8", errors="replace")
        for target in _LINK_RE.findall(text):
            if _KEEP_LINK_RE.match(target):
                continue
            path, _, anchor = target.partition("#")
            if path and not path.lower().endswith(".md"):
                continue
            dest = page.parent / path if path else page
            if path and not dest.is_file():
                problems.append(f"{page.name}: broken link -> {target}")
            elif anchor and anchor not in ids.get(dest.name, set()):
                problems.append(f"{page.name}: missing anchor -> {target}")
        if _RST_LEFTOVER_RE.search(text):
            problems.append(f"{page.name}: unconverted reStructuredText markup")
        if len(re.findall(r"^\s*```", text, re.M)) % 2:
            problems.append(f"{page.name}: unclosed code fence")
    if len(problems) > MAX_PROBLEMS:
        extra = len(problems) - MAX_PROBLEMS
        problems = problems[:MAX_PROBLEMS] + [f"… and {extra} more"]
    return problems


def verify() -> list:
    docs_dir = paths.docs_dir(NAME)
    problems = cverify.run(
        NAME, docs_dir,
        min_pages=MIN_PAGES,
        required_sections=REQUIRED_SECTIONS,
        nav_refs=NAV_REFS,
    )
    if docs_dir.is_dir():
        problems += check_links_and_markup(docs_dir)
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
