#!/usr/bin/env python3
"""
Refresh — convert the cloned OpenShot user guide to Markdown under docs/openshot/.

doc/index.rst's toctree is the page order of openshot.org/files/user-guide/.
Every listed page is converted from reStructuredText to Markdown by the small
standard-library converter in rst2md.py (this folder) and written as:

  docs/openshot/
    00-index.md                  (the guide's front page, with the table of contents)
    01-introduction.md
    …
    23-agent-cli.md              (OpenShot's command line for AI agents)
    …
    index.rst                    (the ordering reference, copied verbatim)

Pages are named NN-<slugified docname>.md in toctree order; doc files that the
toctree does not list (drafts, notes) are not mirrored, just as Sphinx does not
publish them. :ref: and :doc: links point to the local NN- files (with an
<a id> anchor per label); images become a line naming the image, linked to the
file in the upstream repo on the branch that was cloned.

FRAGILE POINT: the toctree in doc/index.rst and the converter in rst2md.py. If
upstream changes the toctree's shape, build_plan() raises before docs/openshot/
is touched, so the last good build survives. See this folder's README.md.

Assumes fetch() has already cloned the repo into ._temp/openshot/.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))                       # make `common` importable
sys.path.insert(0, str(HERE))                                  # this source's rst2md

from common import layout, paths                               # noqa: E402
import rst2md                                                  # noqa: E402

NAME = HERE.name
TEMP = paths.temp_dir(NAME)
DOC = TEMP / "doc"
INDEX = DOC / "index.rst"
DEST = paths.docs_dir(NAME)
GITHUB = "https://github.com/OpenShot/openshot-qt/blob"


def toctree(index_text: str) -> list:
    """Doc names listed by the first toctree directive of index.rst, in order."""
    lines = index_text.split("\n")
    for i, line in enumerate(lines):
        if re.match(r"^\.\.\s+toctree::", line.strip()):
            names = []
            for x in lines[i + 1:]:
                if x.strip() and not x.startswith((" ", "\t")):
                    break
                s = x.strip()
                if not s or s.startswith(":"):
                    continue
                m = re.match(r"^.*?<([^>]+)>$", s)
                names.append((m.group(1) if m else s).strip())
            if not names:
                raise ValueError("index.rst: the toctree lists no pages")
            return names
    raise ValueError("index.rst: no toctree found")


def build_plan(names: list) -> list:
    """[(dest_relpath, docname)] — the front page first, then the toctree pages."""
    plan = [("00-index.md", "index")]
    plan += [(f"{i:02d}-{layout.slugify(n)}.md", n) for i, n in enumerate(names, start=1)]
    return plan


def branch() -> str:
    r = subprocess.run(["git", "-C", str(TEMP), "rev-parse", "--abbrev-ref", "HEAD"],
                       capture_output=True, text=True)
    return r.stdout.strip() or "develop"


def refresh() -> dict:
    if not INDEX.exists():
        raise FileNotFoundError(f"{INDEX} not found — run `wd fetch {NAME}` first.")
    names = toctree(INDEX.read_text(encoding="utf-8"))
    plan = build_plan(names)
    missing = [n for _, n in plan if not (DOC / f"{n}.rst").is_file()]
    if missing:
        raise FileNotFoundError(f"toctree lists {len(missing)} page(s) not found in doc/: {', '.join(missing)}")
    print(f"  index.rst toctree: {len(names)} pages (+ the front page)")

    texts = {n: (DOC / f"{n}.rst").read_text(encoding="utf-8") for _, n in plan}
    docs = {n: (dest, rst2md.page_title(texts[n]) or n) for dest, n in plan}
    labels = {}
    for dest, n in plan:
        for label, title in rst2md.collect_labels(texts[n]):
            labels.setdefault(label, (dest, title))
    ctx = rst2md.Context(labels=labels, docs=docs, image_base=f"{GITHUB}/{branch()}/doc/")

    layout.clean_dir(DEST)
    for dest, n in plan:
        ctx.page = dest
        (DEST / dest).write_text(rst2md.to_markdown(texts[n], ctx), encoding="utf-8")
    shutil.copy2(INDEX, DEST / INDEX.name)                    # ordering reference

    print(f"Done — {len(plan)} pages written to {DEST}")
    return {"written": len(plan), "missing": []}


def main() -> None:
    refresh()


if __name__ == "__main__":
    main()
