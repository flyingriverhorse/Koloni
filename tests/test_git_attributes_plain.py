"""A .gitattributes that only says line ends or what is no text holds no work on its card
(`git.merge._plain_attributes`); one that names a program or a merge driver does."""

import itertools
import subprocess

from app import git
from app.workspace import copies
from tests.test_chat_flow import text
from tests.test_claim_scenarios import write
from tests.test_dal_takim import committed, on_branch, repo, runtime  # noqa: F401  (fixtures)
from tests.test_git_view import run
from tests.test_spawn import step
from tests.test_take_in_scenarios import LONG, needs_git
from tests.test_take_in_tool import model_of, result_of, take

pytestmark = needs_git


def test_gitattributes_of_line_ends_alone_hold_no_branch(repo, runtime):
    def special(new, old=None, name=".gitattributes"):
        if old is not None:
            (repo / name).write_bytes(old)
            run(repo, "add", "-A")
            run(repo, "commit", "-qm", "attributes")
        copy = copies.make_branch(repo, runtime, f"agent{next(count)}", "x")
        if new is None:
            (copy.root / name).unlink()
            run(copy.root, "commit", "-qam", "gone")
        else:
            (copy.root / name).write_bytes(new)
            committed(copy, name)
        return git.branch_look(repo, copy.branch)["special"]

    count = itertools.count(1)
    plain = (
        b"# line ends\r\n\r\n* text=auto\r\n*.cmd text eol=crlf\r\n*.png binary\n*.x -text !text"
    )
    assert special(plain) == []
    for line in (
        b"*.a filter=lfs",
        b"*.a text diff=x",
        b"*.a merge=union",
        b"*.a -diff",
        b"*.a ident",
        b"*.a working-tree-encoding=UTF-16",
        b"[attr]text filter=x",
        b"[attr]x text",
        b'"a b" text filter=x',
        b"*.a text\x0bfilter=x",
        b"*.a text\rfilter=x",
        b"*.a",
    ):
        assert special(plain + b"\n" + line) == [".gitattributes"], line
    assert special(b"*.a text", name=".lfsconfig") == [".lfsconfig"]
    assert special(b"*.a text\n", old=b"*.b text\n") == []
    # (the project's own filter taken out, or its file)
    assert special(b"*.a text\n", old=b"*.b filter=lfs\n") == [".gitattributes"]
    assert special(None) == [".gitattributes"]


def test_two_gitattributes_whose_names_read_alike_wait(repo):
    # (b"\xff" and b"\xef\xbf\xbd" decode to one name: the plain one stood for both)
    def sent(said, *args):
        return subprocess.run(
            ["git", *args], cwd=repo, input=said, capture_output=True, check=True
        ).stdout.strip()

    entries = [
        b"040000 tree "
        + sent(b"100644 blob " + blob + b"\t.gitattributes\n", "mktree")
        + b"\t"
        + at
        for at, blob in (
            (b"\xff", sent(b"* filter=x\n", "hash-object", "-w", "--stdin")),
            (b"\xef\xbf\xbd", sent(b"* text\n", "hash-object", "-w", "--stdin")),
        )
    ]
    tree = sent(sent(None, "ls-tree", "HEAD") + b"\n" + b"\n".join(entries) + b"\n", "mktree")
    tip = sent(b"odd\n", "commit-tree", tree.decode(), "-p", "HEAD").decode()
    run(repo, "branch", "odd", tip)
    assert git.branch_look(repo, "odd")["special"] == ["\ufffd/.gitattributes"]


def test_the_orchestrator_takes_in_work_with_a_gitattributes_of_line_ends(
    make_client, wait_run, repo
):
    client, cid, run_id = on_branch(
        make_client,
        repo,
        [step(write(".gitattributes", "*.cmd text eol=crlf\n", "w")), text("A done")],
        then=[take(id="t")],
    )
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert [merge["status"] for merge in snap["merges"]] == ["applied"], result_of(
        model_of(client), "t"
    )
    assert (repo / ".gitattributes").read_text() == "*.cmd text eol=crlf\n"
