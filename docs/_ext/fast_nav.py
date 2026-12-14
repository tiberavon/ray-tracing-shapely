"""Sphinx extension: the same pages, without building the sidebar again for each one.

Two costs grew with the square of the number of pages (about 600):

- **Furo's navigation tree.** For every page, Furo asks Sphinx for the whole table of
  contents (a deep copy of every entry) and then parses it with BeautifulSoup to add its
  checkboxes: 60 % of the build. The tree is the same on every page except for (a) the
  links, relative to the page, and (b) the marks of the current page: Sphinx gives the
  current page's link ``href="#"`` and the class ``current``, and each ``<li>`` and ``<ul>``
  above it ``current``; Furo then checks the checkbox of each current ``<li>`` with children
  and adds ``current-page`` to the last current ``<li>``. Here the tree is built once, as
  seen from the root document, cut at its links and tags; each page gets that tree with its
  own links and marks put back.
- **Python cross-references.** ``PythonDomain.find_obj`` searches every object for each
  type named in a signature; the objects do not change once the pages are written, so its
  answers are kept from the first page written on.

The output is the same byte for byte; ``dev_doc/tools/docs_fast_nav_check.py`` compares a build
with this extension to one without it
(``DOCS_FAST_NAV=0``).
"""
from __future__ import annotations

import os
import re
from html.parser import HTMLParser

from sphinx.util import logging
from sphinx.util.osutil import relative_uri

logger = logging.getLogger(__name__)

_APP = None


class _Node:
    __slots__ = ("tag", "start", "parent", "children")

    def __init__(self, tag, start, parent):
        self.tag, self.start, self.parent, self.children = tag, start, parent, []


class _Spans(HTMLParser):
    """Each start tag's position in the HTML, and the tree of <ul>/<li> elements."""

    def __init__(self, html):
        super().__init__(convert_charrefs=False)
        self.html, self.lines, self.tags = html, [0], []
        for line in html.splitlines(keepends=True):
            self.lines.append(self.lines[-1] + len(line))
        self.root = _Node("root", -1, None)
        self.stack = [self.root]
        self.feed(html)
        self.close()

    def _pos(self):
        line, col = self.getpos()
        return self.lines[line - 1] + col

    def handle_starttag(self, tag, attrs):
        start = self._pos()
        end = self.html.index(">", start) + 1
        node = _Node(tag, start, self.stack[-1])
        self.stack[-1].children.append(node)
        self.tags.append((node, end, dict(attrs)))
        if tag in ("ul", "li", "a"):
            self.stack.append(node)

    def handle_endtag(self, tag):
        if tag in ("ul", "li", "a"):
            while self.stack[-1].tag != tag:
                self.stack.pop()
            self.stack.pop()


class _Tree:
    """The root document's navigation tree, cut where a page's tree differs from it."""

    def __init__(self, html: str):
        spans = _Spans(html)
        self.pieces: list[str] = []          # text between the cut points, and the tags themselves
        self.tag_at: dict[int, int] = {}     # a start position -> its piece's index
        self.links: list[tuple[int, str, _Node]] = []   # (piece of the <a>, root-relative href, its node)
        self.checkbox: dict[int, int] = {}   # an <li>'s start -> the piece of its checkbox
        last = 0
        for node, end, attrs in spans.tags:
            if node.tag not in ("ul", "li", "a", "input"):
                continue
            self.pieces.append(html[last:node.start])
            self.tag_at[node.start] = len(self.pieces)
            self.pieces.append(html[node.start:end])
            last = end
            if node.tag == "a":
                href = attrs.get("href") or ""
                if href and not href.startswith(("#", "http:", "https:", "mailto:")):
                    self.links.append((len(self.pieces) - 1, href, node))
            if node.tag == "input" and "toctree-checkbox" in (attrs.get("class") or ""):
                self.checkbox[node.parent.start] = len(self.pieces) - 1
        self.pieces.append(html[last:])
        self.root_ul = next((n for n in spans.root.children if n.tag == "ul"), None)
        self.by_target: dict[str, list] = {}
        for k, href, node in self.links:
            self.by_target.setdefault(href, []).append((k, node))
        self.base: dict[str, list[str]] = {}    # a page's folder -> the pieces with its links

    def _with_links(self, page_uri: str) -> list[str]:
        folder = page_uri.rsplit("/", 1)[0] if "/" in page_uri else ""
        pieces = self.base.get(folder)
        if pieces is None:
            pieces = list(self.pieces)
            # relative to the folder, as seen from a name no page has: the page's own link
            # (relative_uri gives it "") is replaced by "#" in for_page
            seen_from = (folder + "/" if folder else "") + "\x00.html"
            for k, href, _ in self.links:
                new = relative_uri(seen_from, href)
                pieces[k] = pieces[k].replace(f'href="{href}"', f'href="{new}"', 1)
            self.base[folder] = pieces
        return list(pieces)

    def for_page(self, page_uri: str) -> str:
        pieces = self._with_links(page_uri)
        current = self.by_target.get(page_uri, [])
        if not current:
            return "".join(pieces)
        marked_li = []
        for k, a in current:
            pieces[k] = pieces[k].replace('class="', 'class="current ', 1).replace(
                re.search(r'href="[^"]*"', pieces[k]).group(0), 'href="#"', 1)
            node = a.parent
            while node is not None and node.tag != "root":
                i = self.tag_at[node.start]
                if node.tag == "li" and node.start not in marked_li:
                    marked_li.append(node.start)
                    pieces[i] = re.sub(r'class="(toctree-l\d+)', r'class="\1 current', pieces[i], count=1)
                    if node.start in self.checkbox:
                        c = self.checkbox[node.start]
                        pieces[c] = pieces[c].replace('" class="toctree-checkbox"',
                                                      '" checked="" class="toctree-checkbox"', 1)
                elif node.tag == "ul" and 'class="current"' not in pieces[i]:
                    pieces[i] = pieces[i].replace("<ul", '<ul class="current"', 1)
                node = node.parent
        last = max(marked_li)                 # the last <li> marked current, in document order
        i = self.tag_at[last]
        pieces[i] = re.sub(r'class="([^"]*)"', r'class="\1 current-page"', pieces[i], count=1)
        return "".join(pieces)


_TREE: dict[str, _Tree] = {}


def _navigation_tree(context) -> str:
    import furo

    builder = _APP.builder
    if "toctree" not in context:
        return ""
    root = _APP.config.root_doc
    if "/" in builder.get_target_uri(root):     # links are rewritten from a root at the top folder
        return furo.navigation.get_navigation_tree(context["toctree"](
            collapse=False, titles_only=True, maxdepth=-1, includehidden=True))
    if "tree" not in _TREE:
        html = builder._get_local_toctree(root, collapse=False, titles_only=True, maxdepth=-1,
                                          includehidden=True)
        _TREE["tree"] = _Tree(furo.navigation.get_navigation_tree(html))
    return _TREE["tree"].for_page(builder.get_target_uri(context["pagename"]))


def _cache_find_obj(app, builder=None) -> None:
    from sphinx.domains.python import PythonDomain

    if getattr(PythonDomain.find_obj, "_cached", False):
        return
    original = PythonDomain.find_obj
    answers: dict = {}

    def find_obj(self, env, modname, classname, name, type, searchmode=0):
        key = (modname, classname, name, type, searchmode)
        if key not in answers:
            answers[key] = original(self, env, modname, classname, name, type, searchmode)
        return list(answers[key])

    find_obj._cached = True
    PythonDomain.find_obj = find_obj


#: The Furo whose navigation tree this reproduces, checked byte for byte. Another Furo is left to
#: build its own tree (slowly) until the check is run again and its version added here.
FURO_CHECKED = ("2025.12.19",)


def _builder_inited(app) -> None:
    global _APP
    _APP = app
    if app.config.html_theme != "furo":
        return
    import furo
    from importlib.metadata import version

    if version("furo") not in FURO_CHECKED or not hasattr(furo, "_compute_navigation_tree"):
        logger.info("fast_nav: furo %s not checked; its own navigation tree is built", version("furo"))
        return
    furo._compute_navigation_tree = _navigation_tree


def setup(app):
    if os.environ.get("DOCS_FAST_NAV", "1") == "0":     # off: the build as Furo and Sphinx make it
        return {"version": "0.1", "parallel_read_safe": True, "parallel_write_safe": True}
    app.connect("builder-inited", _builder_inited)
    app.connect("write-started", _cache_find_obj)
    return {"version": "0.1", "parallel_read_safe": True, "parallel_write_safe": True}
