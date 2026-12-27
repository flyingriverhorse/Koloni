"""agy's hooks for KOLONİ. PreToolUse: it asks KOLONİ whether one tool call may run.
agy runs it before every tool, with the call as JSON on stdin, and obeys the
{"decision", "reason"} it prints (measured on agy 1.3.3, 24 Oct 2026). It hands the call
to KOLONİ's door for this run - a loopback port that wants a key first, both read from the
JSON file named as its one argument ({"port", "key"}), as `mcp_bridge` reads its own - and
prints KOLONİ's answer. Anything else (no file, no door, no answer) is a deny and a
non-zero exit: either blocks the tool.

PreInvocation (a second argument, "words"): before each call of its model it asks the same door
for the words sent to it since, and prints them for agy to add (measured on 1.6.2 and
1.6.4, 26 Dec 2026).
There anything else is no word: agy goes on.

Standard library only: it is started with a bare interpreter.
"""

import json
import socket
import sys


def answered(tool: str, told: object, seconds: float | None) -> tuple[dict, dict]:
    """What the door's `tool` says to what agy told the hook, with the reply it came in."""
    with open(sys.argv[1], encoding="utf-8") as config:
        where = json.load(config)
    request = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": tool, "arguments": told},
    }
    with socket.create_connection(("127.0.0.1", int(where["port"])), timeout=10) as door:
        door.settimeout(seconds)
        door.sendall(
            str(where["key"]).encode("ascii") + b"\n" + json.dumps(request).encode("utf-8") + b"\n"
        )
        with door.makefile("rb") as answers:
            reply = next(one for one in map(json.loads, answers) if one.get("id") == 1)
    result = reply["result"]
    return json.loads(result["content"][0]["text"]), result


def asked(call: object) -> dict:
    """KOLONİ's answer to one tool call, as {"decision", "reason"}; raises where it cannot be had or
    is no decision."""
    # (No limit: a card can stay open for as long as the user thinks.)
    said, result = answered("approve", call, None)
    if result.get("isError") or said.get("decision") not in ("allow", "deny"):
        raise ValueError(f"KOLONİ answered no decision: {result}")
    return {"decision": said["decision"], "reason": str(said.get("reason") or "")}


def words() -> dict:
    """The words that wait for agy, as it adds them; none where they cannot be had."""
    try:
        said, result = answered("words", json.loads(sys.stdin.buffer.read().decode("utf-8")), 10)
        return said if isinstance(said, dict) and not result.get("isError") else {}
    except Exception:  # (a word is no gate: agy goes on)
        return {}


def main() -> int:
    """Read one call from stdin and print KOLONİ's answer, then exit 0.
    On any failure (unreadable stdin, no file, no door, no decision) print a deny of its own and
    exit 1."""
    if sys.argv[2:] == ["words"]:
        print(json.dumps(words()))
        return 0
    try:
        print(json.dumps(asked(json.loads(sys.stdin.buffer.read().decode("utf-8")))))
        return 0
    except Exception as exc:  # whatever it is, the tool does not run
        print(json.dumps({"decision": "deny", "reason": f"KOLONİ could not be asked: {exc!r}"}))
        return 1


if __name__ == "__main__":
    sys.exit(main())
