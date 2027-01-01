"""Who does a job (0.2.3): the Orchestrator is told the models it may give one to, how to choose, and
what is left of each plan."""

from datetime import timedelta

import pytest

from app.agent import spawn_mixin
from app.agent.tiers_mixin import USERS_WORD
from app.db.models import Provider
from app.llm.model_client import ModelUnavailable
from app.llm.plan_left import plans_left
from app.teams import team as teams
from app.teams.team import describe, guide
from app.told.everyone import TEAM_PROMPT
from app.told.orchestrator import AGAIN_PROMPT
from tests.kept_helpers import patch_role
from tests.test_chat_flow import text
from tests.test_provider_limits_picks import reading
from tests.test_spawn import begin, call, step
from tests.test_team import results, team  # noqa: F401  (a fixture)
from tests.test_tier_scenarios import WHY, tiered

pytestmark = pytest.mark.no_po


def opened(client, wait_run, project_dir):
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    return snap, *results(snap)


def asked(**more):
    return step(call("spawn_agent", {"role": "Coder", "task": "t", "why": WHY, **more}, "a"))


def test_the_models_are_in_the_instructions_and_what_is_left_after_the_users_message(
    team,  # noqa: F811
    wait_run,
    project_dir,
):
    client, default, _fast = team([step(call("list_files", {}, "l")), text("a"), text("b")])
    codex = team.providers["Codex"]["id"]
    windows = [(None, 300, 40), (None, 10080, 7), ("seven_day_opus", None, 25)]
    reading(client, codex, 7, read=timedelta(minutes=5, seconds=20), windows=windows)
    cid, run_id = begin(client, project_dir, mode="full_auto")
    wait_run(client, cid, run_id)
    first, second = default.calls[0], default.calls[1]
    system = first[0]["content"]
    assert TEAM_PROMPT + AGAIN_PROMPT + "\n\nModels for sub-agents, by provider" in system
    assert '- "Codex" (' in system and "left, read" not in system
    left = (
        "\n\n(KOLONİ: What is left of the plans your sub-agents' models run on: Codex: 60% of its "
        "5 hours, 93% of its week, 75% of its Opus week left, read 5 min ago. This note is "
        "KOLONİ's, not the user's: write everything, your last words too, in the language of these "
        'words of theirs: "please check my greeting".)'
    )
    said = [m["content"] for m in first if m["role"] == "user"]
    assert said[-1].endswith(left)
    # The same at the next step, whatever was read since: what came before it stays as it was.
    assert second[: len(first)] == first
    tool = next(t for t in default.tool_args[0] if t["function"]["name"] == "spawn_agent")
    assert '"deep"' not in str(tool) and "in your instructions" in str(tool)
    # The next answer reads it anew, and its own message alone has it.
    reading(client, codex, 7, read=timedelta(days=8))
    run_id = client.post(f"/api/conversations/{cid}/messages", json={"content": "next"}).json()
    wait_run(client, cid, run_id["run"]["id"])
    users = [m["content"] for m in default.calls[-1] if m["role"] == "user"]
    assert users[-1].endswith("Codex: not known.)") and "left, read" not in users[0]


def test_the_note_after_the_message_names_its_language_by_the_users_own_words(team, wait_run):  # noqa: F811
    client, default, _fast = team([text("a")] * 5)
    reading(client, team.providers["Codex"]["id"], 7)
    own = {"Origin": str(client.base_url).rstrip("/")}
    cid = client.post("/api/conversations", json={}).json()["id"]

    def noted(words, pasted=()):
        sent = {"content": words, "pasted": [list(one) for one in pasted]}
        run = client.post(f"/api/conversations/{cid}/messages", headers=own, json=sent).json()
        wait_run(client, cid, run["run"]["id"])
        return [m["content"] for m in default.calls[-1] if m["role"] == "user"][-1]

    asked = "calc.py'ye bölme fonksiyonu ekle"
    quoted = f'too, in the language of these words of theirs: "{asked}".)'
    assert noted(asked).endswith(quoted)
    # What they pasted is not theirs, and one word tells nothing.
    log = "Traceback: division by zero\n"
    assert noted(log + asked, [(0, len(log))]).endswith(quoted)
    assert noted("ok").endswith("left, read just now.)")
    assert noted("x " * 200).endswith('"' + "x " * 40 + '".)')
    assert client.put("/api/answer-in", headers=own, json={"answer_in": "Türkçe"}).is_success
    assert noted("Add a test, please").endswith("your last words too, in Türkçe.)")


def test_with_no_plan_among_them_nothing_is_said_of_one(team, wait_run, project_dir):  # noqa: F811
    client, default, _fast = team([text("a")])
    codex = team.providers["Codex"]["id"]
    assert client.patch(f"/api/providers/{codex}", json={"for_agents": False}).status_code == 200
    cid, run_id = begin(client, project_dir)
    wait_run(client, cid, run_id)
    assert "What is left of the plans" not in str(default.calls)


BUSY = ModelUnavailable("model server returned 503: busy")
DEEP = {"provider": "Fast", "model": "deep"}


def two_balanced(team, client):  # noqa: F811
    """Fast · deep and Local · big-model, both balanced."""
    local, fast_id = tiered(team, client)
    rows = [{"name": "big-model", "tier": "balanced"}]
    done = client.patch(f"/api/providers/{local['id']}", json={"models": rows})
    assert done.status_code == 200
    return local["id"], fast_id


@pytest.mark.parametrize(
    ("said", "what"),
    # (Its opener says so: the user may have named it messages ago, and a word is no wish.)
    [("Let deep do it.", None), ("Good, start.", "model"), ("Go on.", "provider"), ("Go", "")],
)
def test_a_model_that_cannot_run_is_left_for_the_next_unless_the_user_named_it(
    team,  # noqa: F811
    wait_run,
    project_dir,
    said,
    what,
):
    pick = {} if what is None else {"user_named": what}
    lead = [asked(**DEEP, **pick), *([] if what else [text("by local")]), text("done")]
    client, _default, _fast = team(lead, [BUSY])
    two_balanced(team, client)
    cid, run_id = begin(client, project_dir, content=said)
    snap = wait_run(client, cid, run_id)
    ((status, told),) = results(snap)
    agent = snap["agents"][1]
    if what:
        assert (status, agent["provider_name"], agent["chosen_why"]) == ("failed", "Fast", WHY)
        assert USERS_WORD.format(what=what) in told
        return
    moved = "Coder moved from Fast to Local, the next balanced model: "
    assert (status, agent["provider_name"], agent["report"]) == ("succeeded", "Local", "by local")
    assert agent["chosen_why"].startswith(f"{WHY} {moved}") and moved in told


@pytest.mark.parametrize("what", ["model", "provider"])
def test_the_users_word_holds_where_the_role_runs_on_what_they_named_already(
    team,  # noqa: F811
    wait_run,
    project_dir,
    what,
):
    # ("Use Fast.", and the opener names no model: the role is on it.)
    client, _default, _fast = team([asked(user_named=what), text("done")], [BUSY])
    local, fast_id = two_balanced(team, client)
    own = [
        {"provider_id": fast_id, "model_id": "deep"},
        {"provider_id": local, "model_id": "big-model"},
    ]
    assert patch_role(client, "Coder", models=own).status_code == 200
    snap, (status, told) = opened(client, wait_run, project_dir)
    assert (status, snap["agents"][1]["provider_name"]) == ("failed", "Fast")
    assert USERS_WORD.format(what=what) in told


def test_whose_word_a_pick_is_has_two_values(team, wait_run, project_dir):  # noqa: F811
    client, _default, _fast = team([asked(**DEEP, user_named="me"), text("done")])
    _snap, (status, told) = opened(client, wait_run, project_dir)
    assert status == "failed" and "user_named is one of: model, provider" in told


def test_providers_of_one_account_each_say_their_own_share(team):  # noqa: F811
    client, _default, _fast = team([])
    codex = team.providers["Codex"]["id"]
    reading(client, codex, 90)
    with client.app.state.session_factory() as session:
        one = session.get_one(Provider, codex)
        one.step_down_at = 80
        other = Provider(id="x2", name="Second", kind="codex_cli", step_down_at=95)
        assert " (on Codex the user wants lower tiers from 80% used)." in plans_left(
            session, [one, other]
        )
        other.step_down_at = 80
        assert " (the user wants lower tiers from 80% used)." in plans_left(session, [one, other])


@pytest.mark.parametrize("users", [True, False])
def test_a_pick_past_its_providers_limit_is_passed_over_unless_it_is_the_users(
    team,  # noqa: F811
    wait_run,
    project_dir,
    monkeypatch,
    users,
):
    pick = {"user_named": "model"} if users else {}
    client, _default, _fast = team([asked(**DEEP, **pick), text("by local"), text("done")])
    _local, fast_id = two_balanced(team, client)
    over = "past its limit of 5 a day"
    for module in (teams, spawn_mixin):
        monkeypatch.setattr(module, "over_limit", lambda _s, p: over if p.id == fast_id else None)
    monkeypatch.setattr(
        spawn_mixin, "past_its_limit", lambda _s, p: "too dear" if p.id == fast_id else None
    )
    cid, run_id = begin(client, project_dir)
    snap = wait_run(client, cid, run_id)
    ((status, told),) = results(snap)
    if users:
        assert status == "failed" and "too dear" in told and len(snap["agents"]) == 1
        return
    passed = f"Fast is {over}, so it was opened on Local · big-model instead."
    assert status == "succeeded" and passed in told
    assert snap["agents"][1]["chosen_why"] == f"{WHY} {passed}"


def test_a_tier_with_no_model_left_is_said_also_where_none_was_asked(team, wait_run, project_dir):  # noqa: F811
    spawned = step(call("spawn_agent", {"role": "Coder", "task": "t"}, "a"))
    client, _default, _fast = team([spawned, text("ok"), text("done")])
    _local, fast_id = tiered(team, client)
    rows = [
        {"name": "quick", "tier": "fast"},
        {"name": "deep", "tier": "balanced", "agents": False},
    ]
    assert client.patch(f"/api/providers/{fast_id}", json={"models": rows}).status_code == 200
    snap, (_status, told) = opened(client, wait_run, project_dir)
    assert "No balanced model may be picked for this role now, so it ran on" in told
    assert "balanced" in snap["agents"][1]["chosen_why"]


def test_a_reason_given_with_the_level_alone_is_in_the_chat(team, wait_run, project_dir):  # noqa: F811
    client, _default, _fast = team([asked(effort="high"), text("ok"), text("done")])
    snap, _told = opened(client, wait_run, project_dir)
    assert snap["agents"][1]["chosen_why"] == WHY


def test_a_plan_past_the_share_for_lower_tiers_says_so(team, wait_run, project_dir):  # noqa: F811
    client, default, _fast = team([text("a")])
    codex = team.providers["Codex"]["id"]
    assert client.patch(f"/api/providers/{codex}", json={"step_down_at": 80}).status_code == 200
    reading(client, codex, 95, read=timedelta(minutes=5, seconds=20))
    cid, run_id = begin(client, project_dir)
    wait_run(client, cid, run_id)
    assert "read 5 min ago (the user wants lower tiers from 80% used)." in str(default.calls[0])


def test_a_role_that_tries_its_own_list_first_is_told_no_tier_up(team, wait_run, project_dir):  # noqa: F811
    client, _default, _fast = team([asked(), text("done")], [BUSY])
    _local, fast_id = tiered(team, client)
    first = [{"provider_id": fast_id, "model_id": "deep"}]
    assert patch_role(client, "Coder", models=first).status_code == 200
    _snap, (status, told) = opened(client, wait_run, project_dir)
    assert status == "failed" and "One tier up" not in told


def test_the_list_says_how_each_provider_is_paid():
    def one(name, kind="openai_compat", url=None, plan=False):
        rows = [{"name": "m", "agents": True}]
        return Provider(
            id=name, name=name, kind=kind, base_url=url, plan=plan, for_agents=True, models=rows
        )

    listed = describe(
        guide(
            [
                one("Here", url="http://127.0.0.1:1/v1"),
                one("Keyed", url="https://a.example/v1"),
                one("Planned", url="https://b.example/v1", plan=True),
                one("Codex", kind="codex_cli"),
                one("Codex there", kind="codex_cli", url="https://c.example/v1"),
            ]
        )
    )
    paid = {line.split('"')[1]: line.split("). ")[0] for line in listed.splitlines()[1:]}
    assert paid["Here"].endswith(", on this computer")
    assert paid["Keyed"].endswith(", paid per token")
    assert paid["Planned"].endswith(", on a plan") and paid["Codex"].endswith(", on a plan")
    assert not paid["Codex there"].endswith(("plan", "token", "computer"))


def test_a_roles_own_model_named_again_by_the_orchestrator_stays_the_users(
    team,  # noqa: F811
    wait_run,
    project_dir,
):
    client, _default, _fast = team([asked(**DEEP), text("done")], [BUSY])
    _local, fast_id = two_balanced(team, client)
    own = {"provider_id": fast_id, "model_id": "deep"}
    assert patch_role(client, "Coder", **own).status_code == 200
    snap, (status, _told) = opened(client, wait_run, project_dir)
    assert (status, snap["agents"][1]["provider_name"]) == ("failed", "Fast")


CODEX_CREDITS = {"has_credits": True, "unlimited": False, "balance": "1781.00"}


@pytest.mark.parametrize(
    ("used", "credits", "said"),
    [
        (
            100,
            CODEX_CREDITS,
            "0% of its week left, read just now; it goes on with credits, 1,781 left",
        ),
        (100, {**CODEX_CREDITS, "unlimited": True, "balance": None}, "; it goes on with credits"),
        (40, CODEX_CREDITS, "60% of its week left, read just now; then credits, 1,781 left"),
        (100, {**CODEX_CREDITS, "has_credits": False, "balance": "0"}, "read just now"),
        (40, {**CODEX_CREDITS, "balance": "110.00 CNY"}, "read just now"),
    ],
)
def test_a_plan_with_credits_says_what_it_goes_on_with(team, used, credits, said):  # noqa: F811
    client, _default, _fast = team([])
    codex = team.providers["Codex"]["id"]
    reading(client, codex, used, windows=[(None, 10080, used)], credits=credits)
    with client.app.state.session_factory() as session:
        assert plans_left(session, [session.get_one(Provider, codex)]).endswith(f"{said}.")


def test_a_used_up_plan_with_credits_is_still_opened_on(team, wait_run, project_dir):  # noqa: F811
    client, _default, _fast = team([asked(tier="strongest"), text("done")])
    codex = team.providers["Codex"]["id"]
    rows = {"models": [{"name": "astra", "tier": "strongest"}]}
    assert client.patch(f"/api/providers/{codex}", json=rows).status_code == 200
    reading(client, codex, 100, credits=CODEX_CREDITS)
    snap, _told = opened(client, wait_run, project_dir)
    assert snap["agents"][1]["provider_name"] == "Codex"
