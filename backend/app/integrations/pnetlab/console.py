"""PNETLab Telnet Console Integration (Task 13.5).

Provides a pure-socket RFC 854 Telnet client (compatible with Python 3.13/3.14+ where
stdlib telnetlib was removed) tailored for Cisco IOS, IOL, vIOS, vIOS-L2, VPCS, and Linux
consoles exposed by PNETLab.
"""
from concurrent.futures import ThreadPoolExecutor, as_completed
import re
import socket
import threading
import time
from typing import Any, Dict, List, Optional, Tuple
from pydantic import BaseModel, Field

from app.core.logging import logger
from app.integrations.pnetlab.exceptions import PNETLabConnectionError

# Telnet IAC bytes (RFC 854)
IAC = 255
DONT = 254
DO = 253
WONT = 252
WILL = 251
SB = 250
SE = 240

IOS_ERROR_PATTERNS = [
    re.compile(r"%\s*Invalid input detected", re.IGNORECASE),
    re.compile(r"%\s*Incomplete command", re.IGNORECASE),
    re.compile(r"%\s*Ambiguous command", re.IGNORECASE),
    re.compile(r"%\s*Unknown command", re.IGNORECASE),
    re.compile(r"%\s*Bad IP address", re.IGNORECASE),
    re.compile(r"%\s*Overlaps with", re.IGNORECASE),
]

PROMPT_REGEX = re.compile(
    r"(?:[\w\-\.\/]+(?:\([^\)]+\))?[>#\$]\s*$|VPCS\[\d+\]>\s*$|login:\s*$|Password:\s*$)",
    re.MULTILINE,
)


class ConsoleCommandResult(BaseModel):
    """Structured result of a single CLI command execution."""
    command: str
    output: str
    success: bool = True
    error_message: Optional[str] = None
    duration_ms: float = 0.0


def strip_telnet_iac(raw: bytes, sock: Optional[socket.socket] = None) -> str:
    """Process Telnet IAC negotiation bytes and return clean UTF-8/ASCII text."""
    out = bytearray()
    i = 0
    n = len(raw)
    while i < n:
        b = raw[i]
        if b == IAC and i + 1 < n:
            cmd = raw[i + 1]
            if cmd in (DO, DONT, WILL, WONT) and i + 2 < n:
                opt = raw[i + 2]
                if sock is not None:
                    try:
                        if cmd == DO:
                            sock.sendall(bytes([IAC, WONT, opt]))
                        elif cmd == WILL:
                            sock.sendall(bytes([IAC, DONT, opt]))
                    except OSError:
                        pass
                i += 3
                continue
            elif cmd == SB:
                # Skip subnegotiation until IAC SE
                end = i + 2
                while end + 1 < n and not (raw[end] == IAC and raw[end + 1] == SE):
                    end += 1
                i = end + 2
                continue
            else:
                i += 2
                continue
        out.append(b)
        i += 1
    return out.decode("utf-8", errors="replace")


class PNETLabConsoleSession:
    """Manages a single TCP Telnet console session to a PNETLab node."""

    def __init__(
        self,
        host: str,
        port: int,
        node_name: str = "device",
        connect_timeout: float = 5.0,
        read_timeout: float = 10.0,
    ):
        self.host = host
        self.port = port
        self.node_name = node_name
        self.connect_timeout = connect_timeout
        self.read_timeout = read_timeout
        self._sock: Optional[socket.socket] = None
        self._lock = threading.Lock()
        self.connected = False

    def connect(self) -> None:
        """Open TCP socket to the node's Telnet console port."""
        with self._lock:
            self._close_unlocked()
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sock.settimeout(self.connect_timeout)
                sock.connect((self.host, self.port))
                sock.settimeout(0.5)
                self._sock = sock
                self.connected = True
                logger.info("Connected Telnet console to %s (%s:%d)", self.node_name, self.host, self.port)
            except OSError as exc:
                self.connected = False
                raise PNETLabConnectionError(
                    f"Failed to connect Telnet console for {self.node_name} at {self.host}:{self.port}: {exc}"
                ) from exc

    def reconnect(self) -> None:
        """Safely close and re-establish the Telnet console connection."""
        self.close()
        self.connect()

    def _close_unlocked(self) -> None:
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
        self.connected = False

    def close(self) -> None:
        """Close the Telnet console socket."""
        with self._lock:
            self._close_unlocked()

    def _read_available(self, wait_sec: float = 0.25) -> str:
        """Read currently buffered bytes from the socket."""
        if not self._sock:
            return ""
        self._sock.settimeout(wait_sec)
        chunks: List[str] = []
        while True:
            try:
                data = self._sock.recv(4096)
                if not data:
                    self.connected = False
                    break
                chunks.append(strip_telnet_iac(data, self._sock))
                self._sock.settimeout(0.1)
            except socket.timeout:
                break
            except OSError:
                self.connected = False
                break
        return "".join(chunks)

    def _send_raw(self, text: str) -> None:
        if not self._sock or not self.connected:
            raise PNETLabConnectionError(f"Console for {self.node_name} is not connected.")
        try:
            self._sock.sendall(text.encode("ascii", errors="replace"))
        except OSError as exc:
            self.connected = False
            raise PNETLabConnectionError(f"Telnet write failed on {self.node_name}: {exc}") from exc

    def wait_for_ready(
        self,
        timeout_sec: float = 60.0,
        username: Optional[str] = None,
        password: Optional[str] = None,
        enable_password: Optional[str] = None,
    ) -> str:
        """Wait for device to finish booting and reach an interactive CLI prompt.

        Automatically handles Cisco initial configuration dialog and 'Press RETURN'.
        """
        if not self.connected:
            self.connect()

        deadline = time.time() + timeout_sec
        accumulated = ""
        sent_initial_cr = False

        while time.time() < deadline:
            chunk = self._read_available(wait_sec=0.5)
            if chunk:
                accumulated += chunk
                lower = accumulated.lower()

                if "initial configuration dialog" in lower and "[yes/no]" in lower:
                    self._send_raw("no\r\n")
                    accumulated = ""
                    continue

                if "press return to get started" in lower:
                    self._send_raw("\r\n")
                    accumulated = ""
                    continue

                if "login:" in lower or "username:" in lower:
                    if username:
                        self._send_raw(f"{username}\r\n")
                        accumulated = ""
                        continue

                if "password:" in lower:
                    if password:
                        self._send_raw(f"{password}\r\n")
                        accumulated = ""
                        continue

                if PROMPT_REGEX.search(accumulated):
                    # Enter privileged EXEC if at '>' prompt
                    stripped = accumulated.rstrip()
                    if stripped.endswith(">") and not stripped.startswith("VPCS"):
                        self._send_raw("enable\r\n")
                        time.sleep(0.3)
                        post_en = self._read_available(0.4)
                        if "password:" in post_en.lower() and enable_password:
                            self._send_raw(f"{enable_password}\r\n")
                            post_en += self._read_available(0.4)
                        accumulated += post_en
                    # Disable paging for Cisco IOS
                    if "#" in accumulated:
                        self._send_raw("terminal length 0\r\n")
                        self._read_available(0.3)
                    return accumulated
            else:
                if not sent_initial_cr:
                    self._send_raw("\r\n")
                    sent_initial_cr = True
                else:
                    time.sleep(0.5)
                    self._send_raw("\r\n")

        raise PNETLabConnectionError(
            f"Timed out waiting for CLI prompt on {self.node_name} ({self.host}:{self.port}) after {timeout_sec}s"
        )

    def send_command(self, command: str, timeout_sec: Optional[float] = None) -> ConsoleCommandResult:
        """Execute a single CLI command and capture output until prompt returns."""
        t0 = time.time()
        effective_timeout = timeout_sec or self.read_timeout
        if not self.connected:
            self.connect()

        # Drain any stale output
        self._read_available(0.05)
        self._send_raw(command.rstrip("\r\n") + "\r\n")

        deadline = time.time() + effective_timeout
        output_parts: List[str] = []

        while time.time() < deadline:
            chunk = self._read_available(wait_sec=0.3)
            if chunk:
                output_parts.append(chunk)
                joined = "".join(output_parts)
                if "--More--" in joined:
                    self._send_raw(" ")
                if PROMPT_REGEX.search(joined):
                    break
            else:
                # If we already have output and no prompt regex matched, wait briefly
                if output_parts and PROMPT_REGEX.search("".join(output_parts)):
                    break

        full_output = "".join(output_parts)
        duration_ms = round((time.time() - t0) * 1000.0, 2)

        error_msg = None
        for pat in IOS_ERROR_PATTERNS:
            m = pat.search(full_output)
            if m:
                error_msg = f"CLI syntax/execution error detected: {m.group(0)}"
                break

        return ConsoleCommandResult(
            command=command,
            output=full_output,
            success=(error_msg is None),
            error_message=error_msg,
            duration_ms=duration_ms,
        )

    def send_commands(self, commands: List[str], stop_on_error: bool = False) -> List[ConsoleCommandResult]:
        """Execute a sequence of CLI commands."""
        results: List[ConsoleCommandResult] = []
        for cmd in commands:
            res = self.send_command(cmd)
            results.append(res)
            if stop_on_error and not res.success:
                break
        return results


class PNETLabConsoleManager:
    """Manages concurrent Telnet console sessions across multiple PNETLab nodes."""

    def __init__(self, pnetlab_client: Any):
        self._client = pnetlab_client
        self._sessions: Dict[str, PNETLabConsoleSession] = {}
        self._lock = threading.Lock()

    def get_session(
        self,
        node_id: str,
        node_name: Optional[str] = None,
        port: Optional[int] = None,
    ) -> PNETLabConsoleSession:
        """Discover console port and return (or create) a console session for node_id."""
        nid = str(node_id)
        with self._lock:
            existing = self._sessions.get(nid)
            if existing and existing.connected:
                return existing

        resolved_port = port or self._client.nodes.get_node_console_port(nid)
        if not resolved_port:
            raise PNETLabConnectionError(
                f"No Telnet console port available for PNETLab node {nid}. Ensure the node is running."
            )
        session = PNETLabConsoleSession(
            host=self._client.settings.HOST,
            port=resolved_port,
            node_name=node_name or f"node-{nid}",
        )
        session.connect()
        with self._lock:
            self._sessions[nid] = session
        return session

    def execute_parallel(
        self,
        node_commands: Dict[str, List[str]],
        max_workers: int = 5,
    ) -> Dict[str, List[ConsoleCommandResult]]:
        """Execute command batches across multiple PNETLab nodes concurrently."""
        results: Dict[str, List[ConsoleCommandResult]] = {}

        def _worker(nid: str, cmds: List[str]) -> Tuple[str, List[ConsoleCommandResult]]:
            sess = self.get_session(nid)
            return nid, sess.send_commands(cmds)

        with ThreadPoolExecutor(max_workers=min(max_workers, max(1, len(node_commands)))) as pool:
            futures = {pool.submit(_worker, nid, cmds): nid for nid, cmds in node_commands.items()}
            for fut in as_completed(futures):
                nid = futures[fut]
                results[nid] = fut.result()[1]
        return results

    def close_all(self) -> None:
        """Close all managed Telnet console sessions."""
        with self._lock:
            for sess in self._sessions.values():
                sess.close()
            self._sessions.clear()

