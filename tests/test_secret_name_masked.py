"""The name of a file of a working copy that holds a secret given in the turn - a file or a folder
named with the value - is not told to a model: the review's brief (`_diff_for_review`) says that
file with the value masked (`raw.hide`, the turn's spellings), and the end check's look of kept
work (`merge.kept_work`) leaves it out, as Take in refuses it. A file whose content holds the value
stays named there, its content unread."""

import asyncio

import pytest

from app.agent import AgentRunner, merge
from app.llm import raw
from app.shell.commands import spellings_of
from app.workspace import copies

# Made up. A space and `&`: its URL spelling differs from it as written (JSON's would need a `\`
# or a `"`, which no Windows file name holds).
SECRET = "made up&turn-value-5150"
GIVEN = spellings_of([SECRET])  # as a turn's secrets are looked for (`given_spellings`)
QUOTED = "made%20up%26turn-value-5150"
NAMED = (f"{SECRET}.txt", f"dir-{SECRET}/f.txt", f"url-{QUOTED}.txt")


@pytest.fixture
def copy(tmp_path):
    project, runtime = tmp_path / "proj", tmp_path / "rt"
    project.mkdir()
    runtime.mkdir()
    (project / "plain.txt").write_text("one\n", encoding="utf-8")
    made = copies.make(project, runtime, "probe")
    made.secrets = lambda: GIVEN
    files = {
        **dict.fromkeys(NAMED, "nothing inside\n"),
        "holds.txt": f"K={SECRET}\n",
        "plain.txt": "two\n",
    }
    for path, text in files.items():
        (made.root / path).parent.mkdir(exist_ok=True)
        (made.root / path).write_text(text, encoding="utf-8")
    return made


def test_the_reviews_diff_says_no_name_that_holds_the_secret(copy):
    assert QUOTED in GIVEN and SECRET in GIVEN
    said = asyncio.run(AgentRunner._diff_for_review(copy))
    assert not [one for one in GIVEN if one in said], said
    # (each file is still said to have changed: the named ones with the value hidden)
    assert said.count("no diff shown") == len(NAMED) + 1, said
    assert f"{raw.HIDDEN}.txt: new, no diff shown" in said, said
    assert "holds.txt: new, no diff shown" in said and "+two" in said, said


def test_kept_work_leaves_out_a_file_whose_name_holds_the_secret(copy):
    found = {one.path: shown for one, shown in merge.kept_work(copy, "lead")}
    assert not [path for path in found if any(one in path for one in GIVEN)], found
    assert not [shown for shown in found.values() if any(one in shown for one in GIVEN)], found
    # (one whose content holds it is named, unread; the rest is there with its diff)
    assert found["holds.txt"] == "holds.txt: changed, not shown\n", found
    assert "+two" in found["plain.txt"], found
