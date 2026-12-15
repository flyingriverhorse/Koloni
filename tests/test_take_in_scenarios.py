"""Slice 30's acceptance set: taking a sub-agent's work in. Written before the code.

A file both the agent and the project changed is merged line by line (git's own merge, on
the text the copy started from): different lines go together by themselves, the same lines
are asked about - with both sides' times, and nothing chosen for the user. The joined state
is written into the agent's copy and the project's check command runs there, before the
project is touched and before the user is asked. What was taken can then be committed, by
the user's own click, as a commit of those files alone.
"""

import os
import shutil
import subprocess
import sys

import pytest

from app.agent import take_in_gates
from tests.conftest import (
    set_settings,
)
from tests.keyed import NO_ORIGIN
from tests.test_chat_flow import text  # noqa: E402
from tests.test_claim_scenarios import write  # noqa: E402
from tests.test_parallel import until  # noqa: E402
from tests.test_spawn import call, step  # noqa: E402

ORIGIN = "http://127.0.0.1:8790"
LINES = "one\ntwo\nthree\nfour\nfive\nsix\nseven\n"
CHECK = (
    "import os, sys\n"
    "said = open('lines.txt', encoding='utf-8').read()\n"
    "print('CWD=' + os.getcwd())\n"
    "sys.exit(0 if all(word in said for word in sys.argv[1:]) else 1)\n"
)
needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")
LONG = 20.0


# (K3a: the module's own tests as the app runs; its tests of KOLONİ's own way in of a plain copy
# are in `test_take_in_scenarios_old_order`, its helpers here as they were)
@pytest.fixture(autouse=True)
def take_in_on(monkeypatch):
    monkeypatch.setattr(take_in_gates, "ON", True)


# 0.1.7 (Test before adding gone): Take in's check runs the tests the Coder wrote, the root part's
# test command narrowed to them - the old check `python check.py WORDS` is the Coder's own test
# (`own_test`), and the check's command is `RUNS` narrowed to it (`CHECKED`).
RUNS = f"{sys.executable} -m pytest -q"
OWN = "test_lines.py"
CHECKED = f"{RUNS} {OWN}"


def root_runs(runs=RUNS, **more):
    """A project whose root part runs `runs`, and no end check: these are Take in's tests - the
    end check would run the Coder's test again, in the project, and count among the commands."""
    return {"check_command": runs, **more}


def own_test(*words, id="own", path=OWN, body=None):
    """The Coder's step writing its own test: `python check.py WORDS` exits 0 where it runs - or
    `body`, the test's own lines."""
    body = body or (
        f"ran = subprocess.run([sys.executable, 'check.py', *{list(words)!r}])\n"
        "assert ran.returncode == 0"
    )
    inside = "".join(f"    {line}\n" for line in body.splitlines())
    return step(write(path, f"import os, subprocess, sys\n\n\ndef test_lines():\n{inside}", id))


# The lines in `.github/`, a folder that steers agents: a copy's change of them waits on its card
# at Auto-edit (0.2.0), where one of `lines.txt` goes in by itself.
STEERS = ".github/lines.txt"


def steers(project_dir):
    (project_dir / ".github").mkdir(exist_ok=True)
    (project_dir / STEERS).write_bytes(LINES.encode())


def edit(old, new, id="e", path="lines.txt"):
    return call("edit_file", {"path": path, "old_string": old, "new_string": new}, id)


def start(
    make_client,
    project_dir,
    coder,
    project=None,
    content="go",
    lead=None,
    repo=False,
    **conversation,
):
    """A lead that opens one Coder, in a project with `lines.txt` and `check.py` in it - with
    `repo`, a git repository of them and whatever else the test put there (each agent of a plain
    chat's Orchestrator works on a git branch of its own: 0.1.14); returns the client, the
    project's and the conversation's ids, and the run's."""
    (project_dir / "lines.txt").write_bytes(LINES.encode())
    (project_dir / "check.py").write_bytes(CHECK.encode())
    if repo and not (project_dir / ".git").exists():
        repository(project_dir)
    client, _model = make_client(
        {
            "Lead": lead
            or [step(call("spawn_agent", {"role": "Coder", "task": "do it"}, "s")), text("done")],
            "Coder": coder,
        }
    )
    client.headers["Origin"] = ORIGIN
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    set_settings(client, pid, **(project or {}))
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    settings = {"permission_mode": "full_auto", "spawn_approval": "never", **conversation}
    assert client.patch(f"/api/conversations/{cid}", json=settings).status_code == 200
    run = client.post(f"/api/conversations/{cid}/messages", json={"content": content}).json()["run"]
    return client, pid, cid, run["id"]


def meanwhile(project_dir, old, new, path="lines.txt"):
    """The user changes the project's own file while the agent is at work in its copy."""
    target = project_dir / path
    target.write_bytes(target.read_bytes().replace(old.encode(), new.encode()))


def lines(project_dir, path="lines.txt"):
    return (project_dir / path).read_bytes().decode().split("\n")[:-1]


def card(client, cid, status="pending"):
    snap = until(
        client, cid, lambda s: [m["status"] for m in s["merges"]] == [status], timeout=LONG
    )
    return snap["merges"][0]


def of(merge, path="lines.txt"):
    return next(f for f in merge["files"] if f["path"] == path)


def same(a, b):
    return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


def git(folder, *args):
    done = subprocess.run(["git", *args], cwd=folder, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


def repository(folder):
    git(folder, "init", "-q", "-b", "main")
    git(folder, "config", "user.email", "user@example.com")
    git(folder, "config", "user.name", "The User")
    git(folder, "config", "commit.gpgsign", "false")
    git(folder, "config", "core.autocrlf", "false")  # (a merge writes the bytes it was given)
    # (A newer git - macOS's - runs its upkeep after a commit, in the background: a copy of the
    # git folder met its lock file come and go.)
    git(folder, "config", "maintenance.auto", "false")
    git(folder, "add", "-A")
    git(folder, "commit", "-q", "-m", "as it was")


def ready(project_dir):
    """The project as `start` writes it, its first commit made: every agent the Orchestrator opens
    works on a git branch of its own (0.1.14), and git holds one only in a repository."""
    (project_dir / "lines.txt").write_bytes(LINES.encode())
    (project_dir / "check.py").write_bytes(CHECK.encode())
    repository(project_dir)


# --- different lines go together by themselves ----------------------------------------------


# --- the same lines are asked about ---------------------------------------------------------


# --- the check: on the joined state, in the copy, before the user is asked --------------------


GO_ON = step(call("message_agent", {"to": "Coder", "message": "fix it"}, "m"))


# --- K-evrim review: a check the gates ask about (it deletes) -----------------------------------

# pytest empties its --basetemp folder first: what `harms` sees (0.1.7: a check is a pytest line
# narrowed to the Coder's tests - `python check.py one || rm -rf dist` is no line it narrows).
HARMS = f"{RUNS} --basetemp=dist"
HARMS_CHECKED = f"{HARMS} {OWN}"


def asked_command(client, cid):
    snap = until(
        client, cid, lambda s: any(c["status"] == "proposed" for c in s["commands"]), timeout=LONG
    )
    one = next(c for c in snap["commands"] if c["status"] == "proposed")
    why = next(t for t in snap["tool_calls"] if t["id"] == one["tool_call_id"])["why_asked"]
    return one, why


# --- the commit: the user's own click, of the files that were taken ---------------------------


# --- only the app's own page sets what runs ---------------------------------------------------


def test_the_check_command_and_the_measure_command_are_the_users_alone(make_client, project_dir):
    client, _model = make_client({"Lead": [text("x")]})
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    # (0.1.7, Test before adding gone: what the check narrows is the root part's test command, set
    # on the project map)
    test = f"/api/projects/{pid}/map/test"
    for origin, status in ((None, 403), ("http://evil.example", 403), (ORIGIN, 200)):
        headers = {"Origin": origin} if origin else {}
        root = {"path": "./", "command": "python -m pytest -q"}
        assert client.put(test, json=root, headers=headers).status_code == status
    for url, change in (
        (f"/api/projects/{pid}", {"measure_command": " python measure.py "}),
    ):  # (K-evrim: it is run, too; the commit setting is gone since 0.2.0)
        assert client.patch(url, json=change, headers=NO_ORIGIN).status_code == 403
        evil = {"Origin": "http://evil.example"}
        assert client.patch(url, json=change, headers=evil).status_code == 403
        assert client.patch(url, json=change, headers={"Origin": ORIGIN}).status_code == 200
    kept = {**client.get("/api/projects").json()[0], **client.get("/api/settings").json()}
    parts = client.get(f"/api/projects/{pid}/map").json()["parts"]
    assert next(part["test"] for part in parts if part["path"] == "./") == "python -m pytest -q"
    assert kept["measure_command"] == "python measure.py" and "git_commit" not in kept
    too_long = {"path": "./", "command": "x" * 501}
    assert client.put(test, json=too_long, headers={"Origin": ORIGIN}).status_code == 422
    assert (
        client.patch(
            f"/api/projects/{pid}", json={"measure_command": "x" * 501}, headers={"Origin": ORIGIN}
        ).status_code
        == 422
    )
    assert (
        client.patch(
            f"/api/projects/{pid}", json={"measure_command": " "}, headers={"Origin": ORIGIN}
        ).json()["measure_command"]
        is None
    )
