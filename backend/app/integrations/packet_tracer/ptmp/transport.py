"""TCP transport layer for PTMP communications."""
import socket
import select
from typing import Optional
from app.core.logging import logger
from app.integrations.packet_tracer.ptmp.exceptions import (
    PTMPConnectionError,
    PTMPTimeoutError,
    PTMPProtocolError,
)


class PTMPTransport:
    """Manages low-level TCP socket connection, reading, and writing of PTMP frames."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 39000,
        connect_timeout: float = 5.0,
        read_timeout: float = 5.0,
        write_timeout: float = 5.0,
    ):
        self.host = host
        self.port = port
        self.connect_timeout = connect_timeout
        self.read_timeout = read_timeout
        self.write_timeout = write_timeout
        self._sock: Optional[socket.socket] = None

    @property
    def is_connected(self) -> bool:
        """Return True if socket exists and appears open."""
        return self._sock is not None

    def connect(self) -> None:
        """Open TCP socket to Packet Tracer IPC port."""
        if self._sock is not None:
            self.close()

        logger.info(f"Opening PTMP TCP connection to {self.host}:{self.port}...")
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(self.connect_timeout)
            sock.connect((self.host, self.port))
            # Set to non-blocking or managed timeouts
            sock.settimeout(self.read_timeout)
            self._sock = sock
            logger.info(f"Connected to PTMP server at {self.host}:{self.port}")
        except socket.timeout as e:
            self.close()
            raise PTMPTimeoutError(f"Connection timeout connecting to {self.host}:{self.port}: {e}") from e
        except OSError as e:
            self.close()
            raise PTMPConnectionError(f"Failed to connect to PTMP server at {self.host}:{self.port}: {e}") from e

    def send_frame(self, data: bytes) -> None:
        """Transmit raw frame bytes over the socket."""
        if not self._sock:
            raise PTMPConnectionError("Cannot send data: socket is not connected")

        try:
            self._sock.settimeout(self.write_timeout)
            self._sock.sendall(data)
        except socket.timeout as e:
            raise PTMPTimeoutError(f"Socket write timeout sending {len(data)} bytes: {e}") from e
        except OSError as e:
            self.close()
            raise PTMPConnectionError(f"Socket error during send: {e}") from e

    def recv_frame(self, timeout: Optional[float] = None) -> bytes:
        """Read a complete PTMP frame from the socket.

        In PTMP text mode, the frame starts with `<len_ascii>\x00`, followed by
        exactly `len` bytes of message body.
        """
        if not self._sock:
            raise PTMPConnectionError("Cannot receive data: socket is not connected")

        eff_timeout = timeout if timeout is not None else self.read_timeout

        # 1. Read until the first null-delimiter to determine frame length
        len_buf = bytearray()
        while True:
            try:
                self._sock.settimeout(eff_timeout)
                chunk = self._sock.recv(1)
            except socket.timeout as e:
                raise PTMPTimeoutError(f"Socket read timeout waiting for frame length: {e}") from e
            except OSError as e:
                self.close()
                raise PTMPConnectionError(f"Socket error reading frame header: {e}") from e

            if not chunk:
                self.close()
                raise PTMPConnectionError("Connection closed by peer while reading frame header")

            if chunk == b"\x00":
                break

            len_buf.extend(chunk)
            if len(len_buf) > 16:
                raise PTMPProtocolError(f"Length field exceeded max sanity limit: {repr(bytes(len_buf))}")

        len_str = len_buf.decode("ascii", errors="replace")
        if not len_str.isdigit():
            raise PTMPProtocolError(f"Non-numeric length header in PTMP frame: {repr(len_str)}")

        expected_body_len = int(len_str)

        # 2. Read exactly expected_body_len bytes
        body_buf = bytearray()
        while len(body_buf) < expected_body_len:
            remaining = expected_body_len - len(body_buf)
            try:
                self._sock.settimeout(eff_timeout)
                chunk = self._sock.recv(min(4096, remaining))
            except socket.timeout as e:
                raise PTMPTimeoutError(
                    f"Socket read timeout after receiving {len(body_buf)}/{expected_body_len} bytes: {e}"
                ) from e
            except OSError as e:
                self.close()
                raise PTMPConnectionError(f"Socket error reading frame body: {e}") from e

            if not chunk:
                self.close()
                raise PTMPConnectionError("Connection closed by peer during frame payload read")

            body_buf.extend(chunk)

        # Full frame: length + \x00 + body
        return bytes(len_buf) + b"\x00" + bytes(body_buf)

    def close(self) -> None:
        """Safely close and clean up the socket."""
        if self._sock is not None:
            try:
                self._sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
            logger.info("PTMP socket closed.")

