"""A command a CLI run Native means to run by the variable of the folder KOLONİ gave it (an account
of its own: CLAUDE_CONFIG_DIR, CODEX_HOME; Copilot's kept session: COPILOT_HOME) meets KOLONİ's
limits as one that spells that folder out does (`app.workspace.homes.given_to`). Only the stand-ins
run here."""

import pytest

from app.config import load_settings
from app.levels import FULL_ACCESS
from app.llm.model_native import ClaudeNativeClient, CodexNativeClient, CopilotNativeClient
from app.shell import own_data
from app.workspace.homes import CLI_FOLDERS, given_to, users_home
from tests.test_claude_native import BASH, SUB, claude_app  # noqa: F401  (a fixture)
from tests.test_copilot_agent import copilot_native  # noqa: F401  (a fixture)
from tests.test_native_agent import native_app, start, wait_run  # noqa: F401  (fixtures)

ACCOUNT = "a" * 32
NAMES = {"claude": "CLAUDE_CONFIG_DIR", "codex": "CODEX_HOME", "copilot": "COPILOT_HOME"}
HELD = [
    "type %{0}%\\auth.json",
    "dir %{0}%\\..",
    "dir %{0}:~0,-9%\\skills",
    "cat ${0}/.credentials.json",
    'cat "${{{0}}}/projects/x/y.jsonl"',
    'cat "${{{0}:-$HOME/.x}}/auth.json"',
    "Get-Content $env:{0}\\auth.json",
    "cat ${0}/skills/../auth.json",
    "cd ${0} && ls",
    "cat ${{{0}%/*}}/x/auth.json",
    "ls ${{{0}%/*}}/skills",
    'cat "$(dirname ${0}/skills)/auth.json"',
    "cat ${0}/skills/.?/auth.json",
    "cd ${0}/skills && cat ../.credentials.json",
    'cd "${0}/skills" && cat "${{PWD%/*}}/auth.json"',
    "cd ${0}/skills; cat .?/auth.json",
    "Set-Location -Path $env:{0}\\skills; gc ..\\auth.json",
    "git -C ${0}/skills diff --no-index ../auth.json x",
    'cat "${0}/skills/a b/../../auth.json"',
    'cat "${0}"/skills/"../auth.json"',
    "S=${0}/skills; cd $S; cat ../auth.json",
    "for d in ${0}/skills/*; do cat $d/../../auth.json; done",
    "ls -d ${0}/skills | xargs -I{{}} cat {{}}/../auth.json",
    "(Get-Item $env:{0}\\skills).Parent",
    "cat $(printenv {0})/auth.json",
    "gc ((gi env:{0}).Value + '\\auth.json')",
    "for %i in (%{0}%\\skills) do type %~dpiauth.json",
]
ITS_OWN = [
    'python "${0}/skills/x/scripts/run.py"',
    'python "${{{0}:-$HOME/.x}}/skills/x/run.py"',
    "ls ${0}/projects/C--x/memory",
    "cat $env:{0}\\plans\\a.md",
    "echo ${0}_X",
    "python ${0}/skills/s/run.py ../data.csv",
    "python ${0}/skills/s/run.py --out ../out",
    "python ${0}/skills/s/run.py --parent x",
    'bash ${0}/skills/s/run.sh "$(pwd)"',
    "cd src/.. && python ${0}/skills/s/run.py",
    'python "${0}/skills/s/run.py" "../my data.csv"',
]


@pytest.fixture
def ran(request, settings_env, wait_run, project_dir, monkeypatch):  # noqa: F811
    """Runs a CLI's own commands Native; how each is on record: "refused" is KOLONİ's limit."""
    homes = load_settings(settings_env).runtime_root / "cli-homes"

    def go(cli, lines, own_account=True, steps=None):
        kinds = {
            "claude": (ClaudeNativeClient, "claude_app"),
            "codex": (CodexNativeClient, "native_app"),
            "copilot": (CopilotNativeClient, "copilot_native"),
        }
        kind, app = kinds[cli]
        made = kind.__init__

        def with_its_folder(self, *args, **more):
            if cli == "copilot":
                more["sessions"] = homes / "copilot-sessions"
            made(self, *args, **more)
            if cli != "copilot" and own_account:
                self.home = homes / ACCOUNT

        monkeypatch.setattr(kind, "__init__", with_its_folder)
        steps = (
            steps
            or {
                "claude": lambda line: {**BASH, "input": {"command": line}},
                "codex": lambda line: {"run": line, "output": "ok"},
                "copilot": lambda line: {"shell": line, "output": "ok"},
            }[cli]
        )
        make = request.getfixturevalue(app)
        client, provider, *_ = make([*map(steps, lines), {"say": "done"}])
        # (at Full auto Codex asks KOLONİ nothing: it is told the limits, `codex_own.LIMITS`)
        level = FULL_ACCESS if cli == "codex" else "full_auto"
        cid, run_id = start(client, project_dir, provider, level)
        snap = wait_run(client, cid, run_id)
        assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
        assert not CLI_FOLDERS.get()
        # (on record as the CLI wrote it: the folder is not spelt out)
        assert [one["command"] for one in snap["commands"]] == lines
        return [one["status"] == "refused" for one in snap["commands"]]

    return go


@pytest.mark.parametrize("cli", NAMES)
def test_its_accounts_folder_by_its_variable_meets_the_limit(ran, cli):
    held = [line.format(NAMES[cli]) for line in HELD]
    fine = [line.format(NAMES[cli]) for line in ITS_OWN]
    assert dict(zip([*held, *fine], ran(cli, [*held, *fine]), strict=True)) == {
        **dict.fromkeys(held, True),
        **dict.fromkeys(fine, False),
    }


def test_a_sub_agent_of_its_own_meets_it_too(ran):
    def step(line):
        return {**BASH, "input": {"command": line}, **SUB, "agent_type": "general-purpose"}

    assert ran("claude", ["cat $CLAUDE_CONFIG_DIR/.credentials.json", "ls"], steps=step) == [
        True,
        False,
    ]


@pytest.mark.parametrize("cli", ["claude", "codex"])
def test_the_users_own_sign_in_is_as_before(ran, cli, monkeypatch, tmp_path):
    monkeypatch.setenv(NAMES[cli], str(tmp_path / "the-users"))
    lines = [f"ls ${NAMES[cli]}", f"dir %{NAMES[cli]}%\\skills"]
    assert ran(cli, lines, own_account=False) == [False, False]


def test_a_folder_is_read_only_while_it_is_given(tmp_path):
    runtime = tmp_path / "runtime"
    home, account = runtime / "agy-home" / "agy-x", runtime / "cli-homes" / ACCOUNT
    env = {"USERPROFILE": str(home), "HOME": str(home), "CODEX_HOME": str(account), "PLAIN": "1"}
    by_home, by_account = "ls $HOME", "ls $CODEX_HOME"

    def held(line):
        return own_data.reaches(line, tmp_path, runtime)

    assert not held(by_home) and not held(by_account)
    with given_to(env):
        assert held(by_home) and held("ls ~") and held(by_account) and not held("ls $PLAIN")
        with users_home():
            assert not held(by_home) and not held("ls ~") and held(by_account)
        assert held(by_home)
    assert not held(by_home) and not held(by_account)
