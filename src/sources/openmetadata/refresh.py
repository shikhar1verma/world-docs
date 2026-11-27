#!/usr/bin/env python3
"""
Refresh — lay out fetched OpenMetadata pages under docs/openmetadata/.

Reads ._temp/openmetadata/nav.json (one version's tabs, from upstream's
docs.json) and mirrors the live sidebar: tabs, groups and nested groups become
NN- prefixed folders, pages become NN-<leaf>.md files.

  docs/openmetadata/
    01-home/
      01-index.md
    04-connectors/
      02-connector/
        02-database/
          48-snowflake/
            01-snowflake.md
    …
    _unlisted/        (pages the site serves but the sidebar omits, by URL path)
      deployment/security/okta/docker.md
    nav.json          (ordering reference: version, tabs, unlisted pages)

A page whose last slug segment is "index" is named after its parent folder
(.../preferences/index -> NN-preferences.md).

Each page is copied with two changes:
  * Mintlify's chrome is dropped: the "Documentation Index" banner that points
    agents back to the online llms.txt, and the "hosted on Mintlify" footer.
  * Links to docs.open-metadata.org pages that this mirror contains become
    relative links to the local files. Unversioned and renamed URLs are first
    resolved through upstream's docs.json redirects, as the live site does.
    Everything else (images, other versions, external sites) stays absolute.

FRAGILE POINT: the nav.json shape (tabs[].pages / tabs[].groups[], groups as
{group, pages}). An unrecognized entry raises before docs/openmetadata/ is
touched. See this folder's README.md.

Assumes fetch() has already populated ._temp/openmetadata/.
"""

from __future__ import annotations

import json
import posixpath
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # make `common` importable

from common import layout, mintlify, paths                    # noqa: E402

NAME = Path(__file__).resolve().parent.name
TEMP = paths.temp_dir(NAME)
PAGES = TEMP / "pages"
DOCS_JSON = TEMP / "docs.json"
NAV_JSON = TEMP / "nav.json"
DEST = paths.docs_dir(NAME)

SITE = "https://docs.open-metadata.org"
UNLISTED_DIR = "_unlisted"

# Refuse to replace the previous build if more than this share of pages is
# missing from the fetch cache (a failed or partial fetch).
MAX_MISSING_FRACTION = 0.10

_HEADER_RE = re.compile(r"\A> ## Documentation Index\n(?:>.*\n)*\s*")
_FOOTER_RE = re.compile(
    r"\s*This documentation is built and hosted on \[Mintlify\]\(https://mintlify\.com\)"
    r"[^\n]*\s*\Z")
_SITE_LINK_RE = mintlify.link_re(SITE)


# ---------------------------------------------------------------------------
# Plan
# ---------------------------------------------------------------------------

def _leaf(slug: str) -> str:
    """'a/b/snowflake' -> 'snowflake'; 'a/b/preferences/index' -> 'preferences'."""
    parts = slug.split("/")
    if parts[-1] == "index" and len(parts) > 2:
        return parts[-2]
    return parts[-1]


def build_plan(tabs, unlisted=(), version="") -> list:
    """
    Flatten the nav into an ordered [(dest_relpath, slug), …]. Pages and groups
    share one sequence per container, so the NN- prefixes follow the sidebar.
    Unlisted pages follow, under _unlisted/ at their URL path.
    """
    plan = []

    def walk(entries, prefix):
        width = max(2, len(str(len(entries))))
        for i, e in enumerate(entries, start=1):
            num = f"{i:0{width}d}"
            if isinstance(e, str):
                plan.append((f"{prefix}/{num}-{_leaf(e)}.md", e))
            elif isinstance(e, dict) and isinstance(e.get("group"), str):
                name = layout.slugify(e["group"]) or "group"
                walk(e.get("pages", []), f"{prefix}/{num}-{name}")
            else:
                raise ValueError(f"nav.json: unrecognized nav entry {e!r}")

    width = max(2, len(str(len(tabs))))
    for ti, tab in enumerate(tabs, start=1):
        if not isinstance(tab.get("tab"), str):
            raise ValueError(f"nav.json: unrecognized tab {tab!r}")
        name = layout.slugify(tab["tab"]) or "tab"
        walk(tab.get("pages", []) + tab.get("groups", []), f"{ti:0{width}d}-{name}")

    vprefix = f"{version}/"
    for slug in unlisted:
        rel = slug[len(vprefix):] if version and slug.startswith(vprefix) else slug
        plan.append((f"{UNLISTED_DIR}/{rel}.md", slug))
    return plan


def page_path(slug: str) -> Path:
    """Same mapping as fetch.page_path (kept in sync; sources load by path)."""
    *dirs, leaf = slug.split("/")
    return PAGES.joinpath(*dirs, leaf + ".md")


# ---------------------------------------------------------------------------
# Page transforms
# ---------------------------------------------------------------------------

def strip_chrome(text: str) -> str:
    text = _HEADER_RE.sub("", text, count=1)
    text = _FOOTER_RE.sub("", text, count=1)
    return text.rstrip("\n") + "\n"


def rewrite_links(text: str, dest: str, local: dict, rules) -> str:
    """Point links to mirrored docs.open-metadata.org pages at the local files."""
    here = posixpath.dirname(dest)

    def repl(m):
        path, anchor = mintlify.site_path(m.group(1), SITE)
        slug, _ = mintlify.follow(path, local, rules)
        if slug is None:
            return m.group(0)
        rel = posixpath.relpath(local[slug], here)
        return f"]({rel}{'#' + anchor if anchor else ''}{m.group(2) or ''})"

    return _SITE_LINK_RE.sub(repl, text)


def load_redirects(docs_json) -> list:
    try:
        config = json.loads(Path(docs_json).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        print("  WARNING: docs.json unreadable — unversioned links stay absolute")
        return []
    return mintlify.compile_redirects(config.get("redirects"))


# ---------------------------------------------------------------------------
# Refresh
# ---------------------------------------------------------------------------

def refresh() -> dict:
    if not NAV_JSON.exists():
        raise FileNotFoundError(f"{NAV_JSON} not found — run `wd fetch {NAME}` first.")
    nav = json.loads(NAV_JSON.read_text(encoding="utf-8"))
    tabs, unlisted = nav.get("tabs", []), nav.get("unlisted", [])
    plan = build_plan(tabs, unlisted, nav.get("version", ""))
    print(f"  version {nav.get('version')}: {len(tabs)} tabs, {len(plan)} pages to place "
          f"({len(unlisted)} unlisted)")
    if not plan:
        raise ValueError("nav.json lists no pages — refusing to wipe the previous build")

    missing = [slug for _, slug in plan if not page_path(slug).is_file()]
    if len(missing) > MAX_MISSING_FRACTION * len(plan):
        raise FileNotFoundError(
            f"{len(missing)} of {len(plan)} pages missing from {PAGES} — the fetch "
            f"failed; keeping the previous docs/{NAME}/ (re-run `wd refresh {NAME}`)")

    skip = set(missing)
    local = {}
    for dest, slug in plan:
        if slug not in skip:
            local.setdefault(slug, dest)             # first sidebar listing wins
    rules = load_redirects(DOCS_JSON)

    layout.clean_dir(DEST)
    written = 0
    for dest, slug in plan:
        if slug in skip:
            continue
        text = strip_chrome(page_path(slug).read_text(encoding="utf-8"))
        out = DEST / dest
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(rewrite_links(text, dest, local, rules), encoding="utf-8")
        written += 1
    layout.copy_refs(TEMP, DEST, ["nav.json"])

    print(f"Done — {written} pages written to {DEST}")
    if missing:
        print(f"  {len(missing)} pages in nav had no downloaded .md (skipped):")
        for slug in missing:
            print(f"    - {slug}")
    return {"written": written, "missing": missing}


def main() -> None:
    refresh()


if __name__ == "__main__":
    main()
