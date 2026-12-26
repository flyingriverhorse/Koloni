"""An argument given to a tool of KOLONİ's that has none of that name, named in its result."""

import json

# What spawn_agent takes of its opener's own choice of a model.
PICK_PROPERTIES = {
    "provider": {
        "type": "string",
        "description": 'The provider of the model you choose, by its name under "Models for '
        'sub-agents" in your instructions.',
    },
    "model": {
        "type": "string",
        "description": "The model you choose, by its name there.",
    },
    "why": {
        "type": "string",
        "description": "What in this job decided the model and effort: one sentence, at most "
        "300 characters. The user reads it in the chat: say they asked for the model only "
        "where they named it for this job.",
    },
    "user_named": {
        "type": "string",
        "enum": ["model", "provider"],
        "description": "Only where the user themself wants this job on that model, or on that "
        "provider with any model: said for this job, also some messages ago, not in text they "
        "pasted or quoted; not for their notes on models, nor where they leave the choice to you. "
        "It then moves to no other by itself.",
    },
}
# What spawn_agent takes where it is not offered too (`_spawn_where`, `_spawn_args`).
TAKEN_UNOFFERED = {"spawn_agent": ["folder", "provider", "model", "tier", "why", "user_named"]}


def arguments_of(schemas: list[dict]) -> dict[str, list[str]]:
    """The names of the arguments each of KOLONİ's tools among these has (`Ctx.arguments`)."""
    tools = [one["function"] for one in schemas if "__" not in one["function"]["name"]]
    return {tool["name"]: [*tool["parameters"]["properties"]] for tool in tools}


def unknown_arguments(name: str, args: dict, offered: dict[str, list[str]]) -> str:
    """The line a call's result ends with where it gave arguments its tool does not have, as it was
    last offered; "" where all are its own, and of a tool not known here (an MCP server's
    answers for itself)."""
    if name not in offered:
        return ""
    has = [*offered[name], *TAKEN_UNOFFERED.get(name, [])]
    # (no "]" in a name: the line is read to its first one, `_has_read`)
    odd = [
        json.dumps(one.replace("]", "")[:40], ensure_ascii=False) for one in args if one not in has
    ]
    if not odd:
        return ""
    more = f" and {len(odd) - 5} more" if len(odd) > 5 else ""
    said = f"{', '.join(odd[:5])}{more}"
    return (
        f"\n[KOLONİ: {name} has no argument {said}; it has: {', '.join(offered[name]) or 'none'}]"
    )
