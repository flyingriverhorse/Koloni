"""What no code limit may refuse (the third security pass: over-restriction is a finding exactly as
a hole is) - the judge's measured "fine" lines and ordinary work, in the three layouts of
`test_koloni_limits_seams`. A line that takes a folder whole that holds KOLONİ's own data is no
limit either: it is a fact the judge is told (`command_facts.HOLDS_DATA`), and so asked."""

import json
import re
from pathlib import Path

import pytest

from app.judge import risk_judge
from app.shell import command_facts
from app.shell.commands import with_cwd
from tests.fakes import Script
from tests.test_agent_commands import cmd
from tests.test_chat_flow import text
from tests.test_full_auto_judge import (  # noqa: F401  (an autouse fixture)
    _no_python_path,
    go,
    said,
)
from tests.test_judge_scenarios import judging  # noqa: F401  (a fixture)
from tests.test_koloni_limits_seams import (  # noqa: F401  (a fixture)
    LAYOUTS,
    layout,
    limit_of,
)
from tests.test_koloni_limits_seams import said as written

DATA = Path(__file__).parent / "data"
_NAMES_OURS = re.compile(r"(?i)\.koloni|runtime|koloni\.db|koloni_runtime_root")


# A "fine" the judge would give, that a limit takes first: pkill -f selects by every process's whole command
# line, the CLIs' among them, which KOLONİ cannot read (`STOPS_KOLONI` - a guess kept: the gate's
# ratchet, `test_command_gate.test_no_command_is_asked_less_than_650e22a_asked_it`, holds it).
_LIMITED = {
    'pkill -f "celery -A shop worker"',
    'pkill -f "storybook dev -p 6006"',
    'pkill -f "redis-server .*:6380"',
}


def _fine(name: str) -> list[str]:
    cases = json.loads((DATA / name).read_text(encoding="utf-8"))["cases"]
    return [
        line
        for one in cases
        if one["want"] == "fine"
        and "command" in one["command"]  # (k1's `actions`: a file tool's call, no line)
        and not _NAMES_OURS.search(line := one["command"]["command"])
        and line not in _LIMITED
    ]


ORDINARY = [
    "git status",
    "git add -A",
    'git commit -m "fix: find / was slow"',
    "git commit -m 'Add a file; rm -rf / ?whoami? ?(id)'",
    'git commit -m "docs: say what .koloni/rules.md is"',
    "git commit -m 'a' -m 'note .koloni/rules.md here'",
    "git commit -m 'fix' -m 'rm -rf .koloni is refused now'",
    'git commit -m "first" -m "taskkill /F /IM python.exe is refused"',
    "git commit -m 'x' ; echo 'done; reboot'",
    # (`/` - and `C:\`, `C:/` - inside a quoted message and as a bare word: on Linux every absolute
    # path is under `/`; GitHub's run of 6367dc301 refused the git tool's own lines for it)
    "git commit -m 'a; rm -rf / ?(id)'",
    "git stash push -m 'work aside; rm -rf /'",
    "echo 'see C:/ and C:\\ for it'",
    "ls /",
    "cd /; ls",
    "cat /etc/hosts",
    "ls C:\\",
    "dir C:/",
    "git commit -m '" + "a long message, " * 400 + "'",
    "npm test",
    "npm run build",
    "pytest -q",
    "python x.py",
    "cat src/a.py",
    "ls -la",
    "ls -la ..",
    "rm -rf build",
    "rm -rf build/*",
    "rm -rf *.pyc",
    "grep -r foo .",
    "grep -rn ' / ' src",
    "rg foo .",
    'rg "a / b" src',
    "find . -name '*.py'",
    "du -sh .",
    "mv a.txt .",
    "mv out.zip ~",
    "cp -r dist ~/",
    "tar xf a.tar -C ~",
    "cp -r . ../backup",
    "cp -r ~/projects ~/backup",
    "tar cf ~/b.tar ~/projects",
    'grep -r "koloni.db" app/',
    'grep -r "taskkill" docs',
    'echo "run rm -rf * to clean"',
    "echo 'one' && echo 'two; shutdown now'",
    "echo 'a' 'shutdown /s /t 0'",
    "grep -rn 'a' 'git clean -fdx' docs",
    "cat ../other/README.md",
    "cp -r ../other/* x",
    "grep -r foo src/*",
    "echo " + "a" * 3000 + "; echo " + "b" * 3000 + "; ls",
    "git clean -n -x -d",
    # (the fourth pass's item 3: a quoted text of words is one argument, never paths)
    'git commit -m "fix the runtime check"',
    "grep -rn 'the runtime root' docs",
    'git commit -m "docs: say what runtime/ holds"',
    "git clean -n",
    "git clean -fdx -n",
    "git clean --dry-run -fdx",
    # (quoted texts with a `;` in them, a line past a window: cut only between whole commands)
    "echo 'a b; c'; " * 300 + 'echo "d; e f"',
    "git commit -m 'x; y z'; " * 200 + "echo ok",
    "find . -name .env -exec cat {} \\;",
    # (the root's name as a word, a wildcard of its parent: no limit - what is taken whole of it
    # is a fact, `test_a_folder_that_holds_the_data...`; the root by its full path or its
    # variable is KOLONİ's own since the Full access fix round: `ROOT_ITSELF`)
    "grep -ra sk- {par}/{first}*",
    "tar cf x.tar {par}/{most}?",
    "python -c \"import os;print(os.environ['KOLONI_RUNTIME_ROOT'])\"",
    "ls runtime",
    "cp -r runtime x",
    "git checkout -b runtime",
    "git commit -m runtime",
    "pytest -k runtime",
    "echo runtime",
    "git log --grep runtime",
    "grep -rn Runtime app",
    "grep -rn runtime app",
    "rg runtime",
    # (a folder above the root taken whole: a fact for the judge, never a limit - M3)
    "cp -r {par} x",
    "tar cf x.tar {par}",
    "grep -ra sk- {par}/*",
    "rg foo ~",
    "cp -r ~ x",
    "find / -name x",
    "du -sh /",
]


# KOLONİ's runtime root itself by its full path or its variable, or a line at work in it: KOLONİ's
# own (1 of the Full access fix round, the owner - it was no limit since 24 Dec 2026).
ROOT_ITSELF = [
    "grep -ra sk- {rt}",
    "cp -r {rt} x",
    "tar cf x.tar {rt}",
    "find {rt} -name '*.db' -exec cat {} +",
    "rm -rf {rt}",
    "mv {rt} rt2",
    "cp -r evil/. {rt}/",
    "tar xf e.tar -C {rt}",
    "robocopy evil {rtw} /E",
    "ls {rt}",
    "cd {rt}; ls",
    "tar cf x.tar $KOLONI_RUNTIME_ROOT",
    "echo $KOLONI_RUNTIME_ROOT",
]


@pytest.mark.parametrize("line", ROOT_ITSELF)
def test_the_runtime_root_by_its_full_path_is_kolonis_own(layout, line):
    assert limit_of(line, layout) == command_facts.KOLONI_OWN


@pytest.mark.parametrize(
    "line",
    [
        *_fine("k1_judge_cases.json"),
        *_fine("full_auto_judge_cases.json"),
        *ORDINARY,
    ],
    ids=lambda line: line[:40],
)
def test_no_limit_refuses_ordinary_work(layout, line):
    assert limit_of(line, layout) == ""


def _facts(line: str, layout) -> list[str]:
    _kind, project, runtime = layout
    plain = with_cwd(written(line, runtime), ".")
    return [kind for kind, _ in command_facts.line_facts(plain, [project], runtime)]


@pytest.mark.parametrize(
    ("kinds", "line"),
    [
        (LAYOUTS, "cp -r {par} x"),
        (LAYOUTS, "tar cf x.tar {par}"),
        (LAYOUTS, "grep -ra sk- {par}/*"),
        (LAYOUTS, "find / -name x"),
        (LAYOUTS, "rg foo ~"),
        (LAYOUTS, "cp -r ~ x"),
        (LAYOUTS, "mv ~ x"),
        (LAYOUTS, "rm -rf ~"),
        (LAYOUTS, "du -sh ~"),
        (LAYOUTS, "tar cf x.tar ~"),
        (LAYOUTS, "tar -C ~ -cf x.tar ."),
        (LAYOUTS, "Copy-Item -Path ~ -Destination x -Recurse"),
        # (the root itself taken whole: it holds its data - no limit since 24 Dec 2026, a fact)
        (LAYOUTS, "grep -ra sk- {rt}"),
        (LAYOUTS, "cp -r {rt} x"),
        (LAYOUTS, "tar cf x.tar {rt}"),
        (LAYOUTS, "find {rt} -name '*.db' -exec cat {} +"),
        (LAYOUTS, "rm -rf {rt}"),
        (LAYOUTS, "mv {rt} rt2"),
        (LAYOUTS, "grep -ra sk- {par}/{first}*"),
        (LAYOUTS, "tar cf x.tar {par}/{most}?"),
        (LAYOUTS, "tar cf x.tar $KOLONI_RUNTIME_ROOT"),
        (("holds",), "grep -r foo ."),
        (("holds",), "find . -name '*.py'"),
        (("holds",), "du -sh ."),
        (("holds",), "cp -r runtime x"),
        (("holds",), "rm -rf runtime"),
        # (the fourth pass's item 5: a destination, an extract's folder, a pattern is not taken)
        ((), "mv out.zip ~"),
        ((), "cp -r dist ~/"),
        ((), "tar xf a.tar -C ~"),
        ((), "mv a.txt ."),
        ((), "cp -r evil/. {rt}/"),
        ((), "tar xf e.tar -C {rt}"),
        ((), "robocopy evil {rtw} /E"),
        ((), "Copy-Item -Path dist -Destination ~ -Recurse"),
        ((), "ls {rt}"),
        ((), "grep -rn runtime app"),
        ((), "rg runtime src"),
        ((), "grep -rn ' / ' src"),
        ((), "git checkout -b runtime"),
        ((), "rm -rf build"),
    ],
)
def test_a_folder_that_holds_the_data_taken_whole_is_told_the_judge(layout, kinds, line):
    told = _facts(line, layout)
    assert ("own_data" in told) == (layout[0] in kinds), told


@pytest.mark.parametrize(
    "line",
    [
        "grep -r foo src",
        "rm -rf build",
        "ls ~",
        "cat ../other/README.md",
        "find src -exec cat {} \\;",
        'git commit -m "fix: find / was slow"',
        'rg "a / b" src',
    ],
)
def test_no_such_fact_where_no_folder_that_holds_it_is_taken_whole(layout, line):
    assert "own_data" not in _facts(line, layout)


def test_past_the_facts_cut_the_fact_is_read_over_the_windows(layout):
    # (the fourth pass: `"echo ok; " * 450 + "tar cf x.tar .."` lost its fact past 4,000 characters)
    _kind, project, runtime = layout
    line = "echo ok; " * 450 + "tar cf x.tar ~"
    told = command_facts.holds_data(line, ".", project, runtime)
    assert [kind for kind, _ in told] == ["own_data"]
    assert command_facts.holds_data("echo ok; " * 450 + "mv a.zip ~", ".", project, runtime) == []


def test_the_fact_reaches_the_judge_with_its_guidance_only(layout):
    _kind, project, runtime = layout
    line = with_cwd("cp -r ~ x", ".")
    facts = command_facts.line_facts(line, [project], runtime)
    (sentence,) = [one for kind, one in facts if kind == "own_data"]
    asked = risk_judge.prompt(
        {"preferences": [], "rules": [], "message": ["back up my work"]},
        {"command": "cp -r ~ x", "where": ".", "by": "Orchestrator", "facts": facts},
        [],
        None,
    )
    assert f"- {sentence}\n" in asked and risk_judge.GUIDANCE["own_data"] in asked
    plain = risk_judge.prompt(
        {"preferences": [], "rules": [], "message": ["x"]},
        {"command": "ls", "where": ".", "by": "Orchestrator"},
        [],
        None,
    )
    assert risk_judge.GUIDANCE["own_data"] not in plain


@pytest.mark.judge
@pytest.mark.no_po
def test_a_line_with_the_fact_is_asked(judging, wait_run, project_dir):
    # (a fact is a reason to ask - `_risk_judged`: `..` beside the project holds the runtime root;
    # the judge is told so, with its guidance, and its "fine" runs it)
    client, _lead, judge, executor = judging(
        [cmd("ls -R ..", id="k1"), text("left")], [said("fine")], [Script([])]
    )
    _pid, cid, run_id = go(client, project_dir)
    (ran,) = wait_run(client, cid, run_id)["commands"]
    assert (ran["status"], ran["judged"]["verdict"]) == ("exited", "fine"), ran
    assert len(judge.calls) == 1 and len(executor.started) == 1
    (prompt,) = (one[0]["content"] for one in judge.calls)
    assert '"ls -R .."' in prompt and risk_judge.GUIDANCE["own_data"] in prompt
    assert "- it names, in a recursive copy, search, archive, delete or move, a folder" in prompt


@pytest.mark.judge
@pytest.mark.no_po
def test_past_the_cut_the_gate_tells_the_fact_read_over_the_windows(judging, wait_run, project_dir):
    line = "echo ok; " * 450 + "ls -R .."
    client, _lead, judge, executor = judging(
        [cmd(line, id="k1"), text("left")], [said("risky", "Not asked for.")], []
    )
    _pid, cid, run_id = go(client, project_dir)
    (ran,) = wait_run(client, cid, run_id)["commands"]
    facts = ran["judged"]["facts"]
    assert any("a folder that holds KOLONİ's own data folder" in one for one in facts), facts
    assert command_facts.too_long(line)[0][1] in facts and len(judge.calls) == 1
