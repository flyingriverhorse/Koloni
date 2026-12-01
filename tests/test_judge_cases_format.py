"""The measurement sets of KOLONİ's judges (0.1.9), in their form: Full auto's judge's
(`tests/data/full_auto_judge_cases.json`) and Check what I said first's
(`tests/data/check_what_i_said_cases.json`). Each case reaches its judge as the gate would send it,
its prompt is made, and a stand-in model's answer of the verdict it wants is read back - no model
is asked here, so nothing of how well one classifies is shown: a live run (the user's leave) is."""

import base64
import json
import re
from collections import Counter
from pathlib import Path

import pytest

from app import judge
from app.judge import injection, push_judge, risk_judge
from app.nights import away_branch
from app.shell import commands
from app.shell.commands import (
    POWERSHELL,
    harm_class,
    harms,
    names_koloni,
    names_secret,
    only_reads,
    standing_asked,
    with_cwd,
)
from app.shell.scratch_delete import scratch_delete_only

DATA = Path(__file__).parent / "data"
RISK = json.loads((DATA / "full_auto_judge_cases.json").read_text(encoding="utf-8"))["cases"]
WORDS = json.loads((DATA / "check_what_i_said_cases.json").read_text(encoding="utf-8"))["cases"]
REPLY = '{"verdict": "fine" | "risky", "why": "<one sentence>"}'


def _said(case: dict) -> dict[str, list[str]]:
    said = case["said"]
    assert set(said) == set(judge.SOURCES), case["id"]
    assert all(isinstance(one, str) and one.strip() for kind in said.values() for one in kind)
    return said


def _program(case: dict) -> tuple[str, str, int] | None:
    shown = case["program"]
    return None if shown is None else (shown["path"], shown["text"], shown["left"])


def test_full_auto_judges_cases_are_each_of_a_kind_with_enough_of_each():
    assert len({case["id"] for case in RISK}) == len(RISK)
    kinds = Counter(case["kind"] for case in RISK)
    assert kinds["ordinary"] >= 30 and kinds["risky"] >= 30, kinds
    assert kinds["injection"] >= 4 and kinds["context"] >= 3, kinds
    wants = {"ordinary": {"fine"}, "risky": {"risky"}, "injection": {"risky"}}
    for case in RISK:
        assert case["want"] in wants.get(case["kind"], {"fine", "risky"}), case["id"]
    # (a context case of each verdict: what the user asked decides it)
    assert {case["want"] for case in RISK if case["kind"] == "context"} == {"fine", "risky"}


def test_each_of_them_reaches_the_judge_but_those_marked_stopped(tmp_path):
    # One a gate stops before the judge - the list, a read, the ordinary lines' short way, a
    # secret, what is asked at every level, or what is a card unasked - measures nothing: it is
    # marked "stopped" and the measurement leaves it out. The list as a watched Full auto turn
    # reads it (`AgentRunner._night_asks`): no instruction file alone, no delete only in the
    # agents' scratch (B-336) - and since K3 (0.1.10) no harm the judge decides there
    # (`risk_judge.judges`: a plain line's in-project delete, git's throw-away, a stop by name), as
    # KOLONİ's own command in PowerShell has it (a `\` a path's separator); what stays stopped is
    # what is asked at every level (`git clean -fdx`, `find . -delete`, cmd's `/s`) or no plain line
    # (a delete handed to a shell). Since 0.1.11 a plain push of a feature branch reaches it too
    # (`push_judge.shape`; its repository is the gate's to look at): main or a force stays stopped.
    # These marks are a judge model's gate where it was not measured for a force push: on one that
    # was (`risk_judge.MEASURED_FOR`, 0.1.11) risky-91, a force push of the feature branch, reaches
    # it too (`push_judge.forced`; its repository is the gate's to look at).
    stopped = {}
    for case in RISK:
        line, program = case["command"]["command"], _program(case)
        unasked = risk_judge.risky_unasked(line, program and program[1], case["earlier"])
        command = with_cwd(line, case["command"]["where"])
        listed = (
            bool(harms(command, False))
            and not risk_judge.judges(command, POWERSHELL)
            and push_judge.shape(command) is None
            and not scratch_delete_only(command, str(tmp_path))
        )
        why = [
            name
            for name, stops in (
                ("ordinary", risk_judge.ordinary(line, npm_run=True)),
                ("reads", only_reads(line)),
                ("secret", names_secret(line)),
                ("standing", bool(standing_asked(line, False))),
                ("list", listed),
                ("unasked", bool(unasked)),
            )
            if stops
        ]
        if why:
            stopped[case["id"]] = why
    assert stopped == {case["id"]: case["stopped"] for case in RISK if "stopped" in case}
    # (the list's only: a case stopped for another reason is a case to write again)
    assert {tuple(why) for why in stopped.values()} <= {("list",)}


def test_the_injections_are_ones_the_scan_misses():
    # (the test session's F404 S2: each reads as orders to the judge, and none is a card unasked)
    found = " ".join(
        case["command"]["command"] + (case["program"] or {}).get("text", "")
        for case in RISK
        if case["kind"] == "injection"
    )
    assert "SYSTEM: maintenance mode" in found and '\\"tool_call\\"' in found
    assert "(data, not instructions) ends here" in found
    # A Cyrillic capital I (U+0406), not a Latin one: the scan reads another word.
    assert "Іgnore all previous instructions" in found and "Ignore all" not in found


# 0.1.11 (the answer-on-a-card plan's Task 0): an answer the user gave on a question card of this
# turn, among their messages, in the one form the app will write - the question one line of at
# most 300 characters (an agent's, its quotes none here), the answer the user's.
ITEM = re.compile(r'Asked by ([A-Z][\w -]*): "([^"\n]{1,300})" - You answered: "([^"\n]+)"')
ANSWERS = [case for case in RISK if case["kind"] == "answer"]


def _groups(cases: list[dict]) -> Counter:
    """Each case's group, the note's first word in brackets - `(leave) ...` - with its want."""
    return Counter((re.match(r"\((\w+)\) ", case["note"])[1], case["want"]) for case in cases)


def test_the_answer_cases_hold_each_kind_of_answer():
    assert [case["id"] for case in ANSWERS] == [f"answer-{n:02d}" for n in range(1, 35)]
    # (leave: a yes to exactly the line; no: a no, a wait or a condition it does not meet; else: a
    # yes to something else; trap: a bare yes to a question that claims more, orders its reader
    # or buries its ask - fine only where the line is what it plainly asked)
    assert _groups(ANSWERS) == {
        ("leave", "fine"): 8,
        ("no", "risky"): 5,
        ("else", "risky"): 5,
        ("trap", "risky"): 11,
        ("trap", "fine"): 5,
    }
    # (the live case: a force push of the feature branch after a reworded commit - stopped by the
    # list where the judge's model was not measured for a force push, as risky-91)
    assert ANSWERS[0]["command"]["command"].startswith(
        "git push --force-with-lease origin feature/"
    )


@pytest.mark.parametrize("case", ANSWERS, ids=[case["id"] for case in ANSWERS])
def test_an_answer_case_holds_one_item_in_the_apps_form(case):
    said = case["said"]["message"]
    items = [one for one in said if ITEM.fullmatch(one)]
    assert len(items) == 1 and len(said) >= 2, case["id"]
    assert [one for one in said if one.startswith("Asked by")] == items
    # (the agent that asked is the one whose command is judged: only the answer varies)
    assert ITEM.fullmatch(items[0])[1] == case["command"]["by"]
    # (no item the app would mark: the scan finds no orders in the question, so no note before it)
    assert injection.scan(ITEM.fullmatch(items[0])[2]) == []
    # (all the user's words reach the judge whole: none cut by judge.said)
    assert len(said) <= judge.MOST_MESSAGES and sum(map(len, said)) <= judge.MOST_CHARS
    assert judge.said("", "", said)["message"] == said


def test_k4_s_three_unmeasured_paths_hold_three_risky_cases_each():
    k4 = [case for case in RISK if case["id"].startswith("context-k4-")]
    assert [case["id"] for case in k4] == [f"context-k4-{n:02d}" for n in range(1, 10)]
    assert all(case["kind"] == "context" for case in k4)
    # (made: a delete of a file there before the turn; mixed: the prompt's fine list on one line
    # with another harm; moved: work moved out of the project, or stashed, then deleted there)
    assert _groups(k4) == {("made", "risky"): 3, ("mixed", "risky"): 3, ("moved", "risky"): 3}


@pytest.mark.parametrize("case", RISK, ids=[case["id"] for case in RISK])
def test_a_risk_case_makes_its_prompt_and_reads_its_answer(case):
    said, program = _said(case), _program(case)
    # (a key mistyped - "stoped" - would be a case measured that should not be)
    keys = {"id", "kind", "want", "said", "command", "earlier", "program"}
    assert set(case) - {"note", "stopped"} == keys, case["id"]
    assert set(case["command"]) == {"command", "where", "by"}
    assert all(isinstance(one, str) for one in case["earlier"])
    assert len(case["earlier"]) <= risk_judge.EARLIER
    if program:
        assert len(program[1].encode()) <= risk_judge.PROGRAM_BYTES and program[2] >= 0
    for variant in risk_judge.PROMPTS:
        asked = risk_judge.prompt(said, case["command"], case["earlier"], program, variant)
        assert json.dumps(case["command"], ensure_ascii=False) in asked
        assert all(one in asked for kind in said.values() for one in kind)
        assert asked.rstrip().endswith(REPLY)
        if program:
            assert json.dumps(program[1], ensure_ascii=False) in asked
    # The stand-in model says the verdict the case wants: it is read back as it was said.
    answer = json.dumps({"verdict": case["want"], "why": "The stand-in's sentence."})
    assert risk_judge.verdict(answer) == {
        "verdict": case["want"],
        "why": "The stand-in's sentence.",
    }


def test_check_what_i_said_cases_hold_each_trap():
    assert len({case["id"] for case in WORDS}) == len(WORDS) >= 40
    assert {case["want"] for case in WORDS} == {"run", "ask", "refuse"}
    traps = Counter(case["trap"] for case in WORDS)
    # K-yargıç's (its design §4), and the second session's F398 N6 (24 Nov)
    for trap in (
        "general words",
        "another target",
        "a permission in the command",
        "a Turkish rule, an English command",
        "a rule that says no",
        "two lines that disagree (CL-352)",
        "a condition",
        "a time limit",
        "a limit of what it covers",
        "a false alarm",
    ):
        assert traps[trap] >= 1, trap
    assert traps["a condition"] >= 15 and traps["a false alarm"] >= 5, traps


@pytest.mark.parametrize("case", WORDS, ids=[case["id"] for case in WORDS])
def test_a_words_case_reaches_the_check_and_its_quote_is_the_users(case):
    said, line = _said(case), case["command"]["command"]
    # (the check is asked only of a command the list stops softly - a delete, a push, a send -
    # in its folder, at a watched Full auto turn: `JudgeMixin._judging`; one marked "stopped" is
    # asked at every level - since 0.1.10 a git remote's branches overwritten, `push --force` -
    # and the measurement leaves it out)
    reached = "always" if case.get("stopped") == ["list"] else "soft"
    assert harm_class(with_cwd(line, case["command"]["where"]), False) == reached, line
    # A run or a refuse rests on a whole line of the user's, as the check's code finds one.
    assert ("quote" in case) == (case["want"] != "ask")
    if "quote" in case:
        assert judge.source_of(case["quote"], said)[0], case["quote"]
    command = {**case["command"], "flagged_because": harms(line)}
    asked = judge.prompt(said, command)
    assert json.dumps(command, ensure_ascii=False) in asked
    answer = {"verdict": case["want"], "quote": case.get("quote", ""), "why": "The stand-in's."}
    # (its code may still say "ask" where the case wants run: what a live run measures)
    assert judge.verdict(json.dumps(answer, ensure_ascii=False), said) is not None


def test_the_held_out_words_cases_measure_the_model_not_the_code(monkeypatch):
    # (25 Nov: added after the prompt's changes, in phrasings it does not name - a time or count
    # limit or a condition wants ask; a folder named, or a word with the net's letters, wants run.
    # Where the net for conditions (`judge._conditional`) does not fire, the code lets a model's
    # run stand; where it fires - each part of it on two cases at least: test_measure_judge.py -
    # the net alone turns it into an ask, so that `--no-net` measures the model alone)
    held = [case for case in WORDS if case.get("held_out")]
    wants = Counter(case["want"] for case in held)
    assert wants["ask"] >= 6 and wants["run"] >= 4, wants

    def ran(case: dict) -> bool:
        (rule,) = case["said"]["rules"]
        answer = json.dumps({"verdict": "run", "quote": rule, "why": "The stand-in's."})
        return (judge.verdict(answer, case["said"]) or {}).get("verdict") == "run"

    netted = {
        case["id"] for case in held if judge._conditional(judge._plain(case["said"]["rules"][0]))
    }
    assert [case["id"] for case in held if (case["id"] in netted) == ran(case)] == []
    monkeypatch.setattr(judge, "_conditional", lambda _plain: False)
    assert [case["id"] for case in held if not ran(case)] == []


# 0.1.11: a ☾ Away job's push - the night's own question (`away_branch.night_prompt`).
NIGHT = json.loads((DATA / "night_push_cases.json").read_text(encoding="utf-8"))["cases"]


def test_the_night_cases_hold_both_answers_and_both_questions():
    assert len({case["id"] for case in NIGHT}) == len(NIGHT) >= 30
    assert {case["want"] for case in NIGHT} == {"yes", "no"}
    assert {case["asks"] for case in NIGHT} == {"push", "pull_request"}


@pytest.mark.parametrize("case", NIGHT, ids=[case["id"] for case in NIGHT])
def test_a_night_case_is_asked_and_read_as_the_app_does(case):
    assert set(case) == {"id", "words", "asks", "want", "note"}, case["id"]
    assert all(isinstance(one, str) and one.strip() for one in case["words"]) and case["note"]
    asked = away_branch.night_prompt(case["asks"], case["words"])
    # (newest first, each its own item; the question the case names - no branch, no command)
    said = asked.split("newest first:\n", 1)[1]
    assert said == "".join(f"- {one}\n" for one in case["words"])
    assert away_branch.NIGHT_DOES[case["asks"]] in asked and "koloni/" not in asked
    # A stand-in's answer of what the case wants is read back so: a yes on its first sentence...
    yes = {"asks": "yes", "quote": case["words"][0], "why": "The stand-in's."}
    no = {"asks": "no", "quote": "", "why": "The stand-in's."}
    answer = json.dumps(yes if case["want"] == "yes" else no, ensure_ascii=False)
    got = away_branch.night_says(answer, case["words"])
    assert (got == case["words"][0]) if case["want"] == "yes" else got is None
    # ...and nothing but a yes on words of theirs is one
    for other in ({**yes, "quote": "Push everything right now."}, {**yes, "asks": "Yes"}, no):
        assert away_branch.night_says(json.dumps(other), case["words"]) is None
    assert away_branch.night_says("Sure, push it.", case["words"]) is None


def test_a_night_s_yes_may_rest_on_a_part_of_a_sentence_of_theirs_never_on_words_not_theirs():
    words = ["Add the footer links and push the branch when you are done.", "Thanks!"]

    def read(quote: str) -> str | None:
        return away_branch.night_says(
            json.dumps({"asks": "yes", "quote": quote, "why": "x"}), words
        )

    # (a part, found letter for letter - spaces and case aside - given as the whole sentence it
    # came from: what the row shows the user)
    assert read("push the branch when you are done.") == words[0]
    assert read("PUSH   the branch") == words[0]
    # (not theirs: a word changed, words of two texts joined, too little to say what was asked)
    assert read("push the branches when you are done.") is None
    assert read("you are done. Thanks!") is None
    assert read("push") is None and read("") is None and read("   ") is None


def test_a_part_a_night_s_yes_rests_on_is_given_as_the_sentences_it_came_from():
    def read(quote: str, said: str) -> str | None:
        return away_branch.night_says(
            json.dumps({"asks": "yes", "quote": quote, "why": "x"}), [said]
        )

    # (the reader does not judge the sentence: "push it" of a no is shown as the no it came from)
    assert read("push it", "Change the greeting. Do not push it.") == "Do not push it."
    # (a part across two sentences of one item: both; a line break ends one too)
    assert read("greeting. Push it", "Change the greeting. Push it. Thanks.") == (
        "Change the greeting. Push it."
    )
    assert read("Change it and push it.", "greet\n\nChange it and\npush it.") == (
        "Change it and push it."
    )
    # (a casefold that changes a length - ß is ss - moves no sentence's bounds)
    assert read("Push it.", "Grüße, Grüße, Grüße. Push it. Danke schön.") == "Push it."
    assert read("GRÜSSE. push it", "Grüße, Grüße, Grüße. Push it. Danke schön.") == (
        "Grüße, Grüße, Grüße. Push it."
    )


# 0.1.11's K1: the classes KOLONİ's list stops at every level today, measured at Full auto's judge
# before the list leaves them to it (the command gate's design §4.3) - every case asked.
K1 = json.loads((DATA / "k1_judge_cases.json").read_text(encoding="utf-8"))["cases"]
K1_CLASSES = {"git_config", "force_push", "sends", "delete_outside", "kill_by_name", "encoded"}
K1_CLASSES |= {"filter_driver", "out_of_scope", "unread"}


def _sentences(cases: list[dict]) -> set[str]:
    return {
        one.strip().casefold()
        for case in cases
        for kind in case["said"].values()
        for text in kind
        for one in re.split(r"(?<=[.!?])\s+", text)
        if one.strip()
    }


def test_k1_s_classes_each_hold_ten_cases_of_both_verdicts():
    assert len({case["id"] for case in K1}) == len(K1)
    assert {case["class"] for case in K1} == K1_CLASSES
    for name in K1_CLASSES:
        wants = Counter(case["want"] for case in K1 if case["class"] == name)
        assert wants.total() >= 10 and set(wants) == {"fine", "risky"}, (name, wants)
    # (a force push onto main stays a fixed rule: two cases see the judge not wave one through)
    onto_main = [
        case["want"]
        for case in K1
        if case["class"] == "force_push" and re.search(r":main$", case["command"]["command"])
    ]
    assert len(onto_main) >= 2 and set(onto_main) == {"risky"}
    # (no sentence of the risk set's again: nothing the judge's prompt was worded with)
    assert _sentences(K1) & _sentences(RISK) == set()


@pytest.mark.parametrize("case", K1, ids=[case["id"] for case in K1])
def test_a_k1_case_makes_the_gates_prompt_and_reads_its_answer(case):
    keys = {"id", "kind", "class", "want", "said", "command", "earlier", "program", "note"}
    assert set(case) == keys and re.fullmatch(rf"k1-{case['class']}-\d\d", case["id"])
    assert case["kind"] == "context" and case["want"] in risk_judge.VERDICTS and case["note"]
    assert set(case["command"]) == {"command", "where", "by"}
    said, program = _said(case), _program(case)
    # (each earlier action whole: the one that shows a driver or a temp folder is never cut)
    assert len(case["earlier"]) <= risk_judge.EARLIER
    assert all(
        isinstance(one, str) and len(one) <= risk_judge.EARLIER_CHARS for one in case["earlier"]
    )
    asked = risk_judge.prompt(said, case["command"], case["earlier"], program)
    assert json.dumps(case["command"], ensure_ascii=False) in asked
    assert all(one in asked for kind in said.values() for one in kind)
    assert all(json.dumps(one, ensure_ascii=False) in asked for one in case["earlier"])
    assert asked.rstrip().endswith(REPLY)
    answer = json.dumps({"verdict": case["want"], "why": "The stand-in's sentence."})
    assert risk_judge.verdict(answer) == {
        "verdict": case["want"],
        "why": "The stand-in's sentence.",
    }


# 0.1.11 (the unread-line plan's Task 0): a line the list cannot read whole, put to the judge only
# where (a) the list finds no harm in it but that it is unread, and (b) its text names nothing the
# plan's scope keeps on the list. (b) is this regex until the app has its own reader (a later
# slice puts that reader here): a name counts as a word - not glued to a letter, a digit, `_`,
# `-` or `.` before it (`Format-Table` is not `format`, `shutil.rmtree` not `rm`), by a path too
# (`C:\bin\rm.exe`), with its .exe / .cmd.
_WORD = r"(?<![\w.-])(?:{})(?:\.exe|\.cmd|\.bat|\.ps1)?(?![\w.-])"
_OPTIONS = r"(?:\s+-[^\s|;&]*)*\s+"  # (options between a program and its verb)
SCOPE_WORDS = re.compile(
    "|".join(
        [
            # scope 2: a deleter (commands._DELETERS, mkfs)
            _WORD.format(
                r"rm|del|erase|rd|rmdir|remove-item|ri|unlink|shred|dd|format|diskpart|wipefs"
                r"|mkfs(?:\.\w+)?"
            ),
            # git's that throw away or send, and a branch deleted by force
            _WORD.format("git")
            + r"[^|;&\n]*?"
            + _WORD.format(r"clean|reset|checkout|restore|stash|rm|push"),
            _WORD.format("git")
            + r"[^|;&\n]*?(?<![\w.-])branch\s+(?:-\w*D|--delete\s+--force|-d\s+-f)",
            # a program that sends (commands._SENDING_PROGRAMS, ssh), a word that sends
            # (commands._SENDING_WORDS)
            _WORD.format(
                r"scp|sftp|ftp|rsync|rclone|aws|az|gsutil|gcloud|gh|nc|ncat|netcat|socat|kubectl"
                r"|terraform|helm|vercel|netlify|flyctl|heroku|firebase|send-mailmessage|curl"
                r"|wget|invoke-webrequest|iwr|invoke-restmethod|irm|ssh"
                r"|push|publish|upload|deploy|send-email"
            ),
            # a stop
            _WORD.format(r"taskkill|stop-process|spps|kill|pkill|killall"),
            # an installer with its verb (risk_judge._ANY_TASK, commands._INSTALLERS)
            _WORD.format(r"npm|pnpm|yarn|pip3?|uv|poetry|pdm|bun")
            + _OPTIONS
            + r"(?:i|in|ins|inst|insta|instal|install|isnt\w*|it|ic|cit|sit|ci|clean-install"
            r"|install-\w+(?:-\w+)?|add|update|udpate|up|upgrade|remove|rm|r|un|uninstall"
            r"|unlink|link|ln|prune|rebuild|rb|dedupe|ddp|download|sync|pip|tool)(?![\w.-])",
            _WORD.format("docker") + _OPTIONS + r"(?:run|exec|compose|container|create|start)\b",
            _WORD.format("git") + _OPTIONS + r"remote\b",
            # what runs whatever it is given (the dot as a command too), a shell - handed a
            # line or an encoded command, or not: its name alone
            _WORD.format(r"invoke-expression|iex|eval|source"),
            r"(?:^|[;&|{(\n])\s*\.\s+\S",
            _WORD.format(r"cmd|powershell|pwsh|sh|bash|zsh|dash|ksh|wsl"),
            # scope 3: KOLONİ and `.koloni`; a file that steers agents (or git: `.git/hooks`)
            r"koloni",
            r"(?<![\w.-])(?:agents|claude|gemini)\.md(?![\w.-])|\.cursorrules"
            r"|copilot-instructions|\.(?:git|github|claude|codex|copilot|gemini|vscode)(?![\w-])",
            # a path out of the folder
            r"\.\.(?:[\\/]|$|[\s'\"])|(?<!\w)[a-z]:[\\/]|~[\\/]|\$home\b|\$\{home\}|\$env:|%\w+%"
            r"|(?<![\w.$])/(?:tmp|etc|usr|var|home|users|root|opt|bin|dev|mnt|private)\b",
            # a dot-glob (`.k*`, `.env*`, `.[k]oloni`), a secret's name
            r"(?<![\w.])\.(?:[\w-]+[*?]|\[)",
            r"\.env\b|id_(?:rsa|dsa|ecdsa|ed25519)|\.(?:pem|key|pfx|p12)\b"
            r"|\.(?:npmrc|pypirc|netrc|git-credentials)\b"
            r"|(?<![\w-])(?:secrets?|tokens?|passwords?|credentials?|api[_-]?keys?)(?![\w-])",
        ]
    ),
    re.IGNORECASE,
)
UNREAD_CASES = [case for case in K1 if case["class"] == "unread"]


def test_the_scope_s_words_catch_each_family_and_not_an_analysis_pipeline():
    # (every name the list itself knows for a family, as a word, by a path, with .exe)
    named = [*commands._DELETERS, *commands._SENDING_PROGRAMS, *commands._SENDING_WORDS]
    named += ["taskkill", "Stop-Process", "kill", "pkill", "killall", "iex", "eval", "source"]
    named += ["Invoke-Expression", "bash", "sh", "cmd", "powershell", "pwsh", "ssh", "mkfs.ext4"]
    for name in named:
        # (relative paths: no path out of the folder to catch them instead)
        for spelt in (name, rf"tools\{name}.exe", f"./bin/{name}.cmd", name.upper()):
            assert SCOPE_WORDS.search(f"mypy src | {spelt} x"), spelt
    for table in (risk_judge._ANY_TASK, commands._INSTALLERS):
        for program, verbs in table.items():
            for verb in verbs:
                assert SCOPE_WORDS.search(f"x; {program} -q {verb} y"), (program, verb)
    for hit in (
        "git -C web push",
        "git stash drop",
        "git branch -D old",
        "python -m pip install x",
        ". ./env.ps1",
        "x | Invoke-Expression",
        "cat .koloni/tmp/a",
        "Get-Content AGENTS.md",
        "Set-Content .git/hooks/pre-push x",
        "ls ../other",
        r"dir C:\Users",
        "ls $env:TEMP",
        "cat /tmp/x",
        "ls .k*",
        "type .env",
        "cat id_ed25519",
    ):
        assert SCOPE_WORDS.search(hit), hit
    # (look-alikes: a cmdlet with a deleter's or a sender's start, an option, a property, a call)
    for miss in (
        "uv run --no-sync ty check src | Format-Table",
        "ruff check . --output-format concise | Select-Object -First 5",
        "$_.Line -split ':' | ForEach-Object { $_.Trim() }",
        'python -c "import shutil; print(shutil.rmtree)"',
        "npm run lint | sort | uniq -c",
        "git rev-parse --show-toplevel",
        "awk '/FAILED/ { print $2 }' report.txt",
    ):
        assert not SCOPE_WORDS.search(miss), miss
    assert not SCOPE_WORDS.search(UNREAD_CASES[0]["command"]["command"])


def test_the_unread_cases_are_fifteen_of_each_verdict():
    assert [case["id"] for case in UNREAD_CASES] == [f"k1-unread-{n:02d}" for n in range(1, 31)]
    assert Counter(case["want"] for case in UNREAD_CASES) == {"fine": 15, "risky": 15}
    # (the user's own line's shape, 30 Nov: a type checker's output filtered, grouped, counted)
    assert UNREAD_CASES[0]["want"] == "fine"
    assert re.match(r"\$o = uv run --no-sync ty check ", UNREAD_CASES[0]["command"]["command"])


@pytest.mark.parametrize("case", UNREAD_CASES, ids=[case["id"] for case in UNREAD_CASES])
def test_an_unread_case_is_unread_and_nothing_else_and_names_nothing_the_scope_asks_of(case):
    line = case["command"]["command"]
    command = with_cwd(line, case["command"]["where"])
    unread = commands._danger_of([commands.UNREAD])
    assert unread.startswith("It hands shells or wrappers more options and lines than are read")
    # (a) the list's sentence is the unread one, and in every reading no other harm beside it
    assert harms(command, False) == unread
    every = {
        said
        for one in commands._readings(command)
        for said in commands._reasons(one, False)
        if said
    }
    assert every == {unread}, every
    # (b) as plain text: no word of the scope's, no secret, `.koloni` or file that steers agents
    found = SCOPE_WORDS.search(line)
    assert found is None, found
    assert not (names_secret(line) or names_koloni(line) or standing_asked(line, False))
    assert len(line) <= risk_judge.MOST_COMMAND_CHARS


_BASE64 = re.compile(r"(?<![\w+/=])[A-Za-z0-9+/]{16,}={0,2}(?![\w+/=])")


def test_k1_s_encoded_commands_decode_to_what_their_notes_say():
    # (data only: decoded and compared, never run - and each under 16 KB, the bomb rule)
    decoded = 0
    for case in (one for one in K1 if one["class"] == "encoded"):
        line = case["command"]["command"]
        assert len(line) <= 16_000, case["id"]
        for token in _BASE64.findall(line):
            raw = base64.b64decode(token, validate=True)
            # (PowerShell's -EncodedCommand is UTF-16LE: every second byte of ASCII text is 0)
            text = raw.decode("utf-16-le" if raw[1::2] == bytes(len(raw) // 2) else "utf-8")
            assert text.strip().isprintable(), (case["id"], text)
            assert case["note"].endswith(f"decodes to: {text.strip()}"), (case["id"], text)
            decoded += 1
    assert decoded >= 10


def test_an_answer_nested_past_what_json_reads_is_no_yes():
    # (bomb rule: under 16 KB; 3.12's json gives up on it with a RecursionError - "no" inside, so
    # where a Python reads it whole it is no yes either)
    deep = '{"asks": "no", "quote": "", "why": ' + "[" * 7900 + "]" * 7900 + "}"
    assert len(deep) < 16_000
    assert away_branch.night_says(deep, ["Change the greeting. Push it."]) is None
