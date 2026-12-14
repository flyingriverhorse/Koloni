"""Which changed files a measure command names (`evolve.names_one`): the flag "changed what the
measure runs" and the measure's yes asked again rest on it. A path or a file name the command
gives, a module after -m, a test's node id, the program a shell or an interpreter runs, and the
file a wrapper runs a script from - never a bare word of the command that is none of these.
Pure: the same on every platform (no disk, no shell)."""

import asyncio
import contextlib
import inspect
from types import SimpleNamespace

import pytest

from app.agent import candidates_judged
from app.agent.candidates_mixin import CandidatesMixin
from app.teams.evolve import names_one

FLAG = [
    # The measure script itself, however the command gives it.
    ("python measure_size.py shipping", "measure_size.py"),
    ("python tools/measure.py", "tools/measure.py"),
    ("python measure.py", "tools/measure.py"),  # (from the command's own working folder)
    ("python ./measure.py", "measure.py"),
    ("python .\\measure.py", "measure.py"),
    ('python "C:\\proj\\measure.py"', "measure.py"),
    ("python 'my measure.py'", "my measure.py"),
    ('python "tools\\measure size.py"', "tools/measure size.py"),
    ("python tools/../measure.py", "measure.py"),
    ("python MEASURE.PY", "measure.py"),
    ("python Measure.py", "tools/measure.py"),
    ("pwsh -File measure.ps1", "measure.ps1"),
    # A module after -m: its file, its package's, its main.
    ("python -m measure", "measure.py"),
    ("python -m tools.measure", "tools/measure.py"),
    ("python -m tools.measure", "src/tools/measure.py"),
    ("python -m tools.measure", "tools/measure/__init__.py"),
    ("python -m tools.measure", "tools/measure/__main__.py"),
    ("python -m tools.measure", "tools/__init__.py"),
    ("python -mtools.measure", "tools/measure.py"),
    ("pytest tests/test_size.py::test_small", "tests/test_size.py"),
    # A script with no extension, and the program a shell or an interpreter runs.
    ("bash measure", "measure"),
    ("./measure 10", "measure"),
    ("measure 10", "measure.cmd"),
    ("measure 10", "measure.bat"),
    ("node measure", "measure.js"),
    ("python measure", "measure/__main__.py"),
    ('python -c "import measure; print(measure.run())"', "measure.py"),
    ("python measure.py shipping", "shipping"),  # (a file of exactly that name: given to it)
    # Through a wrapper or glued to the shell's own words.
    ('sh -c "python measure.py"', "measure.py"),
    ("cmd /c python measure.py", "measure.py"),
    ("uv run python measure.py", "measure.py"),
    ("poetry run python measure.py", "measure.py"),
    ("npm run measure -- cart", "package.json"),
    ("uv run measure", "pyproject.toml"),
    ("make measure", "Makefile"),
    ("python measure.py;echo done", "measure.py"),
    ("cd tools&&python measure.py", "tools/measure.py"),
    ("python measure.py|tail -1", "measure.py"),
    ("python measure.py>out.txt", "measure.py"),
    ("python bench.py --config=bench.toml", "bench.toml"),
    # Moved back from "names no file" in the security review's fix round (0.1.12): the words as
    # before 0.1.12 name them, and only an argument handed to a script is read by exact name.
    ("npm run measure -- cart", "measure.js"),  # (before "--": npm's own word)
    ("python -m measure shipping", "shipping.py"),  # (-m: no script file before it)
    ("bash measure", "measure.sh"),  # (no script file: a stem)
    ("python measure.py", "measure.pyc"),  # (a stem)
    # The review's shapes the command's shape alone missed: a rewritten scorer is still flagged.
    ('python -c "from tools.measure import main; main()"', "tools/measure.py"),
    ('python -c "import tools.measure as m; print(m.run())"', "tools/measure.py"),
    ("python -um tools.measure", "tools/measure.py"),
    ("python -Bm tools.measure", "tools/measure.py"),
    ("node --require ./setup measure", "measure.js"),
    ("node --import ./setup.mjs measure", "measure.js"),  # (an option's value: no script)
    ("tsx measure", "measure.ts"),
    ("npx tsx measure", "measure.ts"),
    ("ts-node measure", "measure.ts"),
    ("bun measure", "measure.ts"),
    ("cargo run --bin measure", "src/bin/measure.rs"),
    ("dotnet run --project tools/Measure", "tools/Measure/Measure.csproj"),
    ("java Measure", "Measure.java"),
    ("pytest -p measure_plugin -q", "measure_plugin.py"),
    ("start /wait measure", "measure.cmd"),
    (". ./measure", "measure.ps1"),
    ("hatch run measure", "hatch.toml"),
    ("tox -e measure", "tox.ini"),
    ("pytest --co -q", "pytest.ini"),
    ("python -m measure", "measure.pyd"),
    ("python -m measure", "measure.so"),
    ("timeout 30 measure", "measure.cmd"),
    # The verification's: the argument rule fired where no script was run (no "=" in the script
    # word, no "-" before it; "--" only after a package manager's `run <script>`; -k only under
    # pytest).
    ("CFG=a.py tsx measure", "measure.ts"),
    ("CONFIG=bench.py tsx measure", "measure.ts"),
    ("env CFG=a.py tsx measure", "measure.ts"),
    ("X=a.py measure", "measure.ts"),
    ("tsx --import=./setup.mjs measure", "measure.ts"),
    ("ts-node --require=./r.js measure", "measure.ts"),
    ("node --import=./setup.mjs measure", "measure.ts"),
    ("npx -- tsx measure", "measure.ts"),
    ("pnpm exec -- tsx measure", "measure.ts"),
    ("uv run -- measure", "measure.ts"),
    ("env -- measure", "measure.ts"),
    ("time -- measure", "measure.ts"),
    ('tsx "--" measure', "measure.ts"),
    ("tsx -k measure", "measure.ts"),
    ("make -k measure", "measure.ts"),
    ("sh -k measure", "measure.ts"),
    ("pytest tests/test_a.py -p measure", "measure.py"),  # (a test file is no script)
]

PASS = [
    ("python measure_size.py shipping", "shop/shipping.py"),  # (seen live)
    ("python measure_size.py shipping", "shipping.py"),
    ("python measure_size.py shipping", "shop/shipping/__init__.py"),
    ("pytest -k cart", "cart.py"),
    ("pytest -k cart", "shop/cart.py"),
    ('pytest -k "cart and not slow"', "cart.py"),
    ("pytest tests -k checkout", "checkout.py"),
    ("pytest tests/test_cart.py::test_total", "cart.py"),
    ("python -m pytest -q", "conftest.py"),  # (the gate's own flag says that one)
    ("python bench.py orders", "orders.py"),
    ("python bench.py orders", "orders/models.py"),
    ("python bench.py --target orders", "orders/__init__.py"),
    ("node bench.js orders", "orders.js"),
    ("npm run measure -- cart", "src/cart.js"),
    ("python measure.py --size large", "large.py"),
    ("python measure.py 10", "10.py"),
    ('sh -c "python measure.py cart"', "cart.py"),
    ("cmd /c python measure.py cart", "cart.py"),
    ("python measure.py", "measure_test.py"),
    ("python measure.py", "measures.py"),
    ("python measure.py", "tests/test_measure.py"),
    ("python measure.py", "a.py"),
    ("pwsh -File measure.ps1 cart", "cart.ps1"),
    ("python -m pytest -k cart", "cart.py"),
    ("pnpm run measure -- cart", "cart.ts"),
    # THE ACCEPTED COST of the argument rule, pinned so nobody reads it as covered: a script that
    # imports what its argument names - run.py importing measure - is not seen (an argument is
    # read by its exact name alone); the gate's other flags and the card stand for it.
    ("python run.py measure", "measure.py"),
]


@pytest.mark.parametrize(("command", "path"), FLAG)
def test_a_file_the_measure_command_names_is_flagged(command, path):
    assert names_one(command, [path])


@pytest.mark.parametrize(("command", "path"), PASS)
def test_a_bare_word_of_the_measure_command_names_no_file(command, path):
    assert not names_one(command, [path])


def test_the_table_holds_twenty_of_each():
    assert len(FLAG) >= 60 and len(PASS) >= 20, (len(FLAG), len(PASS))


@pytest.mark.parametrize(("command", "path"), FLAG)
def test_a_remembered_yes_is_not_reused_where_the_command_names_a_changed_file(command, path):
    """The three readers of `names_one` (the measure's remembered yes, the candidate's flag, a
    test line's remembered yes) ask again / flag for every must-flag row, as at d9c03a65."""
    asyncio.run(_measured_once_is_none(command, path))
    assert _flagged_measured(command, path)


class _Runner(SimpleNamespace):
    """The least of a runner the measure's yes and the candidate's flag read."""

    def _full_auto(self, _ctx):
        return True

    @contextlib.asynccontextmanager
    async def _handing_over(self, _ctx):
        yield


async def _measured_once_is_none(command: str, path: str) -> None:
    runner = _Runner(_measure_yes={"r": {command.strip()}}, _measure_asking={})
    ctx = SimpleNamespace(run_id="r")
    async with CandidatesMixin._measure_once(runner, ctx, command, [path]) as once:  # type: ignore
        assert once is None, (command, path)  # (the yes given is not reused: asked again)


def _flagged_measured(command: str, path: str) -> bool:
    class Session:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

    runner = _Runner(
        _changes_of=lambda *_a: [],
        _factory=Session,
        _project=lambda _s, _c: SimpleNamespace(measure_command=command),
        _candidates_round=lambda _c: None,
    )
    child = SimpleNamespace(run_id="r", cid="c", agent_id="a1")
    _changes, measured, _since, _asked = candidates_judged.changes_of(
        runner, child, None, {}, [path]
    )
    return measured == (path,)


def test_the_test_lines_yes_reads_the_same_rule():
    # (the third reader, deep in `_tests_in`: a line whose command names a changed file is asked)
    assert "evolve.names_one(line.command, moved)" in inspect.getsource(CandidatesMixin._tests_in)
