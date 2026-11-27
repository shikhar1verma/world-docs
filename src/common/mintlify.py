"""
Helpers for Mintlify-built doc sites: the docs.json navigation schema, its
redirect rules, and the absolute links Mintlify's ``.md`` page twins use.

  iter_slugs(entries)         every page slug in a nav subtree, in sidebar order
  compile_redirects(rules)    docs.json "redirects" -> matchers (first match wins)
  follow(path, known, rules)  where a site path lands: a known page slug (trying
                              "<path>/index" too), following redirects
  link_re(site)               regex for Markdown links pointing at ``site``
  site_path(url, site)        '<site>/a/b.md?q#x' -> ('/a/b', 'x')

Pure data/text transforms — no HTTP, no filesystem.
"""

from __future__ import annotations

import re


def iter_slugs(entries):
    """Yield every page slug in a Mintlify nav subtree (pages / groups), in order."""
    for e in entries:
        if isinstance(e, str):
            yield e
        elif isinstance(e, dict):
            yield from iter_slugs(e.get("pages", []))
            yield from iter_slugs(e.get("groups", []))


# ---------------------------------------------------------------------------
# Redirects — Next.js-style patterns: literal segments, :param, :param*
# ---------------------------------------------------------------------------

def _compile_source(source: str):
    rx = ""
    for part in source.strip("/").split("/"):
        if part.startswith(":") and part.endswith("*"):
            rx += rf"(?:/(?P<{part[1:-1]}>.*))?"
        elif part.startswith(":"):
            rx += rf"/(?P<{part[1:]}>[^/]+)"
        elif part:
            rx += "/" + re.escape(part)
    return re.compile(rf"\A{rx}/?\Z")


def compile_redirects(rules) -> list:
    """docs.json ``redirects`` -> ``[(compiled source, destination), …]`` in order."""
    out = []
    for r in rules or []:
        src, dest = r.get("source"), r.get("destination")
        if not (isinstance(src, str) and isinstance(dest, str)):
            continue
        try:
            out.append((_compile_source(src), dest))
        except re.error:                    # a param name Python can't capture
            continue
    return out


def _substitute(dest: str, groups: dict) -> str:
    out = re.sub(r":(\w+)\*?", lambda m: groups.get(m.group(1)) or "", dest)
    return "/" + re.sub(r"/{2,}", "/", out).strip("/")


def follow(path: str, known, rules, max_hops: int = 8):
    """
    Resolve a site path (e.g. ``/connectors/x``) the way the live site would.

    Returns ``(slug, final_path)``: ``slug`` is the entry of ``known`` the path
    lands on (``<path>`` or ``<path>/index``) or ``None``; ``final_path`` is where
    redirect-following stopped. External redirect targets stop the walk.
    """
    for _ in range(max_hops + 1):
        key = path.strip("/")
        for cand in (key, f"{key}/index"):
            if cand in known:
                return cand, path
        for rx, dest in rules:
            m = rx.match(path)
            if m:
                if dest.startswith(("http://", "https://")):
                    return None, path
                path = _substitute(dest, m.groupdict())
                break
        else:
            return None, path
    return None, path


# ---------------------------------------------------------------------------
# Links
# ---------------------------------------------------------------------------

def link_re(site: str):
    """``](<site>/…)`` Markdown link targets: group 1 = URL, group 2 = optional title."""
    return re.compile(r"\]\((" + re.escape(site) + r"(?:/[^)\s]*)?)(\s+\"[^\"]*\")?\)")


def site_path(url: str, site: str):
    """Split a URL on ``site`` into ``(path, anchor)``, dropping the query and ``.md``."""
    path, _, anchor = url[len(site):].partition("#")
    path = path.partition("?")[0]
    if path.endswith(".md"):
        path = path[:-len(".md")]
    return path or "/", anchor
