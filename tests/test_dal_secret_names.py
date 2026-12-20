"""A file named as a secret on an agent's own branch (.env, id_rsa) is the Orchestrator's to decide
(the owner, 21 Dec 2026): KOLONİ's commit there takes it as any other file, the spawn's facts name
it, take_in's first call tells the Orchestrator its names and takes nothing in, its next takes the
work in as it is; the card names it before the user's Merge, which is then the user's decision.
Names only - never a value."""

import json
from pathlib import Path

import pytest

from app.db.models import Agent, Merge, Message, ToolCall
from tests.conftest import Gate
from tests.test_chat_flow import text
from tests.test_claim_scenarios import write
from tests.test_every_agent_on_a_branch import waiting_card
from tests.test_outlive_scenarios import until_true
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import git, needs_git, ready, start
from tests.test_take_in_tool import edit, model_of, result_of, take

pytestmark = needs_git
SECRET = "sk-live-NAMED-0123456789"
NAMES = (".env", ".env.test", "id_rsa")
WAITED = step(call("spawn_agent", {"role": "Coder", "task": "do it", "background": False}, "s"))


def tree_of(client):
    """The Coder's worktree, once it is on its branch (never a test that passes in the project)."""
    with client.app.state.session_factory() as session:
        record = session.query(Agent).filter(Agent.role_name == "Coder").one().copy
    assert record["on_branch"].startswith("koloni/coder-"), record
    return record["tree"], record["on_branch"]


def secrets_written(tree, commit=False):
    """What a command of the agent's would leave: secret-named files written on disk, never through
    KOLONİ's write tool (so no transcript holds the value) - and, `commit`, its own git commit."""
    for name in NAMES:
        (Path(tree) / name).write_text(f"KEY={SECRET}\n")
    if commit:
        git(tree, "add", "-A")
        git(tree, "-c", "user.email=a@b.c", "-c", "user.name=agent", "commit", "-q", "-m", "mine")


def nowhere_a_model_or_a_record_sees(client, cid):
    """The value of a file named as a secret, now on the agent's branch (k-push-2 (6)): in no
    message, tool call, card or model call - names only (its card's rows show no text of it)."""
    model = model_of(client)
    with client.app.state.session_factory() as session:
        said = [m.content or "" for m in session.query(Message).all()]
        said += [f"{c.arguments} {c.result}" for c in session.query(ToolCall).all()]
        said += [
            json.dumps([m.files, m.branch, m.taken, m.check], default=str)
            for m in session.query(Merge).all()
        ]
    said += [json.dumps(calls, default=str) for calls in model.calls_of.values()]
    said += [json.dumps(client.get(f"/api/conversations/{cid}").json())]  # (what the page reads)
    assert not [one for one in said if SECRET in one]


def coder_with_a_sample_env(project_dir, make_client, lead, name="lib/.env"):
    """The live scenario of k-push-2 (6): a Coder writes lib/config.js and a test, and a sample
    lib/.env on disk (a command of its own, never KOLONİ's write tool) - none of it committed by
    the agent. Returns the client, the chat's id and the run's."""
    held = Gate()
    ready(project_dir)
    coder = [
        step(edit("two", "TWO-agent"), write("lib/config.js", "module.exports = {}\n", "w2")),
        held.step(text("done")),
    ]
    client, _pid, cid, run_id = start(make_client, project_dir, coder, lead=lead)
    held.wait_partial()
    tree, _branch = tree_of(client)
    place = Path(tree) / name  # (by `is_secret`, or the branch rule's alone: token.json)
    place.parent.mkdir(parents=True, exist_ok=True)
    place.write_text(f"PORT=3000\nKEY={SECRET}\n")
    held.release()
    return client, cid, run_id


# (`is_secret`'s name, and two only the branch rule knows - `secret_in_branch`: M1 of k-push-2's
# security review, the card's diff of token.json held its refresh token)
NAMED = ["lib/.env", "token.json", "secrets/db.txt"]


@pytest.mark.parametrize("name", NAMED)
def test_a_secret_named_file_the_agent_left_uncommitted_is_told_once_then_taken_in(
    make_client, wait_run, project_dir, name
):
    # (k-push-2 (6), live: KOLONİ's own commit held lib/.env back, the card became the user's
    # alone and the spawn said "take_in cannot put it in this turn" - though the owner decided
    # (21 Dec 2026) such a file is the Orchestrator's to decide, named once by take_in)
    from app.agent.take_in_texts import NAMED_FACT, NAMED_TOLD, WAITS_FOR_USER

    lead = [WAITED, take(id="t"), take(id="t2"), text("in")]
    client, cid, run_id = coder_with_a_sample_env(project_dir, make_client, lead, name)
    wait_run(client, cid, run_id, 60)
    spawned = result_of(model_of(client), "s")
    assert WAITS_FOR_USER not in spawned, spawned
    assert NAMED_FACT.format(files=name) in spawned, spawned
    first, second = result_of(model_of(client), "t"), result_of(model_of(client), "t2")
    assert NAMED_TOLD.split("{files}")[0] + name in first, first
    assert second.startswith("MERGED "), second
    assert "TWO-agent" in (project_dir / "lines.txt").read_text()
    assert (project_dir / "lib" / "config.js").exists() and (project_dir / name).exists()
    nowhere_a_model_or_a_record_sees(client, cid)


@pytest.mark.parametrize("name", NAMED)
def test_the_chat_row_counts_a_secret_named_file_that_waits(
    make_client, wait_run, project_dir, name
):
    lead = [WAITED, text("x")]
    client, cid, run_id = coder_with_a_sample_env(project_dir, make_client, lead, name)
    wait_run(client, cid, run_id, 60)

    def landed():
        snap = client.get(f"/api/conversations/{cid}").json()
        return [m["content"] for m in snap["messages"] if m["role"] == "landed"]

    until_true(landed, 20)
    (line,) = landed()
    assert line.startswith("Not in the project yet: ") and name in line, line
    assert "lib/config.js" in line, line
    nowhere_a_model_or_a_record_sees(client, cid)


@pytest.mark.parametrize("how", ["take_in", "woken"])
def test_an_agents_own_commit_of_a_secret_named_file_is_told_to_the_orchestrator_once(
    make_client, wait_run, project_dir, how
):
    # (the owner, 21 Dec 2026: the model decides - take_in's first call of such a card tells it the
    # names and takes nothing in; its next, the tip unchanged, takes the work in as it is)
    from app.agent.take_in_texts import NAMED_TOLD
    from tests.test_background_spawn import bg
    from tests.test_wake_scenarios import woken_one

    held = Gate()
    ready(project_dir)
    coder = [step(edit("two", "TWO-agent")), held.step(text("done"))]
    takes = [take(id="t"), take(id="t2"), text("in")]
    lead = (
        [WAITED, *takes]
        if how == "take_in"
        else [step(bg("Coder", "do it", "s")), text("at work"), *takes]
    )
    client, _pid, cid, run_id = start(make_client, project_dir, coder, lead=lead)
    held.wait_partial()
    tree, _branch = tree_of(client)
    secrets_written(tree, commit=True)
    held.release()
    if how == "woken":
        wait_run(client, cid, run_id, 60)
        woken_one(client, cid, 60)
    else:
        wait_run(client, cid, run_id, 60)
    first, second = result_of(model_of(client), "t"), result_of(model_of(client), "t2")
    head = NAMED_TOLD.split("{files}")[0]
    assert head in first and ".env" in first, first  # (nothing done: the card waits)
    assert head not in second, second
    assert "TWO-agent" in (project_dir / "lines.txt").read_text(), (first, second)
    # (k-push review 7, 3: its row says what it was told went in)
    from app.db.models import Project
    from app.nights import decisions

    with client.app.state.session_factory() as session:
        pid = session.query(Project).one().id
        (row,) = [one for one in decisions.of(session, pid).rows if one.kind == "take_in"]
    assert "(files named like secrets: .env, .env.test, id_rsa)" in row.what, row.what


def test_two_take_ins_in_one_step_are_both_told_and_take_nothing_in(
    make_client, wait_run, project_dir
):
    # (k-push review 7, 2: the second call of the same step came before the model read the first)
    from app.agent.take_in_texts import NAMED_TOLD

    held = Gate()
    ready(project_dir)
    coder = [step(edit("two", "TWO-agent")), held.step(text("done"))]
    both = step(call("take_in", {"agent": "Coder"}, "a"), call("take_in", {"agent": "Coder"}, "b"))
    client, _pid, cid, run_id = start(
        make_client, project_dir, coder, lead=[WAITED, both, text("x")]
    )
    held.wait_partial()
    tree, _branch = tree_of(client)
    secrets_written(tree, commit=True)
    held.release()
    wait_run(client, cid, run_id, 60)
    head = NAMED_TOLD.split("{files}")[0]
    for one in ("a", "b"):
        assert head in result_of(model_of(client), one), result_of(model_of(client), one)
    assert "TWO-agent" not in (project_dir / "lines.txt").read_text()


def test_the_names_are_told_once_by_tip_and_never_where_there_are_none():
    from app.agent.take_in_mixin import _told_once

    state: dict = {}
    assert _told_once(state, [".env"], "a1", "s1")
    assert _told_once(state, [".env"], "a1", "s1")  # (the same step: said again)
    assert _told_once(state, [".env"], "a1", "s2") is None  # (a later step: it goes on)
    assert _told_once(state, [".env"], "b2", "s3")  # (a new tip: said again)
    assert _told_once(state, [], "c3", "s4") is None  # (the file left out: nothing said)


def test_the_users_merge_of_an_agents_own_secret_commit_is_their_decision(
    make_client, wait_run, project_dir
):
    held = Gate()
    ready(project_dir)
    coder = [step(edit("two", "TWO-agent")), held.step(text("done"))]
    client, _pid, cid, run_id = start(make_client, project_dir, coder, lead=[WAITED, text("waits")])
    held.wait_partial()
    tree, _branch = tree_of(client)
    secrets_written(tree, commit=True)
    held.release()
    wait_run(client, cid, run_id, 60)
    merge = waiting_card(client, run_id)
    done = client.post(f"/api/merges/{merge.id}/approve")
    assert done.status_code == 200, done.text
    until_true(lambda: "TWO-agent" in (project_dir / "lines.txt").read_text(), 20)
    assert (project_dir / ".env").exists()  # (the user's click, on a card that said so)


@pytest.mark.parametrize("beside", [".gitignore", ".gitattributes"])
def test_a_card_that_holds_a_secret_name_says_so_first_whatever_else_it_says(
    make_client, wait_run, project_dir, beside
):
    # (moved from the name fence's file, removed in 0.2.0: the card's own words stay)
    from app.agent.take_in_texts import NAMED_CARD

    held = Gate()
    ready(project_dir)
    coder = [step(edit("two", "TWO-agent")), held.step(text("done"))]
    client, _pid, cid, run_id = start(make_client, project_dir, coder, lead=[WAITED, text("waits")])
    held.wait_partial()
    tree, _branch = tree_of(client)
    (Path(tree) / ".env").write_text(f"KEY={SECRET}\n")
    (Path(tree) / beside).write_text("*.log\n")
    git(tree, "add", "-A")
    git(tree, "-c", "user.email=a@b.c", "-c", "user.name=agent", "commit", "-q", "-m", "mine")
    held.release()
    wait_run(client, cid, run_id, 60)
    merge = waiting_card(client, run_id)
    first = NAMED_CARD.format(files=".env")
    assert (merge.branch["note"] or "").startswith(first), merge.branch["note"]
    assert "how git reads the project" in merge.branch["note"], merge.branch["note"]
    # (...and after a Discard that is refused - its worktree holds a file written since)
    (Path(merge.kept_in or "") / "later.txt").write_text("later\n")
    assert client.post(f"/api/merges/{merge.id}/reject").status_code == 409
    again = waiting_card(client, run_id)
    assert (again.branch["note"] or "").startswith(first), again.branch["note"]
    assert "later.txt" in again.branch["note"], again.branch["note"]


@pytest.mark.parametrize(
    "path,named",
    [
        (".env", True),
        (".env.test", True),
        ("id_rsa", True),
        ("config/.env.local", True),
        ("x\nsrc.pem", True),  # (a POSIX name may hold a line break)
        (".env\n", True),  # (...at its end too: `.env` read as a line)
        ("id_rsa\n", True),
        ("config/.env\r\n", True),
        ("x\n.env", True),
        (".env.example", False),
        ("lines.txt", False),
    ],
)
def test_the_names_a_branch_never_commits_by_form(path, named):
    # (by the form of the path on every platform: Windows cannot make a name with a line break)
    from app.agent.take_in_mixin import _named_in

    assert bool(_named_in({path: "A"})) is named
    assert _named_in({path: "D"}) == []  # (its deletion goes in)


def test_why_a_piece_waits_names_no_path_of_a_file_held_for_a_secret():
    # (Was the recipe review brief's `_diff_for_review`, gone in 0.2.1: take_in's reason a piece
    # waits is what a model reads of such a file now - one fixed sentence, no path.)
    from app.agent import waiting
    from app.agent.words import SECRET_IN_COPY, SECRET_NOT_SHOWN

    files = [
        {"path": "made up&turn-value-5150.txt", "state": "conflict", "note": SECRET_IN_COPY},
        {"path": "a.py", "state": "conflict"},
    ]
    said = waiting.held_why(files) or ""
    assert SECRET_NOT_SHOWN in said and "a.py" in said, said
    assert "turn-value" not in said and "5150" not in said, said
