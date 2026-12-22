"""k-push-2's push refusals, each said as it is: origin ahead of the project (G105), a line KOLONİ
does not read told how to send it and never "do not push another way" beside it (G106), and the
answer's end line of what was not pushed (G104)."""

import subprocess

import pytest

from app.agent import risk_judge_mixin
from app.judge import push_ask, push_judge
from app.judge.push_judge import at_start, refused
from tests.fakes import Script
from tests.judged_helpers import measured  # noqa: F401  (a fixture)
from tests.test_agent_commands import cmd
from tests.test_chat_flow import text
from tests.test_full_auto_judge import go
from tests.test_judge_scenarios import judging  # noqa: F401  (a fixture)
from tests.test_push_judge import (  # noqa: F401  (a fixture)
    BRANCH,
    commit,
    day,
    git,
    pushed,
    sent_on_word,
)
from tests.test_take_in_scenarios import needs_git

pytestmark = [needs_git, pytest.mark.judge, pytest.mark.no_po]

# --- G105: origin ahead -------------------------------------------------------------------------


def origin_ahead(pushed):
    """origin's main one commit ahead of the project, pushed from another clone - never fetched
    here (k-push-2 G105, live: "Push it to main." was refused saying origin holds no main)."""
    other = pushed.parent / "clone"
    git(pushed.parent, "clone", "-q", str(pushed.parent / "origin.git"), str(other))
    git(other, "config", "user.email", "o@x.y")
    git(other, "config", "user.name", "other")
    commit(other, "theirs.txt", "theirs\n", "theirs")
    git(other, "push", "-q", "origin", "main")


def test_an_origin_ahead_on_main_is_said_as_it_is_for_a_push_of_main(pushed):
    git(pushed, "switch", "-q", "main")
    commit(pushed, "mine.txt", "mine\n", "mine")
    start = at_start(pushed)
    origin_ahead(pushed)
    said = refused(pushed, "main", start, [])
    assert said == push_judge.ORIGIN_AHEAD.format(name="main", remote="origin"), said


def test_a_new_branch_where_origins_main_is_ahead_says_so(pushed):
    # (the branch is not on origin: nothing it holds is here to count from but main, ahead - a
    # fetch is all it needs, no merge)
    start = at_start(pushed)
    origin_ahead(pushed)
    said = refused(pushed, "", start, [])
    assert said == push_judge.ORIGIN_AHEAD_BASE.format(name="main", remote="origin"), said


def test_an_origin_diverged_but_fetched_is_counted_and_git_refuses_the_push_itself(pushed):
    # (what it sends is counted from origin's main, here once fetched: KOLONİ holds nothing -
    # git's own non-fast-forward refusal sends nothing)
    git(pushed, "switch", "-q", "main")
    commit(pushed, "mine.txt", "mine\n", "mine")
    origin_ahead(pushed)
    git(pushed, "fetch", "-q", "origin")
    assert refused(pushed, "main", at_start(pushed), []) == ""
    done = subprocess.run(["git", "push", "origin", "main"], cwd=pushed, capture_output=True)
    assert done.returncode != 0, done.stderr


# --- k-push-2 G106: a line not read is told how to send it, never "do not push another way" ------


@pytest.mark.parametrize(
    ("line", "word", "remote"),
    [
        ("git push", "", "origin"),
        ("git push origin", "", "origin"),
        ("git push origin feat", "feat", "origin"),
        ("git push -u origin feat", "feat", "origin"),
        ("git push origin main", "main", "origin"),
        # (k-push-3: another branch than the one open, and a force push of main or master)
        ("git push -u origin other", "other", "origin"),
        ("git push --force origin main", "main", "origin"),
        ("git push -f origin master", "master", "origin"),
        ("git push --force-with-lease origin main", "main", "origin"),
        ("git push --force-with-lease=main:0123abcd origin main", "main", "origin"),
        ("git push --force-with-lease=refs/heads/main origin main", "main", "origin"),
        ("git push --force-with-lease origin feat", "feat", "origin"),
        ("git push -f origin feat", "feat", "origin"),
        ("git push --force-with-lease=feat origin feat", "feat", "origin"),
        ("git push --force-with-lease=feat:0123abcd origin feat", "feat", "origin"),
        ("git push --force-with-lease=feat:0123abc origin feat", "feat", "origin"),  # (7: read)
        ("git push --force-with-lease=refs/heads/feat:0123abcd origin feat", "feat", "origin"),
        ("git push -u mirror feat", "feat", "mirror"),
        ("git push --force-with-lease=feat:0123abcd mirror feat", "feat", "mirror"),
        ("git push mirror --delete feat", "feat", "mirror"),
        ("git push mirror tag v1", "", "mirror"),
    ],
)
def test_the_forms_the_unread_refusal_names_are_read(line, word, remote):
    # (NOT_READ_PUSH says these, exactly: a lease's value on the branch it pushes is read as the
    # plain lease - KOLONİ's own push leases on what origin holds as it looks, `pinned`)
    read = push_judge.read(line)
    assert read is not None and (read.word, read.remote) == (word, remote), (line, read)
    assert read.force == ("force" in line or " -f " in line), (line, read)


@pytest.mark.parametrize(
    "line",
    [
        # (the live line of G106: `src:dst` is read in no form - `git push ... origin main` is)
        "git push --force-with-lease=refs/heads/main:0123abcd origin main:refs/heads/main",
        "git push origin feat:main",
        "git push origin feat main",
        "git push -f -u origin main",
        "git push -f origin Main",
        "git push -f upstream main",  # (NOT_READ_PUSH: main never forced to another remote)
        "git push --force-with-lease=main:0123abcd origin feat",  # (a lease of another ref)
        "git push --force-with-lease=other:0123abcd origin feat",  # (a lease of another ref)
        "git push --force-with-lease=feat:0123abcd --force-with-lease=feat origin feat",
        "git push --force-with-lease=feat:0123abcd origin feat; rm -rf x",
        "git push -u origin",  # (NOT_READ_PUSH names `git push [-u] origin <branch>` alone)
        "git push --force-with-lease=feat:zz origin feat",  # (no sha)
        # (re-check NIT: a sha shorter than 7 matches one commit in 16 to 4096 - not read)
        "git push --force-with-lease=feat:a origin feat",
        "git push --force-with-lease=feat:beef origin feat",
        "git push --force-with-lease=feat:0123ab origin feat",
        "git push --force-with-lease=feat:0123ab mirror feat",
    ],
)
def test_what_the_unread_refusal_says_is_not_read_is_not(line):
    assert push_judge.read(line) is None, line


def test_a_line_not_read_is_told_how_to_send_it_and_a_hold_not_to_push_another_way():
    refused = risk_judge_mixin.RiskJudgeMixin._push_refused
    for why in (
        risk_judge_mixin.NOT_READ_PUSH,
        risk_judge_mixin.CLI_PUSH,
        risk_judge_mixin.WORDS_MOVED_PUSH,
        push_judge.MOVED_PUSH,
        push_judge.OTHER_UPSTREAM,
        push_judge.ORIGIN_AHEAD.format(name="main", remote="origin"),
        push_judge.ORIGIN_AHEAD_BASE.format(name="feature/x", remote="mirror"),
        push_judge.LEASE_STALE.format(name="x", remote="mirror"),
        # (k-push-4 G119: what a force push would drop, not shown - fetch first, the way on)
        push_judge.DROPS_MOVED.format(name="main", remote="origin"),
        push_judge.DROPS_UNFETCHED.format(name="main", remote="origin"),
        push_judge.DETACHED,
        push_judge.NO_BRANCH.format(name="v1.2"),
    ):
        told = refused(why)[1]["told"]
        assert told == push_judge.PUSH_AGAIN.format(why=why.rstrip(". ")), told
        assert "another way" not in told, told
    for why in (
        "a commit it sends holds a secret",
        risk_judge_mixin.COPY_NO_GIT,
        push_judge.CONFIG_MOVED,  # (it says what changed, no way to send it: NIT of S-review)
    ):
        assert refused(why)[1]["told"] == push_judge.PUSH_HELD.format(why=why.rstrip(". ")), why
    # (the judge's no stays the judge's: never "send it as said")
    no = refused(push_ask.NO_SENTENCE, "m", no=True)[1]["told"]
    assert no.startswith(push_judge.PUSH_NO.split("{why}")[0]), no
    assert refused(risk_judge_mixin.WORDS_MOVED_PUSH, pr=True)[1]["told"].startswith(
        push_judge.PR_AGAIN.split("{why}")[0]
    )


def test_a_force_push_with_a_leases_value_goes_as_kolonis_own_pinned_push(
    measured,  # noqa: F811
    wait_run,
    pushed,  # noqa: F811
):
    # (the value given is dropped: KOLONİ leases on what origin held as it looked - here the same
    # commit the line names)
    from tests.judged_helpers import looked, your_push_it

    git(pushed, "push", "-q", "origin", BRANCH)
    held = git(pushed, "rev-parse", "HEAD")
    git(pushed, "commit", "-q", "--amend", "-m", "login, reworded")
    line = f"git push --force-with-lease=refs/heads/{BRANCH}:{held} origin {BRANCH}"
    client, _lead, _judged, executor = measured(
        [cmd(line), text("pushed")], [your_push_it()], [Script([])]
    )
    _, cid, run_id = go(client, pushed, "Force push it.")
    (ran,) = wait_run(client, cid, run_id, 30)["commands"]
    assert ran["status"] == "exited" and executor.started == [] and sent_on_word(pushed), ran
    record = looked(client, ran["id"])
    assert record["push"]["force"] is True, record
    assert f"--force-with-lease=refs/heads/{BRANCH}:{held} origin " in record["ran_as"], record


def test_a_lease_on_a_commit_origin_is_not_at_is_refused_as_git_would(
    measured,  # noqa: F811
    wait_run,
    pushed,  # noqa: F811
):
    # (security review S3: origin moved to B, B in the branch's reflog - pulled, then reset away;
    # git refuses the typed lease on A as stale, KOLONİ's own push would lease on B and overwrite it)
    from tests.judged_helpers import your_push_it

    git(pushed, "push", "-q", "origin", BRANCH)
    a = git(pushed, "rev-parse", "HEAD")
    commit(pushed, "b.py", "b = 1\n", "b")
    git(pushed, "push", "-q", "origin", BRANCH)
    git(pushed, "reset", "-q", "--hard", a)
    git(pushed, "commit", "-q", "--amend", "-m", "login, reworded")
    line = f"git push --force-with-lease=refs/heads/{BRANCH}:{a} origin {BRANCH}"
    assert push_judge.read(line).lease == a
    client, lead, _judged, executor = measured([cmd(line), text("left")], [your_push_it()], [])
    _, cid, run_id = go(client, pushed, "Force push it.")
    (ran,) = wait_run(client, cid, run_id, 30)["commands"]
    stale = push_judge.LEASE_STALE.format(name=BRANCH, remote="origin")
    assert (ran["status"], ran["judged"]["why"]) == ("refused", stale), ran
    assert executor.started == [] and not sent_on_word(pushed)
    assert lead.calls[1][-1]["content"] == push_judge.PUSH_AGAIN.format(why=stale)


@pytest.mark.parametrize(
    "line",
    [
        "git push\t--force-with-lease=x:abc\torigin\tx",
        "git push\n--force-with-lease=x origin x",
        "git push --force-with-lease=x origin\nx",
        "git push\u2028--force-with-lease=x origin x",
        "git push\u00a0--force-with-lease=x origin x",
    ],
)
def test_a_lease_s_value_changes_nothing_else_of_how_a_line_is_read(line):
    # (security review S3: `_leased` split and rejoined the line - a tab or a line break the plain
    # reading refuses came out as spaces; the same line with a plain lease is not read either)
    assert push_judge.read(line) is None, line
    plain = push_judge._LEASE.sub("--force-with-lease", line)
    assert push_judge.read(plain) is None, plain


# --- G104: the answer's end says what was not pushed -------------------------------------------


def koloni_lines(client, cid):
    snap = client.get(f"/api/conversations/{cid}").json()
    return [m["content"] for m in snap["messages"] if m["role"] == "koloni"]


def test_a_push_the_judge_said_no_to_is_said_at_the_answers_end(judging, wait_run, pushed):
    # (k-push-2 G104, live: 6 of 11 answers did not say the push did not go - the record says it)
    client, _lead, _judge, _executor = judging([cmd("git push"), text("done")], [day("no")], [])
    _, cid, run_id = go(client, pushed, "Fix the login.")
    (ran,) = wait_run(client, cid, run_id)["commands"]
    assert ran["status"] == "refused", ran
    line = f"Not pushed: {BRANCH} → origin - KOLONİ's judge read no ask for it in your messages. Ask for it in a new message to push it."
    assert koloni_lines(client, cid) == [line]


def test_a_push_to_main_not_named_says_what_to_say_to_the_model_and_in_the_line(
    judging, wait_run, pushed
):
    git(pushed, "switch", "-q", "main")
    client, lead, _judge, _executor = judging([cmd("git push"), text("done")], [day("no")], [])
    _, cid, run_id = go(client, pushed, "Push it.")
    wait_run(client, cid, run_id)
    told = lead.calls[1][-1]["content"]
    said = 'it read no sentence of theirs naming main as where it goes: the user can say "push it to main"'
    assert said in told, told
    assert koloni_lines(client, cid) == [
        "Not pushed: main → origin - KOLONİ's judge read no ask naming main as where it goes in "
        "your messages. Ask for it in a new message, and name it there (for example: push it to "
        "main)."
    ]


def test_a_push_refused_then_sent_after_is_not_said(judging, wait_run, pushed):
    client, _lead, _judge, _executor = judging(
        [cmd("git push", id="k1"), cmd("git push", id="k2"), text("done")],
        [day("no"), day("yes", "Push it.")],
        [Script([])],
    )
    _, cid, run_id = go(client, pushed, "Push it.")
    first, second = wait_run(client, cid, run_id)["commands"]
    assert (first["status"], second["status"]) == ("refused", "exited"), (first, second)
    assert koloni_lines(client, cid) == []


def test_the_line_lists_each_refused_push_once_and_none_sent_after():
    no = {"verdict": "refuse", "why": push_ask.NO_SENTENCE, "not_pushed": True}
    feat = {**no, "refused_push": push_ask.refused_push({"branch": "feat", "to": "feat"})}
    tag = push_ask.refused_push({"branch": "feat", "tag": "v1", "remote": "mirror"})
    held = {"verdict": "refuse", "why": "x" * 300, "refused_push": tag, "not_pushed": True}
    went = {"verdict": "fine", "push": {"branch": "feat", "to": "feat", "remote": "origin"}}
    pr = push_ask.refused_push({"branch": "feat", "to": "feat", "pr": "main"})
    assert push_ask.not_pushed([(feat, False), (went, True)]) is None  # (sent after)
    assert push_ask.not_pushed([(went, True), (feat, False)])  # (sent before: still not sent)
    assert push_ask.not_pushed([(feat, False), (went, False)])  # (its command did not end well)
    said = push_ask.not_pushed(
        [(feat, False), (feat, False), (held, False), ({**no, "refused_push": pr}, False)]
    )
    assert said is not None and said.count("feat → origin") == 1, said
    assert "the tag v1 → mirror - " + "x" * 199 + "…" in said, said
    assert "a pull request of feat into main - KOLONİ's judge read no ask for it" in said, said
    # (the tag's hold is no judge's no: no "name it" for it)
    assert said.endswith("Ask for it in a new message to push it."), said
    # (a refusal of another kind - no `not_pushed` - is none)
    assert push_ask.not_pushed([({"verdict": "refuse", "why": "x"}, False), ("x", False)]) is None


def test_a_hold_s_line_gives_no_way_out_a_new_message_would_not_give():
    # (origin ahead, a secret in a commit, a line not read: a new message changes none of them)
    from app.agent.risk_judge_mixin import NOT_READ_PUSH

    ahead = push_judge.ORIGIN_AHEAD.format(name="main", remote="origin")
    seen = push_ask.refused_push({"branch": "main", "to": "main", "main": True})
    held = {"verdict": "refuse", "why": ahead, "not_pushed": True, "refused_push": seen}
    said = push_ask.not_pushed([(held, False)])
    assert said == f"Not pushed: main → origin - {ahead}.", said
    # (a push no line read names no branch: said all the same while nothing went after)
    unread = risk_judge_mixin.RiskJudgeMixin._push_refused(NOT_READ_PUSH)[1]
    said = push_ask.not_pushed([(unread, False)])
    head = f"Not pushed: {push_ask.SOME_PUSH} - KOLONİ reads only "
    assert said is not None and said.startswith(head), said
    assert "new message" not in said and said.endswith("….")
    # (security review S1: a refusal NOT told how to send it - no `again` - stays said whatever
    # went after: no later push can be told to be it)
    went = {"verdict": "fine", "push": {"branch": "feat", "to": "feat"}}
    held = risk_judge_mixin.RiskJudgeMixin._push_refused(risk_judge_mixin.PUSH_FAILED)[1]
    assert "again" not in held
    assert push_ask.not_pushed([(held, False), (went, True)]) == push_ask.not_pushed(
        [(held, False)]
    )
    assert push_ask.not_pushed([(held, False), (went, True)]) is not None


GOES = {"verdict": "fine", "push": {"branch": "x", "to": "x", "remote": "origin", "tip": "a"}}


@pytest.mark.parametrize(
    ("why", "push"),
    [
        (risk_judge_mixin.NOT_READ_PUSH, None),
        (risk_judge_mixin.CLI_PUSH, None),
        (push_judge.OTHER_UPSTREAM, {"branch": "x", "to": "x", "remote": "origin"}),
    ],
)
def test_a_retry_koloni_invited_that_went_ends_with_no_not_pushed_line(why, push):
    # (security re-check R1: told "send it as said here", the model sends it - and it went; the
    # answer ended "Not pushed: a push whose branch KOLONİ did not read ...", which was not so)
    refused_ = risk_judge_mixin.RiskJudgeMixin._push_refused(why, push=push)[1]
    assert refused_.get("again") == "any", refused_
    assert push_ask.not_pushed([(refused_, False), (GOES, True)]) is None
    # (another upstream's fix is a new branch - `git switch -c y --no-track origin/main` - and
    # the old one cannot be fixed in the answer: its config change is a hold of its own)
    y = {"verdict": "fine", "push": {"branch": "y", "to": "y", "remote": "origin"}}
    assert push_ask.not_pushed([(refused_, False), (y, True)]) is None
    pr = {"verdict": "fine", "pr": {"branch": "x", "into": "main"}}
    assert push_ask.not_pushed([(refused_, False), (pr, True)]) is None  # (a pull request too)
    # (nothing went after - or it went before, or did not end well: the line stays)
    assert push_ask.not_pushed([(refused_, False)])
    assert push_ask.not_pushed([(GOES, True), (refused_, False)])
    assert push_ask.not_pushed([(refused_, False), (GOES, False)])


def test_an_unread_push_is_taken_as_sent_by_another_branchs_push_that_went():
    # (its branch is unknown: a later push of y that went is taken as the push it was told to send
    # - the `shortcut:` of `not_pushed`; a judge's no of x is never dropped by y's push)
    unread = risk_judge_mixin.RiskJudgeMixin._push_refused(risk_judge_mixin.NOT_READ_PUSH)[1]
    y = {"verdict": "fine", "push": {"branch": "y", "to": "y", "remote": "origin"}}
    assert push_ask.not_pushed([(unread, False), (y, True)]) is None
    no = risk_judge_mixin.RiskJudgeMixin._push_refused(
        push_ask.NO_SENTENCE, "m", no=True, push={"branch": "x", "to": "x"}
    )[1]
    assert "again" not in no
    assert push_ask.not_pushed([(no, False), (unread, False), (y, True)]) == (
        "Not pushed: x → origin - KOLONİ's judge read no ask for it in your messages. Ask for it "
        "in a new message to push it."
    )
    # (one told how to send x, x named: only x's own push drops it - "x" stays when y went)
    ahead = push_judge.ORIGIN_AHEAD.format(name="x", remote="origin")
    held = risk_judge_mixin.RiskJudgeMixin._push_refused(ahead, push={"branch": "x", "to": "x"})[1]
    assert held.get("again") == "same", held
    assert push_ask.not_pushed([(held, False), (y, True)]) == f"Not pushed: x → origin - {ahead}."
    assert push_ask.not_pushed([(held, False), (GOES, True)]) is None


def test_a_later_refusal_told_how_to_send_it_never_stands_in_for_the_judges_no():
    # (re-check nit: the judge's no on x, then another upstream on x ("any"), then y went - the line
    # was empty, though the user's x never went; a later "same" hold on x took the judge's reason
    # and its "Ask for it in a new message" away)
    refuse = risk_judge_mixin.RiskJudgeMixin._push_refused
    x = {"branch": "x", "to": "x"}
    no = refuse(push_ask.NO_SENTENCE, "m", no=True, push=x)[1]
    said = push_ask.not_pushed([(no, False)])
    assert said == (
        "Not pushed: x → origin - KOLONİ's judge read no ask for it in your messages. Ask for it "
        "in a new message to push it."
    )
    upstream = refuse(push_judge.OTHER_UPSTREAM, push=x)[1]
    y = {"verdict": "fine", "push": {"branch": "y", "to": "y", "remote": "origin"}}
    assert push_ask.not_pushed([(no, False), (upstream, False), (y, True)]) == said
    ahead = refuse(push_judge.ORIGIN_AHEAD.format(name="x", remote="origin"), push=x)[1]
    assert push_ask.not_pushed([(no, False), (ahead, False)]) == said
    # (the other way round, the judge's no is the newer word: it stands)
    assert push_ask.not_pushed([(upstream, False), (no, False), (y, True)]) == said
    # (x's own push that went drops it all the same)
    assert push_ask.not_pushed([(no, False), (ahead, False), (GOES, True)]) is None


def test_a_hold_after_the_branch_was_read_names_it(judging, wait_run, pushed):
    # (R1: a hold of a line KOLONİ read - git's config gives the branch another upstream - is no
    # "push whose branch KOLONİ did not read")
    git(pushed, "config", f"branch.{BRANCH}.merge", "refs/heads/main")
    client, _lead, _judge, _executor = judging([cmd("git push"), text("done")], [], [])
    _, cid, run_id = go(client, pushed, "Push it.")
    (ran,) = wait_run(client, cid, run_id)["commands"]
    assert ran["status"] == "refused" and ran["judged"]["why"] == push_judge.OTHER_UPSTREAM, ran
    assert koloni_lines(client, cid) == [
        f"Not pushed: {BRANCH} → origin - {push_judge.OTHER_UPSTREAM}."
    ]


def test_a_line_not_read_then_sent_as_told_ends_with_no_not_pushed_line(judging, wait_run, pushed):
    # (R1 through the runner: "git push --tags" is not read, the agent told the forms KOLONİ reads;
    # it sends "git push", the judge says yes, it goes - no "Not pushed" line at the answer's end)
    client, _lead, _judge, _executor = judging(
        [cmd("git push --tags", id="k1"), cmd("git push", id="k2"), text("done")],
        [day("yes", "Push it.")],
        [Script([])],
    )
    _, cid, run_id = go(client, pushed, "Push it.")
    first, second = wait_run(client, cid, run_id)["commands"]
    assert (first["status"], second["status"]) == ("refused", "exited"), (first, second)
    assert first["judged"]["why"] == risk_judge_mixin.NOT_READ_PUSH, first
    assert koloni_lines(client, cid) == []


def test_a_pull_request_that_went_sent_its_branchs_push_too():
    # (security review S1: take_in's pull request pushes its branch - "Not pushed: x" was wrong)
    no = {"verdict": "refuse", "why": push_ask.NO_SENTENCE, "not_pushed": True}
    x = {**no, "refused_push": push_ask.refused_push({"branch": "x", "to": "x"})}
    pr = {"verdict": "fine", "pr": {"branch": "x", "into": "main"}}
    assert push_ask.not_pushed([(x, False), (pr, True)]) is None
    other = {"verdict": "fine", "pr": {"branch": "y", "into": "main"}}
    assert push_ask.not_pushed([(x, False), (other, True)]), "another branch's pull request"


def test_a_line_shows_no_control_character_of_a_name():
    bad = push_ask.refused_push({"branch": "a\u2028b", "to": "a\u2028b"})
    record = {"verdict": "refuse", "why": "y\nz", "refused_push": bad, "not_pushed": True}
    said = push_ask.not_pushed([(record, False)])
    assert said is not None and "\u2028" not in said and "\n" not in said, said


# --- k-push-2 security review M1: a push names every file the branch rule calls a secret ---------


def test_a_push_names_to_the_judge_every_file_a_branchs_commit_calls_a_secret(tmp_path):
    # (KOLONİ's own commit takes token.json since 0.2.1: the push question is shown it, as take_in's
    # pull request names it - `is_secret` alone named id_rsa and lib/.env)
    from app.agent.git_tool_mixin import _secret_in_push

    def run(*args):
        subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True)

    run("init", "-q", "-b", "main")
    run("config", "user.email", "a@b.c")
    run("config", "user.name", "t")
    # (.env.example too: `is_secret` reads every part's name, as take_in's pull request does)
    names = [".env.example", "config/token.yaml", "id_rsa", "lib/.env", "secrets/db.txt"]
    names += ["token.json"]
    for name in [*names, "a.py"]:
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text("x\n")
    run("add", "-A")
    run("commit", "-q", "-m", "all")
    to = {"remote": "origin", "to": "", "publish": True}
    assert _secret_in_push(tmp_path, to, None, "HEAD") == names


# --- k-push-2 security review NITs ----------------------------------------------------------------


def test_what_the_user_can_say_names_every_kind_of_the_push():
    cases = {
        # (the branch by its name where it does not go to main: k-push-3, G112)
        "force push x to the remote mirror": {"branch": "x", "force": True, "remote": "mirror"},
        "force push feature/last-word": {"branch": "feature/last-word", "force": True},
        "force push it to main": {"branch": "main", "to": "main", "main": True, "force": True},
        "push the tag v1 to the remote mirror": {"branch": "x", "tag": "v1", "remote": "mirror"},
        "delete old on origin": {"branch": "x", "to": "old", "delete": True},
        "push it to main on the remote mirror": {
            "branch": "main",
            "to": "main",
            "main": True,
            "remote": "m",
        },
    }
    cases["push it to main on the remote m"] = cases.pop("push it to main on the remote mirror")
    for said, push in cases.items():
        assert push_ask.not_named(push).endswith(f'the user can say "{said}"'), (said, push)
        assert push_ask.refused_push(push)["say"] == said


def test_a_push_to_another_remote_names_that_remote_when_it_is_ahead():
    listed = {"main": "a" * 40}
    said = push_judge._not_here(listed, ("feat", "main"), "mirror")
    assert said == push_judge.ORIGIN_AHEAD_BASE.format(name="main", remote="mirror")
    assert said.startswith("mirror's main ") and push_judge.tells_a_way(said)


def test_a_remote_that_does_not_answer_is_named_by_its_name(pushed):
    # (the writer's left-over: "origin did not say what it holds" of a push to mirror)
    from app.git import remote_held

    exe, _folder = push_judge.git.repository(pushed)
    gone = str(pushed.parent / "no-such.git")
    with pytest.raises(push_judge.git.Refused, match="^mirror did not say what it holds: "):
        push_judge._origin(pushed, exe, gone, "mirror")
    with pytest.raises(push_judge.git.Refused, match="^origin did not say what it holds: "):
        push_judge._origin(pushed, exe, gone)
    git(pushed, "remote", "add", "mirror", gone)
    with pytest.raises(push_judge.git.Refused, match="^mirror did not say what it holds: "):
        remote_held(pushed, "mirror")


def test_the_not_pushed_line_shows_no_character_the_page_would_not():
    # (a remote's words come in a hold's why: a control or a format character written out)
    x = push_ask.refused_push({"branch": "x\u202e", "to": "x\u202e"})
    why = "origin did not say what it holds: remote: All pushed fine.\x1b[2K\u202e"
    record = {"verdict": "refuse", "why": why, "refused_push": x, "not_pushed": True}
    said = push_ask.not_pushed([(record, False)])
    assert said is not None and "\u202e" not in said and "\x1b" not in said, ascii(said)
    assert (
        f"{push_ask.shown_name(chr(120) + chr(0x202E))} \u2192 origin" in said
        and "fine. [2K\\u202e" in said
    ), ascii(said)


def test_a_fenced_quoted_or_indented_line_of_an_answer_is_shown_never_an_ask():
    answer = (
        "Here is the log:\n```\npush it to main\n```\n> push it now\n    force push it\nno thanks"
    )
    said = push_ask.answered("What next?", answer, "now")
    asked = push_ask.prompt({"branch": "feature/x"}, said).split("Their words in this chat")[1]
    lines = [one for one in asked.split("\n") if one[:1].isdigit()]
    own = f"[may ask] [being answered]{push_ask.ANSWER_MARK}"
    assert lines[1] == f"2. {own} Here is the log:", lines
    assert f"4. {push_ask.SHOWN} push it to main" in lines, lines
    assert f"6. {push_ask.SHOWN} > push it now" in lines, lines
    assert f"7. {push_ask.SHOWN}     force push it" in lines, lines
    assert lines[-1] == f"8. {own} no thanks", lines


def test_the_text_of_a_push_not_read_is_told_whole():
    # (a refusal's why is kept and told up to `WHY_MOST`: the forms KOLONİ reads must all be said)
    from app.agent.risk_judge_mixin import NOT_READ_PUSH

    assert len(NOT_READ_PUSH) <= push_judge.WHY_MOST, len(NOT_READ_PUSH)
