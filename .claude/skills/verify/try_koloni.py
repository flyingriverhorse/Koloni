"""Asks a throwaway KOLONİ for a job and reads what its agents did. See SKILL.md.

KOLONI_PORT and KOLONI_PAGE_KEY are those it was started with.
"""

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path
from typing import Any

USERS_PORT = "8790"
AT_WORK = {"queued", "running"}


def api(method: str, path: str, body: dict | None = None) -> Any:
    port = os.environ.get("KOLONI_PORT", USERS_PORT)
    if port == USERS_PORT:
        sys.exit(f"{USERS_PORT} is the user's own KOLONİ: start one of yours, and set KOLONI_PORT")
    home = f"http://127.0.0.1:{port}"
    request = urllib.request.Request(
        f"{home}/api{path}",
        data=None if body is None else json.dumps(body).encode(),
        headers={
            "X-Koloni-Key": os.environ.get("KOLONI_PAGE_KEY", ""),
            "Content-Type": "application/json",
            "Origin": home,
        },
        method=method,
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as answer:
            return json.loads(answer.read() or "null")
    except urllib.error.HTTPError as error:
        sys.exit(f"{method} {path}: {error.code} {error.read().decode()[:500]}")


def short(said: object, most: int = 160) -> str:
    return " ".join(str(said or "").split())[:most]


def providers(_args: argparse.Namespace) -> None:
    for one in api("GET", "/providers"):
        print(one["name"], "|", one["kind"], one["mode"], "|", [m["name"] for m in one["models"]])


def ask(args: argparse.Namespace) -> None:
    named = {one["name"]: one for one in api("GET", "/providers")}
    if args.provider not in named:
        sys.exit(f"no provider named {args.provider!r}: {', '.join(named) or 'none is set up'}")
    root = str(Path(args.folder).resolve())
    of_folder = [p for p in api("GET", "/projects") if Path(p["root_path"]) == Path(root)]
    project = (
        of_folder[0]
        if of_folder
        else api("POST", "/projects", {"root_path": root, "name": Path(root).name})
    )
    chat = api("POST", f"/projects/{project['id']}/conversations")["id"]
    setup = {"provider_id": named[args.provider]["id"], "title": args.title}
    if args.model:
        setup["model_id"] = args.model
    api("PATCH", f"/conversations/{chat}", setup)
    # `pasted`: empty says the user typed all of it, as the page does.
    api("POST", f"/conversations/{chat}/messages", {"content": args.words, "pasted": []})
    print(chat)


def busy(state: dict) -> bool:
    return any(one["status"] in AT_WORK for one in (*state["runs"], *state["agents"]))


def read(args: argparse.Namespace) -> None:
    state = api("GET", f"/conversations/{args.chat}")
    print("STILL AT WORK" if busy(state) else "over")
    for run in state["runs"]:
        print("run", run["status"], short(run.get("error")))
    for agent in state["agents"]:
        steps = Counter(t["name"] for t in state["tool_calls"] if t["agent_id"] == agent["id"])
        print("agent", agent["name"], agent["model_id"], agent["status"], short(agent["error"]))
        print("   ", dict(steps))
    for call in state["tool_calls"]:
        if short(call.get("result")).startswith("error"):
            print("failed", call["name"], short(call["arguments"]), "=>", short(call["result"]))
    said = [m["content"] for m in state["messages"] if m["role"] == "assistant" and m["content"]]
    print("answer", said[-1] if said else "none")


def wait(args: argparse.Namespace) -> None:
    end = time.monotonic() + args.seconds
    while time.monotonic() < end and busy(api("GET", f"/conversations/{args.chat}")):
        time.sleep(3)
    read(args)


def main() -> None:
    for out in (sys.stdout, sys.stderr):
        out.reconfigure(encoding="utf-8")  # ty: ignore[unresolved-attribute]
    parser = argparse.ArgumentParser(description=__doc__)
    does = parser.add_subparsers(required=True)
    does.add_parser("providers").set_defaults(do=providers)
    one = does.add_parser("ask")
    one.set_defaults(do=ask)
    one.add_argument("words")
    one.add_argument("--folder", required=True)
    one.add_argument("--provider", required=True)
    one.add_argument("--model")
    one.add_argument("--title", default="A trial")
    for name, do in (("read", read), ("wait", wait)):
        one = does.add_parser(name)
        one.set_defaults(do=do)
        one.add_argument("chat")
        if do is wait:
            one.add_argument("--seconds", type=int, default=600)
    args = parser.parse_args()
    args.do(args)


if __name__ == "__main__":
    main()
