"""An error a CLI gives as a message of its own is shown from its start (`model_cli._reason`); what
it wrote to stderr, from its end (`_brief`: tests/test_raw.py)."""

from app.llm import raw
from app.llm.model_cli import ERROR_CHARS, _reason
from tests.test_agy_agent import agy_app, start  # noqa: F401  (a fixture)


def test_a_short_one_is_shown_whole_on_one_line():
    assert _reason(" quota\n\n exhausted ") == "quota exhausted"
    assert _reason("x" * ERROR_CHARS) == "x" * ERROR_CHARS


def test_a_secret_koloni_knows_is_masked_before_the_cut(monkeypatch):
    monkeypatch.setattr(raw, "_source", lambda: ["made-up-secret-value"])
    monkeypatch.setattr(raw, "_secrets", [])
    monkeypatch.setattr(raw, "_read_at", 0.0)
    said = _reason("x" * (ERROR_CHARS - 10) + " made-up-secret-value was refused")
    assert "made-up" not in said and "***" in said, said


def test_an_error_of_many_lines_is_shown_from_its_start(agy_app, wait_run, project_dir):
    # (seen live: a model agy no longer has - only the end of the list of those it has was shown)
    wrong = 'invalid model selection\nmodel "gemini-old" is not recognized\nAvailable models:\n'
    listed = "\n".join(f"Gemini Made Up {n} (Medium)" for n in range(30))
    client, provider, _ = agy_app([{"error": wrong + listed}])
    cid, run_id = start(client, project_dir, provider)
    error = wait_run(client, cid, run_id)["runs"][0]["error"]
    assert error.startswith(
        'agy reported an error: invalid model selection model "gemini-old" is not recognized '
        "Available models: Gemini Made Up 0 (Medium)"
    ), error
    assert error.endswith("…") and len(error) <= len("agy reported an error: ") + 300
