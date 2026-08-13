#!/usr/bin/env python3
"""build_kb.py — convert saved EU4 wiki HTML pages to Markdown (stdlib only)."""
import json, os, re, sys
from html.parser import HTMLParser

DROP_CLASSES = {"toc", "mw-editsection", "ambox", "metadata", "navbox",
                "thumb", "noprint", "printfooter", "catlinks", "hatnote",
                "mw-indicators", "reference", "mw-cite-backlink",
                # XenForo forum chrome: "Code:" titles and "Spoiler" buttons.
                "bbCodeBlock-title", "bbCodeSpoiler-button",
                # EmbedVideo extension: YouTube consent/privacy-notice junk
                # ("Load video / YouTube might collect personal data...").
                "embedvideo"}
VOID = {"br", "img", "hr", "input", "meta", "link", "wbr", "source", "col"}
# tags that carry inline content; coalesced into paragraph runs at block level.
INLINE_TAGS = {"b", "strong", "i", "em", "code", "tt", "kbd", "a", "br",
               "img", "span", "sub", "sup", "s", "u", "small", "abbr",
               "cite", "var", "samp", "mark", "q", "big", "font"}


class Node:
    __slots__ = ("tag", "attrs", "children", "text", "parent")
    def __init__(self, tag, attrs=None, parent=None):
        self.tag, self.parent = tag, parent
        self.attrs = dict(attrs or [])
        self.children, self.text = [], ""
    @property
    def classes(self):
        return set((self.attrs.get("class") or "").split())


class _TreeBuilder(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("root")
        self.cur = self.root
    def handle_starttag(self, tag, attrs):
        node = Node(tag, attrs, self.cur)
        self.cur.children.append(node)
        if tag not in VOID:
            self.cur = node
    def handle_startendtag(self, tag, attrs):
        self.cur.children.append(Node(tag, attrs, self.cur))
    def handle_endtag(self, tag):
        n = self.cur
        while n.parent is not None and n.tag != tag:
            n = n.parent
        if n.parent is not None:
            self.cur = n.parent
    def handle_data(self, data):
        t = Node(None, None, self.cur)
        t.text = data
        self.cur.children.append(t)


def parse_html(text):
    tb = _TreeBuilder()
    tb.feed(text)
    return tb.root


def find(node, pred):
    if node.tag and pred(node):
        return node
    for c in node.children:
        got = find(c, pred)
        if got:
            return got
    return None


class Ctx:
    def __init__(self, manifest=None, current_file=""):
        self.rows_in = self.rows_out = self.pre_in = 0
        self.manifest = manifest or {}
        self.current_file = current_file


def _dropped(node):
    return bool(node.tag) and node.classes & DROP_CLASSES


def _text_of(node):
    if node.tag is None:
        return node.text
    return "".join(_text_of(c) for c in node.children)


def render_inline(node, ctx, in_table=False):
    if node.tag is None:
        text = re.sub(r"\s+", " ", node.text)
        # Literal angle brackets in prose come from &lt;/&gt; in the source
        # (placeholders like <int>, <Country tag>, or comparison operators).
        # Re-escape them so Markdown/HTML doesn't swallow them as tags and so
        # the leftover-tag QC gate isn't tripped by legitimate content. Content
        # inside <code>/<pre> bypasses this path (it uses _text_of), so code
        # spans keep their literal brackets.
        return text.replace("<", "&lt;").replace(">", "&gt;")
    if _dropped(node):
        return ""
    kids = "".join(render_inline(c, ctx, in_table) for c in node.children)
    tag = node.tag
    if tag in ("b", "strong"):
        return "**%s**" % kids.strip() if kids.strip() else ""
    if tag in ("i", "em"):
        return "*%s*" % kids.strip() if kids.strip() else ""
    if tag in ("code", "tt", "kbd"):
        inner = _text_of(node).strip()
        return "`%s`" % inner if inner else ""
    if tag == "br":
        return "<br>" if in_table else "\n"
    if tag == "img":
        alt = (node.attrs.get("alt") or "").strip()
        return alt if len(alt) > 1 else ""
    if tag == "a":
        return _link(node, kids, ctx)
    return kids


WIKI_BASE = "https://eu4.paradoxwikis.com/"

def wiki_url(title):
    return WIKI_BASE + title.replace(" ", "_")

def _title_from_href(href):
    if not href.startswith(WIKI_BASE):
        return None
    rest = href[len(WIKI_BASE):].split("#")[0]
    if not rest or "?" in rest or "/" in rest:
        return None
    import urllib.parse
    return urllib.parse.unquote(rest).replace("_", " ")

def _link(node, text, ctx):
    text = text.strip()
    if not text:
        return ""
    title = _title_from_href(node.attrs.get("href") or "")
    entry = ctx.manifest.get(title) if title else None
    if not entry:
        return text
    target, cur = entry["file"], ctx.current_file
    cur_dir = os.path.dirname(cur)
    # Markdown links always use URL separators, even when built on Windows.
    rel = (os.path.relpath(target, cur_dir) if cur_dir else target).replace(os.sep, "/")
    return "[%s](%s)" % (text, rel)


def _fence(node, ctx):
    ctx.pre_in += 1
    body = _text_of(node).strip("\n")
    return "```\n%s\n```" % body


def _list(node, ctx, depth=0, ordered=False):
    lines = []
    n = 0
    for li in node.children:
        if li.tag != "li" or _dropped(li):
            continue
        n += 1
        head, subs = [], []
        for c in li.children:
            if c.tag in ("ul", "ol") and not _dropped(c):
                subs.append(_list(c, ctx, depth + 1, c.tag == "ol"))
            else:
                head.append(render_inline(c, ctx))
        marker = "%d." % n if ordered else "-"
        text = re.sub(r"\s+", " ", "".join(head)).strip()
        lines.append("%s%s %s" % ("  " * depth, marker, text))
        lines.extend(s for s in subs if s)
    return "\n".join(lines)


def render_blocks(node, ctx):
    out = []
    run = []  # consecutive inline-ish children, coalesced into one paragraph

    def flush():
        if not run:
            return
        text = re.sub(r"\s+", " ", "".join(render_inline(x, ctx) for x in run)).strip()
        if text:
            out.append(text)
        run.clear()

    for c in node.children:
        if c.tag is None:
            run.append(c)
            continue
        if _dropped(c):
            continue
        tag = c.tag
        if tag in INLINE_TAGS:
            run.append(c)
            continue
        flush()
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            level = int(tag[1])
            text = re.sub(r"\s+", " ", render_inline_children(c, ctx)).strip()
            out.append("%s %s" % ("#" * max(level, 2), text))
        elif tag == "p":
            text = re.sub(r"\s+", " ", render_inline_children(c, ctx)).strip()
            if text:
                out.append(text)
        elif tag == "pre":
            out.append(_fence(c, ctx))
        elif tag in ("ul", "ol"):
            lst = _list(c, ctx, 0, tag == "ol")
            if lst:
                out.append(lst)
        elif tag == "dl":
            parts = []
            for d in c.children:
                if d.tag not in ("dt", "dd") or _dropped(d):
                    continue
                text = render_inline_children(d, ctx).strip()
                if not text:
                    continue
                parts.append("**%s**" % text if d.tag == "dt" else ": %s" % text)
            if parts:
                out.append("\n".join(parts))
        elif tag == "table":
            md = render_table(c, ctx)
            if md:
                out.append(md)
        else:  # div/section wrappers: recurse
            inner = render_blocks(c, ctx)
            if inner:
                out.append(inner)
    flush()
    return "\n\n".join(p for p in out if p)


def render_inline_children(node, ctx, in_table=False):
    return "".join(render_inline(c, ctx, in_table) for c in node.children)


def _cell_text(cell, ctx):
    text = render_inline_children(cell, ctx, in_table=True)
    # nested block content inside cells (lists, sub-tables) flattens to inline
    text = re.sub(r"\s*\n\s*", "<br>", text.strip())
    text = re.sub(r"\s+", " ", text)
    return text.replace("|", "\\|").strip()


def _own_rows(node):
    # direct <tr> children, plus <tr> children of node's own thead/tbody/tfoot.
    # never descends into a nested <table> or a dropped section/row.
    rows = []
    for c in node.children:
        if c.tag == "tr":
            if not _dropped(c):
                rows.append(c)
        elif c.tag in ("thead", "tbody", "tfoot") and not _dropped(c):
            for cc in c.children:
                if cc.tag == "tr" and not _dropped(cc):
                    rows.append(cc)
    return rows


def _own_caption(node):
    for c in node.children:
        if c.tag == "caption" and not _dropped(c):
            return c
    return None


def render_table(node, ctx):
    rows = _own_rows(node)
    if not rows:
        return ""
    md_rows = []
    width = 0
    pending = {}  # col -> [remaining_rows, text], for rowspan expansion
    for tr in rows:
        ctx.rows_in += 1
        cell_nodes = [c for c in tr.children if c.tag in ("th", "td") and not _dropped(c)]
        cells = []
        col = ci = 0
        while ci < len(cell_nodes) or col in pending:
            if col in pending:
                remaining, text = pending[col]
                cells.append(text)
                if remaining > 1:
                    pending[col] = [remaining - 1, text]
                else:
                    del pending[col]
                col += 1
                continue
            c = cell_nodes[ci]
            ci += 1
            text = _cell_text(c, ctx)
            span = int(c.attrs.get("colspan") or 1)
            rowspan = int(c.attrs.get("rowspan") or 1)
            for j in range(span):
                val = text if j == 0 else ""
                cells.append(val)
                if rowspan > 1:
                    pending[col + j] = [rowspan - 1, val]
            col += span
        md_rows.append(cells)
        width = max(width, len(cells))
    lines = []
    for i, cells in enumerate(md_rows):
        cells = cells + [""] * (width - len(cells))
        lines.append("| %s |" % " | ".join(cells))
        if i == 0:
            lines.append("| %s |" % " | ".join(["---"] * width))
        ctx.rows_out += 1
    md = "\n".join(lines)
    caption = _own_caption(node)
    if caption is not None:
        text = render_inline_children(caption, ctx, in_table=True).strip()
        if text:
            md = "**%s**\n\n%s" % (text, md)
    return md


def frontmatter(title, entry, source=None):
    desc = entry["description"].replace('"', "'")
    return ("---\ntitle: %s\nsource: %s\ncategory: %s\ndescription: \"%s\"\n---\n"
            % (title, source or wiki_url(title), entry["category"], desc))


def convert_mediawiki_page(html_text, title, manifest):
    root = parse_html(html_text)
    content = find(root, lambda n: n.attrs.get("id") == "mw-content-text")
    if content is None:
        raise ValueError("no mw-content-text in %r" % title)
    parser_out = find(content, lambda n: "mw-parser-output" in n.classes) or content
    ctx = Ctx(manifest, current_file=manifest[title]["file"])
    body = render_blocks(parser_out, ctx)
    md = frontmatter(title, manifest[title]) + "\n# %s\n\n%s\n" % (title, body)
    return md, ctx


def convert_forum_page(html_text, title, manifest):
    root = parse_html(html_text)
    first = find(root, lambda n: n.tag == "article"
                 and "message--thfeature_firstPost" in n.classes)
    if first is None:
        first = find(root, lambda n: n.tag == "article"
                     and "message-threadStarterPost" in n.classes)
    if first is None:
        raise ValueError("no first post found in %r" % title)
    wrapper = find(first, lambda n: "bbWrapper" in n.classes)
    if wrapper is None:
        raise ValueError("first post has no bbWrapper in %r" % title)
    ctx = Ctx(manifest, current_file=manifest[title]["file"])
    body = render_blocks(wrapper, ctx)
    # the wiki_url default would be wrong for a forum page; use its canonical URL
    m = re.search(r'<link rel="canonical" href="([^"]+)"', html_text)
    src = m.group(1) if m else None
    md = frontmatter(title, manifest[title], source=src) + "\n# %s\n\n%s\n" % (title, body)
    return md, ctx


FORUM_TITLE = ("List of Effects, Modifiers, Scopes, Triggers, and Localization "
               "Strings (Oh My!) _ Paradox Interactive Forums")
LEFTOVER_TAG = re.compile(r"</?(?!br\b)[a-zA-Z][a-zA-Z0-9]*(\s[^>]*)?>")

def qc(title, md, ctx):
    errors = []
    if ctx.rows_in != ctx.rows_out:
        errors.append("table rows in=%d out=%d" % (ctx.rows_in, ctx.rows_out))
    body = md.split("---", 2)[2]
    fences = body.count("\n```")
    if fences != ctx.pre_in * 2 and not (fences == ctx.pre_in == 0):
        # each pre emits an opening and closing fence on their own lines
        errors.append("fences=%d expected=%d" % (fences, ctx.pre_in * 2))
    outside = re.sub(r"```.*?```", "", body, flags=re.S)
    # Inline code spans are verbatim <code>/<tt>/<kbd> content emitted via
    # _text_of (never containing tags our converter failed to handle), so their
    # literal angle-bracket placeholders (e.g. `<int>`) aren't leftover HTML;
    # exclude them from the scan just as fenced blocks are excluded above.
    outside = re.sub(r"`[^`\n]+`", "", outside)
    stray = LEFTOVER_TAG.findall(outside)
    if stray:
        errors.append("leftover HTML tags: %d (e.g. %s)" % (len(stray), stray[0]))
    if len(body.strip()) < 1000:
        errors.append("body only %d chars" % len(body.strip()))
    return errors

def raw_filename(title):
    if title == FORUM_TITLE:
        return title + ".html"
    return "%s - Europa Universalis 4 Wiki.html" % title

def build_index(manifest):
    lines = ["# EU4 Modding Wiki — Knowledge Base Index", "",
             "One file per wiki page, converted from the official wiki. "
             "Full tables preserved. See also images/province-id-map.png "
             "(full-res province ID map).", ""]
    for cat in ("scripting", "mechanics", "assets", "meta"):
        lines.append("## %s" % cat)
        for title, e in sorted(manifest.items()):
            if e["category"] == cat:
                lines.append("- [%s](%s) — %s" % (title, e["file"], e["description"]))
        lines.append("")
    return "\n".join(lines)

def main():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    raw, kb = os.path.join(root, "raw"), os.path.join(root, "kb")
    manifest = json.load(open(os.path.join(root, "tools", "manifest.json"),
                              encoding="utf-8"))
    # Public source distributions intentionally omit the saved upstream HTML.
    # Preflight every input before touching the committed KB; the historical
    # implementation removed kb/ first and then failed with FileNotFoundError.
    required = [os.path.join(raw, raw_filename(title)) for title in manifest]
    required.append(os.path.join(raw, "Province_ID_map.png"))
    missing = [path for path in required if not os.path.isfile(path)]
    if missing:
        print("error: raw source corpus is unavailable; kb/ was left unchanged", file=sys.stderr)
        print("missing %d inputs (first: %s)" % (len(missing), missing[0]), file=sys.stderr)
        return 2
    import shutil, tempfile
    stage = tempfile.mkdtemp(prefix="eu4kb-build-", dir=root)
    failures = {}
    try:
        for title, entry in manifest.items():
            html_text = open(os.path.join(raw, raw_filename(title)),
                             encoding="utf-8", errors="replace").read()
            convert = convert_forum_page if title == FORUM_TITLE else convert_mediawiki_page
            md, ctx = convert(html_text, title, manifest)
            errs = qc(title, md, ctx)
            if errs:
                failures[title] = errs
                continue
            out = os.path.join(stage, entry["file"])
            os.makedirs(os.path.dirname(out), exist_ok=True)
            with open(out, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(md)
        os.makedirs(os.path.join(stage, "images"), exist_ok=True)
        shutil.copy2(os.path.join(raw, "Province_ID_map.png"),
                     os.path.join(stage, "images", "province-id-map.png"))
        with open(os.path.join(stage, "INDEX.md"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(build_index(manifest))
        if failures:
            for t, errs in failures.items():
                print("QC FAIL %s: %s" % (t, "; ".join(errs)), file=sys.stderr)
            return 1
        backup = kb + ".previous"
        if os.path.isdir(backup):
            shutil.rmtree(backup)
        if os.path.isdir(kb):
            os.replace(kb, backup)
        try:
            os.replace(stage, kb)
        except Exception:
            if os.path.isdir(backup) and not os.path.isdir(kb):
                os.replace(backup, kb)
            raise
        if os.path.isdir(backup):
            shutil.rmtree(backup)
    finally:
        if os.path.isdir(stage):
            shutil.rmtree(stage)
    print("built %d pages -> kb/" % len(manifest))
    return 0

if __name__ == "__main__":
    sys.exit(main())
