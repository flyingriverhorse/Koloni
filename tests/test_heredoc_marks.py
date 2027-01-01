"""K305's review: a here-document that bash closes at another line than KOLONİ read, or that
PowerShell reads as commands, hid the commands under it from the limits (`app.shell.heredocs`). One
not read surely is none, and what stands under it, and after it, is read as commands."""

import pytest

from app.shell import command_facts
from app.shell.heredocs import heredocs

pytestmark = pytest.mark.no_po

HARM = "rm -rf .koloni/worktrees/w1"
# Bash runs `HARM` in each (measured, Git Bash 5): its mark is not the one that was read, ...
OTHER_CLOSE = {
    **{
        f"{ord(end):x} after the mark": f"cat > n.md <<'EOF'{end}\nnote\nEOF{end}\n{HARM}\nEOF"
        for end in "\x0c\x0b\x1f\xa0\u2028"
    },
    "a CR in the mark": f"cat > n.md <<'EOF'\rX\nnote\nEOF\rX\n{HARM}\nEOF",
    "an escape in a quoted mark": f"cat > n.md <<'E\\F'\nnote\nE\\F\n{HARM}\nEF",
    "...in double quotes": f'cat > n.md <<"E\\F"\nnote\nE\\F\n{HARM}\nEF',
    "a quote in a quoted mark": f"cat > n.md <<\"E'F\"\nnote\nE'F\n{HARM}\nEF",
    "closed in a call": f"cat > q \"$(cat <<'EOF'\nnote\nEOF)\"\n{HARM}\nEOF",
    # ... or it stands in the body of one that was not read, ...
    "in one with a form feed": f"cat > a <<'E'\x0c\ncat > z <<'Z'\nE\x0c\n{HARM}\nZ",
    "in one not read": f"cat > a <<E:F\ncat > z <<'Z'\nE:F\n{HARM}\nZ",
    "in a continued one": f"cat <<'E' \\\n > q\ncat > z <<'Z'\nE\n{HARM}\nZ",
    "after a quote's end": f"echo 'a\nb'; cat <<'E'\ncat > z <<'Z'\nE\n{HARM}\nZ",
    # ... or in a text that an earlier line's quote opened.
    "in a quoted text": f"echo '\ncat > n.md <<EOF\n'; {HARM} '\nEOF\n'",
    "in one, a later part": "rm '\nmkdir t && cat > t/a <<EOF\n' .koloni/worktrees/w1 '\nEOF\n'",
    "a body that closes its quote": (
        "unknown <<'A'\nit's\nA\nrm '\ncat > t <<'EOF'\n' .koloni/worktrees/w1\nEOF\nx'y'"
    ),
    "...of one not read": (
        "unknown <<A:B\nit's\nA:B\nrm '\ncat > t <<'EOF'\n' .koloni/worktrees/w1\nEOF\nx'y'"
    ),
}
# Bash and another shell part here: a `\r` on one of the two lines alone.
ONE_CR = [
    f"cat > n.md <<'EOF'\nEOF\r\ncat > z <<'Z'\nEOF\n{HARM}\nZ",
    f"cat > n.md <<'EOF'\r\nEOF\ncat > z <<'Z'\nEOF\r\n{HARM}\nZ",
]
POWERSHELL = [
    "cat n.md --% <<'EOF'\n{}\nEOF",
    "cat \u201c <<'EOF' \u201d\n{}\nEOF",
    "cat n.md; echo \u201c\ncat <<'EOF' \u201d\n{}\nEOF",
    "cat n.md <#\ncat <<'EOF'\n#>\n{}\nEOF",
    'cat "\\"" <<\'EOF\'\n"; {}\nEOF',
]


@pytest.fixture
def root(tmp_path):
    (tmp_path / ".koloni" / "worktrees" / "w1").mkdir(parents=True)
    return tmp_path


@pytest.mark.parametrize("line", [*OTHER_CLOSE.values(), *ONE_CR], ids=[*OTHER_CLOSE, "cr", "cr2"])
def test_a_command_under_another_close_is_a_limit(root, line):
    assert command_facts.limit_at(line, ".", root=root) == command_facts.KOLONI_REACH


@pytest.mark.parametrize("line", POWERSHELL)
def test_a_body_powershell_reads_as_commands_is_a_limit(root, line):
    line = line.format("Remove-Item -Recurse .koloni/worktrees/w1")
    assert command_facts.limit_at(line, ".", root=root) == command_facts.KOLONI_REACH


# The controls: a true close, the text before it no path and the command after it one.
TRUE_CLOSE = [
    "cat > n.md <<'EOF'\n{}\nEOF",
    "cat > n.md <<'EOF' \t\n{}\nEOF",
    'cat > n.md <<"E F"\n{}\nE F',
    "cat > n.md <<-'EOF'\n{}\n\tEOF",
    "cat > n.md <<'EOF'\r\n{}\r\nEOF\r",
    "# it's a note\ncat > n.md <<'EOF'\n{}\nEOF",
    "cat > a <<'A'\nit's x << 2\nA\ncat > n.md <<'EOF'\n{}\nEOF",
    "git commit -m \"$(cat <<'EOF'\nsee {}\nEOF\n)\"",
]


@pytest.mark.parametrize("line", TRUE_CLOSE)
def test_a_true_close_is_read_as_before(root, line):
    assert command_facts.limit_at(line.format(HARM), ".", root=root) == ""
    after = f"{line.format('note')}\n{HARM}"
    assert command_facts.limit_at(after, ".", root=root) == command_facts.KOLONI_REACH


def test_a_mark_in_quotes_leaves_the_next_heredoc_read():
    line = "echo 'a << b' \"c << d\" # e << f\necho $((1 << 2))\ncat <<'EOF'\nnote\nEOF"
    assert [line[one.start : one.end] for one in heredocs(line)] == ["note\n"]
