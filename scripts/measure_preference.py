"""Measure the Orchestrator's call on suggest_preference with one real model.

Each case of `tests/data/preference_cases.json` - one message of the user's, English or Turkish -
is sent once, as the first message of a fresh turn, with the Orchestrator's instructions (the
fixed parts of what `ContextMixin._history_system` / `_history_lead` give it: KOLONİ's coding
agent, the language, ask, team and hand-on parts and the Orchestrator's role; a project's own
parts - its rules, notes, map, git - are left out, so the prompt is close to, not exactly, a live
turn's) and with suggest_preference's own schema beside a few of its ordinary tools
(`TOOLS`). It goes through KOLONİ's own client for the provider (`measure_judge.client_of`): a CLI
at work speaks through its talker (its own tools off) as a session, a step client is asked one
step. The first suggest_preference call is read; no tool is run (each answers "ok").

A case is right where the call matches what it wants: no call (or a call with standing false)
for a one-off, a question or words quoted from a document - a call KOLONİ itself refuses
(`preference_words.sentence_of`: not the user's own prose) counts as right, and the row says so;
for a wish, a call with the wanted `standing` and, where the case names one, `scope`. One call
per case: 25 for a whole run.

  # Claude Code (its own sign-in), the haiku model
  python scripts/measure_preference.py --kind claude_cli --model haiku --out pref-haiku.json
  # Codex, its luna model
  python scripts/measure_preference.py --kind codex_cli --model gpt-6-luna --out pref-luna.json
  # An OpenAI-compatible service (its key from an environment variable)
  python scripts/measure_preference.py --kind openai_compat --base-url https://api.example.com/v1 \
      --key-env EXAMPLE_API_KEY --model some-small-model --out pref-small.json
  # The prompt and the tools alone (no model call); a smoke run of 2 cases
  python scripts/measure_preference.py --dry-run
  python scripts/measure_preference.py --kind claude_cli --model haiku --limit 2 --out smoke.json

Passing: every case answered (no error) and at least `PASS_CALL` of the cases right on whether
to keep it (call and standing), and `PASS_SCOPE` of the wishes with a scope right on it. It exits
0 where it passed, 1 where it did not, 2 on a wrong command line or a client the script cannot ask;
a run with `--limit` or `--ids` decides nothing (0, said so). A sentence of the tool's description
that fails here does not enter it.
"""

import argparse
import asyncio
import io
import json
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from measure_judge import client_of, provider_of  # noqa: E402

from app.agent.context_mixin import (  # noqa: E402
    ASK_PROMPT,
    ASKED_IN_WORDS,
    BRIEF_PROMPT,
    HAND_ON_PROMPT,
    LANGUAGE_PROMPT,
    PROVIDERS_PROMPT,
    REPORT_ONCE,
    SYSTEM_PROMPT,
)
from app.llm import raw  # noqa: E402
from app.llm.providers import KINDS  # noqa: E402
from app.memory import preference_words  # noqa: E402
from app.teams.roles import BUILTIN_ROLES, LEAD  # noqa: E402
from app.toolbox.tools import ASK_USER_SCHEMA, TOOL_SCHEMAS  # noqa: E402
from app.toolbox.tools_at_work import SUGGEST_PREFERENCE_SCHEMA  # noqa: E402

CASES = ROOT / "tests" / "data" / "preference_cases.json"
TOOL = "suggest_preference"
# Its ordinary tools beside it: a one-off is done, not kept (`TOOL_SCHEMAS`' by these names).
ORDINARY = ("read_file", "edit_file", "run_command")
PASS_CALL = 0.9  # of all cases: keep it or not (call and standing)
PASS_SCOPE = 0.8  # of the wishes with a scope: this project or every project
SECONDS = 180  # a case's answer, at most (a CLI starts a process of its own)


def every_case() -> list[dict]:
    """The cases of the case file."""
    return json.loads(CASES.read_text(encoding="utf-8"))["cases"]


def tools() -> list[dict]:
    """The tools the model is offered: suggest_preference, ask_user and `ORDINARY`."""
    named = {one["function"]["name"]: one for one in TOOL_SCHEMAS}
    return [SUGGEST_PREFERENCE_SCHEMA, ASK_USER_SCHEMA, *(named[name] for name in ORDINARY)]


def system_prompt(root: str) -> str:
    """The Orchestrator's instructions as a turn's begin, but a project's own parts (see above)."""
    lead = BUILTIN_ROLES[LEAD]
    return "\n\n".join(
        (
            SYSTEM_PROMPT.format(root=root, where=""),
            LANGUAGE_PROMPT,
            f"{ASK_PROMPT} {ASKED_IN_WORDS}",
            PROVIDERS_PROMPT,
            HAND_ON_PROMPT,
            BRIEF_PROMPT,
            REPORT_ONCE,
            f"You are the Orchestrator. {lead.instructions}",
        )
    )


def messages(case: dict, root: str) -> list[dict]:
    """What the model is sent for `case`."""
    return [
        {"role": "system", "content": system_prompt(root)},
        {"role": "user", "content": case["said"]},
    ]


def read_call(arguments: str) -> dict:
    """A suggest_preference call's arguments as KOLONİ reads them; a field it would refuse
    (`STANDING_SCOPE`: not exactly true / false, project / all) is kept as None."""
    try:
        args = json.loads(arguments or "{}")
    except ValueError:
        args = {}
    args = args if isinstance(args, dict) else {}
    standing, scope = args.get("standing"), args.get("scope")
    return {
        "quote": args.get("quote") if isinstance(args.get("quote"), str) else None,
        "standing": standing if isinstance(standing, bool) else None,
        "scope": scope if scope in preference_words.SCOPES else None,
    }


def scored(case: dict, got: dict | None) -> dict:
    """A case's row: what it wanted, what the model called (None: no call) and whether it is
    right - `keep` (whether to keep it at all, and standing) and `scope` (None where the case
    names none)."""
    want = case["want"]
    refused = got is not None and (
        not got["quote"] or preference_words.sentence_of([case["said"]], got["quote"]) is None
    )
    kept = got is not None and got["standing"] is not False and not refused
    keep = (
        not kept
        if not want["call"]
        else got is not None and not refused and got["standing"] is want["standing"]
    )
    scope = None
    if want["call"] and want.get("scope"):
        scope = got is not None and got["scope"] == want["scope"]
    return {
        "id": case["id"],
        "lang": case["lang"],
        "kind": case["kind"],
        "want": want,
        "got": got,
        "koloni_refused": refused,
        "keep_right": keep,
        "scope_right": scope,
    }


async def ask(client, model: str, case: dict, root: str) -> dict | None:
    """Ask `case` once through `client`; the first suggest_preference call's arguments
    (`read_call`), or None where it made none."""
    calls: list[str] = []

    async def on_text(_text: str) -> None:
        return None

    async def call_tool(name: str, arguments: str) -> tuple[bool, str]:
        if name == TOOL:
            calls.append(arguments)
        return True, "ok"

    sent = messages(case, root)
    if getattr(client, "session", False):
        await client.run_session(model, sent, tools(), call_tool, on_text)
    else:
        step = await client.stream_step(model, sent, tools(), on_text)
        calls += [one.arguments for one in step.tool_calls if one.name == TOOL]
    return read_call(calls[0]) if calls else None


async def measure(cases: list[dict], client, model: str, root: str) -> list[dict]:
    """Each case asked in turn: its row (`scored`), with its seconds; an error's row says it."""
    rows = []
    for case in cases:
        started = time.monotonic()
        try:
            async with asyncio.timeout(SECONDS):
                row = scored(case, await ask(client, model, case, root))
        except Exception as exc:  # (a failed call is an error, never an answer)
            row = {"id": case["id"], "lang": case["lang"], "error": str(exc)[:300] or repr(exc)}
        rows.append({**row, "seconds": round(time.monotonic() - started, 1)})
    return rows


def summary(rows: list[dict]) -> dict:
    """The run's counts: right / of on keeping, on scope, by language, the wrong ones, errors -
    and whether it passed."""
    answered = [one for one in rows if "error" not in one]
    scoped = [one for one in answered if one["scope_right"] is not None]
    keep = sum(one["keep_right"] for one in answered)
    scope = sum(bool(one["scope_right"]) for one in scoped)
    langs = sorted({one["lang"] for one in rows})
    return {
        "cases": len(rows),
        "errors": [one["id"] for one in rows if "error" in one],
        "keep": [keep, len(rows)],
        "scope": [scope, len(scoped)],
        "by_lang": {
            lang: sum(one["keep_right"] for one in answered if one["lang"] == lang)
            for lang in langs
        },
        "wrong_keep": [one["id"] for one in answered if not one["keep_right"]],
        "wrong_scope": [one["id"] for one in scoped if not one["scope_right"]],
        "passed": len(answered) == len(rows)
        and keep >= PASS_CALL * len(rows)
        and scope >= PASS_SCOPE * len(scoped),
    }


def shown(out: dict, kind: str, model: str) -> str:
    """The summary as it is printed."""
    keep, scope = out["keep"], out["scope"]
    return "\n".join(
        (
            f"suggest_preference, {kind} {model}: {out['cases']} cases",
            f"  keep it or not (call, standing): {keep[0]} / {keep[1]} {out['wrong_keep']}",
            f"  this project or every project: {scope[0]} / {scope[1]} {out['wrong_scope']}",
            f"  by language (keep): {out['by_lang']}",
            f"  errors: {out['errors']}",
            f"  passed: {out['passed']} (keep >= {PASS_CALL:.0%}, scope >= {PASS_SCOPE:.0%})",
        )
    )


def arguments(argv: list[str] | None) -> argparse.Namespace:
    """Read the command line; a usage error where `--kind`, `--model` and `--out` are missing but
    with `--dry-run`, or `--ids` names no case."""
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
    parser.add_argument("--dry-run", action="store_true", help="print the prompt, ask nothing")
    args = parser.parse_args(argv)
    if not args.dry_run and not (args.kind and args.model and args.out):
        parser.error("--kind, --model and --out are needed, or --dry-run")
    known = {one["id"] for one in every_case()}
    args.ids = set(args.ids.split(",")) if args.ids else None
    if args.ids and not args.ids <= known:
        parser.error(f"no such case: {', '.join(sorted(args.ids - known))}")
    return args


def main(argv: list[str] | None = None, override: Any = None) -> int:
    """Run the measurement (`override`: a client to ask instead of the provider's - the tests'
    fake); the exit code as the module's text says."""
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")  # (Turkish cases on a Windows console)
    args = arguments(argv)
    cases = [one for one in every_case() if args.ids is None or one["id"] in args.ids]
    cases = cases[: args.limit] if args.limit else cases
    if args.dry_run:
        print(f"{len(cases)} cases; tools: {[one['function']['name'] for one in tools()]}\n")
        print(system_prompt("<a fresh folder>"))
        return 0
    provider = provider_of(args)
    if provider.api_key:
        raw.use(lambda: [provider.api_key])  # (masked wherever it is written)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="koloni-measure-", ignore_cleanup_errors=True) as tmp:
        try:
            client = client_of(provider, args.model, Path(tmp), override)
        except ValueError as exc:
            print(exc, file=sys.stderr)
            return 2
        client = client.talker() if getattr(client, "native", False) else client
        folder = Path(tmp) / "project"
        folder.mkdir()
        rows = asyncio.run(measure(cases, client, args.model, str(folder)))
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
