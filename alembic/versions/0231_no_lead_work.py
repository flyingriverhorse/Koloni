"""The Orchestrator's Tools tiles say whether it writes: "Who changes the files" is gone (0.2.1)

`app_settings.lead_work` ("delegates" - the default -, "decides", "itself") is dropped. It never
changed the Lead role's row: under "delegates" the write tools were only kept from the Orchestrator
as it was offered them, its tiles stayed on. So the Lead's row is not rewritten - one whose tiles
are still KOLONİ's keeps every tool and now writes where a small job is its own (its instructions,
"Do small jobs yourself. Hand a part…", unchanged); one whose write tiles the user unticked keeps
those ticks, and hands every change on. Instructions the user wrote are not touched.

Before, no agent had a tool the Orchestrator's row lacked (a sub-agent's tools were its role's
within the Orchestrator's); from now each has its role's own. So that nothing an agent can do
changes at the upgrade, each of `CARRIED` the Lead's row lacks is taken off every other role -
the user had it off for everyone. Not the write tiles (unticked on the Orchestrator, they are now
how it hands every change on) nor the browser's (one missing may be an old gap, not the user's).
A role left with none of its tools keeps `IDLE`, a tool that does no work: it is refused at
spawn as before ("would have no tools here"), and a role always has a tool.
An expert's own web reads (learning from its addresses or topic, searching while answering) are no
tiles: where the Lead's row lacks `web_search` or `http_request`, the Tools page's switch of it is
turned off as well (`SWITCHED`), so an expert reaches the web no more than before either.

Going back adds the column as a new install had it: "delegates". What was chosen is not kept, the
tiles taken off the roles are not ticked again, and the Tools page's switches are not turned on
again: which were the user's is not known then.

Revision ID: 0231
Revises: 0230
"""

import json

import sqlalchemy as sa
from alembic import op

revision = "0231"
# (Written on the k-rol-2 branch: re-chain after main's newest at its merge.)
down_revision = "0230"
branch_labels = None
depends_on = None

# As they were when this was written: a migration does not follow later code.
LEAD = "Lead"
CARRIED = ("run_command", "web_search", "http_request", "read_page")
IDLE = "read_notes"
# The Tools page's switches among them (a `flags` row named `OFF` + the tool while it is off);
# read_page has none of its own: it is off with http_request.
SWITCHED = {"web_search", "http_request"}
OFF = "tool_off:"


def _tools(held) -> list:
    tools = json.loads(held) if isinstance(held, str) and held else held
    return tools if isinstance(tools, list) else []


def _carry_the_leads_lack() -> None:
    bind = op.get_bind()
    lead = _tools(
        bind.execute(sa.text("SELECT tools FROM roles WHERE name = :n"), {"n": LEAD}).scalar()
    )
    if not lead:  # (no Lead row yet - a new install seeds it at its start -, or none readable)
        return
    off = {tool for tool in CARRIED if tool not in lead}
    if not off:
        return
    # An expert's web reads are no tiles (they follow its knowledge): what was off for everyone
    # is switched off on the Tools page too, where a switch of its own exists.
    for tool in sorted(off & SWITCHED):
        name = OFF + tool
        if bind.execute(sa.text("SELECT 1 FROM flags WHERE name = :n"), {"n": name}).first():
            continue  # (the user's own switch, already off)
        bind.execute(sa.text("INSERT INTO flags (name, value) VALUES (:n, '1')"), {"n": name})
    for role_id, tools in bind.execute(
        sa.text("SELECT id, tools FROM roles WHERE name != :n"), {"n": LEAD}
    ).all():
        had = _tools(tools)
        kept = [tool for tool in had if tool not in off] or [IDLE]
        if had and kept != had:
            bind.execute(
                sa.text("UPDATE roles SET tools = :t WHERE id = :i"),
                {"t": json.dumps(kept), "i": role_id},
            )


def upgrade() -> None:
    _carry_the_leads_lack()
    with op.batch_alter_table("app_settings") as batch:
        batch.drop_column("lead_work")


def downgrade() -> None:
    with op.batch_alter_table("app_settings") as batch:
        batch.add_column(
            sa.Column("lead_work", sa.String(length=9), nullable=False, server_default="delegates")
        )
