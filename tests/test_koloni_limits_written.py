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
    "cat > t.py <<'E'\n{}\nE\n.venv/bin/python t.py",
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
    # (the file run later in the line, by a shell, by its path, by what a variable or a call holds)
    f"{WRITTEN}bash x",
    f"{WRITTEN}cat x | sh",
    f"{WRITTEN}source x",
    f"{WRITTEN}nohup ./x &",
    f"{WRITTEN}time ./x",
    f"{WRITTEN}! ./x",
    f"{WRITTEN}> log ./x",
    f"{WRITTEN}env A=1 ./x",
    f"{WRITTEN}timeout 5 ./x",
    f"{WRITTEN}(cd t; ./x)",
    f"{WRITTEN}mv x y; ./y",
    f"{WRITTEN}pwsh x.ps1",
    "tee x.sh <<'E'\n{}\nE\n./x.sh",
    "cat > x.bat <<'E'\n{}\nE\nx.bat",
    "T=/tmp/x.sh; cat > $T <<'E'\n{}\nE\nchmod +x $T && $T",
    "T=/tmp/x.sh; cat > $T <<'E'\n{}\nE\n/tmp/x.sh",
    "PY=.venv/bin/python; cat > t.py <<'E'\n{}\nE\n$PY t.py",
    f"{WRITTEN}. ./x",
    f"{WRITTEN}chmod +x x && ./x",
    f"{WRITTEN}true | ./x",
    f"{WRITTEN}sudo -u me ./x",
    f"{WRITTEN}timeout -s KILL 5 ./x",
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
    big = f"cat > big.js <<'B'\n{text}\nB"
    for run in (
        line.replace("node t.mjs", "sh t.mjs"),
        f"{line}\npkill python",
        # (the run past a long text: in another window than what it runs)
        f"cat > run.sh <<'E'\npkill python\nE\n{big}\nsh run.sh",
    ):
        assert command_facts.limit_at(run, cwd) == command_facts.STOPS_KOLONI


# --- a text piped into what only writes it (K345) ----------------------------------------------

KILLS = "const p = spawn('node', ['s.js']);\np.kill();"
WRITERS = [
    "{} | Set-Content x.mjs",
    "{} | Set-Content -Path x.mjs -Encoding UTF8; node x.mjs",
    "{} | Out-File x.mjs",
    "{} | Add-Content x.mjs",
    "{} | Tee-Object -FilePath x.mjs",
    "{} | tee x.mjs",
    "git status; {} |sc x.mjs",
    "{} | ac x.mjs",
]


@pytest.mark.parametrize("line", WRITERS)
@pytest.mark.parametrize(
    "text", [f"@'\n{KILLS}\n'@", f'@"\n{KILLS}\n"@', "'p.kill()'", '"p.kill()"']
)
def test_a_text_piped_into_what_writes_it_is_no_stop(line, text):
    assert command_facts.limit_at(line.replace("{}", text), ".") == ""


@pytest.mark.parametrize("text", [f"@'\n{KILLS}\n'@", "'p.kill()'"])
@pytest.mark.parametrize(
    "line",
    [
        "{} | node -",
        "{} | python -",
        "{} | iex",
        "{} | pwsh -",
        "{} | Tee-Object x.mjs | iex",
        "{} | Tee-Object x.mjs | node -",
        "{} | Set-Content x -PassThru | iex",
        "{} | tee >(bash)",
        "{} | Set-Content x.mjs; Stop-Process -Name python",
        "{} | Set-Content x.ps1; powershell -File x.ps1",
        "{} | Set-Content x; iex (gc x -raw)",
        "Stop-Process -Name python; {} | Set-Content x",
        "pkill python {} | tee x",
    ],
)
def test_one_that_goes_on_to_what_runs_it_is_read_as_before(line, text):
    assert command_facts.limit_at(line.replace("{}", text), ".") == command_facts.STOPS_KOLONI


# (as it was met, shortened: its quotes hold `|` and `{ }` for sh)
PROXY = (
    "import http from 'node:http'\nconst HEDEF = 1, BEKLE = Number(process.env.BEKLE ?? 0)\n"
    "const srv = spawn(process.execPath, ['src/server.js'], { env: { ...process.env, PORT: '1' } })\n"
    "const kapat = () => { try { srv.kill() } catch {} ; process.exit(0) }\n"
    "process.on('SIGINT', kapat); process.on('exit', () => { try { srv.kill() } catch {} })"
)
HERE_WRITES = [
    "$t = Join-Path $env:TEMP 'f8'; @'\n{}\n'@ | Set-Content -Path (Join-Path $t 'p.mjs') -Encoding "
    "utf8; $env:VERI = (Join-Path $t 'v.json'); node (Join-Path $t 'p.mjs')",
    "@'\n{}\n'@ | Out-File p.mjs",
    "@'\n{}\n'@ > p.mjs; node p.mjs",
    "Set-Content -Path p.mjs -Value @'\n{}\n'@; .venv\\Scripts\\python.exe p.mjs",
    "$c = @'\n{}\n'@; [IO.File]::WriteAllText('p.mjs', $c)",
]
# What runs it, or may, and what stands beside it.
HERE_RUNS = [
    "@'\n{}\n'@ | iex",
    "@'\n{}\n'@ | pwsh -",
    "@'\n{}\n'@ | Set-Content x.ps1; .\\x.ps1",
    "@'\n{}\n'@ | Set-Content x.ps1; & ./x.ps1",
    "@'\n{}\n'@ | Set-Content x; powershell -File x",
    "@'\n{}\n'@ | Set-Content x; & $p",
    "@'\n{}\n'@ | Set-Content x; . ./x",
    "@'\n{}\n'@ | Set-Content x; if ($?) { ./x }",
    "@'\n{}\n'@ | Set-Content function:f; f",
    "@'\n{}\n'@ | Set-Content x; $ExecutionContext.InvokeCommand.InvokeScript((gc x -raw))",
    "$c = @'\n{}\n'@; Set-Content x $c; $c | sh",
    # (whatever name it was written to: the review of 30 Dec 2026)
    "$n = 'x.p' + 's1'; @'\n{}\n'@ | Set-Content $n; if (1) {} & \".\\$n\"",
    "$n = 'x.p' + 's1'; @'\n{}\n'@ | Set-Content $n; return & $n",
    "@'\n{}\n'@ | Set-Content x; foreach ($i in .\\x) {}",
    "@'\n{}\n'@ | Set-Content x; $a = .\\x",
    "@'\n{}\n'@ | Set-Content x; python \"$(.\\x)\"",
    "@'\n{}\n'@ | Set-Content $n; Import-Module \".\\$n\"",
    "@'\n{}\n'@ | Set-Content $n; Start-Job -FilePath $n",
    "@'\n{}\n'@ | Set-Content $n; Start-ThreadJob -FilePath $n",
    "@'\n{}\n'@ | Set-Content x; Invoke-History",
    "@'\n{}\n'@ | Set-Content x; python -c \"import os;os.system(open('x').read())\"",
    "@'\n{}\n'@ | tee x; awk '{system($0)}' x",
    "@'\n{}\n'@ | Set-Content x; perl x",
    "@'\n{}\n'@ | Set-Content .git/hooks/pre-commit; git commit -m x",
    "@'\n{}\n'@ | Set-Content .git\\config; git log",
    "@'\n{}\n'@ | Set-Content x; $env:GIT_EXTERNAL_DIFF = 'sh x'; git diff",
    "@'\n{}\n'@ | Set-Content node.ps1; $env:PATH = '.'; node a",
    "@'\n{}\n'@ | Set-Content $PROFILE",
    # (sh reads no here-string: past the text's own quote stands a command)
    "@'\n'\n{}\n'\n'@ | sc x",
    'echo "@\'\n"\n{}\necho "\n\'@ | sc x"',
]


@pytest.mark.parametrize("stop", [*STOPS.values(), PROXY], ids=[*STOPS, "a proxy"])
@pytest.mark.parametrize("line", HERE_WRITES)
def test_a_here_string_that_is_only_written_is_no_limit(line, stop):
    assert command_facts.limit_at(line.replace("{}", stop), ".") == ""


@pytest.mark.parametrize("stop", ["pkill python", "Stop-Process -Name python"])
@pytest.mark.parametrize("line", HERE_RUNS)
def test_one_that_may_run_is_a_limit(line, stop):
    assert command_facts.limit_at(line.replace("{}", stop), ".") == command_facts.STOPS_KOLONI


HERE_TEXTS = [
    *(f"@'\n{one}\n'@" for one in (*STOPS.values(), KILLS)),
    *(f'@"\n{one}\n"@' for one in (KILLS, "$(Stop-Process -Name python)", "`$x; pkill python")),
]


# (told by number: one holds this process's own id)
@pytest.mark.parametrize("text", HERE_TEXTS, ids=range(len(HERE_TEXTS)))
@pytest.mark.parametrize(
    "then", ["", "; .\\x.ps1", "; bash x.ps1", "; & $p", "; $c = gc x.ps1; iex $c"]
)
def test_a_here_string_is_held_by_a_pipe_where_it_is_by_a_redirection(text, then):
    piped, sent = (f"{text} {by} x.ps1{then}" for by in ("| Set-Content", ">"))
    held = command_facts.limit_at(sent, ".")
    assert not held or command_facts.limit_at(piped, ".") == held


def test_what_a_quoted_text_runs_is_still_read():
    for line in (
        '"$(Stop-Process -Name python)" | Set-Content x',
        "Stop-Process -Name 'python' | Set-Content x",
        "'a' | Set-Content x; pkill python",
        "'p.kill()' | Set-Content x.ps1; ./x.ps1",
        "'p.kill()' | sc x; bash x",
    ):
        assert command_facts.limit_at(line, ".") == command_facts.STOPS_KOLONI, line
