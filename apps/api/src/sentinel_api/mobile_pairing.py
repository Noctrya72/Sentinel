"""Local-network mobile pairing helpers for Sentinel.

Pairing codes are short-lived and stored only as SHA-256 hashes. Device API
credentials are independent, revocable and also stored only as hashes.
"""
from __future__ import annotations

import hashlib
import ipaddress
import secrets
import socket
from datetime import datetime, timezone
from urllib.parse import urlsplit

PAIRING_TTL_SECONDS = 180


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def token_hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def new_secret() -> str:
    return secrets.token_urlsafe(32)


def get_lan_addresses(port: int) -> list[dict[str, str]]:
    """Return unique private IPv4 addresses usable on a trusted local LAN."""
    found: set[str] = set()
    try:
        records = socket.getaddrinfo(socket.gethostname(), None, family=socket.AF_INET)
    except OSError:
        records = []
    # Add the interface selected for the default route as well; on some Windows
    # installations the host name resolves only to loopback.
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("192.0.2.1", 9))
            route_address = probe.getsockname()[0]
            records = [*records, (None, None, None, None, (route_address, 0))]
    except OSError:
        pass

    for record in records:
        address = record[4][0]
        try:
            parsed = ipaddress.IPv4Address(address)
        except ValueError:
            continue
        octets = str(parsed).split(".")
        is_rfc1918 = (
            octets[0] == "10"
            or (octets[0] == "172" and 16 <= int(octets[1]) <= 31)
            or (octets[0] == "192" and octets[1] == "168")
        )
        if is_rfc1918 and not parsed.is_loopback and not parsed.is_link_local:
            found.add(str(parsed))
    return [
        {"host": address, "url": f"http://{address}:{port}"}
        for address in sorted(found)
    ]


def validate_server_url(value: str) -> str:
    parsed = urlsplit(value)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("Adresse du serveur Sentinel invalide.")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("L'adresse du serveur contient des éléments interdits.")
    try:
        port = parsed.port
    except ValueError as exc:
        raise ValueError("Port du serveur invalide.") from exc
    if port is not None and not 1 <= port <= 65535:
        raise ValueError("Port du serveur invalide.")
    return value.rstrip("/")
