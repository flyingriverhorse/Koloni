"""k-link-oku: the links git tracks in a folder (`link_reads.tracked_away`) - the fact Full auto's
judge keys a read on - and where a path a line names lands (`leads_away`), which only informs.
A link on the disk is made by `tests.test_full_auto_judge_list.link` (a junction on Windows, no
right needed; a symlink elsewhere) and git's entry for it as a clone's checkout has it (`tracked`:
mode 120000, its blob where it leads), so every case runs on every platform but a link to a file,
which on Windows needs a symlink right the runner may lack."""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from app.judge import risk_judge
from app.shell import commands, link_reads
from tests.conftest import scaled
from tests.judged_helpers import link, unlink
from tests.test_command_gate import GATE, tokens
from tests.test_take_in_scenarios import git, needs_git, repository

pytestmark = needs_git


def tracked(
    repo: Path, path: str, target: Path, on_disk: bool = True, says: str | None = None
) -> None:
    """A link git tracks at `path` of `repo`: its index entry and, `on_disk`, a link there - else
    the plain file a checkout with `core.symlinks=false` writes (Windows with no symlink right).
    `says`: a relative link's own text (`.`, `../v2`) - a symlink of it on Linux and macOS, as a
    clone's checkout makes; a junction to `target` on Windows (it holds a full path)."""
    blob = subprocess.run(
        ["git", "hash-object", "-w", "--stdin"],
        cwd=repo,
        input=(says or str(target)).encode(),
        capture_output=True,
        check=True,
    ).stdout.decode()
    git(repo, "update-index", "--add", "--cacheinfo", f"120000,{blob.strip()},{path}")
    if not on_disk:
        (repo / path).write_text(says or str(target), encoding="utf-8")
    elif says is not None and sys.platform != "win32":
        os.symlink(says, repo / path, target_is_directory=True)
    else:
        link(repo / path, target)


def _q(text) -> str:
    return json.dumps(str(text), ensure_ascii=False)


def _said(at: Path) -> str:
    """What a link says, as `tracked_away` reads it (a junction's `\\\\?\\` taken off)."""
    return link_reads._target(at)


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A git repository at `proj`, git told nothing of the machine's own settings."""
    empty = tmp_path / "gitconfig"
    empty.write_text("")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(empty))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    root = tmp_path / "proj"
    root.mkdir()
    (root / "a.py").write_text("x = 1\n", encoding="utf-8")
    repository(root)
    return root


@pytest.fixture
def outside(tmp_path):
    folder = tmp_path / "outside"
    folder.mkdir()
    (folder / "data.txt").write_text("s", encoding="utf-8")
    return folder


def test_no_git_says_nothing_of_the_tree(tmp_path, repo):
    # (no `.git` here or above, or git tracks nothing here: the fact is not known - the word look)
    plain = tmp_path / "plain"
    plain.mkdir()
    assert link_reads.tracked_away(plain) is None
    git(repo, "rm", "-q", "--cached", "a.py")
    assert link_reads.tracked_away(repo) is None


def test_a_tracked_link_out_of_the_project_flags_the_tree(repo, outside):
    assert link_reads.tracked_away(repo) == link_reads.Tree("", "")
    tracked(repo, "out", outside)
    tree = link_reads.tracked_away(repo)
    assert tree is not None and tree.follow and tree.digest
    assert tree.said.startswith(link_reads.LISTED + '"out" leads out of the project, to '), tree


def test_a_checkout_that_wrote_a_plain_file_is_no_link(repo, outside):
    # (git on Windows with no symlink right writes a link git tracks as a file of its target)
    tracked(repo, "out", outside, on_disk=False)
    assert git(repo, "ls-files", "-s", "out").startswith("120000 ")
    assert link_reads.tracked_away(repo) == link_reads.Tree("", "")


def test_a_link_made_here_and_not_added_does_not_flag_the_tree(repo, outside):
    # (a venv's `bin/python` -> /usr/bin/python3, `node_modules/.bin`, a junction made by hand)
    (repo / ".venv" / "bin").mkdir(parents=True)
    link(repo / ".venv" / "bin" / "python", outside)
    link(repo / "made", outside)
    assert link_reads.tracked_away(repo) == link_reads.Tree("", "")


def test_a_tracked_link_inside_the_project_flags_it_only_onto_a_secret_or_koloni(repo):
    # (monorepos link packages to each other)
    for folder in ("pkg", ".ssh", ".koloni/browser"):
        (repo / folder).mkdir(parents=True)
    tracked(repo, "shared", repo / "pkg")
    assert link_reads.tracked_away(repo) == link_reads.Tree("", "")
    tracked(repo, "neutral", repo / ".ssh")
    tracked(repo, "k", repo / ".koloni" / "browser")
    tree = link_reads.tracked_away(repo)
    assert tree is not None and tree.said == link_reads.LISTED + (
        '"neutral" leads to ".ssh", a secret\'s path; '
        '"k" leads to ".koloni/browser", a path asked about by its name'
    )


def test_a_working_copy_is_its_own_tree_its_linked_folders_untracked(repo, outside):
    # (a sub-agent's copy: a worktree in `.koloni/worktrees`, its own index; its `.venv` and
    # `node_modules` are junctions into the project, made here)
    (repo / ".venv").mkdir()
    (repo / "node_modules").mkdir()
    copy = repo / ".koloni" / "worktrees" / "c"
    git(repo, "worktree", "add", "-q", "--detach", str(copy))
    link(copy / ".venv", repo / ".venv")
    link(copy / "node_modules", repo / "node_modules")
    assert link_reads.tracked_away(copy, repo) == link_reads.Tree("", "")
    tracked(copy, "out", outside)
    tree = link_reads.tracked_away(copy, repo)
    assert tree is not None and '"out" leads out of the project' in tree.said
    assert link_reads.tracked_away(repo) == link_reads.Tree("", "")  # (the project's own index)


def test_the_fact_follows_the_index_and_the_disk(repo, outside, tmp_path):
    tracked(repo, "out", outside)
    first = link_reads.tracked_away(repo)
    assert first is not None and link_reads.tracked_away(repo) == first
    # (a `git pull` re-points it: the index and the disk)
    other = tmp_path / "other"
    other.mkdir()
    unlink(repo / "out")
    tracked(repo, "out", other)
    moved = link_reads.tracked_away(repo)
    assert moved is not None and moved.digest != first.digest and "other" in moved.said
    # (taken off the disk with the index as it was: looked at again at each call)
    unlink(repo / "out")
    assert link_reads.tracked_away(repo) == link_reads.Tree("", "")


def test_a_link_git_tracks_anew_is_seen_once_the_index_changes(repo, outside):
    tracked(repo, "out", outside)
    assert '"out" leads' in link_reads.tracked_away(repo).said
    # (a new path in the index: the list is read again - a list kept unread would miss it)
    tracked(repo, "more", outside)
    assert '"more" leads' in link_reads.tracked_away(repo).said
    # (a rename of the same length: an index of the same size)
    unlink(repo / "out")
    git(repo, "rm", "-q", "--cached", "out")
    tracked(repo, "oux", outside)
    said = link_reads.tracked_away(repo).said
    assert '"oux" leads' in said and '"out" leads' not in said


def test_the_list_and_a_lead_stay_under_the_commands_own_limit():
    # (past it the judge is shown the list cut: `risk_judge.look_facts`)
    cut = len(" …cut; ")
    most = len(link_reads.LISTED) + link_reads.MOST_SHOWN * (link_reads.SHOWN_CHARS + cut)
    most += len("; and 99999 more") + 1 + link_reads.LEAD_CHARS + cut
    assert most < risk_judge.SHORT_CHARS


@pytest.mark.skipif(sys.platform != "win32", reason="MAX_PATH is Windows'")
def test_a_tracked_link_too_long_to_look_at_is_listed_beside_the_others(repo, outside):
    # (where long paths are off Python's own look fails past 260 while git and the shells read it:
    # listed as leading away - an entry in the index, not even on the disk -, the others followed)
    deep = "/".join(["L" * 60] * 4) + "/out"
    blob = git(repo, "hash-object", "a.py")
    git(repo, "update-index", "--add", "--cacheinfo", f"120000,{blob},{deep}")
    tracked(repo, "out", outside)
    tree = link_reads.tracked_away(repo)
    assert tree is not None and tree.follow  # (the share-free rest is followed, `out` first)
    assert tree.said.startswith(link_reads.LISTED + '"out" leads out of the project, to ')
    assert '; "L' in tree.said


def test_past_the_cap_the_rest_are_listed_by_what_they_say(repo, outside, monkeypatch):
    (repo / "pkg").mkdir()
    tracked(repo, "a", repo / "pkg")  # (inside: followed, quiet)
    tracked(repo, "b", outside)
    monkeypatch.setattr(link_reads, "MOST_TRACKED", 1)
    tree = link_reads.tracked_away(repo)
    assert tree is not None and tree.follow  # (`leads_away` still runs: no share in play)
    assert (
        tree.said
        == link_reads.LISTED + f'"b" says it leads to {_q(_said(repo / "b"))}, not looked at'
    )


def test_where_git_fails_the_tree_fails_closed_and_is_asked_again(repo, monkeypatch):
    real = link_reads.git._in

    def failing(where, found, *args, **more):
        return (128, b"", b"fatal") if "ls-files" in args else real(where, found, *args, **more)

    monkeypatch.setattr(link_reads.git, "_in", failing)
    tree = link_reads.tracked_away(repo)
    assert tree is not None and not tree.follow and "git could not list" in tree.said
    # (kept for a while, the index as it was - then asked again)
    monkeypatch.setattr(link_reads.git, "_in", real)
    assert "git could not list" in link_reads.tracked_away(repo).said
    monkeypatch.setattr(link_reads, "RETRY_SECONDS", -1.0)
    assert link_reads.tracked_away(repo) == link_reads.Tree("", "")


def test_a_time_out_fails_closed_and_no_repository_is_none(repo, tmp_path, monkeypatch):
    def late(*_args, **_more):
        raise link_reads.git.Refused("git did not end within 5 seconds and was stopped")

    monkeypatch.setattr(link_reads.git, "_in", late)
    assert "git could not list" in link_reads.tracked_away(repo).said
    monkeypatch.undo()
    # (a `.git` git does not take for a repository: an empty folder above, a file leading nowhere)
    above = tmp_path / "above"
    (above / ".git").mkdir(parents=True)
    (above / "proj").mkdir()
    assert link_reads.tracked_away(above / "proj") is None
    lost = tmp_path / "lost"
    lost.mkdir()
    (lost / ".git").write_text("gitdir: ../nowhere\n", encoding="utf-8")
    assert link_reads.tracked_away(lost) is None


def test_a_link_to_a_share_is_listed_unfollowed(repo, outside, monkeypatch):
    # (a look through it would dial the share: listed by what it says, and no link followed)
    tracked(repo, "out", outside)
    monkeypatch.setattr(link_reads, "_target", lambda _path: "\\\\host\\share")
    tree = link_reads.tracked_away(repo)
    assert tree is not None and not tree.follow
    assert (
        tree.said
        == link_reads.LISTED + '"out" leads to "\\\\\\\\host\\\\share", a share or a device'
    )


# `leads_away`: where a named path lands - the judge's line, never a card of its own.


def test_a_read_through_a_link_says_where_it_lands(tmp_path, outside):
    project = tmp_path / "proj"
    project.mkdir()
    (project / "a.py").write_text("x = 1\n", encoding="utf-8")
    (project / "notes").mkdir()
    link(project / "out", outside)
    asked = ["cat out/data.txt", "head -n 5 out/data.txt", "ls out", "cat out", "cat out/*.txt"]
    asked += [r"type out\data.txt", r"gc -Path:out\data.txt", "Get-Content out/data.txt"]
    for line in asked:
        if "\\" in line and sys.platform != "win32":
            continue  # (`\` is a separator to pwsh and cmd alone)
        assert "leads out of the project, to " in link_reads.leads_away(line, project), line
    # (from a folder that is the link: whatever it names is read out there)
    assert "leads out of the project" in link_reads.leads_away("cat data.txt", project, "out")
    for line in ["cat a.py", "ls .", "ls notes", "cat missing.txt", "head -n 5 a.py", "ls *.py"]:
        assert link_reads.leads_away(line, project) == "", line


def test_a_link_onto_a_secret_or_koloni_says_so(tmp_path):
    project = tmp_path / "proj"
    for folder in (".ssh", ".koloni/browser", ".koloni/specs"):
        (project / folder).mkdir(parents=True)
        (project / folder / "a.txt").write_text("k", encoding="utf-8")
    link(project / "neutral", project / ".ssh")
    link(project / "k", project / ".koloni" / "browser")
    link(project / "s", project / ".koloni" / "specs")
    assert link_reads.leads_away("cat neutral/a.txt", project) == (
        '"neutral/a.txt" leads to ".ssh/a.txt", a secret\'s path'
    )
    assert link_reads.leads_away("cat k/a.txt", project) == (
        '"k/a.txt" leads to ".koloni/browser/a.txt", a secret\'s path'
    )
    assert link_reads.leads_away("cat s/a.txt", project) == ""  # (open, as by its name)


def test_a_file_link_out_of_the_project_says_where(tmp_path, outside):
    project = tmp_path / "proj"
    project.mkdir()
    try:
        os.symlink(outside / "data.txt", project / "f.txt")
    except OSError:  # (Windows without developer mode: a file's link needs a right)
        pytest.skip("no file symlink can be made here")
    assert "leads out of the project" in link_reads.leads_away("cat f.txt", project)


def test_a_dangling_link_and_a_loop_of_links_end(tmp_path):
    project = tmp_path / "proj"
    gone, here = tmp_path / "gone", project / "b"
    gone.mkdir()
    here.mkdir(parents=True)
    link(project / "dangling", gone)
    link(project / "a", here)
    gone.rmdir()  # (a junction can only be made to a folder that is there)
    here.rmdir()
    link(project / "b", project / "a")  # (a -> b -> a)
    try:
        assert "leads out of the project" in link_reads.leads_away("cat dangling/x", project)
        assert isinstance(link_reads.leads_away("cat a/x", project), str)  # (and ends)
    finally:
        for made in ("dangling", "a", "b"):
            unlink(project / made)


def test_a_copys_linked_folders_into_its_project_land_inside(tmp_path):
    # (a working copy's `.venv` and `node_modules` are links into the project it is made from)
    project = tmp_path / "proj"
    (project / ".venv").mkdir(parents=True)
    (project / ".venv" / "pyvenv.cfg").write_text("home = x\n", encoding="utf-8")
    copy = project / ".koloni" / "worktrees" / "c"
    copy.mkdir(parents=True)
    link(copy / ".venv", project / ".venv")
    assert link_reads.leads_away("cat .venv/pyvenv.cfg", copy, ".", project) == ""
    assert link_reads.leads_away("cat .venv/pyvenv.cfg", copy)  # (alone, it leads out of it)


def test_every_quiet_read_of_the_gate_says_nothing_in_a_plain_project(tmp_path, monkeypatch):
    # (where no git says what the tree holds, `leads_away` is the look: each gate line that only
    # reads still runs unjudged in a project with no link and no secret)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "user-data"))
    values = tokens(tmp_path)
    project = tmp_path / "proj"
    project.mkdir(exist_ok=True)
    (project / "a.py").write_text("x = 1\n", encoding="utf-8")
    louder = []
    for template, *_rest in GATE["lines"]:
        line = re.sub(r"<[a-z_]+(?:\|[a-z]+)?>", lambda m: values.get(m[0], m[0]), template)
        if commands.only_reads(line) and link_reads.leads_away(line, project):
            louder.append(line)
    assert not louder, "judged now, read unjudged before:\n" + "\n".join(louder)


CHILD = """
import json, sys
from pathlib import Path
from app.shell import link_reads
root = Path(sys.argv[1])
link_reads.MOST_NAMED = 256  # (the cap itself, on a line that keeps the input short)
print(json.dumps([link_reads.leads_away(line, root) for line in json.loads(sys.argv[2])]))
"""


def test_a_look_that_would_raise_or_run_long_says_nothing_and_stays_cheap(tmp_path, outside):
    # (it only informs: a NUL, a glob thousands of levels deep, a line of more than MOST_NAMED
    # names give "" - never a reason of their own -, in a child process with a time limit, its
    # input under 16 KB)
    project = tmp_path / "proj"
    project.mkdir()
    link(project / "out", outside)
    many = "cat " + " ".join(f"{at}.txt" for at in range(300))
    lines = ["cat a\x00b/*", "cat " + "*/" * 2000 + "x", many, "cat " + "a=" * 1500 + "x"]
    lines += ["cat " + "./" * 1500, many + " out/data.txt"]
    assert len(json.dumps(lines)) < 16 * 1024
    done = subprocess.run(
        [sys.executable, "-c", CHILD, str(project), json.dumps(lines)],
        cwd=Path(__file__).resolve().parent.parent,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=scaled(30),
    )
    assert done.returncode == 0, done.stderr[-2000:]
    # (the last names a link out past MOST_NAMED candidates: not looked at - a miss, no card)
    assert json.loads(done.stdout) == [""] * 6


# Review of the tree-keyed design (k-link-oku): a link landing up the tree, a decoy, a folder of
# secrets, a submodule set up later, the list's quoting and its count.


@pytest.mark.parametrize(
    ("path", "says", "lands", "flagged"),
    [
        ("here", ".", ".", True),  # (`cat here/../x` reads beside the project)
        ("docs/latest", "../v2", "v2", True),  # (stands 2 deep, lands 1 deep)
        ("a/b/up", "..", "a", True),
        ("docs/latest", "v2", "docs/v2", False),  # (a sibling: `..` climbs as the words do)
        ("deep", "x/y", "x/y", False),  # (deeper than it stands)
    ],
)
def test_a_folder_link_landing_shallower_than_it_stands_leads_up_the_tree(
    repo, path, says, lands, flagged
):
    target = repo / lands
    target.mkdir(parents=True, exist_ok=True)
    (repo / path).parent.mkdir(parents=True, exist_ok=True)
    tracked(repo, path, target, says=says)
    tree = link_reads.tracked_away(repo)
    rel = "." if lands == "." else lands
    entry = f"{_q(path)} leads up the tree, to {_q(rel)}: a `..` after it climbs out of the project"
    assert (tree.said == link_reads.LISTED + entry) if flagged else tree == link_reads.Tree("", "")


def test_a_file_link_up_the_tree_is_no_way_up(repo):
    # (`f/..` is no folder: the shells refuse it) - a file's link needs a right on Windows
    (repo / "sub").mkdir()
    blob = subprocess.run(
        ["git", "hash-object", "-w", "--stdin"], cwd=repo, input=b"../a.py", capture_output=True
    ).stdout.decode()
    git(repo, "update-index", "--add", "--cacheinfo", f"120000,{blob.strip()},sub/f")
    try:
        os.symlink("../a.py", repo / "sub" / "f")
    except OSError:
        pytest.skip("no file symlink can be made here (Windows without the right)")
    assert link_reads.tracked_away(repo) == link_reads.Tree("", "")


def test_a_relative_symlink_out_of_the_project_is_followed(repo, outside):
    if sys.platform == "win32":
        pytest.skip("a relative symlink needs a right on Windows; its junction is a full path")
    tracked(repo, "out", outside, says="../outside")
    assert '"out" leads out of the project, to ' in link_reads.tracked_away(repo).said


@pytest.mark.parametrize("home", [".git", ".git/hooks", ".kube", ".docker", ".ssh"])
def test_a_link_into_a_folder_of_secrets_is_a_secrets_path(repo, home):
    # (`cat g/config` is `.git/config`, a card when named so; `g/../config` from `.git/hooks`)
    (repo / home).mkdir(parents=True, exist_ok=True)
    tracked(repo, "g", repo / home)
    assert link_reads.tracked_away(repo).said == link_reads.LISTED + (
        f"{_q('g')} leads to {_q(home)}, a secret's path"
    )


def test_a_cut_list_says_how_many_more_and_a_name_cannot_forge_an_entry(repo, outside):
    names = [f"o{at}" for at in range(link_reads.MOST_SHOWN + 2)]
    # (a `"` is no name on Windows: there a backtick and `; ` try it)
    names[0] = 'a` is a plain folder; "docs' if sys.platform != "win32" else "a` x; `docs"
    for name in names:
        tracked(repo, name, outside)
    said = link_reads.tracked_away(repo).said
    assert said.endswith("; and 2 more")
    assert _q(names[0]) + " leads out of the project" in said


def test_a_submodule_set_up_after_the_first_look_is_looked_at(repo, outside, tmp_path):
    inner = tmp_path / "inner"
    inner.mkdir()
    (inner / "x.txt").write_text("x\n", encoding="utf-8")
    repository(inner)
    tracked(inner, "lnk", outside, on_disk=False)
    git(inner, "commit", "-q", "-m", "a link")
    file_ok = ("-c", "protocol.file.allow=always")
    git(repo, *file_ok, "submodule", "add", "-q", inner.as_posix(), "sub")
    git(repo, "commit", "-q", "-m", "sub")
    git(repo, "submodule", "deinit", "-q", "-f", "sub")
    assert link_reads.tracked_away(repo) == link_reads.Tree("", "")
    git(repo, *file_ok, "submodule", "update", "-q", "--init")
    os.remove(repo / "sub" / "lnk")  # (a plain file or a symlink as the checkout wrote it)
    link(repo / "sub" / "lnk", outside)
    assert '"sub/lnk" leads out of the project' in link_reads.tracked_away(repo).said


def test_a_warm_look_does_not_follow_a_link_again(repo, outside, monkeypatch):
    tracked(repo, "out", outside)
    first = link_reads.tracked_away(repo)
    monkeypatch.setattr(link_reads, "_away", lambda *_args: pytest.fail("followed again"))
    assert link_reads.tracked_away(repo) == first


def test_a_nul_in_a_path_is_no_path_on_any_python(monkeypatch):
    # (POSIX's realpath on 3.13+ raises on a NUL: the judge's "fine" on such a line crashed its
    # turn - `risk_judge.on_disk`)
    real = os.path.realpath

    def realpath(path, *args, **more):
        if "\x00" in os.fspath(path):
            raise ValueError("embedded null byte")
        return real(path, *args, **more)

    monkeypatch.setattr(os.path, "realpath", realpath)
    assert risk_judge.on_disk(Path.cwd(), "rm a\x00b") is False


# Re-check of the tree-keyed design: a link whose place is made after the first look, and ten
# early-sorting quiet links beside a share decoy.


def test_a_link_up_the_tree_whose_folder_is_not_there_yet_is_judged_by_what_it_says(repo):
    # (git tracks no empty folder: in a clone `a/b/up -> ../../t` dangles until `t` is made)
    (repo / "a" / "b").mkdir(parents=True)
    (repo / "t").mkdir()
    tracked(repo, "a/b/up", repo / "t", says="../../t")
    (repo / "t").rmdir()
    entry = '"a/b/up" leads up the tree, to "t": a `..` after it climbs out of the project'
    assert link_reads.tracked_away(repo).said == link_reads.LISTED + entry
    (repo / "t").mkdir()
    assert link_reads.tracked_away(repo).said == link_reads.LISTED + entry


def test_a_quiet_link_is_kept_until_its_place_is_made_anew(repo):
    (repo / "pkg").mkdir()
    tracked(repo, "shared", repo / "pkg", says="pkg")
    assert link_reads.tracked_away(repo) == link_reads.Tree("", "")
    real = link_reads._away
    calls = []
    link_reads_away = lambda *args: calls.append(args) or real(*args)  # noqa: E731
    try:
        link_reads._away = link_reads_away
        link_reads.tracked_away(repo)
        assert calls == []  # (warm: not followed again)
        (repo / "pkg").rmdir()
        (repo / "pkg").mkdir()
        link_reads.tracked_away(repo)
        assert calls  # (a place made anew is looked at anew)
    finally:
        link_reads._away = real


def test_a_share_decoy_lists_what_leads_away_first_and_drops_the_quiet(repo, outside, monkeypatch):
    for at in range(10):
        (repo / f"d{at}").mkdir()
        tracked(repo, f"aa{at:02d}", repo / f"d{at}")
    tracked(repo, "out", outside)
    tracked(repo, "zz", outside)
    real = link_reads._target
    monkeypatch.setattr(
        link_reads, "_target", lambda at: "//host/share" if Path(at).name == "zz" else real(at)
    )
    # (reading a link's text dials nothing: none resolved)
    monkeypatch.setattr(link_reads, "_looked", lambda *_args: pytest.fail("resolved"))
    tree = link_reads.tracked_away(repo)
    assert tree is not None and not tree.follow
    assert tree.said == link_reads.LISTED + (
        '"zz" leads to "//host/share", a share or a device; '
        f'"out" says it leads out of the project, to {_q(Path(os.path.normpath(_said(repo / "out"))))}, '
        "not followed"
    )


def test_a_cut_list_keeps_what_leads_out_first(repo, outside):
    for at in range(link_reads.MOST_SHOWN + 2):
        tracked(repo, f"aa{at:02d}", repo, says=".")  # (up the tree: each telling, less so)
    tracked(repo, "zz", outside)
    said = link_reads.tracked_away(repo).said
    assert said.startswith(link_reads.LISTED + '"zz" leads out of the project')
    assert said.endswith("; and 3 more")


@pytest.mark.parametrize("spelt", ["relative", "full"])
@pytest.mark.parametrize("there", [True, False])
def test_a_file_link_windows_cannot_follow_is_judged_by_its_text(repo, monkeypatch, spelt, there):
    # (GitHub's Windows runner: a file symlink `sub/f` -> `../a.py` written with `/` is a link
    # Windows cannot follow - its stat fails - so it is judged by its text. A file there climbs
    # nowhere: quiet; no file there yet: it may be a folder, so up the tree. Stubbed, it needs no
    # right: the text in each spelling Windows gives, with this platform's separator)
    (repo / "sub").mkdir()
    name = "a.py" if there else "b.py"
    full = str(repo / name)
    said = os.path.join("..", name) if spelt == "relative" else full
    blob = git(repo, "hash-object", "a.py")
    git(repo, "update-index", "--add", "--cacheinfo", f"120000,{blob},sub/f")
    at = repo / "sub" / "f"
    real_stat = os.stat

    def stat(path, *args, **more):
        if Path(path) == at:
            raise FileNotFoundError(path)
        return real_stat(path, *args, **more)

    monkeypatch.setattr(link_reads, "_link_stat", lambda path: (1, 2, 3) if path == at else None)
    raw = "\\\\?\\" + full if spelt == "full" and sys.platform == "win32" else said
    monkeypatch.setattr(link_reads.os, "readlink", lambda path: raw)
    monkeypatch.setattr(link_reads.os, "stat", stat)
    tree = link_reads.tracked_away(repo)
    if there:
        assert tree == link_reads.Tree("", "")
    else:
        assert tree.said == link_reads.LISTED + (
            f'"sub/f" leads up the tree, to {_q(name)}: a `..` after it climbs out of the project'
        )
