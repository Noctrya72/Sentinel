from __future__ import annotations

import httpx
import pytest

from sentinel_api import url_checker


@pytest.mark.anyio
async def test_http_404_is_recorded_as_http_error(monkeypatch):
    monkeypatch.setattr(
        url_checker, "_resolve_public_addresses", lambda hostname, port: ["93.184.216.34"]
    )

    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.headers.get("range") == "bytes=0-0"
        return httpx.Response(404, request=request)

    result = await url_checker.check_url(
        "https://example.com/missing",
        transport=httpx.MockTransport(handler),
    )

    assert result["status"] == "http_error"
    assert result["http_status_code"] == 404
    assert "HTTP 404" in result["error_message"]


@pytest.mark.anyio
async def test_private_redirect_is_blocked(monkeypatch):
    def resolve(hostname: str, port: int) -> list[str]:
        if hostname == "127.0.0.1":
            raise url_checker.BlockedTargetError("local blocked")
        return ["93.184.216.34"]

    monkeypatch.setattr(url_checker, "_resolve_public_addresses", resolve)

    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"Location": "http://127.0.0.1/admin"}, request=request)

    result = await url_checker.check_url(
        "https://example.com/redirect",
        transport=httpx.MockTransport(handler),
    )

    assert result["status"] == "blocked"
    assert result["final_url"] == "http://127.0.0.1/admin"


@pytest.mark.anyio
async def test_local_ip_is_blocked_before_request(monkeypatch):
    result = await url_checker.check_url("http://127.0.0.1/health")
    assert result["status"] == "blocked"


@pytest.mark.anyio
async def test_public_redirect_chain_is_followed_and_final_url_is_saved(monkeypatch):
    monkeypatch.setattr(
        url_checker, "_resolve_public_addresses", lambda hostname, port: ["93.184.216.34"]
    )

    async def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/old":
            return httpx.Response(301, headers={"Location": "/new"}, request=request)
        return httpx.Response(200, request=request)

    result = await url_checker.check_url(
        "https://example.com/old",
        transport=httpx.MockTransport(handler),
    )

    assert result["status"] == "ok"
    assert result["http_status_code"] == 200
    assert result["final_url"] == "https://example.com/new"


@pytest.mark.anyio
async def test_timeout_is_reported_without_raising(monkeypatch):
    monkeypatch.setattr(
        url_checker, "_resolve_public_addresses", lambda hostname, port: ["93.184.216.34"]
    )

    async def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("simulated timeout", request=request)

    result = await url_checker.check_url(
        "https://example.com/slow",
        transport=httpx.MockTransport(handler),
    )

    assert result["status"] == "timeout"
    assert "Délai HTTP dépassé" in result["error_message"]


@pytest.mark.anyio
async def test_duplicate_urls_are_checked_once_but_keep_all_source_references(monkeypatch):
    calls = []

    async def fake_check_url(url):
        calls.append(url)
        return {
            "url": url,
            "status": "ok",
            "http_status_code": 200,
            "final_url": url,
            "error_message": None,
            "checked_at": "2026-12-07T00:00:00+00:00",
            "duration_ms": 1,
        }

    monkeypatch.setattr(url_checker, "check_url", fake_check_url)
    result = await url_checker.check_urls([
        {"url": "https://example.com", "file_path": "a.js", "line_number": 1, "id": "1"},
        {"url": "https://example.com", "file_path": "b.js", "line_number": 4, "id": "2"},
    ])

    assert calls == ["https://example.com"]
    assert len(result) == 2
    assert {item["file_path"] for item in result} == {"a.js", "b.js"}


@pytest.mark.anyio
async def test_dns_resolution_timeout_is_reported_without_raising(monkeypatch):
    import time

    monkeypatch.setattr(url_checker, "DNS_TIMEOUT_SECONDS", 0.01)
    monkeypatch.setattr(url_checker, "_validate_target", lambda url: time.sleep(0.1))

    result = await url_checker.check_url("https://slow-dns.example")

    assert result["status"] == "timeout"
    assert "résolution DNS" in result["error_message"]
