"""No path of a file Take in refuses for a secret given on a card - one whose content holds the
value, or whose name (a file's or a folder's) does - is told to a model: the review's brief
(`_diff_for_review`) says such a file in one fixed sentence, no path, and masks the rest with the
turn's spellings (`raw.hide`); the end check's look of kept work (`merge.kept_work`) leaves it
out, as Take in does. In the turn the value was given in, and in a later one (Fix it), where the
value is gone and the copy knows only which paths held it (`Copy.secret_held`)."""

import asyncio

import pytest

from app.agent import AgentRunner, merge
from app.agent.spawn_mixin import SECRET_NOT_SHOWN
from app.shell.commands import spellings_of
from app.workspace import copies

# Made up. A space and `&`: its URL spelling differs from it as written (JSON's would need a `\`
# or a `"`, which no Windows file name holds).
SECRET = "made up&turn-value-5150"
GIVEN = spellings_of([SECRET])  # as a turn's secrets are looked for (`given_spellings`)
QUOTED = "made%20up%26turn-value-5150"
NAMED = (f"{SECRET}.txt", f"dir-{SECRET}/f.txt", f"url-{QUOTED}.txt")
REFUSED = (*NAMED, "holds.txt")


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


@pytest.fixture
def later(copy, tmp_path):
    """The copy as a later turn has it: kept at its turn's end, with the paths that held the value
    written down (as `AgentRunner` keeps one), loaded again - its turn's values gone."""
    copy.secret_held = tuple(path for path, *_ in copy.changes() if merge._secret_in(copy, path))
    copy.save()
    loaded = copies.load(copy.project, tmp_path / "rt", "probe")
    assert sorted(loaded.secret_held) == sorted(REFUSED) and not loaded.secrets()
    return loaded


def reviewed(copy) -> str:
    said = asyncio.run(AgentRunner._diff_for_review(copy))
    assert not [one for one in GIVEN if one in said], said
    assert not [path for path in REFUSED if path in said], said
    # (each refused file is still said to have changed, in one sentence; the plain one's diff)
    assert said.count(SECRET_NOT_SHOWN) == len(REFUSED) and "+two" in said, said
    return said


def kept(copy) -> dict[str, str]:
    found = {one.path: shown for one, shown in merge.kept_work(copy, "lead")}
    assert not [path for path in REFUSED if path in found], found
    assert not [one for one in GIVEN if one in "".join([*found, *found.values()])], found
    assert "+two" in found["plain.txt"], found
    return found


def test_the_reviews_diff_names_no_file_refused_for_the_secret(copy):
    assert QUOTED in GIVEN and SECRET in GIVEN
    reviewed(copy)


def test_kept_work_leaves_out_every_file_refused_for_the_secret(copy):
    kept(copy)


def test_in_a_later_turn_the_review_names_none_of_them(later):
    reviewed(later)


def test_in_a_later_turn_kept_work_leaves_them_out(later):
    kept(later)
