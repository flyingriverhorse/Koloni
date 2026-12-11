"""scripts/upgrade_rehearsal.py: what it compares (the previous release's tag, the chat, the
settings, the locks' pins), its guard against a start that imports another checkout's `app`, and -
marked `rehearsal`, out of the ordinary run - the whole rehearsal of this checkout against itself
(Heavy's upgrade job runs it before the real one)."""

import importlib.util
import shutil
import sqlite3
import subprocess
import sys
import tempfile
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


def make_db(path: Path, version: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE alembic_version (version_num TEXT)")
    conn.execute("INSERT INTO alembic_version VALUES (?)", (version,))
    conn.commit()
    conn.close()


def db_root(tmp_path, at: str, backup_at: str | None, old: str = "0100") -> Path:
    data = tmp_path / "runtime" / "data"
    make_db(data / "koloni.db", at)
    if backup_at:
        make_db(data / "backups" / f"koloni-{old}-20260101.db", backup_at)
    return tmp_path


def test_c6_a_traceback_is_found_and_a_clean_log_with_its_start_line_passes():
    assert rehearsal.problems("ok\nTraceback (most recent call last):\n  x\n")
    assert rehearsal.problems("all fine\nstill fine\n") == []
    clean = "KOLONİ is open at http://127.0.0.1:20001/#key=k\n"
    assert rehearsal.log_check(clean)[0] == "PASS"
    assert rehearsal.log_check(clean + "Traceback (most recent call last):\n")[0] == "FAIL"


def test_c6_an_empty_log_without_the_start_line_fails():
    status, _name, detail = rehearsal.log_check("")
    assert status == "FAIL" and "no start line" in detail
    assert rehearsal.log_check("INFO something else\n")[0] == "FAIL"


def test_c5_a_wrong_schema_with_no_backup_fails_and_the_right_one_with_a_backup_passes(tmp_path):
    bad = rehearsal.db_checks(db_root(tmp_path / "a", "0099", None), "0100", "0200")
    assert bad[0] == "FAIL" and "schema 0099" in bad[2] and "no backup" in bad[2]
    good = rehearsal.db_checks(db_root(tmp_path / "b", "0200", "0100"), "0100", "0200")
    assert good[0] == "PASS", good


def test_c5_a_backup_at_another_schema_fails(tmp_path):
    root = db_root(tmp_path, "0200", "0150")
    status, _name, detail = rehearsal.db_checks(root, "0100", "0200")
    assert status == "FAIL" and "is at schema 0150, 0100 expected" in detail


def test_c5_a_backup_that_is_no_database_fails(tmp_path):
    root = db_root(tmp_path, "0200", None)
    (root / "runtime" / "data" / "backups").mkdir()
    (root / "runtime" / "data" / "backups" / "koloni-0100-1.db").write_bytes(b"not sqlite" * 50)
    assert rehearsal.db_checks(root, "0100", "0200")[0] == "FAIL"


def test_c4_one_changed_setting_fails_and_is_named():
    app = type(
        "A", (), {"call": lambda self, *a, **k: {"away_minutes": 15, "spawn_max_agents": 3}}
    )()
    data = {"pid": "p", "settings": {"away_minutes": 15, "spawn_max_agents": 3}}
    assert rehearsal.settings_kept(app, data, {})[0] == "PASS"
    data["settings"]["spawn_max_agents"] = 5
    status, detail = rehearsal.settings_kept(app, data, {})
    assert status == "FAIL" and "spawn_max_agents" in detail


def test_a_setting_the_old_version_does_not_answer_with_is_not_seeded():
    class Old:  # (this checkout as the old one: no suggest_tasks, its PATCH ignores the key)
        def call(self, method, path, body=None, expect=()):
            return {k: v for k, v in body.items() if k != "suggest_tasks"}

    notes: list[str] = []
    assert rehearsal.put_settings(Old(), "p", notes) == {"away_minutes": 15, "spawn_max_agents": 3}
    assert any("suggest_tasks" in line for line in notes)


def test_c4_a_gone_setting_must_stay_gone():
    app = type("A", (), {"call": lambda self, *a, **k: {}})()
    data = {"pid": "p", "settings": {"suggest_tasks": False}}
    assert rehearsal.settings_kept(app, data, {})[0] == "PASS"
    assert rehearsal.settings_kept(app, data, {"suggest_tasks": False})[0] == "FAIL"


def test_c1_a_seed_with_fewer_than_four_messages_stops(monkeypatch, tmp_path):
    snapshot = {"id": "p", "messages": [{"id": "m", "role": "user", "content": "hi"}], "runs": []}
    monkeypatch.setattr(rehearsal, "core", lambda app, step, method, path, *a, **k: snapshot)
    monkeypatch.setattr(rehearsal, "turn", lambda *a: ({}, {"status": "completed"}))
    monkeypatch.setattr(rehearsal, "put_settings", lambda *a: {})
    monkeypatch.setattr(rehearsal, "story_and_task", lambda *a: {"sid": None, "tid": None})
    app = type("A", (), {"call": lambda self, *a, **k: None})()
    with pytest.raises(rehearsal.Stop, match="1 messages after two turns"):
        rehearsal.seed(app, tmp_path, 1, [])


@pytest.fixture
def quiet_main(monkeypatch, tmp_path):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    monkeypatch.setattr(rehearsal.signal, "signal", lambda *a: None)
    return tmp_path


def test_main_exits_1_when_a_check_fails_and_0_when_none(monkeypatch, quiet_main, capsys):
    monkeypatch.setattr(
        rehearsal, "rehearse", lambda *a: [("PASS", "C0", "x"), ("FAIL", "C1", "y")]
    )
    assert rehearsal.main([]) == 1
    assert "Result: FAIL (1 of 2 passed)" in capsys.readouterr().out
    monkeypatch.setattr(
        rehearsal, "rehearse", lambda *a: [("PASS", "C0", "x"), ("SKIP", "C2", "y")]
    )
    assert rehearsal.main([]) == 0


def test_main_cleans_up_and_reports_when_a_step_raises(monkeypatch, quiet_main, capsys):
    def boom(*_a):
        raise ValueError("not json")

    monkeypatch.setattr(rehearsal, "rehearse", boom)
    assert rehearsal.main([]) == 1
    out = capsys.readouterr().out
    assert "ERROR: ValueError not json" in out and "Result: FAIL" in out
    assert not list(quiet_main.glob("koloni-upgrade-*"))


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
