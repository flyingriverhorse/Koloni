"""A4 / A5 of the s3a fix round. Sweeps of the folder's top K1 missed - a listing handed to a delete,
a mirror of an empty folder onto it - are told the judge (the `sweep` fact; no code limit since the
owner's 24 Dec 2026). A stop of KOLONİ's own process (or its
parent) by its id written out is `STOPS_KOLONI`; a shut down of the machine or session a limit of
its own; a stop by a port written out that is not KOLONİ's goes to the judge (the `kills` fact);
a program's name escaped (a backtick, a caret) is `unread`, asked."""

import os

import pytest

from app.shell import command_facts
from app.shell.commands import with_cwd


def limit(line):
    return command_facts.limit(with_cwd(line, "."))


@pytest.mark.parametrize(
    "line",
    [
        "robocopy empty . /MIR",
        "rsync -a --delete empty/ .",
        "Get-ChildItem -Force | Remove-Item -Recurse -Force",
        "ls -A | xargs rm -rf",
        "rm -rf $(ls -A)",
    ],
)
def test_a_listing_or_a_mirror_that_sweeps_the_top_is_told(line):
    def told(cwd):
        return ("sweep", command_facts.SWEEPS) in command_facts.line_facts(with_cwd(line, cwd))

    assert limit(line) == "" and told(".")
    assert not told("sub")  # (a folder below: not the top)


def test_a_stop_of_koloni_s_own_id_and_a_shut_down_are_limits():
    for own in (os.getpid(), os.getppid()):
        for line in (f"taskkill /PID {own} /F", f"kill -9 {own}", f"Stop-Process -Id {own}"):
            assert limit(line) == command_facts.STOPS_KOLONI, line
    assert limit("kill 4294967") == ""  # (another id: a stop of a program it started)
    for line in ("shutdown /s /t 0", "Restart-Computer", "Stop-Computer", "reboot", "logoff"):
        assert limit(line) == command_facts.SHUTS_DOWN, line
    assert limit("shutdown /a") == ""  # (a cancel)
    assert limit("sudo shutdown -h now") == command_facts.SHUTS_DOWN
    # (a program's word, never an argument's: a sign-out of a tool, a VM's halt, a branch's name)
    for line in (
        "docker logout",
        "npm logout",
        "gh auth logout",
        "vagrant halt",
        "git switch reboot",
    ):
        assert limit(line) == "", line
    assert limit('git commit -m "reboot the docs"') == ""


def test_a_stop_by_another_port_is_the_judges_by_koloni_s_own_a_limit(monkeypatch):
    monkeypatch.delenv("KOLONI_PORT", raising=False)
    monkeypatch.delenv("KOLONI_DEV", raising=False)
    for line in ("npx kill-port 3000", "pkill -f 'vite --port 5173'", "fuser -k 3000/tcp"):
        assert limit(line) == "", line
        assert "kills" in [kind for kind, _ in command_facts.line_facts(line)], line
    assert limit("npx kill-port 8790") == command_facts.STOPS_KOLONI
    monkeypatch.setenv("KOLONI_DEV", "1")
    assert limit("pkill -f 'vite --port 5173'") == command_facts.STOPS_KOLONI


def test_a_stop_by_koloni_s_own_name_is_a_limit_and_its_name_elsewhere_none():
    # (`koloni`: what an installed one is started by)
    for line in (
        "taskkill /F /IM koloni.exe",
        "Stop-Process -Name koloni",
        "pkill koloni",
        "killall koloni",
    ):
        assert limit(line) == command_facts.STOPS_KOLONI, line
        assert command_facts.surely_stops(line, "."), line
    for line in (
        "cd koloni; ls",
        "rm -rf koloni",
        'git commit -m "pkill koloni"',
        "git clone https://example.invalid/koloni",
        "docker stop koloni",
        "Get-Process koloni",
        "koloni --help",
        "taskkill /IM mykoloni.exe",
    ):
        assert limit(line) == "", line


@pytest.mark.parametrize("line", ["Stop-Pr`ocess -Name node", "task^kill /IM node.exe /F"])
def test_an_escaped_programs_name_is_unread(line):
    assert ("unread", command_facts.ESCAPED) in command_facts.line_facts(line)
