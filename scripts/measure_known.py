"""Measure a cheap model on a knowledge guide's KNOWN line (0.1.14).

As a learning the user clicked for ends, KOLONİ asks its guide a few questions (`knowledge.measure`)
and keeps the ones it could not answer as "Not known yet". The guide's model says so itself: it is
asked to end its answer with one line, KNOWN: yes or KNOWN: no (`knowledge.MEASURE_ASKED`), read
strictly (`strict.line_of`); an answer counts as known only where that line says yes and it names a
page and line (`knowledge.answered`). No phrase table reads its words.

Each case of `tests/data/knowledge_known_cases.json` - a title, English or Turkish - is asked as the
measure asks it (`knowledge.asked_of`: its guide and the parts `lookup` finds, no tools) of a small
fake knowledge written as a learning leaves it in a temp folder, through KOLONİ's own client for
that provider (`measure_judge.client_of`, `ask_once`). Half the titles are answered by its pages;
the other half have their words in the pages but not their answer. A case is right where its line is
there and says what the case wants (`line_right`); `counted_right` is what the page would show
(`answered`, with the page and line). It spends `--runs` calls a case (20 cases).

  # Claude Code (its own sign-in), the haiku model
  python scripts/measure_known.py --kind claude_cli --model haiku --out known-haiku.json
  # Codex (its own sign-in), its luna model
  python scripts/measure_known.py --kind codex_cli --model gpt-6-luna --out known-luna.json
  # Every request, and that lookup finds parts for each title (no model call)
  python scripts/measure_known.py --dry-run --limit 2

Exit 1 under the bar (`BAR` of the runs with the line there and right, and of the counted reading),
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
from app.llm.providers import KINDS, ask_once  # noqa: E402
from app.memory import knowledge  # noqa: E402
from app.toolbox import web  # noqa: E402

CASES = ROOT / "tests" / "data" / "knowledge_known_cases.json"
SECONDS = 300  # shortcut: one limit for every kind (a CLI answers slower than an API)
WHY_CHARS = 300
BAR = 0.9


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


def scored(case: dict, said: str) -> dict:
    """A case's row for one answer: the line it gave (None: none clear) and whether it is right."""
    line = strict.line_of(said, knowledge.KNOWN, knowledge.SAYS_KNOWN)
    counted = knowledge.answered(said)
    return {
        "line": line,
        "line_right": line == case["want"],
        "counted": counted,
        "counted_right": counted is (case["want"] == "yes"),
        "answer": raw.hidden(said),
    }


async def ask(case: dict, sent: list[dict], client, model: str, run: int) -> dict:
    """One case asked once: its row of the report (an error's row says it)."""
    row = {"id": case["id"], "lang": case["lang"], "want": case["want"], "run": run}
    try:
        async with asyncio.timeout(SECONDS):
            # (as the measure asks: its answer capped where the client takes a cap)
            said, _result = await ask_once(client, model, sent, **knowledge.most_written(client))
    except TimeoutError:
        return {**row, "error": f"no answer in {SECONDS} s"}
    except Exception as exc:  # (a failed call is an error, never a pass)
        return {**row, "error": raw.hidden(f"{type(exc).__name__}: {exc}")[:WHY_CHARS]}
    return {**row, **scored(case, said)}


def summary(rows: list[dict]) -> dict:
    """The run's counts, the wrong ones and the errors, and whether it passed the bar."""
    answered = [row for row in rows if "error" not in row]
    line = sum(row["line_right"] for row in answered)
    counted = sum(row["counted_right"] for row in answered)
    return {
        "runs": len(rows),
        "line_right": [line, len(rows)],
        "no_line": [row["id"] for row in answered if row["line"] is None],
        "wrong_line": [row["id"] for row in answered if row["line"] and not row["line_right"]],
        "counted_right": [counted, len(rows)],
        "by_lang": {
            lang: sum(row["line_right"] for row in answered if row["lang"] == lang)
            for lang in sorted({row["lang"] for row in rows})
        },
        "errors": [row["id"] for row in rows if "error" in row],
        "passed": bool(rows) and min(line, counted) >= BAR * len(rows),
    }


def shown(out: dict, model: str) -> str:
    return "\n".join(
        (
            f"KNOWN line, {model}: {out['runs']} runs",
            f"  line there and right: {out['line_right'][0]} / {out['line_right'][1]}",
            f"  no clear line: {out['no_line']}",
            f"  wrong line: {out['wrong_line']}",
            f"  counted right (line and page): {out['counted_right'][0]} / "
            f"{out['counted_right'][1]}",
            f"  by language (line right): {out['by_lang']}",
            f"  errors: {out['errors']}",
            f"  passed: {out['passed']} (both >= {BAR:.0%})",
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


def main(argv: list[str] | None = None, override=None) -> int:
    """Run the measurement (`override`: a client to ask instead - the tests' fake); the exit code
    as the module's text says."""
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")  # (Turkish cases on a Windows console)
    args = arguments(argv)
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
        provider = provider_of(args)
        if provider.api_key:
            raw.use(lambda: [provider.api_key])  # (masked wherever it is written)
        try:
            client = client_of(provider, args.model, Path(tmp), override)
        except ValueError as exc:
            print(exc, file=sys.stderr)
            return 2

        async def all_runs() -> list[dict]:
            return [
                await ask(case, sent[case["id"]] or [], client, args.model, n)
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
