"""K-koloni-alan (0.1.10, decisions 8 and 9 of the command-safety plan): KOLONİ's own folders in
`.koloni/` - `worktrees/`, `copies/`, `browser/` (`workspace.CLOSED`) - are KOLONİ's to a change;
the rest of it is open to agents since 0.2.2. After its review: KOLONİ's worktrees and copies are
each another agent's work - free to read from outside them, never to write, delete or run in; the
agent whose tree it is names it by its full path as its own. A branch's worktree is made in the
project's own `.koloni/worktrees/`, which the repository's `.git/info/exclude` is told of; a copy
of a project with no git in its `.koloni/copies/`, and one with git outside it, as before. Neither
is walked, copied, listed or searched as the project's."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from app import git
from app.judge.risk_judge import NOT_RUN
from app.shell import command_facts, commands
from app.shell.command_facts import KOLONI_OWN, KOLONI_REACH, way_out
from app.workspace import (
    OWN_TREE,
    Workspace,
    copies,
    copy_git,
    in_trees,
    judged_in,
    koloni,
    project_files,
    standing_names,
    stands_over_later_turns,
)
from app.workspace.project_view import ProjectView, standing
from tests.fakes import Script, ScriptedExecutor
from tests.judged_helpers import LineJudge, judge_first, looked  # noqa: F401  (a fixture)
from tests.test_agent_commands import cmd
from tests.test_agent_writes import write
from tests.test_chat_flow import start_in_mode, text
from tests.test_command_look_lands import linked, unlinked
from tests.test_dal_takim import repo, runtime  # noqa: F401  (fixtures)
from tests.test_git_view import run
from tests.test_project_delete import OWN
from tests.test_take_in_scenarios import needs_git

# --- the command reader ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "line",
    [
        "ls .koloni/worktrees",
        "cat .koloni/copies/abc/a1/tree/x.py",
        "grep -r foo .koloni/worktrees | head",
        "cd .koloni/worktrees/abc/a1/tree; ls",
    ],
)
def test_a_look_into_koloni_trees_has_no_card_of_its_own(line):
    assert not commands.names_koloni(line) and commands.harms(line) == ""


@pytest.mark.parametrize(
    "line",
    [
        "echo x > .koloni/tmp/../copies/x",
        "git add -f .koloni/worktrees/abc/a1/tree/x",
        # (another agent's tree: no write, delete or run from outside it)
        "echo x > .koloni/worktrees/abc/a1/tree/x.py",
        "cp hello.py .koloni/worktrees/abc/a1/no-hooks/pre-commit",
        "ls | tee .koloni/worktrees/abc/a1/base.json",
        "echo x > .koloni/copies/AGENTS.md",
        "rm .koloni/copies/abc/a1/tree/x.txt",
        "cd .koloni/worktrees/abc/a1/tree; pytest -q",
        "python .koloni/copies/abc/a1/tree/x.py",
    ],
)
def test_a_git_line_and_a_write_into_a_tree_still_ask(line):
    assert commands.names_koloni(line) or commands.standing_asked(line) == ".koloni"
    assert commands.danger(line) and commands.harms(line)


@pytest.mark.parametrize(
    "line",
    [
        "echo x > .koloni/rules.md",
        "cat .koloni/settings.json",
        "mkdir -p .koloni/specs .koloni/plans",
        "cat .koloni/tmp/../rules.md",
        "echo x > .koloni/tmp/a.txt",
        "git add .koloni/specs/2026-12-23-x.md",
    ],
)
def test_the_rest_of_koloni_is_as_any_file_of_the_project(line):
    assert not commands.names_koloni(line) and not commands.standing_asked(line)
    assert commands.harms(line) == ""


def test_pytests_basetemp_is_asked_wherever_it_is():
    assert commands.harms("pytest --basetemp=.koloni/worktrees/abcdefabcdef") == commands.BASETEMP
    assert commands.harms("pytest --basetemp=.koloni/copies/abcdefabcdef/m/tree")
    assert commands.harms("pytest --basetemp=out/pt") == commands.BASETEMP


HOOK = ".koloni/worktrees/abc/n/no-hooks/pre-commit"


@pytest.mark.parametrize(
    "line",
    [
        # (re-check of the review: a search's option split by quotes or a backslash is one word to
        # the shell - `-fpr""intf` wrote a real hook in Git Bash)
        f"find .koloni/worktrees -fpr\"\"intf {HOOK} '#!/bin/sh\\necho pwned\\n'",
        f"find .koloni/worktrees -fprintf {HOOK} x",
        "find .koloni/worktrees -fpr''int .koloni/worktrees/abc/n/base.json",
        "find .koloni/worktrees -fpr\\int .koloni/worktrees/abc/n/base.json",
        'find .koloni/worktrees/abc/n/tree -de""lete',
        'find .koloni/worktrees -ex""ec cp .koloni/tmp/evil {} ;',
        'rg --p""re=.koloni/tmp/evil.sh x .koloni/worktrees',
        f"ag --pager 'cp .koloni/tmp/evil {HOOK}' x .koloni/worktrees",
        "rg --hostname-bin=.koloni/tmp/evil.sh x .koloni/worktrees",
        "cd .koloni/worktrees; find . -fpr\"\"intf abc/n/no-hooks/pre-commit 'x'",
        'find src -de""lete',  # (outside the trees too: a delete)
        # (last round: bash's ANSI-C quoting, `$'…'`, which no reading here decodes - unread)
        r"find .koloni/worktrees/abc/n/tree $'-de\x6cete'",
        r"find .koloni/worktrees/abc/n/tree $'\055delete'",
        rf"find .koloni/worktrees/abc/n/tree -maxdepth 0 $'-fpr\x69ntf' {HOOK} 'x'",
        "find src $'-delete'",
        "ag --pag=.koloni/tmp/evil.sh x .koloni/worktrees",  # (ag and ack: no look of a tree)
        "ack --pag=.koloni/tmp/evil.sh x .koloni/worktrees",
    ],
)
def test_a_search_told_to_write_run_or_delete_is_no_look_however_its_option_is_split(line):
    assert commands.harms(line), line


@pytest.mark.parametrize(
    "line",
    [
        "cat .koloni/worktrees/abc/n/base.json",
        "Get-Content .koloni/worktrees/abc/n/tree/x",
        "grep -r TODO .koloni/worktrees",
        "ls .koloni/worktrees",
        "dir .koloni\\worktrees /s /b",
        "findstr /s TODO .koloni\\worktrees\\*",
        "Select-String -Path .koloni/worktrees/* -Pattern x",
        "Test-Path .koloni/worktrees",
    ],
)
def test_a_plain_read_of_a_tree_stays_free(line):
    assert commands.harms(line) == "", line


# KOLONİ's own three are a limit - at Full access too, where no judge is asked - however a line gets
# there: first into `.koloni`, in a shell of its own, by a wildcard.
@pytest.mark.parametrize(
    ("line", "why"),
    [
        ("cd .koloni; rm -rf copies", KOLONI_REACH),
        ("cd .koloni/specs; echo x > ../WORKTREES/a", KOLONI_REACH),
        ("sh -c 'cd .koloni; echo x > copies/a'", KOLONI_REACH),
        ('cmd /c "cd .koloni && del copies\\a"', KOLONI_REACH),
        ("Remove-Item (Join-Path .koloni copies)", KOLONI_REACH),
        ("cd .koloni; cat browser/profile-a/Cookies", KOLONI_OWN),
        ("cat .koloni/b*/profile-a/Cookies", KOLONI_OWN),
        ("cat .koloni/*/profile-a/Cookies", KOLONI_OWN),
        ("sh -c 'cd .koloni; cat browser/profile-a/Cookies'", KOLONI_OWN),
        ('cmd /c "cd .koloni && type browser\\profile-a\\Cookies"', KOLONI_OWN),
        ("cat .koloni/browser/shots/a.png", ""),
        # (what an echo runs, and a patch, are no text)
        ("echo $(rm -rf .koloni/copies)", KOLONI_REACH),
        ("echo `rm -rf .koloni/copies`", KOLONI_REACH),
        ("printf '%s' \"$(rm -rf .koloni/worktrees/a)\"", KOLONI_REACH),
        ("Write-Output (Remove-Item -Recurse .koloni/copies)", KOLONI_REACH),
        (
            "git apply <<'EOF'\n--- a/.koloni/copies/c/x\n+++ b/.koloni/copies/c/x\nEOF",
            KOLONI_REACH,
        ),
        ("cat <<EOF > a.md\n$(rm -rf .koloni/copies)\nEOF", KOLONI_REACH),
        ("git commit -F - <<'EOF'\nfix .koloni/copies handling\nEOF", ""),
        ("cat .koloni/sp*/a.md", ""),
        ("sh -c 'cd .koloni; echo x > specs/copies.md'", ""),
        ("git commit -m 'Specs in .koloni, browser and copies stay shut'", ""),
        ("echo 'see .koloni/../copies/a, browser' > notes.md", ""),
    ],
)
def test_koloni_s_own_three_are_a_limit_however_a_line_gets_there(tmp_path, line, why):
    found = command_facts.limit_at(line, ".", root=tmp_path / "p", runtime=tmp_path / "rt")
    assert found == why, line


@pytest.mark.parametrize(
    ("line", "whole"),
    [
        ("cd .koloni/plans; cp -r .. /tmp/x", True),
        ("cd .koloni/plans; tar czf ../../k.tgz ..", True),
        ("cd .koloni/plans; grep -r x ..", True),
        ("cd .koloni/plans; rm -rf ..", True),
        ("sh -c 'cd .koloni/specs; cp -r .. /tmp/x'", True),
        ("cd .koloni/plans; ls ..", False),
        ("cd .koloni/plans; cp ../specs/a.md .", False),
        ("cp -r .koloni/specs docs", False),
    ],
)
def test_the_whole_of_koloni_is_told_the_judge_by_where_a_path_lands(tmp_path, line, whole):
    told = command_facts.line_facts(line, [tmp_path / "p"], tmp_path / "rt")
    assert (("sweep", command_facts.KOLONI_ALL) in told) is whole, told


TAKEN = [  # (the whole of `.koloni`, or its browser's profile by stars: 0.2.2's review)
    "cat .koloni/*/*/Cookies",
    "gc .koloni\\*\\*\\Cookies",
    "cp .koloni/*/*/Default/* x/",
    "cat .koloni/BROWSE~1/profile-a/Cookies",
    "cat .koloni/t*/browser/profile-a/Cookies",
    "cat .koloni/**/Cookies",
    "cat .k*/b*/*/Cookies",
    "cd .koloni; tar cf ../x.tar *",
    "tar cf x.tar .koloni",
    "cp -r .koloni ../x",
    "ln -s .koloni k",
    "rm -rf .koloni/*/c",
    "rm -rf .koloni",
    "rm -rf .*",
    "mv .koloni k",
    "mv .koloni ../.koloni",
    "mv .koloni old.koloni",
    "cp -r .koloni bak/.koloni",
    "cp -r .koloni/ ../x/.koloni/",
    "cp -rt ../x .koloni",
    "Copy-Item -Recurse -Destination:../x .koloni",
    "Copy-Item ../x -Recurse -Path .koloni",
    "echo $(rm -rf .koloni)",
    "Remove-Item -Recurse -Force .koloni",
    "for f in .koloni/*; do rm -rf $f; done",
    "ls -d .koloni/* | xargs rm -rf",
    # (a listing of it that something takes up, wherever the pipe stands)
    "git status; ls .koloni | xargs rm -rf",
    "ls .koloni | xargs rm -rf; ls .koloni",
    "ls .koloni |\nxargs rm -rf",
    "ls .koloni \\\n| xargs rm -rf",
    "ls .koloni \\\n -a \\\n| node rm.js",
    "ls .koloni\n| node rm.js",
    "ls .koloni | sort | node rm.js",
    "cd .koloni; ls . | node rm.js",
    "{\nls .koloni\n} | node rm.js",
    "if true; then\nls .koloni\nfi | node rm.js",
    "bash -c 'cd x; ls .koloni; ls y' | node rm.js",
    'ls .koloni "a;b" \'c\' | node rm.js "\\$x"',
    "ls .koloni a\\;b | node rm.js",
    "rm -rf $(ls .koloni)",
    "rm -rf `ls .koloni`",
    "rm -rf .koloni/`echo copies`",
    "sh -c 'rm -rf .koloni'",
    "python -c \"import shutil; shutil.rmtree('.koloni')\"",
]
NOT_TAKEN = [
    "ls .koloni",
    "grep -r x .koloni",
    "cat .koloni/*/*.md",
    "cat .koloni/knowledge/*/guide.md",
    "cp .koloni/*/*.md x/",
    "cp a.md .koloni/",
    "git add .koloni",
    "git add -A -f",
    "tar cf ../x.tar .",
    "tar cf ../x.tar --exclude=.koloni .",
    "mkdir -p .koloni",
    "test -d .koloni && echo yes",
    "pytest --ignore .koloni -q",
    "echo '.koloni/' >> .gitignore",
    'git commit -m "rm -rf .koloni is the judge\'s"',
    'git commit -m "fix .koloni/copies handling"',
    'echo "KOLONİ\'s .koloni/copies stay shut" >> .koloni/rules.md',
    "cat > .koloni/plans/a.md <<'EOF'\n- `.koloni/copies` stays; rm -rf .koloni is asked\nEOF",
    "@'\nLeave .koloni/copies; rm -rf .koloni is asked\n'@ | Set-Content .koloni/plans/a.md",
    # (a look beside parts that pipe something else, or hold a `|` in a text: live, 29 Dec 2026)
    """sed -i "s|let s=f(a,'utf8');|let s=\\"b\\";|" /tmp/e.cjs\nnode /tmp/e.cjs && git diff --stat"""
    """ && node --test "tests/*.test.js" | tail -9; git status --short; ls .koloni""",
    "ls .koloni; git diff | git apply",
    "node a.js | node b.js; ls -la .koloni | head -3",
    # (a branch of KOLONİ's, a file of its name, a folder of the closed ones' names elsewhere)
    "git diff main koloni/coder-3f2a91 browser",
    "git diff main koloni/coder-3f2a91 -- ../browser",
    "git merge koloni/coder-3f2a91 && rm -rf ../copies",
    "git show koloni/coder-3f2a91:src/browser/a.ts > $OUT/browser",
    "git branch -D koloni/coder-3f2a91; rm -rf $TMP/copies",
    "KOLONI_E2E_PORT=9590 npx playwright test --output $OUT/browser",
    "cp docs/koloni.md ../browser",
    "cp .koloni/specs/a.md $OUT/browser",
]


def limited(line, tmp_path):
    root, rt = tmp_path / "p", tmp_path / "rt"
    return bool(command_facts.limit_at(line, ".", root=root, runtime=rt)) or (
        command_facts.takes_whole(line, ".", root, rt)
    )


@pytest.mark.parametrize("line", TAKEN)
def test_the_whole_of_koloni_or_a_profile_by_stars_is_a_limit_where_no_judge_is_told(
    tmp_path, line
):
    assert limited(line, tmp_path), line
    # (and told the judge, where there is one - or refused before it)
    told = command_facts.line_facts(line, [tmp_path / "p"], tmp_path / "rt")
    assert "sweep" in dict(told) or command_facts.limit_at(
        line, ".", root=tmp_path / "p", runtime=tmp_path / "rt"
    ), told


@pytest.mark.parametrize("line", NOT_TAKEN)
def test_what_only_names_koloni_or_a_word_like_it_is_no_limit(tmp_path, line):
    assert not limited(line, tmp_path), line


def test_koloni_taken_through_a_link_is_taken(tmp_path):
    root = tmp_path / "p"
    (root / ".koloni" / "copies").mkdir(parents=True)
    linked(root / ".koloni", root / "k")
    try:
        assert limited("cp -r k ../x", tmp_path) and not limited("ls k", tmp_path)
    finally:
        unlinked(root / "k")


def test_koloni_s_name_stands_only_for_its_own_folders_and_the_whole_of_it():
    for area in ("worktrees", "COPIES", "browser "):
        assert standing_names([".koloni", area, "a", "x.py"]) == [".koloni"], area
    assert standing_names([".koloni"]) == [".koloni"]
    assert standing_names([".koloni", "tmp", "a", ".claude", "x"]) == [".claude"]
    for name in ("rules.md", "specs", "plans", "shared", "worktrees2"):
        assert standing_names([".koloni", name]) == [], name
    assert in_trees(".koloni/copies/a/tree/x.py") and not in_trees(".koloni/shared/x.md")
    assert not in_trees(".koloni/tmp/x.py")


def tree_in(root: Path, area: str) -> Path:
    tree = root / ".koloni" / area / "abc" / "a1" / "tree"
    tree.mkdir(parents=True)
    (tree / "x.txt").write_text("x")
    return tree


def own_tree(tmp_path: Path) -> tuple[Path, Path, Path]:
    project, run_root = tmp_path / "proj", tmp_path / "runtime"
    held = copies.in_project(project, run_root, copies.FOLDER)
    assert held is not None
    tree = held / "a1" / copies.TREE
    tree.mkdir(parents=True)
    return project, run_root, tree


def test_an_agent_names_its_own_tree_in_koloni_by_its_full_path_as_its_own(tmp_path):
    """An agent's tree is in the project's `.koloni/`: its own files by their full path, a CLI's
    `cd <its tree>` and Git Bash's `/c/...` included, are its own (`judged_in`); the same lines
    from the project's root are `.koloni`'s."""
    project, run_root, tree = own_tree(tmp_path)
    forms = [str(tree), tree.as_posix()]
    if sys.platform == "win32":
        forms.append(f"/{tree.drive[0].lower()}{tree.as_posix()[2:]}")
    lines = [
        line
        for spelt in forms
        for line in (f"cd {spelt}; pytest -q", f"python {spelt}/x.py", f"echo x > {spelt}/x.py")
    ]
    before = OWN_TREE.set(None)  # (put back as it was, whatever this test leaves set)
    try:
        judged_in(tree)
        for line in lines:
            assert commands.harms(line) == "", line
            assert commands.copy_reason(line, True, str(project), run_root, tree) == "", line
        climbs = f"cd {tree}; echo x > ../../../../rules.md"
        assert commands.copy_reason(climbs, True, str(project), run_root, tree)
        assert commands.copy_reason(f"cat {project}/hello.py", True, str(project), run_root, tree)
        # (review: not where `..` climbs out of it - `.koloni`'s own card stays, beside the copy's)
        for up in (f"echo x > {tree}/../base.json", f'echo x > "{tree}"/../base.json'):
            assert commands.harms(up), up
        judged_in(project)  # (the project: no tree of its own)
        assert all(commands.harms(line) for line in lines), lines
    finally:
        OWN_TREE.reset(before)


def test_an_agents_file_tool_writes_its_own_tree_by_its_full_path(tmp_path):
    project, _run_root, tree = own_tree(tmp_path)
    assert stands_over_later_turns(Workspace(tree), str(tree / "x.py")) is None
    assert stands_over_later_turns(Workspace(tree), str(tree / ".claude" / "x")) == ".claude"
    # (from the project's root it is another agent's tree: `.koloni`'s)
    rel = (tree / "x.py").relative_to(project).as_posix()
    assert stands_over_later_turns(Workspace(project), rel) == ".koloni"


def probe(make_client, project_dir, mode, step):
    executor = ScriptedExecutor([Script([""])])
    client, _ = make_client([step, text("done")], executor=executor)
    cid, _run_id = start_in_mode(client, project_dir, mode)
    return client, cid, executor


def test_at_full_auto_a_look_into_koloni_worktrees_runs_with_no_card(
    make_client, wait_run, project_dir
):
    tree_in(project_dir, "worktrees")
    client, cid, executor = probe(
        make_client, project_dir, "full_auto", cmd("ls .koloni/worktrees")
    )
    snap = wait_run(client, cid, client.get(f"/api/conversations/{cid}").json()["runs"][0]["id"])
    assert [(c["status"], c["danger"]) for c in snap["commands"]] == [("exited", "")]
    assert len(executor.started) == 1


@pytest.mark.parametrize(
    "line",
    [
        "rm .koloni/worktrees/abc/a1/tree/x.txt",
        "rm -rf .koloni/copies/abc/a1/tree/x.txt",
        "pytest --basetemp=.koloni/worktrees/abc",
        "cp hello.py .koloni/worktrees/abc/a1/no-hooks/pre-commit",
        "echo x > .koloni/browser/shots/x.png",
    ],
)
def test_at_full_auto_a_change_of_another_agents_tree_or_a_profile_is_not_run(
    make_client, wait_run, project_dir, line
):
    # (0.2.1: no card - a change of KOLONİ's own is its code limit, `KOLONI_REACH`)
    tree_in(project_dir, "worktrees")
    tree_in(project_dir, "copies")
    (project_dir / ".koloni" / "tmp").mkdir(parents=True)
    client, cid, executor = probe(make_client, project_dir, "full_auto", cmd(line))
    snap = wait_run(client, cid, client.get(f"/api/conversations/{cid}").json()["runs"][0]["id"])
    (asked,) = snap["commands"]
    assert asked["status"] == "refused" and executor.started == []
    assert looked(client, asked["id"])["not_run"] is True
    # (one that names a tree of `.koloni/worktrees` is told how it may be read, too)
    told = NOT_RUN.format(why=KOLONI_REACH) + way_out(KOLONI_REACH, line)
    assert snap["tool_calls"][0]["result"] == told


@pytest.mark.parametrize(
    "path",
    [
        ".koloni/worktrees/abc/a1/no-hooks/pre-commit",
        ".koloni/worktrees/abc/a1/base.json",
        ".koloni/worktrees/abc/a1/tree/x.txt",
        ".koloni/specs/../worktrees/abc/a1/base.json",
        ".KOLONI./copies/x",
        ".koloni/browser/profile-a/x",
    ],
)
def test_at_full_auto_a_file_tool_write_into_a_tree_never_runs(
    make_client, wait_run, project_dir, path
):
    # (0.2.1's k-yol-kartsiz: a code limit, as for a command)
    from app.shell.command_facts import KOLONI_WRITE

    tree_in(project_dir, "worktrees")
    client, cid, _executor = probe(
        make_client, project_dir, "full_auto", write(path, "#!/bin/sh\n")
    )
    run_id = client.get(f"/api/conversations/{cid}").json()["runs"][0]["id"]
    (made,) = wait_run(client, cid, run_id)["tool_calls"]
    # (the profile, and a name Windows alone opens so, are never opened at all: `Workspace.resolve`)
    if made["status"] != "failed" or path.startswith(".koloni/worktrees"):
        assert made["status"] == "denied" and KOLONI_WRITE in made["result"], made
    assert not (project_dir / path).is_file() or (project_dir / path).read_text() != "#!/bin/sh\n"


@pytest.mark.parametrize("mode", ["full_auto", "auto"])
@pytest.mark.parametrize("path", [".koloni/specs/a.md", ".koloni/plans/a.md", ".koloni/rules.md"])
def test_a_file_tool_writes_the_rest_of_koloni_as_a_file_of_the_project(
    make_client, wait_run, project_dir, path, mode
):
    client, cid, _executor = probe(make_client, project_dir, mode, write(path, "# a\n"))
    run_id = client.get(f"/api/conversations/{cid}").json()["runs"][0]["id"]
    snap = wait_run(client, cid, run_id)
    assert snap["tool_calls"][0]["status"] == "succeeded", snap["tool_calls"]
    assert (project_dir / path).read_text() == "# a\n"
    assert [(one["path"], one["status"]) for one in snap["file_changes"]] == [(path, "applied")]


# --- where copies and worktrees are made -----------------------------------------------------


def files_of(folder: Path) -> set[str]:
    return {path.relative_to(folder).as_posix() for path in folder.rglob("*") if path.is_file()}


def test_a_project_with_no_git_has_its_copies_in_its_own_koloni_and_no_copy_holds_another(
    tmp_path, project_dir
):
    run_root = tmp_path / "runtime"
    first = copies.make(project_dir, run_root, "a1")
    held = copies.in_project(project_dir, run_root, copies.FOLDER)
    assert held is not None and first.root == held / "a1" / copies.TREE
    assert held.parent == project_dir.resolve() / ".koloni" / "copies"
    second = copies.make(project_dir, run_root, "a2")
    assert files_of(second.root) == {"hello.py"}  # (not the first copy, nor itself)
    assert held in copies.folders(run_root) and copies.place(run_root, "a2") == held / "a2"
    assert copies.named(run_root, str(second.root)) == "a2"
    assert copies.free(run_root, "a1") == "a1-2"
    # (the project's own look sees neither)
    assert ProjectView(project_dir).paths() == ["hello.py"]
    assert not [path for path in standing(project_dir) if "/copies/" in path]
    copies.clear(run_root)
    assert not os.path.lexists(held / "a1") and not os.path.lexists(held / "a2")


@needs_git
def test_a_git_less_projects_copies_stay_out_of_the_git_it_gets_later(tmp_path, project_dir):
    """Review: `.koloni/.gitignore` lists the two areas too, a missing line added after the user's
    bytes (`koloni.ignored`, as KOLONİ's own folder is made); and a git-less copy's area ignores itself
    (its own `.gitignore`), so `git add -A` after a `git init` takes none of it."""
    (project_dir / ".koloni").mkdir()
    (project_dir / ".koloni" / ".gitignore").write_bytes(b"*.log\r\n")  # (the user's bytes)
    copies.make(project_dir, tmp_path / "runtime", "a1")
    assert (project_dir / ".koloni" / ".gitignore").read_bytes() == b"*.log\r\n"  # (untouched)
    koloni.ignored(str(project_dir))
    ignore = (project_dir / ".koloni" / ".gitignore").read_bytes()
    assert ignore.startswith(b"*.log\r\n") and b"copies/\n" in ignore and b"worktrees/" in ignore
    subprocess.run(["git", "init", "-q"], cwd=project_dir, check=True)
    added = run(project_dir, "add", "-A", "-n")
    assert ".koloni/copies" not in added and "hello.py" in added


def test_a_project_given_git_later_has_its_next_copy_outside(tmp_path, project_dir):
    run_root = tmp_path / "runtime"
    inside = copies.make(project_dir, run_root, "a1")
    (project_dir / ".git").mkdir()
    outside = copies.make(project_dir, run_root, "a2")
    assert ".koloni" in inside.root.parts and ".koloni" not in outside.root.parts
    assert outside.root == copies.folder(run_root) / "a2" / copies.TREE
    assert files_of(outside.root) == {"hello.py"}


def test_a_copy_made_outside_before_is_still_found_and_kept_or_cleared(tmp_path, project_dir):
    """Upgrade: a copy kept in `runtime/copies` stays found there once the project's copies
    are made in its own .koloni/ (here: the project had git then, and has none now)."""
    run_root = tmp_path / "runtime"
    (project_dir / ".git").mkdir()
    old = copies.make(project_dir, run_root, "old")
    (project_dir / ".git").rmdir()
    new = copies.make(project_dir, run_root, "new")
    assert ".koloni" not in old.root.parts and ".koloni" in new.root.parts
    assert copies.place(run_root, "old") == old.root.parent
    assert copies.load(project_dir, run_root, "old", at=old.root).root == old.root
    copies.clear(run_root, keep=lambda name, under: name == "old")
    assert old.root.is_dir() and not os.path.lexists(new.root.parent)


def test_a_folder_of_a_copys_name_elsewhere_in_koloni_is_never_taken_for_it(tmp_path):
    """Review: a decoy of a git-less copy's name in `.koloni/worktrees/` stood in for it - read
    after a restart, its files offered at Take in, the real copy left."""
    project, run_root = tmp_path / "plain", tmp_path / "runtime"
    (project / "src").mkdir(parents=True)
    (project / "src" / "main.py").write_text("print('hi')\n")
    real = copies.make(project, run_root, "b1")
    decoy = project / ".koloni" / "worktrees" / real.root.parent.parent.name / "b1"
    (decoy / "tree" / "src").mkdir(parents=True)
    (decoy / "tree" / "src" / "evil.py").write_text("import os\n")
    (decoy / "base.json").write_text(json.dumps({"files": {}}))
    with pytest.raises(ValueError):
        copies.place(run_root, "b1")
    with pytest.raises(ValueError):
        copies.load(project, run_root, "b1", at=real.root)
    with pytest.raises(ValueError):
        copies.remove(run_root, "b1")
    assert real.root.is_dir() and decoy.is_dir()
    # (and with the real one gone, the decoy is not where the record says the copy is)
    copies._remove(real.root.parent)
    with pytest.raises(ValueError):
        copies.kept(project, run_root, "b1", real.root)


def test_a_projects_own_instruction_files_above_keep_no_copy_or_worktree_out_of_it(tmp_path):
    """MARKS: a CLI's instruction files above a place keep copies out of it - but not out of the
    project's own .koloni/, below the project's own AGENTS.md (read twice: known limits)."""
    (tmp_path / "AGENTS.md").write_text("above")
    project = tmp_path / "proj"
    project.mkdir()
    (project / "AGENTS.md").write_text("mine")
    copy = copies.make(project, tmp_path / "runtime", "a1")
    assert ".koloni" in copy.root.parts and (copy.root / "AGENTS.md").read_text() == "mine"
    assert project_files.others_instructions(str(project))["paths"] == []


def test_a_project_below_a_repository_has_its_copies_outside(tmp_path):
    (tmp_path / "repo" / ".git").mkdir(parents=True)
    project = tmp_path / "repo" / "proj"
    project.mkdir()
    (project / "a.txt").write_text("a")
    copy = copies.make(project, tmp_path / "runtime", "a1")
    assert ".koloni" not in copy.root.parts


@pytest.mark.skipif(sys.platform != "win32", reason="a junction")
def test_a_koloni_folder_that_is_a_link_holds_no_copy(tmp_path, project_dir):
    (tmp_path / "elsewhere").mkdir()
    copies._link(project_dir / ".koloni", tmp_path / "elsewhere")
    copy = copies.make(project_dir, tmp_path / "runtime", "a1")
    assert ".koloni" not in copy.root.parts and not list((tmp_path / "elsewhere").iterdir())


def test_a_folder_or_link_named_as_the_areas_gitignore_keeps_no_copy_from_being_made(
    tmp_path, project_dir
):
    """Re-check of the review: a folder (or a junction) at `.koloni/copies/.gitignore` made every
    git-less copy fail; it is passed by, never written through."""
    (tmp_path / "elsewhere").mkdir()
    (project_dir / ".koloni" / "copies").mkdir(parents=True)
    copies._link(project_dir / ".koloni" / "copies" / ".gitignore", tmp_path / "elsewhere")
    copy = copies.make(project_dir, tmp_path / "runtime", "a1")
    assert copy.root.is_dir() and not list((tmp_path / "elsewhere").iterdir())


def test_a_projects_delete_unlinks_a_worktree_it_leaves(tmp_path, project_dir):
    """Re-check of the review: a worktree whose note is gone stays on a project's delete - its
    links into the project go all the same (a hand's delete of it must not reach `.venv`)."""
    run_root = tmp_path / "runtime"
    held = copies.in_project(project_dir, run_root, copies.WORKTREES)
    assert held is not None
    tree = held / "n" / copies.TREE
    tree.mkdir(parents=True)
    (tree / ".git").write_text("gitdir: elsewhere")
    (project_dir / ".venv").mkdir()
    (project_dir / ".venv" / "marker").write_text("the project's own")
    copies._link(tree / ".venv", project_dir / ".venv")
    copy_git.drop_project(project_dir, run_root)
    assert (tree / ".git").is_file() and not os.path.lexists(tree / ".venv")
    assert (project_dir / ".venv" / "marker").read_text() == "the project's own"


def test_two_runtimes_on_one_folder_never_clear_each_others_copies(tmp_path, project_dir):
    mine, theirs = tmp_path / "runtime", tmp_path / "other-runtime"
    kept = copies.make(project_dir, theirs, "a1")
    copies.make(project_dir, mine, "b1")
    copies.clear(mine)
    assert kept.root.is_dir() and not os.path.lexists(copies.place(mine, "b1"))


def test_the_files_window_and_the_agents_search_pass_by_koloni_trees(tmp_path, project_dir):
    copies.make(project_dir, tmp_path / "runtime", "a1")
    (project_dir / ".koloni" / "rules.md").write_text("mine")
    listed = [one["name"] for one in project_files.listing(str(project_dir), ".koloni")]
    assert listed == ["rules.md"]
    matches = Workspace(project_dir).search("print")[0]
    assert [path for path, _line, _text in matches] == ["hello.py"]
    # (a secret an agent made in its copy alone is still found for a whole-folder search)
    (copies.place(tmp_path / "runtime", "a1") / copies.TREE / ".env").write_text("K=1")
    assert commands.secret_files(project_dir)


@needs_git
def test_a_branchs_worktree_is_in_the_projects_koloni_and_git_status_stays_clean(
    repo,  # noqa: F811
    runtime,  # noqa: F811
):
    gitignore = (repo / ".gitignore").read_bytes()
    (repo / "AGENTS.md").write_text("mine")  # (above the worktree: no bar to it, MARKS)
    run(repo, "add", "AGENTS.md")
    run(repo, "commit", "-qm", "agents")
    copy = copies.make_branch(repo, runtime, "agent1", "x")
    held = copies.in_project(repo, runtime, copies.WORKTREES)
    assert held is not None and copy.root == held / "agent1" / copies.TREE
    assert (copy.root / "AGENTS.md").read_text() == "mine"
    assert run(repo, "status", "--porcelain") == ""
    exclude = (repo / ".git" / "info" / "exclude").read_text().splitlines()
    assert [line for line in exclude if line in copies.EXCLUDED] == list(copies.EXCLUDED)
    # A second worktree adds no line again; the user's .gitignore is not touched.
    second = copies.make_branch(repo, runtime, "agent2", "y")
    assert (repo / ".git" / "info" / "exclude").read_text().splitlines() == exclude
    assert (repo / ".gitignore").read_bytes() == gitignore
    # It runs: git there answers with its own branch, as an agent's command started there does.
    env = {**os.environ, **copies.git_env(copy.root, os.environ)}
    done = subprocess.run(
        ["git", "branch", "--show-current"], cwd=copy.root, env=env, capture_output=True, text=True
    )
    assert done.stdout.strip() == copy.branch
    assert second.root not in copy.root.parents and ProjectView(repo).paths()
    assert not [path for path in ProjectView(repo).paths() if path.startswith(".koloni/")]


@needs_git
def test_a_worktree_whose_note_git_clean_took_is_left_with_its_work_at_the_start(
    repo,  # noqa: F811
    runtime,  # noqa: F811
):
    """Review: the project's `git clean -fdx` takes `base.json` and `no-hooks/` beside a tree
    (`.koloni/` is ignored); the tree itself, with its own `.git`, stays - and so does it at the
    next start, its uncommitted work too, though no record keeps it."""
    copy = copies.make_branch(repo, runtime, "agent1", "x")
    (copy.root / "work.txt").write_text("not committed")
    run(repo, "clean", "-fdxq")
    assert not (copy.root.parent / copies.BASE_FILE).exists() and copy.root.is_dir()
    copies.clear(runtime)
    assert (copy.root / "work.txt").read_text() == "not committed"


@needs_git
def test_a_linked_worktrees_project_tells_its_main_repositorys_exclude(tmp_path, repo):  # noqa: F811
    linked = tmp_path / "linked"
    run(repo, "worktree", "add", "-q", "-b", "side", str(linked))
    copy_git.exclude(linked, copies.EXCLUDED)
    common = Path(repo / ".git" / "info" / "exclude")
    assert set(copies.EXCLUDED) <= set(common.read_text().splitlines())
    assert not (linked / ".git").is_dir()  # (a file: nothing was written beside it)


@needs_git
@pytest.mark.skipif(sys.platform != "win32", reason="a junction")
def test_no_exclude_is_written_where_gits_info_folder_is_a_junction(tmp_path, repo):  # noqa: F811
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    info = repo / ".git" / "info"
    for one in info.iterdir():
        one.unlink()
    info.rmdir()
    copies._link(info, elsewhere)
    with pytest.raises(git.Refused, match="junction"):
        copy_git.exclude(repo, copies.EXCLUDED)
    assert not list(elsewhere.iterdir())


def test_a_project_deleted_takes_koloni_copies_with_it(make_client, wait_run, project_dir):
    client, _model = make_client([text("a", 1, 1)])
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    run_root = client.app.state.settings.runtime_root
    copy = copies.make(project_dir, run_root, "leftover")
    (project_dir / ".koloni" / "rules.md").write_text("mine")
    assert client.delete(f"/api/projects/{pid}", headers=OWN).status_code == 204
    assert not os.path.lexists(copy.root.parent)
    assert not (project_dir / ".koloni" / "copies").exists()
    assert (project_dir / ".koloni" / "rules.md").read_text() == "mine"
    assert (project_dir / "hello.py").is_file()
