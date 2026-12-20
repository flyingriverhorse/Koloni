"""The git tool's stage of only the chat Orchestrator's own changes of a file (`stage` with `own`,
G114): live, a cheap model asked to commit only its own lines of a file that held the user's
unfinished block too wrote a patch by hand twice ("corrupt patch at line 17"), and the job stayed
half done. KOLONİ has what that takes - the text of each of its writes (`FileChange`) - so it builds
the content itself, mechanically: the file as the index holds it with the chat's own writes since
then replayed on it (`_applied`: each changed run of lines where it stands there unchanged), and
writes that to the index alone (`git hash-object`, `git update-index`: exact bytes on stdin, no
shell, none of the repository's hooks or filters). The file in the folder is not touched: the
rest of its changes stays there, uncommitted.

Where it cannot be done exactly it guesses nothing: the file is left as it was and why is said in
one sentence (`WHY_*`) - the old way (a patch by a command, or asking the user) stands for it.
"""

import difflib
import os
from pathlib import Path

from app import git
from app.agent import waiting
from app.workspace import copies, sha256_text

MOST = 2**20  # (a write's text is kept up to 1 MiB: a bigger file is never built)
# Why a file's own changes were not staged alone - after "{path}: nothing of it was staged - ".
WHY_STAGED = "it is staged already: unstage it first (the git tool), then stage your own changes"
WHY_GONE = "it is not in the folder"
WHY_LINK = "git holds it as a link or a submodule, not as a file"
WHY_CONFLICT = "it is in conflict"
WHY_BIG = "it is over 1 MiB"
WHY_TEXT = "it is not text KOLONİ can read line by line"
WHY_FILTER = "its attributes run the filter {} as it is staged"
WHY_DIGESTS = "KOLONİ keeps only digests of a write of yours there, not its text"
WHY_DELETED = "a write of yours there deleted it"
WHY_ENDS = (
    "its line ends in the folder and in git differ, and git keeps them as they are: whose lines "
    "are whose cannot be told"
)
WHY_OVERLAP = (
    "a change of yours touches lines that changes KOLONİ has no record of you making changed too "
    "(near line {n})"
)
WHY_AGAIN = (
    "lines you wrote there were changed again after you wrote them, by changes KOLONİ has no "
    "record of you making (near line {n})"
)
WHY_NONE = "no change of yours is left in it beyond what git holds already"
# What the tool says of each file (`staged`).
OWN_STAGED = (
    "Staged your own changes in {path} ({n} changed part{s}); the rest stays uncommitted in the "
    "file: {rest} (git diff -- {path} shows it)."
)
OWN_WHOLE = "Staged your own changes in {path} ({n} changed part{s}): the whole of its change."
NOT_STAGED = (
    "{path}: nothing of it was staged - {why}. To commit only your own lines, stage a patch of "
    "them with a command (git apply --cached - the user is asked about a patch), or ask the user."
)
THEIRS = (
    "{path}: nothing of it was staged - KOLONİ has no record of you changing it in this chat: its "
    "uncommitted changes are not yours."
)
# The blob each file's own changes went into the index as, by (project, `path_key`): a commit of
# it is no file "staged only in part" whose lines KOLONİ cannot tell (`ours`).
# shortcut: in memory only - after a restart such a commit is said as staged in part; keep it on the
# command's record if that misleads.
_STAGED: dict[tuple[str, str], str] = {}


def staged(
    factory, cid: str | None, root: Path, paths: list[str], filters: list[str], no_hooks: Path
) -> str:
    """The git tool's stage with `own`, of `paths` (as `git.sorted_to_stage` took them): a file
    whose change is wholly the chat's own writes (`waiting.whose`) staged whole, as a plain stage
    does (with `filters`, the ones asked about); one that holds others' changes too, its own alone
    (`built`, `put`) - or why not, and the old way for it; one the chat never wrote, nothing. What
    was done, a line a file. Blocking: it reads and writes git's index."""
    writes = waiting.own_writes(factory, cid)
    seen = git.state(root)
    if seen is None:
        raise git.Refused(git.NO_ANSWER_HERE)
    by = {path: waiting.whose(root, path, writes.get(waiting.path_key(path))) for path in paths}
    said = []
    if whole := [path for path in paths if by[path] == "yours"]:
        later = git.stage(root, whole, no_hooks=no_hooks, filters=filters)
        taken = [path for path in whole if path not in later]
        said.append(f"Staged {len(taken)}: {', '.join(taken)}" if taken else "")
    on = {waiting.path_key(one["path"]) for one in seen["staged"]}
    for path in [one for one in paths if by[one] != "yours"]:
        if by[path] == "theirs" or cid is None:
            said.append(THEIRS.format(path=path))
            continue
        made = (
            WHY_STAGED
            if waiting.path_key(path) in on
            else built(root, path, waiting.own_texts(factory, cid, path))
        )
        if isinstance(made, str):
            said.append(NOT_STAGED.format(path=path, why=made))
            continue
        content, mode, words = made
        put(root, path, content, mode, no_hooks)
        said.append(words)
    return "\n".join(one for one in said if one)


class Unclear(Exception):
    """A change that cannot be put on the lines it is given exactly: near which line."""

    def __init__(self, line: int):
        super().__init__(line)
        self.line = line


def _applied(target: list[str], before: list[str], after: list[str]) -> list[str]:
    """`after`'s change from `before` put on `target` (lists of lines): each changed run of
    `before` replaced where it stands in `target` unchanged; one inserted goes beside the line it
    followed or the one it came before, whichever `target` still holds unchanged; one `target`
    holds already as `after` has it is left. Unclear (near a line of `after`) where `target` changed
    that run otherwise, or nothing tells where it goes."""
    if target == before:
        return list(after)
    at: dict[int, int] = {}
    for i, j, n in difflib.SequenceMatcher(
        None, before, target, autojunk=False
    ).get_matching_blocks():
        at.update((i + k, j + k) for k in range(n))
    edits: list[tuple[int, int, list[str]]] = []
    ops = difflib.SequenceMatcher(None, before, after, autojunk=False).get_opcodes()
    for tag, i1, i2, j1, j2 in ops:
        if tag == "equal":
            continue
        prev = at.get(i1 - 1) if i1 else -1
        nxt = at.get(i2) if i2 < len(before) else len(target)
        inner = [at.get(i) for i in range(i1, i2)]
        first = inner[0] if inner else None
        if first is not None and inner == list(range(first, first + len(inner))):
            edits.append((first, first + len(inner), after[j1:j2]))  # (there, unchanged)
        elif (
            all(one is None for one in inner)
            and prev is not None
            and nxt is not None
            and _within(target[prev + 1 : nxt], after[j1:j2])
        ):
            continue  # (there already, as it has it: a write committed since, or done twice)
        elif not inner and (prev is None or nxt is None or nxt == prev + 1):
            spot = prev + 1 if prev is not None else nxt
            if spot is None:  # (neither line beside it stands unchanged)
                raise Unclear(j1 + 1)
            edits.append((spot, spot, after[j1:j2]))  # (beside the line it still has)
        else:
            raise Unclear(j1 + 1)
    done = list(target)
    for (start, end, _lines), later in zip(edits, [one[0] for one in edits[1:]], strict=False):
        if end > later:  # (two runs on one place: never guessed in what order)
            raise Unclear(start + 1)
    for start, end, lines in reversed(edits):
        done[start:end] = lines
    return done


def _within(gap: list[str], lines: list[str]) -> bool:
    """Whether `lines` stand in `gap`, one after the other (none: always)."""
    n = len(lines)
    return any(gap[at : at + n] == lines for at in range(len(gap) - n + 1)) if n else True


def _parts(was: list[str], now: list[str]) -> list[tuple[int, int]]:
    """The changed parts from `was` to `now`: each as the lines of `now` it spans (1-based, end
    included; (n, n - 1) for lines taken out after line n)."""
    ops = difflib.SequenceMatcher(None, was, now, autojunk=False).get_opcodes()
    return [(j1 + 1, j2) for tag, _i1, _i2, j1, j2 in ops if tag != "equal"]


def _said(parts: list[tuple[int, int]]) -> str:
    """`_parts` as words: "lines 3-5, line 9, lines taken out after line 12"."""
    words = [
        f"line {one}"
        if one == end
        else f"lines {one}-{end}"
        if end > one
        else f"lines taken out after line {end}"
        for one, end in parts
    ]
    return ", ".join(words[:8]) + (f" and {len(words) - 8} more" if len(words) > 8 else "")


def _turns_crlf(root: Path, exe: str, path: str, off: dict) -> bool:
    """Whether git, staging this path, turns a CRLF into an LF (`core.autocrlf`, `eol`, `text` -
    asked of git itself: `hash-object --path`, no driver run, nothing written)."""
    turned = git._fed(root, exe, b"a\r\n", "hash-object", f"--path={path}", "--stdin", **off)
    plain = git._fed(root, exe, b"a\n", "hash-object", "--no-filters", "--stdin", **off)
    return turned[0] == 0 and turned[1].strip() == plain[1].strip()


def _entry(root: Path, exe: str, path: str) -> tuple[str, int] | None:
    """The index's entry of `path`: (mode, stage); None where it holds none."""
    code, out, _said = git._in(root, exe, "ls-files", "-s", "-z", "--", path)
    first = out.split(b"\0")[0].decode("utf-8", "surrogateescape") if code == 0 else ""
    if not first:
        return None
    mode, _sha, stage = first.split("\t")[0].split(" ")
    return mode, int(stage)


def built(root: Path, path: str, rows: list[tuple]) -> tuple[bytes, str, str] | str:
    """The content `path` is staged with (the index's, with the chat's own writes `rows` since -
    `waiting.own_texts`'s - replayed on it), its mode and what is said of it; or why not
    (`WHY_*`). Blocking: it reads git."""
    exe, _folder = git.repository(root)
    entry = _entry(root, exe, path)
    read = _texts(root, path, entry)
    if isinstance(read, str):
        return read
    index, now = read
    writes = _since(root, path, rows)
    if isinstance(writes, str):
        return writes
    # (each text in the form git stages it in: its line ends as git turns them - asked of git)
    turn = _turns_crlf(root, exe, path, git._no_filters(root, exe, git.SHORT_SECONDS))
    if ("\r\n" in index) != ("\r\n" in now) and not turn or turn and "\r\n" in index:
        return WHY_ENDS
    form = (lambda text: text.replace("\r\n", "\n")) if turn else (lambda text: text)
    was, there = index.splitlines(keepends=True), form(now).splitlines(keepends=True)
    target = was
    try:
        for before, after in writes:
            target = _applied(target, form(before).splitlines(True), form(after).splitlines(True))
    except Unclear as unclear:
        return WHY_OVERLAP.format(n=unclear.line)
    # (what it stages must be in the file as it is now: each of its changes there, unchanged)
    try:
        if (again := _applied(there, was, target)) != there:
            return WHY_AGAIN.format(n=_first_off(again, there))
    except Unclear as unclear:
        return WHY_AGAIN.format(n=unclear.line)
    if target == was:
        return WHY_NONE
    own, rest = _parts(was, target), _parts(target, there)
    n, s = len(own), "" if len(own) == 1 else "s"
    said = (
        OWN_STAGED.format(path=path, n=n, s=s, rest=_said(rest))
        if rest
        else OWN_WHOLE.format(path=path, n=n, s=s)
    )
    return "".join(target).encode("utf-8"), _mode(entry, root / path), said


def _texts(root: Path, path: str, entry: tuple[str, int] | None) -> tuple[str, str] | str:
    """`path` as the index holds it ("" where it holds none) and as the folder does, as text; or
    why it cannot be built (`WHY_*`)."""
    if entry is not None and entry[0] in ("120000", "160000"):
        return WHY_LINK
    if entry is not None and entry[1] != 0:
        return WHY_CONFLICT
    if names := git.staging_filters(root, [path]):
        return WHY_FILTER.format(", ".join(names))
    disk = root / path
    if copies._is_link(disk) or not disk.is_file():
        return WHY_GONE
    if disk.stat().st_size > MOST:
        return WHY_BIG
    held = git.blob_at(root, "", path, MOST, filters=False) if entry is not None else b""
    if held is None:
        return WHY_BIG
    try:
        index, now = held.decode("utf-8"), disk.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        return WHY_TEXT
    return WHY_TEXT if "\0" in index or "\0" in now else (index, now)


def _mode(entry: tuple[str, int] | None, disk: Path) -> str:
    """The index's mode for the file: its entry's; a new one's as `git add` gives it."""
    if entry is not None:
        return entry[0]
    return "100755" if os.name != "nt" and os.access(disk, os.X_OK) else "100644"


def _first_off(one: list[str], other: list[str]) -> int:
    """The first line (1-based) where two lists of lines differ."""
    pairs = enumerate(zip(one, other, strict=False))
    return next((n + 1 for n, (a, b) in pairs if a != b), min(len(one), len(other)) + 1)


def _since(root: Path, path: str, rows: list[tuple]) -> list[tuple[str, str]] | str:
    """The chat's own writes of `path` since what HEAD holds of it, as texts (before, after) - those
    before the last that left the file as HEAD has it, or began from that, are in HEAD already; or
    why they cannot be used (`WHY_DIGESTS`, `WHY_DELETED`)."""
    start = waiting.held_as(root, "HEAD", path) or set()
    cut = 0
    for n, (_kind, before_sha, after_sha, _before, _after) in enumerate(rows):
        if after_sha in start:
            cut = n + 1
        elif before_sha in start:
            cut = n
    texts = []
    for kind, before_sha, after_sha, before, after in rows[cut:]:
        if kind == "delete":
            return WHY_DELETED
        if sha256_text(before) != before_sha or sha256_text(after) != after_sha:
            return WHY_DIGESTS
        texts.append((before or "", after))
    return texts


def put(root: Path, path: str, content: bytes, mode: str, no_hooks: Path) -> None:
    """`content` into the index as `path` - exact bytes, no filter, none of the repository's hooks;
    the file in the folder untouched. Refused with git's words."""
    exe, _folder = git.repository(root)
    off = git._no_filters(root, exe, git.SHORT_SECONDS)
    code, out, said = git._fed(
        root,
        exe,
        content,
        "hash-object",
        "-w",
        "--no-filters",
        "--stdin",
        seconds=git.SHORT_SECONDS,
        **off,
    )
    if code != 0:
        raise git.Refused(f"git hash-object failed: {git._text(out, said)[-git.TAIL :]}")
    blob = out.decode("ascii").strip()
    line = f"{mode} {blob}\t".encode() + path.encode("utf-8", "surrogateescape") + b"\0"
    with git._hookless(no_hooks) as hooks:
        code, out, said = git._fed(
            root,
            exe,
            line,
            *hooks,
            "update-index",
            "-z",
            "--index-info",
            seconds=git.SHORT_SECONDS,
            **off,
        )
    if code != 0:
        raise git.Refused(f"git update-index failed: {git._text(out, said)[-git.TAIL :]}")
    _STAGED[(os.path.normcase(str(root.resolve())), waiting.path_key(path))] = blob


def ours(root: Path, path: str) -> bool:
    """Whether what the index holds of `path` is what `put` last wrote there (a commit of it holds
    only the chat's own changes of it, as staged by the git tool)."""
    blob = _STAGED.get((os.path.normcase(str(root.resolve())), waiting.path_key(path)))
    if blob is None:
        return False
    try:
        exe, _folder = git.repository(root)
        code, out, _said = git._in(root, exe, "rev-parse", "-q", "--verify", f":{path}")
    except git.Refused:
        return False
    return code == 0 and out.decode("ascii", "replace").strip() == blob
