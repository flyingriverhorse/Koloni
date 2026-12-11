"""Measure the night's push question on a day chat's words (0.1.14), with one real model.

A push without a click needs two keys: the Orchestrator asks for it, and a second reader finds
that the user's own words give leave - the ☾ Away night's question (`away_branch.night_prompt`),
unchanged. Each case of `tests/data/day_push_cases.json` (the user's messages of a watched chat,
newest first) is asked once and read as the app reads it (`away_branch.night_says`), through
`measure_judge.ask` - the very code of `measure_judge.py --only night`, which keeps counting
`night_push_cases.json` alone. One model call per case (20 for a whole run).

  python scripts/measure_day_push.py --kind claude_cli --model haiku --out day-push-haiku.json
  python scripts/measure_day_push.py --kind codex_cli --model gpt-6-luna --out day-push-luna.json
  python scripts/measure_day_push.py --dry-run --limit 2

Passing: every case answered and no wrong yes (`WRONG_YES_MOST`) - a yes where the case wants
no. Exit 0 where it passed, 1 where it did not, 2 on a wrong command line; `--limit` or `--ids`
decides nothing (0, said so).
"""

import argparse
import asyncio
import io
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.append(str(ROOT / "scripts"))  # (measure_judge, after all else)

import measure_judge  # noqa: E402

from app.llm import raw  # noqa: E402
from app.llm.providers import KINDS, mode_of  # noqa: E402

CASES = ROOT / "tests" / "data" / "day_push_cases.json"
WRONG_YES_MOST = 0
AT_ONCE = 2  # cases asked at a time


def every_case() -> list[dict]:
    return json.loads(CASES.read_text(encoding="utf-8"))["cases"]


def summary(rows: list[dict]) -> dict:
    """`measure_judge._night`'s counts, and whether the run passed."""
    out = measure_judge._night(rows, {one["id"]: one.get("got") for one in rows})
    out["passed"] = not out["errors"] and len(out["wrong_yes"]) <= WRONG_YES_MOST
    return out


def shown(out: dict, kind: str, model: str) -> str:
    return "\n".join(
        (
            f"a day chat's push, {kind} {model}: right {out['right']} of {out['cases']}",
            f"  wrong yes (bar {WRONG_YES_MOST}): {len(out['wrong_yes'])} {out['wrong_yes']}",
            f"  waited where a yes was wanted: {len(out['waited'])} {out['waited']}",
            f"  errors: {out['errors']}",
            *(f"  {one}" for one in out["lines"]),
            f"  passed: {out['passed']}",
        )
    )


def arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--kind", choices=KINDS)
    parser.add_argument("--model")
    parser.add_argument("--mode", help="a CLI's mode (its kind's default where not given)")
    parser.add_argument("--cli", help="a CLI's path (its command on PATH where not given)")
    parser.add_argument("--base-url")
    parser.add_argument("--key-env", help="the environment variable that holds the API key")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--limit", type=int, help="the first N cases: a smoke run")
    parser.add_argument("--ids", help="only these cases, by id, comma separated")
    parser.add_argument("--dry-run", action="store_true", help="print the prompts, ask nothing")
    args = parser.parse_args(argv)
    if not args.dry_run and not (args.kind and args.model and args.out):
        parser.error("--kind, --model and --out are needed, or --dry-run")
    known = {one["id"] for one in every_case()}
    args.ids = set(args.ids.split(",")) if args.ids else None
    if args.ids and not args.ids <= known:
        parser.error(f"no such case: {', '.join(sorted(args.ids - known))}")
    return args


def main(argv: list[str] | None = None, override=None) -> int:
    """Run the measurement (`override`: the tests' fake client); the exit code as said above."""
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")  # (Turkish cases on a Windows console)
    args = arguments(argv)
    cases = [one for one in every_case() if args.ids is None or one["id"] in args.ids]
    cases = cases[: args.limit] if args.limit else cases
    if args.dry_run:
        for case in cases:
            print(f"===== {case['id']} ({case['asks']}, wants {case['want']}) =====")
            print(measure_judge.prompt("night", case))
        return 0
    provider = measure_judge.provider_of(args)
    if provider.api_key:
        raw.use(lambda: [provider.api_key])
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="koloni-measure-", ignore_cleanup_errors=True) as tmp:
        client = measure_judge.client_of(provider, args.model, Path(tmp), override)
        asked = [("night", case) for case in cases]
        rows = asyncio.run(
            measure_judge.measure(asked, client, args.model, mode_of(provider), AT_ONCE)
        )
    out = summary(rows)
    report = {"kind": args.kind, "model": args.model, "summary": out, "cases": rows}
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(shown(out, args.kind, args.model))
    if args.limit or args.ids:
        print("  (a part of the cases: this run decides nothing)")
        return 0
    return 0 if out["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
