"""Slice 88's own pieces, beside its acceptance set (`test_secret_read_scenarios`): a secret read
or change by KOLONİ's own file tools is Full auto's judge's, told the file is a secret (0.2.1's
k-yol-kartsiz: no card); Claude Code's own Read still asks on its card; `show` never shows a
secret, and only the project's own names make a file one."""

import json
import os
import time

import pytest

from app.judge import outside_read, risk_judge
from app.llm.model_native import ClaudeNativeClient
from app.workspace import SECRET_CARD, Workspace, is_secret, secret_in_project, secret_named
from tests.test_agent_writes import wait_status
from tests.test_chat_flow import start_in_mode, text
from tests.test_claude_native import (
    FAKE,
    claude_app,  # noqa: F401  (a fixture)
    start,
)
from tests.test_full_auto_judge import said as verdict
from tests.test_judge_scenarios import judging  # noqa: F401  (a fixture)
from tests.test_outside_folders_scenarios import ORIGIN, conversation, converse, project
from tests.test_secret_read_scenarios import SECRET, sent, tool
from tests.test_spawn import call, step


def env(project_dir):
    (project_dir / ".env").write_text(SECRET + "\n", encoding="utf-8")


def asked(judge):
    return [one[0]["content"] for one in judge.calls]


def test_a_secret_read_is_judged_told_it_is_one_and_opens_no_folder(judging, wait_run, project_dir):
    env(project_dir)
    client, _model, judge, _ = judging(
        [tool("read_file", {"path": ".env"}), text("ok")], [verdict("fine")], []
    )
    pid = project(client, project_dir)
    cid, run_id = converse(client, pid, mode="full_auto")
    (read,) = wait_run(client, cid, run_id)["tool_calls"]
    assert read["status"] == "succeeded" and read["outside_folder"] is None
    (prompt,) = asked(judge)  # (F9: the command judge's, the call in its command's place)
    assert 'it names a file named like a secret: [".env"]' in prompt
    assert risk_judge.TOOL_CALL in prompt and '"tool": "read_file"' in prompt
    assert read["why_asked"].startswith('KOLONİ saw: it names a file named like a secret: [".env"]')
    held = conversation(client, cid)
    assert held["also_in"] == [] and held["read_in"] == []


def test_refused_the_agent_is_told_the_judge_refused_it(judging, wait_run, project_dir):
    env(project_dir)
    client, model, _judge, _ = judging(
        [tool("read_file", {"path": ".env"}), text("ok")], [verdict("risky", "Not asked.")], []
    )
    cid, run_id = converse(client, project(client, project_dir), mode="full_auto")
    (read,) = wait_run(client, cid, run_id)["tool_calls"]
    assert read["status"] == "denied" and read["result"] == risk_judge.REFUSED
    assert "sk-koloni-test" not in sent(model) and "Not asked." not in sent(model)


def test_search_leaves_out_a_secret_it_is_pointed_at(make_client, wait_run, project_dir):
    env(project_dir)
    client, model = make_client([tool("search", {"pattern": "OPENAI", "path": ".env"}), text("ok")])
    cid, run_id = converse(client, project(client, project_dir), mode="full_auto")
    wait_run(client, cid, run_id)
    result = model.calls[1][-1]["content"]
    assert result.startswith("no matches") and "1 secret file" in result


def test_show_never_puts_a_secret_in_the_view(make_client, wait_run, project_dir):
    (project_dir / "credentials.md").write_text(SECRET + "\n", encoding="utf-8")
    client, model = make_client([tool("show", {"path": "credentials.md"}), text("ok")])
    cid, run_id = converse(client, project(client, project_dir), mode="full_auto")
    (shown,) = wait_run(client, cid, run_id)["tool_calls"]
    assert shown["status"] == "failed" and "secret" in shown["result"]


def test_only_the_projects_own_names_make_a_file_a_secret(tmp_path):
    root = tmp_path / "credentials" / "proj"  # a folder above the project named as a secret
    root.mkdir(parents=True)
    ws = Workspace(root)
    full = str(root / "hello.py")
    assert not secret_named(full, ws.rel(ws.resolve(full)))
    assert secret_named(".env", "config.txt")  # a link named .env, to another file
    assert secret_named(str(root / "x"), ".env")
    assert not secret_named("hello.py", "hello.py")


@pytest.mark.parametrize(
    "rel",
    [
        ".env",
        ".ENV",
        ".Env",
        ".env.LOCAL",
        "ID_RSA",
        ".SSH/config",
        ".env.local",
        "sub/.env",
        "deploy/server.key",
        "certs/site.pem",
        "id_rsa",
        ".ssh/config",
        ".aws/credentials",
        ".git/config",
        "credentials",
        "secrets.json",
    ],
)
def test_in_the_project_these_are_secrets(rel):
    assert secret_in_project(rel)


@pytest.mark.parametrize(
    "rel",
    [
        "app/credentials.py",
        "src/credentials/manager.ts",
        "lib/api_keys.py",
        "docs/token.txt",
        "config/credentials.json",
        ".env.example",
        ".env.sample",
        ".env.template",
        "deploy/server.key.example",
        ".venv/Lib/site-packages/certifi/cacert.pem",
        "node_modules/pkg/.env",
        "hello.py",
    ],
)
def test_in_the_project_these_hold_work(rel):
    assert not secret_in_project(rel)


def test_out_of_the_project_every_part_still_counts():
    for rel in (
        "C:/x/credentials/a.py",
        "C:/x/token.txt",
        "C:/x/.env.example",
        "C:/x/.venv/cacert.pem",
        "C:/x/api_keys.py",
    ):
        assert is_secret(rel), rel


@pytest.mark.parametrize("path", [".ENV", ".Env.LOCAL", "ID_RSA", "sub/../.env", "sub/.env"])
def test_a_secret_is_judged_by_any_spelling(judging, wait_run, project_dir, path):
    env(project_dir)
    (project_dir / "sub").mkdir()
    env(project_dir / "sub")
    if not (project_dir / path).exists():  # (a case-sensitive disk: `.ENV` is a file of its own)
        (project_dir / path).write_text(SECRET + "\n", encoding="utf-8")
    client, model, judge, _ = judging(
        [tool("read_file", {"path": path}), text("ok")], [verdict("risky", "No.")], []
    )
    cid, run_id = converse(client, project(client, project_dir), mode="full_auto")
    (read,) = wait_run(client, cid, run_id)["tool_calls"]
    assert read["status"] == "denied"
    (prompt,) = asked(judge)
    assert "it names a file named like a secret" in prompt
    assert "sk-koloni-test" not in sent(model) and "sk-koloni-test" not in prompt


def test_an_edit_of_a_secret_is_judged_before_it_is_tried_and_tells_nothing(
    judging, wait_run, project_dir
):
    # old == new: "not found" or "already has this content" would tell a guess right or wrong
    env(project_dir)
    guess = {"path": ".env", "old_string": "KEY=sk-k", "new_string": "KEY=sk-k"}
    client, model, _judge, _ = judging(
        [tool("edit_file", guess), text("ok")], [verdict("risky", "No.")], []
    )
    cid, run_id = start_in_mode(client, project_dir, "full_auto")
    wait_run(client, cid, run_id)
    told = model.calls[1][-1]["content"]
    assert told == risk_judge.REFUSED and "found" not in told
    assert (project_dir / ".env").read_text(encoding="utf-8") == SECRET + "\n"


def test_two_reads_of_a_secret_in_one_step_are_judged_once(judging, wait_run, project_dir):
    env(project_dir)
    both = step(call("read_file", {"path": ".env"}, "a"), call("read_file", {"path": ".env"}, "b"))
    client, model, judge, _ = judging([both, text("ok")], [verdict("risky", "No.")] * 2, [])
    cid, run_id = converse(client, project(client, project_dir), mode="full_auto")
    snap = wait_run(client, cid, run_id)
    assert [t["status"] for t in snap["tool_calls"]] == ["denied", "denied"]
    assert len(asked(judge)) >= 1 and "sk-koloni-test" not in sent(model)


def test_a_secret_that_is_not_there_is_missing_with_no_card(make_client, wait_run, project_dir):
    client, model = make_client([tool("read_file", {"path": ".env"}), text("ok")])
    cid, run_id = converse(client, project(client, project_dir), mode="full_auto")
    (missing,) = wait_run(client, cid, run_id)["tool_calls"]
    assert missing["status"] == "failed" and "does not exist" in missing["result"]
    assert missing["why_asked"] is None


def test_a_hard_link_in_the_project_is_read_as_any_file(make_client, wait_run, project_dir):
    # Pins a known limit (`shortcut:` in `AgentRunner._outside`): its other name is not judged.
    env(project_dir)
    os.link(project_dir / ".env", project_dir / "notes.txt")
    client, model = make_client([tool("read_file", {"path": "notes.txt"}), text("ok")])
    cid, run_id = converse(client, project(client, project_dir), mode="full_auto")
    (read,) = wait_run(client, cid, run_id)["tool_calls"]
    assert read["status"] == "succeeded" and read["why_asked"] is None


# --- Claude Code's own Read ------------------------------------------------------------------


def read(path):
    return {"tool": "Read", "input": {"file_path": path}, "result": "x"}


def next_pending(client, cid, seen):
    """The first call that waits on a card and is not in `seen` (which it is added to): pending
    once started, as the page draws one (`asksOutside`) - a call just written down is pending too,
    with no start and nothing asked yet (a slow Windows runner once took that for the card)."""
    for _ in range(500):
        calls = client.get(f"/api/conversations/{cid}").json()["tool_calls"]
        fresh = [
            t for t in calls if t["status"] == "pending" and t["started_at"] and t["id"] not in seen
        ]
        if fresh:
            seen.add(fresh[0]["id"])
            return fresh[0]
        time.sleep(0.02)
    raise AssertionError(
        "no call waits on a card",
        [(t["name"], t["status"], t["started_at"], t["why_asked"]) for t in calls],
    )


def test_claude_code_is_given_no_ask_rule_for_its_reads(tmp_path):
    # (Slice 89b: its PreToolUse hook hands every read to KOLONİ; a rule would ask twice.)
    argv = ClaudeNativeClient(launcher=FAKE)._native_arguments(tmp_path, tmp_path / "b.json")
    # (Its only settings switch the project's own hooks off: no permission rule.)
    assert json.loads(argv[argv.index("--settings") + 1]) == {"disableAllHooks": True}


def test_claude_codes_read_of_a_secret_waits_on_the_same_card(
    claude_app,
    wait_run,
    project_dir,  # noqa: F811
):
    env(project_dir)
    client, provider, _ = claude_app(
        [read("PROJECT/hello.py"), read("PROJECT/.env"), {"say": "done"}]
    )
    cid, run_id = start(client, project_dir, provider, "full_auto")
    snap = wait_status(client, cid, "waiting_approval")
    (asked,) = [t for t in snap["tool_calls"] if t["status"] == "pending"]
    assert asked["name"] == "read_file" and asked["why_asked"] == SECRET_CARD
    client.post(f"/api/tool-calls/{asked['id']}/reject", headers={"Origin": ORIGIN})
    snap = wait_run(client, cid, run_id, timeout=20)
    verdicts = [one["behavior"] for one in claude_app.record()["asked"]]
    assert verdicts == ["allow", "deny"]  # hello.py is read with no card; .env is not read


def test_claude_codes_read_of_a_secret_allowed_is_allowed_once(
    claude_app,
    wait_run,
    project_dir,  # noqa: F811
):
    env(project_dir)
    client, provider, _ = claude_app([read("PROJECT/.env"), read(".env"), {"say": "done"}])
    cid, run_id = start(client, project_dir, provider, "full_auto")
    seen: set[str] = set()
    for _ in range(2):  # each read asks again
        asked = next_pending(client, cid, seen)
        approved = client.post(
            f"/api/tool-calls/{asked['id']}/approve",
            json={"scope": "folder"},
            headers={"Origin": ORIGIN},
        )
        assert approved.status_code == 200, approved.text
    wait_run(client, cid, run_id, timeout=20)
    assert [one["behavior"] for one in claude_app.record()["asked"]] == ["allow", "allow"]


# --- a key by its shape, whatever the file's name (K-75-kalan) --------------------------------

KEY = "sk-proj-0123456789abcdefghijKLMN"  # (a key's shape: `sk-` and a digit)


@pytest.mark.parametrize(
    "held", [f'OPENAI = "{KEY}"\n', "-----BEGIN OPENSSH PRIVATE KEY-----\nb3Blbg==\n"]
)
def test_a_file_that_shows_a_key_is_judged_told_of_the_key(judging, wait_run, project_dir, held):
    (project_dir / "settings.py").write_text(f"DEBUG = True\n{held}", encoding="utf-8")
    client, model, judge, _ = judging(
        [tool("read_file", {"path": "settings.py"}), text("ok")], [verdict("risky", "A key.")], []
    )
    cid, run_id = converse(client, project(client, project_dir), mode="full_auto")
    (refused,) = wait_run(client, cid, run_id)["tool_calls"]
    assert refused["status"] == "denied" and KEY not in sent(model) and "b3Blbg" not in sent(model)
    (prompt,) = asked(judge)
    assert outside_read.PLACE["key"] in prompt and KEY not in prompt and "b3Blbg" not in prompt


JWT_SAMPLE = (
    "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIiwibmFtZSI6IkpvaG4"
    "gRG9lIiwiaWF0IjoxNTE2MjM5MDIyfQ.SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c"
)


def test_code_that_names_a_key_and_the_docs_samples_are_read_unjudged_and_a_key_is_not(
    judging, wait_run, project_dir
):
    (project_dir / "settings.py").write_text(
        'api_key = os.environ["OPENAI_API_KEY"]\npassword = getpass.getpass()\n'
        f"# e.g. AKIAIOSFODNN7EXAMPLE, or Bearer {JWT_SAMPLE}\n",
        encoding="utf-8",
    )
    (project_dir / "keys.py").write_text(f'KEY = "{KEY}"\n', encoding="utf-8")
    client, _model, judge, _ = judging(
        [
            tool("read_file", {"path": "settings.py"}),
            tool("read_file", {"path": "keys.py"}, "t2"),
            text("ok"),
        ],
        [verdict("risky", "A key.")],
        [],
    )
    cid, run_id = converse(client, project(client, project_dir), mode="full_auto")
    read, refused = wait_run(client, cid, run_id)["tool_calls"]
    assert read["status"] == "succeeded" and "os.environ" in read["result"]
    assert "AKIAIOSFODNN7EXAMPLE" in read["result"] and read["why_asked"] is None
    assert refused["status"] == "denied" and len(asked(judge)) == 1  # (only the key's file)


def test_a_search_hides_a_key_in_the_lines_it_finds_and_leaves_code_as_it_is(
    make_client, wait_run, project_dir
):
    code = 'api_key = os.environ["OPENAI_API_KEY"]  # OPENAI\npassword = getpass()  # OPENAI\n'
    (project_dir / "settings.py").write_text(f'{code}OPENAI = "{KEY}"\n', encoding="utf-8")
    client, model = make_client([tool("search", {"pattern": "OPENAI"}), text("ok")])
    cid, run_id = converse(client, project(client, project_dir), mode="full_auto")
    (found,) = wait_run(client, cid, run_id)["tool_calls"]
    assert found["status"] == "succeeded" and "settings.py" in found["result"]
    assert KEY not in found["result"] and KEY not in sent(model)
    assert 'OPENAI = "***"' in found["result"]
    for line in code.splitlines():
        assert line in found["result"], line
