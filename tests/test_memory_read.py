"""The Memory page's reading of many sentences (`app.memory.around`)."""

from sqlalchemy import event

from tests.test_memory import mem  # noqa: F401  (a fixture)


def test_more_sentences_ask_the_database_no_more(mem):  # noqa: F811
    asked = []
    engine = mem.factory.kw["bind"]
    event.listen(engine, "before_cursor_execute", lambda _c, _u, said, *_: asked.append(said))

    def queries():
        asked.clear()
        got = mem.read()
        return len(asked), len(got["journal"])

    (mem.root / "notes.md").write_text("a line\n" * 40, encoding="utf-8")
    mem.note("sentence 0.", "subject 0", (1, 2))
    few = queries()
    for n in range(1, 30):
        mem.note(f"sentence {n}.", f"subject {n}", (n, n + 1))
    many = queries()
    assert (few[1], many[1]) == (1, 30)
    assert many[0] == few[0], asked
