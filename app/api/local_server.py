"""The model server on this machine. What starts, stops or sets it is only the
user's, from the app's own page (`require_own_origin`): an agent's command against the app's
address can neither start a program nor choose one."""

from fastapi import APIRouter, Depends, HTTPException, Request

from app.api.deps import require_origin, require_own_origin
from app.llm.local_server import Busy, LocalServer, NotStarted
from app.shapes.schemas_models import LocalServerIn, LocalServerOut

router = APIRouter(prefix="/api/local-server", tags=["local-server"])
OWN = [Depends(require_own_origin)]


def _server(request: Request) -> LocalServer:
    """The app's local model server."""
    return request.app.state.local_server


@router.get("", response_model=LocalServerOut, dependencies=[Depends(require_origin)])
async def local_server(request: Request):
    """The model server's status."""
    return await _server(request).status()


@router.put("", response_model=LocalServerOut, dependencies=OWN)
async def set_local_server(body: LocalServerIn, request: Request):
    """Kept for the next Start; one that runs goes on as it was started."""
    server = _server(request)
    server.save(body.executable, body.args)
    return await server.status()


async def _run(request: Request, action: str) -> dict:
    """Start, stop or restart the server; 409 if it runs already, 422 where it cannot start.
    Unless it was stopped, the clients forget what they learned of the model served."""
    server = _server(request)
    try:
        await getattr(server, action)()
    except Busy:
        raise HTTPException(409, "the server is already running; Restart starts it anew") from None
    except NotStarted as exc:
        raise HTTPException(422, str(exc)) from None
    if action != "stop":
        # Another model or window may be served now: what the clients learned is asked again.
        request.app.state.providers.forget()
    return await server.status()


@router.post("/start", response_model=LocalServerOut, dependencies=OWN)
async def start(request: Request):
    """Start the model server."""
    return await _run(request, "start")


@router.post("/stop", response_model=LocalServerOut, dependencies=OWN)
async def stop(request: Request):
    """Stop the model server."""
    return await _run(request, "stop")


@router.post("/restart", response_model=LocalServerOut, dependencies=OWN)
async def restart(request: Request):
    """Start the model server anew."""
    return await _run(request, "restart")
