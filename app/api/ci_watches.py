"""The route of a watch of GitHub's checks (watch_ci): the user's Stop. The Orchestrator starts one
(`app.agent.ci_watch_mixin`), and the chat's snapshot lists those that go on."""

from fastapi import APIRouter, Depends, HTTPException, Request

from app.api.deps import require_own_origin
from app.db.turn_models import CiWatch

router = APIRouter(prefix="/api/ci-watches", tags=["runs"])


@router.post("/{watch_id}/stop", status_code=204, dependencies=[Depends(require_own_origin)])
async def stop_watch(watch_id: str, request: Request):
    """KOLONİ watches these checks no more: no note comes of it, and no answer wakes. Nothing on
    GitHub changes. 409 where it is over, or there is none by that id."""
    if not request.app.state.runner.end_watches(CiWatch.id == watch_id):
        raise HTTPException(409, "these checks are watched no more")
