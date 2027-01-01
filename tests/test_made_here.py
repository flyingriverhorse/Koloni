"""What KOLONİ's record knows of a file a line deletes - an agent of this chat wrote it, in this
same work, and nobody else since - told to Full auto's judge as a fact (`app.agent.made_here`): it
refused an agent three times the deletion of a page that agent had written only to look at. Told
only where there is no doubt: a wrong one lets the user's work go (the review of 28 Dec 2026)."""

import json
import os
import shutil
import sys
import time
from datetime import timedelta
from types import SimpleNamespace

import pytest

from app.agent import made_here
from app.agent.risk_judge_mixin import CHANGED
from app.db.models import FileChange, ToolCall
from app.judge import risk_judge
from app.shell.command_runner import SAME_EFFECT
from app.workspace import sha256_text
from tests.fakes import Script
from tests.test_agent_commands import cmd
from tests.test_agent_writes import edit, write
from tests.test_best_way_chat import sent
from tests.test_chat_flow import text
from tests.test_dal_takim import repo  # noqa: F401  (a fixture)
from tests.test_full_auto_judge import go, said
from tests.test_judge_scenarios import judging  # noqa: F401  (a fixture)
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import needs_git

pytestmark = [pytest.mark.judge, pytest.mark.no_po]
RECORD = "KOLONİ's record: an agent of this chat wrote these files whole"
PAGE = "<p>a look</p>\n"


@pytest.mark.parametrize(
    ("line", "cwd", "files"),
    [
        ("rm public/look.html", ".", ["public/look.html"]),
        ("rm -f ./look.html", "public", ["public/look.html"]),
        ("git diff --check\nrm look.html\nnpm test", ".", ["look.html"]),
        (
            "Remove-Item -LiteralPath 'public\\look.html' -Force -ErrorAction SilentlyContinue",
            ".",
            ["public/look.html"],
        ),
        ("Remove-Item a.html, b.html; git add -A a.html", ".", ["a.html", "b.html"]),
        ("rm 'my page.html'", ".", ["my page.html"]),
        ("del public\\look.html", ".", ["public/look.html"]),
        ("rm look.html\rrm -rf src", ".", ["look.html", "src"]),  # (two lines to PowerShell)
        ("git status\r\nri .\\look.html\r\n", ".", ["look.html"]),
    ],
)
def test_the_files_a_plain_delete_names(line, cwd, files):
    assert made_here.deleted(line, cwd) == files


@pytest.mark.parametrize(
    "line",
    [
        "npm test",
        "rm public/*",
        "rm ${prefix}look.html",
        'rm "look.html"".old"',
        "Remove-Item 'look[1].html'",  # (a wildcard to PowerShell: look1.html)
        "rm 'public\\look.html'",  # (a name with a backslash in it, but to PowerShell)
        "git -C other rm look.html",
        "cd other && rm look.html",
        ". ./env.sh; rm look.html",
        "rm ../look.html",
        "rm /srv/look.html",
        "rm look.html > notes.md",
        "rm look\u20281.html",
        "mv notes.md look.html && rm look.html",
        "Move-Item -Force drafts/* .; Remove-Item look.html",
        "cat notes.md > look.html; rm look.html",
        "npm test\nrm look.html",
        "command rm notes.md; rm look.html",
        "rm look.html; rm -r src/*",
    ],
)
def test_any_other_delete_is_not_read(line):
    assert made_here.deleted(line, ".") == []


def test_a_star_at_a_names_end_is_read_as_what_it_fits(tmp_path):
    (tmp_path / "src").mkdir()
    for name in ("shop.db", "shop.db.trial", "Shop.db.trial-wal", "src/a.py"):
        (tmp_path / name).write_text("x")

    def names(line, cwd="."):
        return made_here.deleted(line, cwd, tmp_path)

    both = ["Shop.db.trial-wal", "shop.db.trial"]
    assert names("Remove-Item shop.db.trial*; git status") == both
    assert names("rm -f './shop.db.tr*'") == both
    assert names("rm shop.db*") == [both[0], "shop.db", both[1]]  # (the user's own among them)
    assert names("rm a*", "src") == ["src/a.py"]
    for line in ("rm *", "rm src/*", "rm *.trial", "rm shop*trial", "rm s*/a.py", "rm none*"):
        assert names(line) == [], line
    assert made_here.deleted("rm shop.db.trial*", ".") == []
    # (bash fits it to the first too: no fact, as its name is not a plain one)
    for name in ("gu\u0308ncel.db", "gu_x.db"):
        (tmp_path / name).write_text("x")
    assert names("rm gu*") == []
    assert names("rm gu_*") == ["gu_x.db"]


def test_a_long_line_that_fits_nothing_is_read_at_once():
    began = time.perf_counter()
    for word in ("-a ", "a ", "a, ", "'", " "):
        assert made_here.deleted(f"rm {word * 5000}!", ".") == []
    assert made_here.deleted("rm a;" + "\n" * 7800 + "rm " + "x " * 3900, ".") == []
    assert time.perf_counter() - began < 2  # (0.01 s; tried in every way, it does not end)


def test_a_file_stands_only_as_the_agent_left_it(tmp_path):
    made, file = {"look.html": sha256_text(PAGE)}, tmp_path / "look.html"
    assert not made_here.stand(tmp_path, made)
    file.write_bytes(PAGE.encode())
    assert made_here.stand(tmp_path, made)
    file.write_bytes(PAGE.replace("\n", "\r\n").encode())  # (as git may write it)
    assert made_here.stand(tmp_path, made)
    file.write_bytes(PAGE.encode() + b"my notes\n")
    assert not made_here.stand(tmp_path, made)
    file.unlink()
    file.mkdir()
    assert not made_here.stand(tmp_path, made)


def test_a_ring_of_links_is_no_file_of_the_agents(tmp_path, monkeypatch):
    def ring(_path, strict=False):
        raise RuntimeError("Symlink loop")  # (as Python 3.12 says it)

    monkeypatch.setattr(made_here.Path, "resolve", ring)
    assert not made_here.stand(tmp_path, {"look.html": sha256_text(PAGE)})


def asked_of(judging, wait_run, project_dir, script, *, more=None, answers=None):
    """The judge's last question, after the turn(s) of `script` in one chat; the chat, its client."""
    client, _lead, judge, _executor = judging(
        script, answers or [said("risky", "x")] * 4, [Script([]) for _ in range(4)]
    )
    _, cid, run_id = go(client, project_dir, "show the old price beside the new one")
    snap = wait_run(client, cid, run_id)
    if more:
        snap = wait_run(client, cid, sent(client, cid, more))
    return judge.calls[-1][0]["content"], snap, client


GONE = [cmd("rm look.html", id="k1"), text("done")]


def test_the_judge_is_told_of_the_page_an_agent_wrote_and_now_deletes(
    judging, wait_run, project_dir
):
    steps = [write("look.html", PAGE), edit("look.html", "a look", "another"), *GONE]
    prompt, *_ = asked_of(judging, wait_run, project_dir, steps)
    assert RECORD in prompt and '["look.html"]' in prompt
    assert risk_judge.GUIDANCE["made"] in prompt


def test_also_of_one_it_made_deleted_and_made_again(judging, wait_run, project_dir):
    async def again(_on_delta):
        (project_dir / "look.html").unlink()
        return write("look.html", PAGE.replace("a look", "another"), "w2")

    steps = [write("look.html", PAGE), again, *GONE]
    prompt, snap, _ = asked_of(judging, wait_run, project_dir, steps)
    assert [one["kind"] for one in snap["file_changes"]] == ["create"] * 2
    assert RECORD in prompt and (project_dir / "look.html").exists()


def test_not_where_the_user_wrote_into_it_before_the_agents_next_change(
    judging, wait_run, project_dir
):
    async def edited(_on_delta):
        with (project_dir / "look.html").open("a", encoding="utf-8") as file:
            file.write("my notes\n")
        return edit("look.html", "a look", "another")

    steps = [write("look.html", PAGE), edited, *GONE]
    prompt, snap, _ = asked_of(judging, wait_run, project_dir, steps)
    assert "my notes" in (project_dir / "look.html").read_text(encoding="utf-8")
    assert [one["status"] for one in snap["file_changes"]] == ["applied"] * 2
    assert RECORD not in prompt


def test_one_written_to_while_the_judge_looks_is_not_deleted(judging, wait_run, project_dir):
    async def meanwhile(_on_delta):
        (project_dir / "look.html").write_text("my own page\n", encoding="utf-8")
        return said("fine")

    steps = [write("look.html", PAGE), *GONE]
    prompt, snap, _ = asked_of(judging, wait_run, project_dir, steps, answers=[meanwhile])
    (row,) = snap["commands"]
    assert RECORD in prompt and (row["status"], row["judged"]["why"]) == ("refused", CHANGED)


def test_only_what_was_written_there_counts(judging, wait_run, project_dir):
    """A copy's file is none of the project's, nor one that was not written or was taken back; a
    file a command or a CLI's own tool made may hold what was the user's."""
    *_, snap, client = asked_of(judging, wait_run, project_dir, [write("look.html", PAGE), *GONE])
    (change,) = snap["file_changes"]
    ctx = SimpleNamespace(cid=snap["conversation"]["id"], agent_id=change["agent_id"])

    def known(in_copy=False, by=ctx, **now):
        with client.app.state.session_factory() as session:
            for key, value in now.items():
                setattr(session.get_one(FileChange, change["id"]), key, value)
            session.flush()
            return list(made_here.on_record(session, by, ["look.html"], in_copy))

    assert known() == known(status="merged") == ["look.html"]
    for status in (
        "in_copy",
        "proposed",
        "conflict",
        "failed",
        "rejected",
        "reverted",
        "discarded",
    ):
        assert known(status=status) == [], status
    assert known(status="in_copy", in_copy=True) == ["look.html"] and known(in_copy=True) == []
    other = SimpleNamespace(cid=ctx.cid, agent_id="another")
    assert known(status="in_copy", in_copy=True, by=other) == []
    # (come in with a branch; not by a Take in from a copy of files, that writes "before" anew)
    assert known(status="merged", by=other) == ["look.html"] and known(by=other) == []
    assert known(origin="cli") == known(tool_call_id=None) == known(kind="modify") == []


def test_not_of_a_file_that_was_there(judging, wait_run, project_dir):
    (project_dir / "look.html").write_text("the user's\n", encoding="utf-8")
    assert (
        RECORD not in asked_of(judging, wait_run, project_dir, [write("look.html", PAGE), *GONE])[0]
    )


def test_nor_of_one_an_earlier_message_asked_for(judging, wait_run, project_dir):
    steps = [write("look.html", PAGE), text("done"), *GONE]
    assert RECORD not in asked_of(judging, wait_run, project_dir, steps, more="tidy up")[0]


# (the shape of the live line, 30 Dec 2026)
GONE_THEN_KEPT = (
    "Remove-Item look.html; python -m unittest -q; "
    "if ($LASTEXITCODE -eq 0) { git add make.py; git commit -m 'x' }"
)
NEW = "no file of these names was in the project as this answer began to work"


class Later:
    """`as_one_ran` of files that came a minute after the last command."""

    def __init__(self, real):
        self.real, self.asked = real, []

    def __call__(self, session, cid, root, files):
        self.asked += files
        for row in session.query(ToolCall):
            row.started_at -= timedelta(minutes=1)
            row.ended_at = row.ended_at and row.ended_at - timedelta(minutes=1)
        session.flush()
        said = self.real(session, cid, root, files)
        session.rollback()
        return said


def ran_then_gone(judging, wait_run, project_dir, writes, line=GONE_THEN_KEPT):  # noqa: F811
    """The judge's question on `line`, after a command of the agent's that wrote `writes`."""
    client, _lead, judge, _executor = judging(
        [cmd("python make.py", id="m1"), cmd(line, id="k1"), text("done")],
        [said("fine", "x")] * 4,
        [Script([], writes=writes), Script([]), Script([])],
    )
    _, cid, run_id = go(client, project_dir, "make the page")
    wait_run(client, cid, run_id)
    return judge.calls[-1][0]["content"]


def test_a_file_that_came_since_the_answer_began_is_told_of(judging, wait_run, project_dir):  # noqa: F811
    asked = ran_then_gone(judging, wait_run, project_dir, {"look.html": PAGE})
    assert NEW in asked and "came to be there while a command of an agent" in asked


def test_also_by_a_name_with_a_star(judging, wait_run, project_dir):  # noqa: F811
    line = "Remove-Item look.h*; git status"
    asked = ran_then_gone(judging, wait_run, project_dir, {"look.html": PAGE}, line)
    assert NEW in asked and '["look.html"]' in asked


def test_not_where_the_star_fits_one_of_the_users(judging, wait_run, project_dir):  # noqa: F811
    (project_dir / "look.hbs").write_text("the user's\n", encoding="utf-8")
    line = "Remove-Item look.h*; git status"
    assert NEW not in ran_then_gone(judging, wait_run, project_dir, {"look.html": PAGE}, line)


IN_CODE = (
    '$code = @\'\nimport os, shutil, tempfile\nfor n in ("zz-look", "zz-old", "d.db"):\n'
    "    shutil.rmtree(os.path.join(tempfile.gettempdir(), n))\n'@\npython -X utf8 -c $code"
)
CLEARED = "foreach($n in 'zz-look','zz-old'){ Remove-Item -Recurse -Force \"$env:TEMP\\$n\" }"


@pytest.mark.parametrize(
    ("line", "told"),
    [
        (CLEARED, made_here.TEMP_RAN),
        (CLEARED.replace("$env:TEMP", "drafts"), ""),
        # (31 Dec 2026, live: a Tester was refused the server put there for it)
        ('python "$env:TEMP/zz-look/serve.py" 8881', made_here.TEMP_OURS),
        ('T="$TEMP/zz-look"; rm -rf "$T"', made_here.TEMP_RAN),
        ("$d = Join-Path $env:TEMP 'zz-look'; Remove-Item -Recurse $d", made_here.TEMP_RAN),
        (
            "foreach ($n in 'zz-look') { $p = Join-Path $env:TEMP $n; Remove-Item -Recurse $p }",
            made_here.TEMP_RAN,
        ),
        ("$n = 'zz-look'; Remove-Item -Recurse (Join-Path $env:TEMP $n)", ""),
        # (1 Jan 2027, live: refused as if it had been there before)
        (IN_CODE, made_here.TEMP_RAN),
        (IN_CODE.replace("tempfile.gettempdir()", "'drafts'"), ""),
        # (the project's own folder of that name, or another's: not that one)
        ("rm -rf zz-look tmp", ""),
        ("Remove-Item -Recurse C:/Users/u/Pictures/zz-look, ./tmp", ""),
        ("Remove-Item -Recurse $env:TEMP/zz-look/../../Documents", ""),
        ('$tmp = "C:/Users/u/Documents"; Remove-Item -Recurse "$tmp/zz-look"', ""),
        ("rm -rf $TEMP/zz-look*", ""),
    ],
)
def test_a_folder_a_command_made_in_the_temporary_one_is_told_of(
    judging,  # noqa: F811
    wait_run,
    project_dir,
    tmp_path,
    monkeypatch,
    line,
    told,
):
    """Not one that was there before: `zz-old`."""
    temp = tmp_path / "temp"
    (temp / "zz-old").mkdir(parents=True)
    monkeypatch.setattr(made_here.tempfile, "gettempdir", lambda: str(temp))
    time.sleep(0.1)
    new = {f"{temp}/zz-look/a.txt": "x"}
    asked = ran_then_gone(judging, wait_run, project_dir, new, line)
    names = json.dumps([str(temp / "zz-look")])
    for fact in (made_here.TEMP_RAN, made_here.TEMP_OURS):
        assert (fact.format(names=names) in asked) == (fact == told)


def test_what_a_folder_there_holds_counts_too(tmp_path):
    """An older thing in it, a link in it: it is not all of a command's making."""
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "new.txt").write_text("x")
    old = tmp_path / "old.txt"
    old.write_text("x")
    os.utime(old, (1, 1))
    assert made_here._first_made(tmp_path / "a") is not None
    assert made_here._first_made(tmp_path / "none") is None
    if not hasattr(old.stat(), "st_birthtime"):  # (Linux)
        assert made_here._first_made(tmp_path) == str(old)
    if sys.platform != "win32":  # (a link there needs a right)
        (tmp_path / "a" / "away").symlink_to(old)
        assert made_here._first_made(tmp_path / "a") is None


def test_nor_that_an_agent_made_one_that_came_between_its_commands(
    judging,  # noqa: F811
    wait_run,
    project_dir,
    monkeypatch,
):
    monkeypatch.setattr(made_here, "as_one_ran", later := Later(made_here.as_one_ran))
    asked = ran_then_gone(judging, wait_run, project_dir, {"look.html": PAGE})
    assert later.asked == ["look.html"]
    assert NEW in asked and "Who made them it did not see" in asked


def test_the_users_file_written_over_by_a_command_is_not(judging, wait_run, project_dir):  # noqa: F811
    (project_dir / "look.html").write_text("the user's\n", encoding="utf-8")
    assert NEW not in ran_then_gone(judging, wait_run, project_dir, {"look.html": PAGE})


def test_nor_a_folder_that_held_one_of_the_users(judging, wait_run, project_dir):  # noqa: F811
    (project_dir / "out").mkdir()
    (project_dir / "out" / "notes.md").write_text("the user's\n", encoding="utf-8")
    writes = {"out/look.html": PAGE}
    assert NEW not in ran_then_gone(judging, wait_run, project_dir, writes, "rm -r out")


@needs_git
def test_nor_one_a_stash_took_away_and_brought_back(judging, wait_run, repo):  # noqa: F811
    """The files are listed before the git tool sets the user's new ones aside."""
    (repo / "look.html").write_text("the user's\n", encoding="utf-8")
    save = call("git", {"action": "stash", "what": "save", "untracked": True}, "g1")
    client, _lead, judge, _executor = judging(
        [step(save), cmd("python back.py", id="m1"), cmd(GONE_THEN_KEPT, id="k1"), text("done")],
        [said("fine", "x")] * 4,
        [Script([], writes={"look.html": "the user's\n"}), Script([]), Script([])],
    )
    _, cid, run_id = go(client, repo, "make the page")
    calls = wait_run(client, cid, run_id)["tool_calls"]
    assert "Saved working directory" in calls[0]["result"], calls[0]
    asked = judge.calls[-1][0]["content"]
    assert "Remove-Item look.html" in asked and NEW not in asked


def test_what_a_project_held(tmp_path):
    for name in ("a.txt", "Out/b.txt", "node_modules/x/i.js", ".koloni/rules.md"):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text("x")
    had = made_here.there(tmp_path)
    assert had is not None
    (tmp_path / "new.txt").write_text("x")
    # (a folder not looked into holds what it holds: nothing in it is called new)
    (tmp_path / "node_modules/x/new.js").write_text("x")

    def new(*names):
        return made_here.since_began(had, tmp_path, list(names), list(names))

    assert new("new.txt")
    assert not new("new.txt", "a.txt")
    assert not new("node_modules/x/new.js")
    assert not new("out")  # (one name to Windows and macOS)
    assert not made_here.since_began(None, tmp_path, ["new.txt"], ["new.txt"])
    # An older file under a new name keeps its time.
    old = had.at - 60_000_000_000
    os.utime(tmp_path / "a.txt", ns=(old, old))
    (tmp_path / "a.txt").rename(tmp_path / "moved.txt")
    assert not new("moved.txt")
    # A copy keeps it too: told of while a file that was there holds the same.
    shutil.copy2(tmp_path / "Out/b.txt", tmp_path / "copy.txt")
    os.utime(tmp_path / "copy.txt", ns=(old, old))
    assert new("copy.txt")
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(made_here, "MOST_READ", 1)
        assert not new("copy.txt")
    (tmp_path / "Out/b.txt").write_text("y")
    (tmp_path / "moved.txt").write_text("z")
    os.utime(tmp_path / "moved.txt", ns=(old, old))
    assert not new("copy.txt")  # (`new.txt` holds the same, but was not there)
    # ...and its id on the disk, also once it was touched; a disk that gives none says nothing.
    os.utime(tmp_path / "moved.txt")
    assert not new("moved.txt")
    unknown = had._replace(ids=frozenset({(1, 0)}))
    assert not made_here.since_began(unknown, tmp_path, ["new.txt"], ["new.txt"])


def test_a_project_too_large_to_list_is_not_known(tmp_path, monkeypatch):
    (tmp_path / "a.txt").write_text("x")
    (tmp_path / "b.txt").write_text("x")
    monkeypatch.setattr(made_here, "MOST_WALKED", 1)
    assert made_here.there(tmp_path) is None
    assert made_here.there(tmp_path / "none") is None


def test_a_refusal_says_the_harmless_parts_can_run_on_their_own():
    assert "run the parts with none of these risks on their own" in risk_judge.REFUSED
    assert SAME_EFFECT in risk_judge.REFUSED  # (`refused_by_rule` puts others in its place)
