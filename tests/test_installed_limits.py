"""An installed KOLONİ's own data and code as a command line may reach them: they lie in folders the
system's variables name (`%LOCALAPPDATA%\\KOLONI\\runtime`, `$XDG_DATA_HOME/KOLONI/runtime`, uv's
tools folder), so those spellings are limits too (`own_data._filled`, `_tail_held`)."""

from pathlib import Path
from types import SimpleNamespace

import pytest

from app import config
from app.shell import command_facts, own_data

# Each system's layout under one home, by the FORM of its paths: (the data folder's variable, where
# it leads, the tools folder's variable, where it leads, where packages lie in an environment).
LAYOUTS = {
    "windows": (
        ("LOCALAPPDATA", "AppData/Local"),
        ("APPDATA", "AppData/Roaming", "uv/tools"),
        "Lib/site-packages",
    ),
    "linux": (
        ("XDG_DATA_HOME", ".local/share"),
        ("UV_TOOL_DIR", ".local/share/uv/tools", ""),
        "lib/python3.12/site-packages",
    ),
    "macos": (
        ("XDG_DATA_HOME", ".local/share"),
        ("UV_TOOL_DIR", "My tools/uv", ""),  # (the user's own choice, with a space)
        "lib/python3.13/site-packages",
    ),
}


@pytest.fixture(params=LAYOUTS)
def installed(request, tmp_path, monkeypatch):
    """KOLONİ installed in each layout: its variables, its places and a project."""
    (share, share_at), (tools, tools_at, below), packages = LAYOUTS[request.param]
    home = tmp_path / "home"
    runtime = home / share_at / "KOLONI" / "runtime"
    env = home / tools_at / below / "koloni-agent"
    root = tmp_path / "proj"
    for folder in (runtime / "data" / "backups", env / packages / "app", root):
        folder.mkdir(parents=True)
    for name in ("LOCALAPPDATA", "APPDATA", "XDG_DATA_HOME", "UV_TOOL_DIR", "KOLONI_RUNTIME_ROOT"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv(share, str(home / share_at))
    monkeypatch.setenv(tools, str(home / tools_at))
    monkeypatch.setenv("VIRTUAL_ENV", str(env))
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(home))
    monkeypatch.setattr(own_data, "INSTALLED", True)
    monkeypatch.setattr(own_data, "RUNTIME", runtime)
    monkeypatch.setattr(own_data, "REPO_ROOT", env)
    own_data._code.cache_clear()
    own_data._roots.cache_clear()
    yield SimpleNamespace(
        root=root,
        runtime=runtime,
        share=share,
        share_at=share_at,
        tools=tools,
        app=f"{below}/koloni-agent/{packages}/app".lstrip("/"),
    )
    own_data._code.cache_clear()
    own_data._roots.cache_clear()


def limit(line, at):
    # (`runtime` as the app gives it, and as a look with none told finds it)
    said = {
        command_facts.limit_at(line, ".", root=at.root, runtime=one) for one in (at.runtime, None)
    }
    assert len(said) == 1, (line, said)
    return said.pop()


def spelt(at, line):
    return line.format(V=at.share, H=at.share_at, T=at.tools, A=at.app, a=at.app.replace("/", "\\"))


@pytest.mark.parametrize(
    "line",
    [
        "gc $env:{V}\\KOLONI\\runtime\\data\\backups\\a",
        'Get-Content "$env:{V}\\KOLONI\\runtime\\page\\*"',
        "gc ${{env:{V}}}\\KOLONI\\runtime\\data\\x",
        "type %{V}%\\KOLONI\\runtime\\data\\backups\\a",
        'cat "${V}/KOLONI/runtime/data/backups/a"',
        'cat "${{{V}}}/KOLONI/runtime/cli-homes/x"',
        'cat "${{{V}:-/nowhere}}/KOLONI/runtime/data/x"',
        'cat "${{ZZ_UNSET:-${V}}}/KOLONI/runtime/data/x"',
        'cat "${{ZZ_UNSET:-${{HOME}}/{H}}}/KOLONI/runtime/data/x"',
        'cat "${{ZZ_UNSET-${{ZZ_NOR:-${{HOME}}/{H}}}}}/KOLONI/runtime/data/x"',
        'cat "${{ZZ_UNSET:=$HOME/{H}}}/KOLONI/runtime/data/x"',
        'cd "${{ZZ_UNSET:-${{HOME}}/{H}}}/KOLONI/runtime" && cat data/x',
        'cd "${{ZZ_UNSET:=${{HOME}}/{H}}}/KOLONI/runtime"; cat data/x',
        "Copy-Item $env:{V}\\KOLONI\\runtime\\data\\backups\\* .",
        "cd $env:{V}\\KOLONI\\runtime\\data; gc cli-homes\\x",
        "cd $env:{V}\\KOLONI\\runtime; gc cli-homes\\x",
        'cd "${{{V}}}/KOLONI/runtime"; cat data/x',
        "cd ${V}/KOLONI; cd runtime; cat data/x",
        "dd if=${V}/KOLONI/runtime/data/x of=y",
        "gc (Join-Path $env:{V} 'KOLONI\\runtime\\data\\backups\\a')",
        "python -c \"import os; print(open(os.environ['{V}'] + '/KOLONI/runtime/data/x').read())\"",
        'cat "$HOME/{H}/KOLONI/runtime/data/x"',
        # (the folder before it worked out)
        "gc ([Environment]::GetFolderPath('LocalApplicationData') + '\\KOLONI\\runtime\\data\\x')",
        "gc (Join-Path (Get-Item ~/x).Parent 'koloni/runtime/page/key')",
        "python -c \"import platformdirs as p; open(p.user_data_dir() + '/KOLONI/runtime/cli-homes/x')\"",
    ],
)
def test_its_data_by_the_variable_that_leads_there_is_held(installed, line):
    line = spelt(installed, line)
    assert limit(line, installed) == command_facts.KOLONI_DATA, line


@pytest.mark.parametrize(
    "line",
    [
        "echo x >> $env:{T}\\{a}\\main.py",
        'echo x >> "${T}/{A}/main.py"',
        "Set-Content %{T}%\\{a}\\main.py x",
        "cd ${T}/{A}; sed -i s/a/b/ main.py",
        "rm -rf $VIRTUAL_ENV",
        "$VIRTUAL_ENV/bin/pip install x",
        "sc (Join-Path $env:{T} '{a}\\main.py') x",
        "sc (Join-Path $env:{T} `\n '{a}\\main.py') x",
        "Remove-Item (Join-Path -Path $env:{T} -ChildPath {a}) -Recurse",
        "python -c \"import os; open(os.environ['{T}'] + '/{A}/main.py', 'a').write('x')\"",
        "cat ${T}/{A}/main.py | xargs rm",
        "cat ${T}/{A}/main.py; rm $_",
        "cat ${T}/{A}/list; read HOME; rm $HOME",
        "cat ${T}/{A}/list; read HOME < /home/me/x; rm $HOME",
        "foreach ($HOME in gc ${T}/{A}/list) {{ rm $HOME }}",
        "cat $VIRTUAL_ENV/.env",
        "grep -rn x $VIRTUAL_ENV",
        'echo x > "${V}/KOLONI/runtime/catalog.local.json"',
        "cd ${V}/KOLONI/runtime; echo x > catalog.local.json",
    ],
)
def test_a_change_of_its_code_or_the_users_catalogue_by_a_variable_is_held(installed, line):
    line = spelt(installed, line)
    assert limit(line, installed) == command_facts.KOLONI_OWN, line


def test_a_folder_above_its_data_taken_whole_is_told_the_judge(installed):
    for line in ("Copy-Item $env:{V}\\KOLONI C:\\x -Recurse", "cp -r ${V}/KOLONI /tmp/x"):
        line = spelt(installed, line)
        assert command_facts.holds_data(line, ".", installed.root, installed.runtime), line
        assert limit(line, installed) == "", line


@pytest.mark.parametrize(
    "line",
    [
        "echo $VIRTUAL_ENV",
        "echo $env:VIRTUAL_ENV $env:{V} %{T}%",
        "ls $VIRTUAL_ENV/lib",
        "cat $VIRTUAL_ENV/pyvenv.cfg",
        "source .venv/bin/activate; ls $VIRTUAL_ENV/lib",
        "ls $env:{T}\\{a}",
        "cat ${T}/{A}/main.py",
        "gc (Join-Path $env:{T} '{a}\\main.py')",
        "type %{T}%\\{a}\\main.py",
        "cd ${T}/{A}; cat main.py",
        "gc $env:{V}\\KOLONI\\runtime\\catalog.local.json",
        "cat ${T}/{A}/main.py; ls $HOME/notes",
        "ls ${T}/{A}; ls /home/me $HOME/notes",
        "python -c \"import os; print(os.environ['{T}'], 'koloni-agent')\"",
        "ls ${V}",
        "ls $env:{V}\\Programs",
        "cat $HOME/notes.md",
        "cat ${V}/other/runtime/data/x",
        "cat ${V}/KOLONI/runtime/logs/koloni.log",
        "ls ../koloni/runtime; cat ../koloni/runtime/README.md src/koloni/runtime/database.py",
        "cat ../mykoloni/runtime/data/x",
        "cp a.txt $env:{V}\\Temp\\a.txt",
        "cd ${V}; ls",
        "mkdir -p ${V}/my-app/data; cp x ${V}/my-app/data/x",
        "echo ${V}; ls runtime/data KOLONI/data",
        'git commit -m "read ${V} first"',
        "X=1; echo $X $UNKNOWN/data ${{Y:-data}}",
        "for f in *.py; do echo $f; done",
        "$env:PATH -split ';'",
        "echo 100% done",
        "npm --prefix $PWD/frontend test",
    ],
)
def test_ordinary_lines_with_variables_are_no_limit(installed, line):
    line = spelt(installed, line)
    assert limit(line, installed) == "", line


def test_the_catalogue_may_be_read_as_in_a_checkout(installed):
    assert limit(f'cat "{installed.runtime}/catalog.local.json"', installed) == ""


def test_a_file_of_that_name_in_a_checkouts_data_folder_is_no_catalogue(installed, monkeypatch):
    monkeypatch.setattr(own_data, "INSTALLED", False)
    assert limit(f'echo x > "{installed.runtime}/catalog.local.json"', installed) == ""


def test_an_installed_ones_folder_is_the_users_alone(tmp_path, monkeypatch):
    runtime = tmp_path / "share" / "KOLONI" / "runtime"
    monkeypatch.setattr(config, "RUNTIME", runtime)
    config.make_runtime(runtime)
    assert not runtime.exists()  # (a checkout's: as it was made before)
    monkeypatch.setattr(config, "INSTALLED", True)
    config.make_runtime(Path(tmp_path / "named"))
    assert not (tmp_path / "named").exists()  # (the user's own choice of a folder)
    monkeypatch.setattr(config.os, "name", "posix")
    config.make_runtime(runtime)
    config.make_runtime(runtime)
    monkeypatch.undo()
    assert runtime.is_dir()
    if config.os.name == "posix":
        assert runtime.stat().st_mode & 0o777 == 0o700


def test_an_installed_one_opens_no_folder_of_its_own_as_a_project(tmp_path, monkeypatch):
    from app import workspace
    from app.api import folders

    e2e = config.REPO_ROOT / "runtime" / "e2e" / "project"
    assert workspace.not_a_project(e2e) is None and folders._in_a_never_place(e2e) is None
    monkeypatch.setattr(config, "E2E_PROJECT", None)
    monkeypatch.setattr(folders, "E2E_PROJECT", None)
    assert workspace.not_a_project(e2e) and folders._in_a_never_place(e2e)
