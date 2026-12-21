"""Codex at work natively is told what KOLONİ counted (18 Dec 2026: nothing stops an agent for
repeating itself, so the word must reach it - with its next result of KOLONİ's tools)."""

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
