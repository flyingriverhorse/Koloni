"""The push question's look at the secrets a push sends reads what the remote itself holds (the s3a
fix round, the sibling's finding (b)): `refs/remotes/<remote>/*` are files any script may write, and
one forged at HEAD hid a `.env` from the question - its yes then pushed it. The git tool's push and
a push line an agent types share this look (`JudgeMixin._push_leave` → `_secrets_of`)."""

import shutil
import subprocess

import pytest

from app.agent.judge_mixin import _secrets_sent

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
    assert _secrets_sent(repo, "HEAD", "origin") == [".env"]
    # (what the remote does hold is not read again)
    git(repo, "push", "-q", "origin", "feat")
    assert _secrets_sent(repo, "HEAD", "origin") == []
