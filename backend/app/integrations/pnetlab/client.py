"""Centralized PNETLab HTTP Client.

Provides synchronous HTTP operations against PNETLab with:
- Session and cookie persistence.
- TLS verification by default (configurable for development).
- Structured error handling and UNetLab error code parsing (e.g. 90001, 60038).
- Redaction of sensitive tokens and credentials.
- Clean architectural boundary isolating PNETLab from existing integrations.
"""
import ssl
import urllib.parse
from pathlib import Path
from typing import Optional, Dict, Any, Union, Callable
import httpx

from app.core.logging import logger
from app.integrations.pnetlab.config import PNETLabSettings, pnetlab_settings
from app.integrations.pnetlab.exceptions import (
    PNETLabError,
    PNETLabConnectionError,
    PNETLabTLSVerificationError,
    PNETLabAPIError,
    PNETLabSessionExpiredError,
    PNETLabInvalidResponseError,
)
from app.integrations.pnetlab.auth import PNETLabAuthManager
from app.integrations.pnetlab.session_store import PNETLabSessionStore
from app.integrations.pnetlab.health import PNETLabHealthChecker
from app.integrations.pnetlab.readiness import PNETLabReadinessDetector
from app.integrations.pnetlab.labs import PNETLabLabService
from app.integrations.pnetlab.nodes import PNETLabNodeService
from app.integrations.pnetlab.console import PNETLabConsoleManager
from app.integrations.pnetlab.config_deployer import PNETLabConfigDeployer
from app.integrations.pnetlab.models import (
    PNETLabHealthStatus,
    PNETLabSessionInfo,
    PNETLabCaptchaHandoff,
    PNETLabReadinessReport,
    PNETLabDiscoveryResult,
    PNETLabLabMetadata,
    PNETLabTopologyData,
)


class PNETLabClient:
    """Centralized HTTP client for PNETLab REST API interaction."""

    def __init__(
        self,
        settings: Optional[PNETLabSettings] = None,
        session_store: Optional[PNETLabSessionStore] = None,
    ):
        self._settings = settings or pnetlab_settings
        
        # Configure TLS verification
        verify: Any = self._settings.VERIFY_TLS
        if self._settings.CA_BUNDLE_PATH:
            verify = self._settings.CA_BUNDLE_PATH

        # Configure timeouts
        timeout = httpx.Timeout(
            self._settings.REQUEST_TIMEOUT_SEC,
            connect=self._settings.CONNECT_TIMEOUT_SEC
        )

        # Persistent HTTP Client with Cookie Jar
        self._http = httpx.Client(
            base_url=self._settings.effective_base_url,
            verify=verify,
            timeout=timeout,
            follow_redirects=True,
            headers={
                "User-Agent": "Network-Auto-Configurator/1.0",
                "Accept": "application/json",
            }
        )

        # Dedicated Authentication, Health, Readiness & Lab Subsystems
        self.auth = PNETLabAuthManager(self._http, self._settings, session_store=session_store)
        self.health = PNETLabHealthChecker(self._settings)
        self.readiness = PNETLabReadinessDetector(self._settings, client=self)
        self.labs = PNETLabLabService(self)
        self.nodes = PNETLabNodeService(self)
        self.console = PNETLabConsoleManager(self)
        self.deployer = PNETLabConfigDeployer(self)

    @property
    def settings(self) -> PNETLabSettings:
        """Return the configuration settings for this client instance."""
        return self._settings

    @property
    def is_authenticated(self) -> bool:
        """Check if client currently holds an active authenticated session."""
        return self.auth.is_authenticated

    @property
    def session_info(self) -> PNETLabSessionInfo:
        """Return safe metadata about the current session."""
        return self.auth.get_session_info()

    def login(self, username: Optional[str] = None, password: Optional[str] = None, captcha: str = "") -> bool:
        """Authenticate using credentials via PNETLab portal."""
        return self.auth.login(username, password, captcha)

    def inject_session(
        self,
        token: Optional[str] = None,
        session: Optional[str] = None,
        xsrf_token: Optional[str] = None,
        raw_cookie_string: Optional[str] = None,
    ) -> bool:
        """Inject an existing authenticated session token."""
        return self.auth.inject_session(
            token=token,
            session=session,
            xsrf_token=xsrf_token,
            raw_cookie_string=raw_cookie_string,
        )

    def initiate_captcha_handoff(
        self, username: Optional[str] = None, password: Optional[str] = None
    ) -> PNETLabCaptchaHandoff:
        """Initiate human-assisted CAPTCHA authentication handoff."""
        return self.auth.initiate_captcha_handoff(username, password)

    def complete_captcha_handoff(
        self,
        token: Optional[str] = None,
        session: Optional[str] = None,
        xsrf_token: Optional[str] = None,
        raw_cookie_string: Optional[str] = None,
    ) -> bool:
        """Complete human-assisted CAPTCHA handoff with session injection."""
        return self.auth.complete_captcha_handoff(
            token=token,
            session=session,
            xsrf_token=xsrf_token,
            raw_cookie_string=raw_cookie_string,
        )

    def complete_captcha_handoff_secure(
        self,
        prompt_text: str = "Enter PNETLab session cookie (input will be hidden): ",
    ) -> bool:
        """Securely prompt for session cookie via getpass without echoing or shell history."""
        return self.auth.complete_captcha_handoff_secure(prompt_text=prompt_text)

    def complete_captcha_handoff_from_file(
        self,
        file_path: Union[str, Path],
        shred_after_read: bool = True,
    ) -> bool:
        """Securely import session cookie from a local file, immediately wiping the file."""
        return self.auth.complete_captcha_handoff_from_file(
            file_path=file_path, shred_after_read=shred_after_read
        )

    def logout(self) -> bool:
        """Terminate the active session."""
        return self.auth.logout()

    def check_health(self) -> PNETLabHealthStatus:
        """Run non-invasive health check against PNETLab."""
        return self.health.run_full_check(self)

    def check_readiness(self) -> PNETLabReadinessReport:
        """Assess whether PNETLab VM and web interface are reachable and ready.
        
        Returns discrete operational states:
        - 'VM unreachable'
        - 'server starting'
        - 'server ready'
        - 'authentication required'
        - 'authenticated'
        """
        return self.readiness.check_state(client=self)

    def wait_for_readiness(
        self,
        timeout_sec: float = 30.0,
        poll_interval_sec: float = 2.0,
        callback: Optional[Callable[[PNETLabReadinessReport], None]] = None,
    ) -> PNETLabReadinessReport:
        """Poll until PNETLab VM is reachable and web service is ready."""
        return self.readiness.poll_until_ready(
            timeout_sec=timeout_sec,
            poll_interval_sec=poll_interval_sec,
            callback=callback,
            client=self,
        )

    def ensure_ready_and_initiate_captcha(self, timeout_sec: float = 30.0) -> PNETLabCaptchaHandoff:
        """Wait for PNETLab VM readiness and immediately initiate CAPTCHA handoff."""
        report = self.wait_for_readiness(timeout_sec=timeout_sec)
        if not report.is_ready:
            raise PNETLabConnectionError(f"Cannot initiate CAPTCHA login: {report.message}")
        return self.initiate_captcha_handoff()

    # -----------------------------------------------------------------------
    # Task 13.3: Lab Discovery & Topology Retrieval Convenience Methods
    # -----------------------------------------------------------------------

    def list_labs(self, folder: str = "/") -> PNETLabDiscoveryResult:
        """Discover existing labs and folders in PNETLab."""
        return self.labs.list_labs(folder=folder)

    def open_lab(self, lab_path: str) -> Dict[str, Any]:
        """Instantiate/open a PNETLab lab session."""
        return self.labs.open_lab_session(lab_path=lab_path)

    def get_lab_info(self) -> PNETLabLabMetadata:
        """Retrieve metadata for the active PNETLab lab session."""
        return self.labs.get_lab_info()

    def get_lab_topology(self, lab_path: Optional[str] = None) -> PNETLabTopologyData:
        """Retrieve complete runtime topology from PNETLab."""
        return self.labs.get_lab_topology(lab_path=lab_path)

    def request(
        self,
        method: str,
        endpoint: str,
        params: Optional[Dict[str, Any]] = None,
        data: Optional[Any] = None,
        json: Optional[Any] = None,
        headers: Optional[Dict[str, str]] = None,
        authenticate: bool = True,
    ) -> Dict[str, Any]:
        """Execute an HTTP request with error handling and UNetLab response parsing."""
        if authenticate:
            self.auth.ensure_authenticated()

        clean_endpoint = endpoint if endpoint.startswith("/") else f"/{endpoint}"
        req_headers = dict(headers or {})

        # Attach X-XSRF-TOKEN automatically for Laravel /store/public/ mutations
        if clean_endpoint.startswith("/store/public/") and method.upper() in ("POST", "PUT", "DELETE", "PATCH"):
            xsrf_cookie = None
            for c in self._http.cookies.jar:
                if c.name == "XSRF-TOKEN":
                    xsrf_cookie = c.value
            if xsrf_cookie and "X-XSRF-TOKEN" not in req_headers:
                req_headers["X-XSRF-TOKEN"] = urllib.parse.unquote(xsrf_cookie)
                req_headers.setdefault("X-Requested-With", "XMLHttpRequest")

        try:
            resp = self._http.request(
                method=method.upper(),
                url=clean_endpoint,
                params=params,
                data=data,
                json=json,
                headers=req_headers,
            )
        except (ssl.SSLError, ssl.CertificateError) as exc:
            raise PNETLabTLSVerificationError(
                f"TLS certificate verification failed for PNETLab ({self._settings.effective_base_url}): {exc}"
            ) from exc
        except httpx.ConnectError as exc:
            if "certificate_verify_failed" in str(exc).lower() or "ssl" in str(exc).lower():
                raise PNETLabTLSVerificationError(
                    f"TLS certificate verification failed for PNETLab ({self._settings.effective_base_url}): {exc}"
                ) from exc
            raise PNETLabConnectionError(
                f"Connection refused or unreachable for PNETLab at {self._settings.effective_base_url}{clean_endpoint}: {exc}"
            ) from exc
        except (httpx.ConnectTimeout, httpx.ReadTimeout) as exc:
            raise PNETLabConnectionError(
                f"Timeout connecting to PNETLab at {self._settings.effective_base_url}{clean_endpoint}: {exc}"
            ) from exc
        except Exception as exc:
            raise PNETLabError(f"HTTP request to PNETLab failed: {exc}") from exc

        return self._handle_response(resp, clean_endpoint)

    def get(self, endpoint: str, params: Optional[Dict[str, Any]] = None, authenticate: bool = True) -> Dict[str, Any]:
        """Convenience method for GET requests."""
        return self.request("GET", endpoint, params=params, authenticate=authenticate)

    def post(
        self,
        endpoint: str,
        data: Optional[Any] = None,
        json: Optional[Any] = None,
        authenticate: bool = True,
    ) -> Dict[str, Any]:
        """Convenience method for POST requests."""
        return self.request("POST", endpoint, data=data, json=json, authenticate=authenticate)

    def delete(self, endpoint: str, params: Optional[Dict[str, Any]] = None, authenticate: bool = True) -> Dict[str, Any]:
        """Convenience method for DELETE requests."""
        return self.request("DELETE", endpoint, params=params, authenticate=authenticate)

    def _handle_response(self, resp: httpx.Response, endpoint: str) -> Dict[str, Any]:
        """Safely parse PNETLab/UNetLab response, validating both HTTP and body status."""
        # 1. Parse JSON if present
        payload: Dict[str, Any] = {}
        try:
            payload = resp.json()
        except Exception:
            # If status is an HTTP error and not JSON, raise error
            if resp.status_code >= 400:
                raise PNETLabAPIError(
                    f"PNETLab returned HTTP {resp.status_code} on {endpoint}",
                    status_code=resp.status_code,
                    details={"raw_text": resp.text[:200]}
                )
            # Not JSON but successful HTTP
            return {"status": "success", "raw": resp.text}

        # 2. Check for UNetLab session expiration error (code 90001)
        api_code = payload.get("code")
        api_status = payload.get("status")
        api_msg = payload.get("message", "")

        if api_code == 412 or (isinstance(api_msg, str) and "90001" in api_msg):
            self.auth._is_authenticated = False
            raise PNETLabSessionExpiredError(
                f"PNETLab session rejected on {endpoint}: {api_msg}",
                details={"api_code": api_code, "api_status": api_status, "message": api_msg}
            )

        # 3. Check for UNetLab failure status (e.g. status: "fail" or error code)
        if api_status in ("fail", "error") or (isinstance(api_code, int) and api_code >= 400):
            raise PNETLabAPIError(
                f"PNETLab API error on {endpoint}: {api_msg}",
                status_code=resp.status_code,
                api_code=api_code,
                api_status=api_status,
                api_message=api_msg,
                details=payload,
            )

        # 4. Check for Laravel CSRF failure (HTTP 419)
        if resp.status_code == 419:
            raise PNETLabAPIError(
                f"PNETLab CSRF mismatch on {endpoint} (HTTP 419)",
                status_code=419,
                details=payload
            )

        # 5. Check general HTTP status errors
        if resp.status_code >= 400:
            raise PNETLabAPIError(
                f"PNETLab HTTP {resp.status_code} error on {endpoint}: {api_msg}",
                status_code=resp.status_code,
                api_code=api_code,
                api_status=api_status,
                api_message=api_msg,
                details=payload
            )

        return payload

    def close(self) -> None:
        """Close underlying HTTP client connections."""
        self._http.close()

    def __enter__(self) -> "PNETLabClient":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()
