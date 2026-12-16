"""The KOLONI_LIVE lock (`tests/live_lock.py`): a `live` test is skipped, whatever `-m` says,
unless the environment sets KOLONI_LIVE=1. Run on a tiny marked test of its own, in a folder of its
own - no real CLI or model is ever reached here."""

import os
import subprocess
import sys
from pathlib import Path

from tests.live_lock import LIVE_ENV

ROOT = Path(__file__).resolve().parents[1]


def run_marked(tmp_path, live: str | None) -> str:
    (tmp_path / "pytest.ini").write_text("[pytest]\nmarkers =\n    live: real things\n")
    (tmp_path / "conftest.py").write_text(
        "from tests.live_lock import pytest_collection_modifyitems as pytest_collection_modifyitems\n"
    )
    (tmp_path / "test_dummy.py").write_text(
        "import pytest\n\n\n@pytest.mark.live\ndef test_real():\n    assert True\n\n\n"
        "def test_plain():\n    assert True\n"
    )
    env = {k: v for k, v in os.environ.items() if k != LIVE_ENV}
    env["PYTHONPATH"] = str(ROOT)
    if live is not None:
        env[LIVE_ENV] = live
    done = subprocess.run(
        [sys.executable, "-m", "pytest", "-m", "live or not live", "-rs", "-p", "no:cacheprovider"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    return done.stdout + done.stderr


def test_a_live_test_is_skipped_unless_the_environment_says_so(tmp_path):
    said = run_marked(tmp_path, None)
    assert "1 passed, 1 skipped" in said and f"set {LIVE_ENV}=1" in said, said
    assert "1 passed, 1 skipped" in run_marked(tmp_path, "0")
    assert "2 passed" in run_marked(tmp_path, "1")
