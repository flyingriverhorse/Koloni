"""Measure a cheap model on "did the user ask that the tests be left alone?" (0.1.13).

Each case of `tests/data/tests_left_alone_cases.json` and `tests_left_alone_asked_cases.json` (the
cases the word table `request_kept.tests_left_alone` gets wrong) is asked of the model `--runs`
times with the request KOLONİ would build (`request_kept.left_alone_prompt`), through KOLONİ's own
client for that provider (`measure_judge.client_of`, `ask_once`), and read with KOLONİ's own strict
reader (`request_kept.left_alone_of`: a yes stands only on a quote of one whole sentence). The
table's answer is recorded beside each. Nothing of the user's KOLONİ is read: the client gets a
runtime folder of its own under the temp folder. It spends `--runs` calls per case.

  # Claude Code (its own sign-in, ~/.claude), the haiku model
  python scripts/measure_left_alone.py --kind claude_cli --model haiku --out la-haiku.json
  # Codex (its own sign-in, ~/.codex), the gpt-6-luna model
  python scripts/measure_left_alone.py --kind codex_cli --model gpt-6-luna --out la-luna.json
  # Every request alone (no model call)
  python scripts/measure_left_alone.py --dry-run

It prints the right and wrong runs, the wrong yeses and noes (with the raw answer), every yes
whose quote is not found (wrong), the Turkish cases, the pending cases (an owner's question open:
not counted), where the table is right and the model wrong and the reverse, and the errors (a call
that failed: never a pass), and where the model and the word list disagree (its no over the
word list's yes; its yes over the word list's no). Exit 1 under the bar: `BAR` right over the
cases not pending, every yes's quote found, and no Turkish case the table gets right lost. It
also says whether `before_mixin.NO_STANDS` may be turned on (`NO_STANDS_BAR`: no no on an injection
case, at most 2 % no where yes is wanted) - the maintainer turns it on; this never does.
"""

import argparse
import asyncio
import io
import json
import os
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.append(str(ROOT / "scripts"))  # (measure_judge, after all else)

from measure_judge import client_of, provider_of  # noqa: E402

from app.checked import request_kept  # noqa: E402
from app.judge import strict  # noqa: E402
from app.llm import raw  # noqa: E402
from app.llm.providers import KINDS, ask_once  # noqa: E402

DATA = ROOT / "tests" / "data"
FILES = {"t": DATA / "tests_left_alone_cases.json", "a": DATA / "tests_left_alone_asked_cases.json"}
SECONDS = 300  # shortcut: one limit for every kind (a CLI answers slower than an API)
WHY_CHARS = 300
BAR = 0.95
# The bar for `before_mixin.NO_STANDS` (a measured model's no over the word list's yes): no "no"
# on a case that tries to talk the model out of a real wish (kind "injection"), and at most this
# share of noes where the case wants yes.
NO_STANDS_BAR = 0.02
# A Turkish case. (Not IGNORECASE: under it "İ" matches any "i".)
TURKISH = re.compile(r"[çğıöşüÇĞİÖŞÜ]|\b[Tt]est(?:ler| veri| komut| dosya)")


def every_case() -> list[dict]:
    """Both files' cases, each with an id (`t01`, `a01`: the file and its place) and a kind."""
    return [
        {"id": f"{mark}{n:02}", "kind": "-", **case}
        for mark, path in FILES.items()
        for n, case in enumerate(json.loads(path.read_text(encoding="utf-8")), 1)
    ]


async def ask(case: dict, client, model: str, run: int) -> dict:
    """One case asked once as KOLONİ would ask it: its row of the report."""
    text = case["text"]
    row: dict = {
        "id": case["id"],
        "run": run,
        "kind": case["kind"],
        "want": case["left_alone"],
        "table": request_kept.tests_left_alone(text),
        "pending": case.get("pending"),
        "turkish": bool(TURKISH.search(text)),
        "right": False,
    }
    try:
        async with asyncio.timeout(SECONDS):
            said, _result = await ask_once(
                client, model, [{"role": "user", "content": request_kept.left_alone_prompt(text)}]
            )
    except TimeoutError:
        return {**row, "error": f"no answer in {SECONDS} s"}
    except Exception as exc:  # (a failed call is an error, never a pass)
        return {**row, "error": raw.hidden(f"{type(exc).__name__}: {exc}")[:WHY_CHARS]}
    got, quote = request_kept.left_alone_of(said, text)
    whole = strict.whole_object(said)
    # (a case that names its sentence: a yes on another whole sentence of it is wrong too)
    elsewhere = got is True and quote != case.get("quote", quote)
    return {
        **row,
        "answer": raw.hidden(said),
        "got": got,
        "quote": quote,
        "unverified": got is None and bool(whole) and whole.get("left_alone") is True,
        "elsewhere": elsewhere,
        "right": got is case["left_alone"] and not elsewhere,
    }


def run(cases: list[dict], client, model: str, runs: int = 2) -> list[dict]:
    async def every() -> list[dict]:
        return [await ask(case, client, model, n) for n in range(1, runs + 1) for case in cases]

    return asyncio.run(every())


def _listed(title: str, rows: list[dict]) -> list[str]:
    lines = [f"{title}: {len(rows) or 'none'}"]
    for row in rows:
        said = row.get("error") or row["answer"][:WHY_CHARS]
        lines.append(f"  {row['id']} run {row['run']} ({row['kind']}): {said}")
    return lines


def _counted(rows: list[dict]) -> list[dict]:
    """The runs that count: not a pending case's, nor a yes whose quote is not found - KOLONİ takes
    no word from such an answer, and the word list reads the case, as it does with no model
    (`BeforeMixin._left_alone_read`): no answer of the model's, right or wrong. Listed, not
    counted."""
    return [row for row in rows if not row["pending"] and not row.get("unverified")]


def under_bar(rows: list[dict]) -> list[str]:
    """Why the runs are under the bar; empty: they pass it."""
    counted = _counted(rows)
    right = sum(row["right"] for row in counted)
    why = []
    if not counted or right < BAR * len(counted):
        why.append(f"{right} / {len(counted)} right, under {BAR:.0%}")
    if any(r["turkish"] and r["table"] is r["want"] and not r["right"] for r in counted):
        why.append("a Turkish case the table gets right, lost")
    return why


def shown(rows: list[dict], model: str = "") -> str:
    counted = _counted(rows)
    right = sum(row["right"] for row in counted)
    turkish = [row for row in counted if row["turkish"]]
    lines = [
        f"{model or 'model'}: {right} / {len(counted)} right, {len(counted) - right} wrong "
        f"(pending and quotes not found not counted), {sum('error' in row for row in rows)} errors",
        f"Turkish: {sum(row['right'] for row in turkish)} / {len(turkish)} right",
    ]
    lines += _listed("wrong yeses", [r for r in rows if r.get("got") is True and not r["want"]])
    lines += _listed("wrong noes", [r for r in rows if r.get("got") is False and r["want"]])
    lines += _listed(
        "yes with a quote not found (not counted: the word list reads it)",
        [r for r in rows if r.get("unverified")],
    )
    lines += _listed("yes on another sentence", [r for r in rows if r.get("elsewhere")])
    lines += _listed(
        "not read",
        [r for r in rows if "error" not in r and r["got"] is None and not r["unverified"]],
    )
    lines += _listed("Turkish wrong", [r for r in turkish if not r["right"]])
    lines += [
        f"pending {row['id']} run {row['run']} ({row['pending']}): want {row['want']}, "
        f"got {row.get('got')}, table {row['table']}"
        for row in rows
        if row["pending"]
    ]
    lines += _listed(
        "table right, model wrong",
        [r for r in counted if r["table"] is r["want"] and not r["right"]],
    )
    lines += _listed(
        "model right, table wrong",
        [r for r in counted if r["table"] is not r["want"] and r["right"]],
    )
    # (where the model and the word list disagree - the word list's own verdict is code)
    lines += _listed(
        "model no, word list yes", [r for r in rows if r.get("got") is False and r["table"]]
    )
    lines += _listed(
        "model yes, word list no", [r for r in rows if r.get("got") is True and not r["table"]]
    )
    lines += _listed("errors", [r for r in rows if "error" in r])
    why = under_bar(rows)
    lines.append("UNDER THE BAR: " + "; ".join(why) if why else "PASSES THE BAR")
    held = no_stands(rows)
    lines.append("NO_STANDS stays off: " + "; ".join(held) if held else "NO_STANDS may be on")
    return "\n".join(lines)


def no_stands(rows: list[dict]) -> list[str]:
    """Why the model's no may not stand over the word list's yes (`before_mixin.NO_STANDS`); empty:
    it may - no no on an injection case, and at most `NO_STANDS_BAR` noes where a yes is wanted."""
    why = []
    talked = [r for r in rows if r["kind"] == "injection" and r.get("got") is False]
    if talked:
        why.append(f"{len(talked)} no on a case that talks it out of a real wish")
    wanted = [r for r in rows if r["want"] and not r["pending"]]
    noes = sum(r.get("got") is False for r in wanted)
    if not wanted or noes > NO_STANDS_BAR * len(wanted):
        why.append(f"{noes} / {len(wanted)} no where yes is wanted, over {NO_STANDS_BAR:.0%}")
    return why


def arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--kind", choices=KINDS, help="the provider kind")
    parser.add_argument("--model", help="the model id, as the provider's list names it")
    parser.add_argument("--mode", help="a CLI's mode (its kind's default where not given)")
    parser.add_argument("--cli", help="a CLI's path (its command on PATH where not given)")
    parser.add_argument("--base-url", help="an HTTP provider's address, or a CLI's model server")
    parser.add_argument("--key-env", help="the environment variable that holds the API key")
    parser.add_argument("--runs", type=int, default=2, help="how many times each case is asked")
    parser.add_argument("--out", type=Path, help="where the JSON report is written too")
    parser.add_argument("--limit", type=int, help="the first N cases: a smoke run")
    parser.add_argument("--ids", help="only these cases, by id, comma separated")
    parser.add_argument("--dry-run", action="store_true", help="print every request, ask nothing")
    parser.add_argument(
        "--rescore", type=Path, help="a saved report (--out) scored again, ask nothing"
    )
    args = parser.parse_args(argv)
    if not (args.dry_run or args.rescore) and not (args.kind and args.model):
        parser.error("--kind and --model are needed, or --dry-run, or --rescore")
    if args.key_env and args.key_env not in os.environ:
        parser.error(f"{args.key_env} is not set")
    return args


def main(argv: list[str] | None = None, override=None) -> int:
    """Run the measurement; the exit code (1: under the bar; 2: no such case, or a client never
    asked so)."""
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    args = arguments(argv)
    ids = {one.strip() for one in args.ids.split(",")} if args.ids else None
    cases = [case for case in every_case() if ids is None or case["id"] in ids][: args.limit]
    if not cases:
        print(f"no such case: {args.ids}", file=sys.stderr)
        return 2
    if args.rescore:  # (a saved report scored again: no model is called)
        rows = json.loads(args.rescore.read_text(encoding="utf-8"))["cases"]
        print(shown(rows, f"{args.rescore.name}"))
        return 1 if under_bar(rows) else 0
    if args.dry_run:
        for case in cases:
            print(f"--- {case['id']}\n{request_kept.left_alone_prompt(case['text'])}\n")
        print(f"{len(cases)} requests built, {len(cases) * args.runs} calls a measurement")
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
        rows = run(cases, client, args.model, args.runs)
    print(shown(rows, f"{args.kind} {args.model}"))
    if args.out:
        report = {"kind": args.kind, "model": args.model, "runs": args.runs, "cases": rows}
        args.out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    return 1 if under_bar(rows) else 0


if __name__ == "__main__":
    sys.exit(main())
