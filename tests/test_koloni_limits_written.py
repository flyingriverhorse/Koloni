"""K319: the text a line writes to a file, or hands to an interpreter, is no command: a load test
with `p.kill('SIGKILL')` in it, written by `cat > crowd.mjs <<'E'` and run by node, was refused as a
stop of KOLONİ. What a shell runs, may run later in the line, or KOLONİ does not read surely still
is one (`own_data.without_written`)."""

import os

import pytest

from app.shell import command_facts
from app.shell.commands import harms

pytestmark = pytest.mark.no_po

STOPS = {
    "a child's kill": "setTimeout(()=>p.kill('SIGKILL'),700);",
    "a shut down": "reboot",
    "its own id": f"kill -9 {os.getpid()}",
    "by name": "pkill python",
}
TEXT = [
    # (as it was met, shortened)
    "T=$(cygpath -m \"$(mktemp -d)\"); cat > $T/crowd.mjs <<'E'\n{}\nE\n"
    'node $T/crowd.mjs "$(cygpath -m "$PWD")/target/links.exe" $T',
    "cat > t.mjs <<'E'\n{}\nE\nnode t.mjs",
    "PY=.venv/bin/python; cat > t.py <<'E'\n{}\nE\n$PY t.py",
    "mkdir t && cat > t/a.md <<E\n{}\nE",
    "cat > README.md <<'E'\n{}\nE",
    "git commit -F - <<'E'\n{}\nE",
    "timeout 60 python - <<'E'\n{}\nE",
    "node <<'E' 2>&1 | tail -5\n{}\nE",
]
WRITTEN = "cat > x <<'E'\n{}\nE\n"
RUN = [
    "{}",
    "bash <<'E'\n{}\nE",
    "cat <<'E' | bash\n{}\nE",
    "env -u python csh <<'E'\n{}\nE",
    "unknown <<'E'\n{}\nE",
    "cat > x <<E\n{}\n$(date)\nE",
    "cat > x <<E\n{}\n`date`\nE",
    "$(cat <<'E'\n{}\nE\n)",
    "T=$(true; cat <<'E'\n{}\nE\n); $T",
    "cat > n <<'E'\x0c\nx\nE\x0c\n{}\nE",
    "cat > x <<'E'\nhi\nE\n{}",
    "cat > Makefile <<'E'\nall:\n\t{}\nE\nmake",
    # (the file run later in the line, by a shell, by its path, by what a variable or a call holds)
    f"{WRITTEN}bash x",
    f"{WRITTEN}fish x",
    f"{WRITTEN}. ./x",
    f"{WRITTEN}chmod +x x && ./x",
    f"{WRITTEN}true | ./x",
    f"{WRITTEN}sudo -u me ./x",
    f"{WRITTEN}make -f x",
    f"{WRITTEN}find . -name y -exec ./x ';'",
    f"{WRITTEN}for i in 1; do ./x; done",
    f"{WRITTEN}P=./x; $P",
    f"{WRITTEN}P=a; read P < x; $P",
    f"{WRITTEN}C=$(cat x); $C",
    f"{WRITTEN}$(cat x)",
    f'{WRITTEN}echo "$(./x)"',
    f"{WRITTEN}echo '$(' ; ./x ')'",
]


@pytest.mark.parametrize("stop", STOPS.values(), ids=STOPS)
@pytest.mark.parametrize("line", TEXT)
def test_a_stop_in_a_written_text_is_no_limit(line, stop):
    assert command_facts.limit_at(line.replace("{}", stop), ".") == ""


@pytest.mark.parametrize("stop", STOPS.values(), ids=STOPS)
@pytest.mark.parametrize("line", RUN)
def test_a_stop_that_a_shell_runs_or_may_run_is_a_limit(line, stop):
    why = command_facts.limit_at(line.replace("{}", stop), ".")
    assert why in (command_facts.STOPS_KOLONI, command_facts.SHUTS_DOWN)


def test_a_load_test_that_kills_its_own_server_goes_to_the_judge():
    assert harms(TEXT[0].replace("{}", STOPS["a child's kill"]), False)


@pytest.mark.parametrize("cwd", [".", "web"])
def test_a_long_text_is_read_as_one(cwd):
    # (longer than MOST_READ: the limits read it in windows)
    text = (
        "\n".join(f'const v{n} = load("f{n}.json");' for n in range(200)) + "\np.kill('SIGKILL');"
    )
    line = f"cat > t.mjs <<'E'\n{text}\nE\nnode t.mjs"
    assert len(line) > command_facts.MOST_READ
    assert command_facts.limit_at(line, cwd) == ""
    for run in (line.replace("node t.mjs", "sh t.mjs"), f"{line}\npkill python"):
        assert command_facts.limit_at(run, cwd) == command_facts.STOPS_KOLONI
