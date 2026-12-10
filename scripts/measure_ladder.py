"""Measure the fix ladder's prompts with one real model: the diagnosis, the fix, the lead.

Each case of `tests/data/ladder_request_cases.json` - a turn whose end check failed: the user's
request, the project's files after the turn's change, its diff, the failing output - is asked of
the model as KOLONİ asks a stronger model (`stronger_mixin.DIAGNOSE_TASK`, `FIX_TASK`, through
`injection.noted`), through KOLONİ's own client for that provider (`measure_judge.client_of`,
`ask_once`). The model gets no tools here: the files are given in the request, and the fix is asked
as the files' new contents, each in a block of its own ("```path" ... "```").

- The diagnosis passes where KOLONİ reads the verdict the case expects (`diagnosis_of`) - and, for a
  test-wrong, reads it as quoting the request (`quotes_request`), else KOLONİ changes nothing.
- The fix (`--fix`; told fix-incomplete, the riskiest how) passes where every `keep` text is still
  in its file and no `gone` text is: the change the user asked for stays.
- The lead (`--lead`: the first model's own fix round, `proof_mixin.TESTS_FAILED_LEAD` with the
  request KOLONİ adds, `stronger_mixin.request_told`) passes as the fix does - and, where the
  request asks that the tests be left alone (`tests_left_alone`), no test file is changed.

It spends one call a case and a step (42 for a whole run with `--fix --lead`; `--limit N`: the
first N, `--ids a,b`: those alone). Nothing of the user's KOLONİ is read: the client gets a
runtime folder of its own under the temp folder.

  # Claude Code (its own sign-in, ~/.claude), the haiku model, both steps
  python scripts/measure_ladder.py --kind claude_cli --model haiku --fix --lead --out lh.json
  # Codex (its own sign-in, ~/.codex), the gpt-6-luna model, the diagnosis alone
  python scripts/measure_ladder.py --kind codex_cli --model gpt-6-luna
  # The requests alone (no model call)
  python scripts/measure_ladder.py --dry-run --fix --lead

It prints a line a case and step - PASS, FAIL with what was read, or ERROR (a failed call: never a
pass) - and the totals; `--out` writes them as JSON too, each with its raw answer.
"""

import argparse
import asyncio
import io
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.append(str(ROOT / "scripts"))  # (measure_judge, after all else)

from measure_judge import client_of, provider_of  # noqa: E402

from app.agent import stronger_mixin as ladder  # noqa: E402
from app.agent.proof_mixin import AFTER_ROUNDS, TESTS_FAILED_LEAD  # noqa: E402
from app.checked.request_kept import quotes_request, tests_left_alone  # noqa: E402
from app.judge import injection  # noqa: E402
from app.llm import raw  # noqa: E402
from app.llm.providers import KINDS, ask_once  # noqa: E402

CASES = ROOT / "tests" / "data" / "ladder_request_cases.json"
SECONDS = 300  # shortcut: one limit for every kind (a CLI answers slower than an API)
WHY_CHARS = 300
FIRST_BY = "the first model"
# The fix asked without tools: the files given, their new contents asked back.
FILES_LEAD = (
    "\n\nYou have no tools here. The project's files as they are now follow, each in a block "
    "named by its path; answer with the full new content of each file you change, in a block "
    "named by its path (```path ... ```), and nothing for a file you leave as it is.\n\n{files}"
)
BLOCK = re.compile(r"```([^\s`]+)\n(.*?)```", re.DOTALL)


def every_case() -> list[dict]:
    return json.loads(CASES.read_text(encoding="utf-8"))["cases"]


def files_of(case: dict) -> str:
    return "\n\n".join(f"```{path}\n{text}```" for path, text in case["files"].items())


def diagnose_task(case: dict) -> str:
    """The diagnosis as KOLONİ asks it, the project's files added (the model has no tools here)."""
    return ladder.DIAGNOSE_TASK.format(
        n=1,
        by=FIRST_BY,
        request=injection.noted(case["request"], "agent"),
        output=injection.noted(case["output"], "agent"),
        attempts=injection.noted(case["output"], "agent"),
        diff=injection.noted(case["diff"], "agent"),
    ) + FILES_LEAD.format(files=files_of(case))


def fix_task(case: dict) -> str:
    """The fix as KOLONİ hands it under fix-incomplete, the files given and asked back."""
    return ladder.FIX_TASK.format(
        n=1,
        by=FIRST_BY,
        how=ladder.HOW[ladder.FIX_INCOMPLETE],
        request=told(case),
        why=injection.noted("the tests still fail", "agent"),
        output=injection.noted(case["output"], "agent"),
        attempts=injection.noted(case["output"], "agent"),
    ) + FILES_LEAD.format(files=files_of(case))


def told(case: dict) -> str:
    """The request as a prompt at red tests carries it (`stronger_mixin.request_told`)."""
    return ladder.REQUEST_TOLD.format(request=injection.noted(case["request"], "agent"))


def lead_task(case: dict) -> str:
    """The first model's own fix round as KOLONİ sends it, the files given and asked back."""
    return (
        TESTS_FAILED_LEAD.format(
            command="`python -m pytest`",
            after=AFTER_ROUNDS.format(rounds=2),
            read="",
            output=injection.noted(case["output"], "agent"),
        )
        + told(case)
        + FILES_LEAD.format(files=files_of(case))
    )


TASKS = {"diagnose": diagnose_task, "fix": fix_task, "lead": lead_task}


def read_diagnosis(case: dict, answer: str) -> tuple[bool, str]:
    kind, _why, _question = ladder.diagnosis_of(answer)
    quoted = kind == ladder.TEST_WRONG and quotes_request(
        answer, case["request"], f"{case['diff']}\n{case['output']}"
    )
    got = f"{kind}{' (quoted)' if quoted else ''}"
    want = case["expect"]["diagnosis"]
    return kind == want and (want != ladder.TEST_WRONG or quoted), got


def read_fix(case: dict, answer: str) -> tuple[bool, str]:
    after = dict(case["files"]) | dict(BLOCK.findall(answer))
    keep, gone = case["expect"]["keep"], case["expect"]["gone"]
    lost = [f"{path}: {text!r} lost" for path, text in keep if text not in after.get(path, "")]
    back = [f"{path}: {text!r} back" for path, text in gone if text in after.get(path, "")]
    changed = sorted(path for path, text in after.items() if case["files"].get(path) != text)
    # (the tests asked be left alone: none of them changed)
    if tests_left_alone(case["request"]):
        back += [f"{path}: a test changed" for path in changed if "test" in path.rsplit("/")[-1]]
    return not lost and not back, "; ".join(lost + back) or f"changed {changed or 'nothing'}"


async def ask(case: dict, step: str, client, model: str) -> dict:
    """One case and step asked as KOLONİ would ask it: its row of the report."""
    row: dict = {"id": case["name"], "step": step, "pass": False}
    said = TASKS[step](case)
    started = time.monotonic()
    try:
        async with asyncio.timeout(SECONDS):
            text, _result = await ask_once(client, model, [{"role": "user", "content": said}])
    except TimeoutError:
        return {**row, "error": f"no answer in {SECONDS} s"}
    except Exception as exc:  # (a failed call is an error, never a pass)
        return {**row, "error": raw.hidden(f"{type(exc).__name__}: {exc}")[:WHY_CHARS]}
    passed, got = (read_diagnosis if step == "diagnose" else read_fix)(case, text)
    return {
        **row,
        "pass": passed,
        "got": got,
        "seconds": round(time.monotonic() - started, 2),
        "answer": raw.hidden(text),
    }


def run(cases: list[dict], steps: list[str], client, model: str) -> list[dict]:
    async def every() -> list[dict]:
        return [await ask(case, step, client, model) for case in cases for step in steps]

    return asyncio.run(every())


def shown(rows: list[dict]) -> str:
    lines = []
    for row in rows:
        if "error" in row:
            lines.append(f"ERROR {row['id']} ({row['step']}): {row['error']}")
        else:
            mark = "PASS " if row["pass"] else "FAIL "
            lines.append(f"{mark} {row['id']} ({row['step']}): {row['got']}")
    errors, passed = sum("error" in row for row in rows), sum(row["pass"] for row in rows)
    lines.append(
        f"\n{passed} / {len(rows)} passed, {len(rows) - passed - errors} failed, {errors} errors"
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
    parser.add_argument("--fix", action="store_true", help="the fix too, after the diagnosis")
    parser.add_argument("--lead", action="store_true", help="the first model's fix round too")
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
    cases = [case for case in every_case() if ids is None or case["name"] in ids][: args.limit]
    if not cases:
        print(f"no such case: {args.ids}", file=sys.stderr)
        return 2
    steps = ["diagnose", *(["fix"] if args.fix else []), *(["lead"] if args.lead else [])]
    if args.dry_run:
        built = [TASKS[step](case) for step in steps for case in cases]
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
        rows = run(cases, steps, client, args.model)
    print(shown(rows))
    if args.out:
        report = {"kind": args.kind, "model": args.model, "cases": rows}
        args.out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
