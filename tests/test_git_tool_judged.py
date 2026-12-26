"""The `git` tool's actions at Full auto's judge (0.2.1: no command card): each line KOLONİ writes
for an action that changes something goes to the judge - told of a filter of the user's git it may
run - its "fine" does it, its "risky" leaves it and the Orchestrator is told so; a push goes on the
push question. What it guards: no action before the judge's word, what changed while it looked is
looked at again, a secret is not pushed. Moved out of tests/test_git_tool.py (its size); real git, a
remote that is a folder; the judge a scripted model on KOLONİ's own path to it."""

import os
import subprocess

import pytest

from app import git
from app.agent.git_tool_mixin import NOT_SIGNED_IN, STASH_WAITS, _subject
from app.judge.push_judge import MOVED_PUSH, ORIGIN_AHEAD_BASE, PUSH_AGAIN
from app.judge.risk_judge import REFUSED
from tests.judged_helpers import (  # noqa: F401
    LineJudge,
    judge_first,
    judge_on,
    looked,
    your_push_it,
)
from tests.test_chat_flow import until
from tests.test_claim_scenarios import setup
from tests.test_dal_takim import repo  # noqa: F401  (a fixture)
from tests.test_git_tool import (  # noqa: F401
    acts,
    at_work,
    commands,
    conflicting,
    filtered,
    origin,
    told,
)
from tests.test_git_view import run
from tests.test_native_agent import native_app  # noqa: F401  (a fixture)
from tests.test_native_agent import start as native_start
from tests.test_take_in_scenarios import needs_git

pytestmark = [needs_git, pytest.mark.judge]


def filter_told(judge, line, name="mark"):
    """The judge was asked of `line` and told the filter `name` of the user's git may run."""
    assert line in judge.asked, judge.asked
    assert any(f"filter {name}" in one for one in judge.facts[line]), judge.facts


def stashed(repo, said):  # noqa: F811
    (repo / "a.txt").write_text(said)
    git.stash_put(repo, said.strip())
    (only,) = git.stashes(repo)
    return only["sha"]


# --- commit ------------------------------------------------------------------------------------


def test_a_commit_with_a_filter_is_judged_on_the_line_koloni_wrote(
    make_client, wait_run, repo, judge_first
):  # noqa: F811
    filtered(repo)  # (its commit: a filter of the user's may run - told to the judge)
    (repo / "new file.txt").write_text("new\n")
    head = run(repo, "rev-parse", "HEAD")
    shown = "git commit -m 'Add a file; rm -rf / ?whoami? ?(id)'"
    judge = judge_first(
        LineJudge(
            meanwhile=lambda line: line == shown and seen.append(run(repo, "rev-parse", "HEAD"))
        )
    )
    seen = []
    client, model, cid, run_id = setup(
        make_client,
        repo,
        acts(
            {"action": "stage", "paths": ["new file.txt"]},
            {"action": "commit", "message": "Add a file; rm -rf / `whoami` $(id)\n\nAnd why."},
        ),
    )
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"
    # (the message's first line, what could read as anything but text taken out: judged, not run)
    filter_told(judge, shown)
    assert seen == [head]  # (no commit before the judge's word)
    assert told(model, 1).startswith("Staged 1: new file.txt\nIn new file.txt there are")  # (G109)
    assert told(model, 2).startswith("Committed ")
    # the whole message is the commit's, as given
    assert run(repo, "log", "-1", "--format=%B").strip() == (
        "Add a file; rm -rf / `whoami` $(id)\n\nAnd why."
    )
    assert [(status, code, by) for _line, status, code, by in commands(client)] == [
        ("exited", 0, "koloni"),
        ("exited", 0, "koloni"),
    ]


def test_a_commit_line_keeps_a_curly_apostrophe_and_a_non_latin_word(
    make_client, wait_run, repo, judge_first
):  # noqa: F811
    # (seen: "textkit’s" shown as "textkit?s"; a bidi override, a zero-width space and a backtick still are "?")
    filtered(repo)
    (repo / "new.txt").write_text("new\n")
    message = "KOLONİ’nin düzeltmesi: “textkit’s” – naïve\u202e\u200b`x`"
    head, seen = run(repo, "rev-parse", "HEAD"), []
    judge = judge_first(
        LineJudge(meanwhile=lambda _line: seen.append(run(repo, "rev-parse", "HEAD")))
    )
    client, model, cid, run_id = setup(
        make_client,
        repo,
        acts({"action": "stage", "paths": ["new.txt"]}, {"action": "commit", "message": message}),
    )
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"
    shown = "KOLONİ’nin düzeltmesi: “textkit’s” – naïve???x?"
    filter_told(judge, f"git commit -m '{shown}'")
    assert set(seen) == {head}  # (no commit before the judge's word)
    assert told(model, 2).split("\n")[0].endswith(f": {shown}")
    # (read as bytes: `run` reads git's answer in the locale's code page)
    kept = subprocess.run(
        ["git", "log", "-1", "--format=%B"], cwd=repo, capture_output=True, check=True
    )
    assert kept.stdout.decode("utf-8").strip() == message
    # a combining mark keeps its letter ("naïve" written decomposed); with none under it, it is "?"
    assert _subject("nai\u0308ve") == "nai\u0308ve"
    assert _subject("\u0338fix it") == "?fix it"
    assert _subject("a `\u0301b \u0301c") == "a ??b ?c"


def test_a_cli_orchestrator_is_given_the_tool_in_a_repository_and_uses_it_over_the_bridge(
    native_app,  # noqa: F811
    wait_run,
    repo,  # noqa: F811
):
    """Codex at work natively (its stand-in): the tool is one of KOLONİ's it is offered; its stage
    and its commit - where a filter runs, the judge told so - go to the judge as an API model's do."""
    filtered(repo)
    (repo / "new.txt").write_text("new\n")
    client, provider, _default = native_app(
        [
            {"koloni": "git", "args": {"action": "status"}},
            {"koloni": "git", "args": {"action": "stage", "paths": ["new.txt"]}},
            {"koloni": "git", "args": {"action": "commit", "message": "Add new"}},
            {"say": "Done."},
        ]
    )
    judge = judge_on(client, LineJudge())
    cid, run_id = native_start(client, repo, provider, mode="full_auto")
    snap = wait_run(client, cid, run_id, timeout=30)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert [(one["command"], one["status"]) for one in snap["commands"]] == [
        ("git add -- new.txt", "exited"),
        ("git commit -m 'Add new'", "exited"),
    ]
    filter_told(judge, "git commit -m 'Add new'")
    seen = native_app.record()
    assert "git" in seen["tools"]
    said = [one["content"][0]["text"] for one in seen["results"]]
    assert said[0].startswith("On main") and "new.txt" in said[0]
    assert said[1].split("\n")[0] == "Staged 1: new.txt" and said[2].startswith("Committed ")
    assert run(repo, "log", "-1", "--format=%s") == "Add new"


def test_a_cli_run_native_merges_main_in_and_gives_it_up(  # noqa: F811
    make_client,
    wait_run,
    repo,  # noqa: F811
    conflicting,  # noqa: F811
    native_app,  # noqa: F811
    monkeypatch,
):
    # (G181: the CLI whose shell may not write .git; each line is the judge's to look at, as any
    # pull - and a conflict is not said to be a sign-in that failed for a token held back)
    monkeypatch.setenv("GH_TOKEN", "made-up-gh-token")
    client, provider, _default = native_app(
        [
            {"koloni": "git", "args": {"action": "pull", "from": "main"}},
            {"koloni": "git", "args": {"action": "pull", "abort": True}},
            {"koloni": "git", "args": {"action": "pull", "from": "nope"}},
            {"say": "Done."},
        ]
    )
    judge = judge_on(client, LineJudge())
    cid, run_id = native_start(client, repo, provider, mode="full_auto")
    snap = wait_run(client, cid, run_id, timeout=30)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert judge.asked[:2] == ["git pull --no-rebase origin main", "git merge --abort"]
    said = [one["content"][0]["text"] for one in native_app.record()["results"]]
    assert "In conflict: a.txt." in said[0] and NOT_SIGNED_IN not in said[0], said
    assert said[1].startswith("Gave the merge up") and NOT_SIGNED_IN in said[2], said


# --- what the judge refuses --------------------------------------------------------------------


def test_the_judges_no_does_nothing_and_the_orchestrator_is_told(
    make_client, wait_run, repo, judge_first
):  # noqa: F811
    filtered(repo)
    head = run(repo, "rev-parse", "HEAD")
    judge = judge_first(LineJudge(default="risky"))
    client, model, cid, run_id = setup(
        make_client, repo, acts({"action": "branch", "name": "feat/no", "new": True})
    )
    snap = wait_run(client, cid, run_id)
    filter_told(judge, "git switch -c feat/no")
    assert run(repo, "rev-parse", "HEAD") == head and "feat/no" not in run(repo, "branch")
    assert told(model, 1) == REFUSED
    (done,) = [one for one in snap["tool_calls"] if one["name"] == "git"]
    assert done["status"] == "denied"
    (row,) = snap["commands"]
    assert row["status"] == "refused"
    assert looked(client, row["id"])["verdict"] == "refuse"


# --- filters -----------------------------------------------------------------------------------


@pytest.mark.parametrize("verdict", ["fine", "risky"])
def test_a_stage_whose_attributes_run_a_filter_is_judged_with_that_fact(
    make_client, wait_run, repo, judge_first, verdict
):  # noqa: F811
    """A clean filter the user's git settings name runs as a file is staged: where a path's
    attributes (`.gitattributes`, which an agent may write) name one, the judge is told so - its
    "fine" stages it with the filter, as the user's own `git add` would; its "risky" runs nothing."""
    run(repo, "config", "--global", "filter.mark.clean", "echo ran >> filter-ran.txt; cat")
    (repo / ".gitattributes").write_text("*.dat filter=mark\n")
    (repo / "plain.md").write_text("plain\n")
    (repo / "new.dat").write_text("new\n")
    judge = judge_first(LineJudge({"git add -- new.dat": verdict}))
    client, model, cid, run_id = setup(
        make_client,
        repo,
        acts({"action": "stage", "paths": ["plain.md"]}, {"action": "stage", "paths": ["new.dat"]}),
    )
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"
    filter_told(judge, "git add -- new.dat")
    assert judge.asked == ["git add -- new.dat"]  # (a plain stage is ordinary local git)
    ran = "exited" if verdict == "fine" else "refused"
    assert [(line, status) for line, status, _code, _by in commands(client)] == [
        ("git add -- plain.md", "exited"),
        ("git add -- new.dat", ran),
    ]
    assert (repo / "filter-ran.txt").exists() == (verdict == "fine")
    assert ("new.dat" in run(repo, "diff", "--cached", "--name-only")) == (verdict == "fine")


def test_the_tools_stage_and_unstage_ask_nobody_whatever_the_files_are_called(
    make_client, wait_run, repo, judge_first
):  # noqa: F811
    names = ["app/(group)/[id].tsx", "çalışma.md", "a&b 100%.txt", ".env.example"]
    (repo / "app" / "(group)").mkdir(parents=True)
    for name in names:
        (repo / name).write_text("new\n", encoding="utf-8")
    judge = judge_first(LineJudge(default="risky"))
    client, model, cid, run_id = setup(
        make_client,
        repo,
        acts({"action": "stage", "paths": names}, {"action": "unstage", "paths": names[:2]}),
    )
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"
    assert judge.asked == [], judge.asked
    assert [status for _line, status, _code, _by in commands(client)] == ["exited", "exited"]
    assert {one["path"] for one in git.state(repo)["staged"]} == set(names[2:])


@pytest.mark.parametrize("name", [".env", "credentials.json", "config/token.json"])
def test_a_stage_of_a_file_named_like_a_secret_is_judged(
    make_client, wait_run, repo, judge_first, name
):  # noqa: F811
    (repo / name).parent.mkdir(exist_ok=True)
    (repo / name).write_text("made-up\n")
    judge = judge_first(LineJudge(default="risky"))
    client, model, cid, run_id = setup(
        make_client, repo, acts({"action": "stage", "paths": [name]})
    )
    wait_run(client, cid, run_id)
    assert judge.asked == [f"git add -- {name}"]
    assert [status for _line, status, _code, _by in commands(client)] == ["refused"]
    assert not run(repo, "diff", "--cached", "--name-only")


@pytest.mark.parametrize("key", ["process", "clean"])
def test_a_filter_s_stage_is_judged_for_a_process_driver_too(
    make_client, wait_run, repo, judge_first, key
):  # noqa: F811
    """A long-running `process` driver runs on staging as a clean one does: the judge is told so."""
    run(repo, "config", "--global", f"filter.mark.{key}", "echo ran >> filter-ran.txt; cat")
    (repo / ".gitattributes").write_text("*.dat filter=mark\n")
    (repo / "new.dat").write_text("new\n")
    judge = judge_first(LineJudge(default="risky"))
    client, model, cid, run_id = setup(
        make_client, repo, acts({"action": "stage", "paths": ["new.dat"]})
    )
    wait_run(client, cid, run_id)
    filter_told(judge, "git add -- new.dat")
    assert [(line, status) for line, status, _code, _by in commands(client)] == [
        ("git add -- new.dat", "refused")
    ]
    assert not (repo / "filter-ran.txt").exists()


@pytest.mark.parametrize(
    ("asked", "attached"),
    [
        ({"action": "commit", "message": "More"}, True),
        ({"action": "stash", "what": "save"}, True),
        ({"action": "branch", "name": "side", "new": True}, True),
        ({"action": "commit", "message": "More"}, False),
    ],
)
def test_where_a_filter_is_attached_a_commit_a_stash_and_a_new_branch_are_judged_so(
    make_client, wait_run, repo, judge_first, asked, attached
):  # noqa: F811
    """git reads the index's files again as it writes the index (a commit, a stash, a new branch):
    a driver a file of the index is named for may run. Where one is, the judge is told so; a driver
    no file is named for is no fact."""
    run(repo, "config", "--global", "filter.mark.clean", "echo ran >> filter-ran.txt; cat")
    (repo / ".gitattributes").write_text("*.dat filter=mark\n" if attached else "")
    (repo / "x.dat").write_text("x\n")
    run(repo, "add", "x.dat", ".gitattributes")
    run(repo, "commit", "-q", "-m", "x")
    (repo / "a.txt").write_text("changed\n")
    run(repo, "add", "a.txt")
    (repo / "filter-ran.txt").unlink(missing_ok=True)
    judge = judge_first(LineJudge(default="risky"))
    client, model, cid, run_id = setup(make_client, repo, acts(asked))
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"
    ((line, status, _code, _by),) = commands(client)
    if not attached:  # (a commit is ordinary local git: not the judge's)
        assert (status, judge.asked) == ("exited", []), judge.asked
        return
    assert status == "refused" and judge.asked == [line], judge.asked
    filter_told(judge, line)
    assert not (repo / "filter-ran.txt").exists()


@pytest.mark.parametrize("committed", [False, True])
def test_a_switch_where_a_gitattributes_changed_is_judged_so_if_it_names_a_filter(
    make_client, wait_run, repo, judge_first, committed
):  # noqa: F811
    """A switch to a branch that is there writes its files through the filters their attributes
    name - attributes an agent may have written into the folder. Where a `.gitattributes` is changed
    or new there and names a driver for a file, the judge is told so; attributes as committed (Git
    LFS's) are no fact."""
    for key in ("clean", "smudge"):
        run(repo, "config", "--global", f"filter.mark.{key}", "echo ran >> filter-ran.txt; cat")
    run(repo, "switch", "-q", "-c", "other")
    (repo / "a.txt").write_text("two two\n")
    run(repo, "commit", "-q", "-a", "-m", "two")
    run(repo, "switch", "-q", "main")
    (repo / ".gitattributes").write_text("a.txt filter=mark\n")
    if committed:
        run(repo, "add", ".gitattributes")
        run(repo, "commit", "-q", "-m", "attributes")
    (repo / "filter-ran.txt").unlink(missing_ok=True)
    judge = judge_first(LineJudge(default="risky"))
    client, model, cid, run_id = setup(
        make_client, repo, acts({"action": "branch", "name": "other"})
    )
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"
    if committed:
        # (a switch is ordinary local git: not the judge's)
        assert [status for _line, status, _code, _by in commands(client)] == ["exited"]
        assert judge.asked == []
        return
    assert [(line, status) for line, status, _code, _by in commands(client)] == [
        ("git switch other", "refused")
    ]
    filter_told(judge, "git switch other")
    assert not (repo / "filter-ran.txt").exists()


# --- branch and stash --------------------------------------------------------------------------


def test_a_branch_is_made_where_the_project_stands_and_what_is_not_committed_comes_along(
    make_client, wait_run, repo, judge_first
):  # noqa: F811
    filtered(repo)
    (repo / "a.txt").write_text("changed, not committed\n")
    seen = []
    judge = judge_first(
        LineJudge(meanwhile=lambda _line: seen.append(run(repo, "branch", "--show-current")))
    )
    client, model, cid, run_id = setup(
        make_client,
        repo,
        acts({"action": "branch", "name": "feat/halve", "new": True}, {"action": "status"}),
    )
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"
    filter_told(judge, "git switch -c feat/halve")
    assert seen == ["main"]  # (as the judge looked: nothing done yet)
    assert told(model, 1) == "Made feat/halve and switched to it."
    assert told(model, 2).startswith("On feat/halve")
    assert run(repo, "branch", "--show-current") == "feat/halve"
    assert (repo / "a.txt").read_text() == "changed, not committed\n"


def test_the_tool_sets_work_aside_reads_the_stashes_and_brings_one_back(
    make_client, wait_run, repo, judge_first
):  # noqa: F811
    (repo / "a.txt").write_text("my work\n")
    seen = []
    judge = judge_first(
        LineJudge(meanwhile=lambda _line: seen.append((repo / "a.txt").read_text()))
    )
    client, model, cid, run_id = setup(
        make_client,
        repo,
        acts(
            {"action": "stash", "what": "save", "message": "for later; rm -rf /"},
            {"action": "stash", "what": "list"},
        ),
    )
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"
    assert judge.asked == ["git stash push -m 'for later; rm -rf /'"]
    assert seen == ["my work\n"]
    assert (repo / "a.txt").read_text() == "one\ntwo\n"
    (only,) = git.stashes(repo)
    assert told(model, 2).startswith(only["sha"][:12]) and "for later" in told(model, 2)
    client, model, cid, run_id = setup(
        make_client, repo, acts({"action": "stash", "what": "pop", "stash": only["sha"][:12]})
    )
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"
    assert (repo / "a.txt").read_text() == "my work\n" and git.stashes(repo) == []


def test_a_stash_is_dropped_only_on_the_judges_fine_and_by_its_id(
    make_client, wait_run, repo, judge_first
):  # noqa: F811
    (repo / "a.txt").write_text("my work\n")
    git.stash_put(repo, "keep this")
    (only,) = git.stashes(repo)
    judge = judge_first(LineJudge(default="risky"))
    client, model, cid, run_id = setup(
        make_client,
        repo,
        acts(
            {"action": "stash", "what": "drop", "stash": "stash@{0}"},
            {"action": "stash", "what": "drop", "stash": only["sha"][:6]},
            {"action": "stash", "what": "sideways"},
            {"action": "stash", "what": "drop", "stash": only["sha"][:12]},
        ),
    )
    wait_run(client, cid, run_id)
    assert judge.asked == [f"git stash drop {only['sha'][:12]}"]
    for at in (1, 2):
        assert "stash: the id of one stash" in told(model, at)
    assert "what: one of save, list, apply, pop, drop" in told(model, 3)
    assert told(model, 4) == REFUSED
    assert len(git.stashes(repo)) == 1


def test_the_tool_s_stash_is_not_made_under_an_agent_s_work_in_the_project(
    make_client, wait_run, repo, judge_first
):  # noqa: F811
    """A stash takes the changed files out of the folder: not while another agent - of this very
    turn too - works there, as the bar's stash is not. Looked at again as it is done: one that
    began while the judge looked. The Orchestrator is told what it can do of it."""
    filtered(repo)
    (repo / "a.txt").write_text("half-done work\n")
    coders = []
    judge = judge_first(
        LineJudge(meanwhile=lambda _line: coders.append(at_work(judge.client, run_now(judge))))
    )
    client, model, cid, run_id = setup(make_client, repo, acts({"action": "stash", "what": "save"}))
    until(lambda: len(model.calls_of.get("Lead", [])) > 1)
    assert told(model, 1) == STASH_WAITS.format(who="Coder")
    assert (repo / "a.txt").read_text() == "half-done work\n" and git.stashes(repo) == []
    at_work(client, run_id, over=coders[0])
    wait_run(client, cid, run_id)


def run_now(judge):
    """The one turn of the app the judge was put on."""
    from app.db.models import Run

    with judge.client.app.state.session_factory() as session:
        (one,) = session.query(Run).all()
        return one.id


def test_under_an_agent_s_work_a_stash_is_refused_before_the_judge_and_a_drop_is_not(
    make_client,
    wait_run,
    repo,  # noqa: F811
    gate,
    judge_first,
):
    """The judge is not asked of what would then be refused. A drop takes no file out of the
    folder: it is done while an agent works, as the bar's is."""
    (repo / "a.txt").write_text("set aside\n")
    git.stash_put(repo, "drop me")
    (only,) = git.stashes(repo)
    (repo / "a.txt").write_text("half-done work\n")
    (repo / "new.txt").write_text("new\n")
    script = acts(
        {"action": "stash", "what": "save"},
        {"action": "stash", "what": "drop", "stash": only["sha"][:12]},
    )
    # (the turn held while its Coder starts)
    script["Lead"][0] = gate.step(script["Lead"][0])
    judge = judge_first(LineJudge())
    client, model, cid, run_id = setup(make_client, repo, script)
    gate.wait_partial()
    coder_id = at_work(client, run_id)
    gate.release()
    until(lambda: len(model.calls_of.get("Lead", [])) > 2)
    assert told(model, 1) == f"error: {STASH_WAITS.format(who='Coder')}"
    assert judge.asked == [f"git stash drop {only['sha'][:12]}"]
    assert told(model, 2) == f"Dropped {only['sha'][:12]}."
    assert git.stashes(repo) == [] and (repo / "a.txt").read_text() == "half-done work\n"
    at_work(client, run_id, over=coder_id)
    wait_run(client, cid, run_id)


def test_no_commit_of_the_tool_is_judged_for_what_its_message_says(
    make_client, wait_run, repo, judge_first
):  # noqa: F811
    # (git is handed the message: no shell reads it, and it names nothing git touches)
    said = ["fix: read .env first", "fix: key.pem path", "x; rm -rf src", "C:/Users/x gone"]
    steps = []
    for number, message in enumerate(said):
        (repo / f"{number}.txt").write_text("new\n")
        steps.append({"action": "stage", "paths": [f"{number}.txt"]})
        steps.append({"action": "commit", "message": message})
    judge = judge_first(LineJudge(default="risky"))
    client, _model, cid, run_id = setup(make_client, repo, acts(*steps))
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"
    assert judge.asked == [], judge.asked
    assert run(repo, "log", "-4", "--reverse", "--format=%s").splitlines() == said


# --- push: the push question -------------------------------------------------------------------


def test_a_stage_and_a_signed_off_commit_are_not_judged_and_a_push_goes_on_the_push_question(
    make_client, wait_run, repo, origin, judge_first
):  # noqa: F811
    run(repo, "switch", "-q", "-c", "feat/halve")
    (repo / "new.txt").write_text("new\n")
    judge = judge_first(LineJudge(steps=[your_push_it()]))
    client, model, cid, run_id = setup(
        make_client,
        repo,
        acts(
            {"action": "stage", "paths": ["new.txt"]},
            {"action": "commit", "message": "fix(ui): new [1] & old", "signoff": True},
            {"action": "push", "publish": True},
        ),
    )
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed"
    # (the push is no line of the judge's: the push question's, its yes on the record)
    assert judge.asked == []
    assert [(one["command"], one["status"]) for one in snap["commands"]] == [
        ("git add -- new.txt", "exited"),
        ("git commit --signoff -m 'fix(ui): new [1] ? old'", "exited"),
        ("git push -u origin feat/halve", "exited"),
    ]
    assert snap["commands"][-1]["judged"]["quote"] == "Force push it."
    assert run(origin, "rev-parse", "feat/halve") == run(repo, "rev-parse", "HEAD")
    assert "Signed-off-by: The User" in run(repo, "log", "-1", "--format=%b")


def test_a_file_named_like_a_secret_is_staged_and_committed_and_named(
    make_client, wait_run, repo, origin, judge_first
):  # noqa: F811
    # (it was left out and its commit refused; a commit is local - leaving is the push's question)
    run(repo, "switch", "-q", "-c", "feat/keys")
    (repo / ".env").write_text("TOKEN=made-up\n")
    (repo / "plain.txt").write_text("plain\n")
    judge_first(LineJudge())
    client, model, cid, run_id = setup(
        make_client,
        repo,
        acts(
            {"action": "stage", "paths": [".env", "plain.txt"]},
            {"action": "commit", "message": "with a secret's name"},
        ),
    )
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"
    assert told(model, 1).startswith(
        "Staged 2: .env, plain.txt\nThese are named like secrets: .env - add them to .gitignore"
    ), told(model, 1)
    assert "It holds files named like secrets: .env" in told(model, 2), told(model, 2)
    for at in (1, 2):
        assert "name them to the user in your answer" in told(model, at), told(model, at)
    assert run(repo, "show", "--name-only", "--format=", "HEAD").split() == [".env", "plain.txt"]


def test_the_tool_s_stage_still_leaves_a_hard_link_out_and_says_so(
    make_client, wait_run, repo, tmp_path, judge_first
):  # noqa: F811
    (tmp_path / "elsewhere.key").write_text("made-up key\n")
    try:
        os.link(tmp_path / "elsewhere.key", repo / "notes.txt")
    except OSError:
        pytest.skip("no hard links here")
    (repo / "plain.txt").write_text("plain\n")
    judge_first(LineJudge())
    client, model, cid, run_id = setup(
        make_client, repo, acts({"action": "stage", "paths": ["notes.txt", "plain.txt"]})
    )
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"
    assert told(model, 1).startswith(
        "Staged 1: plain.txt\nLeft out, as each has another name elsewhere (a hard link"
    ), told(model, 1)
    assert [one["path"] for one in git.state(repo)["staged"]] == ["plain.txt"]


def secret_asked(judge):
    """The push question was asked once and shown `.env` as a file named like a secret it sends."""
    from app.judge import push_ask

    (asked,) = [one[0]["content"] for one in judge.calls]
    assert push_ask.SECRET_FILES + '[".env"]' in asked, asked


@pytest.mark.parametrize("asks", ["yes", "no"])
def test_a_secret_by_its_name_the_tool_would_push_is_shown_on_the_push_question(
    make_client, wait_run, repo, origin, judge_first, asks
):  # noqa: F811
    # (since 20 Dec 2026 the judge's to weigh - no hold in code: `test_push_secret_names`)
    run(repo, "switch", "-q", "-c", "feat/keys")
    (repo / ".env").write_text("TOKEN=made-up\n")
    subprocess.run(["git", "add", "-f", ".env"], cwd=repo, check=True)
    run(repo, "commit", "-q", "-m", "the user's own commit of it")
    judge = judge_first(LineJudge(steps=[your_push_it(asks)]))
    client, model, cid, run_id = setup(make_client, repo, acts({"action": "push", "publish": True}))
    (row,) = wait_run(client, cid, run_id)["commands"]
    secret_asked(judge)
    assert row["status"] == ("exited" if asks == "yes" else "refused"), row
    assert ("feat/keys" in run(origin, "branch", "--list")) == (asks == "yes")
    if asks == "yes":
        assert row["judged"]["secrets"] == [".env"], row


def test_a_push_whose_branch_moved_while_the_push_question_was_asked_sends_nothing(
    make_client, wait_run, repo, origin, judge_first
):  # noqa: F811
    run(repo, "switch", "-q", "-c", "feat/halve")
    (repo / "new.txt").write_text("new\n")
    run(repo, "add", "new.txt")
    run(repo, "commit", "-q", "-m", "Add new")

    def meanwhile(_line):  # (one more commit - a secret's, say)
        (repo / ".env").write_text("TOKEN=made-up\n")
        subprocess.run(["git", "add", "-f", ".env"], cwd=repo, check=True)
        run(repo, "commit", "-q", "-m", "one more, unseen")

    judge_first(LineJudge(steps=[your_push_it()], meanwhile=meanwhile))
    client, model, cid, run_id = setup(make_client, repo, acts({"action": "push", "publish": True}))
    wait_run(client, cid, run_id)
    assert told(model, 1) == PUSH_AGAIN.format(why=MOVED_PUSH)
    assert "feat/halve" not in run(origin, "branch", "--list")


@pytest.mark.parametrize("again", ["no", "yes"])
def test_a_forged_remote_tracking_ref_hides_no_secret_from_the_push(
    make_client, wait_run, repo, origin, judge_first, again
):  # noqa: F811
    """`refs/remotes/<remote>/*` is the repository's own file - a script may write one at HEAD, and
    the look before the question then reads nothing to send (nothing reaches origin before its
    yes). Once it said yes, KOLONİ asks the remote itself what it holds (`ls-remote`), finds the
    `.env` the question was not shown and asks again, shown it: its no sends nothing; its yes
    pushes it, the secret named on the record."""
    from app.judge import push_ask
    from tests.test_git_tool import _secret_in_push

    run(repo, "switch", "-q", "-c", "feat")
    (repo / ".env").write_text("TOKEN=made-up\n")
    subprocess.run(["git", "add", "-f", ".env"], cwd=repo, check=True)
    run(repo, "commit", "-q", "-m", "a secret")
    run(repo, "update-ref", "refs/remotes/origin/x", "HEAD")
    assert _secret_in_push(repo, git.target(repo)) == []  # (the forged look, before the question)
    judge = judge_first(LineJudge(steps=[your_push_it(), your_push_it(again)]))
    client, model, cid, run_id = setup(make_client, repo, acts({"action": "push", "publish": True}))
    (row,) = wait_run(client, cid, run_id)["commands"]
    first, second = [one[0]["content"] for one in judge.calls]
    shown = push_ask.SECRET_FILES + '[".env"]'
    assert shown not in first and shown in second, second
    if again == "no":
        assert row["status"] == "refused" and "feat" not in run(origin, "branch", "--list"), row
        return
    assert row["status"] == "exited" and row["judged"]["secrets"] == [".env"], row
    assert run(origin, "rev-parse", "feat") == run(repo, "rev-parse", "HEAD")


def test_a_push_where_the_remote_moved_on_asks_for_a_fetch_not_of_an_old_secret(
    make_client, wait_run, repo, origin, tmp_path, judge_first
):  # noqa: F811
    """The remote's branch moved on and was not fetched here: none of its commits is known, so what
    the push sends cannot be told from what the remote has held all along (an old `.env` on main).
    The push asks for a fetch first (the push question's own look: `ORIGIN_AHEAD_BASE`) and goes
    once fetched."""
    (repo / ".env").write_text("OLD=1\n")
    subprocess.run(["git", "add", "-f", ".env"], cwd=repo, check=True)
    run(repo, "commit", "-q", "-m", "an old .env, on the remote for years")
    run(repo, "push", "-q", "origin", "main")
    other = tmp_path / "other"
    run(tmp_path, "clone", "-q", str(origin), str(other))
    (other / "b.txt").write_text("b\n")
    run(other, "add", "b.txt")
    run(other, "-c", "user.name=Other", "-c", "user.email=o@example.com", "commit", "-q", "-m", "x")
    run(other, "push", "-q", "origin", "main")
    run(repo, "switch", "-q", "-c", "harmless")
    (repo / "c.txt").write_text("c\n")
    run(repo, "add", "c.txt")
    run(repo, "commit", "-q", "-m", "mine")
    judge_first(LineJudge(steps=[your_push_it(), your_push_it()]))
    client, model, cid, run_id = setup(
        make_client,
        repo,
        acts(
            {"action": "push", "publish": True},
            {"action": "fetch"},
            {"action": "push", "publish": True},
        ),
    )
    wait_run(client, cid, run_id)
    ahead = ORIGIN_AHEAD_BASE.format(remote="origin", name="main")
    assert told(model, 1) == PUSH_AGAIN.format(why=ahead)
    assert run(origin, "rev-parse", "harmless") == run(repo, "rev-parse", "HEAD")


def test_a_push_keeps_what_it_signs_in_with_and_no_token(
    make_client, wait_run, repo, origin, monkeypatch, judge_first
):  # noqa: F811
    """A pre-push hook stands in for whatever the push runs: it is given the ssh agent's
    socket (without it the push the user asked for cannot be made), and no token."""
    monkeypatch.setenv("SSH_AUTH_SOCK", "/made/up/agent.sock")
    monkeypatch.setenv("PROBE_API_KEY", "made-up-secret-value-123")
    hook = repo / ".git" / "hooks" / "pre-push"
    hook.parent.mkdir(exist_ok=True)
    hook.write_bytes(b'#!/bin/sh\necho "sock=[$SSH_AUTH_SOCK] key=[$PROBE_API_KEY]" >&2\nexit 1\n')
    hook.chmod(0o755)
    run(repo, "switch", "-q", "-c", "feat/halve")
    (repo / "new.txt").write_text("new\n")
    run(repo, "add", "new.txt")
    run(repo, "commit", "-q", "-m", "Add new")
    judge_first(LineJudge(steps=[your_push_it()]))
    client, model, cid, run_id = setup(make_client, repo, acts({"action": "push", "publish": True}))
    wait_run(client, cid, run_id)
    said = told(model, 1)
    assert "sock=[/made/up/agent.sock] key=[]" in said
    assert "The tool's git is not given the secret variables" in said  # (why a sign-in may fail)
