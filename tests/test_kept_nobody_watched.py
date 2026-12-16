"""A turn nobody watched - a trigger's, before 0.1.10 - may have left a kept copy that outlives the
upgrade: its run says so (`runs.unattended`), and Take in still holds it to what such a turn never
writes. The run is marked so in the database, as an
old trigger turn's is. (Since 0.1.14 its copy is a branch's worktree: its Apply is the branch's
merge commit; no commit of its own is offered.)"""

import sqlite3
from pathlib import Path

from app.config import load_settings
from app.db.settings_models import app_settings
from tests.test_claim_scenarios import write
from tests.test_copy_later_scenarios import again
from tests.test_copy_runner import at_work, card_of
from tests.test_copy_scenarios import files
from tests.test_dal_takim import repo  # noqa: F401  (a fixture)
from tests.test_git_view import own_git  # noqa: F401  (a fixture)
from tests.test_spawn import step
from tests.test_take_in_scenarios import LINES, needs_git, repository
from tests.test_take_in_scenarios import git as in_repo


def nobody_watched(settings_env, cid):
    """The chat's turn on record as one nobody watched - a trigger's turn from before 0.1.10, whose
    kept copy outlives the upgrade: its run as such a turn left it."""
    with sqlite3.connect(load_settings(settings_env).db_path) as conn:
        changed = conn.execute(
            "UPDATE runs SET unattended = 1, trigger_id = 'gone', trigger_name = 'Nightly' "
            "WHERE conversation_id = ?",
            (cid,),
        ).rowcount
    assert changed == 1


@needs_git
def test_after_a_restart_a_turn_nobody_watched_still_does_not_get_its_protected_paths(
    settings_env, repo
):
    # (a git project: the Coder's copy is its branch's worktree, its kept card's `kept_in`, 0.1.14)
    project_dir = repo
    cid = at_work(settings_env, project_dir, [step(write("notes.txt", "seen"))])
    nobody_watched(settings_env, cid)
    with again(settings_env) as client:
        tree = Path(card_of(client, cid)["kept_in"])
    (tree / ".claude").mkdir()  # as a command of its would have made it
    (tree / ".claude" / "settings.json").write_text("{}", encoding="utf-8")
    with again(settings_env) as client:
        card = card_of(client, cid)
        assert files(card) == {".claude/settings.json": "refused", "notes.txt": "ready"}
        assert "no trigger allows" in card["files"][0]["note"]
        assert client.post(f"/api/merges/{card['id']}/approve").status_code == 200
        assert (project_dir / "notes.txt").read_text(encoding="utf-8") == "seen"
        assert not (project_dir / ".claude").exists()
        # what was refused is nowhere but in the worktree, which is kept - its card says where
        (note,) = card_of(client, cid)["commit"]["notes"]
        assert str(tree) in note and "holds what the merge did not take" in note, note
        assert (tree / ".claude" / "settings.json").is_file()


@needs_git
def test_after_a_restart_a_protected_path_committed_on_its_branch_is_never_merged(
    settings_env, repo
):
    """k-canli-7b: a turn nobody watched whose branch holds a protected path COMMITTED (a command
    of its own committing it): the restart's look holds it on the card, and the user's Merge never
    brings it in - G55 skipped that look for a waiting branch's card, and the click merged it."""
    project_dir = repo
    cid = at_work(settings_env, project_dir, [step(write("notes.txt", "seen"))])
    nobody_watched(settings_env, cid)
    with again(settings_env) as client:
        tree = Path(card_of(client, cid)["kept_in"])
    (tree / ".claude").mkdir()
    (tree / ".claude" / "settings.json").write_text("{}", encoding="utf-8")
    in_repo(tree, "add", "-f", ".claude/settings.json")
    in_repo(tree, "-c", "user.name=x", "-c", "user.email=x@example.com", "commit", "-qm", "own")
    with again(settings_env) as client:
        card = card_of(client, cid)
        held = files(card).get(".claude/settings.json")
        for _ in (
            1,
            2,
        ):  # (the first click may say the branch moved since its card: the next merges)
            refused = client.post(f"/api/merges/{card['id']}/approve")
            assert not (project_dir / ".claude").exists(), refused.text
            assert refused.status_code == 409, refused.text
        assert held == "refused", card["files"]


@needs_git
def test_a_copy_a_turn_nobody_watched_kept_is_taken_with_no_commit_offered(settings_env, own_git):
    """A copy kept by a turn nobody watched (a trigger's, before 0.1.10) is the user's own Apply. On
    a branch (0.1.14) the take-in IS a merge commit, by nature; what is not offered since 0.2.0 is a
    commit of its own - no card nor step for one (an old row with `git_commit` on too)."""
    project_dir = own_git
    (project_dir / "lines.txt").write_bytes(LINES.encode())
    repository(project_dir)
    cid = at_work(settings_env, project_dir, [step(write("a.txt", "A"))])
    nobody_watched(settings_env, cid)
    with again(settings_env) as client:
        with client.app.state.session_factory() as session:
            app_settings(
                session
            ).git_commit = True  # (as an old database keeps it: read by nothing)
            session.commit()
        card = card_of(client, cid)
        assert client.post(f"/api/merges/{card['id']}/approve").status_code == 200
        (merge,) = client.get(f"/api/conversations/{cid}").json()["merges"]
        made = merge["commit"]
        assert merge["status"] == "applied" and made["state"] == "committed", made
        assert made["message"].startswith("Merge koloni/coder-"), made
    # (the branch's merge is the one commit on top of the agent's: none other made or offered)
    assert in_repo(project_dir, "log", "-1", "--format=%H") == made["sha"]
    # (a squash on one parent - the user's own last commit - holding the agent's file)
    assert in_repo(project_dir, "log", "-1", "--format=%P").count(" ") == 0
    assert in_repo(project_dir, "log", "-1", "--format=%s", "HEAD^1") == "as it was"
    assert in_repo(project_dir, "show", "HEAD:a.txt") == "A"
    assert (project_dir / "a.txt").read_text(encoding="utf-8") == "A"
