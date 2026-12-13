"""A web search goes to a CLI first, and a page is read through one (0.2.0)

`app_settings.search_order` defaults to "cli": the user's SearXNG where one is set, then a CLI that
can search (Codex, Claude Code), then KOLONİ's own DuckDuckGo search. A row that still says
"builtin" moves to "cli" too: a "builtin" the user chose and one left as the old default cannot be
told apart - the upgrade note says so, and Settings › Memory and web chooses KOLONİ's own search
first again.

Every role that holds `http_request` gets `read_page` after it - a GET under the same rules, read
through a CLI where one can (`app.toolbox.web.read_page`); a role of the user's own too: it was
given web requests.

Going back puts the column's default back to "builtin" and leaves the row as it is, and takes
`read_page` off every role.

Revision ID: 0225
Revises: 0224
"""

import json

import sqlalchemy as sa
from alembic import op

revision = "0225"
# (Written on the k-web-cli branch: re-chain after main's newest at its merge.)
down_revision = "0224"
branch_labels = None
depends_on = None


def _roles(change) -> None:
    """Each role's tools as `change` gives them, where that is another list."""
    bind = op.get_bind()
    for id_, held in bind.execute(sa.text("SELECT id, tools FROM roles")).all():
        tools = json.loads(held) if isinstance(held, str) else held
        new = change(tools) if isinstance(tools, list) else tools
        if new != tools:
            bind.execute(
                sa.text("UPDATE roles SET tools = :tools WHERE id = :id"),
                {"tools": json.dumps(new), "id": id_},
            )


def _with_read(tools: list) -> list:
    if "http_request" not in tools or "read_page" in tools:
        return tools
    at = tools.index("http_request") + 1
    return [*tools[:at], "read_page", *tools[at:]]


def upgrade() -> None:
    with op.batch_alter_table("app_settings") as batch:
        batch.alter_column("search_order", existing_type=sa.String(8), server_default="cli")
    op.execute("UPDATE app_settings SET search_order = 'cli' WHERE search_order = 'builtin'")
    _roles(_with_read)


def downgrade() -> None:
    with op.batch_alter_table("app_settings") as batch:
        batch.alter_column("search_order", existing_type=sa.String(8), server_default="builtin")
    _roles(lambda tools: [one for one in tools if one != "read_page"])
