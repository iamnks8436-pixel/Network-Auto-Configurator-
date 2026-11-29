"""PNETLab VM Readiness Detector & Poller.

Monitors low-level TCP connectivity, web server startup, and session authentication
during and after PNETLab VM boot in VMware. Provides clear state transitions:
1. 'VM unreachable' - Host down or VMware VM is powered off.
2. 'server starting' - TCP port open, but Apache/PHP/Docker backend is still initializing.
3. 'server ready' - Web interface is responsive and accepting connections.
4. 'authentication required' - Web interface ready, but authentication is needed.
5. 'authenticated' - Validated active session verified against GET /api/auth.
"""
import time
from typing import Optional, Dict, Any, Callable
import httpx

from app.core.logging import logger
from app.integrations.pnetlab.config import PNETLabSettings, pnetlab_settings
from app.integrations.pnetlab.health import PNETLabHealthChecker
from app.integrations.pnetlab.models import (
    PNETLabReadinessState,
    PNETLabReadinessReport,
)


class PNETLabReadinessDetector:
    """Detects and polls PNETLab VM boot and service readiness."""

    def __init__(
        self,
        settings: Optional[PNETLabSettings] = None,
        client: Optional[Any] = None,
    ):
        self._settings = settings or pnetlab_settings
        self._client = client
        self._health_checker = PNETLabHealthChecker(self._settings)

    def check_state(self, client: Optional[Any] = None) -> PNETLabReadinessReport:
        """Perform a single non-invasive assessment of PNETLab readiness.
        
        Evaluates TCP socket reachability, HTTP responsiveness, and authentication state.
        Never throws unhandled connection exceptions when the VM is powered off.
        """
        active_client = client or self._client
        host = self._settings.HOST
        port = self._settings.PORT
        base_url = self._settings.effective_base_url

        # Step 1: TCP Port Reachability Check
        tcp_ok, latency = self._health_checker.check_tcp_port(
            host, port, timeout_sec=min(2.0, self._settings.CONNECT_TIMEOUT_SEC)
        )

        if not tcp_ok:
            return PNETLabReadinessReport(
                state=PNETLabReadinessState.VM_UNREACHABLE,
                is_ready=False,
                is_authenticated=False,
                host=host,
                port=port,
                tcp_reachable=False,
                http_reachable=False,
                http_status_code=None,
                latency_ms=None,
                message=f"PNETLab VM ({host}:{port}) is unreachable. Verify that the VM is powered on in VMware.",
                details={"cause": "TCP connection timed out or refused"},
            )

        # Step 2: HTTP Web Service Reachability
        http_ok, status_code, server_hdr = self._health_checker.check_http_service(
            base_url=base_url,
            verify_tls=self._settings.VERIFY_TLS,
            timeout_sec=min(3.0, self._settings.REQUEST_TIMEOUT_SEC),
        )

        # If TCP connects but HTTP fails or returns 502/503/504 (gateway/upstream starting)
        if not http_ok or status_code in (502, 503, 504):
            return PNETLabReadinessReport(
                state=PNETLabReadinessState.SERVER_STARTING,
                is_ready=False,
                is_authenticated=False,
                host=host,
                port=port,
                tcp_reachable=True,
                http_reachable=False,
                http_status_code=status_code,
                latency_ms=latency,
                message="PNETLab VM is running and accepting TCP connections, but web services are still starting.",
                details={
                    "server_header": server_hdr,
                    "http_status_code": status_code,
                    "cause": "HTTP service not ready or returning 50x gateway status",
                },
            )

        # Step 3: Web Server is Ready! Determine Authentication Status
        is_authenticated = False
        auth_details: Dict[str, Any] = {
            "server_header": server_hdr,
            "http_status_code": status_code,
        }

        if active_client is not None and hasattr(active_client, "auth"):
            try:
                # Probe /api/auth or check authenticated status
                is_valid, _ = active_client.auth.validate_session()
                if is_valid:
                    is_authenticated = True
                    auth_details["username"] = active_client.session_info.username
            except Exception as e:
                logger.debug("Session validation probe error during readiness check: %s", e)
                is_authenticated = False

        if is_authenticated:
            return PNETLabReadinessReport(
                state=PNETLabReadinessState.AUTHENTICATED,
                is_ready=True,
                is_authenticated=True,
                host=host,
                port=port,
                tcp_reachable=True,
                http_reachable=True,
                http_status_code=status_code,
                latency_ms=latency,
                message=f"PNETLab is fully ready and authenticated for user '{auth_details.get('username', 'active_user')}'.",
                details=auth_details,
            )

        if active_client is not None:
            # Active client was queried and is not authenticated
            if getattr(active_client.auth, "session_expired", False):
                return PNETLabReadinessReport(
                    state=PNETLabReadinessState.SESSION_EXPIRED,
                    is_ready=True,
                    is_authenticated=False,
                    host=host,
                    port=port,
                    tcp_reachable=True,
                    http_reachable=True,
                    http_status_code=status_code,
                    latency_ms=latency,
                    message="PNETLab session has expired. Please sign in to PNETLab to renew authentication.",
                    details=auth_details,
                )
            return PNETLabReadinessReport(
                state=PNETLabReadinessState.AUTH_REQUIRED,
                is_ready=True,
                is_authenticated=False,
                host=host,
                port=port,
                tcp_reachable=True,
                http_reachable=True,
                http_status_code=status_code,
                latency_ms=latency,
                message="PNETLab web interface is ready. Authentication required (complete CAPTCHA login or inject session).",
                details=auth_details,
            )

        # No specific client attached to check auth; report server ready
        return PNETLabReadinessReport(
            state=PNETLabReadinessState.SERVER_READY,
            is_ready=True,
            is_authenticated=False,
            host=host,
            port=port,
            tcp_reachable=True,
            http_reachable=True,
            http_status_code=status_code,
            latency_ms=latency,
            message="PNETLab web interface is ready and accepting requests.",
            details=auth_details,
        )

    def poll_until_ready(
        self,
        timeout_sec: float = 30.0,
        poll_interval_sec: float = 2.0,
        callback: Optional[Callable[[PNETLabReadinessReport], None]] = None,
        client: Optional[Any] = None,
    ) -> PNETLabReadinessReport:
        """Poll PNETLab health until server becomes ready or timeout expires.
        
        Args:
            timeout_sec: Maximum time in seconds to wait for readiness.
            poll_interval_sec: Interval in seconds between checks.
            callback: Optional callable invoked with each report during polling.
            client: Optional client to use for session checks.
            
        Returns:
            PNETLabReadinessReport reflecting the final evaluated state.
        """
        logger.info(
            "Starting PNETLab VM readiness polling (timeout=%ss, interval=%ss)...",
            timeout_sec,
            poll_interval_sec,
        )
        start_time = time.time()

        while True:
            report = self.check_state(client=client)

            if callback:
                try:
                    callback(report)
                except Exception as cb_err:
                    logger.warning("Readiness callback raised exception: %s", cb_err)

            if report.is_ready:
                logger.info(
                    "PNETLab VM readiness achieved: state='%s', latency=%.1fms",
                    report.state.value,
                    report.latency_ms or 0.0,
                )
                return report

            elapsed = time.time() - start_time
            if elapsed >= timeout_sec:
                logger.warning(
                    "PNETLab VM readiness polling timed out after %.1fs. Current state: '%s'",
                    elapsed,
                    report.state.value,
                )
                report.details["timeout_exceeded"] = True
                report.details["elapsed_sec"] = round(elapsed, 2)
                report.message += f" (Polling timed out after {round(elapsed, 1)}s)"
                return report

            remaining = timeout_sec - elapsed
            sleep_duration = min(poll_interval_sec, max(0.1, remaining))
            time.sleep(sleep_duration)

