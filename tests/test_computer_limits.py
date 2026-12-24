"""0.2.2: what no agent opens or uses on the user's computer, and which programs are the chat's own:
the decisions in code, by the shapes of each system on every system."""

import pytest

from app.agent.computer_mixin import _never_opened


@pytest.mark.parametrize("spelt", [str, lambda path: path.as_posix()], ids=["own", "posix"])
def test_every_quoted_path_of_a_file_dialog_is_read(tmp_path, spelt):
    secret, fine, other = (f'"{spelt(tmp_path / name)}"' for name in (".env", "a.txt", "b c.txt"))
    for one in (
        f"{secret} {fine}",
        f"{fine} {secret}",
        f"{fine} {secret} {other}\n",
        f"{fine}{secret}",
        f"{fine} {secret[:-1]}",
    ):
        assert "never opened" in _never_opened(one, tmp_path / "runtime"), one
    # (a text that names one is no file dialog's)
    for one in (f"{fine} {other}", f"load_dotenv({secret})", f"see {secret} and {fine}", '"', '""'):
        assert not _never_opened(one, tmp_path / "runtime"), one
