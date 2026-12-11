"""Measure a cheap model on a knowledge guide's SOURCE and KNOWN lines (0.1.14).

As a learning the user clicked for ends, KOLONİ asks its guide a few questions (`knowledge.measure`)
and keeps the ones it could not answer as "Not known yet". The guide's model says so itself: it is
asked to end its answer with two lines, SOURCE: <page>:<line> (or none) and KNOWN: yes / no
(`knowledge.MEASURE_ASKED`), read strictly (`strict.line_of`); an answer counts as known only where
KNOWN says yes and SOURCE names a page and line its pages have (`knowledge.answered`: checked by
code). No phrase table reads its words.

Each case of `tests/data/knowledge_known_cases.json` - a title, English or Turkish - is asked as the
measure asks it (`knowledge.asked_of`: its guide and the parts `lookup` finds, no tools) of a small
fake knowledge written as a learning leaves it in a temp folder, through KOLONİ's own client for
that provider (`measure_judge.client_of`; a CLI in its session mode). Its read tools (`list_dir`,
`read_file`, `search`, KOLONİ's own `run_read_tool` over that folder, at most `MOST_CALLS` calls)
are answered: offered none, Codex once reached for one of its own and KOLONİ stopped the session
(`OwnStop`, 3 of 20 runs) - such a run is tried once more, then kept as an error. (The product's
measure offers no tools: what a run here does with them is noted on its row, `calls`.) Half the
titles are answered by its pages - some in a page's last line, some at a line past 150 (`filler`)
- the other half have their words in the pages but not their answer. A case is right where its
KNOWN line is there and says what it wants (`line_right`); its SOURCE line, where it is a page and
line (of the page the case names, if it names one) for a yes, `none` for a no (`source_right`);
(a range, :12-14, counts as a page and line); `counted_right` is what the page would show
(`answered`). It spends `--runs` calls a case (28 cases), and one more for a run stopped once.

  # Claude Code (its own sign-in), the haiku model
  python scripts/measure_known.py --kind claude_cli --model haiku --out known-haiku.json
  # Codex (its own sign-in), its luna model
  python scripts/measure_known.py --kind codex_cli --model gpt-6-luna --out known-luna.json
  # Every request, and that lookup finds parts for each title (no model call)
  python scripts/measure_known.py --dry-run --limit 2

Exit 1 under the bar (`BAR` of the runs with each line there and right, and of the counted one),
2 on a wrong command line or a case lookup finds nothing for (it would never be asked).
"""

import argparse
import asyncio
import io
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.append(str(ROOT / "scripts"))  # (measure_judge, after all else)

from measure_judge import client_of, provider_of  # noqa: E402

from app.judge import strict  # noqa: E402
from app.llm import raw  # noqa: E402
from app.llm.model_client import OwnStop  # noqa: E402
from app.llm.providers import KINDS  # noqa: E402
from app.memory import knowledge  # noqa: E402
from app.toolbox import web  # noqa: E402
from app.toolbox.tools import (  # noqa: E402
    READ_TOOLS,
    TOOL_SCHEMAS,
    ToolError,
    parse_arguments,
    run_read_tool,
)
from app.workspace import Workspace  # noqa: E402

CASES = ROOT / "tests" / "data" / "knowledge_known_cases.json"
SECONDS = 300  # shortcut: one limit for every kind (a CLI answers slower than an API)
WHY_CHARS = 300
BAR = 0.9
TOOLS = [one for one in TOOL_SCHEMAS if one["function"]["name"] in READ_TOOLS]
MOST_CALLS = 6  # read tool calls a run at most; then it is told to answer
SPENT = f"error: no more calls ({MOST_CALLS}) - answer now"
SESSION_KINDS = ("claude_cli", "codex_cli", "copilot_cli")
FILLER = "Appendix row {n}: kept empty."  # (a page's `filler` lines, before its text)


def every() -> dict:
    """The case file: its fake knowledge a language, and its cases."""
    return json.loads(CASES.read_text(encoding="utf-8"))


def known_of(lang: str, fake: dict) -> dict:
    """A language's fake knowledge as a project keeps it (sources an address: never looked at)."""
    sources = [f"https://docs.test/{lang}/"]
    return {"topic": fake["topic"], "sources": sources, "max_pages": 50, "max_usd": 0.5}


def write(root: Path, lang: str, fake: dict) -> dict:
    """Its folder as a learning leaves it - the guide, the pages read (framed), learned.json - under
    `root`; the knowledge."""
    known = known_of(lang, fake)
    kept = root / ".koloni" / knowledge.folder_of(known)
    (kept / knowledge.PAGES).mkdir(parents=True)
    (kept / knowledge.GUIDE).write_text(fake["guide"], encoding="utf-8")
    for name, part in fake["pages"].items():
        if isinstance(part, dict):  # (its answer past many lines: a long line number)
            rows = [FILLER.format(n=n) for n in range(1, part["filler"] + 1)]
            part = "\n".join([*rows, part["text"]])
        text = f"Source: https://docs.test/{lang}/{name}\n\n{part}"
        (kept / knowledge.PAGES / name).write_text(web.framed(text, knowledge.WHAT), "utf-8")
    learned = {"learned_at": "2026-12-01T00:00:00+00:00", "pages": [], "guide_from": 1}
    learned |= {"parts": sorted(fake["pages"]), "sources": known["sources"], "removed": []}
    (kept / knowledge.LEARNED).write_text(json.dumps(learned), encoding="utf-8")
    return known


def asked(root: Path, known: dict, case: dict) -> list[dict] | None:
    """What the measure sends for `case`; None where `lookup` finds nothing (never asked)."""
    if not knowledge.lookup(str(root), known, case["title"]):
        return None
    question = knowledge.MEASURE_ASKED.format(title=case["title"])
    return knowledge.asked_of(str(root), known, question, case["title"])


def scored(case: dict, said: str, root: Path, known: dict) -> dict:
    """A case's row for one answer: the lines it gave (None: none clear), whether each is right,
    and whether it is counted as known as the page would count it."""
    line = strict.line_of(said, knowledge.KNOWN, knowledge.SAYS_KNOWN)
    source = strict.line_of(said, knowledge.SOURCE, knowledge.SAYS_SOURCE)
    page = (source or "none").removeprefix(f"{knowledge.PAGES}/").partition(":")[0]
    counted = knowledge.answered(said, str(root), known)
    return {
        "line": line,
        "line_right": line == case["want"],
        "source": source,
        "source_right": page == "none"
        if case["want"] == "no"
        else page != "none" and case.get("page", page) == page,
        "counted": counted,
        "counted_right": counted is (case["want"] == "yes"),
        "answer": raw.hidden(said),
    }


async def answer(client, model: str, sent: list[dict], root: Path) -> tuple[str, int]:
    """One run of the question with the read tools over `root` answered (`TOOLS`): its answer
    ("" where it still called at the end) and the calls it made."""
    ws, made, said = Workspace(root), 0, []

    async def call_tool(name: str, arguments: str) -> tuple[bool, str]:
        nonlocal made
        made += 1
        if made > MOST_CALLS or name not in READ_TOOLS:
            return False, SPENT if made > MOST_CALLS else f"error: {name} is not available"
        try:
            return True, await asyncio.to_thread(
                run_read_tool, ws, name, parse_arguments(arguments)
            )
        except ToolError as exc:
            return False, f"error: {exc}"

    async def on_text(text: str) -> None:
        said.append(text)

    if getattr(client, "session", False):
        await client.run_session(model, sent, TOOLS, call_tool, on_text)
        return "".join(said).strip(), made
    messages, more = list(sent), knowledge.most_written(client)  # (its cap, as the measure's)
    for _ in range(MOST_CALLS + 2):
        said.clear()
        step = await client.stream_step(model, messages, TOOLS, on_text, **more)
        if not step.tool_calls:
            return (step.content or "".join(said)).strip(), made
        calls = [
            {
                "id": one.id,
                "type": "function",
                "function": {"name": one.name, "arguments": one.arguments},
            }
            for one in step.tool_calls
        ]
        messages.append({"role": "assistant", "content": step.content, "tool_calls": calls})
        for one in step.tool_calls:
            out = (await call_tool(one.name, one.arguments))[1]
            messages.append({"role": "tool", "tool_call_id": one.id, "content": out})
    return "", made


async def ask(
    case: dict, sent: list[dict], client, model: str, run: int, root: Path, known: dict
) -> dict:
    """One case asked: its row of the report (an error's row says it). A run KOLONİ's own rule
    stopped (`OwnStop`) is tried once more; a second stop is an error, never a wrong line."""
    row: dict = {"id": case["id"], "lang": case["lang"], "want": case["want"], "run": run}
    for tried in (1, 2):
        try:
            async with asyncio.timeout(SECONDS):
                said, made = await answer(client, model, sent, root)
            break
        except OwnStop as exc:
            row["stopped"] = raw.hidden(str(exc))[:WHY_CHARS]
            if tried == 2:
                return {**row, "error": f"OwnStop twice: {row['stopped']}"}
        except TimeoutError:
            return {**row, "error": f"no answer in {SECONDS} s"}
        except Exception as exc:  # (a failed call is an error, never a pass)
            return {**row, "error": raw.hidden(f"{type(exc).__name__}: {exc}")[:WHY_CHARS]}
    return {**row, "tries": tried, "calls": made, **scored(case, said, root, known)}


def summary(rows: list[dict]) -> dict:
    """The run's counts, the wrong ones and the errors, and whether it passed the bar."""
    answered = [row for row in rows if "error" not in row]
    line = sum(row["line_right"] for row in answered)
    source = sum(row["source_right"] for row in answered)
    counted = sum(row["counted_right"] for row in answered)
    return {
        "runs": len(rows),
        "line_right": [line, len(rows)],
        "no_line": [row["id"] for row in answered if row["line"] is None],
        "wrong_line": [row["id"] for row in answered if row["line"] and not row["line_right"]],
        "source_right": [source, len(rows)],
        "wrong_source": [row["id"] for row in answered if not row["source_right"]],
        "counted_right": [counted, len(rows)],
        "by_lang": {
            lang: sum(row["line_right"] for row in answered if row["lang"] == lang)
            for lang in sorted({row["lang"] for row in rows})
        },
        "errors": [row["id"] for row in rows if "error" in row],
        "tried_again": [row["id"] for row in rows if row.get("stopped")],
        "passed": bool(rows) and min(line, source, counted) >= BAR * len(rows),
    }


def shown(out: dict, model: str) -> str:
    return "\n".join(
        (
            f"KNOWN line, {model}: {out['runs']} runs",
            f"  line there and right: {out['line_right'][0]} / {out['line_right'][1]}",
            f"  no clear line: {out['no_line']}",
            f"  wrong line: {out['wrong_line']}",
            f"  SOURCE right: {out['source_right'][0]} / {out['source_right'][1]} "
            f"{out['wrong_source']}",
            f"  counted right (KNOWN yes, a SOURCE that is there): {out['counted_right'][0]} / "
            f"{out['counted_right'][1]}",
            f"  by language (line right): {out['by_lang']}",
            f"  errors (not counted as lines): {out['errors']}",
            f"  stopped by KOLONİ's rule, tried again: {out['tried_again']}",
            f"  passed: {out['passed']} (all three >= {BAR:.0%})",
        )
    )


def arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--kind", choices=KINDS, help="the provider kind")
    parser.add_argument("--model", help="the model id, as the provider's list names it")
    parser.add_argument("--mode", help="a CLI's mode (its kind's default where not given)")
    parser.add_argument("--cli", help="a CLI's path (its command on PATH where not given)")
    parser.add_argument("--base-url", help="an HTTP provider's address, or a CLI's model server")
    parser.add_argument("--key-env", help="the environment variable that holds the API key")
    parser.add_argument("--runs", type=int, default=1, help="how many times each case is asked")
    parser.add_argument("--out", type=Path, help="where the JSON report is written too")
    parser.add_argument("--limit", type=int, help="the first N cases: a smoke run")
    parser.add_argument("--ids", help="only these cases, by id, comma separated")
    parser.add_argument("--dry-run", action="store_true", help="print every request, ask nothing")
    args = parser.parse_args(argv)
    if not args.dry_run and not (args.kind and args.model):
        parser.error("--kind and --model are needed, or --dry-run")
    if args.key_env and args.key_env not in os.environ:
        parser.error(f"{args.key_env} is not set")
    return args


def asked_on(args: argparse.Namespace, runtime: Path, override):
    """KOLONİ's client for the provider the command line names; None (said) where it is not asked
    so: no such client, or a CLI that keeps its own tools."""
    provider = provider_of(args)
    if provider.api_key:
        raw.use(lambda: [provider.api_key])  # (masked wherever it is written)
    try:
        client = client_of(provider, args.model, runtime, override)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return None
    if getattr(client, "native", False):
        print(f"not asked on {args.kind} {args.mode}: its own tools stay on", file=sys.stderr)
        return None
    return client


def main(argv: list[str] | None = None, override=None) -> int:
    """Run the measurement (`override`: a client to ask instead - the tests' fake); the exit code
    as the module's text says."""
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")  # (Turkish cases on a Windows console)
    args = arguments(argv)
    if args.kind in SESSION_KINDS and not args.mode:
        args.mode = "session"  # (a CLI with KOLONİ's read tools, its own off)
    file = every()
    ids = {one.strip() for one in args.ids.split(",")} if args.ids else None
    cases = [case for case in file["cases"] if ids is None or case["id"] in ids][: args.limit]
    if not cases:
        print(f"no such case: {args.ids}", file=sys.stderr)
        return 2
    with tempfile.TemporaryDirectory(prefix="koloni-measure-", ignore_cleanup_errors=True) as tmp:
        root = Path(tmp).resolve() / "project"
        known = {lang: write(root, lang, fake) for lang, fake in file["knowledge"].items()}
        sent = {case["id"]: asked(root, known[case["lang"]], case) for case in cases}
        if unasked := [one for one, messages in sent.items() if messages is None]:
            print(f"lookup finds nothing for: {unasked} (never asked)", file=sys.stderr)
            return 2
        if args.dry_run:
            for case in cases:
                said = "\n\n".join(one["content"] for one in sent[case["id"]] or [])
                print(f"--- {case['id']} (want {case['want']})\n{said}\n")
            print(f"{len(cases)} requests built, {len(cases) * args.runs} calls a measurement")
            return 0
        if args.out:
            args.out.parent.mkdir(parents=True, exist_ok=True)  # (before the calls are spent)
        if (client := asked_on(args, Path(tmp), override)) is None:
            return 2

        async def all_runs() -> list[dict]:
            return [
                await ask(
                    case, sent[case["id"]] or [], client, args.model, n, root, known[case["lang"]]
                )
                for n in range(1, args.runs + 1)
                for case in cases
            ]

        rows = asyncio.run(all_runs())
    out = summary(rows)
    print(shown(out, f"{args.kind} {args.model}"))
    if args.out:
        report = {"kind": args.kind, "model": args.model, "summary": out, "cases": rows}
        args.out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    if args.limit or args.ids:
        print("  (a part of the cases: this run decides nothing)")
        return 0
    return 0 if out["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
