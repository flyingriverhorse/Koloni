"""Where the heredocs of a line stand (`heredocs`) - out of `app.shell.commands`."""

import re
from collections.abc import Iterator
from typing import NamedTuple

_HEREDOC = re.compile(
    r"(?<!<)<<(-?)[ \t]*((?:'[^'\n]*'|\"[^\"\n]*\"|\\?[\w.@%+-])+)(?![^\s;&|<>()])"
)

# What of a line before a `<<` a shell reads as one word's text: quoted, escaped. A `"..."` that
# holds a `$(` still open is none (`"$(cat <<'EOF'`).
_TEXT = re.compile(r"\$'(?:[^'\\]|\\.)*'|'[^']*'|\"(?:[^\"\\$]|\\.|\$\([^()\"]*\)|\$(?!\())*\"|\\.")
# ...and what makes the `<<` no here-document: a comment, a `\\` before it, a `${` or a sum open.
_NONE_HERE = re.compile(r"(?:^|[\s;&|()<>])#|\\$|\$\{[^}]*$|\$\[[^\]]*$|\(\((?!.*\)\))")
_IN_A_CALL = re.compile(r"\"[^'\"]*\$\((?!\()[^)'\"]*$")


class Heredoc(NamedTuple):
    """A heredoc of a line: the line it stands on (`head`, from `at` in the whole; `mark`: where in
    `head` its `<<EOF` is), where its body starts and ends, and whether its delimiter is quoted."""

    head: str
    at: int
    mark: tuple[int, int]
    start: int
    end: int
    quoted: bool


def _starts(before: str) -> bool:
    """Whether a `<<` after `before` on its line starts a heredoc: not in quotes, but for a call in
    them (`-m "$(cat <<'EOF'`), nor where `_NONE_HERE` stands."""
    read = _TEXT.sub("_", before)
    stray = re.search(r"['\"]", read)
    return not _NONE_HERE.search(read) and (
        stray is None or bool(_IN_A_CALL.fullmatch(read, stray.start()))
    )


def heredocs(line: str) -> Iterator[Heredoc]:
    """Each heredoc of a line, one in another's body too. Two on one line follow each other; one
    with no closing line runs to the line's end. One whose delimiter is not read to its end
    (`<<E:F`) is none: what stands under it is read as commands.
    shortcut: a quote that an earlier line opened is not seen; read the lines before it if met."""
    after: dict[int, int] = {}  # (a head line's next body: `cat <<A <<B`)
    for found in _HEREDOC.finditer(line):
        head_start = line.rfind("\n", 0, found.start()) + 1
        head_end = line.find("\n", found.end())
        if head_end < 0:
            break
        if not _starts(line[head_start : found.start()]):
            continue
        # (sh joins a line continued with `\\` before a body begins: such a one is read as commands)
        if line.endswith(("\\", "\\\r"), head_start, head_end) or line.endswith(
            ("\\\n", "\\\r\n"), 0, head_start
        ):
            continue
        word = found[2]
        delimiter = re.sub(r"['\"\\]", "", word)
        start = after.get(head_start, head_end + 1)
        tabs = r"\t*" if found[1] else ""
        close = re.compile(rf"^{tabs}{re.escape(delimiter)}\r?$", re.M).search(line, start)
        end = close.start() if close else len(line)
        # (in an unquoted one sh joins `E\\` and `OF` to its closing line: read as commands)
        if word == delimiter and re.search(
            rf"(?m)^{tabs}{re.escape(delimiter)}$", line[start:end].replace("\\\n", "")
        ):
            continue
        after[head_start] = close.end() + 1 if close else len(line)
        mark = (found.start() - head_start, found.end() - head_start)
        yield Heredoc(line[head_start:head_end], head_start, mark, start, end, word != delimiter)
