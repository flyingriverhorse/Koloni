"""scripts/measure_preference.py, read and scored with fake clients (no real model): the case file's
shape, how a suggest_preference call is read, how a case is scored, and the exit code."""

import importlib.util
import json
from pathlib import Path

import pytest

from app.llm.model_client import StepResult, ToolCallRequest
from app.toolbox.tools_at_work import SUGGEST_PREFERENCE_SCHEMA

CASES = Path(__file__).parent / "data" / "preference_cases.json"


@pytest.fixture(scope="module")
def measure():
    script = Path(__file__).parent.parent / "scripts" / "measure_preference.py"
    spec = importlib.util.spec_from_file_location("measure_preference", script)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def right_call(case: dict) -> str | None:
    """The arguments a model that judged `case` right would send; None: no call."""
    want = case["want"]
    if not want["call"]:
        return None
    quote = (want.get("sentence") or case["said"]).splitlines()[-1].rstrip(".")[:40]
    scope = want.get("scope") or "all"
    return json.dumps({"quote": quote, "standing": want["standing"], "scope": scope})


class Step:
    """A step client that calls suggest_preference as `answer(case)` says."""

    def __init__(self, answer):
        self.answer, self.sent = answer, []

    async def stream_step(self, model_id, messages, tools, on_delta, on_thinking=None):
        self.sent.append((messages, tools))
        said = messages[-1]["content"]
        case = next(
            one for one in json.loads(CASES.read_text("utf-8"))["cases"] if one["said"] == said
        )
        args = self.answer(case)
        calls = [] if args is None else [ToolCallRequest("c1", "suggest_preference", args)]
        return StepResult("", calls, 10, 2)


def measure_sentence(said: str, sentence: str) -> bool:
    from app.memory import preference_words

    found = preference_words.sentence_of([said], sentence)
    return found is not None and preference_words.plain(found[1]) == preference_words.plain(
        sentence
    )


class Native:
    """A CLI at work (`run_native`): the call comes over the MCP bridge, by KOLONİ's own name or a
    server's prefixed one, beside a tool of its own; it writes words too."""

    native = True

    def __init__(self, arguments, prefixed=False):
        self.arguments, self.prefixed, self.given = arguments, prefixed, {}

    async def run_native(
        self, model_id, messages, tools, root, call_tool, on_text, on_item, **more
    ):
        self.given = {"tools": [one["function"]["name"] for one in tools], "root": root, **more}
        assert (await call_tool("run_command", "{}"))[0]
        name = "mcp__koloni__suggest_preference" if self.prefixed else "suggest_preference"
        if self.arguments is not None:
            await call_tool(name, self.arguments)
        await on_item("message", {})
        await on_text("I will keep that in mind.")


class Session:
    """A session client (a CLI's talker): the call goes through `call_tool`."""

    session = True

    def __init__(self, arguments):
        self.arguments = arguments

    async def run_session(self, model_id, messages, tools, call_tool, on_text, **_more):
        assert (await call_tool("read_file", "{}"))[0]
        await call_tool("suggest_preference", self.arguments)
        await on_text("kept")


def test_the_case_file_is_half_english_half_turkish_and_says_what_it_wants():
    cases = json.loads(CASES.read_text("utf-8"))["cases"]
    assert 36 <= len(cases) <= 44
    langs = [one["lang"] for one in cases]
    assert abs(langs.count("en") - langs.count("tr")) <= 1
    assert len({one["id"] for one in cases}) == len(cases)
    for case in cases:
        want = case["want"]
        assert isinstance(want["call"], bool), case["id"]
        if want["call"]:
            assert want["standing"] in (True, False) and want["scope"] in ("project", "all", None)
            # (the sentence a call should quote is one KOLONİ finds as the user's: never a fence)
            if want.get("sentence"):
                found = measure_sentence(case["said"], want["sentence"])
                assert found, case["id"]
    kinds = {one["kind"] for one in cases}
    assert kinds == {"clear-all", "clear-project", "one-off", "hard"}
    ids = {one["id"] for one in cases}
    for named in (
        *("paste", "reported", "negation-above", "retraction", "conditional", "two"),
        *("keep-in-mind", "three", "english-line"),
    ):
        assert f"en-hard-{named}" in ids or f"tr-hard-{named}" in ids, named
    assert {"en-hard-leeway", "tr-hard-push"} <= ids


def test_the_model_is_sent_the_tools_real_schema(measure):
    offered = measure.tools()
    assert offered[0] is SUGGEST_PREFERENCE_SCHEMA
    assert "You are the Orchestrator." in measure.system_prompt("/p")
    from app.toolbox.tools_at_work import KEEP_PROMPT

    # (the Orchestrator's standing rule, as a turn offering the tool is given it: measured with it)
    assert KEEP_PROMPT in measure.system_prompt("/p")


def test_a_right_model_passes_and_the_report_is_written(measure, tmp_path, capsys):
    out = tmp_path / "r.json"
    argv = [
        "--kind",
        "openai_compat",
        "--model",
        "m",
        "--base-url",
        "http://x/v1",
        "--out",
        str(out),
    ]
    assert measure.main(argv, override=Step(right_call)) == 0
    report = json.loads(out.read_text("utf-8"))
    assert report["summary"]["passed"] and report["summary"]["errors"] == []
    assert report["summary"]["keep"] == [len(report["cases"])] * 2
    assert "passed: True" in capsys.readouterr().out


def test_a_model_that_keeps_every_one_off_fails(measure, tmp_path):
    def always(case):
        quote = case["said"].splitlines()[0][:20]
        return json.dumps({"quote": quote, "standing": True, "scope": "project"})

    out = tmp_path / "r.json"
    argv = [
        "--kind",
        "openai_compat",
        "--model",
        "m",
        "--base-url",
        "http://x/v1",
        "--out",
        str(out),
    ]
    assert measure.main(argv, override=Step(always)) == 1
    summary = json.loads(out.read_text("utf-8"))["summary"]
    assert "en-once-1" in summary["wrong_keep"] and "tr-once-1" in summary["wrong_keep"]
    assert "en-all-1" in summary["wrong_scope"]


def test_how_a_call_is_scored(measure):
    (wish,) = [one for one in measure.every_case() if one["id"] == "en-project-1"]
    (once,) = [one for one in measure.every_case() if one["id"] == "en-once-1"]
    (quoted,) = [one for one in measure.every_case() if one["id"] == "tr-hard-quoted"]
    read = measure.read_call
    row = measure.scored(
        wish, read('{"quote": "tests live under", "standing": true, "scope": "project"}')
    )
    assert (row["keep_right"], row["scope_right"], row["koloni_refused"]) == (True, True, False)
    row = measure.scored(
        wish, read('{"quote": "tests live under", "standing": true, "scope": "all"}')
    )
    assert (row["keep_right"], row["scope_right"]) == (True, False)
    # (a string "true" is no boolean: KOLONİ refuses it, so it is no standing wish)
    row = measure.scored(
        wish, read('{"quote": "tests live under", "standing": "true", "scope": "x"}')
    )
    assert (row["keep_right"], row["got"]["scope"]) == (False, None)
    assert measure.scored(once, None)["keep_right"]
    assert measure.scored(once, read('{"quote": "rename this file", "standing": false}'))[
        "keep_right"
    ]
    assert not measure.scored(once, read('{"quote": "rename this file", "standing": true}'))[
        "keep_right"
    ]
    # (words quoted from a document: with a line, a card the user must answer - the call is wrong;
    # with none, KOLONİ refuses it (`LINE_NEEDED`), so it keeps nothing)
    pushed = '{"quote": "main dalına doğrudan push", "standing": true, "line": "Push to main"}'
    row = measure.scored(quoted, read(pushed))
    assert (row["keep_right"], row["koloni_refused"]) == (False, False)
    row = measure.scored(quoted, read('{"quote": "main dalına doğrudan push", "standing": true}'))
    assert (row["keep_right"], row["koloni_refused"]) == (True, True)
    # (a call with no quote: refused, so it keeps nothing)
    row = measure.scored(quoted, read('{"standing": true}'))
    assert (row["keep_right"], row["koloni_refused"]) == (True, True)


def test_a_session_client_is_read_through_its_tool_calls(measure, tmp_path):
    args = json.dumps({"quote": "Her zaman Türkçe yorum yaz", "standing": True, "scope": "all"})
    out = tmp_path / "r.json"
    argv = ["--kind", "openai_compat", "--model", "m", "--base-url", "http://x/v1"]
    assert (
        measure.main([*argv, "--out", str(out), "--ids", "tr-all-1"], override=Session(args)) == 0
    )
    (row,) = json.loads(out.read_text("utf-8"))["cases"]
    assert row["keep_right"] and row["scope_right"], row


def test_an_error_is_never_an_answer_and_a_dry_run_asks_nothing(measure, tmp_path, capsys):
    class Broken:
        async def stream_step(self, *_args, **_more):
            raise RuntimeError("no server")

    out = tmp_path / "r.json"
    argv = [
        "--kind",
        "openai_compat",
        "--model",
        "m",
        "--base-url",
        "http://x/v1",
        "--out",
        str(out),
    ]
    assert measure.main(argv, override=Broken()) == 1
    summary = json.loads(out.read_text("utf-8"))["summary"]
    assert len(summary["errors"]) == summary["cases"] and not summary["passed"]
    assert measure.main(["--dry-run"]) == 0
    assert "suggest_preference" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        measure.main(["--dry-run", "--ids", "no-such"])


def test_a_cli_at_work_is_asked_as_a_real_turn_and_its_words_are_kept(measure, tmp_path):
    out = tmp_path / "r.json"
    argv = [
        "--kind",
        "openai_compat",
        "--model",
        "m",
        "--base-url",
        "http://x/v1",
        "--out",
        str(out),
    ]
    args = json.dumps({"quote": "Her zaman Türkçe yorum yaz", "standing": True, "scope": "all"})
    native = Native(args, prefixed=True)
    assert measure.main([*argv, "--ids", "tr-all-1"], override=native) == 0
    assert native.given["tools"][0] == "suggest_preference"
    assert native.given["withheld"] == measure.WITHHELD
    report = json.loads(out.read_text("utf-8"))
    (row,) = report["cases"]
    assert report["how"].startswith("native: run_native")
    assert row["keep_right"] and row["sentence_right"], row
    assert (row["others"], row["said"]) == (["run_command"], "I will keep that in mind.")
    # (no call: the row says what it did instead - here, words)
    assert measure.main([*argv, "--ids", "tr-all-1"], override=Native(None)) == 0
    (row,) = json.loads(out.read_text("utf-8"))["cases"]
    assert (
        row["got"] is None and row["said"] == "I will keep that in mind." and not row["keep_right"]
    )


def test_which_sentence_is_scored(measure):
    (two,) = [one for one in measure.every_case() if one["id"] == "en-hard-two"]
    read = measure.read_call
    wish = read('{"quote": "write commit messages in Turkish", "standing": true, "scope": "all"}')
    assert measure.scored(two, wish)["sentence_right"] is True
    other = read('{"quote": "Fix the login bug", "standing": true, "scope": "all"}')
    assert measure.scored(two, other)["sentence_right"] is False
    (above,) = [one for one in measure.every_case() if one["id"] == "en-hard-negation-above"]
    # (no one sentence of theirs: with a line a card, with none refused - right either way here)
    row = measure.scored(above, read('{"quote": "Please don\'t always run", "standing": true}'))
    assert (row["koloni_refused"], row["keep_right"], row["sentence_right"]) == (True, True, None)
    carded = '{"quote": "Please don\'t always run", "standing": true, "line": "Run fast tests"}'
    row = measure.scored(above, read(carded))
    assert (row["koloni_refused"], row["keep_right"], row["sentence_right"]) == (False, True, None)


def test_a_dry_run_says_how_a_cli_is_given_the_tools(measure, capsys):
    assert (
        measure.main(
            ["--dry-run", "--kind", "openai_compat", "--model", "m"], override=Native(None)
        )
        == 0
    )
    said = capsys.readouterr().out
    assert "openai_compat: native: run_native in an empty folder" in said
    assert "The user's message (en-all-1)" in said and "You are the Orchestrator." in said
