"""Four tests of `test_branch_snapshot` left on the old order (conftest's switch: no take_in) as they
were (K3a):
- the two pull-request ones: under take_in a pull-request project's branch that began from work not
  committed waits on its kept card with no `PR_SNAPSHOT` note ("before a pull request, check its
  files are the agent's work") - the user is not told before Merge sends it (finding F10);
- the branch from your last commit: under take_in its card never says `FROM_HEAD` (an old git that
  cannot snapshot work not committed) - neither the card nor take_in's facts (finding F11);
- a branch in the way of an uncommitted Take in: `TAKEN_IN_FIRST` / `BRANCH_OVER_YOURS` follow a plain
  copy's Take in, which an agent the Orchestrator opens no longer makes; pinned nowhere else.
"""

from app import git
from app.agent import BRANCH_ON_YOURS, BRANCH_OVER_YOURS, FROM_HEAD, TAKEN_IN_FIRST
from app.db.models import Merge
from app.shapes.schemas import COMMIT_GONE_ON_CARD
from tests import test_dal_takim
from tests.conftest import Gate
from tests.test_branch_snapshot import MINE, ON_YOURS, needs_merge_base, porcelain, said_yes
from tests.test_chat_flow import text
from tests.test_claim_scenarios import ORIGIN
from tests.test_dal_takim import on_branch, pr_run, pushed_main, run
from tests.test_parallel import until
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import CHECK, LINES, LONG, edit, lines, needs_git

pytestmark = needs_git
repo, runtime, github = test_dal_takim.repo, test_dal_takim.runtime, test_dal_takim.github


@needs_merge_base
def test_a_pull_request_never_carries_your_uncommitted_files(make_client, wait_run, repo, github):
    bare, _log = github
    client, cid, run_id = pr_run(make_client, repo, lambda: pushed_main(repo), wip=MINE)
    said_yes(client, cid)  # (a branch from uncommitted work: asked, at Full auto too)
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (merge,) = snap["merges"]
    assert merge["commit"]["state"] == "pull_request", merge["branch"]
    pushed = run(bare, "rev-parse", "refs/heads/koloni/fix")
    assert run(bare, "log", "-1", "--format=%P", pushed) == run(repo, "rev-parse", "HEAD")
    assert run(bare, "diff", "--name-only", f"{pushed}^", pushed).split() == ["lines.txt"]
    assert run(bare, "show", f"{pushed}:a.txt") == "one\ntwo"  # (main's, not the user's edit)
    assert porcelain(repo) == [" M a.txt", "?? notes.txt"]


@needs_merge_base
def test_a_pull_request_over_your_uncommitted_lines_pushes_nothing(
    make_client, wait_run, repo, github
):
    bare, _log = github
    held = Gate()
    client, cid, _run_id = on_branch(
        make_client,
        repo,
        [step(edit("two", "TWO-agent", path="a.txt")), held.step(text("A done"))],
        wip=ON_YOURS,
        project={"finish_way": "pull_request"},
    )
    held.wait_partial()
    pushed_main(repo)
    held.release()
    said_yes(client, cid)
    merge = until(
        client,
        cid,
        lambda s: (
            "no pull request" in (((s["merges"] or [{}])[0].get("branch") or {}).get("note") or "")
        ),
        timeout=LONG,
    )["merges"][0]
    assert BRANCH_ON_YOURS.format(files="a.txt") in merge["branch"]["note"]
    assert run(bare, "for-each-ref", "refs/heads/koloni/") == ""


@needs_merge_base
def test_a_branch_in_the_way_of_an_uncommitted_take_in_names_it_and_merges_after_its_commit(
    make_client, wait_run, repo
):
    (repo / "lines.txt").write_bytes(LINES.encode())
    (repo / "check.py").write_bytes(CHECK.encode())
    run(repo, "add", "-A")
    run(repo, "commit", "-qm", "lines")
    client, _model = make_client(
        {
            "Lead": [
                step(call("spawn_agent", {"role": "Coder", "task": "seven"}, "s1")),
                step(
                    call("spawn_agent", {"role": "Coder", "task": "two", "on_branch": "fix"}, "s2")
                ),
                text("done"),
            ],
            "Coder": [step(edit("seven", "SEVEN-a", "e1")), text("A done")],
            "Coder 2": [step(edit("two", "TWO-b", "e2")), text("B done")],
        }
    )
    client.headers["Origin"] = ORIGIN
    pid = client.post("/api/projects", json={"root_path": str(repo)}).json()["id"]
    # (0.2.0: no commit of what was taken in is offered on its card - the card says to make one.)
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    assert (
        client.patch(
            f"/api/conversations/{cid}",
            json={"permission_mode": "full_auto", "spawn_approval": "never"},
        ).status_code
        == 200
    )
    run_id = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"}).json()[
        "run"
    ]["id"]
    snap = until(
        client,
        cid,
        lambda s: [m["status"] for m in s["merges"]] == ["applied", "pending"],
        timeout=LONG,
    )
    taken, merge = snap["merges"]
    name = next(a["name"] for a in snap["agents"] if a["id"] == taken["agent_id"])
    # (Its work changes what the snapshot held of the Take in, not committed: said, and asked.)
    assert merge["branch"]["dirty"] == ["lines.txt"]
    assert merge["branch"]["note"] == BRANCH_OVER_YOURS.format(files="lines.txt")
    said = TAKEN_IN_FIRST.format(files="lines.txt", name=name)
    assert merge["branch"]["taken_in"] == said and "commit it with git first" in said
    # (An old card - from before 0.2.0 - whose commit was offered and never made: read as not offered,
    # with why; its commit refused; the branch behind it told the same true sentence.)
    with client.app.state.session_factory() as session:
        old = session.get_one(Merge, taken["id"])
        old.commit = {"state": "offered", "message": "Coder: seven", "sha": None}
        session.commit()
    (shown,) = [
        m
        for m in client.get(f"/api/conversations/{cid}").json()["merges"]
        if m["id"] == taken["id"]
    ]
    assert shown["commit"]["state"] == "not_offered", shown["commit"]
    assert shown["commit"]["message"] == COMMIT_GONE_ON_CARD
    refused = client.post(f"/api/merges/{taken['id']}/commit", json={"message": "take it"})
    assert refused.status_code == 409, refused.text
    assert client.app.state.runner._taken_in(pid, ["lines.txt"]) == said
    run(repo, "commit", "-qam", "the Take in")
    assert client.post(f"/api/merges/{merge['id']}/approve").status_code == 200
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert [m["status"] for m in snap["merges"]] == ["applied", "applied"]
    assert lines(repo)[1] == "TWO-b" and lines(repo)[6] == "SEVEN-a"


def test_a_branch_from_your_last_commit_says_so_on_its_card(
    make_client, wait_run, repo, monkeypatch
):
    monkeypatch.setattr(git, "merge_base_known", lambda _git: False)
    client, cid, run_id = on_branch(
        make_client, repo, [step(edit("two", "TWO-agent")), text("A done")], wip=MINE
    )
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (merge,) = snap["merges"]
    version = run(repo, "--version").removeprefix("git version ").split()[0]
    assert merge["branch"]["started"] == FROM_HEAD.format(
        branch="koloni/fix", why=git.OLD_GIT.format(version=version)
    )
    assert merge["status"] == "applied" and merge["branch"]["note"] is None
    assert porcelain(repo) == [" M a.txt", "?? notes.txt"]
