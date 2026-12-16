"""Take in of some of a card's files (T93-01: `files` was taken for nothing, and every file went
in): only the chosen ones are taken; the rest stay on the card - a turn's still asked about, a
kept copy's still kept - for Take in or Discard."""

import pytest

from app.agent import take_in_gates
from app.workspace import copies
from tests.test_branch_snapshot import (  # noqa: F401  (fixtures)
    line,
    needs_merge_base,
    numbered,
    repo,
    run,
    runtime,
    worktrees,
)
from tests.test_chat_flow import text
from tests.test_claim_scenarios import write
from tests.test_copy_scenarios import seen
from tests.test_spawn import step
from tests.test_take_in_scenarios import ORIGIN

TWO = [step(write("a.txt", "A")), step(write("b.txt", "B", "w2"))]
# Files that steer agents: a turn's copy of them waits on its card at Auto-edit (0.2.0), where
# any other goes in by itself - the card the turn's tests below are about.
STEERS = [step(write("AGENTS.md", "A")), step(write("CLAUDE.md", "B", "w2"))]


# (K3a: as the app runs; the plain card's partial Take in is in `test_take_in_some_old_order`)
@pytest.fixture(autouse=True)
def take_in_on(monkeypatch):
    monkeypatch.setattr(take_in_gates, "ON", True)


def some(client, merge, *paths, **more):
    return client.post(
        f"/api/merges/{merge['id']}/approve",
        json={"files": list(paths), "shown": seen(merge), **more},
    )


@needs_merge_base
def test_a_kept_branch_copy_takes_no_files_alone(make_client, wait_run, repo):  # noqa: F811
    # L3: a branch's copy kept over a crash has a card with no `branch`: some of its files were
    # taken, and its Discard then dropped the branch. A branch goes in whole, kept or not.
    from app.agent import recover_copies
    from app.db.models import Agent

    numbered(repo)
    client, _model = make_client([text("hi")])
    client.headers["Origin"] = ORIGIN
    pid = client.post("/api/projects", json={"root_path": str(repo)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    run_id = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"}).json()[
        "run"
    ]["id"]
    (lead,) = wait_run(client, cid, run_id)["agents"]
    root = client.app.state.settings.runtime_root
    copy = copies.make_branch(repo, root, lead["id"], "x")
    with client.app.state.session_factory() as session:
        session.get_one(Agent, lead["id"]).copy = {
            "state": "own",
            "tree": str(copy.root),
            "on_branch": copy.branch,
            "start": list(copy.start),
            "snapshot": copy.snapshot_sha,
        }
        session.commit()
    line(copy.root, 9, "9-agent")
    (copy.root / "new.txt").write_text("new\n", encoding="utf-8")
    recover_copies(client.app.state.session_factory, root)
    (card,) = client.get(f"/api/conversations/{cid}").json()["merges"]
    assert card["status"] == "kept" and card["branch"] is None
    refused = some(client, card, "new.txt")
    assert refused.status_code == 409, refused.text
    assert "all of it goes here" in refused.json()["detail"]
    assert not (repo / "new.txt").exists()
    assert "koloni/x" in run(repo, "branch", "--list", "koloni/*") and len(worktrees(repo)) == 2
