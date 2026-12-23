"""Codex at work natively is told what KOLONİ counted (18 Dec 2026: nothing stops an agent for
repeating itself, so the word must reach it - with its next result of KOLONİ's tools)."""

import json

from app.agent.observe_mixin import OBSERVED_RESULT_CHARS
from tests.test_native_agent import native_app, start, wait_run  # noqa: F401  (fixtures)


def test_codex_at_work_natively_hears_what_koloni_counted_with_its_next_kolonis_tools_result(
    native_app, wait_run, project_dir
):
    # (the review's S4: no stop since 18 Dec 2026, so the word must reach it - before, it went
    # only to a run again; the same failing call of KOLONİ's tools, five times)
    nobody = {"koloni": "message_agent", "args": {"to": "Nobody", "message": "status?"}}
    client, provider, _ = native_app([nobody] * 6 + [{"say": "Nobody is there."}])
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    results = [str(one) for one in native_app.record()["results"]]
    told = [i for i, said in enumerate(results) if "KOLONİ counted of your work: " in said]
    assert told == [4], results  # (with its fifth result, once)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]


def test_a_long_answer_of_its_own_tool_is_told_as_cut_to_the_next_turn(
    native_app, wait_run, project_dir
):
    # Seen live: the next answer's model took its whole reading of a file for one cut off.
    whole = "a" * OBSERVED_RESULT_CHARS

    def read(result):
        return {"mcp": {"server": "files", "tool": "read", "result": result}}

    client, provider, _ = native_app([read(whole + "b"), read(whole), {"say": "Read."}])
    cid, run_id = start(client, project_dir, provider)
    results = [call["result"] for call in wait_run(client, cid, run_id)["tool_calls"]]
    # (each under KOLONİ's line on who looked at the step)
    cut, short = (result.split("\n", 1)[1] for result in results)
    assert short == whole
    assert cut.removeprefix(whole) == (
        "\n[KOLONİ kept only the first 4,000 characters here; the agent was given all of it then]"
    )
    native_app.rescript([{"say": "Nothing more to do."}])
    second = client.post(f"/api/conversations/{cid}/messages", json={"content": "and now?"}).json()
    wait_run(client, cid, second["run"]["id"])
    seen = native_app.record()["stdin"]
    conversation = json.loads(seen[seen.index("\n\n{") + 2 :])["conversation"]
    # (G145: read again by the agent that read it - "the agent" was another's to haiku)
    yours = (
        "\n[KOLONİ kept only the first 4,000 characters of this in its record. You were given all "
        "of it when you read it: your answer then was made from the whole.]"
    )
    told = [results[0].partition("\n[KOLONİ kept")[0] + yours, results[1]]
    assert [m["content"] for m in conversation if m["role"] == "tool"] == told
