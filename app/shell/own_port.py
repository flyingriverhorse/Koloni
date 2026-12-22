"""KOLONİ's own port as a command line may reach it (2 of the Full access fix round, the owner): the
page and its API are served there, and a request to it with the page's key may raise a chat's level,
switch the judge off or change a provider - a Full access chat's agent would reach past its chat. So
no command line names it on this machine, at any level: `127.0.0.1`, `localhost` (and a name under
it), `[::1]`, `0.0.0.0`, this machine's own name, an address in a private range, and IPv4 in any
spelling an address parser takes (`127.1`, `0x7f000001`, `2130706433`, `0177.0.0.1`) - followed by
`:<port>`, or a word apart (`nc 127.0.0.1 8790`, `-Port 8790`). Exactly that port: any other is
the agent's own server.
shortcut: a port the line builds as it runs (`$((8000+790))`), or a host looked up by another name
(a hosts-file alias), is not read here; read it if one is seen."""

import functools
import ipaddress
import re
import socket

# A host, then its port: after `:`, or a word or two later (`nc host port`, `-p port`,
# `-Port port`, `Test-NetConnection host -Port port`; `ping host -n 5` names none).
# (each place a host may start, overlapping: `nc 127.0.0.1 8790` is "nc 127" too)
_PAIRED = re.compile(
    r"(?i)(?:^|(?<=[^\w.\-\[]))(?=(\[[0-9a-f:.]+\]|[\w.\-]+)(:|\s+(?:-{1,2}(?:p\w*|\w*port)\s+)?)(\d{1,5})(?!\d))"
)


@functools.cache
def _names() -> frozenset[str]:
    """This machine's own names (as a line may spell them)."""
    found = {"localhost", "localhost.localdomain", "ip6-localhost", "ip6-loopback"}
    for name in (socket.gethostname(), socket.getfqdn()):
        if name:
            found.update({name.casefold(), name.casefold().split(".")[0]})
    return frozenset(found)


def _number(part: str) -> int:
    """One part of an IPv4 address as `inet_aton` reads it: `0x` hex, a leading `0` octal."""
    if part[:2].lower() == "0x":
        return int(part, 16)
    return int(part, 8) if part[:1] == "0" and len(part) > 1 else int(part)


def _ipv4(host: str) -> ipaddress.IPv4Address | None:
    """An IPv4 address in any spelling `inet_aton` takes: 1 to 4 parts, each decimal, `0x` hex or
    `0` octal, the last filling the bytes left. None for none."""
    parts = host.split(".")
    if not 1 <= len(parts) <= 4:
        return None
    try:
        values = [_number(part) for part in parts]
    except ValueError:
        return None
    *head, last = values
    if any(not 0 <= one <= 255 for one in head) or not 0 <= last < 256 ** (5 - len(parts)):
        return None
    number = 0
    for one in head:
        number = number * 256 + one
    return ipaddress.IPv4Address(number * 256 ** (5 - len(parts)) + last)


def on_this_machine(host: str) -> bool:
    """Whether a host a line names is this machine, or may be (its network's private ranges)."""
    host = host.strip("[]").casefold().rstrip(".")
    if host in _names() or host.endswith(".localhost"):
        return True
    try:
        address: ipaddress.IPv4Address | ipaddress.IPv6Address | None = ipaddress.ip_address(host)
    except ValueError:
        address = _ipv4(host)
    if address is None:
        return False
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
        address = address.ipv4_mapped
    return (
        address.is_loopback or address.is_unspecified or address.is_private or address.is_link_local
    )


def reaches_port(line: str, port: int | None) -> bool:
    """Whether a line names KOLONİ's own `port` on this machine (`on_this_machine`)."""
    if not port:
        return False
    for found in _PAIRED.finditer(line):
        host, by, said = found[1], found[2], found[3]
        # (a bare number for a host: a whole IPv4 address only - `seq 0 8790`, `sed 1:8790p` no)
        bare = host.isdigit() and (by != ":" or int(host) < 256)
        if int(said) == port and not bare and on_this_machine(host):
            return True
    return False
