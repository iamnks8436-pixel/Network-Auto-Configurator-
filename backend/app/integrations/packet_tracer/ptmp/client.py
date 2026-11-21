"""High-level PTMP client managing the complete session lifecycle and state machine."""
from enum import Enum
from typing import Optional, Dict, Any
from datetime import datetime, timezone
import threading
from app.core.logging import logger
from app.integrations.packet_tracer.ptmp.transport import PTMPTransport
from app.integrations.packet_tracer.ptmp.protocol import (
    DEFAULT_CLIENT_UID,
    DEFAULT_APP_ID,
    DEFAULT_SHARED_SECRET,
    DEFAULT_KEEP_ALIVE_PERIOD,
    ENCODING_TEXT,
    ENCRYPTION_NONE,
    COMPRESSION_NONE,
    AUTH_MD5,
    MSG_TYPE_DISCONNECT,
    build_negotiation_frame,
    parse_tokens,
    parse_negotiation_response,
    build_auth_request_frame,
    parse_auth_challenge,
    build_auth_response_frame,
    parse_auth_status,
    build_keep_alive_frame,
    build_disconnect_frame,
)
from app.integrations.packet_tracer.ptmp.exceptions import (
    PTMPError,
    PTMPConnectionError,
    PTMPTimeoutError,
    PTMPNegotiationError,
    PTMPAuthenticationError,
)


class PTMPSessionState(str, Enum):
    """PTMP session lifecycle states."""
    DISCONNECTED = "DISCONNECTED"
    CONNECTING = "CONNECTING"
    NEGOTIATING = "NEGOTIATING"
    NEGOTIATION_SUCCESSFUL = "NEGOTIATION_SUCCESSFUL"
    AUTHENTICATING = "AUTHENTICATING"
    AUTHENTICATION_SUCCESSFUL = "AUTHENTICATION_SUCCESSFUL"
    IPC_READY = "IPC_READY"
    ERROR = "ERROR"


class PTMPClient:
    """Manages PTMP session state, negotiation, authentication, and read-only inspection."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 39000,
        app_id: str = DEFAULT_APP_ID,
        shared_secret: str = DEFAULT_SHARED_SECRET,
        client_uid: str = DEFAULT_CLIENT_UID,
        timeout: float = 5.0,
    ):
        self.host = host
        self.port = port
        self.app_id = app_id
        self.shared_secret = shared_secret
        self.client_uid = client_uid
        self.timeout = timeout

        self.transport = PTMPTransport(
            host=self.host,
            port=self.port,
            connect_timeout=self.timeout,
            read_timeout=self.timeout,
            write_timeout=self.timeout,
        )

        self.state: PTMPSessionState = PTMPSessionState.DISCONNECTED
        self.server_uid: Optional[str] = None
        self.pt_version: Optional[str] = None
        self.negotiated_version: Optional[int] = None
        self.server_timestamp: Optional[str] = None
        self.connected_at: Optional[datetime] = None
        self.last_activity: Optional[datetime] = None
        self.error_message: Optional[str] = None
        self.auth_blocker_reason: Optional[str] = None
        self._lock = threading.Lock()

    @property
    def is_connected(self) -> bool:
        """Return True if session has established TCP connectivity."""
        return self.transport.is_connected and self.state not in (
            PTMPSessionState.DISCONNECTED,
            PTMPSessionState.ERROR,
        )

    @property
    def is_ipc_ready(self) -> bool:
        """Return True if the PTMP session is fully authenticated and ready for IPC."""
        return self.state == PTMPSessionState.IPC_READY

    def connect(
        self,
        host: Optional[str] = None,
        port: Optional[int] = None,
        app_id: Optional[str] = None,
        shared_secret: Optional[str] = None,
    ) -> bool:
        """Execute complete PTMP connection, negotiation, and authentication handshake."""
        with self._lock:
            if host:
                self.host = host
            if port:
                self.port = port
            if app_id:
                self.app_id = app_id
            if shared_secret:
                self.shared_secret = shared_secret

            # Reset transport target
            self.transport.host = self.host
            self.transport.port = self.port

            # Reset diagnostic state
            self.error_message = None
            self.auth_blocker_reason = None
            self.server_uid = None
            self.pt_version = None
            self.negotiated_version = None
            self.server_timestamp = None
            self.connected_at = None
            self.last_activity = None

            logger.info(f"Initiating PTMP handshake with Packet Tracer at {self.host}:{self.port}...")
            self.state = PTMPSessionState.CONNECTING

            # Step 1: TCP Connect
            try:
                self.transport.connect()
            except (PTMPConnectionError, PTMPTimeoutError) as e:
                self.state = PTMPSessionState.ERROR
                self.error_message = f"TCP connection failed: {e}"
                logger.error(self.error_message)
                return False

            self.connected_at = datetime.now(timezone.utc)
            self.last_activity = self.connected_at

            # Step 2: Connection Negotiation
            try:
                self.state = PTMPSessionState.NEGOTIATING
                neg_frame = build_negotiation_frame(
                    client_uid=self.client_uid,
                    encoding=ENCODING_TEXT,
                    encryption=ENCRYPTION_NONE,
                    compression=COMPRESSION_NONE,
                    authentication=AUTH_MD5,
                )
                self.transport.send_frame(neg_frame)
                raw_neg_resp = self.transport.recv_frame()
                self.last_activity = datetime.now(timezone.utc)

                tokens = parse_tokens(raw_neg_resp)
                neg_data = parse_negotiation_response(tokens)

                self.server_uid = neg_data.get("server_uid")
                self.pt_version = neg_data.get("pt_version")
                self.negotiated_version = neg_data.get("version")
                self.server_timestamp = neg_data.get("server_timestamp")

                self.state = PTMPSessionState.NEGOTIATION_SUCCESSFUL
                logger.info(
                    f"PTMP negotiation successful! Server UID: {self.server_uid}, "
                    f"Version: {self.pt_version}"
                )
            except Exception as e:
                self.state = PTMPSessionState.ERROR
                self.error_message = f"Connection negotiation failed: {e}"
                logger.error(self.error_message)
                self.transport.close()
                return False

            # Step 3: Authentication Handshake
            try:
                self.state = PTMPSessionState.AUTHENTICATING
                # 3a: Send AuthRequest (Type 2)
                auth_req = build_auth_request_frame(self.app_id)
                self.transport.send_frame(auth_req)

                # 3b: Receive AuthChallenge (Type 3)
                raw_challenge_resp = self.transport.recv_frame()
                self.last_activity = datetime.now(timezone.utc)
                challenge_tokens = parse_tokens(raw_challenge_resp)
                challenge_str = parse_auth_challenge(challenge_tokens)

                logger.info(f"Received auth challenge from Packet Tracer: {challenge_str}")

                # 3c: Send AuthResponse (Type 4) with computed MD5
                auth_resp = build_auth_response_frame(
                    app_id=self.app_id,
                    challenge=challenge_str,
                    secret=self.shared_secret,
                )
                self.transport.send_frame(auth_resp)

                # 3d: Receive AuthStatus (Type 5) or Disconnect (Type 7)
                raw_status_resp = self.transport.recv_frame()
                self.last_activity = datetime.now(timezone.utc)
                status_tokens = parse_tokens(raw_status_resp)
                is_auth, msg = parse_auth_status(status_tokens)

                if is_auth:
                    self.state = PTMPSessionState.AUTHENTICATION_SUCCESSFUL
                    self.state = PTMPSessionState.IPC_READY
                    logger.info("PTMP authentication successful. Session state: IPC_READY.")
                    return True
                else:
                    # Packet Tracer rejected auth response or disconnected
                    self.state = PTMPSessionState.ERROR
                    self.auth_blocker_reason = (
                        "Packet Tracer rejected the authentication response. "
                        "Cisco Packet Tracer 9.0.0 requires registered ExApp metadata (.pta) "
                        "under the Configure Apps dialog and active Cisco NetAcad/Skills For All login."
                    )
                    self.error_message = f"Authentication rejected: {msg}"
                    logger.warning(f"PTMP auth blocker: {self.auth_blocker_reason}")
                    self.transport.close()
                    return False

            except Exception as e:
                self.state = PTMPSessionState.ERROR
                self.error_message = f"Authentication challenge-response failed: {e}"
                logger.error(self.error_message)
                self.transport.close()
                return False

    def send_keepalive(self) -> bool:
        """Send a KeepAlive frame (Type 6) to the server."""
        with self._lock:
            if not self.is_connected:
                logger.warning("Cannot send KeepAlive: session is not connected.")
                return False

            try:
                frame = build_keep_alive_frame()
                self.transport.send_frame(frame)
                self.last_activity = datetime.now(timezone.utc)
                logger.debug("PTMP KeepAlive frame transmitted.")
                return True
            except Exception as e:
                logger.error(f"Error sending PTMP KeepAlive: {e}")
                self.state = PTMPSessionState.ERROR
                self.error_message = f"KeepAlive failure: {e}"
                self.transport.close()
                return False

    def disconnect(self, reason: str = "Client requested disconnect") -> bool:
        """Send graceful Disconnect frame (Type 7) and close the TCP transport."""
        with self._lock:
            if self.transport.is_connected:
                try:
                    frame = build_disconnect_frame(reason)
                    self.transport.send_frame(frame)
                except Exception as e:
                    logger.debug(f"Disconnect frame send error (ignoring during teardown): {e}")
                finally:
                    self.transport.close()

            self.state = PTMPSessionState.DISCONNECTED
            self.server_uid = None
            self.pt_version = None
            self.negotiated_version = None
            self.server_timestamp = None
            logger.info("PTMP session disconnected.")
            return True

    def get_session_info(self) -> Dict[str, Any]:
        """Return diagnostic snapshot of the current PTMP session state."""
        return {
            "connected": self.transport.is_connected,
            "state": self.state.value,
            "server_uid": self.server_uid,
            "pt_version": self.pt_version,
            "negotiated_version": self.negotiated_version,
            "client_uid": self.client_uid,
            "app_id": self.app_id,
            "connected_at": self.connected_at,
            "last_activity": self.last_activity,
            "error_message": self.error_message,
            "auth_blocker_reason": self.auth_blocker_reason,
            "host": self.host,
            "port": self.port,
        }

