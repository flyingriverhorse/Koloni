"""A push's secrets as the remote itself holds them (the s3a fix round, the sibling's finding (b)):
`refs/remotes/<remote>/*` are files any script may write, and one forged at HEAD hid a `.env` from
the push question - its yes then pushed it. Nothing reaches origin before the question's yes (A1):
after it, the remote's own answer is read (`unshown_secrets`) and a secret the question was not
shown is asked again, shown it (`RiskJudgeMixin._push_goes`). The git tool's push and a push line
an agent types share this way."""

import shutil
import subprocess

import pytest

from app.agent.judge_mixin import _secrets_sent, unshown_secrets

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git is not on this machine")


def git(where, *args):
    found = subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
        cwd=where,
        capture_output=True,
        text=True,
        check=True,
    )
    return found.stdout.strip()


def test_a_forged_remote_tracking_ref_hides_no_secret(tmp_path):
    origin, repo = tmp_path / "origin.git", tmp_path / "repo"
    git(tmp_path, "init", "-q", "--bare", str(origin))
    git(tmp_path, "init", "-q", str(repo))
    (repo / "a.txt").write_text("a\n")
    git(repo, "add", "a.txt")
    git(repo, "commit", "-q", "-m", "first")
    git(repo, "remote", "add", "origin", str(origin))
    git(repo, "push", "-q", "origin", "HEAD:refs/heads/main")
    git(repo, "switch", "-q", "-c", "feat")
    (repo / ".env").write_text("TOKEN=made-up\n")
    git(repo, "add", "-f", ".env")
    git(repo, "commit", "-q", "-m", "a secret")
    git(repo, "update-ref", "refs/remotes/origin/x", "HEAD")  # (a script's forged ref)
    assert _secrets_sent(repo, "HEAD", "origin") == []  # (the look before the question: forged)
    assert _secrets_sent(repo, "HEAD", "origin", remote_held=True) == [".env"]
    push = {"root": str(repo), "tip": git(repo, "rev-parse", "HEAD"), "remote": "origin"}
    assert unshown_secrets(push, ()) == [".env"]
    assert unshown_secrets(push, (".env",)) == []  # (shown: no question again)
    # (what the remote does hold is not read again)
    git(repo, "push", "-q", "origin", "feat")
    assert _secrets_sent(repo, "HEAD", "origin", remote_held=True) == []
