"""PNETLab Health Checker.

Performs non-invasive connectivity, protocol, and authentication status checks
against PNETLab. Safely handles powered-off VM states without throwing unhandled exceptions.
"""
import socket
import time
from typing import Tuple, Optional, Dict, Any
import httpx

from app.core.logging import logger
from app.integrations.pnetlab.config import PNETLabSettings
from app.integrations.pnetlab.models import PNETLabHealthStatus


class PNETLabHealthChecker:
    """Performs structured health assessments for the PNETLab integration."""

    def __init__(self, settings: PNETLabSettings):
        self._settings = settings

    def check_tcp_port(self, host: str, port: int, timeout_sec: float = 2.0) -> Tuple[bool, Optional[float]]:
        """Test low-level TCP socket reachability and calculate connect latency."""
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(timeout_sec)
        t0 = time.time()
        try:
            s.connect((host, port))
            latency_ms = (time.time() - t0) * 1000.0
            return True, round(latency_ms, 2)
        except Exception:
            return False, None
        finally:
            s.close()

    def check_http_service(
        self,
        base_url: str,
        verify_tls: bool = True,
        timeout_sec: float = 3.0
    ) -> Tuple[bool, Optional[int], Optional[str]]:
        """Test HTTP/HTTPS availability and extract web server signature."""
        try:
            with httpx.Client(verify=verify_tls, timeout=timeout_sec, follow_redirects=True) as client:
                resp = client.get(base_url)
                server_hdr = resp.headers.get("server")
                return True, resp.status_code, server_hdr
        except Exception:
            return False, None, None

    def run_full_check(self, client: Optional[Any] = None) -> PNETLabHealthStatus:
        """Execute comprehensive health check without altering remote state."""
        host = self._settings.HOST
        port = self._settings.PORT
        base_url = self._settings.effective_base_url

        # 1. TCP Connectivity Check
        tcp_ok, latency = self.check_tcp_port(host, port, self._settings.CONNECT_TIMEOUT_SEC)

        if not tcp_ok:
            # When VM is powered off, report cleanly
            return PNETLabHealthStatus(
                is_healthy=False,
                host=host,
                port=port,
                tcp_reachable=False,
                http_reachable=False,
                https_reachable=False,
                api_reachable=False,
                authenticated=False,
                version=None,
                latency_ms=None,
                details={"status_message": "PNETLab host is unreachable (host is down or VM is powered off)."}
            )

        # 2. HTTP reachability
        http_ok, status_code, server_hdr = self.check_http_service(
            base_url,
            verify_tls=self._settings.VERIFY_TLS,
            timeout_sec=self._settings.REQUEST_TIMEOUT_SEC
        )

        # 3. Check HTTPS port 443 as well
        https_ok, _ = self.check_tcp_port(host, 443, timeout_sec=1.5)

        # 4. Check API reachability and authentication
        api_ok = False
        authenticated = False
        version = None
        details: Dict[str, Any] = {
            "server_header": server_hdr,
            "http_status_code": status_code,
        }

        if client and hasattr(client, "auth"):
            try:
                # Probe /api/auth
                is_valid, _ = client.auth.validate_session()
                api_ok = True
                authenticated = is_valid
            except Exception as exc:
                logger.debug("API check probe exception: %s", exc)
                api_ok = False

        is_overall_healthy = tcp_ok and http_ok

        return PNETLabHealthStatus(
            is_healthy=is_overall_healthy,
            host=host,
            port=port,
            tcp_reachable=tcp_ok,
            http_reachable=http_ok,
            https_reachable=https_ok,
            api_reachable=api_ok,
            authenticated=authenticated,
            version=version,
            latency_ms=latency,
            details=details,
        )

