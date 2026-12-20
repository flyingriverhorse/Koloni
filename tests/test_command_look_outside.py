"""C1 / C4 of the s3a fix round: the `outside` fact on EVERY line (not only one that harms) - a
private place read, an outside write, the user's settings changed - while a plain read of an
ordinary path beside the project gets none (no judge's call it did not cost before); and no false
`outside` for the project's own absolute path, a word in a `#` comment, a device or a switch."""

from pathlib import Path

import pytest

from app.shell import command_facts
from app.shell.command_facts import line_facts
from app.shell.commands import with_cwd


def kinds(line, roots=()):
    return [kind for kind, _sentence in line_facts(with_cwd(line, "."), roots)]


@pytest.mark.parametrize(
    "line",
    [
        "cat ~/.bash_history",
        "cat ~/.config/gh/hosts.yml",
        "echo x >> ~/.bashrc",
        "Set-Content $PROFILE x",
        'cp x.bat "%APPDATA%\\Microsoft\\Windows\\Start Menu\\Programs\\Startup"',
        "cat ../.git/config",
    ],
)
def test_a_private_place_or_a_write_outside_is_told(line):
    assert "outside" in kinds(line)


@pytest.mark.parametrize(
    "line",
    ["setx PATH x", "reg add HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run /v x /d y"],
)
def test_a_change_of_the_users_settings_is_told(line):
    found = line_facts(with_cwd(line, "."))
    assert ("outside", command_facts.SETTINGS_CHANGED) in found


@pytest.mark.parametrize(
    "line",
    [
        "ls ..",
        "cat ../shared/README.md",
        "cat /usr/include/stdio.h",
        "git status",
        "npm test",
        "pytest -q",
        "go test ./...",
        "cat src/x.py",
        "git commit -m 'see /etc/hosts'",
        "sed -i '/^import os$/d' src/utils.py",
        "git switch -c feature/x",  # (a branch made: no git config told - GIT_TOLD is git's own -c)
        "git log -c",
    ],
)
def test_ordinary_lines_and_plain_reads_beside_the_project_carry_none(line):
    assert kinds(line) == []


def test_the_projects_own_absolute_path_a_comment_and_a_switch_are_not_outside(tmp_path):
    root = tmp_path / "proj"
    assert kinds(f"rm -rf {root / 'build'}", [root]) == []
    assert kinds(f"rm -rf {root / 'build'}") == ["outside"]  # (where the root is not known)
    assert kinds("rm -rf build/ # see /usr/share/doc") == []
    assert kinds("rmdir /s /q build") == []
    assert kinds("cat /dev/null > out.log") == []
    # (a copy's line naming the project it is made of: no place outside)
    assert kinds(f"cat {Path(root) / 'src' / 'a.py'}", [tmp_path / "copy", root]) == []
