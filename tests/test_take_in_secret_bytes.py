"""Take in refuses a file of a working copy that holds a secret given in the turn, whatever its
encoding or size, and a file whose name - or whose folder's name - holds one: the card shows no
diff of it, and Apply neither writes it into the project nor records it. Looked for in the file's
bytes (UTF-8 and UTF-16) and in its path (`merge._secret_in`); a file that cannot be read while
there are secrets to look for is held too."""

import asyncio
import contextlib
import json
import pathlib
import subprocess
import types
from pathlib import Path

import pytest

from app.agent import SECRET_IN_COPY, AgentRunner, merge
from app.workspace import Workspace, copies
from tests.test_take_in_scenarios import repository

SECRET = "made-up-turn-value-5150"  # (no token's shape: only knowing it finds it)
NUL_JOINED = "\x00".join(SECRET)  # what UTF-16-LE bytes read as UTF-8 text look like

# Each form a file may hold the secret in, all of them small: "big" is over the size limit only
# because the tests lower it to 64 bytes.
FORMS = {
    "wide.txt": ("K=" + SECRET + "\n").encode("utf-16-le"),  # no BOM: valid UTF-8 as it is
    "bom16.txt": ("K=" + SECRET + "\n").encode("utf-16"),
    "badbyte.txt": ("K=" + SECRET).encode("utf-8") + b"\xff\n",
    "big.txt": ("K=" + SECRET + "\n" + "pad\n" * 20).encode("utf-8"),
    "utf8.txt": ("K=" + SECRET + "\n").encode("utf-8"),
}
NAMED = {f"{SECRET}.txt": b"nothing inside\n", f"dir-{SECRET}/f.txt": b"ok\n"}


@pytest.fixture
def copy(tmp_path, monkeypatch):
    monkeypatch.setattr(merge, "MAX_WRITE_BYTES", 64)
    project, runtime = tmp_path / "proj", tmp_path / "rt"
    project.mkdir()
    runtime.mkdir()
    (project / "keep.txt").write_text("x\n", encoding="utf-8")
    (project / "both.txt").write_text("one\n", encoding="utf-8")
    made = copies.make(project, runtime, "probe")
    made.secrets = lambda: (SECRET,)
    for path, data in {**FORMS, **NAMED, "plain.txt": b"hello\n"}.items():
        (made.root / path).parent.mkdir(exist_ok=True)
        (made.root / path).write_bytes(data)
    return made


def leaks(card: dict, *, but_path: bool = False) -> list[str]:
    """Where the card says the secret, as it is or with a NUL between its letters."""
    shown = {key: value for key, value in card.items() if not (but_path and key == "path")}
    text = json.dumps(shown, ensure_ascii=False, default=str)
    needles = [SECRET, json.dumps(NUL_JOINED)[1:-1], NUL_JOINED]
    return [needle for needle in needles if needle in text]


@pytest.mark.parametrize("path", [*FORMS, *NAMED])
def test_the_card_refuses_a_file_holding_the_secret_in_any_form(copy, path):
    card = merge._merge_file(copy, path)
    assert card is not None
    assert card["state"] == "refused" and card["note"] == SECRET_IN_COPY, card
    assert card["diff"] is None and card["additions"] is None and card["deletions"] is None
    # (A name holding the value is the card's path itself: what the card says of it does not.)
    assert leaks(card, but_path=path in NAMED) == [], card


def test_a_file_both_sides_changed_is_refused_not_merged(copy):
    (copy.root / "both.txt").write_bytes(("K=" + SECRET).encode("utf-16-le"))
    (copy.project / "both.txt").write_text("two\n", encoding="utf-8")
    card = merge._merge_file(copy, "both.txt")
    assert card is not None and card["state"] == "refused", card
    assert card["diff"] is None and "sides" not in card and leaks(card) == [], card


def test_a_plain_file_stays_ready_with_its_diff(copy):
    card = merge._merge_file(copy, "plain.txt")
    assert card is not None and card["state"] == "ready" and card["note"] is None, card
    assert "+hello" in card["diff"]


class _Untouched:
    """A runner whose records must not be reached: Apply refuses before anything is opened."""

    bus = types.SimpleNamespace(emit=lambda *a, **k: pytest.fail("an event was sent"))
    _copies: dict = {}

    def _factory(self):
        pytest.fail("a session was opened: something would have been recorded")

    def _apply_text(self, *_a, **_k):
        pytest.fail("the text went on record")


def apply(copy, path) -> str | None:
    ctx = types.SimpleNamespace(agent_id="agent1", run_id="run1", cid="c1")
    return AgentRunner._apply_file(_Untouched(), ctx, copy, Workspace(copy.project), path)


@pytest.mark.parametrize("path", [*FORMS, *NAMED])
def test_apply_refuses_it_and_writes_and_records_nothing(copy, path):
    assert apply(copy, path) == SECRET_IN_COPY
    assert not (copy.project / path).exists()


def test_apply_refuses_a_file_rewritten_as_utf16_after_its_card(copy):
    card = merge._merge_file(copy, "plain.txt")
    assert card is not None and card["state"] == "ready"
    (copy.root / "plain.txt").write_bytes(("K=" + SECRET).encode("utf-16-le"))
    assert apply(copy, "plain.txt") == SECRET_IN_COPY
    assert not (copy.project / "plain.txt").exists()


def unreadable(monkeypatch, *names: str) -> None:
    """These files cannot be read (held open by another program, say) - on any platform."""
    real = pathlib.Path.read_bytes

    def read_bytes(self: Path) -> bytes:
        if self.name in names:
            raise PermissionError(13, "Access is denied")
        return real(self)

    monkeypatch.setattr(pathlib.Path, "read_bytes", read_bytes)


def test_an_unreadable_file_is_held_while_there_are_secrets(copy, monkeypatch):
    unreadable(monkeypatch, "plain.txt", f"{SECRET}.txt")
    assert merge._secret_in(copy, "plain.txt")
    assert merge._secret_in(copy, f"{SECRET}.txt")  # (its name, whatever its read does)


def test_an_unreadable_file_is_no_secret_where_there_is_none(copy, monkeypatch):
    unreadable(monkeypatch, "plain.txt")
    copy.secrets = lambda: ()
    assert not merge._secret_in(copy, "plain.txt")


def test_a_folder_whose_name_holds_the_secret(copy):
    assert merge._secret_in(copy, f"dir-{SECRET}")
    assert not merge._secret_in(copy, "keep.txt")


# --- the file changes between the read that is shown or recorded and the look for a secret ----

HOLDS = ("K=" + SECRET + "\n").encode("utf-8")


def test_the_card_looks_in_the_very_text_it_shows(copy, monkeypatch):
    """Read with the secret for the diff, clean by the time it is looked at again: refused."""
    target, real = copy.root / "plain.txt", merge._secret_in
    target.write_bytes(HOLDS)

    def later(*args, **kwargs):  # (another writer's turn comes between the two reads)
        target.write_bytes(b"hello\n")
        return real(*args, **kwargs)

    monkeypatch.setattr(merge, "_secret_in", later)
    card = merge._merge_file(copy, "plain.txt")
    assert card is not None and card["state"] == "refused" and card["diff"] is None, card


def test_apply_records_only_text_it_looked_in(copy, monkeypatch):
    """Clean when it is looked at, written with the secret just after: what goes on record is
    the text that was looked in, never the later one."""
    import app.agent

    target, real, went = copy.root / "plain.txt", merge._secret_in, []

    def earlier(*args, **kwargs):
        found = real(*args, **kwargs)
        target.write_bytes(HOLDS)
        return found

    class Session:
        def scalars(self, _statement):
            return []

        def commit(self):
            pass

    class Runner:
        bus = types.SimpleNamespace(emit=lambda *a, **k: None)
        _copies: dict = {}

        @contextlib.contextmanager
        def _factory(self):
            yield Session()

        def _line_of(self, agent_id):
            return [agent_id]

        def _apply_text(self, _session, _ctx, _ws, _path, _rows, texts, *_more):
            went.append(texts[1] or "")
            return None, []

    monkeypatch.setattr(app.agent, "_secret_in", earlier)
    ctx = types.SimpleNamespace(agent_id="agent1", run_id="run1", cid="c1")
    said = AgentRunner._apply_file(Runner(), ctx, copy, Workspace(copy.project), "plain.txt")
    assert not [one for one in went if SECRET in one], (said, went)


def test_a_file_of_both_is_held_for_its_secret(tmp_path):
    """The project has its own there too: that reason is asked anew at each look (`_held_before`),
    a secret's stays - so the secret's is the one said."""
    project, runtime = tmp_path / "proj", tmp_path / "rt"
    project.mkdir()
    (project / ".gitignore").write_text("local.cfg\n", encoding="utf-8")
    repository(project)
    (project / "local.cfg").write_text("the user's\n", encoding="utf-8")
    made = copies.make_branch(project, runtime, "probe", "x")
    made.secrets = lambda: (SECRET,)
    (made.root / "local.cfg").write_text(f"K={SECRET}\n", encoding="utf-8")
    # (Given to git by force: one git ignores is no part of the work, and holds nothing.)
    subprocess.run(["git", "add", "-f", "local.cfg"], cwd=made.root, check=True)
    runner = types.SimpleNamespace(
        _commit_message=lambda *_said: "m", settings=types.SimpleNamespace(runtime_root=runtime)
    )
    held = asyncio.run(AgentRunner._commit_line(runner, None, made, "x"))
    assert held == {"local.cfg": SECRET_IN_COPY}
