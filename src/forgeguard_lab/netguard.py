"""Refuse to connect lab clients (HMI, injector) to anything outside the isolated lab."""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse

LAB_HOSTNAMES = {"localhost", "replay", "mosquitto", "forgeguard", "hmi", "injector"}


class NotALabTarget(Exception):
    pass


def require_lab_target(url_or_host: str) -> str:
    """Return the host if it is loopback, private (RFC 1918) or a lab service name."""
    host = urlparse(url_or_host).hostname if "://" in url_or_host else url_or_host
    if not host:
        raise NotALabTarget(f"no host in {url_or_host!r}")
    if host in LAB_HOSTNAMES:
        return host
    try:
        addrs = {ai[4][0] for ai in socket.getaddrinfo(host, None)}
    except socket.gaierror as e:
        raise NotALabTarget(f"cannot resolve {host!r}") from e
    for a in addrs:
        ip = ipaddress.ip_address(a)
        if not (ip.is_loopback or ip.is_private) or ip.is_multicast:
            raise NotALabTarget(f"{host} resolves to {a}, which is not a private lab address")
    return host
