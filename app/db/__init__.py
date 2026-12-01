"""The database layer: the tables, the engine and its migrations. Importing it puts every table
on `Base.metadata`."""

from app.db.away_models import Parked as Parked  # (on `Base.metadata` with the models)
from app.db.git_models import GitDiscard as GitDiscard  # (as `Parked`)
from app.db.judge_models import JudgeAllowed as JudgeAllowed  # (as `Parked`)
from app.db.settings_models import AppSettings as AppSettings  # (as `Parked`)
