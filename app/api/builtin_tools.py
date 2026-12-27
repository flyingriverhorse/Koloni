"""KOLONİ's own tools switched on or off on the Tools page: one switched off is
offered to no agent, whatever its role lists. Switching is taken only from the app's own page."""

import sys
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.api.deps import get_session, require_own_origin
from app.computer import macos
from app.db.models import Flag
from app.shapes.schemas import BuiltinToolIn, BuiltinToolOut
from app.teams.roles import COMPUTER_WAY, GOES_WITH, OFF, computer_way, switches, tools_off
from app.workspace import opening
from app.workspace.views import Refused

router = APIRouter(prefix="/api/builtin-tools", tags=["builtin tools"])


class ComputerLackOut(BaseModel):
    """A permission of macOS' KOLONİ has not: its name for the page that gives it, and what does not
    go without it."""

    permission: str
    why: str


class ComputerAccessOut(BaseModel):
    """What the system lets KOLONİ do with the computer (`computer_*`)."""

    experimental: bool
    lacks: list[ComputerLackOut] | None  # None: it could not be asked


@router.get("", response_model=list[BuiltinToolOut])
def builtin_tools(session: Session = Depends(get_session)):
    """Each tool that can be switched here, and whether it is on."""
    off = tools_off(session)
    return [
        {
            "name": name,
            "on": name not in off,
            "held_by": next((other for other in GOES_WITH.get(name, ()) if other in off), None),
        }
        for name in switches()
    ]


@router.get("/computer/access", response_model=ComputerAccessOut)
def computer_access():
    """Whether the computer tools are experimental here (on a Mac), and which of macOS' permissions
    KOLONİ has not. Only looked at: macOS asks the user nothing."""
    if sys.platform != "darwin":
        return {"experimental": False, "lacks": []}
    lacks = macos.lacking()
    said = None if lacks is None else [{"permission": k, "why": v} for k, v in lacks.items()]
    return {"experimental": True, "lacks": said}


@router.post(
    "/computer/settings/{permission}",
    status_code=204,
    dependencies=[Depends(require_own_origin)],
)
def open_settings(permission: str):
    """Opens the page of System Settings where the user gives KOLONİ that permission; 404 for
    another, or elsewhere than on a Mac."""
    if sys.platform != "darwin" or permission not in macos.SETTINGS:
        raise HTTPException(404, "no such page of this system's settings")
    try:
        opening.start(["/usr/bin/open", macos.SETTINGS[permission]])
    except Refused as refused:
        raise HTTPException(refused.status, str(refused)) from None


class ComputerWay(BaseModel):
    """Where agents work at the computer: behind the user's windows, in front, or each time as the
    agent judges ("own")."""

    way: Literal["own", "behind", "front"]


@router.get("/computer/way", response_model=ComputerWay)
def way_at_the_computer(session: Session = Depends(get_session)):
    """Where agents work at the computer."""
    return {"way": computer_way(session) or "own"}


@router.put("/computer/way", response_model=ComputerWay, dependencies=[Depends(require_own_origin)])
def set_way_at_the_computer(body: ComputerWay, session: Session = Depends(get_session)):
    """Say where agents work at the computer, from their next step on."""
    if body.way == "own":
        session.execute(delete(Flag).where(Flag.name == COMPUTER_WAY))
    else:
        session.merge(Flag(name=COMPUTER_WAY, value=body.way))
    session.commit()
    return body


@router.put(
    "/{name}", response_model=list[BuiltinToolOut], dependencies=[Depends(require_own_origin)]
)
def switch_tool(name: str, body: BuiltinToolIn, session: Session = Depends(get_session)):
    """Switch one of the tools on or off; 404 for a name that is not switched here.
    Answers with every tool's state."""
    if name not in switches():
        raise HTTPException(404, f"{name} is not one of the tools switched here")
    if body.on:
        session.execute(delete(Flag).where(Flag.name == OFF + name))
    else:
        # (merge: a second click before the first is answered finds the row, and keeps it)
        session.merge(Flag(name=OFF + name, value="1"))
    session.commit()
    return builtin_tools(session)
