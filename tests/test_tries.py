"""What agents tried stays in the project's `.koloni/tries/<job>/<way>/` (`app.agent.tries`): written
there by one that works in the project, brought there from a working copy as its agent ends, and the
ways of /best that were not taken. Never in a commit, never on a card, never over what is there."""

import os
import re
import subprocess
from pathlib import Path

import pytest

from app.agent import tries
from app.shell import command_facts
from app.workspace import copies, standing_names
from tests.conftest import Gate, set_settings
from tests.test_best_way import back, cards, chat, coder, measured, send
from tests.test_chat_flow import text
from tests.test_first_commit import linked
from tests.test_outlive_scenarios import until_true
from tests.test_spawn import call, step
from tests.test_take_in_branch import finished
from tests.test_take_in_scenarios import edit, git, needs_git, repository
from tests.test_take_in_tool import LONG, model_of, result_of, start
from tests.test_way_evidence import _this_python_first  # noqa: F401  (a fixture: autouse)

pytestmark = needs_git
SVM = ".koloni/tries/digits/svm/train.py"


def write(path, content, id="w"):
    return call("write_file", {"path": path, "content": content}, id)


@pytest.fixture
def copy(tmp_path):
    """A branch's worktree of a repository KOLONİ did not make, as an agent works in it."""
    project = tmp_path / "project"
    project.mkdir()
    (project / "a.txt").write_text("a\n")
    repository(project)
    return copies.make_branch(project, tmp_path / "runtime", "one", "one")


def put(top: Path, path: str, content: str = "x") -> Path:
    (top / path).parent.mkdir(parents=True, exist_ok=True)
    (top / path).write_text(content, encoding="utf-8")
    return top / path


def test_what_an_agent_tried_in_its_copy_is_in_the_project_and_not_on_its_card(
    make_client, wait_run, project_dir
):
    made = [
        step(
            edit("two", "TWO"),
            write(SVM, "svm = 1\n"),
            write(".koloni/tries/digits/README.md", "svm"),
        )
    ]
    client, _cid, snap = finished(
        make_client, wait_run, project_dir, [text("it waits")], coder=[*made, text("done")]
    )

    assert (project_dir / SVM).read_text(encoding="utf-8") == "svm = 1\n"
    assert (project_dir / ".koloni/tries/digits/README.md").is_file()
    (card,) = snap["merges"]
    assert [one["path"] for one in card["files"]] == ["lines.txt"]
    assert "git ignores" not in result_of(model_of(client), "s")
    assert ".koloni" not in git(project_dir, "ls-tree", "-r", "--name-only", "koloni/two")
    git(project_dir, "add", "-A")
    assert ".koloni" not in git(project_dir, "diff", "--cached", "--name-only")


def test_what_the_orchestrator_tries_in_an_old_repository_is_never_committed(
    make_client, wait_run, project_dir
):
    (project_dir / "lines.txt").write_text("one\n")
    repository(project_dir)
    lead = [step(write(SVM, "svm = 1\n")), text("done")]
    client, _pid, cid, run_id = start(make_client, project_dir, [], lead=lead)
    wait_run(client, cid, run_id, timeout=LONG)

    assert (project_dir / SVM).is_file()
    git(project_dir, "add", "-A")
    assert ".koloni" not in git(project_dir, "diff", "--cached", "--name-only")
    assert not (project_dir / ".gitignore").exists()  # (an old repository's files are left alone)


def test_a_way_not_taken_is_kept_to_be_looked_at(make_client, wait_run, project_dir):
    gates = [Gate(), Gate()]
    takes = [
        step(call("take_in", {"agent": "Coder 2"}, "t")),
        step(call("take_in", {"agent": "Coder", "way": "discard"}, "d")),
    ]
    lead = [measured(2), text("at work"), text("one back"), *takes, text("took Coder 2")]
    client, model = make_client(
        {"Lead": lead, "Coder": coder(5, gates[0]), "Coder 2": coder(100, gates[1])}
    )
    cid = chat(client, project_dir)
    set_settings(client, evolve_rounds=3)
    wait_run(client, cid, send(client, cid, 2), 30)
    for at, gate in enumerate(gates, 1):
        gate.wait_partial()
        back(client, cid, gate, at)
    until_true(lambda: cards(client, cid)["Coder"].status == "discarded", 20)

    told = result_of(model, "d")
    at = re.search(r"Its files are in the project's (\.koloni/tries/\S+)/ too", told)
    assert at, told
    assert (project_dir / at[1] / "a.py").read_text(encoding="utf-8") == "x" * 5
    assert (project_dir / "a.py").read_text(encoding="utf-8") == "x" * 100
    branch = (cards(client, cid)["Coder"].branch or {})["name"]
    assert at[1].endswith("/" + branch.removeprefix("koloni/"))
    assert ".koloni" not in git(project_dir, "status", "--porcelain", "--untracked-files=all")


def test_two_that_tried_the_same_are_side_by_side(copy):
    for path, content in ((SVM, "mine"), (".koloni/tries/digits/README.md", "mine")):
        put(copy.project, path, content)
        put(copy.root, path, "theirs")
    put(copy.root, ".koloni/tries/digits/neural-net/train.py", "net")
    put(copy.root, ".koloni/tries/digits/v1.5/a.txt", "v")

    tries.bring(copy)

    top = copy.project / ".koloni" / "tries" / "digits"
    found = {
        path.relative_to(top).as_posix(): path.read_text()
        for path in top.rglob("*")
        if path.is_file()
    }
    assert found == {
        "svm/train.py": "mine",
        "svm-2/train.py": "theirs",
        "README.md": "mine",
        "README-2.md": "theirs",
        "neural-net/train.py": "net",
        "v1.5/a.txt": "v",
    }
    assert not [one for one in (copy.root / copies.TRIES).rglob("*") if one.is_file()]
    assert "tries/" in (copy.project / ".koloni" / ".gitignore").read_text().splitlines()


def test_a_secret_and_a_link_are_not_brought(copy, tmp_path):
    at = ".koloni/tries/digits/svm"
    copy.secrets = lambda: ["kolonitestsecret-3b9d1c"]
    put(copy.root, f"{at}/ok.py")
    put(copy.root, f"{at}/key.py", "K = 'kolonitestsecret-3b9d1c'")
    put(copy.root, f"{at}/.env", "A=1")
    put(tmp_path / "outside", "theirs.txt")
    linked(copy.root / at / "out", tmp_path / "outside")

    tries.bring(copy)

    assert sorted(os.listdir(copy.project / at)) == ["ok.py"]
    assert (copy.root / at / "key.py").is_file() and (copy.root / at / ".env").is_file()
    assert (tmp_path / "outside" / "theirs.txt").is_file()


def test_a_name_that_is_not_utf8_stays_and_ends_nothing(copy):
    """(An agent's finish waits on `bring`: one that raised would leave it without its card.)"""
    copy.secrets = lambda: ["kolonitestsecret-3b9d1c"]
    put(copy.root, SVM)
    odd = Path(SVM).with_name("odd\udcff.txt").as_posix()
    try:
        put(copy.root, odd)
    except OSError:
        pytest.skip("this disk takes no such name")  # (macOS)

    tries.bring(copy)

    assert (copy.project / SVM).is_file()
    assert (copy.root / odd).is_file() and not (copy.project / odd).exists()


@pytest.mark.parametrize("where", [".koloni/tries", ".koloni/tries/digits"])
def test_nothing_is_brought_through_a_link(copy, tmp_path, where):
    outside = tmp_path / "outside"
    outside.mkdir()
    put(copy.root, SVM)
    (copy.project / where).parent.mkdir(parents=True, exist_ok=True)
    linked(copy.project / where, outside)

    tries.bring(copy)

    assert os.listdir(outside) == [] and (copy.root / SVM).is_file()


def test_no_copy_holds_the_projects_tries_and_none_gives_one_back(copy, tmp_path):
    put(copy.root, SVM)
    assert copy.changes() == []
    ignored = subprocess.run(["git", "check-ignore", "-q", SVM], cwd=copy.root, capture_output=True)
    assert ignored.returncode == 0
    plain = tmp_path / "plain"
    put(plain, SVM)
    put(plain, "a.txt")
    held = copies.make(plain.resolve(), tmp_path / "runtime2", "two")
    assert sorted(held.names.values()) == ["a.txt"] and held.left_out(plain / SVM)


def test_an_agent_may_write_its_tries(project_dir):
    """No rule on `.koloni` holds it: not a file tool's, not a command's."""
    assert standing_names(Path(SVM).parts) == []
    assert command_facts.limit(f"echo x > {SVM}", root=project_dir) == ""
    assert command_facts.limit("echo x > .koloni/copies/a", root=project_dir)


@pytest.mark.parametrize(
    ("title", "job"), [("Digit reader!", "digit-reader"), ("", "best-way"), ("…", "best-way")]
)
def test_a_ways_folder_is_named_by_the_chat_and_its_branch(title, job):
    assert tries.way_at(title, "koloni/coder-3f2a91") == f".koloni/tries/{job}/coder-3f2a91"
