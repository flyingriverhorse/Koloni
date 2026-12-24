"""0.2.2: what no agent opens or uses on the user's computer, and which programs are the chat's own:
the decisions in code, by the shapes of each system on every system."""

import pytest

from app.agent.computer_mixin import _never_opened
from app.computer import base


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


@pytest.mark.parametrize("scheme", ["https://", ""])  # (an address bar may leave it out)
@pytest.mark.parametrize(
    ("address", "refused"),
    [
        *[
            (one, True)
            for one in (
                *("passwords.google.com", "passwords.google.com/checkup?hl=tr"),
                *("vault.bitwarden.com/#/vault", "vault.bitwarden.eu", "Vault.Bitwarden.com:443/"),
                *("my.1password.com/home", "my.1password.eu", "acme.1password.ca/signin"),
                *("acme.1password.com", "acme.ent.1password.com/home"),
                *("lastpass.com/vault/", "www.lastpass.com/vault?ac=1", "lastpass.eu/vault"),
                *("app.dashlane.com/logins", "pass.proton.me/u/0", "keepersecurity.com/vault/#"),
                "keepersecurity.eu/vault",
            )
        ],
        *[
            (one, False)
            for one in (
                *("bitwarden.com/pricing", "bitwarden.com/help/vault.bitwarden.com"),
                *("1password.com", "www.1password.com", "support.1password.com/import"),
                *("developer.1password.com/docs", "blog.1password.com", "status.1password.com"),
                *("lastpass.com", "www.lastpass.com/features/vault", "lastpass.com/vault-guide"),
                *("www.dashlane.com", "proton.me/pass", "keepersecurity.com/vault-security.html"),
                *("google.com/search?q=passwords.google.com", "vault.bitwarden.com.example.org"),
                "my-vault.example/https://my.1password.com",
            )
        ],
    ],
)
def test_a_web_page_that_keeps_passwords_is_used_by_nobody_and_its_makers_site_is(
    scheme, address, refused
):
    one = base.Target(path="x", title="a page", address=scheme + address)
    assert base.never(one, 8790) == (base.KEEPER if refused else None)
