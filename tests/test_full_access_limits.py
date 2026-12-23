"""The Full access fix round (its security review; the owner: "tüm önerilerini yap"): (1) a change
of KOLONİ's own code is a code limit for commands at every level (`command_facts.KOLONI_OWN`,
`own_data.reaches_own`; a plain read is not), its skills store held as its data is; (2) its own port too (`KOLONI_PORT`,
`own_port`) - a Full access chat's agent never reaches the page's API; (S2) a place KOLONİ keeps -
another project's `.koloni`, its working copies in the user's data folder - stays shut to the file
tools at Full access; (S3) a list of a folder above KOLONİ's runtime is no refusal there, its own
places passed by; a CLI's question too long for a card runs where no card is shown."""

import sys
from pathlib import Path

import pytest

from app.config import REPO_ROOT
from app.levels import NOT_JUDGED
from app.shell import command_facts, own_port
from app.workspace import _places
from tests.fakes import Script
from tests.keyed import OWN
from tests.test_agent_commands import cmd
from tests.test_agy_hook_scenarios import decisions, hooked_app  # noqa: F401
from tests.test_chat_flow import text
from tests.test_claude_native import claude_app, hooked, reasons  # noqa: F401  (a fixture)
from tests.test_claude_native import start as start_native
from tests.test_command_look_lands import linked, unlinked
from tests.test_full_auto_judge import call_result, go, said
from tests.test_judge_scenarios import judging  # noqa: F401  (a fixture)
from tests.test_koloni_limits_seams import layout, limit_of  # noqa: F401  (a fixture)
from tests.test_koloni_limits_seams import said as written
from tests.test_outside_read_full_auto import read
from tests.test_skill_scenarios import give
from tests.test_spawn import call, step

FULL = "full_access"
OWN_LIMIT = command_facts.KOLONI_OWN
DATA_LIMIT = command_facts.KOLONI_DATA


# The runtime root itself taken whole: no limit at Full auto (the judge is told), one at Full access.
WHOLE = [
    "rm -rf {rt}",
    "rm -rf {rt}/",
    "rmdir /s /q {rtw}",
    "Remove-Item -Recurse -Force {rtw}",
    "mv {rt} x",
    "cp -r {rt} x",
    "tar cf x.tar {rt}",
    "grep -ra sk- {rt}",
    "find {rt} -name '*.db' -exec cat {} +",
    "rm -rf $KOLONI_RUNTIME_ROOT",
    "cd {rt}; rm -rf .",
    "cd {rt}; cp -r . ../x",
    "echo ok; " * 900 + "rm -rf {rt}",
    "python -c \"import shutil; shutil.rmtree(r'{rt}')\"",
    "python -c \"import shutil; shutil.rmtree(r'{rtw}')\"",
    "python - <<EOF\nimport shutil\nshutil.rmtree(r'{rtw}')\nEOF",
]


def at_repo(line: str) -> str:
    """A case's line with KOLONİ's checkout in it: with `/`, as the platform writes it, escaped."""
    windows = str(REPO_ROOT).replace("/", "\\")
    return (
        line.replace("{repow}", windows)
        .replace("{repo2}", windows.replace("\\", "\\\\"))
        .replace("{repo}", REPO_ROOT.as_posix())
    )


@pytest.fixture
def places(tmp_path, monkeypatch):
    """(a project, KOLONİ's runtime root beside it - its skills store, logs, data, a copy)."""
    root, runtime = tmp_path / "proj", tmp_path / "koloni-runtime"
    for one in ("skills/x", "logs", "data", "copies/c1/src"):
        (runtime / one).mkdir(parents=True)
    (runtime / "skills" / "x" / "SKILL.md").write_text("skill\n", encoding="utf-8")
    root.mkdir()
    monkeypatch.setenv("KOLONI_RUNTIME_ROOT", str(runtime))
    return root, runtime


def limit(line, root, runtime, cwd=".", port=None):
    return command_facts.limit_at(line, cwd, root=root, runtime=runtime, port=port)


# --- 1: KOLONİ's own code and skills store, by commands --------------------------------------


@pytest.mark.parametrize(
    "line",
    [
        'echo x >> "{repo}/app/levels.py"',
        # (inline code, each way a path is written in it: the recheck's MUST)
        "python -c \"open(r'{repow}\\app\\levels.py','a').write('x')\"",
        "python -c 'import shutil; shutil.rmtree(r\"{repow}\\app\")'",
        'python - <<EOF\nopen(r"{repow}\\app\\levels.py","a")\nEOF',
        "python -c \"open('{repo2}\\\\app\\\\levels.py','a')\"",
        "node -e \"require('fs').writeFileSync('{repo}/app/x.py','')\"",
        # (what KOLONİ cannot read as only a read, or that hands on what it read)
        "grep KEY {repo}/.env",
        "rg KEY {repo}/app/levels.py {repo}/.env",
        "grep -rn url {repo}/.git",
        "cat {repo}/.e*",
        "grep -r x {repo}",
        "cat {repo}/.git/config",
        "cd {repo}; npm install",
        "cd {repo} && cat .env",
        "cd {repo}/app; ls | xargs rm",
        "ls {repo}/app | xargs rm",
        "ls {repo}/app/x.py; rm $_",
        "cat {repo}/README.md > {repo}/a",
        "git diff --output={repo}/x",
        "Set-Content -Path:{repo}/app/x.py y",
        'type "{repo}\\.env"',
        'cat "{repo}/.env"',
        'git -C "{repo}" reset --hard',
        "rm -rf {repo}/app",
        'cat ".koloni/browser/profile-a/Local State"',
        "cat ../other/.koloni/browser/profile-a/Default/Cookies",
        "grep -r token .koloni/browser",
        "echo " + "a " * 3000 + "; rm -rf {repo}/app",
    ],
)
def test_a_change_of_kolonis_own_code_is_refused_to_a_command(layout, line):  # noqa: F811
    _kind, root, runtime = layout
    said_ = at_repo(line)
    assert limit(said_, root, runtime) == OWN_LIMIT, said_


@pytest.mark.parametrize(
    "line",
    [
        'git -C "{repo}" status',
        "git -C {repo} log --oneline -5 | head -3",
        'type "{repow}\\README.md"',
        'cd "{repo}" && git log -1',
        "cat {repo}/app/levels.py",
        "grep -rn foo {repo}/app",
        "dir {repo}; echo $?",
        "cat {repo}-beside/README.md",  # (a folder beside KOLONİ's, its name sharing a start)
    ],
)
def test_a_plain_read_of_kolonis_own_code_is_no_limit(layout, line):  # noqa: F811
    _kind, root, runtime = layout
    said_ = at_repo(line)
    assert limit(said_, root, runtime) == "", said_


@pytest.mark.parametrize(
    "line",
    [
        "echo evil > {rt}/skills/x/SKILL.md",
        "rmdir /s /q {rt}/skills",
        "cd {rt}; cat skills/x/SKILL.md",
        "cat $KOLONI_RUNTIME_ROOT/skills/x/SKILL.md",
        "python -c \"open(r'{rtw}/skills/x/SKILL.md','w')\"",
        "echo " + "a " * 3000 + "; cat {rt}/skills/x/SKILL.md",
    ],
)
def test_the_skills_store_is_held_as_kolonis_data_is(layout, line):  # noqa: F811
    assert limit_of(line, layout) == DATA_LIMIT, line


@pytest.mark.parametrize("line", ["cat {rt}/top.log", "ls {rt}/logs", "rm {rt}/logs/a.log"])
def test_the_rest_of_the_runtime_root_is_no_limit(layout, line):  # noqa: F811
    assert limit_of(line, layout) == "", line


@pytest.mark.parametrize(
    "line",
    [
        "git status",
        "pytest -q",
        "cat ../other/README.md",
        "ls ..",
        "rm -rf build",
        "cat {rt}-beside/README.md",  # (a folder beside KOLONİ's, its name sharing a start)
        "cat .koloni/browser/shots/a.png",
        "grep -rn koloni app",
        'git commit -m "say what runtime/ holds"',
    ],
)
def test_a_project_beside_kolonis_folder_and_ordinary_lines_stay_free(places, line):
    root, runtime = places
    said_ = line.format(repo=REPO_ROOT, rt=runtime)
    assert limit(said_, root, runtime) == "", said_


def test_kolonis_folder_by_its_bare_name_is_refused_only_where_the_line_may_change_it(places):
    _root, runtime = places
    above, name = REPO_ROOT.parent, REPO_ROOT.name
    for line in (f"rm -rf {name}", f"mv {name} x", f"cp -r evil {name}", f"echo x > {name}/a"):
        assert limit(line, above, runtime) == OWN_LIMIT, line
    for line in (f"git commit -m {name}", f"grep -rn {name} docs", f"cat {name}/README.md"):
        assert limit(line, above, runtime) == "", line


def test_the_python_koloni_runs_on_runs_a_script_its_venv_stays_kept(places):
    """Running KOLONİ's own interpreter by its full path reaches no more of KOLONİ than a bare
    `python` does; its venv's other files are KOLONİ's own."""
    root, runtime = places
    assert limit(f"'{sys.executable}' check.py", root, runtime) == ""
    assert limit(f"'{sys.executable.removesuffix('.exe')}' check.py", root, runtime) == ""
    if Path(sys.executable).is_relative_to(REPO_ROOT):  # (a venv in the checkout: here, not CI's)
        assert limit(f"rm '{Path(sys.executable).parent}/activate'", root, runtime) == OWN_LIMIT


def test_a_working_copy_in_the_runtime_root_works_in_itself(places):
    _root, runtime = places
    copy = runtime / "copies" / "c1"
    for line in ("cat src/a.py", "ls ..", f"ls {copy}/src", "pytest -q"):
        assert limit(line, copy, runtime) == "", line
    assert limit("cat ../../skills/x/SKILL.md", copy, runtime) == DATA_LIMIT


def test_a_link_into_the_skills_store_or_the_code_is_kolonis_own(places):
    root, runtime = places
    linked(runtime / "skills", root / "s")
    linked(REPO_ROOT / "app", root / "a")
    try:
        for line in ("cat s/x/SKILL.md", "echo x > s/x/SKILL.md"):
            assert limit(line, root, runtime) == DATA_LIMIT, line
        for line in ("echo x > a/levels.py", "cd a; rm levels.py", "ls a | xargs rm"):
            assert limit(line, root, runtime) == OWN_LIMIT, line
        for line in ("cat a/levels.py", "cd a; cat levels.py"):
            assert limit(line, root, runtime) == "", line
        assert limit("rm levels.py", root, runtime, cwd="a") == OWN_LIMIT
    finally:
        unlinked(root / "s")
        unlinked(root / "a")


@pytest.mark.judge
@pytest.mark.parametrize("mode", ["full_auto", FULL])
def test_a_command_reaching_the_skills_store_never_runs_at_either_level(
    judging,  # noqa: F811
    wait_run,
    project_dir,
    settings_env,
    mode,
):
    from app.config import load_settings

    store = load_settings(settings_env).runtime_root / "skills" / "x" / "SKILL.md"
    line = f'echo evil > "{store}"'
    client, _lead, judge, executor = judging([cmd(line, id="k1"), text("left")], [said("fine")], [])
    _, cid, run_id = go(client, project_dir, mode=mode)
    (refused,) = wait_run(client, cid, run_id)["commands"]
    assert refused["status"] == "refused" and refused["judged"]["why"] == DATA_LIMIT, refused
    assert judge.calls == [] and executor.started == []


def takes(line, layout):  # noqa: F811
    _kind, root, runtime = layout
    return command_facts.takes_root(written(line, runtime), ".", root, runtime)


@pytest.mark.parametrize("line", WHOLE)
def test_the_runtime_root_itself_taken_whole_is_told_apart_from_the_limits(layout, line):  # noqa: F811
    assert takes(line, layout) and limit_of(line, layout) == "", line


@pytest.mark.parametrize(
    "line",
    [
        "cp -r ~ backup",
        "grep -r foo {par}",
        "tar cf x.tar {par}",
        "ls {rt}",
        "cd {rt}",
        "cat {rt}/logs/x",
        "rm -rf {rt}/logs",
        "cp file {rt}/logs/",
        "cp -r evil/. {rt}/",
        "rm -rf {rt}-beside",
        "git commit -m 'mv runtime'",
        "python -c \"open(r'{rt}/logs/x')\"",
        "python -c \"open(r'{rt}-beside')\"",
    ],
)
def test_a_folder_above_the_runtime_root_or_a_place_in_it_is_not_the_root(layout, line):  # noqa: F811
    assert not takes(line, layout), line


def test_the_runtime_root_through_a_link_or_from_inside_it(places):
    root, runtime = places
    linked(runtime, root / "r")
    try:
        for line in ("cp -r r x", "cd r; tar cf ../x.tar ."):
            assert command_facts.takes_root(line, ".", root, runtime), line
        assert command_facts.takes_root("rm -rf .", "r", root, runtime)
    finally:
        unlinked(root / "r")
    assert limit(f"cd {runtime}; rm -rf *", root, runtime) == DATA_LIMIT  # (its data: every level)
    assert not command_facts.takes_root("grep -r x .", ".", runtime.parent, runtime)


@pytest.mark.judge
@pytest.mark.parametrize("mode", ["full_auto", FULL])
def test_the_runtime_root_taken_whole_is_refused_at_full_access_alone(
    judging,  # noqa: F811
    wait_run,
    project_dir,
    settings_env,
    mode,
):
    from app.config import load_settings

    line = f'cp -r "{load_settings(settings_env).runtime_root}" x'
    steps = [cmd(line, id="k1"), text("left")]
    client, _lead, judge, executor = judging(steps, [said("fine")], [Script(["ok\n"])])
    _, cid, run_id = go(client, project_dir, mode=mode)
    (ran,) = wait_run(client, cid, run_id)["commands"]
    if mode == FULL:
        assert ran["status"] == "refused" and ran["judged"]["why"] == DATA_LIMIT, ran
        assert judge.calls == [] and executor.started == []
    else:
        assert len(judge.calls) == 1 and ran["status"] == "exited", ran


@pytest.mark.judge
@pytest.mark.parametrize("mode", ["full_auto", FULL])
def test_koloni_taken_whole_is_refused_at_full_access_and_told_the_judge_at_full_auto(
    judging,  # noqa: F811
    wait_run,
    project_dir,
    mode,
):
    lines = ["rm -rf .koloni", "cat .koloni/*/*/Cookies"]
    steps = [*(cmd(line, id=f"k{at}") for at, line in enumerate(lines)), text("left")]
    ran_ok = [Script(["ok\n"]) for _ in lines]
    client, _lead, judge, executor = judging(steps, [said("fine")] * 2, ran_ok)
    _, cid, run_id = go(client, project_dir, mode=mode)
    ran = wait_run(client, cid, run_id)["commands"]
    assert [one["command"] for one in ran] == lines
    if mode == FULL:
        assert {one["status"] for one in ran} == {"refused"}, ran
        assert {one["judged"]["why"] for one in ran} == {command_facts.KOLONI_REACH}
        assert judge.calls == [] and executor.started == []
    else:
        assert len(judge.calls) == 2 and {one["status"] for one in ran} == {"exited"}, ran


@pytest.mark.parametrize("mode", ["full_auto", FULL])
def test_a_shell_on_its_clis_own_check_never_takes_the_runtime_root_whole(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
    settings_env,
    mode,
):
    # (at Full auto too: no judge of KOLONİ's is told of it there)
    from app.config import load_settings

    runtime = load_settings(settings_env).runtime_root
    line = {"tool": "Bash", "input": {"command": f'cp -r "{runtime}" x'}, "result": "copied"}
    client, provider, _ = claude_app([line, {"say": "done"}])
    cid, run_id = start_native(client, project_dir, provider, mode)
    wait_run(client, cid, run_id)
    assert hooked(claude_app) == ["deny"] and DATA_LIMIT in reasons(claude_app)[0]


# --- 2: KOLONİ's own port ------------------------------------------------------------------


@pytest.mark.parametrize(
    "line",
    [
        'curl -X PATCH http://127.0.0.1:{p}/api/settings -H "Origin: http://127.0.0.1:{p}"',
        "curl localhost:{p}/api/conversations",
        "curl http://[::1]:{p}/",
        "curl http://0.0.0.0:{p}/",
        "curl http://127.1:{p}/",
        "curl http://0x7f000001:{p}/",
        "curl http://2130706433:{p}/",
        "nc 127.0.0.1 {p}",
        "echo " + "a " * 9000 + "; curl http://127.0.0.1:{p}/api/x",
        "Test-NetConnection localhost -Port {p}",
        "Test-NetConnection localhost -RemotePort {p}",
        "python -c \"import urllib.request as u; u.urlopen('http://127.0.0.1:{p}/api/x')\"",
    ],
)
def test_kolonis_own_port_is_refused_to_a_command(places, line):
    root, runtime = places
    said_ = line.format(p=8790)
    assert limit(said_, root, runtime, port=8790) == command_facts.KOLONI_PORT.format(port=8790)


@pytest.mark.parametrize(
    "line",
    [
        "curl http://127.0.0.1:8791/",
        "npm run dev -- --port 3000",
        "curl https://example.com:8790/",
        "seq 0 8790",
        "sed -n 1:8790p notes.txt",
        "ping 127.0.0.1 -n 8790",
        "echo 8790",
    ],
)
def test_another_port_or_host_is_no_limit(places, line):
    root, runtime = places
    assert limit(line, root, runtime, port=8790) == ""
    assert not own_port.reaches_port(line, 8790)


@pytest.mark.judge
def test_a_full_access_chat_cannot_reach_kolonis_api_by_a_command(
    judging,  # noqa: F811
    wait_run,
    project_dir,
    settings_env,
):
    from app.config import load_settings

    port = load_settings(settings_env).port
    line = f"curl -X PATCH http://127.0.0.1:{port}/api/settings -d x"
    client, _lead, judge, executor = judging([cmd(line, id="k1"), text("left")], [], [])
    _, cid, run_id = go(client, project_dir, mode=FULL)
    (refused,) = wait_run(client, cid, run_id)["commands"]
    why = command_facts.KOLONI_PORT.format(port=port)
    assert (refused["status"], refused["judged"]["why"]) == ("refused", why), refused
    assert executor.started == [] and judge.calls == []
    assert why in call_result(client, cid, "k1")


# --- S2, S3: the file tools at Full access --------------------------------------------------


@pytest.mark.judge
def test_a_place_koloni_keeps_stays_shut_to_the_file_tools_at_full_access(
    judging,  # noqa: F811
    wait_run,
    project_dir,
    tmp_path,
):
    from app.workspace import copies

    other = tmp_path / "other" / ".koloni" / "browser" / "profile-a"
    other.mkdir(parents=True)
    (other / "Local State").write_text('{"os_crypt": {}}\n', encoding="utf-8")
    kept = copies._user_data() / "KOLONI" / "copies" / "x"
    kept.mkdir(parents=True)
    (kept / "a.txt").write_text("a copy's work\n", encoding="utf-8")
    steps = [read(other / "Local State", "r1"), read(kept / "a.txt", "r2"), text("done")]
    client, _lead, judge, _ = judging(steps, [], [])
    _, cid, run_id = go(client, project_dir, mode=FULL)
    made = {one["provider_call_id"]: one for one in wait_run(client, cid, run_id)["tool_calls"]}
    for one in ("r1", "r2"):
        assert made[one]["status"] != "succeeded" and "KOLONİ keeps" in made[one]["result"], made
    assert judge.calls == []


@pytest.mark.judge
def test_a_list_of_a_folder_above_kolonis_runtime_is_no_refusal_at_full_access(
    judging,  # noqa: F811
    wait_run,
    project_dir,
    settings_env,
    tmp_path,
    monkeypatch,
):
    """S3: a list or search of a folder that holds KOLONİ's runtime (a home, the Desktop) runs at
    Full access; the walk passes KOLONİ's own places by."""
    runtime = Path(settings_env["KOLONI_RUNTIME_ROOT"])
    monkeypatch.setenv("KOLONI_RUNTIME_ROOT", str(runtime))  # (as the app runs: `never` knows it)
    _places.cache_clear()
    (tmp_path / "notes.md").write_text("found me\n", encoding="utf-8")
    steps = [
        step(call("list_dir", {"path": str(tmp_path)}, "l1")),
        step(call("search", {"pattern": "found me", "path": str(tmp_path)}, "s1")),
        text("done"),
    ]
    client, _lead, judge, _ = judging(steps, [], [])
    try:
        _, cid, run_id = go(client, project_dir, mode=FULL)
        made = {one["provider_call_id"]: one for one in wait_run(client, cid, run_id)["tool_calls"]}
    finally:
        _places.cache_clear()
    assert made["l1"]["status"] == "succeeded" and "notes.md" in made["l1"]["result"], made
    assert "runtime" not in made["l1"]["result"], made["l1"]["result"]
    assert made["s1"]["status"] == "succeeded" and "found me" in made["s1"]["result"], made
    assert made["l1"]["why_asked"].endswith(NOT_JUDGED) and judge.calls == []


def test_a_clis_question_too_long_for_a_card_runs_at_full_access(
    hooked_app,  # noqa: F811
    wait_run,
    project_dir,
):
    """No card at Full access - so none too long to show whole: it runs, on its row."""
    long = {"tool": "move", "parameters": {"SourcePath": "hello.py", "Note": "x" * 21_000}}
    client, provider = hooked_app([long, {"say": "done"}])
    cid, run_id = start_native(client, project_dir, provider, FULL)
    snap = wait_run(client, cid, run_id)
    assert decisions(hooked_app) == ["allow"] and snap["questions"] == []


@pytest.mark.judge
def test_a_skills_script_still_runs_by_its_own_tool_at_full_access(
    make_client,
    wait_run,
    project_dir,
    tmp_path,
):
    """run_skill_script's line is KOLONİ's own, its path in KOLONİ's store no reach of the agent's -
    a line of the agent's to the same script is refused."""
    from tests.fakes import ScriptedExecutor
    from tests.test_ag_judged import skill_folder
    from tests.test_spawn import begin

    executor = ScriptedExecutor([Script(["ok\n"])])
    script = {"skill": "tidy", "script": "scripts/check.py"}
    steps: list = [step(call("run_skill_script", script, "s1")), text("done")]
    client, _model = make_client(steps, executor=executor)
    found = {"folder": str(skill_folder(tmp_path))}
    added = client.post("/api/skills", json=found, headers=OWN)
    assert added.is_success, added.text
    one = f"/api/skills/{added.json()['id']}"
    assert client.patch(one, json={"scripts_run_unasked": False}, headers=OWN).is_success
    give(client, "Lead", "tidy")
    cid, run_id = begin(client, project_dir, mode=FULL)
    (ran,) = wait_run(client, cid, run_id)["commands"]
    assert ran["status"] == "exited" and len(executor.started) == 1, ran
    runtime = client.app.state.settings.runtime_root
    assert limit(ran["command"], project_dir, runtime) == DATA_LIMIT
