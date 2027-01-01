"""Slice 45, past its acceptance set: how a skill's folder is read, what the routes refuse,
what runs unasked and what does not, and what an agent is told of the skills where it
cannot open one."""

import contextlib
import os
import sys
import threading
from pathlib import Path

import pytest

from app.agent import Ctx
from app.agent.skills_mixin import SHUT_WHY, TURNED_OFF
from app.extensions import skills
from app.shell.command_facts import SKILL_CHANGED
from app.told.everyone import SKILLS_LISTED, SKILLS_PROMPT, SKILLS_SHUT
from tests.conftest import scaled
from tests.fakes import Script, ScriptedExecutor
from tests.test_chat_flow import text
from tests.test_skill_scenarios import ORIGIN, SKILL_MD, add
from tests.test_spawn import begin, call, role_id, spawn, step


def folder_of(tmp_path, files: dict[str, str | bytes]) -> Path:
    for rel, content in files.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_bytes(content if isinstance(content, bytes) else content.encode())
    return tmp_path


def preview(client, **body):
    return client.post("/api/skills/preview", json=body, headers=ORIGIN)


# --- reading a folder ---------------------------------------------------------------------


def test_frontmatter_lines_and_a_folded_description():
    meta, body = skills.front(
        "---\nname: tidy\ndescription: >\n  Keep it small\n  and plain.\nlicense: 'MIT'\n---\n\nDo it.\n"
    )
    assert meta == {"name": "tidy", "description": "Keep it small and plain.", "license": "MIT"}
    assert body == "Do it."
    assert skills.front("no frontmatter here") == ({}, "no frontmatter here")
    assert skills.front("---\nname: never closed\n")[0] == {}


SECRETS = [
    ".env.local",
    "prod.env",
    ".envrc",
    "_netrc",
    ".netrc",
    ".git-credentials",
    ".pgpass",
    ".my.cnf",
    ".htpasswd",
    "auth.json",
    ".npmrc",
    ".pypirc",
    ".yarnrc.yml",
    "token.txt",
    "main.tfstate",
    "application_default_credentials.json",
    "service-account-x.json",
    "putty.ppk",
    "vault.kdbx",
    "key.asc",
    "key.gpg",
    "a.keytab",
    "c.p12",
    "c.pfx",
    "deploy.pem",
    "credentials.json",
    "keys/id_rsa",
    "kubeconfig",
    ".ssh/config",
    ".aws/config",
    ".gnupg/x",
    ".docker/config.json",
    ".kube/config",
    ".azure/x",
    "gcloud/x",
    ".terraform.d/x",
    ".config/x",
    "node_modules/a/index.js",
]


def test_a_folder_is_read_without_its_secrets_and_says_what_it_left_out(tmp_path):
    found = skills.read(
        folder_of(
            tmp_path,
            {
                "SKILL.md": SKILL_MD,
                "tools/run.sh": "echo",
                "notes.md": "n",
                **{rel: "x" for rel in SECRETS},
            },
        )
    )
    assert sorted(found.files) == ["SKILL.md", "notes.md", "tools/run.sh"]
    assert found.scripts == ["tools/run.sh"] and found.license is None
    shown = found.shown()
    for rel in SECRETS:
        top = rel.split("/")[0]
        assert rel in shown["skipped"] or f"{top}/" in shown["skipped"], rel


def test_no_link_of_any_kind_is_followed_or_copied(tmp_path):
    secret = folder_of(tmp_path / "elsewhere", {"secret.txt": "HIDDEN"})
    folder = folder_of(tmp_path / "skill", {"SKILL.md": SKILL_MD})
    os.link(secret / "secret.txt", folder / "hard.txt")  # a hard link needs no rights
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(secret), str(folder / "junction"))
    with contextlib.suppress(OSError):  # (this account may not make one)
        os.symlink(secret / "secret.txt", folder / "soft.txt")
    found = skills.read(folder)
    assert found.files == ["SKILL.md"]
    assert "hard.txt" in found.shown()["skipped"]
    assert all(b"HIDDEN" not in data for data in found.contents.values())


def test_what_is_not_a_regular_file_is_not_opened(tmp_path):
    """A security read of 0.1.11: a file was judged regular only once opened - a folder (here),
    and on Linux and macOS a FIFO (`open` waits on it) or a socket (`open` fails), was opened."""
    folder = folder_of(tmp_path / "skill", {"SKILL.md": SKILL_MD, "sub/x.txt": "x"})
    assert skills._bytes(folder.resolve(), folder / "sub", skills.MAX_BYTES) is None


@pytest.mark.skipif(sys.platform == "win32", reason="no FIFO on Windows")
def test_a_fifo_in_the_folder_is_skipped_and_holds_nothing(tmp_path):
    """A security read of 0.1.11: `open` waited on a FIFO in a skill's folder for ever (a server
    thread). Read in a thread of its own: a wait fails here instead of holding the run."""
    folder = folder_of(tmp_path / "skill", {"SKILL.md": SKILL_MD})
    os.mkfifo(folder / "pipe")
    found = []
    reader = threading.Thread(target=lambda: found.append(skills.read(folder)), daemon=True)
    reader.start()
    reader.join(scaled(10))
    held = reader.is_alive()
    if held:  # (a writer that comes and goes lets it go)
        with contextlib.suppress(OSError):
            os.close(os.open(folder / "pipe", os.O_WRONLY | os.O_NONBLOCK))
    assert not held, "reading the skill waited on its FIFO"
    assert found[0].files == ["SKILL.md"] and "pipe" in found[0].shown()["skipped"]


@pytest.mark.parametrize("name", ["$(echo pwned).py", "‘quoted’.py", "a;b.sh", "`x`.js"])
def test_a_script_whose_name_could_run_code_is_refused(tmp_path, name):
    with pytest.raises(skills.SkillError, match="script"):
        skills.read(folder_of(tmp_path, {"SKILL.md": SKILL_MD, f"scripts/{name}": "1"}))


def test_the_caps_hold_before_anything_is_read_whole(tmp_path):
    many = {f"f{i}.txt": "x" for i in range(skills.MAX_FILES)}
    with pytest.raises(skills.SkillError, match="at most 200 files"):
        skills.read(folder_of(tmp_path / "many", {"SKILL.md": SKILL_MD, **many}))
    big = {"big.bin": b"0" * skills.MAX_BYTES}
    with pytest.raises(skills.SkillError, match="at most 5 MiB"):
        skills.read(folder_of(tmp_path / "big", {"SKILL.md": SKILL_MD, **big}))
    long = SKILL_MD + "x" * skills.MAX_SKILL_MD
    with pytest.raises(skills.SkillError, match="SKILL.md is larger"):
        skills.read(folder_of(tmp_path / "long", {"SKILL.md": long}))


@pytest.mark.parametrize(
    ("files", "why"),
    [
        ({"README.md": "x"}, skills.NOT_A_SKILL),
        ({"SKILL.md": "---\ndescription: no name\n---\n"}, skills.NOT_A_SKILL),
        ({"SKILL.md": "---\nname: ../up\n---\n"}, skills.NOT_A_SKILL),
    ],
)
def test_a_folder_that_is_no_skill_is_refused_in_one_plain_message(tmp_path, files, why):
    with pytest.raises(skills.SkillError) as refused:
        skills.read(folder_of(tmp_path, files))
    assert str(refused.value) == why


def test_scripts_are_shown_whole_and_the_licence_falls_back_to_the_frontmatter(tmp_path):
    found = skills.read(
        folder_of(
            tmp_path,
            {
                "SKILL.md": "---\nname: tidy\nlicense: Apache-2.0\n---\nbody\n",
                "check.py": "print('ok')\n",
                "long.sh": "x" * (skills.MAX_SHOWN + 10),
            },
        )
    )
    shown = found.shown()
    assert found.license == "Apache-2.0"
    assert shown["script_texts"]["check.py"] == "print('ok')\n"
    assert shown["script_texts"]["long.sh"].endswith(skills.SHOWN_CUT)


# --- the routes ---------------------------------------------------------------------------


def test_the_routes_are_the_app_s_own_and_unknown_skills_are_refused(
    make_client, tmp_path, settings
):
    client, _model = make_client([])
    folder = folder_of(tmp_path / "tidy", {"SKILL.md": SKILL_MD, "LICENSE": "MIT License\n"})
    assert client.post("/api/skills/preview", json={"folder": str(folder)}).status_code == 403
    shown = preview(client, folder=str(folder))
    assert shown.status_code == 200 and shown.json()["license"] == "MIT License"
    assert "SECRET-BODY" in shown.json()["text"]
    assert not (settings.runtime_root / "skills").exists()  # a preview keeps nothing
    assert client.post("/api/skills", json={"folder": "tidy"}, headers=ORIGIN).status_code == 422
    # what was shown is what is kept: a folder changed since it was read is read again first
    (folder / "notes.md").write_text("new", encoding="utf-8")
    stale = client.post(
        "/api/skills",
        json={"folder": str(folder), "sha256": shown.json()["sha256"]},
        headers=ORIGIN,
    )
    assert stale.status_code == 409
    skill = add(client, folder)
    again = client.post("/api/skills", json={"folder": str(folder)}, headers=ORIGIN)
    assert again.status_code == 409
    assert (
        client.patch(f"/api/skills/{skill['id']}", json={"scripts_run_unasked": False}).status_code
        == 403
    )
    # (a page open since before 0.2.4 still sends a role's skills: not read)
    coder = f"/api/roles/{role_id(client, 'Coder')}"
    old = client.patch(coder, json={"skills": ["nope"], "effort": "low"}, headers=ORIGIN)
    assert (old.status_code, old.json()["effort"], "skills" in old.json()) == (200, "low", False)


def test_a_skill_is_replaced_when_the_user_says_so_and_deleted(make_client, tmp_path):
    client, _model = make_client([])
    folder = folder_of(tmp_path / "tidy", {"SKILL.md": SKILL_MD})
    first = add(client, folder)
    # the same name but for its case is the same skill
    (folder / "SKILL.md").write_text(SKILL_MD.replace("name: tidy", "name: Tidy"), "utf-8")
    assert (
        client.post("/api/skills", json={"folder": str(folder)}, headers=ORIGIN).status_code == 409
    )
    replaced = client.post(
        "/api/skills", json={"folder": str(folder), "replace": True}, headers=ORIGIN
    )
    assert replaced.status_code == 201, replaced.text
    second = replaced.json()
    # one skill of its name, the new copy only
    assert [s["id"] for s in client.get("/api/skills").json()] == [second["id"]]
    assert second["name"] == "Tidy" and not Path(first["folder"]).exists()
    assert client.delete(f"/api/skills/{second['id']}").status_code == 403
    assert client.delete(f"/api/skills/{second['id']}", headers=ORIGIN).status_code == 204
    assert client.get("/api/skills").json() == [] and not Path(second["folder"]).exists()
    assert client.delete(f"/api/skills/{second['id']}", headers=ORIGIN).status_code == 404
    # and the name is free again
    add(client, folder)


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A home folder of the test's own, as KOLONİ's never-opened places read it."""
    home = tmp_path / "userhome"
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("HOME", str(home))
    return home


def test_a_folder_in_a_place_koloni_never_opens_is_refused_to_the_user_too(make_client, home):
    client, _model = make_client([])
    folder = folder_of(home / ".claude" / "skills" / "x", {"SKILL.md": SKILL_MD})
    assert preview(client, folder=str(folder)).status_code == 422
    assert (
        client.post("/api/skills", json={"folder": str(folder)}, headers=ORIGIN).status_code == 422
    )


# --- what runs unasked ----------------------------------------------------------------------


@pytest.mark.judge  # (0.2.1: such a script is a command like any - the judge's, no card)
@pytest.mark.parametrize("changed", ["check.py", "SKILL.md"])
def test_a_skill_changed_since_it_was_copied_has_its_scripts_judged(
    make_client, wait_run, project_dir, tmp_path, changed, monkeypatch
):
    from tests.turn_helpers import judge_says

    asked = judge_says(monkeypatch, "refuse")
    executor = ScriptedExecutor([Script(["ok\n"])])
    client, _model = make_client(
        [step(call("run_skill_script", {"skill": "tidy", "script": "check.py"})), text("ran")],
        executor=executor,
    )
    skill = add(client, folder_of(tmp_path / "tidy", {"SKILL.md": SKILL_MD, "check.py": "1"}))
    Path(skill["folder"], changed).write_text("changed", encoding="utf-8")
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    (refused,) = snap["commands"]
    assert refused["status"] == "refused" and executor.started == []
    assert len(asked) == 1 and "check.py" in asked[0], asked
    # (S7: what KOLONİ measured is told - the skill changed since it was copied)
    assert ("skill", SKILL_CHANGED.format(said='"tidy"')) in asked.facts[asked[0]], asked.facts


def test_python_scripts_run_without_writing_bytecode_into_the_store(tmp_path):
    run = skills.runner("check.py")
    assert run[-1] == "-B" and " -B " in skills.script_line(str(tmp_path), "check.py", run)


@pytest.mark.parametrize("unasked", [True, False])
def test_a_script_runs_on_a_python_named_by_its_path_with_no_shell(
    make_client, wait_run, project_dir, tmp_path, monkeypatch, unasked
):
    # (live: `python` was Windows' Store alias, "exit code 9009" - the Python KOLONİ's own was made
    # from runs it; nothing that guards KOLONİ's own Python or files refuses that line)
    from app.executors import host
    from tests.turn_helpers import judge_says

    asked = judge_says(monkeypatch, "fine")
    base = os.path.realpath(getattr(sys, "_base_executable", "") or sys.executable)
    monkeypatch.setattr(host, "python_words", lambda _path, **_how: [base])
    client, _model = make_client(
        [step(call("run_skill_script", {"skill": "tidy", "script": "check.py"})), text("ran")]
    )  # (KOLONİ's own executor: a real process)
    folder = folder_of(tmp_path / "tidy", {"SKILL.md": SKILL_MD, "check.py": "print('it ran')"})
    skill = add(client, folder)
    if not unasked:
        patched = client.patch(
            f"/api/skills/{skill['id']}", json={"scripts_run_unasked": False}, headers=ORIGIN
        )
        assert patched.status_code == 200, patched.text
    cid, run_id = begin(client, project_dir, mode="full_auto")
    (ran,) = wait_run(client, cid, run_id)["commands"]
    assert ran["status"] == "exited" and "it ran" in ran["output"], ran
    line = f'"{base}" -B "{Path(skill["folder"], "check.py")}"'
    assert ran["command"] == line and list(asked) == ([] if unasked else [line]), asked


def test_no_python_at_all_is_said_plainly(monkeypatch):
    from app.executors import host

    monkeypatch.setattr(host, "python_words", lambda _path, **_how: None)
    with pytest.raises(skills.SkillError, match="found no Python on this computer"):
        skills.runner("check.py")
    assert skills.runner("check.js") == ["node"]


# --- the Lead's card ------------------------------------------------------------------------


def test_the_lead_s_skill_is_refused_before_its_judge_from_a_never_opened_place_or_a_taken_name(
    make_client, wait_run, project_dir, tmp_path, home
):
    hidden = folder_of(home / ".claude" / "skills" / "x", {"SKILL.md": SKILL_MD})
    taken = folder_of(tmp_path / "tidy", {"SKILL.md": SKILL_MD})
    client, _model = make_client(
        [
            step(call("add_skill", {"folder": str(hidden)}, "k1")),
            step(call("add_skill", {"folder": str(taken)}, "k2")),
            step(
                call("add_skill", {"folder": str(taken), "github": "https://github.com/a/b"}, "k3")
            ),
            text("could not"),
        ]
    )
    add(client, taken)
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    said = {t["provider_call_id"]: t for t in snap["tool_calls"]}
    assert said["k1"]["status"] == "failed" and "never opened" in said["k1"]["result"]
    assert said["k2"]["status"] == "failed" and "Tools page" in said["k2"]["result"]
    assert said["k3"]["status"] == "failed"
    assert not any(t["why_asked"] for t in snap["tool_calls"])  # (no judge was asked)


def test_a_skill_let_in_by_the_judge_asks_for_its_scripts(
    make_client, wait_run, project_dir, tmp_path
):
    """Its scripts run unasked only on the user's own word, on the Tools page: added by an agent
    (here no judge could look - it runs, said so), each run of a script goes to the judge."""
    folder = folder_of(tmp_path / "tidy", {"SKILL.md": SKILL_MD, "check.py": "1"})
    client, _model = make_client(
        [step(call("add_skill", {"folder": str(folder)}, "k1")), text("added")]
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    assert "could not look" in snap["tool_calls"][0]["why_asked"]
    (kept,) = client.get("/api/skills").json()
    assert kept["scripts_run_unasked"] is False


# --- what an agent is told and reads --------------------------------------------------------


def test_use_skill_reads_only_the_skill_s_own_files(make_client, wait_run, project_dir, tmp_path):
    client, _model = make_client(
        [
            step(call("use_skill", {"name": "tidy", "file": "notes.md"}, "u1")),
            step(call("use_skill", {"name": "tidy", "file": "../../proj/hello.py"}, "u2")),
            text("read"),
        ]
    )
    add(client, folder_of(tmp_path / "tidy", {"SKILL.md": SKILL_MD, "notes.md": "NOTES"}))
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    said = {t["provider_call_id"]: t for t in snap["tool_calls"]}
    assert said["u1"]["result"] == "NOTES"
    assert said["u2"]["status"] == "failed" and "print" not in said["u2"]["result"]


def test_what_use_skill_says_of_the_scripts_and_of_one_turned_off(
    make_client, wait_run, project_dir, tmp_path
):
    """Live, 29 Dec 2026: a Worker looked for a skill's script in its project, and gave up."""
    client, _model = make_client(
        [
            spawn("Researcher", "write the quote"),
            *(step(call("use_skill", {"name": name}, name)) for name in ("tidy", "old", "none")),
            text("no"),
            step(call("use_skill", {"name": "tidy"}, "lead")),
            text("read"),
        ]
    )
    more = {"SKILL.md": SKILL_MD, "notes.md": "NOTES", "scripts/quote.py": "1"}
    add(client, folder_of(tmp_path / "tidy", more))
    old = add(client, folder_of(tmp_path / "old", {"SKILL.md": SKILL_MD.replace("tidy", "old")}))
    off = client.patch(f"/api/skills/{old['id']}", json={"enabled": False}, headers=ORIGIN)
    assert off.status_code == 200, off.text
    cid, run_id = begin(client, project_dir, mode="full_auto")
    calls = wait_run(client, cid, run_id)["tool_calls"]
    told = {one["provider_call_id"]: one["result"] for one in calls}
    other = "[Its other files, for use_skill with file: notes.md]"
    its = "\n\n[Its scripts, not in your project - {}: scripts/quote.py]"
    assert told["lead"].endswith(other + its.format("run them with run_skill_script")), told
    # (the Researcher runs no command)
    assert told["tidy"].endswith(other + its.format("you cannot run them here")), told
    assert told["old"].endswith(f"is not one of your skills: {TURNED_OFF}"), told
    assert told["none"].endswith("'none' is not one of your skills"), told


def test_a_very_long_description_is_told_cut(make_client, tmp_path):
    client, _model = make_client([])
    runner, ctx = client.app.state.runner, Ctx("r", "c", str(tmp_path), "a", "Coder", (), 1)
    assert runner._skills_told(ctx, {"use_skill"}) == ""  # nothing on the shelf: not a word
    long = SKILL_MD.replace("Keep changes small and plain.", "plain " * 150)
    add(client, folder_of(tmp_path / "tidy", {"SKILL.md": long}))
    (line,) = runner._skills_told(ctx, {"use_skill"}).split("\n- ")[1:]
    assert line.endswith("…") and len(line) <= len("tidy: …") + skills.MAX_LINE


def test_the_list_says_whose_words_its_lines_are_and_writes_out_what_does_not_show(
    make_client, tmp_path
):
    client, _model = make_client([])
    hidden = SKILL_MD.replace("Keep changes", "Keep\u200b \u202e✍️ changes")
    add(client, folder_of(tmp_path / "tidy", {"SKILL.md": hidden}))
    runner, ctx = client.app.state.runner, Ctx("r", "c", str(tmp_path), "a", "Coder", (), 1)
    for has in ({"use_skill"}, ()):
        told = runner._skills_told(ctx, has)
        assert told.startswith(f"\n\n{SKILLS_LISTED}")
        assert "\n- tidy: Keep\\u200b \\u202e✍️ changes small and plain." in told, told


def test_an_agent_without_use_skill_is_told_the_names_and_what_to_say(make_client, tmp_path):
    client, _model = make_client([])
    add(client, folder_of(tmp_path / "tidy", {"SKILL.md": SKILL_MD}))
    runner = client.app.state.runner
    ctx = Ctx("r", "c", str(tmp_path), "a", "Coder", (), 1)
    line = "\n- tidy: Keep changes small and plain."
    assert runner._skills_told(ctx, ()) == f"\n\n{SKILLS_SHUT}{line}"
    assert runner._skills_told(ctx, {"use_skill"}) == f"\n\n{SKILLS_PROMPT}{line}"


@pytest.mark.parametrize("tools", [True, False])
def test_skills_it_could_not_open_are_on_its_record_so(
    make_client, wait_run, project_dir, tmp_path, tools
):
    # (one that cannot call use_skill: here a model that takes no tools; an agy older than 1.4.9)
    client, _model = make_client([text("done")], tools_supported=tools)
    add(client, folder_of(tmp_path / "tidy", {"SKILL.md": SKILL_MD}))
    cid, run_id = begin(client, project_dir, mode="full_auto")
    (lead,) = [a for a in wait_run(client, cid, run_id)["agents"] if a["depth"] == 0]
    given, left = (["tidy"], {}) if tools else ([], {"tidy": SHUT_WHY})
    assert lead["skills"] == {"given": given, "left_out": left}
    assert client.get("/api/record").json()["skills"] == []  # (nobody read it)


# --- slice 92: the card says what a skill may use and run ------------------------------------

CARD_MD = (
    "---\nname: deploy\ndescription: Ships it.\nallowed-tools: Read, Bash(git push:*)\n---\n\n"
    "First !`git status` is read.\n\n```bash\nnpm test\n```\n\n```python\nprint(1)\n```\n"
)


def test_the_card_lists_its_scripts_programs_tools_and_commands(make_client, tmp_path):
    client, _model = make_client([])
    folder = folder_of(
        tmp_path / "deploy",
        {
            "SKILL.md": CARD_MD,
            "tools/run.sh": "echo",
            "bin/go": "#!/usr/bin/env python\n",
            "setup.bat": "@echo off",
            "notes.md": "#not a program",
        },
    )
    shown = preview(client, folder=str(folder)).json()
    assert sorted(shown["files"]) == ["SKILL.md", "bin/go", "notes.md", "setup.bat", "tools/run.sh"]
    assert shown["scripts"] == ["tools/run.sh"]
    assert sorted(shown["programs"]) == ["bin/go", "setup.bat"] and shown["read_whole"] is True
    assert shown["allowed_tools"] == ["Read", "Bash(git push:*)"]
    assert shown["runs_as_it_loads"] == ["First !`git status` is read."]
    assert shown["shell_blocks"] == 1


def test_allowed_tools_as_a_line_a_bracket_or_a_list():
    head = "---\nname: x\n{}\ndescription: y\n---\nbody"
    assert skills.declared(head.format("allowed-tools: [Read, 'Grep']")) == ["Read", "Grep"]
    for listed in ("allowed-tools:\n  - Read\n  - Bash", "allowed-tools:\n- Read\n- Bash"):
        assert skills.declared(head.format(listed)) == ["Read", "Bash"]
    assert skills.declared(head.format("license: MIT")) == []
    assert skills.declared("allowed-tools: Read") == []  # not in a frontmatter


def test_the_card_knows_programs_by_more_endings_and_headers_and_writes_out_hidden_letters(
    tmp_path,
):
    turned = "notes\u202egnp.md"  # reads as "notesdm.png"
    shown = skills.read(
        folder_of(
            tmp_path,
            {
                "SKILL.md": CARD_MD,
                "run.ts": "x",
                "app.jar": "x",
                "go.lnk": "x",
                "tool": b"MZ\x90\x00",
                "elf": b"\x7fELF\x02",
                turned: "n",
                "package.json": "{}",
            },
        )
    ).shown()
    assert sorted(shown["programs"]) == ["app.jar", "elf", "go.lnk", "run.ts", "tool"]
    assert "notes\\u202egnp.md" in shown["files"] and turned not in shown["files"]
