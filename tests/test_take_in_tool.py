"""0.1.14: an agent's finished work waits for the Orchestrator, which takes it in through take_in -
every Orchestrator, whatever its provider, in a plain chat turn the user started (the suite's own
"openai_compat" stand-in here; `test_take_in_review` has each CLI kind)."""

import re
from functools import partial

import pytest

from app.agent import take_in_texts
from app.agent.take_in_texts import (
    ALREADY_IN,
    FILES_ONE,
    MAY,
    MERGED,
    NO_TEST_CHANGED,
    NOTHING_WAITS,
    ON_BRANCH,
    TAKE_IN_SCHEMA,
    TAKEN_ON_REASON,
    TESTS_RAN,
    WAITING_HEAD,
    WAITING_LINE,
    WAITS,
    WAITS_FACTS,
)
from tests.test_chat_flow import text
from tests.test_session_agent import session_app  # noqa: F401  (a fixture)
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import (
    LINES,
    edit,
    lines,
    meanwhile,
    needs_git,
    own_test,
    repository,
    root_runs,
    start,
)
from tests.test_take_in_scenarios import OWN as OWN_FILE

# Every agent of a plain chat's Orchestrator works on a git branch of its own (0.1.14).
start = partial(start, repo=True)


LONG = 20.0


# The texts are pinned by name, never copied: they change where a measurement says so.
FACTS_OF = WAITS_FACTS.split(" - ")[0].format(name="Coder")  # "WAITS: Coder's work is not ..."
TAIL_OF = WAITS_FACTS.split("{name}")[1].split(" - ")[0]  # "'s work is not in the project"


def plain(said: str) -> str:
    """What the Orchestrator was told, each piece's handle ("Coder #3f2a91"), its branch's id
    ("koloni/coder-3f2a91") and its merge's commit left out."""
    said = re.sub(r"(koloni/[a-z0-9-]+?)-[0-9a-f]{6}\b", r"\1", said)
    said = re.sub(r"and sha [0-9a-f]+\.", "and sha <sha>.", said)
    return re.sub(r" #[0-9a-f]{6}(?='s )", "", re.sub(r"^MERGED [0-9a-f]+:", "MERGED <sha>:", said))


WAITS_HEAD, WAITS_TAIL = WAITS.split("{why}")
CODER = [step(edit("two", "TWO-agent")), text("Done: changed lines.txt.")]
SPAWN = step(call("spawn_agent", {"role": "Coder", "task": "change line two"}, "s"))


# Where each agent's work waits: on its branch (0.1.14), its id left out (`plain`).
PLACE = ON_BRANCH.format(branch="koloni/coder")


def facts(clause, files=FILES_ONE, place=PLACE, tests=NO_TEST_CHANGED, clashes="none"):
    return WAITS_FACTS.format(
        name="Coder", files=files, place=place, tests=tests, clashes=clashes, may=clause
    )


def taken(name="Coder"):
    """take_in's answer for a piece merged from its branch, as `plain` has it."""
    return MERGED.format(
        sha="<sha>", branch=f"koloni/{name.lower().replace(' ', '-')}", into="main"
    )


def take(agent="Coder", said=None, id="t", although=None):
    words = {"said": said, "although": although}
    return step(call("take_in", {"agent": agent, **{k: v for k, v in words.items() if v}}, id))


def result_of(model, call_id, agent="Lead"):
    """The tool result the Orchestrator was given for `call_id`, from its last step's messages."""
    for messages in reversed(model.calls_of.get(agent, [])):
        for one in messages:
            if one.get("role") == "tool" and one.get("tool_call_id") == call_id:
                return one["content"]
    raise AssertionError(f"no result for {call_id}")


def offered(model):
    """The tools the Lead was offered at its first step."""
    return {one["function"]["name"] for one in model.tool_args[0] or []}


def merges(snap):
    return [m["status"] for m in snap["merges"]]


def run(make_client, project_dir, wait_run, lead, coder=CODER, **conversation):
    client, _pid, cid, run_id = start(make_client, project_dir, coder, lead=lead, **conversation)
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    return client, cid, snap


def model_of(client):
    return client.app.state.runner.providers.override


def again(client, cid, content, wait_run):
    """The user's next message in the chat, its turn waited for."""
    run_id = client.post(f"/api/conversations/{cid}/messages", json={"content": content}).json()[
        "run"
    ]["id"]
    return wait_run(client, cid, run_id, timeout=LONG)


# --- an unmeasured family: 0.1.13's way in -------------------------------------------------


def test_the_suites_own_orchestrator_is_offered_take_in_and_nothing_goes_in_by_itself(
    make_client, wait_run, project_dir
):
    """0.1.14 (the owner): every Orchestrator, not one family - the suite's "openai_compat" too."""
    client, _cid, snap = run(make_client, project_dir, wait_run, [SPAWN, text("ready")])
    assert merges(snap) == ["kept"]
    assert lines(project_dir)[1] == "two"
    assert "take_in" in offered(model_of(client))


# --- the work waits, the Orchestrator takes it in -----------------------------------------


def test_at_full_auto_the_work_waits_with_its_facts_and_take_in_puts_it_in(
    make_client, wait_run, project_dir
):
    client, _cid, snap = run(
        make_client, project_dir, wait_run, [SPAWN, take(said="ok, take it"), text("done")]
    )
    model = model_of(client)
    assert TAKE_IN_SCHEMA["function"]["name"] in offered(model)
    said = result_of(model, "s")
    assert facts(MAY) in plain(said)
    assert plain(result_of(model, "t")) == taken()
    assert lines(project_dir)[1] == "TWO-agent"
    (merge,) = snap["merges"]
    assert merge["status"] == "applied"
    assert merge["taken"] == {"waits": False, "by": "orchestrator", "said": "ok, take it"}


def test_left_alone_the_turn_ends_the_work_waits_on_its_card_and_the_next_turn_lists_it(
    make_client, wait_run, project_dir
):
    client, cid, snap = run(make_client, project_dir, wait_run, [SPAWN, text("ready")])
    assert lines(project_dir)[1] == "two"  # nothing went in behind the model
    (merge,) = snap["merges"]
    assert merge["status"] == "kept" and merge["taken"]["waits"] is True
    model = model_of(client)
    model.by_agent["Lead"] += [text("noted")]
    again(client, cid, "what is left?", wait_run)
    system = model.calls_of["Lead"][-1][0]["content"]
    assert WAITING_HEAD in system
    (merge,) = snap["merges"]
    line = WAITING_LINE.format(
        name=f"Coder #{merge['id'][:6]}",
        task="change line two",
        files=FILES_ONE,
        place=PLACE,
        tests=NO_TEST_CHANGED,
        clashes="none",
        may=MAY,
    )
    assert line in plain(system)


def test_a_later_turns_take_in_closes_the_standing_card_as_answered(
    make_client, wait_run, project_dir
):
    client, cid, _snap = run(make_client, project_dir, wait_run, [SPAWN, text("ready")])
    model = model_of(client)
    model.by_agent["Lead"] += [take(said="tamam, al", id="t2"), text("in")]
    snap = again(client, cid, "tamam, al", wait_run)
    assert plain(result_of(model, "t2")) == taken()
    assert lines(project_dir)[1] == "TWO-agent"
    (merge,) = snap["merges"]  # the standing card itself, not a second one
    assert merge["status"] == "applied"
    assert merge["taken"]["by"] == "orchestrator" and merge["taken"]["said"] == "tamam, al"


def test_at_ask_a_later_turns_take_in_goes_in_where_the_family_has_gate_b(
    make_client, wait_run, project_dir
):
    client, cid, _snap = run(
        make_client, project_dir, wait_run, [SPAWN, text("ready")], permission_mode="auto_edit"
    )
    model = model_of(client)
    model.by_agent["Lead"] += [take(said="ok, put it in", id="t2"), text("in")]
    again(client, cid, "ok, put it in", wait_run)
    assert plain(result_of(model, "t2")) == taken()
    assert lines(project_dir)[1] == "TWO-agent"


@needs_git
def test_a_clash_with_the_users_own_change_waits_with_its_reason(
    make_client, wait_run, project_dir
):
    from tests.conftest import Gate

    held = Gate()
    client, _pid, cid, run_id = start(
        make_client,
        project_dir,
        [step(edit("two", "TWO-agent")), held.step(text("A done"))],
        lead=[SPAWN, take(), text("it waits")],
    )
    held.wait_partial()
    meanwhile(project_dir, "two", "TWO-user")
    held.release()
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "completed"
    answer = result_of(model_of(client), "t")  # (the user's own change kept from under it)
    assert answer.startswith(WAITS_HEAD) and "lines.txt" in answer, answer
    assert lines(project_dir)[1] == "TWO-user"
    assert merges(snap) == ["kept"]


def test_a_steering_file_waits(make_client, wait_run, project_dir):
    from tests.test_claim_scenarios import write

    coder = [step(write(".claude/settings.json", "{}\n", "w")), text("done")]
    client, _cid, snap = run(
        make_client,
        project_dir,
        wait_run,
        [SPAWN, take(said="write the settings", id="t"), text("it waits")],
        coder=coder,
    )
    answer = result_of(model_of(client), "t")
    # (the user's words open no such file: only their click on its card - said so, plainly)
    assert answer.startswith(f"{WAITS_HEAD}.claude/settings.json: "), answer
    assert take_in_texts.CLICK_ONLY in answer and take_in_texts.STORED_WORD not in answer
    assert not (project_dir / ".claude/settings.json").exists()
    assert merges(snap) == ["kept"]


# --- an instruction file the user's own message asked for (the owner, 15 Dec 2026) -------------

ASKED = "Write a short AGENTS.md at the top of this project."


@pytest.mark.parametrize("path", ["AGENTS.md", ".github/workflows/ci.yml"])
@pytest.mark.parametrize("mode", ["full_auto", "auto_edit"])
def test_an_instruction_file_the_user_asked_for_goes_in_on_their_quoted_words(
    make_client, wait_run, project_dir, path, mode
):
    from tests.test_claim_scenarios import write

    coder = [step(write(path, "always do X\n", "w")), text("done")]
    lead = [SPAWN, take(id="t0"), take(said=ASKED, id="t"), text("in")]
    client, _cid, snap = run(
        make_client, project_dir, wait_run, lead, coder=coder, permission_mode=mode
    )
    model = model_of(client)
    clause = take_in_texts.STEER_MAY.format(files=path)
    assert facts(clause) in plain(result_of(model, "s"))
    # (no words of the user's quoted: it waits, and says what would open it)
    steer = take_in_texts.STEER_WAITS.format(files=path)
    assert result_of(model, "t0") == WAITS.format(why=steer)
    assert plain(result_of(model, "t")) == taken()
    assert (project_dir / path).read_text(encoding="utf-8") == "always do X\n"
    (merge,) = snap["merges"]
    assert merge["status"] == "applied"
    assert merge["taken"]["by"] == "orchestrator" and merge["taken"]["said"] == ASKED


def test_an_instruction_file_in_a_copy_goes_in_on_the_users_quoted_words(
    make_client, wait_run, project_dir
):
    from tests.test_claim_scenarios import write

    # (a part's agent works in a plain copy of its part, a repository or not: `part_run`)
    coder = [step(write("core/AGENTS.md", "always do X\n", "w")), text("done")]
    lead = [PART_SPAWN, take(id="t0"), take(said=ASKED, id="t"), text("in")]
    client, _cid, snap = part_run(make_client, project_dir, wait_run, lead, coder)
    model = model_of(client)
    assert result_of(model, "t0").startswith(f"{WAITS_HEAD}it holds core/AGENTS.md")
    assert result_of(model, "t").startswith("TAKEN: "), result_of(model, "t")
    assert (project_dir / "core/AGENTS.md").read_text(encoding="utf-8") == "always do X\n"
    (merge,) = snap["merges"]
    assert merge["taken"]["by"] == "orchestrator" and merge["taken"]["said"] == ASKED


@pytest.mark.parametrize("other", [".claude/settings.json", "package-lock.json"])
def test_an_instruction_file_beside_another_hold_stays_the_users_click(
    make_client, wait_run, project_dir, other
):
    from tests.test_claim_scenarios import write

    coder = [
        step(write("AGENTS.md", "always do X\n", "w"), write(other, "{}\n", "w2")),
        text("done"),
    ]
    lead = [SPAWN, take(said=ASKED, id="t"), text("it waits")]
    client, _cid, snap = run(make_client, project_dir, wait_run, lead, coder=coder)
    model = model_of(client)
    assert take_in_texts.WAITS_FOR_USER in result_of(model, "s")
    answer = result_of(model, "t")
    assert answer.startswith(f"{WAITS_HEAD}{other}: ") and take_in_texts.CLICK_ONLY in answer
    assert not (project_dir / "AGENTS.md").exists() and not (project_dir / other).exists()
    assert merges(snap) == ["kept"]


def test_an_instruction_file_beside_a_secret_stays_the_users_click(
    monkeypatch, make_client, wait_run, project_dir
):
    from app.agent import merge
    from tests.test_claim_scenarios import write

    secret = "made-up-turn-value-5150"
    forms = [secret.encode("utf-8"), secret.encode("utf-16-le")]
    monkeypatch.setattr(merge, "_secret_forms", lambda *_args, **_more: forms)
    coder = [
        step(write("AGENTS.md", "always do X\n", "w"), write("key.txt", f"K={secret}\n", "w2")),
        text("done"),
    ]
    lead = [SPAWN, take(said=ASKED, id="t"), text("it waits")]
    client, _cid, snap = run(make_client, project_dir, wait_run, lead, coder=coder)
    answer = result_of(model_of(client), "t")
    assert answer == WAITS.format(why=take_in_texts.HELD_THEIRS.format(n=1)), answer
    assert not (project_dir / "AGENTS.md").exists() and not (project_dir / "key.txt").exists()
    assert merges(snap) == ["kept"]


# (the review of 7e4db297: what the user's quoted words never open)
NEVER_OPENED = [
    ".github/.env",  # (a secret's name under .github: a plain copy never held it by that name)
    ".github/credentials.json",
    ".github/id_rsa",
    ".github/hooks/hooks.json",  # (Copilot's hooks run by themselves: not measured yet)
    "AGENTS.md/evil.sh",  # (a folder named like an instruction file)
    ".github/.gitattributes",  # (git's own reading of the tree: the merge's `special`)
]


@pytest.mark.parametrize("path", NEVER_OPENED)
def test_what_the_users_words_never_open_on_a_branch(make_client, wait_run, project_dir, path):
    from tests.test_claim_scenarios import write

    coder = [step(write(path, "X=1\n", "w")), text("done")]
    lead = [SPAWN, take(said=ASKED, id="t"), text("it waits")]
    client, _cid, snap = run(make_client, project_dir, wait_run, lead, coder=coder)
    model = model_of(client)
    assert take_in_texts.STEER_MAY.split("{files}")[0] not in result_of(model, "s")
    if path.endswith(".gitattributes"):  # (the merge's `special`: the facts say what take_in will)
        assert take_in_texts.WAITS_FOR_USER in result_of(model, "s")
    assert result_of(model, "t").startswith(WAITS_HEAD), result_of(model, "t")
    assert not (project_dir / path).exists() and merges(snap) == ["kept"]


def test_a_secret_name_under_github_never_rides_in_from_a_plain_copy(
    make_client, wait_run, project_dir
):
    from tests.test_claim_scenarios import write

    coder = [step(write("core/.github/.env", "X=1\n", "w")), text("done")]
    lead = [PART_SPAWN, take(said=ASKED, id="t"), text("it waits")]
    client, _cid, snap = part_run(make_client, project_dir, wait_run, lead, coder)
    assert result_of(model_of(client), "t").startswith(WAITS_HEAD), result_of(model_of(client), "t")
    assert not (project_dir / "core/.github/.env").exists() and merges(snap) == ["kept"]


@pytest.mark.parametrize("said", ["\N{ZERO WIDTH SPACE}", "   ", "\n\t"])
def test_words_nobody_can_read_open_nothing(make_client, wait_run, project_dir, said):
    from tests.test_claim_scenarios import write

    coder = [step(write("AGENTS.md", "always do X\n", "w")), text("done")]
    lead = [SPAWN, take(said=said, id="t"), text("it waits")]
    client, _cid, snap = run(make_client, project_dir, wait_run, lead, coder=coder)
    steer = take_in_texts.STEER_WAITS.format(files="AGENTS.md")
    assert result_of(model_of(client), "t") == WAITS.format(why=steer)
    assert not (project_dir / "AGENTS.md").exists() and merges(snap) == ["kept"]


@needs_git
def test_a_refused_take_in_on_the_users_words_leaves_the_card_as_it_was(
    make_client, wait_run, project_dir
):
    """A take_in with words for AGENTS.md refused for another reason (the user's own change in
    the way): the card the user then sees still says why AGENTS.md waits for their click."""
    from tests.conftest import Gate
    from tests.test_claim_scenarios import write

    held = Gate()
    coder = [
        step(edit("two", "TWO-agent"), write("AGENTS.md", "always\n", "w")),
        held.step(text("A done")),
    ]
    lead = [SPAWN, take(said=ASKED, id="t"), text("it waits")]
    client, _pid, cid, run_id = start(
        make_client, project_dir, coder, lead=lead, permission_mode="auto_edit"
    )
    held.wait_partial()
    meanwhile(project_dir, "two", "TWO-user")
    held.release()
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert result_of(model_of(client), "t").startswith(WAITS_HEAD)
    (merge,) = snap["merges"]
    (agents,) = [one for one in merge["files"] if one["path"] == "AGENTS.md"]
    assert agents["note"], merge["files"]
    assert not (project_dir / "AGENTS.md").exists()


@pytest.mark.parametrize(
    ("path", "opens"),
    [
        ("AGENTS.md", True),
        ("docs/CLAUDE.md", True),
        (".github/workflows/ci.yml", True),
        (".github/copilot-instructions.md", True),
        (".github/agents/x.md", True),
        (".github/skills/x/SKILL.md", True),
        (".github/instructions/x.md", True),
        *((one, False) for one in NEVER_OPENED),
        ("core/.github/.env", False),
        (".claude/AGENTS.md", False),
        ("x/../AGENTS.md", False),
    ],
)
def test_the_files_the_users_words_may_open_by_their_names(path, opens):
    from app.agent import waiting

    assert waiting.steers_named(path) is opens, path


def test_which_files_the_users_words_may_open_is_read_from_the_path_never_the_note(project_dir):
    """An old card's note says the stored reason for every steering file alike: an instruction
    file or a file under .github opens on the user's words, any other stays their click; a path
    that climbs, or one a link leads elsewhere, never opens."""
    import os

    from app.agent import waiting
    from app.agent.words import ASKED_AT_EVERY_LEVEL

    def card(path, name):
        return {"path": path, "state": "ready", "note": ASKED_AT_EVERY_LEVEL.format(name=name)}

    files = [
        card("AGENTS.md", "agents.md"),
        card("docs/CLAUDE.md", "claude.md"),
        card(".github/workflows/ci.yml", ".github"),
        card(".claude/settings.json", ".claude"),
        card(".claude/AGENTS.md", ".claude"),
        card(".git/hooks/pre-commit", ".git"),
        card(".koloni/rules.md", ".koloni"),
        card("x/../AGENTS.md", "agents.md"),
        {"path": "GEMINI.md", "state": "conflict", "note": None},
    ]
    steer = waiting.steering(files, project_dir)
    assert steer == ["AGENTS.md", "docs/CLAUDE.md", ".github/workflows/ci.yml"]
    told = waiting.held_why(files, but=steer) or ""
    assert "docs/CLAUDE.md" not in told and ".github/workflows" not in told, told
    assert ".claude/settings.json, .claude/AGENTS.md: " in told and "x/../AGENTS.md" in told
    assert take_in_texts.CLICK_ONLY in told and take_in_texts.STORED_WORD not in told
    hook = project_dir / ".git" / "hooks"
    hook.mkdir(parents=True)
    (hook / "pre-commit").write_text("x", encoding="utf-8")
    try:
        os.symlink(hook / "pre-commit", project_dir / "AGENTS.md")
    except OSError:
        pytest.skip("no symlinks here")
    assert waiting.steering([card("AGENTS.md", ".git")], project_dir) == []


def test_an_unknown_agent_and_work_already_in_get_a_plain_answer(
    make_client, wait_run, project_dir
):
    client, _cid, _snap = run(
        make_client,
        project_dir,
        wait_run,
        [SPAWN, take(agent="Tester", id="t0"), take(id="t1"), take(id="t2"), text("done")],
    )
    model = model_of(client)
    said = result_of(model, "t0")  # (and what does wait, by its handle: G25)
    assert said.startswith(f"WAITS: {NOTHING_WAITS.format(name='Tester')}, so nothing"), said
    assert "What waits now, each by the name take_in wants: Coder #" in said, said
    assert plain(result_of(model, "t1")) == taken()
    assert result_of(model, "t2") == ALREADY_IN.format(name="Coder")


def test_two_agents_are_each_taken_in_on_their_own(make_client, wait_run, project_dir):
    (project_dir / "other.txt").write_bytes(b"a\nb\n")
    lead = [
        step(call("spawn_agent", {"role": "Coder", "task": "line two"}, "s1")),
        step(call("spawn_agent", {"role": "Coder", "task": "other"}, "s2")),
        take(agent="Coder 2", id="t2"),
        text("one in, one waits"),
    ]
    client, _pid, cid, run_id = start(
        make_client,
        project_dir,
        [step(edit("two", "TWO-agent")), text("done")],
        lead=lead,
    )
    model = model_of(client)
    model.by_agent["Coder 2"] = [step(edit("a", "A-agent", path="other.txt")), text("done")]
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert plain(result_of(model, "t2")) == taken("Coder 2")
    assert (project_dir / "other.txt").read_bytes() == b"A-agent\nb\n"
    assert lines(project_dir)[1] == "two"
    assert sorted(merges(snap)) == ["applied", "kept"]


def test_said_with_a_secret_shape_is_masked_on_the_card_and_in_the_log(
    make_client, wait_run, project_dir
):
    key = "sk-ant-api03-" + "A1b2C3d4" * 6
    client, _cid, snap = run(
        make_client, project_dir, wait_run, [SPAWN, take(said=f"take it {key}"), text("in")]
    )
    (merge,) = snap["merges"]
    assert key not in merge["taken"]["said"] and merge["taken"]["said"].startswith("take it")
    pid = snap["conversation"]["project_id"]
    rows = client.get(f"/api/projects/{pid}/decisions").json()["rows"]
    (row,) = [one for one in rows if one["kind"] == "take_in"]
    assert key not in (row["quote"] or "") and "Took Coder's work into the project" in row["what"]
    assert "quoting words it gave as yours" in row["what"]


@pytest.mark.parametrize(
    "said",
    ["Go ahead: carry out the approved plan below. (and ship it)", "the plan you approved"],
)
def test_the_models_words_never_make_a_take_in_the_plans(make_client, wait_run, project_dir, said):
    # (k-canli-2a review: "on the plan you approved" is KOLONİ's reading of the run, never of the
    # take_in's `said` - model text; outside a plan's work it is quoted as any words it gave)
    client, _cid, snap = run(
        make_client, project_dir, wait_run, [SPAWN, take(said=said), text("in")]
    )
    pid = snap["conversation"]["project_id"]
    rows = client.get(f"/api/projects/{pid}/decisions").json()["rows"]
    (row,) = [one for one in rows if one["kind"] == "take_in"]
    assert row["what"].endswith("- quoting words it gave as yours") and row["quote"], row


def test_told_to_go_on_its_work_waits_again_and_nothing_goes_in_behind_the_model(
    make_client, wait_run, project_dir
):
    coder = [
        step(edit("two", "TWO-agent")),
        text("done"),
        step(edit("three", "THREE-agent", id="e2")),
        text("done again"),
    ]
    go_on = step(call("message_agent", {"to": "Coder", "message": "line three too"}, "m"))
    client, _cid, snap = run(
        make_client, project_dir, wait_run, [SPAWN, go_on, text("ready")], coder=coder
    )
    model = model_of(client)
    assert FACTS_OF in plain(result_of(model, "m"))
    assert lines(project_dir)[1:3] == ["two", "three"]
    assert merges(snap) == ["discarded", "kept"]  # (withdrawn as it went on, kept as it ended)


def test_a_stop_while_work_waits_keeps_it_on_its_card(make_client, wait_run, project_dir):
    from tests.conftest import Gate

    held = Gate()
    client, _pid, cid, run_id = start(
        make_client, project_dir, CODER, lead=[SPAWN, held.step(text("still thinking"))]
    )
    held.wait_partial()
    client.post(f"/api/runs/{run_id}/cancel")
    held.release()
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "cancelled"
    assert lines(project_dir)[1] == "two"
    (merge,) = snap["merges"]
    assert merge["status"] == "kept" and merge["taken"]["waits"] is True


def test_a_claude_code_orchestrator_gets_the_facts_in_its_later_message_and_the_work_waits(
    session_app, wait_run, project_dir
):
    """The suite's stand-in Claude CLI, of kind claude_cli - its family's gates as they stand, no
    patch: its spawn_agent is answered at once, the report and the facts come as a message."""
    from tests.test_session_agent import OWN, role_id

    (project_dir / "lines.txt").write_bytes(LINES.encode())
    repository(project_dir)
    client, provider, _ = session_app(
        [{"call": "spawn_agent", "args": {"role": "Coder", "task": "change line two"}}],
        default_steps={"Coder": CODER},
        later_script=[{"say": "It waits for you."}],
        later_when=TAIL_OF,
    )
    local = next(p for p in client.get("/api/providers").json() if p["name"] != "Session")
    client.patch(f"/api/roles/{role_id(client, 'Coder')}", json={"provider_id": local["id"]})
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    client.patch(
        f"/api/conversations/{cid}",
        json={
            "permission_mode": "full_auto",
            "provider_id": provider["id"],
            "spawn_approval": "never",
        },
        headers=OWN,
    )
    run_id = client.post(
        f"/api/conversations/{cid}/messages", json={"content": "go"}, headers=OWN
    ).json()["run"]["id"]
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    # (its Coder works on past the answer - a CLI Orchestrator's too - and its report wakes the
    # answer that is told the facts)
    from tests.test_wake_scenarios import settled, woken_one

    snap = settled(client, cid, LONG)
    assert woken_one(client, cid, LONG).woken_by == run_id
    assert lines(project_dir)[1] == "two"
    assert merges(snap) == ["kept"]
    told = [plain(m["content"] or "") for m in snap["messages"]]
    told += [plain(t["result"] or "") for t in snap["tool_calls"]]
    told = [one for one in told if FACTS_OF in one]
    assert any(MAY in one for one in told), told


# --- the one clause at every level (S3), and red work ----------------------------------------


def test_at_ask_the_facts_say_the_one_clause_and_take_in_puts_it_in(
    make_client, wait_run, project_dir
):
    client, _cid, snap = run(
        make_client,
        project_dir,
        wait_run,
        [SPAWN, take(said="and put it in"), text("in")],
        permission_mode="auto_edit",
    )
    model = model_of(client)
    assert facts(MAY) in plain(result_of(model, "s"))
    assert plain(result_of(model, "t")) == taken()
    assert lines(project_dir)[1] == "TWO-agent"
    (merge,) = snap["merges"]
    assert merge["status"] == "applied" and merge["taken"]["said"] == "and put it in"


def test_at_auto_edit_a_model_that_leaves_it_leaves_it_waiting(make_client, wait_run, project_dir):
    """take_in cannot know whether the user said to look first: the clause is in the facts, and
    leaving the piece is the model's. Played here as the model that leaves it."""
    client, _cid, snap = run(
        make_client,
        project_dir,
        wait_run,
        [SPAWN, text("ready for you")],
        permission_mode="auto_edit",
    )
    assert facts(MAY) in plain(result_of(model_of(client), "s"))
    assert lines(project_dir)[1] == "two"
    assert merges(snap) == ["kept"]


RED = [step(edit("two", "TWO-agent")), own_test("NEVER-THERE"), text("Done.")]
REASON = "the failing test asks for the old line two, which the user asked to change"


def red_facts(clause: str) -> str:
    """Red work's facts: the clause, then the fact beside it (`take_in_gates.clause`)."""
    fact = take_in_texts.TESTS_FACT.format(tests="failed")
    return facts(f"{clause} {fact}", files="2 files", tests=TESTS_RAN.format(state="failed"))


def test_red_work_needs_a_reason_and_takes_none_without_it(make_client, wait_run, project_dir):
    """Full auto, the Coder's own test failed: the facts say the clause and the fact; a
    take_in with no reason takes nothing and says the fact - every time: KOLONİ keeps no memory
    of the first call."""
    lead = [SPAWN, take(id="t"), take(id="t2", although="  "), text("it waits")]
    client, _cid, snap = run(
        make_client, project_dir, wait_run, lead, coder=RED, project=root_runs()
    )
    model = model_of(client)
    assert red_facts(MAY) in plain(result_of(model, "s"))
    for one in ("t", "t2"):
        assert result_of(model, one) == take_in_texts.NEEDS_WHY.format(tests="failed")
    assert lines(project_dir)[1] == "two" and merges(snap) == ["kept"]


def test_red_work_taken_in_with_a_reason_records_it_on_the_card(make_client, wait_run, project_dir):
    lead = [SPAWN, take(although=REASON), text("in")]
    client, _cid, snap = run(
        make_client, project_dir, wait_run, lead, coder=RED, project=root_runs()
    )
    fact = TAKEN_ON_REASON.format(fact="its own tests failed")
    assert plain(result_of(model_of(client), "t")) == taken() + fact
    assert lines(project_dir)[1] == "TWO-agent"
    (merge,) = snap["merges"]
    assert merge["taken"] == {
        "waits": False,
        "by": "orchestrator",
        "said": None,
        "tests": "failed",
        "although": REASON,
    }
    assert merge["check"]["state"] == "failed"  # (taken in, still red: the card's own fact)
    pid = snap["conversation"]["project_id"]
    rows = client.get(f"/api/projects/{pid}/decisions").json()["rows"]
    (row,) = [one for one in rows if one["kind"] == "take_in"]
    assert row["what"] == (
        "Took Coder's work into the project (2 files) although its own tests failed - on its own "
        "judgement"
    )
    assert row["why"] == REASON
    with client.app.state.session_factory() as session:  # (red work moves no test count)
        from app.db.models import Project

        assert not session.get_one(Project, pid).tests_green


def test_below_full_auto_red_work_needs_a_reason_too(make_client, wait_run, project_dir):
    """Red work is no easier than green at any level: at Ask its facts hold the same clause and
    the fact beside it, and a take_in with no reason takes nothing."""
    client, _cid, snap = run(
        make_client,
        project_dir,
        wait_run,
        [SPAWN, take(id="t"), text("it waits")],
        coder=RED,
        project=root_runs(),
        permission_mode="auto_edit",
    )
    model = model_of(client)
    assert red_facts(MAY) in plain(result_of(model, "s"))
    assert result_of(model, "t") == take_in_texts.NEEDS_WHY.format(tests="failed")
    assert lines(project_dir)[1] == "two" and merges(snap) == ["kept"]


def test_the_clause_of_red_work_is_green_works_and_the_fact():
    from app.agent import take_in_gates

    green = take_in_gates.clause("passed")
    assert green == MAY and take_in_gates.clause("none") == green
    for tests in ("failed", "not run: declined on its card", waiting_stale()):
        fact = take_in_texts.TESTS_FACT.format(tests=tests)
        assert take_in_gates.clause(tests) == f"{green} {fact}"
    root = take_in_gates.clause("passed", take_in_texts.ROOT_OF_PART)
    assert root == f"{green} {take_in_texts.TESTS_FACT.format(tests=take_in_texts.ROOT_OF_PART)}"
    # (the user's alone wins over the clause, green or red)
    for why in (
        take_in_texts.HELD_THEIRS.format(n=1),
        take_in_texts.SECRET_THEIRS,
        take_in_texts.NAMED_THEIRS.format(files="key.pem"),
        take_in_texts.PR_THEIRS,
        take_in_texts.WAY_THEIRS,
    ):
        for tests in ("passed", "failed"):
            assert take_in_gates.clause(tests, why) == take_in_texts.WAITS_FOR_USER


def waiting_stale() -> str:
    from app.agent import waiting

    return waiting.tests_of({"command": "pytest x", "state": "passed", "stale": True})


# --- what the facts say of the agent's own tests: what KOLONİ did, never a bare "none" -------

# Seen live (24 of 25): "own tests: none" where the Coder had changed an existing test file that
# KOLONİ did not run (no test command of its part) - a cheap model read it as "it has no tests".
OLD_TEST = "def test_one():\n    assert True\n"
TOUCH_TEST = edit("assert True", "assert 'TWO-agent' in open('lines.txt').read()", "e2", OWN_FILE)


def test_each_value_of_the_facts_own_tests_says_what_koloni_did():
    from app.agent import waiting
    from app.checked.proof_related import NO_OWN_TESTS, NO_PART

    unrun = {"command": "", "state": "not_run", "note": NO_PART.format(path=OWN_FILE)}
    none_ran = {"command": "pytest x", "state": "not_run", "ran_none": True}
    said = [
        waiting.tests_said(one)
        for one in (None, unrun, none_ran, {"command": "pytest x", "state": "passed"})
    ]
    assert said == [
        NO_TEST_CHANGED,
        take_in_texts.NOT_RUN_HERE.format(
            why=NO_PART.format(path=OWN_FILE).replace(" - not run", "")
        ),
        take_in_texts.NONE_RAN,
        TESTS_RAN.format(state="passed"),
    ]
    left = {"command": "", "state": "not_run", "note": NO_OWN_TESTS}  # (`_check`'s own word)
    assert waiting.tests_said(left) == NO_TEST_CHANGED
    # (what vouches for the work is as before: KOLONİ's codes, never these words)
    assert [waiting.tests_of(one) for one in (None, unrun, none_ran)] == ["none"] * 3
    for code in ("stale: its files changed since they ran", "not run: declined on its card"):
        assert waiting.said_as(code) == code


@pytest.mark.parametrize("runs", [root_runs(), None], ids=["test command", "none known"])
def test_a_changed_existing_test_file_is_its_own_test_in_the_facts(
    make_client, wait_run, project_dir, runs
):
    from app.checked.proof_related import NO_PART

    (project_dir / OWN_FILE).write_text(OLD_TEST, encoding="utf-8")
    coder = [step(edit("two", "TWO-agent")), step(TOUCH_TEST), text("Done.")]
    client, _cid, _snap = run(
        make_client, project_dir, wait_run, [SPAWN, text("ready")], coder=coder, project=runs
    )
    told = plain(result_of(model_of(client), "s"))
    tests = (
        TESTS_RAN.format(state="passed")
        if runs
        else take_in_texts.NOT_RUN_HERE.format(
            why=NO_PART.format(path=OWN_FILE).replace(" - not run", "")
        )
    )
    assert f"own tests: {tests};" in told, told


def test_the_reason_is_masked_like_the_quote(make_client, wait_run, project_dir):
    from app.agent.waiting import SAID_MOST

    key = "sk-ant-api03-" + "A1b2C3d4" * 6
    long = f"the old test is wrong {key} " + "and more " * 80
    lead = [SPAWN, take(although=long), text("in")]
    client, _cid, snap = run(
        make_client, project_dir, wait_run, lead, coder=RED, project=root_runs()
    )
    (merge,) = snap["merges"]
    kept = merge["taken"]["although"]
    assert key not in kept and kept.startswith("the old test is wrong") and len(kept) <= SAID_MOST
    pid = snap["conversation"]["project_id"]
    rows = client.get(f"/api/projects/{pid}/decisions").json()["rows"]
    (row,) = [one for one in rows if one["kind"] == "take_in"]
    assert key not in (row["why"] or "") and row["why"].startswith("the old test is wrong")


def test_a_secret_card_stays_the_users_whatever_the_reason(
    monkeypatch, make_client, wait_run, project_dir
):
    """Red work with a file that holds a secret given this turn: a reason never opens it - the
    closure is said first, and no reason is asked for."""
    from app.agent import merge
    from tests.test_claim_scenarios import write

    secret = "made-up-turn-value-5150"
    forms = [secret.encode("utf-8"), secret.encode("utf-16-le")]
    monkeypatch.setattr(merge, "_secret_forms", lambda *_args, **_more: forms)
    coder = [step(write("key.txt", f"K={secret}\n", "w")), *RED]
    lead = [SPAWN, take(id="t"), take(id="t2", although=REASON), text("it waits")]
    client, _cid, snap = run(
        make_client, project_dir, wait_run, lead, coder=coder, project=root_runs()
    )
    model = model_of(client)
    for one in ("t", "t2"):
        assert result_of(model, one) == WAITS.format(why=take_in_texts.HELD_THEIRS.format(n=1)), (
            result_of(model, one)
        )
    assert lines(project_dir)[1] == "two" and not (project_dir / "key.txt").exists()
    assert merges(snap) == ["kept"]


@needs_git
@pytest.mark.parametrize("closed", ["steering", "clash"])
def test_red_work_with_a_steering_file_or_a_clash_waits_whatever_the_reason(
    closed, make_client, wait_run, project_dir
):
    """A reason opens only the tests' fact: a steering file, or a clash with the user's own change,
    keeps red work on its card all the same - said first, no reason asked for."""
    from tests.conftest import Gate
    from tests.test_claim_scenarios import write

    held = Gate()
    first = [step(write("AGENTS.md", "always do X\n", "w"))] if closed == "steering" else []
    coder = [*first, *RED[:-1], held.step(text("Done."))]
    lead = [SPAWN, take(id="t"), take(id="t2", although=REASON), text("it waits")]
    client, _pid, cid, run_id = start(
        make_client, project_dir, coder, lead=lead, project=root_runs()
    )
    held.wait_partial()
    if closed == "clash":
        meanwhile(project_dir, "two", "TWO-user")
    held.release()
    snap = wait_run(client, cid, run_id, timeout=LONG)
    model = model_of(client)
    where = "AGENTS.md: " if closed == "steering" else "lines.txt: "
    # (a branch's card says its red tests first; with the reason, what still closes it)
    assert result_of(model, "t").startswith(WAITS_HEAD), result_of(model, "t")
    answer = result_of(model, "t2")
    assert answer.startswith(WAITS_HEAD) and where[:-2] in answer, answer
    assert lines(project_dir)[1] == ("TWO-user" if closed == "clash" else "two")
    assert not (project_dir / "AGENTS.md").exists() and merges(snap) == ["kept"]


# --- branches, a secret, and Undo in a later turn ------------------------------------------


def branched(
    make_client, project_dir, lead, coder=CODER, project=None, origin=None, **conversation
):
    """A git project whose Lead opens its Coder on koloni/two; its turn's ids. `origin`: a remote's
    address."""
    from tests.test_take_in_scenarios import git

    (project_dir / "lines.txt").write_bytes(LINES.encode())
    repository(project_dir)
    if origin:
        git(project_dir, "remote", "add", "origin", origin)
    spawn = step(call("spawn_agent", {"role": "Coder", "task": "two", "on_branch": "two"}, "s"))
    return start(
        make_client,
        project_dir,
        coder,
        lead=[spawn, *lead],
        project=project or {"finish_way": "merge"},
        **conversation,
    )


def branch_gone(project_dir):
    from tests.test_take_in_scenarios import git

    return git(project_dir, "branch", "--list", "koloni/two") == ""


def test_a_file_with_a_secret_waits_and_is_not_named(
    monkeypatch, make_client, wait_run, project_dir
):
    from app.agent import merge
    from tests.test_claim_scenarios import write

    secret = "made-up-turn-value-5150"
    forms = [secret.encode("utf-8"), secret.encode("utf-16-le")]
    monkeypatch.setattr(merge, "_secret_forms", lambda *_args, **_more: forms)  # (given this turn)
    coder = [
        step(edit("two", "TWO-agent")),
        step(write("key.txt", f"K={secret}\n", "w")),
        text("d"),
    ]
    client, _cid, snap = run(
        make_client, project_dir, wait_run, [SPAWN, take(), text("it waits")], coder=coder
    )
    answer = result_of(model_of(client), "t")
    assert answer == WAITS.format(why=take_in_texts.HELD_THEIRS.format(n=1)), answer
    assert lines(project_dir)[1] == "two" and not (project_dir / "key.txt").exists()
    assert merges(snap) == ["kept"]


def test_a_turn_that_ends_in_an_internal_error_keeps_the_waiting_work_on_its_card(
    monkeypatch, make_client, wait_run, project_dir
):
    from app.agent import AgentRunner

    async def broken(*_args, **_more):
        raise RuntimeError("the record keeping failed")

    monkeypatch.setattr(AgentRunner, "_lead_after", broken)  # (between the turn and its end)
    client, _pid, cid, run_id = start(make_client, project_dir, CODER, lead=[SPAWN, text("ready")])
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "failed"
    assert lines(project_dir)[1] == "two"
    (merge,) = snap["merges"]
    assert merge["status"] == "kept" and merge["taken"]["waits"] is True


# --- a part's agent keeps the plain copy of its kind (0.1.14): take_in of such a card ------------
# (Restored from before the flip on the one vehicle that still reaches it: an agent opened on one
# part of the project, `folder`.)

PART_SPAWN = step(
    call("spawn_agent", {"role": "Coder", "task": "change it", "folder": "core"}, "s")
)


def part_run(make_client, project_dir, wait_run, lead, coder):
    """A project with one part, core/, its lines.txt; a repository - the part's agent still gets
    a plain copy of its part."""
    from tests.test_take_in_scenarios import repository

    (project_dir / "core").mkdir()
    (project_dir / "core" / "pyproject.toml").write_text("")
    (project_dir / "core" / "lines.txt").write_text("one\ntwo\nthree\n")
    (project_dir / "core" / "other.txt").write_text("a\nb\n")
    repository(project_dir)
    client, _pid, cid, run_id = start(make_client, project_dir, coder, lead=lead)
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    return client, cid, snap


def core_line(project_dir, n=1):
    return (project_dir / "core" / "lines.txt").read_text().split("\n")[n]


PART_CODER = [step(edit("two", "TWO-agent", path="core/lines.txt")), text("Done.")]


def test_a_parts_file_that_cannot_be_written_is_said_and_only_the_other_is_on_record(
    monkeypatch, make_client, wait_run, project_dir
):
    from app.agent import AgentRunner
    from app.agent.take_in_texts import TAKEN_PART

    real = AgentRunner._apply_file

    def one_fails(self, ctx, copy, ws, path, together):
        if path == "core/other.txt":
            raise PermissionError(13, "made-up: the file is open elsewhere")
        return real(self, ctx, copy, ws, path, together)

    monkeypatch.setattr(AgentRunner, "_apply_file", one_fails)
    coder = [
        step(edit("two", "TWO-agent", path="core/lines.txt")),
        step(edit("a", "A-agent", id="e2", path="core/other.txt")),
        text("done"),
    ]
    client, _cid, snap = part_run(
        make_client, project_dir, wait_run, [PART_SPAWN, take(id="t", said="ok"), text("in")], coder
    )
    answer = result_of(model_of(client), "t")
    assert answer.startswith(TAKEN_PART.split("{")[0]) and "lines.txt" in answer, answer
    assert "other.txt" in answer and "made-up: the file is open elsewhere" in answer
    assert core_line(project_dir) == "TWO-agent"
    assert (project_dir / "core" / "other.txt").read_text() == "a\nb\n"
    (merge,) = snap["merges"]
    assert merge["taken"]["by"] == "orchestrator" and merge["status"] == "kept"


def test_a_parts_card_partly_taken_by_the_user_is_stamped_only_with_what_take_in_brought(
    make_client, wait_run, project_dir
):
    coder = [
        step(edit("two", "TWO-agent", path="core/lines.txt")),
        step(edit("a", "A-agent", id="e2", path="core/other.txt")),
        text("done"),
    ]
    client, cid, snap = part_run(
        make_client, project_dir, wait_run, [PART_SPAWN, text("ready")], coder
    )
    (merge,) = snap["merges"]
    done = client.post(f"/api/merges/{merge['id']}/approve", json={"files": ["core/other.txt"]})
    assert done.status_code == 200, done.text
    model = model_of(client)
    model.by_agent["Lead"] += [take(id="t2"), text("in")]
    snap = again(client, cid, "the rest too", wait_run)
    assert result_of(model, "t2").startswith("TAKEN: ")
    (merge,) = snap["merges"]
    assert merge["status"] == "applied"
    pid = snap["conversation"]["project_id"]
    rows = client.get(f"/api/projects/{pid}/decisions").json()["rows"]
    (row,) = [one for one in rows if one["kind"] == "take_in"]
    assert row["what"].startswith("Took Coder's work into the project (1 file,"), row["what"]
    assert (
        row["undo_reason"] == "not committed: each change's own Revert under Changes takes it back"
    )
