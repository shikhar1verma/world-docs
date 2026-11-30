"""
A small reStructuredText -> Markdown converter for the OpenShot user guide
(Sphinx sources). Standard library only. It aims at readable and complete
Markdown, not at a faithful Sphinx rendering.

Handled:
  * section titles (underlined, optionally overlined; levels in order of first
    use, as docutils assigns them) -> #, ##, ...
  * paragraphs, bullet and enumerated lists (``#.`` too), nested by indentation
  * literal blocks (``::``) and ``code-block`` / ``code`` / ``sourcecode`` -> fenced code
  * simple tables and grid tables, ``table::`` and ``list-table::`` -> pipe tables
  * admonitions (note, tip, warning, important, seealso, ...) -> > **Note:** quotes
  * ``image`` / ``figure`` -> a line naming the image, linked to its upstream file;
    image substitutions (``|name|``) the same way
  * ``container`` -> its content; ``toctree`` -> a list of links (index page)
  * definition lists -> **term** + text; field lists -> **field:** value;
    line blocks (``| ``) -> lines with hard breaks; block quotes -> > quotes
  * labels (``.. _name:``) -> <a id="name"></a> anchors
  * inline: ``code``, **bold**, *emphasis*, `default role` (as emphasis),
    `text <url>`_ links, named targets (`text`_ + ``.. _text: url``),
    :ref:, :doc:, :guilabel:, :menuselection:, :kbd:, :file:, :command:, ...
  * comments are dropped

Not kept (the "losses"): image pictures themselves (only named and linked),
image width/align/scale options, table column widths, cells spanning several
columns or rows in grid tables (their text is kept, the span is not), raw
HTML or other output-only directives, and any directive not listed above,
whose body is kept as plain text under a one-line marker.
"""

from __future__ import annotations

import re

ADMONITIONS = {"note": "Note", "tip": "Tip", "warning": "Warning", "important": "Important",
               "seealso": "See also", "attention": "Attention", "caution": "Caution",
               "danger": "Danger", "error": "Error", "hint": "Hint", "admonition": None,
               "versionadded": "New in version", "versionchanged": "Changed in version",
               "deprecated": "Deprecated since version"}
CODE_DIRECTIVES = {"code-block", "code", "sourcecode", "highlight"}
UNDERLINE_CHARS = set("=-~^\"'`#*+_:.<>")

_DIRECTIVE_RE = re.compile(r"^\.\.\s+([A-Za-z][\w:-]*)::\s*(.*)$")
_SUBST_DEF_RE = re.compile(r"^\.\.\s+\|([^|]+)\|\s+([\w-]+)::\s*(.*)$")
_LABEL_RE = re.compile(r"^\.\.\s+_([^:]+):\s*$")
_TARGET_RE = re.compile(r"^\.\.\s+_([^:]+):\s+(\S+)\s*$")
_BULLET_RE = re.compile(r"^([-*+•])(\s+)(.*)$")
_ENUM_RE = re.compile(r"^(\d+[.)]|#[.)]|\(\d+\)|[a-zA-Z][.)])(\s+)(.*)$")
_FIELD_RE = re.compile(r"^:([^:]+):\s*(.*)$")
_SIMPLE_BORDER_RE = re.compile(r"^=+(\s+=+)+\s*$|^=+\s*$")
_GRID_BORDER_RE = re.compile(r"^\+([-=]+\+)+\s*$")


def indent_of(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def dedent(lines: list[str]) -> list[str]:
    ind = min((indent_of(x) for x in lines if x.strip()), default=0)
    return [x[ind:] if x.strip() else "" for x in lines]


def is_underline(line: str, title: str) -> bool:
    s = line.rstrip()
    return (len(s) >= 2 and len(set(s)) == 1 and s[0] in UNDERLINE_CHARS
            and len(s) >= len(title.rstrip()) - 1 and not line.startswith(" "))


class Context:
    """What one page needs from the whole set: labels, page titles, targets, image base URL."""

    def __init__(self, labels=None, docs=None, image_base="", page_of=None):
        self.labels = labels or {}        # label -> (dest page, title)
        self.docs = docs or {}            # docname -> (dest page, title)
        self.image_base = image_base      # URL prefix for doc/ files
        self.page = ""                    # the dest of the page being converted
        self.targets = {}                 # named hyperlink targets of this page
        self.substs = {}                  # |name| -> markdown


# ---------------------------------------------------------------------------
# Inline markup
# ---------------------------------------------------------------------------

def _rel(ctx: Context, dest: str) -> str:
    return "" if dest == ctx.page else dest


def inline(text: str, ctx: Context) -> str:
    out = []
    # protect inline literals first
    parts = re.split(r"(``.+?``)", text)
    for i, p in enumerate(parts):
        if i % 2:
            out.append("`" + p[2:-2] + "`")
        else:
            out.append(_inline_rest(p, ctx))
    return "".join(out)


def _ref(m, ctx):
    body = m.group(1)
    mm = re.match(r"^(.*?)\s*<([^>]+)>$", body, re.S)
    text, label = (mm.group(1), mm.group(2)) if mm else (None, body)
    key = label.strip().lower()
    if key in ctx.labels:
        dest, title = ctx.labels[key]
        return f"[{text or title}]({_rel(ctx, dest)}#{key})"
    return f"*{text or label}*"


def _doc(m, ctx):
    body = m.group(1)
    mm = re.match(r"^(.*?)\s*<([^>]+)>$", body, re.S)
    text, name = (mm.group(1), mm.group(2)) if mm else (None, body)
    name = name.strip().lstrip("/")
    if name in ctx.docs:
        dest, title = ctx.docs[name]
        return f"[{text or title}]({_rel(ctx, dest)})"
    return f"*{text or name}*"


def _inline_rest(t: str, ctx: Context) -> str:
    t = re.sub(r":ref:`([^`]+)`", lambda m: _ref(m, ctx), t)
    t = re.sub(r":doc:`([^`]+)`", lambda m: _doc(m, ctx), t)
    t = re.sub(r":menuselection:`([^`]+)`", lambda m: "**" + m.group(1).replace("-->", "→") + "**", t)
    t = re.sub(r":guilabel:`([^`]+)`", lambda m: "**" + m.group(1).replace("&", "") + "**", t)
    t = re.sub(r":kbd:`([^`]+)`", r"`\1`", t)
    t = re.sub(r":(?:file|command|program|samp|code|literal|envvar|option|mimetype|makevar)?:`([^`]+)`", r"`\1`", t)
    t = re.sub(r":(?:term|abbr|dfn|sup|sub|emphasis|strong|title-reference)?:`([^`]+)`", r"*\1*", t)
    # links: `text <url>`_ / `text <url>`__ / `<url>`_
    t = re.sub(r"`([^`<]*?)\s*<([^>`]+)>`__?", lambda m: f"[{m.group(1).strip() or m.group(2)}]({m.group(2)})", t)
    # named references: `text`_ or word_
    def named(m):
        name = m.group(1) or m.group(2)
        url = ctx.targets.get(name.strip().lower())
        if url:
            return f"[{name}]({url})"
        lab = ctx.labels.get(name.strip().lower())
        if lab:
            return f"[{name}]({_rel(ctx, lab[0])}#{name.strip().lower()})"
        return name
    t = re.sub(r"`([^`]+)`__?|\b([A-Za-z][\w-]*)__?(?=[\s.,;:)!?]|$)", named, t)
    # substitutions
    t = re.sub(r"\|([^|\s][^|]*?)\|(?!\w)", lambda m: ctx.substs.get(m.group(1), m.group(0)), t)
    # default role `x` -> *x* (anything still in single backticks that is not Markdown code)
    t = re.sub(r"(?<![`\w])`([^`\n]+)`(?![`\w])", r"*\1*", t)
    return t


# ---------------------------------------------------------------------------
# Tables
# ---------------------------------------------------------------------------

def _pipe_table(rows: list[list[str]], header_rows: int, ctx: Context) -> list[str]:
    if not rows:
        return []
    n = max(len(r) for r in rows)
    rows = [[inline(c.strip(), ctx).replace("|", "\\|") for c in r] + [""] * (n - len(r)) for r in rows]
    if header_rows == 0:
        head, body = [""] * n, rows
    else:
        head = [" ".join(x for x in col if x) for col in zip(*rows[:header_rows])]
        body = rows[header_rows:]
    out = ["| " + " | ".join(head) + " |", "|" + "|".join("---" for _ in range(n)) + "|"]
    out += ["| " + " | ".join(r) + " |" for r in body]
    return out


def simple_table(lines: list[str], ctx: Context) -> list[str]:
    borders = [i for i, x in enumerate(lines) if _SIMPLE_BORDER_RE.match(x)]
    if not borders:
        return lines
    spans = [(m.start(), m.end()) for m in re.finditer(r"=+", lines[borders[0]])]
    cols = [(s, (spans[k + 1][0] if k + 1 < len(spans) else 10 ** 6)) for k, (s, _) in enumerate(spans)]
    header_rows = 0
    if len(borders) >= 3:
        header_rows = len([i for i in range(borders[0] + 1, borders[1]) if lines[i].strip()])
    rows: list[list[str]] = []
    for i, line in enumerate(lines):
        if i in borders or not line.strip():
            continue
        cells = [line[a:b].strip() if a < len(line) else "" for a, b in cols]
        if rows and not cells[0] and i - 1 not in borders and any(cells) and not (
                header_rows and i < borders[1]):
            rows[-1] = [(p + " " + c).strip() for p, c in zip(rows[-1], cells)]   # continuation line
        else:
            rows.append(cells)
    return _pipe_table(rows, header_rows, ctx)


def grid_table(lines: list[str], ctx: Context) -> list[str]:
    border = lines[0]
    seps = [i for i, ch in enumerate(border) if ch == "+"]
    rows: list[list[str]] = []
    cur: list[list[str]] | None = None
    header_rows = 0
    for line in lines[1:]:
        if _GRID_BORDER_RE.match(line.strip()) or line.startswith("+"):
            if cur is not None:
                rows.append([" ".join(x for x in c if x) for c in cur])
                cur = None
            if "=" in line and not header_rows:
                header_rows = len(rows)
            continue
        if cur is None:
            cur = [[] for _ in range(len(seps) - 1)]
        for k in range(len(seps) - 1):
            a, b = seps[k] + 1, seps[k + 1]
            cur[k].append(line[a:b].strip(" |") if a < len(line) else "")
    return _pipe_table(rows, header_rows, ctx)


def list_table(body: list[str], opts: dict, ctx: Context) -> list[str]:
    rows: list[list[str]] = []
    cell: list[str] | None = None
    for line in body:
        if re.match(r"^\*\s+-\s*", line):
            rows.append([])
            cell = [re.sub(r"^\*\s+-\s*", "", line)]
            rows[-1].append(cell)
        elif re.match(r"^\s+-\s*", line) and rows:
            cell = [re.sub(r"^\s+-\s*", "", line)]
            rows[-1].append(cell)
        elif cell is not None and line.strip():
            cell.append(line.strip())
    flat = [[" ".join(x for x in c if x) for c in r] for r in rows]
    try:
        h = int(opts.get("header-rows", "0"))
    except ValueError:
        h = 0
    return _pipe_table(flat, h, ctx)


# ---------------------------------------------------------------------------
# Blocks
# ---------------------------------------------------------------------------

def _take_indented(lines: list[str], i: int) -> tuple[list[str], int]:
    """Lines from i that are blank or indented (> 0), stopping at the first non-blank unindented line."""
    j = i
    while j < len(lines) and (not lines[j].strip() or indent_of(lines[j]) > 0):
        j += 1
    while j > i and not lines[j - 1].strip():
        j -= 1
    return lines[i:j], j


def _image_line(path: str, opts: dict, ctx: Context, kind: str = "Image") -> str:
    name = path.rsplit("/", 1)[-1]
    alt = opts.get("alt")
    url = path if re.match(r"^https?:", path) else ctx.image_base + path
    return f"*[{kind}: {name}]({url})*" + (f" — {alt}" if alt else "")


def convert(lines: list[str], ctx: Context, levels: list[str]) -> list[str]:
    out: list[str] = []
    i = 0
    n = len(lines)

    def blank():
        if out and out[-1] != "":
            out.append("")

    while i < n:
        line = lines[i]
        s = line.strip()
        if not s:
            blank(); i += 1; continue

        # section title with overline
        if (i + 2 < n and is_underline(line, lines[i + 1].strip()) and lines[i + 1].strip()
                and lines[i + 2].rstrip() == line.rstrip()):
            key = "o" + line.strip()[0]
            if key not in levels:
                levels.append(key)
            blank(); out.append("#" * min(6, levels.index(key) + 1) + " " + inline(lines[i + 1].strip(), ctx)); out.append("")
            i += 3; continue
        # section title with underline
        if (i + 1 < n and indent_of(line) == 0 and not s.startswith(".. ") and lines[i + 1].strip()
                and is_underline(lines[i + 1], s) and not _SIMPLE_BORDER_RE.match(line)):
            key = "u" + lines[i + 1].strip()[0]
            if key not in levels:
                levels.append(key)
            blank(); out.append("#" * min(6, levels.index(key) + 1) + " " + inline(s, ctx)); out.append("")
            i += 2; continue

        # explicit markup
        if s.startswith(".. ") or s == "..":
            m_sub = _SUBST_DEF_RE.match(s)
            m_dir = _DIRECTIVE_RE.match(s)
            m_lab = _LABEL_RE.match(s)
            m_tgt = _TARGET_RE.match(s)
            body, j = _take_indented(lines, i + 1)
            if m_sub:
                i = j; continue                               # collected in the pre-pass
            if m_lab:
                blank(); out.append(f'<a id="{m_lab.group(1).strip().lower()}"></a>'); out.append("")
                i = j; continue
            if m_tgt:
                i = j; continue                               # collected in the pre-pass
            if m_dir:
                out.extend(directive(m_dir.group(1).lower(), m_dir.group(2), body, ctx, levels, blank))
                i = j; continue
            i = j; continue                                   # a comment

        # tables
        if _SIMPLE_BORDER_RE.match(line) and indent_of(line) == 0:
            j = i + 1
            borders = 1
            while j < n:
                if _SIMPLE_BORDER_RE.match(lines[j]):
                    borders += 1
                    if borders >= 3 or (borders == 2 and (j + 1 >= n or not lines[j + 1].strip())):
                        j += 1
                        break
                j += 1
            blank(); out.extend(simple_table(lines[i:j], ctx)); out.append("")
            i = j; continue
        if _GRID_BORDER_RE.match(s):
            j = i
            while j < n and lines[j].strip() and lines[j].lstrip()[0] in "+|":
                j += 1
            blank(); out.extend(grid_table([x.strip() for x in lines[i:j]], ctx)); out.append("")
            i = j; continue

        # literal block introduced by a lone "::"
        if s == "::":
            body, j = _take_indented(lines, i + 1)
            blank(); out.extend(["```"] + dedent(body) + ["```"]); out.append("")
            i = j; continue

        # line block
        if s.startswith("| ") or s == "|":
            blank()
            while i < n and (lines[i].strip().startswith("|") or (lines[i].strip() and indent_of(lines[i]) > 0)):
                t = lines[i].strip()
                out.append(inline(t[1:].strip(), ctx) + "  " if t.startswith("|") else inline(t, ctx) + "  ")
                i += 1
            out.append("")
            continue

        # lists
        mb, me = _BULLET_RE.match(line), _ENUM_RE.match(line)
        if mb or (me and indent_of(line) == 0):
            m = mb or me
            marker = m.group(1)
            md_marker = "-" if mb else ("1." if marker.startswith("#") else re.sub(r"[()]", "", marker).replace(")", "."))
            if md_marker[-1:] != "." and not mb:
                md_marker = md_marker.rstrip(".") + "."
            col = len(m.group(1)) + len(m.group(2))
            item = [m.group(3)]
            j = i + 1
            while j < n:
                lj = lines[j]
                if not lj.strip():
                    # continue only if the next non-blank line is indented under the item
                    k = j
                    while k < n and not lines[k].strip():
                        k += 1
                    if k < n and indent_of(lines[k]) >= col:
                        item.extend([""] * (k - j)); j = k; continue
                    break
                if indent_of(lj) >= col:
                    item.append(lj[col:]); j += 1; continue
                if indent_of(lj) > 0 and not _BULLET_RE.match(lj) and not _ENUM_RE.match(lj):
                    item.append(lj.strip()); j += 1; continue
                break
            sub = convert(item, ctx, levels)
            while sub and sub[-1] == "":
                sub.pop()
            pad = " " * (len(md_marker) + 1)
            if out and out[-1] != "" and not re.match(r"^\s*(?:[-*+]|\d+\.) ", out[-1]) and not out[-1].startswith(" "):
                out.append("")
            out.append(f"{md_marker} {sub[0] if sub else ''}")
            out.extend((pad + x) if x else "" for x in sub[1:])
            i = j
            # keep consecutive items of one list together
            if i < n and not lines[i].strip():
                k = i
                while k < n and not lines[k].strip():
                    k += 1
                if k < n and (_BULLET_RE.match(lines[k]) or _ENUM_RE.match(lines[k])):
                    i = k
            continue

        # field list
        mf = _FIELD_RE.match(line)
        if mf and not re.match(r"^:\w+:`", line):
            body, j = _take_indented(lines, i + 1)
            text = " ".join([mf.group(2)] + [x.strip() for x in body if x.strip()])
            out.append(f"**{inline(mf.group(1), ctx)}:** {inline(text, ctx)}  ")
            i = j; continue

        # indented block at this level: a block quote
        if indent_of(line) > 0:
            body, j = _take_indented(lines, i)
            sub = convert(dedent(body), ctx, levels)
            blank(); out.extend(("> " + x) if x else ">" for x in sub); out.append("")
            i = j; continue

        # paragraph (possibly a definition-list term, or ending in "::")
        para = [line]
        j = i + 1
        while j < n and lines[j].strip() and indent_of(lines[j]) == 0 and not lines[j].strip().startswith(".. ") \
                and not _SIMPLE_BORDER_RE.match(lines[j]) and not _GRID_BORDER_RE.match(lines[j].strip()) \
                and not (j + 1 < n and lines[j + 1].strip() and is_underline(lines[j + 1], lines[j].strip())) \
                and not _BULLET_RE.match(lines[j]):
            para.append(lines[j]); j += 1
        if j < n and lines[j].strip() and indent_of(lines[j]) > 0 and len(para) == 1 and not s.endswith("::"):
            # definition list item: term, then its indented definition
            body, k = _take_indented(lines, j)
            sub = convert(dedent(body), ctx, levels)
            blank(); out.append(f"**{inline(s, ctx)}**"); out.append("")
            out.extend(sub); out.append("")
            i = k; continue
        text = "\n".join(x.strip() for x in para)
        literal = text.endswith("::")
        if literal:
            text = text[:-2].rstrip()
            text = text + (":" if text and not text.endswith(":") else "")
        blank()
        if text:
            out.extend(inline(text, ctx).split("\n"))
        i = j
        if literal:
            k = i
            while k < n and not lines[k].strip():
                k += 1
            if k < n and indent_of(lines[k]) > 0:
                body, j2 = _take_indented(lines, k)
                out.append(""); out.extend(["```"] + dedent(body) + ["```"]); out.append("")
                i = j2
        continue
    return out


def _split_options(body: list[str]) -> tuple[dict, list[str]]:
    """Directive options (:name: value lines at the start of the dedented body) and the rest."""
    lines = dedent(body)
    opts = {}
    k = 0
    while k < len(lines) and lines[k].strip() and _FIELD_RE.match(lines[k]):
        mm = _FIELD_RE.match(lines[k])
        opts[mm.group(1).strip()] = mm.group(2).strip()
        k += 1
    rest = lines[k:]
    while rest and not rest[0].strip():
        rest.pop(0)
    return opts, rest


def directive(name: str, arg: str, body: list[str], ctx: Context, levels: list[str], blank) -> list[str]:
    opts, rest = _split_options(body)
    out: list[str] = [""]
    if name in CODE_DIRECTIVES:
        if name == "highlight":
            return []
        lang = arg.split()[0] if arg else ""
        return ["", "```" + lang] + rest + ["```", ""]
    if name in ("image", "figure"):
        out.append(_image_line(arg.strip(), opts, ctx))
        if name == "figure" and rest:
            out.append("")
            out.extend(convert(rest, ctx, levels))
        return out + [""]
    if name in ADMONITIONS:
        title = ADMONITIONS[name] or arg
        sub = convert(([arg] if name in ("note", "tip", "warning", "important", "seealso", "attention",
                                          "caution", "danger", "error", "hint") and arg else []) + rest, ctx, levels)
        if name.startswith("version") or name == "deprecated":
            sub = [arg] + sub
        while sub and sub[-1] == "":
            sub.pop()
        while sub and sub[0] == "":
            sub.pop(0)
        first = f"> **{inline(title, ctx)}:**"
        return ["", first] + [("> " + x) if x else ">" for x in sub] + [""]
    if name in ("container", "rst-class", "class", "centered", "only", "compound", "topic", "sidebar", "rubric"):
        head = [f"**{inline(arg, ctx)}**", ""] if name in ("topic", "sidebar", "rubric") and arg else []
        return [""] + head + convert(rest, ctx, levels) + [""]
    if name == "table":
        head = [f"*{inline(arg, ctx)}*", ""] if arg else []
        return [""] + head + convert(rest, ctx, levels) + [""]
    if name == "list-table":
        head = [f"*{inline(arg, ctx)}*", ""] if arg else []
        return [""] + head + list_table(rest, opts, ctx) + [""]
    if name == "toctree":
        items = [x.strip() for x in rest if x.strip()]
        lines = []
        for it in items:
            mm = re.match(r"^(.*?)\s*<([^>]+)>$", it)
            text, doc = (mm.group(1), mm.group(2)) if mm else (None, it)
            if doc in ctx.docs:
                dest, title = ctx.docs[doc]
                lines.append(f"- [{text or title}]({dest})")
            else:
                lines.append(f"- {text or doc}")
        return [""] + lines + [""]
    if name == "youtube":
        vid = arg.strip()
        return ["", f"*[Video: https://www.youtube.com/watch?v={vid}](https://www.youtube.com/watch?v={vid})*", ""]
    if name in ("raw", "meta", "contents", "sectnum", "index", "default-role", "role", "include", "tabularcolumns"):
        return []
    # unknown directive: keep its text
    return ["", f"*[{name}{(': ' + arg) if arg else ''}]*", ""] + convert(rest, ctx, levels) + [""]


# ---------------------------------------------------------------------------
# Page-level helpers
# ---------------------------------------------------------------------------

def page_title(text: str) -> str:
    lines = text.split("\n")
    for i in range(len(lines) - 1):
        s = lines[i].strip()
        if s and not s.startswith("..") and is_underline(lines[i + 1], s) and not set(s) <= UNDERLINE_CHARS:
            return s
    return ""


def collect_labels(text: str) -> list[tuple[str, str]]:
    """(label, title of the next section) for every ``.. _label:`` in a page."""
    lines = text.split("\n")
    found = []
    for i, line in enumerate(lines):
        m = _LABEL_RE.match(line.strip())
        if not m or indent_of(line) > 0:
            continue
        title = ""
        for k in range(i + 1, len(lines) - 1):
            s = lines[k].strip()
            if s and not s.startswith(".."):
                if is_underline(lines[k + 1], s):
                    title = s
                elif set(s) <= UNDERLINE_CHARS and k + 2 < len(lines) and is_underline(lines[k + 2], lines[k + 1].strip()):
                    title = lines[k + 1].strip()
                break
        found.append((m.group(1).strip().lower(), title or m.group(1).strip()))
    return found


def to_markdown(text: str, ctx: Context) -> str:
    text = text.replace("\t", "    ").replace("\r\n", "\n")
    lines = [x.rstrip() for x in text.split("\n")]
    ctx.targets = {}
    ctx.substs = {}
    for k, line in enumerate(lines):
        mt = _TARGET_RE.match(line.strip())
        if mt and indent_of(line) == 0:
            ctx.targets[mt.group(1).strip().lower()] = mt.group(2)
        ms = _SUBST_DEF_RE.match(line.strip())
        if ms:
            body, _ = _take_indented(lines, k + 1)
            opts, _rest = _split_options(body)
            if ms.group(2) == "image":
                ctx.substs[ms.group(1)] = _image_line(ms.group(3).strip(), opts, ctx, kind="Icon")
            else:
                ctx.substs[ms.group(1)] = ms.group(3).strip()
    md = convert(lines, ctx, [])
    # collapse runs of blank lines
    res = []
    for x in md:
        if x == "" and res and res[-1] == "":
            continue
        res.append(x)
    while res and res[0] == "":
        res.pop(0)
    return "\n".join(res).rstrip() + "\n"
