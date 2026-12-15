"""A test of `test_full_auto_judge_copy` left on the old order (conftest's switch: no take_in) as it
was: a sub-agent's first command before its plain copy is made keeps the list's card. Under take_in
an agent the Orchestrator opens has its branch's worktree before its first step; a lazily made plain
copy is still made by the routes `_merge` serves (a candidate's, a refused named branch's), and
nothing else pins this (K3a). It goes, or moves, with that path. Not an unchanged copy: `coder`
makes its project a git repository now (a plain copy of a git project, as 0.1.13 made one), its git
told nothing of the machine's settings (`own_git`)."""

import pytest

from tests.test_agent_commands import cmd
from tests.test_full_auto_judge import card, said, settled
from tests.test_full_auto_judge_copy import coder
from tests.test_git_view import own_git  # noqa: F401  (a fixture)
from tests.test_judge_scenarios import judging  # noqa: F401  (a fixture)
from tests.test_take_in_scenarios import needs_git

pytestmark = [pytest.mark.judge, pytest.mark.no_po, needs_git]


@pytest.fixture(autouse=True)
def _no_python_path(monkeypatch):
    monkeypatch.delenv("PYTHONPATH", raising=False)


def test_its_first_command_before_its_copy_is_made_keeps_the_lists_card(judging, wait_run, own_git):
    project_dir = own_git
    # (the copy is made by that very command: no tree the judge looked at - its "fine" opens nothing)
    client, _judge, executor, cid, run_id = coder(
        judging, project_dir, [cmd("rm src/app.py", id="k2")], [said("fine", "Asked for.")] * 4
    )
    asked = card(client, cid)
    assert asked["command"] == "rm src/app.py" and asked["danger"] == "Deletes files or disks."
    settled(client, cid, run_id)
    assert executor.started == []
