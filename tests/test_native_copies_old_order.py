"""Tests of `test_native_copies` left on the old order (conftest's switch: no take_in) as they were
(K3a piece 3b). They go with the plain take-in code - or wait for a decision:

- The three "works in its copy" tests pin what a native CLI sub-agent is given for git in its
  folder: the ceiling (`GIT_CEILING_DIRECTORIES`), no hooks (`core.hooksPath`), and the words
  "git does not work in the copy" (`NO_GIT`). OPEN QUESTION (nobody has decided it): may a native
  CLI's own git run in its branch's worktree, and what is it told of git there? Their branch
  halves (folder, links, the prompt's worktree words, the card, the Merge) are converted in
  tests/test_native_copies.py without those lines.
- What another agent's take-in puts into a native agent's plain copy (`Copy.refresh`, called by
  `_into_copies`) is not put down to it: a plain copy's own mechanics. An agent the Orchestrator
  opens works on a branch, whose worktree nothing from outside writes into.
- A native sub-agent that cannot be started gets no plain copy (the check comes before the copy
  is made). On a branch its worktree is made before it starts, and removed (findings3b, F3b-1):
  tests/test_native_copies.py pins that nothing of it is left.
"""

import json
from pathlib import Path

from app.config import load_settings
from app.llm.model_agy import SKIP_PERMISSIONS as SKIP
from app.workspace import copies
from tests.test_agy_agent import agy_app  # noqa: F401  (a fixture)
from tests.test_chat_flow import text
from tests.test_claim_scenarios import agent
from tests.test_claude_native import claude_app, hello  # noqa: F401  (a fixture)
from tests.test_native_agent import native_app  # noqa: F401  (a fixture)
from tests.test_native_copies import (
    LEAD,
    LINKED_IN,
    NOT_LINKED_IN,
    WRITE,
    begin,
    changes,
    copies_left,
)
from tests.test_parallel import until
from tests.test_spawn import reported


def test_a_native_claude_sub_agent_works_in_its_copy_and_its_changes_are_taken_at_the_end(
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
    assert coder["copy"] == {"state": "own"} and agent(snap, "Lead")["copy"] is None
    seen = claude_app.record()
    # started in its copy, under the runtime root - not in the project
    tree = copies.folder(load_settings(settings_env).runtime_root, project_dir) / coder["id"]
    tree = tree / copies.TREE
    assert Path(seen["cwd"]) == tree
    # git there looks no higher than the copies folder: never into a repository above it
    assert seen["git_ceiling"] == str(tree.parent.parent)
    # ... and runs no hook of the one it finds: its hooks folder is an empty one beside the tree
    assert f"'core.hooksPath={tree.parent / copies.NO_HOOKS}'" in seen["git_config"]
    argv = seen["argv"]
    # the folders the copy shares with the project, by where they really are
    assert [argv[i + 1] for i, a in enumerate(argv) if a == "--add-dir"] == [
        str((project_dir / "node_modules").resolve())
    ]
    assert f'The project folder is "{tree}"' in seen["stdin"]
    assert "a copy of the project of your own" in seen["stdin"]
    assert "git does not work in the copy" in seen["stdin"]
    assert LINKED_IN in seen["stdin"] and NOT_LINKED_IN not in seen["stdin"]
    # the write in the copy was allowed as asked, nobody having been asked
    assert seen["asked"] == [
        {
            "behavior": "allow",
            "updatedInput": {
                "file_path": f"{tree.as_posix()}/hello.py",
                "content": "print('hello')\n",
            },
        }
    ]
    assert hello(project_dir) == "print('hello')\n"  # taken when its work was over
    assert changes(snap) == [("hello.py", "applied", "cli")]
    assert snap["file_changes"][0]["agent_id"] == coder["id"]
    assert [m["status"] for m in snap["merges"]] == ["applied"]
    assert copies_left(settings_env) == [] and snap["claims"] == []
    assert reported(default.calls[1][-1]["content"]) == "Coder finished.\n\nFixed."


def test_what_a_native_codex_sub_agent_changes_is_found_in_its_copy_and_taken_at_the_end(
    native_app,
    wait_run,
    project_dir,
    settings_env,  # noqa: F811
):
    (project_dir / "old.txt").write_text("old\n", encoding="utf-8")
    client, provider, default = native_app(
        [
            {"write": "hello.py", "content": "print('hello')\n"},
            {"run": "make", "output": "ok\n", "touches": {"made.txt": "by a command\n"}},
            {"delete": "old.txt"},
            {"koloni": "ask_user", "args": {"question": "Go on?"}},
            {"say": "Changed the greeting."},
        ],
        default_steps=[LEAD[0], text("Not for me to say."), LEAD[1]],
    )  # (K-fullauto-sorma: asked, the Lead gives no answer: the user is asked)
    cid, run_id = begin(client, project_dir, provider)
    snap = until(client, cid, lambda s: s["questions"], timeout=20)
    # while it works: in its copy, and on record as there - nothing in the project yet
    assert sorted(changes(snap)) == [
        ("hello.py", "in_copy", "cli"),
        ("made.txt", "in_copy", "cli"),
        ("old.txt", "in_copy", "cli"),
    ]
    assert hello(project_dir) == "print('hi')\n" and (project_dir / "old.txt").is_file()
    assert not (project_dir / "made.txt").exists()
    coder = agent(snap, "Coder")
    assert coder["copy"] == {"state": "own"}
    seen = native_app.record()
    tree = copies.folder(load_settings(settings_env).runtime_root, project_dir) / coder["id"]
    tree = tree / copies.TREE
    assert Path(seen["cwd"]) == tree
    assert seen["thread"]["cwd"] == str(tree)
    assert seen["git_ceiling"] == str(tree.parent.parent)
    assert f"'core.hooksPath={tree.parent / copies.NO_HOOKS}'" in seen["git_config"]
    assert "a copy of the project of your own" in seen["stdin"]
    question = snap["questions"][0]
    assert (
        client.post(f"/api/questions/{question['id']}/answer", json={"answer": "yes"}).status_code
        == 200
    )
    snap = wait_run(client, cid, run_id, timeout=20)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert hello(project_dir) == "print('hello')\n"
    assert (project_dir / "made.txt").read_text(encoding="utf-8") == "by a command\n"
    assert not (project_dir / "old.txt").exists()
    assert sorted(changes(snap)) == [
        ("hello.py", "applied", "cli"),
        ("made.txt", "applied", "cli"),
        ("old.txt", "applied", "cli"),
    ]
    assert all(c["agent_id"] == coder["id"] for c in snap["file_changes"])
    assert copies_left(settings_env) == []
    # (The answer to the Coder's question follows it, told the Lead as the user's own - B-145.)
    assert reported(default.calls[-1][-2]["content"]) == "Coder finished.\n\nChanged the greeting."
    assert default.calls[-1][-1]["content"].startswith("The user answered Coder's question")


def test_what_another_agents_merge_puts_in_a_native_agents_copy_is_not_put_down_to_it(
    native_app,
    wait_run,
    project_dir,
    settings_env,  # noqa: F811
):
    """The project's file changed and the copy, which had not changed it, got the new one:
    that is not something the CLI did."""
    client, provider, _ = native_app(
        [
            {"koloni": "ask_user", "args": {"question": "Go on?"}},
            {"write": "mine.txt", "content": "mine\n"},
            {"say": "Done."},
        ],
        default_steps=LEAD,
    )
    cid, run_id = begin(client, project_dir, provider, "auto_edit")
    snap = until(client, cid, lambda s: s["questions"], timeout=20)
    runner = client.app.state.runner
    (copy,) = [c for c in runner._copies.values() if c is not None]
    (project_dir / "hello.py").write_text("print('taken in')\n", encoding="utf-8")
    assert copy.refresh("hello.py")  # as another agent's merge does
    lead = next(ctx for ctx in runner._ctxs.values() if ctx.depth == 0)
    client.portal.call(runner._seen_by_watchers, lead, {"hello.py"})  # and tells the watches
    client.post(f"/api/questions/{snap['questions'][0]['id']}/answer", json={"answer": "yes"})
    snap = wait_run(client, cid, run_id, timeout=20)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert changes(snap) == [("mine.txt", "applied", "cli")]
    assert hello(project_dir) == "print('taken in')\n"


def test_a_native_agy_sub_agent_works_in_its_copy_and_its_change_is_taken_at_the_end(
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
    assert coder["copy"] == {"state": "own"} and agent(snap, "Lead")["copy"] is None
    seen = agy_app.record()
    tree = copies.folder(load_settings(settings_env).runtime_root, project_dir) / coder["id"]
    tree = tree / copies.TREE
    assert Path(seen["cwd"]) == tree and SKIP in seen["argv"]
    assert seen["env"]["GIT_CEILING_DIRECTORIES"] == str(tree.parent.parent)
    assert (
        f"'core.hooksPath={tree.parent / copies.NO_HOOKS}'" in seen["env"]["GIT_CONFIG_PARAMETERS"]
    )
    told = json.loads(seen["stdin"])["message"]["content"]
    assert f'The project folder is "{tree}"' in told
    assert "a copy of the project of your own" in told
    # its copy has none of the project's dependency folders, and it is not told it has
    assert NOT_LINKED_IN in told and "shared with it" not in told
    assert hello(project_dir) == "print('hello')\n"  # taken when its work was over
    assert changes(snap) == [("hello.py", "applied", "cli")]
    assert snap["file_changes"][0]["agent_id"] == coder["id"]
    assert copies_left(settings_env) == [] and snap["claims"] == []
    assert reported(default.calls[1][-1]["content"]) == "Coder finished.\n\nFixed."


def test_a_native_sub_agent_that_cannot_be_started_gets_no_copy_of_the_project(
    native_app,
    wait_run,
    project_dir,
    settings_env,
    tmp_path,  # noqa: F811
):
    """A skill of the user's that cannot be switched off: Codex is not started - and the
    project was copied first, for nothing.

    FINDING F3b-1 (K3a piece 3b, parked for it): on a branch the worktree is made at spawn, before
    the start's check, then removed - whether that may be is not decided."""
    skill = tmp_path / "codex-home" / "skills" / "it's"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("---\nname: x\n---\n", encoding="utf-8")
    client, provider, default = native_app([{"say": "never"}], default_steps=LEAD)
    cid, run_id = begin(client, project_dir, provider)
    snap = wait_run(client, cid, run_id, timeout=20)
    coder = agent(snap, "Coder")
    assert coder["status"] == "failed" and "cannot be switched off" in coder["error"]
    assert coder["copy"] is None and copies_left(settings_env) == [] and snap["merges"] == []
    assert not (tmp_path / "record.json").exists()
    # and a check of the provider says the same, rather than that all is well
    said = client.post(f"/api/providers/{provider['id']}/test").json()
    assert said["ok"] is False and "cannot be switched off" in said["error"]
