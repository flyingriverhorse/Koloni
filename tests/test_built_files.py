"""What an agent's git has in a folder no copy holds (`dist`, `build`: `copies.BUILT`) goes in with
its work (K315): `git add -f` said that it is work. And a merged branch's worktree kept for what the
merge did not take goes at a start, once the project has that.

Whole turns on the scripted model, on real git."""

import pytest
from sqlalchemy import select

from app import git as app_git
from app.agent import recover_copies
from app.agent.merge import _over_since
from app.agent.words import SECRET_IN_COPY
from app.db.models import Merge
from app.workspace import copies
from tests.judged_helpers import judge_first  # noqa: F401  (a fixture)
from tests.test_bring_files import (
    VALUE,
    does,
    makes,
    none_known,  # noqa: F401  (a fixture)
    opens,
    ran,
    shop,  # noqa: F401  (a fixture)
    tree,
)
from tests.test_chat_flow import text
from tests.test_spawn import step
from tests.test_take_in_scenarios import git, needs_git
from tests.test_take_in_tool import edit, model_of, result_of, take

pytestmark = [needs_git, pytest.mark.usefixtures("this_python_first")]


def runs(command, id):
    return does("run_command", {"command": command}, id)


def merged(make_client, wait_run, shop, coder, *bring, status="applied"):
    """A Coder's work taken in: the client, its card, what take_in said, and its worktree."""
    client, cid, _run = ran(
        make_client,
        wait_run,
        shop,
        [*coder, step(edit("two", "TWO-agent")), text("Done.")],
        lead=[opens(*bring), take(id="t"), text("done")],
    )
    said = result_of(model_of(client), "t")
    (card,) = client.get(f"/api/conversations/{cid}").json()["merges"]
    assert card["status"] == status, said
    return client, card, said, tree(client)[0]


def koloni_ignores_built(shop):
    """As in a repository KOLONİ made (`git/first.py`): its own rule, in no file of the user's."""
    with (shop / ".git" / "info" / "exclude").open("a", encoding="utf-8") as rules:
        rules.write("\ndist/\nbuild/\n")


@pytest.mark.parametrize("own_commit", [False, True], ids=["staged", "committed"])
def test_a_built_file_its_agent_added_goes_in(make_client, wait_run, shop, own_commit):
    koloni_ignores_built(shop)
    coder = [makes(["frontend/dist/a.js", "dist/left.js"]), runs("git add -f frontend/dist", "g")]
    coder += [runs("git commit -qm built", "c")] if own_commit else []
    client, card, said, root = merged(make_client, wait_run, shop, coder)
    assert [one["path"] for one in card["files"]] == ["frontend/dist/a.js", "lines.txt"], said
    assert git(shop, "show", "HEAD:frontend/dist/a.js") == "x"
    # (one it did not add is ignored still; nothing keeps the worktree or its branch)
    assert git(shop, "ls-files", "dist") == "" and "worktree is kept" not in said
    assert not root.exists() and "koloni/" not in git(shop, "branch", "--list")


def test_a_tracked_file_in_a_build_folder_goes_in_as_any(make_client, wait_run, shop):
    (shop / "build").mkdir()
    for name in ("config.js", "old.js"):
        (shop / "build" / name).write_text("mine\n", encoding="utf-8")
    git(shop, "add", "-f", "build")
    git(shop, "commit", "-qm", "build")
    coder = [makes(["build/config.js"]), runs("git rm -q build/old.js", "g")]
    _client, _card, said, root = merged(make_client, wait_run, shop, coder)
    assert git(shop, "ls-files", "build") == "build/config.js", said
    assert (shop / "build" / "config.js").read_text(encoding="utf-8") == "x"
    assert not (shop / "build" / "old.js").exists() and not root.exists()


def test_a_dependencys_files_stay_out_added_by_force_too(tmp_path, shop):
    copy = copies.make_branch(shop, tmp_path / "runtime", "a1", "x")
    for path in ("node_modules/x/dist/y.js", "dist/__pycache__/z.js", "dist/a.js"):
        (copy.root / path).parent.mkdir(parents=True, exist_ok=True)
        (copy.root / path).write_text("x", encoding="utf-8")
    assert copy.changes() == []  # (none given to git: as before)
    git(copy.root, "add", "-f", ".")
    assert copy.start and app_git.built_since(copy.root, copy.start[1]) == ["dist/a.js"]
    assert copy.changes() == [("dist/a.js", "new", "ready")]


def test_a_look_at_built_files_runs_no_program_of_the_agents(tmp_path, shop):
    """A clean filter it set in the repository's config, and one in a repository it made inside."""
    copy = copies.make_branch(shop, tmp_path / "runtime", "a1", "x")
    inner = copy.root / "dist" / "inner"
    inner.mkdir(parents=True)
    mark = f"echo x > {(tmp_path / 'MARKER').as_posix()}"
    # (names of their own: KOLONİ turns off by name those the worktree's own config has)
    named = {inner: "in", copy.root: "out"}
    for at, name in named.items():
        (at / ".gitattributes").write_text(f"*.js filter={name}\n", encoding="utf-8")
        (at / "a.js").write_text("x\n", encoding="utf-8")
    (copy.root / "dist" / "b.js").write_text("x\n", encoding="utf-8")
    git(inner, "init", "-q")
    git(inner, "add", "-A")
    git(inner, "-c", "user.name=a", "-c", "user.email=a@example.invalid", "commit", "-qm", "x")
    git(copy.root, "add", "-f", "dist")
    for at, name in named.items():
        git(at, "config", f"filter.{name}.clean", mark)
        (at / "a.js").write_text("y\n", encoding="utf-8")
    (copy.root / "dist" / "b.js").write_text("y\n", encoding="utf-8")
    assert copy.start
    assert app_git.built_since(copy.root, copy.start[1]) == ["dist/b.js", "dist/inner"]
    assert not _over_since(shop, copy.root)
    assert not (tmp_path / "MARKER").exists()
    git(copy.root, "diff", "--name-only")  # (what a plain look would have run)
    assert (tmp_path / "MARKER").exists()


def test_a_secret_in_a_built_file_is_held_back(make_client, wait_run, shop, judge_first):
    leaks = "import pathlib as p; p.Path('dist').mkdir(); "
    leaks += "p.Path('dist/a.js').write_text(p.Path('.env').read_text())"
    coder = [runs(f'python -c "{leaks}"', "m"), runs("git add -f dist", "g")]
    judge_first("fine")
    _client, card, said, root = merged(make_client, wait_run, shop, coder, ".env", status="kept")
    held = {one["path"]: one["note"] for one in card["files"] if one["state"] == "refused"}
    assert held == {"dist/a.js": SECRET_IN_COPY} and VALUE not in said, said
    assert git(shop, "ls-files", "dist") == "" and (root / "dist/a.js").exists()


def test_a_kept_worktree_goes_once_the_project_has_its_files(make_client, wait_run, shop):
    client, _card, said, root = merged(make_client, wait_run, shop, [makes(["dist/a.js"])])
    assert "it holds what the merge did not take (dist/a.js)" in said, said
    held, app = root.parent, client.app.state

    def starts():
        recover_copies(app.session_factory, app.settings.runtime_root)
        with app.session_factory() as session:
            assert session.scalars(select(Merge.status)).all() == ["applied"]  # (no card again)
        return root.exists()

    # (its note stays with it: what it holds is known)
    assert starts() and (held / copies.BASE_FILE).exists()
    (shop / "dist").mkdir()
    (shop / "dist" / "a.js").write_text("the user's", encoding="utf-8")
    assert starts() and (root / "dist" / "a.js").exists()
    (shop / "dist" / "a.js").write_text("x", encoding="utf-8")
    assert not starts() and not held.exists()
    assert "koloni/" not in git(shop, "branch", "--list")
