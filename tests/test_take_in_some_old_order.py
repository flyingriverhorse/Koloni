"""K3a: the tests of `test_take_in_some` left on the old order (take_in off: `tests/conftest`'s switch),
unchanged - a plain card's Take in of some of its files (`files` on approve: a turn's pending card, a plain
copy kept at app close, the commit offered after): KOLONİ's own file-by-file take-in and its partial arm,
which a turn under take_in never makes (an agent's work is a branch, taken in whole). They go with the plain
take-in code (C6 of the inventory: partial take-in) - an old card keeps Take in all / Discard."""

from tests.test_chat_flow import text
from tests.test_copy_later_scenarios import again
from tests.test_copy_runner import at_work, card_of, kept_folders
from tests.test_copy_scenarios import files, one, seen
from tests.test_parallel import until
from tests.test_take_in_scenarios import needs_git, repository
from tests.test_take_in_some import STEERS, TWO, some


def test_a_turns_card_takes_only_the_files_chosen_and_asks_on_about_the_rest(
    make_client, wait_run, project_dir
):
    client, _model, cid, run_id = one(
        make_client, project_dir, [*STEERS, text("A done")], permission_mode="auto_edit"
    )
    snap = until(client, cid, lambda s: [m["status"] for m in s["merges"]] == ["pending"])
    (card,) = snap["merges"]
    taken = some(client, card, "AGENTS.md")
    assert taken.status_code == 200, taken.text
    assert (project_dir / "AGENTS.md").read_text(encoding="utf-8") == "A"
    assert not (project_dir / "CLAUDE.md").exists()
    # The card is still asked about, with what is left on it.
    card = until(client, cid, lambda s: files(s["merges"][0]).get("AGENTS.md") == "applied")[
        "merges"
    ][0]
    assert card["status"] == "pending" and files(card) == {
        "AGENTS.md": "applied",
        "CLAUDE.md": "ready",
    }
    # Discard the rest: what was taken stays taken, and the card says so.
    assert client.post(f"/api/merges/{card['id']}/reject").status_code == 200
    snap = wait_run(client, cid, run_id)
    assert snap["merges"][0]["status"] == "applied"
    assert (project_dir / "AGENTS.md").exists() and not (project_dir / "CLAUDE.md").exists()


def test_a_kept_copy_takes_only_the_files_chosen_and_keeps_the_rest(settings_env, project_dir):
    cid = at_work(settings_env, project_dir, TWO)
    with again(settings_env) as client:
        card = card_of(client, cid)
        taken = some(client, card, "b.txt")
        assert taken.status_code == 200, taken.text
        assert (project_dir / "b.txt").read_text(encoding="utf-8") == "B"
        assert not (project_dir / "a.txt").exists()
        card = card_of(client, cid)
        assert card["status"] == "kept" and files(card) == {"a.txt": "ready", "b.txt": "applied"}
        assert kept_folders(settings_env) != []
        rest = client.post(f"/api/merges/{card['id']}/approve", json={"shown": seen(card)})
        assert rest.status_code == 200 and rest.json()["status"] == "applied", rest.text
        assert (project_dir / "a.txt").read_text(encoding="utf-8") == "A"
        assert kept_folders(settings_env) == []


def test_files_that_are_not_the_cards_to_take_are_refused_not_ignored(settings_env, project_dir):
    cid = at_work(settings_env, project_dir, TWO)
    with again(settings_env) as client:
        card = card_of(client, cid)
        for chosen, said in (
            ([], "choose at least one file"),
            (["c.txt"], "not on this card to take: c.txt"),
        ):
            refused = some(client, card, *chosen)
            assert refused.status_code == 409 and said in refused.json()["detail"], refused.text
        assert not (project_dir / "a.txt").exists() and not (project_dir / "b.txt").exists()
        assert card_of(client, cid)["status"] == "kept"


@needs_git
def test_a_turns_card_discarded_after_some_was_taken_offers_no_commit(
    make_client, wait_run, project_dir
):
    # N10: the second session saw no commit (`commit_state` null) - as after any Take in; since
    # 0.2.0 ("Save each sub-agent's work as a git commit" gone) none is offered anywhere.
    from tests.test_take_in_scenarios import card, start

    repository(project_dir)
    client, _pid, cid, run_id = start(
        make_client,
        project_dir,
        [*STEERS, text("A done")],
        permission_mode="auto_edit",
    )
    assert some(client, card(client, cid), "AGENTS.md").status_code == 200
    merge = until(client, cid, lambda s: files(s["merges"][0]).get("AGENTS.md") == "applied")[
        "merges"
    ][0]
    assert merge["status"] == "pending" and merge["commit"] is None
    assert client.post(f"/api/merges/{merge['id']}/reject").status_code == 200
    (merge,) = wait_run(client, cid, run_id)["merges"]
    assert merge["status"] == "applied" and merge["commit"] is None, merge
