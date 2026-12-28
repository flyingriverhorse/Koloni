"""Routes for files added to a chat message.
A file is sent one at a time as the request's body - never as JSON, and never more than
`attachments.MAX_BYTES` read - kept as the conversation's, and served only with the page key,
as every other `/api` address is."""

import asyncio
import re
from pathlib import Path, PurePath
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import git
from app.api.conversations import set_level
from app.api.deps import get_session, require_origin, require_own_origin
from app.db.models import Attachment, Conversation, project_of
from app.judge import injection
from app.levels import FULL_ACCESS
from app.shapes.schemas import AttachmentOut, AttachmentTextOut
from app.shapes.serialize import attachment_out, conversation_out
from app.toolbox import git_issues, web
from app.workspace import attachments, is_secret, project_files
from app.workspace.views import HEADERS, Refused

router = APIRouter(prefix="/api", tags=["attachments"])

TAKES_DOWN = "A chat with a GitHub issue works at Full auto, and this one is at Full access. "


def _attachment(session: Session, attachment_id: str) -> Attachment:
    """The attachment row, or 404."""
    found = session.get(Attachment, attachment_id)
    if found is None:
        raise HTTPException(404, "attachment not found")
    return found


@router.post(
    "/conversations/{conversation_id}/attachments",
    response_model=AttachmentOut,
    status_code=201,
    # Only from the app's own page, at every level: the page sends each file waiting in the box
    # with the user's own next message - maybe after the chat was raised.
    dependencies=[Depends(require_own_origin)],
)
async def add_attachment(
    conversation_id: str,
    request: Request,
    name: str = Query(max_length=1000),
    frame_of: str | None = Query(None, max_length=32),
    size: int | None = Query(None, gt=attachments.MAX_BYTES, lt=2**63),
    session: Session = Depends(get_session),
):
    """One file for the conversation's next message, or a frame the page took of a video
    of it: kept, and said what it is - by its bytes, not its name. With `size`: a video
    larger than a file may be, by its first bytes - it goes as its frames alone. Only from
    the app's own page."""
    shown = _room_for(session, conversation_id, name, frame_of)
    most = attachments.MAX_HEAD if size else attachments.MAX_BYTES
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > most:
            raise HTTPException(
                413,
                f"a video larger than {attachments.MAX_BYTES // 2**20} MB "
                f"is sent as its first {most // 2**10} KB"
                if size
                else f"a file is {most // 2**20} MB at most",
            )
    return await _keep(session, request, conversation_id, shown, frame_of, bytes(data), size)


@router.post(
    "/conversations/{conversation_id}/attachments/project",
    response_model=AttachmentOut,
    status_code=201,
    dependencies=[Depends(require_own_origin)],
)
async def add_project_file(
    conversation_id: str,
    request: Request,
    path: str = Query(max_length=4000),
    session: Session = Depends(get_session),
):
    """ "A file of the project…": one of the chat's project, by the Workspace's rules -
    never a secret, a link or a place KOLONİ never opens."""
    shown = _room_for(session, conversation_id, path, None)
    project = project_of(session, session.get_one(Conversation, conversation_id))
    if project is None:
        raise HTTPException(404, "this chat has no project folder")
    try:
        data = await asyncio.to_thread(
            project_files.bytes_of, project.root_path, path, attachments.MAX_BYTES
        )
    except Refused as refused:
        raise HTTPException(refused.status, str(refused)) from None
    return await _keep(session, request, conversation_id, shown, None, data)


class QuoteFile(BaseModel):
    path: str | None = Field(default=None, max_length=4000)
    was: str | None = Field(default=None, max_length=4000)
    text: str | None = None


class QuoteIn(BaseModel):
    """Lines the user picked to ask about, and the file they are of (None: of several). `was`: the
    name it was renamed from. `part`: not whole lines - it may begin inside a value."""

    path: str | None = Field(max_length=4000)
    was: str | None = Field(default=None, max_length=4000)
    part: bool
    text: str
    files: list[QuoteFile] | None = None


# `NAME=value`, `NAME: value`, `export NAME=value`, up to the value. (One that begins with `=`, or
# is empty, may be the end of a key's base64: that "name" is the key.)
# shortcut: a line inside a value of several lines that looks so shows its "name".
NAMED = re.compile(r"(\s*(?:export\s+)?[A-Za-z_][\w.-]*(?:\s*=|:(?=\s))\s*)[^\s=]", re.ASCII)


def _names_alone(text: str, bare: bool) -> str:
    """A secret file's lines as a model may see them: which names there are, never a value; `bare`:
    not even those."""
    out = []
    for line in re.split(r"\r\n?|\n", text):
        named = None if bare else NAMED.match(line)
        out.append(f"{named[1]}***" if named else "***" if line.strip() else "")
    return "\n".join(out)


def _quoted(text: str, path: str | None, was: str | None, part: bool) -> str:
    names = [name for name in (path, was) if name]
    if path and path.strip() and not any(map(is_secret, names)):
        return text
    # (in free notes, `secrets.txt`, a password may stand where a name does: nothing of a line goes)
    free = any(is_secret(name) and ".env" not in PurePath(name).name.lower() for name in names)
    return _names_alone(text, part or free)


@router.post("/quote", dependencies=[Depends(require_own_origin)])
def quoted(body: QuoteIn) -> dict[str, str]:
    """ "Ask about these lines": the lines as they go into the message box. Of a file named like a
    secret, now or before it was renamed, no value goes, of a `.env` the
    names; any other's are as they are."""
    files = body.files
    if files is None:
        return {"text": _quoted(body.text, body.path, body.was, body.part)}
    if (
        body.path is not None
        or body.was is not None
        or len(files) < 2
        or any(not f.path or not f.path.strip() or f.text is None for f in files)
        or "\n".join(f.text or "" for f in files) != body.text
    ):
        return {"text": _names_alone(body.text, body.part)}
    return {"text": "\n".join(_quoted(f.text or "", f.path, f.was, body.part) for f in files)}


@router.post(
    "/conversations/{conversation_id}/attachments/github-issue",
    status_code=201,
    dependencies=[Depends(require_own_origin)],
)
async def add_github_issue(
    conversation_id: str,
    request: Request,
    ref: str = Query(max_length=300),
    session: Session = Depends(get_session),
):
    """ "From a GitHub issue…": an issue - its number in the project's repository or its
    address - read with the user's own gh, kept as a file of the next message. Anyone can write
    an issue: its text is framed as data (`web.framed`, as a fetched page is), and noted where it
    reads like orders; its name holds its number alone, never its title. A chat at Full access goes
    down to Full auto with it, however it came there: a new chat may start so by Settings."""
    conversation = session.get(Conversation, conversation_id)
    if conversation is None:
        raise HTTPException(404, "conversation not found")
    project = project_of(session, conversation)
    if project is None:
        raise HTTPException(404, "this chat has no project folder")
    try:
        ref = git_issues.issue_ref(ref)
        # (Room for it first: GitHub is not asked for a file the message cannot take.)
        shown = _room_for(session, conversation_id, f"github-issue-{ref.rsplit('/')[-1]}.md", None)
        found = await asyncio.to_thread(git_issues.issue, Path(project.root_path), ref)
    except git.Refused as refused:
        raise HTTPException(422, str(refused)) from None
    text = found["text"]
    # shortcut: what reads like orders is noted for the agent only - the user is not warned
    # (`injection.warn` needs a turn); warn at the turn's start if a planted issue is seen.
    marked = (f"{injection.NOTE}\n" if injection.scan(text, "web") else "") + web.framed(
        text, attachments.ISSUE
    )
    session.refresh(conversation)  # (gh took its time)
    lowered = conversation.permission_mode == FULL_ACCESS
    if lowered:
        set_level(request, conversation, "full_auto", TAKES_DOWN)
    added = await _keep(session, request, conversation_id, shown, None, marked.encode("utf-8"))
    if lowered:
        payload = conversation_out(conversation)
        request.app.state.bus.emit(conversation_id, None, "conversation.updated", payload)
    return {"attachment": added, "number": found["number"], "url": found["url"]}


def _room_for(session: Session, conversation_id: str, name: str, frame_of: str | None) -> str:
    """The name a file is kept by, once the next message has room for it."""
    if session.get(Conversation, conversation_id) is None:
        raise HTTPException(404, "conversation not found")
    try:
        shown = attachments.clean_name(name)
    except attachments.Refused as exc:
        raise HTTPException(422, str(exc)) from None

    def unsent(*where) -> int:
        return (
            session.scalar(
                select(func.count())
                .select_from(Attachment)
                .where(
                    Attachment.conversation_id == conversation_id,
                    Attachment.message_id.is_(None),
                    *where,
                )
            )
            or 0
        )

    if frame_of is not None:
        video = session.get(Attachment, frame_of)
        if video is None or video.conversation_id != conversation_id or video.kind != "video":
            raise HTTPException(422, "a frame is of a video added to this conversation")
        if video.message_id is not None:  # (it would never reach its message)
            raise HTTPException(409, "its video was sent already")
        if unsent(Attachment.frame_of == frame_of) >= attachments.MAX_FRAMES:
            raise HTTPException(422, f"a video has {attachments.MAX_FRAMES} frames at most")
    elif unsent(Attachment.frame_of.is_(None)) >= attachments.MAX_FILES:
        raise HTTPException(422, f"a message has {attachments.MAX_FILES} files at most")
    else:
        # One name, one file of the chat: agents name them ("a.png", then "a (2).png").
        taken = set(
            session.scalars(
                select(Attachment.name).where(
                    Attachment.conversation_id == conversation_id, Attachment.frame_of.is_(None)
                )
            )
        )
        stem, suffix, number = PurePath(shown).stem, PurePath(shown).suffix, 2
        while shown in taken:
            shown, number = f"{stem} ({number}){suffix}", number + 1
    return shown


async def _keep(
    session: Session,
    request: Request,
    conversation_id: str,
    shown: str,
    frame_of: str | None,
    data: bytes,
    size: int | None = None,
) -> dict:
    """Store one file and say it was created; `size`: of a video larger than a file may be,
    of which `data` is the first bytes."""
    if not data:
        raise HTTPException(422, "the file is empty")
    # (A PDF's pages are read off the app's loop.)
    kind, mime, summary, text = await asyncio.to_thread(attachments.read, data, shown)
    if frame_of is not None and kind != "image":
        raise HTTPException(422, "a frame is an image")
    if size is not None and kind != "video":
        raise HTTPException(
            422,
            f"a file is {attachments.MAX_BYTES // 2**20} MB at most; "
            "only a larger video is taken, as its frames",
        )
    added = Attachment(
        conversation_id=conversation_id,
        frame_of=frame_of,
        name=shown,
        kind=kind,
        mime=mime,
        size=size or len(data),
        summary=attachments.FRAMES_ONLY if size else summary,
    )
    session.add(added)
    session.flush()
    # A program's bytes are not kept at all: only its name and size; nor a larger video's.
    attachments.keep(
        request.app.state.settings.runtime_root,
        conversation_id,
        added.id,
        None if kind == "executable" or size else data,
        text,
    )
    session.commit()
    payload = attachment_out(added)
    request.app.state.bus.emit(conversation_id, None, "attachment.created", payload)
    return payload


@router.delete(
    "/attachments/{attachment_id}", status_code=204, dependencies=[Depends(require_origin)]
)
async def remove_attachment(
    attachment_id: str, request: Request, session: Session = Depends(get_session)
):
    """The ×: a file taken off the next message, with the frames of it. One sent stays
    with its message.
    shortcut: one added and never sent nor taken off (the page closed) stays until its chat
    is deleted - the composer shows it again; sweep old unsent ones if they pile up."""
    found = _attachment(session, attachment_id)
    if found.message_id is not None:
        raise HTTPException(409, "it was sent with a message: it stays with it")
    gone = [found, *session.scalars(select(Attachment).where(Attachment.frame_of == found.id))]
    cid = found.conversation_id
    for one in reversed(gone):  # (the frames first: they point at it)
        session.delete(one)
        session.flush()
    session.commit()
    for one in gone:
        attachments.forget(request.app.state.settings.runtime_root, cid, one.id)
        request.app.state.bus.emit(cid, None, "attachment.deleted", {"id": one.id})
    return Response(status_code=204)


@router.get("/attachments/{attachment_id}/file")
def attachment_file(attachment_id: str, request: Request, session: Session = Depends(get_session)):
    """The file as it was added. Only an image, a video or a PDF is shown as what it is;
    anything else is a download - nothing of it runs in the app's page."""
    found = _attachment(session, attachment_id)
    path = attachments.path_of(
        request.app.state.settings.runtime_root, found.conversation_id, found.id
    )
    if path is None:
        raise HTTPException(404, "only its name and size are kept")
    shown = found.kind in attachments.SHOWN
    way = "inline" if shown else "attachment"
    return Response(
        path.read_bytes(),
        media_type=found.mime if shown else "application/octet-stream",
        headers={**HEADERS, "Content-Disposition": f"{way}; filename*=UTF-8''{quote(found.name)}"},
    )


@router.get("/attachments/{attachment_id}/text", response_model=AttachmentTextOut)
def attachment_text(attachment_id: str, request: Request, session: Session = Depends(get_session)):
    """What a model is given of it: the text taken out, its secrets masked."""
    found = _attachment(session, attachment_id)
    return {
        "text": attachments.text_of(
            request.app.state.settings.runtime_root, found.conversation_id, found.id
        )
    }
