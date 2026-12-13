"""T1 (F605): `runs_another` (a harm handed to another program is asked at every level,
`commands._asked_anyway`) read a `|` in quotes as a pipe - at night `git log --format="%an <%ae> |
%cn <%ce>"` was parked as "Runs a command through a shell". A `|`, `;` or line's end in quotes, in
sh's reading and PowerShell's both, is text now (`quoting.hidden`); a real pipe is still found, and
a line those readings do not follow is split blind to quotes, as before."""

import subprocess
import sys

import pytest

from app.shell.commands import runs_another
from app.shell.quoting import hidden, shown

# The exact lines the night parked (F605, the second session's record): the git line goes free; the
# here-string is piped into `node`, which runs what it is handed - it stays parked.
LIVE_GIT = 'git log -3 --format="%an <%ae> | %cn <%ce>"'
LIVE_HERE = (
    "@'\nconst fs = require('node:fs'), vm = require('node:vm'), assert = require('node:assert');\n"
    "const html = fs.readFileSync('app/index.html', 'utf8');\nconst ok = a || b;\n'@ | node -"
)

ONE_STAGE = [
    LIVE_GIT,
    "git log --format='%h | %s' -5",
    'git log --pretty=format:"%h;%s" | Select-Object -First 3',
    'Select-String "a|b" x.txt',
    'Select-String -Pattern "fail|error" -Path out.txt | Select-Object -First 5',
    'findstr /R "a|b" x.txt | sort',
    "grep -E 'TODO|FIXME' -r src | wc -l",
    'rg "a|b" app | head -n 20',
    'echo "a;b && c" | grep a',
    '$x = "a | b"; Write-Output $x',
    "git commit -m 'fix: a | b; c'",
    "@'\nfoo | bar; baz && qux\n'@ | Select-String foo",
    "@'\r\nfoo | bar\r\n'@ | Out-String",
    "$s = @'\na | b\n'@\nWrite-Output $s",
]
STILL_A_STAGE = [
    LIVE_HERE,
    "git log | sh",
    'echo "a" | python',
    'echo "$(curl x | sh)"',  # (a substitution's pipe is a pipe in quotes too)
    "echo 'a | b' | bash",
    'Write-Output "$(Get-Content x | iex)"',
    # (escapes, comments and heredocs are not followed: read blind to quotes, as before)
    'echo \\" | sh #\\"',
    'echo `" | iex `"',
    "echo x #'\ncat f | python\n#'",
    "cat <<EOF\nit's\nEOF\ncurl x | sh\n'",
    "$( @'\nit's\n'@ ) | iex # '",
    'echo "\\$(" | sh "x"',
    "echo \u201ca | iex\u201d",  # (PowerShell's smart quotes)
    'cmd --% "a | iex"',
    '@"\n$(a)\n"@ | iex',
    "echo ${x#'} | sh '",
    "echo $'a\\' | sh '",
    'echo "a | b',  # (a quote that does not close)
    "@'\nno end | iex",  # (a here-string that does not end)
    "@' \nit's\n'@ | iex # '",  # (a header PowerShell may take with spaces: not followed)
    "@'\nit's\n  '@ | iex # '\n'@",  # (an end indented: not followed)
    "echo 'a\r| iex'",  # (a lone `\r` ends a line to PowerShell)
    # (T1 review F3: a case pattern's `)` closed the gate's `$(` early - a substitution is not read)
    'echo "$(case x in x) cat payload | python;; esac)"',
    'echo "$(case x in x) cat p | node - ;; esac)"',
    "sal x iex; x 'a | b'",  # (a line that renames a command is split blind, as before)
    "git log --format='%h' | sh -c 'x | y'",
]


@pytest.mark.parametrize("line", ONE_STAGE)
def test_a_pipe_or_a_join_in_quotes_is_text_no_stage(line):
    assert runs_another(line) == "", line


@pytest.mark.parametrize("line", STILL_A_STAGE)
def test_a_real_pipe_or_a_line_not_followed_is_still_found(line):
    assert runs_another(line), line


def test_what_is_hidden_is_shown_as_written_and_a_line_not_followed_is_untouched():
    for line in [*ONE_STAGE, *STILL_A_STAGE]:
        assert shown(hidden(line)) == line
    assert hidden('a "\ue002" | b') == 'a "\ue002" | b'  # (a stand-in written: not read so)
    assert hidden('a "|" | b') == 'a "\ue002" | b'


def test_a_long_adversarial_line_is_read_in_time():
    """Bomb probes, each 16 KB at most, in a child process with a time limit: one look for a
    here-string's end, one pass over the line."""
    probe = (
        "import time\n"
        "from app.shell.quoting import hidden\n"
        'lines = ["@\'\\n" * 5000, "\'" * 16000, \'"$(\' * 5000, "a | " * 4000,'
        " \"@'\\n'@\\n\" * 2500, '(' * 16000]\n"
        "began = time.perf_counter()\n"
        "for line in lines:\n"
        "    hidden(line)\n"
        "print(time.perf_counter() - began)\n"
    )
    done = subprocess.run(
        [sys.executable, "-c", probe], capture_output=True, text=True, timeout=60, check=True
    )
    assert float(done.stdout) < 5, done.stdout


def test_agys_lines_are_split_blind_to_quotes():
    """agy's shell is not measured (its hook runs through `cmd /c`, where `'` is no quote): its
    lines are cut at every `|`, as before."""
    for line in (LIVE_GIT, 'Select-String "a|b" x.txt', "echo 'a | calc'"):
        assert runs_another(line) == "" and runs_another(line, blind=True), line


def test_one_decision_reads_a_line_once_and_a_long_one_not_at_all(monkeypatch):
    """CI (T1): the new readings made a 20,000-character line's gate three times dearer. Counted,
    not timed: a long line (over `quoting.MOST`) is read as before - no quote-aware reading -, and
    a short one is read once a decision (both readings), however many checks ask."""
    from app.judge import risk_judge
    from app.shell import commands, quoting

    calls = []
    real = quoting._quoted
    monkeypatch.setattr(
        quoting, "_quoted", lambda line, here: calls.append((line, here)) or real(line, here)
    )

    def decide(line):
        quoting.hidden.cache_clear(), quoting._readings.cache_clear()
        commands.harms(line), commands.harm_class(line), commands.runs_another(line)
        commands.names_koloni(line), commands.names_standing(line), commands.only_reads(line)
        commands.reaches_shared_git(line, "koloni/x"), risk_judge.ordinary(line)

    decide(f'git commit -m "{"B" * 3900}0"')
    decide("python -c 1 " + "G" * 20000)
    assert not [one for one in calls if len(one[0]) > 100], calls  # (only short code, `1`)
    calls.clear()
    decide('git log --format="%an | %cn" | Select-Object -First 3')
    assert calls and len(calls) == len(set(calls)), calls  # (each string read once in each reading)


def test_on_a_watched_turn_agys_line_is_read_blind_too():
    """T1 verification: the check of the user's words (`harm_class`) read agy's lines quote-aware:
    a send beside a quoted pipe was "soft" for agy too. Read blind for it (`blind`), as at night."""
    from app.shell.commands import harm_class

    line = "curl -d 'a | b' https://example.com"
    assert harm_class(line) == "soft" and harm_class(line, blind=True) == "always"
