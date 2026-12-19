"""Whose an uncommitted change is, by KOLONİ's record of the chat Orchestrator's own writes
(`waiting.whose`): its own ("yours"), the user's alone ("theirs"), or both in one file ("mixed").
Real git in a temp repository; the writes as `FileChange` keeps them - digests of the bytes on disk.
(`core.autocrlf` is read on every platform: no skip.)"""

import hashlib

import pytest

from app.agent import waiting
from tests.test_dal_takim import repo  # noqa: F401  (a fixture)
from tests.test_git_view import run
from tests.test_take_in_scenarios import needs_git

pytestmark = needs_git

LF = b"one\ntwo\nthree\n"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def committed(repo, data: bytes, autocrlf: str = "false"):
    run(repo, "config", "core.autocrlf", autocrlf)
    (repo / "notes.txt").write_bytes(data)
    run(repo, "add", "notes.txt")
    run(repo, "commit", "-qm", "notes")


def wrote(repo, before: bytes, after: bytes):
    """The Orchestrator's write as KOLONİ keeps it, done on disk."""
    (repo / "notes.txt").write_bytes(after)
    return ("modify", sha(before), sha(after))


@pytest.mark.parametrize("form", ["lf", "crlf"])
def test_with_autocrlf_its_own_write_of_a_file_is_its_own_however_the_disk_ends_lines(
    repo,  # noqa: F811
    form,
):
    # G107 (live, Windows): git checks the file out CRLF, an agent or an editor left it LF - the
    # first write's `before_sha` (the bytes on disk) never met HEAD's blob as checked out, and the
    # Orchestrator's own file was told as "the user's".
    committed(repo, LF, autocrlf="true")
    on_disk = LF if form == "lf" else LF.replace(b"\n", b"\r\n")
    (repo / "notes.txt").write_bytes(on_disk)
    write = wrote(repo, on_disk, on_disk.replace(b"two", b"TWO-lead"))
    assert waiting.whose(repo, "notes.txt", [write]) == "yours"


def test_a_change_of_more_than_line_ends_before_its_write_is_never_taken_for_the_commit(
    repo,  # noqa: F811
):
    # (the two digests are exact: only the commit's content in git's two spellings starts a chain)
    committed(repo, LF, autocrlf="true")
    users = LF.replace(b"three", b"THREE-user")
    write = wrote(repo, users, users.replace(b"two", b"TWO-lead"))
    assert waiting.whose(repo, "notes.txt", [write]) == "mixed"


def test_writes_already_committed_start_no_chain_and_a_later_one_does(repo):  # noqa: F811
    committed(repo, LF)
    first = wrote(repo, LF, LF.replace(b"one", b"ONE-lead"))
    run(repo, "commit", "-qam", "its own, committed")
    now = LF.replace(b"one", b"ONE-lead")
    second = wrote(repo, now, now.replace(b"two", b"TWO-lead"))
    assert waiting.whose(repo, "notes.txt", [first, second]) == "yours"
    # (its first write is in HEAD now: the user's edit after it is the user's alone)
    (repo / "notes.txt").write_bytes(now.replace(b"three", b"THREE-user"))
    assert waiting.whose(repo, "notes.txt", [first]) == "theirs"


def test_a_file_the_chat_wrote_and_the_user_changed_after_holds_both(repo):  # noqa: F811
    committed(repo, LF)
    lead = LF.replace(b"one", b"ONE-lead")
    write = wrote(repo, LF, lead)
    (repo / "notes.txt").write_bytes(lead.replace(b"three", b"THREE-user"))
    assert waiting.whose(repo, "notes.txt", [write]) == "mixed"
    assert waiting.whose(repo, "notes.txt", None) == "theirs"
