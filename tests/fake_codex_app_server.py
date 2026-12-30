"""A stand-in for `codex app-server`: JSON-RPC lines on stdin and stdout, as measured on
11 Oct 2026. FAKE_APP_SERVER says how it behaves: nothing (it answers), "hang" (it never
answers the read), "refuse" (it answers the read with an error), "gone" (it ends before
answering), "loud" (more notifications than anyone reads, then the answer). What it answers
also says how it was started; FAKE_APP_SERVER_STARTED names a file it adds its process id to.
`model/list` is answered with the measured list (`tests/data/codex_model_list.json`), in two pages
where FAKE_APP_SERVER is "pages", with an error where it is "refuse".

With FAKE_CLI_PLAN it is Codex working natively instead (`native`).
"""

import json
import os
import subprocess
import sys
import time
import tomllib
from pathlib import Path

mode = os.environ.get("FAKE_APP_SERVER", "")
WINDOW = {"usedPercent": 7, "windowDurationMins": 10080, "resetsAt": int(time.time()) + 86400}
LIMITS = {
    "limitId": "codex",
    "primary": WINDOW,
    "secondary": None,
    "credits": {"hasCredits": True, "unlimited": False, "balance": "1234.56"},
    "planType": "pro",
    "rateLimitReachedType": None,
}
# What `account/updated` carries: nobody's business but the account's (`native`).
ACCOUNT = {
    "authMode": "chatgpt",
    "planType": "pro",
    "email": "someone@example.com",
    "accountId": "acct-4711-not-for-koloni",
}
RUN_ASKED = "item/commandExecution/requestApproval"
PATCH_ASKED = "item/fileChange/requestApproval"
# Its own listing tools and what each asks an MCP server (measured 11 Dec 2026).
LISTINGS = {
    "list_mcp_resources": "resources/list",
    "list_mcp_resource_templates": "resources/templates/list",
}


def say(message: dict) -> None:
    print(json.dumps({"jsonrpc": "2.0", **message}), flush=True)


def die(code: int) -> None:
    """It crashes, a child of its own still holding its output open (denetim-010 #3). (The
    child ends by itself in 30 s.)"""
    subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(30)"], stdout=sys.stdout, stderr=sys.stderr
    )
    sys.stdout.flush()
    os._exit(code)


def native() -> None:  # noqa: C901
    """One thread and one turn, as Codex works natively for KOLONİ (slice 89a). FAKE_CLI_PLAN
    names a JSON file: {"record": path, "script": [...]}; "handshake" ("initialize",
    "thread", "policy", "gone"; "reviewer", "wider", "network", "full", "writable": its thread is
    not what was asked for; "old", "refused": no permission profile taken) makes the start go wrong;
    "profile" and "sandbox": what it answers otherwise of a profile it took, "profile_thread": the
    id of a thread started with one, "proxy": what it answers to the command that proves its network
    proxy and what is shut ("dies": it does not start with it). "older": with the older sandbox
    named on its line it "dies", or "refuses" a turn with a network. 0.1.8: "thread_id" names its new thread; one
    started not ephemeral is kept in its CODEX_HOME, and thread/resume goes on in it only there
    ("resume": "refuse" refuses it all the same, "other" answers another thread); "last_input"
    and "window" are its size and window at its end; "not_on_plan": the models it refuses as not
    the account's. It writes down how it was
    started and asked ("stdin" is the turn's text, which `codex exec` read on stdin), and
    each answer it got to a request of its own ("answers"). Steps of the script:

        {"say": "text"}                                  an agent message ("phase": its phase)
                                                         ("deltas": told piece by piece first;
                                                         "thread": in another thread)
                                                         ("diff": an update's, as it says it;
                                                         "saved": what the user saves there
                                                         right before it writes, "then": what
                                                         stands there right after)
        {"run": "pytest", "output": "ok\\n", "exit": 0}   a command, done only when accepted
                                                         ("delta": what it prints first;
                                                         "hold": seconds; "touches" and
                                                         "removes": files it changes
                                                         ("$TMP/x": in its temp folder);
                                                         "die": an exit code - it crashes
                                                         once the command started, `die`)
        {"write": "a.py", "content": "x"}                a patch, applied only when accepted
                                                         ("kind"; "also": more files by
                                                         absolute path, same content)
        {"write_abs": "C:/elsewhere/x.txt", ...}         the same, by absolute path
        {"delete": "a.py"}                               a patch that deletes a file
        {"mcp": {"server": "s", "tool": "t", ...}}       a call to one of its own MCP servers
        {"own_mcp": "list_mcp_resources"}                a tool of its own about MCP, as measured
                                                         (11 Dec 2026): items of server "codex"
                                                         ("arguments"); its two listings ask
                                                         KOLONİ's server first ("listed")
        {"web": "query"}                                 a web search
        {"compaction": true}                             it compacted its thread (an item)
        {"koloni": "ask_user", "args": {...}}            a call to KOLONİ's MCP server, for real
                                                         ("pending": its answer never waited
                                                         for - it goes on, Codex L2, once
                                                         "after" names a file that is there)
        {"request": "item/tool/requestUserInput", "params": {...}}  another request of its own
        {"pause": s} / {"hang": true} / {"exit": 3, "stderr": ".."} / {"error": "message"}
        {"await_steer": true}                            it waits for a turn/steer ("steers")
                                                         not yet awaited - one that came while
                                                         it read for something else counts
        {"wait_for": "path"}                             it goes on once that file is there
        {"cancel": true}                                 the last KOLONİ call it did not wait for
                                                         ("pending"), given up (MCP's
                                                         notifications/cancelled)
        {"context": 34000, "window": 100000}             thread/tokenUsage/updated: its last
                                                         request's input, of that window
        {"plan": [{"step": "..", "status": "inProgress"}]}  turn/plan/updated
                                                         (both: "thread", another thread's)

    A run or a patch with "unasked" is not asked about; "thread": it is asked from that
    thread (one of its own agents'); "no_start": no item/started;
    "reason": the request says why; "twice": it is asked twice. A run's "cwd": where it is
    said to run. A patch's "grows": a file it adds once allowed (item/fileChange/patchUpdated).
    Every MCP tool call is asked first (mcpServer/elicitation/request): KOLONİ's always, a
    server's of its own with "elicit".

    On its own review ("on-request" and "auto_review", measured on 0.179.0) it asks nothing: a
    step goes on in its sandbox, or, with "review", once that review ended: {"status": "denied",
    "rationale": "..", ...} - what its item/autoApprovalReview/completed holds, whole; "raw": the
    notification's params instead; not run where it says no, unless "runs" ("target": the id it
    names instead of the step's). "asks": it asks KOLONİ all the same (never seen).
    """
    plan = json.loads(Path(os.environ["FAKE_CLI_PLAN"]).read_text(encoding="utf-8"))
    argv = sys.argv[1:]
    cwd = Path.cwd()
    record = {
        "argv": argv,
        "cwd": str(cwd),
        "stdin": "",
        "pid": os.getpid(),
        "results": [],
        "answers": [],
        "git_ceiling": os.environ.get("GIT_CEILING_DIRECTORIES"),
        "git_config": os.environ.get("GIT_CONFIG_PARAMETERS"),
        "temp": [os.environ.get(name) for name in ("TMP", "TEMP", "TMPDIR")],
    }
    bridge = None
    numbers = iter(range(1000, 10**6))
    sent: list[int] = []  # (KOLONİ's calls it never waited for: the last is what `cancel` gives up)

    told: list[str] = []

    def logged(what: str) -> None:
        """When its run began and ended (its turn's end: it is ended, not left to exit),
        for tests of runs that take turns."""
        if plan.get("runs") and what not in told:
            told.append(what)
            with open(plan["runs"], "a", encoding="utf-8") as log:
                log.write(f"{what} {os.getpid()} {time.monotonic()}\n")

    logged("start")

    def put(path: Path, text: str) -> None:
        # Whole or not at all (as fake_copilot_headless.py): a reader never meets it half-written,
        # nor empty as it is opened to be written (a file of the project's too: KOLONİ looks).
        kept = Path(plan["record"])
        writing = kept.with_name(f"{kept.name}.{os.getpid()}.writing")
        writing.write_bytes(text.encode("utf-8"))
        for _ in range(100):
            try:
                os.replace(writing, path)
                return
            except PermissionError:  # (on Windows: read just then)
                time.sleep(0.01)

    def save() -> None:
        put(Path(plan["record"]), json.dumps(record))

    def heard(steer: bool = False) -> dict:
        """KOLONİ's next line; a `turn/steer` is answered as it comes (89d, measured 25 Oct:
        taken mid-command; "steer": "reject" refuses it, "late" answers after a second,
        "late_reject" refuses it after a second, "never" never answers it) and passed over,
        unless `steer`."""
        while True:
            line = sys.stdin.readline()
            if not line:
                sys.exit(0)  # ended
            told = json.loads(line)
            if told.get("method") != "turn/steer":
                return told
            record.setdefault("steers", []).append(told["params"])
            save()
            if plan.get("steer") in ("late", "late_reject"):  # (answered after a second)
                time.sleep(1)
            if plan.get("steer") == "never":
                pass
            elif (
                plan.get("steer") in ("reject", "late_reject")
                or told["params"].get("expectedTurnId") != "turn_1"
            ):  # (C2, measured on 0.172: once its turn is over)
                error = {"code": -32600, "message": "no active turn to steer"}
                say({"id": told["id"], "error": error})
            else:
                say({"id": told["id"], "result": {"turnId": "turn_1"}})
            if steer:
                return told

    def expect(method: str) -> dict:
        while (told := heard()).get("method") != method:
            pass
        return told

    def ask(method: str, params: dict) -> dict:
        """A request of its own; what KOLONİ answered, as it is written down."""
        number = next(numbers)
        say({"id": number, "method": method, "params": params})
        while True:
            told = heard()
            if told.get("id") == number and "method" not in told:
                answer = told["result"] if "result" in told else {"error": told.get("error")}
                # (and how many steers came before it: one after a no may find its turn over)
                record["answers"].append(
                    {
                        "method": method,
                        "itemId": params.get("itemId"),
                        "answer": answer,
                        "steers_before": len(record.get("steers", [])),
                    }
                )
                save()
                return answer

    def setting(name: str) -> str:
        wanted = f"mcp_servers.koloni.{name}="
        value = next(a[len(wanted) :] for a in argv if a.startswith(wanted))
        return tomllib.loads(f"v = {value}")["v"]  # Codex reads these as TOML values

    def koloni(method: str, params: dict, wait: bool = True) -> dict:
        """Talk to KOLONİ's tool server the way Codex would: through the bridge it was given.
        Not `wait`: the call is sent and its answer never read (Codex L2)."""
        nonlocal bridge
        if bridge is None:
            bridge = subprocess.Popen(
                [setting("command"), *setting("args")],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
            )
            koloni("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}})
            listed = koloni("tools/list", {})["result"]["tools"]
            record["tools"] = [t["name"] for t in listed]
            record["tools_take"] = {
                t["name"]: sorted(t["inputSchema"].get("properties", {})) for t in listed
            }
        number = next(numbers)
        assert bridge.stdin is not None and bridge.stdout is not None
        bridge.stdin.write(
            (
                json.dumps({"jsonrpc": "2.0", "id": number, "method": method, "params": params})
                + "\n"
            ).encode()
        )
        bridge.stdin.flush()
        if not wait:
            sent.append(number)
            return {}
        line = bridge.stdout.readline()
        if not line:
            record["cut_off"] = True
            save()
            sys.exit(5)
        return json.loads(line)

    started = expect("initialize")
    if plan.get("handshake") == "gone":
        sys.exit(0)
    if plan.get("handshake") == "initialize":
        say({"id": started["id"], "error": {"code": -32600, "message": "unknown client"}})
        sys.exit(0)
    older = "windows.sandbox='elevated'" in argv and plan.get("older")
    if older == "dies":
        sys.exit("Error: unknown variant `elevated`")
    proxy = "features.network_proxy=true" in argv
    if proxy and plan.get("proxy") == "dies":
        sys.exit(1)
    say({"id": started["id"], "result": {"userAgent": "codex_cli_rs/0.164.0-fake"}})
    expect("initialized")
    say({"method": "account/updated", "params": ACCOUNT})
    while (thread := heard()).get("method") not in ("thread/start", "thread/resume"):
        # (as measured on 0.179.0, 30 Dec 2026)
        if thread.get("method") == "command/exec":
            asked = record["probe"] = thread["params"]
            named = [one for one in argv if one.startswith("permissions.")]
            of_it = [
                one for one in named if one.startswith(f"permissions.{asked['permissionProfile']}=")
            ]
            able = (started["params"].get("capabilities") or {}).get("experimentalApi")
            on = proxy and "features.prefer_mxc=true" in argv and able and len(of_it) == 1
            printed = "1" if on else "%CODEX_NETWORK_PROXY_ACTIVE%"
            # `dir /b` under the profile: of what is in a shut folder, a missing one, an open one;
            # and of a folder itself, shut or not: its name.
            at = Path(asked["command"][-1])
            folder = at.parent if at.name == "*" else at
            shut = on and f"'{folder}' = 'deny'" in of_it[0]
            code, names, error = 0, sorted(one.name for one in folder.glob("*")), ""
            if at != folder and shut and folder.is_dir():
                code, names, error = 1, [], "Access is denied.\r\n"
            elif not folder.is_dir():
                code, names = 1, []
                error = "The system cannot find the file specified.\r\n"
            elif at == folder:
                names = [folder.name]
            printed = "".join(f"{one}\r\n" for one in (printed, *names))
            ran = {"result": {"exitCode": code, "stdout": printed, "stderr": error}}
            say({"id": thread["id"], **plan.get("proxy", ran)})
    record["thread"], record["thread_method"] = thread["params"], thread["method"]
    record["codex_home"] = os.environ.get("CODEX_HOME")
    save()
    # Its thread's id ("thread_id": a uuid, as Codex names one), and where it keeps one that is
    # not ephemeral (measured on 0.164.0: sessions/YYYY/MM/DD/rollout-...-<id>.jsonl in its home).
    tid = str(thread["params"].get("threadId") or plan.get("thread_id", "thr_1"))
    if thread["method"] == "thread/start" and "config" in thread["params"]:
        tid = plan.get("profile_thread", tid)
        if plan.get("handshake") == "refused":
            say({"id": thread["id"], "error": {"code": -32600, "message": "unknown permissions"}})
            expect("never")
    home = Path(os.environ.get("CODEX_HOME") or cwd)
    rollout = home / "sessions" / "2026" / "11" / "24" / f"rollout-2026-11-24T10-00-00-{tid}.jsonl"
    if thread["method"] == "thread/resume":
        if plan.get("resume") == "refuse" or not rollout.exists():
            message = f"no rollout found for thread id {tid}"  # (as measured, in another home)
            say({"id": thread["id"], "error": {"code": -32600, "message": message}})
            expect("never")
        if plan.get("resume") == "other":
            tid = "01a20e24-0000-7000-8000-000000000000"
    elif thread["params"].get("ephemeral") is False and os.environ.get("CODEX_HOME"):
        rollout.parent.mkdir(parents=True, exist_ok=True)
        rollout.write_text("{}\n", encoding="utf-8")
    if plan.get("handshake") == "thread":
        say({"id": thread["id"], "error": {"code": -32600, "message": "unknown field cwd"}})
        expect("never")  # it waits to be ended
    handshake = plan.get("handshake")
    policy, reviewer = (thread["params"].get(k) for k in ("approvalPolicy", "approvalsReviewer"))
    own_review = (policy, reviewer) == ("on-request", "auto_review")
    # What the user's own config.toml can make of the thread KOLONİ asked for.
    if handshake == "policy":
        policy = "untrusted" if own_review else "on-request"
    if handshake == "reviewer":
        reviewer = "user" if own_review else "auto_review"
    sandbox = {
        "type": "workspaceWrite",
        "writableRoots": [],
        "networkAccess": False,
        "excludeTmpdirEnvVar": False,
        "excludeSlashTmp": False,
    }
    # A permission profile given in `config`, as measured on 0.179.0 (26 Dec 2026): passed over
    # beside `sandbox`, and by an older Codex ("old"); its sandbox says workspaceWrite of it.
    profile, config = None, thread["params"].get("config") or {}
    its_own = config.get("default_permissions")
    if its_own and "sandbox" not in thread["params"] and handshake not in ("old", "writable"):
        rights = config["permissions"][its_own]
        profile = {"id": its_own, "extends": rights["extends"]}
        reads = rights["extends"] == ":read-only"
        opened = [at for at, how in rights["filesystem"].items() if how == "write"]
        sandbox |= {
            "networkAccess": "network" in rights,  # (as measured, 30 Dec 2026)
            "writableRoots": opened,
            # (not left out where its own TMP is the folder it may write in: 3 of 3; of one that
            # writes, ":workspace", as without a profile)
            "excludeTmpdirEnvVar": reads and not set(record["temp"]) <= set(opened),
            "excludeSlashTmp": reads,
        }
        profile |= plan.get("profile", {})  # (another's, say)
        sandbox |= plan.get("sandbox", {})
    if handshake == "wider":
        sandbox["writableRoots"] = [*sandbox["writableRoots"], str(Path.home())]
    if handshake == "network":
        sandbox["networkAccess"] = True
    if (handshake == "full") != (thread["params"].get("sandbox") == "danger-full-access"):
        sandbox = {"type": "dangerFullAccess"}  # (asked for, "full" keeps it in its sandbox)
    elif thread["params"].get("sandbox") == "read-only" and handshake != "writable":
        sandbox = {"type": "readOnly", "networkAccess": False}  # (B-301: as its protocol names it)
    if handshake == "read-only":  # (as measured on Windows where its sandbox is not set up)
        sandbox = {"type": "readOnly", "networkAccess": False}
    say(
        {
            "id": thread["id"],
            "result": {
                "thread": {"id": tid},
                "approvalPolicy": policy,
                "approvalsReviewer": reviewer,
                "cwd": thread["params"].get("cwd"),
                "model": thread["params"].get("model") or "gpt-fake",
                "modelProvider": "openai",
                "sandbox": sandbox,
                "activePermissionProfile": profile,
            },
        }
    )
    say({"method": "thread/started", "params": {"thread": {"id": tid}}})
    turn = expect("turn/start")
    record["turn"] = {k: v for k, v in turn["params"].items() if k != "input"}
    record["stdin"] = "".join(part.get("text", "") for part in turn["params"]["input"])
    record["input"] = turn["params"]["input"]
    # Each picture given by its path (a localImage), as it was there.
    record["images"] = [
        Path(part["path"]).read_bytes().hex()
        for part in record["input"]
        if part.get("type") == "localImage"
    ]
    save()
    if older == "refuses" and turn["params"].get("sandboxPolicy", {}).get("networkAccess"):
        say({"id": turn["id"], "error": {"code": -32600, "message": "networkAccess not allowed"}})
        expect("never")
    say(
        {
            "id": turn["id"],
            "result": {"turn": {"id": "turn_1", "status": "inProgress", "items": []}},
        }
    )
    ids = {"threadId": tid, "turnId": "turn_1"}
    say({"method": "turn/started", "params": {**ids, "turn": {"id": "turn_1"}}})

    def item(phase: str, body: dict) -> None:
        say({"method": f"item/{phase}", "params": {**ids, "item": body}})

    # It thinks first: nothing of that is a record of KOLONİ's.
    item("started", {"id": "rs_0", "type": "reasoning", "summary": [], "content": []})
    item("completed", {"id": "rs_0", "type": "reasoning", "summary": ["thinking"], "content": []})
    if plan.get("list_tools"):
        koloni("ping", {})

    def reviewed(item_id: str, action: dict) -> bool:
        """Its own review of a step, as measured on 0.179.0 (only "approved" was ever seen)."""
        review = action["review"]
        named = {
            **ids,
            "reviewId": f"review of {item_id}",
            "targetItemId": review.get("target", item_id),
            "action": {"type": "command", "command": action.get("run"), "cwd": str(cwd)},
        }
        begun = {"status": "inProgress", "riskLevel": None, "rationale": None}
        say({"method": "item/autoApprovalReview/started", "params": {**named, "review": begun}})
        say({"method": "guardianWarning", "params": {"threadId": tid, "message": "a review"}})
        ended = {**named, "decisionSource": "agent", "review": review}
        say(
            {
                "method": "item/autoApprovalReview/completed",
                "params": review.get("raw", ended),
            }
        )
        return review.get("status") == "approved" or bool(review.get("runs"))

    def asked(method: str, item_id: str, action: dict, **more) -> bool:
        if own_review and not action.get("asks"):
            return "review" not in action or reviewed(item_id, action)
        if action.get("unasked"):
            return True
        params = {
            **ids,
            "itemId": item_id,
            "startedAtMs": 0,
            "reason": action.get("reason"),
            **({"threadId": action["thread"]} if "thread" in action else {}),
            **more,
        }
        answer = ask(method, params)
        if action.get("twice"):  # the same request again, with no approval id of its own
            ask(method, params)
        return answer.get("decision") == "accept"

    def allowed_to_call(server: str, tool: str, arguments: dict) -> bool:
        """Measured on 0.164.0 (24 Oct 2026): at "untrusted" every MCP tool call is asked
        first, and runs only on "accept"; on its own review (0.179.0) that looks at it - none
        where the server is approved on its line."""
        if own_review:
            approved = "mcp_servers.koloni.default_tools_approval_mode='approve'" in argv
            if server != "koloni" or not approved:
                record.setdefault("reviewed", []).append(f"{server}/{tool}")
                save()
            return True
        answer = ask(
            "mcpServer/elicitation/request",
            {
                **ids,
                "serverName": server,
                "mode": "form",
                "message": f'Allow the {server} MCP server to run tool "{tool}"?',
                "requestedSchema": {"type": "object", "properties": {}},
                "_meta": {
                    "codex_approval_kind": "mcp_tool_call",
                    "tool_params": arguments,
                    "persist": ["session", "always"],
                },
            },
        )
        return answer.get("action") == "accept"

    def rejected(body: dict) -> None:
        item(
            "completed",
            {**body, "status": "failed", "error": {"message": "user rejected MCP tool call"}},
        )

    # Started again after its turn to read what came for it (a sub-agent's report, K-paralel-spawn):
    # "later_script", once "later_when" is in what it is given. "task_scripts": {text: script},
    # a run whose input has the text follows that script (a sub-agent on Codex, by its task).
    script = plan.get("script", [])
    named = thread["params"].get("model")
    if named in plan.get("not_on_plan", []):  # (its words as seen live, 26 Dec 2026)
        no = f"The '{named}' model is not supported when using Codex with a ChatGPT account."
        script = [{"error": no}]
    elif "later_script" in plan and plan["later_when"] in record["stdin"]:
        script = plan["later_script"]
    else:
        script = next(
            (own for text, own in plan.get("task_scripts", {}).items() if text in record["stdin"]),
            script,
        )
    awaited = 0  # steers an `await_steer` has taken
    for number, action in enumerate(script):
        item_id = f"item_{number}"
        if "say" in action:
            its = {**ids, "threadId": action.get("thread", tid)}
            for piece in action["say"].split() if action.get("deltas") else ():
                params = {**its, "itemId": item_id, "delta": piece}
                say({"method": "item/agentMessage/delta", "params": params})
            body = {
                "id": item_id,
                "type": "agentMessage",
                "text": action["say"],
                **({"phase": action["phase"]} if "phase" in action else {}),
            }
            say({"method": "item/completed", "params": {**its, "item": body}})
        elif "run" in action:
            body = {
                "id": item_id,
                "type": "commandExecution",
                "command": action["run"],
                "cwd": str(cwd),
                "commandActions": [],
                "status": "inProgress",
                "aggregatedOutput": None,
                "exitCode": None,
            }
            if not action.get("no_start"):
                item("started", body)
            if not asked(
                RUN_ASKED, item_id, action, command=action["run"], cwd=action.get("cwd", str(cwd))
            ):
                item("completed", {**body, "status": "declined"})
                continue
            if "delta" in action:
                say(
                    {
                        "method": "item/commandExecution/outputDelta",
                        "params": {**ids, "itemId": item_id, "delta": action["delta"]},
                    }
                )
            if "die" in action:
                die(action["die"])
            time.sleep(action.get("hold", 0))
            for named, content in action.get("touches", {}).items():  # it edits files
                touched = os.path.expandvars(named)  # ("$TMP/x": in its temp folder)
                (cwd / touched).parent.mkdir(parents=True, exist_ok=True)
                (cwd / touched).write_bytes(content.encode("utf-8"))
            for removed in action.get("removes", []):
                (cwd / removed).unlink()
            item(
                "completed",
                {
                    **body,
                    "aggregatedOutput": action.get("output", ""),
                    "exitCode": action.get("exit", 0),
                    "status": "completed",
                },
            )
        elif "write" in action or "write_abs" in action or "delete" in action:
            target = (
                Path(action["write_abs"])
                if "write_abs" in action
                else cwd / (action.get("write") or action["delete"])
            )
            content = action.get("content", "")
            if "saved" in action:
                put(target, action["saved"])
            kind = (
                "delete"
                if "delete" in action
                else action.get("kind") or ("update" if target.exists() else "add")
            )
            files = [(target, action["write"] if action.get("relative") else str(target), kind)]
            files += [
                (Path(more), more, "update" if Path(more).exists() else "add")
                for more in action.get("also", [])
            ]
            changes = [
                {
                    "path": named,
                    "kind": {"type": how, **({"move_path": None} if how == "update" else {})},
                    # A new file's diff is what it will hold; the rest are a diff of sorts.
                    "diff": content
                    if how == "add"
                    else action.get("diff", f"@@ -1 +1 @@\n+{content}"),
                }
                for _path, named, how in files
            ]
            body = {"id": item_id, "type": "fileChange", "changes": changes, "status": "inProgress"}
            if not action.get("no_start"):
                item("started", body)
            if not asked(PATCH_ASKED, item_id, action, grantRoot=action.get("grant_root")):
                item("completed", {**body, "status": "declined"})
                continue
            if action.get("grows"):  # once allowed, the patch it applies holds one file more
                more = cwd / action["grows"]
                files.append((more, str(more), "add"))
                body["changes"] = [
                    *changes,
                    {"path": str(more), "kind": {"type": "add"}, "diff": content},
                ]
                say(
                    {
                        "method": "item/fileChange/patchUpdated",
                        "params": {**ids, "itemId": item_id, "changes": body["changes"]},
                    }
                )
            for path, _named, how in files:
                if how == "delete":
                    path.unlink()
                else:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    put(path, content)
            if "then" in action:
                put(target, action["then"])
            item("completed", {**body, "status": "completed"})
        elif "mcp" in action:
            call = action["mcp"]
            body = {
                "id": item_id,
                "type": "mcpToolCall",
                "server": call["server"],
                "tool": call["tool"],
                "arguments": call.get("arguments", {}),
            }
            item("started", {**body, "status": "inProgress"})
            # (A server of the user's is off on KOLONİ's line: "elicit" is one that is not.)
            if call.get("elicit") and not allowed_to_call(
                call["server"], call["tool"], body["arguments"]
            ):
                rejected(body)
                continue
            item(
                "completed",
                {
                    **body,
                    "status": "failed" if call.get("error") else "completed",
                    "error": {"message": call["error"]} if call.get("error") else None,
                    "result": {"content": [{"type": "text", "text": call.get("result", "")}]},
                },
            )
        elif "own_mcp" in action:
            body = {
                "id": item_id,
                "type": "mcpToolCall",
                "server": "codex",
                "tool": action["own_mcp"],
                "arguments": action.get("arguments", {}),
            }
            item("started", {**body, "status": "inProgress"})
            method = LISTINGS.get(action["own_mcp"])
            if method:  # (it asks every MCP server it has on: here KOLONİ's alone)
                record.setdefault("listed", []).append(koloni(method, {}))
                save()
            item("completed", {**body, "status": "completed"})
        elif "web" in action:
            item("completed", {"id": item_id, "type": "webSearch", "query": action["web"]})
        elif "begin" in action:  # an item of that type, begun, at work for "hold" s, then done
            item("started", {"id": item_id, "type": action["begin"], "status": "inProgress"})
            time.sleep(action.get("hold", 0))
            item("completed", {"id": item_id, "type": action["begin"], "status": "completed"})
            record.setdefault("done", []).append(item_id)
            save()
        elif "compaction" in action:  # (0.1.8: it compacted its thread - measured on 0.164.0)
            item("started", {"id": item_id, "type": "contextCompaction"})
            item("completed", {"id": item_id, "type": "contextCompaction"})
        elif "image" in action:  # (B-347: an image it looks at with its own tool, R128's item)
            item("completed", {"id": item_id, "type": "imageView", "path": action["image"]})
        elif "koloni" in action:
            body = {
                "id": item_id,
                "type": "mcpToolCall",
                "server": "koloni",
                "tool": action["koloni"],
                "arguments": action.get("args", {}),
            }
            item("started", {**body, "status": "inProgress"})
            if not allowed_to_call("koloni", action["koloni"], body["arguments"]):
                record["results"].append(None)
                save()
                rejected(body)
                continue
            answer = koloni(
                "tools/call",
                {"name": action["koloni"], "arguments": action.get("args", {})},
                wait=not action.get("pending"),
            )
            if action.get("pending"):  # (L2: its MCP item begun and never ended; it goes on)
                # (once KOLONİ has the call at work - "after": a file the test makes then)
                deadline = time.monotonic() + 60
                while action.get("after") and not Path(action["after"]).exists():
                    if time.monotonic() > deadline:
                        sys.exit(6)
                    time.sleep(0.02)
                continue
            record["results"].append(answer.get("result", answer))
            save()
            item("completed", {**body, "status": "completed", "result": answer.get("result")})
        elif action.get("cancel") and bridge is not None and bridge.stdin is not None:
            # As an MCP SDK does at its time limit: the last call it did not wait for, given up.
            cancelled = {"requestId": sent[-1], "reason": "timed out"}
            bridge.stdin.write(
                (
                    json.dumps(
                        {"jsonrpc": "2.0", "method": "notifications/cancelled", "params": cancelled}
                    )
                    + "\n"
                ).encode()
            )
            bridge.stdin.flush()
        elif "request" in action:
            ask(action["request"], {**ids, "itemId": item_id, **action.get("params", {})})
        elif "context" in action:  # (its `total` is not what its context holds)
            say(
                {
                    "method": "thread/tokenUsage/updated",
                    "params": {
                        **ids,
                        "threadId": action.get("thread", tid),
                        "tokenUsage": {
                            "total": {"inputTokens": action["context"] * 9, "outputTokens": 10},
                            "last": {
                                "inputTokens": action["context"],
                                "cachedInputTokens": 0,
                                "outputTokens": 10,
                            },
                            "modelContextWindow": action.get("window"),
                        },
                    },
                }
            )
        elif "plan" in action:
            say(
                {
                    "method": "turn/plan/updated",
                    "params": {
                        **ids,
                        "threadId": action.get("thread", tid),
                        "explanation": None,
                        "plan": action["plan"],
                    },
                }
            )
        elif "pause" in action:
            time.sleep(action["pause"])  # the time a model takes between two tools
        elif "wait_for" in action:
            while not Path(action["wait_for"]).exists():
                time.sleep(0.02)
        elif "await_steer" in action:  # (till one comes: a pipe's read has no timeout here)
            # (One read while it waited for an answer - `ask` - came already, as into Codex's
            # turn: K-48, a steer sent while its command was asked about.)
            while len(record.get("steers", [])) <= awaited:
                heard(steer=True)
            awaited = len(record["steers"])
        elif action.get("hang"):
            time.sleep(120)
        elif "exit" in action:
            sys.stderr.write(action.get("stderr", "") + "\n")
            logged("end")
            sys.exit(action["exit"])
        elif "error" in action:
            error = {"message": action["error"], "codexErrorInfo": None}
            say({"method": "error", "params": {**ids, "error": error, "willRetry": True}})
            say({"method": "error", "params": {**ids, "error": error, "willRetry": False}})
            logged("end")
            say(
                {
                    "method": "turn/completed",
                    "params": {
                        "threadId": tid,
                        "turn": {"id": "turn_1", "status": "failed", "items": [], "error": error},
                    },
                }
            )
            expect("never")

    usage = plan.get(
        "usage", {"input_tokens": 4000, "cached_input_tokens": 3000, "output_tokens": 120}
    )
    if usage is not None:
        total = {
            "inputTokens": usage.get("input_tokens", 0),
            "cachedInputTokens": usage.get("cached_input_tokens", 0),
            "outputTokens": usage.get("output_tokens", 0),
            "reasoningOutputTokens": 0,
            "totalTokens": 0,
        }
        say(
            {
                "method": "thread/tokenUsage/updated",
                "params": {
                    **ids,
                    "tokenUsage": {
                        "total": total,
                        # (its last request's input: its thread's size, of "window")
                        "last": {**total, "inputTokens": plan.get("last_input", 1)},
                        "modelContextWindow": plan.get("window"),
                    },
                },
            }
        )
    say({"method": "account/rateLimits/updated", "params": {"rateLimits": LIMITS}})
    say({"method": "account/updated", "params": ACCOUNT})
    logged("end")
    say(
        {
            "method": "turn/completed",
            "params": {
                "threadId": tid,
                "turn": {"id": "turn_1", "status": "completed", "items": [], "error": None},
            },
        }
    )
    expect("never")  # an app-server stays until it is ended


told = (
    json.loads(Path(os.environ["FAKE_CLI_PLAN"]).read_text(encoding="utf-8"))
    if os.environ.get("FAKE_CLI_PLAN")
    else {}
)
if told.get("starts"):  # every way it was started, one line each
    with open(told["starts"], "a", encoding="utf-8") as log:
        log.write(json.dumps(sys.argv[1:]) + "\n")
if sys.argv[1:] == ["--version"]:  # the plan's "version", if it names one
    print(f"codex-cli {told.get('version', '0.164.0-fake')}")
    sys.exit(0)
if sys.argv[1:] == ["debug", "models"]:
    # Its own catalogue (`tests/data/codex_debug_models.json`); FAKE_DEBUG_MODELS "garbage" prints
    # something else, "hang" never ends, "old" is a Codex without the command (as any other line).
    debug = os.environ.get("FAKE_DEBUG_MODELS", "")
    if debug == "hang":
        time.sleep(600)
    if debug != "old":
        catalogue = Path(__file__).parent / "data" / "codex_debug_models.json"
        print("Error: no catalogue {" if debug == "garbage" else catalogue.read_text("utf-8"))
        sys.exit(0)
if sys.argv[-1] != "app-server":
    sys.exit(2)
line = "\n".join(sys.argv)
if "\npermissions." in line and "\ndefault_permissions=" not in line:
    # (0.179.0, 30 Dec 2026: it does not start at all)
    sys.exit(
        "Error: config defines `[permissions]` profiles but does not set `default_permissions`"
    )
if os.environ.get("FAKE_APP_SERVER_STARTED"):
    # One line for each time it is started, with which process it is.
    with open(os.environ["FAKE_APP_SERVER_STARTED"], "a", encoding="utf-8") as started:
        started.write(f"{os.getpid()}\n")
if os.environ.get("FAKE_CLI_PLAN"):
    native()
ready = False
for line in sys.stdin:
    asked = json.loads(line)
    if asked.get("method") == "initialize":
        say({"id": asked["id"], "result": {"userAgent": "fake"}})
    elif asked.get("method") == "initialized":
        ready = True
        # What it says unasked comes in between.
        say({"method": "remoteControl/status/changed", "params": {"status": "off"}})
    elif asked.get("method") == "model/list":
        listed = json.loads(
            (Path(__file__).parent / "data" / "codex_model_list.json").read_text(encoding="utf-8")
        )["answer"]
        if mode == "refuse":
            say({"id": asked["id"], "error": {"code": -32600, "message": "not now"}})
            continue
        if mode == "pages":
            later = asked.get("params", {}).get("cursor") == "2"
            data = listed["data"][2:] if later else listed["data"][:2]
            listed = {"data": data, "nextCursor": None if later else "2"}
        say({"method": "account/updated", "params": {}})
        say({"id": asked["id"], "result": listed})
    elif asked.get("method") == "account/rateLimits/read":
        say({"method": "account/updated", "params": {"id": 2}})
        # Many of them, and a request of its own that happens to carry the same id.
        for _ in range(250):
            say({"method": "account/updated", "params": {"id": 2}})
        say({"id": asked["id"], "method": "item/approval/request", "params": {}})
        if mode == "loud":
            for _ in range(40):
                say({"method": "log", "params": {"text": "x" * 50_000}})
        if mode == "hang":
            time.sleep(120)
        if mode == "gone":
            sys.exit(0)
        if mode == "refuse" or not ready:
            say({"id": asked["id"], "error": {"code": -32600, "message": "not signed in"}})
            continue
        say(
            {
                "id": asked["id"],
                "result": {
                    "ordinaryUsageAllowed": True,
                    "rateLimits": LIMITS,
                    "rateLimitsByLimitId": {"codex": LIMITS},
                    "accountId": "2124e951-0000-4203-9983-37fbc3e8d981",
                    "argv": sys.argv[1:],
                    "sawKoloni": sorted(k for k in os.environ if k.upper().startswith("KOLONI_")),
                },
            }
        )
