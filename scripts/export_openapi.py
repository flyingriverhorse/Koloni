"""Write the app's OpenAPI document as JSON to the path given as the first argument.
The app is made on a temporary runtime folder, so the user's runtime folder (their database)
is not touched. The keys are sorted, so the same API gives the same file.
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import load_settings  # noqa: E402
from app.main import create_app  # noqa: E402

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    app = create_app(load_settings({"KOLONI_RUNTIME_ROOT": tmp}))
    out = Path(sys.argv[1])
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n", encoding="utf-8")
