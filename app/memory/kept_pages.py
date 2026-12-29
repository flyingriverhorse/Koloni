"""The pages a knowledge's last learning read, as KOLONİ kept them, for the user to read on the
Sources page, and what a model is told of them for a question asked there. A page is named by its
place in learned.json's list or by its address, never by a path."""

import functools
import json
import unicodedata

from app.memory import knowledge
from app.toolbox import web
from app.workspace import koloni

TITLE_CHARS = 120
_MARKS = "#*_` \t\xa0"  # (markdown's, around a title's words)


def _folded(text: str) -> str:
    """Text to look words up in: no case, no accents, and ı is an i (as `shell/fold.ts`)."""
    plain = unicodedata.normalize("NFD", text.casefold())
    return "".join(ch for ch in plain if not unicodedata.combining(ch)).replace("ı", "i")


# shortcut: one knowledge's pages are held at a time, all their text; read only the opened page's
# parts if hundreds of long pages are felt.
@functools.lru_cache(maxsize=1)
def _texts(root: str, where: str, record: str) -> dict[str, dict]:
    """The text kept of each page, by its source - read once for its learning (`record`: its
    learned.json, as JSON)."""
    return knowledge._kept_texts(root, where, json.loads(record))


def _listed(root: str, known: dict) -> list[tuple[str, str | None]]:
    """Every page in learned.json's list, in its order: its source, and the text kept of it."""
    record = knowledge.learned(root, known) or {}
    kept = _texts(root, knowledge.folder_of(known), json.dumps(record))
    pages = record.get("pages")
    sources = [
        str(one.get("source", "")) if isinstance(one, dict) else ""
        for one in (pages if isinstance(pages, list) else [])
    ]
    return [(one, kept.get(web._line(one, 300), {}).get("text")) for one in sources]


def _title(text: str | None) -> str | None:
    """The first line of a page's text that has a word in it, without markdown's marks."""
    for line in (text or "").splitlines():
        # (no regex: over a page's long run of "#" one took minutes)
        if named := line.strip().lstrip(_MARKS + ">=-").rstrip(_MARKS):
            return named[:TITLE_CHARS]
    return None


def pages(root: str, known: dict, find: str = "") -> list[tuple[int, str | None]]:
    """Each page's place in the list and its title; only those with `find` in their address or
    their text, where it is given."""
    asked = _folded(find.strip())
    return [
        (at, _title(text))
        for at, (source, text) in enumerate(_listed(root, known))
        if not asked or asked in _folded(f"{source}\n{text or ''}")
    ]


def page(root: str, known: dict, at: int) -> tuple[str, str | None] | None:
    """One page by its place in the list: its source and its text; None where there is none."""
    listed = _listed(root, known)
    return listed[at] if 0 <= at < len(listed) else None


# (It has no tool or file here, and its answer once told the user so.)
ASKED = (
    "You answer the user's question about {topic} from what KOLONİ learned of it: its guide and "
    "what its pages say, both below. What neither says, you do not know: say so - never answer it "
    "from memory. Beside what you say name the page it is from, by its title or its address, and "
    "where the guide marks an entry unsure, say to try it first. The user reads your answer as it "
    "is: answer the question alone. Never name a file or a folder KOLONİ keeps, and do not speak "
    "of tools, of searching or of what you were given."
)


def asked_of(root: str, known: dict, question: str) -> list[dict]:
    """What a model is asked for a question on the Sources page (Ask it something): the guide - not
    its list of sections, which it cannot open -, the parts of the pages `knowledge.lookup` finds
    for the question's words, each under its page's address, and the question."""
    record, text = knowledge.learned(root, known) or {}, knowledge.guide(root, known) or ""
    told = ASKED.format(topic=known["topic"])
    if why := knowledge.stale(root, known, record):
        told += f" The guide may be old ({why}): say so in your answer."
    if other := knowledge.version_warning(record):
        told += f" Its {other}: say so in your answer."
    if record.get("sections"):  # (else such a heading is the guide's own)
        text = text.rpartition(knowledge.LISTED)[0] or text
    text = text[: knowledge.MAX_BRIEF]
    told += f"\n\nThe guide:\n{web.framed(text, knowledge.WHAT)}\n\n"
    where = f"{koloni.FOLDER}/{knowledge.folder_of(known)}"
    parts = []
    for at, part in knowledge.lookup(root, known, knowledge._terms(question)):
        kept = koloni._text(root, f"{where}/{at.rpartition(':')[0]}")[0] or ""
        source = kept.partition("\nSource: ")[2].partition("\n")[0]
        parts.append(f"{source}\n{part}")
    if parts:
        found = web.framed("\n\n".join(parts), knowledge.WHAT)
        told += f"What its pages say of the question, each part under its page's address:\n{found}"
    else:
        told += "Its pages have none of the question's words."
    return [{"role": "system", "content": told}, {"role": "user", "content": question}]
