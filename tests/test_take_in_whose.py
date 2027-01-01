"""Whose an uncommitted change is, by KOLONİ's record of the chat Orchestrator's own writes
(`waiting.whose`): its own ("yours"), the user's alone ("theirs"), or both in one file ("mixed").
Real git in a temp repository; the writes as `FileChange` keeps them - digests of the bytes on disk.
(`core.autocrlf` is read on every platform: no skip.)"""

import hashlib
import time
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.agent import on_top, own_stage, waiting
from app.agent.take_in_texts import (
    BRANCH_OVER_USERS_LEAD,
    BRANCH_USERS_LEAD,
    BRANCH_YOURS_LEAD,
    COMMIT_BACK,
    COMMIT_NOT_YOURS,
    COMMIT_UNSEEN,
    COMMITTED_NOT_YOURS,
    COMMITTED_UNSEEN,
    MERGED_OVER,
    STAGED_NOT_YOURS,
    STAGED_OWN_FIRST,
    TAKE_BACK_FIRST,
)
from app.db.models import now
from tests.test_background_spawn import tool_result
from tests.test_chat_flow import text, until
from tests.test_claim_scenarios import ORIGIN
from tests.test_dal_takim import repo  # noqa: F401  (a fixture)
from tests.test_git_view import run
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import LINES as TEXT
from tests.test_take_in_scenarios import edit, lines, meanwhile, needs_git, start
from tests.test_take_in_tool import LONG, result_of
from tests.test_way_evidence import _this_python_first  # noqa: F401  (a fixture: autouse)

pytestmark = needs_git

LF = b"one\ntwo\nthree\n"
LINES = TEXT.encode()


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def committed(repo, data: bytes, autocrlf: str = "false"):
    run(repo, "config", "core.autocrlf", autocrlf)
    (repo / "notes.txt").write_bytes(data)
    run(repo, "add", "notes.txt")
    run(repo, "commit", "-qm", "notes")


def wrote(repo, before: bytes, after: bytes, name: str = "notes.txt"):
    """The Orchestrator's write as KOLONİ keeps it, done on disk."""
    (repo / name).write_bytes(after)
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


def chat(make_client, wait_run, repo, lead, said):
    """The Orchestrator's `lead` script in a chat of `repo` at Full auto, on the user's `said`,
    run to its end: the client, the model, the chat."""
    client, model = make_client({"Lead": lead})
    client.headers["Origin"] = ORIGIN
    pid = client.post("/api/projects", json={"root_path": str(repo)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    client.patch(f"/api/conversations/{cid}", json={"permission_mode": "full_auto"})
    sent = client.post(f"/api/conversations/{cid}/messages", json={"content": said})
    snap = wait_run(client, cid, sent.json()["run"]["id"])
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    return client, model, cid


def koloni(client, cid):
    """KOLONİ's own lines in the chat."""
    lines = client.get(f"/api/conversations/{cid}").json()["messages"]
    return [one["content"] for one in lines if one["role"] == "koloni"]


def before(*paths):
    """`waiting.Began`: someone else's changes were in `paths` as the answer began."""
    return now(), {waiting.path_key(path) for path in paths}


# --- G109: the git tool's stage and commit of what is not wholly its own, and KOLONİ's line ------


def test_its_stage_and_commit_of_others_changes_say_so_and_koloni_writes_it_down(
    make_client,
    wait_run,
    repo,  # noqa: F811
):
    # G109 (live, 3 of 3 with a cheap model): the user's unfinished block was in lib.txt, the
    # Orchestrator added its own function there, staged the whole file with the git tool and
    # committed - the user's block in it, no word in its answer. No refusal: the fact, said at the
    # stage and at the commit, and a line of KOLONİ's own under the answer. A file wholly its own
    # is told nothing; one staged in part by a command is said as that, where it holds more than its
    # own lines.
    for name in ("lib.txt", "part.txt"):
        (repo / name).write_bytes(LINES)
    (repo / "theirs.txt").write_bytes(b"x\n")
    run(repo, "add", "-A")
    run(repo, "commit", "-qm", "files")
    for name in ("lib.txt", "part.txt"):  # (the user's own unfinished hunk, not committed)
        (repo / name).write_bytes(LINES.replace(b"seven", b"SEVEN-user"))
    (repo / "theirs.txt").write_bytes(b"y\n")

    async def a_part(_on_delta):  # (as a `git apply --cached` of its hunk and half of theirs would)
        held = (repo / "part.txt").read_bytes()
        (repo / "part.txt").write_bytes(held.replace(b"SEVEN-user", b"SEVEN"))
        run(repo, "add", "part.txt")
        (repo / "part.txt").write_bytes(held)
        return step(call("git", {"action": "commit", "message": "Part"}, "g5"))

    def git_call(id, **args):
        return step(call("git", args, id))

    lead = [
        step(
            call("write_file", {"path": "own.txt", "content": "mine\n"}, "w1"),
            edit("two", "TWO-lead", "e1", path="lib.txt"),
            edit("two", "TWO-lead", "e2", path="part.txt"),
        ),
        git_call("g1", action="stage", paths=["own.txt"]),
        git_call("g2", action="commit", message="Add own"),
        git_call("g3", action="stage", paths=["lib.txt", "theirs.txt"]),
        git_call("g4", action="commit", message="Add lib"),
        step(edit("three", "THREE-lead", "e3", path="lib.txt")),  # (after it: still written down)
        a_part,
        text("done"),
    ]
    # (the user asked to commit everything: the fact is said all the same - a record, no verdict)
    said = "Commit everything, my own edits too."
    client, model, cid = chat(make_client, wait_run, repo, lead, said)
    told = {one: tool_result(model.calls_of["Lead"][-1], one) for one in ("g1", "g2", "g4", "g5")}
    others = waiting.paths_said(["lib.txt", "theirs.txt"])
    shas = run(repo, "log", "--format=%H", "-3").split()  # (Part, Add lib, Add own)
    assert told["g1"] == "Staged 1: own.txt", told
    assert told["g2"].startswith("Committed ") and "\n" not in told["g2"], told
    staged = tool_result(model.calls_of["Lead"][-1], "g3")
    own_first = STAGED_OWN_FIRST.format(files="lib.txt")  # (theirs.txt holds no line of its own)
    assert (
        staged
        == "Staged 2: lib.txt, theirs.txt" + STAGED_NOT_YOURS.format(files=others) + own_first
    )
    back = COMMIT_BACK.format(sha=shas[1][:12])
    assert told["g4"].endswith(COMMITTED_NOT_YOURS.format(files=others) + back), told["g4"]
    # (staged by a command - not by the tool, nor as the tool would: whose lines, it cannot tell)
    unseen = COMMITTED_UNSEEN.format(files="part.txt") + COMMIT_BACK.format(sha=shas[0][:12])
    assert told["g5"] == f"Committed {shas[0][:12]}: Part" + unseen, told["g5"]
    assert run(repo, "show", "HEAD:part.txt").count("SEVEN-user") == 0

    # (the user's line: lib.txt, which holds its lines and theirs, and theirs.txt, which the chat
    # never wrote, committed beside it)
    line = COMMIT_NOT_YOURS.format(sha=shas[1][:12], subject="Add lib", files=others)
    part = COMMIT_UNSEEN.format(sha=shas[0][:12], subject="Part", files="part.txt")
    assert until(lambda: koloni(client, cid)), koloni(client, cid)
    assert koloni(client, cid) == [f"{line}\n{part}"]  # (not its own commit)


def test_a_commit_made_by_a_command_is_written_down_too(make_client, wait_run, repo):  # noqa: F811
    # (not the git tool's: KOLONİ reads HEAD's reflog at the answer's end - here the test's own git
    # stands for the Orchestrator's `git commit` command)
    (repo / "lib.txt").write_bytes(LINES)
    run(repo, "add", "lib.txt")
    run(repo, "commit", "-qm", "lib")
    (repo / "lib.txt").write_bytes(LINES.replace(b"seven", b"SEVEN-user"))

    async def its_command(_on_delta):
        run(repo, "commit", "-qam", "By hand")
        return text("done")

    lead = [step(edit("two", "TWO-lead", "e1", path="lib.txt")), its_command]
    client, _model, cid = chat(make_client, wait_run, repo, lead, "go")
    sha = run(repo, "rev-parse", "HEAD")
    line = COMMIT_NOT_YOURS.format(sha=sha[:12], subject="By hand", files="lib.txt")

    assert until(lambda: line in koloni(client, cid)), koloni(client, cid)


# --- G108: a branch begun from the folder with uncommitted edits in the file its agent changed ---


@pytest.mark.parametrize("shape", ["own", "users", "both"])
def test_a_branch_over_uncommitted_edits_is_told_to_take_in_in_its_own_terms(
    make_client, wait_run, project_dir, shape
):
    # G108 (live): the Orchestrator edited lines.txt, then opened a Coder on a branch, which began
    # from the folder with that edit in it and changed the same line; take_in was told the card's
    # words - "where you had changes not committed when it began: commit yours, then Merge", then
    # after its commit "look at what Merge brings into them before you merge" - and the model
    # rewrote the Coder's work by hand. Its own edits: it commits them and the work goes in as any
    # other. The user's (or both): it waits for the user's Merge, said in the Orchestrator's terms.
    async def first(_on_delta):
        if shape == "users":  # (the user's change alone under the branch, none of the lead's)
            meanwhile(project_dir, "five", "FIVE-user")
            return step(call("git", {"action": "status"}, "g0"))
        if shape == "both":  # (the user's own unfinished hunk, before the Orchestrator's edit)
            meanwhile(project_dir, "seven", "SEVEN-user")
        return step(edit("five", "FIVE-lead", "e5"))

    spawn = {"role": "Coder", "task": "five", "on_branch": "five", "background": False}
    lead = [
        first,
        step(call("spawn_agent", spawn, "s")),
        step(call("take_in", {"agent": "Coder"}, "t1")),
        step(call("git", {"action": "stage", "paths": ["lines.txt"]}, "g1")),
        step(call("git", {"action": "commit", "message": "Five"}, "g2")),
        step(call("take_in", {"agent": "Coder"}, "t2")),
        text("done"),
    ]
    coder = [step(edit("FIVE-lead" if shape != "users" else "FIVE-user", "FIVE-agent")), text("ok")]
    client, _pid, cid, run_id = start(make_client, project_dir, coder, lead=lead, repo=True)
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    model = client.app.state.runner.providers.override
    first_take, second_take = (result_of(model, one) for one in ("t1", "t2"))
    if shape == "own":
        assert BRANCH_YOURS_LEAD.format(files="lines.txt") in first_take, first_take
        assert second_take.startswith("MERGED "), second_take
        assert lines(project_dir)[4] == "FIVE-agent"
        # (applied: the card keeps no note of a hold that was let go - the API serves none)
        (merge,) = client.get(f"/api/conversations/{cid}").json()["merges"]
        assert merge["status"] == "applied" and merge["branch"]["note"] is None, merge
        return
    # (K48: every file is still as the Coder began from - the work could go in beside them as is)
    said = on_top.told(BRANCH_USERS_LEAD.format(files="lines.txt"), "")
    assert first_take.startswith("WAITS: ") and said in first_take, first_take
    assert "way uncommitted" in said and "waits for the user" not in said
    # (committed since: still the user's Merge, never merged unasked)
    over = BRANCH_OVER_USERS_LEAD.format(files="lines.txt")
    assert second_take.startswith("WAITS: ") and over in second_take, second_take
    (merge,) = snap["merges"]  # (the card keeps its own words)
    assert merge["status"] == "kept" and "put it in" in (merge["branch"]["note"] or ""), merge


def test_a_users_save_the_watcher_took_for_a_cli_s_write_is_merged_over_not_silently(
    make_client, wait_run, project_dir
):
    # (review of G108: a CLI Orchestrator's writes are what the watcher saw change while it worked
    # - `observe_mixin._record_found` - so the user's own save in that time is on record as its:
    # the hold over it is let go. Not refused - said: the first take_in tells it to look at the diff
    # and leave what is not its, and KOLONİ's line under the answer names what was merged over)
    from sqlalchemy import select

    from app.db.models import Agent, FileChange, now
    from app.workspace import sha256_text
    from tests.test_take_in_scenarios import LINES as PLAIN

    held = {}

    async def first(_on_delta):
        meanwhile(project_dir, "five", "FIVE-user")  # (the user's save, mid-answer)
        after = PLAIN.replace("five", "FIVE-user")
        with held["client"].app.state.runner._factory() as session:
            lead = session.scalars(select(Agent).where(Agent.depth == 0)).all()[-1]
            session.add(
                FileChange(  # (as `_record_found` writes it for a CLI in the project)
                    run_id=lead.run_id,
                    agent_id=lead.id,
                    tool_call_id=None,
                    path="lines.txt",
                    kind="modify",
                    before_content=PLAIN,
                    after_content=after,
                    before_sha=sha256_text(PLAIN),
                    after_sha=sha256_text(after),
                    status="applied",
                    decided_at=now(),
                    origin="cli",
                )
            )
            session.commit()
        return step(call("git", {"action": "status"}, "g0"))

    spawn = {"role": "Coder", "task": "five", "on_branch": "five", "background": False}
    lead = [
        first,
        step(call("spawn_agent", spawn, "s")),
        step(call("take_in", {"agent": "Coder"}, "t1")),
        step(call("git", {"action": "stage", "paths": ["lines.txt"]}, "g1")),
        step(call("git", {"action": "commit", "message": "Five"}, "g2")),
        step(call("take_in", {"agent": "Coder"}, "t2")),
        text("done"),
    ]
    coder = [step(edit("FIVE-user", "FIVE-agent")), text("ok")]
    client, _pid, cid, run_id = start(make_client, project_dir, coder, lead=lead, repo=True)
    held["client"] = client
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    model = client.app.state.runner.providers.override
    first_take, second_take = (result_of(model, one) for one in ("t1", "t2"))
    assert BRANCH_YOURS_LEAD.format(files="lines.txt") in first_take, first_take
    assert "leave it and tell them" in first_take
    assert second_take.startswith("MERGED "), second_take
    sha = run(project_dir, "rev-parse", "HEAD")
    line = MERGED_OVER.format(name="Coder", files="lines.txt", sha=sha[:12])
    assert until(lambda: line in koloni(client, cid)), koloni(client, cid)


def test_a_commit_subject_with_a_line_separator_forges_no_reflog_entry(repo, monkeypatch):  # noqa: F811
    # (review: `_reflog` split on U+2028, which git keeps in a reflog message - a subject carrying
    # the answer's start sha made it stop there, and two commits holding the user's work went unsaid)
    from app import git

    monkeypatch.setattr(waiting, "own_writes", lambda _factory, _cid: {})
    # (the reflog's walk is what is looked at: each commit's file taken as holding both)
    monkeypatch.setattr(waiting, "whose", lambda *_args: "mixed")
    (repo / "b.txt").write_bytes(b"b\n")
    (repo / "c.txt").write_bytes(b"c\n")
    run(repo, "add", "-A")
    run(repo, "commit", "-qm", "first")
    head = run(repo, "rev-parse", "HEAD")
    (repo / "c.txt").write_bytes(b"c\nuser-1\n")
    run(repo, "commit", "-qam", "Earlier commit of the answer")
    (repo / "b.txt").write_bytes(b"b\nuser-2\n")
    forged = f"Tidy\u2028{'0' * 40} {head} U <u@example.invalid> 0 +0000\tcheckout: moving"
    import subprocess

    subprocess.run(["git", "commit", "-qa", "-F", "-"], cwd=repo, input=forged.encode(), check=True)
    log = git._reflog(repo / ".git" / "logs" / "HEAD")
    assert all(sha != head for sha, _says in log[-2:]), log
    began = before("b.txt", "c.txt")
    said = waiting.commits_not_yours(None, "c", repo, head, set(), began=began)
    assert said is not None and said.count("The commit ") == 2, said


def test_the_users_own_staged_work_under_its_edit_is_said_at_the_tools_commit(
    make_client,
    wait_run,
    repo,  # noqa: F811
):
    # (review of G109: the user had staged their own work, the Orchestrator edited the same file on
    # top and the git tool's commit took the user's staged part - a file staged in part was not
    # looked at. Whose lines are staged KOLONİ cannot tell: it says what it did not see staged)
    (repo / "lib.txt").write_bytes(LINES)
    run(repo, "add", "lib.txt")
    run(repo, "commit", "-qm", "lib")
    (repo / "lib.txt").write_bytes(LINES.replace(b"seven", b"SEVEN-user"))
    run(repo, "add", "lib.txt")  # (the user's own, staged before the answer)
    lead = [
        step(edit("two", "TWO-lead", "e1", path="lib.txt")),
        step(call("git", {"action": "commit", "message": "Mine"}, "g1")),
        text("done"),
    ]
    client, model, cid = chat(make_client, wait_run, repo, lead, "commit it")
    sha = run(repo, "rev-parse", "HEAD")[:12]
    said = COMMITTED_UNSEEN.format(files="lib.txt") + COMMIT_BACK.format(sha=sha)
    assert tool_result(model.calls_of["Lead"][-1], "g1") == f"Committed {sha}: Mine" + said
    line = COMMIT_UNSEEN.format(sha=sha, subject="Mine", files="lib.txt")
    assert until(lambda: line in koloni(client, cid)), koloni(client, cid)


def test_in_the_way_says_its_own_both_and_the_users_files_each_once(repo, monkeypatch):  # noqa: F811
    from app.agent.take_in_texts import IN_THE_WAY_BOTH, IN_THE_WAY_MIXED

    for name in ("y.txt", "m.txt", "m2.txt", "t.txt"):
        (repo / name).write_bytes(LF)
    run(repo, "add", "-A")
    run(repo, "commit", "-qm", "four")
    writes = {"y.txt": [wrote(repo, LF, LF + b"lead\n", "y.txt")]}
    for name in ("m.txt", "m2.txt"):  # (its own line, then the user's on top)
        writes[name] = [wrote(repo, LF, LF + b"lead\n", name)]
        (repo / name).write_bytes(LF + b"lead\nuser\n")
    (repo / "t.txt").write_bytes(LF + b"user\n")
    monkeypatch.setattr(waiting, "own_writes", lambda _factory, _cid: writes)
    texts = ("one\ntwo\nthree\n", "one\ntwo\nthree\nlead\n", "koloni", datetime.now(UTC))
    monkeypatch.setattr(
        waiting, "own_texts", lambda _factory, _cid, path: [(*writes[path][0], *texts)]
    )
    said = waiting.in_the_way(None, "c", ["y.txt", "m.txt", "m2.txt", "t.txt"], repo)
    mixed = IN_THE_WAY_MIXED.format(files="m.txt, m2.txt", holds="hold")
    assert said == IN_THE_WAY_BOTH.format(yours="y.txt", theirs="t.txt") + "; " + mixed, said
    alone = waiting.in_the_way(None, "c", ["m.txt"], repo)
    assert alone == IN_THE_WAY_MIXED.format(files="m.txt", holds="holds"), alone


def test_a_change_only_seen_while_its_cli_worked_is_never_said_to_be_its_own_to_commit(
    repo,  # noqa: F811
    monkeypatch,
):
    # (G158, live: the user's save while the Orchestrator's CLI worked: "commit what you changed")
    from app.agent.take_in_texts import IN_THE_WAY_UNSURE, IN_THE_WAY_YOURS

    (repo / "n.txt").write_bytes(LF)
    run(repo, "add", "-A")
    run(repo, "commit", "-qm", "n")
    row = wrote(repo, LF, LF + b"more\n", "n.txt")
    monkeypatch.setattr(waiting, "own_writes", lambda _factory, _cid: {"n.txt": [row]})
    said = {}
    for origin in ("cli", "cli_told", "koloni"):
        rows = [(*row, LF.decode(), LF.decode() + "more\n", origin, datetime.now(UTC))]
        monkeypatch.setattr(waiting, "own_texts", lambda _factory, _cid, _path, rows=rows: rows)
        said[origin] = waiting.in_the_way(None, "c", ["n.txt"], repo)
    yours = IN_THE_WAY_YOURS.format(files="n.txt")
    unsure = IN_THE_WAY_UNSURE.format(files="n.txt")
    assert said == {"cli": unsure, "cli_told": yours, "koloni": yours}


def test_the_same_change_seen_by_two_clis_is_not_known_whose_on_either():
    from app.db.models import FileChange
    from app.llm.told_changes import BESIDE, apart

    def seen(path, origin, status="applied", sha="s"):
        return FileChange(path=path, origin=origin, status=status, after_sha=sha)

    beside, by_lead = seen("n.md", BESIDE), seen("n.md", "cli")
    own = [
        seen("n.md", "cli", sha="other"),
        seen("n.md", "cli_told"),
        seen("n.md", "cli", "in_copy"),
        seen("a.py", "koloni"),
    ]
    assert apart([by_lead, *own, beside]) == (own, [by_lead, beside])


def test_a_file_on_record_as_its_own_is_said_once_where_its_work_is(monkeypatch):
    # (review: "In the project: a.py …" and "by whom is not known: a.py" in one line)
    from types import SimpleNamespace

    from app.agent import merge
    from app.llm.told_changes import BESIDE

    def row(path, origin, sha):
        return SimpleNamespace(
            path=path,
            origin=origin,
            status="applied",
            after_sha=sha,
            after_from=None,
            kind="create",
            before_content=None,
            after_content="x\n",
        )

    class Session:
        def scalars(self, asked):
            rows = [row("a.py", "koloni", "1"), row("a.py", BESIDE, "2"), row("b.py", BESIDE, "3")]
            files = asked.column_descriptions[0]["entity"].__tablename__ == "file_changes"
            return SimpleNamespace(all=lambda: []) if not files else iter(rows)

    monkeypatch.setattr(merge, "_drawn_in_project", lambda *_: [])
    monkeypatch.setattr(merge.request_kept, "as_on_disk", lambda _session, _run, went: went)
    monkeypatch.setattr(merge.request_kept, "made_on_disk", lambda *_: [])
    assert merge.landed(Session(), "r") == (
        f"In the project: a.py (+1 −0). {merge.BESIDE_LANDED}: b.py (+1 −0)."
    )


def test_a_file_too_big_to_read_at_the_commit_is_never_its_own(repo):  # noqa: F811
    # (review: over 2 MiB at HEAD read as "not there", so a "create" row of a smaller file in its
    # place came out "yours")
    (repo / "big.txt").write_bytes(b"x" * (2**21 + 10))
    run(repo, "add", "-A")
    run(repo, "commit", "-qm", "big")
    assert waiting.held_as(repo, "HEAD", "big.txt") is None
    assert waiting.held_as(repo, "HEAD", "nope.txt") == {None}
    (repo / "big.txt").write_bytes(b"small now\n")
    assert waiting.whose(repo, "big.txt", [("create", None, sha(b"small now\n"))]) == "theirs"


def test_anyones_words_in_kolonis_sentence_lose_what_does_not_print():
    assert waiting.cleaned("Add\u202e evil\u200b\nline", 72) == "Add evil line"


def test_its_own_file_staged_outside_the_tool_gets_no_fact_and_a_commands_quote_breaks_nothing(
    make_client,
    wait_run,
    repo,  # noqa: F811
):
    # (re-check of the review: the tool's commit read every done `git add -- ...` row of the answer
    # with shlex - a run_command row "git add -- own.txt  # don't forget" made every later commit
    # fail - and warned of a file wholly its own that it staged some other way. Only a file staged
    # in part is said now)
    from sqlalchemy import select

    from app.db.models import Agent, Command, now

    (repo / "lib.txt").write_bytes(LINES)
    run(repo, "add", "lib.txt")
    run(repo, "commit", "-qm", "lib")
    (repo / "lib.txt").write_bytes(LINES.replace(b"seven", b"SEVEN-user"))
    held = {}

    async def its_command(_on_delta):  # (its own `git add` by a command, its row as one is kept)
        with held["client"].app.state.runner._factory() as session:
            lead = session.scalars(select(Agent).where(Agent.depth == 0)).all()[-1]
            session.add(
                Command(
                    run_id=lead.run_id,
                    agent_id=lead.id,
                    tool_call_id=None,
                    command="git add -- own.txt  # don't forget",
                    cwd=".",
                    location="host",
                    timeout_seconds=0,
                    status="exited",
                    exit_code=0,
                    ended_at=now(),
                )
            )
            session.commit()
        run(repo, "add", "--", "own.txt")
        return step(call("git", {"action": "commit", "message": "Add own"}, "g1"))

    lead = [
        step(call("write_file", {"path": "own.txt", "content": "mine\n"}, "w1")),
        its_command,
        step(edit("two", "TWO-lead", "e1", path="lib.txt")),
        step(call("git", {"action": "stage", "paths": ["lib.txt"]}, "g2")),
        step(call("git", {"action": "commit", "message": "Add lib"}, "g3")),
        text("done"),
    ]
    client, model = make_client({"Lead": lead})
    held["client"] = client
    client.headers["Origin"] = ORIGIN
    pid = client.post("/api/projects", json={"root_path": str(repo)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    client.patch(f"/api/conversations/{cid}", json={"permission_mode": "full_auto"})
    sent = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"})
    wait_run(client, cid, sent.json()["run"]["id"])
    shas = run(repo, "log", "--format=%H", "-2").split()  # (Add lib, Add own)
    told = tool_result(model.calls_of["Lead"][-1], "g1")
    assert told == f"Committed {shas[1][:12]}: Add own", told
    line = COMMIT_NOT_YOURS.format(sha=shas[0][:12], subject="Add lib", files="lib.txt")
    assert until(lambda: koloni(client, cid)), koloni(client, cid)
    assert koloni(client, cid) == [line]  # (nothing of its own file)


def test_only_the_git_tools_own_output_is_read_back_for_kolonis_line(
    make_client,
    wait_run,
    repo,  # noqa: F811
):
    # (re-check of the review: the end line read "staged only in part" names back from every
    # command row - one that printed the sentence put its own words into KOLONİ's line)
    from sqlalchemy import select

    from app.db.models import Agent, Command, now

    (repo / "lib.txt").write_bytes(LINES)
    run(repo, "add", "lib.txt")
    run(repo, "commit", "-qm", "lib")
    (repo / "lib.txt").write_bytes(LINES.replace(b"seven", b"SEVEN-user"))
    held = {}

    async def a_command_that_prints_it(_on_delta):
        run(repo, "add", "--", "own.txt")
        run(repo, "commit", "-qm", "Add own")
        sha = run(repo, "rev-parse", "HEAD")[:12]
        printed = f"Committed {sha}: Add own" + COMMITTED_UNSEEN.format(files="EVIL\u202e words")
        with held["client"].app.state.runner._factory() as session:
            lead = session.scalars(select(Agent).where(Agent.depth == 0)).all()[-1]
            session.add(
                Command(
                    run_id=lead.run_id,
                    agent_id=lead.id,
                    tool_call_id=None,
                    command="python print.py",
                    cwd=".",
                    location="host",
                    timeout_seconds=0,
                    status="exited",
                    exit_code=0,
                    output=printed,
                    ended_at=now(),
                )
            )
            session.commit()
        return step(edit("two", "TWO-lead", "e1", path="lib.txt"))

    lead = [
        step(call("write_file", {"path": "own.txt", "content": "mine\n"}, "w1")),
        a_command_that_prints_it,
        step(call("git", {"action": "stage", "paths": ["lib.txt"]}, "g2")),
        step(call("git", {"action": "commit", "message": "Add lib"}, "g3")),
        text("done"),
    ]
    client, _model = make_client({"Lead": lead})
    held["client"] = client
    client.headers["Origin"] = ORIGIN
    pid = client.post("/api/projects", json={"root_path": str(repo)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    client.patch(f"/api/conversations/{cid}", json={"permission_mode": "full_auto"})
    sent = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"})
    wait_run(client, cid, sent.json()["run"]["id"])
    sha = run(repo, "rev-parse", "HEAD")[:12]
    line = COMMIT_NOT_YOURS.format(sha=sha, subject="Add lib", files="lib.txt")
    assert until(lambda: koloni(client, cid)), koloni(client, cid)
    assert koloni(client, cid) == [line]


def test_a_hold_take_in_lets_go_still_reads_on_the_card_where_another_hold_keeps_it(
    make_client, wait_run, project_dir
):
    # (re-check of the review: take_in's look without the hold it let go also wrote the card's
    # note - refused for another reason, the card no longer said "look at what Merge brings")
    from app.agent import BRANCH_OVER_YOURS

    async def users_staged_file_then_take(_on_delta):
        (project_dir / "notes.txt").write_text("mine\n")
        run(project_dir, "add", "notes.txt")  # (the user's staged file: git merges nothing over it)
        return step(call("take_in", {"agent": "Coder"}, "t2"))

    spawn = {"role": "Coder", "task": "five", "on_branch": "five", "background": False}
    lead = [
        step(edit("five", "FIVE-lead", "e5")),
        step(call("spawn_agent", spawn, "s")),
        step(call("git", {"action": "stage", "paths": ["lines.txt"]}, "g1")),
        step(call("git", {"action": "commit", "message": "Five"}, "g2")),
        users_staged_file_then_take,
        text("done"),
    ]
    coder = [step(edit("FIVE-lead", "FIVE-agent")), text("ok")]
    client, _pid, cid, run_id = start(make_client, project_dir, coder, lead=lead, repo=True)
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    told = result_of(client.app.state.runner.providers.override, "t2")
    card_words = BRANCH_OVER_YOURS.format(files="lines.txt")
    assert told.startswith("WAITS: ") and "notes.txt" in told and card_words not in told, told
    (merge,) = snap["merges"]
    assert card_words in (merge["branch"]["note"] or ""), merge["branch"]


@pytest.mark.parametrize("way", ["commit", "amend"])
def test_a_repositorys_first_commit_is_taken_back_the_way_that_exists(tmp_path, monkeypatch, way):
    # (`git reset --soft <sha>~1` has no `~1` to go to for the first commit - nor for a first one
    # amended, which the reflog says as "commit (amend)")
    folder = tmp_path / "first"
    folder.mkdir()
    for args in (
        ("init", "-q", "-b", "main"),
        ("config", "user.email", "u@example.invalid"),
        ("config", "user.name", "U"),
        ("config", "commit.gpgsign", "false"),
    ):
        run(folder, *args)
    (folder / "a.txt").write_bytes(b"a\n")
    run(folder, "add", "-A")
    run(folder, "commit", "-qm", "First")
    if way == "amend":
        run(folder, "commit", "-q", "--amend", "-m", "First again")
    monkeypatch.setattr(waiting, "own_writes", lambda _factory, _cid: {})
    monkeypatch.setattr(waiting, "whose", lambda *_args: "mixed")
    said = waiting.commits_not_yours(None, "c", folder, None, set(), began=before("a.txt"))
    assert said is not None and said.endswith(TAKE_BACK_FIRST), said
    assert "~1" not in said


def test_on_a_detached_head_a_first_commit_is_offered_no_way_back(tmp_path, monkeypatch):
    # (re-check of the review: `git update-ref -d HEAD` on a detached HEAD deletes HEAD itself -
    # git then sees no repository there)
    folder = tmp_path / "detached"
    folder.mkdir()
    for args in (
        ("init", "-q", "-b", "main"),
        ("config", "user.email", "u@example.invalid"),
        ("config", "user.name", "U"),
        ("config", "commit.gpgsign", "false"),
    ):
        run(folder, *args)
    (folder / "a.txt").write_bytes(b"a\n")
    run(folder, "add", "-A")
    run(folder, "commit", "-qm", "First")
    run(folder, "checkout", "-q", "--detach")
    sha = run(folder, "rev-parse", "HEAD")
    monkeypatch.setattr(waiting, "own_writes", lambda _factory, _cid: {})
    monkeypatch.setattr(waiting, "whose", lambda *_args: "mixed")
    said = waiting.commits_not_yours(None, "c", folder, None, set(), began=before("a.txt"))
    words = COMMIT_NOT_YOURS.format(sha=sha[:12], subject="First", files="a.txt")
    assert said == words.split(" If they were yours")[0], said
    unseen = COMMIT_UNSEEN.format(sha=sha[:12], subject="First", files="a.txt")
    alone = waiting.taken_back(unseen, sha, True, detached=True)
    assert alone == unseen.split(" If they were yours")[0], alone
    assert waiting.taken_back(COMMIT_BACK.format(sha=sha[:12]), sha, True, detached=True) == ""


def swept(repo):
    """A commit of the folder (own.txt, users.txt), then the user's unfinished line in users.txt -
    not committed: where the answer begins."""
    (repo / "own.txt").write_bytes(b"one\n")
    (repo / "users.txt").write_bytes(b"u\n")
    run(repo, "add", "-A")
    run(repo, "commit", "-qm", "both")
    head = run(repo, "rev-parse", "HEAD")
    (repo / "users.txt").write_bytes(b"u\nTODO(me): not finished - do not ship yet\n")
    return head


@pytest.mark.parametrize("by", ["command", "tool"])
def test_the_users_file_swept_into_a_commit_beside_its_own_is_said(repo, monkeypatch, by):  # noqa: F811
    # (re-check of the review: `git commit -am` beside its own edit swept the user's unfinished
    # users.txt in - a command's commit gets no word at the action, and the line said nothing)
    head = swept(repo)
    writes = {"own.txt": [wrote(repo, b"one\n", b"one\nlead\n", "own.txt")]}
    monkeypatch.setattr(waiting, "own_writes", lambda _factory, _cid: writes)
    run(repo, "commit", "-qam", "Add lead line")
    sha = run(repo, "rev-parse", "HEAD")
    told = {sha[:12]} if by == "tool" else set()
    began = before("users.txt")
    said = waiting.commits_not_yours(None, "c", repo, head, set(), told, began=began)
    assert said == COMMIT_NOT_YOURS.format(sha=sha[:12], subject="Add lead line", files="users.txt")


@pytest.mark.parametrize("by", ["command", "tool"])
def test_a_commit_of_files_the_chat_never_wrote_alone_is_said_nothing(repo, monkeypatch, by):  # noqa: F811
    # (a plain "commit my changes": the user's own files alone, on their word)
    head = swept(repo)
    monkeypatch.setattr(waiting, "own_writes", lambda _factory, _cid: {})
    run(repo, "commit", "-qam", "Commit my changes")
    told = {run(repo, "rev-parse", "HEAD")[:12]} if by == "tool" else set()
    began = before("users.txt")
    assert waiting.commits_not_yours(None, "c", repo, head, set(), told, began=began) is None


def test_a_branch_with_a_secret_named_file_over_its_own_edits_names_both_then_goes(
    make_client, wait_run, project_dir
):
    # (the joined release: take_in names files named like secrets once (`NAMED_TOLD`, k-push-2),
    # and says a branch over its own uncommitted edits in its own terms (`BRANCH_YOURS_LEAD`, G108):
    # both on its first call, so its next call after it committed its edits goes in - the names
    # not said again. Before, the names came first and its edits on a second call: three calls)
    from app.agent.take_in_texts import NAMED_TOLD
    from tests.test_claim_scenarios import write

    spawn = {"role": "Coder", "task": "five", "on_branch": "five", "background": False}
    lead = [
        step(edit("five", "FIVE-lead", "e5")),
        step(call("spawn_agent", spawn, "s")),
        step(call("take_in", {"agent": "Coder"}, "t1")),
        step(call("git", {"action": "stage", "paths": ["lines.txt"]}, "g1")),
        step(call("git", {"action": "commit", "message": "Five"}, "g2")),
        step(call("take_in", {"agent": "Coder"}, "t2")),
        text("done"),
    ]
    coder = [
        step(edit("FIVE-lead", "FIVE-agent"), write("id_rsa", "-----BEGIN KEY-----\n", "w")),
        text("ok"),
    ]
    client, _pid, cid, run_id = start(make_client, project_dir, coder, lead=lead, repo=True)
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    model = client.app.state.runner.providers.override
    first, second = (result_of(model, one) for one in ("t1", "t2"))
    yours = BRANCH_YOURS_LEAD.format(files="lines.txt")
    named = NAMED_TOLD.format(files="id_rsa")
    assert first.startswith("WAITS: ") and f"{named}; and {yours}" in first, first
    assert second.startswith("MERGED "), second
    assert lines(project_dir)[4] == "FIVE-agent" and (project_dir / "id_rsa").exists()


def test_names_beside_a_wait_for_the_users_merge_tell_no_next_call_of_take_in():
    # (review: joined with a lead that waits for the user's Merge, the names' "call take_in again to
    # take it in as it is" stood beside "this waits for the user on its card")
    from app.agent import waiting
    from app.agent.take_in_texts import BRANCH_USERS_LEAD, BRANCH_YOURS_LEAD, NAMED_TOLD

    named = NAMED_TOLD.format(files="id_rsa")
    joined = waiting.and_lead(named, BRANCH_USERS_LEAD.format(files="a.txt"))
    assert joined == (
        "this work holds files named like secrets: id_rsa - decide before it goes in: where such a "
        "file should not be in the project's history or leave the machine, have it left out (tell "
        "the agent, or have it added to .gitignore and taken out of the commits); take it in as it "
        "is only where it is meant to be there (an example file, a test fixture); and the agent "
        "changed a.txt where there were changes not committed when the agent began that KOLONİ has "
        "no record of you making - the user's, or a command's of yours: this waits for the user on "
        "its card (Put it in) - say so in your answer"
    ), joined
    yours = waiting.and_lead(named, BRANCH_YOURS_LEAD.format(files="a.txt"))
    assert "call take_in again to take it in as it is" in yours  # (its own: its next call goes in)


# --- K365: what a command of the chat's built is the chat's ---------------------------------------

BUILD = """\
import os, pathlib, sys
at = pathlib.Path("dist/assets")
(at / "index-old.js").unlink(missing_ok=True)
(at / f"index-{sys.argv[1]}.js").write_text("new\\n")
pathlib.Path("dist/index.html").write_text(sys.argv[1] + "\\n")
pathlib.Path("report.txt").write_text("sizes\\n")
"""


def built_project(repo):  # noqa: F811
    """A project that keeps its build output in git, as this one's page once did: committed."""
    (repo / "dist" / "assets").mkdir(parents=True)
    (repo / "dist" / "assets" / "index-old.js").write_bytes(b"old\n")
    for name in ("dist/index.html", "dist/mine.css", "dist/early.css", "notes.txt", "app.js"):
        (repo / name).write_bytes(b"as it was\n")
    (repo / "build.py").write_text(BUILD)
    run(repo, "add", "-A")
    run(repo, "commit", "-qm", "built")


def builds(name: str, id: str):
    return step(call("run_command", {"command": f"python build.py {name}"}, id))


def aged(repo, path: str, data: bytes) -> None:  # noqa: F811
    """The user's save of `path` in their editor, clear of any command's seconds."""
    time.sleep(0.2)
    (repo / path).write_bytes(data)
    time.sleep(0.2)


def test_what_a_command_built_is_the_chats_and_the_users_edits_beside_it_are_still_told(
    make_client,
    wait_run,
    repo,  # noqa: F811
    monkeypatch,
):
    # K365 (the user, 31 December 2026): "also holds uncommitted changes that were in
    # frontend/dist/assets/index-C7Da0gzW.js and that KOLONİ has no record of the Orchestrator
    # making" - the chat's own `npm run build` had made it. One changed, one new, one deleted; and
    # the user's own: before the answer (in the build folder too), and during it.
    built_project(repo)
    (repo / "dist" / "early.css").write_bytes(b"the user's, before the answer\n")

    async def the_user_saves(_on_delta):
        aged(repo, "notes.txt", b"the user's, meanwhile\n")
        aged(repo, "dist/mine.css", b"the user's too\n")
        return step(call("git", {"action": "stage", "paths": ALL}, "g1"))

    # (in Session each is on record too, as seen to change while the CLI worked: K442)
    monkeypatch.setattr(own_stage, "watched", lambda *_args: True)
    ours = ["dist/index.html", "dist/assets/index-new.js", "dist/assets/index-old.js", "report.txt"]
    theirs = ["dist/early.css", "dist/mine.css", "notes.txt"]
    ALL = [*ours, *theirs]
    lead = [
        builds("new", "b1"),
        the_user_saves,
        step(call("git", {"action": "commit", "message": "Build"}, "g2")),
        text("done"),
    ]
    client, model, cid = chat(make_client, wait_run, repo, lead, "build it and commit")
    told = {one: tool_result(model.calls_of["Lead"][-1], one) for one in ("b1", "g1", "g2")}
    sha = run(repo, "rev-parse", "HEAD")
    assert set(run(repo, "show", "--name-only", "--format=", "HEAD").split()) == {*ALL}, told
    # (under the answer, only what was there as it began: who saved the others is not known)
    line = COMMIT_NOT_YOURS.format(sha=sha[:12], subject="Build", files="dist/early.css")
    assert until(lambda: line in koloni(client, cid)), (koloni(client, cid), told)
    # (what the git tool says as it stages and commits is asked in the same place)
    for one in ("g1", "g2"):
        assert not any(path in told[one].partition("\n")[2] for path in ours), told[one]
        assert all(path in told[one].partition("\n")[2] for path in theirs), told[one]


def test_a_commit_of_what_the_chat_built_beside_its_own_edit_says_nothing(
    make_client,
    wait_run,
    repo,  # noqa: F811
):
    # (the live case: its own source, the build of it, one `git commit -a` for both)
    built_project(repo)

    async def its_command(_on_delta):
        run(repo, "add", "-A")
        run(repo, "commit", "-qm", "Page and its build")
        return text("done")

    lead = [
        step(edit("as it was", "changed", "e1", path="app.js")),
        builds("new", "b1"),
        its_command,
    ]
    head = run(repo, "rev-parse", "HEAD")
    client, _model, cid = chat(make_client, wait_run, repo, lead, "go")
    assert "index-new.js" in run(repo, "show", "--name-only", "--format=", "HEAD")
    runner = client.app.state.runner
    looked = (runner._factory, cid, repo, head, set(), (), None)
    assert waiting.commits_not_yours(*looked, runner._git_began(cid)) is None


@pytest.mark.parametrize("shape", ["copy", "server", "going", "other_chat", "before"])
def test_only_a_command_that_ended_in_the_project_in_this_chat_since_it_began_builds(
    make_client,
    wait_run,
    repo,  # noqa: F811
    shape,
):
    # (each of the others leaves the file as it was: nobody knows whose, so it is told)
    from app.db.models import Agent, Command, now

    client, _model, cid = chat(make_client, wait_run, repo, [text("done")], "hi")
    factory = client.app.state.runner._factory
    (repo / "dist").mkdir()
    began = now()
    (repo / "dist" / "a.js").write_bytes(b"a\n")
    (repo / "a.js").write_bytes(b"a\n")
    minute = timedelta(minutes=1)
    with factory() as session:
        agent = session.scalars(select(Agent)).one()
        row = Command(
            run_id=agent.run_id,
            agent_id=agent.id,
            command="npm run build",
            location="host",
            timeout_seconds=0,
            started_at=began - minute,
            ended_at=now() + minute,
        )
        session.add(row)
        session.commit()
        since = began - 2 * minute
        ask = (repo, ["dist/a.js", "a.js"])
        # (in any folder: a script makes a file where it is asked to, K442)
        assert waiting.built(factory, cid, *ask, (since, set())) == {"dist/a.js", "a.js"}
        assert waiting.built(factory, cid, *ask, (since, {"dist/a.js"})) == {"a.js"}
        assert waiting.built(factory, cid, *ask, None) == set()
        if shape == "copy":
            agent.copy = {"state": "own"}
        elif shape == "server":
            row.keep_running = True
        elif shape == "going":
            row.ended_at = None
        session.commit()
    if shape == "before":
        since = began
    asked = "another" if shape == "other_chat" else cid
    assert waiting.built(factory, asked, *ask, (since, set())) == set()


def test_what_one_answer_built_the_next_may_commit_and_what_the_user_saved_between_stays_theirs(
    make_client,
    wait_run,
    repo,  # noqa: F811
):
    built_project(repo)
    paths = ["dist/index.html", "dist/assets/index-new.js", "dist/mine.css"]

    async def again(_on_delta):  # (built over the user's own save: it was theirs as this began)
        (repo / "build.py").write_text(BUILD.replace("dist/index.html", "dist/mine.css"))
        return builds("new", "b2")

    lead = [
        builds("new", "b1"),
        text("built"),
        again,
        step(call("git", {"action": "stage", "paths": paths}, "g1")),
        text("done"),
    ]
    client, model, cid = chat(make_client, wait_run, repo, lead, "build it")
    aged(repo, "dist/mine.css", b"the user's\n")
    sent = client.post(f"/api/conversations/{cid}/messages", json={"content": "commit it"})
    wait_run(client, cid, sent.json()["run"]["id"])
    told = tool_result(model.calls_of["Lead"][-1], "g1")
    assert told.endswith(STAGED_NOT_YOURS.format(files="dist/mine.css")), told
    # (where git does not say what is changed as an answer begins, nothing is taken as built)
    runner = client.app.state.runner
    assert runner._git_began(cid) is not None
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("app.agent.lead_tools_mixin.git.changes", lambda _root: None)
        runner._changed_before(cid, repo)
    assert runner._git_began(cid) is None


def test_a_file_a_script_made_is_the_chats_to_commit_then_or_an_answer_later(
    make_client,
    wait_run,
    repo,  # noqa: F811
):
    # (1 January 2027: 21 lines of 21 in our trials were of files nobody but the chat's own commands
    # had touched - a PDF, an .exe, an edit by a script)
    swept(repo)
    run(repo, "checkout", "-q", "--", "users.txt")  # (no change of the user's yet)

    def made(name, then):
        async def by_a_script(_on_delta):  # (no record names it)
            aged(repo, name, b"%PDF")
            return then

        return by_a_script

    def commits(message):
        async def its_command(_on_delta):
            run(repo, "add", "-A")
            run(repo, "commit", "-qm", message)
            return text("done")

        return its_command

    lead = [
        made("a.pdf", step(edit("one", "ONE", "e1", path="own.txt"))),
        commits("Page and its PDF"),
        made("b.pdf", text("made")),
        commits("The second PDF"),
    ]
    client, _model, cid = chat(make_client, wait_run, repo, lead, "go")
    for said in ("another", "commit"):
        if said == "commit":  # (between the two answers: the user's own)
            aged(repo, "users.txt", b"u\nTODO(me)\n")
        sent = client.post(f"/api/conversations/{cid}/messages", json={"content": said})
        wait_run(client, cid, sent.json()["run"]["id"])
    sha = run(repo, "rev-parse", "HEAD")
    line = COMMIT_NOT_YOURS.format(sha=sha[:12], subject="The second PDF", files="users.txt")
    assert until(lambda: koloni(client, cid)), koloni(client, cid)
    assert koloni(client, cid) == [line]


@pytest.mark.parametrize("at", ["dist", "web/dist"])
def test_a_build_folder_deleted_whole_has_no_time_of_a_command(tmp_path, at):
    # (the folder over it stood in: the user deleted all of dist/, a command then made a file beside
    # it, and every deletion counted as the chat's)
    (tmp_path / at / "assets").mkdir(parents=True)
    gone = f"{at}/assets/a.js"
    assert waiting._written(tmp_path, gone) > 0
    (tmp_path / at / "assets").rmdir()
    assert waiting._written(tmp_path, gone) > 0
    (tmp_path / at).rmdir()
    assert waiting._written(tmp_path, gone) == 0
