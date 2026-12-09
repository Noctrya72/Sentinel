"""Bounded HTTP checks for explicitly monitored public web URLs."""
from __future__ import annotations

import asyncio
import ipaddress
import socket
import time
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urljoin, urlsplit

import httpx

MAX_REDIRECTS = 5
MAX_CONCURRENT_CHECKS = 10
MAX_URLS_PER_RUN = 5_000
REQUEST_TIMEOUT_SECONDS = 12.0
DNS_TIMEOUT_SECONDS = 5.0
USER_AGENT = "Sentinel-URL-Monitor/0.1 (+local project maintenance)"


class BlockedTargetError(ValueError):
    """Raised when a URL resolves to a non-public or unsupported target."""


def _resolve_public_addresses(hostname: str, port: int) -> list[str]:
    """Resolve hostnames and reject non-public addresses before every request."""
    lowered = hostname.rstrip(".").lower()
    if lowered == "localhost" or lowered.endswith((".localhost", ".local", ".internal")):
        raise BlockedTargetError("Cible locale ou interne bloquée par Sentinel.")

    try:
        address = ipaddress.ip_address(lowered)
        addresses = [str(address)]
    except ValueError:
        try:
            records = socket.getaddrinfo(lowered, port, type=socket.SOCK_STREAM)
        except socket.gaierror as exc:
            raise OSError("Nom de domaine introuvable.") from exc
        addresses = list({record[4][0] for record in records})

    if not addresses:
        raise OSError("Aucune adresse IP trouvée pour ce domaine.")

    for value in addresses:
        address = ipaddress.ip_address(value.split("%", 1)[0])
        if not address.is_global:
            raise BlockedTargetError("Cible privée, locale ou réservée bloquée par Sentinel.")
    return addresses


def _validate_target(url: str) -> tuple[str, str, int]:
    if len(url) > 2_048:
        raise BlockedTargetError("URL trop longue pour être vérifiée.")
    try:
        parts = urlsplit(url)
        scheme = parts.scheme.lower()
        hostname = parts.hostname
        port = parts.port or (443 if scheme == "https" else 80)
    except ValueError as exc:
        raise BlockedTargetError("URL invalide.") from exc

    if scheme not in {"http", "https"} or not hostname:
        raise BlockedTargetError("Seules les URL HTTP et HTTPS publiques sont vérifiables.")
    if parts.username is not None or parts.password is not None:
        raise BlockedTargetError("Les URL avec identifiants intégrés ne sont pas vérifiées.")
    expected_port = 443 if scheme == "https" else 80
    if port != expected_port:
        raise BlockedTargetError("Seuls les ports Web standards (80 pour HTTP, 443 pour HTTPS) sont autorisés.")

    _resolve_public_addresses(hostname, port)
    return url, hostname, port


def _result(
    *, url: str, status: str, started: float, http_status_code: int | None = None,
    final_url: str | None = None, error_message: str | None = None,
) -> dict[str, Any]:
    return {
        "url": url,
        "status": status,
        "http_status_code": http_status_code,
        "final_url": final_url,
        "error_message": error_message,
        "checked_at": datetime.now(timezone.utc),
        "duration_ms": max(0, round((time.monotonic() - started) * 1000)),
    }


async def check_url(
    url: str,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> dict[str, Any]:
    """Check one URL without downloading its response body or following unsafe redirects."""
    started = time.monotonic()
    current_url = url
    redirect_count = 0

    try:
        timeout = httpx.Timeout(REQUEST_TIMEOUT_SECONDS, connect=5.0)
        async with httpx.AsyncClient(
            timeout=timeout,
            follow_redirects=False,
            trust_env=False,
            transport=transport,
            headers={"User-Agent": USER_AGENT, "Range": "bytes=0-0"},
        ) as client:
            while True:
                # DNS resolution is moved off the event loop so a slow resolver
                # cannot stall the API or the other concurrent URL checks.
                await asyncio.wait_for(
                    asyncio.to_thread(_validate_target, current_url),
                    timeout=DNS_TIMEOUT_SECONDS,
                )
                async with client.stream("GET", current_url) as response:
                    status_code = response.status_code
                    location = response.headers.get("location")

                if status_code in {301, 302, 303, 307, 308} and location:
                    if redirect_count >= MAX_REDIRECTS:
                        return _result(
                            url=url, status="redirect_error", started=started,
                            http_status_code=status_code, final_url=current_url,
                            error_message=f"Trop de redirections (limite : {MAX_REDIRECTS}).",
                        )
                    current_url = urljoin(current_url, location)
                    redirect_count += 1
                    continue

                result_status = "ok" if 200 <= status_code < 400 else "http_error"
                message = None if result_status == "ok" else f"Le serveur a répondu HTTP {status_code}."
                if 300 <= status_code < 400 and not location:
                    result_status = "redirect_error"
                    message = "Réponse de redirection sans en-tête Location."
                return _result(
                    url=url, status=result_status, started=started,
                    http_status_code=status_code, final_url=current_url,
                    error_message=message,
                )

    except BlockedTargetError as exc:
        return _result(
            url=url, status="blocked", started=started,
            final_url=current_url, error_message=str(exc),
        )
    except httpx.TimeoutException:
        return _result(
            url=url, status="timeout", started=started,
            final_url=current_url, error_message=f"Délai HTTP dépassé après {REQUEST_TIMEOUT_SECONDS:g} secondes.",
        )
    except TimeoutError:
        return _result(
            url=url, status="timeout", started=started,
            final_url=current_url, error_message=f"Délai de résolution DNS dépassé après {DNS_TIMEOUT_SECONDS:g} secondes.",
        )
    except (httpx.RequestError, httpx.InvalidURL, OSError, ValueError) as exc:
        return _result(
            url=url, status="network_error", started=started,
            final_url=current_url, error_message=str(exc)[:300] or "Erreur réseau.",
        )


async def check_urls(urls: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Check a bounded list concurrently while preserving each source reference."""
    if len(urls) > MAX_URLS_PER_RUN:
        raise ValueError(f"Une vérification est limitée à {MAX_URLS_PER_RUN} URL.")

    semaphore = asyncio.Semaphore(MAX_CONCURRENT_CHECKS)
    unique_urls = list(dict.fromkeys(item["url"] for item in urls))

    async def run_one(url: str) -> tuple[str, dict[str, Any]]:
        async with semaphore:
            return url, await check_url(url)

    outcomes = dict(await asyncio.gather(*(run_one(url) for url in unique_urls)))
    # One network request per distinct URL; preserve every source-file occurrence
    # in the saved history so the user can still find all references.
    return [
        {
            **outcomes[item["url"]],
            "file_path": item["file_path"],
            "line_number": item["line_number"],
            "monitored_url_id": item.get("id"),
        }
        for item in urls
    ]
