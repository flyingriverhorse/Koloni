"""Kanıtlı bitiş S5a, what needs no model: the documents' checks on files written to a folder
(`app.checked.proof_kinds`). Only what is sure and fixable fails; what a tool may read otherwise is a
note; what the file had before the turn is a note. Since 0.1.14 a Word file, a deck, a diagram or a
data file is no file KOLONİ reads: said not checked, as any other."""

import time

from app.checked import proof_kinds
from app.checked.proof_kinds import check_docs


def put(root, rel, content):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        path.write_text(content, encoding="utf-8", newline="")
    return rel


def said(rows):
    return [(one["state"], one["text"]) for one in rows]


def test_md_links_and_anchors(tmp_path):
    put(tmp_path, "docs/guide.md", "# Guide\n\n## Install it\n")
    put(tmp_path, "img/logo.png", b"png")
    rel = put(
        tmp_path,
        "README.md",
        (
            "# Readme\n\n## Start here\n\n[guide](docs/guide.md) and [install](docs/guide.md#install-it)"
            " and ![logo](img/logo.png) and [up](#start-here) and [web](https://example.com) and "
            "[mail](mailto:a@b.c) and [site root](/about)\n\n```\n[in a fence](nowhere.md)\n```\n"
        ),
    )
    rows = check_docs(tmp_path, [rel])
    assert ("passed", "README.md: 4 links, all found") in said(rows), said(rows)
    put(tmp_path, "README.md", "# Readme\n\n[gone](docs/old.md) [bad anchor](docs/guide.md#nope)\n")
    rows = said(check_docs(tmp_path, [rel]))
    assert ("failed", "README.md: link to docs/old.md not found") in rows
    assert ("note", "README.md: anchor #nope not found in docs/guide.md") in rows
    assert not [one for one in rows if one[0] == "passed"]


def test_heading_skips_and_two_h1_are_notes(tmp_path):
    rel = put(tmp_path, "a.md", "# One\n\n### Three\n\n# Again\n")
    rows = said(check_docs(tmp_path, [rel]))
    assert ("note", "a.md: heading level skips from 1 to 3") in rows
    assert ("note", "a.md: 2 top-level (#) headings, not one") in rows
    assert not [one for one in rows if one[0] == "failed"]


def test_sections_asked_are_a_note_not_a_failure(tmp_path):
    rel = put(tmp_path, "report.md", "# Report\n\n## Results\n\n## Next steps\n")
    asked = "Write a report with:\n- results\n- next steps\n- a cost table\n1. Make it short and do not add anything else at all please\n"
    rows = said(check_docs(tmp_path, [rel], asked))
    assert ("note", "Sections you listed and no heading names: - a cost table") in rows
    assert ("note", "Spelling: not checked") in rows
    assert not [one for one in rows if one[0] == "failed"]


def test_an_approved_plans_tasks_are_no_sections(tmp_path):
    # (F636: "Sections you listed and no heading names: 1. **Implementation sub-agent - ...**" -
    # the work turn's message is KOLONİ's, the plan's numbered tasks after it)
    from app.api.runs import APPROVED

    rel = put(tmp_path, "README.md", "# Split\n\n## Usage\n")
    asked = f"{APPROVED}1. **Implementation sub-agent - `lib/split.js`**\n2. Tests\n"
    rows = said(check_docs(tmp_path, [rel], asked))
    assert not [one for one in rows if one[1].startswith("Sections you listed")], rows
    assert ("note", "Spelling: not checked") in rows


def test_a_path_outside_the_root_is_never_read(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    put(tmp_path, "secret.md", "[x](nowhere.md)\n")
    rel = put(root, "a.md", "[out](../secret.md) [far](../../x.md)\n")
    assert said(check_docs(root, ["../secret.md"]))[0] == (
        "note",
        "../secret.md: not read - it is outside the project",
    )
    rows = said(check_docs(root, [rel]))
    assert ("note", "a.md: link to ../secret.md leads outside the project") in rows
    assert not [one for one in rows if one[0] == "failed"]


def test_a_problem_the_file_had_before_the_turn_is_a_note(tmp_path):
    rel = put(tmp_path, "README.md", "# R\n\n[old](gone.md) [new](also-gone.md)\n")
    rows = said(check_docs(tmp_path, [rel], before={rel: "# R\n\n[old](gone.md)\n"}))
    assert ("note", "README.md: link to gone.md not found - so before this turn") in rows
    assert ("failed", "README.md: link to also-gone.md not found") in rows


def test_a_long_line_is_read_in_linear_time(tmp_path):
    rel = put(tmp_path, "long.md", "[" * 100_000 + "\n" + "#" + " " * 100_000 + "x" + " #" * 50_000)
    started = time.monotonic()
    check_docs(tmp_path, [rel], "- x\n" + "-" * 100_000)
    assert time.monotonic() - started < 5


def test_a_file_gives_at_most_a_dozen_lines(tmp_path):
    rel = put(tmp_path, "many.md", "".join(f"[x{i}](gone{i}.md)\n" for i in range(30)))
    rows = said(check_docs(tmp_path, [rel]))
    mine = [one for one in rows if one[1].startswith("many.md")]
    assert len(mine) == proof_kinds.MOST_ROWS_A_FILE + 1
    assert mine[-1] == ("note", "many.md: +18 more lines")


def test_word_slides_diagrams_and_data_are_said_not_checked(tmp_path):
    # (0.1.14: KOLONİ's own readers of these went - a broken one is no fix round)
    names = ["a.docx", "b.pptx", "c.drawio", "d.svg", "e.csv", "f.ipynb"]
    for name in names:
        put(tmp_path, name, b"not what its name says")
    assert said(check_docs(tmp_path, names)) == [
        *(("note", f"{name}: not checked: {proof_kinds.ONLY_TEXT}") for name in names),
        ("note", "Spelling: not checked"),
    ]


def test_links_a_reader_may_take_otherwise_are_not_failed(tmp_path):
    # (Review: this spent a fix round on valid work.)
    put(tmp_path, "docs/guide.md", "# Guide\n")
    put(tmp_path, "docs/api/index.md", "# API\n")
    put(tmp_path, "site.md", "# Site\n\n[g](docs/guide) [a](docs/api/) and `[code](nowhere.md)`\n")
    rows = said(check_docs(tmp_path, ["site.md"]))
    assert ("passed", "site.md: 2 links, all found") in rows and not [
        one for one in rows if one[0] == "failed"
    ], rows


def test_a_reader_that_breaks_any_way_is_one_line_not_a_broken_check(tmp_path, monkeypatch):
    def broke(_ws, _data, _rel):
        raise RuntimeError("a reader broke")

    monkeypatch.setattr(proof_kinds, "_markdown", broke)
    rel = put(tmp_path, "a.md", "# A\n")
    assert said(check_docs(tmp_path, [rel]))[0] == ("note", "a.md: not checked: a reader broke")
