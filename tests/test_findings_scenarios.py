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
from sqlalchemy import select

from app.db.models import Agent, FileChange

if not hasattr(Agent, "findings"):  # written before the code: skipped until it exists
    pytest.skip("slice 84c is not built yet", allow_module_level=True)

from app.agent.summary import LOOK_AGAIN, ONLY_ASKED, _grew  # noqa: E402
from app.llm.model_client import ModelUnavailable  # noqa: E402
from tests.test_agent_talk import message  # noqa: E402
from tests.test_agent_writes import write  # noqa: E402
from tests.test_chat_flow import text  # noqa: E402
from tests.test_dal_takim import repo, runtime  # noqa: E402, F401
from tests.test_spawn import begin, call, spawn, step  # noqa: E402
from tests.test_take_in_scenarios import LONG, needs_git  # noqa: E402
from tests.test_take_in_tool import take  # noqa: E402

pytestmark = pytest.mark.usefixtures("kept_roles")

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
    found = agent(snap, "Reviewer")["findings"]
    unsaid = ("became", "by", "by_id", "why")  # (tests/test_mark_findings.py)
    assert [{k: v for k, v in one.items() if k not in unsaid} for one in found] == [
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
    told = lead[0][0]["content"]  # its instructions
    assert "may end with findings" in told and "or the role named there" in told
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
    assert "`- <what> | fixed: <how>` or `- <what> | disputed: <why not>`" in first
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
    assert "answer it in your report, suggestions too" in first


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
    # Each look on record: what its report or its reply found, whatever a later one did.
    looks = [m["findings"] for m in snap["channel_messages"] if m["kind"] in ("report", "reply")]
    assert [f["what"] for f in looks[0]] == ["the total is wrong"]
    newest = next(one for one in reversed(looks[:2]) if one is not None)
    assert newest == agent(snap, "Tester")["findings"]
    return [f["what"] for f in agent(snap, "Tester")["findings"]], model


def test_what_a_second_look_finds_takes_the_place_of_the_first_s(
    make_client, wait_run, project_dir
):
    again = text("Mended, but:\n\n## Findings\n- the date is wrong | kind: code | role: Coder")
    found, model = looks_again(make_client, wait_run, project_dir, again)
    assert found == ["the date is wrong"]
    first, later = (model.calls_of["Tester"][n][0]["content"] for n in (0, -1))
    # (Last: before it, FINDINGS_PROMPT asked a question's answer for `Findings: none` all the same.)
    assert "| kind:" in later and later.index(LOOK_AGAIN) > later.index("`Findings: none`")
    assert LOOK_AGAIN not in first
    heard = model.calls_of["Lead"][2][-1]["content"]
    assert "Findings to hand on: Coder (1)" in heard
    assert "Tester's earlier findings (1) are off the record: this look's stand" in heard
    task = model.calls_of["Coder"][0][1]["content"]
    assert "the date is wrong" in task and "the total is wrong" not in task


def test_after_a_second_look_that_finds_nothing_there_is_nothing_to_hand_on(
    make_client, wait_run, project_dir
):
    # (Its own failed test run was of the first look: mended since, it holds nothing now.)
    found, model = looks_again(make_client, wait_run, project_dir, text("Good.\n\nFindings: none"))
    assert found == []
    # (Also where it was only asked something: its opener hears that they went.)
    heard = "Tester found nothing any more: its earlier findings (1) are off the record"
    assert heard in model.calls_of["Lead"][2][-1]["content"]
    assert "Tester has no findings to hand on" in model.calls_of["Lead"][3][-1]["content"]
    assert "Coder" not in model.calls_of


@pytest.mark.parametrize(
    ("second", "also"),
    [
        ([text("Total: 12, not 10.")], []),
        ([RUNS_TESTS, text("They still fail.")], ["last test run failed (exit 1): pytest -q"]),
        ([ModelUnavailable("model server unreachable: refused")], []),
    ],
    ids=["only asked", "asked to run the tests", "cut short"],
)
def test_a_message_that_is_no_new_look_leaves_what_it_found(
    make_client, wait_run, project_dir, second, also
):
    found, model = looks_again(make_client, wait_run, project_dir, *second, asked="Which total?")
    assert found == ["the total is wrong", *also]
    heard = model.calls_of["Lead"][2][-1]["content"]
    assert "Tester's earlier findings (1) still stand" in heard
    assert "the total is wrong" in model.calls_of["Coder"][0][1]["content"]


@pytest.mark.parametrize(
    ("path", "second", "says"),
    [
        ("main.rs", "Findings: none", '"main.rs" +3'),
        ("notes.md", "Findings: none", ""),
        ("main.rs", "It has four lines.", ""),
    ],
    ids=["code", "no code", "only asked"],
)
def test_the_opener_is_told_how_much_the_code_grew_since_the_first_look(
    make_client, wait_run, project_dir, path, second, says
):
    client, model = make_client(
        {
            "Lead": [
                write(path, "one\n", "w1"),
                spawn("Tester", "Try it", "t1"),
                write(path, "one\ntwo\nthree\n", "w2"),
                write(path, "one\ntwo\nthree\nfour\n", "w3"),
                message("Tester", "Look again"),
                text("done"),
            ],
            "Tester": [text("Findings: none"), text(second)],
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    first, later = (model.calls_of["Lead"][n][-1]["content"] for n in (2, 5))
    line = f"KOLONİ: since its first look the code files changed went from 1 to 4 lines ({says})."
    assert "since its first look" not in first
    assert (line in later) == ("since its first look" in later) == bool(says), later
    if not says:
        return
    # Nothing is said where it is not known: whose a change is, or what stood between two of them.
    with client.app.state.session_factory() as session:
        tester = session.get_one(Agent, agent(snap, "Tester")["id"])
        last = session.scalars(select(FileChange).order_by(FileChange.created_at.desc())).first()
        assert line in _grew(session, tester)
        for unknown in ({"origin": "beside"}, {"before_content": "mine\n"}):
            was = {name: getattr(last, name) for name in unknown}
            for name, value in unknown.items():
                setattr(last, name, value)
            assert _grew(session, tester) == ""
            for name, value in was.items():
                setattr(last, name, value)


@needs_git
def test_it_counts_what_a_coder_mended_on_a_branch_once_it_is_taken_in(make_client, wait_run, repo):
    def coder(n, content):
        task = {"role": "Coder", "task": "Do it", "on_branch": f"part-{n}"}
        return step(call("spawn_agent", task, f"s{n}")), write("main.rs", content, f"w{n}")

    (first, writes), (then, mends) = coder(1, "one\n"), coder(2, "one\ntwo\nthree\n")
    client, model = make_client(
        {
            "Lead": [
                *(first, take("Coder", id="t1"), spawn("Tester", "Try it", "t")),
                *(then, take("Coder 2", id="t2"), message("Tester", "Look again"), text("done")),
            ],
            "Coder": [writes, text("made")],
            "Coder 2": [step(call("read_file", {"path": "main.rs"}, "r")), mends, text("mended")],
            "Tester": [text("Findings: none"), text("Findings: none")],
        }
    )
    cid, run_id = begin(client, repo, mode="full_auto")
    wait_run(client, cid, run_id, timeout=LONG)
    assert (repo / "main.rs").read_text(encoding="utf-8") == "one\ntwo\nthree\n"
    heard = model.calls_of["Lead"][6][-1]["content"]
    assert 'changed went from 1 to 3 lines ("main.rs" +2).' in heard, heard


CUT = ModelUnavailable("model server unreachable: refused")
NONE = text("Findings: none")


@pytest.mark.parametrize(
    ("said", "messages", "told_of_before"),
    [
        ([NONE, RUNS_TESTS, NONE], 1, True),
        ([NONE, RUNS_TESTS, text("One fails now.")], 1, True),
        ([RUNS_TESTS, CUT, NONE], 1, False),
        ([NONE, RUNS_TESTS, CUT, NONE], 2, True),
    ],
    ids=["second look", "it names no findings", "first look, cut short", "second look, cut short"],
)
def test_a_test_run_that_fails_in_a_look_is_a_finding_of_it(
    make_client, wait_run, project_dir, said, messages, told_of_before
):
    # (One cut short and told to go on is still the same look, not a new one from there.)
    from tests.fakes import Script, ScriptedExecutor

    on = [message("Tester", "Go on", f"m{n}") for n in range(messages)]
    client, model = make_client(
        {"Lead": [spawn("Tester", "Try the app"), *on, text("done")], "Tester": said},
        executor=ScriptedExecutor([Script(["1 failed\n"], exit_code=1)]),
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    (found,) = agent(wait_run(client, cid, run_id), "Tester")["findings"]
    assert found["what"].startswith("last test run failed") and found["blocking"]
    last = model.calls_of["Tester"][-1][0]["content"]
    assert (LOOK_AGAIN in last) == told_of_before and ONLY_ASKED in last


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


def opens_tester(at, id):
    given = {"role": "Tester", "task": "Try the app"} | ({"step": at} if at else {})
    return step(call("spawn_agent", given, id))


FOUND_ONE = "## Findings\n- the date is wrong | kind: code | role: Coder"


@pytest.mark.parametrize(
    ("second", "steps", "asked", "found"),
    [
        ("Findings: none", (1, 1), False, "nothing"),
        (FOUND_ONE, (None, None), False, "1"),
        ("Findings: none", (1, 1), True, "nothing"),  # (asked something since: its end is later)
        ("Findings: none", (1, 2), False, None),  # (another step: another thing was looked at)
        ("I could not start it.", (1, 1), False, None),  # (it said nothing of findings: no look)
    ],
    ids=[
        "found nothing",
        "found something new",
        "the first is asked",
        "of another step",
        "no look",
    ],
)
def test_a_new_tester_s_later_look_is_told_with_the_findings_of_the_first(
    make_client, wait_run, project_dir, second, steps, asked, found
):
    # (Live, haiku: 6 of 9 chats opened a new Tester for the second look.)
    question = [message("Tester", "Which total?")] if asked else []
    _, model, snap = run(
        make_client,
        wait_run,
        project_dir,
        [
            opens_tester(steps[0], "t1"),
            opens_tester(steps[1], "t2"),
            *question,
            handed_to_a_coder(),
            text("done"),
        ],
        Tester=[
            text("## Findings\n- the total is wrong | kind: code | role: Coder"),
            text("The receipt's."),
        ],
        Coder=[text("mended")],
        **{"Tester 2": [text(second)]},
    )
    task = model.calls_of["Coder"][0][1]["content"]
    heard = model.calls_of["Lead"][-1][-1]["content"]
    assert "- the total is wrong" in task and "Coder finished" in heard
    said = f"Tester 2, opened after Tester, found {found}: check that each of these still stands."
    if found:
        assert said in task and task.index(said) < task.index("- the total is wrong")
        assert said in heard
    else:
        assert "opened after" not in task + heard
    (row,) = [m["content"] for m in snap["channel_messages"] if m["kind"] == "findings"]
    assert "opened after" not in row  # (the page counts its lines)


def test_one_that_found_nothing_is_refused_with_the_name_of_the_one_that_found_later(
    make_client, wait_run, project_dir
):
    _, model, _ = run(
        make_client,
        wait_run,
        project_dir,
        [opens_tester(None, "t1"), opens_tester(None, "t2"), handed_to_a_coder(), text("done")],
        Tester=[NONE],
        **{"Tester 2": [text(FOUND_ONE)]},
    )
    refused = model.calls_of["Lead"][3][-1]["content"]
    assert "Tester has no findings to hand on (Tester 2, opened after Tester, found 1)" in refused


def test_what_one_of_two_testers_at_once_found_is_handed_on(make_client, wait_run, project_dir):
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
