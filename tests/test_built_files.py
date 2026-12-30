"""What an agent's git has in a folder no copy holds (`dist`, `build`: `copies.BUILT`) goes in with
its work (K315): `git add -f` said that it is work. What git ignores of it holds nothing back
(K325), and a repository inside its worktree runs nothing (K323).

Whole turns on the scripted model, on real git."""

import pytest
from sqlalchemy import select

from app import git as app_git
from app.agent import recover_copies, waiting
from app.agent.words import SECRET_IN_COPY
from app.db.models import Conversation, now
from app.workspace import copies
from tests.judged_helpers import judge_first  # noqa: F401  (a fixture)
from tests.test_bring_files import (
    VALUE,
    does,
    makes,
    none_known,  # noqa: F401  (a fixture)
    opens,
    ran,
    rules,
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


@pytest.mark.parametrize("deleted", ["project", "chat"])
def test_a_kept_worktree_outlives_its_project_and_its_chat(make_client, wait_run, shop, deleted):
    client, _card, said, root = merged(make_client, wait_run, shop, [makes(["dist/a.js"])])
    assert f"kept in {root}: it holds what the merge did not take (dist/a.js)" in said, said
    if deleted == "project":
        (one,) = client.get("/api/projects").json()
        assert client.delete(f"/api/projects/{one['id']}").status_code < 300
    else:
        with client.app.state.session_factory() as session:
            chat = session.scalars(select(Conversation)).one()
            chat.archived_at, cid = now(), chat.id
            session.commit()
        gone = client.post("/api/conversations/delete", json={"ids": [cid]})
        assert gone.status_code < 300, gone.text
        recover_copies(client.app.state.session_factory, client.app.state.settings.runtime_root)
    assert (root / "dist" / "a.js").read_text(encoding="utf-8") == "x"


def test_a_rebuilt_tracked_folder_goes_in_whole(make_client, wait_run, shop):
    """Its new names too, which nobody added: without them its page is broken (Vite's folders).
    Only beside a file git had that the build changed or took away - not all below a `dist` or
    `build` git has one file of -, nor one git ignores, a dependency's or a cache."""
    (shop / "web" / "dist" / "assets").mkdir(parents=True)
    (shop / "web" / "dist" / "index.html").write_text("app.111.js", encoding="utf-8")
    (shop / "web" / "dist" / "assets" / "app.111.js").write_text("old", encoding="utf-8")
    (shop / "build").mkdir()
    (shop / "build" / "make.py").write_text("pass", encoding="utf-8")
    (shop / ".gitignore").write_text(".env\n*.map\n", encoding="utf-8")
    git(shop, "add", "-A")
    git(shop, "commit", "-qm", "dist")
    build = "import pathlib as p; d = p.Path('web/dist'); (d / 'assets/app.111.js').unlink(); "
    build += "(d / 'index.html').write_text('app.222.js')"
    new, js = ["assets/app.222.js", "assets/app.222.js.map", "node_modules/x/y.js"], "web/dist/"
    stay = ["build/huge.bin", "build/tmp/junk.log", "web/dist/.vite/deps.json"]
    coder = [runs(f'python -c "{build}"', "b"), makes([*(js + one for one in new), *stay])]
    # (one added by force says nothing of what is beside it)
    coder += [makes(["dist/a.js", "dist/b.js"], "n"), runs("git add -f dist/a.js", "g")]
    _client, _card, said, root = merged(make_client, wait_run, shop, coder)
    assert git(shop, "ls-files", "web", "build", "dist").split() == [
        "build/make.py",
        "dist/a.js",
        "web/dist/assets/app.222.js",
        "web/dist/index.html",
    ], said
    assert (shop / "web/dist/index.html").read_text(encoding="utf-8") == "app.222.js"
    assert (shop / "web/dist/assets/app.222.js").exists() and not (shop / "build/tmp").exists()
    assert "worktree is kept" in said and all((root / one).exists() for one in stay), said


def test_what_git_ignores_keeps_no_worktree(make_client, wait_run, shop):
    rules(shop, "target/", "__pycache__/", ".pytest_cache/")
    coder = [makes(["target/a.exe", "__pycache__/x.pyc", ".pytest_cache/v"])]
    _client, card, said, root = merged(make_client, wait_run, shop, coder)
    assert not root.exists() and card["commit"]["notes"] is None and "is kept" not in said, said


def test_edits_in_a_repository_inside_outlive_the_merge(make_client, wait_run, shop):
    """A submodule set up in the worktree is one entry to git, and what is edited in it is in no
    commit: KOLONİ's own fails on it, and the user puts in what the agent committed."""
    head = git(shop, "rev-parse", "HEAD").strip()
    git(shop, "update-index", "--add", "--cacheinfo", f"160000,{head},sub")
    git(shop, "commit", "-qm", "sub")
    write = "import pathlib as p; p.Path('sub/lines.txt').write_text('edited')"
    coder = [step(edit("two", "TWO-agent")), runs("git commit -qam mine", "m")]
    coder += [runs("git clone -q . sub", "c"), runs(f"git -C sub checkout -q {head}", "h")]
    coder += [runs(f'python -c "{write}"', "w"), text("Done.")]
    client, cid, _run = ran(make_client, wait_run, shop, coder, lead=[opens(), text("done")])
    (card,) = client.get(f"/api/conversations/{cid}").json()["merges"]
    root = tree(client)[0]
    assert waiting._unsaved_names(root) == ["sub"] and app_git.unsaved(root) is None
    done = client.post(f"/api/merges/{card['id']}/approve")
    assert done.status_code == 200, done.text
    assert "TWO-agent" in git(shop, "show", "HEAD:lines.txt")
    (card,) = client.get(f"/api/conversations/{cid}").json()["merges"]
    assert (root / "sub" / "lines.txt").read_text(encoding="utf-8") == "edited"
    note = f"kept in {root}: it holds what the merge did not take (sub)"
    assert card["status"] == "applied" and note in card["commit"]["notes"][-1], card["commit"]


@pytest.mark.parametrize("own", ["ignored", "committed"])
def test_an_ignored_file_the_project_has_too_holds_nothing(make_client, wait_run, shop, own):
    """K325: a project built once, and its agent's own build of it: git ignores both, so nothing is
    written over. One its agent committed by force would be: held, as before."""
    (shop / ".gitignore").write_text(".env\ntarget/\n", encoding="utf-8")
    git(shop, "commit", "-qam", "rules")
    exe = "target/debug/link-shortener.exe"
    (shop / exe).parent.mkdir(parents=True)
    (shop / exe).write_text("the user's", encoding="utf-8")
    coder = [makes([exe])]
    if own == "committed":
        coder += [runs(f"git add -f {exe}", "g"), runs("git commit -qm built", "c")]
    status = "applied" if own == "ignored" else "kept"
    _client, card, said, _root = merged(make_client, wait_run, shop, coder, status=status)
    if own == "committed":
        assert "the project's own file there" in said and exe in said, said
    else:
        assert [one["path"] for one in card["files"]] == ["lines.txt"], said
        assert "TWO-agent" in (shop / "lines.txt").read_text()
        assert said.startswith("MERGED ") and "worktree is kept" not in said, said
    assert (shop / exe).read_text(encoding="utf-8") == "the user's"


LOOKS = {
    "unsaved": lambda copy, _hooks: waiting._unsaved_names(copy.root),
    "merge_in": lambda copy, hooks: app_git.merge_in(copy.root, copy.branch, "main", hooks),
    "commit": lambda copy, hooks: app_git.commit_branch(
        copy.root, copy.branch, ["lines.txt", "sub"], "m", hooks
    ),
}


@pytest.mark.parametrize("look", LOOKS)
def test_a_repository_inside_runs_nothing_and_counts_as_unsaved(tmp_path, shop, look):
    """K323: git's status of a repository inside runs the filter its own config names."""
    copy = copies.make_branch(shop, tmp_path / "runtime", "a1", "x")
    inner, mark = copy.root / "sub", tmp_path / "MARKER"
    inner.mkdir()
    who = ("-c", "user.name=a", "-c", "user.email=a@example.invalid")
    (inner / ".gitattributes").write_text("*.js filter=in\n", encoding="utf-8")
    (inner / "a.js").write_text("x\n", encoding="utf-8")
    git(inner, "init", "-q")
    git(inner, "add", "-A")
    git(inner, *who, "commit", "-qm", "x")
    git(copy.root, "add", "sub")
    git(copy.root, *who, "commit", "-qm", "sub")
    git(inner, "config", "filter.in.clean", f"echo x > {mark.as_posix()}")
    (inner / "a.js").write_text("y\n", encoding="utf-8")  # (of the same size)
    (copy.root / "lines.txt").write_text("mine\n", encoding="utf-8") if look == "commit" else None
    LOOKS[look](copy, tmp_path / "no-hooks")
    assert not mark.exists()
    # (its edit is in no commit: a discard keeps the folder)
    assert waiting._unsaved_names(copy.root) == ["sub"] and not mark.exists()
    git(copy.root, "status")  # (what a plain look would have run)
    assert mark.exists()


def test_a_submodule_nobody_set_up_is_nothing_unsaved(tmp_path, shop):
    head = git(shop, "rev-parse", "HEAD")
    git(shop, "update-index", "--add", "--cacheinfo", f"160000,{head},sub")
    git(shop, "commit", "-qm", "sub")
    copy = copies.make_branch(shop, tmp_path / "runtime", "a1", "x")
    assert waiting._unsaved_names(copy.root) == []
