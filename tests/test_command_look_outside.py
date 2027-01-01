"""C1 / C4 of the s3a fix round: the `outside` fact on EVERY line (not only one that harms) - a
private place read, an outside write, the user's settings changed - while a plain read of an
ordinary path beside the project gets none (no judge's call it did not cost before); and no false
`outside` for the project's own absolute path, a word in a `#` comment, a device or a switch."""

from pathlib import Path

import pytest

from app.shell import command_facts
from app.shell.command_facts import line_facts
from app.shell.commands import reaches_shared_git, with_cwd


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


NAMES = "if l: l += [1]\nwith open(p) as f:\n    d = {k: 1}\nfor x in c: print(x)"


@pytest.mark.parametrize(
    ("line", "told"),
    [
        # (live, 31 Dec 2026: a Coder's own measurement was refused, `l:` told as a drive)
        (f"@'\n{NAMES}\n'@ | python -", False),
        (f"@'\n{NAMES}\n'@ | Set-Content a.py", False),
        (f"python - <<'E'\n{NAMES}\nE", False),
        (f"cat > a.py <<'E'\n{NAMES}\nE", False),
        (f"python - <<'E'\n{NAMES}\nos.chdir('d:')\nE", True),
        (f"python - <<'E'\n{NAMES}\nE\ncopy a.txt D:", True),
        (f"python - <<'E'\n{NAMES}\nE\nrm -rf D:", True),
        ("bash <<'E'\ncd d:\nls\nE", True),
        # (what runs the text is read, not what else the line names)
        ("sh <<'F'\nmv build D:\nF\npython a.py", True),
        ("python a.py && sh <<'F'\ncp -r build D:\nF", True),
        ("python x.py; Invoke-Expression @'\nCopy-Item a.txt D: \n'@", True),
        ("@'\nCopy-Item a.txt D:\n'@ | Set-Content run.ps1; python x.py", True),
        ("bash <<'A'\ncp -r dist D:\ncat > t.py <<'B'\nprint(1)\nB\npython t.py\nA", True),
        ("cat <<'E' | python -\nif l: x\nE", False),
        ("copy a.txt D:", True),
    ],
)
def test_a_name_and_a_colon_in_code_is_no_drive(line, told):
    assert ("outside" in kinds(line)) == told


@pytest.mark.parametrize(
    ("line", "own"),
    [
        ("git ls-files --eol a.py b.py", True),
        ("git ls-files --stage --recurse-submodules", False),
        ('run(["git", "show", "45be8f8:a.py"], text=True)', True),
        ("run(['git', 'diff', '--stat'])", True),
        ("run(['git', 'show', 'a:b']); run(['git', 'push'])", False),
        ("run(['git', 'commit', '-m', 'x'], cwd='../main')", False),
        ("run(['git', 'diff', '--output=x'])", False),
        ("run(['git', '-C', '..', 'show', 'HEAD'])", False),
        ("run(['git', 'show', '--', '../x'])", False),
        ("run(['git', 'show'] + more)", False),
        ("run(['ssh', 'host'] + ['git', 'log'])", False),
        ("@'\nrun([\n'git'\n,'status'])\nrun(['git', 'push'])\n'@ | python -", False),
        ("run(' '.join(['git', 'log']) + '; git push', shell=True)", False),
        ("words = ['git', 'show']; words += more; run(words)", False),
    ],
)
def test_a_git_that_only_looks_from_a_script_is_its_own_work(line, own):
    assert (
        reaches_shared_git(f"python - <<'E'\n{line}\nE" if line[:4] in ("run(", "word") else line)
        == ""
    ) == own


def test_a_text_in_a_text_is_said_once():
    nested = "bash <<'A'\npython - <<'B'\nif l: pass\nB\nA\npython t.py"
    assert command_facts._names_apart(nested) == nested
    many = "python " + "<<'E'\n" * 300 + "if l:"  # (it grew by the square of them)
    assert len(command_facts._names_apart(many)) <= len(many)
