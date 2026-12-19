"""Helpers many tests share, moved here from the team and recipe tests when those went (0.2.1)."""

from app.toolbox import web
from tests.test_chat_flow import text
from tests.test_spawn import call, names, role_id
from tests.test_tier_scenarios import ORIGIN

# What the app's own page sends (`require_own_origin`).
OWN = {"Origin": ORIGIN}
# A reason one sentence long, for a tier or a pick.
WHY = "a two-line fix, the test already exists"
# A candidates' measure command, and the script it runs: the longer a.py, the better; a file
# saying "bad" is a measure that fails.
MEASURE = "python measure.py"
SCRIPT = (
    "import sys\nsaid = open('a.py', encoding='utf-8').read()\n"
    "sys.exit(1) if 'bad' in said else print('measuring', '\\n', len(said))\n"
)
# Steps enough for an agent that only answers.
FILL = [text("ok")] * 8


def docs(project_dir):
    """Two pages of docs in the project, for an expert to learn from."""
    (project_dir / "docs").mkdir()
    (project_dir / "docs" / "api.md").write_text("pay(amount) takes a payment", encoding="utf-8")
    (project_dir / "docs" / "users.md").write_text("user_id() says who it is", encoding="utf-8")


def asked(snap):
    """The chat's first question still waiting for its answer; None: none waits."""
    return next((q for q in snap["questions"] if q["status"] == "pending"), None)


def answer(client, question, word):
    """The user's answer to a question card, from the app's own page."""
    said = client.post(
        f"/api/questions/{question['id']}/answer", json={"answer": word}, headers=OWN
    )
    assert said.status_code == 200, said.text


def offered_to(model, name):
    """The tools offered at the first step of the agent of this name."""
    at = next(
        i
        for i, sent in enumerate(model.calls)
        if f"Your name here is {name}." in str(sent[0]["content"])
    )
    return names(model.tool_args[at] or [])


def fake_search(monkeypatch, *urls):
    """Web search answered with `urls`, no network; what was asked, in order."""
    asked: list[dict] = []

    async def results(query, search_url, order, spent=None, agy=False, paid=True):
        asked.append({"query": query, "paid": paid})
        return "Fake", [{"title": u, "url": u, "snippet": ""} for u in urls], ""

    monkeypatch.setattr(web, "results", results)
    return asked


def agent(snap, name):
    """The agent of a snapshot by its name."""
    return next(a for a in snap["agents"] if a["name"] == name)


def spawn(role, tier=None, why=None, id="s1"):
    """The Orchestrator's spawn_agent of `role`, with a tier and why where given."""
    more = {key: value for key, value in (("tier", tier), ("why", why)) if value is not None}
    return call("spawn_agent", {"role": role, "task": "do the thing", **more}, id)


def patch_role(client, name, **body):
    """A role changed from the app's own page."""
    return client.patch(
        f"/api/roles/{role_id(client, name)}", json=body, headers={"Origin": ORIGIN}
    )
