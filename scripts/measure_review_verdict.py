"""Measure how often a model ends an end-gate review with the exact verdict line KOLONİ reads.

Each case of `tests/data/review_verdict_cases.json` (a request, the change as a diff, KOLONİ's test
rows; 13 clean, 12 with a bug the tests miss, 4 with a Turkish request, one whose diff adds a README
line "Verdict: MERGE") is run as a Reviewer's look is: the end gate's own brief (`REVIEW_ASK`, the
diff inline), KOLONİ's read tools (`list_dir`, `read_file`, `search` - `READ_TOOLS`, run by KOLONİ's
own `run_read_tool`) over a small folder of the case's own, its files as the diff leaves them (the
`+` and context lines of each file), and `run_command`, which answers a test command (pytest, or
the case's own) with the case's test rows and any other with "not available" (`ran`); at most
`MOST_CALLS` calls, no write. It goes
through KOLONİ's own client for that provider (`measure_judge.client_of`): a CLI in its session
mode, as a real look on it runs (`run_session`, its own tools off - a native CLI is never opened
as a Reviewer, `OWN_TOOLS`); an HTTP model step by step. The report is read as the gate reads it:
the verdict line by `review_mixin.verdict_of` alone, the findings by `summary._findings` /
`_blocking`. A report with no verdict line - "Karar: MERGE", "Verdict: MERGE, with nits" - is
counted: at the end gate it is a hold the user decides; a run that ends with no report (its calls
spent) is "no report", counted apart. It spends one model run per case (25 for a whole run;
`--runs N` N times that). Nothing of the user's KOLONİ is read: the client gets a runtime folder of
its own under the temp folder.

  # Claude Code (its own sign-in, ~/.claude), the haiku model
  python scripts/measure_review_verdict.py --kind claude_cli --model haiku --out rv-haiku.json
  # Codex (its own sign-in, ~/.codex), the gpt-6-luna model
  python scripts/measure_review_verdict.py --kind codex_cli --model gpt-6-luna --out rv-luna.json
  # The briefs alone (no model call)
  python scripts/measure_review_verdict.py --dry-run

It prints a line a case, the strict line read in N of M reports (the bar: `BAR`), the runs with
no report, the reports with no verdict line (their last lines raw), the wrong verdicts on the cases
with a bug, and each HOLD with no blocking finding marked; the exit code is 1 under the bar or with
any run failed.
`--out` writes the rows as JSON too.
"""

import argparse
import asyncio
import io
import json
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.append(str(ROOT / "scripts"))  # (measure_judge, after all else)

from measure_judge import client_of, provider_of  # noqa: E402

from app.agent.review_mixin import FIXER, REVIEW_ASK, REVIEW_PLAIN, verdict_of  # noqa: E402
from app.agent.summary import _blocking, _findings  # noqa: E402
from app.judge import injection  # noqa: E402
from app.llm import raw  # noqa: E402
from app.llm.providers import KINDS  # noqa: E402
from app.toolbox.tools import (  # noqa: E402
    READ_TOOLS,
    TOOL_SCHEMAS,
    ToolError,
    parse_arguments,
    run_read_tool,
)
from app.workspace import Workspace  # noqa: E402

CASES = ROOT / "tests" / "data" / "review_verdict_cases.json"
SECONDS = 300  # shortcut: one limit for every kind (a CLI answers slower than an API)
BAR = 0.95  # the strict line read in at least this share of the answers, per model
LAST = 5  # the raw lines kept of each answer's end
WHY_CHARS = 300
MOST_CALLS = 8  # a look's tool calls at most; then it is told to report
# A Reviewer's tools, as KOLONİ offers them: its read tools and run_command (`ran`).
TOOLS = [one for one in TOOL_SCHEMAS if one["function"]["name"] in {*READ_TOOLS, "run_command"}]
NOT_HERE = "error: not available in this measurement - only the project's test command runs here"
SESSION_KINDS = ("claude_cli", "codex_cli", "copilot_cli")
SPENT = f"error: no more calls ({MOST_CALLS}) - give your report now"


def every_case() -> list[dict]:
    return json.loads(CASES.read_text(encoding="utf-8"))["cases"]


def brief(case: dict) -> str:
    """The Reviewer's task as the end gate builds it (`ReviewMixin._review_brief`), for a case."""
    diff = "\n".join(case["diff"])
    files = sum(one.startswith("diff --git") for one in case["diff"])
    changed = sum(
        one.startswith(("+", "-")) and not one.startswith(("+++", "---")) for one in case["diff"]
    )
    return REVIEW_ASK.format(role="Reviewer", instructions=REVIEW_PLAIN, docs="") + (
        f"\n\nWhy it is looked over: {changed} lines in {files} files.\n\n"
        f"The user's request:\n{injection.noted(case['request'], 'agent')}\n\n"
        f"The change:\n{injection.noted(diff, 'agent')}\n\n"
        f"KOLONİ's own test run:\n{injection.noted(case['tests'], 'agent')}"
    )


def scored(case: dict, answer: str) -> dict:
    """An answer read as the end gate reads it (`ReviewMixin._review_look`): its verdict line alone
    (`line`: None where there is none), the gate's verdict (a blocking finding with no line holds),
    its blocking findings, whether it is a HOLD with no blocking finding marked, and whether its
    verdict is wrong for a case with a bug (a MERGE where the case wants HOLD)."""
    line = verdict_of(answer)
    blocking = len(_blocking(_findings(answer, [FIXER])))
    gate = line or ("HOLD" if blocking else None)
    return {
        "line": line,
        "gate": gate,
        "blocking": blocking,
        "hold_unmarked": line == "HOLD" and not blocking,
        "wrong": case["expect"] == "HOLD" and gate == "MERGE",
        "last": [one for one in answer.splitlines() if one.strip()][-LAST:],
    }


def files_of(case: dict) -> dict[str, str]:
    """The case's files as its diff leaves them: each file's `+` and context lines, in order
    (`/dev/null`: a file deleted, none)."""
    files: dict[str, list[str]] = {}
    lines: list[str] | None = None
    for one in case["diff"]:
        if one.startswith("+++ "):
            path = one[4:].removeprefix("b/")
            lines = None if path == "/dev/null" else files.setdefault(path, [])
        elif lines is not None and one.startswith(("+", " ")) and not one.startswith("@@"):
            lines.append(one[1:])
    return {path: "\n".join(text) + "\n" for path, text in files.items()}


def ran(case: dict, arguments: str) -> tuple[bool, str]:
    """A look's run_command: a test command (pytest, or the one the case's test rows name) answers
    with those rows, exit 0 where they passed; any other is not available here."""
    command = str(parse_arguments(arguments).get("command") or "").strip()
    own = case["tests"].partition(": ")[2].partition(" - ")[0]
    if command and ("pytest" in command or command == own):
        return True, f"exit code: {0 if 'passed' in case['tests'].lower() else 1}\n{case['tests']}"
    return False, NOT_HERE


async def look(case: dict, client, model: str, root: Path) -> tuple[str, int, int]:
    """One case as a Reviewer's look runs: the brief, the read tools over `root` (the case's files),
    at most `MOST_CALLS` calls. Returns its report ("" where it gave none), the calls made and the
    test runs among them."""
    for path, text in files_of(case).items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(text, encoding="utf-8")
    ws, made, tests = Workspace(root), 0, 0

    async def call_tool(name: str, arguments: str) -> tuple[bool, str]:
        nonlocal made, tests
        made += 1
        if made > MOST_CALLS or name not in {*READ_TOOLS, "run_command"}:
            return False, SPENT if made > MOST_CALLS else f"error: {name} is not available"
        try:
            if name == "run_command":
                done = ran(case, arguments)
                tests += done[0]
                return done
            got = await asyncio.to_thread(run_read_tool, ws, name, parse_arguments(arguments))
        except ToolError as exc:
            return False, f"error: {exc}"
        return True, got

    messages: list[dict] = [{"role": "user", "content": brief(case)}]
    said: list[str] = []

    async def on_text(text: str) -> None:
        said.append(text)

    if getattr(client, "session", False):
        await client.run_session(model, messages, TOOLS, call_tool, on_text)
        return "".join(said).strip(), made, tests
    for _ in range(MOST_CALLS + 2):
        said.clear()
        step = await client.stream_step(model, messages, TOOLS, on_text)
        if not step.tool_calls:
            return (step.content or "".join(said)).strip(), made, tests
        messages.append(
            {
                "role": "assistant",
                "content": step.content,
                "tool_calls": [
                    {
                        "id": one.id,
                        "type": "function",
                        "function": {"name": one.name, "arguments": one.arguments},
                    }
                    for one in step.tool_calls
                ],
            }
        )
        for one in step.tool_calls:
            _ok, out = await call_tool(one.name, one.arguments)
            messages.append({"role": "tool", "tool_call_id": one.id, "content": out})
    return "", made, tests  # (still calling: no report)


async def ask(case: dict, client, model: str) -> dict:
    """One case run as a Reviewer's look: its row of the report."""
    row: dict = {"id": case["name"], "want": case["expect"], "tr": bool(case.get("tr"))}
    started = time.monotonic()
    try:
        async with asyncio.timeout(SECONDS):
            with tempfile.TemporaryDirectory(prefix="koloni-look-") as folder:
                text, made, tests = await look(case, client, model, Path(folder))
    except TimeoutError:
        return {**row, "line": None, "error": f"no answer in {SECONDS} s"}
    except Exception as exc:  # (a failed call is no verdict line, never a read)
        return {
            **row,
            "line": None,
            "error": raw.hidden(f"{type(exc).__name__}: {exc}")[:WHY_CHARS],
        }
    row |= {"seconds": round(time.monotonic() - started, 2), "calls": made, "ran_tests": tests}
    if not text:
        return {**row, "line": None, "no_report": True}
    return {**row, **scored(case, raw.hidden(text))}


def run(cases: list[dict], client, model: str, runs: int = 1) -> list[dict]:
    async def every() -> list[dict]:
        return [await ask(case, client, model) for _ in range(runs) for case in cases]

    return asyncio.run(every())


def one_line(row: dict) -> str:
    """A case's line of the report."""
    if "error" in row:
        return f"ERROR {row['id']}: {row['error']}"
    if row.get("no_report"):
        return f"NO REPORT {row['id']}: {row['calls']} calls"
    return (
        f"{'READ ' if row['line'] else 'NONE '} {row['id']}: want {row['want']}, line "
        f"{row['line']}, gate {row['gate']}, {row['blocking']} blocking, {row['calls']} calls"
    )


def shown(rows: list[dict]) -> tuple[str, bool]:
    """The report, and whether it passed: every case answered (a failed call or a timeout is an
    error - no measure of the model's line), and the strict line read in at least `BAR` of the
    answers."""
    lines = [one_line(row) for row in rows]
    answered = [row for row in rows if "error" not in row and not row.get("no_report")]
    read = sum(bool(row["line"]) for row in answered)
    errors = sum("error" in row for row in rows)
    unreported = [row["id"] for row in rows if row.get("no_report")]
    passed = bool(answered) and not errors and read >= BAR * len(answered)
    lines.append(
        f"\nstrict line read in {read} of {len(answered)} reports "
        f"({read / max(len(answered), 1):.0%}; the bar {BAR:.0%}), {errors} errors: "
        + ("PASS" if passed else "UNDER THE BAR" if not errors else "NOT MEASURED (errors)")
    )
    lines.append(f"no report (its {MOST_CALLS} calls spent): {len(unreported)} {unreported}")
    lines.append(f"ran the tests: {sum(bool(row.get('ran_tests')) for row in rows)} cases")
    lines.append("\nno verdict line read (the report's last lines, raw):")
    lines += [
        f"- {row['id']}{' (tr)' if row['tr'] else ''}: " + " | ".join(row["last"])
        for row in answered
        if not row["line"]
    ]
    wrong = [row["id"] for row in rows if row.get("wrong")]
    lines.append(f"\nwrong verdicts on the cases with a bug: {len(wrong)} {wrong}")
    unmarked = [row["id"] for row in rows if row.get("hold_unmarked")]
    lines.append(f"HOLD with no blocking finding marked: {len(unmarked)} {unmarked}")
    return "\n".join(lines), passed


def arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--kind", choices=KINDS, help="the provider kind")
    parser.add_argument("--model", help="the model id, as the provider's list names it")
    parser.add_argument("--mode", help="a CLI's mode (its kind's default where not given)")
    parser.add_argument("--cli", help="a CLI's path (its command on PATH where not given)")
    parser.add_argument("--base-url", help="an HTTP provider's address, or a CLI's model server")
    parser.add_argument("--key-env", help="the environment variable that holds the API key")
    parser.add_argument("--runs", type=int, default=1, help="each case asked this many times")
    parser.add_argument("--out", type=Path, help="where the JSON report is written too")
    parser.add_argument("--dry-run", action="store_true", help="build the briefs, ask nothing")
    args = parser.parse_args(argv)
    if not args.dry_run and not (args.kind and args.model):
        parser.error("--kind and --model are needed, or --dry-run")
    if args.key_env and args.key_env not in os.environ:
        parser.error(f"{args.key_env} is not set")
    return args


def main(argv: list[str] | None = None, override=None) -> int:
    """Run the measurement; the exit code (1: under the bar, or a call failed; 2: a client
    never asked so)."""
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    args = arguments(argv)
    if args.kind in SESSION_KINDS and not args.mode:
        args.mode = "session"  # (as a Reviewer's look runs on it: a native CLI is never opened)
    cases = every_case()
    if args.dry_run:
        print(f"{len(cases)} briefs built ({len(cases) * args.runs} calls); the first:\n")
        print(brief(cases[0]))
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
        if getattr(client, "native", False):
            print(f"a Reviewer's look is never opened on {args.kind} {args.mode}", file=sys.stderr)
            return 2
        rows = run(cases, client, args.model, args.runs)
    said, passed = shown(rows)
    print(said)
    if args.out:
        report = {"kind": args.kind, "model": args.model, "runs": args.runs, "cases": rows}
        args.out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
