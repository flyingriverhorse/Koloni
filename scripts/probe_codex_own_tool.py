"""Probe how often Codex, asked with no tools of KOLONİ's, reaches for a tool of its own (0.1.14).

KOLONİ asks a model some things with no tools at all (`providers.ask_once`): the knowledge guide's
"What do your documents say about <title>?" (`knowledge.MEASURE_ASKED`), the judges' questions, the
day's words, a To-do proposal. In a Codex session a tool of Codex's own that ran ends the session
(`CodexSessionClient.run_session`: `OwnStop`). Seen 11 Dec 2026 with gpt-6-luna: in 3 of 20 guide
asks it reached for `list_mcp_resources`, and the ask was lost.

This asks the guide's question `--runs` times exactly as the product does - `ask_once`, no tools,
nothing tried again (not `measure_known.py`'s answered read tools and second try) - over the small
fake knowledge of `scripts/measure_known.py` in a temp folder, each run the next case of its file.
It counts the runs answered (and of those, the KNOWN and SOURCE lines right), the runs stopped on a
tool of its own (by tool) and any other error, and prints one summary line. Its `--out` keeps, for a
fix to be written from: each item of a tool of Codex's own as its app-server sent it, any request
Codex sent KOLONİ in that run (could KOLONİ have answered the listing before it ran?), and any MCP
method KOLONİ's tool server was asked that it does not serve (does the listing reach KOLONİ's own
server - the only one a session has on - so that KOLONİ could answer it there?).

  # Codex (its own sign-in), its luna model: 20 model requests
  python scripts/probe_codex_own_tool.py --model gpt-6-luna --runs 20 --out probe-luna.json
  # The requests alone: no client is built, no model asked
  python scripts/probe_codex_own_tool.py --dry-run

It spends `--runs` model requests. Exit 0 once every run is done (a probe: no bar), 2 on a wrong
command line or a case nothing would be asked for.
"""

import argparse
import asyncio
import contextlib
import io
import json
import re
import sys
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.append(str(ROOT / "scripts"))  # (measure_known, measure_judge: after all else)

from measure_judge import client_of, provider_of  # noqa: E402
from measure_known import asked, every, scored, write  # noqa: E402

from app.llm import raw  # noqa: E402
from app.llm.model_client import OwnStop  # noqa: E402
from app.llm.model_native import CodexSessionClient  # noqa: E402
from app.llm.model_session import SERVER, ToolServer  # noqa: E402
from app.llm.providers import ask_once  # noqa: E402

SECONDS = 300
WHY_CHARS = 300
# The stop's own words (`CodexSessionClient.run_session`, `_unwanted`): the tool in brackets.
OWN = re.compile(r"(?:used|began|asked for) a tool of its own \(([^)]*)\)")
# What KOLONİ's tool server answers (`ToolServer._handle`); any other method is refused there.
SERVED = frozenset({"initialize", "ping", "tools/list", "tools/call"})
# The items of a session that are no tool: its words, thoughts, plan and compaction.
QUIET = CodexSessionClient.ITEMS - {"fileChange", "mcpToolCall"}


@contextlib.contextmanager
def unserved(seen: list[str]):
    """While this lasts, each MCP method KOLONİ's tool server is asked and does not serve is added
    to `seen` (it is still refused, as ever)."""
    handle = ToolServer._handle

    async def noted(self, method, params):
        if method not in SERVED:
            seen.append(str(method)[:80])
        return await handle(self, method, params)

    ToolServer._handle = noted
    try:
        yield
    finally:
        ToolServer._handle = handle


def evidence(lines: list[str]) -> list[dict]:
    """Of the lines Codex's app-server wrote in a run (`raw`, masked): each item of a tool of its
    own (not its words or thoughts, not a call of KOLONİ's server's) as begun or ended, and each
    request it sent KOLONİ."""
    kept = []
    for line in lines:
        try:
            message = json.loads(line)
        except ValueError:
            continue
        if not isinstance(message, dict):
            continue
        params = message.get("params") if isinstance(message.get("params"), dict) else {}
        item = params.get("item") if isinstance(params.get("item"), dict) else {}
        own = (
            message.get("method") in ("item/started", "item/completed")
            and item.get("type") not in QUIET
            and item.get("server") != SERVER
        )
        if own or ("id" in message and "method" in message):
            kept.append(message)
    return kept


def stopped_on(exc: OwnStop) -> str | None:
    """The tool of its own a stop names; None for any other stop of KOLONİ's."""
    found = OWN.search(str(exc))
    return found[1] if found else None


async def run(client, model: str, n: int, case: dict, sent: list[dict], root: Path, known) -> dict:
    """One run of the guide's question as the product asks it: its row."""
    row: dict = {"run": n, "id": case["id"], "want": case["want"]}
    seen: list[str] = []
    kept: dict = {"lines": []}
    try:
        with raw.of(f"probe-{n}"), unserved(seen):
            try:
                async with asyncio.timeout(SECONDS):
                    said, _answer = await ask_once(client, model, sent)
            finally:
                kept = raw.read(f"probe-{n}") or kept
        row |= {"answered": True, **scored(case, said, root, known)}
        row["right"] = row["line_right"] and row["source_right"]
    except OwnStop as exc:
        tool = stopped_on(exc)
        row |= {"stopped": tool} if tool else {"error": raw.hidden(str(exc))[:WHY_CHARS]}
    except TimeoutError:
        row["error"] = f"no answer in {SECONDS} s"
    except Exception as exc:  # (a failed run is counted apart, never an answer)
        row["error"] = raw.hidden(f"{type(exc).__name__}: {exc}")[:WHY_CHARS]
    lines = [one["text"] for one in kept["lines"] if one["stream"] == "stdout"]
    if found := evidence(lines):
        row["seen"] = found
    if seen:
        row["unserved"] = seen
    return row


def summary(rows: list[dict]) -> dict:
    """The runs' counts: answered (right), stopped on a tool of its own (by tool), other errors."""
    answered = [row for row in rows if row.get("answered")]
    return {
        "runs": len(rows),
        "answered": len(answered),
        "right": sum(bool(row["right"]) for row in answered),
        "stopped": sum("stopped" in row for row in rows),
        "by_tool": dict(Counter(row["stopped"] for row in rows if "stopped" in row)),
        "errors": sum("error" in row for row in rows),
        "unserved": dict(Counter(one for row in rows for one in row.get("unserved", []))),
    }


def shown(out: dict, arm: str) -> str:
    return (
        f"{arm}: {out['runs']} runs · answered {out['answered']} (lines right {out['right']}) · "
        f"stopped on a tool of its own {out['stopped']} {out['by_tool']} · other errors "
        f"{out['errors']} · MCP methods its server does not serve {out['unserved']}"
    )


def arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--model", help="the Codex model id (gpt-6-luna)")
    parser.add_argument("--cli", help="Codex's path (its command on PATH where not given)")
    parser.add_argument("--runs", type=int, default=20, help="how many times it is asked")
    parser.add_argument("--out", type=Path, help="where the JSON report is written too")
    parser.add_argument("--dry-run", action="store_true", help="print the requests, ask nothing")
    args = parser.parse_args(argv)
    if not args.dry_run and not args.model:
        parser.error("--model is needed, or --dry-run")
    if args.runs < 1:
        parser.error("--runs is at least 1")
    return args


def main(argv: list[str] | None = None, override=None) -> int:
    """Run the probe (`override`: a client to ask instead - the tests' fake); the exit code as the
    module's text says."""
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")  # (Turkish cases on a Windows console)
    args = arguments(argv)
    file = every()
    cases = [file["cases"][n % len(file["cases"])] for n in range(args.runs)]
    with tempfile.TemporaryDirectory(prefix="koloni-probe-", ignore_cleanup_errors=True) as tmp:
        root = Path(tmp).resolve() / "project"
        known = {lang: write(root, lang, fake) for lang, fake in file["knowledge"].items()}
        sent = {case["id"]: asked(root, known[case["lang"]], case) for case in cases}
        if unasked := [one for one, messages in sent.items() if messages is None]:
            print(f"lookup finds nothing for: {unasked} (never asked)", file=sys.stderr)
            return 2
        if args.dry_run:
            for n, case in enumerate(cases, 1):
                print(f"--- run {n}: {case['id']} (want {case['want']})")
                print((sent[case["id"]] or [{}])[-1].get("content", ""))
            print(f"{len(cases)} requests built, {len(cases)} model requests a probe, no tools")
            return 0
        if args.out:
            args.out.parent.mkdir(parents=True, exist_ok=True)  # (before the calls are spent)
        spec = argparse.Namespace(
            kind="codex_cli",
            mode="session",
            model=args.model,
            cli=args.cli,
            base_url=None,
            key_env=None,
        )
        client = client_of(provider_of(spec), args.model, Path(tmp), override)
        if not getattr(client, "session", False):
            print("not a Codex session: the probe is for the session's rule", file=sys.stderr)
            return 2

        async def all_runs() -> list[dict]:
            return [
                await run(
                    client, args.model, n, case, sent[case["id"]] or [], root, known[case["lang"]]
                )
                for n, case in enumerate(cases, 1)
            ]

        rows = asyncio.run(all_runs())
    out = summary(rows)
    print(shown(out, f"as the product asks (no tools), codex {args.model}"))
    if args.out:
        report = {"model": args.model, "summary": out, "runs": rows}
        args.out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
