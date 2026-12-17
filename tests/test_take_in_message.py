"""take_in's `message` (0.2.1, the owner, 18 Dec 2026: "add it"): the Orchestrator writes the
words a merge commit or a pull request goes in with - the user's own where they gave some. Its
first line is a pull request's title, the rest its body over the facts only KOLONİ knows; what gh's
card shows is what is sent. Masked and capped as the git tool's own words are. With none, KOLONİ's
title ends at a word, and its body says nothing of KOLONİ's own waiting. And what a live look found
beside it: the second card of a pull request in the chat (G77, `takeInCards.test.tsx`), a hold's
note that stayed (G73), its words (G72), and read_status after a discard (G76)."""

import pytest

from app.agent.take_in_texts import DISCARDED, PR_SHOWN
from app.git import pr_words
from app.llm import raw
from tests.conftest import scaled
from tests.test_chat_flow import text
from tests.test_dal_takim import github, on_branch, repo  # noqa: F401  (fixtures)
from tests.test_spawn import call, step
from tests.test_take_in_branch import finished
from tests.test_take_in_scenarios import LINES, edit, git, needs_git, repository, start
from tests.test_take_in_tool import LONG, model_of, result_of
from tests.test_take_in_way import approve_all, card, said_later

pytestmark = needs_git

TOLD = "Add slugify\n\nTurns a title into a URL slug.\nFixes nothing else."


def take(way, message=None, id="t"):
    args = {"agent": "Coder", "way": way, **({"message": message} if message is not None else {})}
    return step(call("take_in", args, id))


def last_message(project_dir):
    return git(project_dir, "log", "-1", "--format=%B")


# --- merge -----------------------------------------------------------------------------------


def test_a_merge_goes_in_with_the_orchestrators_message_exactly(make_client, wait_run, project_dir):
    client, cid, _snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    model_of(client).by_agent["Lead"] += [take("merge", TOLD), text("in")]
    snap = wait_run(client, cid, said_later(client, cid, "take it in"), timeout=LONG)
    assert result_of(model_of(client), "t").startswith("MERGED "), result_of(model_of(client), "t")
    assert last_message(project_dir) == TOLD
    # (the record: its card's commit step carries the words it went in with)
    assert card(snap)["commit"]["message"] == TOLD
    pid = client.get("/api/projects").json()[0]["id"]
    rows = client.get(f"/api/projects/{pid}/decisions").json()["rows"]
    (row,) = [r for r in rows if r["kind"] == "take_in"]
    assert row["what"].startswith("Took Coder's work into the project (1 file), titled ")
    assert '"Add slugify"' in row["what"], row["what"]


def test_a_secret_in_the_message_is_masked_as_the_git_tools_pull_request_words_are(
    make_client, wait_run, project_dir, monkeypatch
):
    token = "ghp_" + "A1" * 18  # (a token by its shape alone)
    known = "s3cr3t-in-koloni"  # (one KOLONİ knows: `raw.hidden`'s)
    monkeypatch.setattr(raw, "_known", lambda fresh=False: [known])
    client, cid, _snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    message = f"Use {token}\n\nand {known} too"
    model_of(client).by_agent["Lead"] += [take("merge", message), text("in")]
    wait_run(client, cid, said_later(client, cid, "take it in"), timeout=LONG)
    said = last_message(project_dir)
    assert said == f"Use {raw.HIDDEN}\n\nand {raw.HIDDEN} too", said


def test_a_message_loses_its_control_signs(make_client, wait_run, project_dir):
    """No NUL (it would fail git's argv after the squash is staged) and no bidi override."""
    client, cid, _snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    told = "Add\x00 slug\u202eify\r\n\nok\r\n"
    model_of(client).by_agent["Lead"] += [take("merge", told), text("in")]
    wait_run(client, cid, said_later(client, cid, "take it in"), timeout=LONG)
    assert last_message(project_dir) == "Add slugify\n\nok"
    assert git(project_dir, "diff", "--cached", "--name-only") == ""  # (nothing left staged)


def test_a_message_near_the_cap_goes_in_whole(make_client, wait_run, project_dir):
    from app.agent.git_tool_mixin import MESSAGE_MOST

    client, cid, _snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    big = "Big\n\n" + "x " * ((MESSAGE_MOST - 100) // 2)
    model_of(client).by_agent["Lead"] += [take("merge", big), text("in")]
    snap = wait_run(client, cid, said_later(client, cid, "take it in"), timeout=LONG)
    assert last_message(project_dir) == big.strip()
    assert card(snap)["commit"]["message"] == big.strip()


def test_an_over_long_message_is_refused_and_nothing_is_done(make_client, wait_run, project_dir):
    from app.agent.git_tool_mixin import MESSAGE_MOST, TITLE_MOST

    client, cid, _snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    head = git(project_dir, "rev-parse", "HEAD")
    long_title = "x" * (TITLE_MOST + 1) + "\n\nbody"
    lead = [take("merge", "m" * (MESSAGE_MOST + 1)), take("pull_request", long_title, "p")]
    model_of(client).by_agent["Lead"] += [*lead, text("no")]
    snap = wait_run(client, cid, said_later(client, cid, "take it in"), timeout=LONG)
    assert f"at most {MESSAGE_MOST}" in result_of(model_of(client), "t")
    assert f"at most {TITLE_MOST}" in result_of(model_of(client), "p")
    assert git(project_dir, "rev-parse", "HEAD") == head and card(snap)["status"] == "kept"


def test_a_discard_does_not_read_a_message(make_client, wait_run, project_dir):
    client, cid, _snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    model_of(client).by_agent["Lead"] += [take("discard", TOLD), text("left")]
    wait_run(client, cid, said_later(client, cid, "drop it"), timeout=LONG)
    assert result_of(model_of(client), "t").startswith(DISCARDED.split("{name}")[0])


def test_with_no_message_the_title_ends_at_a_word(make_client, wait_run, project_dir):
    task = (
        "The user has looked at truncate and wants it taken in. But main now has a change "
        "of its own there"
    )
    (project_dir / "lines.txt").write_bytes(LINES.encode())
    repository(project_dir)
    spawn = step(call("spawn_agent", {"role": "Coder", "task": task, "on_branch": "two"}, "s"))
    coder = [step(edit("two", "TWO-agent")), text("Done.")]
    client, _pid, cid, run_id = start(
        make_client, project_dir, coder, lead=[spawn, text("it waits")]
    )
    wait_run(client, cid, run_id, timeout=LONG)
    model_of(client).by_agent["Lead"] += [take("merge"), text("in")]
    wait_run(client, cid, said_later(client, cid, "take it in"), timeout=LONG)
    subject = last_message(project_dir).splitlines()[0]
    line = subject.removeprefix("Merge koloni/two: ")
    assert task.startswith(line) and task[len(line)] == " " and len(line) <= 72, subject


@pytest.mark.parametrize(
    ("line", "most", "cut"),
    [
        ("abc def ghi", 7, "abc def"),
        ("abc def ghi", 6, "abc"),
        ("abc def ", 7, "abc def"),
        ("abcdefgh", 4, "abcd"),  # (one word longer than the line: cut in it)
        ("short ", 72, "short"),
    ],
)
def test_a_line_is_cut_at_a_word_with_no_space_at_its_end(line, most, cut):
    assert pr_words.within(line, most) == cut


# --- pull request ----------------------------------------------------------------------------


def test_a_pull_request_goes_with_the_message_and_its_card_shows_what_is_sent(
    make_client,
    wait_run,
    repo,
    github,  # noqa: F811
):
    from tests.test_dal_takim import gh_calls, pushed_main
    from tests.test_take_in_way import wait_status
    from tests.turn_helpers import until

    _bare, log = github
    client, cid, run_id = on_branch(make_client, repo, [step(edit("two", "TWO-agent")), text("A")])
    wait_run(client, cid, run_id, timeout=LONG)
    pushed_main(repo)
    model_of(client).by_agent["Lead"] += [take("pull_request", TOLD), text("sent")]
    run_id = said_later(client, cid, "open a pull request for it")
    asked = wait_status(client, cid, "waiting_approval")["commands"][-1]
    client.post(f"/api/commands/{asked['id']}/approve", json={})

    def both():
        now = client.get(f"/api/conversations/{cid}").json()
        return now if len(now["commands"]) == 2 else None

    snap = until(both, "gh's card asked after the push's Run", scaled(20))
    push, gh = snap["commands"]
    # (G77: Run, the push waits for gh's answer - approved, not run; not "working")
    assert (push["status"], gh["status"]) == ("approved", "proposed"), (push, gh)
    assert (
        gh["command"].endswith(" characters, shown below)'")
        and "--title=Add slugify" in (gh["command"])
    )
    (take_in,) = [one for one in snap["tool_calls"] if one["name"] == "take_in"]
    shown = take_in["why_asked"]
    # (its card's own note under its line: why it is asked, then the words it sends)
    assert gh["danger"] in shown and shown != gh["danger"], (gh["danger"], shown)
    client.post(f"/api/commands/{gh['id']}/approve", json={})
    wait_run(client, cid, run_id, timeout=LONG)
    assert result_of(model_of(client), "t").startswith("PULL REQUEST ")
    (created,) = [one for one in gh_calls(log) if one[:2] == ["pr", "create"]]
    assert "--title=Add slugify" in created
    body = (log.parent / (log.name + ".body")).read_text(encoding="utf-8")
    assert shown.endswith(PR_SHOWN.format(title="Add slugify", body=body))  # (shown is sent)
    assert body.startswith("Turns a title into a URL slug.\nFixes nothing else.\n\nMade by")
    assert "(`Coder`) on the branch `koloni/fix`" in body and "### Changed files" in body
    assert "notes" not in body  # (the agent's report is not the body: the message is)
    snap = client.get(f"/api/conversations/{cid}").json()
    assert card(snap)["commit"]["message"] == "Add slugify"


def test_a_secret_in_a_pull_requests_message_goes_nowhere_it_is_shown_or_sent(
    make_client,
    wait_run,
    repo,
    github,  # noqa: F811
    monkeypatch,
):
    from tests.test_dal_takim import gh_calls, pushed_main

    token, known = "ghp_" + "B2" * 18, "s3cr3t-in-koloni"
    monkeypatch.setattr(raw, "_known", lambda fresh=False: [known])
    _bare, log = github
    client, cid, run_id = on_branch(make_client, repo, [step(edit("two", "TWO-agent")), text("A")])
    wait_run(client, cid, run_id, timeout=LONG)
    pushed_main(repo)
    told = f"Add {token}\n\nholds {known}"
    model_of(client).by_agent["Lead"] += [take("pull_request", told), text("sent")]
    snap, ran = approve_all(client, cid, said_later(client, cid, "a pull request"), wait_run)
    assert result_of(model_of(client), "t").startswith("PULL REQUEST ")
    (created,) = [one for one in gh_calls(log) if one[:2] == ["pr", "create"]]
    body = (log.parent / (log.name + ".body")).read_text(encoding="utf-8")
    (take_in,) = [one for one in snap["tool_calls"] if one["name"] == "take_in"]
    for where in (
        str(created),
        body,
        str(ran),
        take_in["why_asked"],
        card(snap)["commit"]["message"],
    ):
        assert token not in where and known not in where, where
    assert f"--title=Add {raw.HIDDEN}" in created and f"holds {raw.HIDDEN}" in body


def test_with_no_message_the_body_leaves_out_what_the_agent_said_of_its_waiting(
    make_client,
    wait_run,
    repo,
    github,  # noqa: F811
):
    from tests.test_dal_takim import pushed_main

    _bare, log = github
    report = (
        "## Done\nchanged two\n## Open work\nUser review before applying\n## Known problems\nnone"
    )
    client, cid, run_id = on_branch(
        make_client, repo, [step(edit("two", "TWO-agent")), text(report)]
    )
    wait_run(client, cid, run_id, timeout=LONG)
    pushed_main(repo)
    model_of(client).by_agent["Lead"] += [take("pull_request"), text("sent")]
    approve_all(client, cid, said_later(client, cid, "a pull request"), wait_run)
    body = (log.parent / (log.name + ".body")).read_text(encoding="utf-8")
    assert "Done: changed two\nKnown problems: none" in body, body
    assert "User review" not in body and "(`Coder`)" in body, body


def test_a_hold_said_before_is_gone_from_the_card_once_it_no_longer_holds(
    make_client,
    wait_run,
    repo,
    github,  # noqa: F811
):
    """G73 (live): "you have 1 commit not on origin yet" stayed on the card and in the API after
    the user pushed and the cards were asked. G72: its words say the reason and the way out
    first, "fetch" only where the model believes they are on origin already."""
    from tests.test_dal_takim import pushed_main
    from tests.test_take_in_way import wait_status

    client, cid, run_id = on_branch(make_client, repo, [step(edit("two", "TWO-agent")), text("A")])
    wait_run(client, cid, run_id, timeout=LONG)
    model_of(client).by_agent["Lead"] += [take("pull_request", id="p1"), text("waits")]
    snap = wait_run(client, cid, said_later(client, cid, "a pull request"), timeout=LONG)
    answer = result_of(model_of(client), "p1")
    # ("origin", not "GitHub": the push goes to a folder here - `pr_words.origin_name`)
    assert answer.startswith("WAITS: the user has 2 commits not on origin yet"), answer
    assert "they push them first, or open the pull request from its card" in answer
    assert "only if you believe they are on origin already, fetch" in answer
    assert "not on origin" in card(snap)["branch"]["note"]
    pushed_main(repo)
    model_of(client).by_agent["Lead"] += [take("pull_request", id="p2"), text("x")]
    run_id = said_later(client, cid, "now")
    snap = wait_status(client, cid, "waiting_approval")
    assert "not on origin" not in (card(snap)["branch"]["note"] or ""), card(snap)["branch"]
    client.post(f"/api/runs/{run_id}/cancel")
    wait_run(client, cid, run_id, timeout=LONG)


# --- read_status after a discard -------------------------------------------------------------


def test_read_status_lists_the_branch_a_discard_left(make_client, wait_run, project_dir):
    """G76 (live): after take_in's discard it said "Open koloni/ branches on record: none"."""
    from app.toolbox import status_now

    client, cid, _snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    model_of(client).by_agent["Lead"] += [take("discard"), text("left")]
    wait_run(client, cid, said_later(client, cid, "drop it"), timeout=LONG)
    pid = client.get("/api/projects").json()[0]["id"]
    with client.app.state.session_factory() as session:
        said = status_now.answer(session, pid)
    assert "Open koloni/ branches on record (1):" in said, said
    assert '- "koloni/two" - discarded, left in git - chat ' in said, said
