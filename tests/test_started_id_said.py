"""A program a line started and stops again: its number said in a text on the way (K378)."""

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
