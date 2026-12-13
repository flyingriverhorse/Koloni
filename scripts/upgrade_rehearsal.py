"""The upgrade rehearsal, before a release PR: the previous release runs with sample data made
through its own API and stops; this checkout opens the same data and checks that the old chat
opens, a task still names its story and a new decision is taken in the same chat (C0-C6).

    python scripts/upgrade_rehearsal.py [--from <tag-or-commit>] [--keep]

The previous release is the newest tag v* reachable from HEAD that is not on HEAD's own commit;
`--from HEAD` rehearses this checkout against itself (the self-test). It needs git, node (the
e2e's stand-in model, frontend/e2e/fake-model.mjs) and this checkout's environment, which runs the
old code too. It downloads nothing and reaches nothing beyond this machine. Exit 0 when no check
failed (a SKIP is none), 1 otherwise - and 1 too where no check could be made at all. Heavy's
`upgrade` job runs it (.github/CI.md)."""

import argparse
import contextlib
import hashlib
import io
import json
import os
import random
import re
import secrets
import shutil
import signal
import socket
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

import httpx

REPO = Path(__file__).resolve().parent.parent
STAND_IN = REPO / "frontend" / "e2e" / "fake-model.mjs"
DONE = {"completed", "failed", "cancelled", "interrupted"}
# Each survives 0200's and 0202's merges (one project: its own value); spawn_max_agents (a
# project's until 0202) keeps spawn_agent offered. suggest_tasks (off kept the PO from proposing
# tasks) is GONE.
SETTINGS = {"suggest_tasks": False, "away_minutes": 15, "spawn_max_agents": 3}
# ...of which a version since removed on purpose: set on the old one, not looked for after (0.1.14:
# the Scout's request after a turn is gone, and its switch with it).
GONE = frozenset({"suggest_tasks"})
# fake-model.mjs's two branches the rehearsal leans on: one sentence and no tool; note_decision.
ASK = "what can you do here, 86a"
DECIDE = "k-karar-notu: where should the cart keep its items?"
DECIDED = "Use SQLite for the cart"
STORY, TASK = "Rehearsal story", "Rehearsal task"
PROBLEM = re.compile(r"Traceback|ImportError|ModuleNotFoundError")
# What app/main.py prints once it listens (`show_link`: "KOLONİ is open at http://..."); the "İ" is
# left out of the match, as a log's encoding may differ.
STARTED = re.compile(r"is open at http")
# Run in a tree, as its app is started there: the `app` it imports, and its migrations' head (in the
# tree, not here: a migration imports `app`, which here is the editable install's).
PROBE = (
    "import app; print(app.__file__, flush=True); from alembic.script import ScriptDirectory; "
    "print(ScriptDirectory('alembic').get_current_head())"
)
# Read here per line: a FastAPI app's answer to a path it has no route for.
NO_ROUTE = '{"detail":"Not Found"}'


class Stop(Exception):
    """The run cannot go on: `kind` (SETUP, SEED) and why, its report line."""

    def __init__(self, kind: str, why: str):
        super().__init__(why)
        self.kind = kind


class Refused(Exception):
    """An answer other than the one expected; `status` is its HTTP status, `no_route` whether
    the version has no such route at all."""

    def __init__(self, status: int, why: str, no_route: bool = False):
        super().__init__(why)
        self.status, self.no_route = status, no_route


# --- What is compared (no git, no server) ------------------------------------------------------


def previous_tag(tags: list[tuple[str, str]], head: str) -> str | None:
    """The newest of `tags` ((name, commit), newest first) that is not on `head`'s commit."""
    return next((name for name, commit in tags if commit != head), None)


def pins(lock_text: str) -> set[str]:
    """A lock's pin lines (`name==version`), its comments left out."""
    lines = (line.strip() for line in lock_text.splitlines())
    return {line for line in lines if line and not line.startswith("#")}


def expected_hash(tree: Path) -> str | None:
    """The `api_hash` an app started in `tree` gives at /api/health (`app/api/health.py`)."""
    try:
        text = (tree / "frontend" / "src" / "api" / "generated.ts").read_bytes()
    except OSError:
        return None
    return hashlib.sha256(text.replace(b"\r\n", b"\n")).hexdigest()[:12]


def compare_chat(recorded: list, found: list) -> str | None:
    """None where `found` is `recorded` ([id, role, content] each), in order; else what differs
    first."""
    for at, (want, got) in enumerate(zip(recorded, found, strict=False), 1):
        if list(want) != list(got):
            return f"message {at}: expected {list(want)!r:.150}, found {list(got)!r:.150}"
    if len(recorded) != len(found):
        return f"{len(recorded)} messages expected, {len(found)} found"
    return None


def setting_found(key: str, app_settings: dict | None, project: dict) -> tuple[str, object] | None:
    """Where `key` is after the upgrade and its value: the app's settings, else the project's;
    None: in neither."""
    for where, values in (("app", app_settings or {}), ("project", project)):
        if key in values:
            return where, values[key]
    return None


def messages_of(snapshot: dict) -> list[list]:
    """A snapshot's messages as [id, role, content] each, in order."""
    return [[one["id"], one["role"], one["content"]] for one in snapshot["messages"]]


# --- Processes ---------------------------------------------------------------------------------


def port_free(port: int) -> bool:
    """Whether port `port` can be bound on 127.0.0.1 now."""
    with socket.socket() as probe:
        if sys.platform != "win32":  # (a closed connection's TIME_WAIT is no process)
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True


def free_port() -> int:
    """A free port in 20000-48999: above every port this machine's other KOLONİs and e2e runs
    use, below Windows' range for outgoing connections.
    shortcut: free when asked, not held - a process that takes it first wins, and the app's log
    says "address already in use"; run again."""
    while not port_free(port := random.randint(20000, 48999)):
        pass
    return port


def child_env(extra: dict[str, str]) -> dict[str, str]:
    """This environment without what would point a child at other code or another KOLONİ's
    settings, and with `extra`."""
    kept = {
        name: value
        for name, value in os.environ.items()
        if name.upper() not in ("PYTHONPATH", "PYTHONSAFEPATH")
        and not name.upper().startswith("KOLONI_")
    }
    return kept | extra


def spawn(command: list[str], cwd: Path, env: dict[str, str], log: Path) -> subprocess.Popen:
    """A child in a process group of its own, its output into `log`: Ctrl+C in this window
    reaches this script alone, which stops it (`stop`)."""
    with log.open("ab") as out:
        if sys.platform == "win32":
            return subprocess.Popen(
                command,
                cwd=cwd,
                env=env,
                stdout=out,
                stderr=subprocess.STDOUT,
                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
            )
        return subprocess.Popen(
            command, cwd=cwd, env=env, stdout=out, stderr=subprocess.STDOUT, start_new_session=True
        )


def stop(proc: subprocess.Popen, gently: bool = True) -> str:
    """'stopped' (its own shutdown within 20 s: Ctrl+Break, SIGINT on POSIX) or 'killed' (with
    what it started: `taskkill /T`, the process group)."""
    if proc.poll() is not None:
        return f"had exited ({proc.returncode})"
    if gently:
        with contextlib.suppress(OSError, subprocess.TimeoutExpired):
            if sys.platform == "win32":
                os.kill(proc.pid, signal.CTRL_BREAK_EVENT)
            else:
                os.killpg(proc.pid, signal.SIGINT)
            proc.wait(20)
    how = "stopped" if proc.poll() is not None else "killed"
    if sys.platform == "win32":
        if how == "killed":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)
    else:
        with contextlib.suppress(OSError):  # (and what it left in its group)
            os.killpg(proc.pid, signal.SIGKILL)
    with contextlib.suppress(subprocess.TimeoutExpired):
        proc.wait(10)
    return how if proc.poll() is not None else f"left running (pid {proc.pid})"


def answered(url: str, proc: subprocess.Popen, seconds: float, what: str) -> httpx.Response:
    """GET `url` until it answers 200 (a moment's refusal or a slow answer is "not yet"); Stop
    where `proc` exits first or `seconds` pass."""
    deadline = time.monotonic() + seconds
    with httpx.Client(trust_env=False, timeout=10) as client:
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                raise Stop("SETUP", f"{what} exited ({proc.returncode}) before {url} answered")
            with contextlib.suppress(httpx.HTTPError):
                if (answer := client.get(url)).status_code == 200:
                    return answer
            time.sleep(0.5)
    raise Stop("SETUP", f"{what}: {url} did not answer in {seconds:.0f} s")


def git(*args: str) -> str:
    """The stripped output of a git command in this checkout; CalledProcessError where it fails."""
    return subprocess.run(
        ["git", *args], cwd=REPO, capture_output=True, text=True, check=True
    ).stdout.strip()


def unpack(rev: str, dest: Path) -> None:
    """`rev`'s tree into `dest`, by `git archive` (nothing written in .git, no `tar` needed)."""
    dest.mkdir()
    with subprocess.Popen(
        ["git", "archive", "--format=tar", rev], cwd=REPO, stdout=subprocess.PIPE
    ) as tar:
        assert tar.stdout is not None
        with tarfile.open(fileobj=tar.stdout, mode="r|") as archive:
            archive.extractall(dest, filter="data")
        # (the record's zero padding past the end marker, read too: left unread, git may be cut
        # off writing it - exit 141 - by the tree's size alone)
        tar.stdout.read()
    if tar.returncode:
        raise Stop("SETUP", f"git archive {rev} failed ({tar.returncode})")


def probe(tree: Path, label: str) -> str:
    """The migrations' head of `tree`, once a start there imports that tree's own `app` - not
    the editable install's of another checkout (Stop)."""
    done = subprocess.run(
        [sys.executable, "-c", PROBE],
        cwd=tree,
        env=child_env({}),
        capture_output=True,
        text=True,
        timeout=120,
    )
    lines = done.stdout.splitlines()
    if lines and not Path(lines[0]).resolve().is_relative_to(tree.resolve()):
        raise Stop("SETUP", f"the {label} run imported another app: {lines[0]}, not {tree}'s")
    if done.returncode or len(lines) != 2:
        raise Stop("SETUP", f"the {label} tree's app does not start: {done.stderr[-300:]}")
    return lines[1]


# --- One running KOLONİ ------------------------------------------------------------------------


@dataclass
class App:
    """One running KOLONİ: its process, port, page key and log, and a client for its API (`call`).
    `seconds` is how long it took to start."""

    label: str
    proc: subprocess.Popen
    port: int
    key: str
    log: Path
    seconds: float = 0.0
    client: httpx.Client = field(init=False)

    def __post_init__(self):
        self.origin = f"http://127.0.0.1:{self.port}"
        self.client = httpx.Client(
            base_url=self.origin, headers={"X-KOLONI-Key": self.key}, timeout=60, trust_env=False
        )

    def call(self, method: str, path: str, body: object = None, expect=(200, 201)):
        """The answer's JSON; Refused where its status is not one of `expect`."""
        # (Writes say they are from the app's own page: `require_origin`, `require_own_origin`.)
        headers = {"Origin": self.origin} if method != "GET" else {}
        answer = self.client.request(method, path, json=body, headers=headers)
        if answer.status_code in expect:
            return answer.json() if answer.content else None
        if answer.status_code == 405 or answer.text == NO_ROUTE:
            why = f"the {self.label} version has no such route: {method} {path}"
            raise Refused(answer.status_code, why, no_route=True)
        raise Refused(
            answer.status_code,
            f"{method} {path} answered {answer.status_code}: {answer.text[:300]}",
        )


def start_app(label: str, tree: Path, root: Path, model: int, seconds: float, running: list) -> App:
    """KOLONİ started in `tree` on the runtime root under `root`, once /api/health answers with
    the API of `tree` (Stop: it exits, it is late, or it is another tree's)."""
    port, key = free_port(), secrets.token_urlsafe(24)
    env = child_env(
        {
            "KOLONI_RUNTIME_ROOT": str(root / "runtime"),
            "KOLONI_PORT": str(port),
            "KOLONI_PAGE_KEY": key,
            "KOLONI_OPEN_BROWSER": "0",
            "KOLONI_MODEL_BASE_URL": f"http://127.0.0.1:{model}/v1",
            "KOLONI_GEMINI_URL": f"http://127.0.0.1:{model}",
            "KOLONI_DETECT_CLI": "0",
            "KOLONI_CATALOGUE_REFRESH": "0",
            "KOLONI_CLOCK": "0",
            "KOLONI_MCP_HOME": str(root / "mcp-home"),
            "KOLONI_LOCAL_SERVER": str(root / "no-llama-server"),
            "KOLONI_NVIDIA_SMI": str(root / "no-nvidia-smi"),
            # (0.1.14: the project it adds is made a git repository - by git reading no setting of
            # this machine's.)
            "GIT_CONFIG_GLOBAL": str(root / "gitconfig"),
            "GIT_CONFIG_NOSYSTEM": "1",
        }
    )
    (root / "gitconfig").touch()
    began = time.monotonic()
    log = root / f"{label}-app.log"
    proc = spawn([sys.executable, "-m", "app.main"], tree, env, log)
    running.append((proc, port))
    try:
        health = answered(f"http://127.0.0.1:{port}/api/health", proc, seconds, f"the {label} app")
        if (found := health.json().get("api_hash")) != (want := expected_hash(tree)):
            raise Stop(
                "SETUP", f"the {label} run imported another app: api_hash {found}, not {want}"
            )
    except Stop:
        stop(proc, gently=False)  # (its data is read next: no app may hold it)
        raise
    return App(label, proc, port, key, log, time.monotonic() - began)


def start_stand_in(root: Path, running: list) -> int:
    """Today's fake-model.mjs (v0.1.10's has no note_decision), on a port of its own."""
    node = shutil.which("node")
    if node is None:
        raise Stop("SETUP", "no node on PATH: the stand-in model is frontend/e2e/fake-model.mjs")
    port = free_port()
    env = child_env({"FAKE_MODEL_PORT": str(port)})
    proc = spawn([node, str(STAND_IN)], REPO, env, root / "stand-in.log")
    running.append((proc, port))
    answered(f"http://127.0.0.1:{port}/v1/models", proc, 30, "the stand-in model")
    return port


# --- The sample data, through the old version's own API ----------------------------------------


def core(app: App, step: str, method: str, path: str, body: object = None, expect=(200, 201)):
    """A step the checks need: Stop (SEED) where the old version refuses it."""
    try:
        return app.call(method, path, body, expect)
    except Refused as refused:
        raise Stop("SEED", f"{refused} ({step})") from None


def turn(app: App, cid: str, words: str, seconds: float) -> tuple[dict, dict]:
    """`words` sent in chat `cid`, and its run waited for: the chat and the run as it ended, or
    as it was when `seconds` passed."""
    sent = core(app, "a turn", "POST", f"/api/conversations/{cid}/messages", {"content": words})
    run_id = sent["run"]["id"]
    deadline = time.monotonic() + seconds
    while True:
        snapshot = core(app, "a turn", "GET", f"/api/conversations/{cid}")
        run = next((one for one in snapshot["runs"] if one["id"] == run_id), {"id": run_id})
        if run.get("status") in DONE or time.monotonic() > deadline:
            return snapshot, run
        time.sleep(0.5)


def put_settings(app: App, pid: str, notes: list[str]) -> dict:
    """Each of SETTINGS where the old version takes it - its project, else (refused there, as
    0.1.11 refuses the app's) the app's settings - and the value its answer shows."""
    kept = {}
    for key, value in SETTINGS.items():
        try:
            try:
                answer = app.call("PATCH", f"/api/projects/{pid}", {key: value}, (200,))
            except Refused as refused:
                if refused.status != 422:
                    raise
                answer = app.call("PATCH", "/api/settings", {key: value}, (200,))
        except Refused as refused:
            if refused.status not in (404, 405, 422):
                raise Stop("SEED", f"{refused} (setting {key})") from None
            notes.append(f"SKIP the old version takes {key} nowhere: {refused}")
            continue
        if key in answer:
            kept[key] = answer[key]
        else:  # (a version without the setting ignores it: this checkout seeded as the old one)
            notes.append(f"SKIP the old version's answer has no {key}")
    return kept


def seed(app: App, root: Path, seconds: float, notes: list[str]) -> dict:
    """A project with three settings, a chat of two completed turns, a story and a task of it -
    and what the old version shows of them, which the checks compare with."""
    project = root / "project"
    project.mkdir()
    (project / "hello.py").write_text("print('hi')\n")
    made = core(app, "add the project", "POST", "/api/projects", {"root_path": str(project)})
    pid = made["id"]
    settings = put_settings(app, pid, notes)
    cid = core(app, "open a chat", "POST", "/api/conversations", {"project_id": pid}, (201,))["id"]
    try:  # (as e2e's openFreshConversation: no plan turn, where note_decision is not offered)
        app.call("PATCH", f"/api/conversations/{cid}", {"plan_first": False}, (200,))
    except Refused as refused:
        notes.append(f"SKIP plan_first off: {refused}")
    for n in (1, 2):
        _snapshot, run = turn(app, cid, ASK, seconds)
        if run.get("status") != "completed":
            raise Stop("SEED", f"turn {n} ended {run.get('status')}: {run.get('error')}")
    told = story_and_task(app, pid, notes)
    snapshot = core(app, "record", "GET", f"/api/conversations/{cid}")
    if (count := len(snapshot["messages"])) < 4:  # (else C1 could compare nothing with nothing)
        raise Stop("SEED", f"the chat has {count} messages after two turns, 4 or more expected")
    return told | {
        "pid": pid,
        "cid": cid,
        "settings": settings,
        "messages": messages_of(snapshot),
        "runs": {one["id"]: one["status"] for one in snapshot["runs"]},
    }


def story_and_task(app: App, pid: str, notes: list[str]) -> dict:
    """A story and a task in it, as the old version lists them - none where it has no route for
    them (stories came in 0.1.8): C2 is then a SKIP."""
    stories = f"/api/projects/{pid}/stories"
    try:
        sid = app.call("POST", stories, {"title": STORY}, (201,))["id"]
        task = {"title": TASK, "story_id": sid}
        tid = app.call("POST", f"/api/projects/{pid}/backlog", task, (201,))["id"]
        tasks = app.call("GET", f"/api/projects/{pid}/backlog")
        tree = app.call("GET", stories)
    except Refused as refused:
        if not refused.no_route:
            raise Stop("SEED", f"{refused} (a story and its task)") from None
        notes.append(f"SKIP a story and its task: {refused}")
        return {"sid": None, "tid": None}
    return {
        "sid": sid,
        "tid": tid,
        "task": next(one for one in tasks if one["id"] == tid and one["story_id"] == sid),
        "story": next(one for one in tree["stories"] if one["id"] == sid),
    }


# --- The checks, on the new code -----------------------------------------------------------------


def chat_opens(app: App, data: dict) -> tuple[str, str]:
    """C1: the old chat opens as it was recorded.
    PASS where it has the same messages in the same order, its runs have the same statuses, and
    its project still lists it; else FAIL, saying what differs."""
    snapshot = app.call("GET", f"/api/conversations/{data['cid']}", expect=(200,))
    if why := compare_chat(data["messages"], messages_of(snapshot)):
        return "FAIL", why
    runs = {one["id"]: one["status"] for one in snapshot["runs"]}
    if changed := {k: (v, runs.get(k)) for k, v in data["runs"].items() if runs.get(k) != v}:
        return "FAIL", f"runs (was, now): {changed}"
    listed = [one["id"] for one in app.call("GET", f"/api/projects/{data['pid']}/conversations")]
    if data["cid"] not in listed:
        return "FAIL", "the project's list of chats has it no more"
    return "PASS", f"{len(data['messages'])} messages, same ids, same order; runs as they were"


def task_names_story(app: App, data: dict) -> tuple[str, str]:
    """C2: the task still names its story.
    PASS where the task keeps its title and story and the story is listed; SKIP where the old
    version made no story; else FAIL."""
    if data["tid"] is None:
        return "SKIP", "the old version made no story"
    tasks = {one["id"]: one for one in app.call("GET", f"/api/projects/{data['pid']}/backlog")}
    task = tasks.get(data["tid"])
    if task is None:
        return "FAIL", f"task {data['tid']} is gone"
    title, story = data["task"]["title"], data["story"]["title"]
    if task["title"] != title or task.get("story_id") != data["sid"]:
        return "FAIL", f"{task['title']!r}, story_id {task.get('story_id')}, {data['sid']} expected"
    if task.get("story_title", story) != story:  # (where the field is)
        return "FAIL", f"story_title {task.get('story_title')!r}, {story!r} expected"
    tree = app.call("GET", f"/api/projects/{data['pid']}/stories")
    if not any(one["id"] == data["sid"] and one["title"] == story for one in tree["stories"]):
        return "FAIL", f"the stories list no {story!r} {data['sid']}"
    return "PASS", f"story_id {data['sid']}, the story listed"


def decision_taken(app: App, data: dict, seconds: float) -> tuple[str, str]:
    """C3: a new decision is taken in the same chat.
    A new turn (`DECIDE`) must complete, leave the old messages as they were, add 2 or more, and
    leave a "noted" decision with `DECIDED` for that chat in the project's decisions; else FAIL."""
    snapshot, run = turn(app, data["cid"], DECIDE, seconds)
    if run.get("status") != "completed":
        return "FAIL", f"the turn ended {run.get('status')}: {run.get('error')}"
    found, old = messages_of(snapshot), data["messages"]
    if why := compare_chat(old, found[: len(old)]):
        return "FAIL", f"the old messages changed: {why}"
    if len(found) < len(old) + 2:
        return "FAIL", f"{len(found) - len(old)} new messages, 2 or more expected"
    rows = app.call("GET", f"/api/projects/{data['pid']}/decisions")["rows"]
    if not any(
        row["kind"] == "noted"
        and row["conversation_id"] == data["cid"]
        and DECIDED in f"{row['what']} {row.get('quote')}"
        for row in rows
    ):
        said = [one["result"] for one in snapshot["tool_calls"] if one["name"] == "note_decision"]
        return "FAIL", f"no noted decision of the chat; note_decision answered {said or 'nothing'}"
    return "PASS", f"the turn completed, {DECIDED!r} noted in the same chat"


def settings_kept(app: App, data: dict, app_settings: dict | None) -> tuple[str, str]:
    """C4: each setting the old version took is still there (`setting_found`), with its value.
    SKIP where the old version took none."""
    if not data["settings"]:
        return "SKIP", "the old version took none"
    project = app.call("GET", f"/api/projects/{data['pid']}")
    wrong = []
    for key, value in data["settings"].items():
        found = setting_found(key, app_settings, project)
        if key in GONE:
            if found is not None:
                wrong.append(f"{key} {found[1]!r} ({found[0]}) is back, removed on purpose")
            continue
        if found is None:
            wrong.append(f"{key} lost in the upgrade")
        elif found[1] != value:
            wrong.append(f"{key} {found[1]!r} ({found[0]}), {value!r} expected")
    kept = ", ".join(f"{key}={value!r}" for key, value in data["settings"].items())
    return ("FAIL", "; ".join(wrong)) if wrong else ("PASS", kept)


def checks(app: App, data: dict, seconds: float) -> list[tuple[str, str, str]]:
    """C0-C4 on the running new code; a check that cannot be made fails, saying why."""
    try:
        app_settings = app.call("GET", "/api/settings", expect=(200,))
        c0 = ("PASS", f"up in {app.seconds:.1f} s with its own API; /api/settings answers")
    except Refused as refused:
        app_settings = None
        c0 = ("SKIP" if refused.status == 404 else "FAIL", f"up; {refused}")
    results = [(c0[0], "C0 it starts", c0[1])]
    for name, check in (
        ("C1 the old chat opens", lambda: chat_opens(app, data)),
        ("C2 the task names its story", lambda: task_names_story(app, data)),
        ("C3 a new decision in the same chat", lambda: decision_taken(app, data, seconds)),
        ("C4 settings kept", lambda: settings_kept(app, data, app_settings)),
    ):
        try:
            status, detail = check()
        except (Refused, Stop, httpx.HTTPError, KeyError, TypeError) as error:
            status, detail = "FAIL", f"{type(error).__name__}: {error}"
        results.append((status, name, detail))
    return results


def schema(db: Path) -> tuple[str | None, list, list]:
    """The database's alembic revision, its integrity_check and its foreign_key_check."""
    with contextlib.closing(sqlite3.connect(f"{db.as_uri()}?mode=ro", uri=True)) as conn:
        (at,) = conn.execute("SELECT version_num FROM alembic_version").fetchone() or (None,)
        return (
            at,
            conn.execute("PRAGMA integrity_check").fetchall(),
            conn.execute("PRAGMA foreign_key_check").fetchall(),
        )


def db_checks(root: Path, old: str, head: str) -> tuple[str, str, str]:
    """C5, read once the new code stopped."""
    db = root / "runtime" / "data" / "koloni.db"
    try:
        at, whole, keys = schema(db)
    except sqlite3.Error as error:
        return "FAIL", "C5 the database", f"it cannot be read: {error}"
    wrong = [f"schema {at}, {head} expected"] if at != head else []
    backups = sorted((db.parent / "backups").glob(f"koloni-{old}-*.db"))
    if backups:  # (a copy that is not the old schema is no way back)
        try:
            saved = schema(backups[-1])[0]
        except sqlite3.Error as error:
            saved = f"unreadable ({error})"
        if saved != old:
            wrong.append(f"backup {backups[-1].name} is at schema {saved}, {old} expected")
    if whole != [("ok",)]:
        wrong.append(f"integrity_check {whole[:3]}")
    if keys:
        wrong.append(f"foreign_key_check: {len(keys)} rows, the first {keys[0]}")
    if old != head and not backups:
        wrong.append(f"no backup koloni-{old}-*.db")
    backup = f"backup {backups[-1].name}" if backups else "no backup (no migration)"
    detail = "; ".join(wrong) or f"schema {at}, integrity ok, no foreign key broken, {backup}"
    return ("FAIL" if wrong else "PASS", "C5 the database", detail)


def problems(text: str) -> list[str]:
    """The lines of a log that match `PROBLEM`: a Traceback, ImportError or ModuleNotFoundError."""
    return [line for line in text.splitlines() if PROBLEM.search(line)]


def log_check(text: str) -> tuple[str, str, str]:
    """C6 on the new app's log (and koloni.log's new lines): the start line is there, no problem."""
    if not STARTED.search(text):
        return "FAIL", "C6 the logs", "the new app's log has no start line"
    if found := problems(text):
        return "FAIL", "C6 the logs", f"{len(found)} lines such as {found[0].strip()[:200]!r}"
    return "PASS", "C6 the logs", "start line, no Traceback, ImportError or ModuleNotFoundError"


def tail(path: Path, lines: int = 25) -> str:
    """The last `lines` lines of a file; a note where it cannot be read."""
    with contextlib.suppress(OSError):
        return "\n".join(path.read_text("utf-8", "replace").splitlines()[-lines:])
    return f"({path} cannot be read)"


# --- The run -------------------------------------------------------------------------------------


def say(line: str) -> None:
    """Print a line at once (flushed)."""
    print(line, flush=True)


def previous(source: str | None) -> str:
    """The revision rehearsed from: --from's, else the previous release's tag."""
    if source:
        return source
    tags = []
    # (each tag's commit: an annotated tag's peeled one first, a light tag's own alone)
    form = "--format=%(refname:short) %(*objectname) %(objectname)"
    listed = git("for-each-ref", "--merged", "HEAD", "--sort=-v:refname", form, "refs/tags/v*")
    for line in listed.splitlines():
        name, commit, *_tag = line.split()
        tags.append((name, commit))
    if (tag := previous_tag(tags, git("rev-parse", "HEAD"))) is None:
        fetch = "fetch tags (git fetch --tags: network, your call)"
        raise Stop("SETUP", f"no release tag reachable from HEAD - {fetch}")
    return tag


def run_old(rev: str, head: str, root: Path, model: int, args, running: list) -> dict:
    """The old version started, seeded and stopped; what it showed, in seed.json too."""
    old = start_app("old", root / "old", root, model, args.start_timeout, running)
    notes: list[str] = []
    try:
        data = seed(old, root, args.turn_timeout, notes)
    except (KeyError, TypeError, ValueError, StopIteration) as error:
        # (an answer of another shape than the seed reads)
        why = f"the old version answered otherwise: {type(error).__name__} {error}"
        raise Stop("SEED", why) from None
    how = stop(old.proc)
    at, _whole, _keys = schema(root / "runtime" / "data" / "koloni.db")
    if at != head:
        raise Stop("SETUP", f"the old app left schema {at}; its tree's head is {head}")
    data |= {"from": rev, "schema": at}
    (root / "seed.json").write_text(json.dumps(data, indent=1), "utf-8")
    say(
        f"  old {rev} schema {at}, up in {old.seconds:.1f} s, {how} - seed: "
        f"{len(data['messages'])} messages, {'story + task' if data['tid'] else 'no story'}, "
        f"{len(data['settings'])} settings"
    )
    for line in notes:
        say(f"  {line}")
    for line in problems(old.log.read_text("utf-8", "replace"))[:3]:  # (the old code's own)
        say(f"  NOTE the old app's log: {line.strip()[:200]}")
    return data


def run_new(here: str, head: str, root: Path, data: dict, model: int, args, running: list) -> list:
    """The new code started on the same data, C0-C4 on it, stopped; C5 and C6 after."""
    koloni_log = root / "runtime" / "logs" / "koloni.log"
    offset = koloni_log.stat().st_size if koloni_log.exists() else 0
    try:
        new = start_app("new", REPO, root, model, args.start_timeout, running)
    except Stop as failed:
        results = [("FAIL", "C0 it starts", str(failed))]
        say(f"  new {here}: did not start")
    else:
        results = checks(new, data, args.turn_timeout)
        say(f"  new {here} schema {head}, up in {new.seconds:.1f} s, {stop(new.proc)}")
    results.append(db_checks(root, data["schema"], head))
    text = (root / "new-app.log").read_text("utf-8", "replace")
    with contextlib.suppress(OSError):
        text += koloni_log.read_bytes()[offset:].decode("utf-8", "replace")
    results.append(log_check(text))
    return results


def rehearse(args, root: Path, running: list) -> list:
    """Run the rehearsal and return its results, each (status, check name, detail).
    It unpacks the previous revision, runs the old app on the stand-in model, seeds it and stops
    it, then checks this checkout on the same data. Stop where the setup fails."""
    rev = previous(args.source)
    git("rev-parse", "--verify", f"{rev}^{{commit}}")
    here = git("rev-parse", "--short", "HEAD")
    say(f"Upgrade rehearsal: {rev} -> this checkout ({here})")
    unpack(rev, root / "old")
    old_head, head = probe(root / "old", "old"), probe(REPO, "new")
    with contextlib.suppress(subprocess.CalledProcessError):  # (a release with no lock)
        today = (REPO / "requirements-dev.lock").read_text("utf-8")
        if moved := pins(git("show", f"{rev}:requirements-dev.lock")) ^ pins(today):
            say(f"  NOTE pins differ: {', '.join(sorted({p.split('==')[0] for p in moved}))}")
    model = start_stand_in(root, running)
    data = run_old(rev, old_head, root, model, args, running)
    results = run_new(here, head, root, data, model, args, running)
    for status, name, detail in results:
        say(f"  {status} {name}: {detail}")
    return results


def _interrupted(_signum, _frame) -> None:
    """Signal handler: a SIGTERM or SIGBREAK becomes a KeyboardInterrupt, so `finally` stops all."""
    raise KeyboardInterrupt


def remove(root: Path) -> str:
    """The temporary folder removed - tried twice (Windows lets go of a stopped app's files a
    moment late) - or where it stays."""
    for attempt in (1, 2):
        try:
            # (git keeps its objects read-only: on Windows one is deleted once it is made writable.)
            shutil.rmtree(
                root, onexc=lambda delete, path, _error: (os.chmod(path, 0o700), delete(path))
            )
            return ""
        except OSError as error:
            if attempt == 2:
                return f" Not removed: {root} ({error})"
            time.sleep(2)
    return ""


def attempt(args, root: Path, running: list) -> list:
    """The rehearsal's results; none, its cause said, where it could not be made."""
    try:
        return rehearse(args, root, running)
    except Stop as stopped:
        say(f"  {stopped.kind}: {stopped}")
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
        say(f"  SETUP: {error} {str(error.stderr or '').strip()[:300]}")
    except sqlite3.Error as error:
        say(f"  SETUP: the database cannot be read: {error}")
    except httpx.HTTPError as error:  # (the old app, seeded: it stopped answering)
        say(f"  SEED: {type(error).__name__} {error}")
    except KeyboardInterrupt:
        say("  Interrupted.")
    except Exception as error:  # (anything else: still stopped, removed, and a result line)
        say(f"  ERROR: {type(error).__name__} {error}")
    return []


def main(argv: list[str] | None = None) -> int:
    """Run the rehearsal; 0 where every check passed or was skipped (a SKIP is no failure), else 1.
    It is 1 too where no check could be made (the setup stopped, or it was interrupted) or a
    process it started still holds its port."""
    parser = argparse.ArgumentParser(description="Rehearse the upgrade from the last release.")
    parser.add_argument("--from", dest="source", help="tag or commit (default: the last release)")
    parser.add_argument("--keep", action="store_true", help="keep the logs, seed.json and the data")
    # (Measured 29 Nov on Windows: v0.1.10's first start 7 s, its upgrade to 0200 2 s, a turn under
    # 1 s; one fresh migration took 60 s on a Windows CI runner.)
    parser.add_argument("--start-timeout", type=float, default=120.0, help="seconds (default 120)")
    parser.add_argument("--turn-timeout", type=float, default=60.0, help="seconds (default 60)")
    args = parser.parse_args(argv)
    # (A pipe's cp1252 has no "İ": replaced, not raised.)
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(errors="replace")
    for name in ("SIGTERM", "SIGBREAK"):  # (a cancelled job, a closed window: `finally` stops all)
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), _interrupted)
    began = time.monotonic()
    root = Path(tempfile.mkdtemp(prefix="koloni-upgrade-")).resolve()
    running: list[tuple[subprocess.Popen, int]] = []
    results: list = []
    kept, failed = "", True
    try:
        results = attempt(args, root, running)
    finally:
        for proc, _port in running:
            stop(proc, gently=False)
        if left := [port for _proc, port in running if not port_free(port)]:
            say(f"  FAIL a process still holds port {left}")
        failed = not results or bool(left) or any(status == "FAIL" for status, *_ in results)
        for log in sorted(root.glob("*-app.log")) if failed else ():
            say(f"--- the last lines of {log.name}\n{tail(log)}")
        kept = f" Kept: {root} (--keep)" if args.keep else remove(root)
    passed = sum(status == "PASS" for status, *_ in results)
    took = time.monotonic() - began
    verdict = "FAIL" if failed else "PASS"
    say(f"Result: {verdict} ({passed} of {len(results)} passed) in {took:.0f} s.{kept}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
