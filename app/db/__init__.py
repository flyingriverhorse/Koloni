"""The database layer: the tables, the engine and its migrations. Importing it puts every table
on `Base.metadata`."""

from app.db.canvas_models import CanvasReading as CanvasReading
from app.db.canvas_models import CanvasRevision as CanvasRevision  # (as `GitDiscard`)
from app.db.git_models import GitDiscard as GitDiscard  # (on `Base.metadata` with the models)
from app.db.judge_models import JudgedRead as JudgedRead  # (as `GitDiscard`)
from app.db.settings_models import AppSettings as AppSettings  # (as `GitDiscard`)
