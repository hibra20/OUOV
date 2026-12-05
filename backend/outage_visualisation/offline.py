"""Keep the program off the network: only the loopback interface of this machine.

An audit hook sees every socket the Python code opens, whichever library asks for it. It
cannot be removed again. The page in the browser is bound separately, by the content
security policy (see ``security``).
"""

from __future__ import annotations

import ipaddress
import sys


def _local(host) -> bool:
    if isinstance(host, bytes):
        host = host.decode("ascii", "replace")
    if host == "localhost":
        return True
    try:  # a name that merely begins like an address is a name
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _check(event: str, args: tuple) -> None:
    if not event.startswith("socket."):
        return
    if event in ("socket.connect", "socket.bind", "socket.sendto", "socket.sendmsg"):
        address = args[1]
        if not isinstance(address, tuple):  # a socket file, or a message on a connected socket
            return
        host = address[0]
    elif event in ("socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr"):
        host = args[0]
        if host is None:
            return
    elif event == "socket.getnameinfo":
        host = args[0][0]
    else:
        return
    if not _local(host):
        raise PermissionError(f"Netzwerkzugriff ist gesperrt: {event} {host!r}")


def forbid_network() -> None:
    sys.addaudithook(_check)
