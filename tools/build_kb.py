#!/usr/bin/env python3
"""build_kb.py — convert saved EU4 wiki HTML pages to Markdown (stdlib only)."""
import html as htmlmod
import json, os, re, sys
from html.parser import HTMLParser

DROP_CLASSES = {"toc", "mw-editsection", "ambox", "metadata", "navbox",
                "thumb", "noprint", "printfooter", "catlinks", "hatnote",
                "mw-indicators", "reference", "mw-cite-backlink"}
VOID = {"br", "img", "hr", "input", "meta", "link", "wbr", "source", "col"}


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


def find_all(node, pred, out=None):
    out = [] if out is None else out
    if node.tag and pred(node):
        out.append(node)
    for c in node.children:
        find_all(c, pred, out)
    return out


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
        return re.sub(r"\s+", " ", node.text)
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


def _link(node, text, ctx):  # replaced with manifest-aware version in Task 5
    return text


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
    for c in node.children:
        if c.tag is None:
            t = c.text.strip()
            if t:
                out.append(t)
            continue
        if _dropped(c):
            continue
        tag = c.tag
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
                if d.tag == "dt":
                    parts.append("**%s**" % render_inline_children(d, ctx).strip())
                elif d.tag == "dd":
                    parts.append(": %s" % render_inline_children(d, ctx).strip())
            if parts:
                out.append("\n".join(parts))
        elif tag == "table":
            md = render_table(c, ctx)
            if md:
                out.append(md)
        else:  # div/section/span wrappers: recurse
            inner = render_blocks(c, ctx)
            if inner:
                out.append(inner)
    return "\n\n".join(p for p in out if p)


def render_inline_children(node, ctx, in_table=False):
    return "".join(render_inline(c, ctx, in_table) for c in node.children)


def _cell_text(cell, ctx):
    text = render_inline_children(cell, ctx, in_table=True)
    # nested block content inside cells (lists, sub-tables) flattens to inline
    text = re.sub(r"\s*\n\s*", "<br>", text.strip())
    text = re.sub(r"\s+", " ", text)
    return text.replace("|", "\\|").strip()


def render_table(node, ctx):
    rows = find_all(node, lambda n: n.tag == "tr" and not _dropped(n))
    if not rows:
        return ""
    md_rows = []
    width = 0
    for tr in rows:
        ctx.rows_in += 1
        cells = []
        for c in tr.children:
            if c.tag in ("th", "td") and not _dropped(c):
                cells.append(_cell_text(c, ctx))
                span = int(c.attrs.get("colspan") or 1)
                cells.extend([""] * (span - 1))
        md_rows.append(cells)
        width = max(width, len(cells))
    lines = []
    for i, cells in enumerate(md_rows):
        cells = cells + [""] * (width - len(cells))
        lines.append("| %s |" % " | ".join(cells))
        if i == 0:
            lines.append("| %s |" % " | ".join(["---"] * width))
        ctx.rows_out += 1
    return "\n".join(lines)
