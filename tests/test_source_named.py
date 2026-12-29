"""What a source is, read off what was typed (`learning.source_of`), its name where nobody gave one
(`topic_of`), and a knowledge added over the API by its source alone."""

import os

import pytest

from app.memory.learning import named, source_of, topic_of
from tests.keyed import OWN
from tests.test_knowledge_page import _pid


@pytest.fixture
def root(project_dir):
    (project_dir / "docs").mkdir(exist_ok=True)
    (project_dir / "docs" / "api.md").write_text("x", encoding="utf-8")
    return str(project_dir)


@pytest.mark.parametrize(
    "typed, source, topic",
    [
        ("https://www.ornek.com/docs", "https://www.ornek.com/docs", "ornek.com docs"),
        ("ornek.com/docs", "https://ornek.com/docs", "ornek.com docs"),
        ("docs.python.org", "https://docs.python.org", "docs.python.org"),
        (
            "https://docs.python.org/3/library/asyncio.html",
            "https://docs.python.org/3/library/asyncio.html",
            "docs.python.org asyncio",
        ),
        ("https://github.com/o/fast", "repo: https://github.com/o/fast", "fast"),
        ("github.com/o/fast/tree/main/docs", "repo: https://github.com/o/fast", "fast"),
        # (one page of a repository's is a page)
        (
            "https://github.com/o/fast/wiki/Use",
            "https://github.com/o/fast/wiki/Use",
            "github.com Use",
        ),
        ("docs", "docs", "docs"),
        ("./docs/api.md", "docs/api.md", "api.md"),
        ("docs/gone.md", "docs/gone.md", "gone.md"),
        ("gone.md", "gone.md", "gone.md"),
        ("how card fees work in Turkey", "research: how card fees work in Turkey", None),
        ("webhooks", "research: webhooks", "webhooks"),
        ("research: docs", "research: docs", "docs"),
        ("repo: https://github.com/o/fast", "repo: https://github.com/o/fast", "fast"),
    ],
)
def test_what_was_typed_is_told_apart(root, typed, source, topic):
    assert source_of(typed, root) == source
    assert topic_of(source, root) == (topic or typed)


@pytest.mark.parametrize(
    "typed, source",
    [
        ("Repo: https://github.com/o/fast", "repo: https://github.com/o/fast"),
        ("RESEARCH: card fees", "research: card fees"),
        ("Code:", "code:"),
        ("Koloni-Guide:", "koloni-guide:"),
        ("HTTPS://github.com/o/fast.git", "repo: https://github.com/o/fast"),
        ("HTTP://docs.test/Pay", "http://docs.test/Pay"),
        ("docs/api.md", "docs/api.md"),
    ],
)
def test_a_source_said_outright_has_its_kind_in_lower_case(root, typed, source):
    assert named(typed, root) == source_of(typed, root) == source


def test_a_folders_kind_is_read_in_any_case(root, tmp_path):
    assert named(f"FOLDER: {tmp_path / 'lib'}", root) == f"folder: {tmp_path / 'lib'}"


@pytest.mark.parametrize(
    "typed", ["main.py", "build.sh", "README.md", "config.json", "docs.python.org", "webhooks"]
)
def test_what_is_only_guessed_at_is_named_by_nobody(root, typed):
    assert named(typed, root) is None


def test_a_path_of_this_computer_is_a_folder_outside_or_the_projects_own(root, tmp_path):
    outside = str(tmp_path / "mylib")  # (not looked at: there is none)
    assert source_of(outside, root) == f"folder: {outside}"
    assert topic_of(f"folder: {outside}", root) == "mylib"
    assert source_of(os.path.join(root, "docs"), root) == "docs"
    up = os.path.join("..", "mylib")
    assert source_of(up, root) == f"folder: {os.path.abspath(os.path.join(root, up))}"
    assert topic_of(source_of(".", root), root) == os.path.basename(root)


def test_a_long_topic_is_cut_at_a_word(root):
    named = topic_of("research: how the fees of a card payment are split between banks", root)
    assert len(named) <= 40 and named == "how the fees of a card payment are split"


def test_a_knowledge_is_added_by_its_source_alone(client, project_dir, root):
    pid = _pid(client, project_dir)
    add = f"/api/projects/{pid}/knowledge"
    made = client.post(add, json={"sources": ["ornek.com/docs"]}, headers=OWN)
    assert made.status_code == 201, made.text
    known = made.json()["knowledge"]
    assert (known["topic"], known["sources"]) == ("ornek.com docs", ["https://ornek.com/docs"])
    # With a topic, a source is kept as it is said.
    named = client.post(add, json={"topic": "Hooks", "sources": ["webhooks"]}, headers=OWN)
    assert named.json()["knowledge"]["sources"] == ["webhooks"]
