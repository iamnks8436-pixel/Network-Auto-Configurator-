"""Tests for Persistent Encrypted PNETLab Authentication & Session Lifecycle."""
from concurrent.futures import ThreadPoolExecutor
import httpx
import pytest
from unittest.mock import patch

from app.integrations.pnetlab import PNETLabClient, PNETLabSettings, PNETLabReadinessState
from app.integrations.pnetlab.session_store import PNETLabSessionStore
from app.integrations.pnetlab.exceptions import PNETLabAuthenticationError


def _valid_handler(request: httpx.Request) -> httpx.Response:
    url = str(request.url)
    if "/api/auth" in url:
        if "token=tok_live_1" in request.headers.get("Cookie", "") or "token=tok_live_2" in request.headers.get("Cookie", ""):
            return httpx.Response(200, json={"code": 200, "status": "success", "data": {"username": "admin"}})
        return httpx.Response(412, json={"code": 412, "status": "unauthorized"})
    if "/api/labs/session/info" in url:
        return httpx.Response(200, json={"code": 200, "status": "success", "data": {"name": "Lab1"}})
    return httpx.Response(404)


def test_01_initial_auth_and_encrypted_persistence(tmp_path):
    """Verify initial CAPTCHA handoff persists encrypted session without plaintext cookies on disk."""
    store = PNETLabSessionStore(store_dir=tmp_path)
    c1 = PNETLabClient(PNETLabSettings(HOST="192.168.113.128", PORT=80), session_store=store)
    c1._http._transport = httpx.MockTransport(_valid_handler)

    ok = c1.complete_captcha_handoff(token="tok_live_1", session="sess_secret_abc", xsrf_token="xsrf_123")
    assert ok is True
    assert c1.is_authenticated is True

    # Encrypted file exists and does NOT contain plaintext secrets
    enc_bytes = (tmp_path / "pnetlab_session.enc").read_bytes()
    assert b"tok_live_1" not in enc_bytes
    assert b"sess_secret_abc" not in enc_bytes
    c1.close()


def test_02_session_persistence_across_backend_restarts_and_reloads(tmp_path):
    """Verify a fresh PNETLabClient (simulating backend restart / frontend reload) rehydrates session."""
    store = PNETLabSessionStore(store_dir=tmp_path)
    c1 = PNETLabClient(PNETLabSettings(HOST="192.168.113.128", PORT=80), session_store=store)
    c1._http._transport = httpx.MockTransport(_valid_handler)
    c1.complete_captcha_handoff(token="tok_live_1", session="sess_1", xsrf_token="xsrf_1")
    c1.close()

    # Simulate backend restart: brand-new client pointing at same encrypted store
    c2 = PNETLabClient(PNETLabSettings(HOST="192.168.113.128", PORT=80), session_store=store)
    c2._http._transport = httpx.MockTransport(_valid_handler)
    assert c2.is_authenticated is True
    assert c2.session_info.username == "admin"

    # Simulate frontend reload calling readiness
    with patch.object(c2.readiness._health_checker, "check_tcp_port", return_value=(True, 1.5)):
        with patch.object(c2.readiness._health_checker, "check_http_service", return_value=(True, 200, "Apache")):
            rep = c2.check_readiness()
    assert rep.state == PNETLabReadinessState.AUTHENTICATED

    # Reuse authenticated session for API request
    info = c2.get("/api/labs/session/info")
    assert info["data"]["name"] == "Lab1"
    c2.close()


def test_03_expired_session_detection_and_invalidation(tmp_path):
    """Verify server-side expiry (412/401) transitions state to 'session expired' and clears store."""
    store = PNETLabSessionStore(store_dir=tmp_path)
    c = PNETLabClient(PNETLabSettings(HOST="192.168.113.128", PORT=80), session_store=store)
    c._http._transport = httpx.MockTransport(_valid_handler)
    c.complete_captcha_handoff(token="tok_live_1")
    assert (tmp_path / "pnetlab_session.enc").is_file()

    # Server now rejects token as expired
    c._http._transport = httpx.MockTransport(
        lambda req: httpx.Response(412, json={"code": 412, "status": "unauthorized"})
    )
    with patch.object(c.readiness._health_checker, "check_tcp_port", return_value=(True, 2.0)):
        with patch.object(c.readiness._health_checker, "check_http_service", return_value=(True, 200, "Apache")):
            rep = c.check_readiness()

    assert rep.state == PNETLabReadinessState.SESSION_EXPIRED
    assert rep.is_authenticated is False
    assert c.is_authenticated is False
    assert not (tmp_path / "pnetlab_session.enc").exists()
    c.close()


def test_04_invalid_session_rejection_and_reauth_replacement(tmp_path):
    """Verify invalid session is rejected with rollback, and valid re-auth replaces persisted session."""
    store = PNETLabSessionStore(store_dir=tmp_path)
    c = PNETLabClient(PNETLabSettings(HOST="192.168.113.128", PORT=80), session_store=store)
    c._http._transport = httpx.MockTransport(_valid_handler)

    with pytest.raises(PNETLabAuthenticationError):
        c.complete_captcha_handoff(token="bad_token_xyz")
    assert c.is_authenticated is False
    assert not (tmp_path / "pnetlab_session.enc").exists()

    # Valid re-auth
    assert c.complete_captcha_handoff(token="tok_live_2") is True
    assert c.is_authenticated is True
    assert "tok_live_2" not in str(c.session_info)
    c.close()


def test_05_concurrent_requests_share_persisted_session(tmp_path):
    """Verify concurrent threads safely reuse the same authenticated session."""
    store = PNETLabSessionStore(store_dir=tmp_path)
    c = PNETLabClient(PNETLabSettings(HOST="192.168.113.128", PORT=80), session_store=store)
    c._http._transport = httpx.MockTransport(_valid_handler)
    c.complete_captcha_handoff(token="tok_live_1", xsrf_token="xsrf_1")

    def _call(_i: int) -> str:
        c.auth.ensure_authenticated()
        return c.get("/api/labs/session/info")["data"]["name"]

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(_call, range(12)))
    assert all(r == "Lab1" for r in results)
    c.close()

