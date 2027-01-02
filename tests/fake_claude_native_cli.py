"""A stand-in for Claude Code working natively, driven by a plan.

FAKE_CLI_PLAN names a JSON file: {"record": path, "script": [...]}. Like the real CLI with
--input-format stream-json (slice 89b) it reads lines on stdin: KOLONİ's `initialize`
control request (with its PreToolUse hook), then the prompt as a user message, then its
answers. It starts the MCP servers of --mcp-config. Before each of its own tools it sends
`hook_callback`, with the fields measured on 2.1.310 (24 Oct 2026); a tool the hook says nothing
of runs, or its own check refuses it ("refused" below). It runs in its --permission-mode, as its
init and hooks say - or in the plan's "permission_mode" -, and `set_permission_mode` moves it
("set_mode": "error" - it does not take it; the modes asked for are the record's "modes"). The plan's top level may say "initialize": "error" | "silent" |
"die" | "flood" (it refuses, never answers, exits with a complaint, or says ~12 KB of other
lines on each stream and never answers), "hooks_applied": false (it
answers without taking the hook) and "account": {...} and "models": [...] (M1), given back in
its answer. "signed_out": true: never signed in - `auth status` says so, and its script is the one "fail"
measured there. "version"
is what its --version says (2.1.310 by default) and "commands" the user's own commands and
skills its answer lists (none with --disable-slash-commands; KOLONİ's plugin's are added).

    {"say": "text"}
    {"note": "text", "model": "id"}   a word between tool calls, as Opus 5.5 and later send it
    {"wait_for": "path"}                go on only once that file is there ("turn": True - each CLI
                                        its own: the first to wait path.1, the second path.2)
    {"tool": "Write", "input": {...}, "write": ["a.txt", "x"], "result": "ok"}
        its own tool: announce it, ask the hook, do it ("write": really write the file;
        "delete": really remove it), then report the result ("error": the tool fails;
        "agent_type": the hook is told it is used in that sub-agent of --agents). "refused":
        its own check's reason, where the hook said nothing (`system/permission_denied`, then
        its failed result, as measured on 2.1.353). "unhooked": the hook is not asked (a
        tool it runs past it); "prompt": `can_use_tool` is sent after the hook's nothing; "no_id":
        neither names the tool use; "says": the mode its hook names; "cancel": seconds after `can_use_tool` it withdraws it
        (control_cancel_request) and does not run the tool
    {"koloni": "spawn_agent", "args": {...}}   one of KOLONİ's own tools, over MCP ("parent",
        "agent_type": used in that sub-agent, where a hook's "ask" sends `can_use_tool`)
    {"system": {"subtype": "task_notification", ...}}   a system event, as given
    {"result_for": "toolu_sub", "result": "..."}   the result of a tool left "open"
    {"task": "text", "parent": "toolu_sub"}   the task a sub-agent is handed, as it is shown
    {"hang": true}
    {"die": 7}                          it crashes with that exit code (`die`)
    {"sleep": 3}                        seconds of silence
    {"python": "code"}                  a child of its own that runs this, and is not waited for
    {"emit": {...}}                     any other line of its stream, as given
    {"fail": "reason", "error": "authentication_failed"}   finish with an error result, said
        before it as the CLI's own message where "error" names its kind; it lives on until its
        stdin is closed, then exit 1 (measured on 2.1.356, 22 Dec 2026)
    {"complain": "reason"}              exit 1 with that on stderr
    {"await_steer": 5}                  up to 5 seconds for a user line after the prompt (89d)

"CWD" anywhere in the script stands for the folder the CLI was started in.

A tool use is named toolu_<its place in the script>, or by "id". One of its own sub-agents
is its Agent tool: what the sub-agent says and does carries "parent", the id of that tool
use. "open" leaves a tool without its result for now (a sub-agent working in the foreground).

The record: "hooks" the hook's answers, "asked" the answers to `can_use_tool`, "init" the
`initialize` request, "stdin" the prompt, "interrupted" whether KOLONİ sent `interrupt`,
"steered" the user lines after the prompt, "context_asked" each `get_context_usage` (answered
with the plan's "context", or as not supported). With "linger" it stays after its result, as the
real CLI waits.

C2, measured on 2.1.332 (27 Nov 2026): with --replay-user-messages it echoes each user line it
takes - the prompt as it reads it, a steered line where it takes it into its turn (here: an
`await_steer` that heard one), `{"type": "user", "isReplay": true, "uuid": ...}` with the line's
message; none without the flag. The plan's "echo": "after" leaves a steered line unechoed in its
turn - with "second_turn_on_steer" it is echoed after its result, and one more turn taken on it,
as measured; "none" never echoes it; "joined" is "after" with the lines it takes together echoed
as one, their words on lines of their own (from a live case, not measured).

89m: given a Stop hook at `initialize`, at the script's end it sends that hook (with
`stop_hook_active` true once it was sent back, as measured on 2.1.311); each answer goes in the
record's "stops". On a "block" it works on: the plan's "after_block" holds one script for each
time it is sent back (none left: it stops again at once).

"structured" (89p): what its results hand back with --json-schema, one each (`hand_in`;
"gave_up": a result that says its own schema retries ran out), each after the first only on a
user line, "again_say" said before it; "handed" the hook's word on each StructuredOutput.

Started to be asked what is left of its plan (`app.llm.claude_usage`: no step's arguments), it answers
`get_usage` with the plan's "usage" (as measured on 2.1.358, 27 Dec 2026), or that it does not know
the request where there is none; "hang": it never answers, "die": it ends. Of such a start only
"<record>.usage" says (one JSON line each).
"""

import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

# Asked, by the Models page (slice 40), whether it has a sign-in status and whether it is
# signed in: said, and nothing recorded.
if sys.argv[1:] == ["--help"]:
    print("Commands:")
    print("  auth  Manage authentication")
    sys.exit(0)
told = (
    json.loads(Path(os.environ["FAKE_CLI_PLAN"]).read_text(encoding="utf-8"))
    if os.environ.get("FAKE_CLI_PLAN")
    else {}
)
if sys.argv[1:] == ["auth", "status"]:
    out = bool(told.get("signed_out"))
    print(json.dumps({"loggedIn": not out, "authMethod": "none" if out else "claude.ai"}))
    sys.exit(int(out))
if sys.argv[1:] == ["--version"]:
    print(f"{told.get('version', '2.1.310')} (Claude Code)")
    sys.exit(0)

argv = sys.argv[1:]
if "--input-format" in argv and not {"--mcp-config", "--json-schema"} & set(argv):
    usage = told.get("usage")
    start = {"argv": argv, "pid": os.getpid(), "folder": os.environ.get("CLAUDE_CONFIG_DIR")}
    with open(told["record"] + ".usage", "a", encoding="utf-8") as starts:
        starts.write(json.dumps(start | {"key": "ANTHROPIC_API_KEY" in os.environ}) + "\n")
    if usage == "die":
        sys.exit("Error: unknown option")
    for raw in sys.stdin.buffer:
        asks = json.loads(raw)
        if usage == "hang":
            continue
        said = {"commands": []} if asks["request"]["subtype"] == "initialize" else usage
        answer = {"subtype": "success", "response": said}
        if said is None:
            answer = {"subtype": "error", "error": "Unsupported control request subtype: get_usage"}
        answer["request_id"] = asks["request_id"]
        print(json.dumps({"type": "control_response", "response": answer}), flush=True)
    sys.exit(0)
plan = json.loads(Path(os.environ["FAKE_CLI_PLAN"]).read_text(encoding="utf-8"))
cwd = Path.cwd()
if plan.get("signed_out"):
    plan["script"] = [
        {"fail": "Not logged in · Please run /login", "error": "authentication_failed"}
    ]
# "CWD" in the script: the folder it was started in, which a test cannot always know; and
# "PLUGIN_DIR" its --plugin-dir.
plugged = argv[argv.index("--plugin-dir") + 1] if "--plugin-dir" in argv else "no-plugin"
for part in ("script", "after_block"):
    plan[part] = json.loads(
        json.dumps(plan.get(part, []))
        .replace("CWD", cwd.as_posix())
        .replace("PLUGIN_DIR", Path(plugged).as_posix())
    )
record = {
    "argv": argv,
    "cwd": str(cwd),
    "stdin": "",
    "asked": [],
    "hooks": [],
    "results": [],
    "init": None,
    "interrupted": False,
    "env_tool_wait": os.environ.get("MCP_TOOL_TIMEOUT"),
    "env_descriptions": os.environ.get("CLAUDE_CODE_MAX_MCP_DESCRIPTION_LENGTH"),
    "git_ceiling": os.environ.get("GIT_CEILING_DIRECTORIES"),
    "git_config": os.environ.get("GIT_CONFIG_PARAMETERS"),
    "canary": os.environ.get("KOLONI_CANARY_KEY"),  # (101's planted test key)
    # Where it was pointed, whether with KOLONİ's stand-in token, and which keys it got.
    "sign_in": {
        "base_url": os.environ.get("ANTHROPIC_BASE_URL"),
        "placeholder": os.environ.get("ANTHROPIC_AUTH_TOKEN") == "koloni-local",
        **{
            name: os.environ.get(name)
            for name in ("CLAUDE_CONFIG_DIR", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC")
        },
        **{
            name: name in os.environ
            for name in ("ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CODE_USE_BEDROCK")
        },
    },
}
lock = threading.Lock()


def put(path: Path, text: str) -> None:
    # (Whole or not at all: KOLONİ may end it as it writes - its run ends at the result its echo
    # came before, C2 - and a record cut off there cannot be read; nor does a look of KOLONİ's meet
    # a project's file empty, as it is opened to be written. From a file of its own: two
    # stand-ins of one plan - two Coders at once - write the same record, E14.)
    with lock:
        kept = Path(plan["record"])
        writing = kept.with_name(f"{kept.name}.{os.getpid()}.writing")
        writing.write_bytes(text.encode("utf-8"))
        for _ in range(100):
            try:
                os.replace(writing, path)
                return
            except PermissionError:  # (read, or replaced by the other stand-in, just then)
                time.sleep(0.01)


saving = threading.Lock()


def save() -> None:
    with saving:  # (what one thread read of the record is not written over what the other added)
        put(Path(plan["record"]), json.dumps(record))


def emit(event: dict) -> None:
    with lock:
        print(json.dumps(event), flush=True)


def die(code: int) -> None:
    """It crashes, a child of its own still holding its output open (denetim-010 #3). (The
    child ends by itself in 30 s.)"""
    subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(30)"], stdout=sys.stdout, stderr=sys.stderr
    )
    sys.stdout.flush()
    os._exit(code)


save()
# 27: every start's line, after the record's ("<record>.starts", one JSON line each). Its session
# is the plan's "session_id"; a --resume of one not in its "sessions" ends it before anything (as
# the real CLI is guessed to: not measured; with no "sessions" one not filed in its config folder, as
# fake_session_cli.py files them) - or, with "resume_late", once it has connected to its
# MCP server. "no_session": [exit code, stderr] it ends with then.
with open(plan["record"] + ".starts", "a", encoding="utf-8") as starts:
    starts.write(json.dumps(argv) + "\n")
# "at_start": {"4": [...]} - the script of its 4th start (counted in that file) instead.
with open(plan["record"] + ".starts", encoding="utf-8") as starts:
    plan["script"] = plan.get("at_start", {}).get(str(len(starts.readlines())), plan["script"])
resumed = argv[argv.index("--resume") + 1] if "--resume" in argv else None
config = os.environ.get("CLAUDE_CONFIG_DIR")
filed = Path(config or cwd) / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(cwd))
known = plan.get("sessions", [one.stem for one in filed.glob("*.jsonl")])
unknown_session = resumed is not None and resumed not in known
keeps = config and "session_id" in plan and "--no-session-persistence" not in argv
if keeps and not unknown_session:
    filed.mkdir(parents=True, exist_ok=True)
    (filed / f"{plan['session_id']}.jsonl").write_text("{}\n", encoding="utf-8")
if unknown_session and not plan.get("resume_late"):
    code, said = plan.get("no_session") or (1, f"No conversation found with session ID: {resumed}")
    sys.stderr.write(said.replace("{id}", resumed) + "\n")
    sys.exit(code)
if "--input-format" not in argv or argv[argv.index("--input-format") + 1] != "stream-json":
    sys.stderr.write("started without --input-format stream-json: no control protocol\n")
    sys.exit(2)

lines: "queue.Queue[dict | None]" = queue.Queue()


steered = threading.Event()
started = argv[argv.index("--permission-mode") + 1] if "--permission-mode" in argv else "default"
mode = plan.get("permission_mode") or started
unechoed: list[dict] = []  # (C2: the steered lines it has not echoed yet)
REPLAY = "--replay-user-messages" in argv


def echo(message: dict) -> None:
    """C2: its echo of a user line it took, with its own id - where it was started to give one."""
    if REPLAY:
        emit(
            {
                "type": "user",
                "message": message["message"],
                "parent_tool_use_id": None,
                "session_id": "fake-session",
                "uuid": f"echo-{time.monotonic_ns()}",
                "isReplay": True,
            }
        )


def echo_steered() -> None:
    with lock:
        taken = unechoed[:]
        del unechoed[:]
    if plan.get("echo") == "joined" and taken:
        said = "\n".join(one["message"]["content"] for one in taken)
        taken = [{**taken[0], "message": {"role": "user", "content": said}}]
    for message in taken:
        echo(message)


def listen() -> None:
    """Every line KOLONİ writes. An interrupt is taken at once, as the real CLI takes it
    while a tool is at work; so is a user line after the prompt (89d: read in the turn it
    comes in, measured 25 Oct); the rest waits for the script."""
    global mode
    prompted = False
    for raw in sys.stdin.buffer:
        try:
            message = json.loads(raw)
        except ValueError:
            continue
        request = message.get("request") or {}
        if message.get("type") == "control_request" and request.get("subtype") == "interrupt":
            record["interrupted"] = True
            save()
            for event in plan.get("on_interrupt", []):  # (what it says as it is made to end)
                emit(event)
            emit(
                {
                    "type": "control_response",
                    "response": {
                        "subtype": "success",
                        "request_id": message.get("request_id"),
                        "response": {},
                    },
                }
            )
            os._exit(0)
        if (
            message.get("type") == "control_request"
            and request.get("subtype") == "get_context_usage"
        ):
            # (89j: answered at once as well; "context" the plan's answer, else not supported)
            with lock:
                record.setdefault("context_asked", []).append(request)
            save()
            told = plan.get("context")
            emit(
                {
                    "type": "control_response",
                    "response": {
                        "subtype": "success",
                        "request_id": message.get("request_id"),
                        "response": told,
                    }
                    if told
                    else {
                        "subtype": "error",
                        "request_id": message.get("request_id"),
                        "error": "get_context_usage is not supported in this context",
                    },
                }
            )
            continue
        if (
            message.get("type") == "control_request"
            and request.get("subtype") == "set_permission_mode"
        ):
            taken = plan.get("set_mode") != "error"
            with lock:
                record.setdefault("modes", []).append(request.get("mode"))
            mode = request.get("mode") if taken else mode
            save()
            emit(
                {
                    "type": "control_response",
                    "response": {
                        "subtype": "success" if taken else "error",
                        "request_id": message.get("request_id"),
                        **({"response": {}} if taken else {"error": "it cannot be set here"}),
                    },
                }
            )
            continue
        if message.get("type") == "user" and prompted:
            with lock:
                record.setdefault("steered", []).append(message)
                unechoed.append(message)
            save()
            steered.set()
            continue
        prompted = prompted or message.get("type") == "user"
        lines.put(message)
    lines.put(None)


listening = threading.Thread(target=listen, daemon=True)
listening.start()


def next_line() -> dict:
    message = lines.get()
    if message is None:
        save()
        sys.exit(0)  # its input has ended
    return message


init = next_line()
record["init"] = init
save()
if plan.get("initialize") == "flood":  # (past a test's small cap - never megabytes)
    for number in range(100):
        emit({"type": "noise", "n": number, "pad": "x" * 100})
    sys.stderr.write("y" * 12000 + "\n")
    sys.stderr.flush()
if plan.get("initialize") in ("silent", "flood"):
    while True:
        next_line()
if plan.get("initialize") == "error":
    emit(
        {
            "type": "control_response",
            "response": {
                "subtype": "error",
                "request_id": init.get("request_id"),
                "error": "unknown hook event: PreToolUse",
            },
        }
    )
    while True:
        next_line()
if plan.get("initialize") == "die":
    sys.stderr.write("Error: this build cannot take hooks from its host\n")
    sys.stderr.flush()
    os._exit(3)
hook_id = init["request"]["hooks"]["PreToolUse"][0]["hookCallbackIds"][0]
stop_id = (init["request"]["hooks"].get("Stop") or [{}])[0].get("hookCallbackIds", [None])[0]
commands = (
    []
    if "--disable-slash-commands" in argv
    else plan.get("commands", [{"name": "deep-research", "description": "a built-in"}])
)
if "--plugin-dir" in argv:
    # (KOLONİ removes the folder after the run: what was in it is recorded now.)
    given = Path(argv[argv.index("--plugin-dir") + 1])
    record["plugin"] = sorted(
        p.relative_to(given).as_posix() for p in given.rglob("*") if p.is_file()
    )
    record["plugin_json"] = json.loads(
        (given / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8")
    )
    record["skill_md"] = {
        p.parent.name: p.read_text(encoding="utf-8") for p in given.glob("skills/*/SKILL.md")
    }
    commands += [
        {"name": f"{record['plugin_json']['name']}:{p.name}"} for p in (given / "skills").iterdir()
    ]
    save()
emit(
    {
        "type": "control_response",
        "response": {
            "subtype": "success",
            "request_id": init.get("request_id"),
            "response": {
                "commands": commands,
                "hooks_applied": plan.get("hooks_applied", True),
                **({"account": plan["account"]} if plan.get("account") else {}),
                **({"models": plan["models"]} if "models" in plan else {}),
            },
        },
    }
)
prompt = next_line()
echo(prompt)
content = prompt["message"]["content"]
# With pictures, blocks: the prompt's text, then an image block for each.
record["stdin"] = content if isinstance(content, str) else content[0]["text"]
record["images"] = [] if isinstance(content, str) else content[1:]
save()

config = json.loads(Path(argv[argv.index("--mcp-config") + 1]).read_text(encoding="utf-8"))
record["mcp_config"] = config
spec = config["mcpServers"]["koloni"]
bridge = subprocess.Popen(
    [spec["command"], *spec["args"]], stdin=subprocess.PIPE, stdout=subprocess.PIPE
)
next_id = 0
asked_number = 0


def rpc(method: str, params: dict) -> dict:
    global next_id
    next_id += 1
    bridge.stdin.write(
        (
            json.dumps({"jsonrpc": "2.0", "id": next_id, "method": method, "params": params}) + "\n"
        ).encode()
    )
    bridge.stdin.flush()
    line = bridge.stdout.readline()
    if not line:
        raise SystemExit("the tool server closed the connection")
    return json.loads(line)


def control(request: dict, cancel: float | None = None) -> dict | None:
    """A control request of its own to KOLONİ, and KOLONİ's answer; with `cancel`, that
    many seconds later it is withdrawn instead, and None."""
    global asked_number
    asked_number += 1
    number = f"cli_{asked_number}"
    emit({"type": "control_request", "request_id": number, "request": request})
    if cancel is not None:
        time.sleep(cancel)
        emit({"type": "control_cancel_request", "request_id": number})
        return None
    while True:
        message = next_line()
        response = message.get("response") or {}
        if message.get("type") == "control_response" and response.get("request_id") == number:
            return (
                response["response"] if "response" in response else {"error": response.get("error")}
            )


def hooked(
    name: str, given: dict, use_id: str | None, kind: str | None = None, says: str | None = None
) -> tuple[str | None, str | None]:
    """The hook's word on a tool: "allow", "deny" or none; and its reason. `kind`: the
    sub-agent of its own (one of --agents) the tool is used in, as measured on 2.1.311.
    `says`: the mode it names ("" - none), else the one it runs in."""
    told = {
        "session_id": "fake-session",
        "transcript_path": "C:/Users/someone/.claude/x.jsonl",
        "cwd": str(cwd),
        "prompt_id": "fake-prompt",
        **({"permission_mode": mode if says is None else says} if says != "" else {}),
        "hook_event_name": "PreToolUse",
        "tool_name": name,
        "tool_input": given,
        **({"tool_use_id": use_id} if use_id else {}),
        **({"agent_id": "fake-agent", "agent_type": kind} if kind else {}),
    }
    answer = (
        control(
            {
                "subtype": "hook_callback",
                "callback_id": hook_id,
                "input": told,
                **({"tool_use_id": use_id} if use_id else {}),
            }
        )
        or {}
    )
    record["hooks"].append(answer)
    save()
    out = answer.get("hookSpecificOutput") or {}
    return out.get("permissionDecision"), out.get("permissionDecisionReason")


def prompted(name: str, given: dict, use_id: str | None, cancel: float | None) -> dict:
    # (As measured on 2.1.310: these fields, and no permission_suggestions.)
    verdict = control(
        {
            "subtype": "can_use_tool",
            "tool_name": name,
            "display_name": name,
            "input": given,
            "description": name,
            "decision_reason": "ok",
            "decision_reason_type": "hook",
            "decision_reason_hook_event": "PreToolUse",
            "decision_reason_hook_source": "settings",
            **({"tool_use_id": use_id} if use_id else {}),
        },
        cancel,
    )
    if verdict is None:
        record["cancelled"] = record.get("cancelled", 0) + 1
        save()
        return {"behavior": "deny", "message": "cancelled"}
    record["asked"].append(verdict)
    save()
    return verdict


rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}})
record["tools"] = [tool["name"] for tool in rpc("tools/list", {})["result"]["tools"]]
save()
if unknown_session:  # ("resume_late": only once its MCP server is in)
    emit({"type": "result", "is_error": True, "result": "No conversation found"})
    sys.exit(1)
# (Its own: where its memory and its socket are, and its session - kept only to resume it, 27.)
emit(
    {
        "type": "system",
        "subtype": "init",
        "model": plan.get("model", "claude-fake-1"),
        "tools": ["Task", "Bash", "Read", "Write", "Edit", "Monitor"],
        "permissionMode": mode,
        "session_id": plan.get("session_id", "fake-session"),
        "messaging_socket_path": "C:/Users/someone/.claude/sock",
        "memory_paths": ["C:/Users/someone/.claude/CLAUDE.md"],
    }
)


def actions():
    """The script; then, given a Stop hook (89m), its end: on a block, the next script of
    "after_block" and its end again."""
    yield from plan["script"]
    again = iter(plan["after_block"])
    while stop_id:
        answer = (
            control(
                {
                    "subtype": "hook_callback",
                    "callback_id": stop_id,
                    "input": {
                        "session_id": "fake-session",
                        "transcript_path": "C:/Users/someone/.claude/x.jsonl",
                        "cwd": str(cwd),
                        "permission_mode": mode,
                        "hook_event_name": "Stop",
                        "stop_hook_active": bool(record.get("stops")),
                    },
                }
            )
            or {}
        )
        record.setdefault("stops", []).append(answer)
        save()
        if answer.get("decision") != "block":
            return
        yield from next(again, [])


def in_turn(path: str) -> str:
    """The file this CLI of several waits for: `path.1` the first to ask, `path.2` the next."""
    number = 1
    while True:
        try:
            open(f"{path}.{number}.asked", "x").close()
            return f"{path}.{number}"
        except FileExistsError:
            number += 1


for number, action in enumerate(actions()):
    message = {"id": f"msg_{number}", "content": []}
    if "wait_for" in action:  # (held there until the test lets it go on)
        gate = in_turn(action["wait_for"]) if action.get("turn") else action["wait_for"]
        while not Path(gate).exists():
            time.sleep(0.02)
        continue
    if "say" in action:
        message["content"].append({"type": "text", "text": action["say"]})
        # one of its own sub-agents speaking: the event names the tool use it runs under
        emit({"type": "assistant", "message": message, "parent_tool_use_id": action.get("parent")})
    elif "note" in action:
        block = {"type": "thinking", "thinking": action["note"], "signature": "s"}
        message.update(model=action["model"], content=[block])
        emit({"type": "assistant", "message": message, "parent_tool_use_id": None})
    elif "tool" in action:
        use_id = action.get("id", f"toolu_{number}")
        given = action.get("input", {})
        emit(
            {
                "type": "assistant",
                "message": {
                    **message,
                    "content": [
                        {"type": "tool_use", "id": use_id, "name": action["tool"], "input": given}
                    ],
                },
                "parent_tool_use_id": action.get("parent"),
            }
        )
        allowed, said = True, action.get("result", "done")
        decision, reason = (
            (None, None)
            if action.get("unhooked")
            else hooked(
                action["tool"],
                given,
                None if action.get("no_id") else use_id,
                action.get("agent_type"),
                action.get("says"),
            )
        )
        if decision == "deny":
            allowed, said = False, reason or "denied"
        elif action.get("prompt"):
            verdict = prompted(
                action["tool"], given, None if action.get("no_id") else use_id, action.get("cancel")
            )
            allowed = verdict.get("behavior") == "allow"
            if not allowed:
                said = verdict.get("message", "denied")
        elif decision is not None:  # ("allow" would skip its own check, "ask" is a card)
            allowed, said = False, f"the hook said {decision!r}"
        elif action.get("refused") and mode == "auto":
            why, allowed = action["refused"], False
            said = f"Permission for this action was denied by the Claude Code auto mode. {why}"
            told = {"tool_name": action["tool"], "tool_use_id": use_id}
            told |= {"decision_reason_type": "classifier", "decision_reason": why, "message": said}
            emit({"type": "system", "subtype": "permission_denied", **told})
        if allowed and "write" in action:
            path = Path(action["write"][0])
            path = path if path.is_absolute() else cwd / path
            path.parent.mkdir(parents=True, exist_ok=True)
            put(path, action["write"][1])
        if allowed and "delete" in action:
            (cwd / action["delete"]).unlink()
        if allowed and action.get("pause"):
            time.sleep(action["pause"])
        failed = not allowed or bool(action.get("error"))
        if action.get("silent") or (action.get("open") and allowed):
            continue  # it never says how its tool ended, or says so later
        emit(
            {
                "type": "user",
                "parent_tool_use_id": action.get("parent"),
                "message": {
                    "content": [
                        {
                            "type": "tool_result",
                            "tool_use_id": use_id,
                            "is_error": failed,
                            "content": action["error"] if action.get("error") and allowed else said,
                        }
                    ]
                },
            }
        )
    elif "result_for" in action:
        emit(
            {
                "type": "user",
                "message": {
                    "content": [
                        {
                            "type": "tool_result",
                            "tool_use_id": action["result_for"],
                            "is_error": bool(action.get("error")),
                            "content": action.get("error") or action.get("result", "done"),
                        }
                    ]
                },
            }
        )
    elif "task" in action:
        emit(
            {
                "type": "user",
                "parent_tool_use_id": action.get("parent"),
                "message": {"content": [{"type": "text", "text": action["task"]}]},
            }
        )
    elif "system" in action:
        emit({"type": "system", **action["system"]})
    elif "koloni" in action:
        use_id = f"toolu_{number}"
        name = f"mcp__koloni__{action['koloni']}"
        emit(
            {
                "type": "assistant",
                "message": {
                    **message,
                    "content": [
                        {
                            "type": "tool_use",
                            "id": use_id,
                            "name": name,
                            "input": action.get("args", {}),
                        }
                    ],
                },
                "parent_tool_use_id": action.get("parent"),
            }
        )
        decision, reason = hooked(name, action.get("args", {}), use_id, action.get("agent_type"))
        if decision == "allow":
            answer = rpc(
                "tools/call", {"name": action["koloni"], "arguments": action.get("args", {})}
            )
            record["results"].append(answer.get("result", answer))
            save()
        emit(
            {
                "type": "user",
                "message": {
                    "content": [
                        {
                            "type": "tool_result",
                            "tool_use_id": use_id,
                            "is_error": decision != "allow",
                            "content": "ok" if decision == "allow" else reason or "denied",
                        }
                    ]
                },
            }
        )
    elif action.get("hang"):
        time.sleep(120)
    elif "die" in action:
        die(action["die"])
    elif "complain" in action:  # (it gives up in words of its own, on stderr: not its model's)
        print(action["complain"], file=sys.stderr)
        sys.stderr.flush()
        sys.stdout.flush()
        os._exit(1)  # (as `die`: its reader threads are not waited for)
    elif "sleep" in action:
        time.sleep(action["sleep"])
    elif "python" in action:
        quiet = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL}
        subprocess.Popen([sys.executable, "-c", action["python"]], **quiet)
    elif "await_steer" in action:
        if steered.wait(action["await_steer"]) and plan.get("echo", "in_turn") == "in_turn":
            echo_steered()  # (taken into its turn)
    elif "emit" in action:
        emit(action["emit"])  # any other line of its stream, as given
    elif "fail" in action:
        if "error" in action:
            emit(
                {
                    "type": "assistant",
                    "error": action["error"],
                    "message": {
                        "id": "msg_synthetic",
                        "model": "<synthetic>",
                        "content": [{"type": "text", "text": action["fail"]}],
                    },
                    "parent_tool_use_id": None,
                }
            )
        emit({"type": "result", "subtype": "success", "is_error": True, "result": action["fail"]})
        listening.join()
        sys.exit(1)


def hand_in(given) -> dict:
    """With --json-schema (89p): its answer as its StructuredOutput tool, through the hook as
    any of its tools, and the result's `structured_output` (none where `given` is None)."""
    if given is not None:
        use_id = f"toolu_so_{len(record['hooks'])}"
        emit(
            {
                "type": "assistant",
                "message": {
                    "id": use_id,
                    "content": [
                        {
                            "type": "tool_use",
                            "id": use_id,
                            "name": "StructuredOutput",
                            "input": given,
                        }
                    ],
                },
                "parent_tool_use_id": None,
            }
        )
        record.setdefault("handed", []).append(hooked("StructuredOutput", given, use_id)[0])
        save()
        emit(
            {
                "type": "user",
                "message": {
                    "content": [
                        {
                            "type": "tool_result",
                            "tool_use_id": use_id,
                            "is_error": False,
                            "content": "Structured output provided successfully",
                        }
                    ]
                },
            }
        )
    return {} if given is None else {"structured_output": given}


# "structured": what each of its results hands back, the next only on a user line after one
# (93-B6: KOLONİ asking for it again).
answers = plan.get("structured", [None])
for number, given in enumerate(answers):
    if number:
        if not steered.wait(10):
            break
        steered.clear()
        if plan.get("again_say"):  # what it says as it hands it in again
            emit(
                {
                    "type": "assistant",
                    "message": {
                        "id": f"msg_again_{number}",
                        "content": [{"type": "text", "text": plan["again_say"]}],
                    },
                    "parent_tool_use_id": None,
                }
            )
    if given == "gave_up":  # (its own schema retries ran out: the Agent SDK's subtype)
        emit(
            {
                "type": "result",
                "subtype": "error_max_structured_output_retries",
                "is_error": True,
                "usage": {"input_tokens": 400, "output_tokens": 30},
            }
        )
        continue
    handed = hand_in(given)
    emit(
        {
            "type": "result",
            "subtype": "success",
            "is_error": False,
            "result": "",
            "usage": {"input_tokens": 400, "cache_read_input_tokens": 100, "output_tokens": 30},
            # its own price, filled in even against a local model (measured on 2.1.311, 27 Oct)
            "total_cost_usd": 0.027,
            **plan.get("more_result", {}),  # (its modelUsage, say)
            **handed,
        }
    )
if plan.get("second_turn_on_steer") and unechoed and plan.get("echo") != "none":
    # (C2, measured: a line it did not take in its turn is echoed after its result, and taken
    # as a turn of its own)
    echo_steered()
    emit(
        {
            "type": "assistant",
            "message": {"id": "msg_late", "content": [{"type": "text", "text": "heard it late"}]},
            "parent_tool_use_id": None,
        }
    )
    emit(
        {
            "type": "result",
            "subtype": "success",
            "is_error": False,
            "result": "",
            "usage": {"input_tokens": 50, "output_tokens": 5},
        }
    )
if plan.get("linger"):
    time.sleep(120)  # as the real CLI waits on its input for more
if plan.get("exits"):  # gone at once after its result, its input still open
    sys.stdout.flush()
    os._exit(0)
# Its end never cuts a save of its reader thread's short (E14: a daemon thread saving as the
# interpreter finalized crashed it, 0xC0000005): ended at once, the record whole.
with lock:
    sys.stdout.flush()
    os._exit(0)
