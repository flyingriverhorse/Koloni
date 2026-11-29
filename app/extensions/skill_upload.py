"""A skill uploaded from the app's page, as a chosen folder's files or a .zip.
The files arrive base64-encoded in the request and are read in memory, under the rules of a
folder on disk (`app.extensions.skills.made`) and the path check used for GitHub skills
(`safe_path`). Nothing is kept until the user adds what the card showed."""

import base64
import binascii
import io
import lzma
import stat
import zipfile
import zlib

from app.extensions.skill_github import safe_path
from app.extensions.skills import (
    Found,
    SkillError,
    blob_id,
    capped,
    left_out_dir,
    left_out_file,
    made,
    one_case,
)
from app.shapes.schemas import SkillUpload


def _bytes(text: str) -> bytes:
    """Decode base64 text; SkillError when it is not valid base64."""
    try:
        return base64.b64decode(text, validate=True)  # (else junk is dropped unsaid)
    except binascii.Error:
        raise SkillError("the upload could not be read: it is not base64") from None


def _size(payload: str) -> int:
    """A file's size in bytes, worked out from its base64 text before it is decoded."""
    return len(payload) * 3 // 4 - payload[-2:].count("=")


def _chosen[T](entries: list[tuple[str, T | None]]) -> tuple[str | None, dict[str, T], list[str]]:
    """Split an upload's entries into the files kept and the paths left out.
    Each entry is a path and its payload; a payload of None is a link, which is left out. Returns
    the top folder (the chosen folder's name, first in every path and not part of the skill; None
    when the paths do not share one), the kept files by their path in the skill, and the left-out
    paths. SkillError for a path no file of this machine may have, for two paths that differ only
    in case, or for a top folder whose files are never copied."""
    rels = [rel for rel, _payload in entries]
    for rel in rels:
        if not safe_path(rel):
            raise SkillError(f"{rel!r} is a path no file of this machine may have")
    if len({one_case(rel) for rel in rels}) != len(rels):
        raise SkillError("two of its files have the same name but for its case")
    tops = {rel.split("/")[0] for rel in rels}
    top = tops.pop() if len(tops) == 1 and all("/" in rel for rel in rels) else None
    if top and left_out_dir(top):
        raise SkillError(f"{top} is a folder whose files are never copied: choose the skill's own")
    kept: dict[str, T] = {}
    skipped: list[str] = []
    for rel, payload in entries:
        parts = rel.split("/")[1:] if top else rel.split("/")
        out = next((at for at, part in enumerate(parts[:-1]) if left_out_dir(part)), None)
        if out is not None:
            skipped.append("/".join(parts[: out + 1]) + "/")
        elif payload is None or left_out_file(parts[-1]):
            skipped.append("/".join(parts))
        else:
            kept["/".join(parts)] = payload
    return top, kept, list(dict.fromkeys(skipped))  # (a left-out folder is said once)


def _unzipped(data: str) -> tuple[str | None, dict[str, bytes], list[str]]:
    """The kept files of a .zip, as (top folder, contents by path, left-out paths).
    Only the kept files are read, each only as far as its header says, and a file is refused when
    it holds another size than its header says (a zip bomb). Links are left out and macOS's
    `__MACOSX/` entries are ignored; the header sizes are checked against the skill's limits
    first. SkillError when the .zip cannot be read."""
    try:
        with zipfile.ZipFile(io.BytesIO(_bytes(data))) as archive:
            # (__MACOSX/: what macOS's Finder puts beside the folder it zipped, not the skill)
            infos = [
                info
                for info in archive.infolist()
                if not info.is_dir() and not info.filename.startswith("__MACOSX/")
            ]
            top, kept, skipped = _chosen(
                [
                    (info.filename, None if stat.S_ISLNK(info.external_attr >> 16) else info)
                    for info in infos
                ]
            )
            capped({rel: ("", info.file_size) for rel, info in kept.items()})  # (as it says)
            contents: dict[str, bytes] = {}
            for rel, info in kept.items():
                with archive.open(info) as member:
                    contents[rel] = member.read(info.file_size + 1)
                if len(contents[rel]) != info.file_size:
                    raise SkillError(f"{info.filename!r} in the .zip is not the size it says")
            return top, contents, skipped
    except SkillError:
        raise
    # (an encrypted member, an unknown compression's NotImplementedError: RuntimeError; a
    # broken bzip2 / lzma member: OSError / LZMAError; a broken header: ValueError - a name
    # that is not the UTF-8 it says among them)
    except (
        zipfile.BadZipFile,
        RuntimeError,
        zlib.error,
        EOFError,
        OSError,
        lzma.LZMAError,
        ValueError,
    ) as exc:
        raise SkillError(f"the .zip could not be read: {exc}") from None


def listing(upload: SkillUpload) -> Found:
    """The skill an upload holds, as a `Found` listing; SkillError says why it is none.
    It reads the .zip when there is one, else the chosen files, whose sizes are checked against
    the limits before anything is decoded."""
    if upload.zip is not None:
        top, contents, skipped = _unzipped(upload.zip)
    else:
        top, sent, skipped = _chosen([(file.path, file.data) for file in upload.files or []])
        capped({rel: ("", _size(payload)) for rel, payload in sent.items()})  # before decoding
        contents = {rel: _bytes(payload) for rel, payload in sent.items()}
    listed = {rel: (blob_id(data), len(data)) for rel, data in contents.items()}
    return made(f"uploaded ({top})" if top else "uploaded", listed, contents, skipped)
