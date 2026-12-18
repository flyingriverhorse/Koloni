"""take_in's `message` (0.2.1, the owner, 18 Dec 2026: "add it"): the Orchestrator writes the
words a merge commit or a pull request goes in with - the user's own where they gave some. Its
first line is a pull request's title, the rest its body under the facts only KOLONİ knows; what
gh's card shows is what is sent. Masked (known secrets, and any by its shape) and capped as the git
tool's own words are capped. With none, KOLONİ's
title ends at a word, and its body says nothing of KOLONİ's own waiting. And what a live look found
beside it: the second card of a pull request in the chat (G77, `takeInCards.test.tsx`), a hold's
note that stayed (G73), its words (G72), and read_status after a discard (G76)."""

import pytest

from app.agent import PR_FETCHED_NOTE, PR_UNPUSHED
from app.agent.take_in_texts import DISCARDED, PR_SHOWN
from app.git import pr_words
from app.llm import raw
from app.shell.cards import PR_SHOWN_HEAD
from tests.conftest import scaled
from tests.test_chat_flow import text
from tests.test_dal_takim import github, on_branch, repo  # noqa: F401  (fixtures)
from tests.test_spawn import call, step
from tests.test_take_in_branch import finished
from tests.test_take_in_scenarios import LINES, edit, git, needs_git, repository, start
from tests.test_take_in_tool import LONG, model_of, result_of
from tests.test_take_in_way import (  # noqa: F401  (a fixture)
    approve_all,
    card,
    push_said,
    said_later,
)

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
    github,  # noqa: F811,
    push_said,
):
    from tests.test_dal_takim import gh_calls, pushed_main

    _bare, log = github
    client, cid, run_id = on_branch(make_client, repo, [step(edit("two", "TWO-agent")), text("A")])
    wait_run(client, cid, run_id, timeout=LONG)
    pushed_main(repo)
    model_of(client).by_agent["Lead"] += [take("pull_request", TOLD), text("sent")]
    run_id = said_later(client, cid, "open a pull request for it")
    snap = wait_run(client, cid, run_id, timeout=LONG)  # (0.2.1: one answer of the push question)
    push, gh = snap["commands"]
    assert push["danger"].startswith("It sends work off this machine (git push"), push
    assert (
        gh["command"].endswith(" characters, shown below)'")
        and "--title=Add slugify" in (gh["command"])
    )
    (take_in,) = [one for one in snap["tool_calls"] if one["name"] == "take_in"]
    shown = take_in["why_asked"]
    # (S3: gh's row says it once - KOLONİ's line, then the words it sends; G84: one call, two
    # rows - the push keeps its own reason)
    assert gh["danger"] == shown and shown.startswith(PR_SHOWN_HEAD + "\nAdd slugify\n"), shown
    assert result_of(model_of(client), "t").startswith("PULL REQUEST ")
    (created,) = [one for one in gh_calls(log) if one[:2] == ["pr", "create"]]
    assert "--title=Add slugify" in created
    body = (log.parent / (log.name + ".body")).read_text(encoding="utf-8")
    assert shown == PR_SHOWN.format(title="Add slugify", body=body)  # (shown is sent)
    # (D2: KOLONİ's facts first, the Orchestrator's words under them)
    assert body.startswith("Made by") and body.endswith(
        "```\n\nTurns a title into a URL slug.\nFixes nothing else.\n"
    ), body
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
    push_said,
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
    github,  # noqa: F811,
    push_said,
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
    github,  # noqa: F811,
    push_said,
):
    """G73 (live): "you have 1 commit not on origin yet" stayed on the card and in the API after
    the user pushed and the cards were asked. G72: its words say the reason, "fetch" only where
    the user says they are on origin already, and the way out last."""
    from tests.test_dal_takim import pushed_main

    client, cid, run_id = on_branch(make_client, repo, [step(edit("two", "TWO-agent")), text("A")])
    wait_run(client, cid, run_id, timeout=LONG)
    model_of(client).by_agent["Lead"] += [take("pull_request", id="p1"), text("waits")]
    snap = wait_run(client, cid, said_later(client, cid, "a pull request"), timeout=LONG)
    answer = result_of(model_of(client), "p1")
    # ("origin", not "GitHub": the push goes to a folder here - `pr_words.origin_name`)
    assert answer.startswith("WAITS: the user has 2 commits not on origin yet"), answer
    assert "only if you judge that fetch may be old, fetch" in answer
    assert "Else the user can push them first, or press Open pull request on its card" in answer
    # (S1: the card says it in the user's words - take_in is told it in its own)
    assert card(snap)["branch"]["note"] == (
        PR_UNPUSHED.format(commits="2 commits", where="origin") + PR_FETCHED_NOTE
    )
    pushed_main(repo)
    model_of(client).by_agent["Lead"] += [take("pull_request", id="p2"), text("x")]
    push_said["hold"].set()  # (held while the push question is asked: the card as it is then)
    run_id = said_later(client, cid, "now")
    assert push_said["entered"].wait(scaled(30)), "the push question was never asked"
    snap = client.get(f"/api/conversations/{cid}").json()
    assert "not on origin" not in (card(snap)["branch"]["note"] or ""), card(snap)["branch"]
    push_said["hold"].clear()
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


# --- the review's round (k-take-in-mesaj) ----------------------------------------------------


def test_a_merge_message_of_16000_quotes_goes_in_whole(make_client, wait_run, project_dir):
    """M1: given to git as `-m`, each `"` went as `\\"` on Windows' command line, which a message
    under the cap overran - after the squash was staged. From a file, it goes in as written."""
    client, cid, _snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    message = "T\n\n" + '"' * 16390
    model_of(client).by_agent["Lead"] += [take("merge", message), text("in")]
    wait_run(client, cid, said_later(client, cid, "take it in"), timeout=LONG)
    assert result_of(model_of(client), "t").startswith("MERGED "), result_of(model_of(client), "t")
    assert last_message(project_dir) == message
    assert git(project_dir, "diff", "--cached", "--name-only") == ""


@pytest.mark.parametrize("by", ["take_in", "button"])
def test_a_token_by_its_shape_is_masked_where_the_card_shows_it_and_where_it_is_sent(
    make_client,
    wait_run,
    repo,
    github,  # noqa: F811
    by,
    push_said,
):
    """M2: the agent's notes and a file's name were masked of known secrets alone: a token by
    its shape showed on gh's card and - by the card's own Open pull request - went up."""
    from tests.test_claim_scenarios import write
    from tests.test_dal_takim import PR, pushed_main

    _bare, log = github
    token = "ghp_" + "C3" * 18
    report = f"## Done\nset GITHUB_TOKEN={token} in ci.yml\n## Known problems\nnone"
    coder = [step(edit("two", "TWO-agent"), write(f"{token}.txt", "x\n", "w")), text(report)]
    client, cid, run_id = on_branch(make_client, repo, coder)
    wait_run(client, cid, run_id, timeout=LONG)
    pushed_main(repo)
    if by == "button":
        (merge,) = client.get(f"/api/conversations/{cid}").json()["merges"]
        went = client.post(f"/api/merges/{merge['id']}/approve", json=PR)
        assert went.status_code == 200, went.text
        shown = None
    else:
        model_of(client).by_agent["Lead"] += [take("pull_request"), text("sent")]
        snap, _ran = approve_all(client, cid, said_later(client, cid, "a pull request"), wait_run)
        assert result_of(model_of(client), "t").startswith("PULL REQUEST ")
        (call_,) = [one for one in snap["tool_calls"] if one["name"] == "take_in"]
        shown = call_["why_asked"]
    body = (log.parent / (log.name + ".body")).read_text(encoding="utf-8")
    assert token not in body and f"GITHUB_TOKEN={raw.HIDDEN}" in body, body
    assert f"{raw.HIDDEN}.txt (A)" in body, body
    if shown is not None:
        assert shown == PR_SHOWN.format(title="fix two", body=body)  # (shown is sent)


def _gh_fails_once(tmp_path, monkeypatch):
    once = tmp_path / "fail-once"
    once.write_text("x")
    monkeypatch.setenv("FAKE_GH_FAIL_ONCE", str(once))


def test_a_retry_with_another_message_titles_only_the_pull_request(
    make_client,
    wait_run,
    repo,
    github,  # noqa: F811
    tmp_path,
    monkeypatch,
    push_said,
):
    """D3: the push went with the first title and gh failed; the next call's new message titles
    the pull request - the commit on origin keeps the first, and the answer said so."""
    from app.agent.take_in_texts import PUSHED_ONLY
    from tests.test_dal_takim import pushed_main
    from tests.test_dal_takim import run as in_git

    bare, _log = github
    _gh_fails_once(tmp_path, monkeypatch)
    client, cid, run_id = on_branch(make_client, repo, [step(edit("two", "TWO-agent")), text("A")])
    wait_run(client, cid, run_id, timeout=LONG)
    pushed_main(repo)
    model_of(client).by_agent["Lead"] += [take("pull_request", "First\n\nb", "p1"), text("half")]
    approve_all(client, cid, said_later(client, cid, "a pull request"), wait_run)
    first = result_of(model_of(client), "p1")
    assert PUSHED_ONLY.split("({why})")[1] in first, first
    model_of(client).by_agent["Lead"] += [take("pull_request", "Second\n\nb", "p2"), text("in")]
    snap, _ran = approve_all(client, cid, said_later(client, cid, "again"), wait_run)
    assert result_of(model_of(client), "p2").startswith("PULL REQUEST ")
    assert in_git(bare, "log", "-1", "--format=%s", "koloni/fix") == "First"
    assert card(snap)["commit"]["message"] == "Second"  # (the pull request's title)


def test_a_pushed_note_stays_while_a_retrys_card_waits_and_after_it_is_turned_down(
    make_client,
    wait_run,
    repo,
    github,  # noqa: F811
    tmp_path,
    monkeypatch,
    push_said,
):
    """S2: the push went, gh failed - its card's note says so; the next take_in's look found no
    hold, and the note was gone while origin still held the branch with no pull request. (0.2.1:
    the retry is refused by the push question's no - the note stays.)"""
    from app.agent.judge_mixin import PUSH_NO_SENTENCE, Asked
    from tests.test_dal_takim import pushed_main

    _gh_fails_once(tmp_path, monkeypatch)
    client, cid, run_id = on_branch(make_client, repo, [step(edit("two", "TWO-agent")), text("A")])
    wait_run(client, cid, run_id, timeout=LONG)
    pushed_main(repo)
    model_of(client).by_agent["Lead"] += [take("pull_request", "First\n\nb", "p1"), text("half")]
    snap, _ran = approve_all(client, cid, said_later(client, cid, "a pull request"), wait_run)
    pushed = card(snap)["branch"]["note"]
    assert pushed and pushed.startswith("no pull request was opened: "), pushed
    model_of(client).by_agent["Lead"] += [take("pull_request", "Second\n\nb", "p2"), text("x")]
    push_said["hold"].set()
    push_said["answer"] = Asked(no=PUSH_NO_SENTENCE)
    run_id = said_later(client, cid, "again")
    assert push_said["entered"].wait(scaled(30)), "the push question was never asked"
    assert card(client.get(f"/api/conversations/{cid}").json())["branch"]["note"] == pushed
    push_said["hold"].clear()
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert card(snap)["branch"]["note"] == pushed
    assert result_of(model_of(client), "p2").startswith("WAITS: "), result_of(
        model_of(client), "p2"
    )


def test_a_body_near_the_cap_is_shown_whole_on_gh_s_card(
    make_client,
    wait_run,
    repo,
    github,  # noqa: F811,
    push_said,
):
    from app.agent.git_tool_mixin import MESSAGE_MOST
    from tests.test_dal_takim import pushed_main

    _bare, log = github
    client, cid, run_id = on_branch(make_client, repo, [step(edit("two", "TWO-agent")), text("A")])
    wait_run(client, cid, run_id, timeout=LONG)
    pushed_main(repo)
    told = "Big\n\n" + "y " * ((MESSAGE_MOST - 100) // 2)
    model_of(client).by_agent["Lead"] += [take("pull_request", told), text("sent")]
    snap, _ran = approve_all(client, cid, said_later(client, cid, "a pull request"), wait_run)
    body = (log.parent / (log.name + ".body")).read_text(encoding="utf-8")
    (call_,) = [one for one in snap["tool_calls"] if one["name"] == "take_in"]
    assert call_["why_asked"] == PR_SHOWN.format(title="Big", body=body)
    assert body.endswith(told.removeprefix("Big\n\n").strip() + "\n")


def test_a_discard_reads_no_message_not_even_its_type(make_client, wait_run, project_dir):
    """N1: a discard does not read its message: one that is no text is not refused."""
    client, cid, _snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    model_of(client).by_agent["Lead"] += [take("discard", 123), text("left")]
    wait_run(client, cid, said_later(client, cid, "drop it"), timeout=LONG)
    assert result_of(model_of(client), "t").startswith(DISCARDED.split("{name}")[0])


def test_an_empty_name_in_code_is_no_bare_ticks():
    assert pr_words.fenced("", inline=True) == "" and pr_words.fenced("Coder", inline=True) == (
        "`Coder`"
    )


def test_the_page_knows_gh_s_card_by_the_servers_own_words():
    """D1: the page shows what follows `PR_SHOWN_HEAD` quoted, apart from KOLONİ's line."""
    from pathlib import Path

    page = Path(__file__).parent.parent / "frontend/src/commands/CommandRow.tsx"
    assert f"export const PR_SAYS = '{PR_SHOWN_HEAD}'" in page.read_text(encoding="utf-8")


def test_a_pushed_note_comes_back_once_a_later_hold_no_longer_holds(
    make_client,
    wait_run,
    repo,
    github,  # noqa: F811
    tmp_path,
    monkeypatch,
    push_said,
):
    """S2, round 2: the push went and gh failed (its note says so); the user commits what origin
    lacks - the next take_in waits on that hold, its note in their words; they push - the next
    passes its look, and the old hold is gone from the card once the pull request went."""
    from tests.test_dal_takim import pushed_main

    _gh_fails_once(tmp_path, monkeypatch)
    client, cid, run_id = on_branch(make_client, repo, [step(edit("two", "TWO-agent")), text("A")])
    wait_run(client, cid, run_id, timeout=LONG)
    pushed_main(repo)
    model_of(client).by_agent["Lead"] += [take("pull_request", "First\n\nb", "p1"), text("half")]
    snap, _ran = approve_all(client, cid, said_later(client, cid, "a pull request"), wait_run)
    pushed = card(snap)["branch"]["note"]
    assert pushed and pushed.startswith("no pull request was opened: "), pushed
    (repo / "mine.txt").write_text("the user's\n")
    git(repo, "add", "mine.txt")
    git(repo, "commit", "-qm", "the user's own")
    model_of(client).by_agent["Lead"] += [take("pull_request", id="p2"), text("waits")]
    snap = wait_run(client, cid, said_later(client, cid, "again"), timeout=LONG)
    assert result_of(model_of(client), "p2").startswith("WAITS: the user has 1 commit not on")
    held = card(snap)["branch"]["note"]
    assert held.startswith("you have 1 commit not on origin yet"), held
    pushed_main(repo)
    model_of(client).by_agent["Lead"] += [take("pull_request", id="p3"), text("x")]
    snap = wait_run(client, cid, said_later(client, cid, "now"), timeout=LONG)
    # (0.2.1: no card waits between - the old hold is gone from the card once the step went)
    assert result_of(model_of(client), "p3").startswith("PULL REQUEST ")
    assert "not on origin" not in (card(snap)["branch"]["note"] or ""), card(snap)["branch"]


def test_with_web_off_turning_down_gh_s_card_closes_the_push_ran_before_it_as_not_run(
    make_client,
    wait_run,
    repo,
    github,  # noqa: F811
):
    """With Web off (Tools page) both rows are still cards at every level: Run on the push, then
    no to gh's card - nothing goes to origin, the push's row says it was not run (`NOT_SENT`), and
    a second Run of that push is refused."""
    from app.agent.take_in_ways import NOT_SENT
    from tests.test_agent_writes import wait_status
    from tests.test_dal_takim import gh_calls, pushed_main
    from tests.test_dal_takim import run as in_git
    from tests.turn_helpers import until

    bare, log = github
    client, cid, run_id = on_branch(make_client, repo, [step(edit("two", "TWO-agent")), text("A")])
    wait_run(client, cid, run_id, timeout=LONG)
    pushed_main(repo)
    assert client.put("/api/builtin-tools/http_request", json={"on": False}).status_code == 200
    model_of(client).by_agent["Lead"] += [take("pull_request", TOLD), text("x")]
    run_id = said_later(client, cid, "a pull request")
    asked = wait_status(client, cid, "waiting_approval")["commands"][-1]
    client.post(f"/api/commands/{asked['id']}/approve", json={})

    def both():
        now = client.get(f"/api/conversations/{cid}").json()
        return now if len(now["commands"]) == 2 else None

    push, gh = until(both, "gh's card asked after the push's Run", scaled(20))["commands"]
    assert client.post(f"/api/commands/{push['id']}/approve", json={}).status_code == 409
    client.post(f"/api/commands/{gh['id']}/reject", json={})
    snap = wait_run(client, cid, run_id, timeout=LONG)
    rows = {one["id"]: one for one in snap["commands"]}
    assert (rows[push["id"]]["status"], rows[push["id"]]["exit_code"]) == ("exited", 1)
    assert rows[push["id"]]["output"] == NOT_SENT and rows[gh["id"]]["status"] == "rejected"
    assert in_git(bare, "branch", "--list") == "main" and gh_calls(log) == []
    assert card(snap)["status"] == "kept"
