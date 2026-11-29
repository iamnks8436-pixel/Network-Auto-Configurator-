"""Unit and Mock Integration Tests for PNETLab Client & Session Manager.

Tests offline functionality, mocking all network calls to ensure 100% test pass
rate without requiring the PNETLab virtual machine to be powered on.
Tests cover all 12 specific scenarios required by Task 13.2.
"""
from datetime import datetime, timezone, timedelta
import pytest
import httpx

from app.integrations.pnetlab.config import PNETLabSettings
from app.integrations.pnetlab.exceptions import (
    PNETLabError,
    PNETLabConnectionError,
    PNETLabTLSVerificationError,
    PNETLabConfigurationError,
    PNETLabAuthenticationError,
    PNETLabCaptchaRequiredError,
    PNETLabSessionExpiredError,
    PNETLabAPIError,
)
from app.integrations.pnetlab.models import (
    PNETLabAuthMode,
    PNETLabHealthStatus,
    PNETLabCaptchaHandoff,
)
from app.integrations.pnetlab.client import PNETLabClient
from app.integrations.pnetlab.auth import PNETLabAuthManager
from app.integrations.pnetlab.health import PNETLabHealthChecker


# ---------------------------------------------------------------------------
# Test 1: HTTP Client Initialization
# ---------------------------------------------------------------------------
def test_01_http_client_initialization():
    """Verify HTTP client initializes with default security settings."""
    settings = PNETLabSettings(
        HOST="192.168.113.128",
        PORT=80,
        USE_HTTPS=False,
        VERIFY_TLS=True,
        CONNECT_TIMEOUT_SEC=3.5,
        REQUEST_TIMEOUT_SEC=8.0,
    )
    client = PNETLabClient(settings)

    assert client._settings.effective_base_url == "http://192.168.113.128:80"
    assert client._settings.VERIFY_TLS is True
    assert client.is_authenticated is False
    assert client.auth.auth_mode == PNETLabAuthMode.UNAUTHENTICATED
    client.close()


# ---------------------------------------------------------------------------
# Test 2: Successful Automated Authentication
# ---------------------------------------------------------------------------
def test_02_successful_automated_authentication():
    """Verify complete 3-step login workflow with CSRF cookie handling and session validation."""
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        # Step 1: GET offline login view
        if "/store/public/auth/login/offline" in url:
            headers = [
                ("Set-Cookie", "XSRF-TOKEN=test_xsrf_token_123; path=/"),
                ("Set-Cookie", "_session=test_laravel_session_456; path=/; httponly"),
            ]
            return httpx.Response(200, headers=headers, text="<html>Login</html>")

        # Step 2: POST credentials
        if "/store/public/auth/login/login" in url:
            # Check CSRF header
            assert request.headers.get("X-XSRF-TOKEN") == "test_xsrf_token_123"
            headers = [("Set-Cookie", "token=pnetlab_jwt_token_789; path=/")]
            return httpx.Response(200, headers=headers, json={"result": True, "message": "Success", "data": "OK"})

        # Step 3: GET /api/auth validation probe
        if "/api/auth" in url:
            return httpx.Response(200, json={"code": 200, "status": "success", "data": {"username": "admin"}})

        return httpx.Response(404, json={"code": 404, "status": "fail"})

    settings = PNETLabSettings(USERNAME="admin", PASSWORD="secretpassword")
    client = PNETLabClient(settings)
    client._http._transport = httpx.MockTransport(handler)

    success = client.login("admin", "secretpassword")
    assert success is True
    assert client.is_authenticated is True
    assert client.auth.auth_mode == PNETLabAuthMode.AUTOMATED
    assert "token" in client.session_info.cookies_present
    assert "_session" in client.session_info.cookies_present
    client.close()


# ---------------------------------------------------------------------------
# Test 3: Failed Authentication (Invalid Credentials & CAPTCHA Barrier)
# ---------------------------------------------------------------------------
def test_03_failed_authentication_invalid_credentials():
    """Verify rejection when credentials are invalid."""
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "/store/public/auth/login/offline" in url:
            return httpx.Response(200, headers=[("Set-Cookie", "XSRF-TOKEN=tok; path=/")])
        if "/store/public/auth/login/login" in url:
            return httpx.Response(200, json={"result": False, "message": "ERROR", "data": "Wrong username or password"})
        return httpx.Response(404)

    client = PNETLabClient()
    client._http._transport = httpx.MockTransport(handler)

    with pytest.raises(PNETLabAuthenticationError) as exc_info:
        client.login("admin", "wrongpassword")
    assert "Wrong username or password" in str(exc_info.value)
    assert client.is_authenticated is False
    client.close()


def test_03b_failed_authentication_captcha_barrier():
    """Verify clean detection when login is gated by CAPTCHA challenge."""
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "/store/public/auth/login/offline" in url:
            return httpx.Response(200, headers=[("Set-Cookie", "XSRF-TOKEN=tok; path=/")])
        if "/store/public/auth/login/login" in url:
            return httpx.Response(200, json={"result": False, "message": "ERROR", "data": "Captcha is Wrong"})
        return httpx.Response(404)

    client = PNETLabClient()
    client._http._transport = httpx.MockTransport(handler)

    with pytest.raises(PNETLabCaptchaRequiredError) as exc_info:
        client.login("admin", "pnet")
    assert "CAPTCHA" in str(exc_info.value)
    assert client.is_authenticated is False
    client.close()


# ---------------------------------------------------------------------------
# Test 4: Cookie Persistence Across Requests
# ---------------------------------------------------------------------------
def test_04_cookie_persistence():
    """Verify session cookies are retained across successive API calls."""
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        if "/store/public/auth/login/offline" in request.url.path:
            return httpx.Response(200, headers=[("Set-Cookie", "XSRF-TOKEN=xsrf1; path=/")])
        if "/store/public/auth/login/login" in request.url.path:
            headers = [
                ("Set-Cookie", "token=auth_token_active; path=/"),
                ("Set-Cookie", "_session=laravel_sess_active; path=/")
            ]
            return httpx.Response(200, headers=headers, json={"result": True})
        if "/api/auth" in request.url.path:
            # Check that cookies were transmitted in subsequent call
            cookie_hdr = request.headers.get("Cookie", "")
            assert "token=auth_token_active" in cookie_hdr or "token" in request.headers.get("Cookie", "")
            return httpx.Response(200, json={"code": 200, "status": "success"})
        if "/api/labs/session/info" in request.url.path:
            cookie_hdr = request.headers.get("Cookie", "")
            assert "token=auth_token_active" in cookie_hdr
            return httpx.Response(200, json={"code": 200, "status": "success", "data": {"name": "Lab1"}})
        return httpx.Response(404)

    settings = PNETLabSettings(USERNAME="admin", PASSWORD="secretpassword")
    client = PNETLabClient(settings)
    client._http._transport = httpx.MockTransport(handler)

    client.login("admin", "secretpassword")
    data = client.get("/api/labs/session/info")
    assert data["data"]["name"] == "Lab1"
    assert "token" in client._http.cookies
    client.close()


# ---------------------------------------------------------------------------
# Test 5: Session Expiration Detection
# ---------------------------------------------------------------------------
def test_05_session_expiration_ttl():
    """Verify is_expired returns True after TTL window."""
    client = PNETLabClient()
    auth = client.auth

    auth._is_authenticated = True
    # Set validation time 3 hours in the past (exceeds 7200s TTL)
    auth._last_validated_at = datetime.now(timezone.utc) - timedelta(seconds=7300)

    assert auth.is_expired() is True
    assert auth.is_authenticated is False
    client.close()


# ---------------------------------------------------------------------------
# Test 6: Re-Authentication Workflow
# ---------------------------------------------------------------------------
def test_06_safe_reauthentication():
    """Verify client attempts automated re-login when session expires in automated mode."""
    login_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal login_count
        url = str(request.url)
        if "/store/public/auth/login/offline" in url:
            return httpx.Response(200, headers=[("Set-Cookie", "XSRF-TOKEN=xsrf1; path=/")])
        if "/store/public/auth/login/login" in url:
            login_count += 1
            return httpx.Response(200, headers=[("Set-Cookie", "token=new_token; path=/")], json={"result": True})
        if "/api/auth" in url:
            return httpx.Response(200, json={"code": 200, "status": "success"})
        return httpx.Response(404)

    settings = PNETLabSettings(USERNAME="admin", PASSWORD="secretpassword")
    client = PNETLabClient(settings)
    client._http._transport = httpx.MockTransport(handler)

    client.login("admin", "secretpassword")
    assert login_count == 1

    # Force expiration
    client.auth._last_validated_at = datetime.now(timezone.utc) - timedelta(seconds=8000)
    assert client.auth.is_expired() is True

    # Calling ensure_authenticated should trigger re-authentication
    client.auth.ensure_authenticated()
    assert login_count == 2
    assert client.is_authenticated is True
    client.close()


# ---------------------------------------------------------------------------
# Test 7: Network Timeout Handling
# ---------------------------------------------------------------------------
def test_07_network_timeout_handling():
    """Verify ConnectTimeout and ReadTimeout are safely caught and mapped."""
    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("Read operation timed out after 10.0s")

    client = PNETLabClient()
    client._http._transport = httpx.MockTransport(timeout_handler)
    client.auth._is_authenticated = True  # bypass auth check for direct call

    with pytest.raises(PNETLabConnectionError) as exc_info:
        client.get("/api/labs/session/info", authenticate=False)
    assert "timed out" in str(exc_info.value).lower()
    client.close()


# ---------------------------------------------------------------------------
# Test 8: Connection Refused Handling
# ---------------------------------------------------------------------------
def test_08_connection_refused_handling():
    """Verify ConnectError (connection refused) is safely mapped."""
    def connect_err_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused by target 192.168.113.128:80")

    client = PNETLabClient()
    client._http._transport = httpx.MockTransport(connect_err_handler)

    with pytest.raises(PNETLabConnectionError) as exc_info:
        client.get("/api/labs/session/info", authenticate=False)
    assert "connection refused" in str(exc_info.value).lower()
    client.close()


# ---------------------------------------------------------------------------
# Test 9: Invalid API Response Handling
# ---------------------------------------------------------------------------
def test_09_invalid_api_response_handling():
    """Verify non-JSON error or 500 HTML responses are caught cleanly."""
    def error_500_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="Internal Server Error: Database Down")

    client = PNETLabClient()
    client._http._transport = httpx.MockTransport(error_500_handler)

    with pytest.raises(PNETLabAPIError) as exc_info:
        client.get("/api/labs/session/topology", authenticate=False)
    assert exc_info.value.status_code == 500
    assert "HTTP 500" in str(exc_info.value)
    client.close()


# ---------------------------------------------------------------------------
# Test 10: TLS Verification Enforcement
# ---------------------------------------------------------------------------
def test_10_tls_verification_enforcement():
    """Verify TLS errors raise PNETLabTLSVerificationError and TLS verification is enabled."""
    settings = PNETLabSettings(USE_HTTPS=True, VERIFY_TLS=True)
    assert settings.VERIFY_TLS is True

    import ssl
    def ssl_error_handler(request: httpx.Request) -> httpx.Response:
        raise ssl.SSLError("CERTIFICATE_VERIFY_FAILED: self-signed certificate in chain")

    client = PNETLabClient(settings)
    client._http._transport = httpx.MockTransport(ssl_error_handler)

    with pytest.raises(PNETLabTLSVerificationError) as exc_info:
        client.get("/api/labs/session/info", authenticate=False)
    assert "certificate verification failed" in str(exc_info.value).lower()
    client.close()


# ---------------------------------------------------------------------------
# Test 11: UNetLab Error 90001 (Session Expired / Unauthorized)
# ---------------------------------------------------------------------------
def test_11_unetlab_error_90001_mapping():
    """Verify UNetLab error code 90001 raises PNETLabSessionExpiredError and resets auth."""
    def unetlab_412_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            412,
            json={
                "code": 412,
                "status": "unauthorized",
                "message": "User is not authenticated or session timed out (90001)."
            }
        )

    client = PNETLabClient()
    client._http._transport = httpx.MockTransport(unetlab_412_handler)
    client.auth._is_authenticated = True

    with pytest.raises(PNETLabSessionExpiredError) as exc_info:
        client.get("/api/labs/session/topology", authenticate=False)

    assert "90001" in str(exc_info.value)
    assert client.is_authenticated is False
    client.close()


# ---------------------------------------------------------------------------
# Test 12: Secret Redaction in Session Info and String Outputs
# ---------------------------------------------------------------------------
def test_12_secret_redaction_in_session_info():
    """Verify secrets (cookies, passwords) are never printed or stored in session metadata."""
    client = PNETLabClient()
    client._http.cookies.set("token", "super_secret_jwt_token_never_log_me")
    client._http.cookies.set("_session", "laravel_cookie_secret_value_123")
    client.auth._is_authenticated = True
    client.auth._username = "admin"

    info = client.session_info
    info_str = str(info)
    info_dict = info.model_dump()

    # Verify cookie names are present
    assert "token" in info.cookies_present
    assert "_session" in info.cookies_present

    # Verify raw secrets are ABSENT from any string representation or dict
    assert "super_secret" not in info_str
    assert "super_secret" not in str(info_dict)
    assert "laravel_cookie" not in info_str
    assert "laravel_cookie" not in str(info_dict)
    client.close()


# ---------------------------------------------------------------------------
# Test 13: Manual Session Injection & Pre-validation
# ---------------------------------------------------------------------------
def test_13_manual_session_injection_and_validation():
    """Verify session injection succeeds with valid probe and rolls back on invalid probe."""
    # Subtest A: Valid session injection
    def valid_handler(request: httpx.Request) -> httpx.Response:
        if "/api/auth" in str(request.url):
            return httpx.Response(200, json={"code": 200, "status": "success", "data": {"username": "imported_user"}})
        return httpx.Response(404)

    client = PNETLabClient()
    client._http._transport = httpx.MockTransport(valid_handler)

    success = client.inject_session(token="valid_token_123")
    assert success is True
    assert client.is_authenticated is True
    assert client.auth.auth_mode == PNETLabAuthMode.MANUAL_SESSION
    assert client.session_info.username == "imported_user"
    client.close()

    # Subtest B: Invalid session injection rollback
    def invalid_handler(request: httpx.Request) -> httpx.Response:
        if "/api/auth" in str(request.url):
            return httpx.Response(412, json={"code": 412, "status": "unauthorized", "message": "error 90001"})
        return httpx.Response(404)

    client2 = PNETLabClient()
    client2._http._transport = httpx.MockTransport(invalid_handler)

    with pytest.raises(PNETLabAuthenticationError) as exc_info:
        client2.inject_session(token="expired_token_999")
    assert "rejected" in str(exc_info.value).lower()
    assert client2.is_authenticated is False
    assert "token" not in client2._http.cookies
    client2.close()


# ---------------------------------------------------------------------------
# Test 14: Non-invasive Health Check (Powered-off VM Handling)
# ---------------------------------------------------------------------------
def test_14_health_check_handles_powered_off_vm():
    """Verify health checker reports cleanly without crashing when target is unreachable."""
    # Target an unreachable port on localhost to simulate powered-off VM
    settings = PNETLabSettings(HOST="127.0.0.1", PORT=59999, CONNECT_TIMEOUT_SEC=0.1)
    checker = PNETLabHealthChecker(settings)

    health = checker.run_full_check()
    assert isinstance(health, PNETLabHealthStatus)
    assert health.is_healthy is False
    assert health.tcp_reachable is False
    assert health.api_reachable is False
    assert "unreachable" in health.details.get("status_message", "").lower()


# ---------------------------------------------------------------------------
# Test 15: Missing Credentials Prevent Automated Authentication
# ---------------------------------------------------------------------------
def test_15_missing_credentials_prevent_automated_authentication():
    """Verify that automated login fails with PNETLabConfigurationError when credentials are not configured.

    Ensures factory-default credentials (such as admin/pnet) are never silently assumed.
    """
    # Verify settings with explicit None
    fresh_settings = PNETLabSettings(USERNAME=None, PASSWORD=None)
    assert fresh_settings.USERNAME is None
    assert fresh_settings.PASSWORD is None

    client = PNETLabClient(fresh_settings)

    # 1. Calling login without any credentials must raise PNETLabConfigurationError
    with pytest.raises(PNETLabConfigurationError) as exc_info1:
        client.login()
    assert "not configured" in str(exc_info1.value).lower()
    assert "admin/pnet" in str(exc_info1.value) or "never assumed" in str(exc_info1.value).lower()

    # 2. Providing only username without password must raise PNETLabConfigurationError
    with pytest.raises(PNETLabConfigurationError) as exc_info2:
        client.login(username="admin")
    assert "credentials are not configured" in str(exc_info2.value).lower()

    # 3. Providing only password without username must raise PNETLabConfigurationError
    with pytest.raises(PNETLabConfigurationError) as exc_info3:
        client.login(password="secretpassword")
    assert "credentials are not configured" in str(exc_info3.value).lower()

    # Client must remain unauthenticated
    assert client.is_authenticated is False
    client.close()


# ---------------------------------------------------------------------------
# Test 16: Human-assisted CAPTCHA Authentication Handoff Workflow
# ---------------------------------------------------------------------------
def test_16_human_assisted_captcha_handoff_workflow():
    """Verify complete CAPTCHA detection, manual browser handoff, and session injection."""
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        # Automated login hits CAPTCHA barrier
        if "/store/public/auth/login/offline" in url:
            return httpx.Response(200, headers=[("Set-Cookie", "XSRF-TOKEN=tok123; path=/")])
        if "/store/public/auth/login/login" in url:
            return httpx.Response(200, json={"result": False, "message": "ERROR", "data": "Captcha is Wrong"})
        # Validation probe after manual login
        if "/api/auth" in url:
            cookie_hdr = request.headers.get("Cookie", "")
            if "token=browser_authenticated_jwt_999" in cookie_hdr:
                return httpx.Response(200, json={"code": 200, "status": "success", "data": {"username": "Nick1999"}})
            return httpx.Response(412, json={"code": 412, "status": "unauthorized"})
        return httpx.Response(404)

    settings = PNETLabSettings(USERNAME="Nick1999", PASSWORD="TestPassword123")
    client = PNETLabClient(settings)
    client._http._transport = httpx.MockTransport(handler)

    # Step 1: Initiate handoff -> automated login pauses, detects CAPTCHA, generates handoff
    handoff = client.initiate_captcha_handoff()
    assert isinstance(handoff, PNETLabCaptchaHandoff)
    assert handoff.status == "awaiting_manual_login"
    assert "login/offline" in handoff.login_url
    assert handoff.username == "Nick1999"
    assert len(handoff.instructions) >= 3

    # Step 2: Complete handoff with valid browser session token
    success = client.complete_captcha_handoff(token="browser_authenticated_jwt_999")
    assert success is True
    assert client.is_authenticated is True
    assert client.auth.auth_mode == PNETLabAuthMode.CAPTCHA_ASSISTED
    assert client.session_info.username == "Nick1999"
    client.close()


# ---------------------------------------------------------------------------
# Test 17: CAPTCHA Handoff Rejects Invalid/Expired Injected Token
# ---------------------------------------------------------------------------
def test_17_captcha_handoff_rejects_invalid_token():
    """Verify that completing CAPTCHA handoff with an invalid token fails and rolls back."""
    def handler(request: httpx.Request) -> httpx.Response:
        if "/api/auth" in str(request.url):
            return httpx.Response(412, json={"code": 412, "status": "unauthorized", "message": "error 90001"})
        return httpx.Response(404)

    client = PNETLabClient()
    client._http._transport = httpx.MockTransport(handler)

    with pytest.raises(PNETLabAuthenticationError) as exc_info:
        client.complete_captcha_handoff(token="invalid_browser_token_000")

    assert "rejected" in str(exc_info.value).lower()
    assert client.is_authenticated is False
    assert "token" not in client._http.cookies
    client.close()


# ---------------------------------------------------------------------------
# Test 18: Raw Cookie String Injection and Parsing
# ---------------------------------------------------------------------------
def test_18_raw_cookie_string_injection_and_parsing():
    """Verify that a compound cookie string containing token, _session, and XSRF-TOKEN is parsed and injected."""
    def handler(request: httpx.Request) -> httpx.Response:
        if "/api/auth" in str(request.url):
            cookie_hdr = request.headers.get("Cookie", "")
            # Ensure all three cookies were attached
            assert "token=tok_val_1" in cookie_hdr
            assert "_session=sess_val_2" in cookie_hdr
            assert "XSRF-TOKEN=xsrf_val_3" in cookie_hdr
            return httpx.Response(200, json={"code": 200, "status": "success", "data": {"username": "compound_user"}})
        return httpx.Response(404)

    client = PNETLabClient()
    client._http._transport = httpx.MockTransport(handler)

    cookie_string = "token=tok_val_1; _session=sess_val_2; XSRF-TOKEN=xsrf_val_3"
    success = client.inject_session(raw_cookie_string=cookie_string)

    assert success is True
    assert client.is_authenticated is True
    assert "token" in client._http.cookies
    assert "_session" in client._http.cookies
    assert "XSRF-TOKEN" in client._http.cookies
    client.close()


# ---------------------------------------------------------------------------
# Test 19: Secure File Session Import and Shredding
# ---------------------------------------------------------------------------
def test_19_secure_file_session_import_and_shredding(tmp_path):
    """Verify session import from a temporary file with immediate shredding/deletion."""
    def handler(request: httpx.Request) -> httpx.Response:
        if "/api/auth" in str(request.url):
            return httpx.Response(200, json={"code": 200, "status": "success", "data": {"username": "file_user"}})
        return httpx.Response(404)

    # Create temporary file with session token
    secret_file = tmp_path / "temp_session.secret"
    secret_file.write_text("token=file_injected_jwt_token_888", encoding="utf-8")
    assert secret_file.is_file()

    client = PNETLabClient()
    client._http._transport = httpx.MockTransport(handler)

    success = client.complete_captcha_handoff_from_file(secret_file, shred_after_read=True)
    assert success is True
    assert client.is_authenticated is True
    # Verify file was shredded and removed from disk
    assert not secret_file.exists()
    client.close()


# ---------------------------------------------------------------------------
# Test 20: Secure getpass Prompt Mocked
# ---------------------------------------------------------------------------
def test_20_secure_getpass_prompt_mocked(monkeypatch):
    """Verify complete_captcha_handoff_secure uses getpass to prevent shell history exposure."""
    def handler(request: httpx.Request) -> httpx.Response:
        if "/api/auth" in str(request.url):
            return httpx.Response(200, json={"code": 200, "status": "success", "data": {"username": "prompt_user"}})
        return httpx.Response(404)

    # Mock getpass.getpass so no interactive terminal is needed
    monkeypatch.setattr("getpass.getpass", lambda prompt="": "token=hidden_terminal_jwt_token_777")

    client = PNETLabClient()
    client._http._transport = httpx.MockTransport(handler)

    success = client.complete_captcha_handoff_secure()
    assert success is True
    assert client.is_authenticated is True
    assert client.auth.auth_mode == PNETLabAuthMode.CAPTCHA_ASSISTED
    client.close()


# ---------------------------------------------------------------------------
# Test 21: VMware Guest OS Credentials Separation from Web Credentials
# ---------------------------------------------------------------------------
def test_21_vm_guest_credentials_separation():
    """Verify that VMware guest OS credentials and PNETLab web credentials remain strictly isolated."""
    settings = PNETLabSettings(
        USERNAME="web_user",
        PASSWORD="web_password_xyz",
        VM_USERNAME="root",
        VM_PASSWORD="vm_guest_password_abc",
        VMX_PATH=r"D:\Pnet\Pnet.vmx",
    )

    # 1. Verify credential fields are separate and not mixed
    assert settings.USERNAME == "web_user"
    assert settings.PASSWORD == "web_password_xyz"
    assert settings.VM_USERNAME == "root"
    assert settings.VM_PASSWORD == "vm_guest_password_abc"
    assert settings.VMX_PATH == r"D:\Pnet\Pnet.vmx"
    assert settings.USERNAME != settings.VM_USERNAME
    assert settings.PASSWORD != settings.VM_PASSWORD

    # 2. Verify web client uses web credentials and does NOT leak or fall back to VM credentials
    client = PNETLabClient(settings)
    assert client.settings.VM_USERNAME == "root"
    assert client.settings.USERNAME == "web_user"

    # 3. If web credentials are missing but VM credentials are provided, web login MUST fail with configuration error
    vm_only_settings = PNETLabSettings(
        USERNAME=None,
        PASSWORD=None,
        VM_USERNAME="root",
        VM_PASSWORD="vm_guest_password_abc",
    )
    client_vm_only = PNETLabClient(vm_only_settings)
    with pytest.raises(PNETLabConfigurationError) as exc_info:
        client_vm_only.login()
    assert "credentials are not configured" in str(exc_info.value).lower()
    assert client_vm_only.is_authenticated is False

    # 4. Session info never contains VM credentials or web passwords
    session_info_str = str(client.session_info)
    assert "vm_guest_password_abc" not in session_info_str
    assert "web_password_xyz" not in session_info_str

    client.close()
    client_vm_only.close()

