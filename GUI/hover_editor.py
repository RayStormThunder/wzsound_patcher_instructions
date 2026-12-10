"""Editing the hover descriptions from inside a local build.

A local build lets the description box be typed in.  What it shows is turned
back into the HTML ``hover_text.py`` holds and saved to a copy of that file
next to the program: the file the program was built with, with the changed
descriptions replaced.  The copy is written when a description is first
edited, and a local build that finds one uses its descriptions.
"""

import ast
import html
import os
import sys
import textwrap
from collections import namedtuple

COPY_NAME = "hover_text.py"

LINE_BREAK = "\u2028"       # a line break inside a paragraph, as Qt stores it
TITLE_POINT_SIZE = 14       # the first line of a description is its title
SOURCE_WIDTH = 100          # where long descriptions are wrapped in the file

# Where a description's string sits in the source, its value, and the
# whitespace in front of its key.
Entry = namedtuple("Entry", "start end value indent")


def source_path(function):
    """The ``.py`` file that defines ``function``."""
    path = sys.modules[function.__module__].__file__
    return path[:-1] if path.endswith(".pyc") else path


def entries(source):
    """``{key: Entry}`` for the descriptions in the text of a ``hover_text.py``."""
    table = next((node.value for node in ast.walk(ast.parse(source))
                  if isinstance(node, ast.Return) and isinstance(node.value, ast.Dict)), None)
    if table is None:
        raise ValueError("no table of descriptions found")

    lines = source.split("\n")
    line_start = [0]
    for line in lines:
        line_start.append(line_start[-1] + len(line) + 1)

    def index(line_number, byte_column):
        line = lines[line_number - 1]
        return line_start[line_number - 1] + len(line.encode("utf-8")[:byte_column].decode("utf-8"))

    found = {}
    for key, value in zip(table.keys, table.values):
        if not all(isinstance(node, ast.Constant) and isinstance(node.value, str) for node in (key, value)):
            continue
        key_line = lines[key.lineno - 1]
        found[key.value] = Entry(index(value.lineno, value.col_offset), index(value.end_lineno, value.end_col_offset),
                                 value.value, key_line[:len(key_line) - len(key_line.lstrip())])
    return found


def _literal(value):
    """``value`` as it is written in the file."""
    if "\\" in value or '"""' in value or "\r" in value or value.endswith('"'):
        return repr(value)
    return '"""' + value + '"""'


def _escape(text):
    """Displayed text as HTML that is also safe inside the file's triple quotes."""
    text = html.escape(text.replace("\t", " ").replace("\ufffc", ""), quote=False).replace("\\", "&#92;")
    while '"""' in text:
        text = text.replace('"""', '""&quot;')
    return text.encode("ascii", "xmlcharrefreplace").decode("ascii")


def _tags(char_format):
    """The ``(opening, closing)`` tags that give text ``char_format``."""
    tags = []
    if char_format.isAnchor():
        href = _escape(char_format.anchorHref().replace("&amp;", "&")).replace("'", "&#39;")
        tags.append((f"<a href='{href}'>", "</a>"))
    elif char_format.fontUnderline():
        tags.append(("<u>", "</u>"))
    if char_format.fontWeight() >= 600:
        tags.append(("<b>", "</b>"))
    if char_format.fontItalic():
        tags.append(("<i>", "</i>"))
    return tuple(tags)


def _inline(runs):
    """One displayed line, given as ``[(text, tags)]``, as HTML."""
    merged = []
    for text, tags in runs:
        if merged and merged[-1][1] == tags:
            merged[-1][0] += text
        else:
            merged.append([text, tags])
    # White space at either end of a line is not shown.
    while merged and not merged[0][0].strip():
        merged.pop(0)
    while merged and not merged[-1][0].strip():
        merged.pop()
    if not merged:
        return ""
    merged[0][0] = merged[0][0].lstrip()
    merged[-1][0] = merged[-1][0].rstrip()

    parts = []
    for text, tags in merged:
        text = _escape(text)
        for opening, closing in reversed(tags):
            text = opening + text + closing
        parts.append(text)
    return "".join(parts)


def document_lines(document):
    """The HTML of each line a ``QTextDocument`` displays; ``''`` for a blank one."""
    lines = []
    block = document.begin()
    while block.isValid():
        runs = [[]]
        fragments = block.begin()
        while not fragments.atEnd():
            fragment = fragments.fragment()
            tags = _tags(fragment.charFormat())
            for number, piece in enumerate(fragment.text().split(LINE_BREAK)):
                if number:
                    runs.append([])
                if piece:
                    runs[-1].append((piece, tags))
            fragments += 1
        lines.extend(_inline(line) for line in runs)
        block = block.next()
    return lines


def entry_text(lines, indent):
    """The description for ``lines`` (see ``document_lines``; the first is the
    title), laid out like the entries of ``hover_text.py`` whose key is
    indented by ``indent``.

    Blank lines are written as line breaks ending the line before them, the one
    form Qt always reads back as it was shown.
    """
    step = "\t" if "\t" in indent else " " * 8
    outer, inner = indent + step, indent + step * 2
    lines = list(lines) or [""]
    while len(lines) > 1 and not lines[-1]:
        lines.pop()

    out = []
    position = 0
    while position < len(lines):
        text = lines[position] or "&nbsp;"
        position += 1
        while position < len(lines) and not lines[position]:
            text += "<br>"
            position += 1
        if not out:
            out.append(f"{outer}<div style='font-size:{TITLE_POINT_SIZE}pt;'>{text}</div>")
            continue
        # A link's tag is kept on one line.
        wrapped = textwrap.wrap(text.replace("<a href=", "<a\0href="), SOURCE_WIDTH,
                                break_long_words=False, break_on_hyphens=False)
        out.append(f"{outer}<div>")
        out.extend(inner + line.replace("\0", " ") for line in wrapped)
        out.append(f"{outer}</div>")
    return "\n" + "\n".join(out) + "\n" + indent


class DescriptionFile:
    """The program's own copy of ``hover_text.py``, holding edited descriptions."""

    def __init__(self, source_file, copy_file):
        with open(source_file, "r", encoding="utf-8", newline="") as handle:
            raw = handle.read()
        self._newline = "\r\n" if "\r\n" in raw else "\n"
        self._source = raw.replace("\r\n", "\n")
        self._entries = entries(self._source)
        self.copy_file = copy_file

        # Descriptions that differ from the ones the program was built with.
        self.changed = {}
        try:
            with open(copy_file, "r", encoding="utf-8") as handle:
                copied = entries(handle.read())
        except (OSError, SyntaxError, ValueError):
            copied = {}
        for key, entry in copied.items():
            if key in self._entries and entry.value != self._entries[key].value:
                self.changed[key] = entry.value

    def set_lines(self, key, lines):
        """Make ``lines`` (see ``document_lines``) the description of ``key`` and
        save the copy.  Returns the description, or ``None`` when ``key`` has no
        entry that can be rewritten."""
        entry = self._entries.get(key)
        if entry is None:
            return None
        text = entry_text(lines, entry.indent)
        if text == entry.value:
            self.changed.pop(key, None)
        else:
            self.changed[key] = text
        self.save()
        return text

    def save(self):
        text = self._source
        for key in sorted(self.changed, key=lambda key: self._entries[key].start, reverse=True):
            entry = self._entries[key]
            text = text[:entry.start] + _literal(self.changed[key]) + text[entry.end:]
        # Written beside the copy and swapped in, so the copy is never half written.
        partial = self.copy_file + ".tmp"
        with open(partial, "w", encoding="utf-8", newline="") as handle:
            handle.write(text.replace("\n", self._newline))
        os.replace(partial, self.copy_file)
