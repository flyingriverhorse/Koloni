"""A chat's Candidates entry on its turn (`Run.teams`), as 0.1.11 to 0.1.14 wrote it for the user's
`/candidates` and `/evolve` - with Plan first on, the plans' pick card's too. None is written since
0.2.0 (`app.agent.chat_candidates`: ordinary agents); an older turn's is still read and drawn."""

from app.db.models import Run

# The entry's team: none of the user's (a team's id is 32 hex characters: never this).
CANDIDATES_TEAM = "koloni-candidates"


def wish_of(run: Run | None) -> dict | None:
    """The Run's Candidates entry; None: its message asked for none."""
    return next(
        (one for one in (run.teams if run else None) or [] if one["team_id"] == CANDIDATES_TEAM),
        None,
    )
