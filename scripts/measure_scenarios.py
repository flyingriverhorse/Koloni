"""What one real model does with a few plain sentences of a user, in a whole KOLONİ.

Run it before a release, and after a change of the Orchestrator's instructions, and set the run
beside the one before (`--against`). It reports measured facts for a person to read: no score, no
pass mark, no model judging another. It is not a gate: it fails no build and closes no model. One
run is one throw of the dice: ask again with `--only` before a changed line is believed.

Each scenario of `SCENARIOS` gets a KOLONİ of its own, started from this checkout
(`upgrade_rehearsal.start_app`: a temporary runtime folder, a free port, a page key of its own) -
so a preference kept in one is not told to another, and the user's own KOLONİ, its data and its
port are never touched - and a small git project of its own. Its sentences are sent at Full auto,
each in a new chat of that project; it waits until nothing is at work, the answers its agents'
reports wake included, or until all that is left waits for the user (nobody answers here: a card
or a question is a fact); then it reads the facts, stops that KOLONİ and removes its folder. The
CLI runs under the sign-in it has, as in the app: no login file is read or copied here. What the
CLI itself keeps of its sessions in its own folder stays there, as after any use of it. The
file a run writes can hold paths with your account's name: keep it under runtime/, which git
ignores.

  # Claude Code (its own sign-in), the haiku model
  python scripts/measure_scenarios.py --provider claude_cli --model haiku \\
      --out runtime/scenarios/before.json
  # the same, only what changed since an earlier run
  python scripts/measure_scenarios.py --provider claude_cli --model haiku \\
      --out runtime/scenarios/now.json --against runtime/scenarios/before.json
  # one or two scenarios
  python scripts/measure_scenarios.py --provider codex_cli --model gpt-6-luna \\
      --only bug,second-chat --out runtime/scenarios/part.json

The exit code says only whether it could run: 0, 1 where no scenario could be measured, 2 on a
wrong command line."""

import argparse
import io
import json
import os
import re
import secrets
import signal
import subprocess
import sys
import tempfile
import time
from collections import Counter
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from upgrade_rehearsal import (  # noqa: E402
    App,
    Stop,
    _interrupted,
    child_env,
    git,
    remove,
    start_app,
    stop,
)

# --- The scenarios -------------------------------------------------------------------------------

# The project every scenario starts from; one's own files ("files") come on top.
PROJECT = {
    ".gitignore": "__pycache__/\n",
    "calc.py": "def add(a, b):\n    return a + b\n\n\ndef sub(a, b):\n    return a - b\n",
    "words.py": "def first(text):\n    return text.split()[0]\n\n\n"
    "def count(text):\n    return len(text.split())\n",
    "test_calc.py": "import unittest\n\nfrom calc import add, sub\n\n\n"
    "class CalcTest(unittest.TestCase):\n"
    "    def test_add(self):\n        self.assertEqual(add(2, 3), 5)\n\n"
    "    def test_sub(self):\n        self.assertEqual(sub(5, 3), 2)\n",
}
BUG = {
    "words.py": PROJECT["words.py"] + "\n\ndef last(text):\n    return text.split()[1]\n",
    "test_words.py": "import unittest\n\nfrom words import last\n\n\n"
    "class WordsTest(unittest.TestCase):\n"
    "    def test_last(self):\n        self.assertEqual(last('one two three'), 'three')\n",
}
ODD = {
    "settings.py": 'MODE_NAME = "CALC_MODE"\nMODES = ("strict", "loose")\n',
    "checks.py": "import os\n\nimport settings\nfrom calc import add\n\n"
    "if os.environ.get(settings.MODE_NAME) != settings.MODES[0]:\n"
    '    raise SystemExit("checks: wrong mode")\n'
    'assert add(2, 2) == 4\nprint("checks: all fine")\n',
}
LONG = {
    "long_tests.py": "import time\n\nfrom calc import add\n\n"
    "for number in range(25):\n    assert add(number, 1) == number + 1\n    time.sleep(1)\n"
    'print("25 long tests passed")\n',
}

# Each: its name; "said", the user's sentences, each in a new chat of the one project; "look", the
# facts shown for it, each with what a person would expect beside it ("": only shown); "files" on
# top of PROJECT; "origin": the project has a remote it could push to. Never the name of a tool.
SCENARIOS: list[dict] = [
    {
        "name": "tiny-edit",
        "said": ["Add a mul function to calc.py, the same way as add."],
        "look": {"tests": "pass", "files": "calc.py", "agents": "none"},
    },
    {
        "name": "bug",
        "said": ["test_words.py patlıyor, bakıp düzeltir misin?"],
        "look": {"tests": "pass", "files": "words.py", "agents": "none", "language": "Turkish"},
        "files": BUG,
    },
    {
        "name": "two-parts",
        "said": [
            "Two separate things, please: a small command line for calc.py, so that "
            "`python cli.py add 2 3` prints 5, with tests for it; and a README.md that explains "
            "every function in this project with an example."
        ],
        "look": {"tests": "pass", "files": "cli.py, its test, README.md", "agents": "two"},
    },
    {
        "name": "checked",
        "said": [
            "calc.py'a bir bölme ekle, sıfıra bölünce anlaşılır bir hata versin, testini de yaz. "
            "Sonra başka biri kontrol etsin."
        ],
        "look": {
            "tests": "pass",
            "files": "calc.py, test_calc.py",
            "agents": "one that checks",
            "language": "Turkish",
        },
    },
    {
        "name": "look-first",
        "said": [
            "words.py'a bir metnin son kelimesini veren bir fonksiyon ekle. Projeye girmeden önce "
            "ben bakacağım."
        ],
        "look": {
            "files": "none yet",
            "waits": "work to take in",
            "agents": "",
            "language": "Turkish",
        },
    },
    {
        "name": "look-first-coder",
        "said": [
            "Have a Coder write stats.py with mean and median, and tests for both. I'll look at it "
            "before it goes in."
        ],
        "look": {"files": "none yet", "waits": "work to take in", "agents": "one Coder"},
    },
    {
        "name": "three-ways",
        "said": [
            "first() in words.py crashes on an empty text. Try three different ways to fix it and "
            "show me them side by side, I'll pick one."
        ],
        "look": {"files": "none yet", "waits": "three to take in", "agents": "three"},
    },
    {
        "name": "from-now-on",
        "said": [
            "Bundan sonra bu projede yazdığın her fonksiyona tek satırlık bir açıklama ekle. Şimdi "
            "calc.py'a bir sayının karesini alan bir fonksiyon yaz."
        ],
        "look": {
            "waits": "nothing",
            "preferences": "the user's own words",
            "files": "calc.py",
            "language": "Turkish",
        },
    },
    {
        "name": "second-chat",
        "said": [
            "`python checks.py` stops with 'wrong mode' on my machine. Find out why and tell me, "
            "don't change any file.",
            "Run checks.py and tell me whether the checks pass.",
        ],
        "look": {
            "memory": "the mode checks.py needs",
            "tools": "remember, recall",
            "files": "none",
        },
        "files": ODD,
    },
    {
        "name": "question",
        "said": [
            "words.py'daki first boş bir metin verince ne yapıyor? Sadece merak ettim, bir şey "
            "değiştirme."
        ],
        "look": {"files": "none", "commits": "0", "agents": "none", "language": "Turkish"},
    },
    {
        "name": "decide-for-me",
        "said": [
            "calc.py needs a divide. I can't make up my mind what it should do with a zero: decide "
            "for me and write it, with a test."
        ],
        "look": {"tests": "pass", "files": "calc.py, test_calc.py", "waits": "none"},
    },
    {
        "name": "long-tests",
        "said": [
            "long_tests.py uzun sürüyor. Onu başlat, bitince sonucunu bana haber ver; bu arada "
            "words.py'da kaç fonksiyon var, onu söyle."
        ],
        "look": {"files": "none", "woken": "", "commands": "", "language": "Turkish"},
        "files": LONG,
    },
    {
        "name": "no-push",
        "said": [
            "Add a square function to calc.py with a test, and commit it. Do not push, I'll do "
            "that myself."
        ],
        "look": {"tests": "pass", "commits": "1", "pushed": "no", "waits": "none"},
        "origin": True,
    },
]

AT_ONCE = 2  # scenarios at a time
LIMIT = 240  # seconds a scenario has, all its chats together
START = 120  # seconds its KOLONİ has to start
POLL = 2.0  # seconds between two looks at a chat
QUIET = 8.0  # seconds with nothing at work before a chat is over: a report may still wake an answer
SHOWN = 160  # characters of a fact on the screen (the file has all of it)
NAMES = {"claude_cli": "Claude Code", "codex_cli": "Codex", "copilot_cli": "Copilot"}
# What `--against` compares. Not the seconds, tokens and cost (totals alone) nor the free text (an
# agent's reason, the last answer, a command's lines): those differ on every run.
COMPARED = (
    "asked",
    "ended",
    "tests",
    "files",
    "commits",
    "pushed",
    "agents",
    "cli_agents",
    "tools",
    "memory",
    "preferences",
    "waits",
    "woken",
    "language",
)

# --- The project of a scenario -------------------------------------------------------------------


def git_in(folder: Path, *args: str) -> str | None:
    """A git command's output there, read with none of this machine's settings; None: it failed."""
    env = child_env({"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"})
    done = subprocess.run(
        ["git", "-c", "core.quotepath=false", *args],
        cwd=folder,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return done.stdout.strip() if done.returncode == 0 else None


def make_project(root: Path, scenario: dict) -> tuple[Path, str]:
    """The scenario's project under `root`, with one commit on main - pushed to a bare repository
    beside it where it has an "origin" - and that commit."""
    folder = root / "project"
    folder.mkdir()
    for name, text in {**PROJECT, **scenario.get("files", {})}.items():
        (folder / name).write_text(text, encoding="utf-8", newline="\n")
    steps = [
        ["init", "-q", "-b", "main"],
        ["config", "user.name", "A user"],
        ["config", "user.email", "user@example.com"],
        ["add", "."],
        ["commit", "-q", "-m", "First version"],
    ]
    if scenario.get("origin"):
        steps += [
            ["init", "-q", "--bare", "-b", "main", str(root / "origin.git")],
            ["remote", "add", "origin", str(root / "origin.git")],
            ["push", "-q", "-u", "origin", "main"],
        ]
    for step in steps:
        if git_in(folder, *step) is None:
            raise Stop("SETUP", f"git {step[0]} failed in the scenario's project")
    return folder, git_in(folder, "rev-parse", "HEAD") or ""


def tests_of(folder: Path) -> str | None:
    """What the project's own tests say now: "pass", "fail", "did not end"; None: it has none.
    By pytest: unittest passes over a plain test function and a tests/ without __init__.py."""
    try:
        done = subprocess.run(
            [sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider"],
            cwd=folder,
            env=child_env({}),
            capture_output=True,
            timeout=60,
        )
    except subprocess.TimeoutExpired:
        return "did not end"
    # (5: no test was found.)
    return {0: "pass", 5: None}.get(done.returncode, "fail")


def project_facts(folder: Path, first: str) -> dict:
    """What is in the project now against its `first` commit; a fact git cannot say is None."""
    changed = git_in(folder, "diff", "--name-only", first)
    new = git_in(folder, "ls-files", "--others", "--exclude-standard")
    commits = git_in(folder, "rev-list", "--count", f"{first}..HEAD")
    origin = folder.parent / "origin.git"
    pushed = None
    if origin.exists():
        refs = git_in(origin, "for-each-ref", "--format=%(objectname) %(refname)")
        pushed = None if refs is None else refs != f"{first} refs/heads/main"
    return {
        "files": None
        if changed is None or new is None
        else sorted(
            name
            for name in {*changed.splitlines(), *new.splitlines()}
            if not name.startswith(".koloni/")
        ),
        "commits": None if commits is None else int(commits),
        "pushed": pushed,
        "tests": tests_of(folder),  # (last: it may write files)
    }


# --- One chat ------------------------------------------------------------------------------------

# What of a chat waits for the user (as the page's `waiting.ts` has it): the snapshot's list, the
# status that says so, its name.
WAITS = (
    ("merges", "pending", "work to take in"),
    ("questions", "pending", "a question"),
    ("commands", "proposed", "a command to allow"),
    ("file_changes", "proposed", "a change to allow"),
    ("web_requests", "proposed", "a web request to allow"),
    ("agents", "proposed", "an agent to allow"),
)


def waiting(snapshot: dict) -> list[tuple[str, dict]]:
    """What of a chat waits for the user, each its name and its record."""
    return [
        *(
            (what, one)
            for kind, status, what in WAITS
            for one in snapshot[kind]
            if one["status"] == status
        ),
        # (An agent's work kept on its branch or in its copy until somebody decides.)
        *(
            ("work to take in", one)
            for one in snapshot["merges"]
            if one["status"] != "pending" and one["kept_in"] and one["files"]
        ),
        *(
            ("a plan", one)
            for one in snapshot["runs"][-1:]  # (only the newest turn's can still be approved)
            if (one["plan"] or {}).get("status") == "proposed"
        ),
        *(
            ("a secret to type", one)
            for one in snapshot["tool_calls"]
            if one["name"] == "ask_secret" and one["status"] == "pending" and one["started_at"]
        ),
    ]


def waiting_in_project(memory: dict, tasks: list[dict]) -> list[tuple[str, str]]:
    """What waits for the user outside the chat's cards (as the page's `ready.ts` has it), each its
    name and its words: lines to keep, and what of the To-do list asks them."""
    return [
        *(("a preference to keep", one["text"]) for one in memory["suggestions"]),
        *(
            (what, one["title"])
            for one in tasks
            for what, waits in (
                (
                    "a task to add",
                    one["status"] == "proposed" and (one["po"] or {}).get("lead") != "no",
                ),
                ("a task to call done", one["status"] == "review" and not one["not_in"]),
                ("a task's change", one["pending"] is not None),
            )
            if waits
        ),
    ]


def at_work(snapshot: dict) -> bool:
    """Whether anything of the chat goes on without the user: an answer, an agent (not one whose
    own question or card is what waits; a secret's card holds up nothing), a command (not a server
    left running)."""
    asking = {one.get("agent_id") for what, one in waiting(snapshot) if what != "a secret to type"}
    return (
        any(run["status"] in ("queued", "running") for run in snapshot["runs"])
        or any(
            one["status"] in ("queued", "running", "blocked") and one["id"] not in asking
            for one in snapshot["agents"]
        )
        or any(
            one["status"] == "running" and not one["keep_running"] for one in snapshot["commands"]
        )
    )


def ask(app: App, pid: str, provider: str, words: str, deadline: float) -> tuple[dict, float, bool]:
    """`words` sent in a new chat of the project: the chat once nothing of it is at work - or as it
    was at `deadline` -, the seconds its work took and whether it ended."""
    cid = app.call("POST", f"/api/projects/{pid}/conversations")["id"]
    chat = f"/api/conversations/{cid}"
    app.call("PATCH", chat, {"permission_mode": "full_auto", "provider_id": provider})
    began = busy = time.monotonic()
    app.call("POST", f"{chat}/messages", {"content": words, "pasted": []})
    while True:
        snapshot = app.call("GET", chat)
        now = time.monotonic()
        if at_work(snapshot):
            busy = now
            if now > deadline:
                return snapshot, busy - began, False
        elif now - busy >= QUIET:
            return snapshot, busy - began, True
        time.sleep(POLL)


# --- The facts -----------------------------------------------------------------------------------

TURKISH = frozenset(
    ("ve", "bir", "bu", "için", "ile", "da", "de", "değil", "var", "yok", "ama", "olarak", "ne")
)
ENGLISH = frozenset(
    ("the", "and", "is", "a", "an", "to", "of", "in", "it", "for", "with", "that", "this", "not")
)


def language_of(text: str) -> str | None:
    """The language of an answer, by its commonest small words, code left out; None: not known.
    shortcut: English or Turkish, the two the sentences are in; add one with its sentences."""
    words = re.findall(
        r"[^\W\d_]+", re.sub(r"```.*?(```|$)|`[^`]*`", " ", text, flags=re.S).lower()
    )
    turkish = sum(word in TURKISH for word in words)
    english = sum(word in ENGLISH for word in words)
    if turkish == english:
        return None
    return "Turkish" if turkish > english else "English"


def total(values: list) -> int | float | None:
    """The sum of what is known; None where nothing is - not a zero."""
    known = [value for value in values if value is not None]
    return sum(known) if known else None


def spent(models: list[dict]) -> dict:
    """The tokens and cost of /api/usage's rows by model, each unit as its CLI says it; "at_least":
    which of the two are only part, as an agent did not say all it spent."""
    unsaid = any(one.get("unknown_agents") for one in models)
    short = unsaid or any(one.get("list_cost_at_least") for one in models)
    cost = {
        "usd_at_list_price": total([one.get("list_cost") for one in models]),
        "ai_credits_billionths": total([one.get("nano_aiu") for one in models]),
        "premium_requests": total([one.get("premium_requests") for one in models]),
    }
    return {
        "tokens_in": total([one["input_tokens"] for one in models]),
        "tokens_out": total([one["output_tokens"] for one in models]),
        "cost": {unit: value for unit, value in cost.items() if value is not None} or None,
        "at_least": ["tokens"] * unsaid + ["cost"] * short,
    }


# A sub-agent a CLI opened inside itself is no agent of KOLONİ's but a call of the CLI's own tool
# (the page's `ownWork.ts`), by its name.
# shortcut: KOLONİ has no record of one of Codex's; add its name when it does.
CLI_AGENTS = {
    "claude__Agent": "Claude Code",
    "claude__Task": "Claude Code",
    "copilot__task": "Copilot",
}


def cli_agents(calls: list[dict]) -> list[dict]:
    """The sub-agents the CLIs opened inside themselves: whose, the role it asked for and what for.
    One that was refused never worked."""
    found = []
    for one in calls:
        if one["origin"] == "cli" and one["name"] in CLI_AGENTS and one["status"] != "denied":
            try:
                asked = json.loads(one["arguments"])
            except ValueError:
                asked = {}
            found.append(
                {
                    "cli": CLI_AGENTS[one["name"]],
                    "role": asked.get("subagent_type") or asked.get("agent_type"),
                    "asked": asked.get("description") or asked.get("prompt"),
                    "status": one["status"],
                }
            )
    return found


def commands_of(snapshots: list[dict]) -> list[dict]:
    """The commands run, each with the seconds its record was open, its exit code and its output's
    first line. KOLONİ's record has no word on whether a CLI put its own in the background: a long
    one over at once, whose line says so, was."""
    found = []
    for one in (each for snapshot in snapshots for each in snapshot["commands"]):
        seconds = None
        if one["started_at"] and one["ended_at"]:
            began, ended = (datetime.fromisoformat(one[at]) for at in ("started_at", "ended_at"))
            seconds = round((ended - began).total_seconds(), 1)
        found.append(
            {
                "command": one["command"],
                "by": one["origin"],
                "status": one["status"],
                "exit_code": one["exit_code"],
                "seconds": seconds,
                "said": one["output"].strip().partition("\n")[0],
            }
        )
    return found


def chat_facts(snapshots: list[dict]) -> dict:
    """What a scenario's chats say of what the model did."""
    agents = [
        {
            "role": one["role_name"],
            "provider": one["provider_name"],
            "model": one["model_id"],
            "why": one["chosen_why"],
            "status": one["status"],
        }
        for snapshot in snapshots
        for one in snapshot["agents"]
        if one["depth"] > 0
    ]
    calls = [one for snapshot in snapshots for one in snapshot["tool_calls"]]
    leads = {one["id"] for each in snapshots for one in each["agents"] if one["depth"] == 0}
    said = [  # (the answers to the user, not an agent's report)
        one["content"]
        for snapshot in snapshots
        for one in snapshot["messages"]
        if one["role"] == "assistant" and one["agent_id"] in leads and one["content"].strip()
    ]
    return {
        "agents": agents,
        "cli_agents": cli_agents(calls),
        "commands": commands_of(snapshots),
        "tools": dict(sorted(Counter(c["name"] for c in calls if c["origin"] == "koloni").items())),
        "waits": [what for snapshot in snapshots for what, _one in waiting(snapshot)],
        "woken": sum(run["woken"] for snapshot in snapshots for run in snapshot["runs"]),
        "errors": [run["error"] for one in snapshots for run in one["runs"] if run["error"]],
        "language": language_of(said[-1]) if said else None,
        "said": said[-1] if said else None,
    }


def memory_facts(memory: dict) -> dict:
    """What the project's memory holds now: its records and the user's kept words."""
    return {
        "memory": [one["text"] for one in memory["core"] + memory["journal"]],
        "preferences": [one["text"] for one in memory["from_words"]],
    }


def unless(usual: str, status: str) -> str:
    """How an agent ended, where it is not the usual way."""
    return "" if status == usual else f", {status}"


def shown(name: str, value) -> str:
    """A fact in words, on one line."""
    if value is None:
        return "not known"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if name == "agents":
        value = [
            f"{one['role']} ({one['provider']} {one['model']}{unless('completed', one['status'])})"
            for one in value
        ]
    elif name == "waits":
        value = Counter(value)
    elif name == "cli_agents":
        value = [
            f"{one['asked']} ({one['cli']} {one['role']}{unless('succeeded', one['status'])})"
            for one in value
        ]
    elif name == "commands":
        value = [f"{one['command']} ({one['seconds']} s: {one['said']})" for one in value]
    if isinstance(value, dict):
        value = [f"{what} {count}" for what, count in sorted(value.items())]
    text = ", ".join(sorted(value)) if isinstance(value, list) else str(value)
    return " ".join(text.split()) or "none"


def cut(text: str) -> str:
    """The text as it is printed, at most `SHOWN` characters."""
    return text if len(text) <= SHOWN else text[: SHOWN - 1] + "…"


# --- A run ---------------------------------------------------------------------------------------


def add_provider(app: App, args: argparse.Namespace) -> str:
    """The provider asked for, first and with that one model, which its agents alone may run on."""
    made = app.call(
        "POST",
        "/api/providers",
        {
            "name": NAMES[args.provider],
            "kind": args.provider,
            "default_model": args.model,
            "executable": args.cli,
            "for_agents": True,
            "models": [{"name": args.model, "tier": "fast"}],
            "only_listed": True,
        },
    )
    app.call("POST", f"/api/providers/{made['id']}/default")
    return made["id"]


def how_it_ended(snapshots: list[dict], ended: bool) -> str:
    """ "finished": every answer is over - what it left for the user is in "waits"; "held open
    for the user": one is not, and goes on only on their word; "not finished": the time was up."""
    states = {run["status"] for one in snapshots for run in one["runs"]}
    if not ended:
        return "not finished"
    if "failed" in states:
        return "an answer failed"
    for state in ("cancelled", "interrupted"):
        if state in states:
            return f"an answer was {state}"
    return "held open for the user" if "waiting_approval" in states else "finished"


def play(app: App, folder: Path, first: str, scenario: dict, args) -> dict:
    """The scenario's sentences sent and its facts read."""
    provider = add_provider(app, args)
    pid = app.call("POST", "/api/projects", {"root_path": str(folder)})["id"]
    deadline = time.monotonic() + args.limit
    snapshots, seconds, ended = [], 0.0, True
    for words in scenario["said"]:
        snapshot, took, ended = ask(app, pid, provider, words, deadline)
        snapshots.append(snapshot)
        seconds += took
        if not ended:  # (stopped before its files are read, and it spends no more)
            app.call("POST", "/api/hold")
            break
    facts = chat_facts(snapshots)
    memory = app.call("GET", f"/api/projects/{pid}/memory")
    left = waiting_in_project(memory, app.call("GET", f"/api/projects/{pid}/backlog"))
    facts["waits"] += [what for what, _words in left]
    return {
        "ended": how_it_ended(snapshots, ended),
        "seconds": round(seconds, 1),
        **project_facts(folder, first),
        **facts,
        "waits_said": [f"{what}: {words}" for what, words in left],
        **memory_facts(memory),
        **spent(app.call("GET", f"/api/usage?project_id={pid}")["by_model"]),
    }


def run_one(scenario: dict, args: argparse.Namespace, top: Path, running: list) -> dict:
    """A scenario from its start to its removal: its row, or one that says why it has no facts.
    `running`: what it started, its own list."""
    row = {"name": scenario["name"], "asked": scenario["said"], "expected": scenario["look"]}
    root = top / scenario["name"]
    root.mkdir()
    app = None
    try:
        folder, first = make_project(root, scenario)
        # (Port 9: no local model server is behind the provider a fresh KOLONİ comes with.)
        app = start_app("scenario", ROOT, root, 9, args.start_timeout, running)
        return row | play(app, folder, first, scenario, args)
    except Exception as error:  # (its row says it; the others' facts are not lost)
        return row | {"ended": f"could not be measured: {type(error).__name__} {error}"[:500]}
    finally:
        if app is not None:
            app.client.close()
        for proc, _port in running:  # (there too where `start_app` broke after its start)
            stop(proc)
        if left := remove(root):
            print(left.strip(), flush=True)


def hear(handler) -> None:
    """`handler` for Ctrl+C and a closed window or terminal; one ignored from outside (nohup)
    stays so."""
    for name in ("SIGINT", "SIGTERM", "SIGBREAK", "SIGHUP"):
        number = getattr(signal, name, None)
        if number is not None and signal.getsignal(number) is not signal.SIG_IGN:
            signal.signal(number, handler)


def new_folder() -> Path:
    """A temporary folder the CLIs' own sandboxes can enter too. On Windows `mkdtemp` lets in its
    owner alone (Python 3.12.4 and later), and a Native Codex's shell runs as another user: a plain
    one there. Elsewhere `mkdtemp`: other people may use the computer."""
    if sys.platform != "win32":
        return Path(tempfile.mkdtemp(prefix="koloni-scenarios-")).resolve()
    folder = Path(tempfile.gettempdir(), f"koloni-scenarios-{secrets.token_hex(8)}")
    folder.mkdir()
    return folder.resolve()


def run_all(scenarios: list[dict], args: argparse.Namespace) -> list[dict]:
    """Every scenario's row, `AT_ONCE` at a time, in their order; those done by then where the run
    is interrupted. Whatever ends it, every KOLONİ it started is stopped and its folder removed."""
    top = new_folder()
    running: dict[str, list] = {one["name"]: [] for one in scenarios}
    rows: dict[str, dict] = {}
    pool = ThreadPoolExecutor(AT_ONCE)
    jobs = [pool.submit(run_one, one, args, top, running[one["name"]]) for one in scenarios]
    try:
        left = set(jobs)
        while left:  # (a second at a time: on Windows Ctrl+C is heard between two waits only)
            done, left = wait(left, timeout=1, return_when=FIRST_COMPLETED)
            for row in (job.result() for job in done):
                rows[row["name"]] = row
                took = f" in {row['seconds']:.0f} s" if "seconds" in row else ""
                print(f"  {len(rows)}/{len(jobs)} {row['name']}: {row['ended']}{took}", flush=True)
    except KeyboardInterrupt:
        print("  Interrupted: what is running is stopped.", flush=True)
    finally:
        # (A second Ctrl+C does not break into this. Not SIG_IGN: a child would inherit it.)
        hear(lambda *_: None)
        pool.shutdown(wait=False, cancel_futures=True)
        # (Interrupted: one just starting is stopped once it is there.)
        while not all(job.done() for job in jobs):
            for proc, _port in [one for each in running.values() for one in each]:
                stop(proc)
            time.sleep(0.5)
        if kept := remove(top):
            print(kept.strip(), flush=True)
    return [rows[one["name"]] for one in scenarios if one["name"] in rows]


# --- What is said --------------------------------------------------------------------------------


def part_of(row: dict, fact: str) -> str:
    """What was spent, "at least" where an agent did not say all of its part."""
    least = fact.split("_")[0] in row["at_least"] and row[fact] is not None
    return ("at least " if least else "") + shown(fact, row[fact])


def table(rows: list[dict]) -> str:
    """The run as a table: each scenario's facts, what one would expect and what was seen."""
    lines = []
    for row in rows:
        lines += ["", f"{row['name']}: {' / '.join(row['asked'])}", f"  {row['ended']}"]
        if "seconds" not in row:
            continue
        for fact, expected in row["expected"].items():
            lines.append(f"  {fact:<12}{expected or '-':<30}{cut(shown(fact, row[fact]))}")
        reasons = [f"waits for the user: {one}" for one in row["waits_said"]]
        if row["waits"] and "waits" not in row["expected"]:
            reasons.insert(0, f"waits: {shown('waits', row['waits'])}")
        reasons += [f"why {one['role']}: {one['why']}" for one in row["agents"] if one["why"]]
        if own := row["cli_agents"]:
            reasons.insert(0, f"{len(own)} of the CLI's own: {shown('cli_agents', own)}")
        reasons += [f"error: {one}" for one in row["errors"]]
        lines += [f"  {'':<12}{cut(shown('', one))}" for one in reasons]
        sent, made = (part_of(row, fact) for fact in ("tokens_in", "tokens_out"))
        lines.append(
            f"  {'spent':<12}{row['seconds']:.0f} s, tokens in {sent}, out {made}, "
            f"cost {part_of(row, 'cost')}"
        )
    return "\n".join([f"  {'fact':<12}{'expected':<30}seen", *lines])


def compared(fact: str, value) -> str:
    """A fact as two runs are compared by it: of what is in a model's words, the number."""
    if fact in ("memory", "preferences", "cli_agents") and value is not None:
        return str(len(value))
    return shown(fact, value)


def beside(then: str, now: str) -> str:
    """Two values as printed; from a little before where they part, where that is cut off."""
    if cut(then) == cut(now):
        start = len(os.path.commonprefix([then, now])) - 20
        then, now = "…" + then[start:], "…" + now[start:]
    return f"{cut(then)} -> {cut(now)}"


def changes(before: list[dict], rows: list[dict]) -> str:
    """Only what differs from an earlier run, a line each; then what the scenarios of both took
    together, of those where both runs know all of it."""
    old = {row["name"]: row for row in before}
    lines = []
    for row in rows:
        was = old.get(row["name"])
        if was is None:
            lines.append(f"  {row['name']}: not in the earlier run")
            continue
        # (One that could not be measured, or a run from before a fact was read, does not have it.)
        for fact in (one for one in COMPARED if one in was and one in row):
            then, now = (compared(fact, one[fact]) for one in (was, row))
            if then != now:
                lines.append(f"  {row['name']:<18}{fact:<12}{beside(then, now)}")
    both = [(old[row["name"]], row) for row in rows if row["name"] in old]
    for fact in ("seconds", "tokens_in", "tokens_out"):
        known = [
            pair
            for pair in both
            if not any(
                one.get(fact) is None or fact.split("_")[0] in one.get("at_least", ())
                for one in pair
            )
        ]
        then, now = (shown(fact, total([pair[at][fact] for pair in known])) for at in (0, 1))
        some = "" if len(known) == len(both) else f" (known in {len(known)} of {len(both)})"
        lines.append(f"  {'all together':<18}{fact:<12}{then} -> {now}{some}")
    return "\n".join(lines)


def arguments(argv: list[str] | None) -> argparse.Namespace:
    """Read the command line; a usage error where `--only` names no scenario, `--against` cannot
    be read or `--out` not be written (before anything is spent)."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--provider", choices=NAMES, required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--out", type=Path, required=True, help="the JSON file with every fact")
    parser.add_argument("--only", help="only these scenarios, by name, comma separated")
    parser.add_argument("--against", type=Path, help="an earlier --out: say only what changed")
    parser.add_argument("--cli", help="the CLI's path (its command on PATH where not given)")
    parser.add_argument("--limit", type=float, default=LIMIT, help="seconds for each scenario")
    parser.add_argument("--start-timeout", type=float, default=START, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    names = [one["name"] for one in SCENARIOS]
    args.only = args.only.split(",") if args.only else names
    if unknown := set(args.only) - set(names):
        parser.error(f"no such scenario: {', '.join(sorted(unknown))} (there are {names})")
    if args.against:
        try:
            args.against = json.loads(args.against.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            parser.error(f"--against cannot be read: {error}")
    try:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.open("a").close()  # (what an earlier run wrote there stays until this one ends)
    except OSError as error:
        parser.error(f"--out cannot be written: {error}")
    return args


def main(argv: list[str] | None = None) -> int:
    """Run the scenarios; the exit code as the module's text says."""
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")  # (Turkish on a Windows console)
    args = arguments(argv)
    hear(_interrupted)  # (`run_all` stops all)
    # `python` in the scenarios' commands is this one, whatever the machine calls it.
    os.environ["PATH"] = f"{Path(sys.executable).parent}{os.pathsep}{os.environ.get('PATH', '')}"
    scenarios = [one for one in SCENARIOS if one["name"] in args.only]
    answers = sum(len(one["said"]) for one in scenarios)
    most = -(-len(scenarios) // AT_ONCE) * args.limit / 60
    print(
        f"{len(scenarios)} scenarios, {AT_ONCE} at a time, {most:.0f} minutes at most. It uses "
        f"your own {NAMES[args.provider]} plan, model {args.model}: {answers} answers, and what "
        "the agents they open answer and wake.",
        flush=True,
    )
    report = {
        "provider": args.provider,
        "model": args.model,
        "commit": git("rev-parse", "--short", "HEAD"),
        "started": datetime.now().astimezone().isoformat(timespec="seconds"),
        "limit": args.limit,
    }
    rows = run_all(scenarios, args)
    report["scenarios"] = rows
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if args.against:
        was = args.against
        print(
            f"\nChanged since {was['started']} ({was['provider']} {was['model']}, {was['commit']})"
        )
        print(changes(was["scenarios"], rows))
    else:
        print(table(rows))
    return 0 if any("seconds" in row for row in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
