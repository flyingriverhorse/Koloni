"""Measure "Or write it" (a recipe drawn from a sentence) with one real model.

Each case of `tests/data/recipe_draw_cases.json` is asked of the model once, as the app asks it
(`recipes.DRAW` as the system message, `recipes.draw_text` as the user's: the case's roles, the
ready teams, Settings' Evolve rounds less the first - `--rounds`, 3 as the app's 4), through
KOLONİ's own client for that provider (`measure_judge.client_of`, `ask_once`), and read with the
app's own reader (`recipes.drafted`). Each answer is then checked (`check`): the Candidates and
Evolve the case wants, none where it wants none, none on a role it names, no step named for the
sentence's words, the loops back it wants, only the roles listed, and nothing of these parts the
save refuses. It spends one model call per case (18 for a whole run; `--limit N` the first N,
`--ids a,b` those alone). Nothing of the user's KOLONİ is read: the client gets a runtime folder of
its own under the temp folder.

`--old` asks the same cases with `DRAW` as it was before Candidates and Evolve were told
(commit c46474b9, read with `git show`: it must be in this clone) and the question of then, so the
two can be compared.

  # Claude Code (its own sign-in, ~/.claude), the haiku model
  python scripts/measure_draw.py --kind claude_cli --model haiku --out draw-haiku.json
  python scripts/measure_draw.py --kind claude_cli --model haiku --old --out draw-haiku-old.json
  # Codex (its own sign-in, ~/.codex), the gpt-6-luna model
  python scripts/measure_draw.py --kind codex_cli --model gpt-6-luna --out draw-luna.json
  # The questions alone (no model call)
  python scripts/measure_draw.py --dry-run

It prints a line a case - PASS, FAIL with each reason and what was drawn, or ERROR (a failed call
or an answer that is no recipe: never a pass) - and the totals; `--out` writes them as JSON too.
"""

import argparse
import ast
import asyncio
import io
import json
import os
import subprocess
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
from app.shapes.schemas import RecipeIn, WhoCandidates  # noqa: E402
from app.teams import recipes  # noqa: E402
from app.teams.team import quoted  # noqa: E402

CASES = ROOT / "tests" / "data" / "recipe_draw_cases.json"
TEAMS = ["Web app", "Docs", "Quality"]  # (the ready teams)
OLD = "c46474b9"  # (the last commit whose DRAW knew neither)
SECONDS = (
    300  # shortcut: one limit for every kind (a CLI draws slower than an API); split if needed
)
WHY_CHARS = 300


def every_case() -> list[dict]:
    return json.loads(CASES.read_text(encoding="utf-8"))["cases"]


def old_draw() -> str:
    """`DRAW` as it was at `OLD`, read from git: never product code."""
    source = subprocess.run(
        ["git", "show", f"{OLD}:app/teams/recipes.py"],
        cwd=ROOT,
        capture_output=True,
        check=True,
        encoding="utf-8",
    ).stdout
    for node in ast.parse(source).body:
        if isinstance(node, ast.Assign) and any(
            isinstance(one, ast.Name) and one.id == "DRAW" for one in node.targets
        ):
            return ast.literal_eval(node.value)
    raise ValueError(f"no DRAW at {OLD}")


def messages(case: dict, rounds: int, old: str | None = None) -> list[dict]:
    """The system and user messages the app sends for the case's sentence (`old`: then's)."""
    if old is None:
        system, asked = (
            recipes.DRAW,
            recipes.draw_text(case["sentence"], case["roles"], TEAMS, rounds),
        )
    else:  # (the question of then: no Evolve rounds)
        system = old
        asked = (
            f"{old}\n\nThe roles: {quoted(', '.join(case['roles']))}\nThe teams: "
            f"{quoted(', '.join(TEAMS))}\n\nThe sentence:\n{quoted(case['sentence'])}"
        )
    return [{"role": "system", "content": system}, {"role": "user", "content": asked}]


def _role(step) -> str:
    return getattr(step.who, "role", None) or getattr(step.who, "candidates", None) or ""


def _fits(step, want: dict, rounds: int | None) -> bool:
    """Whether a step of Candidates or Evolve is the one `want` describes: "role" a name or a
    list of names any of which fits, "target" a number or [least, most]."""
    who, roles = step.who, want.get("role", _role(step))
    low, high = (
        (want["target"],) * 2
        if isinstance(want.get("target"), int)
        else want.get("target", [0, 100])
    )
    return (
        _role(step).lower()
        in {one.lower() for one in ([roles] if isinstance(roles, str) else roles)}
        and want.get("most", who.most) == who.most
        and ("target" not in want or who.target is not None and low <= who.target <= high)
        and want.get("rounds_total", rounds) == rounds
        and want.get("in_group", step.group is not None) == (step.group is not None)
    )


def _said(want: dict) -> str:
    parts = {
        "role": "on {}",
        "most": "of {}",
        "rounds_total": "of {} rounds in all",
        "target": "with target {}",
    }
    said = [
        form.format(" or ".join(map(str, want[key])) if isinstance(want[key], list) else want[key])
        for key, form in parts.items()
        if key in want
    ]
    if "in_group" in want:
        said.append("in a group" if want["in_group"] else "in no group")
    return "".join(f" {one}" for one in said)


def _refused(recipe: RecipeIn, roles: list[str]) -> list[str]:
    """What the save would refuse of these parts, and roles not listed.
    shortcut: not the whole `recipes.problems` (it needs the app's database); run it here if a
    drawing that passes is seen refused on the board."""
    graph, why = recipe.graph, []
    tried = [s for s in graph.steps if isinstance(s.who, WhoCandidates)]
    selfs = {loop.from_ for loop in graph.loops if loop.from_ == loop.to}
    listed = {one.lower() for one in roles}
    for step in graph.steps:
        if _role(step) and _role(step).lower() not in listed:
            why.append(f"{step.name}: a role not listed: {_role(step)}")
        if step.id in selfs and not isinstance(step.who, WhoCandidates):
            why.append(f"{step.name}: a plain step that loops to itself")
    for step in tried:
        if step.done_when != "done":
            why.append(f"{step.name}: a candidates step that only checks")
        if step.id in selfs and step.group is not None:
            why.append(f"{step.name}: an Evolve in a group")
    for group in sorted({s.group for s in tried if s.group}):
        if sum(s.group == group for s in tried) > 1:
            why.append(f"{group}: two candidates steps in one group")
    return why


def check(case: dict, recipe: RecipeIn) -> list[str]:
    """What is wrong with the drawing for the case's `expect` (none: it passes)."""
    graph, expect = recipe.graph, case["expect"]
    steps = {s.id: s for s in graph.steps}
    rounds = {loop.from_: loop.rounds for loop in graph.loops if loop.from_ == loop.to}
    tried = [s for s in graph.steps if isinstance(s.who, WhoCandidates)]
    why = _refused(recipe, case["roles"])
    for kind, among in (
        ("Candidates", [s for s in tried if s.id not in rounds]),
        ("Evolve", [s for s in tried if s.id in rounds]),
    ):
        for want in expect.get(kind.lower(), []):
            if not any(_fits(s, want, (rounds.get(s.id) or 0) + 1) for s in among):
                why.append(f"no {kind}{_said(want)}")
    if expect.get("some") and not tried:
        why.append("no Candidates or Evolve")
    if expect.get("none") and tried:
        why.append(f"candidates or Evolve drawn unasked: {', '.join(_role(s) for s in tried)}")
    off = {one.lower() for one in expect.get("not_on", [])}
    why += [f"Candidates or Evolve on {_role(s)}" for s in tried if _role(s).lower() in off]
    for words in expect.get("not_named", []):
        why += [
            f"a step named for the sentence's words: {s.name}"
            for s in graph.steps
            if words.lower() in s.name.lower()
        ]
    for want in expect.get("loops", []):
        if not any(
            loop.from_ != loop.to
            and loop.to in steps
            and _role(steps[loop.to]).lower() == want["to"].lower()
            and want.get("rounds", loop.rounds) == loop.rounds
            for loop in graph.loops
        ):
            why.append(
                f"no loop back to {want['to']}"
                + (f" of {want['rounds']} rounds" * ("rounds" in want))
            )
    return why


def drew(recipe: RecipeIn) -> str:
    """The drawing in a line: each step's name and role, ⑂N Candidates, ↻ Evolve's rounds in all."""
    rounds = {loop.from_: loop.rounds for loop in recipe.graph.loops if loop.from_ == loop.to}
    marks = []
    for s in recipe.graph.steps:
        mark = ""
        if isinstance(s.who, WhoCandidates):
            mark = f" ⑂{s.who.most}" + (
                f" ↻{(rounds[s.id] or 0) + 1} target {s.who.target}" if s.id in rounds else ""
            )
        marks.append(f"{s.name} ({_role(s) or next(iter(s.who.model_dump().values()))}{mark})")
    loops = [f"{lp.from_}→{lp.to}×{lp.rounds}" for lp in recipe.graph.loops if lp.from_ != lp.to]
    return " → ".join(marks) + (f"; loops {', '.join(loops)}" if loops else "")


async def ask(case: dict, client, model: str, rounds: int, old: str | None) -> dict:
    """One case asked as the app asks it: its row of the report."""
    row: dict = {"id": case["id"], "pass": False}
    started = time.monotonic()
    try:
        async with asyncio.timeout(SECONDS):
            said, _result = await ask_once(client, model, messages(case, rounds, old))
    except TimeoutError:
        return {**row, "error": f"no answer in {SECONDS} s"}
    except Exception as exc:  # (a failed call is an error, never a pass)
        return {**row, "error": raw.hidden(f"{type(exc).__name__}: {exc}")[:WHY_CHARS]}
    row["seconds"] = round(time.monotonic() - started, 2)
    try:
        recipe = recipes.drafted(said)
    except ValueError as exc:
        return {**row, "error": f"not a recipe ({exc}): " + raw.hidden(said)[:WHY_CHARS]}
    why = check(case, recipe)
    return {**row, "pass": not why, "why": why, "drew": drew(recipe)}


def run(cases: list[dict], client, model: str, rounds: int, old: str | None = None) -> list[dict]:
    """Ask every case in turn (`ask`); the rows in order."""

    async def every() -> list[dict]:
        return [await ask(case, client, model, rounds, old) for case in cases]

    return asyncio.run(every())


def totals(rows: list[dict]) -> dict:
    errors = sum("error" in row for row in rows)
    passed = sum(row["pass"] for row in rows)
    return {
        "cases": len(rows),
        "passed": passed,
        "failed": len(rows) - passed - errors,
        "errors": errors,
    }


def shown(rows: list[dict]) -> str:
    lines = []
    for row in rows:
        if "error" in row:
            lines.append(f"ERROR {row['id']}: {row['error']}")
        elif row["pass"]:
            lines.append(f"PASS  {row['id']}")
        else:
            lines.append(f"FAIL  {row['id']}: {'; '.join(row['why'])}\n      drew: {row['drew']}")
    count = totals(rows)
    lines.append(
        f"\n{count['passed']} / {count['cases']} passed, {count['failed']} failed, "
        f"{count['errors']} errors"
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
    parser.add_argument("--rounds", type=int, default=3, help="Settings' Evolve rounds less one")
    parser.add_argument("--old", action="store_true", help=f"DRAW as it was at {OLD}")
    parser.add_argument("--limit", type=int, help="the first N cases: a smoke run")
    parser.add_argument("--ids", help="only these cases, by id, comma separated")
    parser.add_argument("--dry-run", action="store_true", help="build the questions, ask nothing")
    args = parser.parse_args(argv)
    if not args.dry_run and not (args.kind and args.model):
        parser.error("--kind and --model are needed, or --dry-run")
    if args.key_env and args.key_env not in os.environ:
        parser.error(f"{args.key_env} is not set")
    return args


def main(argv: list[str] | None = None, override=None) -> int:
    """Run the measurement; the exit code (2: a client this kind of provider is never asked so).
    `override`: a client to ask instead of the provider's."""
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")  # (Turkish cases on a Windows console)
    args = arguments(argv)
    ids = {one.strip() for one in args.ids.split(",")} if args.ids else None
    cases = [one for one in every_case() if ids is None or one["id"] in ids][: args.limit]
    if not cases:
        print(f"no such case: {args.ids}", file=sys.stderr)
        return 2
    old = old_draw() if args.old else None
    if args.dry_run:
        first = messages(cases[0], args.rounds, old)[1]["content"]
        print(f"{len(cases)} questions built; the first:\n\n{first}")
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
        rows = run(cases, client, args.model, args.rounds, old)
    print(shown(rows))
    if args.out:
        report = {"kind": args.kind, "model": args.model, "old": args.old, "rounds": args.rounds}
        args.out.write_text(
            json.dumps(
                {**report, "totals": totals(rows), "cases": rows}, ensure_ascii=False, indent=1
            ),
            encoding="utf-8",
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
