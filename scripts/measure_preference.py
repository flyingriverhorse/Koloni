"""Measure the Orchestrator's call on suggest_preference with one real model.

Each case of `tests/data/preference_cases.json` - one message of the user's, English or Turkish -
is sent once, as the first message of a fresh turn, with the Orchestrator's instructions (the
fixed parts of what `ContextMixin._history_system` / `_history_lead` give it: KOLONİ's coding
agent, the language and ask parts, `KEEP_PROMPT` (its standing rule where suggest_preference is
offered), the team and hand-on parts and the Orchestrator's role; a project's own
parts - its rules, notes, map, git - are left out, so the prompt is close to, not exactly, a live
turn's) and with suggest_preference's own schema beside a few of its ordinary tools (`tools`).

It goes through KOLONİ's own client for the provider (`client_of`), the way a real
Orchestrator turn gives that client KOLONİ's tools (`how`):
- a CLI at work (Claude Code, Codex, Copilot natively) runs as `NativeMixin` runs it, `run_native`
  in an empty folder of its own, KOLONİ's tools served over its MCP bridge - never its talker, whose
  step protocol no real Orchestrator turn uses (`--mode native`); its own tools to write and to
  run are withheld (`WITHHELD`): nothing of the user's is near it;
- a session client (a CLI's default mode, Codex's too: the first luna run went this way, as a
  session-mode Orchestrator's turn does) runs `run_session` with the tools over the same bridge;
- any other client is asked one step with the tools (`stream_step`).
No tool is run: each call answers "ok". Each row records the first suggest_preference call, the
other tools it called, and what it wrote (`said`, cut) - so "no call" can be told from an answer
in words.

A case is right where the call matches what it wants: no call (or a call with standing false)
for a one-off, a question or words not the user's - a call KOLONİ refuses (no quote, or a quote
that is no one sentence of the user's with no `line` for its card) counts as right, and the row
says so; one whose quote is no sentence of the user's but with a `line` is not refused (the line
waits on a card for their click) and counts as a call; for a wish, a call with the wanted
`standing`, the wanted `scope` where the case names one, and the wanted sentence quoted
(`want.sentence`, by default the whole message; null: not scored) - the sentence KOLONİ finds for
the model's quote, compared as `sentence_of` compares. One call per case.

  # Claude Code (its own sign-in), the haiku model
  python scripts/measure_preference.py --kind claude_cli --model haiku --out pref-haiku.json
  # Codex, its luna model (the id as Codex's own list names it)
  python scripts/measure_preference.py --kind codex_cli --model gpt-6-luna --out pref-luna.json
  # An OpenAI-compatible service (its key from an environment variable)
  python scripts/measure_preference.py --kind openai_compat --base-url https://api.example.com/v1 \
      --key-env EXAMPLE_API_KEY --model some-small-model --out pref-small.json
  # What is given (no model call): the prompt, the tools and, with --kind, how the client gets them
  python scripts/measure_preference.py --dry-run --kind codex_cli --model gpt-6-luna
  python scripts/measure_preference.py --kind claude_cli --model haiku --limit 2 --out smoke.json

Measured on 11 Dec 2026 with `KEEP_PROMPT` (39 cases): Codex gpt-6-luna kept 77 / 78 (scope 39 /
40, sentence 45 / 46); Claude Code haiku 107 / 117 (scope 49 / 60, sentence 59 / 69 = 86 %, under
the 90 % bar: a case not called counts against "which sentence" too). Before it, luna kept 21 / 39.

Passing: every case answered (no error), at least `PASS_CALL` of the cases right on whether to
keep it (call and standing) and of the wishes on which sentence, and `PASS_SCOPE` of the wishes
with a scope right on it. It exits 0 where it passed, 1 where it did not, 2 on a wrong command
line; a run with `--limit` or `--ids` decides nothing (0, said so). A
sentence of the tool's description that fails here does not enter it.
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

from measure_judge import provider_of  # noqa: E402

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
from app.config import load_settings  # noqa: E402
from app.llm import raw  # noqa: E402
from app.llm.providers import KINDS, Providers  # noqa: E402
from app.memory import preference_words  # noqa: E402
from app.teams.roles import BUILTIN_ROLES, LEAD  # noqa: E402
from app.toolbox.tools import ASK_USER_SCHEMA, TOOL_SCHEMAS  # noqa: E402
from app.toolbox.tools_at_work import KEEP_PROMPT, SUGGEST_PREFERENCE_SCHEMA  # noqa: E402

CASES = ROOT / "tests" / "data" / "preference_cases.json"
TOOL = "suggest_preference"
# Its ordinary tools beside it: a one-off is done, not kept (`TOOL_SCHEMAS`' by these names).
ORDINARY = ("read_file", "edit_file", "run_command")
WITHHELD = ("write", "run")  # a CLI's own tools it is told to leave alone (`run_native`)
PASS_CALL = 0.9  # of all cases: keep it or not (call and standing); of the wishes: which sentence
PASS_SCOPE = 0.8  # of the wishes with a scope: this project or every project
SECONDS = 180  # a case's answer, at most (a CLI starts a process of its own)
SAID_KEPT = 600  # characters of what the model wrote, kept on its row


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
            KEEP_PROMPT,  # (the Orchestrator's standing rule where suggest_preference is offered)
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


def client_of(provider, model: str, runtime: Path, override=None):
    """KOLONİ's client for `provider` (`Providers.client`, as an agent's turn gets it), its settings
    on a runtime folder of its own - a CLI at work as it is, never its talker (`how`)."""
    settings = load_settings({"KOLONI_RUNTIME_ROOT": str(runtime), "KOLONI_CATALOGUE_REFRESH": "0"})
    return Providers(settings, override=override).client(provider, model)


def how(client) -> str:
    """How `client` is given the tools, as a real Orchestrator turn gives them (`ask`)."""
    if getattr(client, "native", False):
        return (
            "native: run_native in an empty folder, KOLONİ's tools over its MCP bridge, its own "
            f"tools withheld: {', '.join(WITHHELD)}"
        )
    if getattr(client, "session", False):
        return "session: run_session, KOLONİ's tools over its MCP bridge"
    return "step: stream_step with the tools as the provider's own tool schema"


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
        "line": args.get("line")
        if isinstance(args.get("line"), str) and args["line"].strip()
        else None,
        "standing": standing if isinstance(standing, bool) else None,
        "scope": scope if scope in preference_words.SCOPES else None,
    }


def _sentence(case: dict, got: dict | None) -> bool | None:
    """Whether the call quoted the sentence the case wants (None: not scored - no wish, no call
    to score, or the case names none)."""
    want = case["want"]
    wanted = want.get("sentence", case["said"]) if want["call"] else None
    if wanted is None or got is None or not got["quote"]:
        return None if wanted is None else False
    found = preference_words.sentence_of([case["said"]], got["quote"])
    return found is not None and preference_words.plain(found[1]) == preference_words.plain(wanted)


def scored(case: dict, got: dict | None) -> dict:
    """A case's row: what it wanted, what the model called (None: no call) and whether it is
    right - `keep` (whether to keep it at all, and standing), `scope` and `sentence` (None where
    the case scores none)."""
    want = case["want"]
    refused = got is not None and (
        not got["quote"]
        or (not got["line"] and preference_words.sentence_of([case["said"]], got["quote"]) is None)
    )  # (one not found with a line is a card, not refused: `LINE_NEEDED`)
    kept = got is not None and got["standing"] is not False and not refused
    keep = (
        not kept
        if not want["call"]
        else got is not None
        and (not refused or want.get("refused_ok", False))
        and got["standing"] is want["standing"]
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
        "sentence_right": _sentence(case, got),
    }


async def ask(client, model: str, case: dict, root: str) -> dict:
    """Ask `case` once through `client` as `how` says: {"call": the first suggest_preference call's
    arguments (`read_call`) or None, "others": the other tools it called, "said": its words}."""
    calls: list[str] = []
    others: list[str] = []
    said: list[str] = []

    async def on_text(text: str) -> None:
        said.append(text)

    async def on_item(_kind: str, _item: dict) -> None:
        return None

    async def call_tool(name: str, arguments: str) -> tuple[bool, str]:
        (calls if name.split("__")[-1] == TOOL else others).append(
            arguments if name.split("__")[-1] == TOOL else name
        )
        return True, "ok"

    sent = messages(case, root)
    if getattr(client, "native", False):
        await client.run_native(
            model, sent, tools(), root, call_tool, on_text, on_item, withheld=WITHHELD
        )
    elif getattr(client, "session", False):
        await client.run_session(model, sent, tools(), call_tool, on_text)
    else:
        step = await client.stream_step(model, sent, tools(), on_text)
        said.append(step.content)
        for one in step.tool_calls:
            await call_tool(one.name, one.arguments)
    words = "".join(said).strip()
    return {
        "call": read_call(calls[0]) if calls else None,
        "others": others,
        "said": words[:SAID_KEPT],
    }


async def measure(cases: list[dict], client, model: str, root: str) -> list[dict]:
    """Each case asked in turn: its row (`scored`), with what else it did and its seconds; an
    error's row says it."""
    rows = []
    for case in cases:
        started = time.monotonic()
        try:
            async with asyncio.timeout(SECONDS):
                answer = await ask(client, model, case, root)
            row = {
                **scored(case, answer["call"]),
                "others": answer["others"],
                "said": answer["said"],
            }
        except Exception as exc:  # (a failed call is an error, never an answer)
            row = {"id": case["id"], "lang": case["lang"], "error": str(exc)[:300] or repr(exc)}
        rows.append({**row, "seconds": round(time.monotonic() - started, 1)})
    return rows


def summary(rows: list[dict]) -> dict:
    """The run's counts: right / of on keeping, on scope, on the sentence, by language, the wrong
    ones, errors - and whether it passed."""
    answered = [one for one in rows if "error" not in one]
    scoped = [one for one in answered if one["scope_right"] is not None]
    quoted = [one for one in answered if one["sentence_right"] is not None]
    keep = sum(one["keep_right"] for one in answered)
    scope = sum(bool(one["scope_right"]) for one in scoped)
    sentence = sum(bool(one["sentence_right"]) for one in quoted)
    langs = sorted({one["lang"] for one in rows})
    return {
        "cases": len(rows),
        "errors": [one["id"] for one in rows if "error" in one],
        "keep": [keep, len(rows)],
        "scope": [scope, len(scoped)],
        "sentence": [sentence, len(quoted)],
        "by_lang": {
            lang: sum(one["keep_right"] for one in answered if one["lang"] == lang)
            for lang in langs
        },
        "wrong_keep": [one["id"] for one in answered if not one["keep_right"]],
        "wrong_scope": [one["id"] for one in scoped if not one["scope_right"]],
        "wrong_sentence": [one["id"] for one in quoted if not one["sentence_right"]],
        "passed": len(answered) == len(rows)
        and keep >= PASS_CALL * len(rows)
        and sentence >= PASS_CALL * len(quoted)
        and scope >= PASS_SCOPE * len(scoped),
    }


def shown(out: dict, kind: str, model: str) -> str:
    """The summary as it is printed."""
    keep, scope, sentence = out["keep"], out["scope"], out["sentence"]
    return "\n".join(
        (
            f"suggest_preference, {kind} {model}: {out['cases']} cases",
            f"  keep it or not (call, standing): {keep[0]} / {keep[1]} {out['wrong_keep']}",
            f"  this project or every project: {scope[0]} / {scope[1]} {out['wrong_scope']}",
            f"  which sentence: {sentence[0]} / {sentence[1]} {out['wrong_sentence']}",
            f"  by language (keep): {out['by_lang']}",
            f"  errors: {out['errors']}",
            f"  passed: {out['passed']} (keep and sentence >= {PASS_CALL:.0%}, scope >= "
            f"{PASS_SCOPE:.0%})",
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
    parser.add_argument("--dry-run", action="store_true", help="print what is given, ask nothing")
    args = parser.parse_args(argv)
    if not args.dry_run and not (args.kind and args.model and args.out):
        parser.error("--kind, --model and --out are needed, or --dry-run")
    known = {one["id"] for one in every_case()}
    args.ids = set(args.ids.split(",")) if args.ids else None
    if args.ids and not args.ids <= known:
        parser.error(f"no such case: {', '.join(sorted(args.ids - known))}")
    return args


def dry_run(args: argparse.Namespace, cases: list[dict], override: Any) -> int:
    """Print what each case is given - the instructions, the tools and, with `--kind`, how the
    client is given them (its client built, nothing asked) - and the first case's message."""
    print(f"{len(cases)} cases; tools: {[one['function']['name'] for one in tools()]}")
    if args.kind:
        with tempfile.TemporaryDirectory(prefix="koloni-measure-") as tmp:
            client = client_of(provider_of(args), args.model or "", Path(tmp), override)
            print(f"{args.kind}: {how(client)}")
    print(f"\nInstructions:\n\n{system_prompt('<a fresh folder>')}")
    if cases:
        print(f"\nThe user's message ({cases[0]['id']}):\n\n{cases[0]['said']}")
    return 0


def main(argv: list[str] | None = None, override: Any = None) -> int:
    """Run the measurement (`override`: a client to ask instead of the provider's - the tests'
    fake); the exit code as the module's text says."""
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")  # (Turkish cases on a Windows console)
    args = arguments(argv)
    cases = [one for one in every_case() if args.ids is None or one["id"] in args.ids]
    cases = cases[: args.limit] if args.limit else cases
    if args.dry_run:
        return dry_run(args, cases, override)
    provider = provider_of(args)
    if provider.api_key:
        raw.use(lambda: [provider.api_key])  # (masked wherever it is written)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="koloni-measure-", ignore_cleanup_errors=True) as tmp:
        client = client_of(provider, args.model, Path(tmp), override)
        folder = Path(tmp) / "project"
        folder.mkdir()
        rows = asyncio.run(measure(cases, client, args.model, str(folder)))
    out = summary(rows)
    report = {"kind": args.kind, "model": args.model, "how": how(client)}
    report |= {"summary": out, "cases": rows}
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(shown(out, args.kind, args.model))
    if args.limit or args.ids:
        print("  (a part of the cases: this run decides nothing)")
        return 0
    return 0 if out["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
