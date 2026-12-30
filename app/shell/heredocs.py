"""Where the heredocs of a line stand (`heredocs`) - out of `app.shell.commands`."""

import re
from collections.abc import Iterator
from typing import NamedTuple

_HEREDOC = re.compile(r"(?<!<)<<(-?)[ \t]*((?:'[^'\n]*'|\"[^\"\n]*\"|\\?[\w.@%+-])+)")


class Heredoc(NamedTuple):
    """A heredoc of a line: the line it stands on (`head`, from `at` in the whole; `mark`: where in
    `head` its `<<EOF` is), where its body starts and ends, and whether its delimiter is quoted."""

    head: str
    at: int
    mark: tuple[int, int]
    start: int
    end: int
    quoted: bool


def heredocs(line: str) -> Iterator[Heredoc]:
    """Each heredoc of a line, one in another's body too. Two on one line follow each other; one
    with no closing line runs to the line's end."""
    after: dict[int, int] = {}  # (a head line's next body: `cat <<A <<B`)
    for found in _HEREDOC.finditer(line):
        head_start = line.rfind("\n", 0, found.start()) + 1
        head_end = line.find("\n", found.end())
        if head_end < 0:
            break
        word = found[2]
        delimiter = re.sub(r"['\"\\]", "", word)
        start = after.get(head_start, head_end + 1)
        tabs = r"\t*" if found[1] else ""
        close = re.compile(rf"^{tabs}{re.escape(delimiter)}\r?$", re.M).search(line, start)
        end = close.start() if close else len(line)
        after[head_start] = close.end() + 1 if close else len(line)
        mark = (found.start() - head_start, found.end() - head_start)
        yield Heredoc(line[head_start:head_end], head_start, mark, start, end, word != delimiter)
