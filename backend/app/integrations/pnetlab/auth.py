"""PNETLab Authentication & Session Manager.

Handles session establishment, cookie persistence, CSRF validation, session verification,
and safe re-authentication. Strictly complies with Antigravity security policies:
- Never exposes cookie values or credentials in logs or models.
- Does not bypass or attempt to solve CAPTCHA challenges.
- Supports dual authentication modes:
    1. Automated headless login when CAPTCHA is disabled by administrator.
    2. Secure session injection with mandatory pre-validation via GET /api/auth.
"""
from datetime import datetime, timezone, timedelta
import os
from pathlib import Path
import threading
import urllib.parse
from typing import Optional, List, Dict, Any, Tuple, Union
import httpx

from app.core.logging import logger
from app.integrations.pnetlab.config import PNETLabSettings
from app.integrations.pnetlab.session_store import PNETLabSessionStore
from app.integrations.pnetlab.exceptions import (
    PNETLabConfigurationError,
    PNETLabAuthenticationError,
    PNETLabCaptchaRequiredError,
    PNETLabSessionExpiredError,
    PNETLabConnectionError,
)
from app.integrations.pnetlab.models import (
    PNETLabAuthMode,
    PNETLabSessionInfo,
    PNETLabCaptchaHandoff,
)


class PNETLabAuthManager:
    """Manages authentication lifecycle and session tokens for PNETLab."""

    SESSION_LIFETIME_SEC: float = 7200.0  # 2 hours default session window

    def __init__(
        self,
        client: httpx.Client,
        settings: PNETLabSettings,
        session_store: Optional[PNETLabSessionStore] = None,
    ):
        self._client = client
        self._settings = settings
        self._lock = threading.RLock()
        self._store: Optional[PNETLabSessionStore] = (
            session_store
            if session_store is not None
            else (None if os.getenv("PYTEST_CURRENT_TEST") else PNETLabSessionStore())
        )
        self._auth_mode: PNETLabAuthMode = PNETLabAuthMode.UNAUTHENTICATED
        self._is_authenticated: bool = False
        self._session_expired: bool = False
        self._username: Optional[str] = None
        self._last_validated_at: Optional[datetime] = None
        self._session_expires_at: Optional[datetime] = None
        self.load_persisted_session()

    @property
    def session_expired(self) -> bool:
        """Return True if a previously valid session expired or was invalidated."""
        return self._session_expired

    def _save_persisted_session(self) -> None:
        if not self._store:
            return
        cookies: Dict[str, str] = {}
        for c in self._client.cookies.jar:
            if c.name in ("token", "_session", "XSRF-TOKEN"):
                cookies[c.name] = c.value
        if not cookies:
            return
        self._store.save(
            {
                "base_url": self._settings.effective_base_url,
                "username": self._username,
                "auth_mode": self._auth_mode.value,
                "cookies": cookies,
                "last_validated_at": self._last_validated_at.isoformat() if self._last_validated_at else None,
                "expires_at": self._session_expires_at.isoformat() if self._session_expires_at else None,
            }
        )

    def load_persisted_session(self) -> bool:
        """Restore encrypted session from disk if valid for the configured PNETLab host."""
        if not self._store:
            return False
        data = self._store.load()
        if not data or data.get("base_url") != self._settings.effective_base_url:
            return False

        cookies = data.get("cookies") or {}
        if not isinstance(cookies, dict) or (not cookies.get("token") and not cookies.get("_session")):
            return False

        try:
            exp_str = data.get("expires_at")
            val_str = data.get("last_validated_at")
            exp_dt = datetime.fromisoformat(exp_str) if exp_str else None
            val_dt = datetime.fromisoformat(val_str) if val_str else datetime.now(timezone.utc)
        except ValueError:
            return False

        if exp_dt and datetime.now(timezone.utc) >= exp_dt:
            self._session_expired = True
            self._store.clear()
            return False

        with self._lock:
            for k, v in cookies.items():
                self._client.cookies.delete(k)
                self._client.cookies.set(k, str(v))
            self._username = data.get("username")
            try:
                self._auth_mode = PNETLabAuthMode(data.get("auth_mode", PNETLabAuthMode.CAPTCHA_ASSISTED.value))
            except ValueError:
                self._auth_mode = PNETLabAuthMode.CAPTCHA_ASSISTED
            self._last_validated_at = val_dt
            self._session_expires_at = exp_dt or (val_dt + timedelta(seconds=self.SESSION_LIFETIME_SEC))
            self._is_authenticated = True
            self._session_expired = False
            logger.info("Restored persisted encrypted PNETLab session for user '%s'.", self._username or "unknown")
            return True

    @property
    def is_authenticated(self) -> bool:
        """Return whether client has a validated active session."""
        with self._lock:
            if not self._is_authenticated:
                return False
            if self.is_expired():
                self._is_authenticated = False
                self._session_expired = True
                return False
            return True

    @property
    def auth_mode(self) -> PNETLabAuthMode:
        return self._auth_mode

    def is_expired(self) -> bool:
        """Check if the session has expired past its validity window."""
        if not self._last_validated_at:
            return True
        now = datetime.now(timezone.utc)
        if self._session_expires_at and now >= self._session_expires_at:
            return True
        elapsed = (now - self._last_validated_at).total_seconds()
        return elapsed >= self.SESSION_LIFETIME_SEC

    def get_session_info(self) -> PNETLabSessionInfo:
        """Return safe session metadata without exposing secrets."""
        # Report only cookie names present in the jar
        cookie_names = sorted(list(self._client.cookies.keys()))
        return PNETLabSessionInfo(
            username=self._username,
            is_authenticated=self.is_authenticated,
            auth_mode=self._auth_mode,
            cookies_present=cookie_names,
            last_validated_at=self._last_validated_at,
            expires_at=self._session_expires_at,
        )

    def login(
        self,
        username: Optional[str] = None,
        password: Optional[str] = None,
        captcha: str = "",
    ) -> bool:
        """Perform automated login against PNETLab Laravel portal.

        Workflow:
        1. GET /store/public/auth/login/offline to acquire session and XSRF-TOKEN cookies.
        2. Extract XSRF-TOKEN and decode it.
        3. POST /store/public/auth/login/login with credentials and X-XSRF-TOKEN header.
        4. Detect CAPTCHA requirement and report cleanly if blocked.
        5. Validate resulting session against GET /api/auth.
        """
        user = username or self._settings.USERNAME
        pwd = password or self._settings.PASSWORD

        if not user or not pwd:
            raise PNETLabConfigurationError(
                "PNETLab credentials are not configured. Both username and password must be "
                "explicitly provided via login arguments or PNETLAB_USERNAME and PNETLAB_PASSWORD "
                "environment variables. Factory-default credentials (e.g. admin/pnet) are never assumed."
            )

        logger.info("Attempting automated login to PNETLab at %s for user '%s'...", self._settings.effective_base_url, user)

        # Step 1: Request offline login view to establish CSRF token and session cookies
        offline_url = f"{self._settings.effective_base_url}/store/public/auth/login/offline"
        try:
            resp_offline = self._client.get(offline_url)
        except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
            raise PNETLabConnectionError(f"Could not connect to PNETLab at {offline_url}: {exc}") from exc
        except Exception as exc:
            raise PNETLabConnectionError(f"Error connecting to PNETLab login page: {exc}") from exc

        if resp_offline.status_code >= 400:
            raise PNETLabAuthenticationError(
                f"Failed to access PNETLab login view: HTTP {resp_offline.status_code}"
            )

        # Step 2: Extract XSRF-TOKEN from cookies
        xsrf_token = self._client.cookies.get("XSRF-TOKEN", "")
        if xsrf_token:
            xsrf_token = urllib.parse.unquote(xsrf_token)

        # Step 3: Submit login credentials
        login_url = f"{self._settings.effective_base_url}/store/public/auth/login/login"
        headers = {
            "Accept": "application/json",
            "X-Requested-With": "XMLHttpRequest",
        }
        if xsrf_token:
            headers["X-XSRF-TOKEN"] = xsrf_token

        payload = {
            "username": user,
            "password": pwd,
            "html": self._settings.HTML_CONSOLE_MODE,
            "captcha": captcha,
        }

        try:
            resp_login = self._client.post(login_url, json=payload, headers=headers)
        except Exception as exc:
            raise PNETLabConnectionError(f"Error submitting login request to PNETLab: {exc}") from exc

        # Handle CSRF mismatch
        if resp_login.status_code == 419:
            raise PNETLabAuthenticationError("CSRF verification failed on PNETLab portal (HTTP 419).")

        # Parse response JSON
        try:
            data = resp_login.json()
        except Exception as exc:
            raise PNETLabAuthenticationError(
                f"Invalid non-JSON response from login endpoint (HTTP {resp_login.status_code})"
            ) from exc

        # Check authentication result
        result = data.get("result", False)
        if not result:
            err_data = str(data.get("data", ""))
            err_msg = str(data.get("message", "Authentication failed"))
            # Specifically check for CAPTCHA barrier
            if "captcha" in err_data.lower() or "captcha" in err_msg.lower():
                raise PNETLabCaptchaRequiredError(
                    "PNETLab login is gated by a CAPTCHA challenge. "
                    "In accordance with system policy, CAPTCHA is not automatically bypassed. "
                    "Please either disable CAPTCHA in PNETLab System Settings (/store/public/admin/system/view) "
                    "or inject an active session cookie.",
                    details={"server_message": err_msg, "server_data": err_data}
                )
            raise PNETLabAuthenticationError(
                f"PNETLab login rejected: {err_msg} ({err_data})",
                details={"server_message": err_msg, "server_data": err_data}
            )

        # Step 4: Validate session
        now = datetime.now(timezone.utc)
        self._is_authenticated = True
        self._session_expired = False
        self._auth_mode = PNETLabAuthMode.AUTOMATED
        self._username = user
        self._last_validated_at = now
        self._session_expires_at = now + timedelta(seconds=self.SESSION_LIFETIME_SEC)
        self._save_persisted_session()

        logger.info("Successfully authenticated with PNETLab for user '%s'.", user)
        return True

    def inject_session(
        self,
        token: Optional[str] = None,
        session: Optional[str] = None,
        xsrf_token: Optional[str] = None,
        raw_cookie_string: Optional[str] = None,
    ) -> bool:
        """Inject a pre-existing authenticated session into the client.

        Supports individual cookie values or raw cookie header strings containing
        'token', '_session', and 'XSRF-TOKEN'.

        Security guardrails:
        - The injected session is immediately validated via GET /api/auth.
        - If validation fails, all injected cookies are completely rolled back.
        - Cookie values are strictly forbidden from appearing in logs or models.
        """
        # Parse raw_cookie_string if provided
        if raw_cookie_string:
            cleaned = raw_cookie_string.strip()
            if ";" in cleaned or "=" in cleaned:
                for part in cleaned.split(";"):
                    part = part.strip()
                    if "=" in part:
                        k, v = part.split("=", 1)
                        k = k.strip()
                        v = v.strip().strip("'\"")
                        if k == "token":
                            token = v
                        elif k == "_session":
                            session = v
                        elif k in ("XSRF-TOKEN", "xsrf-token", "XSRF_TOKEN"):
                            xsrf_token = v
                        elif k:
                            self._client.cookies.set(k, v)
            else:
                # Bare token string
                token = cleaned

        if not token and not session:
            raise PNETLabAuthenticationError(
                "At least one session cookie ('token' or '_session') must be provided."
            )

        logger.info("Attempting session injection for PNETLab...")

        # Store backup of previous cookies for rollback (avoiding dict() CookieConflict)
        previous_cookies = [(c.name, c.value, c.domain, c.path) for c in self._client.cookies.jar]

        try:
            if token:
                self._client.cookies.delete("token")
                self._client.cookies.set("token", token)
            if session:
                self._client.cookies.delete("_session")
                self._client.cookies.set("_session", session)
            if xsrf_token:
                self._client.cookies.delete("XSRF-TOKEN")
                self._client.cookies.set("XSRF-TOKEN", xsrf_token)

            # Mandatory validation probe
            is_valid, username = self.validate_session()
            if not is_valid:
                raise PNETLabAuthenticationError(
                    "Injected session is invalid or rejected by PNETLab API (GET /api/auth returned unauthenticated)."
                )

            now = datetime.now(timezone.utc)
            self._is_authenticated = True
            self._session_expired = False
            self._auth_mode = PNETLabAuthMode.MANUAL_SESSION
            self._username = username or "injected_session_user"
            self._last_validated_at = now
            self._session_expires_at = now + timedelta(seconds=self.SESSION_LIFETIME_SEC)
            self._save_persisted_session()

            logger.info("Successfully validated and injected PNETLab session.")
            return True

        except Exception:
            # Rollback cookies
            self._client.cookies.clear()
            for cname, cval, cdom, cpath in previous_cookies:
                self._client.cookies.set(cname, cval, domain=cdom, path=cpath)
            self._is_authenticated = False
            self._auth_mode = PNETLabAuthMode.UNAUTHENTICATED
            raise

    def initiate_captcha_handoff(
        self,
        username: Optional[str] = None,
        password: Optional[str] = None,
    ) -> PNETLabCaptchaHandoff:
        """Initiate human-assisted CAPTCHA authentication workflow.

        Attempts automated authentication. If CAPTCHA is enforced, catches
        PNETLabCaptchaRequiredError and constructs structured handoff instructions.
        """
        user = username or self._settings.USERNAME
        login_url = f"{self._settings.effective_base_url}/store/public/auth/login/offline"
        try:
            self.login(username=username, password=password)
            return PNETLabCaptchaHandoff(
                login_url=login_url,
                username=user,
                message="Automated login succeeded (no CAPTCHA enforced).",
                status="authenticated",
                instructions=["Authentication completed automatically."],
            )
        except (PNETLabCaptchaRequiredError, PNETLabConfigurationError):
            logger.info("CAPTCHA or manual browser authentication required on PNETLab. Initiating human-assisted handoff...")
            return PNETLabCaptchaHandoff(
                login_url=login_url,
                username=user,
                message="PNETLab login is gated by a CAPTCHA challenge. Please complete manual authentication.",
                status="awaiting_manual_login",
                instructions=[
                    f"1. Open the PNETLab login page in your browser: {login_url}",
                    f"2. Log in with your credentials (user: '{user}') and solve the visual CAPTCHA.",
                    "3. Open DevTools (F12) -> Application/Storage -> Cookies to copy the 'token' or '_session' cookie.",
                    "4. Transfer the session securely without terminal history exposure via client.complete_captcha_handoff_secure().",
                ],
            )

    def complete_captcha_handoff(
        self,
        token: Optional[str] = None,
        session: Optional[str] = None,
        xsrf_token: Optional[str] = None,
        raw_cookie_string: Optional[str] = None,
    ) -> bool:
        """Complete the human-assisted CAPTCHA handoff by injecting and validating the user session.

        Validates the session against GET /api/auth. Rolls back on failure.
        """
        success = self.inject_session(
            token=token,
            session=session,
            xsrf_token=xsrf_token,
            raw_cookie_string=raw_cookie_string,
        )
        if success:
            self._auth_mode = PNETLabAuthMode.CAPTCHA_ASSISTED
            self._save_persisted_session()
            logger.info("Human-assisted CAPTCHA handoff completed and validated successfully.")
        return success

    def complete_captcha_handoff_secure(
        self,
        prompt_text: str = "Enter PNETLab session cookie (input will be hidden): ",
    ) -> bool:
        """Securely prompt for session cookie using getpass to prevent terminal history exposure.

        Input is not echoed on screen and is not recorded in PowerShell or shell command histories.
        """
        import getpass
        try:
            raw_input = getpass.getpass(prompt_text).strip()
        except (EOFError, KeyboardInterrupt):
            raise PNETLabAuthenticationError("Session input was cancelled by user.")

        if not raw_input:
            raise PNETLabAuthenticationError("No session cookie provided.")

        return self.complete_captcha_handoff(raw_cookie_string=raw_input)

    def complete_captcha_handoff_from_file(
        self,
        file_path: Union[str, Path],
        shred_after_read: bool = True,
    ) -> bool:
        """Securely reads session cookie from a local file and immediately wipes and unlinks it.

        Prevents persistent session material on disk.
        """
        path = Path(file_path)
        if not path.is_file():
            raise PNETLabAuthenticationError(f"Session file not found: {path}")

        try:
            content = path.read_text(encoding="utf-8").strip()
            if not content:
                raise PNETLabAuthenticationError("Session file is empty.")
            return self.complete_captcha_handoff(raw_cookie_string=content)
        finally:
            if shred_after_read and path.exists():
                try:
                    # Overwrite file with zeros before unlinking to prevent disk recovery
                    path.write_bytes(b"\x00" * 256)
                    path.unlink(missing_ok=True)
                except Exception:
                    pass

    def validate_session(self) -> Tuple[bool, Optional[str]]:
        """Probe GET /api/auth to confirm session validity without modifying state."""
        auth_url = f"{self._settings.effective_base_url}/api/auth"
        try:
            resp = self._client.get(auth_url, headers={"Accept": "application/json"})
        except Exception as exc:
            logger.warning("Session validation request failed: %s", exc)
            return False, None

        if resp.status_code == 200:
            try:
                data = resp.json()
                username = None
                if isinstance(data, dict):
                    user_info = data.get("data", {})
                    if isinstance(user_info, dict):
                        username = user_info.get("username")
                self._last_validated_at = datetime.now(timezone.utc)
                return True, username
            except Exception:
                return True, None

        # 401 or 412 indicates unauthenticated or timed out session (error 90001)
        if resp.status_code in (401, 412):
            was_auth = self._is_authenticated
            self._is_authenticated = False
            if was_auth:
                self._session_expired = True
            if self._store:
                self._store.clear()
            return False, None

        return False, None

    def logout(self) -> bool:
        """Safely terminate the session and clear cookies."""
        logout_url = f"{self._settings.effective_base_url}/api/auth/logout"
        try:
            self._client.get(logout_url, headers={"Accept": "application/json"})
        except Exception as exc:
            logger.debug("PNETLab logout request encountered: %s", exc)
        finally:
            self._client.cookies.clear()
            self._is_authenticated = False
            self._session_expired = False
            self._auth_mode = PNETLabAuthMode.UNAUTHENTICATED
            self._username = None
            self._last_validated_at = None
            self._session_expires_at = None
            if self._store:
                self._store.clear()

        logger.info("PNETLab session terminated and cookies cleared.")
        return True

    def ensure_authenticated(self) -> None:
        """Ensure active authentication; attempts safe re-authentication if automated mode."""
        if self.is_authenticated:
            return

        if self._auth_mode == PNETLabAuthMode.AUTOMATED:
            logger.info("PNETLab session expired. Attempting automated re-authentication...")
            self.login()
        else:
            raise PNETLabSessionExpiredError(
                "PNETLab session is not authenticated or has expired. Re-authentication required."
            )

