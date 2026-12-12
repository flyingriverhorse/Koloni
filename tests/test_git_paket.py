"""`app.git` is a package since 0.1.11 (it was one file): what the rest of KOLONİ and its tests rely on
of it. Every name of the old file is still the package's own; every name a module of the package defines
is the package's own; and inside the package a name is read on the package when it is used, so what a
test replaces on `app.git` is what the package itself calls."""

import ast
import importlib
from pathlib import Path

import pytest

from app import git

MODULES = (
    "status",
    "copies",
    "merge",
    "secrets",
    "remote",
    "control",
    "sync",
    "shelf",
    "history",
    "first",
)
# Every top-level name of the old `app/git.py` (0.1.10), private ones too: other modules read some of
# them (`git._in`, `git._said`), and tests replace some.
NAMES = """
BRANCHES BRANCH_CHARS BRANCH_PREFIX COMMIT_SECONDS FETCH_FIRST FIELD_CHARS FILTER_KEYS GH_ENV
GIT_OWN HALF_SAID HALF_SQUASH IGNORED IGNORED_AT_ONCE KEEP_REFLOG KOLONI_ID LOCK_REASON
LOOK_SECONDS MARKS MOST_BRANCHES MOST_CARRIED MOST_LINKS MOST_LISTED NAMED_COMMITS NOT_FILES
NOT_FOUND NOT_IN NOT_TAKEN NOT_THERE NOT_WHOLE NO_ADDRESS NO_ANSWER NO_GH NO_GRAPH OLD_GIT
PUSH_OWN PUSH_SECONDS RECENT REFS REWRITTEN Refused SHARE_MESSAGE SHORT_SECONDS SNAPSHOT_MESSAGE
SNAPSHOT_SECONDS STAGED STALE_SECONDS SUBFOLDER TAIL TAKEN_IN_UNKNOWN TAKEN_IN_UNPUSHED
TEXT_MODES TOO_LONG TOO_MANY UNASKED UNASKED_ENV USERS_CONTENT WHY_CHARS _ELSEWHERE _MADE_HERE
_OWN_INDEX _UNDER_WAY _VERSIONS _above _agents_parts _branch _carried _commit_of _cut
_drop_stale_indexes _entries _entries_at _favoured _fed _from_head _from_snapshot _gh_env
_gone_under _head _hook_changed _ignored_new _in _in_the_way _into_index _kill _kolonis_links
_left _left_staged _letter _listed _logged _looking _made_on _marked _merged _names
_names_between _new_blobs _no_filters _not_rewritten _nul _on _on_a_branch _origin _origin_held
_origin_holds _origin_nots _ours _over _pattern _reflog _rewritten _said _said_or_refused _share
_slugged _snapshot _snapshot_git _snapshot_of _started _status _taken_in_unpushed _taker _text
_theirs_stand _through_link _to_commit_in _touched _tree _unlocked _unmerged _untracked
_users_content _users_heads _users_unpushed _users_worktrees _verified _version _version_of
_where _without _worktree_add _worktrees add_worktree agents_share blob_at branch_diffs
branch_look branch_name changes changes_at commit commit_branch committed_since diff diff_at
drop_branch fed_to file_at find folder_at folder_key foreign_folder forget_worktrees gh gh_repo
github_remote held_since holding ignored listed look merge_base merge_base_known merge_branch
merge_file merge_in open_pr origin_held pr_ready push_address push_one recent reopen_worktree
reported repository resolved restore_at run summary switch task_branch turn_note undo_merge_in
unpushed_count unpushed_places unsaved where
""".split()  # noqa: SIM905  (197 names: a list of them would be 197 lines)


def _trees() -> dict[str, ast.Module]:
    folder = Path(git.__file__).parent
    return {
        name: ast.parse((folder / f"{name}.py").read_text(encoding="utf-8"))
        for name in ("__init__", *MODULES)
    }


def _defined(tree: ast.Module) -> set[str]:
    """The top-level names a module defines itself (not what it imports)."""
    names: set[str] = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            names.update(target.id for target in node.targets if isinstance(target, ast.Name))
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.add(node.target.id)
    return names


def _bound(function: ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda) -> set[str]:
    """The names a function binds itself: its parameters and whatever it assigns or imports."""
    args = function.args
    every = [*args.posonlyargs, *args.args, *args.kwonlyargs, args.vararg, args.kwarg]
    names = {one.arg for one in every if one is not None}
    for node in ast.walk(function):
        if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
            names.add(node.id)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            names.update((alias.asname or alias.name).split(".")[0] for alias in node.names)
        elif (isinstance(node, ast.ExceptHandler) and node.name) or (
            isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node is not function
        ):
            names.add(node.name)
    return names


def _bare(node: ast.AST, names: set[str], local: frozenset[str], found: list[tuple[int, str]]):
    """Each read of one of `names` by its bare name in what runs when `node` is called."""
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
        local = local | frozenset(_bound(node))
    if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id in names - local:
        found.append((node.lineno, node.id))
    for child in ast.iter_child_nodes(node):
        _bare(child, names, local, found)


def test_every_name_of_the_old_file_is_the_packages_own():
    assert len(NAMES) == 197
    assert [name for name in NAMES if not hasattr(git, name)] == []
    # (and the two modules of the standard library tests reach through it: `git.shutil`, `git.time`)
    assert callable(git.shutil.which) and callable(git.time.monotonic)


def test_every_name_a_module_of_the_package_defines_is_the_packages_own():
    """A function added to a module and left out of `__init__`'s list would be no name of `app.git`."""
    trees = _trees()
    missing = [
        f"{name}.{one}"
        for name in MODULES
        for one in sorted(_defined(trees[name]))
        if getattr(git, one, None) is not getattr(importlib.import_module(f"app.git.{name}"), one)
    ]
    assert missing == []


def test_a_module_of_the_package_reads_the_packages_names_on_the_package():
    """In `status`, `copies`, `merge`, `secrets` and `remote`, what a function runs reads every name the
    package defines as `core.<name>` - looked up on `app.git` when it is used - never by the bare name
    bound in its own module: `monkeypatch.setattr(git, "PUSH_SECONDS", 0.1)` reaches `push_one` as it did
    when git was one file. (A default value and a constant made of another are read once, when their
    module is imported, as they always were.)"""
    trees = _trees()
    names = set().union(*(_defined(tree) for tree in trees.values()))
    found: list[str] = []
    for name in MODULES:
        for top in trees[name].body:
            if isinstance(top, (ast.FunctionDef, ast.AsyncFunctionDef)):
                bare: list[tuple[int, str]] = []
                local = frozenset(_bound(top))
                for statement in top.body:
                    _bare(statement, names, local, bare)
                found += [f"{name}.py:{line} {one}" for line, one in bare]
    assert found == []


def test_a_name_replaced_on_the_package_is_what_its_own_modules_call(monkeypatch, tmp_path):
    """`monkeypatch.setattr(git, "find", ...)` reaches a call made in another module of the package
    (`merge.merge_file`) and in the package's own (`repository`)."""
    monkeypatch.setattr(git, "find", lambda: None)
    with pytest.raises(git.Refused) as refused:
        git.merge_file(tmp_path, b"a\n", b"a\n", b"b\n")
    assert str(refused.value) == git.NOT_FOUND
    with pytest.raises(git.Refused):
        git.repository(tmp_path)


def test_a_name_replaced_on_the_package_is_called_by_its_own_module_too(monkeypatch, tmp_path):
    """One defined beside its caller (`remote.gh`, called by `remote.gh_repo`): the caller reads it on
    the package, not in its own module."""
    asked = []
    monkeypatch.setattr(git, "gh", lambda: asked.append("gh"))
    assert git.gh_repo(tmp_path) == (None, git.NO_GH)
    assert asked == ["gh"]
