"""Which lines of a message show something - a file, a log, a quote - for the push question
(`push_ask.parts`)."""

import re

from app import judge

# Lines that show something beside what `judge._prose` marks (a fence, a `>` quote, four spaces or
# a tab in): text in an HTML `<pre>` / `<code>` block, and a line three spaces in or more - a pasted
# log's or a report's indent.
PRE = re.compile(r"(?is)<(pre|code)\b.*?(?:</\1\s*>|\Z)")
INDENTED = re.compile(r"(?m)^ {3,}\S.*$")


def shown_lines(lines: list[str]) -> list[bool]:
    """Of a message's lines (`push_ask._lines`), which stand inside a fence, a `>` quote, an
    indented block or a `<pre>` / `<code>` block - by where they stand alone (`push_ask.SHOWN`)."""
    text = "\n".join(lines)
    starts = [0]
    for line in lines[:-1]:
        starts.append(starts[-1] + len(line) + 1)
    pre = [found.span() for found in PRE.finditer(text)]
    return [
        code is None
        or bool(INDENTED.fullmatch(line))
        or any(a < start + len(line) + 1 and b > start for a, b in pre)
        for line, code, start in zip(lines, judge._prose(text), starts, strict=True)
    ]
