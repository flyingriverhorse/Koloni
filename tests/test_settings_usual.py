"""Settings' cells (0.1.10) say "the default" where a project's value is what a new project has: the page's
table of those values (frontend/src/shell/sections/usual.ts `USUAL`) is the Project model's column defaults."""

import json
import re
from pathlib import Path

from app import awake
from app.agent.limits_mixin import CEILING_HOURS, STUCK_MINUTES
from app.agent.summary import COMPACT_AT
from app.db.models import Project
from app.db.settings_models import AppSettings
from app.memory.knowledge import MAX_CLONE_BYTES, MAX_CLONE_FILES
from app.memory.preference_words import MODES
from app.toolbox.advisor import ASKS_MOST

USUAL = Path(__file__).resolve().parents[1] / "frontend/src/shell/sections/usual.ts"


def _page_defaults(table: str = "USUAL") -> dict[str, object]:
    text = USUAL.read_text(encoding="utf-8")
    start = text.index(f"export const {table} = {{")
    block = text[start : text.index("} as const", start)]
    pairs = re.findall(r"^  (\w+): (.+),$", block, re.M)
    return {key: json.loads(value.replace("'", '"')) for key, value in pairs}


def _model_default(name: str) -> object:
    # (0.1.11: How agents work's and When you're asked's are the app's, `AppSettings`)
    columns = Project.__table__.columns
    default = (columns if name in columns else AppSettings.__table__.columns)[name].default
    if default is None:
        return None
    return default.arg(None) if callable(default.arg) else default.arg


def test_every_default_the_page_says_is_the_model_s():
    page = _page_defaults()
    # (0.2.1: judge_risky went with the command card, disposable_deletes with its table,
    # spawn_approval with the spawn card, hide_secrets with Copilot's sandbox; 0.2.5: measure_command)
    assert len(page) >= 26, page
    for name, value in page.items():
        assert _model_default(name) == value, name


def test_the_defaults_kept_by_endpoints_of_their_own_are_the_server_s():
    assert _page_defaults("OWN_USUAL") == {
        "keep_awake": awake.USUAL,
        "compact_at": COMPACT_AT,
        "asks_most": ASKS_MOST,
        "from_words": MODES[0],
        "stuck_minutes": STUCK_MINUTES,
        "turn_hours": CEILING_HOURS,
        "max_files": MAX_CLONE_FILES,
        "max_mb": MAX_CLONE_BYTES // 2**20,
    }
