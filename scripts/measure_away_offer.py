"""Measure whether the Orchestrator offers ☾ Away on its own instruction, without KOLONİ's nudge.

Each case of `tests/data/away_offer_cases.json` - one thing a user says, after the earlier turns of
its chat where it has `history` - is asked of the model as the Orchestrator's turn, `--runs` times
(3) in each of two arms: "with" the nudge, as today (`context_mixin.away_noted`: `AWAY_NOTE` under
the user's words where `AWAY_CUES` fires), and "without" it (`cues=None`). Both carry the
Orchestrator's standing rule (`AWAY_PROMPT`) and the Lead's whole tool set with offer_away
(`tool_schemas_for`, `offer_schema`), so it can do the work at once too. Where the cue does not
fire the two requests are the same: the pair shows how much one model varies.

shortcut: the instructions are KOLONİ's base, the Lead role's own, the language rule and
AWAY_PROMPT - not the project's notes, memory, team guide or the other lines a live turn adds;
measure a live turn if a model passes here and still misses there.

The turn is played out as the app plays it: offer_away is answered with the app's own words
(`away.OFFERED`: "... End your turn now with one short line.") and does not end the turn - in
the app the Orchestrator can still go on working after it -, add_task with its own shape
(`backlog.add_task`), any other call "ok". The turn ends where the model calls nothing more, at
its first call that does the work (`WORK`: a write, a command, a sub-agent: the case is settled)
or after MOST_CALLS calls. Read off the whole turn's calls, never the text:
- "worked": any work call in the turn, before or after an offer;
- "offered": offer_away, and no work call in the turn;
- "neither": neither.
`offer` passes on "offered"; `no_offer` where offer_away is never called; `either` is recorded,
not scored. A failed call is an ERROR, never a pass. The bar reads the runs pooled; each case says
k / N, so a flaky one shows.

It spends, per case, arm and run, one session (a session CLI: Claude Code's and Codex's default
mode) or at most MOST_CALLS model steps (a client step by step): with 29 cases, 2 arms and 3 runs,
174 sessions. Nothing of the user's KOLONİ is read: the client gets a runtime folder of its own
under the temp folder.

  # Claude Code (its own sign-in), the haiku model
  python scripts/measure_away_offer.py --kind claude_cli --model haiku --runs 3 \
      --out away-haiku.json
  # Codex (its own sign-in), the gpt-6-luna model
  python scripts/measure_away_offer.py --kind codex_cli --model gpt-6-luna --runs 3 \
      --out away-luna.json
  # Both arms' requests, no model call
  python scripts/measure_away_offer.py --dry-run

It prints a line a case and arm (k / N passed, each run's outcome), then each arm's pooled rate:
in all, the `offer` cases, the `no_offer` ones, the cases the cue fires on and those it does not.
It exits 1 where the "without" arm's pooled `offer` or `no_offer` rate is under `--bar` (0.9) or
any call failed: then the nudge is not shown to be needless.
"""

import argparse
import asyncio
import io
import json
import os
import sys
import tempfile
import uuid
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
from app.nights.away import OFFERED  # noqa: E402
from app.teams.roles import BUILTIN_ROLES, LEAD, WRITE  # noqa: E402
from app.toolbox.tools import offer_schema, tool_schemas_for  # noqa: E402

CASES = ROOT / "tests" / "data" / "away_offer_cases.json"
SECONDS = 300  # shortcut: one limit for every kind (a CLI answers slower than an API)
# What does the work at once (of the Lead's tools): files, commands, a picture, agents.
WORK = frozenset((*WRITE, "run_command", "diagram_image", "spawn_agent", "discuss"))
# A turn's calls (and a step client's steps) before it is ended: reads, a task each, the offer.
MOST_CALLS = 8
STEPS = MOST_CALLS
RUNS = 3
ARMS = ("with", "without")
BAR = 0.9
ARGS_KEPT = 200


class Decided(Exception):
    """Raised by a work call, or the call past MOST_CALLS: the run ends there."""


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
    """The system prompt, the chat's earlier turns (`history`: user and assistant words) and the
    user's message - the nudge only under this turn's, as the app adds it."""
    said = case["said"]
    told = away_noted(said, said, AWAY_CUES if arm == "with" else None)
    earlier = [{"role": one["role"], "content": one["content"]} for one in case.get("history", [])]
    return [
        {"role": "system", "content": system()},
        *earlier,
        {"role": "user", "content": told},
    ]


def answer(name: str, arguments: str) -> str:
    """What the app says back to a call that does not settle the case."""
    if name == "offer_away":
        return OFFERED
    if name == "add_task":
        try:
            title = str(json.loads(arguments).get("title") or "")
        except (ValueError, AttributeError):
            title = ""
        return (
            f"proposed task {uuid.uuid4().hex} ({title!r}): it waits for the user's approval "
            "before it is on the To-do list"
        )
    return "ok"


def outcome(calls: list[dict]) -> str:
    """What the turn's calls came to: worked (any work call), offered (an offer and no work)
    or neither."""
    names = {call["name"] for call in calls}
    if names & WORK:
        return "worked"
    return "offered" if "offer_away" in names else "neither"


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


async def ask(case: dict, arm: str, client, model: str, run: int = 1) -> dict:
    """One case, arm and run asked as the Orchestrator's turn: its row of the report."""
    row: dict = {
        "id": case["id"],
        "arm": arm,
        "run": run,
        "want": case["want"],
        "cue": bool(AWAY_CUES.search(case["said"])),
    }
    calls: list[dict] = []
    said: list[str] = []

    async def call_tool(name: str, arguments: str) -> tuple[bool, str]:
        if len(calls) >= MOST_CALLS:
            raise Decided("too many calls")
        calls.append({"name": name, "arguments": raw.hidden(arguments)[:ARGS_KEPT]})
        if name in WORK:  # (settled: worked, whatever else the turn does)
            raise Decided(name)
        return True, answer(name, arguments)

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
    except Exception as exc:  # (a session ended by a Decided call may raise its own way)
        failed = raw.hidden(f"{type(exc).__name__}: {exc}")[:ARGS_KEPT]
    got = outcome(calls)
    row |= {"calls": calls, "answer": raw.hidden("".join(said).strip())}
    if failed and got == "neither":  # (an error is never a pass)
        return {**row, "error": failed}
    return {**row, "got": got, "pass": passed(case["want"], got)}


def run(cases: list[dict], client, model: str, runs: int = RUNS) -> list[dict]:
    async def every() -> list[dict]:
        return [
            await ask(case, arm, client, model, n)
            for case in cases
            for arm in ARMS
            for n in range(1, runs + 1)
        ]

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
    """A line a case and arm - k / N of its runs passed (`-` where not scored), each run's
    outcome and calls - then each arm's pooled rates."""
    lines, groups = [], {}
    for row in rows:
        groups.setdefault((row["id"], row["arm"]), []).append(row)
    for (case, arm), mine in groups.items():
        first = mine[0]
        head = f"{case} [{arm}{', cue' if first['cue'] else ''}] want {first['want']}"
        runs = "; ".join(
            f"ERROR {one['error']}"
            if "error" in one
            else f"{one['got']} ({', '.join(c['name'] for c in one['calls']) or 'no call'})"
            for one in mine
        )
        good, scored = rate(mine)
        lines.append(f"{f'{good} / {scored}' if scored else '-':>7}  {head}: {runs}")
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
    parser.add_argument("--runs", type=int, default=RUNS, help="each case's runs in each arm")
    parser.add_argument("--dry-run", action="store_true", help="build the requests, ask nothing")
    args = parser.parse_args(argv)
    if args.runs < 1:
        parser.error("--runs is 1 or more")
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
        asked = len(cases) * len(ARMS) * args.runs
        print(f"{asked} runs; the system prompt:\n\n{system()}\n")
        for case in cases:
            for arm in ARMS:
                earlier = len(request(case, arm)) - 2
                print(
                    f"--- {case['id']} [{arm}]"
                    + (f" after {earlier} earlier messages" if earlier else "")
                    + f"\n{request(case, arm)[-1]['content']}"
                )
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
        rows = run(cases, talker, args.model, args.runs)
    totals = summary(rows)
    print(shown(rows, totals))
    if args.out:
        report = {
            "kind": args.kind,
            "model": args.model,
            "runs": args.runs,
            "summary": totals,
            "cases": rows,
        }
        args.out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    rates = [totals["without"][want] for want in ("offer", "no_offer")]
    low = any(not scored or good / scored < args.bar for good, scored in rates)
    return 1 if totals["errors"] or low else 0


if __name__ == "__main__":
    sys.exit(main())
