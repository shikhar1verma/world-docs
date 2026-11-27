# openmetadata — extraction notes

How these docs are extracted and how to fix breakage. Output: `docs/openmetadata/`.

## Source
OpenMetadata docs at **https://docs.open-metadata.org**, a Mintlify site built
from the public repo **https://github.com/open-metadata/docs-om** (`docs.json`
plus one folder per version: `v2.0.x/`, `v2.1.x/`, `v2.2.x-SNAPSHOT/`).

The `docs/` folder of the main **open-metadata/OpenMetadata** repo is *not*
this site. It holds internal design docs, ADRs and plans.

Extraction is HTTP-based. The sidebar comes from `docs.json`. The page text
comes from the live site's rendered `.md` twins, because the repo's raw MDX
pulls much of its content from shared snippets
(`import X from '/snippets/…'`) that only Mintlify's build inlines. For
example, the Snowflake connector page is 18.6 KB of raw MDX but 32.9 KB
rendered.

## Version
The site serves several versions (today: v2.1.x, which is latest, plus v2.0.x
and v2.2.x-SNAPSHOT). By default the mirror follows upstream's "latest": the
version named by docs.json's `/latest/:slug*` redirect, falling back to the
first listed version. To pin a version, set `VERSION = "v2.0.x"` in
`fetch.py`. The mirrored version is recorded in `docs/openmetadata/nav.json`.

## Fetch (`fetch.py`)
1. GET `docs.json` from raw.githubusercontent.com (docs-om `main`, the branch
   Mintlify deploys from).
2. Pick the version and flatten its `tabs[] → groups[] → pages[]` into slugs.
3. Download `https://docs.open-metadata.org/<slug>.md` for each slug (8 in
   parallel, non-404 failures retried once) into `._temp/openmetadata/pages/`.
4. Scan those pages for links to `/<version>/…` pages that the sidebar does not
   list (after following redirects and trying `<path>/index`). The site serves
   these *unlisted* pages: per-IdP SSO setup for Docker/Kubernetes, notification
   templates, the Spark profiler engine, and so on. Download them, and repeat
   until no new ones appear (about 44 pages in 3 rounds today).
5. Write `._temp/openmetadata/nav.json` as `{version, site, source, tabs, unlisted}`.

## Ordering & layout (`refresh.py`)
- Each tab becomes an `NN-<tab>/` folder, each group or nested group an
  `NN-<group>/` folder, and each page an `NN-<leaf>.md` file. Pages and groups
  share one numbering sequence per folder, as in the sidebar. A leaf named
  `index` takes its parent's name (`…/preferences/index` → `NN-preferences.md`).
- Unlisted pages go to `_unlisted/<URL path without the version>.md`.
- `nav.json` is copied to the docs root as the ordering reference.

Each page is the rendered twin with two changes:
- **Mintlify chrome is removed:** the leading "Documentation Index" banner
  (which tells agents to fetch the online llms.txt) and the trailing "hosted
  on Mintlify" line.
- **Links are made local:** links to docs.open-metadata.org pages that are in
  the mirror become relative links to the local files. Unversioned URLs
  (`/connectors/…`) and renamed URLs are first resolved through docs.json's
  redirects (`common/mintlify.py: follow()`), the same way the live site
  redirects them. Images, other versions' pages and external links stay
  absolute.

## Fragile points
- **docs.json:** its URL and branch (`DOCS_JSON_URL` in `fetch.py`) and its
  schema (`navigation.versions[].tabs[]` with `pages`/`groups`, groups as
  `{group, pages}`).
- **The `/latest/:slug*` redirect** that names the current version.
- **The `.md` twin convention** (`https://docs.open-metadata.org/<slug>.md`),
  a Mintlify feature.
- **The banner and footer text** matched by `_HEADER_RE`/`_FOOTER_RE` in
  `refresh.py`. If Mintlify rewords them, they simply stay in the pages,
  which is harmless.

## If it breaks
- `docs.json has no navigation.versions[]` or `no pages found under version …`:
  open `._temp/openmetadata/docs.json`, then update `pick_version()` and
  `build_plan()` (and `mintlify.iter_slugs()` if needed) for the new shape.
- Many `HTTP 404` during download: the `.md` twin convention or `SITE`
  changed. Check with `curl -sI https://docs.open-metadata.org/v2.1.x/quick-start.md`.
- `… pages missing from ._temp/… keeping the previous docs/openmetadata/`:
  a network or site outage. Re-run `wd refresh openmetadata`.
- `WARNING: no usable /latest/ redirect`: upstream changed how it marks the
  default version. Set `VERSION`, or update `latest_version()`.
- `broken link -> …` from verify: `rewrite_links()` produced a path that does
  not exist.

## Verify (`verify.py`)
Checks for at least 800 pages (about 1144 today), the `quickstart`,
`deployment` and `connectors` sections, `nav.json`, and no empty or HTML-error
pages. It also checks that at most 1% of the pages listed in nav.json are
missing on disk, and that every relative `.md` link resolves to a mirrored
file. Run `wd verify openmetadata`.
