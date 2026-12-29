"""Seven ready roles, and only the user makes others (0.2.4)

The Orchestrator, Coder, Tester, Reviewer, Security reviewer and Researcher stay; the Worker is new:
KOLONİ adds it as it starts, as any built-in role that is missing and whose name is free
(`roles.seed_builtin_roles`). Each other built-in role, the MLflow expert and the Databricks expert
is deleted where it is still all as KOLONİ gave it in some version, on or off - an expert with its
knowledge, unless another role uses that; what it learned stays in each project's
`.koloni/knowledge`. One the user changed stays as a role of their own, on or off as it was.

The Coder, Tester and Researcher get a sentence or two after their instructions, the Coder and the
Researcher a new description, and the Coder the Show files tile - only where KOLONİ's own words, or
the Coder's own tools, still stand. A role is found by its own name, also as "Coder (built-in)"
(0174).

No agent makes a role any more: `create_role` goes from every role's tools and from what is switched
off, and so do the roles made for one chat (0258: in no release) with their three columns. Those
agents made before are the user's own as any other: `created_by_agent` goes.

Going back takes the Worker away, or leaves one the user changed as their own. It gives the two
experts again, not learned, where their names and topics are free; the older KOLONİ adds its
built-in roles that are missing itself, as it starts. A Scout the user had changed stays their own.
The old words and tools come back where
the new ones still stand - also on a Coder whose user had ticked just that tile -, `create_role`
only on the built-in Lead, and the four columns empty.

Revision ID: 0262
Revises: 0261
"""

import hashlib
import json
import re
import uuid

import sqlalchemy as sa
from alembic import op

revision = "0262"
down_revision = "0261"
branch_labels = None
depends_on = None

# What each role that goes has come with, as `_mark` shortens it: its category, tools, descriptions
# and instructions. Some hold an older wording that no migration renewed (the Hive keeper's before
# 23 Nov 2026), and that is KOLONİ's own too.
GONE = {
    "Planner": "4a0d7a26e0 eff8215182 dd50d3733d a528a4402c 0c9d8dc9ed 8dfeb179fa",
    "Debugger": "e07cd4382f 70e2b2d0a7 a487559675 9c10c99778 ef4740ebaf",
    "Architect": "4a0d7a26e0 659aaa106f d1bc5647ae 8a3c042cc5 021e0471b1",
    "Docs writer": "3248764313 e98814abfe 5b5b286169 af24d8ef2f e4346e35e6 9e3c6b9ae6",
    "Refactorer": "e07cd4382f de39ef3a21 c97b3d8cad c9ef396362",
    "UI designer": "e07cd4382f a518d5e93c 49525a6e3f f813f2b63f",
    "Data analyst": "ff0254f664 0dde56ac36 78f4d9a4c1 0e2aa46521",
    "DevOps": "58cb1bf82a de39ef3a21 906531d132 8935e7f451 a3bdabc471",
    "Spec writer": "3248764313 1715e7022f a6bf9c5f53 d6765a5e9f db76733511 692b897f07",
    "Performance engineer": "e07cd4382f de39ef3a21 b724260457 54a8dc2d5e",
    "Database engineer": "ff0254f664 de39ef3a21 292249c468 220dc8381d",
    "Dependency keeper": "58cb1bf82a de39ef3a21 df7327d548 d02c4f14dd",
    "Translator": "3248764313 41c8e37a8f 82454106fd b0d23bd01b",
    "Summarizer": "3248764313 0cf0491cc7 8d1ebfa88f 320ffbb298 e9440d9772",
    "Hive keeper": (
        "4a0d7a26e0 e9bf87d0dc 1159a4a795 bcbaf1c5ff c1459b3443 d726e0fe2a fe186f7f10 "
        "e53ef48f77 85f3e491ff 2803d350d1"
    ),
    "Scout": (
        "4a0d7a26e0 eface898cd c92b4c74ce 7494251b40 23529ef91b a39d9e2555 ff876f9277 "
        "65f1964b5b 5e6f77df26 84aaee31d1 32ba7993de"
    ),
    "Data engineer": "ff0254f664 de39ef3a21 3de82769d6 70c23a6463",
    "ML engineer": "7f1f164356 de39ef3a21 836497e75e f4b4b9cd8a",
    "Data scientist": "7f1f164356 8b0751c7ac 720cd9035e c9cae6e2f7",
    "Model evaluator": "397109540b 4d96f2972d ebf682e963 562ae5e079 cb05c8d7d4 32c229139d",
    "MLOps engineer": "58cb1bf82a de39ef3a21 e6568f3818 fec4b99634 fbc359eb5b",
    "Designer": "e07cd4382f a518d5e93c f58437f665 8a940b1f75",
    "SEO specialist": "e07cd4382f be250b0222 c76466486a a1beac8d89 00cb9af124 df2485a11e",
    "Copywriter": "e07cd4382f be250b0222 316a4a8e66 22c391affa 3931da8b6e",
    "Accessibility reviewer": (
        "397109540b 0c6adbf220 fefd791824 61eaced7c8 0b3c3abc8c 713ed2c320 a478f7d1a6 3c45d277b8"
    ),
}
# Of those that stay, what is changed here: the instructions, and the Coder's tools.
STAY = {
    "Coder": "4d9172208d 8828a7b37e",
    "Tester": "dce3318ca8",
    "Researcher": "2c06ccef9e",
}
# The new one, as it came (for going back).
NEW = {"Worker": "e07cd4382f 752bf6eaf7 24bbcf42d2 cf34e66fbd"}
MAKES = "create_role"
OF_A_CHAT = ("chat_id", "maker_id", "proposal_id")  # (0258's columns)
# What a role comes without, whatever it is: a model, tier or limit of the user's...
NONE = (
    *("provider_id", "model_id", "models", "tier", "tier_min", "tier_max", "pick_from"),
    *("max_tokens", "effort", "max_effort"),
)
EMPTY = ("mcp", "skills")  # ...a server, a skill
# The two experts of 0103, as 0137 and 0234 left them: topic, address, instructions.
EXPERTS = {
    "MLflow expert": ("MLflow", "https://mlflow.org/docs/latest/", ""),
    "Databricks expert": (
        "Databricks",
        "https://docs.databricks.com/aws/en/",
        "Databricks' docs differ by cloud (AWS, Azure, GCP). Work from AWS, your guide's, unless "
        "told otherwise. When the user or the task names Azure or GCP, say what differs there and "
        "point to that cloud's docs (https://learn.microsoft.com/azure/databricks/ or "
        "https://docs.databricks.com/gcp/en/) instead of assuming AWS.",
    ),
}
KNOWS = "Knows {}: carries its whole guide and answers from its sources."
EXPERT_TOOLS = (
    *("list_dir", "read_file", "search", "view_image", "message_agent", "post_note"),
    *("read_notes", "recall", "lookup", "learn", "ask_user"),
)
# An expert's knowledge as it came, but for its topic and address.
KNOWLEDGE = {
    "project_id": None,
    "max_pages": 500,
    "max_usd": 0.5,
    "learn_with": "null",
    "removed": "[]",
    "weekly": False,
    "search_web": False,
    "max_code_files": 100,
}
# As they were and are when this was written: a migration does not follow later code.
# role: its description as it was, and as it is
SAYS = {
    "Coder": (
        "Writes and changes code.",
        "Writes and changes code: features, faults, refactoring, tests, data and models, "
        "databases, CI and dependencies.",
    ),
    "Researcher": (
        "Finds things out in the codebase and on the web, with a browser of its own.",
        "Finds things out in the project and on the web, and works out a plan or a design with its "
        "options.",
    ),
}
# role: what comes after its instructions
MORE = {
    "Coder": (
        " Asked only to tidy code or make it faster, run its tests, or the measurement, before you "
        "change anything and again after, and report both. Say plainly which step deletes or "
        "converts data, and how to undo it."
    ),
    "Tester": (
        " Asked about accessibility, hold the site to WCAG 2.2 AA, find the line in the code "
        "afterwards and name the criterion each finding fails. Asked about a model, put its "
        "numbers beside the previous model's and look for test data leaking into training."
    ),
    "Researcher": (
        " Where there is a choice, lay out the options with what each costs and risks, and say "
        "which you would take."
    ),
}


def _run(sql: str, **values):
    return op.get_bind().execute(sa.text(sql), values)


def _mark(column: str, value: str) -> str:
    """A value a role came with, shortened; its tools by name, whatever their order."""
    if column == "tools":
        value = " ".join(sorted(json.loads(value)))
    return hashlib.sha256(f"{column} {value}".encode()).hexdigest()[:10]


def _came(name: str, column: str, value: str) -> bool:
    return _mark(column, value) in (GONE | STAY | NEW).get(name, "").split()


def _plain(row: sa.RowMapping) -> bool:
    """Whether the user gave the role no model, limit, server or skill."""
    return (
        all(row[one] in (None, "null") for one in NONE)  # ("null": taken back by the user)
        and all(json.loads(row[one]) == [] for one in EMPTY)
        and not row["inside_cli"]
    )


def _leave(name: str, row: sa.RowMapping) -> None:
    """A role KOLONİ has no more: deleted where it is as it came, else the user's own."""
    parts = ("description", "instructions", "tools", "kind")
    if (
        all(_came(name, one, row[one]) for one in parts)
        and json.loads(row["knows"]) == []
        and _plain(row)
    ):
        _run("DELETE FROM roles WHERE id = :id", id=row["id"])
    else:
        _set(row, "builtin", False)


def _known(name: str, row: sa.RowMapping) -> str | None:
    """The id of the knowledge an expert came with; None where the user changed it or the role."""
    topic, address, does = EXPERTS[name]
    used = json.loads(row["knows"])
    if (
        not _plain(row)
        or (row["description"], row["instructions"]) != (KNOWS.format(topic), does)
        or (row["kind"], sorted(json.loads(row["tools"]))) != ("plan", sorted(EXPERT_TOOLS))
        or [one["mode"] for one in used] != ["full"]
    ):
        return None
    id_ = used[0]["knowledge_id"]
    found = _run("SELECT * FROM knowledge WHERE id = :id", id=id_).mappings().first()
    came = {**KNOWLEDGE, "topic": topic}
    if found is None or json.loads(found["sources"]) != [address]:
        return None
    # (no "learn with" is written as either)
    held = {one: found[one] if found[one] is not None else KNOWLEDGE.get(one) for one in came}
    return id_ if held == came else None


def _named(row: sa.RowMapping) -> str:
    """The name KOLONİ gave a built-in role."""
    return re.sub(r" \(built-in(?: \d+)?\)$", "", row["name"])


def _roles() -> list[tuple[str, sa.RowMapping]]:
    rows = _run("SELECT * FROM roles WHERE builtin").mappings().all()
    return [(_named(row), row) for row in rows]


def _set(row: sa.RowMapping, column: str, value) -> None:
    _run(f"UPDATE roles SET {column} = :value WHERE id = :id", value=value, id=row["id"])


def _none_makes() -> None:
    for row in _run("SELECT id, tools FROM roles").mappings().all():
        if MAKES in (tools := json.loads(row["tools"])):
            _set(row, "tools", json.dumps([one for one in tools if one != MAKES]))
    _run("DELETE FROM flags WHERE name = :name", name=f"tool_off:{MAKES}")


def upgrade() -> None:
    _run("DELETE FROM roles WHERE chat_id IS NOT NULL")
    for name, row in _roles():
        if name in GONE:
            _leave(name, row)
            continue
        was, now = SAYS.get(name, ("", ""))
        if was and row["description"] == was:
            _set(row, "description", now)
        if name in MORE and _came(name, "instructions", row["instructions"]):
            _set(row, "instructions", row["instructions"] + MORE[name])
        if name == "Coder" and _came(name, "tools", row["tools"]):
            tools = json.loads(row["tools"])
            at = tools.index("edit_file") + 1
            _set(row, "tools", json.dumps([*tools[:at], "show", *tools[at:]]))
    for name in EXPERTS:
        found = _run("SELECT * FROM roles WHERE name = :name AND NOT builtin", name=name)
        row = found.mappings().first()
        if row is None or (known := _known(name, row)) is None:
            continue
        _run("DELETE FROM roles WHERE id = :id", id=row["id"])
        others = _run("SELECT knows FROM roles").scalars().all()
        if not any(one["knowledge_id"] == known for held in others for one in json.loads(held)):
            _run("DELETE FROM knowledge WHERE id = :id", id=known)
    _none_makes()  # (last: the marks above know a role's tools as they came)
    with op.batch_alter_table("roles") as batch:
        batch.drop_constraint("fk_roles_chat", type_="foreignkey")
        for column in (*OF_A_CHAT, "created_by_agent"):
            batch.drop_column(column)


def downgrade() -> None:
    with op.batch_alter_table("roles") as batch:
        for column in OF_A_CHAT:
            batch.add_column(sa.Column(column, sa.String(32)))
        batch.create_foreign_key(
            "fk_roles_chat", "conversations", ["chat_id"], ["id"], ondelete="CASCADE"
        )
        batch.add_column(
            sa.Column("created_by_agent", sa.Boolean(), nullable=False, server_default=sa.false())
        )
    for name, row in _roles():
        if name in NEW:
            _leave(name, row)
            continue
        if name == "Lead" and "spawn_agent" in (tools := json.loads(row["tools"])):
            at = tools.index("spawn_agent") + 1
            _set(row, "tools", json.dumps([*tools[:at], MAKES, *tools[at:]]))
        was, now = SAYS.get(name, ("", ""))
        if was and row["description"] == now:
            _set(row, "description", was)
        words = row["instructions"].removesuffix(MORE.get(name, ""))
        if words != row["instructions"] and _came(name, "instructions", words):
            _set(row, "instructions", words)
        if name == "Coder":
            tools = json.dumps([one for one in json.loads(row["tools"]) if one != "show"])
            if _came(name, "tools", tools):
                _set(row, "tools", tools)
    for name, (topic, address, does) in EXPERTS.items():
        if (
            _run("SELECT 1 FROM roles WHERE lower(name) = lower(:name)", name=name).first()
            or _run("SELECT 1 FROM knowledge WHERE lower(topic) = lower(:t)", t=topic).first()
        ):
            continue
        role, known = uuid.uuid4().hex, uuid.uuid4().hex
        row = {**KNOWLEDGE, "id": known, "topic": topic, "sources": json.dumps([address])}
        _run(
            f"INSERT INTO knowledge ({', '.join(row)}, created_at) "
            f"VALUES (:{', :'.join(row)}, CURRENT_TIMESTAMP)",
            **row,
        )
        _run(
            "INSERT INTO roles (id, name, description, instructions, tools, builtin, "
            "kind, enabled, mcp, skills, knows, created_at, updated_at) VALUES "
            "(:id, :name, :says, :does, :tools, 0, 'plan', 1, '[]', '[]', :knows, "
            "CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
            id=role,
            name=name,
            says=KNOWS.format(topic),
            does=does,
            tools=json.dumps(EXPERT_TOOLS),
            knows=json.dumps([{"knowledge_id": known, "mode": "full"}]),
        )
