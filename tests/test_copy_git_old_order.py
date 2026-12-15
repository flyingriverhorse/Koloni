"""Parked here unchanged (K3a piece 2), in 0.1.13's order - the suite's switch still off in this
module - while a finding of the new order is open: an agent on a branch is told that what git
ignores is not in its worktree and to read, list or search it in the project, yet a list_dir or
search of a top folder its worktree holds part of (`data/*` with a tracked `data/.gitkeep`) is
refused as "a file of the project itself" (`Copy.left_out`: a branch's `left` is never set by
`copies.make_branch`). A plain copy of what git tracks names that folder in `left`, so it is
listed and searched in the project. Moves back into `tests/test_copy_git.py` once decided."""

from tests.test_copy_git import lay_out, needs_git, repository, small, turn  # noqa: F401


@needs_git
def test_a_folder_the_copy_holds_only_part_of_is_listed_and_searched_in_the_project(
    make_client, wait_run, project_dir, small
):
    from tests.test_chat_flow import text
    from tests.test_claim_scenarios import calls, write
    from tests.test_spawn import call, step

    repository(lay_out(project_dir))  # (`data/*` with `!data/.gitkeep`: the copy has data/)
    data = f"{project_dir}/data"
    snap = turn(
        make_client,
        wait_run,
        project_dir,
        [
            step(write("a.txt", "A")),
            step(call("list_dir", {"path": data}, "l1")),
            step(call("search", {"pattern": "a,b", "path": data}, "s1")),
            step(call("list_dir", {"path": f"{project_dir}/src"}, "l2")),
            text("A done"),
        ],
    )
    (listed, names), (whole, refused) = calls(snap, "Coder", "list_dir")
    ((searched, found),) = calls(snap, "Coder", "search")
    assert listed == "succeeded" and "train.csv" in names
    assert searched == "succeeded" and "train.csv" in found
    assert whole == "failed" and "is a file of the project itself" in refused  # copied whole
