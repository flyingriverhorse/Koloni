"""Helpers the re-aimed tests share, kept when the recipe tests that had them went (0.2.1)."""


def by_call(snap):
    """Each spawn call's (status, result), in order."""
    return [(t["status"], t["result"]) for t in snap["tool_calls"] if t["name"] == "spawn_agent"]


def asked(snap):
    """The question a snapshot's chat waits on, None where none."""
    return next((q for q in snap["questions"] if q["status"] == "pending"), None)
