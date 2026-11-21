"""Exceptions for PTMP IPC protocol and transport."""


class PTMPError(Exception):
    """Base exception for all PTMP operations."""
    pass


class PTMPConnectionError(PTMPError):
    """Raised when TCP connection fails or is unexpectedly severed."""
    pass


class PTMPTimeoutError(PTMPError):
    """Raised when a socket read/write operation times out."""
    pass


class PTMPProtocolError(PTMPError):
    """Raised when a malformed frame or unrecognized protocol structure is received."""
    pass


class PTMPNegotiationError(PTMPError):
    """Raised when PTMP connection negotiation fails or is rejected."""
    pass


class PTMPAuthenticationError(PTMPError):
    """Raised when authentication challenge-response is rejected by Packet Tracer."""
    pass

