"""Measure Copilot's `fusion` at its Standard tier: one cheap real turn per case.

KOLONİ starts `fusion` with no routing on its row at the account's Standard
(`copilot_offers.fusion_routing`), as `--fusion-tier standard` on a session's line
(`model_session.CopilotSessionClient._account_arguments`). Measured with this script on 1.0.122
(10 Dec 2026): case a was not refused, ran on mai-code-2-flash, 1 premium request. It asks once:

  a: `--model fusion --fusion-tier standard`, as KOLONİ now sends it
  b: `--model fusion` with no tier, as KOLONİ sent it before (and still does before the account
     was asked)

Each case is one Copilot session (`-p`) made as KOLONİ makes it - an unsaved provider row through
`Providers.client`, run by `ask_once` - in a temp folder: KOLONİ's own empty COPILOT_HOME (never
`~/.copilot`), `--no-auto-update` (the program is never updated), signed in by the user's own gh
login or `--key-env`'s token, with no tool of KOLONİ's. It is sent "Say OK." and prints, per case:
the exact argument list it was started with (secrets masked), the model Copilot said it ran on and
why (its stream: what KOLONİ reads as `SessionResult.model` / `picked_why`), the refusal if one
came, the premium requests and AI credits it reported, and the CLI's version from `status.get`
(one headless start, no session, no model turn).

`session.model.getCurrent` is a JSON-RPC call of a native (headless) session: a `-p` session, the
one that takes `--fusion-tier`, has no channel for it. It is printed null, with that reason - not
made up. (Natively, session.create's `capi.fusionTier` was measured on 21 Nov 2026.)

  python scripts/measure_copilot_fusion.py --case a --out fusion-a.json
  python scripts/measure_copilot_fusion.py --case both
  # The lines alone: nothing started
  python scripts/measure_copilot_fusion.py --dry-run --case both

Each case spends one Copilot turn (premium requests, where the plan counts them).
"""

import argparse
import asyncio
import io
import json
import os
import sys
import tempfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import load_settings  # noqa: E402
from app.db.models import Provider  # noqa: E402
from app.llm import raw  # noqa: E402
from app.llm.model_client import OwnStop  # noqa: E402
from app.llm.model_native import CopilotNativeClient  # noqa: E402
from app.llm.providers import Providers, ask_once  # noqa: E402

PROMPT = "Say OK."
CASES = {"a": "standard", "b": None}  # the routing on fusion's row
NO_GET_CURRENT = (
    "session.model.getCurrent is a native session's JSON-RPC call; a -p session has none"
)


def provider_of(routing: str | None, cli: str | None, key: str | None) -> Provider:
    """An unsaved Copilot provider row, run as a session, with fusion's row at `routing`. Its
    account never asked (`offers` None): no routing is added for it (`Providers._build`)."""
    row = {"name": "fusion", **({"routing": routing} if routing else {})}
    return Provider(
        id="measure-fusion",
        name="GitHub Copilot",
        kind="copilot_cli",
        mode="session",
        executable=cli,
        api_key=key,
        default_model="fusion",
        models=[row],
        offers=None,
    )


def client_of(provider: Provider, runtime: Path):
    """KOLONİ's client for fusion on `provider`, its settings on a runtime folder of its own."""
    settings = load_settings({"KOLONI_RUNTIME_ROOT": str(runtime), "KOLONI_CATALOGUE_REFRESH": "0"})
    return Providers(settings).client(provider, "fusion")


def masked(client, argv: list[str]) -> list[str]:
    return [raw.hidden(client._hide(part)) for part in argv]


def planned(client, workdir: Path) -> list[str]:
    """The line `run_session` starts it with (no tool of KOLONİ's), its MCP config in `workdir`;
    `copilot` where it is not installed (a dry run)."""
    try:
        command, _shim = client._command()
    except OwnStop:
        command = [client.command]
    given = client._leveled(client._session_arguments(workdir / "mcp.json", []), None)
    return masked(client, [*command, *given])


async def one(case: str, client) -> dict:
    """One case's turn: what it was started with and what came of it."""
    row: dict = {"case": case, "routing": CASES[case], "get_current": None}
    row["get_current_why"] = NO_GET_CURRENT
    started = client._start

    async def recorded(argv, shim, workdir, extra_env=None):
        row["argv"] = masked(client, list(argv))
        row["copilot_home"] = (extra_env or {}).get("COPILOT_HOME")
        return await started(argv, shim, workdir, extra_env)

    with mock.patch.object(client, "_start", recorded):
        try:
            text, result = await ask_once(client, "fusion", [{"role": "user", "content": PROMPT}])
        except Exception as exc:  # (a refusal or failure is what is measured: kept, never raised)
            row["refused"] = raw.hidden(f"{type(exc).__name__}: {exc}")
            row["ran_on"] = getattr(exc, "model", None)
            return row
    row |= {
        "refused": None,
        "answer": raw.hidden(text),
        "ran_on": result.model,
        "picked_why": result.picked_why,
        "premium_requests": result.premium_requests,
        "nano_aiu": result.nano_aiu,
    }
    return row


async def version(cli: str | None, key: str | None) -> str | None:
    """Copilot's own `status.get` version, as KOLONİ runs it (an empty home, no turn)."""
    said = (await CopilotNativeClient(cli, api_key=key)._status()).get("version")
    return said if isinstance(said, str) else None


def shown(rows: list[dict], said: str | None) -> str:
    lines = [f"Copilot's version (status.get): {said or 'not said'}"]
    for row in rows:
        lines += [
            f"\ncase {row['case']} (routing {row['routing'] or 'none'}):",
            "  argv: " + json.dumps(row.get("argv")),
            f"  COPILOT_HOME: {row.get('copilot_home')}",
            f"  session.model.getCurrent: null ({row['get_current_why']})",
            f"  refused: {row.get('refused') or 'no'}",
            f"  ran on: {row.get('ran_on')}"
            + (f" ({row['picked_why']})" if row.get("picked_why") else ""),
            f"  premium requests: {row.get('premium_requests')}",
            f"  AI credits (nano): {row.get('nano_aiu')}",
        ]
        if "answer" in row:
            lines.append(f"  answer: {row['answer'][:200]!r}")
    return "\n".join(lines)


def arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--case", choices=("a", "b", "both"), default="a")
    parser.add_argument("--cli", help="Copilot's path (its command on PATH where not given)")
    parser.add_argument("--key-env", help="the variable holding a GitHub token (else gh's login)")
    parser.add_argument("--out", type=Path, help="where the JSON report is written too")
    parser.add_argument("--dry-run", action="store_true", help="print the lines, start nothing")
    args = parser.parse_args(argv)
    if args.key_env and args.key_env not in os.environ:
        parser.error(f"{args.key_env} is not set")
    return args


def main(argv: list[str] | None = None) -> int:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    args = arguments(argv)
    key = os.environ[args.key_env] if args.key_env else None
    if key:
        raw.use(lambda: [key])  # (masked wherever it is written)
    cases = ["a", "b"] if args.case == "both" else [args.case]
    if args.out and not args.dry_run:
        args.out.parent.mkdir(parents=True, exist_ok=True)  # (before the turns are spent)
    with tempfile.TemporaryDirectory(prefix="koloni-fusion-", ignore_cleanup_errors=True) as tmp:
        clients = {c: client_of(provider_of(CASES[c], args.cli, key), Path(tmp) / c) for c in cases}
        if args.dry_run:
            for case, client in clients.items():
                print(f"case {case}: " + json.dumps(planned(client, Path(tmp))))
            return 0

        async def every() -> tuple[list[dict], str | None]:
            rows = [await one(case, client) for case, client in clients.items()]
            return rows, await version(args.cli, key)

        rows, said = asyncio.run(every())
    print(shown(rows, said))
    if args.out:
        report = {"version": said, "prompt": PROMPT, "cases": rows}
        args.out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
