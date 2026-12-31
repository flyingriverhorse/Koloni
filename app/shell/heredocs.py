"""Where the heredocs of a line stand (`heredocs`) - out of `app.shell.commands`."""

import re
from collections.abc import Iterator
from typing import NamedTuple

_MARK = re.compile(r"(?<!<)<<(?!<)")
# A mark and its delimiter as sh reads it: ended by a space, a tab, an operator or the line's end
# alone (a form feed or a no-break space is of the word), no `\\` or other quote in a quoted one.
_HEREDOC = re.compile(
    r"<<(-?)[ \t]*((?:'[^'\"\\\r\n]*'|\"[^'\"\\\r\n]*\"|\\?[\w.@%+-])+)(?=[ \t;&|<>()]|\r?\n)"
)

# What of a line before a `<<` a shell reads as one word's text: quoted, escaped. A `"..."` that
# holds a `$(` still open is none (`"$(cat <<'EOF'`).
_TEXT = re.compile(r"\$'(?:[^'\\]|\\.)*'|'[^']*'|\"(?:[^\"\\$]|\\.|\$\([^()\"]*\)|\$(?!\())*\"|\\.")
# ...and what makes the `<<` no here-document: a comment, a `\\` before it, a `${` or a sum open.
_NONE_HERE = re.compile(r"(?:^|[\s;&|()<>])#|\\$|\$\{[^}]*$|\$\[[^\]]*$|\(\((?!.*\)\))")
# What lets PowerShell read a `<<` as text, and then what stands under it as commands: its curly
# quotes, `--%`, a comment where sh sees none, a quote that one of the two shells escapes.
_PS_READS = re.compile(r"[\u2018-\u201e]|--%|<#|[{},=]#|[\\`]['\"]")
_COMMENT = r"(?:^|(?<=[\s;&|()]))#[^\n]*"
_WHOLE = re.compile(rf"(?m){_COMMENT}|{_TEXT.pattern}")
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


def _balanced(text: str) -> bool:
    """Whether a text leaves no quote open, its comments aside."""
    return not re.search(r"['\"]", _WHOLE.sub("_", text))


def _without(line: str, start: int, end: int, bodies: list[list[int]]) -> str:
    """`line` from `start` to `end`, without the heredocs' bodies in it."""
    left = ""
    for body_start, body_end, _to in sorted(bodies):
        if start <= body_start < end:
            left, start = left + line[start:body_start], body_end
    return left + line[start:end]


def heredocs(line: str) -> Iterator[Heredoc]:
    """Each heredoc of a line, one in another's body too. Two on one line follow each other; one
    with no closing line runs to the line's end. One not read surely - its delimiter not to its
    end (`<<E:F`), a quote open from a line before it, a head PowerShell may read as text
    (`_PS_READS`) - is none, and so is every one after it in the same text (it may stand in that
    one's body): what stands under them is read as commands."""
    after: dict[int, int] = {}  # (a head line's next body: `cat <<A <<B`)
    # (the texts a `<<` may stand in, the line and each body: start, end, how far its quotes are
    # read - past its end: no `<<` in it is read any more)
    texts = [[0, len(line), 0]]
    for mark in _MARK.finditer(line):
        at = mark.start()
        text = next(one for one in reversed(texts) if one[0] <= at < one[1])
        if text[2] > text[1]:
            continue
        head_start = line.rfind("\n", 0, at) + 1
        head_end = line.find("\n", at)
        if head_end < 0:
            break
        head = line[head_start:head_end]
        outside = _without(line, text[2], head_start, texts[1:])
        if not _balanced(outside) or _PS_READS.search(outside + head):
            text[2] = len(line) + 1
            continue
        text[2] = head_start
        if not _starts(line[head_start:at]):
            if not _balanced(head):  # (in quotes that its line does not close: which, is not sure)
                text[2] = len(line) + 1
            continue
        if one := _read(line, at, head_start, head, after):
            texts.append([one.start, one.end, one.start])
            yield one
        else:
            text[2] = len(line) + 1


def _read(line: str, at: int, head_start: int, head: str, after: dict[int, int]) -> Heredoc | None:
    """The heredoc whose `<<` stands at `at`; None where it is not read surely."""
    found = _HEREDOC.match(line, at)
    # (sh joins a line continued with `\\` before a body begins: such a one is read as commands)
    if (
        found is None
        or head.endswith(("\\", "\\\r"))
        or line.endswith(("\\\n", "\\\r\n"), 0, head_start)
    ):
        return None
    word = found[2]
    delimiter = re.sub(r"['\"\\]", "", word)
    start = after.get(head_start, head_start + len(head) + 1)
    tabs = r"\t*" if found[1] else ""
    close = re.compile(rf"^{tabs}{re.escape(delimiter)}\r?$", re.M).search(line, start)
    end = close.start() if close else len(line)
    # (in an unquoted one sh joins `E\\` and `OF` to its closing line; in a call bash closes one at
    # `EOF)`; a `\r` on one of its two lines alone closes it in Git Bash, not in another)
    body = line[start:end] if word != delimiter else re.sub(r"\\\r?\n", "", line[start:end])
    if re.search(rf"(?m)^{tabs}{re.escape(delimiter)}(?:\r?$|[)`])", body):
        return None
    if close and close.end() < len(line) and close[0].endswith("\r") != head.endswith("\r"):
        return None
    after[head_start] = close.end() + 1 if close else len(line)
    mark = (at - head_start, found.end() - head_start)
    return Heredoc(head, head_start, mark, start, end, word != delimiter)
