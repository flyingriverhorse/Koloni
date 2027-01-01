"""Working folders for sub-agents that are a CLI with tools of its own (slice 19c, completed):
native Claude Code and native Codex opened with spawn_agent are started in their own branch's
worktree (K3a: in a git project, as the app runs), what they change is found there, and it waits
on their card for the Orchestrator's take_in or the user's Merge - like any other sub-agent's.
The lead stays in the project. Native agy too (slice 20b), tried with its stand-in only. What
pins a plain copy's own layout ("git does not work in the copy", its folder) is in
the parked old-order tests (deleted, K3b-2).

Whole turns, with the stand-ins for the CLIs.
"""

import json
import os
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.agent.approvals_mixin import HELD_NOW, _kept_from_a_copy, _searched
from app.config import REPO_ROOT, load_settings
from app.llm.model_agy import SKIP_PERMISSIONS as SKIP
from app.llm.model_agy import AgyClient
from app.llm.model_native import ClaudeNativeClient, CodexNativeClient, CopilotNativeClient
from app.told.sub_agents import ALONGSIDE, ASKED_OUTSIDE, GIT_IN_WORKTREE, GIT_UNREAD, linked_words
from app.workspace import HARD_LINK, NUL_IN_PATH, copies
from tests.conftest import Gate, scaled
from tests.test_agy_agent import agy_app  # noqa: F401  (a fixture)
from tests.test_chat_flow import text
from tests.test_claim_scenarios import agent, git_project
from tests.test_claims import edit
from tests.test_claude_native import claude_app, hello, hooked, reasons  # noqa: F401  (a fixture)
from tests.test_copy_runner import taken, tree_of, worktrees
from tests.test_copy_scenarios import files
from tests.test_native_agent import native_app  # noqa: F401  (a fixture)
from tests.test_parallel import until
from tests.test_spawn import call, reads_only, reported, role_id, spawn, step
from tests.test_take_in_scenarios import git as git_run

ORIGIN = "http://127.0.0.1:8790"


# Tests of what holds between agents in the project itself: their project has no git.
IN_THE_PROJECT = {
    "test_with_no_git_a_native_claudes_write_of_a_file_another_agent_holds_is_told_at_once"
}


@pytest.fixture
def project_dir(project_dir, monkeypatch, request):
    """K3a, as the app runs: the project a git repository of one commit (node_modules/ ignored, as
    a project has it: a worktree links it in) - a native CLI sub-agent the Orchestrator opens works
    on a branch of its own, in a worktree, and its work waits on its card for a take_in or the
    user's Merge. Where git holds none it works in the project itself (`IN_THE_PROJECT`)."""
    if request.node.originalname in IN_THE_PROJECT:
        return project_dir
    return git_project(project_dir, monkeypatch, ignore="node_modules/\n")


# Claude Code names its files by absolute paths: "CWD" is the folder it was started in.
WRITE = {
    "tool": "Write",
    "result": "File updated",
    "input": {"file_path": "CWD/hello.py", "content": "print('hello')\n"},
    "write": ["hello.py", "print('hello')\n"],
}
LEAD = [spawn("Coder", "Change the greeting"), text("The coder did it.")]


def begin(client, project_dir, provider, mode="full_auto", lead=None):
    """A turn whose lead (the scripted model, or `lead`) opens a Coder that is the CLI."""
    client.headers["Origin"] = ORIGIN
    client.patch(f"/api/roles/{role_id(client, 'Coder')}", json={"provider_id": provider["id"]})
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    assert (
        client.patch(
            f"/api/conversations/{cid}",
            json={
                "permission_mode": mode,
                "provider_id": lead["id"] if lead else None,
            },
        ).status_code
        == 200
    )
    run = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"}).json()["run"]
    return cid, run["id"]


def changes(snap):
    return [(c["path"], c["status"], c["origin"]) for c in snap["file_changes"]]


def copies_left(settings_env):
    # (K-koloni-alan: wherever they were made - a project with no git has them in its .koloni/)
    held = copies.folders(load_settings(settings_env).runtime_root)
    return [one for place in held if place.is_dir() for one in place.iterdir()]


# --- Claude Code --------------------------------------------------------------------------


def test_a_native_claude_sub_agent_works_in_its_worktree_and_its_changes_wait_for_a_merge(
    claude_app,
    wait_run,
    project_dir,
    settings_env,  # noqa: F811
):
    (project_dir / "node_modules" / "pkg").mkdir(parents=True)
    (project_dir / "node_modules" / "pkg" / "index.js").write_text("dep", encoding="utf-8")
    client, provider, default = claude_app(
        [{"say": "I will fix it."}, WRITE, {"say": "Fixed."}], default_steps=LEAD
    )
    cid, run_id = begin(client, project_dir, provider)
    snap = wait_run(client, cid, run_id, timeout=20)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    coder = agent(snap, "Coder")
    assert coder["copy"]["state"] == "own" and agent(snap, "Lead")["copy"] is None
    seen = claude_app.record()
    # started in its branch's worktree - not in the project
    tree = tree_of(client, snap)
    assert Path(seen["cwd"]) == tree and worktrees(project_dir) == [tree.parent]
    # git there looks no higher than its worktrees' folder, runs no hook of the repository (its
    # hooks folder an empty one beside the tree), and it is told git works on its branch
    assert seen["git_ceiling"] == str(tree.parent.parent)
    assert f"'core.hooksPath={tree.parent / copies.NO_HOOKS}'" in seen["git_config"]
    assert GIT_IN_WORKTREE.format(branch=coder["copy"]["on_branch"]) + GIT_UNREAD in seen["stdin"]
    assert ALONGSIDE + ASKED_OUTSIDE in seen["stdin"]
    argv = seen["argv"]
    # the folders the worktree shares with the project, by where they really are
    assert [argv[i + 1] for i, a in enumerate(argv) if a == "--add-dir"] == [
        str((project_dir / "node_modules").resolve())
    ]
    assert f'The project folder is "{tree}"' in seen["stdin"]
    # The project's files are its copy's. Nothing shuts a place outside: "keep every path you read
    # or write inside it" stopped writes the user had asked for (live, 22 Dec 2026).
    assert "the project's files are the ones in it: read and write those there" in seen["stdin"]
    assert "inside it" not in seen["stdin"].split("\n\n{")[0]
    assert "your own branch's worktree" in seen["stdin"]
    assert linked_words(True, True) in seen["stdin"]
    # the write in the worktree is no limit of KOLONİ's, nobody having been asked
    assert hooked(claude_app) == [None] and seen["asked"] == []
    # its work waits on its card: nothing of it in the project yet
    assert hello(project_dir) == "print('hi')\n"
    assert changes(snap) == [("hello.py", "in_copy", "cli")]
    assert snap["file_changes"][0]["agent_id"] == coder["id"]
    assert [m["status"] for m in snap["merges"]] == ["kept"] and snap["claims"] == []
    assert reported(default.calls[1][-1]["content"]).startswith("Coder finished.\n\nFixed.")
    assert taken(client, cid)["status"] == "applied"  # (the user's Merge)
    snap = client.get(f"/api/conversations/{cid}").json()
    assert hello(project_dir) == "print('hello')\n"
    assert changes(snap) == [("hello.py", "merged", "cli")]
    assert worktrees(project_dir) == []


def test_a_native_sub_agent_reads_the_plan_in_the_project_and_nothing_of_kolonis_own(
    claude_app,
    wait_run,
    project_dir,  # noqa: F811
):
    """Spec and plan (0.2.2): the plan is the project's, not in the branch - read by its full path,
    never written there; KOLONİ's own folders beside it, and a way back out of it, stay shut."""
    for name in ("plans/a.md", "specs/.env", "copies/x/a.txt", "browser/profile-a/x"):
        (project_dir / ".koloni" / name).parent.mkdir(parents=True, exist_ok=True)
        (project_dir / ".koloni" / name).write_text("1. Do it.", encoding="utf-8")

    def read(path):
        return {"tool": "Read", "input": {"file_path": f"PROJECT/{path}"}}

    plan = "PROJECT/.koloni/plans/a.md"
    client, provider, _ = claude_app(
        [
            read(".koloni/plans/a.md"),
            {"tool": "Grep", "input": {"pattern": "Do", "path": "PROJECT/.koloni/plans"}},
            {"tool": "Write", "input": {"file_path": plan, "content": "x"}, "write": [plan, "x"]},
            read(".koloni/plans/../../hello.py"),
            read(".koloni/plans/../copies/x/a.txt"),
            read(".koloni/browser/profile-a/x"),
            read(".koloni/specs/.env"),
            read(".koloni"),
            {"say": "Read it."},
        ],
        default_steps=LEAD,
    )
    cid, run_id = begin(client, project_dir, provider)
    snap = wait_run(client, cid, run_id, timeout=20)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert hooked(claude_app) == [None, None, *["deny"] * 6]
    assert (project_dir / ".koloni" / "plans" / "a.md").read_text(encoding="utf-8") == "1. Do it."


def test_what_a_native_sub_agent_asks_for_outside_its_copy_is_refused(
    claude_app,
    wait_run,
    project_dir,
    settings_env,  # noqa: F811
):
    (project_dir / "node_modules" / "pkg").mkdir(parents=True)
    (project_dir / "node_modules" / "pkg" / "index.js").write_text("dep", encoding="utf-8")
    outside = {"file_path": "PROJECT/hello.py", "content": "print('straight in')\n"}

    def write(path):
        return {"tool": "Write", "input": {"file_path": path, "content": "x"}, "write": [path, "x"]}

    client, provider, _ = claude_app(
        [
            {
                "tool": "Write",
                "input": outside,
                "write": ["PROJECT/hello.py", "print('straight in')\n"],
            },
            {"tool": "Read", "input": {"file_path": "PROJECT/hello.py"}},
            {"tool": "Read", "input": {"file_path": "PROJECT/node_modules/pkg/index.js"}},
            write("CWD/dist/out.js"),
            write("CWD/node_modules/pkg/evil.js"),
            {"say": "I could not."},
        ],
        default_steps=LEAD,
    )
    cid, run_id = begin(client, project_dir, provider)
    snap = wait_run(client, cid, run_id, timeout=20)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert agent(snap, "Coder")["copy"]["state"] == "own"  # (in its branch's worktree)
    # (the third: read through to the project's own)
    assert hooked(claude_app) == ["deny", "deny", None, "deny", "deny"]
    wrote, read, left_out, linked = reasons(claude_app)
    assert "outside your working copy" in wrote and "outside your working copy" in read
    assert "not part of a working copy" in left_out and "shares with the project" in linked
    assert hello(project_dir) == "print('hi')\n" and snap["file_changes"] == []
    assert not (project_dir / "node_modules" / "pkg" / "evil.js").exists()
    assert not (project_dir / "dist").exists() and snap["merges"] == []
    denied = [t["name"] for t in snap["tool_calls"] if t["status"] == "denied"]
    assert denied == ["edit_file", "claude__Read", "edit_file", "edit_file"]


def test_what_a_native_sub_agents_file_tool_may_write_outside_the_project(
    claude_app,
    wait_run,
    project_dir,
    settings_env,  # noqa: F811
    tmp_path,
    monkeypatch,
):
    """0.2.1: only the project itself is kept from it there, by any name or link, with what
    KOLONİ's own file tools never open - its data and code, other agents' worktrees, secrets.
    Elsewhere it writes as the Orchestrator does, on record by its full path."""
    home = tmp_path / "home"
    away = tmp_path / "away"
    (home / ".ssh").mkdir(parents=True)
    (away / "other" / ".koloni" / "worktrees" / "x" / "tree").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(project_dir), str(away / "link"))
    else:
        (away / "link").symlink_to(project_dir, target_is_directory=True)
    os.link(project_dir / "hello.py", away / "hard.py")
    runtime = load_settings(settings_env).runtime_root
    projects, never_opened = "outside your working copy", "is never opened"
    refused = {
        "PROJECT/new.py": projects,
        str(away / "link" / "new.py"): projects,
        str(away / ".." / project_dir.name / "new.py"): projects,
        "CWD/../../sibling/tree/new.py": projects,  # (another agent's worktree)
        "PROJECT/.koloni/rules.md": projects,
        "PROJECT/.git/hooks/pre-commit": projects,
        # (another project's agent's)
        str(
            away / "other" / ".koloni" / "worktrees" / "x" / "tree" / "new.py"
        ): "one of KOLONİ's working copies",
        str(runtime / "data" / "new.txt"): never_opened,
        str(REPO_ROOT / "app" / "zz_new.py"): never_opened,
        str(home / ".ssh" / "config"): never_opened,
        "~/.ssh/config": never_opened,
        str(home / ".claude" / "settings.json"): never_opened,
        str(away / ".env"): "it is a secret",
        str(away / "hard.py"): HARD_LINK,
        "//host/share/new.txt": never_opened,
        str(away / "nul\0.txt"): NUL_IN_PATH,
    }
    if sys.platform != "linux":  # (a disk with no case: the project by another one)
        refused[str(project_dir).swapcase() + "/new.py"] = projects
    client, provider, _ = claude_app(
        [
            *({"tool": "Write", "input": {"file_path": one, "content": "x"}} for one in refused),
            {
                "tool": "Write",
                "input": {"file_path": str(away / "note.txt"), "content": "asked for\n"},
                "write": [str(away / "note.txt"), "asked for\n"],
            },
            {"say": "Done."},
        ],
        default_steps=LEAD,
    )
    cid, run_id = begin(client, project_dir, provider)
    snap = wait_run(client, cid, run_id, timeout=60)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert agent(snap, "Coder")["copy"]["state"] == "own"  # (in its branch's worktree)
    went = hooked(claude_app)
    assert went == ["deny"] * len(refused) + [None]
    said = zip(refused.items(), reasons(claude_app), strict=True)
    assert [(one, told) for (one, why), told in said if why not in told] == []
    (change,) = snap["file_changes"]
    note = str((away / "note.txt").resolve())
    assert (change["path"], change["status"], change["origin"]) == (note, "applied", "cli")
    assert snap["merges"] == []


def test_a_native_sub_agents_file_tools_read_outside_the_project_but_not_the_project(
    claude_app,
    wait_run,
    project_dir,
    settings_env,  # noqa: F811
    tmp_path,
    monkeypatch,
):
    """As the Orchestrator's do, so that it can edit a file there (Claude Code reads it first): the
    project itself, a folder that holds it, KOLONİ's own places and secrets stay closed."""
    home, away = tmp_path / "home", tmp_path / "away"
    (home / ".ssh").mkdir(parents=True)
    away.mkdir()
    (away / "note.txt").write_text("one\n", encoding="utf-8")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    runtime = load_settings(settings_env).runtime_root
    projects, never_opened = "outside your working copy", "is never opened"
    above = project_dir.parent.as_posix()
    refused = [
        ("Read", {"file_path": "PROJECT/hello.py"}, projects),
        ("Read", {"file_path": "CWD/../../sibling/tree/hello.py"}, projects),
        # (the folder that holds the project, and here a home too)
        ("Grep", {"pattern": "x", "path": above}, "KOLONİ never opens"),
        ("Glob", {"pattern": f"{above}/{project_dir.name[:-1]}*/**"}, "KOLONİ never opens"),
        ("Glob", {"path": str(away), "pattern": "PROJECT/**"}, projects),
        ("Read", {"file_path": str(runtime / "data" / "koloni.db")}, never_opened),
        ("Read", {"file_path": str(home / ".ssh" / "config")}, never_opened),
        ("Read", {"file_path": str(away / ".env")}, "it is a secret"),
    ]
    note = str(away / "note.txt")
    client, provider, _ = claude_app(
        [
            *({"tool": tool, "input": given} for tool, given, _why in refused),
            {"tool": "Read", "input": {"file_path": note}},
            {"tool": "Grep", "input": {"pattern": "one", "path": str(away)}},
            {"tool": "Glob", "input": {"pattern": f"{away.as_posix()}/no*.txt"}},
            {
                "tool": "Edit",
                "input": {"file_path": note, "old_string": "one", "new_string": "two"},
                "write": [note, "two\n"],
            },
            {"say": "Done."},
        ],
        default_steps=LEAD,
    )
    cid, run_id = begin(client, project_dir, provider)
    snap = wait_run(client, cid, run_id, timeout=60)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert agent(snap, "Coder")["copy"]["state"] == "own"  # (in its branch's worktree)
    assert hooked(claude_app) == ["deny"] * len(refused) + [None] * 4, reasons(claude_app)
    said = zip(refused, reasons(claude_app), strict=True)
    assert [(given, told) for (_tool, given, why), told in said if why not in told] == []
    (change,) = snap["file_changes"]
    assert (change["path"], change["status"]) == (str(Path(note).resolve()), "applied")


def test_a_native_sub_agent_reads_what_git_ignores_in_the_project(
    claude_app,
    wait_run,
    project_dir,
    settings_env,  # noqa: F811
):
    """Of one file its copy left out (1 Jan 2027, live: a Tester was refused the list it had to
    check); a file the copy has, a secret, a search, a write, a folder and another
    agent's tree there stay closed."""
    (project_dir / ".gitignore").write_text("members.txt\n.env\nout/\n.koloni/\n", encoding="utf-8")
    (project_dir / "members.txt").write_text("Ann\n", encoding="utf-8")
    (project_dir / ".env").write_text("A=1\n", encoding="utf-8")
    (other := project_dir / ".koloni" / "worktrees" / "a" / "x" / "tree").mkdir(parents=True)
    (other / "w.py").write_text("x = 1\n", encoding="utf-8")
    (project_dir / "out").mkdir()
    (project_dir / "out" / "list.txt").write_text("Ann\n", encoding="utf-8")
    at = project_dir.as_posix()
    client, provider, _ = claude_app(
        [
            {"tool": "Read", "input": {"file_path": f"{at}/members.txt"}},
            {"tool": "Read", "input": {"file_path": f"{at}/out/list.txt"}},
            {"tool": "Read", "input": {"file_path": f"{at}/hello.py"}},
            {"tool": "Read", "input": {"file_path": f"{at}/out"}},
            {"tool": "Read", "input": {"file_path": f"{at}/.koloni/worktrees/a/x/tree/w.py"}},
            {"tool": "Read", "input": {"file_path": f"{at}/.env"}},
            {"tool": "Grep", "input": {"pattern": "Ann", "path": f"{at}/members.txt"}},
            {"tool": "Write", "input": {"file_path": f"{at}/members.txt", "content": "x"}},
            {"say": "Done."},
        ],
        default_steps=LEAD,
    )
    cid, run_id = begin(client, project_dir, provider)
    snap = wait_run(client, cid, run_id, timeout=60)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert agent(snap, "Coder")["copy"]["state"] == "own"  # (in its branch's worktree)
    assert hooked(claude_app) == [None, None] + ["deny"] * 6, reasons(claude_app)
    assert (project_dir / "members.txt").read_text(encoding="utf-8") == "Ann\n"


def test_a_folder_that_holds_the_project_is_kept_from_a_copy_as_the_project_is(tmp_path):
    copy = SimpleNamespace(project=tmp_path / "all" / "proj", root=tmp_path / "copy")
    kept = {
        at: bool(_kept_from_a_copy(at, tmp_path / at, copy))  # type: ignore[arg-type]
        for at in ("all", "all/proj", "all/proj/a.py", "copy/a.py", "all/other.py", "else")
    }
    assert kept == {one: one not in ("all/other.py", "else") for one in kept}


def test_a_native_sub_agents_glob_whose_pattern_leaves_its_copy_is_refused(
    claude_app,
    wait_run,
    project_dir,
    settings_env,  # noqa: F811
):
    # (Its pattern is a path: `../..` or a full one lists names outside - KOLONİ's own, ~/.ssh.)
    client, provider, _ = claude_app(
        [
            {"tool": "Glob", "input": {"pattern": "../../../**"}},
            {"tool": "Glob", "input": {"pattern": f"{project_dir.parent.as_posix()}/**"}},
            {"tool": "Glob", "input": {"pattern": "**/*.py"}},
            {"say": "Done."},
        ],
        default_steps=LEAD,
    )
    cid, run_id = begin(client, project_dir, provider)
    snap = wait_run(client, cid, run_id, timeout=20)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert agent(snap, "Coder")["copy"]["state"] == "own"  # (in its branch's worktree)
    assert hooked(claude_app) == ["deny", "deny", None]
    own, above = reasons(claude_app)
    assert "outside your working copy" in own and "never opens" in above  # (it holds a home too)


@pytest.mark.parametrize("sep", ["/", "\\"])
@pytest.mark.parametrize(
    ("pattern", "reached"),
    [
        ("{P,Q}/**", {".", "P/", "Q/"}),
        ("{x,{P,Q}}/a*", {".", "x/", "P/", "Q/"}),
        ("src/{a,../../P}/*", {"src/", "src/a/", "src/../../P/"}),
        ("[.][.]/[.][.]/*", {".", "../../"}),
        ("[.]./*", {".", "../"}),
        ("*/../../P/*", {".", "../../"}),
        ("?a/b/../../../*", {".", "../../../"}),
        ("**/../P/*", {".", "../"}),  # (`**`: no folder, or any - so what holds it too)
        ("a/**/../../P/*", {"a/", "a/../../"}),
        ("*/./x//../../../P*", {".", "../../../"}),
        ("*/../b*.py", {".", "../"}),
        # what is ordinary looks where it always did
        ("**/*.py", {"."}),
        ("*.{ts,tsx}", {"."}),
        ("src/[a-z]*.py", {"src/"}),
        ("src/**/[!.]*.py", {"src/"}),
        ("[id]/page.tsx", {"."}),
        ("src/*/../b*.py", {"src/", "src/../"}),
        ("{src,tests}/**/*.{py,pyi}", {".", "src/", "tests/"}),
        ("app/[locale]/{a,b}/[[...slug]]/page.tsx", {"app/"}),
        ("src/{a,b}/*.ts", {"src/", "src/a/", "src/b/"}),  # (`\\{` on Windows: a folder's group)
    ],
)
def test_a_globs_places_are_all_those_its_pattern_can_reach(pattern, reached, sep):
    found = _searched("Glob", {"pattern": pattern.replace("/", sep)}, whole=True)
    # (`\\{` is read as an escaped brace too: that `..` is then one after a wildcard)
    either = {"src/../"} if sep == "\\" and pattern == "src/{a,../../P}/*" else set()
    assert {one.replace("\\", "/") for one in found} == reached | either


def test_a_glob_that_names_too_many_folders_is_refused_at_once():
    # (GitHub's Linux, 23 Dec 2026: 35 s, nearly all of it on the open brackets - and what is let
    # through is looked up on the disk a place at a time, 1-5 ms each: few of them, none endless)
    many = ["{a,b}" * 3000, "{a}" * 5000, "{" + "a," * 8000 + "}", "**/../" * 2600]
    many += ["{a,b}" * 6 + "/x" * 7900, "a/" * 8000 + "*", "a/*/../" * 2300]
    many += ["{" + ",".join(f"d{n}" for n in range(41)) + "}/*"]
    began = time.perf_counter()
    for pattern in many:
        with pytest.raises(ValueError, match="names too many folders: use fewer alternatives"):
            _searched("Glob", {"pattern": pattern})
    for pattern in (
        "*/" * 8000,
        "{" * 16_000,
        "[" * 16_000,
        "{" + "[" * 16_000,
        "{" + "[:" * 8000,
        "[a" * 8000,
        "\\{" * 8000,
        "**/{" + ",".join(f"src/a_module_of_some_name/f{n}.py" for n in range(150)) + "}",
    ):
        assert _searched("Glob", {"pattern": pattern}), pattern[:20]
    assert time.perf_counter() - began < scaled(1)
    # (as many folders whatever the project's own path is, whole or not)
    names = {"pattern": "{" + ",".join(f"d{n}" for n in range(38)) + "}/*", "path": "x" * 200}
    assert [len(_searched("Glob", names, whole=whole)) for whole in (True, False)] == [39, 39]


@pytest.mark.parametrize("brace", ["[}]", "[{]", "[!}]", "[]}]", "[[:alpha:]}]", "[\\]}]"])
def test_a_glob_with_a_brace_in_a_class_after_another_is_not_read_but_refused(brace):
    # (`{[}],<project>}/**`: is the first `}` the group's end? What it hides was let through.)
    with pytest.raises(ValueError, match="a brace in square brackets"):
        _searched("Glob", {"pattern": f"{{{brace},../../P}}/**"})


def test_a_glob_with_an_escaped_brace_is_read_either_way():
    for brace in ("\\}", "\\{"):
        assert "../../P/" in _searched("Glob", {"pattern": f"{{{brace},../../P}}/**"})
    for free in ("src/\\{id\\}/*.ts", "app/[...slug]/*.tsx", "app/[[...slug]]/page.tsx"):
        for one in _searched("Glob", {"pattern": free}, whole=True):
            assert one.startswith(("src/", "app/")) and ".." not in one


def test_a_native_sub_agents_glob_that_begins_with_a_wildcard_reads_no_name_of_the_project(
    claude_app,
    wait_run,
    project_dir,
    settings_env,  # noqa: F811
    tmp_path,
):
    inside = project_dir.as_posix()
    held = [
        f"{{{inside},{tmp_path.as_posix()}/else}}/**",
        "[.][.]/[.][.]/[.][.]/[.][.]/[.][.]/*",
        "*/../../../../../../*",
        "{a,b}" * 100,
        f"{{[}}],{inside}}}/**",
        f"{{\\}},{inside}}}/**",
    ]
    free = ["**/*.py", "*.{ts,tsx}", "src/[a-z]*.py", "{src,tests}/**/*.py"]
    client, provider, _ = claude_app(
        [
            *({"tool": "Glob", "input": {"pattern": one}} for one in (*held, *free)),
            {"say": "Done."},
        ],
        default_steps=LEAD,
    )
    cid, run_id = begin(client, project_dir, provider)
    snap = wait_run(client, cid, run_id, timeout=60)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert agent(snap, "Coder")["copy"]["state"] == "own"  # (in its branch's worktree)
    went = hooked(claude_app)
    assert went == ["deny"] * len(held) + [None] * len(free), reasons(claude_app)
    assert "use fewer alternatives" in reasons(claude_app)[3]


def test_a_folders_name_is_what_counts_for_what_a_native_sub_agent_may_write_in_its_copy(
    claude_app,
    wait_run,
    project_dir,
    settings_env,  # noqa: F811
):
    """Not whether a link is there: this project has no node_modules, and a file written
    under that name in the copy would be dropped without a word. A file named like such a
    folder is a file like any other; and Windows drops the dot at the end of `dist.`."""
    (project_dir / "build").write_text("old\n", encoding="utf-8")
    git_run(project_dir, "add", "build")
    git_run(project_dir, "commit", "-qm", "build")  # (the project's file, on its branch too)

    def write(path):
        return {"tool": "Write", "input": {"file_path": path, "content": "x"}, "write": [path, "x"]}

    client, provider, _ = claude_app(
        [
            write("CWD/node_modules/pkg/new.js"),
            write("CWD/sub/Venv/x.py"),
            write("CWD/dist./out.js"),
            write("CWD/build"),
            {"say": "Done."},
        ],
        default_steps=LEAD,
    )
    cid, run_id = begin(client, project_dir, provider)
    snap = wait_run(client, cid, run_id, timeout=20)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert hooked(claude_app) == ["deny", "deny", "deny", None]
    linked, deeper, dotted = reasons(claude_app)
    assert "shares with the project" in linked and "shares with the project" in deeper
    assert "not part of a working copy" in dotted
    assert agent(snap, "Coder")["copy"]["state"] == "own"  # (in its branch's worktree)
    assert changes(snap) == [("build", "in_copy", "cli")]
    assert taken(client, cid)["status"] == "applied"  # (the user's Merge)
    assert (project_dir / "build").read_text(encoding="utf-8") == "x"
    assert changes(client.get(f"/api/conversations/{cid}").json()) == [("build", "merged", "cli")]
    assert not (project_dir / "node_modules").exists() and not (project_dir / "dist").exists()


def test_a_native_sub_agent_that_may_only_read_gets_no_copy(
    claude_app,
    wait_run,
    project_dir,
    settings_env,  # noqa: F811
):
    """Nothing it does can change a file: there is nothing to take into the project."""
    client, provider, _ = claude_app(
        [{"tool": "Read", "input": {"file_path": "PROJECT/hello.py"}}, {"say": "Looks fine."}],
        default_steps=[spawn("Reader", "Look at the greeting"), text("It was read.")],
    )
    client.headers["Origin"] = ORIGIN
    assert (
        client.post(
            "/api/roles",
            json={
                "name": "Reader",
                "tools": ["read_file"],
                "provider_id": provider["id"],
            },
        ).status_code
        == 201
    )
    cid, run_id = begin(client, project_dir, provider)
    snap = wait_run(client, cid, run_id, timeout=20)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert agent(snap, "Reader")["copy"] is None and snap["merges"] == []
    assert claude_app.record()["cwd"] == str(project_dir)
    assert copies_left(settings_env) == [] and worktrees(project_dir) == []


def test_with_no_git_a_native_claudes_write_of_a_file_another_agent_holds_is_told_at_once(
    claude_app,
    wait_run,
    project_dir,
    settings_env,  # noqa: F811
):
    gate = Gate()
    client, provider, _ = claude_app(
        [WRITE, {"say": "Fixed."}],
        default_steps={
            "Lead": [
                edit("'hi'", "'one'"),
                gate.step(text("done")),
                spawn("Coder", "Change the greeting"),
                text("The coder did it."),
            ],
        },
    )
    client.headers["Origin"] = ORIGIN
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    first = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    client.patch(
        f"/api/conversations/{first}",
        json={  # (its Lead writes: slice 48 off)
            "permission_mode": "full_auto",
        },
    )
    one = client.post(f"/api/conversations/{first}/messages", json={"content": "go"}).json()["run"][
        "id"
    ]
    gate.wait_partial()  # the first lead holds hello.py
    client.patch(f"/api/roles/{role_id(client, 'Coder')}", json={"provider_id": provider["id"]})
    second = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    client.patch(
        f"/api/conversations/{second}",
        json={"permission_mode": "full_auto"},
    )
    other = client.post(f"/api/conversations/{second}/messages", json={"content": "go"}).json()[
        "run"
    ]["id"]
    snap = wait_run(client, second, other, timeout=20)
    # (no git here: it works in the project itself, where the Lead's claim holds the file - a Coder
    # on a branch writes in its worktree, and the two meet at the merge)
    assert agent(snap, "Coder")["copy"] == {"state": "no_branch"}
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    # (Claude Code is asked in its hook, whose own limit is not measured: past it the tool would run
    # all the same - told at once, never waited for)
    assert reasons(claude_app) == [HELD_NOW.format(path="hello.py")]
    assert hello(project_dir) == "print('one')\n"
    gate.release()
    wait_run(client, first, one)


def test_what_its_own_sub_agent_changes_goes_into_the_project_with_the_native_agents_changes(
    claude_app,
    wait_run,
    project_dir,
    settings_env,  # noqa: F811
):
    """Claude Code's own Agent tool runs in the same process, and so in the same copy. It
    is a tool call of the agent's, not an agent: there is no row to put a copy on."""
    inner = {
        "tool": "Write",
        "parent": "toolu_sub",
        "input": {"file_path": "CWD/sub.txt", "content": "by its helper\n"},
        "write": ["sub.txt", "by its helper\n"],
    }
    client, provider, _ = claude_app(
        [
            {
                "tool": "Agent",
                "id": "toolu_sub",
                "open": True,
                "input": {"description": "Help", "prompt": "write sub.txt"},
            },
            {"say": "On it.", "parent": "toolu_sub"},
            inner,
            {"result_for": "toolu_sub", "result": "Wrote it."},
            WRITE,
            {"say": "Done."},
        ],
        default_steps=LEAD,
    )
    cid, run_id = begin(client, project_dir, provider, mode="full_auto")
    # (Since slice 89b its Agent tool reaches KOLONİ through its hook: below Full auto it was a
    # card, gone with Auto-edit; at Full auto it goes unasked. Its branch then waits on its card,
    # as any agent's.)
    snap = wait_run(client, cid, run_id, timeout=20)
    assert [a["name"] for a in snap["agents"]] == ["Lead", "Coder"]
    assert agent(snap, "Coder")["copy"]["state"] == "own"  # (in its branch's worktree)
    coder = agent(snap, "Coder")["id"]
    assert [(c["path"], c["status"], c["agent_id"]) for c in snap["file_changes"]] == [
        ("sub.txt", "in_copy", coder),
        ("hello.py", "in_copy", coder),
    ]
    sub = next(t for t in snap["tool_calls"] if t["name"] == "claude__Agent")
    wrote = next(
        t for t in snap["tool_calls"] if t["id"] == snap["file_changes"][0]["tool_call_id"]
    )
    assert wrote["parent_call_id"] == sub["id"]
    (card,) = snap["merges"]
    assert card["status"] == "kept" and files(card) == {"hello.py": "ready", "sub.txt": "ready"}
    assert not (project_dir / "sub.txt").exists()
    assert files(taken(client, cid)) == {"hello.py": "applied", "sub.txt": "applied"}
    snap = client.get(f"/api/conversations/{cid}").json()
    assert [(c["path"], c["status"]) for c in snap["file_changes"]] == [
        ("sub.txt", "merged"),
        ("hello.py", "merged"),
    ]
    assert (project_dir / "sub.txt").read_text(encoding="utf-8") == "by its helper\n"
    assert hello(project_dir) == "print('hello')\n"


def test_stop_keeps_a_native_sub_agents_copy_for_the_user(
    claude_app,
    wait_run,
    project_dir,
    settings_env,  # noqa: F811
):
    """6 Nov: Stop keeps its half work behind a kept card - nothing of it in the project."""
    client, provider, _ = claude_app([WRITE, {"hang": True}], default_steps=LEAD)
    cid, run_id = begin(client, project_dir, provider)
    until(client, cid, lambda s: changes(s) == [("hello.py", "in_copy", "cli")], timeout=20)
    assert client.post(f"/api/runs/{run_id}/cancel").status_code == 202
    snap = wait_run(client, cid, run_id, timeout=20)
    assert snap["runs"][0]["status"] == "cancelled"
    assert agent(snap, "Coder")["copy"]["state"] == "own"  # (in its branch's worktree)
    (kept,) = snap["merges"]
    assert kept["status"] == "kept" and files(kept) == {"hello.py": "ready"}
    assert hello(project_dir) == "print('hi')\n"
    assert len(copies_left(settings_env)) == 1 and snap["claims"] == []
    assert client.post(f"/api/merges/{kept['id']}/approve").status_code == 200
    assert hello(project_dir) == "print('hello')\n" and copies_left(settings_env) == []


def test_a_native_lead_works_in_the_project_as_before(
    claude_app,
    wait_run,
    project_dir,
    settings_env,  # noqa: F811
):
    lead_write = {
        **WRITE,
        "input": {"file_path": "PROJECT/hello.py", "content": "print('hello')\n"},
    }
    client, provider, _ = claude_app([lead_write, {"say": "Fixed."}])
    client.headers["Origin"] = ORIGIN
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    client.patch(
        f"/api/conversations/{cid}",
        json={
            "permission_mode": "full_auto",
            "provider_id": provider["id"],
        },
    )
    run_id = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"}).json()[
        "run"
    ]["id"]
    snap = wait_run(client, cid, run_id, timeout=20)
    seen = claude_app.record()
    assert seen["cwd"] == str(project_dir) and "--add-dir" not in seen["argv"]
    assert seen["git_ceiling"] == os.environ.get("GIT_CEILING_DIRECTORIES")  # git works there
    assert seen["git_config"] == os.environ.get("GIT_CONFIG_PARAMETERS")  # (as the user's own)
    assert "copy of the project" not in seen["stdin"]
    assert agent(snap, "Lead")["copy"] is None and snap["merges"] == []
    assert changes(snap) == [("hello.py", "applied", "cli")]
    assert hello(project_dir) == "print('hello')\n" and copies_left(settings_env) == []


# --- Codex --------------------------------------------------------------------------------


def looking(snap):
    """Whether the CLI held at work (k-soru: a sub-agent's ask_user no longer holds it - its question
    goes to the Orchestrator, never to a card of the user's) said it is."""
    return any(m["content"] == "Looking." for m in snap["messages"])


def test_what_a_native_codex_sub_agent_changes_is_found_in_its_worktree_and_waits_for_a_merge(
    native_app,
    wait_run,
    project_dir,
    settings_env,  # noqa: F811
):
    (project_dir / "old.txt").write_text("old\n", encoding="utf-8")
    git_run(project_dir, "add", "old.txt")
    git_run(project_dir, "commit", "-qm", "old")
    client, provider, default = native_app(
        [
            {"write": "hello.py", "content": "print('hello')\n"},
            {"run": "make", "output": "ok\n", "touches": {"made.txt": "by a command\n"}},
            {"delete": "old.txt"},
            {"say": "Looking."},
            {"wait_for": str(project_dir.parent / "go")},  # (held at work till the test says go)
            {"say": "Changed the greeting."},
        ],
        default_steps=LEAD,
    )
    cid, run_id = begin(client, project_dir, provider)
    snap = until(client, cid, looking, timeout=20)
    # while it works: in its copy, and on record as there - nothing in the project yet
    assert sorted(changes(snap)) == [
        ("hello.py", "in_copy", "cli"),
        ("made.txt", "in_copy", "cli"),
        ("old.txt", "in_copy", "cli"),
    ]
    assert hello(project_dir) == "print('hi')\n" and (project_dir / "old.txt").is_file()
    assert not (project_dir / "made.txt").exists()
    coder = agent(snap, "Coder")
    assert coder["copy"]["state"] == "own"
    seen = native_app.record()
    tree = tree_of(client, snap)
    assert Path(seen["cwd"]) == tree and worktrees(project_dir) == [tree.parent]
    assert seen["thread"]["cwd"] == str(tree)
    assert "your own branch's worktree" in seen["stdin"]
    # git there looks no higher than its worktrees' folder, runs no hook of the repository (its
    # hooks folder an empty one beside the tree), and it is told git works on its branch
    assert seen["git_ceiling"] == str(tree.parent.parent)
    assert f"'core.hooksPath={tree.parent / copies.NO_HOOKS}'" in seen["git_config"]
    assert GIT_IN_WORKTREE.format(branch=coder["copy"]["on_branch"]) in seen["stdin"]
    (project_dir.parent / "go").write_text("", encoding="utf-8")
    snap = wait_run(client, cid, run_id, timeout=20)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    # its work waits on its card: still nothing in the project
    assert hello(project_dir) == "print('hi')\n" and (project_dir / "old.txt").is_file()
    assert [m["status"] for m in snap["merges"]] == ["kept"]
    assert reported(default.calls[-1][-1]["content"]).startswith(
        "Coder finished.\n\nLooking.\n\nChanged the greeting."
    )
    assert taken(client, cid)["status"] == "applied"  # (the user's Merge)
    snap = client.get(f"/api/conversations/{cid}").json()
    assert hello(project_dir) == "print('hello')\n"
    assert (project_dir / "made.txt").read_text(encoding="utf-8") == "by a command\n"
    assert not (project_dir / "old.txt").exists()
    assert sorted(changes(snap)) == [
        ("hello.py", "merged", "cli"),
        ("made.txt", "merged", "cli"),
        ("old.txt", "merged", "cli"),
    ]
    assert all(c["agent_id"] == coder["id"] for c in snap["file_changes"])
    assert worktrees(project_dir) == []


def test_a_file_that_changed_in_the_project_meanwhile_is_in_the_way_of_a_native_sub_agent_too(
    native_app,
    wait_run,
    project_dir,
    settings_env,  # noqa: F811
):
    """The user's own change of a file its branch changes, not committed: the Merge refuses
    and says why; nothing written over it; Discard leaves it as it is."""
    client, provider, _ = native_app(
        [
            {"write": "hello.py", "content": "print('codex')\n"},
            {"say": "Looking."},
            {"wait_for": str(project_dir.parent / "go")},  # (held at work till the test says go)
            {"say": "Done."},
        ],
        default_steps=LEAD,
    )
    cid, run_id = begin(client, project_dir, provider)
    snap = until(client, cid, looking, timeout=20)
    assert agent(snap, "Coder")["copy"]["state"] == "own"  # (in its branch's worktree)
    (project_dir / "hello.py").write_text("print('the user')\n", encoding="utf-8")
    (project_dir.parent / "go").write_text("", encoding="utf-8")
    snap = wait_run(client, cid, run_id, timeout=20)
    (card,) = snap["merges"]
    assert card["status"] == "kept" and card["branch"]["dirty"] == ["hello.py"], card["branch"]
    went = client.post(f"/api/merges/{card['id']}/approve")
    assert went.status_code == 409 and "uncommitted changes are in the way" in went.text, went.text
    assert hello(project_dir) == "print('the user')\n"  # not written over unasked
    assert client.post(f"/api/merges/{card['id']}/reject").status_code == 200
    assert hello(project_dir) == "print('the user')\n" and worktrees(project_dir) == []


def test_in_a_project_too_big_to_copy_a_native_sub_agent_works_in_the_project_as_before(
    native_app,
    wait_run,
    project_dir,
    settings_env,
    monkeypatch,  # noqa: F811
):
    monkeypatch.setattr(copies, "MAX_FILES", 0)
    client, provider, _ = native_app(
        [{"write": "hello.py", "content": "print('hello')\n"}, {"say": "Done."}], default_steps=LEAD
    )
    cid, run_id = begin(client, project_dir, provider)
    snap = wait_run(client, cid, run_id, timeout=20)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert agent(snap, "Coder")["copy"] == {"state": "too_big"} and snap["merges"] == []
    seen = native_app.record()
    assert seen["cwd"] == str(project_dir)
    assert seen["thread"]["cwd"] == str(project_dir)
    assert "copy of the project" not in seen["stdin"]
    assert changes(snap) == [("hello.py", "applied", "cli")]
    assert hello(project_dir) == "print('hello')\n" and copies_left(settings_env) == []


def test_a_native_sub_agent_that_cannot_be_started_leaves_no_branch_nor_card(
    native_app,
    wait_run,
    project_dir,
    settings_env,
    tmp_path,  # noqa: F811
):
    """A skill of the user's that cannot be switched off: Codex is not started, and nothing of
    its branch is left. (Its worktree is made before it starts, then goes: whether that may be
    is not decided - findings3b; the plain copy's "not copied for nothing" stays in
    the parked old-order tests (deleted, K3b-2).)"""
    skill = tmp_path / "codex-home" / "skills" / "it's"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("---\nname: x\n---\n", encoding="utf-8")
    client, provider, default = native_app([{"say": "never"}], default_steps=LEAD)
    cid, run_id = begin(client, project_dir, provider)
    snap = wait_run(client, cid, run_id, timeout=20)
    coder = agent(snap, "Coder")
    assert coder["status"] == "failed" and "cannot be switched off" in coder["error"]
    assert snap["merges"] == [] and worktrees(project_dir) == []
    assert git_run(project_dir, "branch", "--list", "koloni/*") == ""
    assert not (tmp_path / "record.json").exists()
    # and a check of the provider says the same, rather than that all is well
    said = client.post(f"/api/providers/{provider['id']}/test").json()
    assert said["ok"] is False and "cannot be switched off" in said["error"]


def test_a_native_sub_agent_that_fails_leaves_a_card_with_what_it_had_changed(
    native_app,
    wait_run,
    project_dir,
    settings_env,  # noqa: F811
):
    client, provider, default = native_app(
        [{"write": "hello.py", "content": "print('half')\n"}, {"exit": 3, "stderr": "boom"}],
        default_steps=LEAD,
    )
    cid, run_id = begin(client, project_dir, provider)  # full auto: asked all the same
    # B-322: the lead hears at once, and the card waits for the user after the turn
    snap = wait_run(client, cid, run_id, timeout=20)
    assert agent(snap, "Coder")["status"] == "failed"
    assert agent(snap, "Coder")["copy"]["state"] == "own"  # (in its branch's worktree)
    assert snap["merges"][0]["status"] == "kept"
    assert files(snap["merges"][0]) == {"hello.py": "ready"}
    assert changes(snap) == [("hello.py", "in_copy", "cli")]
    assert hello(project_dir) == "print('hi')\n"
    told = default.calls[1][-1]["content"]
    assert told.startswith("Coder failed: Codex exited with code 3")
    assert 'wrote 1 ("hello.py")' in told and "\n\nWAITS: " in told  # (what waits for it)
    assert client.post(f"/api/merges/{snap['merges'][0]['id']}/approve").status_code == 200
    snap = client.get(f"/api/conversations/{cid}").json()
    assert hello(project_dir) == "print('half')\n"
    assert changes(snap) == [("hello.py", "merged", "cli")]
    assert worktrees(project_dir) == []


def test_an_agent_a_native_sub_agent_opens_works_in_its_copy_and_goes_in_with_it(
    native_app,
    wait_run,
    project_dir,
    settings_env,  # noqa: F811
):
    client, provider, _ = native_app(
        [
            {"koloni": "spawn_agent", "args": {"role": "Writer", "task": "make a file"}},
            {"write": "hello.py", "content": "print('hello')\n"},
            {"say": "Looking."},
            {"wait_for": str(project_dir.parent / "go")},  # (held at work till the test says go)
            {"say": "Done."},
        ],
        default_steps={
            "Lead": LEAD,
            "Writer": [
                step(call("write_file", {"path": "made.txt", "content": "new\n"})),
                text("made"),
            ],
        },
    )
    assert (
        client.post(
            "/api/roles",
            headers={"Origin": ORIGIN},
            json={"name": "Writer", "tools": ["read_file", "write_file"]},
        ).status_code
        == 201
    )
    cid, run_id = begin(client, project_dir, provider, "full_auto")
    snap = until(client, cid, looking, timeout=20)
    by = {a["id"]: a["name"] for a in snap["agents"]}
    # each change is its maker's, and both are in the one copy
    assert sorted(
        (c["path"], c["status"], c["origin"], by[c["agent_id"]]) for c in snap["file_changes"]
    ) == [("hello.py", "in_copy", "cli", "Coder"), ("made.txt", "in_copy", "koloni", "Writer")]
    assert agent(snap, "Writer")["copy"] == {"state": "parent"}
    assert agent(snap, "Coder")["copy"]["state"] == "own"  # (its branch's worktree)
    assert not (project_dir / "made.txt").exists() and len(worktrees(project_dir)) == 1
    (project_dir.parent / "go").write_text("", encoding="utf-8")
    snap = wait_run(client, cid, run_id, timeout=20)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert [m["status"] for m in snap["merges"]] == ["kept"]  # (one card: the Coder's branch)
    assert not (project_dir / "made.txt").exists()
    assert taken(client, cid)["status"] == "applied"  # (the user's Merge)
    snap = client.get(f"/api/conversations/{cid}").json()
    assert (project_dir / "made.txt").read_text(encoding="utf-8") == "new\n"
    assert hello(project_dir) == "print('hello')\n"
    assert sorted(changes(snap)) == [
        ("hello.py", "merged", "cli"),
        ("made.txt", "merged", "koloni"),
    ]
    assert worktrees(project_dir) == []


def test_a_native_lead_that_opens_a_native_sub_agent_stays_in_the_project(
    native_app,
    wait_run,
    project_dir,
    settings_env,  # noqa: F811
):
    # every agent is Codex with one script: each writes its own file, then opens a Coder
    # until the depth limit says no (the Lead, not waited on, reads its Coder's report after)
    client, provider, _ = native_app(
        [
            {"write": "hello.py", "content": "print('hello')\n"},
            {"koloni": "spawn_agent", "args": {"role": "Coder", "task": "go deeper"}},
            {"say": "Done."},
        ],
        later_script=[{"say": "Done."}],
        later_when="Message from Coder",
    )
    cid, run_id = begin(client, project_dir, provider, lead=provider)
    snap = wait_run(client, cid, run_id, timeout=60)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    # (its Coder goes on past the Lead's answer: its report wakes the Lead's next one)
    snap = until(
        client,
        cid,
        lambda s: (
            "Coder 2" in {a["name"] for a in s["agents"]}
            and all(a["status"] in ("completed", "failed") for a in s["agents"])
            and all(r["status"] not in ("running", "queued") for r in s["runs"])
        ),
        timeout=60,
    )
    assert {a["status"] for a in snap["agents"]} == {"completed"}, snap["agents"]
    by = {a["name"]: a for a in snap["agents"]}
    assert {name: (a["copy"] or {}).get("state") for name, a in by.items()} == {
        "Lead": None,
        "Coder": "own",
        "Coder 2": "parent",
    }, [(t["name"], t["status"], (t["result"] or "")[:300]) for t in snap["tool_calls"]]
    first = next(a for a in snap["agents"] if a["name"] == "Lead")  # (its first answer's)
    assert hello(project_dir) == "print('hello')\n" and copies_left(settings_env) == []
    # the lead's was written in the project; the others' had nothing left to change
    assert [(c["path"], c["status"], c["agent_id"]) for c in snap["file_changes"]] == [
        ("hello.py", "applied", first["id"])
    ]
    assert snap["merges"] == [] and worktrees(project_dir) == []  # (nothing waits)


def test_a_native_claude_is_opened_only_to_package_folders_and_kept_code_not_where_a_link_leads(
    claude_app,
    wait_run,
    project_dir,
    settings_env,  # noqa: F811
):
    """G4: with the project's `.venv` a link an agent made to `src`, that folder - the project's own
    code - was opened to a sub-agent's Claude Code."""
    (project_dir / "src").mkdir()
    copies._link(project_dir / ".venv", project_dir / "src")
    kept = project_dir / ".koloni" / "knowledge" / "t" / "code"
    trap = project_dir / ".koloni" / "knowledge" / "u"
    for folder in (project_dir / "node_modules", kept, trap):
        folder.mkdir(parents=True)
        (folder / "a.js").write_text("dep", encoding="utf-8")
    copies._link(trap / "code", project_dir / "src")
    # (a link to real packages is laid out so by hand, a worktree's: open)
    venv, packages = project_dir / "envs" / "py312", project_dir / "deps" / "node_modules"
    for folder in (venv, packages, project_dir / "web", project_dir / "old"):
        folder.mkdir(parents=True)
    (venv / "pyvenv.cfg").write_text("home = x", encoding="utf-8")
    copies._link(project_dir / "web" / ".venv", venv)
    copies._link(project_dir / "web" / "node_modules", packages)
    copies._link(project_dir / "old" / "node_modules", project_dir / "src")
    client, provider, _ = claude_app([{"say": "Done."}], default_steps=LEAD)
    cid, run_id = begin(client, project_dir, provider)
    snap = wait_run(client, cid, run_id, timeout=20)
    assert agent(snap, "Coder")["copy"]["state"] == "own"
    argv = claude_app.record()["argv"]
    given = {argv[i + 1] for i, a in enumerate(argv) if a == "--add-dir"}
    ours = (project_dir / "node_modules", kept, venv, packages)
    assert given == {str(one.resolve()) for one in ours}


# --- how each CLI is started --------------------------------------------------------------


def test_the_arguments_a_native_cli_is_started_with_in_a_copy(tmp_path):
    tree, linked = (
        tmp_path / "copies" / "a1" / "tree",
        (str(tmp_path / "proj" / "node_modules"), str(tmp_path / "proj" / "web" / ".venv")),
    )
    bridge = tmp_path / "bridge.json"
    claude = ClaudeNativeClient(launcher=["x"])._native_arguments(tree, bridge, (), linked)
    assert [claude[i + 1] for i, a in enumerate(claude) if a == "--add-dir"] == list(linked)
    assert "--add-dir" not in ClaudeNativeClient(launcher=["x"])._native_arguments(tree, bridge)
    codex = CodexNativeClient(launcher=["x"])._native_arguments(tree, bridge, (), linked)
    # (Its folder goes in thread/start.) The linked folders are not made writable for it.
    assert codex[-1] == "app-server" and not [a for a in codex for one in linked if one in a]
    # which of them a sub-agent gets a copy with
    assert ClaudeNativeClient.own_copy and CodexNativeClient.own_copy
    assert CopilotNativeClient.own_copy  # (measured with the real CLI, 13 Dec 2026)
    # agy: natively (not tried against the real CLI); reading only, it changes nothing
    assert AgyClient(reads=False).own_copy and not AgyClient().own_copy
    assert not AgyClient(reads=False).talker().own_copy


# --- agy, native (with the stand-in only: the real CLI was not run with the flag) ---------


def test_a_native_agy_sub_agent_works_in_its_worktree_and_its_change_waits_for_a_merge(
    agy_app,
    wait_run,
    project_dir,
    settings_env,  # noqa: F811
):
    client, provider, default = agy_app(
        [
            {
                "tool": "write_to_file",
                "asks": True,
                "parameters": {"TargetFile": "hello.py"},
                "touches": {"hello.py": "print('hello')\n"},
                "output": "written",
            },
            {"say": "Fixed."},
        ],
        mode="native",
        default_steps=LEAD,
    )
    cid, run_id = begin(client, project_dir, provider)
    snap = wait_run(client, cid, run_id, timeout=20)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    coder = agent(snap, "Coder")
    assert coder["copy"]["state"] == "own" and agent(snap, "Lead")["copy"] is None
    seen = agy_app.record()
    tree = tree_of(client, snap)
    assert Path(seen["cwd"]) == tree and "--mode" in seen["argv"]
    assert worktrees(project_dir) == [tree.parent]
    told = json.loads(seen["stdin"])["message"]["content"]
    assert f'The project folder is "{tree}"' in told
    assert "your own branch's worktree" in told
    # git there looks no higher than its worktrees' folder, runs no hook of the repository (its
    # hooks folder an empty one beside the tree), and it is told git works on its branch
    assert seen["env"]["GIT_CEILING_DIRECTORIES"] == str(tree.parent.parent)
    assert (
        f"'core.hooksPath={tree.parent / copies.NO_HOOKS}'" in seen["env"]["GIT_CONFIG_PARAMETERS"]
    )
    assert GIT_IN_WORKTREE.format(branch=coder["copy"]["on_branch"]) in told
    assert (
        linked_words(True, False) in told and "--add-dir" not in seen["argv"]
    )  # (the project has none here)
    # its work waits on its card: nothing of it in the project yet
    assert hello(project_dir) == "print('hi')\n"
    assert changes(snap) == [("hello.py", "in_copy", "cli")]
    assert snap["file_changes"][0]["agent_id"] == coder["id"]
    assert [m["status"] for m in snap["merges"]] == ["kept"] and snap["claims"] == []
    assert reported(default.calls[1][-1]["content"]).startswith("Coder finished.\n\nFixed.")
    assert taken(client, cid)["status"] == "applied"  # (the user's Merge)
    assert hello(project_dir) == "print('hello')\n"
    snap = client.get(f"/api/conversations/{cid}").json()
    assert changes(snap) == [("hello.py", "merged", "cli")]
    assert worktrees(project_dir) == []


def test_two_native_agy_sub_agents_each_in_a_copy_still_take_turns(
    agy_app,
    wait_run,
    project_dir,
    tmp_path,  # noqa: F811
):
    # B-199 review: its commands are not kept to its copy (`_sandboxed`): one at a time.
    go = tmp_path / "go"
    client, provider, _ = agy_app(
        [
            {
                "tool": "view_file",
                "parameters": {"AbsolutePath": "hello.py"},
                "output": "x",
                "wait_for": str(go),
            },
            {"say": "Looked."},
        ],
        mode="native",
        default_steps={
            "Lead": [
                step(
                    call("spawn_agent", {"role": "Coder", "task": "A"}, "s1"),
                    call("spawn_agent", {"role": "Coder", "task": "B"}, "s2"),
                ),
                text("done"),
            ]
        },
    )
    cid, run_id = begin(client, project_dir, provider)
    snap = until(
        client,
        cid,
        # (each opens "queued": 0.2.1 - its copy on record says its place is made)
        lambda s: (
            sorted(a["status"] for a in s["agents"][1:]) == ["queued", "running"]
            and all(a["copy"] for a in s["agents"][1:])
        ),
        timeout=20,
    )
    # (each on a branch of its own: its worktree is made before it starts)
    assert [a["copy"]["state"] for a in snap["agents"][1:]] == ["own", "own"]
    go.write_text("")
    snap = wait_run(client, cid, run_id, timeout=30)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]


def test_two_native_agy_reviewers_work_at_the_same_time(
    agy_app,
    wait_run,
    project_dir,
    tmp_path,  # noqa: F811
):
    # R102 (3): one that changes nothing has nothing to tell apart from the other's work. (k-dokum-21:
    # the built-in Reviewer has Run commands now - with it, an agy agent may change the project and
    # is looked at there, so a write beside it while it holds the place is put down to it (CI saw it
    # once). The subject is two that only read: its tile unticked.)
    go = tmp_path / "go"
    client, provider, _ = agy_app(
        [
            {
                "tool": "view_file",
                "parameters": {"AbsolutePath": "hello.py"},
                "output": "x",
                "wait_for": str(go),
            },
            {"say": "Looked."},
        ],
        mode="native",
        default_steps={
            "Lead": [
                step(
                    call("spawn_agent", {"role": "Reviewer", "task": "A"}, "s1"),
                    call("spawn_agent", {"role": "Reviewer", "task": "B"}, "s2"),
                ),
                text("done"),
            ]
        },
    )
    client.patch(
        f"/api/roles/{role_id(client, 'Reviewer')}",
        json={"provider_id": provider["id"], "tools": reads_only(client)},
        headers={"Origin": ORIGIN},
    )
    cid, run_id = begin(client, project_dir, provider)
    snap = until(
        client,
        cid,
        lambda s: [a["status"] for a in s["agents"][1:]] == ["running", "running"],
        timeout=20,
    )
    assert [a["copy"] for a in snap["agents"][1:]] == [None, None]  # (they read the project)
    # (What changes beside them meanwhile is not put down to either: neither writes.)
    (project_dir / "beside.txt").write_text("someone else's\n", encoding="utf-8")
    go.write_text("")
    snap = wait_run(client, cid, run_id, timeout=30)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert snap["file_changes"] == []


def test_a_reading_agy_sub_agent_gets_no_copy(
    agy_app,
    wait_run,
    project_dir,
    settings_env,  # noqa: F811
):
    client, provider, _ = agy_app([{"say": "It prints hi."}], default_steps=LEAD)
    cid, run_id = begin(client, project_dir, provider)
    snap = wait_run(client, cid, run_id, timeout=20)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert agent(snap, "Coder")["copy"] is None and snap["merges"] == []
    seen = agy_app.record()
    assert seen["cwd"] == str(project_dir) and SKIP not in seen["argv"]
    assert seen["env"].get("GIT_CEILING_DIRECTORIES") == os.environ.get("GIT_CEILING_DIRECTORIES")
    assert copies_left(settings_env) == []
