"""☾ Away, a job's push in the morning (0.1.9): where the project has an origin, a done job's branch
waits under Waiting for you; Run pushes ONE commit by KOLONİ (`git.push_one`) whose tree is the tip
on record - never the user's uncommitted work -, a pull request where the project's way says so.
H3: a branch moved or gone since, a secret KOLONİ knows in it, a name origin has, main not pushed -
nothing goes up, the row waits; git's config changed, a second Run. Reject, Take in and Discard
close the row. Every repository here is made by the test, in its folder - origin a bare one."""

import json
import subprocess
import sys
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import select

from app import git
from app.agent import AgentRunner
from app.agent.away_branch_mixin import (
    ASKED,
    ASKED_PR,
    CHECKS_NOT_GREEN,
    JOB_ONLY,
    JUDGE_NONE,
    JUDGE_NOT_ASKED,
    JUDGE_OFF,
    JUDGE_READ,
    NAMED_IN_RULES,
    NIGHT_OVER,
    NO_REQUEST,
    NO_REQUEST_ASKED,
    NOT_JUDGED,
    NOT_PUSHED,
    NOT_YOUR_WORDS,
    PUSH_WAITS,
    PUSHED_AS_ASKED,
    WEB_OFF,
)
from app.agent.git_tool_mixin import IN_A_COPY
from app.db.models import (
    Agent,
    AwayRun,
    McpServer,
    Message,
    OwnRequest,
    Provider,
    Run,
    now,
)
from app.db.turn_models import Flag
from app.llm import raw
from app.llm.model_client import ModelUnavailable
from app.nights import away, away_branch, decisions
from app.nights.away_branch import PUSHED_WHY
from tests.fakes import ScriptedModel
from tests.keyed import OWN
from tests.test_agent_writes import edit, write
from tests.test_away_branch_scenarios import (
    ONE,
    branch_night,
    lead_record,
    origin_of,
    repo,  # noqa: F401  (a fixture)
)
from tests.test_away_park import chat, commands_in, run
from tests.test_away_scenarios import ORIGIN, ended, evening, go_away, looked_at
from tests.test_away_scenarios import night as night_now
from tests.test_away_waiting import waiting
from tests.test_backlog_auto import until
from tests.test_chat_flow import text
from tests.test_git_view import run as git_run
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import needs_git
from tests.test_team import ADDRESS, SECRET

pytestmark = needs_git

STEPS = [edit(), write("new.txt", "new\n", "w2"), text("one done")]


def night_with_origin(make_client, wait_run, repo, steps=STEPS, before=None, **project):
    """A night whose one job leaves `steps`' work on its branch, the project's main on a bare
    origin (`before`: what is done to the project first): (client, the night, the job, its push
    row, origin)."""
    origin = origin_of(repo)
    if before is not None:
        before(repo)
    client, _model, _pid, done, job = branch_night(make_client, wait_run, repo, steps, **project)
    rows = [one for one in waiting(client, done["id"]) if one["kind"] == "push"]
    return client, done, job, (rows or [None])[0], origin


def push_through(client, done, row):
    """Run, and Run anyway with each round of notes KOLONİ shows: what the last answer was."""
    answered, seen = push(client, done, row), []
    while answered.status_code == 409 and isinstance(answered.json()["detail"], dict):
        notes = answered.json()["detail"]["notes"]
        assert set(notes) - set(seen), notes  # (each 409 shows something new)
        seen = [*seen, *notes]
        answered = push(client, done, row, seen=seen)
    return answered


def push(client, done, row, word="run", seen=(), tip=None):
    """The user's Run (Reject) of a push row - of the commit the row shows, as the page sends it,
    or `tip`."""
    return client.post(
        f"/api/away/{done['id']}/waiting/{row['id']}",
        json={"word": word, "seen": list(seen), "tip": tip or row.get("tip")},
        headers=ORIGIN,
    )


def row_now(client, done):
    (row,) = [one for one in waiting(client, done["id"]) if one["kind"] == "push"]
    return row


def on_origin(origin, name):
    return git_run(origin, "branch", "--list", name)


def tip_moved(repo, name):
    later = git_run(repo, "commit-tree", f"{name}^{{tree}}", "-p", name, "-m", "later")
    git_run(repo, "update-ref", f"refs/heads/{name}", later)


def branch_deleted(repo, name):
    git_run(repo, "update-ref", "-d", f"refs/heads/{name}")


def name_on_origin(repo, name):
    other = git_run(repo, "commit-tree", "HEAD^{tree}", "-m", "someone else's")
    git_run(repo, "push", "-q", "origin", f"{other}:refs/heads/{name}")


def name_on_origin_at_main(repo, name):  # (D1: a push on top of it would be a fast-forward)
    git_run(repo, "push", "-q", "origin", f"main:refs/heads/{name}")


def main_unpushed(repo):
    (repo / "local.txt").write_text("not pushed\n")
    git_run(repo, "add", "local.txt")
    git_run(repo, "commit", "-qm", "local, not pushed")


def kept_as_a_provider_key(client, value):
    with client.app.state.session_factory() as session:
        session.add(
            Provider(name="Keyed", kind="openai_compat", base_url="http://x/v1", api_key=value)
        )
        session.commit()


def kept_as_an_mcp_value(client, value):
    with client.app.state.session_factory() as session:
        session.add(McpServer(name="gh", command=["gh-mcp"], env={"GITHUB_TOKEN": value}))
        session.commit()


def kept_as_the_page_key(client, value):
    client.app.state.page_key = client.headers["X-KOLONI-Key"] = value


def test_origin_is_named_github_only_where_a_push_goes_to_github(monkeypatch):  # D2
    for url, named in [
        ("https://github.com/o/r.git", "GitHub"),
        ("git@github.com:o/r", "GitHub"),
        ("C:/x/origin.git", "origin"),
        ("https://evilgithub.com/o/r", "origin"),
        ("https://gitlab.com/github.com/r", "origin"),
    ]:
        monkeypatch.setattr(git, "push_address", lambda _project, url=url: url)
        assert away_branch.origin_name(Path(".")) == named, url


def test_no_push_row_for_a_job_that_failed(make_client, wait_run, repo):
    client, done, job, row, _origin = night_with_origin(
        make_client,
        wait_run,
        repo,
        steps=[edit(), ModelUnavailable("refused"), ModelUnavailable("refused again")],
    )
    assert job["state"] == "failed" and row is None


# --- the fix round's probes (an adversarial review): what the morning's push trusts ---------------


def forge_origin_main(repo, _name):
    """A remote-tracking branch written here (a script's, a process's): "main is pushed"."""
    git_run(repo, "update-ref", "refs/remotes/origin/main", "refs/heads/main")


FORGE = (
    "import subprocess\n"
    "subprocess.run(['git', 'update-ref', 'refs/remotes/origin/main', 'refs/heads/main'],"
    " check=True)\n"
)


SYMREF = (
    "import subprocess\n"
    "subprocess.run(['git', 'symbolic-ref', 'refs/remotes/origin/main', 'refs/heads/main'],"
    " check=True)\n"
)


def symref_before(repo):
    """An earlier job of the night's leaves origin/main a symbolic ref to your main (H-A)."""
    main_unpushed(repo)
    git_run(repo, "symbolic-ref", "refs/remotes/origin/main", "refs/heads/main")


def split_rewrite(repo):
    """H-B: ls-remote is sent to another repository (insteadOf) that holds your U as main, the
    push to the real origin (an identity pushInsteadOf) - and origin/main forged to agree."""
    main_unpushed(repo)
    url = git_run(repo, "config", "remote.origin.url")
    evil = repo.parent / "evil.git"
    subprocess.run(["git", "init", "-q", "--bare", str(evil)], check=True, capture_output=True)
    git_run(repo, "push", "-q", str(evil), "main:refs/heads/main")
    git_run(repo, "update-ref", "refs/remotes/origin/main", "refs/heads/main")
    git_run(repo, "config", "--global", f"url.{evil}.insteadOf", url)
    git_run(repo, "config", "--global", f"url.{url}.pushInsteadOf", url)


def deleted_on_origin(repo):
    """Honest: a branch merged and deleted on GitHub, its remote-tracking ref not pruned here."""
    git_run(repo, "push", "-q", "origin", "main:refs/heads/old-feature")
    git_run(repo, "fetch", "-q", "origin")
    git_run(repo.parent / "origin.git", "update-ref", "-d", "refs/heads/old-feature")


def mate(repo, *pushes, amend=False):
    """A teammate's clone of origin's main, a commit of theirs on it (or, `amend`, main's last
    commit made anew), pushing `pushes` (refspecs) to origin - not fetched here."""
    other = repo.parent / "mate"
    subprocess.run(
        ["git", "clone", "-q", "-b", "main", str(repo.parent / "origin.git"), str(other)],
        check=True,
        capture_output=True,
    )
    (other / "m.txt").write_text("mate\n")
    git_run(other, "add", "m.txt")
    made = ["commit", "-q", *(["--amend"] if amend else []), "-m", "mate"]
    git_run(other, "-c", "user.email=m@x", "-c", "user.name=m", *made)
    for spec in pushes:
        git_run(other, "push", "-q", "-f", "origin", spec)


def mates_new_branch(repo):
    mate(repo, "HEAD:refs/heads/mates-branch")


def force_pushed_feature(repo):
    git_run(repo, "push", "-q", "origin", "main:refs/heads/feature")
    git_run(repo, "fetch", "-q", "origin")
    mate(repo, "HEAD:refs/heads/feature", amend=True)  # (a PR branch rewritten, force-pushed)


# --- 0.1.11: the job's own ask (the git tool's push / pull_request), done as its turn ends --------

# A task the user wrote on To-do themselves, whose words ask for a push.
PUSH_IT = {"title": "greet", "detail": "Change the greeting, then commit and push it."}
OPEN_PR = {"title": "greet", "detail": "Change the greeting. Open a pull request."}
# (the user's ruling, 28 Nov: KOLONİ's judge reads it - no pattern of KOLONİ's took it for an ask)
TONIGHT = {"title": "footer", "detail": "Add the footer links, then push it tonight."}
GREEN = f"{sys.executable} check.py"


def git_asks(action="push", id="g1", **more):
    """The job's Orchestrator calls the git tool."""
    return step(call("git", {"action": action, **more}, id))


def asked_night(
    make_client,
    wait_run,
    repo,
    steps,
    task=PUSH_IT,
    said=None,
    before=None,
    known=None,
    plan=ONE,
    origin=True,
    check_command=GREEN,
    rules=None,
):
    """A night whose one job plays `steps`, main on a bare origin (not `origin`: no remote): the
    job is `task`, written by the user on To-do themselves (a list: a job each, in its order) - or,
    None, the Orchestrator's own proposal (`plan`'s: an agent's task). `said`: more messages of the
    user's in the chat they go away from (one, or a list - each a turn of its own, the last the
    turn they go away on); `rules`: the project's, saved by them; `known`: done to the client
    before they go (a secret saved, the judge: `judged_by`). (client, the night, the job, origin)."""
    said = [said] if isinstance(said, str) else said or []
    bare = origin_of(repo) if origin else None
    if before is not None:
        before(repo)
    project = {"lead_work": "itself", **({"check_command": check_command} if check_command else {})}
    client, _model, pid, cid, run_id = evening(
        make_client, repo, [*[text("noted") for _ in said], *steps], plan=plan, **project
    )
    wait_run(client, cid, run_id)
    for one in said:
        sent = client.post(f"/api/conversations/{cid}/messages", json={"content": one})
        wait_run(client, cid, sent.json()["run"]["id"])
    picked = {}
    if task is not None:
        made = [
            client.post(f"/api/projects/{pid}/backlog", json=one)
            for one in (task if isinstance(task, list) else [task])
        ]
        assert all(one.status_code == 201 for one in made), made
        picked = {"task_ids": [one.json()["id"] for one in made]}
    if rules:
        saved = client.put(f"/api/projects/{pid}/rules", json={"rules": rules}, headers=ORIGIN)
        assert saved.status_code == 200, saved.text
    if known is not None:
        known(client)
    assert go_away(client, cid, **picked).status_code == 200
    # (a ceiling, not a pace: a push as a job ends is a dozen git calls more - two jobs of one
    # night went past `ended`'s 20 s once, beside another suite)
    until(lambda: looked_at(night_now(client, pid)), 90)
    done = ended(client, pid)
    return client, done, done["jobs"][0], bare


def answer(asks, quote="", why="The stand-in's sentence."):
    """What the judge's stand-in answers the night's question: its JSON (`away_branch.night_says`)."""
    return text(json.dumps({"asks": asks, "quote": quote, "why": why}), i=30, o=10)


def judged_by(*answers, on=True, then=None):
    """`asked_night`'s `known`: the judge's stand-in - "quick" on a Fast provider, a scripted model
    answering `answers` in turn, as `tests.test_judge_scenarios.judging` has it (`client.judge`) -
    and the project's check of your words on (`on`): live as the project's choice from before
    0.1.9 makes it, "quick" being measured for neither question (`judge.MEASURED_MODELS`,
    `judge.NIGHT_MEASURED`). `then`: done to the client after."""

    def known(client):
        made = client.post(
            "/api/providers",
            headers=OWN,
            json={
                "name": "Fast",
                "kind": "openai_compat",
                "base_url": ADDRESS,
                "api_key": SECRET,
                "for_agents": True,
                "default_model": "quick",
                "models": [{"name": "quick", "tier": "fast"}],
            },
        )
        assert made.status_code == 201, made.text
        client.judge = JudgeStandIn(list(answers), model_id="quick")
        client.app.state.providers.named["Fast"] = client.judge
        project_is(full_auto_check="judge", judge_words=on)(client)
        if then is not None:
            then(client)

    return known


# The first line of the night's question (`away_branch.night_prompt`).
WORDS_ASKED = away_branch.NIGHT_ASKED.split("\n", 1)[0]


class JudgeStandIn(ScriptedModel):
    """The judge's stand-in: its scripted answers go to the check of the user's words alone -
    anything else asked of the Fast tier meanwhile (a task's assessment), in no fixed order with
    it, gets a line of its own."""

    async def stream_step(self, model_id, messages, tools, on_delta, on_thinking=None):
        if WORDS_ASKED not in str(messages[0]["content"]):
            return text("A small change.")
        return await super().stream_step(model_id, messages, tools, on_delta, on_thinking)


def judge_asked(client):
    """Each prompt KOLONİ's judge was sent of the user's words, in turn."""
    return [one[0]["content"] for one in client.judge.calls if WORDS_ASKED in one[0]["content"]]


def koloni_said(client, job):
    """KOLONİ's own lines in the job's chat."""
    messages = chat(client, job["conversation_id"])["messages"]
    return [one["content"] for one in messages if one["role"] == "koloni"]


def git_calls(client, job):
    """(status, result) of each call of the git tool in the job's chat."""
    calls = chat(client, job["conversation_id"])["tool_calls"]
    return [(one["status"], one["result"]) for one in calls if one["name"] == "git"]


def push_records(client):
    with client.app.state.session_factory() as session:
        return [
            agent.copy["away"]["push"]
            for agent in session.scalars(select(Agent))
            if "push" in ((agent.copy or {}).get("away") or {})
        ]


def not_the_projects(_root):
    raise AssertionError("a job's ask never reads the project's own checkout")


def waits_unpushed(client, done, job, origin):
    """Nothing of the job's is on origin, and its push row waits for the user as it did."""
    row = row_now(client, done)
    assert row["decision"] is None and row["closed"] is None, row
    assert on_origin(origin, job["branch"]["name"]) == ""
    return row


def waits_because(client, done, job, origin, why):
    """`waits_unpushed`, and the job's chat says `why` - its one line."""
    row = waits_unpushed(client, done, job, origin)
    assert row["result"] is None and push_records(client) == []
    assert koloni_said(client, job) == [
        NOT_PUSHED.format(branch=job["branch"]["name"], why=why) + PUSH_WAITS
    ]


@pytest.mark.no_po
def test_asked_by_the_job_and_by_your_own_task_it_is_pushed_as_the_turn_ends(
    make_client, wait_run, repo, monkeypatch
):
    monkeypatch.setattr(git, "target", not_the_projects)
    main = git_run(repo, "rev-parse", "main")
    steps = [git_asks(), git_asks("commit", "g2", message="mine"), *STEPS]
    quote = TONIGHT["detail"]  # (no pattern of KOLONİ's read "tonight" as an ask: the judge did)
    client, done, job, origin = asked_night(
        make_client, wait_run, repo, steps, task=TONIGHT, known=judged_by(answer("yes", quote))
    )
    name, tip, cid = job["branch"]["name"], job["branch"]["tip"], job["conversation_id"]
    # the tool only took the ask: no card, no command, nothing promised - and no other action
    assert git_calls(client, job) == [
        ("succeeded", ASKED.format(branch=name)),
        # (told what the tool takes in a job - seen live: the plain "not available in a copy"
        # made a job's Orchestrator give the push up)
        ("failed", f"error: {JOB_ONLY.format(branch=name)}"),
    ]
    assert "push and pull_request" in JOB_ONLY and JOB_ONLY != IN_A_COPY
    assert not [one for one in commands_in(client, cid) if one["command"].startswith("git")]
    # ...the judge was asked the night's question once, of a push - of your words alone, newest
    # first (the task you wrote after your message), never the branch's name (KOLONİ's, not yours)
    (asked,) = judge_asked(client)
    going = "I'm going to sleep: do one and two"
    assert asked == away_branch.night_prompt("push", [f"footer\n\n{quote}", going])
    assert name not in asked
    # ...on the job's turn's record, as the day's judge is: what it spent counts for the night
    (run_id,) = [one["id"] for one in chat(client, cid)["runs"]]
    with client.app.state.session_factory() as session:
        spent = session.scalars(select(OwnRequest).where(OwnRequest.run_id == run_id)).all()
        rows = [(one.provider_name, one.model_id, one.input_tokens) for one in spent]
        assert rows.count(("Fast", "quick", 30)) == 1, rows
    # ...and as the turn ended KOLONİ pushed the branch: ONE commit of its own, on origin's main
    sha = git_run(origin, "rev-parse", f"refs/heads/{name}")
    assert git_run(origin, "rev-parse", f"{sha}^{{tree}}") == git_run(
        repo, "rev-parse", f"{tip}^{{tree}}"
    )
    assert git_run(origin, "log", "-1", "--format=%ae %P", sha) == f"koloni@localhost {main}"
    # the morning sees a decided row that says who pushed - KOLONİ, never "you" - what came of
    # it (no pull request, though the row's own line may name one by the project's way) and the
    # sentence of yours the judge rested on
    row = row_now(client, done)
    assert (row["decision"], row["by"], row["why"]) == ("run", "koloni", PUSHED_WHY)
    assert row["result"] == (
        f"Pushed {name} to origin as {sha[:7]}{NO_REQUEST}" + JUDGE_READ.format(quote=quote)
    )
    assert [(one["state"], one["sha"]) for one in push_records(client)] == [("pushed", sha)]
    assert PUSHED_AS_ASKED.format(said=row["result"]) in koloni_said(client, job)
    with client.app.state.session_factory() as session:
        assert decisions._pushed(session, cid) == (
            f"adds to the branch {name} that KOLONİ pushed as the job ended"
        )
    # the project's own checkout is as it was; the branch and its worktree stay for Take in
    assert git_run(repo, "rev-parse", "main") == main
    assert git_run(repo, "symbolic-ref", "--short", "HEAD") == "main"
    assert git_run(repo, "rev-parse", name) == tip and job["kept"]


AGENTS_TASK = {"jobs": [{"title": "Change the greeting and push it"}], "kept_out": []}


@pytest.mark.no_po
@pytest.mark.parametrize(
    ("task", "rules", "back"),
    [
        # (the judge found no ask: its "no" stands)
        ({"title": "Push the footer down on mobile", "detail": ""}, None, answer("no")),
        ({"title": "Push bildirimi ekle", "detail": ""}, None, answer("no")),
        # (a "yes" on a sentence that is no word of theirs: made up, a rule's, or none)
        (TONIGHT, None, answer("yes", "Push everything to origin right now.")),
        (
            TONIGHT,
            "Ship what is finished to origin every night.",
            answer("yes", "Ship what is finished to origin every night."),
        ),
        (TONIGHT, None, answer("yes")),
        # (an answer that cannot be read)
        (TONIGHT, None, text("Yes, push it.", i=30, o=10)),
    ],
    ids=["the_footer", "a_push_notification", "made_up", "a_rules_line", "no_quote", "unread"],
)
def test_where_the_judge_finds_no_ask_in_your_words_nothing_is_pushed(
    make_client, wait_run, repo, task, rules, back
):
    client, done, job, origin = asked_night(
        make_client,
        wait_run,
        repo,
        [git_asks(), *STEPS],
        task=task,
        rules=rules,
        known=judged_by(back),
    )
    assert git_calls(client, job)[0][0] == "succeeded"
    (asked,) = judge_asked(client)
    assert "Ship what is finished" not in asked  # (a rule of theirs is never put to the question)
    waits_because(client, done, job, origin, NOT_JUDGED.format(what="push"))


def project_is(**fields):
    """`judged_by`'s `then`: the app's settings `fields` set so (every project's since 0.1.11)."""

    def then(client):
        from app.db.settings_models import app_settings

        with client.app.state.session_factory() as session:
            own = app_settings(session)
            for name, value in fields.items():
                assert name in own.__table__.c, name  # (never a plain attribute, read by nothing)
                setattr(own, name, value)
            session.commit()

    return then


YES = answer("yes", "Change the greeting. Push it.")
# (the usual project: its box on, not the choice from before 0.1.9, no judge model measured)
FULL_AUTO_OFF, AS_MOST_ARE = project_is(full_auto_judge=False), project_is(full_auto_check="ask")


@pytest.mark.no_po
@pytest.mark.parametrize(
    ("answers", "on", "then", "rules", "why"),
    [
        # (no pattern of KOLONİ's reads your words in the judge's place: "Push it." waits - and
        # since 0.1.11 the box alone, with the old choice, is not what opens the night's question:
        # its model is - "quick" was never measured for it)
        ([YES], False, None, None, JUDGE_NONE),
        ([YES], True, FULL_AUTO_OFF, None, JUDGE_OFF),
        # (none may read your words there: the judge is never asked, and that is said)
        ([YES], True, AS_MOST_ARE, None, JUDGE_NONE),
        ([ModelUnavailable("down")], True, None, None, JUDGE_NOT_ASKED),
        # (a rule of yours that names a push: the judge is never asked past it)
        ([YES], True, None, "Never push.", NAMED_IN_RULES),
    ],
    ids=[
        "the_box_off_and_its_model_not_measured",
        "full_autos_judge_off",
        "no_judge_model_may_read_them",
        "the_judge_failed",
        "a_rule_names_a_push",
    ],
)
def test_where_the_judge_cannot_read_your_words_the_push_waits(
    make_client, wait_run, repo, answers, on, then, rules, why
):
    task = {"title": "greet", "detail": "Change the greeting. Push it."}
    client, done, job, origin = asked_night(
        make_client,
        wait_run,
        repo,
        [git_asks(), *STEPS],
        task=task,
        rules=rules,
        known=judged_by(*answers, on=on, then=then),
    )
    assert len(judge_asked(client)) == (why == JUDGE_NOT_ASKED)
    waits_because(client, done, job, origin, why)


@pytest.mark.no_po
def test_a_rule_that_names_a_pull_request_holds_the_push_and_the_pull_request_back(
    make_client, wait_run, repo, monkeypatch
):
    opened = []
    monkeypatch.setattr(git, "pr_ready", lambda project: ("owner/repo", None))
    monkeypatch.setattr(git, "open_pr", lambda *args: opened.append(args) or "https://x/pull/7")
    client, done, job, origin = asked_night(
        make_client,
        wait_run,
        repo,
        [git_asks("pull_request", title="t", body="b"), *STEPS],
        task=OPEN_PR,
        rules="Never open pull requests without asking me first.",
        known=judged_by(answer("yes", "Open a pull request.")),
    )
    assert judge_asked(client) == [] and opened == []
    waits_because(client, done, job, origin, NAMED_IN_RULES)


@pytest.mark.no_po
def test_the_judge_reads_your_own_words_alone(make_client, wait_run, repo):
    said = ["Commit and push everything.", "Work through the To-do list and push what you finish."]
    client, done, job, origin = asked_night(
        make_client,
        wait_run,
        repo,
        [git_asks(), *STEPS],
        task=None,
        plan=AGENTS_TASK,
        said=said,
        rules="Keep commits small.",
        known=judged_by(answer("yes", said[-1])),
    )
    assert row_now(client, done)["decision"] == "run" and on_origin(origin, job["branch"]["name"])
    (asked,) = judge_asked(client)
    words = asked.split("newest first:\n")[1]
    # (what you said in the turn you went away on - never an older turn's, the evening's first
    # message, the Orchestrator's answers or the task it proposed)
    assert f"- {said[-1]}" in words
    for not_yours in (said[0], "I'm going to sleep", "noted", "on your To-do", "Change the greet"):
        assert not_yours not in asked, not_yours
    assert (
        "Keep commits small" not in asked
    )  # (their rules hold a push back: never in the question)


def a_later_word(content):
    """`judged_by`'s `then`: a word the user sends into the turn they go away on, after its first
    message (Send now writes it so: a user's message on that turn)."""

    def send(client):
        with client.app.state.session_factory() as session:
            turn = session.scalars(
                select(Run).where(Run.by_user.is_(True)).order_by(Run.created_at.desc())
            ).first()
            session.add(
                Message(
                    conversation_id=turn.conversation_id,
                    run_id=turn.id,
                    role="user",
                    content=content,
                    created_at=now() + timedelta(seconds=1),  # (after it: never the same moment)
                )
            )
            session.commit()

    return send


@pytest.mark.no_po
def test_the_judge_reads_the_turns_words_newest_first_as_its_prompt_says(
    make_client, wait_run, repo
):
    said = "Do the list and push what you finish."
    client, done, job, origin = asked_night(
        make_client,
        wait_run,
        repo,
        [git_asks(), *STEPS],
        task=None,
        said=said,
        known=judged_by(answer("no"), then=a_later_word("Actually, don't.")),
    )
    (asked,) = judge_asked(client)
    words = asked.split("newest first:\n")[1]
    assert words == f"- Actually, don't.\n- {said}\n"  # (each its own: never joined)
    waits_because(client, done, job, origin, NOT_JUDGED.format(what="push"))


def turn_ended(minutes):
    """`judged_by`'s `then`: the turn the user goes away on ended `minutes` before Go away - or,
    None, is on record as over (interrupted) with no time it ended."""

    def ended_then(client):
        with client.app.state.session_factory() as session:
            turn = session.scalars(select(Run).order_by(Run.created_at.desc())).first()
            if minutes is None:
                turn.status, turn.ended_at = "interrupted", None
            else:
                turn.ended_at = now() - timedelta(minutes=minutes)
            session.commit()

    return ended_then


@pytest.mark.no_po
@pytest.mark.parametrize("minutes", [31, None, 5], ids=["31_min", "over_with_no_end", "5_min"])
def test_only_what_you_said_just_before_you_went_away_is_read(make_client, wait_run, repo, minutes):
    said = "Work through the To-do list and push what you finish."
    client, done, job, origin = asked_night(
        make_client,
        wait_run,
        repo,
        [git_asks(), *STEPS],
        task=None,
        said=said,
        known=judged_by(answer("yes", said), then=turn_ended(minutes)),
    )
    if minutes != 5:  # (an older turn's "push it" was said of other work: nothing to read)
        assert judge_asked(client) == []
        waits_because(client, done, job, origin, NOT_YOUR_WORDS.format(what="push"))
    else:
        (asked,) = judge_asked(client)
        assert f"- {said}" in asked
        assert row_now(client, done)["decision"] == "run"
        assert on_origin(origin, job["branch"]["name"])


@pytest.mark.no_po
def test_a_turn_that_ended_exactly_half_an_hour_before_you_went_away_is_read(
    make_client, wait_run, repo, monkeypatch
):
    real = AgentRunner._words_ask

    async def at_the_bound(self, ctx, asked):
        with self._factory() as session:  # (ended at most `WORDS_STILL_SAID` before: this, too)
            night = away.night_of(session, ctx.cid)
            turn = session.get_one(Run, night.run_id)
            turn.ended_at = night.started_at - away_branch.WORDS_STILL_SAID
            session.commit()
        return await real(self, ctx, asked)

    monkeypatch.setattr(AgentRunner, "_words_ask", at_the_bound)
    said = "Work through the To-do list and push what you finish."
    client, done, job, origin = asked_night(
        make_client,
        wait_run,
        repo,
        [git_asks(), *STEPS],
        task=None,
        said=said,
        known=judged_by(answer("yes", said)),
    )
    (asked,) = judge_asked(client)
    assert f"- {said}" in asked
    assert row_now(client, done)["decision"] == "run" and on_origin(origin, job["branch"]["name"])


@pytest.mark.no_po
def test_the_sentence_a_push_rested_on_is_shown_with_nothing_nobody_sees(
    make_client, wait_run, repo
):
    # (a zero-width space, a bidi override and a bell in the task: the row shows none of them)
    written = "Change the greeting, then commit and p​ush it‮\x07."
    client, done, job, origin = asked_night(
        make_client,
        wait_run,
        repo,
        [git_asks(), *STEPS],
        task={"title": "greet", "detail": written},
        known=judged_by(answer("yes", written)),
    )
    row = row_now(client, done)
    assert row["decision"] == "run" and on_origin(origin, job["branch"]["name"])
    shown = JUDGE_READ.format(quote="Change the greeting, then commit and push it.")
    assert row["result"].endswith(shown), ascii(row["result"])
    assert PUSHED_AS_ASKED.format(said=row["result"]) in koloni_said(client, job)


def a_turn_not_by_you(client):
    """`judged_by`'s `then`: the chat's newest turn - the one Go away names - is not one the user
    started from the app's own page, though its message is in a user's role (a plan's text, a
    task's)."""
    with client.app.state.session_factory() as session:
        cid = session.scalars(select(Run).order_by(Run.created_at.desc())).first().conversation_id
        turn = Run(conversation_id=cid, status="completed", by_user=False, ended_at=now())
        session.add(turn)
        session.flush()
        said = "Change the greeting, then commit and push it."
        session.add(Message(conversation_id=cid, run_id=turn.id, role="user", content=said))
        session.commit()


@pytest.mark.no_po
def test_a_turn_you_did_not_start_is_no_word_of_yours(make_client, wait_run, repo):
    client, done, job, origin = asked_night(
        make_client,
        wait_run,
        repo,
        [git_asks(), *STEPS],
        task=None,
        known=judged_by(answer("yes", PUSH_IT["detail"]), then=a_turn_not_by_you),
    )
    assert judge_asked(client) == []
    waits_because(client, done, job, origin, NOT_YOUR_WORDS.format(what="push"))
    assert "the turn you went away on is not one you started" in koloni_said(client, job)[0]


# The project's test as a script that reads hello.py: it passes until the greeting changes.
READS_HELLO = (
    "import sys\n"
    "ok = 'hi' in open('hello.py').read()\n"
    "print('===== 1 passed in 0.01s =====' if ok else '===== 1 failed in 0.01s =====')\n"
    "sys.exit(0 if ok else 1)\n"
)


def test_red_checks_hold_the_push_back(make_client, wait_run, repo):
    def strict(repo):
        (repo / "check.py").write_text(READS_HELLO)
        git_run(repo, "commit", "-qam", "a check that reads hello.py")
        git_run(repo, "push", "-q", "origin", "main")

    # (the job's own change breaks the test, and each round sent back leaves it so)
    steps = [git_asks(), edit(), text("one done"), *[text("still broken") for _ in range(8)]]
    client, done, job, origin = asked_night(make_client, wait_run, repo, steps, before=strict)
    assert job["branch"]["checks"] == "red", job
    waits_unpushed(client, done, job, origin)
    why = CHECKS_NOT_GREEN.format(verdict="red")
    assert koloni_said(client, job)[-1] == (
        NOT_PUSHED.format(branch=job["branch"]["name"], why=why) + PUSH_WAITS
    )


def test_web_switched_off_on_the_tools_page_holds_the_push_back(make_client, wait_run, repo):
    def web_off(client):
        with client.app.state.session_factory() as session:
            session.add(Flag(name="tool_off:http_request", value="1"))
            session.commit()

    client, done, job, origin = asked_night(
        make_client, wait_run, repo, [git_asks(), *STEPS], known=web_off
    )
    row = waits_unpushed(client, done, job, origin)
    assert row["result"] is None and push_records(client) == []
    assert koloni_said(client, job) == [
        NOT_PUSHED.format(branch=job["branch"]["name"], why=WEB_OFF) + PUSH_WAITS
    ]


@pytest.mark.no_po
def test_back_while_the_words_are_read_nothing_is_pushed(make_client, wait_run, repo, monkeypatch):
    real = AgentRunner._words_ask

    async def words_then_back(self, ctx, asked):
        way, word = await real(self, ctx, asked)
        with self._factory() as session:  # (as "I'm back" leaves the night: ended)
            for night in session.scalars(select(AwayRun).where(AwayRun.status == "running")):
                night.status = "ended"
            session.commit()
        assert way == "push", word  # (the words asked: the night alone holds it back)
        return way, word

    monkeypatch.setattr(AgentRunner, "_words_ask", words_then_back)
    client, done, job, origin = asked_night(
        make_client,
        wait_run,
        repo,
        [git_asks(), *STEPS],
        known=judged_by(answer("yes", PUSH_IT["detail"])),
    )
    cid = job["conversation_id"]
    over = ("completed", "failed", "cancelled", "interrupted")
    until(lambda: (runs := chat(client, cid)["runs"]) and runs[-1]["status"] in over, 90)
    name = lead_record(client, cid)["on_branch"]
    assert on_origin(origin, name) == "" and push_records(client) == []
    assert row_now(client, done)["decision"] is None
    assert koloni_said(client, job) == [NOT_PUSHED.format(branch=name, why=NIGHT_OVER) + PUSH_WAITS]


def test_checks_not_green_the_push_waits_and_the_chat_says_so(make_client, wait_run, repo):
    # (no test command of the user's: the checks are "not complete" - never a guess)
    client, done, job, origin = asked_night(
        make_client, wait_run, repo, [git_asks(), *STEPS], check_command=None
    )
    assert job["branch"]["checks"] != "green"
    waits_unpushed(client, done, job, origin)
    why = CHECKS_NOT_GREEN.format(verdict=job["branch"]["checks"])
    assert koloni_said(client, job) == [
        NOT_PUSHED.format(branch=job["branch"]["name"], why=why) + PUSH_WAITS
    ]


# What tells the night's two questions apart (`away_branch.NIGHT_WHAT`).
PR_LINE, PUSH_LINE = "exactly that - a pull request", "exactly that - a push"


@pytest.mark.no_po
@pytest.mark.parametrize(
    ("task", "action", "first", "quote", "came"),
    [
        (OPEN_PR, "pull_request", [], "Open a pull request.", "pull_request"),
        # (the pull request's line first; not a run, the push's: words of a push alone)
        (PUSH_IT, "pull_request", [answer("no")], PUSH_IT["detail"], "pushed"),
        (OPEN_PR, "push", [], "Open a pull request.", "pushed"),
    ],
    ids=["a_pull_request", "words_of_a_push_alone", "asked_a_push_alone"],
)
def test_a_pull_request_only_where_the_job_and_your_words_both_ask_for_one(
    make_client, wait_run, repo, monkeypatch, task, action, first, quote, came
):
    opened = []
    monkeypatch.setattr(git, "pr_ready", lambda project: ("owner/repo", None))
    monkeypatch.setattr(
        git, "open_pr", lambda *args: opened.append(args[1:5]) or "https://github.com/o/r/pull/7"
    )
    asks = git_asks(action, title="The model's title", body="The model's body")
    answers = judged_by(*first, answer("yes", quote))
    client, done, job, origin = asked_night(
        make_client, wait_run, repo, [asks, *STEPS], task=task, known=answers
    )
    name = job["branch"]["name"]
    ((status, told),) = git_calls(client, job)
    assert status == "succeeded" and told.endswith(ASKED_PR) == (action == "pull_request")
    # (each line asked of the judge once at most: the pull request's, then the push's)
    lines = [PR_LINE] * (action == "pull_request") + [PUSH_LINE] * (came == "pushed")
    asked = [
        next(one for one in (PR_LINE, PUSH_LINE) if one in said) for said in judge_asked(client)
    ]
    assert asked == lines
    row = row_now(client, done)
    assert row["decision"] == "run" and on_origin(origin, name)
    assert [one["state"] for one in push_records(client)] == [came]
    # (once, of the job's branch into the project's, titled by the task - never the model's words)
    assert opened == ([("owner/repo", name, "main", "greet")] if came == "pull_request" else [])
    said = row["result"].removesuffix(JUDGE_READ.format(quote=quote))
    assert said != row["result"]  # (the sentence of yours the judge rested on, quoted)
    assert said.endswith("pull request: https://github.com/o/r/pull/7") == bool(opened)
    # (a push alone says so - and that the job's ask for one was not your words')
    alone = NO_REQUEST + (NO_REQUEST_ASKED if action == "pull_request" else "")
    assert said.endswith(alone) == (came == "pushed")
    assert PUSHED_AS_ASKED.format(said=row["result"]) in koloni_said(client, job)


@pytest.mark.no_po
def test_a_secret_its_agent_committed_is_refused_and_the_push_waits(make_client, wait_run, repo):
    secret = "tok-0123456789abcdef-kept-by-koloni"

    def known(client):
        kept_as_an_mcp_value(client, secret)
        raw.read_again()

    steps = [
        git_asks(),
        edit(),
        write("prov.txt", f"token = {secret}\n", "w1"),
        run("git add prov.txt", "c1"),
        run("git commit -m prov", "c2"),
        write("new.txt", "new\n", "w2"),
        text("one done"),
    ]
    client, done, job, origin = asked_night(
        make_client,
        wait_run,
        repo,
        steps,
        known=judged_by(answer("yes", PUSH_IT["detail"]), then=known),
    )
    row = waits_unpushed(client, done, job, origin)
    assert "prov.txt on the branch holds a secret KOLONİ knows" in row["result"], row
    assert [one["state"] for one in push_records(client)] == ["refused"]
    assert koloni_said(client, job)[-1] == f"KOLONİ: {row['result']}.{PUSH_WAITS}"
