"""K-bilgi 7: as a learning the user clicked for ends, KOLONİ asks its guide a few questions made
from the guide itself, as Try it asks (no tools), and what it cannot answer from its pages - an
answer whose own lines are not exactly "SOURCE: <a page and line its pages have>" and "KNOWN: yes"
(0.1.14: the guide says it, KOLONİ checks the page and line are there; no phrase table reads its
words) - is its "It does not know yet".
It spends from the learning's money limit; nothing is asked where that is spent, or where the price
is unknown and the learning made all its requests."""

import asyncio
import json
import shutil
from types import SimpleNamespace

import pytest

from app.judge import strict
from app.memory import knowledge
from tests.test_chat_flow import text
from tests.test_chat_teams_scenarios import OWN
from tests.test_knowledge_page import PAY, READS, _learned, _pages, _pid

GUIDE = (
    "## Payments\n- pay(amount) · docs/pay.md · official\n"
    "## Refunds\n- refund(id) · docs/refund.md · official\n## Webhooks\n- none"
)


def test_a_clicked_learning_asks_its_guide_and_keeps_what_it_could_not_answer(
    make_client, project_dir, caplog
):
    client, model = make_client(
        {
            "Lead": [
                text(GUIDE),
                text("pay(amount) takes it.\nSOURCE: pages/0001.md:2\nKNOWN: yes"),  # known
                text("Not in my documents.\nSOURCE: none\nKNOWN: no"),  # Refunds: it lacks it
                text("It takes a payment (pages/0001.md:2).\nKNOWN: yes"),  # pay(amount): no SOURCE
                text("refund(id).\n**SOURCE: 0002.md:2**\n**KNOWN: Yes.**"),  # refund(id): known
            ]
        }
    )
    (project_dir / "docs").mkdir()
    (project_dir / "docs" / "pay.md").write_text(
        "Payments: pay(amount) takes a payment.", encoding="utf-8"
    )
    (project_dir / "docs" / "refund.md").write_text(
        "Refunds: refund(id) gives the money back.", encoding="utf-8"
    )
    pid = _pid(client, project_dir)
    row = client.post(
        f"/api/projects/{pid}/knowledge", headers=OWN, json={"topic": "Pay", "sources": ["docs"]}
    ).json()
    made = client.post(
        "/api/roles", headers=OWN, json={"name": "Pay expert", "description": "", "tools": READS}
    ).json()
    client.put(f"/api/knowledge/{row['id']}/roles/{made['id']}", json={"mode": "full"}, headers=OWN)
    assert (
        client.post(
            f"/api/knowledge/{row['id']}/learn", json={"project_id": pid}, headers=OWN
        ).status_code
        == 202
    )
    state = _learned(client, row["id"], pid)
    assert state["failed"] is None
    # Webhooks: no page has its words - not known, and not asked.
    # (With the log: a measure that raised is only logged - it once came back None on a CI runner.)
    assert state["learned"]["unknown"] == ["Refunds", "Webhooks", "pay(amount)"], (
        state["learned"],
        caplog.text,
    )
    asked = [call[-1]["content"] for call in model.calls[1:]]
    assert asked == [
        knowledge.MEASURE_ASKED.format(title=one)
        for one in ("Payments", "Refunds", "pay(amount)", "refund(id)")
    ]
    assert asked[0].startswith("What do your documents say about Payments? End your answer")
    # Asked as Try it asks: the guide and the parts found, no tool.
    system = model.calls[1][0]["content"]
    assert "Here you have no tools" in system and "pages/0001.md:" in system
    assert all(tools is None or tools == [] for tools in model.tool_args[1:])


def _known(**more) -> dict:
    return {
        **PAY,
        "max_pages": 500,
        "max_usd": 0.5,
        "removed": [],
        "weekly": False,
        "learn_with": None,
        "search_answering": False,
        **more,
    }


def _measure(
    project_dir, record: dict, price, made: int = 1, guide: str | None = None, tokens=(100, 10)
) -> tuple[dict, list]:
    _pages(
        project_dir, {"0001.md": "The registry keeps models.\nModels have versions."}, ["0001.md"]
    )
    if guide is not None:
        (project_dir / ".koloni" / "knowledge" / "pay" / "guide.md").write_text(
            guide, encoding="utf-8"
        )
    asked = []

    async def ask(messages):
        asked.append(messages)
        return "Versions.\nSOURCE: pages/0001.md:5\nKNOWN: yes", SimpleNamespace(
            input_tokens=tokens[0], output_tokens=tokens[1]
        )

    return asyncio.run(
        knowledge.measure(str(project_dir), _known(), record, ask, price, made)
    ), asked


PRICE = SimpleNamespace(input=1.0, output=5.0)
LEARNED = {
    "learned_at": "2026-11-01T00:00:00+00:00",
    "model": "Fake",
    "pages": [],
    "guide_from": 1,
    "parts": ["0001.md"],
    "sources": PAY["sources"],
}


def test_the_questions_spend_from_the_learnings_money_and_its_cost_says_so(project_dir):
    record, asked = _measure(
        project_dir, {**LEARNED, "cost": {"amount": 0.1, "currency": "USD"}}, PRICE
    )
    assert len(asked) == 2 and record["unknown"] == []
    # 0.1 + two answers of 100 in and 10 out at 1 / 5 USD a million.
    assert record["cost"]["amount"] == round(0.1 + 2 * (100 + 50) / 1e6, 6)
    kept = json.loads(
        (project_dir / ".koloni" / "knowledge" / "pay" / "learned.json").read_text(encoding="utf-8")
    )
    assert kept["unknown"] == [] and kept["cost"] == record["cost"]


def test_nothing_is_asked_where_the_money_is_spent_or_not_known(project_dir):
    spent = {**LEARNED, "cost": {"amount": 0.5, "currency": "USD"}}
    for record, price, made in (
        (spent, PRICE, 1),  # its money limit spent by the learning
        ({**LEARNED, "cost": None}, PRICE, 1),  # what the learning spent is not known
        ({**LEARNED, "cost": None}, None, knowledge.CLICKED),
    ):  # unknown price, at its cap
        kept = project_dir / ".koloni"
        shutil.rmtree(kept, ignore_errors=True)
        # (Its first question has no page: not known unasked - and nothing is written all the same.)
        after, asked = _measure(project_dir, record, price, made, guide=NO_PAGE_FIRST)
        assert asked == [] and after is record and "unknown" not in after
        assert "unknown" not in (
            project_dir / ".koloni" / "knowledge" / "pay" / "learned.json"
        ).read_text(encoding="utf-8")


NO_PAGE_FIRST = "## Webhooks\n## Registry\n- models have versions"


def test_money_that_runs_out_midway_is_counted_and_writes_no_part_as_the_whole(project_dir):
    # What is left pays for one answer (at most ~0.016 USD, as `_call` counts it; it spends 0.025),
    # not a second: the cost has it, `unknown` is not written.
    left = 0.03
    record, asked = _measure(
        project_dir,
        {**LEARNED, "cost": {"amount": 0.5 - left, "currency": "USD"}},
        PRICE,
        guide=NO_PAGE_FIRST,
        tokens=(10_000, 3_000),
    )
    assert len(asked) == 1 and "unknown" not in record
    assert record["cost"]["amount"] == round(0.5 - left + 0.025, 6)


def test_the_questions_come_from_the_guides_own_headings_spaced_through_it():
    guide = "\n".join(
        ["## What it offers", "## Pitfalls"] + [f"## Topic {n}\n- entry {n}" for n in range(10)]
    ) + ("\n\n## Sections\n- abc.md: x")
    assert knowledge.questions(guide) == [f"Topic {n}" for n in (0, 2, 4, 6, 8)]
    # Few headings: its entries' words too, before their source.
    assert knowledge.questions("## What it offers\n- `pay(amount)` · docs/api.md · official") == [
        "pay(amount)"
    ]


def test_an_answer_is_known_only_where_its_source_is_there_and_its_known_line_says_yes(
    project_dir,
):
    # (0001.md as kept: its frame's first and last lines, then the page's lines 2-5)
    _pages(
        project_dir, {"0001.md": "The registry keeps models.\nModels have versions."}, ["0001.md"]
    )

    def known(said: str) -> bool:
        return knowledge.answered(said, str(project_dir), _known())

    cited = "Models have versions.\nSOURCE: pages/0001.md:5"
    assert known(f"{cited}\nKNOWN: yes")
    assert known("They do.\n\n**source: 0001.md:4.**\n**known: Yes.**  ")
    assert not known("They do.\nSOURCE: none\nKNOWN: yes")
    assert not known(f"{cited}\nKNOWN: no")
    # A page or line its pages do not have - past the end, the frame's own lines, a page never
    # kept - and a source written any other way ("pages/0001.md, line 5") are no source.
    for source in ("0001.md:6", "0001.md:1", "0001.md:99999", "0002.md:3", "0001.md, line 5"):
        assert not known(f"Yes.\nSOURCE: {source}\nKNOWN: yes"), source
    # (a page's own "Source:" line, echoed, is no SOURCE line - and makes nothing unclear)
    assert known(f"Source: https://docs.test/0001.md\n{cited}\nKNOWN: yes")

    # No exact line - none, one that speaks of it and is not one, two that differ, one only in a
    # fenced block: not known (the harmless side - a guide never reads as knowing what it lacks).
    for said in (
        "",
        "\nKNOWN: yes, mostly",
        "\nKnown - yes",
        "\nKNOWN: yes\nKNOWN: no",
        "\n```\nKNOWN: yes\n```",
        "\n`KNOWN: yes`",
        "\nSOURCE: pages/0001.md:4\nKNOWN: yes",
    ):
        assert not known(cited + said), said
    # (a line that only begins with the word is none of it: "Known issues")
    assert known(f"Known issues: none.\n{cited}\nKNOWN: yes")
    read = [
        strict.line_of(one, knowledge.KNOWN, knowledge.SAYS_KNOWN) for one in ("KNOWN: no", "x")
    ]
    assert read == ["no", None]


def test_a_source_may_be_a_few_lines_every_one_of_them_there(project_dir):
    # (measured 11 Dec 2026: both models cited "pages/0001.md:6-8", luna with an en dash, where
    # the answer spans lines; 0002.md as kept has lines 2-43)
    long = "\n".join(f"Row {n}." for n in range(40))
    _pages(
        project_dir,
        {"0001.md": "The registry keeps models.\nModels have versions.", "0002.md": long},
        ["0001.md", "0002.md"],
    )

    def known(source: str) -> bool:
        said = f"It does.\nSOURCE: {source}\nKNOWN: yes"
        return knowledge.answered(said, str(project_dir), _known())

    for source in ("pages/0001.md:4-5", "0001.md:4–5", "0001.md:4-4", "0002.md:2-21"):
        assert known(source), source
    # Reversed, past the page's end or into its frame, longer than MOST_LINES, or with words
    # after it: no source.
    assert knowledge.MOST_LINES == 20
    for source in (
        "0001.md:5-4",
        "0001.md:4-6",
        "0001.md:1-3",
        "0002.md:2-22",
        "0001.md:4-5 (lines 4 and 5)",
        "0001.md:4 - 5",
        "0001.md:\u0664",  # (an Arabic-Indic 4, and a full-width one: no line of a page - 0.1.14 review)
        "0001.md:\uff14",
        "0001.md:4-5-6",
    ):
        assert not known(source), source


def test_a_learned_json_whose_parts_hold_no_page_name_never_breaks_the_reading(project_dir):
    # (its parts are learned.json's, a file in the project: "" or "none" there is no page)
    _pages(project_dir, {"0001.md": "Models have versions."}, ["0001.md", "", "none"])
    for said in ("SOURCE: none\nKNOWN: yes", "SOURCE: pages/0001.md:4\nKNOWN: yes"):
        assert knowledge.answered(said, str(project_dir), _known()) is (":4" in said), said


@pytest.mark.parametrize(
    "said",
    [
        "The page:\n````\n```\nKNOWN: yes\n````\nIt says so (pages/0001.md:3).\nKNOWN: no",
        "```\nUse it so:\n```python\nKNOWN: yes\n```\nIt says so (pages/0001.md:3).\nKNOWN: no",
        "```\n~~~\nKNOWN: yes\n```\nIt says so (pages/0001.md:3).\nKNOWN: no",
        "```\ntext\n```\nKNOWN: yes\n```\nIt says so (pages/0001.md:3).\nKNOWN: no",
    ],
)
def test_a_fence_in_an_echoed_page_never_turns_its_own_no_into_yes(said):
    # (the review of 11 Dec 2026: a fence is a toggle, so a fence line in a page's echo once put
    # the page's "KNOWN: yes" outside and the model's own "KNOWN: no" inside - read as yes)
    assert strict.line_of(said, knowledge.KNOWN, knowledge.SAYS_KNOWN) is None
    # (the same line inside and out is one word: a page that agrees does not make it unclear)
    agrees = said.replace("KNOWN: no", "KNOWN: yes")
    assert strict.line_of(agrees, knowledge.KNOWN, knowledge.SAYS_KNOWN) == "yes"


def test_on_an_unknown_price_the_request_cap_is_counted_before_each_question(project_dir):
    # One request left of the click's cap: one question asked, the second not - and no part
    # of the measure written as the whole.
    record, asked = _measure(
        project_dir, {**LEARNED, "cost": None}, None, made=knowledge.CLICKED - 1
    )
    assert len(asked) == 1 and "unknown" not in record


def test_a_measure_that_breaks_fails_no_learning(make_client, project_dir, monkeypatch):
    async def broken(*_args, **_kwargs):
        raise RuntimeError("something unforeseen")

    monkeypatch.setattr(knowledge, "measure", broken)
    client, _model = make_client({"Lead": [text("## What it offers\n- pay(amount)")]})
    (project_dir / "docs").mkdir()
    (project_dir / "docs" / "api.md").write_text("pay(amount) takes a payment", encoding="utf-8")
    pid = _pid(client, project_dir)
    row = client.post(f"/api/projects/{pid}/knowledge", json=PAY, headers=OWN).json()
    made = client.post(
        "/api/roles", headers=OWN, json={"name": "Pay expert", "description": "", "tools": READS}
    ).json()
    client.put(f"/api/knowledge/{row['id']}/roles/{made['id']}", json={"mode": "full"}, headers=OWN)
    assert (
        client.post(
            f"/api/knowledge/{row['id']}/learn", json={"project_id": pid}, headers=OWN
        ).status_code
        == 202
    )
    state = _learned(client, row["id"], pid)
    assert state["failed"] is None and state["guide"] is not None
    assert state["learned"]["unknown"] is None
