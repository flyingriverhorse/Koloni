"""A program a line started and stops again: its number said in a text on the way (K378)."""

import os

import pytest

from app.shell import command_facts
from app.shell.commands import _stops_koloni as stops_koloni
from app.shell.commands import copy_reason, harms


@pytest.mark.parametrize(
    "command",
    [
        '$p = Start-Process x -PassThru; "STARTED PID $($p.Id)"; Start-Sleep 3; '
        "Stop-Process -Id $p.Id",
        '$p = Start-Process x -PassThru; Stop-Process -Id $p.Id -Force; "killed $($p.ID)."',
        '$p = Start-Process x -PassThru\nWrite-Host "pid=$($P.Id) ($($p.Id))"\n'
        "Stop-Process -Id $p.Id",
    ],
)
def test_a_started_programs_id_said_in_a_string_is_only_read(command):
    assert harms(command) == "", command
    assert copy_reason(command, False, "/work/proj", "/work/rt") == "", command
    assert command_facts.limit(command) == "", command


# Its id said is the one reading let by: what may set the variable anew, or hand its id on, beside
# such a string or in it, is asked as before.
@pytest.mark.parametrize(
    "then",
    [
        "$p.Id = 4",
        "$p = gps node",
        "$P=gps node",
        '"$($p.Id; $p = gps node)"',
        '"$($p = gps node; $p.Id)"',
        '"$($p.Id)$($p = gps node)"',
        '"$($p.Id) $(sv p (gps node))"',
        '"$($p.Id)" | Tee-Object -Variable p',
        '"$($p.Id)" | Set-Variable p',
        'gps -Id "$($p.Id)" -OutVariable p',
        'gps "x;" -OutVariable p "$($p.Id);"',
        'Set-It ([ref]$p) "$($p.Id)"',
        "$h = @{OutVariable = 'p'}; gps node @h",
        '$p, $q = (gps node), "$($p.Id)"',
        'foreach ($p in gps node) { "$($p.Id)" }',
        'iex "`$p = gps node; $($p.Id)"',
        '"$p"',
        '"$($p.Id) $($p.Refresh())"',
        # (no such string: not let by, though only read)
        "$p.Id",
        "$($p.Id)",
        "'$($p.Id)'",
        '"$( $p.Id )"',
        "gps -Id $p.Id",
    ],
)
def test_a_started_variable_is_the_lines_own_only_past_its_id_said_in_a_string(then):
    for said in ("", '"PID $($p.Id)"; '):
        command = f"$p = Start-Process x -PassThru; {said}{then}; Stop-Process -Id $p.Id"
        assert stops_koloni(command), command
        assert command_facts.limit(command) == command_facts.STOPS_KOLONI, command


@pytest.mark.parametrize(
    "command",
    [
        "$p = Start-Process x -PassThru; $q = $p.Id; Stop-Process -Id $q",
        '$p = Start-Process x -PassThru; $q = "$($p.Id)"; Stop-Process -Id $q',
        '$p = Start-Process x -PassThru; "$($p.Id)" > a; Stop-Process -Id (gc a)',
        '$p = gps node; "$($p.Id)"; Stop-Process -Id $p.Id',
        '$p = Start-Process x -PassThru; "$($q.Id)"; Stop-Process -Id $q.Id',
        # (sh's: its `$( )` runs what it holds)
        'sleep 9 & PID=$!; echo "$($PID.id)"; kill $PID',
    ],
)
def test_an_id_said_in_a_string_makes_no_other_stop_the_lines_own(command):
    assert stops_koloni(command), command
    assert command_facts.limit(command) == command_facts.STOPS_KOLONI, command


# sh's own form (refused live, 31 Dec 2026): the variable set once, from `$!`; what throws the
# stop's words away is no target of it, and a `wait` for it changes nothing.
BEHIND = "python server.py & S=$!; sleep 2; "


@pytest.mark.parametrize(
    "command",
    [
        BEHIND + "kill $S",
        BEHIND + 'kill "$S"',
        BEHIND + "kill -9 $S || true",
        BEHIND + "kill $S 2>/dev/null",
        BEHIND + 'kill -9 "$S" 2>/dev/null || true',
        BEHIND + "kill $S >/dev/null 2>&1; ls",
        BEHIND + "kill $S; wait $S 2>/dev/null",
        BEHIND + 'curl -s localhost:5000; kill $S; wait "$S"',
        BEHIND + "kill $S 2>$null",
        BEHIND + "kill $S &>/dev/null; wait $S",
        "$p = Start-Process x -PassThru; Stop-Process -Id $p.Id 2>$null",
        "$p = Start-Process x -PassThru; Stop-Process -Id $p.Id -Force *>$null; ls",
        BEHIND.replace("; ", "\n") + "kill $S 2>/dev/null",
        "python server.py >/dev/null 2>&1 & S=$! && sleep 2 && kill $S 2> /dev/null",
        "python server.py & sleep 2; kill $! 2>/dev/null",
    ],
)
def test_a_program_sent_behind_is_stopped_by_its_id(command):
    assert harms(command) == "", command
    assert not stops_koloni(command), command
    assert command_facts.limit(command) == "", command


@pytest.mark.parametrize(
    "then",
    [
        "kill -9 $S $(pgrep python)",
        "kill $S 2>/dev/null $(pgrep python)",
        "kill $S `pgrep python` 2>/dev/null",
        "kill -- -$S 2>/dev/null",
        "kill -9 -$S",
        "kill 0 2>/dev/null",
        "kill -1 2>/dev/null",
        "kill -9 -1",
        "kill 2>/dev/null",
        "kill $PPID 2>/dev/null",
        "kill $S $T",
        "kill $T 2>/dev/null",
        "kill $S2>/dev/null",  # (the variable S2)
        "kill $S 2>$(pgrep python)",
        "kill $S 2>$null $(pgrep python)",
        "kill $S 2>$nul",
        "kill 2>$null",
        "Stop-Process -Name python 2>$null",
        'echo "$S"; kill $S',  # (kept so: small)
        "pgrep python | xargs kill 2>/dev/null",
        "pkill python 2>/dev/null",
        "S=5; kill $S",
        "S=$(pgrep python); kill $S 2>/dev/null",
        "s=5; kill $s",
        "S+=1; kill $S",
        "export S=5; kill $S",
        "read S < f; kill $S",
        "read S 2>/dev/null < f; kill $S",
        "wait -n -p S; kill $S",
        "wait $S | read S; kill $S",
        "echo $S > f; kill $S",
        "echo $((S=5)); kill $S",
        "echo ${S:=5}; kill $S",
        'echo "$S $(read S)"; kill $S',
        "for S in 5 6; do kill $S; done",
        "printf -v S 5; kill $S",
        'eval "S=5"; kill $S',
    ],
)
def test_any_other_stop_beside_it_is_refused_as_before(then):
    assert command_facts.limit(BEHIND + then) == command_facts.STOPS_KOLONI, then


def test_koloni_s_own_id_is_found_beside_another():
    own = os.getpid()
    for line in (f"{BEHIND}kill $S {own}", f'{BEHIND}kill -9 "$S" {own} 2>/dev/null'):
        assert command_facts.limit(line) == command_facts.STOPS_KOLONI, line
    for line in (f"kill 5 {own}", f"taskkill /F /PID 5 /PID {own}", f"Stop-Process -Id 5,{own}"):
        assert command_facts.limit(line) == command_facts.STOPS_KOLONI, line
    # (its words thrown away before it, too)
    for line in (
        f"kill >/dev/null {own}",
        f"kill 5 > /dev/null {own}",
        f"kill -9 >/dev/null 2>&1 {own}",
        f"kill 2>$null {own}",
        f"kill -s KILL {own} 2>/dev/null",
        f"kill %1 {own} 2>/dev/null",
        f"{BEHIND}kill $S &>/dev/null {own}",
        f"{BEHIND}kill $S >&2 {own}",
        f"Stop-Process 2>&1 -Id {own}",
        f"Stop-Process -Id *>$null {own}",
        f"taskkill /F /PID >/dev/null {own}",
        f"Stop-Process {own} 2>$null",
        f"spps -Force {own}",
        f"Stop-Process -Id:{own}",
        f'Stop-Process -Id "{own}"',
        f"kill '{own}' 2>/dev/null",
        f"taskkill /PID:{own}",
        f"kill -s TERM {own}",
    ):
        assert command_facts.limit(line) == command_facts.STOPS_KOLONI, line


def test_another_commands_number_is_no_id_of_the_stops():
    own = os.getpid()
    for line in (
        f"kill 1234; /bin/sleep {own}",
        f"kill 1234\n/bin/sleep {own}",
        f"kill 5; echo {own}",
        f"kill 5 2>/dev/null; ls {own}",
        f"kill 5{own}",
        f"git commit -m 'kill {own}'",
        f"echo done, no kill; ls {own}",
    ):
        assert command_facts.limit(line) == "", line
