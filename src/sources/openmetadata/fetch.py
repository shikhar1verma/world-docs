#!/usr/bin/env python3
"""
Fetch — OpenMetadata docs (docs.open-metadata.org) → ._temp/openmetadata/.

docs.open-metadata.org is a Mintlify site built from the public
open-metadata/docs-om repo. (The docs/ folder in the main OpenMetadata repo
holds internal design notes, not this site.) Extraction is a hybrid:

  1. Download upstream's navigation, docs-om/docs.json, from GitHub. It lists
     every sidebar page of every version, in order, and its redirects name the
     version the site treats as "latest".
  2. Pick the version to mirror (latest, unless VERSION pins one).
  3. Download each page's rendered Markdown twin from the live site
     (https://docs.open-metadata.org/<slug>.md), in parallel. The twins have
     Mintlify snippets and components already inlined; the repo's raw MDX
     does not.
  4. Follow links from those pages to pages the site serves but leaves out of
     the sidebar (per-IdP SSO setup, notification templates, …) and download
     them too, until no new ones turn up.
  5. Write ._temp/openmetadata/nav.json: the version, its tabs (the ordering
     reference) and the unlisted pages found in step 4.

FRAGILE POINT: the docs.json URL and schema (navigation.versions[].tabs[]
.groups[].pages[]), the "/latest/:slug*" redirect that names the current
version, and the `<slug>.md` twin URL convention. See this folder's README.md.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # make `common` importable

from common import http, layout, mintlify, paths              # noqa: E402

NAME = Path(__file__).resolve().parent.name
TEMP = paths.temp_dir(NAME)
PAGES = TEMP / "pages"
DOCS_JSON = TEMP / "docs.json"
NAV_JSON = TEMP / "nav.json"

SITE = "https://docs.open-metadata.org"
DOCS_JSON_URL = "https://raw.githubusercontent.com/open-metadata/docs-om/main/docs.json"
USER_AGENT = "world-docs-openmetadata-fetch/1.0"

# None mirrors whatever version upstream currently calls "latest". Set a version
# label from docs.json (e.g. "v2.0.x") to pin an older or newer one instead.
VERSION = None

MAX_DISCOVERY_ROUNDS = 6               # unlisted pages linking to unlisted pages


# ---------------------------------------------------------------------------
# docs.json helpers
# ---------------------------------------------------------------------------

def latest_version(config: dict) -> str | None:
    """The version that upstream's "/latest/:slug*" redirect points at, if any."""
    for rule in config.get("redirects", []):
        if rule.get("source") == "/latest/:slug*":
            dest = rule.get("destination", "").strip("/").split("/")
            return dest[0] if dest and dest[0] else None
    return None


def pick_version(config: dict) -> dict:
    """Return the navigation.versions[] entry to mirror."""
    versions = config.get("navigation", {}).get("versions", [])
    if not versions:
        raise RuntimeError(
            "docs.json has no navigation.versions[] — the schema changed "
            f"(see src/sources/{NAME}/README.md)")
    by_label = {v.get("version"): v for v in versions}
    if VERSION is not None:
        if VERSION not in by_label:
            raise RuntimeError(f"VERSION {VERSION!r} is not in docs.json "
                               f"(available: {', '.join(map(str, by_label))})")
        return by_label[VERSION]
    latest = latest_version(config)
    if latest in by_label:
        return by_label[latest]
    print(f"  WARNING: no usable /latest/ redirect (got {latest!r}); "
          f"using the first listed version")
    return versions[0]


def page_path(slug: str) -> Path:
    """._temp cache path for a slug. Appends ".md" rather than using with_suffix(),
    which would turn release slugs like "1.10-release" into "1.md"."""
    *dirs, leaf = slug.split("/")
    return PAGES.joinpath(*dirs, leaf + ".md")


# ---------------------------------------------------------------------------
# Download + discovery
# ---------------------------------------------------------------------------

def download(slugs) -> list:
    """Download each slug's .md twin; retry non-404 failures once. Returns failures."""
    def run(batch):
        return http.download_slugs(batch, url_for=lambda s: f"{SITE}/{s}.md",
                                   dest_for=page_path, user_agent=USER_AGENT)[1]

    failures = run(slugs)
    retry = [s for s, why in failures if why != "HTTP 404"]
    if retry:
        print(f"  retrying {len(retry)} failed pages …")
        failures = [f for f in failures if f[1] == "HTTP 404"] + run(retry)
    return failures


def discover_unlisted(slugs, version: str, rules) -> list:
    """
    Pages under /<version>/ that downloaded pages link to but the sidebar does
    not list (after following redirects and trying "<path>/index"). Downloads
    them, then repeats on their own links. Returns the slugs fetched.
    """
    known = set(slugs)
    link_re = mintlify.link_re(SITE)
    prefix = f"/{version}/"
    unlisted, frontier = [], list(slugs)
    for _ in range(MAX_DISCOVERY_ROUNDS):
        found = set()
        for slug in frontier:
            text = page_path(slug).read_text(encoding="utf-8")
            for m in link_re.finditer(text):
                hit, final = mintlify.follow(mintlify.site_path(m.group(1), SITE)[0],
                                             known, rules)
                if hit is None and final.startswith(prefix):
                    found.add(final.strip("/"))
        found -= known
        if not found:
            break
        batch = sorted(found)
        print(f"  {len(batch)} unlisted pages linked — downloading …")
        download(batch)
        known.update(batch)                          # never re-try dead links
        frontier = [s for s in batch if page_path(s).is_file()]
        unlisted += frontier
    return sorted(unlisted)


# ---------------------------------------------------------------------------
# Fetch
# ---------------------------------------------------------------------------

def fetch() -> None:
    print(f"Fetching navigation: {DOCS_JSON_URL}")
    raw = http.get(DOCS_JSON_URL, user_agent=USER_AGENT)
    config = json.loads(raw)
    ver = pick_version(config)
    version, tabs = ver["version"], ver.get("tabs", [])
    slugs = list(dict.fromkeys(mintlify.iter_slugs(tabs)))   # dedupe, keep order
    print(f"  version {version}: {len(tabs)} tabs, {len(slugs)} sidebar pages")
    if not slugs:
        raise RuntimeError(f"no pages found under version {version!r} in docs.json "
                           f"(see src/sources/{NAME}/README.md)")

    layout.clean_dir(PAGES)                          # also (re)creates TEMP
    NAV_JSON.unlink(missing_ok=True)                 # written last, once complete
    DOCS_JSON.write_text(raw, encoding="utf-8")      # kept for its redirects

    print(f"Downloading {len(slugs)} pages (.md) …")
    failures = download(slugs)
    print(f"  {len(slugs) - len(failures)}/{len(slugs)} sidebar pages downloaded")

    print("Following links to unlisted pages …")
    rules = mintlify.compile_redirects(config.get("redirects"))
    have = [s for s in slugs if page_path(s).is_file()]
    unlisted = discover_unlisted(have, version, rules)
    print(f"  {len(unlisted)} unlisted pages downloaded")

    NAV_JSON.write_text(json.dumps(
        {"version": version, "site": SITE, "source": DOCS_JSON_URL,
         "tabs": tabs, "unlisted": unlisted},
        indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Done — {len(have) + len(unlisted)} pages in {PAGES}")
    if failures:
        print(f"  {len(failures)} sidebar pages failed (refresh skips them; "
              f"verify flags gaps)")


def main() -> None:
    fetch()


if __name__ == "__main__":
    main()
