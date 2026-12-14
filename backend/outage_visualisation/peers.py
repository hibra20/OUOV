"""Which user holds the other end of a connection on this machine.

The entry address carries the key. On Linux it reaches the browser as an argument of a
process, which other users of the machine may read; whoever of them is faster than the
browser must still not get in. Linux lists every connection with its user.
"""

from __future__ import annotations

import os
import socket
import sys
from typing import Optional

_TABLES = ("/proc/net/tcp", "/proc/net/tcp6")
_MAPPED = "0000000000000000FFFF0000"  # an IPv4 address inside the IPv6 table


def _written(host: str, port: int) -> set[str]:
    """The address as the two tables write it."""
    value = f"{int.from_bytes(socket.inet_aton(host), sys.byteorder):08X}"
    return {f"{value}:{port:04X}", f"{_MAPPED}{value}:{port:04X}"}


def owner(table: str, peer: tuple[str, int], own: tuple[str, int]) -> Optional[int]:
    """The user of the socket at ``peer`` that is connected to ``own``; None if not listed."""
    theirs, ours = _written(*peer), _written(*own)
    for line in table.splitlines()[1:]:
        fields = line.split()
        if len(fields) > 7 and fields[1].upper() in theirs and fields[2].upper() in ours and fields[7].isdigit():
            return int(fields[7])
    return None


def same_user(peer, own) -> bool:
    """True if this user is on the other end, or if the system cannot be asked."""
    if not sys.platform.startswith("linux") or not peer or not own:
        return True
    asked = False
    for _ in range(3):  # the list can miss a line while other connections come and go
        for name in _TABLES:
            try:
                with open(name, encoding="ascii") as table:
                    found = owner(table.read(), tuple(peer), tuple(own))
            except (OSError, ValueError):
                continue
            asked = True
            if found is not None:
                return found == os.getuid()
    return not asked  # a connection that the system does not list is nobody we know
