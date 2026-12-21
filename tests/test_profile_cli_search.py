"""k-canli-2a-3, measured with a real Claude Code: its own Grep given `.koloni/tmp` read KOLONİ's
browser profile (then `.koloni/tmp/browser/profile-<agent>`, `.koloni/browser/` since 0.2.1: its
`Local State`, `Default/Preferences`) with no card, while a shell's `rg ... .koloni/tmp` was asked. A CLI's own search or listing that
reaches the profile is asked now as a secret's read is; one of the project's root stays free (the
CLIs' tools pass a hidden folder by - measured), and `shots/` too."""

from pathlib import Path, PureWindowsPath

import pytest

from app.agent.approvals_mixin import _profiles_reached
from app.workspace import SECRET_CARD
from app.workspace.browser_profile import reached
from tests.test_claude_control_scenarios import pending, verdicts
from tests.test_claude_native import (
    ORIGIN,
    claude_app,  # noqa: F401  (a fixture)
    start,
)

PROFILE = ".koloni/browser/profile-ab12"


def profile(root: Path, at: str = PROFILE) -> None:
    folder = root.joinpath(*at.split("/"))
    (folder / "Default").mkdir(parents=True)
    (folder / "Local State").write_text("MARKER", encoding="utf-8")
    (folder / "Default" / "Preferences").write_text("MARKER", encoding="utf-8")
    (folder / "Default" / "000003.log").write_text("MARKER", encoding="utf-8")
    (folder.parent / "shots").mkdir()
    (folder.parent / "shots" / "a.txt").write_text("MARKER", encoding="utf-8")
    (root / "notes.md").write_text("MARKER\n", encoding="utf-8")


def tool(name, **given):
    return {"tool": name, "input": given, "result": "x"}


@pytest.mark.parametrize(
    "asked",
    [
        # (the measured call)
        tool(
            "Grep", pattern="MARKER", path=".koloni/browser", output_mode="content", **{"-n": True}
        ),
        tool("Grep", pattern="MARKER", path="PROJECT/.koloni/browser"),
        tool("Grep", pattern="MARKER", path=".koloni"),
        tool("Grep", pattern="MARKER", path=".koloni/browser"),
        tool("Grep", pattern="MARKER", glob="**/Local State"),
        tool("Glob", pattern=".koloni/browser/**"),
        tool("Glob", pattern="**/Cookies", path=".koloni/browser"),
        tool("LS", path=".koloni/browser"),
    ],
)
def test_a_clis_own_search_or_listing_that_reaches_the_profile_is_a_card(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
    asked,
):
    profile(project_dir)
    client, provider, _ = claude_app([asked, {"say": "done"}])
    cid, run_id = start(client, project_dir, provider, "full_auto")
    _snap, (card,) = pending(client, cid)
    assert card["why_asked"] == SECRET_CARD and "profile-ab12" in card["arguments"], card
    client.post(f"/api/tool-calls/{card['id']}/reject", headers={"Origin": ORIGIN})
    wait_run(client, cid, run_id, timeout=20)
    assert verdicts(claude_app) == ["deny"]


@pytest.mark.parametrize(
    "asked",
    [
        # (the measured call of the project's root: its Grep passes `.koloni` by)
        tool("Grep", pattern="MARKER", path="PROJECT", output_mode="content", **{"-n": True}),
        tool("Grep", pattern="MARKER"),
        tool("Grep", pattern="MARKER", path=".koloni/browser/shots"),
        tool("Grep", pattern="MARKER", glob="**/*.py"),
        tool("Glob", pattern="**/*.md"),
        tool("LS", path=".koloni/browser/shots"),
    ],
)
def test_a_search_of_the_root_or_of_the_screenshots_is_no_card(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
    asked,
):
    profile(project_dir)
    client, provider, _ = claude_app([asked, {"say": "done"}])
    cid, run_id = start(client, project_dir, provider, "full_auto")
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"
    assert verdicts(claude_app) == ["allow"]


def inside_of(root: Path):
    """`AgentRunner._approve`'s `inside`, as it reads a path in a folder with no KOLONİ place."""

    def inside(named: str) -> tuple[Path, str | None]:
        target = Path(named) if Path(named).is_absolute() else root / named
        real = target.resolve()
        return target, real.relative_to(root.resolve()).as_posix()

    return inside


@pytest.mark.parametrize(
    ("tool_name", "given", "held"),
    [
        ("Grep", {"path": ".koloni/browser"}, True),
        ("Grep", {"path": "."}, False),
        ("Glob", {"pattern": ".koloni/browser/**"}, True),
        ("LS", {"path": ".koloni"}, True),
        ("Read", {"file_path": ".koloni/browser"}, True),  # (Copilot's view of a folder lists it)
        ("Read", {"file_path": "notes.md"}, False),
        ("Grep", {"path": ".koloni/browser/shots"}, False),
    ],
)
def test_a_worktrees_own_browser_folder_is_held_as_the_projects(tmp_path, tool_name, given, held):
    # (an agent on a branch works in its worktree: its own `.koloni/browser` holds its browser's
    # profile; from the project, the worktree's is past a hidden `.koloni` again)
    tree = tmp_path / ".koloni" / "worktrees" / "coder" / "tree"
    tree.mkdir(parents=True)
    profile(tree)
    found = _profiles_reached(tool_name, given, tree, inside_of(tree))
    assert found == ([PROFILE] if held else []), found
    whole = _profiles_reached("Grep", {"path": ".koloni/worktrees"}, tmp_path, inside_of(tmp_path))
    assert whole == []  # (past the worktree's own `.koloni`: the tool passes it by)


@pytest.mark.parametrize(
    "named",
    [
        ".koloni/browser",
        ".KOLONI/Browser",
        PureWindowsPath(r".koloni").as_posix(),
        PureWindowsPath(r".koloni\browser").as_posix(),
        ".koloni/browser/",
    ],
)
def test_the_profile_is_reached_by_its_folders_in_any_spelling(named):
    assert reached(named, PROFILE)
    assert reached(named, f".koloni/worktrees/x/tree/{PROFILE}") is False


@pytest.mark.parametrize(
    ("glob", "held"),
    [
        (".koloni/**", True),
        ("**/Cookies", True),
        ("**/Local State", True),
        ("Login*", True),
        ("**/*.py", False),
        ("*", False),
        ("*.log", False),  # (known limit: its binary site storage, by extension)
    ],
)
def test_a_glob_reaches_the_profile_only_where_it_names_into_it(glob, held):
    assert reached(".", PROFILE, glob) is held
