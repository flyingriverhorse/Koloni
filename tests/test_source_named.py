"""What a source is, read off what was typed (`learning.source_of`), its name where nobody gave one
(`topic_of`), and a knowledge added over the API by its source alone."""

import json
import os
from pathlib import Path

import pytest

from app import workspace
from app.memory import knowledge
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


KINDS = {"code:": "code", "koloni-guide:": "guide", "repo:": "repo", "folder:": "folder"}
KINDS |= {"research:": "topic", "https:": "site", "http:": "site"}
KINDS |= {"notes:": None}  # (refused: the page says no kind of it)
TYPED = json.loads(Path(__file__).with_name("typed_sources.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("typed, kind", TYPED)
def test_what_is_typed_is_what_the_page_said_it_was(root, typed, kind):
    # (kind.test.ts holds the page's own words to the same list.)
    source = source_of(typed, root)
    assert KINDS.get(source[: source.find(":") + 1], "file") == kind, source


def test_a_topic_in_another_script_has_a_folder_of_its_own():
    folders = {knowledge.file_name(one) for one in ("量子计算", "Казань", "Москва")}
    assert len(folders) == 3 and all(len(one) == 12 for one in folders)
    assert knowledge.file_name("казань") == knowledge.file_name("Казань")
    assert knowledge.file_name("İade süreci") == "iade-sureci" and not knowledge.file_name("?!")


def _typed(client, pid, text):
    """What the box sends, as Learn is pressed on it."""
    body = {"topic": "", "sources": [text]}
    return client.post(f"/api/projects/{pid}/knowledge", json=body, headers=OWN)


@pytest.mark.parametrize(
    "forms",
    [
        ["docs/", "docs", "docs\\", "./docs", " docs "],
        [
            "github.com/o/n",
            "https://github.com/o/n/",
            "github.com/o/n.git",
            "github.com/o/n/tree/main/docs",
            "http://www.github.com/O/N",
            "repo: https://github.com/o/n",
        ],
        [
            "https://docs.test/api",
            "docs.test/api/",
            "http://docs.test/api",
            "HTTPS://Docs.test/api#top",
            "https://www.docs.test/api",
        ],
        ["stripe webhooks", "Stripe  webhooks", "research: stripe webhooks"],
        ["code:", "Code:"],
    ],
)
def test_one_source_in_another_form_is_the_one_that_is_there(client, project_dir, root, forms):
    pid = _pid(client, project_dir)
    made = _typed(client, pid, forms[0])
    assert made.status_code == 201, made.text
    for form in forms[1:]:
        again = _typed(client, pid, form)
        assert (again.status_code, again.json()["id"]) == (201, made.json()["id"]), form
    # (Another page of the site is another source.)
    if forms[0].startswith("https"):
        assert _typed(client, pid, "docs.test/API").json()["id"] != made.json()["id"]


def test_a_folder_of_this_computer_is_one_however_it_is_written(
    client, project_dir, tmp_path, monkeypatch
):
    # (A home of the test's own: its folders lie in the real one's AppData.)
    monkeypatch.setattr(workspace, "_home", lambda: tmp_path / "home")
    lib = tmp_path / "My lib"
    lib.mkdir()
    pid = _pid(client, project_dir)
    made = _typed(client, pid, str(lib))
    assert made.status_code == 201, made.text
    assert made.json()["knowledge"]["topic"] == "My lib"
    forms = [f"{lib}{os.sep}", f"folder: {lib}"]
    if os.name == "nt":
        forms += [str(lib).lower(), lib.as_posix()]
    for form in forms:
        assert _typed(client, pid, form).json()["id"] == made.json()["id"], form


@pytest.mark.parametrize(
    "typed, topic",
    [
        ("so\u00adft", "so ft"),
        ("card\u200b fees", "card fees"),
        ("ornek.com/a%E2%80%8Bb", "ornek.com a b"),
        ("ornek.com/%1bend", "ornek.com end"),
    ],
)
def test_a_sign_nobody_sees_is_no_part_of_a_name(client, project_dir, root, typed, topic):
    # (It was kept, and then the project's list answered 500 for good.)
    pid = _pid(client, project_dir)
    made = _typed(client, pid, typed)
    assert made.status_code == 201, made.text
    listed = client.get(f"/api/projects/{pid}/knowledge")
    assert [one["knowledge"]["topic"] for one in listed.json()] == [topic]


def test_a_knowledge_that_cannot_be_shown_is_not_kept(client, project_dir, root, monkeypatch):
    from app.api import knowledge_page

    monkeypatch.setattr(
        knowledge_page,
        "under_a_free_name",
        lambda _session, _pid, known, _root: known | {"topic": "a\u200bb"},
    )
    pid = _pid(client, project_dir)
    assert _typed(client, pid, "docs").status_code == 422
    assert client.get(f"/api/projects/{pid}/knowledge").json() == []


def test_a_name_that_is_taken_is_numbered_not_refused(client, project_dir, root):
    pid = _pid(client, project_dir)

    def topic(text: str) -> str:
        made = _typed(client, pid, text)
        assert made.status_code == 201, made.text
        return made.json()["knowledge"]["topic"]

    assert [topic(f"github.com/{who}/click") for who in "abc"] == ["click", "click 2", "click 3"]
    # (The folder of the scan of the project's code, and of the Project notes.)
    assert topic("github.com/o/code") == "code 2"
    assert topic("project notes") == "project notes 2"
    assert topic("量子计算") == "量子计算"
    # (Signs alone are no topic: it was "!!! 2".)
    said = _typed(client, pid, "!!!")
    assert (said.status_code, said.json()["detail"]) == (
        422,
        "a topic needs a letter or a digit: it names its folder",
    )
    long = "how the fees of a card payment are split between"
    assert [len(topic(f"{long} {who}")) <= 40 for who in ("banks", "shops")] == [True, True]
