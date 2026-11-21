"""Client for executing commands and capturing streamed output on Packet Tracer TerminalLine."""
import time
from typing import Tuple, List, Optional
from app.core.logging import logger
from app.integrations.packet_tracer.ptmp.client import PTMPClient
from app.integrations.packet_tracer.workspace import (
    PacketTracerWorkspaceClient,
    PARAM_TYPE_STRING,
    PARAM_TYPE_QSTRING,
)
from app.integrations.packet_tracer.ptmp.protocol import parse_tokens


class TerminalLineClient:
    """Manages command execution and live output capture from Packet Tracer TerminalLine."""

    def __init__(self, ipc_client: PTMPClient, workspace: PacketTracerWorkspaceClient):
        self.ipc_client = ipc_client
        self.workspace = workspace
        self._subscribed = False

    def ensure_event_subscription(self):
        """Subscribe to TerminalLine.outputWritten events (Type 104)."""
        if self._subscribed:
            return

        try:
            # Type 104 frame: 104\0TerminalLine\0{00000000-0000-0000-0000-000000000000}\0outputWritten\0true\0
            body = "104\x00TerminalLine\x00{00000000-0000-0000-0000-000000000000}\x00outputWritten\x00true\x00"
            frame = f"{len(body)}\x00{body}".encode("latin1")
            self.ipc_client.transport.send_frame(frame)
            self._subscribed = True
            logger.info("Successfully subscribed to PTMP TerminalLine.outputWritten events.")
        except Exception as e:
            logger.warning(f"Failed to subscribe to TerminalLine events: {e}")

    def prepare_device_prompt(self, device_name: str, is_router: bool = False):
        """Ensure device terminal line is ready to accept commands."""
        calls_prompt = [
            ("network", []),
            ("getDevice", [(PARAM_TYPE_QSTRING, device_name)]),
            ("getCommandLine", []),
            ("getPrompt", []),
        ]
        ok, prompt_val, _ = self.workspace._send_ipc_calls(calls_prompt, timeout=3.0)
        prompt_str = str(prompt_val or "").strip()

        if is_router:
            # Handle initial configuration dialog if router was newly spawned
            if "initial configuration dialog" in prompt_str.lower():
                logger.info(f"Router '{device_name}' at initial config dialog; answering 'no'...")
                calls_no = [
                    ("network", []),
                    ("getDevice", [(PARAM_TYPE_QSTRING, device_name)]),
                    ("getCommandLine", []),
                    ("enterCommand", [(PARAM_TYPE_STRING, "no")]),
                ]
                self.workspace._send_ipc_calls(calls_no, timeout=3.0)
                time.sleep(0.5)

                calls_enter = [
                    ("network", []),
                    ("getDevice", [(PARAM_TYPE_QSTRING, device_name)]),
                    ("getCommandLine", []),
                    ("enterCommand", [(PARAM_TYPE_STRING, "")]),
                ]
                self.workspace._send_ipc_calls(calls_enter, timeout=3.0)
                time.sleep(0.5)

            # Ensure in privileged exec mode (Router#)
            calls_chk = [
                ("network", []),
                ("getDevice", [(PARAM_TYPE_QSTRING, device_name)]),
                ("getCommandLine", []),
                ("getPrompt", []),
            ]
            ok_chk, p_chk, _ = self.workspace._send_ipc_calls(calls_chk, timeout=3.0)
            if p_chk and str(p_chk).endswith(">"):
                calls_en = [
                    ("network", []),
                    ("getDevice", [(PARAM_TYPE_QSTRING, device_name)]),
                    ("getCommandLine", []),
                    ("enterCommand", [(PARAM_TYPE_STRING, "enable")]),
                ]
                self.workspace._send_ipc_calls(calls_en, timeout=3.0)
                time.sleep(0.3)

    def execute_terminal_command(
        self,
        device_name: str,
        command_str: str,
        is_router: bool = False,
        timeout: float = 8.0,
        stop_patterns: Optional[List[str]] = None,
    ) -> Tuple[bool, str]:
        """Execute a command on a device's TerminalLine and collect all streamed output text.

        Args:
            device_name: Packet Tracer device name (e.g. 'PC1', 'R1')
            command_str: Command string (e.g. 'ping 192.168.1.1', 'tracert 10.0.12.2')
            is_router: True if device is a Cisco router/switch
            timeout: Max seconds to collect output
            stop_patterns: Optional string fragments indicating command completion

        Returns:
            (success: bool, raw_output: str)
        """
        self.ensure_event_subscription()
        self.prepare_device_prompt(device_name, is_router=is_router)

        # Send enterCommand on the device's TerminalLine
        calls_exec = [
            ("network", []),
            ("getDevice", [(PARAM_TYPE_QSTRING, device_name)]),
            ("getCommandLine", []),
            ("enterCommand", [(PARAM_TYPE_STRING, command_str)]),
        ]
        ok_cmd, _, err_cmd = self.workspace._send_ipc_calls(calls_exec, timeout=3.0)
        if not ok_cmd:
            return False, f"Failed to deliver command to {device_name}: {err_cmd}"

        default_stops = [
            "Packets: Sent =",
            "Success rate is",
            "Trace complete",
            "Request timed out",
            "Destination host unreachable",
            "Bad IP address",
        ]
        active_stops = (stop_patterns or []) + default_stops

        output_chunks: List[str] = []
        start_time = time.time()

        while time.time() - start_time < timeout:
            raw_frame = None
            if hasattr(self.ipc_client, "event_queue") and self.ipc_client.event_queue:
                raw_frame = self.ipc_client.event_queue.pop(0)
            else:
                try:
                    raw_frame = self.ipc_client.transport.recv_frame(timeout=0.5)
                except Exception:
                    pass

            if raw_frame:
                tokens = parse_tokens(raw_frame)

                # Check for Type 103 (IPCEventLTV) and eventName 'outputWritten'
                # Tokens format: [<len>, 103, <timestamp>, TerminalLine, <uuid>, outputWritten, 8, <text>, ...]
                if len(tokens) >= 8 and tokens[1] == "103" and tokens[5] == "outputWritten":
                    chunk = tokens[7]
                    output_chunks.append(chunk)
                    full_text = "".join(output_chunks)

                    # Check if any completion pattern matched
                    for pat in active_stops:
                        if pat.lower() in full_text.lower():
                            # Give a brief moment for final newline or statistics summary to land
                            time.sleep(0.3)
                            # Drain any immediately available trailing chunks
                            self._drain_buffered_output(output_chunks)
                            return True, "".join(output_chunks).strip()

        full_output = "".join(output_chunks).strip()
        if full_output:
            return True, full_output

        return False, "Command timed out waiting for output."

    def _drain_buffered_output(self, output_chunks: List[str]):
        """Drain any remaining buffered frame slices with a zero-delay read."""
        if hasattr(self.ipc_client, "event_queue"):
            while self.ipc_client.event_queue:
                raw = self.ipc_client.event_queue.pop(0)
                toks = parse_tokens(raw)
                if len(toks) >= 8 and toks[1] == "103" and toks[5] == "outputWritten":
                    output_chunks.append(toks[7])

        for _ in range(5):
            try:
                raw = self.ipc_client.transport.recv_frame(timeout=0.05)
                toks = parse_tokens(raw)
                if len(toks) >= 8 and toks[1] == "103" and toks[5] == "outputWritten":
                    output_chunks.append(toks[7])
            except Exception:
                break

    def execute_command(self, device_name: str, command_str: str, timeout: float = 5.0, is_router: bool = True) -> str:
        """Convenience method to execute a command and return raw output string."""
        _, output = self.execute_terminal_command(
            device_name=device_name,
            command_str=command_str,
            is_router=is_router,
            timeout=timeout,
        )
        return output
