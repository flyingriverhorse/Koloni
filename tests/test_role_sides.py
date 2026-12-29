"""What the Orchestrator reads of each role is what its cell on the Agents page shows (0.2.5): the
same sides, by the same tools (`roles.SIDES`, frontend/src/agents/sides.ts)."""

import re
from pathlib import Path

import pytest

from app.computer import base as computer
from app.teams.roles import ALL_TOOLS, BROWSER, BUILTIN_ROLES, COMPUTER, SIDES, can_do

PAGE = Path(__file__).parent.parent / "frontend" / "src" / "agents"


@pytest.fixture(autouse=True)
def _a_computer_it_can_use(monkeypatch):
    monkeypatch.setattr(computer, "supported", lambda: True)


def test_the_sides_are_the_pages():
    listed = (PAGE / "roleTools.ts").read_text(encoding="utf-8")
    group_of = dict(re.findall(r"name: '(\w+)',\s*group: '([\w-]+)'", listed))
    said = (PAGE / "sides.ts").read_text(encoding="utf-8")
    page = {}
    for can, how, args in re.findall(r"can: '([^']+)',\s*tools: (named|ofGroups)\(([^)]*)\)", said):
        given = re.findall(r"'([^']+)'", args)
        page[can] = {
            tool for tool, group in group_of.items() if (tool if how == "named" else group) in given
        }
    screen = page.pop("use a screen")
    assert screen == {*BROWSER, *COMPUTER}  # (one side there, said apart here)
    assert page == {words: {*side} for words, side in SIDES if side not in (BROWSER, COMPUTER)}


def test_a_role_is_said_by_what_it_can_or_where_that_is_less_by_what_it_cannot(monkeypatch):
    said = {name: can_do(spec.tools) for name, spec in BUILTIN_ROLES.items()}
    assert said["Coder"] == said["Worker"] == "can do everything"
    assert said["Tester"] == "can only read files, run commands, open pages, use the computer"
    assert said["Reviewer"] == "can only read files, run commands"
    assert can_do([tool for tool in ALL_TOOLS if tool != "spawn_agent"]) == "cannot open agents"
    # in part, as the page says it - never "cannot" alone, which would leave that out
    some = [tool for tool in ALL_TOOLS if tool not in ("spawn_agent", "browser_open")]
    assert "open pages (in part)" in can_do(some) and "agents" not in can_do(some)
    assert can_do(["ask_user"]) == "can only talk"
    # what no agent may be given now counts as not there
    assert "pages" not in can_do(BUILTIN_ROLES["Tester"].tools, {*ALL_TOOLS} - {*BROWSER})
    # no word of a computer KOLONİ cannot use here
    monkeypatch.setattr(computer, "supported", lambda: False)
    assert can_do(BUILTIN_ROLES["Coder"].tools, {*ALL_TOOLS} - {*COMPUTER}) == "can do everything"
    assert can_do(BUILTIN_ROLES["Tester"].tools) == "can only read files, run commands, open pages"
