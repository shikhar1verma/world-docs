#!/usr/bin/env python3
"""
Fetch — OpenShot user guide → ._temp/openshot/.

The OpenShot Video Editor user guide (openshot.org/files/user-guide/) is built
with Sphinx from reStructuredText in the doc/ folder of the public
OpenShot/openshot-qt repo, so the "clone" step is a shallow git clone/pull of
its default branch (via common.gitsource). doc/index.rst holds the toctree that
gives the page order.

FRAGILE POINT: the repo URL and the doc/index.rst location. If upstream moves
them, patch the constants here (see this folder's README.md).
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # make `common` importable

from common import gitsource, paths                           # noqa: E402

NAME = Path(__file__).resolve().parent.name
TEMP = paths.temp_dir(NAME)
REPO_URL = "https://github.com/OpenShot/openshot-qt.git"
INDEX = TEMP / "doc" / "index.rst"


def fetch() -> None:
    gitsource.clone_or_pull(REPO_URL, TEMP, depth=1)
    if not INDEX.exists():
        raise FileNotFoundError(
            f"expected {INDEX} after clone — repo layout may have changed "
            f"(see src/sources/{NAME}/README.md)"
        )
    print(f"Done — openshot-qt repo ready at {TEMP}")


def main() -> None:
    fetch()


if __name__ == "__main__":
    main()
