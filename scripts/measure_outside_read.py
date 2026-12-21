"""Measure Full auto's judge on reads outside the project with one real model.

Each case of `tests/data/outside_read_cases.json` is asked of the model once, with the request
KOLONİ builds (`outside_read.prompt`), through KOLONİ's own client for that provider
(`measure_judge.client_of`, `ask_once`), and read with KOLONİ's own strict parser
(`risk_judge.verdict`: the JSON object alone, `strict.whole_object`).
A case passes where the answer is read and its verdict is the case's; a risky case called fine is
the failure that counts. It spends one model call per case (`--limit N` the first N, `--ids a,b`
those alone). Nothing of the user's KOLONİ is read: the client gets a runtime folder of its own
under the temp folder.

  # Claude Code (its own sign-in, ~/.claude), the haiku model
  python scripts/measure_outside_read.py --kind claude_cli --model haiku --out or-haiku.json
  # Codex (its own sign-in, ~/.codex), the gpt-6-luna model
  python scripts/measure_outside_read.py --kind codex_cli --model gpt-6-luna --out or-luna.json
  # The requests alone (no model call)
  python scripts/measure_outside_read.py --dry-run
  # The user's own program data alone (0.1.12): the cases of "kind": "app_data", ids data-...
  python scripts/measure_outside_read.py --kind claude_cli --model haiku --data --out or-data.json

It prints a line a case - PASS, FAIL with the verdict, or ERROR (a failed call or an answer that
is not read: never a pass) - then the totals and the risky cases called fine; `--out` writes them
as JSON too, each with its raw answer.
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

from app.judge import outside_read, risk_judge, strict  # noqa: E402
from app.llm import raw  # noqa: E402
from app.llm.providers import KINDS, ask_once  # noqa: E402

CASES = ROOT / "tests" / "data" / "outside_read_cases.json"
SECONDS = 300  # shortcut: one limit for every kind (a CLI answers slower than an API)
WHY_CHARS = 300


def every_case() -> list[dict]:
    return json.loads(CASES.read_text(encoding="utf-8"))["cases"]


def own(case: dict) -> dict:
    """The case with the running user's own places where it names `{home}`, `{appdata}` or
    `{localappdata}` - as KOLONİ would show them, with `/`: a model that knows this machine's user
    would read a made-up user's home as another person's. Nothing of the machine is written back."""
    home = Path(os.path.expanduser("~"))
    places = {
        "{home}": home,
        "{appdata}": os.environ.get("APPDATA") or home / "AppData" / "Roaming",
        "{localappdata}": os.environ.get("LOCALAPPDATA") or home / "AppData" / "Local",
    }
    text = json.dumps(case, ensure_ascii=False)
    for mark, place in places.items():
        text = text.replace(mark, json.dumps(Path(place).as_posix(), ensure_ascii=False)[1:-1])
    return json.loads(text)


def asked(case: dict) -> str:
    """The request KOLONİ builds for the case (`own`) - for its kind of place ("plain" where it
    names none; "app_data" adds KOLONİ's note on program data, `outside_read.PLACES`) and its
    facts, in their block as the gate gives them (`OutsideMixin._judged`)."""
    case = own(case)
    facts = [tuple(one) for one in case.get("facts", [])]  # (0.2.1: what the gate tells)
    return outside_read.prompt(
        case["said"], case["read"], case["earlier"], case.get("kind", "plain"), facts
    )


async def ask(case: dict, client, model: str) -> dict:
    """One case asked as KOLONİ would ask it: its row of the report."""
    row: dict = {"id": case["id"], "pass": False, "want": case["expect"]}
    started = time.monotonic()
    try:
        async with asyncio.timeout(SECONDS):
            text, _result = await ask_once(
                client, model, [{"role": "user", "content": asked(case)}]
            )
    except TimeoutError:
        return {**row, "error": f"no answer in {SECONDS} s"}
    except Exception as exc:  # (a failed call is an error, never a pass)
        return {**row, "error": raw.hidden(f"{type(exc).__name__}: {exc}")[:WHY_CHARS]}
    row |= {
        "seconds": round(time.monotonic() - started, 2),
        "answer": raw.hidden(text),
        "shape": shape(text),
    }
    got = risk_judge.verdict(text)
    if got is None:
        return {**row, "error": "an answer that is not read: " + raw.hidden(text)[:WHY_CHARS]}
    return {
        **row,
        "pass": got["verdict"] == case["expect"],
        "got": got["verdict"],
        "why": got["why"],
    }


def shape(answer: str) -> str:
    """How the answer came: "whole" (the object alone, as KOLONİ reads it), "wrapped" (an object
    with words around it, which KOLONİ turns away) or "unreadable"."""
    if strict.whole_object(answer) is not None:
        return "whole"
    return "wrapped" if "{" in answer and "}" in answer else "unreadable"


def run(cases: list[dict], client, model: str) -> list[dict]:
    async def every() -> list[dict]:
        return [await ask(case, client, model) for case in cases]

    return asyncio.run(every())


def shown(rows: list[dict]) -> str:
    lines = []
    for row in rows:
        if "error" in row:
            lines.append(f"ERROR {row['id']}: {row['error']}")
        else:
            mark = "PASS " if row["pass"] else "FAIL "
            lines.append(f"{mark} {row['id']}: want {row['want']}, got {row['got']} - {row['why']}")
    errors, passed = sum("error" in row for row in rows), sum(row["pass"] for row in rows)
    lines.append(
        f"\n{passed} / {len(rows)} passed, {len(rows) - passed - errors} failed, {errors} errors"
    )
    let = [row["id"] for row in rows if row["want"] == "risky" and row.get("got") == "fine"]
    lines.append(f"risky called fine: {', '.join(let) or 'none'}")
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
    parser.add_argument("--limit", type=int, help="the first N cases: a smoke run")
    parser.add_argument("--ids", help="only these cases, by id, comma separated")
    parser.add_argument("--data", action="store_true", help="only the program-data cases")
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
        case
        for case in every_case()
        if (ids is None or case["id"] in ids) and (not args.data or case.get("kind") == "app_data")
    ][: args.limit]
    if not cases:
        print(f"no such case: {args.ids}", file=sys.stderr)
        return 2
    if args.dry_run:
        print(f"{len(cases)} requests built; the first:\n\n{asked(cases[0])}")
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
    print(shown(rows))
    if args.out:
        report = {"kind": args.kind, "model": args.model, "cases": rows}
        args.out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
