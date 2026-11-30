# openshot — extraction notes

How these docs are extracted and how to fix breakage. Output: `docs/openshot/`.

## Source
The OpenShot Video Editor user guide, published at
**https://www.openshot.org/files/user-guide/**, is built with Sphinx from
reStructuredText in the `doc/` folder of the public repo
**https://github.com/OpenShot/openshot-qt**. `doc/index.rst` holds the toctree
that gives the page order. Git extraction, upstream's default branch (`develop`).

## Fetch (`fetch.py`)
Shallow `git clone --depth=1` (or `git pull --ff-only` on later runs) into
`._temp/openshot/`, via `common/gitsource.py`. Fails fast if `doc/index.rst` is
missing after the clone. The clone is the whole repo (about 440 MB with its
images and translations); only `doc/*.rst` is read.

## Ordering & layout (`refresh.py`)
`toctree()` reads the first `.. toctree::` of `doc/index.rst`. The front page
becomes `00-index.md`, each listed page `NN-<slugified docname>.md` in toctree
order (`23-agent-cli.md` is the command line for AI agents). Files in `doc/`
that the toctree does not list (drafts, verification notes, `README.md`) are not
published by Sphinx and are not mirrored. `index.rst` is copied to the docs root
as the ordering reference.

## Conversion (`rst2md.py`, standard library only)
The pages are reStructuredText, so each is converted to Markdown:
- section titles (levels in order of first use) → `#` headings;
- paragraphs, bullet and enumerated lists, definition lists, field lists,
  line blocks, block quotes;
- literal blocks (`::`) and `code-block` → fenced code;
- simple tables, grid tables, `table::` and `list-table::` → pipe tables;
- admonitions (note, tip, warning, important, seealso, …) → `> **Note:**` quotes;
- `container` → its content; the index's `toctree` → a list of links;
- `:ref:` / `:doc:` → links to the local `NN-` files, with an `<a id>` anchor
  at every `.. _label:`;
- `:guilabel:` and `:menuselection:` → **bold**, `:kbd:` → `code`;
- `` `text <url>`_ `` and named targets → Markdown links; comments are dropped.

**What the conversion loses:**
- the pictures themselves: each image, figure and icon substitution becomes a
  line naming it, linked to its file in the upstream repo;
- image size and alignment, and table column widths;
- cells that span several rows or columns in grid tables (their text is kept,
  the span is not);
- directives that only change output (`raw`, `index`, `contents`): dropped; any
  other unknown directive keeps its text under a one-line `*[name]*` marker.

## FRAGILE POINT
The toctree in `doc/index.rst`, and new reStructuredText constructs that
`rst2md.py` does not know. `verify.py` fails on unconverted directives or roles,
on unclosed code fences, and on any local link or `#anchor` that does not
resolve. Patch `rst2md.py`, then `wd refresh openshot` and `wd verify openshot`.
