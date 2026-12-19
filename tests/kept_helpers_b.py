"""Helpers the re-aimed tests share, kept when the recipe tests that had them went (0.2.1)."""


def by_call(snap):
    """Each spawn call's (status, result), in order."""
    return [(t["status"], t["result"]) for t in snap["tool_calls"] if t["name"] == "spawn_agent"]
