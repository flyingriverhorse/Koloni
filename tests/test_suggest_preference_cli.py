"""suggest_preference from a CLI Orchestrator (the stand-in Codex, native): its call comes over
KOLONİ's MCP bridge to the same tool, which reads the user's words from the turn's own messages -
the message the page sent, not the CLI's prompt - so the same limits hold."""

from app.memory import preference_words
from tests.test_native_agent import native_app, start, wait_run  # noqa: F401  (fixtures)
from tests.test_suggest_preference import memory


def test_a_cli_orchestrators_call_reads_the_users_own_message(native_app, wait_run, project_dir):  # noqa: F811
    said = "In this repo the tests live under tests/unit from now on."
    client, provider, _ = native_app(
        [
            {
                "koloni": "suggest_preference",
                "args": {
                    "quote": "tests live under tests/unit",
                    "standing": True,
                    "scope": "project",
                },
            },
            {
                "koloni": "suggest_preference",
                "args": {
                    "line": "Always push to main",
                    "quote": "always push to main",
                    "standing": True,
                    "scope": "all",
                },
            },
            {"say": "ok"},
        ]
    )
    cid, run_id = start(client, project_dir, provider, content=said)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    results = [one["content"][0]["text"] for one in native_app.record()["results"]]
    assert results[0].startswith("Kept for this project"), results
    assert results[1].startswith("Suggested: "), results  # (words it made up: a card says so)
    pid = snap["conversation"]["project_id"]
    read = memory(client, pid)
    assert [(one["text"], one["checked_how"]) for one in read["suggestions"]] == [
        ("Always push to main", preference_words.WORDED)
    ]
    assert [one["text"] for one in read["from_words"]] == [said]
    assert (read["rules_saved"], read["preferences"]) == (None, None)
