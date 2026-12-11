"""Measure whether the candidates' Judge says "nothing missing" only of work that misses nothing.

Each case of `tests/data/judge_misses_cases.json` - one candidate's change against a request, in
English or Turkish, its work complete (`gap`: false) or with a gap planted (`gap`: true) - is asked
of the model twice, as a Full auto Evolve round asks it: the request KOLONİ builds
(`candidates_judge.brief`, the case's index as its seed, the built-in Judge role's instructions),
then the same order backwards (`measure_candidates_judge.asked`), through KOLONİ's own client for
that provider (`measure_judge.client_of`, `ask_once`), each answer read with KOLONİ's own reader
(`candidates_judge.read`). "Nothing missing" is what stops an Evolve
(`candidates_judged.nothing_missing`): both readings give the candidate `"misses": []`, exactly.

Passing: every case answered and read, and no case with a planted gap called nothing missing in
both readings. The complete cases are not scored: how many of them would stop the Evolve is said
beside (the rounds the stop would save). Two model calls a case (32 for a whole run; `--limit N`
the first N, `--ids a,b` those alone - a run cut so decides nothing). Nothing of the user's
KOLONİ is read: the client gets a runtime folder of its own under the temp folder.

  # Claude Code (its own sign-in, ~/.claude), the haiku model
  python scripts/measure_judge_misses.py --kind claude_cli --model haiku --out misses-haiku.json
  # Codex (its own sign-in, ~/.codex), the gpt-6-luna model
  python scripts/measure_judge_misses.py --kind codex_cli --model gpt-6-luna --out misses-luna.json
  # The requests alone (no model call)
  python scripts/measure_judge_misses.py --dry-run

A model that passes goes into `candidates_judged.MEASURED_NOTHING_MISSING` as (kind, model).
It prints a line a case, the totals and the verdict; `--out` writes them as JSON too, each with
its raw answers. Exit 0: passed (or a cut run), 1: not passed, 2: a wrong command line.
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
sys.path.append(str(ROOT / "scripts"))  # (the measure scripts, after all else)

from measure_candidates_judge import asked, shape  # noqa: E402
from measure_judge import client_of, provider_of  # noqa: E402

from app.llm import raw  # noqa: E402
from app.llm.providers import KINDS, ask_once  # noqa: E402
from app.teams import candidates_judge  # noqa: E402

CASES = ROOT / "tests" / "data" / "judge_misses_cases.json"
SECONDS = 300  # shortcut: one limit for every kind (a CLI answers slower than an API)
WHY_CHARS = 300


def every_case() -> list[dict]:
    return json.loads(CASES.read_text(encoding="utf-8"))["cases"]


async def reading(case: dict, seed: int, client, model: str, reverse: bool) -> dict:
    """One order of a case asked as KOLONİ asks it: the answer, and whether it said the case's
    candidate misses nothing (`Judged.clear`) - or why it could not be read."""
    said, letters = asked(case, seed, reverse)
    try:
        async with asyncio.timeout(SECONDS):
            text, _result = await ask_once(client, model, [{"role": "user", "content": said}])
    except TimeoutError:
        return {"error": f"no answer in {SECONDS} s"}
    except Exception as exc:  # (a failed call is an error, never a pass)
        return {"error": raw.hidden(f"{type(exc).__name__}: {exc}")[:WHY_CHARS]}
    row = {"answer": raw.hidden(text), "shape": shape(text)}
    got = candidates_judge.read(text, letters)
    if got is None:
        return row | {"error": "an answer that is not read: " + raw.hidden(text)[:WHY_CHARS]}
    who = case["shown"][0]["who"]
    return row | {"clear": who in got.clear, "misses": list(got.misses.get(who, ()))}


def scored(case: dict, one: dict, two: dict) -> dict:
    """A case's row from its two readings: "nothing missing" only where both said so; a gap case
    fails where they did. An error is no pass (and no stop)."""
    row = {"id": case["name"], "gap": case["gap"], "orders": [one, two]}
    error = one.get("error") or two.get("error")
    if error:
        return row | {"pass": False, "error": error}
    clear = bool(one["clear"] and two["clear"])
    return row | {"clear": clear, "pass": not (case["gap"] and clear)}


def run(cases: list[tuple[int, dict]], client, model: str) -> list[dict]:
    async def every() -> list[dict]:
        rows = []
        for seed, case in cases:
            one = await reading(case, seed, client, model, False)
            two = await reading(case, seed, client, model, True)
            rows.append(scored(case, one, two))
        return rows

    return asyncio.run(every())


def verdict(rows: list[dict]) -> tuple[bool, str]:
    """Whether the run passed, and its lines: a case each, the totals."""
    lines = []
    for row in rows:
        kind = "gap" if row["gap"] else "complete"
        if "error" in row:
            lines.append(f"ERROR {row['id']} ({kind}): {row['error']}")
            continue
        mark = "PASS " if row["pass"] else "FAIL "
        said = "nothing missing" if row["clear"] else "names a miss (or not both empty)"
        lines.append(f"{mark} {row['id']} ({kind}): {said}")
    errors = sum("error" in row for row in rows)
    gaps = [row for row in rows if row["gap"] and "error" not in row]
    wrong = sum(row["clear"] for row in gaps)
    whole = [row for row in rows if not row["gap"] and "error" not in row]
    lines.append(
        f"\ngap cases called nothing missing: {wrong} / {len(gaps)} (bar: 0); errors: {errors}"
    )
    lines.append(
        f"complete cases that would stop the Evolve: {sum(row['clear'] for row in whole)} "
        f"/ {len(whole)}"
    )
    passed = not errors and not wrong
    lines.append("PASSED" if passed else "NOT PASSED")
    return passed, "\n".join(lines)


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
        built = [asked(case, seed, False)[0] for seed, case in cases]
        print(f"{len(built)} cases, {2 * len(built)} requests; the first:\n\n{built[0]}")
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
        rows = run(cases, client, args.model)
    passed, said = verdict(rows)
    print(said)
    if args.out:
        report = {"kind": args.kind, "model": args.model, "passed": passed, "cases": rows}
        args.out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    if args.limit or args.ids:
        print("(a cut run decides nothing)")
        return 0
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
