"""K305: a long script on its line was hundreds of paths, past `link_reads.MOST_NAMED` (256 then), so
a harm the judge had called fine did not run. Every word of it is followed now, each path in it that
a link moves pinned; the cap is for a made-up line, and its refusal says the way out."""

import os
import time

import pytest

from app.judge import risk_judge
from app.shell import command_facts, link_reads
from app.shell.command_runner import _gate_open, _told
from tests.test_command_look_lands import linked, unlinked

pytestmark = [pytest.mark.judge, pytest.mark.no_po]

SCRIPT = "\n".join(f"v{n} = load('f{n}.json', it{n})" for n in range(140))
FORMS = {
    "a here-document": "python - <<'EOF'\n{}\nEOF",
    "a here-string": "@'\n{}\n'@ | python -",
    "inline code": 'python -c "{}"',
}


@pytest.fixture
def root(tmp_path):
    (tmp_path / "a").mkdir()
    linked(tmp_path / "a", tmp_path / "l")
    yield tmp_path
    unlinked(tmp_path / "l")


def seen(root, line):
    return {"verdict": "fine", **risk_judge.as_seen(root, line, ".", str(root))}


@pytest.mark.parametrize("form", FORMS.values(), ids=FORMS)
def test_a_long_script_on_its_line_runs_on_a_fine_and_a_link_in_it_is_pinned(root, form):
    assert 4000 < len(SCRIPT) < 4300
    # (in inline code, one quoted word, a path stands between `=`, `:`, `,` or `;`)
    line = form.format(SCRIPT + "\nwhere=l/x;")
    assert link_reads.landings(line, root, ".", root) == [("l/x", "a/x")]
    assert _gate_open(seen(root, line), root, line, ".", str(root)) == ""


def words(most):
    """Short words, each three candidates that no other is: more than ordinary text has."""
    return " ".join(f"a{n:x},b{n:x}" for n in range(most))


def test_a_made_up_line_past_the_cap_is_told_the_limit_and_the_way_out(root):
    line = f"rm -rf l/x {words(1500)}"
    assert len(line) <= command_facts.MOST_LIMITED
    why = _gate_open(seen(root, line), root, line, ".", str(root))
    told = risk_judge.not_run(why, _told(why))["told"]
    assert f"more than {link_reads.MOST_NAMED:,} words that may be paths" in told
    assert "put a long script into a file and run that file" in told


def test_a_line_just_under_the_cap_is_followed_in_time(root):
    line = f"rm -rf l/x {words(1300)}"
    start = time.monotonic()
    assert link_reads.landings(line, root, ".", root) == [("l/x", "a/x")]
    # (0.5 s for 4,000 candidates on Windows; its disk in CI is ~30 times slower)
    assert time.monotonic() - start < (60 if os.environ.get("CI") else 10)
