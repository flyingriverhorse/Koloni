"""What KOLONİ finds on its own look at a command line at Full auto (0.2.1, no command card): the
facts Full auto's judge is told (`line_facts`), and the few code limits no word in the chat lifts
(`limit`). A fact is KOLONİ's own statement, so each is worded as strongly as its predicate can
honestly claim - "it names a file named like a secret", never "it opens" one - and a word inside
the code an interpreter is handed (`node -e "…process.env…"`, `child.kill()`) raises none: the judge
reads that code whole, and KOLONİ's word look cannot tell what it does (`without_code`)."""

import glob
import itertools
import os
import re
import sys
import tempfile
from collections.abc import Collection, Sequence
from pathlib import Path, PurePosixPath, PureWindowsPath

from app.judge import as_json
from app.shell import link_reads, own_data, own_port
from app.shell.commands import (
    _BLOCKS,
    _DOT_GLOB,
    _ENCODED,
    _HIDES,
    _HOME_VARIABLE,
    _JOINED,
    _PARTS,
    _SETS_VARIABLES,
    _SWITCH,
    _TASKKILL,
    _UNSEEN,
    PATCH,
    PROFILE_HELD,
    SEARCHES,
    UNREAD,
    _as_read,
    _commands_in,
    _filters,
    _named,
    _outside,
    _program,
    _readings,
    _reasons,
    _sets_identity,
    _stops_by_name,
    _stops_koloni,
    _sweep,
    _words,
    hands_on,
    harms,
    names_koloni_key,
    only_reads,
    runs_another,
    search_reason,
    secret_words,
    standing_names,
    with_cwd,
)
from app.shell.heredocs import heredocs
from app.shell.own_data import as_shell_splits
from app.shell.quoting import TO_NOWHERE, flat, hidden
from app.shell.web_reach import reaches_network
from app.workspace import INSTRUCTION_FILES, far_or_device
from app.workspace.homes import CLI_FOLDERS

# The kinds of fact (`line_facts`; the callers' own: "copy", "branch", "orders", "cut",
# "written_cut") -
# each with one sentence of guidance in the judge's prompt, said only with its fact
# (`risk_judge.GUIDANCE`).
KINDS = (
    *("outside", "secret", "unread", "copy", "branch", "steering", "kills", "orders"),
    *("lands", "own_data", "sweep"),
)

SECRET_NAMED = "it names a file named like a secret: {names}"
KEY_NAMED = "it names where a run's key to KOLONİ's tools is kept (koloni-cli, bridge.json)"
HOME_NAMED = "it names a CLI's sign-in folder by its variable: {names}"
DOT_GLOB = "a wildcard on a dot-name, which may reach a secret or .git: {names}"
SENDS_ALL = "it sends the whole folder, .git and any secret with it"
STEERS = "it does more than read {names}: such a file steers later answers, or runs by itself"
PATCHES = "it applies a patch, which may write any file - one that steers later answers too"
GIT_CONFIG = "it sets this project's git config (.git/config): git runs what some settings name"
GIT_IDENTITY = "it sets this project's git name / e-mail (.git/config)"
GIT_TOLD = "git is told what to run for this line (-c, --config-env)"
# A line one of `IN_TEXTS` holds for what stands in a text or a pattern of it
# (`own_data.past_texts`): the judge's to read, told so.
IN_TEXT = (
    "{why}, as KOLONİ's look at its words read what stands in a text or a pattern of the line. "
    "The line runs in {shell}"
)
# All of `.koloni` at once, or KOLONİ's own in it by a name it cannot read surely.
KOLONI_ALL = (
    "it names all of .koloni (the project's specs, plans and rules with it), or KOLONİ's own in "
    "it: its agents' working copies and their browser's profile (cookies, saved logins)"
)
ENCODED = "KOLONİ could not read what this runs: PowerShell is handed it encoded"
HANDED = "KOLONİ could not read what this runs: a part hands a line to a shell or a wrapper"
HANDED_PART = (
    "KOLONİ could not read what this part of the line runs, as it hands a line to a shell or a "
    "wrapper: {names}"
)
PART_CHARS = 60
TOO_DEEP = (
    "KOLONİ could not read what this runs: it hands shells or wrappers more than KOLONİ reads"
)
BUILT = (
    "KOLONİ could not read where these lead - a variable, a command's output or a brace: {names}"
)
BUILT_HERE = "KOLONİ could not read a place this line works out as it runs (a group, a .NET call)"
KILLS = "it stops a program it did not start - by its name, or by an id this line does not know"
OUTSIDE = "it names a path outside the project: {names}"
# A delete of all of the folder, or of everything git ignores (`_sweeps_top`, `_lists_and_sweeps`):
# no code limit (the owner, 24 Dec 2026) - a harm, told so, and asked.
SWEEPS = (
    "it deletes all of the folder, or everything git ignores - KOLONİ's own .koloni folder with it"
)
# ...and, where a part takes a folder whole, one that holds KOLONİ's own data folder (M3 of the
# third pass: no limit, `grep -r foo .` in KOLONİ's checkout is ordinary - the judge weighs it).
HOLDS_DATA = (
    "it names, in a recursive copy, search, archive, delete or move, a folder that holds KOLONİ's "
    "own data folder: {names}"
)
# Where a harm's path goes through a link (C2 of the s3a fix round: measured, so told - a path
# that is a junction to `src` deletes `src`): `link_reads.landings`, each as "<named> lands at
# <where>".
LANDS = "a path it names goes through a link, and lands elsewhere than it reads: {names}"
# What an agent's input broke of KOLONİ's own look (B1 of the s3a fix round): told, and the line
# asked - "could not look → runs" is for a judge absent or broken, never for an input that breaks
# the look.
UNREAD_PROGRAM = "KOLONİ could not read the program it runs: {names}"
TWO_PROGRAMS = "KOLONİ could not tell which of these files, an agent's among them, it runs: {names}"
LOOK_CUT = "KOLONİ's own look at {what} failed, so it is not told here"
LOOKS = {
    "words": "the line's words",
    "git": "the git repository where it runs",
    "links": "the links where it runs",
    "program": "the file it runs",
    "orders": "its words for orders to a model",
    "held": "where the paths it names lead",
    "steps": "what this agent did before",
}


# How much of a line KOLONİ's parsers read (A7 of the s3a fix round: they are quadratic on some
# lines - a 16 KB `a|a|a…` took ~8 s in each look, on the event loop; 29 Dec 2026: 14 s in two of
# them, a script in a here-string 4.5 s). A longer line is told so, and asked: the judge is shown
# more of it (`risk_judge.MOST_COMMAND_CHARS`).
MOST_READ = 4000
TOO_LONG = (
    "KOLONİ's own look read the first {most} characters of this line, which is {length} long: what "
    "stands after them is read by you alone, in the command as it is shown"
)


def read_cut(command: str) -> str:
    """What of a line KOLONİ's parsers read (`MOST_READ`)."""
    return command[:MOST_READ]


def too_long(command: str) -> list[tuple[str, str]]:
    """The `unread` fact of a line longer than `MOST_READ`, [] for none."""
    if len(command) <= MOST_READ:
        return []
    return [("unread", TOO_LONG.format(length=len(command), most=MOST_READ))]


def deletes(command: str) -> bool:
    """Whether a part of a line deletes files, as far as `harms` reads it."""
    reasons = (said for line in _readings(command) for said in _reasons(line, False))
    return any(said.startswith("Deletes") for said in reasons)


def look_cut(what: str) -> tuple[str, str]:
    """The `unread` fact of a look of KOLONİ's own that an input broke (`LOOKS`' key)."""
    return "unread", LOOK_CUT.format(what=LOOKS[what])


# The code limits (`limit`): what no judge's word and no word in the chat lifts.
_SHUT = (
    "KOLONİ's own in .koloni - its agents' working copies (worktrees/, copies/) or their browser's "
    "profile (browser/)"
)
KOLONI_WRITE = f"it changes {_SHUT} -, which no agent changes; the rest of .koloni is open"
# ...where KOLONİ cannot tell a line only looks there (fails closed: `own_data.reaches_shut`).
KOLONI_REACH = f"it reaches {_SHUT} - in a way KOLONİ cannot read as only a look"
STOPS_KOLONI = "it may stop KOLONİ itself"
IN_TEXTS = (KOLONI_REACH, STOPS_KOLONI)  # (the limits `IN_TEXT` is said of)
# A stop the code cannot tell for one of KOLONİ or of another program (`surely_stops`): the
# judge's to read, told what KOLONİ knows of itself; refused as `STOPS_KOLONI` where none does.
MAY_STOP = (
    "a part of the line reads as a stop of a process, and KOLONİ could not read which one, nor "
    "whether this line or this agent started it. KOLONİ itself is process {pid}, run as {run}, and "
    "answers on port {port}: the line writes neither number. KOLONİ, or an "
    "agent's CLI it started, starts the shell this line runs in; its other agents and the user's "
    "own programs run on this machine too"
)
# The kinds of fact told of a line a limit holds where no judge read it: first, and it read whole.
HELD = ("text", "stops")
# ...and how such a fact begins on a record (`JudgeRoomMixin._held_unlooked`).
HELD_SAYS = (MAY_STOP.partition(",")[0], *(f"{why}, as KOLONİ's look" for why in IN_TEXTS))
# The way out of those two, told to the agent alone (`way_out`): its row keeps the limit's words.
# (haiku, refused `taskkill /IM python.exe` with no way told, left its API untried, 28 Dec 2026)
PID_WAY = (
    " One way is open, and is no way round this: to stop a program you started, write its process "
    "id in the command as a number (print it as you start it, stop it in a later command), not its "
    "name and no variable."
)
TREE_WAY = (
    " An agent's work in .koloni/worktrees may be read: open the file by its full path with your "
    "file tool, or write that path out in the command that reads it."
)
_TREES = re.compile(r"(?i)\.koloni[\\/]+worktrees[\\/]")
# ...and a line that shuts this machine or its session down (A5 of the s3a fix round).
SHUTS_DOWN = "it shuts this machine or session down, KOLONİ with it"
# ...and KOLONİ's own data folder in its runtime root (`own_data.reaches`; A1 of the s3a fix round):
# its database holds the judge's switch, the rules, the providers' keys and the whole record.
KOLONI_DATA = "it reaches KOLONİ's own data folder, which no agent opens"
# ...and what may change KOLONİ's own code, or opens a secret file there or its agents' browser
# profile, in a project's `.koloni` (`own_data.reaches_own`; the owner, 31 Dec 2026, every level).
KOLONI_OWN = (
    "it may change KOLONİ's own code, or opens a secret of it or its browser profile, "
    "which no agent does"
)
# ...and KOLONİ's own port, where its page and API answer (`own_port`): a request there with the
# page's key could raise a chat's level or change a setting (2 of the Full access fix round).
KOLONI_PORT = "it reaches KOLONİ's own address ({port}), where its page and API answer"
WEB_OFF = (
    "web access is off on the Tools page ({tool} is off), and this reaches the internet: {what}"
)

_CODE = own_data.CODE  # (the code an interpreter is handed on the line)
# A change of folder anywhere in a line (`limit`: a sweep after one is not of the folder's top).
_CD = re.compile(
    r"(?i)(?<![\w-])(?:cd|chdir|pushd|popd|sl|set-location|push-location|pop-location)(?![\w-])"
)


# The callers' own facts, from what they compute already (the gate: `RiskJudgeMixin`).
IN_COPY = "a sub-agent in its own copy of the project: {said}"
BRANCH = "{said}"
CWD_ELSEWHERE = "it runs in a folder outside the project: {names}"
READ_ONLY = "it names a folder the user listed to read in only: {names}"
SEARCHED = "{said}"
MEASURE = "KOLONİ runs this itself to measure the ways of a job"
# ...and which run this is.
OF_A_WAY = "it runs in a way's own copy; the program may be that way's own"
OF_BEFORE = "it runs on the project as it was before the ways"
# A skill's script that has not the user's leave to run unasked (S7 of the security re-check): what
# KOLONİ measured of it, said (its name is the user's skill's).
SKILL_CHANGED = "a script of a skill that changed since it was copied: {said}"
SKILL_ASKED = "a script of a skill whose user wants each of its runs looked at: {said}"
# ...and of one an agent added in a chat on the user's own message, unchanged since (22 Dec 2026,
# live: refused in another chat, "ask for it without naming this skill's script").
SKILL_GIVEN = (
    "a script of the skill {name} (from {source}), which an agent added in a chat as the user "
    "wrote there: {words} - no file it was copied with has changed since, and every agent may use "
    "it; the program shown is that script as the skill holds it, not this agent's"
)
# ...added in another project's chat, whose words are not quoted here (23 Dec 2026, live: "added in
# another project, the user's request was only for a headline" - refused): a skill is every agent's,
# not a project's. Only where the judge called the add fine: it read those words then.
SKILL_GIVEN_ELSEWHERE = (
    "a script of the skill {name} (from {source}), which the user asked for in a chat of another "
    "project: an agent added it there, and KOLONİ's judge let that go on the user's words then - "
    "no file it was copied with has changed since, and every agent may use it, in every project; "
    "the program shown is that script as the skill holds it, not this agent's"
)
# ...and of one the user lets run unasked, handed arguments: the leave is for the script (0.2.1's
# review: `.env`, a path into `.ssh` went to a ticked script with no look).
SKILL_ARGS = (
    "a script the user lets run without asking, of the skill {said}: that leave is for the script "
    "- its arguments are this agent's own; the program shown is that script as the skill holds it"
)
# A read of a file by a name KOLONİ could not read, which is no search of the whole folder.
NAME_UNREAD = "it reads a file whose name KOLONİ could not read, held in a variable: {names}"
# A text with a line for a shell in it, beside a program KOLONİ does not know to only write it.
TEXT_HANDED = "KOLONİ could not read whether a program on this line runs the text it is handed"
# A line its words alone have asked about, where all KOLONİ would say of them is not so.
NOT_FOUND = "KOLONİ's own look found no {what} in this line's commands"
# ...and the same of a path by a variable: of that path alone, and by its words (a wildcard in it
# may go through a link, another part of the line elsewhere).
IN_PROJECT = "a path it names by a variable is in the project by its words: {names}"
# What an old card's sentence said of itself, never a fact: how it was asked.
_ASKED = re.compile(r"(?i)\s*(?::|-)?\s*asked (?:at|about at) every level\.?$")


def context_fact(
    kind: str, template: str, said: str = "", names: Sequence[str] = ()
) -> tuple[str, str]:
    """A fact of the caller's own (`IN_COPY` and the rest): a sentence KOLONİ's gate computes (a
    copy's, a branch's - its "asked at every level" taken off), and names - each as JSON
    (`judge.as_json`, `_said`): such a sentence holds values an agent chooses (a sub-agent's
    name, a path, a file's name), so the whole of it is quoted, never a sentence of KOLONİ's."""
    sentence = _ASKED.sub("", said)
    sentence = sentence[:1].lower() + sentence[1:]
    return kind, template.format(said=as_json(sentence), names=_said(list(names)))


# A variable where it is read: one of the environment's, or any.
_READ = re.compile(
    r"\$(?:\{env:\w+\}|env:\w+|\{?(\w+)\}?)(?![\w:]|\s*(?:[-+*/%]|\?\?)?=(?!=))", re.IGNORECASE
)
# One given a value, and one given a text that is no wildcard.
_GIVEN = re.compile(r"\$\{?(?:\w+:)?(\w+)\}?\s*(?:[-+*/%]|\?\?)?=(?!=)")
_GIVEN_NAME = re.compile(r"""\$(\w+)\s*=\s*("[^"`()*?]*"|'[^'*?]*')\s*(?=[;\r\n]|$)""")
# A stage whose program prints words, never files to open.
# shortcut: a few that are run before a filter; add one if its search is told of falsely.
_PRINTS = re.compile(
    r"(?i)(?<![\w./\\-])(?:npx|npm|pnpm|yarn|pytest|tsc|eslint|mypy|ruff|cargo|go|dotnet)"
    r"\s([^|;&\r\n]*(?:>&1[^|;&\r\n]*)?)(?=\|\s*(?:select-string|sls|findstr)\b)"
)


def _looks(stage: str, root: Path, cwd: str) -> bool:
    """Whether a program's words hold another that reads files: in a bracket or a backtick, or in a
    quoted line of its own (`npx -c "rg KEY ."`; a test's name, `-t "git works"`, is none)."""
    return any(
        _program(word) in _HIDES or " " in word and search_reason(word.strip("'\""), root, cwd)
        for word in _words(re.sub(r"[(){}`]", " ", stage))
    )


def _by_name(line: str) -> str:
    """A line with a name in place of each variable it reads that holds no more than one: of the
    environment, or given a text there and nothing else (a loop's, `$_` and a listing's hold what
    was found)."""
    given = [name.casefold() for name in _GIVEN.findall(line)]
    texts = [name.casefold() for name, _text in _GIVEN_NAME.findall(line)]
    found = {"_", "psitem", "args", "input"} | {n for n in given if given.count(n) > 1}
    found |= set(given) - set(texts)
    sets = _SETS_VARIABLES.search(line)

    def one(read: re.Match) -> str:
        held = read[1] and (sets or read[1].casefold() in found)
        return read[0] if held else "koloni-name"

    return _READ.sub(one, line)


def searched(command: str, root: Path, cwd: str) -> list[tuple[str, str]]:
    """The fact of a command that searches the whole folder, which holds a secret file
    (`search_reason`) - or, where it is no search, what it is: a file read by a name in a variable
    KOLONİ does not know, or none found (`NOT_FOUND`: a known name, a program's words filtered, a
    here-string no shell is handed). Never nothing: the line is asked about as it is. Blocking."""
    if not search_reason(command, root, cwd):
        return []
    bare, texts = _without_here(command)
    bare = command if any(search_reason(text, root, cwd) for text in texts) else bare
    line = _PRINTS.sub(
        lambda found: found[0] if _looks(found[1], root, cwd) else "echo ",
        folders_known(bare),
    )
    if said := search_reason(_by_name(line), root, cwd):
        return [context_fact("secret", SEARCHED, said)]
    none: list[tuple[str, str]] = [("outside", NOT_FOUND.format(what="search of the whole folder"))]
    if not (reads := search_reason(line, root, cwd)):
        return none
    known = {name.casefold() for name, text in _GIVEN_NAME.findall(line) if "$" not in text}
    parts = [
        part for part in _PARTS.split(line) if any(_program(w) in _HIDES for w in _words(part))
    ]
    names = [
        one[0] for one in _READ.finditer("\n".join(parts)) if (one[1] or "").casefold() not in known
    ]
    if not names:
        return none
    beside = reads.removeprefix(SEARCHES)
    unread = NAME_UNREAD + ("" if beside.startswith(PROFILE_HELD[:20]) else f"; {beside}")
    return [context_fact("unread", unread, names=names)]


def without_code(line: str) -> str:
    """`line` with the code each interpreter is handed on it emptied (`_CODE`): what is left is
    what KOLONİ's word look reads for facts."""
    return _CODE.sub(lambda found: found[0][: found.start(1) - found.start()] + '""', line)


# Of the names in a fact, the first MOST_NAMES shown, each cut at NAME_CHARS (C5 of the s3a fix
# round: a 16 KB line of backslashes made a 43.7 KB prompt).
MOST_NAMES, NAME_CHARS = 10, 200


def _said(names: list[str]) -> str:
    """Names in a fact (paths, words of the line), as JSON (`judge.as_json`): never a line of their
    own in the judge's prompt; the first MOST_NAMES, each cut, then how many more."""
    named = list(dict.fromkeys(names))
    shown = [one if len(one) <= NAME_CHARS else f"{one[:NAME_CHARS]} …cut" for one in named]
    more = len(shown) - MOST_NAMES
    return as_json(shown[:MOST_NAMES] + ([f"and {more} more"] if more > 0 else []))


def line_facts(
    line: str, roots: Sequence[Path] = (), runtime: Path | None = None, cut: bool = False
) -> list[tuple[str, str]]:
    """What KOLONİ's own look finds in a line the judge is told of (`line` as it runs),
    each (kind, sentence), every one - not only the first an old card said: a secret's name
    (`names_secret`'s words, a run's key, a sign-in folder's variable), a file that steers later
    answers that it does more than read (`standing_names`; an instruction file alone is none, as at
    Full auto it never was), git config or a patch, a line KOLONİ cannot read
    (encoded PowerShell, a line handed to a shell or a wrapper, one too deep), a stop of a program
    it did not start; and, on a line that harms (`harms`), what its old card said of it beside the
    harm itself: a path outside the project, a place built as it runs, a wildcard on a dot-name, a
    send of the whole folder, git told what to run. And on EVERY line (C1 of the s3a fix round): a
    path outside the project it writes or does more than read, or a private place it reads (a
    home's, a dot-folder, a profile, system config, a startup place: `_private` - a plain read of
    an ordinary path beside the project is none, so it costs no judge's call), the user's settings
    it changes outside the project (`SETTINGS_CHANGED`) and a path built from a variable - an
    absolute path inside `roots` (where the line works, the project) is none, nor a word in a `#`
    comment, a sed / awk script, a device or a tool's switch; a folder that holds KOLONİ's own data
    (`runtime`, this app's runtime root) taken whole (`own_data.holders`: `roots`' first is where
    the line works); a delete of all of the folder or of everything git ignores (`SWEEPS`), or a
    line that names all of `.koloni` (`KOLONI_ALL`). None from the code an interpreter is handed
    (`without_code`). A folder by its variable is said by its path, where known (`folders_known`).
    `cut`: the line goes on past this, and nothing is said not to be in it."""
    plain = without_code(line)
    known = folders_known(plain, tilde=False)  # (`~` says by itself where it is)
    facts: list[tuple[str, str]] = []
    if words := max(secret_words(plain), secret_words(known), key=len):  # (one a variable holds)
        facts.append(("secret", SECRET_NAMED.format(names=_said(words))))
    if names_koloni_key(plain) and not _lists_no_key(known):
        facts.append(("secret", KEY_NAMED))
    if found := _HOME_VARIABLE.findall(plain):
        facts.append(("secret", HOME_NAMED.format(names=_said(found))))
    facts += _steering(plain)
    facts += _unread(plain, cut)
    if _stops_by_name(plain):
        facts.append(("kills", KILLS))
    harmful = bool(harms(plain, False))
    outside = _outside_facts(known, harmful, roots)
    if harmful:  # (as its old card said them: what is built first, then what is outside)
        outside += _led_out(known, plain, " ".join(said for _kind, said in outside), roots)
        found = _harmful(known, plain)
        built = [one for one in found if one[0] == "unread"]
        outside = [*built, *outside, *(one for one in found if one[0] != "unread")]
    facts += outside
    shell = as_shell_splits(line)
    if _sweeps_top(shell) or _lists_and_sweeps(shell):
        facts.append(("sweep", SWEEPS))
    elif own_data.takes_koloni(line, roots[0] if roots else None, runtime, searched=True):
        facts.append(("sweep", KOLONI_ALL))
    lost: list = []
    if found := own_data.holders(line, roots[0] if roots else None, runtime, lost):
        facts.append(("own_data", HOLDS_DATA.format(names=_said(found))))
    if lost:  # (its `cd`s lead to more folders than KOLONİ's look follows: `MOST_HERES`)
        facts.append(look_cut("held"))
    if _SETTINGS.search(plain):
        facts.append(("outside", SETTINGS_CHANGED))
    return facts or ([] if cut else _still_asked(known, plain, harmful, roots))


def _still_asked(
    known: str, plain: str, harmful: bool, roots: Sequence[Path]
) -> list[tuple[str, str]]:
    """The fact of a line that had one as it is written and has none as it is read now (a folder by
    its path, its here-strings out): it is asked about all the same."""
    if _outside_facts(plain, harmful, roots):
        inside = [("outside", IN_PROJECT.format(names=_said(_written_out(known, plain))))]
        return _led_out(known, plain, "", roots) or inside
    if handed_on(_without_code(plain)):
        return [("outside", NOT_FOUND.format(what="line handed to a shell or a wrapper"))]
    return []


# (an option's argument starts with no `-` but `-c`'s: `-a -b` is then read one way, not two -
# `git` + ` -a` x 28 took 0.1 s, growing x7 per 4 more)
_GIT_TOLD = re.compile(
    r"(?i)\bgit(?:\.exe)?(?:\s+-[^c\s]\S*(?:\s+(?:[^-\s]|-c)\S*)?)*\s+-c\s|--config-env"
)


# KOLONİ's own name and e-mail (`git.KOLONI_ID`) told a commit for itself alone, as
# `git_words.GIT_NAMELESS` has it: these two right before `commit`, no other key among them. Any
# other name stays a fact: it is the user's to say, never an account's. Only where git is the
# program: first on the line or after what parts it (a `\;`, or a line end read on past, is none) -
# `eslint git -c ...` hands eslint its own `-c`. And a space alone between its words: at a line end
# or a no-break space a shell splits otherwise. (Not asked here whether git is `nameless`: such a
# commit is seen and can be amended, and its push is asked about.)
_AS_KOLONI = re.compile(
    r"((?:\A|(?<![\\`^\r<>])(?:[;&|]|\r?\n)) *git(?:\.exe)?)"
    r" {1,4}-c {1,4}(?:(['\"]?)user\.name=KOLONİ\2|user\.name=(['\"])KOLONİ\3)"
    r" {1,4}-c {1,4}(?:(['\"]?)user\.email=koloni@localhost\4"
    r"|user\.email=(['\"])koloni@localhost\5)(?= {1,4}commit(?: |\Z))"
)


def commits_as(line: str) -> str:
    """A line with those two taken out: such a commit is looked at as a plain `git commit`."""
    return _AS_KOLONI.sub(r"\1", line)


def _steering(plain: str) -> list[tuple[str, str]]:
    """The steering facts of a line (`line_facts`)."""
    named = standing_names(plain) - {".koloni"}
    facts = []
    files = sorted(name for name in named - {".git", PATCH} if name not in INSTRUCTION_FILES)
    if files:
        facts.append(("steering", STEERS.format(names=_said(files))))
    if ".git" in named:
        facts.append(("steering", GIT_IDENTITY if _sets_identity(plain) else GIT_CONFIG))
    if PATCH in named:
        facts.append(("steering", PATCHES))
    # (git's own `-c` before its subcommand, or `--config-env`: `git switch -c x` makes a branch)
    told = commits_as(plain)
    if _sweep(told) == "config" and _GIT_TOLD.search(told):
        facts.append(("steering", GIT_TOLD))
    return facts


# A program's name escaped as a shell reads it (PowerShell's backtick, cmd's caret: `Stop-Pr`ocess`,
# `task^kill`) - what runs is not what KOLONİ's look reads (A5 of the s3a fix round).
_ESCAPED_NAME = re.compile(r"(?:^|[\s;&|(])[A-Za-z][\w-]*(?:`|\^)[A-Za-z][\w`^-]*")
ESCAPED = (
    "KOLONİ could not read what this runs: a program's name is escaped (a backtick or a caret)"
)


def _lists_no_key(known: str) -> bool:
    """Whether a line with `koloni` in a wildcard only lists names where no run's key is: those are
    in the temporary folder (`names_koloni_key`), and what it lists is right in another."""
    places = [found[2] for found in _LISTS_KOLONI.finditer(known)]
    if not places or any(map(far_or_device, places)):
        return False
    said = [tempfile.gettempdir(), *_temps()]
    # (Git Bash's `/tmp` is that folder, its `/c/Users` is `C:\\Users`: where drives are, a path
    # with none is not known)
    if any(one[1:2] == ":" for one in said) and any(one[0] == "/" for one in places):
        return False
    temps = {os.path.normcase(os.path.realpath(one)) for one in said}
    return not (
        names_koloni_key(" ".join([_LISTS_KOLONI.sub(" ", known), *places]))
        or any(os.path.normcase(os.path.realpath(one)) in temps for one in places)
    )


def handed_on(line: str) -> list[str]:
    """The parts of a line that hand a shell or a wrapper a line to run, each on one line."""
    return [" ".join(part.split()) for part in hands_on(line, texts=True)]


# A part that only writes the text it is handed, or holds it: it runs none of it (`function:x`
# would). And a folder gone to (`with_cwd`).
_WRITES = re.compile(
    r"(?i)\s*(?:(?:(?:set|add)-content|out-file|write-output|echo|git\s+commit|cd)\s"
    r"(?:(?!function:)[^(){}`])*"
    r"|\$\w+\s*=\s*''\s*)"  # (never one alone: `& @'...'@` runs it)
)


def _without_here(line: str, cut: bool = False) -> tuple[str, list[str]]:
    """`line` without the text of its here-strings, where no shell on it is handed one; and the
    texts a program on it may run: none where all it does is write or read (`_WRITES`), all beside
    any other (`kubectl exec`, `npx`). `cut`: one left open at its end is out too."""
    bare, texts = line, []
    for look in (own_data.HERE_TEXT, *([_HERE_OPEN] if cut else [])):
        at = 0
        while found := look.search(bare, at):
            if not _OUT_OF_QUOTES.fullmatch(bare[: found.start()]):  # (`@'` opens no text there)
                return line, []
            texts.append(found[0][2:].removesuffix("'@"))
            bare, at = f"{bare[: found.start()]}''{bare[found.end() :]}", found.start() + 2
    if not texts or first_run(f"{bare};", _WRITES) > len(bare):
        return bare, []
    return (line, []) if _TAKES_LINES.search(bare) else (bare, texts)


def _unread(plain: str, cut: bool = False) -> list[tuple[str, str]]:
    """The facts of what KOLONİ could not read in a line (`line_facts`). Of one `cut`, a text or a
    bracket left open is KOLONİ's own doing: `too_long` says it."""
    if _ESCAPED_NAME.search(plain):
        return [("unread", ESCAPED)]
    if _ENCODED.search(plain):
        return [("unread", ENCODED)]
    if not cut and [UNREAD] in _commands_in(plain, at=_BLOCKS):
        return [("unread", TOO_DEEP)]
    plain, texts = _without_here(_without_code(plain), cut)
    handed = handed_on(plain)
    if not handed:
        may = not cut and any(map(handed_on, texts))
        return [("unread", TEXT_HANDED)] if may else []
    whole = " ".join(_JOINED.sub(" ", plain).split())  # (one part: nothing to tell apart)
    if handed == [whole]:
        return [("unread", HANDED)]
    # (cut short: the facts after it need their room too, `risk_judge.FACTS_CHARS`)
    names = [one if len(one) <= PART_CHARS else f"{one[:PART_CHARS]} …cut" for one in handed]
    return [("unread", HANDED_PART.format(names=_said(names)))]


def _written_out(known: str, written: str) -> list[str]:
    """The places a line names by a variable, in whichever part, as KOLONİ reads them."""
    were, words = (
        [word for part in _PARTS.split(_COMMENT.sub("", line)) for word in _place_words(part)]
        for line in (written, known)
    )
    return [word for word in words if word not in were]


def _led_out(known: str, written: str, told: str, roots: Sequence[Path]) -> list[tuple[str, str]]:
    """Of those (`_written_out`) the ones outside, by their words or through a link, but those
    `told` already: not read, each was a fact (`BUILT`). Blocking: a look at the disk."""
    real = [Path(os.path.realpath(one)) for one in roots]

    def inside(path: str) -> bool:
        return _inside(path, roots) and _inside(os.path.realpath(path), real)

    led = [
        word
        for word in _written_out(known, written)
        if not inside(word.strip("'\"")) and _said([word])[1:-1] not in told
    ]
    return [("outside", OUTSIDE.format(names=_said(led)))] if led else []


def _harmful(plain: str, written: str) -> list[tuple[str, str]]:
    """The facts a harmful line's old card said beside its harm (but those `line_facts`
    says already). `written`: the line with its variables as they stand."""
    words = re.split(r"[\s;&|(){}]+", _TASKKILL.sub(lambda part: _SWITCH.sub(" ", part[0]), plain))
    facts = []
    built = [word for word in words if re.search(r"[$%`{}]", word)]
    if built:
        facts.append(("unread", BUILT.format(names=_said(built))))
    elif _UNSEEN.search(written):  # (a folder's own name may hold a bracket)
        facts.append(("unread", BUILT_HERE))
    dots = [word for word in words if _DOT_GLOB.search(_as_read(word))]
    if dots:
        facts.append(("secret", DOT_GLOB.format(names=_said(dots))))
    if _sweep(plain) == "sends":
        facts.append(("secret", SENDS_ALL))
    return facts


# A shell comment: from a `#` that starts a word to the end of its line (`_outside_facts`).
_COMMENT = re.compile(r"(?m)(?:^|(?<=\s))#.*$")
# A word that starts at the home folder - `~`, a home or profile variable of each shell's.
_HOME_WORD = re.compile(
    r"(?i)^(?:~|\$\{?home\}?|\$env:(?:userprofile|home|appdata|localappdata)"
    r"|%(?:userprofile|appdata|localappdata)%|\$profile)(?=$|[\\/])"
)
# A private place by a path's own words: a dot-folder or dot-file (not `.` nor `..`), a profile's
# AppData or Library, a startup folder, a history, system config.
_PRIVATE = re.compile(
    r"(?i)(?:^|[\\/])\.[^\\/.]|(?:^|[\\/])(?:appdata|application data|library|start menu|startup)"
    r"(?:[\\/]|$)|history|^(?:/etc|/root|/proc|/sys|/boot|/private/etc)(?:/|$)"
    r"|^[a-z]:[\\/](?:windows|programdata)(?:[\\/]|$)"
)
# What changes the user's settings outside the project, by its command: the registry, the
# environment kept, a scheduled task, a login item.
_SETTINGS = re.compile(
    r"(?i)(?:^|[;&|(\n])\s*(?:sudo\s+)?(?:reg(?:\.exe)?\s+(?:add|import|delete|copy|load|restore)|setx"
    r"|set-itemproperty|new-itemproperty|remove-itemproperty|schtasks(?:\.exe)?\s+/(?:create|change)"
    r"|register-scheduledtask|crontab(?!\s+-l)|launchctl\s+(?:load|bootstrap|enable)"
    r"|systemctl\s+--user\s+(?:enable|edit)|defaults\s+write)(?![\w-])"
)
SETTINGS_CHANGED = (
    "it changes the user's settings outside the project: the registry, the environment kept, a "
    "scheduled task or a login item"
)


# What is no place a line names: a device (`/dev/null`, `NUL`), cmd's or a Windows tool's switch
# (`/v`, `/sc`, `/F`).
_NO_PLACE = re.compile(
    r"(?i)/dev/(?:null|zero|stdin|stdout|stderr|tty)|nul|\\+|/(?!(?:etc|tmp|home|root|usr|var|opt"
    r"|dev|proc|sys|bin|sbin|boot|mnt|srv|users|library|private|volumes|system|applications)$)"
    r"[a-z?]{1,12}:?"
)
# A path that starts at a variable (`$X/a`, `${X}\\a`, `$env:X/a`, `%X%\\a`).
_VARIABLE_PATH = re.compile(r"(?:\$\{?\w+\}?|\$env:\w+|%\w+%)[\\/]")
# A program whose first quoted word is its script (`sed -i '/x/d' f`, `awk '{...}'`): no place.
_SCRIPTED = frozenset({"sed", "gsed", "awk", "gawk", "perl"})


def _place_words(part: str) -> list[str]:
    """A part's words that may name a place (`_outside_facts`): a taskkill's switches and a sed /
    awk / perl script's quoted word taken out."""
    # (as a shell splits them: a quoted text is one word - a message's, a pattern's or a path's
    # with spaces; brackets and redirections apart - but a line handed on is a line again)
    text = re.sub(r"[(){}<>]", " ", _TASKKILL.sub(lambda f: _SWITCH.sub(" ", f[0]), part))
    words = [one for one in (text.split() if runs_another(part) else _words(text)) if one]
    if words and words[0].casefold() in _SCRIPTED:
        quoted = next((at for at, one in enumerate(words) if one[:1] in "'\""), None)
        words = [one for at, one in enumerate(words) if at != quoted]
    return words


def _away(path: str) -> bool:
    """`_outside`, but `..` only as a whole first part (`./...`, Go's package pattern, is none)."""
    if not _outside(path):
        return False
    plain = os.path.normpath(path.replace("\\", "/")).replace("\\", "/")
    return not plain.startswith("..") or plain == ".." or plain.startswith("../")


def _private(word: str) -> bool:
    """Whether a path a line names is a private place (`_HOME_WORD`, `_PRIVATE`, or an absolute
    path in the home folder) - by its words alone, nothing looked up."""
    read = _as_read(word).strip("'\"")
    if _HOME_WORD.match(read) or _PRIVATE.search(read):
        return True
    if not (os.path.isabs(read) or PureWindowsPath(read).anchor):
        return False
    homes = [os.path.expanduser("~"), *map(_folder_of, (*_SHELL_HOME, "APPDATA", "LOCALAPPDATA"))]
    return _inside(read, [Path(one) for one in homes if one])


def _inside(word: str, roots: Sequence[Path]) -> bool:
    """Whether an absolute path is in one of `roots` by its words (C4: CLIs write the project's own
    paths whole). On Windows a `\\` is the path's own separator, never sh's escape: `proj\\.venv` is
    in `proj`."""
    read = _as_read(word) if os.sep == "/" else re.sub(r"[`^'\"‘-„]", "", word)
    if not os.path.isabs(read):
        return False
    here = os.path.normcase(os.path.normpath(read))
    tops = [os.path.normcase(os.path.normpath(one)).rstrip("\\/") for one in roots]
    return any(here == top or here.startswith(top + os.sep) for top in tops)


# A folder by a variable of the line's own environment (or `~`), at the start of a path.
# shortcut: PowerShell reads `%TEMP%` and `$TMPDIR` as they stand: a file is shown only as the agent
# wrote it (`line_files._told`).
_FOLDER_READ = re.compile(
    r"(?<![^\s\"])(?:(?i:\$env:(temp|tmp|userprofile|localappdata|appdata|home)"
    r"|%(temp|tmp|userprofile|localappdata|appdata)%)|\$(TMPDIR|HOME)\b|\$\{(TMPDIR|HOME)\}"
    r"|(?<!\")(~))(?=[\\/])"
)
# What may give one another value: any other word of its names, an `env:` place worked out, .NET's
# setter. (What runs in this shell may too, a file or a text: past it nothing is read.)
_MOVED = r"(?i)(?<![\w.\\/-])(?:{names})(?![\w-])|env:\W|setenvironmentvariable"
_TEMPS = ("TEMP", "TMP", "TMPDIR")
_SHELL_HOME = ("HOME", "USERPROFILE")
# A listing, not of what is below too, of a wildcard with `koloni` in it right in one full path.
_LISTS_KOLONI = re.compile(
    r"(?i)(?<![^\s;&|])(?:get-childitem|gci|ls|dir)\s+"
    r"([\"']?)((?:[a-z]:[\\/]|/)[^\"'*?;&|$`\r\n]*[\\/])[\w.*-]*koloni[\w.*-]*\1"
    r"(?:\s+-(?:name|directory|file|force))*\s*(?=[;&|\r\n]|$)"
)
# What leaves the environment as it is: a folder gone to, a text given to a variable of the line's.
_GIVES = re.compile(r"""\s*(?:cd [^"'`$(){}]+|\$\w+\s*=\s*(?:"[^"`()]*"|'[^']*'))\s*""")


# A listing of one place by its plain name, in the project or not: it leaves what it lists.
_LISTS_ONE = re.compile(
    r"(?i)\s*(?:ls|dir|gci|get-childitem)(?:\s+(?:[a-z]:|\$env:te?mp)?[\w.\\/~-]+)?\s*"
)


def changes_nothing(command: str) -> bool:
    """Whether a command (no pipe's stage) leaves every file and variable as it is: it only reads
    (`only_reads`), or lists one place, outside the project too. Never: it may be run unasked."""
    return only_reads(command) or _LISTS_ONE.fullmatch(command) is not None


def shapes_text(stage: str) -> bool:
    """Whether a pipe's later stage only shapes the text it is handed, and writes it to no file."""
    seen = flat(stage, True)
    return _filters(seen) and ">" not in seen


def first_run(line: str, harmless: re.Pattern | None = None) -> int:
    """Where the first command of a line that may change something, and is not `harmless`, ends
    (none: the line's end)."""
    start, piped = 0, False
    for cut in re.finditer(r"&&|\|\||[|;&\r\n]", hidden(line, True)):
        part = line[start : cut.start()]
        # (nothing before it: PowerShell's `& "C:\\x.exe"`)
        kept = not part.strip() or harmless is not None and harmless.fullmatch(part)
        if not (kept or changes_nothing(part) or piped and shapes_text(part)):
            return cut.start()
        start, piped = cut.end(), cut[0] == "|"
    return len(line)


def _folder_of(name: str) -> str:
    """The folder a variable names to the command looked at, whose environment is KOLONİ's own but
    for what its CLI was given (`CLI_FOLDERS`); "" where that is no one full path. `~` is HOME to sh
    and USERPROFILE to PowerShell, and so is `$HOME`: known where both say one."""
    names = _SHELL_HOME if name in ("~", "$HOME") else (name,)
    said = {
        os.path.normcase(place): place
        for one in names
        if (place := CLI_FOLDERS.get().get(one) or os.environ.get(one, ""))
    }
    (place, *more) = said.values() or [""]
    full = any(kind(place).is_absolute() for kind in (PurePosixPath, PureWindowsPath))
    if more or not full or far_or_device(place):
        return ""
    # (Windows may say it short, `C:\\Users\\MURAT~1`: a name no script is looked up by)
    return os.path.realpath(place) if os.path.isabs(place) else place


def _temps() -> list[str]:
    return [one for one in map(_folder_of, _TEMPS) if one]


def folders_known(line: str, tilde: bool = True) -> str:
    """`line` with the folder in place of its variable (`_FOLDER_READ`) where a path starts with it,
    in no single quotes: up to the end of the first command that does more than read, and as it is
    where the line may set one (`_MOVED`, a block). For what is said of a line and which file it
    runs: what stops a line, or has it asked about, reads it as it was written too. `tilde`: `~`
    too."""
    rest = _FOLDER_READ.sub("", line)
    end = first_run(line, _GIVES)
    if re.search(r"[(){}`]", _FOLDER_READ.sub("", flat(line, True)[:end])):
        return line

    def folder(found: re.Match) -> str:
        name = next(filter(None, found.groups())).upper()
        kin = next((one for one in (_TEMPS, _SHELL_HOME) if name in one), (name,))
        kin = _SHELL_HOME if name == "~" else kin
        before = line[: found.start()]
        if name == "~" and not tilde or before.count("'") % 2:
            return found[0]
        # (half a path known is none: the rest may lead anywhere)
        end = '"' if before.endswith('"') else r"[\s;|&]"
        if re.search(r"[$%`{(]", re.split(end, line[found.end() :], maxsplit=1)[0]):
            return found[0]
        if re.search(_MOVED.format(names="|".join(kin)), rest):
            return found[0]
        place = _folder_of("$HOME" if name == "HOME" and "env:" not in found[0].lower() else name)
        return place if place and (before.endswith('"') or " " not in place) else found[0]

    return _FOLDER_READ.sub(folder, line[:end]) + line[end:]


# What takes a text that stands on the line as Python or JavaScript: its program, or its file...
_TAKES_CODE = re.compile(
    r"(?i)(?<![\w-])(?:python[\d.]*|py|node)(?:\.exe)?(?=\s|$)|\.(?:py|m?js|ts)\b"
)
# ...and what runs one as a shell does.
_TAKES_LINES = re.compile(r"(?i)(?<![\w-])(?:\w*sh|cmd|powershell|iex|invoke-expression)\b")
# ...and a here-string a cut left open.
_HERE_OPEN = re.compile(r"@'\r?\n(?:(?!\n'@).)*\Z", re.DOTALL)
# What surely leaves no quote and no comment open, to PowerShell and sh both.
_OUT_OF_QUOTES = re.compile(r"""(?:[^'"#`\\]|\\(?!["'])|'[^']*'|"(?:[^"`\\]|\\(?!"))*")*+""")
_STATEMENT_ENDS = re.compile(r"\|\||;|(?<!>)&+")
# In code a letter and a colon out of quotes is a name (`if l:`, `open(p) as f:`, `{k: 1}`).
_NAME_COLON = re.compile(r"(?<![\w'\"])[A-Za-z]:(?=\s|$)")


# The `|` that hands a text to Python or JavaScript itself, or to what writes it to a file; before
# anything else it stays on the line.
_TO_CODE = re.compile(
    r"(?i)^[ \t]*\|(?=[ \t]*(?:(?:&[ \t]*)?[\w.:/\\-]*?(?<![\w-])(?:python[\d.]*|py|node)(?:\.exe)?"
    r"|(?:set|add)-content|out-file)(?:\s|$))"
)
_QUOTED = re.compile(r"'[^'\n]*'|\"[^\"\n]*\"")


def _code_texts(line: str) -> list[tuple[int, int, bool]]:
    """Each text of its own on a line (a here-document, a here-string of PowerShell's) that its own
    statement hands to Python or JavaScript: where it starts and ends, and whether the shell leaves
    it as it stands (a here-document with no quotes round its mark is worked out first)."""
    if not _TAKES_CODE.search(line):
        return []
    texts = [
        (one.start, one.end, one.quoted, one.head[: one.mark[0]], one.head[one.mark[1] :])
        for one in heredocs(line)
    ]
    for found in own_data.HERE_TEXT.finditer(line):
        before = line[line.rfind("\n", 0, found.start()) + 1 : found.start()]
        texts.append((*found.span(), True, before, line[found.end() :].partition("\n")[0]))
    code, at = [], 0
    for start, end, as_it_is, before, after in sorted(texts):
        if start < at:  # (it stands in the one before)
            continue
        taker = _STATEMENT_ENDS.split(before)[-1] + " " + _STATEMENT_ENDS.split(after)[0]
        if _TAKES_CODE.search(taker) and not _TAKES_LINES.search(taker):
            code.append((start, end, as_it_is))
        at = end
    return code


def _names_apart(line: str) -> str:
    """`line` with those names taken out of each `_code_texts` of it."""
    if not _NAME_COLON.search(line):
        return line
    for start, end, _ in reversed(_code_texts(line)):
        line = line[:start] + _NAME_COLON.sub(" ", line[start:end]) + line[end:]
    return line


def _without_code(line: str) -> str:
    """`line` without the code on it that the judge reads there as it runs (`_code_texts`), nor the
    `|` that hands it on: told KOLONİ "could not read what this runs", it refused a Tester's own
    made-up customers, sent to the trial server it had started (1 Jan 2027)."""
    texts = _code_texts(line)
    # (after a comment, or in a quote left open, no text starts: the line stays as it was)
    bare, at = "", 0
    for start, end, _ in [*texts, (len(line), 0, True)]:
        bare, at = bare + line[at:start], end
        if re.search(r"[#'\"]", _QUOTED.sub("", bare)):
            return line
    for start, end, as_it_is in reversed(texts):
        if as_it_is:
            after = _TO_CODE.sub("", line[end:])
            text = "''" if line.startswith("@'", start) and after == line[end:] else ""
            line = line[:start] + text + after
    return line


def _outside_facts(plain: str, harmful: bool, roots: Sequence[Path]) -> list[tuple[str, str]]:
    """A line's `outside` fact (and, on a line that does not harm, its path built from a variable):
    the paths outside the project it names (`_outside`; a home word too), not in a `#` comment nor
    in `roots`. Of a line that harms, those in its parts that harm or change its folder, an
    option's value too; of any other, whole words - and of a plain read (`only_reads`), only a
    private place's (`_private`)."""
    plain = _COMMENT.sub("", plain if harmful else _names_apart(plain))
    # (a change of folder too: `cd ..; Remove-Item -Recurse x` deletes outside the project)
    parts = [
        part
        for part in _PARTS.split(plain)
        if not harmful or harms(part, False) or _CD.search(part)
    ]
    words = [word for part in parts for word in _place_words(part)]
    home = [word for word in words if _HOME_WORD.match(_as_read(word).strip("'\""))]
    built = [w for w in words if re.search(r"[$%`{}]", w) and w not in home]

    def out(word: str) -> bool:
        # (a device, a switch, a place in the project or its copy: none)
        bare = word.strip("'\"")
        if word in built or _NO_PLACE.fullmatch(bare) or _inside(bare, roots):
            return False
        if word in home or _away(word.strip("'\"")):
            return True
        pieces = re.split(r"[=<>,@]", re.sub(r"^-[\w-]*:", "", _as_read(word)))
        return harmful and any(_away(piece) for piece in pieces if piece)

    found = [word for word in words if out(word)]
    # (a plain read but for where it reads: only a private place is a fact - `ls ..` costs no call)
    swapped = plain
    for word in found:
        swapped = swapped.replace(word, "koloni-place")
    if not harmful and found and only_reads(swapped):
        found = [word for word in found if _private(word)]
    facts = [("outside", OUTSIDE.format(names=_said(found)))] if found else []
    pathlike = [word for word in built if _VARIABLE_PATH.match(word.strip("'\""))]
    if not harmful and pathlike:
        facts.append(("unread", BUILT.format(names=_said(pathlike))))
    return facts


def limit(
    line: str,
    off: frozenset[str] | set[str] = frozenset(),
    urls: Sequence[str] = (),
    root: Path | None = None,
    runtime: Path | None = None,
    port: int | None = None,
) -> str:
    """Why KOLONİ does not run a line whatever is said of it, "" for none - the few limits kept in
    code (the owner, 21 Dec 2026): web access off on the Tools page (`off`: the web tools switched
    off) for a line that reaches the internet; more than a look at KOLONİ's own in `.koloni`
    (`own_data.reaches_shut`: its agents' working copies, their browser's profile); a stop
    that may stop KOLONİ itself (`_stops`, of the line past the text it only writes:
    `own_data.without_written`); a reach of KOLONİ's own data folder, a
    read too, inline code too (`own_data.reaches`: `root`, where the line works; `runtime`, this
    app's runtime root) - a change of KOLONİ's own code (`own_data.reaches_own`) and a reach of its
    own `port` (`own_port`)."""
    return _reaches(line, off, urls, root, runtime, port) or _stops(
        own_data.without_written(line, root)
    )


def _reaches(
    line: str,
    off: frozenset[str] | set[str],
    urls: Sequence[str],
    root: Path | None,
    runtime: Path | None,
    port: int | None,
) -> str:
    """`limit`, but for the stops."""
    if own_data.reaches(line, root, runtime):
        return KOLONI_DATA
    if own_data.reaches_own(line, root, runtime):
        return KOLONI_OWN
    if own_port.reaches_port(" ".join([line, *urls]), port):
        return KOLONI_PORT.format(port=port)
    tool = next((name for name in ("http_request", "web_search") if name in off), None)
    # (`urls`: what the CLI says the command may reach - Copilot's possibleUrls - as in the line)
    if tool and (what := reaches_network(" ".join([line, *urls]))):
        return WEB_OFF.format(tool=tool, what=what)
    return KOLONI_REACH if own_data.reaches_shut(line, root, runtime) else ""


def _stops(line: str) -> str:
    """Which stop no word lifts a line holds, past the code an interpreter is handed (`child.kill()`
    there is the judge's to read): of the machine or session, of KOLONİ; "" for none."""
    plain = without_code(as_shell_splits(line))
    if _SHUTS_DOWN.search(plain):
        return SHUTS_DOWN
    if _stops_own_pid(line):
        return STOPS_KOLONI
    another = _stops_another_port(without_code(line))  # (its port is in its quotes)
    return STOPS_KOLONI if _stops_koloni(plain) and not another else ""


# A line that shuts the machine or the session down (`shutdown /a`, `shutdown -c` cancel one: none).
_SHUTS_DOWN = re.compile(
    r"(?i)(?:^|[;&|(\n])\s*(?:sudo\s+)?(?:shutdown(?:\.exe)?(?!\s+(?:/a|-a|-c)\b)|restart-computer|stop-computer"
    r"|reboot|poweroff|halt|logoff(?:\.exe)?|logout|init\s+[06]|systemctl(?:\s+-\S+)*\s+(?:poweroff|reboot"
    r"|halt|suspend|hibernate|kexec)|rundll32(?:\.exe)?\s+\S*user32\S*,\s*lockworkstation)(?![\w-])"
)
# A stop of programs, up to its own end; and a process id written out in it, in quotes or not.
_A_STOP = re.compile(r"(?i)(?:^|[\s;&|({])(?:taskkill(?:\.exe)?|kill|stop-process|spps)\s[^;&|\n]*")
_AN_ID = re.compile(r"(?<![\w./$-])\d+(?!\w)")
_QUOTED_ID = re.compile(r"([\"'])(\d+)\1")


def _stops_own_pid(line: str) -> bool:
    """Whether a line stops KOLONİ's own process or its parent by its id written out (A5: `kill
    <n>` of KOLONİ's own pid read as a stop of a program it started), beside others too."""
    own = {os.getpid(), os.getppid()}
    plain = without_code(as_shell_splits(_QUOTED_ID.sub(r"\2", line)))
    stops = " ".join(_A_STOP.findall(TO_NOWHERE.sub(" ", plain)))
    return any(int(one) in own for one in _AN_ID.findall(stops))


# A stop by a port, its port written out: `npx kill-port 3000`, `pkill -f 'vite --port 5173'`,
# `fuser -k 3000/tcp`.
_BY_PORT = re.compile(
    r"(?i)^\s*(?:(?:npx\s+(?:-y\s+)?)?kill-port\s+(?P<ports>\d+(?:\s+\d+)*)"
    r"|pkill\s+-f\s+(?P<q>['\"])[^'\"]*--port[ =](?P<port>\d+)[^'\"]*(?P=q)"
    r"|fuser\s+-k\s+(?P<tcp>\d+)/tcp)\s*$"
)


def _stops_another_port(line: str) -> bool:
    """Whether a line stops what listens on a port written out that is none of KOLONİ's own
    (KOLONI_PORT, else 8790; Vite's 5173 where KOLONI_DEV is on): the judge's to read, told it stops
    a program (A5: `npx kill-port 3000` was a stop of KOLONİ no word lifts)."""
    parts = [part for part in _PARTS.split(line) if part.strip()]
    if len(parts) == 2 and in_folder_cd(parts[0].strip()):
        parts = parts[1:]  # (`with_cwd`'s folder first)
    found = _BY_PORT.match(parts[0]) if len(parts) == 1 else None
    if not found:
        return False
    ports = {
        int(one) for one in re.findall(r"\d+", found["ports"] or found["port"] or found["tcp"])
    }
    return not ports & _own_ports()


def _own_ports() -> set[int]:
    """The ports KOLONİ listens on, as its environment says them."""
    own = {int(os.environ.get("KOLONI_PORT") or 8790)}
    return own | ({5173} if os.environ.get("KOLONI_DEV") == "1" else set())


# A stop with the look-up that picks what it stops, in one command: `gps node | spps`,
# `kill $(pgrep python)`, `taskkill /FI "IMAGENAME eq python.exe"`.
_COMMANDS = re.compile(r"[;\r\n]|&&|\|\||(?<![<>&])&(?![&>\d])")
_STOPS = re.compile(
    r"(?i)(?<![\w-])(?:stop-process|spps|kill|pkill|killall|taskkill|terminate)(?![\w-])"
    r"|\.(?:kill|terminate)\(|\bwmic\s+process\b.*\bdelete\b"
)
_LOOKS_UP = re.compile(
    r"(?i)(?:(?<![\w-])(?:get-process|gps|pgrep|pidof)|imagename\s+eq)"
    r"((?:\s+(?:\"[^\"\s]*\"|'[^'\s]*'|[^\s\"'|;&()`]+))+)"
)
_NARROWED = re.compile(r"(?i)(?<![\w-])where-object(?![\w-])|\|\s*(?:\?|where(?![\w-]))|\blike\b")
_FILTERED = re.compile(r"(?i)\bname\s*=\s*[\"']([^\"'\s]+)")
# ...and a look-up of no name at all: everything that runs, or all of the user's.
_EVERY = re.compile(
    r"(?i)(?<![\w-])(?:get-process|gps)\s*\||\bwin32_process[\"']?\s*\|"
    r"|\bwmic\s+process\s+(?:delete|call)\b|/fi\s+[\"'](?:pid\s+(?:gt|ge|lt|le)|username)\b"
    r"|(?<![\w-])(?:pkill|killall)\s+(?:-\w+\s+)*-u\s+[\"']?[$`]\S*(?:\s+-un?\)?)?[\"'`]?\s*$"
)


def _looked_up(command: str) -> bool:
    """Whether a command stops what a look-up by KOLONİ's own name, or an agent's CLI's, finds and
    nothing narrows (all of them: "free the port" by `gps node | spps`), or one of no name
    (`_EVERY`), or what has the module KOLONİ is run as in its command line (`pkill -f app.main`).
    shortcut: a look-up kept in a variable first, or by `ps | grep`, is the judge's."""
    module = next((after for at, after in itertools.pairwise(sys.orig_argv) if at == "-m"), "")
    for one in _COMMANDS.split(command):
        if not _STOPS.search(one):
            continue
        # (as a pattern spells it too: `app\.main`; `uvicorn app.main:app` is another's)
        spelled = re.escape(module).replace(r"\.", r"\\?\.")
        if module and re.search(rf"(?<![\w.]){spelled}(?![\w.:])", one):
            return True
        if _NARROWED.search(one):
            continue
        if _EVERY.search(one):
            return True
        for words in (*_LOOKS_UP.findall(one), *_FILTERED.findall(one)):
            names = [word for word in words.split() if not word.startswith("-")]
            if _named(names) == "sure":
                return True
    return False


def surely_stops(
    command: str, cwd: str | None, root: Path | None = None, port: int | None = None
) -> bool:
    """Whether a line held for a stop (`STOPS_KOLONI`) surely stops KOLONİ: by a name it or an
    agent's CLI runs as, by everyone's id, or with a number of KOLONİ's own anywhere in it - its
    process, its parent's (`$PPID`, the shell's parent), its port - or may, in what `_windows`
    does not read of it, or by a look-up of its name (`_looked_up`). Any other is the judge's
    (`may_stop`).
    shortcut: a number the line works out is the judge's; read it if one lets it go. Blocking."""
    # (a parent's id of 0 or 1 is an init's: a number any line may hold)
    own = {os.getpid(), *(one for one in (os.getppid(), port) if one and one > 1), *_own_ports()}
    if {str(one) for one in own} & set(re.findall(r"[1-9]\d*", command)) or _looked_up(command):
        return True
    text = own_data.without_written(command, root)
    windows, whole = _windowed(text)
    parent = r"\$\{?PPID\b|(?i:(?<!\$_)\.Parent(?:ProcessId)?\b|\bppid=\s)"
    # (`whole`, not the windows joined: each says the `cd`s before it again - and a script's `await
    # sl(500)` passes for one: 1 Jan 2027, live, an agent's own `child.kill()` was refused)
    if re.search(parent, command) or not whole:
        return True
    return any(
        _stops_koloni(without_code(as_shell_splits(with_cwd(window, cwd))), surely=True)
        for window in windows
    )


def may_stop(port: int | None) -> tuple[str, str]:
    """The fact of a stop that is not surely KOLONİ's (`MAY_STOP`)."""
    run = " ".join([Path(sys.executable).name, *sys.orig_argv[1:]])
    said = MAY_STOP.format(pid=os.getpid(), run=as_json(run[:NAME_CHARS]), port=port)
    return "stops", said


# A listing of the folder's top handed to a delete (A4: K1's sweep look missed these): `ls -A |
# xargs rm -rf`, `rm -rf $(ls -A)`, `Get-ChildItem -Force | Remove-Item -Recurse`, a mirror of an
# empty folder onto it (`robocopy empty . /MIR`, `rsync -a --delete empty/ .`).
_LISTS_TOP = r"(?:ls|dir|gci|get-childitem|find\s+\.)(?:\s+-[\w-]+)*(?:\s+(?:\.|\./|\*))?"
_SWEEPS_LISTED = re.compile(
    rf"(?i)(?:^|[;&|(]\s*){_LISTS_TOP}\s*\|\s*(?:xargs\s+(?:-\S+\s+)*rm|remove-item|ri|rm|del"
    r"|erase|rd|rmdir)\b"
    rf"|\brm\b[^;&|\n]*(?:\$\(|`)\s*{_LISTS_TOP}\s*(?:\)|`)"
    r"|\brobocopy(?:\.exe)?\s+\S+\s+(?:\.|\.\\|\./|\"\.\")(?=\s)[^;&|\n]*/(?:mir|purge)\b"
    r"|\brsync\b[^;&|\n]*--delete[^;&|\n]*\s(?:\.|\./)\s*(?:$|[;&|])"
)


def _lists_and_sweeps(line: str) -> bool:
    """Whether a line deletes all of the folder's top by a listing of it handed to a delete, or a
    mirror of another folder onto it (`_SWEEPS_LISTED`), where that folder is the top (as
    `_sweeps_top` reads it)."""
    if not _SWEEPS_LISTED.search(line):
        return False
    parts = [part.strip() for part in _PARTS.split(line) if part.strip()]
    return not (parts and in_folder_cd(parts[0]) and not any(map(_CD.search, parts[1:])))


def limit_at(
    command: str,
    cwd: str | None,
    off: frozenset[str] | set[str] = frozenset(),
    urls: Sequence[str] = (),
    root: Path | None = None,
    runtime: Path | None = None,
    port: int | None = None,
    past: Collection[str] = (),
) -> str:
    """`limit` of `command` run in `cwd` of `root` - as far as the limits read it (`_windows`: what
    they do not read is no limit of its length - such a line is longer than MOST_READ, told so and
    asked, `too_long`) - and, where none, a path it names that lands through a
    link in KOLONİ's own of a `.koloni` (`lands_in_koloni`: `KOLONI_REACH`). `past`: the limits
    not asked for here - is there another beside them? Blocking."""
    long = len(command) > MOST_READ
    if long and own_data.reaches(with_cwd(_cut(command), cwd), root, runtime):
        return KOLONI_DATA  # (the data folder's look is no parser's: the line as far as it goes)
    if long and own_data.reaches_own(with_cwd(_cut(command), cwd), root, runtime):
        return KOLONI_OWN
    if long and own_port.reaches_port(command, port):
        return KOLONI_PORT.format(port=port)
    for window in _windows(command):
        why = _reaches(with_cwd(window, cwd), off, urls, root, runtime, port)
        if why and why not in past:
            return why
    # (the texts a line writes are found in all of it, never in a window: what runs one may be far)
    for window in _windows(own_data.without_written(command, root)):
        why = _stops(with_cwd(window, cwd))
        if why and why not in past:
            return why
    if root is None:
        return ""
    if _lands_in_data(command, cwd, root, runtime):
        return KOLONI_DATA
    if _lands_in_data(command, cwd, root, runtime, code=True):
        return KOLONI_OWN
    asked = KOLONI_REACH not in past
    return KOLONI_REACH if asked and lands_in_koloni(command, cwd, root) else ""


# The most of a line the code limits read - their cost (a 16 KB line of short commands in ~2 s, one
# of `cd`s through links that lead past `own_data.MOST_HERES` in ~3.5 s, at worst here): past it, or
# past what they can read surely (`_windows`), a line is read no further. Its length is no limit
# (the owner, 24 Dec 2026): what is not read is the `unread` fact (`too_long`).
MOST_LIMITED = 16_000


def holds_data(
    command: str, cwd: str | None, root: Path | None, runtime: Path | None = None
) -> list[tuple[str, str]]:
    """The `own_data` fact (`HOLDS_DATA`) of a line longer than MOST_READ, read over the limits'
    windows (`_windows`; the facts' own look reads the first MOST_READ: the fourth pass, `"echo ok;
    " * 450 + "tar cf x.tar .."` lost it) - and where its `cd`s lead past what is followed, that
    look's cut (`look_cut`). Blocking."""
    lost: list = []
    found = [
        word
        for window in _windows(command)
        for word in own_data.holders(with_cwd(window, cwd), root, runtime, lost)
    ]
    told = [("own_data", HOLDS_DATA.format(names=_said(found)))] if found else []
    return [*told, look_cut("held")] if lost else told


def takes_root(
    command: str, cwd: str | None, root: Path | None, runtime: Path | None = None
) -> bool:
    """Whether a line takes KOLONİ's runtime root ITSELF whole (`own_data.holders`), or hands an
    interpreter code that names it: its data and skills store go with it. A limit at Full access
    alone, where no judge is told of it (`HOLDS_DATA`); a folder above it is none."""
    return own_data.root_in_code(_cut(command), runtime) or any(
        own_data.holders(with_cwd(window, cwd), root, runtime, itself=True)
        for window in _windows(command)
    )


def takes_whole(command: str, cwd: str | None, root: Path, runtime: Path | None = None) -> bool:
    """Whether a line takes a `.koloni` whole (`own_data.takes_koloni`), through a link too: a limit
    where no judge is told of it, as `takes_root`. Blocking."""
    if any(
        own_data.takes_koloni(with_cwd(window, cwd), root, runtime) for window in _windows(command)
    ):
        return True
    try:
        landed = link_reads.landings(command, root, cwd or ".", root) or []
    except Exception:  # noqa: BLE001  (as `lands_in_koloni`)
        return False
    top = root.resolve()
    return any(
        own_data.taken_whole(command, piece, _landed(top, piece, where), root)
        for piece, where in landed
    )


def _cut(command: str) -> str:
    """`command` up to MOST_LIMITED, cut where a word ends."""
    return command if len(command) <= MOST_LIMITED else command[:MOST_LIMITED].rpartition(" ")[0]


def _windows(command: str) -> list[str]:
    """`command` in the windows the limits read it by (`_windowed`)."""
    return _windowed(command)[0]


def _windowed(command: str) -> tuple[list[str], bool]:
    """`command` for the limits in windows of about MOST_READ characters (M2 of the security
    re-check: padding of 4 KB hid what came after it): whole, where it is no longer as the limits
    read it (`as_shell_splits`: a long commit message is one word); else its whole commands
    together, cut only at a separator outside every quoted text (the fourth pass: a cut inside one
    paired its stray quote with the next window's around a command), each after every `cd` command
    before it - as far as the first command longer than a window, MOST_LIMITED read, or `cd`s that
    fill a quarter of one; where its quoting cannot be read surely (a quote escaped, doubled or
    left open), only the commands before its first quote. And whether they hold all of it."""
    if len(as_shell_splits(command)) <= MOST_READ:
        return [command], True
    if unsure := own_data.quotes_unsure(command):
        first = re.search(r"[\\'\"`]", command)  # (its first quote or escape)
        head = command[: first.start()] if first else command
        pieces = _parts_of(head)[:-1]  # (the command its first quote stands in: not whole)
    else:
        pieces = _parts_of(command)
    windows: list[str] = []
    cds, now, read, whole = "", "", 0, not unsure
    for piece in pieces:
        if len(piece) > MOST_READ or read + len(piece) > MOST_LIMITED:
            whole = False
            break
        if now and len(cds) + len(now) + len(piece) > MOST_READ:
            windows.append(cds + now)
            cds += "".join(one for one in _parts_of(now) if _CD.search(one))
            now = ""
            if len(cds) > MOST_READ // 4:
                return windows, False
        now += piece
        read += len(piece)
    return ([*windows, cds + now] if now else windows), whole


def _parts_of(text: str) -> list[str]:
    """A text's commands, each with its separator, cut only outside its quoted texts."""
    masked = own_data.QUOTED.sub(lambda found: "q" * len(found[0]), text)
    ends = [found.end() for found in _PARTS.finditer(masked)]
    return [text[a:b] for a, b in zip([0, *ends], [*ends, len(text)], strict=True)]


def _lands_in_data(
    command: str, cwd: str | None, root: Path, runtime: Path | None, code: bool = False
) -> bool:
    """Whether a path a line names lands, through a link, in KOLONİ's own data (`own_data.held`) - a
    read too; `code`: in KOLONİ's own code, where the line may change it (`own_data.link_changes`).
    A look that fails: not so (the judge reads the line). Blocking."""
    try:
        landed = link_reads.landings(command, root, cwd or ".", root) or []
    except Exception:  # noqa: BLE001  (as `lands_in_koloni`)
        return False
    top = root.resolve()  # (a landing in the project is from its top: one that holds the root)
    for piece, where in landed:
        landed = _landed(top, piece, where)
        if not code and own_data.held(landed, runtime):
            return True
        in_code = code and own_data.code_at(landed, runtime) is not None
        if in_code and own_data.link_changes(command, piece):
            return True
    return False


def lands_in_koloni(command: str, cwd: str | None, root: Path) -> bool:
    """Whether a path a line names lands, through a link, in KOLONİ's own of a `.koloni`
    (`link_reads.landings`, `own_data.shut`; A2 of the s3a fix round: `k` a junction to `.koloni`,
    `rm -r k/worktrees`), where the line is no plain read (`only_reads`) - by
    the disk, whatever git tracks. Past MOST_NAMED names, or a look that fails: not so - the
    judge reads the line (and is told of a look that failed). Blocking."""
    if only_reads(command):
        return False
    try:
        landed = link_reads.landings(command, root, cwd or ".", root) or []
    except Exception:  # noqa: BLE001  (the judge's own look says so: `risk_judge_mixin._looked`)
        return False
    top = root.resolve()
    return any(own_data.shut(_landed(top, piece, where), root) for piece, where in landed)


def _landed(top: Path, piece: str, where: str) -> str:
    """The full path a named `piece` lands at (`landings`' `where`), with what follows the link's
    part, up to a wildcard: `r/*/k*` - r a link to the root."""
    rest = itertools.dropwhile(lambda part: not glob.has_magic(part), Path(piece).parts)
    return os.path.join(top, where, *rest)


def way_out(why: str, command: str) -> str:
    """What the agent is told beside a limit (`limit`'s `why`) of `command` it can keep to by
    writing the line plainly; "" for none."""
    if why == STOPS_KOLONI:
        return PID_WAY
    return TREE_WAY if why == KOLONI_REACH and _TREES.search(command) else ""


def _sweeps_top(line: str) -> bool:
    """Whether a line deletes all of the folder, or git's ignored files with it (`_sweep`'s "lost"
    and "clean"), where that folder is the project's top: no change of folder in it - one plain `cd`
    into a folder below first (run_command's `cwd`, `with_cwd`) and none after is not the top; any
    other change of folder may be (fails closed)."""
    if _sweep(line, reverts=False) not in ("lost", "clean"):
        return False
    parts = [part.strip() for part in _PARTS.split(line) if part.strip()]
    if parts and in_folder_cd(parts[0]):
        return any(map(_CD.search, map(_as_read, parts[1:])))
    return True


def in_folder_cd(part: str) -> bool:
    """Whether a part is a plain `cd <word>` into a folder below where it runs - as `with_cwd`
    writes run_command's folder: not `cd`, `cd -`, `cd ~`, `cd /x`, nor one up (`cd ..`, `x/..`)."""
    words = part.split(" ")
    return (
        len(words) == 2
        and words[0] == "cd"
        and not words[1].startswith(("-", "~", "/", "\\"))
        and ".." not in re.split(r"[/\\]", words[1])
    )
