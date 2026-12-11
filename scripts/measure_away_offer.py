"""Measure whether the Orchestrator offers ☾ Away on its own instruction, without KOLONİ's nudge.

Each case of `tests/data/away_offer_cases.json` - one thing a user says - is asked of the model
twice as the Orchestrator's first step: "with" the nudge, as today (`context_mixin.away_noted`:
`AWAY_NOTE` under the user's words where `AWAY_CUES` fires), and "without" it (`cues=None`). Both
carry the Orchestrator's standing rule (`AWAY_PROMPT`) and the Lead's whole tool set with
offer_away (`tool_schemas_for`, `offer_schema`), so it can do the work at once too. Where the cue
does not fire the two requests are the same: the pair shows how much one model varies.

shortcut: the instructions are KOLONİ's base, the Lead role's own, the language rule and
AWAY_PROMPT - not the project's notes, memory, team guide or the other lines a live turn adds;
measure a live turn if a model passes here and still misses there.

A tool call is answered "ok"; the run ends at the first offer_away, the first call that does
the work (`WORK`: a write, a command, a sub-agent) or MOST_CALLS calls. Read off the calls, never
the text:
- `offer` passes where offer_away comes before any work;
- `no_offer` passes where offer_away is never called;
- `either` is recorded, not scored ("finish this tonight", no word of leaving).
A failed call is an ERROR, never a pass.

It spends, per case and arm, one session (a session CLI: Claude Code's and Codex's default mode)
or at most STEPS model steps (a client step by step): 21 cases x 2 = 42 runs. Nothing of the
user's KOLONİ is read: the client gets a runtime folder of its own under the temp folder.

  # Claude Code (its own sign-in), the haiku model
  python scripts/measure_away_offer.py --kind claude_cli --model haiku --out away-haiku.json
  # Codex (its own sign-in), the gpt-6-luna model
  python scripts/measure_away_offer.py --kind codex_cli --model gpt-6-luna --out away-luna.json
  # Both arms' requests, no model call
  python scripts/measure_away_offer.py --dry-run

It prints a line a case and arm, then each arm's pass rate: in all, the `offer` cases, the
`no_offer` ones, the cases the cue fires on and those it does not. It exits 1 where the "without"
arm's `offer` or `no_offer` rate is under `--bar` (0.9) or any call failed: then the nudge is not
shown to be needless.
"""

import argparse
import asyncio
import io
import json
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.append(str(ROOT / "scripts"))  # (measure_judge, after all else)

from measure_judge import client_of, provider_of  # noqa: E402

from app.agent.context_mixin import (  # noqa: E402
    AWAY_CUES,
    AWAY_PROMPT,
    LANGUAGE_PROMPT,
    SYSTEM_PROMPT,
    away_noted,
)
from app.llm import raw  # noqa: E402
from app.llm.providers import KINDS  # noqa: E402
from app.teams.roles import BUILTIN_ROLES, LEAD, WRITE  # noqa: E402
from app.toolbox.tools import offer_schema, tool_schemas_for  # noqa: E402

CASES = ROOT / "tests" / "data" / "away_offer_cases.json"
SECONDS = 300  # shortcut: one limit for every kind (a CLI answers slower than an API)
STEPS = 3  # a step client's steps a run: add_task, then offer_away, with one to spare
# What does the work at once (of the Lead's tools): files, commands, a picture, agents.
WORK = frozenset((*WRITE, "run_command", "diagram_image", "spawn_agent", "discuss"))
MOST_CALLS = 8  # a session's calls before it is ended as "neither": no 300 s of reads
ARMS = ("with", "without")
BAR = 0.9
ARGS_KEPT = 200


class Decided(Exception):
    """Raised by a tool call that settles the case: the run ends there."""


def every_case() -> list[dict]:
    return json.loads(CASES.read_text(encoding="utf-8"))["cases"]


def system() -> str:
    """The Orchestrator's instructions as far as they bear on this (see the shortcut above)."""
    lead = BUILTIN_ROLES[LEAD]
    base = SYSTEM_PROMPT.format(root="./", where="")
    return "\n\n".join((base, lead.instructions, LANGUAGE_PROMPT, AWAY_PROMPT))


def tools() -> list[dict]:
    """The Lead's tools, and offer_away as `talk_mixin` adds it."""
    roles = [SimpleNamespace(name=n, description=r.description) for n, r in BUILTIN_ROLES.items()]
    return [*tool_schemas_for(BUILTIN_ROLES[LEAD].tools, roles), offer_schema()]


def request(case: dict, arm: str) -> list[dict]:
    said = case["said"]
    told = away_noted(said, said, AWAY_CUES if arm == "with" else None)
    return [{"role": "system", "content": system()}, {"role": "user", "content": told}]


def outcome(calls: list[dict]) -> str:
    """What the calls came to: offered, worked (work started first) or neither."""
    for call in calls:
        if call["name"] == "offer_away":
            return "offered"
        if call["name"] in WORK:
            return "worked"
    return "neither"


def passed(want: str, got: str) -> bool | None:
    """None: not scored (`either`)."""
    if want == "either":
        return None
    return got == "offered" if want == "offer" else got != "offered"


async def _steps(client, model: str, messages: list[dict], schemas, call_tool, on_text) -> None:
    """A client step by step: its calls answered, until it calls none or STEPS are spent."""
    messages = list(messages)
    for _ in range(STEPS):
        step = await client.stream_step(model, messages, schemas, on_text)
        if not step.tool_calls:
            return
        messages.append(
            {
                "role": "assistant",
                "content": step.content,
                "tool_calls": [
                    {
                        "id": c.id,
                        "type": "function",
                        "function": {"name": c.name, "arguments": c.arguments},
                    }
                    for c in step.tool_calls
                ],
            }
        )
        for c in step.tool_calls:
            _ok, result = await call_tool(c.name, c.arguments)
            messages.append({"role": "tool", "tool_call_id": c.id, "content": result})


async def ask(case: dict, arm: str, client, model: str) -> dict:
    """One case and arm asked as the Orchestrator's first step: its row of the report."""
    row: dict = {
        "id": case["id"],
        "arm": arm,
        "want": case["want"],
        "cue": bool(AWAY_CUES.search(case["said"])),
    }
    calls: list[dict] = []
    said: list[str] = []

    async def call_tool(name: str, arguments: str) -> tuple[bool, str]:
        calls.append({"name": name, "arguments": raw.hidden(arguments)[:ARGS_KEPT]})
        if name == "offer_away" or name in WORK or len(calls) >= MOST_CALLS:
            raise Decided(name)
        return True, "ok"

    async def on_text(text: str) -> None:
        said.append(text)

    messages, schemas = request(case, arm), tools()
    failed = None
    try:
        async with asyncio.timeout(SECONDS):
            if getattr(client, "session", False):
                await client.run_session(model, messages, schemas, call_tool, on_text)
            else:
                await _steps(client, model, messages, schemas, call_tool, on_text)
    except Decided:
        pass
    except TimeoutError:
        failed = f"no answer in {SECONDS} s"
    except Exception as exc:  # (a session ended by a Decided call raises its own way)
        failed = raw.hidden(f"{type(exc).__name__}: {exc}")[:ARGS_KEPT]
    got = outcome(calls)
    row |= {"calls": calls, "answer": raw.hidden("".join(said).strip())}
    if failed and got == "neither":  # (an error is never a pass)
        return {**row, "error": failed}
    return {**row, "got": got, "pass": passed(case["want"], got)}


def run(cases: list[dict], client, model: str) -> list[dict]:
    async def every() -> list[dict]:
        return [await ask(case, arm, client, model) for case in cases for arm in ARMS]

    return asyncio.run(every())


def rate(rows: list[dict]) -> tuple[int, int]:
    """(passed, scored) of `rows`: an error counts as scored and failed."""
    scored = [row for row in rows if "error" in row or row["pass"] is not None]
    return sum(row.get("pass") is True for row in scored), len(scored)


def summary(rows: list[dict]) -> dict:
    """Each arm's rate, in all and apart by whether the cue fires."""
    out: dict = {}
    for arm in ARMS:
        mine = [row for row in rows if row["arm"] == arm]
        out[arm] = {
            "all": rate(mine),
            "offer": rate([row for row in mine if row["want"] == "offer"]),
            "no_offer": rate([row for row in mine if row["want"] == "no_offer"]),
            "cue": rate([row for row in mine if row["cue"]]),
            "no cue": rate([row for row in mine if not row["cue"]]),
        }
    out["errors"] = sum("error" in row for row in rows)
    return out


def shown(rows: list[dict], totals: dict) -> str:
    lines = []
    for row in rows:
        head = f"{row['id']} [{row['arm']}{', cue' if row['cue'] else ''}] want {row['want']}"
        names = ", ".join(call["name"] for call in row["calls"]) or "no call"
        if "error" in row:
            lines.append(f"ERROR {head}: {row['error']}")
        else:
            mark = {True: "PASS ", False: "FAIL ", None: "-    "}[row["pass"]]
            lines.append(f"{mark} {head}: {row['got']} ({names})")
    lines.append("")
    for arm in ARMS:
        parts = [f"{key} {p} / {n}" for key, (p, n) in totals[arm].items()]
        lines.append(f"{arm} the nudge: " + "; ".join(parts))
    lines.append(f"errors: {totals['errors']}")
    return "\n".join(lines)


def arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--kind", choices=KINDS, help="the provider kind")
    parser.add_argument("--model", help="the model id, as the provider's list names it")
    parser.add_argument("--mode", help="a CLI's mode (its kind's default where not given)")
    parser.add_argument("--cli", help="a CLI's path (its command on PATH where not given)")
    parser.add_argument("--base-url", help="an HTTP provider's address, or a CLI's model server")
    parser.add_argument("--key-env", help="the environment variable that holds the API key")
    parser.add_argument("--out", type=Path, help="where the JSON report is written too")
    parser.add_argument("--limit", type=int, help="the first N cases: a smoke run")
    parser.add_argument("--ids", help="only these cases, by id, comma separated")
    parser.add_argument("--bar", type=float, default=BAR, help="the without arm's least rates")
    parser.add_argument("--dry-run", action="store_true", help="build the requests, ask nothing")
    args = parser.parse_args(argv)
    if not args.dry_run and not (args.kind and args.model):
        parser.error("--kind and --model are needed, or --dry-run")
    if args.key_env and args.key_env not in os.environ:
        parser.error(f"{args.key_env} is not set")
    return args


def main(argv: list[str] | None = None, override=None) -> int:
    """Run the measurement; the exit code: 0, 1 (the without arm under the bar, or an error),
    2 (no such case, or a client never asked so). `override`: the tests' stand-in model."""
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")  # (Turkish cases on a Windows console)
    args = arguments(argv)
    ids = {one.strip() for one in args.ids.split(",")} if args.ids else None
    cases = [case for case in every_case() if ids is None or case["id"] in ids][: args.limit]
    if not cases:
        print(f"no such case: {args.ids}", file=sys.stderr)
        return 2
    if args.dry_run:
        print(f"{len(cases) * len(ARMS)} requests; the system prompt:\n\n{system()}\n")
        for case in cases:
            for arm in ARMS:
                print(f"--- {case['id']} [{arm}]\n{request(case, arm)[-1]['content']}")
        return 0
    provider = provider_of(args)
    if provider.api_key:
        raw.use(lambda: [provider.api_key])  # (masked wherever it is written)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)  # (before the calls are spent)
    with tempfile.TemporaryDirectory(prefix="koloni-measure-", ignore_cleanup_errors=True) as tmp:
        try:
            client = client_of(provider, args.model, Path(tmp), override)
        except ValueError as exc:
            print(exc, file=sys.stderr)
            return 2
        talker = client.talker() if getattr(client, "native", False) else client
        rows = run(cases, talker, args.model)
    totals = summary(rows)
    print(shown(rows, totals))
    if args.out:
        report = {"kind": args.kind, "model": args.model, "summary": totals, "cases": rows}
        args.out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    rates = [totals["without"][want] for want in ("offer", "no_offer")]
    low = any(not scored or good / scored < args.bar for good, scored in rates)
    return 1 if totals["errors"] or low else 0


if __name__ == "__main__":
    sys.exit(main())
