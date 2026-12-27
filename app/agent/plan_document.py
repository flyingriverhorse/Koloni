"""An approved plan or design as a document of the project (0.2.3): written by KOLONİ as the user
approves it (`api.runs.approve_plan`), never before - to `.koloni/plans/` or `.koloni/specs/`, the
text as they approved it, its steps as boxes (`as_document`). KOLONİ checks none of it afterwards:
the Orchestrator marks the steps.

Plain functions: they write files."""

import re
import unicodedata
from collections.abc import Iterable
from datetime import date

from app.judge import whole
from app.shell.commands import ASSIGNED_LITERAL, OutputMask
from app.toolbox.tools_at_work import DETAILS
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


def as_document(text: str) -> str:
    """An approved plan's text, word for word: each step a box (`- [ ]`), one the user left out
    struck through (that it is not to be done stands under the steps, as approved), each line they
    added a box too. Numbered lines that are not one list, 1 to n, stay as they are, and so does
    everything under `DETAILS`."""
    lines = text.replace("\r\n", "\n").split("\n")
    plain, code = [], ""  # the lines before the details, outside code blocks (`code`: its fence)
    for at, line in enumerate(lines):
        fence = _FENCE.match(line)
        if code:  # (over at a fence as long or longer, with nothing after it)
            if fence and fence[1].startswith(code) and not fence[2].strip():
                code = ""
        elif fence and not (fence[1][0] == "`" and "`" in fence[2]):
            code = fence[1]
        elif line.rstrip() == DETAILS:
            break
        else:
            plain.append(at)
    end = plain[-1] + 1 if plain else 0
    out = {lines[at][2:].rstrip() for at in _under(lines[:end], LEFT_OUT)}
    own = _under(lines[:end], ADDED)
    steps = [(at, int(one[1] or one[2])) for at in plain if (one := _STEP.match(lines[at]))]
    if [number for _at, number in steps] == list(range(1, len(steps) + 1)):
        for at, _number in steps:
            words = lines[at].lstrip("# ").rstrip()
            lines[at] = f"- ~~{words}~~" if lines[at].rstrip() in out else f"- [ ] {words}"
    for at in own:
        lines[at] = f"- [ ] {lines[at][2:]}"
    return "\n".join(lines)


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
