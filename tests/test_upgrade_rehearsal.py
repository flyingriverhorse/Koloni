"""scripts/upgrade_rehearsal.py: what it compares (the previous release's tag, the chat, the
settings, the locks' pins), its guard against a start that imports another checkout's `app`, and -
marked `rehearsal`, out of the ordinary run - the whole rehearsal of this checkout against itself
(Heavy's upgrade job runs it before the real one)."""

import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parent.parent / "scripts" / "upgrade_rehearsal.py"
_spec = importlib.util.spec_from_file_location("upgrade_rehearsal", SCRIPT)
assert _spec and _spec.loader
rehearsal = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rehearsal)

TAGS = [("v0.1.11", "c11"), ("v0.1.10", "c10"), ("v0.1.7", "c7")]
CHAT = [["m1", "user", "hi"], ["m2", "assistant", "hello"], ["m3", "user", "again"]]


def test_the_previous_release_is_the_newest_tag_not_on_head():
    assert rehearsal.previous_tag(TAGS, "c-newer") == "v0.1.11"  # a release branch past it
    assert rehearsal.previous_tag(TAGS, "c11") == "v0.1.10"  # main at the release's own commit
    assert rehearsal.previous_tag([("v0.1.0", "c0")], "c0") is None  # the first release


def test_the_chat_is_the_same_only_with_every_message_as_it_was_in_its_place():
    assert rehearsal.compare_chat(CHAT, [list(one) for one in CHAT]) is None
    assert "3 messages expected, 2 found" in rehearsal.compare_chat(CHAT, CHAT[:2])
    assert "message 2" in rehearsal.compare_chat(CHAT, [CHAT[0], CHAT[2], CHAT[1]])
    changed = [CHAT[0], ["m2", "assistant", "hello!"], CHAT[2]]
    assert "message 2" in rehearsal.compare_chat(CHAT, changed)


def test_a_setting_is_read_from_the_app_then_the_project_and_one_in_neither_is_lost():
    project = {"spawn_max_agents": 3, "away_minutes": 10}
    assert rehearsal.setting_found("away_minutes", {"away_minutes": 15}, project) == ("app", 15)
    assert rehearsal.setting_found("spawn_max_agents", {}, project) == ("project", 3)
    assert rehearsal.setting_found("away_minutes", None, project) == ("project", 10)
    assert rehearsal.setting_found("suggest_tasks", {}, project) is None


def test_the_pins_leave_the_comments_out():
    lock = "# made by uv\nalembic==1.20.0\n    # via koloni-agent\nanyio==4.14.2\n\n"
    assert rehearsal.pins(lock) == {"alembic==1.20.0", "anyio==4.14.2"}
    assert rehearsal.pins(lock) == rehearsal.pins(lock.replace("# via koloni-agent", "# via x"))


def test_a_tree_whose_start_would_import_another_app_is_refused(tmp_path):
    # (No app/ here: `import app` finds the installed one - this checkout's - which is not under it.)
    with pytest.raises(rehearsal.Stop, match="imported another app"):
        rehearsal.probe(tmp_path, "old")


@pytest.mark.rehearsal
@pytest.mark.skipif(shutil.which("node") is None, reason="the stand-in model runs on node")
def test_the_rehearsal_of_this_checkout_against_itself_passes():
    # (Longer than the script's own limits add up to: it always ends by itself, its `finally`
    # stopping what it started - a timeout here would kill it and leave its apps running.)
    done = subprocess.run(
        [sys.executable, str(SCRIPT), "--from", "HEAD"],
        capture_output=True,
        text=True,
        errors="replace",
        timeout=900,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    for check in ("C0", "C1", "C2", "C3", "C4", "C5", "C6"):
        assert f"PASS {check} " in done.stdout, done.stdout
