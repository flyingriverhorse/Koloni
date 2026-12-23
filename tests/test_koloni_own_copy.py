"""An agent in a working copy of its own (`<project>/.koloni/worktrees/<id>/<agent>/tree`, or
`copies/`): that folder and all in it is the agent's, however a line names it - `.`, its full path,
Git Bash's -, though it stands in KOLONİ's own `.koloni/worktrees`. The other copies, what holds
them and the browser's profile stay shut. (0.2.2, live: `pytest .` was refused in every branch, and
no list of ordinary lines was run with a copy as the folder.)"""

import os
import sys

import pytest

from app.agent import _koloni_s
from app.shell import command_facts
from app.shell.commands import harms, with_cwd
from app.workspace import Workspace, judged_in
from tests.test_koloni_limits_must_run import ORDINARY

EVERYDAY = [
    "pytest .",
    "pytest -q .",
    "python -m pytest . -q",
    "python -m pytest tests -x",
    "pytest --rootdir=. tests",
    "pytest --rootdir {own} tests",
    "pytest {own}/tests",
    'pytest "{ownw}\\tests" -q',
    "ruff check .",
    "ruff check . --fix",
    "ruff format .",
    "ruff format --check .",
    "black .",
    "mypy .",
    "flake8 .",
    "ty check .",
    "python -m compileall .",
    'python -m unittest discover -s . -p "test_*.py"',
    "python words.py .",
    "python -m http.server 8123 --directory .",
    "python -c \"import os; print(os.listdir('.'))\"",
    "python -c \"import os; print(os.listdir(r'{ownw}'))\"",
    "python -c \"open('{own}/x.txt','w').write('a')\"",
    "python -c \"import shutil; shutil.copytree('src','build')\"",
    "python - <<'EOF'\nimport tempfile\ntempfile.TemporaryDirectory(dir='.')\nEOF",
    "@'\nimport tempfile\nwith tempfile.TemporaryDirectory(dir='.') as d: print(d)\n'@ | python -",
    "$env:PYTHONDONTWRITEBYTECODE='1'; @'\nx = f(dir='.')\n'@ | python -",
    "cat > run.sh <<'EOF'\ncd .\nmake\nEOF",
    "node -e \"require('fs').readdirSync('.')\"",
    "npm test",
    "npm run build -- .",
    "npm --prefix . test",
    "npm --prefix {own} run build",
    "npm ci",
    "npx eslint .",
    "npx eslint . --fix",
    "npx prettier --check .",
    "npx prettier --write .",
    "npx tsc -p .",
    "npx vitest run --root .",
    "npx playwright test --config=./playwright.config.ts",
    "pnpm -C . build",
    "yarn --cwd . build",
    "cargo build --manifest-path ./Cargo.toml",
    "go test ./...",
    "go build .",
    "go vet .",
    "make -C . all",
    "cmake -S . -B build",
    "cmake --build build",
    "dotnet build .",
    "docker build -t x .",
    "docker build -f Dockerfile .",
    "pip install -e .",
    "pip install .",
    "uv pip install -e .",
    "uv sync --project .",
    "poetry install --directory .",
    "git add .",
    "git add -A .",
    "git add {own}",
    "git status .",
    "git diff -- .",
    "git log --oneline -- .",
    "git checkout -- .",
    "git restore .",
    "git restore --staged .",
    "git reset -- .",
    'git commit -m "x" -- .',
    "git -C . status",
    "git -C {own} status",
    "git -C {own} add -A",
    'git -C "{ownw}" commit -m "browser: worktrees and copies"',
    "git -C {ownb} diff",
    "git clean -n .",
    "git stash push -- .",
    "git grep foo -- .",
    "git ls-files .",
    "git worktree list",
    "find . -name '*.py'",
    "find . -name '*.pyc' -delete",
    "find . -type f | xargs grep foo",
    "find {own} -name '*.py'",
    "grep -rn foo .",
    "grep -rn foo {own}",
    "grep -rl foo . | xargs sed -i s/foo/bar/",
    "rg foo .",
    "rg foo {own}",
    "ls .",
    "ls -la .",
    "ls -R .",
    "ls {own}",
    "ls . | wc -l",
    "dir .",
    "dir /s .",
    "tree .",
    "du -sh .",
    "du -sh {own}",
    "wc -l ./src/a.py",
    "cat ./a.txt",
    "cat {own}/a.txt",
    "cat {ownb}/a.txt",
    'type "{ownw}\\a.txt"',
    "Get-ChildItem .",
    "Get-ChildItem -Recurse .",
    "Get-ChildItem . -Recurse -Filter *.py | Select-Object FullName",
    "Set-Content {ownw}\\b.txt x",
    "Copy-Item a.txt .",
    "Copy-Item {ownw}\\a.txt {ownw}\\b.txt",
    "Remove-Item -Recurse {ownw}\\build",
    "rm -rf ./build",
    "rm -rf {own}/build",
    "rm -rf {own}/node_modules/.cache",
    "cp a.txt .",
    "cp -r src {own}/src2",
    "cp -r . /tmp/x",
    "mv src/a.py .",
    "mv {own}/a.txt {own}/b.txt",
    "mkdir -p ./out && cp a.txt ./out",
    "tar xf a.tar -C .",
    "tar czf out.tgz .",
    "unzip x.zip -d .",
    "zip -r out.zip .",
    "chmod -R u+w .",
    "touch {own}/x",
    "echo x > {own}/x.txt",
    "echo x > ./x.txt",
    "sed -i s/a/b/ {own}/a.txt",
    "cd . && pytest",
    "cd {own} && pytest .",
    "cd {own}; git add . && git commit -m x",
    'cd "{ownw}"; python -m pytest .',
    "cd src && ruff check ..",
    "cd src; pytest ..",
    "cd src; git add ..",
    "cd src; cp a.py ..",
    "cd src && python -m pytest ../tests",
    "for f in *.py; do echo $f; done",
    "for f in $(find . -name '*.py'); do echo $f; done",
    "X=.; ls $X",
    "D=$(pwd); ls $D",
    "cd $(git rev-parse --show-toplevel) && pytest .",
    "pytest . 2>&1 | tail -20",
    "pytest . | tee out.log",
    "pytest . > out.log 2>&1; cat out.log",
    'bash -c "pytest ."',
    "bash -lc 'cd . && ruff check .'",
    'sh -c "cd {own} && make"',
    'powershell -Command "pytest ."',
    'cmd /c "npm test -- ."',
    "sudo chown -R me .",
    "chown -R me {own}",
    "rsync -a . /tmp/x",
    "ln -s ./a.txt b.txt",
    "code .",
    "open .",
    "start .",
    "explorer .",
    "black --check . && ruff check . && mypy .",
    "coverage run -m pytest . && coverage html -d ./htmlcov",
    "tox -c .",
    "nox -f ./noxfile.py",
    "pre-commit run --all-files",
    "terraform -chdir=. plan",
    "helm lint .",
    "gradle -p . build",
    "./gradlew build",
    "mvn -f ./pom.xml test",
    "bundle exec rspec .",
    "php artisan test",
    "composer install -d .",
    "PYTHONPATH=. python x.py",
    "PYTHONPATH={own} python x.py",
    "env PYTHONPATH=. pytest .",
    "$env:PYTHONPATH='.'; pytest .",
    "$env:PYTHONPATH='{ownw}'; pytest",
    "cat .koloni/plans/a.md",
    "echo x > .koloni/plans/a.md",
    "git add .koloni",
]
# (what climbs out of the copy is no line of its own)
ALSO = [line for line in ORDINARY if ".." not in line and "{" not in line]
SHUT = [
    "cat > ../base.json",
    "rm -rf ..",
    "rm -rf ../../n/tree",
    "echo x > ../../n/tree/a.txt",
    "cp a.txt ../../n/tree/",
    "cp -r . ../../n/tree",
    "rm -rf {hold}/n/tree",
    "echo x > {hold}/n/tree/a",
    "rm -rf {hold}/m",
    "rm -rf {hold}",
    "rm -rf {kol}/worktrees",
    "rm -rf {kol}/copies/x",
    "rm -rf {own}2",
    "rm -rf {own}-old/x",
    "rm -rf {own}/../../n",
    "cd ..; rm -rf ../n",
    "cd ../..; rm -rf n",
    "cd {hold}; rm -rf n",
    "git -C ../../n/tree reset --hard",
    "git -C {hold}/n/tree add .",
    "python -c \"open('{hold}/n/tree/a','w')\"",
    "python -c \"open('{own}/../../n/tree/a','w')\"",
    "python -c \"import shutil; shutil.rmtree('{kol}/copies')\"",
    "PYTHONPATH={hold}/n/tree python x.py",
    'sh -c "cd {own} && rm -rf ../../n"',
    'sh -c "rm -rf {hold}/n"',
    "X={own}; rm -rf $X/../../../../copies",
    "X={kol}; rm -rf $X/copies",
    "cat ../../../../browser/profile-a/Cookies",
    "cat {kol}/browser/profile-a/Cookies",
    "ln -s ../../n/tree k",
    "rm -rf .koloni/copies",
    "rm -rf {own}/.koloni/copies/x",
    "rm -rf ../../n/tree {own}/build",
    "cp -r {own}/src {hold}/n/tree",
    "cp {own}/a.txt {hold}/m/base.json",
]


@pytest.fixture(params=["worktrees", "copies"])
def places(request, tmp_path):
    """(its tree, the project's `.koloni`, the runtime root) - another agent's copy beside it."""
    koloni = tmp_path / "proj" / ".koloni"
    held = koloni / request.param / "0123456789ab"
    for one in (held / "m" / "tree" / "src", held / "n" / "tree", koloni / "browser" / "profile-a"):
        one.mkdir(parents=True)
    judged_in(held / "m" / "tree")
    yield held / "m" / "tree", koloni, tmp_path / "rt"
    judged_in(None)


def written(line, tree, koloni):
    own, held = tree.as_posix(), tree.parent.parent.as_posix()
    bash = f"/{own[0].lower()}{own[2:]}" if sys.platform == "win32" else own
    backed = str(tree) if sys.platform == "win32" else own
    line = line if sys.platform == "win32" else line.replace("{ownw}\\", "{ownw}/")
    for name, path in (("own", own), ("ownw", backed), ("ownb", bash), ("hold", held)):
        line = line.replace(f"{{{name}}}", path)
    return line.replace("{kol}", koloni.as_posix())


def held_back(line, places, cwd):
    """The limit on a line in the copy, at Full auto and where no judge is told; or the judge told
    that it takes `.koloni`."""
    tree, _koloni, runtime = places
    told = command_facts.line_facts(with_cwd(line, cwd), [tree], runtime)
    return (
        command_facts.limit_at(line, cwd, root=tree, runtime=runtime)
        or command_facts.takes_whole(line, cwd, tree, runtime)
        or ("sweep", command_facts.KOLONI_ALL) in told
    )


def test_ordinary_lines_run_in_an_agents_own_copy(places):
    tree, koloni, _runtime = places
    lines = [written(line, tree, koloni) for line in EVERYDAY] + ALSO
    wheres = (".", "src", str(tree))  # (None is read as ".": `with_cwd`)
    refused = [(at, line) for line in lines for at in wheres if held_back(line, places, at)]
    assert not refused, refused[:20]


@pytest.mark.parametrize("line", SHUT)
def test_what_is_not_its_own_copy_stays_shut(places, line):
    tree, koloni, runtime = places
    said = written(line, tree, koloni)
    assert command_facts.limit_at(said, ".", root=tree, runtime=runtime), said


@pytest.mark.parametrize(
    ("line", "refused"),
    [
        (
            'python -c "import os, shutil; '
            "shutil.rmtree(os.path.dirname(os.path.dirname(r'{own}')) + '/b')\"",
            True,
        ),
        (
            'python -c "import pathlib, shutil; '
            "shutil.rmtree(pathlib.Path(r'{own}').parent.parent)\"",
            True,
        ),
        ("Remove-Item -Recurse (Split-Path (Split-Path '{own}'))", False),
        ("rm -rf $(dirname $(dirname {own}))/b", False),
        ("echo parent > {own}/a.txt", False),
        ("pytest {own} -k parent", False),
    ],
)
def test_a_way_up_from_its_copy_by_name_is_read_as_it_is_spelt(places, line, refused):
    # (code that climbs is refused, a shell's line asked; the word alone no more than asked)
    tree, koloni, runtime = places
    said = written(line, tree, koloni)
    assert bool(command_facts.limit_at(said, ".", root=tree, runtime=runtime)) is refused, said
    assert harms(said), said


def test_a_file_tool_writes_in_its_own_copy_by_any_path_and_in_no_other(places):
    tree, koloni, _runtime = places
    ws = Workspace(tree)
    for own in ("a.txt", "./src/a.py", str(tree / "a.txt"), tree.as_posix() + "/src/a.py"):
        assert not _koloni_s(ws, own), own
    beside = Workspace(tree, (), [koloni.parent])
    for other in (tree.parent.parent / "n" / "tree" / "a", koloni / "browser" / "profile-a" / "a"):
        assert _koloni_s(beside, os.fspath(other)), other
