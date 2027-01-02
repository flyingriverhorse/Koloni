"""An approved plan or design as a document of the project (0.2.3): written by KOLONİ as the user
approves it (`api.runs.approve_plan`), never before - to `.koloni/plans/` or `.koloni/specs/`, the
text as they approved it, its steps as boxes (`as_document`). KOLONİ sets its boxes by the
request's list of steps (`mark`).

Plain functions: they write files."""

import re
import unicodedata
from collections.abc import Collection, Iterable
from datetime import date

from app.judge import whole
from app.llm.model_native import PLAN_STEPS
from app.shell.commands import ASSIGNED_LITERAL, OutputMask
from app.told.orchestrator import DETAILS
from app.workspace import koloni
from app.workspace.views import Refused

# The heads the page puts over the steps the user left out and the lines they added (`chosenPlan`,
# frontend/src/chat/planText.ts; tests/test_plan_document.py holds the two together).
LEFT_OUT = (
    "Do not do these steps - the user left them out:",
    "Do not do these steps, nor what the details say of them - the user left them out:",
)
ADDED = ("The user added, in their own words:",)
# A step's line, as its box on the card is read (`NUMBERED`, `STEP_HEADING` there): its number.
_STEP = re.compile(
    r"(?:\*\*)?(?:step +)?(\d{1,2})[.):] +\S"
    r"|#{1,6} +(?:\*\*)?step +(\d{1,2})(?:[.):]| +[—–-]) +\S",
    re.IGNORECASE,
)
# A heading with a number that is no step: such a plan has no boxes (`PART`, `unboxed` there).
_PART = re.compile(r"#{1,6} +(?:\*\*)?([^\W\d_]+ +)?\d{1,2}(?!\d)")
_HEADING = re.compile(r"\A#{1,6} +")
_KIND = re.compile(
    r"(plan|design|spec)(\s*:\s*|\s+[–—-]\s+)", re.IGNORECASE
)  # ("Plan: Gift cards")
# A first heading that says nothing of what the plan is about.
_NO_NAME = {"plan", "design", "spec", "context", "goal", "steps", "overview", "summary"}
_BOX = re.compile(r"^- \[[ xX]\]")
_CODE = re.compile(r"`([^`]+)`")
_BOLD = re.compile(r"""(^|[\s("'“‘[])\*\*(?=\S)(.*?\S)\*\*(?=[\s.,:;!?)\]"'”’]|$)""")
_FENCE = re.compile(r"\s*(`{3,}|~{3,})(.*)")
WORDS, CHARACTERS = 6, 40  # of a document's name, most

WRITTEN = "The approved {what} is in the project: {path}"
NOT_WRITTEN = "The approved {what} was not written into the project, and its work goes on: {why}"


def _under(lines: list[str], heads: tuple[str, ...]) -> list[int]:
    """Where the "- " lines right under each line that is one of `heads` are."""
    found: list[int] = []
    for at, line in enumerate(lines):
        if at and line.startswith("- ") and (found[-1:] == [at - 1] or lines[at - 1] in heads):
            found.append(at)
    return found


def _closes(line: str, code: str) -> bool:
    """Whether the line ends a block that `code` opened: a fence as long or longer, alone."""
    fence = _FENCE.match(line)
    return bool(fence and fence[1].startswith(code) and not fence[2].strip())


def _read(text: str) -> tuple[list[str], list[int], set[str], list[int]]:
    """An approved plan's lines; where those before its details and outside its code blocks are; the
    steps the user left out, as written; and where the lines they added are."""
    lines = text.replace("\r\n", "\n").split("\n")
    plain, code = [], ""  # the lines before the details, outside code blocks (`code`: its fence)
    for at, line in enumerate(lines):
        fence = _FENCE.match(line)
        if code:  # (one never closed is over where the page put what the user chose)
            if _closes(line, code) or (
                line in (*LEFT_OUT, *ADDED)
                and not any(_closes(one, code) for one in lines[at + 1 :])
            ):
                code = ""
        elif fence and not (fence[1][0] == "`" and "`" in fence[2]):
            code = fence[1]
        elif line.rstrip() == DETAILS and next(filter(str.strip, lines[at + 1 :]), "") not in (
            *LEFT_OUT,
            *ADDED,
        ):  # (with nothing under it, the page puts what the user chose there)
            break
        else:
            plain.append(at)
    out = {lines[at][2:].rstrip() for at in _under(lines, LEFT_OUT) if at in plain}
    return lines, plain, out, [at for at in _under(lines, ADDED) if at in plain]


def is_plan(text: str) -> bool:
    """Whether a plan turn's answer is its plan, by the shape it is asked for (`PLAN_TURN`): its
    heading first, steps, or the line `DETAILS`, which a plan of one sentence has too. With none of
    them it only says something beside a plan."""
    lines = [line.rstrip() for line in text.splitlines()]
    return text.lstrip().startswith("# ") or DETAILS in lines or bool(approved_steps(text))


def approved_steps(text: str, whole: bool = False) -> dict[int, str]:
    """The steps of an approved plan, as its card had them as boxes (`planSteps` there, held to it
    by tests/data/plan_steps.json): the words of each by the plan's own number, none the user left
    out, their own lines numbered on after the plan's last. {} where the card had none: nothing says
    which lines are its steps - nor where they are no list of 2 to `PLAN_STEPS`. `whole`: the
    numbered ones as they stand there, those left out too, and none of the user's own lines."""
    return {n: _unmarked(words) for n, (_at, words) in _steps(text, whole).items()}


def _steps(text: str, whole: bool = False) -> dict[int, tuple[int, str]]:
    """`approved_steps`, with the line each is on and the marks still in its words."""
    lines, plain, out, own = _read(text)
    steps: list[tuple[int, str]] = []
    headings = False
    for at in plain:
        line = lines[at].rstrip()
        found = _STEP.match(line)
        if not found:
            if (part := _PART.match(line)) and (part[1] or steps):
                return {}
            continue
        headings = headings if steps else bool(found[2])
        if bool(found[2]) != headings or int(found[1] or found[2]) != len(steps) + 1:
            return {}
        bold = "**" if "**" in found[0] else ""  # (it began before the number)
        steps.append((at, bold + line[found.end() - 1 :]))
    if len(steps) < 2:
        return {}
    left = {n: one for n, one in enumerate(steps, 1) if whole or lines[one[0]].rstrip() not in out}
    left |= {} if whole else {n: (at, lines[at][2:]) for n, at in enumerate(own, len(steps) + 1)}
    return left if 1 < len(left) <= PLAN_STEPS else {}


def _unmarked(words: str) -> str:
    """Words with their bold and code marks taken off, never a mark in code or of a name (`plain`
    there)."""
    code: list[str] = []

    def held(found: re.Match) -> str:
        code.append(found[1])
        return f"\ue000{len(code) - 1}\ue000"

    # (cut: a list's step holds 200 characters)
    words = _BOLD.sub(r"\1\2", _CODE.sub(held, words[:1000].replace("\ue000", "")))
    return re.sub("\ue000(\\d+)\ue000", lambda at: code[int(at[1])], words).strip()


def as_document(text: str) -> str:
    """An approved plan's text, word for word: each step a box (`- [ ]`), one the user left out
    struck through (that it is not to be done stands under the steps, as approved), each line they
    added a box too. Numbered lines that are not one list, 1 to n, stay as they are, and so does
    everything under `DETAILS`."""
    lines, plain, out, own = _read(text)
    steps = [(at, int(one[1] or one[2])) for at in plain if (one := _STEP.match(lines[at]))]
    if [number for _at, number in steps] == list(range(1, len(steps) + 1)):
        for at, _number in steps:
            words = lines[at].lstrip("# ").rstrip()
            lines[at] = f"- ~~{words}~~" if lines[at].rstrip() in out else f"- [ ] {words}"
    for at in own:
        lines[at] = f"- [ ] {lines[at][2:]}"
    return "\n".join(lines)


def mark(root: str, name: str, text: str, done: Collection[int], secrets: Iterable[str]) -> None:
    """The boxes of the document `name` ("plans/…", "specs/…") of the approved `text`, set by which
    of its steps are done: those `as_document` made, found by their words, so one reworded or taken
    out since is left alone, as all else is. Refused as `koloni.write` is."""
    mask = OutputMask(secrets, ASSIGNED_LITERAL)
    made = [_BOX.sub("- [ ]", mask.hide(line)) for line in as_document(text).split("\n")]

    def marked(old: bytes) -> bytes:
        lines = old.decode().split("\n")
        bare = [_BOX.sub("- [ ]", line.rstrip("\r")) for line in lines]
        for n, (at, _words) in _steps(text).items():
            same = [nth for nth, line in enumerate(bare) if line == made[at]]
            if len(same) == made.count(made[at]):  # (else nobody can tell which is this one)
                here = same[made[:at].count(made[at])]
                lines[here] = ("- [x]" if n in done else "- [ ]") + lines[here][5:]
        return "\n".join(lines).encode()

    koloni.write(root, name, None, marked)


def stem(said: str) -> str:
    """A file's name from words in any language, fit for Windows, macOS and Linux: the first few,
    small letters and digits with dashes between; Latin letters without their marks, others as
    they are. "" where none is left."""
    plain = ""
    for ch in unicodedata.normalize("NFC", said[:200].replace("ı", "i")):
        base = unicodedata.normalize("NFKD", ch)[0]
        kept = base if base.isascii() else ch
        plain += kept if kept.isalnum() or unicodedata.category(kept)[0] == "M" else " "
    return "-".join(plain.lower().split()[:WORDS])[:CHARACTERS].strip("-")


def title(text: str) -> str:
    """What an approved plan calls itself: its first heading, before its details and outside its
    code. "" where it has none, or only one that is a step's, a part's, one of `_NO_NAME`, or over
    the list of its steps ("## Adımlar") with other words above it."""
    lines, plain, _out, _own = _read(text)
    words = [lines[at].strip() for at in plain if lines[at].strip()]
    at = next((n for n, line in enumerate(words) if _HEADING.match(line)), None)
    if at is None or _STEP.match(words[at]) or _PART.match(words[at]):
        return ""
    if at and at + 1 < len(words) and _STEP.match(words[at + 1]):
        return ""
    said = _unmarked(_HEADING.sub("", words[at], count=1))
    if kind := _KIND.match(said):
        said = said[kind.end() :]
    return "" if said.rstrip(" :").casefold() in _NO_NAME else said


def write(root: str, text: str, name: str, design: bool, secrets: Iterable[str]) -> str:
    """The approved `text` as a new document, named by the day and `name`; its path in the project.
    Secrets - `secrets`, those KOLONİ knows, those known by their shape - are masked in both; code
    and prose that only name one stay (`ASSIGNED_LITERAL`).
    Refused where it cannot be written (`koloni.write_new`)."""
    mask = OutputMask(secrets, ASSIGNED_LITERAL)
    name = re.sub(r"\A/(plan|spec)\s", "", name, flags=re.IGNORECASE)  # (a message's command)
    named = stem(mask.hide(name)) or ("design" if design else "plan")
    day = date.today().isoformat()  # (by this machine's clock, as the user's files are dated)
    folder = "specs" if design else "plans"
    return koloni.write_new(root, folder, f"{day}-{named}", whole(mask.hide(as_document(text))))


def written(
    root: str, text: str, name: str, design: bool, secrets: Iterable[str]
) -> tuple[str | None, str]:
    """`write`, and the line the chat says of it: its path, or None and why there is none - which
    stops no work."""
    what = "design" if design else "plan"
    try:
        path = write(root, text, name, design, secrets)
    except (Refused, OSError) as failed:  # (an OSError's own message names the user's folders)
        why = failed if isinstance(failed, Refused) else failed.strerror or type(failed).__name__
        return None, NOT_WRITTEN.format(what=what, why=why)
    return path, WRITTEN.format(what=what, path=path)


def take_back(root: str, path: str) -> None:
    """A document whose approval did not stand after all goes again."""
    koloni.write(root, path.removeprefix(f"{koloni.FOLDER}/"), None)
