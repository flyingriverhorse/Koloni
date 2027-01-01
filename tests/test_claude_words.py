"""What Claude Code writes on its way is in the chat (`app.llm.claude_words`)."""

from tests.test_claude_native import BASH, claude_app, start  # noqa: F401  (a fixture)


def test_what_it_writes_between_its_tools_is_in_the_chat(claude_app, wait_run, project_dir):  # noqa: F811
    """31 Dec 2026, live: the answer to "how is it going" came so, and nobody saw it."""
    note = {"note": "The records are done; the window is next.  ", "model": "claude-opus-5-6"}
    client, provider, _ = claude_app([BASH, note, BASH, {"say": "Done."}])
    cid, run_id = start(client, project_dir, provider, "full_auto")
    snap = wait_run(client, cid, run_id)
    said = [m["content"] for m in snap["messages"] if m["role"] == "assistant" and m["content"]]
    assert said == [note["note"].strip(), "Done."]
