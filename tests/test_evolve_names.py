"""Which changed files a measure command names (`evolve.names_one`): the flag "changed what the
measure runs" and the measure's yes asked again rest on it. A path or a file name the command
gives, a module after -m, a test's node id, the program a shell or an interpreter runs, and the
file a wrapper runs a script from - never a bare word of the command that is none of these.
Pure: the same on every platform (no disk, no shell)."""

import pytest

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
    ("npm run measure -- cart", "measure.js"),
    ("python -m measure shipping", "shipping.py"),
    ("python measure.py --size large", "large.py"),
    ("python measure.py 10", "10.py"),
    ('sh -c "python measure.py cart"', "cart.py"),
    ("cmd /c python measure.py cart", "cart.py"),
    ("bash measure", "measure.sh"),
    ("python measure.py", "measure_test.py"),
    ("python measure.py", "measures.py"),
    ("python measure.py", "tests/test_measure.py"),
    ("python measure.py", "measure.pyc"),
    ("python measure.py", "a.py"),
]


@pytest.mark.parametrize(("command", "path"), FLAG)
def test_a_file_the_measure_command_names_is_flagged(command, path):
    assert names_one(command, [path])


@pytest.mark.parametrize(("command", "path"), PASS)
def test_a_bare_word_of_the_measure_command_names_no_file(command, path):
    assert not names_one(command, [path])


def test_the_table_holds_twenty_of_each():
    assert len(FLAG) >= 20 and len(PASS) >= 20
