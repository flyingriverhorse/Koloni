"""G36 / G37: KOLONİ's own browser keeps its profile in its own folder
(`.koloni/browser/profile-<agent>`: cookies, saved logins, `Local State`'s key). It is not the
project's files: no agent's tool reads or lists it, a command naming it is asked as a secret's, and
a look for the folder's secret files counts it as one - in a branch's worktree too. Its
screenshots (`shots/`) are no secret."""

from pathlib import Path

import pytest

from app.shell.commands import harms, names_secret
from app.workspace import Workspace, WorkspaceError, secret_files

PROFILES = [
    ".koloni/browser/profile-ab12",
    ".koloni/worktrees/coder/.koloni/browser/profile-ab12",  # (a branch agent's)
    # (where a KOLONİ before 0.2.1 kept it: a profile left by a killed one is fenced still)
    ".koloni/tmp/browser/profile-ab12",
]


def profile(root: Path, at: str) -> Path:
    folder = root.joinpath(*at.split("/"))
    (folder / "Default").mkdir(parents=True)
    (folder / "Local State").write_text('{"os_crypt": "made-up KEYWORD"}', encoding="utf-8")
    (folder / "Default" / "Login Data").write_text("made-up KEYWORD", encoding="utf-8")
    shots = folder.parent / "shots"
    shots.mkdir()
    (shots / "page.txt").write_text("a shot's KEYWORD", encoding="utf-8")
    (root / "app.py").write_text("KEYWORD = 1\n", encoding="utf-8")
    return folder


@pytest.mark.parametrize("at", PROFILES)
def test_no_tool_of_an_agent_opens_the_profile(tmp_path, at):
    folder = profile(tmp_path, at)
    ws = Workspace(tmp_path)
    for path in (f"{at}/Local State", f"{at}/Default/Login Data", at):
        with pytest.raises(WorkspaceError, match="browser profile"):
            ws.resolve(path)
    with pytest.raises(WorkspaceError, match="browser profile"):
        ws.read_text(f"{at}/Local State")
    listed = [name for name, _kind, _size in ws.list_dir(str(Path(at).parent))]
    assert listed == ["shots"]  # (the screenshots beside it: the user's, free)
    assert ws.read_text(f"{Path(at).parent.as_posix()}/shots/page.txt") == "a shot's KEYWORD"
    assert folder.is_dir()


def test_the_search_tool_never_reads_the_profile(tmp_path):
    profile(tmp_path, PROFILES[0])
    matches, _cut, _secrets, _big = Workspace(tmp_path).search("KEYWORD")
    assert sorted(path for path, _n, _line in matches) == [
        ".koloni/browser/shots/page.txt",
        "app.py",
    ]


@pytest.mark.parametrize("at", PROFILES)
def test_a_look_for_secret_files_counts_the_profile_as_one(tmp_path, at):
    # (one entry, never its many files: a long list fails every git read closed - MOST_LOOKED)
    profile(tmp_path, at)
    assert secret_files(tmp_path) == [at]


# Each spelling of a path into it - relative or full, Windows' or POSIX's - on every platform.
NAMED = [
    "Get-Content '.koloni\\browser\\profile-ab12\\Local State'",
    "cat .koloni/browser/profile-ab12/Default/Cookies",
    "type C:\\p\\.koloni\\browser\\profile-ab12\\Default\\Cookies",
    "cat /home/u/p/.koloni/browser/profile-ab12/Default/Cookies",
    "cat .koloni/worktrees/coder/.koloni/browser/profile-ab12/Local*",
]


@pytest.mark.parametrize("line", NAMED)
def test_a_command_naming_the_profile_is_asked_as_a_secrets(line):
    assert names_secret(line) and harms(line), line


@pytest.mark.parametrize(
    ("line", "asked"),
    [
        # (k-canli-2a review 4: a glob keeps a search off the profile's files - no extension)
        ("rg KEYWORD -g '*.py'", False),
        ("grep -r KEYWORD . --include=*.py", False),
        ("grep -rn KEYWORD --include='*.py' .", False),
        ("rg KEYWORD", True),
        ("grep -r KEYWORD .", True),
        ("rg KEYWORD -g '*'", True),
        # (second review 5: a glob that names the profile's own files reaches them)
        ("grep -r KEYWORD . --include='Local*'", True),
        ("grep -r KEYWORD . --include=Cookies", True),
        ("grep -r KEYWORD . --include=Preferences", True),
        ("grep -r KEYWORD . --include='Login*'", True),
        ("rg KEYWORD -g 'Web*'", True),
        ("grep -r KEYWORD . --include='His*'", True),
        # (31 Dec 2026, live: the tests alone were read, and it was refused as the whole folder)
        ('gci tests -Recurse -File | % { "== $($_.Name)"; Get-Content $_.FullName }', False),
        ("Get-ChildItem tests -Recurse | ForEach-Object { gc $_ }", False),
        ("Get-ChildItem -Recurse -File | ForEach-Object { Get-Content $_.FullName }", True),
        ("gci -Path tests,. -Recurse | % { gc $_ }", True),
        ("gci tests -Recurse | % { gc $_.FullName; gc $env:X }", True),
        ("rg KEYWORD -g '*.log'", False),  # (known limit: its binary site storage, by extension)
    ],
)
def test_a_search_narrowed_by_a_glob_does_not_reach_the_profile(tmp_path, line, asked):
    from app.shell.commands import search_reason

    (tmp_path / "tests").mkdir()  # (one that is not there is no folder read off the line)
    profile(tmp_path, PROFILES[0])
    assert bool(search_reason(line, tmp_path)) is asked, line


@pytest.mark.parametrize(
    "line", ["cat .koloni/browser/shots/a.png", "Get-ChildItem .koloni\\browser\\shots"]
)
def test_its_screenshots_are_no_secret(line):
    # (in `.koloni/` since k-tmp-sil: a command's read of them goes to the judge as `.koloni`'s, no
    # secret's - the agent is shown a screenshot by its tool, as the user is)
    assert not names_secret(line), line
