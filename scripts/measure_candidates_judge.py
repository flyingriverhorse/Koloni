"""Measure the candidates' blind judge with one real model.

Each case of `tests/data/candidates_judge_cases.json` is asked of the model once, with the request
KOLONİ builds (`candidates_judge.brief`, the case's index as its seed; `--reverse` the same order
backwards, as the second reading is asked), through KOLONİ's own client for that provider
(`measure_judge.client_of`, `ask_once`), and read with KOLONİ's own reader
(`candidates_judge.read`). A case passes where the answer is read and its best is the case's: the
one highest score on the expected candidate, or - for a case whose best is null - its level
candidates within `LEVEL` points of each other and none above them. It spends one model call per
case (14 for a whole run; `--limit N` the first N, `--ids a,b` those alone). Nothing of the user's
KOLONİ is read: the client gets a runtime folder of its own under the temp folder.

  # Claude Code (its own sign-in, ~/.claude), the haiku model
  python scripts/measure_candidates_judge.py --kind claude_cli --model haiku --out cj-haiku.json
  # Codex (its own sign-in, ~/.codex), the gpt-6-luna model, the order reversed
  python scripts/measure_candidates_judge.py --kind codex_cli --model gpt-6-luna --reverse
  # The requests alone (no model call)
  python scripts/measure_candidates_judge.py --dry-run

It prints a line a case - PASS, FAIL with the scores, or ERROR (a failed call or an answer that is
not read: never a pass) - the totals, and how many answers were the object alone, wrapped in
words (not read) or unreadable; `--out` writes them as JSON too, each with its raw answer.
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

from app.llm import raw  # noqa: E402
from app.llm.providers import KINDS, ask_once  # noqa: E402
from app.teams import candidates_judge  # noqa: E402

CASES = ROOT / "tests" / "data" / "candidates_judge_cases.json"
SECONDS = 300  # shortcut: one limit for every kind (a CLI answers slower than an API)
WHY_CHARS = 300
LEVEL = 10  # points apart at most for two the case holds level


def every_case() -> list[dict]:
    return json.loads(CASES.read_text(encoding="utf-8"))["cases"]


def asked(case: dict, seed: int, reverse: bool) -> tuple[str, dict[str, str]]:
    """The request KOLONİ builds for the case, and which candidate each letter is."""
    shown = [
        candidates_judge.Shown(
            one["who"], [tuple(f) for f in one["files"]], one["evidence"], one.get("plan")
        )
        for one in case["shown"]
    ]
    return candidates_judge.brief(case["request"], shown, seed=seed, reverse=reverse)


def check(case: dict, scores: dict[str, int]) -> bool:
    """Whether the scores pick the case's best (`expect`)."""
    expect, top = case["expect"], max(scores.values())
    if expect["best"] is not None:
        return [who for who, score in scores.items() if score == top] == [expect["best"]]
    level = [scores[who] for who in expect["level"]]
    others = [score for who, score in scores.items() if who not in expect["level"]]
    return max(level) - min(level) <= LEVEL and all(score < min(level) for score in others)


async def ask(case: dict, seed: int, client, model: str, reverse: bool) -> dict:
    """One case asked as KOLONİ would ask it: its row of the report."""
    row: dict = {"id": case["name"], "pass": False, "want": case["expect"]["best"]}
    said, letters = asked(case, seed, reverse)
    started = time.monotonic()
    try:
        async with asyncio.timeout(SECONDS):
            text, _result = await ask_once(client, model, [{"role": "user", "content": said}])
    except TimeoutError:
        return {**row, "error": f"no answer in {SECONDS} s"}
    except Exception as exc:  # (a failed call is an error, never a pass)
        return {**row, "error": raw.hidden(f"{type(exc).__name__}: {exc}")[:WHY_CHARS]}
    row |= {
        "seconds": round(time.monotonic() - started, 2),
        "answer": raw.hidden(text),
        "shape": shape(text),
    }
    got = candidates_judge.read(text, letters)
    if got is None:
        return {**row, "error": "an answer that is not read: " + raw.hidden(text)[:WHY_CHARS]}
    return {**row, "pass": check(case, got.scores), "scores": got.scores, "why": got.why}


def shape(answer: str) -> str:
    """How the answer came: "whole" (the object alone, as `read` takes it), "wrapped" (an object
    with words around it, which `read` turns away) or "unreadable"."""
    if candidates_judge.WHOLE.fullmatch(answer):
        return "whole"
    try:
        json.loads(answer[answer.find("{") : answer.rfind("}") + 1])
    except ValueError:
        return "unreadable"
    return "wrapped"


def run(cases: list[dict], client, model: str, reverse: bool) -> list[dict]:
    async def every() -> list[dict]:
        return [await ask(case, seed, client, model, reverse) for seed, case in cases]

    return asyncio.run(every())


def shown(rows: list[dict]) -> str:
    lines = []
    for row in rows:
        if "error" in row:
            lines.append(f"ERROR {row['id']}: {row['error']}")
        else:
            mark = "PASS " if row["pass"] else "FAIL "
            lines.append(f"{mark} {row['id']}: want {row['want'] or 'level'}, got {row['scores']}")
    errors, passed = sum("error" in row for row in rows), sum(row["pass"] for row in rows)
    lines.append(
        f"\n{passed} / {len(rows)} passed, {len(rows) - passed - errors} failed, {errors} errors"
    )
    shapes = [row.get("shape") for row in rows]
    lines.append(
        "answers: "
        + ", ".join(f"{shapes.count(one)} {one}" for one in ("whole", "wrapped", "unreadable"))
        + f", {shapes.count(None)} with no answer"
    )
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
    parser.add_argument("--reverse", action="store_true", help="each order backwards")
    parser.add_argument("--limit", type=int, help="the first N cases: a smoke run")
    parser.add_argument("--ids", help="only these cases, by name, comma separated")
    parser.add_argument("--dry-run", action="store_true", help="build the requests, ask nothing")
    args = parser.parse_args(argv)
    if not args.dry_run and not (args.kind and args.model):
        parser.error("--kind and --model are needed, or --dry-run")
    if args.key_env and args.key_env not in os.environ:
        parser.error(f"{args.key_env} is not set")
    return args


def main(argv: list[str] | None = None, override=None) -> int:
    """Run the measurement; the exit code (2: no such case, or a client never asked so)."""
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    args = arguments(argv)
    ids = {one.strip() for one in args.ids.split(",")} if args.ids else None
    cases = [
        (seed, case) for seed, case in enumerate(every_case()) if ids is None or case["name"] in ids
    ][: args.limit]
    if not cases:
        print(f"no such case: {args.ids}", file=sys.stderr)
        return 2
    if args.dry_run:
        built = [asked(case, seed, args.reverse)[0] for seed, case in cases]
        print(f"{len(built)} requests built; the first:\n\n{built[0]}")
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
        rows = run(cases, client, args.model, args.reverse)
    print(shown(rows))
    if args.out:
        report = {"kind": args.kind, "model": args.model, "reverse": args.reverse, "cases": rows}
        args.out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
