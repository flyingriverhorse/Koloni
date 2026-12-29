"""The web addresses a source of the Memory page is read from (`knowledge._Site`): which site and
section one stands for, which page of a list comes first, and how the address a page moved to may
be said. Plain functions: they ask for nothing."""

import re
from urllib.parse import unquote, urlsplit, urlunsplit

from app.toolbox import web

# A page's own name at a path's end (`/docs/index.html`): its folder is what is read. Any other
# dot is a name's (`/some.user`, `/docs/v1.2`).
PAGE_ENDS = (".html", ".htm", ".md", ".txt", ".php")
LISTS = ("/llms.txt", "/llms-full.txt")  # (a site's own lists of its pages: no page themselves)


def scope(url: str) -> tuple[str, str]:
    """The site (as `web.rule_of` names it) and the path a source is read under: its folder
    where the address ends in a page's name (`/docs/index.html` reads `/docs`)."""
    path = unquote(urlsplit(url).path).rstrip("/")
    return web.rule_of(url), path.rsplit("/", 1)[0] if path.lower().endswith(PAGE_ENDS) else path


def under(url: str, site: str, prefix: str) -> bool:
    """On the site, and under its path at a part's end: `/pay` holds `/pay/x`, not `/payout` -
    nor `/pay/../admin`, written so or as `%2e%2e` (a server reads it as `/admin`)."""
    try:
        if web.rule_of(url) != site:
            return False
    except web.WebError:
        return False
    path = unquote(urlsplit(url).path) or "/"
    if any(part in (".", "..") for part in path.split("/")):
        return False
    return not prefix or path == prefix or path.startswith(prefix + "/")


def plain(url: str) -> str:
    """An address without its #part: one page, however it is linked."""
    return urlunsplit(urlsplit(url)._replace(fragment=""))


def given_first(given: str, listed: list[str]) -> list[str]:
    """A list's pages in its order, but the one whose address the user gave first: the limits may
    leave the last ones out. One given by its page's name is read though the list leaves it out.
    shortcut: a list that writes that page another way (`/docs/` for `/docs/index.html`) has it
    read twice."""
    path = unquote(urlsplit(given).path).lower()
    first = [one for one in listed if plain(one).rstrip("/") == plain(given).rstrip("/")]
    if not first and path.endswith(PAGE_ENDS) and not path.endswith(LISTS):
        first = [given]
    return list(dict.fromkeys([*first, *listed]))


def moved(given: str, to: str) -> str:
    """Why a source is not read whose address now redirects out of its site or section, and what
    to do. An agent reads this outside the frame and a server chose `to`: it is said only where it
    is a plain host and a short plain path, the host alone where only that is."""
    host = web._named(web.rule_of(to))
    path = urlsplit(to).path
    if host and not urlsplit(to).query and re.fullmatch(r"[A-Za-z0-9._~/-]{0,100}", path):
        whole = f"{host if '://' in host else f'https://{host}'}{path}"
        return f"{given} now leads to {whole}: write that address instead"
    return (
        f"{given} now leads to another address{f' on {host}' if host else ''}: open it in your "
        "browser and write the address you land on instead"
    )
