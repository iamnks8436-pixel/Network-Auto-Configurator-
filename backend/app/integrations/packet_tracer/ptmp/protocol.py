"""PTMP (Packet Tracer Messaging Protocol) low-level framing and protocol utilities.

Spec reference: CiscoPacketTracerPTMPSpecification.pdf & pt-cep-java-framework-9.0.0.0.jar
"""
from typing import Dict, Any, Tuple, Optional, List
import hashlib
from datetime import datetime, timezone
from app.integrations.packet_tracer.ptmp.exceptions import PTMPProtocolError


# Standard PTMP Message Types
MSG_TYPE_NEGOTIATION_REQUEST = 0
MSG_TYPE_NEGOTIATION_RESPONSE = 1
MSG_TYPE_AUTH_REQUEST = 2
MSG_TYPE_AUTH_CHALLENGE = 3
MSG_TYPE_AUTH_RESPONSE = 4
MSG_TYPE_AUTH_STATUS = 5
MSG_TYPE_KEEP_ALIVE = 6
MSG_TYPE_DISCONNECT = 7
MSG_TYPE_COMMUNICATION = 8
MSG_TYPE_IPC_MESSAGE = 101
MSG_TYPE_IPC_RESPONSE = 102
MSG_TYPE_IPC_EVENT = 103

# Protocol constants
DEFAULT_CLIENT_UID = "{c6fbf435-3234-48bb-af04-debc4e4cf9f3}"
DEFAULT_APP_ID = "net.netacad.cisco.ipctest"
DEFAULT_SHARED_SECRET = "cisco"
DEFAULT_KEEP_ALIVE_PERIOD = 2000000

# PTMP Encoding Options
ENCODING_TEXT = 1
ENCODING_BINARY = 2

# PTMP Encryption Options
ENCRYPTION_NONE = 1
ENCRYPTION_XOR = 2

# PTMP Compression Options
COMPRESSION_NONE = 1
COMPRESSION_ZLIB = 2

# PTMP Authentication Options
AUTH_CLEAR_TEXT = 1
AUTH_SIMPLE = 2
AUTH_MD5 = 4


def format_timestamp(dt: Optional[datetime] = None) -> str:
    """Format datetime as PTMP YYYYMMDDHHMMSS."""
    if dt is None:
        dt = datetime.now(timezone.utc)
    return dt.strftime("%Y%m%d%H%M%S")


def compute_md5_challenge_response(challenge: str, secret: str = DEFAULT_SHARED_SECRET) -> str:
    """Calculate uppercase MD5 digest for PTMP challenge-response (challenge + secret)."""
    data = (challenge + secret).encode("ascii")
    return hashlib.md5(data).hexdigest().upper()


def build_frame(msg_type: int, payload_str: str = "") -> bytes:
    """Format a standard text-mode PTMP LTV frame: <len>\x00<type>\x00<payload>."""
    body = f"{msg_type}\x00{payload_str}"
    frame = f"{len(body)}\x00{body}"
    return frame.encode("latin1")


def parse_tokens(raw_bytes: bytes) -> List[str]:
    """Split received bytes into null-terminated string tokens."""
    decoded = raw_bytes.decode("latin1", errors="replace")
    # If ends with \x00, split will have a trailing empty string
    tokens = decoded.split("\x00")
    if tokens and tokens[-1] == "":
        tokens.pop()
    return tokens


def build_negotiation_frame(
    client_uid: str = DEFAULT_CLIENT_UID,
    encoding: int = ENCODING_TEXT,
    encryption: int = ENCRYPTION_NONE,
    compression: int = COMPRESSION_NONE,
    authentication: int = AUTH_MD5,
    timestamp: Optional[str] = None,
    keep_alive: int = DEFAULT_KEEP_ALIVE_PERIOD,
    reserved: str = "",
) -> bytes:
    """Construct PTMP Connection Negotiation frame (Type 0)."""
    ts = timestamp or format_timestamp()
    # Format: signature\0 version\0 clientUid\0 encoding\0 encryption\0 compression\0 auth\0 timestamp\0 keepAlive\0 reserved\0
    props = (
        f"PTMP\x001\x00{client_uid}\x00{encoding}\x00{encryption}\x00"
        f"{compression}\x00{authentication}\x00{ts}\x00{keep_alive}\x00{reserved}\x00"
    )
    return build_frame(MSG_TYPE_NEGOTIATION_REQUEST, props)


def parse_negotiation_response(tokens: List[str]) -> Dict[str, Any]:
    """Parse PTMP Connection Negotiation Response (Type 1).

    Expected 12 tokens:
    0: length, 1: type (1), 2: signature, 3: version, 4: serverUid,
    5: encoding, 6: encryption, 7: compression, 8: authentication,
    9: timestamp, 10: keepAlive, 11: reserved (contains :PTVER...)
    """
    if len(tokens) < 12:
        raise PTMPProtocolError(f"Malformed negotiation response: expected >=12 tokens, got {len(tokens)}")

    msg_type = int(tokens[1]) if tokens[1].isdigit() else -1
    if msg_type != MSG_TYPE_NEGOTIATION_RESPONSE:
        if msg_type == MSG_TYPE_DISCONNECT:
            reason = tokens[2] if len(tokens) > 2 else "Unknown disconnect reason"
            raise PTMPProtocolError(f"Negotiation rejected by server: {reason}")
        raise PTMPProtocolError(f"Expected negotiation response (type 1), got type {msg_type}")

    signature = tokens[2]
    if signature != "PTMP":
        raise PTMPProtocolError(f"Invalid PTMP signature: {signature}")

    version = int(tokens[3]) if tokens[3].isdigit() else 1
    server_uid = tokens[4]
    encoding = int(tokens[5]) if tokens[5].isdigit() else 1
    encryption = int(tokens[6]) if tokens[6].isdigit() else 1
    compression = int(tokens[7]) if tokens[7].isdigit() else 1
    authentication = int(tokens[8]) if tokens[8].isdigit() else 4
    server_timestamp = tokens[9]
    keep_alive = int(tokens[10]) if tokens[10].isdigit() else 2000000
    reserved = tokens[11]

    # Extract Packet Tracer version from reserved field (format: :PTVER<ver>)
    pt_version = None
    if ":PTVER" in reserved:
        pt_version = reserved.split(":PTVER", 1)[1].strip()

    return {
        "signature": signature,
        "version": version,
        "server_uid": server_uid,
        "encoding": encoding,
        "encryption": encryption,
        "compression": compression,
        "authentication": authentication,
        "server_timestamp": server_timestamp,
        "keep_alive": keep_alive,
        "reserved": reserved,
        "pt_version": pt_version or reserved,
    }


def build_auth_request_frame(app_id: str = DEFAULT_APP_ID) -> bytes:
    """Construct PTMP AuthRequest frame (Type 2)."""
    return build_frame(MSG_TYPE_AUTH_REQUEST, f"{app_id}\x00")


def parse_auth_challenge(tokens: List[str]) -> str:
    """Parse PTMP AuthChallenge frame (Type 3) and return challenge string."""
    if len(tokens) < 3:
        raise PTMPProtocolError(f"Malformed auth challenge: expected >=3 tokens, got {len(tokens)}")

    msg_type = int(tokens[1]) if tokens[1].isdigit() else -1
    if msg_type != MSG_TYPE_AUTH_CHALLENGE:
        if msg_type == MSG_TYPE_DISCONNECT:
            reason = tokens[2] if len(tokens) > 2 else "Disconnected during auth challenge"
            raise PTMPProtocolError(f"Server disconnected during auth: {reason}")
        raise PTMPProtocolError(f"Expected auth challenge (type 3), got type {msg_type}")

    return tokens[2]


def build_auth_response_frame(
    app_id: str,
    challenge: str,
    secret: str = DEFAULT_SHARED_SECRET,
    custom_message: str = "",
) -> bytes:
    """Construct PTMP AuthResponse frame (Type 4) with MD5 digest."""
    digest = compute_md5_challenge_response(challenge, secret)
    payload = f"{app_id}\x00{digest}\x00{custom_message}\x00"
    return build_frame(MSG_TYPE_AUTH_RESPONSE, payload)


def parse_auth_status(tokens: List[str]) -> Tuple[bool, Optional[str]]:
    """Parse PTMP AuthStatus frame (Type 5) or Disconnect (Type 7).

    Returns (is_authenticated, message).
    """
    if len(tokens) < 2:
        return False, "Insufficient tokens in auth response"

    # Check for compound response (e.g. status true followed by Cep Disabled)
    joined = " ".join(tokens)
    if "cep disabled" in joined.lower():
        return False, "Application authenticated, but is currently disabled in Packet Tracer (Cep Disabled). Enable it under Extensions -> Configure Apps."

    msg_type = int(tokens[1]) if tokens[1].isdigit() else -1

    if msg_type == MSG_TYPE_AUTH_STATUS:
        raw_val = tokens[2].strip() if len(tokens) > 2 else ""
        first_token = raw_val.split("\x00")[0].strip().lower()
        is_authenticated = (first_token == "true")
        return is_authenticated, "Authentication successful" if is_authenticated else "Authentication rejected by Packet Tracer"

    if msg_type == MSG_TYPE_DISCONNECT:
        reason = tokens[2] if len(tokens) > 2 else ""
        return False, f"Server disconnected during authentication: {reason or 'App not registered or unauthorized'}"

    return False, f"Unexpected message type {msg_type} during authentication"


def build_keep_alive_frame() -> bytes:
    """Construct PTMP KeepAlive frame (Type 6)."""
    return build_frame(MSG_TYPE_KEEP_ALIVE, "")


def build_disconnect_frame(reason: str = "Client disconnecting") -> bytes:
    """Construct PTMP Disconnect frame (Type 7)."""
    return build_frame(MSG_TYPE_DISCONNECT, f"{reason}\x00")

