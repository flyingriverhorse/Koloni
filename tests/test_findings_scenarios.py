"""Slice 84c's acceptance set: findings go to the right role. Written before the code.

Design: `tasarim/specs/2026-10-23-dilim-63-84-takimlar-tarifler-design.md` §4 ("Bulgular doğru role")
and §6 (84c). The user (23 Oct): "not only the Coder: it must give them to the roles that need
them; this is important".

Contract:
- A sub-agent of a role whose kind of work is "check" (Reviewer, Tester, Security reviewer, ...) is
  told, in its system prompt, to end its report with a Findings section: one line per finding,
  `- <what> | kind: <kind> | role: <role>`, or `Findings: none`. Its kinds: code, ui, security,
  docs, test, data. A role of another kind (the Coder: "build") is not told this.
- A check-kind sub-agent's report that has the section is read into the agent's `findings`: a list of
  {"what", "kind", "role"}. A kind not in the list is "other"; a role is the name of an existing
  role matched without case (its own spelling), else null - never a made-up one. "none" is [].
  A report with no section: `findings` is null (not said), not [].
- The Lead's tool result for that spawn says, after the report, which roles the findings are for:
  "Findings to hand on: Coder (1), UI designer (1)" (a finding with no role: "no role named (n)").
  None when there are none.
- `spawn_agent` takes `findings_from`: the name of an agent of this turn whose findings the new agent
  carries. The new agent's task (what it sees first) is the Lead's task and, under it, those
  findings - the ones for its role, or all of them when none is - word for word. A channel row of
  kind "findings" goes from the agent they came from to the new one (the canvas draws it). An agent
  that is not of this turn, or has no findings: refused, saying why; nothing is opened.
- The Lead is told to hand each finding to the role it names.
"""

import pytest

from app.db.models import Agent

if not hasattr(Agent, "findings"):  # written before the code: skipped until it exists
    pytest.skip("slice 84c is not built yet", allow_module_level=True)

from app.agent.memory_mixin import LOOK_AGAIN  # noqa: E402
from app.llm.model_client import ModelUnavailable  # noqa: E402
from tests.test_agent_talk import message  # noqa: E402
from tests.test_chat_flow import text  # noqa: E402
from tests.test_spawn import begin, call, spawn, step  # noqa: E402

REPORT = """Two problems.

## Findings
- greet() prints "Helo" | kind: code | role: Coder
- the button text is too light to read | kind: ui | role: ui designer
- a slow loop in main | kind: perf | role: Wizard
"""


def run(make_client, wait_run, project_dir, lead, **subs):
    client, model = make_client({"Lead": lead, **subs})
    cid, run_id = begin(client, project_dir, mode="full_auto")
    return client, model, wait_run(client, cid, run_id)


def agent(snap, role):
    return next(a for a in snap["agents"] if a["role_name"] == role)


def test_a_check_role_is_told_the_findings_section_and_a_build_role_is_not(
    make_client, wait_run, project_dir
):
    _, model, _ = run(
        make_client,
        wait_run,
        project_dir,
        [
            spawn("Reviewer", "Review hello.py"),
            step(call("spawn_agent", {"role": "Coder", "task": "Tidy hello.py"}, "s2")),
            text("done"),
        ],
        Reviewer=[text("Findings: none")],
        Coder=[text("tidied")],
    )
    told = model.calls_of["Reviewer"][0][0]["content"]
    assert "Findings" in told and "| kind:" in told and "| role:" in told
    assert "| kind:" not in model.calls_of["Coder"][0][0]["content"]


def test_a_report_s_findings_are_read_each_with_its_kind_and_an_existing_role(
    make_client, wait_run, project_dir
):
    _, _, snap = run(
        make_client,
        wait_run,
        project_dir,
        [spawn("Reviewer", "Review hello.py"), text("done")],
        Reviewer=[text(REPORT)],
    )
    assert agent(snap, "Reviewer")["findings"] == [
        {"what": 'greet() prints "Helo"', "kind": "code", "role": "Coder", "blocking": True},
        {
            "what": "the button text is too light to read",
            "kind": "ui",
            "role": "UI designer",
            "blocking": True,
        },
        {"what": "a slow loop in main", "kind": "other", "role": None, "blocking": True},
    ]


@pytest.mark.parametrize(
    ("report", "found"),
    [
        ("Looks fine.\n\nFindings: none", []),
        ("Looks fine.", None),
    ],
)
def test_none_is_an_empty_list_and_no_section_is_not_said(
    make_client, wait_run, project_dir, report, found
):
    _, _, snap = run(
        make_client,
        wait_run,
        project_dir,
        [spawn("Reviewer", "Review hello.py"), text("done")],
        Reviewer=[text(report)],
    )
    assert agent(snap, "Reviewer")["findings"] == found


def test_the_lead_is_told_which_roles_the_findings_are_for(make_client, wait_run, project_dir):
    _, model, _ = run(
        make_client,
        wait_run,
        project_dir,
        [spawn("Reviewer", "Review hello.py"), text("done")],
        Reviewer=[text(REPORT)],
    )
    lead = model.calls_of["Lead"]
    assert "may end with findings, each for a role" in lead[0][0]["content"]  # its instructions
    back = lead[1][-1]
    assert back["role"] == "tool" and back["content"].startswith("Reviewer finished.")
    assert "Findings to hand on: Coder (1), UI designer (1), no role named (1)" in back["content"]


def test_a_report_with_no_findings_adds_nothing_to_the_lead_s_result(
    make_client, wait_run, project_dir
):
    _, model, _ = run(
        make_client,
        wait_run,
        project_dir,
        [spawn("Reviewer", "Review hello.py"), text("done")],
        Reviewer=[text("Looks fine.\n\nFindings: none")],
    )
    assert "Findings to hand on" not in model.calls_of["Lead"][1][-1]["content"]


def test_findings_from_gives_the_new_agent_its_role_s_findings_word_for_word(
    make_client, wait_run, project_dir
):
    _, model, snap = run(
        make_client,
        wait_run,
        project_dir,
        [
            spawn("Reviewer", "Review hello.py"),
            step(
                call(
                    "spawn_agent",
                    {
                        "role": "Coder",
                        "task": "Fix what the review found",
                        "findings_from": "Reviewer",
                    },
                    "s2",
                )
            ),
            text("done"),
        ],
        Reviewer=[text(REPORT)],
        Coder=[text("fixed")],
    )
    first = model.calls_of["Coder"][0][1]["content"]
    assert first.startswith("Fix what the review found")
    assert 'greet() prints "Helo"' in first
    assert "too light to read" not in first  # the UI designer's, not the Coder's
    # G1.4: each is answered one of two ways.
    assert (
        "`- <what> | fixed: <how>` or `- <what> | disputed: <why it is not to be fixed>`" in first
    )
    reviewer, coder = agent(snap, "Reviewer"), agent(snap, "Coder")
    given = [m for m in snap["channel_messages"] if m["kind"] == "findings"]
    assert [(m["from_agent_id"], m["to_agent_id"]) for m in given] == [
        (reviewer["id"], coder["id"])
    ]
    assert 'greet() prints "Helo"' in given[0]["content"]


def test_findings_from_an_agent_that_left_suggestions_only_are_handed_on(
    make_client, wait_run, project_dir
):
    # (refused until 0.2.1: "they are the user's, not to hand on"; what to hand on is the Lead's)
    _, model, _ = run(
        make_client,
        wait_run,
        project_dir,
        [
            spawn("Reviewer", "Review hello.py"),
            step(
                call(
                    "spawn_agent",
                    {"role": "Coder", "task": "Do the rename", "findings_from": "Reviewer"},
                    "s2",
                )
            ),
            text("done"),
        ],
        Reviewer=[
            text("Fine.\n\n## Findings\n- name it greeting | kind: code | role: Coder | suggestion")
        ],
        Coder=[text("renamed")],
    )
    first = model.calls_of["Coder"][0][1]["content"]
    assert "- name it greeting | kind: code | role: Coder | suggestion" in first, first
    assert "A line marked suggestion is an idea, not a finding: do it only where" in first


def test_findings_for_no_agent_of_its_role_are_all_given(make_client, wait_run, project_dir):
    _, model, _ = run(
        make_client,
        wait_run,
        project_dir,
        [
            spawn("Reviewer", "Review hello.py"),
            step(
                call(
                    "spawn_agent",
                    {"role": "Debugger", "task": "Look into these", "findings_from": "Reviewer"},
                    "s2",
                )
            ),
            text("done"),
        ],
        Reviewer=[text(REPORT)],
        Debugger=[text("looked")],
    )
    first = model.calls_of["Debugger"][0][1]["content"]
    assert (
        'greet() prints "Helo"' in first and "too light to read" in first and "slow loop" in first
    )


@pytest.mark.parametrize(
    ("source", "why"),
    [
        ("Nobody", "Nobody"),  # not an agent of this turn
        ("Reviewer", "no findings"),  # one with none
    ],
)
def test_findings_from_an_unknown_agent_or_one_with_none_is_refused(
    make_client, wait_run, project_dir, source, why
):
    _, model, snap = run(
        make_client,
        wait_run,
        project_dir,
        [
            spawn("Reviewer", "Review hello.py"),
            step(
                call(
                    "spawn_agent",
                    {"role": "Coder", "task": "Fix it", "findings_from": source},
                    "s2",
                )
            ),
            text("done"),
        ],
        Reviewer=[text("Looks fine.\n\nFindings: none")],
        Coder=[text("fixed")],
    )
    refused = model.calls_of["Lead"][2][-1]
    assert refused["role"] == "tool" and why in refused["content"]
    assert [a["role_name"] for a in snap["agents"]] == ["Lead", "Reviewer"]
    assert not [m for m in snap["channel_messages"] if m["kind"] == "findings"]


def test_a_key_in_a_failing_test_runs_command_is_hidden_in_its_finding(
    make_client, wait_run, project_dir, monkeypatch
):
    # (Moved from the recipe tests when recipes went, 0.2.1: a check role's failing test run is a
    # blocking finding on record - `_failing_held` -, handed on and shown on the card.)
    from tests.fakes import Script, ScriptedExecutor

    key = "kg-0123456789abcdefghijklmnop"
    monkeypatch.setenv("KG_TEST_TOKEN", key)
    executor = ScriptedExecutor([Script(["1 failed\n"], exit_code=1)])
    client, _model = make_client(
        {
            "Lead": [spawn("Tester", "run the tests", "t1"), text("done")],
            "Tester": [
                step(call("run_command", {"command": f"pytest --token {key}"}, "c1")),
                text("Findings: none"),
            ],
        },
        executor=executor,
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    tester = next(a for a in snap["agents"] if a["role_name"] == "Tester")
    said = [f["what"] for f in tester["findings"] or [] if "exit 1" in f["what"]]
    assert said and key not in said[0] and "pytest --token" in said[0], tester["findings"]


# --- it looks again (28 Dec 2026) -----------------------------------------------------
# What is found is mended and the same agent looks again (message_agent): its newest look stands.


def handed_to_a_coder():
    """The Orchestrator hands on what the Tester found."""
    given = {"role": "Coder", "task": "Mend it", "findings_from": "Tester"}
    return step(call("spawn_agent", given, "fix"))


RUNS_TESTS = step(call("run_command", {"command": "pytest -q"}, "c1"))


def looks_again(make_client, wait_run, project_dir, *second, asked="Look again"):
    """A Tester whose own test run failed, sent a message once it reported; then its findings are
    handed on."""
    from tests.fakes import Script, ScriptedExecutor

    client, model = make_client(
        {
            "Lead": [
                spawn("Tester", "Try the app", "t1"),
                message("Tester", asked),
                handed_to_a_coder(),
                text("done"),
            ],
            "Tester": [
                RUNS_TESTS,
                text("## Findings\n- the total is wrong | kind: code | role: Coder"),
                *second,
            ],
            "Coder": [text("mended")],
        },
        executor=ScriptedExecutor([Script(["1 failed\n"], exit_code=1)] * 2),
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    return [f["what"] for f in agent(snap, "Tester")["findings"]], model


def test_what_a_second_look_finds_takes_the_place_of_the_first_s(
    make_client, wait_run, project_dir
):
    again = text("Mended, but:\n\n## Findings\n- the date is wrong | kind: code | role: Coder")
    found, model = looks_again(make_client, wait_run, project_dir, again)
    assert found == ["the date is wrong"]
    told = model.calls_of["Tester"][-1][0]["content"]
    assert "| kind:" in told and LOOK_AGAIN in told
    assert LOOK_AGAIN not in model.calls_of["Tester"][0][0]["content"]  # (its task: the first)
    assert "Findings to hand on: Coder (1)" in model.calls_of["Lead"][2][-1]["content"]
    task = model.calls_of["Coder"][0][1]["content"]
    assert "the date is wrong" in task and "the total is wrong" not in task


def test_after_a_second_look_that_finds_nothing_there_is_nothing_to_hand_on(
    make_client, wait_run, project_dir
):
    # (Its own failed test run was of the first look: mended since, it holds nothing now.)
    found, model = looks_again(make_client, wait_run, project_dir, text("Good.\n\nFindings: none"))
    assert found == []
    assert "Tester has no findings to hand on" in model.calls_of["Lead"][3][-1]["content"]
    assert "Coder" not in model.calls_of


@pytest.mark.parametrize(
    "second",
    [
        [text("Total: 12, not 10.")],
        [RUNS_TESTS, text("They still fail.")],
        [ModelUnavailable("model server unreachable: refused")],
    ],
    ids=["only asked", "asked to run the tests", "cut short"],
)
def test_a_message_that_is_no_new_look_leaves_what_it_found(
    make_client, wait_run, project_dir, second
):
    found, model = looks_again(make_client, wait_run, project_dir, *second, asked="Which total?")
    assert found == ["the total is wrong"]
    assert "the total is wrong" in model.calls_of["Coder"][0][1]["content"]


def test_a_test_run_that_fails_in_the_second_look_is_a_finding_of_it(
    make_client, wait_run, project_dir
):
    from tests.fakes import Script, ScriptedExecutor

    client, model = make_client(
        {
            "Lead": [spawn("Tester", "Try the app"), message("Tester", "Again"), text("done")],
            "Tester": [
                text("Findings: none"),
                RUNS_TESTS,
                text("Findings: none"),
            ],
        },
        executor=ScriptedExecutor([Script(["1 failed\n"], exit_code=1)]),
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    (found,) = agent(wait_run(client, cid, run_id), "Tester")["findings"]
    assert found["what"].startswith("last test run failed") and found["blocking"]


def test_a_check_role_that_answers_another_agent_is_asked_for_no_findings(
    make_client, wait_run, project_dir
):
    _, model, snap = run(
        make_client,
        wait_run,
        project_dir,
        [
            spawn("Reviewer", "Review hello.py"),
            step(call("spawn_agent", {"role": "Coder", "task": "Tidy hello.py"}, "s2")),
            text("done"),
        ],
        Reviewer=[text(REPORT), text("The first one.\n\nFindings: none")],
        Coder=[message("Reviewer", "Which comes first?"), text("tidied")],
    )
    assert "| kind:" not in model.calls_of["Reviewer"][1][0]["content"]
    assert len(agent(snap, "Reviewer")["findings"]) == 3


@pytest.mark.parametrize(
    ("second", "steps", "told"),
    [
        (
            "Findings: none",
            (1, 1),
            "Tester 2 looked after Tester and found nothing - say in Coder's task which of "
            "Tester's findings still stand",
        ),
        (
            "## Findings\n- the date is wrong | kind: code | role: Coder",
            (None, None),
            "Tester 2 looked after Tester and found 1 - name Tester 2, or say in Coder's task",
        ),
        ("Findings: none", (1, 2), None),  # (another step: what the first found still stands)
        ("I could not start it.", (1, 1), None),  # (it said nothing of findings: no look)
    ],
    ids=["found nothing", "found something new", "of another step", "no look"],
)
def test_the_first_tester_s_findings_are_not_handed_on_unasked_once_a_new_one_looked(
    make_client, wait_run, project_dir, second, steps, told
):
    # (Live, haiku: 6 of 9 chats opened a new Tester for the second look.)
    def tester(at, id):
        given = {"role": "Tester", "task": "Try the app"} | ({"step": at} if at else {})
        return step(call("spawn_agent", given, id))

    _, model, _ = run(
        make_client,
        wait_run,
        project_dir,
        [tester(steps[0], "t1"), tester(steps[1], "t2"), handed_to_a_coder(), text("done")],
        Tester=[text("## Findings\n- the total is wrong | kind: code | role: Coder")],
        Coder=[text("mended")],
        **{"Tester 2": [text(second)]},
    )
    if told:
        assert told in model.calls_of["Lead"][3][-1]["content"]
        assert "Coder" not in model.calls_of
    else:
        assert "the total is wrong" in model.calls_of["Coder"][0][1]["content"]


def test_two_testers_at_once_are_two_looks_not_a_second(make_client, wait_run, project_dir):
    at_once = [
        call("spawn_agent", {"role": "Tester", "task": f"Try the {one}"}, one)
        for one in ("page", "server")
    ]
    _, model, snap = run(
        make_client,
        wait_run,
        project_dir,
        [step(*at_once), handed_to_a_coder(), text("done")],
        Tester=[text("## Findings\n- the total is wrong | kind: code | role: Coder")],
        Coder=[text("mended")],
        **{"Tester 2": [text("Findings: none")]},
    )
    assert [a["name"] for a in snap["agents"]][1:] == ["Tester", "Tester 2", "Coder"]
    assert "the total is wrong" in model.calls_of["Coder"][0][1]["content"]
