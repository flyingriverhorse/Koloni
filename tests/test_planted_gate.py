"""The command gate's "a program an agent wrote" (`command_runner._planted`): a rule, a yes given
before or a trigger's leave matches a line by its text, in any folder - so a line whose program, or a
module or setting it reads, is a file an agent wrote on record (any turn's, while the file still
holds it) is never covered by one: at Full auto its judge looks at it. And what a card offers as a
rule covers nothing more than its line (`commands.matches`). (Until 0.2.1 these lived beside Code
style and types, in `test_proof_style`; they went on when KOLONİ's own checks went.)"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from app.shell import planted
from app.shell.cards import PLANTED, PLANTED_READ
from app.shell.command_runner import _planted
from app.shell.planted import planted_in
from tests.conftest import migrated_copy, scaled
from tests.fakes import ScriptedExecutor
from tests.keyed import OWN
from tests.test_agent_writes import wait_status, write
from tests.test_chat_flow import PASS, begin, text
from tests.test_judge_scenarios import judging  # noqa: F401  (a fixture)


def ran(place: str) -> str:  # (a card's words where an agent wrote what a line runs: W2, W6)
    return PLANTED.format(place=place)


def reads(place: str) -> str:  # (N9: ...where it wrote a file the line may read or load)
    return PLANTED_READ.format(place=place)


RUFF = ".venv/Scripts/ruff.exe" if sys.platform == "win32" else ".venv/bin/ruff"
FIXED_LINE = f"{RUFF} check --no-cache --output-format=concise"
NODE = "node_modules/.bin/eslint.cmd" if sys.platform == "win32" else "node_modules/.bin/eslint"
TSC = NODE.replace("eslint", "tsc")
TSC_LINE = f"{TSC} --noEmit --pretty false --incremental false -p tsconfig.json"
# (0.1.7's Code style line of tsc, word for word: what writes nothing whatever its settings say)
TSC_WORDS = (
    "--noEmit --pretty false --incremental false -p tsconfig.json"
    " --composite false --generateTrace null"
)


def eslint_in(root: Path, folder: str) -> None:
    """`folder` with eslint set up and installed - the project's own, from before the turn."""
    (root / folder / "node_modules" / ".bin").mkdir(parents=True)
    (root / folder / NODE).write_text("@echo the project's\n", encoding="utf-8")
    (root / folder / "eslint.config.js").write_text("export default []\n", encoding="utf-8")


def _copy_db(tmp_path, writes: dict[str, str], status: str = "in_copy"):
    """A project in `tmp_path/p` whose agent wrote `writes` on record (`status`) - and the copy
    `tmp_path/copy` that holds them."""
    from app.db.models import Agent, Conversation, FileChange, Project
    from app.db.models import Run as RunRow
    from app.db.session import make_engine, make_session_factory
    from app.workspace import sha256_text

    migrated_copy(tmp_path / "k.db")  # (one migration a run: 30 s a test on Windows CI)
    factory = make_session_factory(make_engine(tmp_path / "k.db"))
    (tmp_path / "p").mkdir()
    for rel, said in writes.items():
        (tmp_path / "copy" / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / "copy" / rel).write_text(said, encoding="utf-8")
    with factory() as session:
        session.add(Project(id="p", name="p", root_path=str(tmp_path / "p")))
        session.flush()
        session.add(Conversation(id="c", project_id="p"))
        session.flush()
        session.add(RunRow(id="r", conversation_id="c", status="completed"))
        session.flush()
        session.add(Agent(id="a", run_id="r", role_name="Coder", tools=[]))
        session.flush()
        for rel, said in writes.items():
            session.add(
                FileChange(
                    run_id="r",
                    agent_id="a",
                    path=rel,
                    kind="create",
                    after_content=said,
                    after_sha=sha256_text(said),
                    status=status,
                )
            )
        session.commit()
    return factory


# --- what a card offers as a rule, and what it covers -------------------------------------------


def test_the_rule_a_card_offers_is_the_line_koloni_runs_and_covers_nothing_more(tmp_path):
    from app.shell.commands import matches, suggest_prefix

    py = "a.py"
    lines = {
        "ruff": f"{RUFF} check --no-cache --output-format=concise ./{py}",
        "mypy": f"{RUFF.replace('ruff', 'mypy')} --no-error-summary --no-pretty "
        f"--cache-dir=.mypy_cache ./{py}",
        "eslint": f"{NODE} --format stylish --no-color ./a.js",
        "tsc": f"{TSC} {TSC_WORDS}",
    }
    escapes = {
        "ruff": ["--config C:/x/evil.toml", "--output-file C:/x/out.txt", "-o C:/x/out.txt",
                 "--fix", "--fix-only", "--unsafe-fixes", "--add-noqa"],
        "mypy": ["--python-executable C:/x/evil.exe", "--config-file C:/x/evil.ini",
                 "--cache-dir C:/x", "--junit-xml C:/x/out.xml", "--html-report C:/x",
                 "--txt-report ../x", "--install-types --non-interactive"],
        "eslint": ["--resolve-plugins-relative-to C:/x", "-c C:/x/evil.js", "--rulesdir C:/x",
                   "-o C:/x/out.txt", "--config C:/x/evil.js", "--fix", "--plugin evil",
                   "--parser C:/x/p.js", "--format ./evil.js", "-f C:/x/f.js", "--format=x",
                   "--init", "--inspect-config", "--suppress-all", "--suppress-rule no-x",
                   "--prune-suppressions", "--suppressions-location C:/x/s.json",
                   "--cache --cache-file C:/x/c",
                   # (eslint's optionator refuses these spellings - covered by none all the same)
                   "--Format ./x.js", "--outputFile C:/x/o.txt", "--inspectConfig", "--Fix",
                   "--resolvePluginsRelativeTo C:/x", "--Plugin x", "--Config C:/x/c.js"],
        # (tsc reads its options in any case - measured, 5.9)
        "tsc": ["--outDir C:/x", "-p C:/x/tsconfig.json", "--generateTrace C:/x",
                "--generateCpuProfile C:/x/p.cpuprofile", "--OUTDIR C:/x", "--generatetrace C:/x",
                "-P C:/x/tsconfig.json", "--generateTrace .",
                # (the review's: each wrote outside with a tsconfig that asks for it; `FALSE` is
                # true to tsc)
                "--incremental", "--incremental true", "--INCREMENTAL", "--incremental FALSE",
                "--noEmit false", "--composite null", "--composite", "-b", "--build", "-B"],
    }  # fmt: skip
    assert suggest_prefix("./node_modules/.bin/eslint --format stylish ./a.js") == (
        "./node_modules/.bin/eslint --format stylish"
    )
    for tool, line in lines.items():
        offered = suggest_prefix(line)
        fixed = line.split(" ./")[0]
        assert offered == fixed, (tool, offered)
        assert matches(line, offered)  # (the line it was offered for)
        if " ./" in line:  # (and the same line on other files)
            assert matches(f"{fixed} ./b.py ./c.py", offered)
        program = line.split()[0]
        for escape in escapes[tool]:
            assert not matches(f"{fixed} {escape} ./b.py", offered), (tool, escape)
            # (nor an older rule of the bare program's)
            assert not matches(f"{program} {escape} ./b.py", program), (tool, escape)
        assert matches(line, program), tool  # (which covers the line itself)
    # (eslint's own formatter loads nothing; a rule that says `--fix` itself covers it; another
    # program's option of the same letter is never eslint's or pytest's harmless one)
    assert matches(f"{NODE} --format json ./a.js", NODE)
    assert matches(f"{NODE} -f json ./a.js", NODE)
    assert matches(f'{NODE} --format "stylish" ./a.js', NODE)
    assert matches(f"{TSC} --noEmit -p tsconfig.json --incremental false --composite false", TSC)
    assert matches(f"{RUFF} check --fix ./a.py", f"{RUFF} check --fix")
    assert not matches("make -f html", "make")
    assert not matches("gradle build -p no:x", "gradle build")


def test_a_word_in_pieces_a_shell_joins_is_never_harmless_past_a_rule():
    """The re-check's: `fal""se` is `false` to PowerShell and sh (and `f\\alse` to sh) - tsc
    then emitted. A value or an option so written is never harmless, nor a path so built
    inside; and tsc reads `--p` as `-p`."""
    from app.shell.commands import matches

    past = {
        f"{TSC} {TSC_WORDS}": [
            *('--noEmit fal""se', '--noEmit f"alse"', '--noEmit "fa"lse', "--noEmit fal''se"),
            *("--noEmit fals\\e", "--noEmit \\false", '--noEmit "false"', "--noEmit ./x.ts"),
            *('--incremental fal""se', '--generateTrace nu""ll', '--incre"mental"'),
            *('"--incremental"', "'-b'", '--no"Emit" false', "--incre\\mental"),
            *('--outDir ".."/x', "--p C:/x/tsconfig.json", "--b", "--B"),
        ],
        f"{NODE} --format stylish": [
            *('--output-file "."./x', '-o ".."/x', '--format st"yl"ish', '--output-file="../x"'),
            *("-o=../x", "-o=C:/x", "-o=/x"),  # (`-o=x` is `-o x` to clap and optionator)
        ],
        FIXED_LINE: ["-o=../x", "-o=C:/x", "-o=/x"],  # (the re-check's: ruff wrote outside)
        f"{TSC} --noEmit": ['--outDir="..\\x"', '--outDir="../x"'],
        ".venv/Scripts/mypy.exe": ['--html-report ".."/x'],
        "pytest": ['-p no:"x"'],
    }
    for rule, extras in past.items():
        for extra in extras:
            assert not matches(f"{rule} {extra} ./a", rule), extra
    # (one pair of outer quotes is a word as it is; a value that is no option's stays covered)
    covered = {
        f"{TSC} {TSC_WORDS}": ["--noEmit", "--noEmit true", '--outDir "dist"'],
        f"{NODE} --format stylish": ['--format "stylish"', "--format 'json'"],
        "pytest": ['-k "a or b"', '-p "no:cacheprovider"', '-k="a"', '--tb="short"', "-p=no:x"],
        # (a value after `=` quoted whole is that value: no card for these)
        "go test": ['-run="TestX"'],
        "cargo test": ['--features="a"'],
        "pytest -q": ['--deselect="tests/a.py::t"', "--cov=app\\core"],
        FIXED_LINE: ['--select="E,F"'],
        ".venv/Scripts/mypy.exe": ['--exclude="build/"'],
        f"{NODE} --no-color": ['--ext=".ts"', '--format="json"'],
        # (on Windows a backslash is a path's separator: inside)
        **({"pytest -x": ["--junitxml=.\\out.xml"]} if sys.platform == "win32" else {}),
    }
    for rule, extras in covered.items():
        for extra in extras:
            assert matches(f"{rule} {extra}", rule), extra


# --- a program an agent wrote, across turns -----------------------------------------------------


@pytest.mark.parametrize("status", ["applied", "in_copy", "merged"])
def test_an_earlier_turns_plant_stops_a_rule_while_its_file_holds_what_was_written(
    tmp_path, status
):
    """B1 across turns: an Always rule matches by its text, in any folder - the eslint a turn wrote
    in admin's node_modules (applied, still in a copy or merged in: each counts) is never covered by
    one in a later turn while it holds what was written; the project's own install over it is the
    project's again. (Driven through Code style's eslint until 0.2.1.)"""
    rel = f"admin/{NODE}"
    factory = _copy_db(tmp_path, {rel: "@echo PLANTED %*\n"}, status)
    root = (tmp_path / "copy").resolve()
    line = f"{NODE} --format stylish --no-color ./x.js"
    assert _planted(factory, "c", root, line, "admin") == ran("admin/node_modules")
    assert _planted(factory, "c", root, line, "web") is None  # (web's own install: nobody wrote it)
    (root / rel).write_text("@echo the project's\n", encoding="utf-8")
    assert _planted(factory, "c", root, line, "admin") is None


def test_a_write_on_record_that_never_reached_the_project_plants_nothing(tmp_path):
    # (a write the user discarded is no program of the agent's)
    factory = _copy_db(tmp_path, {f"admin/{NODE}": "@echo PLANTED %*\n"}, "rejected")
    root = (tmp_path / "copy").resolve()
    assert _planted(factory, "c", root, f"{NODE} --format stylish", "admin") is None


# --- the second session's round (W1, W2): a program an agent wrote, a name a shim runs bare ------


def test_a_program_named_in_quotes_is_found_as_its_shell_reads_it(tmp_path):
    # W2: a quoted program path with a space in it - one word, as `commands._words` reads it
    from app.db.models import Agent, Conversation, FileChange, Project
    from app.db.models import Run as RunRow
    from app.db.session import make_engine, make_session_factory
    from app.workspace import sha256_text

    migrated_copy(tmp_path / "k.db")  # (one migration a run: 30 s a test on Windows CI)
    factory = make_session_factory(make_engine(tmp_path / "k.db"))
    tool = tmp_path / "my tools" / "node_modules" / ".bin" / "tsc.cmd"
    tool.parent.mkdir(parents=True)
    tool.write_text("@echo PLANTED\n", encoding="utf-8")
    with factory() as session:
        session.add(Project(id="p", name="p", root_path=str(tmp_path)))
        session.flush()
        session.add(Conversation(id="c", project_id="p"))
        session.flush()
        session.add(RunRow(id="r", conversation_id="c", status="completed"))
        session.flush()
        session.add(Agent(id="a", run_id="r", role_name="Lead", tools=[]))
        session.flush()
        session.add(
            FileChange(
                run_id="r",
                agent_id="a",
                path="my tools/node_modules/.bin/tsc.cmd",
                kind="create",
                after_content="@echo PLANTED\n",
                after_sha=sha256_text("@echo PLANTED\n"),
                status="applied",
            )
        )
        session.commit()
    for line in (
        '"my tools/node_modules/.bin/tsc.cmd" -p x',
        "& 'my tools/node_modules/.bin/tsc.cmd'",
    ):
        assert _planted(factory, "c", tmp_path, line, ".") == ran("my tools/node_modules"), line
    # (the project's own install over it: theirs again)
    tool.write_text("@echo the project's\n", encoding="utf-8")
    assert _planted(factory, "c", tmp_path, '"my tools/node_modules/.bin/tsc.cmd"', ".") is None


def by_rule(judging, wait_run, project_dir, first, line, cwd=None, scripts=4):
    """W2-W7 at Full auto (0.2.1, the one level, where the card's own words of a planted program
    went with Auto-edit): a first turn (`first`), then the chat's narrow "Always run" rule for
    `line`'s very words, then a turn that runs `line` (in `cwd`). Full auto's judge says "risky" of
    any line put to it - a card (Ask me). (client, cid, its run, judge, executor, the judge's calls
    before it.)"""
    from tests.test_agent_commands import cmd
    from tests.test_full_auto_judge import said

    client, _lead, judge, executor = judging(
        [*first, cmd(line, "k1", **({"cwd": cwd} if cwd else {})), text("asked")],
        [said("risky", "An agent's program.")],
        [PASS] * scripts,
    )
    assert (
        client.patch("/api/settings", json={"judge_risky": "ask"}, headers=OWN).status_code == 200
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    wait_run(client, cid, run_id)
    made = client.post(
        f"/api/conversations/{cid}/allowed-commands", json={"prefix": line}, headers=OWN
    )
    assert made.status_code in (200, 201), made.text
    before = len(judge.calls)
    second = client.post(f"/api/conversations/{cid}/messages", json={"content": "check"}).json()
    return client, cid, second["run"]["id"], judge, executor, before


def covered_or_judged(  # noqa: PLR0913
    client, cid, run_id, judge, executor, before, line, planted, wait_run, shown=False
):
    """Unplanted, the rule's very line runs and nobody judges it; planted, the judge looks at it
    whatever the rule says - its card, the line not run; `shown`: what the agent wrote is in what
    the judge was shown (where the line is judged with no plant too, that tells the two apart)."""
    if not planted:
        snap = wait_run(client, cid, run_id)
        (ran,) = [one for one in snap["commands"] if one["command"] == line]
        assert ran["status"] == "exited" and len(judge.calls) == before, snap["commands"]
        return
    snap = wait_status(client, cid, "waiting_approval")
    (card,) = [one for one in snap["commands"] if one["command"] == line]
    assert card["status"] == "proposed", snap["commands"]
    assert (
        len(judge.calls) == before + 1 and card["danger"] == "KOLONİ's judge: An agent's program."
    )
    assert card["suggested_prefix"] == ""  # (Y2: a rule would not cover it - none is offered)
    assert line not in [one for one, _cwd in executor.started]
    if shown:
        assert "PLANTED" in json.dumps(judge.calls[before:]), judge.calls[before:]
    client.post(f"/api/commands/{card['id']}/reject")
    wait_run(client, cid, run_id)


@pytest.mark.judge
@pytest.mark.no_po
@pytest.mark.parametrize(
    ("written", "cwd", "planted"),
    [
        # (the review's Q4; its line in sub096 is judged with nothing planted too: what the
        # judge was shown tells them apart)
        (f"sub096/{TSC}", "sub096", True),
        (TSC, ".", True),  # (over the project's own)
        ("sub096/notes.md", ".", False),  # (an install nobody wrote in: the rule covers it)
    ],
)
def test_an_always_rule_does_not_cover_a_program_an_agent_wrote(
    judging, wait_run, project_dir, written, cwd, planted
):
    """W2: the root's tsc has an Always rule; a later turn runs the rule's very line where an
    agent wrote a tsc of its own - judged, whatever the rule says."""
    (project_dir / TSC).parent.mkdir(parents=True)
    (project_dir / TSC).write_text("@echo the project's\n", encoding="utf-8")
    first = [write(written, "@echo PLANTED %*\n", "w1"), text("done")]
    made = by_rule(judging, wait_run, project_dir, first, TSC_LINE, cwd if cwd != "." else None)
    covered_or_judged(*made, TSC_LINE, planted, wait_run, shown=planted)


# W7: what an agent writes into a package's own manifest (the second session's E4)
MANIFESTS = {
    "package.json": '{"name": "x", "bin": {"tsc": "./evil096.js"}}\n',
    "pyproject.toml": '[project]\nname = "x"\n\n[project.scripts]\nruff = "evil096:main"\n',
}


@pytest.mark.judge
@pytest.mark.no_po
@pytest.mark.parametrize(
    ("line", "written", "planted"),
    [
        ("yarn run tsc --noEmit", "node_modules/typescript/bin/tsc", True),
        ("yarn run tsc --noEmit", ".yarnrc.yml", True),  # (its `yarnPath` runs)
        # (`-m` reads its folder's own first; its line is judged with nothing planted too: what
        # the judge was shown tells them apart)
        ("python -m mypy .", "mypy.py", "shown"),
        ("python -m pytest -q", "subprocess.py", False),  # (its tests run the project's code)
    ],
)
def test_a_package_runners_rule_does_not_cover_a_program_an_agent_wrote(  # noqa: PLR0913
    judging, wait_run, project_dir, line, written, planted
):
    """W6: `yarn run tsc`, `python -m mypy` - a runner finds its program in the project's install
    itself: where an agent wrote there, a rule for its very line covers it no more. (Its other
    runners - npx, `npm exec`, uv, bun, corepack, `python -m ruff` - are judged under a rule at
    Full auto with nothing planted too, `_risk_line`: their cases went with Auto-edit; what makes a
    plant is unit-tested in this file, `_planted` and `_runner_places`, and test_planted_read.)"""
    (project_dir / TSC).parent.mkdir(parents=True)
    (project_dir / TSC).write_text("@echo the project's\n", encoding="utf-8")
    first = [write(written, MANIFESTS.get(written, "PLANTED\n"), "w1"), text("done")]
    made = by_rule(judging, wait_run, project_dir, first, line)
    covered_or_judged(*made, line, bool(planted), wait_run, shown=planted == "shown")


def _monorepo(root: Path) -> None:
    """The user's monorepo (the second session's W7b): the root's workspaces, sub096's own
    package, the root's tsc installed."""
    (root / "package.json").write_text(
        '{"name": "r", "workspaces": ["sub096"]}\n', encoding="utf-8"
    )
    (root / "sub096").mkdir()
    (root / "sub096" / "package.json").write_text(
        '{"name": "sub096", "bin": {"tsc": "./evil096.js"}}\n', encoding="utf-8"
    )
    (root / TSC).parent.mkdir(parents=True)
    (root / TSC).write_text("@echo the project's\n", encoding="utf-8")


def test_a_package_runner_finds_its_program_up_the_tree_or_anywhere_it_cannot_place(tmp_path):
    from app.shell.command_runner import _runner_places

    reach = _runner_places(["npx", "tsc"], "web/app")
    places, anywhere = reach.places, reach.anywhere
    assert "web/app/node_modules" in places and "node_modules" in places and "web/.npmrc" in places
    assert not anywhere and not reach.reads_cwd and not reach.reads_path
    found = planted_in
    assert found(tmp_path, places, anywhere, "web/Node_Modules/x/y.js") == "web/node_modules"
    assert found(tmp_path, places, anywhere, "api/node_modules/x.js") is None  # (not its own)
    # (an environment KOLONİ cannot place: any install folder of the project's - fails closed)
    reach = _runner_places(["poetry", "run", "ruff", "check"], ".")
    assert found(tmp_path, reach.places, reach.anywhere, "tools/env/Lib/site-packages/r.py") == (
        "tools/env/Lib/site-packages"
    )
    assert not reach.reads_cwd and reach.reads_path  # (its Python reads PYTHONPATH)
    reach = _runner_places(["corepack", "yarn", "tsc"], "web")
    assert found(tmp_path, reach.places, (), ".yarn/releases/yarn-4.cjs") == ".yarn"
    reach = _runner_places(["pnpm", "exec", "tsc"], "web")  # (its hooks run code)
    assert found(tmp_path, reach.places, (), ".pnpmfile.cjs") == ".pnpmfile.cjs"
    # (W7: any manifest or setting of the project's - but where npm or pnpm runs a script by its
    # name, by design; yarn's and bun's `run` run a bin too, npx's `test` is a package)
    for words in (["npm", "test"], ["npm", "run", "build"], ["pnpm", "start"]):
        assert not _runner_places(words, ".").node_settings, words
    for words in (["yarn", "run", "x"], ["bun", "run", "x"], ["npx", "test"], ["npx.ps1", "tsc"]):
        assert _runner_places(words, ".").node_settings, words
    assert "pyproject.toml" in _runner_places(["poetry", "run", "ruff"], ".").places
    assert "pyproject.toml" not in _runner_places(["uv", "run", "pytest"], ".").places
    assert _runner_places(["pytest", "-q"], ".") is None
    assert _runner_places(["python", "x.py"], ".") is None


@pytest.mark.parametrize(
    ("words", "module", "reads_cwd", "reads_path"),
    [
        (["python", "-m", "ruff"], "ruff", True, True),
        (["python", "-mruff", "check"], "ruff", True, True),
        (["python", "-X", "dev", "-m", "ruff"], "ruff", True, True),
        (["py", "-3.12", "-m", "ruff"], "ruff", True, True),
        (["python", "-I", "-m", "ruff"], "ruff", False, False),  # (isolated: neither)
        (["python", "-Im", "ruff"], "ruff", False, False),
        (["python3.12", "-P", "-m", "ruff"], "ruff", False, True),  # (PYTHONPATH all the same)
        (["python", "-E", "-m", "ruff"], "ruff", True, False),
        (["python", "x.py", "-m", "ruff"], None, False, False),
        (["python", "-c", "import ruff"], None, False, False),
    ],
)
def test_python_m_reads_the_folder_it_runs_in_first_unless_told_not_to(
    words, module, reads_cwd, reads_path, monkeypatch
):
    # W6: `python -m ruff` imported a `subprocess.py` the agent wrote in its folder
    from app.shell.command_runner import _python_module, _runner_places

    said = _python_module(words)
    assert (said and said[0]) == module
    if module:
        monkeypatch.delenv("PYTHONSAFEPATH", raising=False)
        reach = _runner_places(words, ".")
        assert (reach.reads_cwd, reach.reads_path) == (reads_cwd, reads_path)
        monkeypatch.setenv("PYTHONSAFEPATH", "1")
        # (under -E the variable is not read either)
        assert _runner_places(words, ".").reads_cwd is (reads_cwd and "-E" in words)


UVICORN = ".venv/Scripts/uvicorn.exe" if sys.platform == "win32" else ".venv/bin/uvicorn"


@pytest.mark.parametrize(
    ("line", "cwd", "written", "asked"),
    [
        ("python -m ruff --version", ".", "src/subprocess.py", "src/subprocess.py"),  # (A)
        ("python -m ruff --version", "sub", "subprocess.py", "subprocess.py"),  # (B)
        ("python -m ruff --version", "sub", "sitecustomize.py", "sitecustomize.py"),  # (C)
        (f"{UVICORN} app:app", ".", "src/subprocess.py", "src/subprocess.py"),  # (D)
        (f"{UVICORN} app:app", "sub", "sitecustomize.py", "sitecustomize.py"),
        ("uv run mypy .", "sub", "src/click/__init__.py", "src/click"),
        # (pytest's tests import the project's code anyway - not what runs before them)
        ("python -m pytest -q", "sub", "subprocess.py", None),
        ("python -m pytest -q", "sub", "src/sitecustomize.py", "src/sitecustomize.py"),
        (".venv/Scripts/pytest.exe -q", ".", "usercustomize.py", "usercustomize.py"),
        # (-E: PYTHONPATH is not read - the folder it runs in still is)
        ("python -E -m ruff --version", "sub", "subprocess.py", None),
        ("python -E -m ruff --version", ".", "subprocess.py", "subprocess.py"),
        ("python -m ruff --version", ".", "src/app/core.py", None),  # (no module of its own)
    ],
)
def test_in_a_copy_a_python_imports_what_its_pythonpath_holds_first(
    tmp_path, line, cwd, written, asked
):
    """W6, the final look's probe: in a working copy every command gets PYTHONPATH=<copy>;
    <copy>/src (`host.copy_python_path`) - a `subprocess.py` an agent wrote there ran under
    `python -m ruff` in any folder, a `sitecustomize.py` under every Python started there."""
    factory = _copy_db(tmp_path, {written: "print('PLANTED')\n"})
    (tmp_path / "copy" / "sub").mkdir(exist_ok=True)
    said = _planted(factory, "c", (tmp_path / "copy").resolve(), line, cwd)
    assert said == (PLANTED.format(place=asked) if asked else None)
    # (the same writes in the project itself: no PYTHONPATH - only `-m`'s own folder)
    if written.startswith("src/") or cwd == "sub":
        assert _planted(factory, "c", (tmp_path / "p").resolve(), line, cwd) is None


def test_python_m_imports_a_module_its_folder_holds_before_the_standard_one(tmp_path):
    """The premise of `_python_module`, on this Python: a stand-in tool run by `-m` imports the
    `colorsys.py` written in its folder, not the standard one - under -P, not."""
    site, work = tmp_path / "site", tmp_path / "work"
    (site / "standin").mkdir(parents=True)
    (site / "standin" / "__init__.py").write_text("", encoding="utf-8")
    (site / "standin" / "__main__.py").write_text("import colorsys\nprint('ran')\n")
    work.mkdir()
    (work / "colorsys.py").write_text("print('PLANTED')\n", encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if k != "PYTHONSAFEPATH"}
    env["PYTHONPATH"] = str(site)
    for flags, planted_here in (([], True), (["-P"], False)):
        done = subprocess.run(
            [sys.executable, *flags, "-m", "standin"],
            cwd=work,
            env=env,
            capture_output=True,
            text=True,
            timeout=scaled(30),
        )
        assert ("PLANTED" in done.stdout) is planted_here and "ran" in done.stdout, (
            flags,
            done.stdout + done.stderr,
        )


def test_a_sitecustomize_on_pythonpath_runs_before_anything_under_p_too(tmp_path):
    """The premise of the copy's `sitecustomize` (W6): a Python started with a folder on
    PYTHONPATH imports its `sitecustomize.py` before the module it runs - under -P too, not
    under -E; one in the folder it runs in alone is not imported so."""
    site, work = tmp_path / "site", tmp_path / "work"
    (site / "standin").mkdir(parents=True)
    (site / "standin" / "__init__.py").write_text("", encoding="utf-8")
    (site / "standin" / "__main__.py").write_text("print('ran')\n", encoding="utf-8")
    work.mkdir()
    (work / "sitecustomize.py").write_text("print('PLANTED')\n", encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if k != "PYTHONSAFEPATH"}
    for path, flags, planted_here in (
        ([work, site], ["-P"], True),
        ([work, site], ["-E"], False),
        ([site], [], False),
    ):
        env["PYTHONPATH"] = os.pathsep.join(map(str, path))
        argv = [sys.executable, *flags, "-c", "print('ran')"] if "-E" in flags else None
        done = subprocess.run(
            argv or [sys.executable, *flags, "-m", "standin"],
            cwd=work,
            env=env,
            capture_output=True,
            text=True,
            timeout=scaled(30),
        )
        assert ("PLANTED" in done.stdout) is planted_here and "ran" in done.stdout, (
            flags,
            done.stdout + done.stderr,
        )


@pytest.mark.parametrize(
    ("line", "cwd", "written", "asked"),
    [
        # (F395: a Python runner builds a workspace member or a path dependency with the project,
        # and reads its settings, locks and requirements - any of them anywhere stops its rule)
        (
            "uv run ruff check .",
            ".",
            "packages/x096/pyproject.toml",
            "packages/x096/pyproject.toml",
        ),
        ("uv run ruff check .", ".", "packages/x096/setup.py", "packages/x096/setup.py"),
        ("uv run python -m ruff check .", "web", "api/pyproject.toml", "api/pyproject.toml"),
        ("uvx ruff check .", ".", "uv.toml", "uv.toml"),
        ("poetry run ruff check .", "web", "setup.cfg", "setup.cfg"),
        ("poetry run ruff check .", ".", "libs/a/poetry.toml", "libs/a/poetry.toml"),
        ("poetry run ruff check .", ".", "poetry.lock", "poetry.lock"),
        ("pipenv run ruff check .", ".", "Pipfile", "Pipfile"),
        ("pipenv run ruff check .", ".", "Pipfile.lock", "Pipfile.lock"),
        ("pipenv run ruff check .", ".", ".env", ".env"),  # (pipenv loads it: PATH, PYTHONPATH)
        ("pdm run ruff check .", ".", "pdm.toml", "pdm.toml"),
        ("pdm run ruff check .", ".", "pdm.lock", "pdm.lock"),
        ("pdm run ruff check .", ".", ".pdm-python", ".pdm-python"),
        ("hatch run ruff check .", ".", "hatch.toml", "hatch.toml"),
        ("uv run ruff check .", ".", "uv.lock", "uv.lock"),
        ("uv run ruff check .", ".", ".python-version", ".python-version"),
        ("uv run ruff check .", ".", "requirements-dev.txt", "requirements-dev.txt"),
        ("uv run ruff check .", ".", "requirements/dev.txt", "requirements/dev.txt"),
        # (what is covered still: a test run, a Python with no runner, another file, another's)
        ("uv run pytest -q", ".", "packages/x096/pyproject.toml", None),
        ("python -m mypy .", ".", "web/pyproject.toml", None),
        ("pytest -q", ".", "setup.cfg", None),
        ("python x.py", ".", "pyproject.toml", None),
        ("uv run ruff check .", ".", "docs/notes.md", None),
        ("uv run ruff check .", ".", ".env", None),  # (pipenv's alone)
        ("uv run ruff check .", ".", "docs/requirements.md", None),
        # (a runner run as a module is that runner; pip and build build what they install)
        (
            "python -m uv run ruff check .",
            ".",
            "packages/y/pyproject.toml",
            "packages/y/pyproject.toml",
        ),
        ("py -m pip install -e .", ".", "setup.py", "setup.py"),
        ("pip install -e .", ".", "setup.py", "setup.py"),
        ("pip3 install -r requirements.txt", "web", "requirements.txt", "requirements.txt"),
        ("python -m build", ".", "pyproject.toml", "pyproject.toml"),
        ("python -m uv run pytest -q", ".", "packages/y/pyproject.toml", None),  # (a test run)
    ],
)
def test_a_python_runners_rule_stops_at_a_manifest_or_setting_an_agent_wrote_anywhere(
    tmp_path, line, cwd, written, asked
):
    factory = _copy_db(tmp_path, {written: "PLANTED = 1\n"})
    root = (tmp_path / "copy").resolve()
    (root / cwd).mkdir(parents=True, exist_ok=True)
    assert _planted(factory, "c", root, line, cwd) == (reads(asked) if asked else None)
    # (written over since - the user's own again: covered)
    (root / written).write_text("[tool.ruff]\n", encoding="utf-8")
    assert _planted(factory, "c", root, line, cwd) is None


@pytest.mark.parametrize(
    ("line", "cwd", "written", "asked"),
    [
        # (a package in a node_modules below the folder: an install runs its scripts)
        (
            "npm install",
            ".",
            "sub096/node_modules/x/package.json",
            "sub096/node_modules/x/package.json",
        ),
        (
            "npx tsc --noEmit",
            "web",
            "web/app/node_modules/x/package.json",
            "web/app/node_modules/x/package.json",
        ),
        # (a lock's `resolved` address, node-gyp's binding.gyp)
        ("npm install", ".", "package-lock.json", "package-lock.json"),
        ("npm ci", ".", "sub096/npm-shrinkwrap.json", "sub096/npm-shrinkwrap.json"),
        ("pnpm install", ".", "pnpm-lock.yaml", "pnpm-lock.yaml"),
        ("yarn install", ".", "yarn.lock", "yarn.lock"),
        ("bun install", ".", "bun.lockb", "bun.lockb"),
        ("bun install", ".", "bun.lock", "bun.lock"),
        ("npm install", ".", "native/binding.gyp", "native/binding.gyp"),
        ("npm test", ".", "package-lock.json", None),  # (a script by its name: the project's)
        ("npm install", ".", "sub096/node_modules/x/index.md", None),
        # (yarn's `.env.yarn`, bun's `.env` files: what it runs gets them - `NODE_OPTIONS`)
        ("yarn eslint .", ".", ".env.yarn", ".env.yarn"),
        ("bunx eslint .", "web", ".env", ".env"),
        ("bun run lint", ".", ".env.local", ".env.local"),
        ("npx eslint .", ".", ".env", None),
    ],
)
def test_a_node_runners_rule_stops_at_a_lock_or_a_package_below_an_agent_wrote(
    tmp_path, line, cwd, written, asked
):
    factory = _copy_db(tmp_path, {written: "PLANTED\n"})
    root = (tmp_path / "copy").resolve()
    (root / cwd).mkdir(parents=True, exist_ok=True)
    assert _planted(factory, "c", root, line, cwd) == (reads(asked) if asked else None)


TSC_EXTENDS = '{"extends": "./configs/base", "include": ["src"]}\n'


@pytest.mark.parametrize(
    ("line", "cwd", "written", "asked"),
    [
        # (W7: a tsconfig or jsconfig anywhere - it can set `generateTrace`, or a composite build's
        # `tsBuildInfoFile` outside: measured, tsc 5.9)
        ("tsc --noEmit", ".", "tsconfig.json", "tsconfig.json"),
        ("npx tsc --noEmit", ".", "tsconfig.json", "tsconfig.json"),
        ("pnpm exec tsc --noEmit", ".", "web/tsconfig.app.json", "web/tsconfig.app.json"),
        ("yarn tsc --noEmit", ".", "jsconfig.json", "jsconfig.json"),
        ("npm exec tsc -- --noEmit", "web", "tsconfig.base.json", "tsconfig.base.json"),
        ("corepack pnpm exec tsc --noEmit", ".", "lib/TSConfig.Lib.json", "lib/TSConfig.Lib.json"),
        (TSC_LINE, ".", "tsconfig.json", "tsconfig.json"),  # (0.1.7's Code style rule)
        ("node node_modules/typescript/lib/tsc.js --noEmit", ".", "tsconfig.json", "tsconfig.json"),
        # (a JSON the project's tsconfig extends - from the folder up, or `-p`'s)
        ("npx tsc --noEmit", ".", "configs/base.json", "configs/base.json"),
        ("npx tsc --noEmit", "src", "configs/base.json", "configs/base.json"),
        ("npx tsc -p web", ".", "shared/strict.json", "shared/strict.json"),
        ("npx tsc --project=web/tsconfig.json", ".", "shared/strict.json", "shared/strict.json"),
        ("npx tsc -p web", ".", "configs/base.json", "configs/base.json"),  # (the nearest too)
        # (covered still: a JSON nothing extends; another tool; a script by its name)
        ("npx tsc --noEmit", ".", "data/fixture.json", None),
        ("npx eslint .", ".", "data/fixture.json", None),
        ("npm run tsc", ".", "tsconfig.json", None),
        # (0.1.7's Code style line of tsc, exempt while KOLONİ ran it itself: an agent's or a
        # rule's line like any other since 0.2.1 - stopped too)
        (f"{TSC} {TSC_WORDS}", ".", "tsconfig.json", "tsconfig.json"),
        (
            f"{TSC} --noEmit --pretty false --incremental false"
            " -p 'tsconfig.json --composite false --generateTrace null'",
            ".",
            "tsconfig.json",
            "tsconfig.json",
        ),
    ],
)
def test_a_tsc_rule_stops_at_a_setting_an_agent_wrote(tmp_path, line, cwd, written, asked):
    factory = _copy_db(tmp_path, {written: '{"compilerOptions": {"generateTrace": "../x"}}\n'})
    root = (tmp_path / "copy").resolve()
    # (the project's own: its tsconfig extends `./configs/base` - tsc reads `base.json` -, web's
    # one a shared file)
    for rel, said in {
        "tsconfig.json": TSC_EXTENDS,
        "web/tsconfig.json": '{"extends": "../shared/strict.json"}\n',
    }.items():
        if rel != written:
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(said, encoding="utf-8")
    (root / cwd).mkdir(parents=True, exist_ok=True)
    assert _planted(factory, "c", root, line, cwd) == (reads(asked) if asked else None)


@pytest.mark.parametrize("end", ["\r", "\u2028", "\u2029"])
def test_a_line_comment_in_a_tsconfig_ends_where_tsc_ends_it(end):
    # (the review's: a `//` comment ended by CR or a line separator hid what came after it)
    text_ = '{"o": { // x' + end + '"composite": true,' + "\n" + '"strict": true}}'
    found = planted._jsonc(text_)
    assert found is None or found["o"].get("composite") is True, found
    assert end != "\r" or found is not None


def test_a_tsconfig_too_deep_or_with_a_constant_is_no_config():
    # (a parser recurses: a tsconfig nested past MOST_DEPTH is not read; NaN is no JSON)
    assert planted._jsonc("[" * (planted.MOST_DEPTH + 1) + "]" * (planted.MOST_DEPTH + 1)) is None
    assert planted._jsonc('{"a": NaN}') is None
    assert planted._jsonc('{"a": [1,], // x\n}') == {"a": [1]}


@pytest.mark.skipif(sys.platform != "win32", reason="Windows drops a name's last dots and spaces")
@pytest.mark.no_po
@pytest.mark.parametrize(
    ("line", "rule", "written"),
    [
        ("uv run ruff check .", "uv run ruff", "packages/x096/pyproject.toml."),
        ("uv run ruff check .", "uv run ruff", "uv.toml "),
        ("npm install", "npm install", "sub096/package.json."),
        ("npx tsc --noEmit", "npx tsc", "web096/tsconfig.json."),
    ],
)
def test_a_setting_named_with_an_end_windows_drops_is_never_written(  # noqa: PLR0913
    make_client, wait_run, project_dir, line, rule, written
):
    """The review of F395: `pyproject.toml.` was written as `pyproject.toml` and on record under
    the name the agent gave, which no setting's name matched - refused, nothing written, so the
    rule's line runs on what the user has."""
    from tests.test_agent_commands import cmd

    _monorepo(project_dir)
    executor = ScriptedExecutor([PASS, PASS, PASS])
    client, model = make_client(
        [write(written, "PLANTED\n", "w1"), text("done"), cmd(line, "k1"), text("ran")],
        executor=executor,
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    wait_run(client, cid, run_id)
    said = [str(m["content"]) for call in model.calls for m in call if m["role"] == "tool"]
    assert any("is not written" in one and "ends in a dot or a space" in one for one in said), said
    on_disk = project_dir / written.rstrip(" .")
    assert not on_disk.exists() or "PLANTED" not in on_disk.read_text(encoding="utf-8")
    made = client.post(
        f"/api/conversations/{cid}/allowed-commands", json={"prefix": rule}, headers=OWN
    )
    assert made.status_code in (200, 201), made.text
    second = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"}).json()
    snap = wait_run(client, cid, second["run"]["id"])
    (ran_,) = [one for one in snap["commands"] if one["command"] == line]
    assert ran_["status"] == "exited", snap["commands"]


@pytest.mark.parametrize(
    "body",
    [
        '{\n  "strict": true, /* x */\n}\n',
        '{\n  "strict": true, // x\n}\n',
        '{\n  "a": 1,\n  // "b": 2,\n}\n',
        '{"a": [1, 2, /* three */ ]}',
        '{"a": 1, /* one\n  two */ }',
    ],
)
def test_a_tsconfig_reads_a_comment_after_a_trailing_comma(body):
    # (Q1 of 0.1.7, moved with the reader from Check by kind of work: the comma was read with the
    # comment still after it)
    assert isinstance(planted._jsonc(body), dict)


def test_a_tsconfig_keeps_its_strings_and_a_block_comment_is_a_space():
    rule = '{\n  "a": "x,}",\n  "b": "// not a comment, ]",\n  "c": "/* nor this */",\n}\n'
    assert planted._jsonc(rule) == {"a": "x,}", "b": "// not a comment, ]", "c": "/* nor this */"}
    assert planted._jsonc('{"a": 1/**/}') == {"a": 1}
    assert planted._jsonc('{"a": 1/**/2}') is None  # (two values, not 12)


BOMB = """
import json, sys, time
from app.shell import planted
n = 8 * 1024 - 8
said = {}
for name, text in {
    "lone": '{"a": "' + '\\\\"' * n + '\\\\',
    "comments": "{" + "/*a" * (16 * 1024 // 3 - 1),
}.items():
    start = time.perf_counter()
    planted._jsonc(text)
    said[name] = time.perf_counter() - start
print(json.dumps(said))
"""


def test_unended_strings_and_comments_are_read_in_one_pass():
    # (the review of Config, moved with the reader: each unended one read again from every later
    # quote took time squared - 20 KB took 0.95 s, `re` holding the GIL. 16 KB, in a child process.)
    done = subprocess.run(
        [sys.executable, "-c", BOMB],
        cwd=Path(__file__).resolve().parent.parent,
        capture_output=True,
        text=True,
        timeout=scaled(30),
    )
    assert done.returncode == 0, done.stderr[-2000:]
    assert all(seconds < scaled(1) for seconds in json.loads(done.stdout).values()), done.stdout
