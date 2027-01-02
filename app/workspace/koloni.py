"""`.koloni/` in a folder: its rules (`memory.RULES_FILE`), in git with it where its .gitignore
does not leave `.koloni/` out (one KOLONİ made a repository leaves it out: `git.first_commit`).
KOLONİ's own page writes it, when the user saves them - never on opening a folder. An agent may
write it as any file (0.2.2): the next ones are told it as the folder's, never as the user's words
(`FOLDER_RULES_HEAD`), and Full auto's judge goes by the saved ones. Beside them KOLONİ's own
folders (`workspace.OWN`), made as KOLONİ needs one (`own_folder`), with `.koloni/.gitignore` so
git ignores them. What it holds is read as the Workspace reads a file: no link followed, no
other name of a file elsewhere.
shortcut: `ProjectOut.koloni` reads a file per project each time projects are listed - slow on
a network drive; keep what was read by the file's time if that is met.

Plain functions: they read and write files."""

import contextlib
import os
import threading
import time
from collections.abc import Callable
from pathlib import Path

from app import memory
from app.teams.team import quoted
from app.workspace import (
    MAX_READ_BYTES,
    _name,
    has_other_names,
    project_files,
    stray_in_koloni,
)
from app.workspace.views import Refused

FOLDER = ".koloni"
# What KOLONİ itself last wrote in a folder's `.koloni/` (None: removed), by (the folder as it
# resolves, the path in it): no agent's doing, so no CLI's change on its record (`_record_found`).
# The last two: a look may have read the one before (`its_own`).
# shortcut: three within one look are not told apart; keep more if a CLI is seen credited so.
WROTE: dict[tuple[str, str], tuple[bytes | None, ...]] = {}
INSTRUCTIONS = ("AGENTS.md", "CLAUDE.md")
_new_names = threading.Lock()  # one `write_new` at a time: two never choose the same free name


def _text(root: str, rel: str) -> tuple[str | None, str | None]:
    """A file's text (None when it is not there or not read), and why it is not read."""
    try:
        read = project_files.text_of(root, rel)
    except Refused as refused:
        return None, None if str(refused) == "no such file" else str(refused)
    if read["text"] is not None:
        return read["text"], None
    return None, (
        f"it is larger than {project_files.MAX_READ_BYTES // 1024} KiB"
        if read["too_large"]
        else "it is not text"
    )


def state(project) -> dict:
    """What the folder's `.koloni/` holds, as the Project page shows it: whether its rules are
    read, the rules, and why they are not. (A settings.json from before 0.2.1, which said where
    commands run, is read no more.)"""
    rules = memory.rules_file(project.root_path)[0]
    unread = memory.rules_unread(project.root_path)
    return {
        "rules_kept": rules is not None,
        "rules": rules or None,
        "broken": [unread] if unread else [],
    }


# What of `.koloni/` is the project's, as any file of it: its rules, designs, plans and guides.
DOCS = ("rules.md", "specs", "plans", "knowledge", "recipes")


def scratch(rel: str) -> bool:
    """Whether a path in the project is in `.koloni/` and none of the project's documents there
    (`DOCS`): KOLONİ's own folders, what agents tried or sketched, and whatever else a
    command left there (a browser's profile). No change of the project's to count."""
    parts = rel.replace("\\", "/").removeprefix("./").split("/")
    return (
        len(parts) > 1
        and _name(parts[0]) == ".koloni"
        and (_name(parts[1]) not in DOCS or stray_in_koloni(rel))
    )


def its_own(root: str, rel: str, found: bytes | None) -> bool:
    """Whether what a look found in a file of the folder (as it resolves) is KOLONİ's own write: its
    last - or the one before, read just before the last came, which is there now. (That one back in
    the file is somebody's undo.)"""
    wrote = WROTE.get((root, rel), ())
    if found not in wrote or found == wrote[-1]:
        return found in wrote
    target = Path(root) / rel
    with project_files.held(target), contextlib.suppress(OSError):
        return target.read_bytes() == wrote[-1]
    return wrote[-1] is None  # (not there to read: removed, as the last did)


def _written(target: Path, temp: Path, name: str, data: bytes | None) -> None:
    """`write`'s own write: `data` into `target` by way of `temp`, or `target` removed (None)."""
    if data is None:
        target.unlink(missing_ok=True)
        # (An empty .koloni/, or an empty .koloni/recipes/ in it, is not left behind.)
        for folder in target.parents[: name.count("/") + 1]:
            with contextlib.suppress(OSError):
                folder.rmdir()
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    # Whole or not at all: a half-written file would be broken for git and the page.
    temp.unlink(missing_ok=True)  # (never written through one a command left there)
    try:
        temp.write_bytes(data)
        os.replace(temp, target)
    except OSError:
        with contextlib.suppress(OSError):
            temp.unlink()
        raise


def _once(root: Path, name: str, data: bytes | None, changed: Callable | None) -> None:
    """One try of `write`, whole: every check, the read, the change and the swap."""
    rel = f"{FOLDER}/{name}"
    target = project_files._where(root, rel)
    if target.exists() and has_other_names(target):
        raise Refused(422, "it is another name of a file elsewhere")
    if changed is not None:
        if not target.is_file() or target.stat().st_size > MAX_READ_BYTES:
            raise Refused(422, "it is gone, no file or too large")
        # shortcut: what another program saves in the millisecond from here to the swap is lost;
        # compare the file's time right before the swap if that is met.
        if (data := changed(was := target.read_bytes())) == was:
            return
    before = WROTE.get((str(root), rel), ())
    WROTE[(str(root), rel)] = (*before[-1:], data)
    try:
        _written(target, target.with_name(f"{target.name}.koloni-tmp"), name, data)
    except OSError:
        WROTE[(str(root), rel)] = before
        raise


def write(
    root: str, name: str, text: str | None, changed: Callable[[bytes], bytes] | None = None
) -> None:
    """Write a file of the folder's `.koloni/`, or remove it when `text` is None; with `changed`,
    the file that is there as that leaves it, byte for byte (`text` is not read then).
    It is never written through a link, and never over another name of a file elsewhere. Refused
    (422) says why it was not."""
    rel = f"{FOLDER}/{name}"
    top = Path(root).resolve()
    data = None if text is None else f"{text}\n".encode()  # (\n, not this machine's: git's)
    try:
        # (No read of it by this server is open meanwhile. Windows refuses to replace or remove a
        # file another program has open - an editor, a virus scan: tried again, 5 times in all,
        # 0.1 s apart. Elsewhere a refusal is the folder's own: said at once.)
        with project_files.held(top / rel):
            for left in range(4, -1, -1):
                try:
                    _once(top, name, data, changed)
                    return
                except PermissionError:
                    if os.name != "nt" or not left:
                        raise
                    time.sleep(0.1)
    except Refused as exc:
        why = (
            "a link, or a place KOLONİ does not open, is in its path" if exc.status == 404 else exc
        )
        raise Refused(422, f"{rel} could not be written: {why}") from None
    except OSError as exc:  # (its reason only: its message names the user's folders - shown)
        raise Refused(422, f"{rel} could not be written: {exc.strerror or exc}") from None


def write_new(root: str, folder: str, stem: str, text: str) -> str:
    """`text` as a new file of the folder's `.koloni/<folder>/`: `<stem>.md`, numbered (`-2`) where
    one is there - none is ever written over. Its path in the project. Refused as `write` is.
    shortcut: a name another program takes between the look and the write is written over; link the
    temp file into place if that is met."""
    top = Path(root).resolve()
    n, name = 1, f"{folder}/{stem}.md"
    with _new_names:
        if not top.is_dir():  # (never made again by the write)
            raise Refused(422, f"{FOLDER}/{name} could not be written: the folder is gone")
        while os.path.lexists(top / FOLDER / name):  # (a link there too, wherever it leads)
            n += 1
            name = f"{folder}/{stem}-{n}.md"
        write(root, name, text)
    return f"{FOLDER}/{name}"


def save_rules(root: str, rules: str | None) -> None:
    """Save rules.md, keeping a file that is not read (a hand's edit, a merge's conflict) as it
    is: the page says so, and what is saved in KOLONİ changes all the same. An empty one (None) is
    taken away."""
    if memory.rules_file(root)[1] is None:
        write(root, "rules.md", rules)


# What `.koloni/.gitignore` holds for KOLONİ's own folders (`workspace.OWN` but the old `tmp`), and
# the file itself - so that none shows in `git status` (`?? .koloni/`) where the user keeps no other
# `.koloni` file. (Not `.git/info/exclude`: a folder with no git gets them too. KOLONİ's worktrees
# and copies in `.koloni/` are told to the repository's own too, where git is: `copy_git.exclude`.)
# And those two - a git-less project's copies stay ignored if it gets git later. And an agent's
# sketches for the user to choose from (the skill `brainstorming`): never what gets built. Nor what
# it tried (`copies.TRIES`).
IGNORED = ("browser/", "images/", ".gitignore", "worktrees/", "copies/", "drafts/", "tries/")


def own_folder(root: str, name: str) -> None:
    """Make KOLONİ's own folder `.koloni/<name>` (`workspace.OWN`) where KOLONİ needs it, git made
    to ignore it by `.koloni/.gitignore` (`ignored`). Never on opening a folder: an untouched
    project gets no `.koloni/`. A folder that cannot take it (a link, read-only) is left as it is:
    the caller's own look says so."""
    with contextlib.suppress(Refused, OSError):
        project_files._where(Path(root).resolve(), f"{FOLDER}/{name}").mkdir(
            parents=True, exist_ok=True
        )
        ignored(root)


def ignored(root: str) -> None:
    """Make `.koloni/.gitignore` hold each line of `IGNORED`.
    One missing is added after what it holds, whose bytes stay as they are. It is never written
    through a link, nor over another name of a file elsewhere (`_where`, `write`). One that is
    not UTF-8 text is left as it is."""
    with contextlib.suppress(Refused, OSError, UnicodeDecodeError):
        place = project_files._where(Path(root).resolve(), f"{FOLDER}/.gitignore")
        body = place.read_bytes().decode("utf-8") if place.is_file() else ""
        if missing := [one for one in IGNORED if one not in body.splitlines()]:
            ends = "" if not body or body.endswith("\n") else "\n"
            write(root, ".gitignore", body + ends + "\n".join(missing))


def instructions(root: str, part: str = "") -> str:
    """The folder's own instructions for agents, as the lead is given them.
    They are its AGENTS.md, else its CLAUDE.md, as one quoted string, which no heading in it can
    step out of; "" when it has neither. `part` names a part of the folder ("core/") whose
    instructions are used instead.
    shortcut: at most MAX_RULES (1500) characters, as the user's rules; raise it when real
    AGENTS.md files are cut.
    shortcut: a command writes AGENTS.md or CLAUDE.md unasked at Full auto when it does not name
    it (`NOT_WRITTEN_UNATTENDED`'s shortcut) - and the next lead reads what it wrote."""
    for name in INSTRUCTIONS:
        text = (_text(root, part + name)[0] or "").strip()
        if text:
            cut = (
                f" - only its first {memory.MAX_RULES} characters"
                if (len(text) > memory.MAX_RULES)
                else ""
            )
            whose = f"The folder {quoted(part)}'s" if part else "This folder's"
            return (
                f"{whose} {name}, its instructions for agents working in it, the "
                f"file's text as one quoted string{cut}:\n{quoted(text[: memory.MAX_RULES])}"
            )
    return ""
