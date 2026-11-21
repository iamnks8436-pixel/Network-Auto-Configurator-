"""Low-level Cisco Packet Tracer workspace and PTMP IPC interaction engine."""
import time
import threading
from typing import List, Tuple, Any, Optional
from app.core.logging import logger
from app.integrations.packet_tracer.ptmp.client import PTMPClient
from app.integrations.packet_tracer.ptmp.protocol import parse_tokens
from app.integrations.packet_tracer.ptmp.exceptions import (
    PTMPError,
    PTMPConnectionError,
    PTMPTimeoutError,
    PTMPProtocolError,
)

# PTMP IPC Parameter Encodings
PARAM_TYPE_VOID = 0
PARAM_TYPE_BYTE = 1
PARAM_TYPE_BOOL = 2
PARAM_TYPE_SHORT = 3
PARAM_TYPE_INT = 4
PARAM_TYPE_LONG = 5
PARAM_TYPE_FLOAT = 6
PARAM_TYPE_DOUBLE = 7
PARAM_TYPE_STRING = 8
PARAM_TYPE_QSTRING = 9

MSG_TYPE_IPC_MESSAGE = 100
MSG_TYPE_IPC_ERROR = 101
MSG_TYPE_IPC_RESPONSE = 102


class PacketTracerWorkspaceClient:
    """Executes verified PTMP IPC commands on the active Packet Tracer workspace."""

    def __init__(self, client: PTMPClient):
        self.client = client
        self._msg_id_counter = 1
        self._lock = threading.Lock()

    def _next_message_id(self) -> int:
        with self._lock:
            mid = self._msg_id_counter
            self._msg_id_counter += 1
            return mid

    def _send_ipc_calls(
        self,
        calls: List[Tuple[str, List[Tuple[int, Any]]]],
        timeout: float = 5.0,
    ) -> Tuple[bool, Any, Optional[str]]:
        """Encode and transmit a chain of IPCCalls over PTMP and parse the response.

        Returns:
            (success: bool, return_value: Any, error_message: Optional[str])
        """
        if not self.client.is_connected:
            raise PTMPConnectionError("PTMP client is not connected to Packet Tracer.")

        if not self.client.is_ipc_ready:
            raise PTMPError("PTMP session is not in IPC_READY state. Complete authentication first.")

        msg_id = self._next_message_id()

        # Build payload of calls
        calls_payload = ""
        for name, params in calls:
            calls_payload += f"{name}\x00"
            for p_type, p_val in params:
                calls_payload += f"{p_type}\x00{p_val}\x00"
            calls_payload += "0\x00"  # Terminate param list with VoidParameter

        body = f"{MSG_TYPE_IPC_MESSAGE}\x00{msg_id}\x00{calls_payload}"
        frame = f"{len(body)}\x00{body}".encode("latin1")

        logger.debug(f"Transmitting IPC call (msg_id={msg_id}) frame: {len(frame)} bytes")

        try:
            self.client.transport.send_frame(frame)
        except Exception as e:
            logger.error(f"PTMP transport error during IPC call: {e}")
            raise PTMPConnectionError(f"Communication failure during IPC call: {e}") from e

        deadline = time.time() + timeout
        while time.time() < deadline:
            remaining = max(0.1, deadline - time.time())
            try:
                raw_resp = self.client.transport.recv_frame(timeout=remaining)
            except Exception as e:
                logger.error(f"PTMP transport error during IPC call receive: {e}")
                raise PTMPConnectionError(f"Communication failure during IPC call: {e}") from e

            tokens = parse_tokens(raw_resp)
            if len(tokens) < 2:
                continue

            msg_type = int(tokens[1]) if tokens[1].isdigit() else -1

            # Asynchronous Event (Type 103): buffer into client's event queue
            if msg_type == 103:
                if not hasattr(self.client, "event_queue"):
                    self.client.event_queue = []
                self.client.event_queue.append(raw_resp)
                continue

            # Check for IPCResponseLTV (102)
            if msg_type == MSG_TYPE_IPC_RESPONSE:
                # Check for Pair (Type 14): [<len>, 102, <msg_id>, 14, <type1>, <val1>, <type2>, <val2>]
                if len(tokens) >= 6 and tokens[3] == "14":
                    val1 = tokens[5]
                    val2 = tokens[7] if len(tokens) > 7 else ""
                    return True, (val1, val2), None
                # Response tokens: [<len>, 102, <msg_id>, <optional_type>, <optional_value>]
                elif len(tokens) >= 5:
                    return True, tokens[4], None
                elif len(tokens) == 4:
                    return True, tokens[3], None
                else:
                    return True, None, None

            # Check for IPCErrorLTV (101)
            if msg_type == MSG_TYPE_IPC_ERROR:
                source = tokens[3] if len(tokens) > 3 else "PacketTracer"
                err_msg = tokens[4] if len(tokens) > 4 else "Unspecified IPC error"
                return False, None, f"{source}: {err_msg}"

            return False, None, f"Unexpected PTMP response message type {msg_type}"

        return False, None, f"IPC call (msg_id={msg_id}) timed out waiting for response"

    def add_device(self, device_type: int, model: str, x: float, y: float) -> str:
        """Create a new network device on the Packet Tracer Logical Workspace canvas.

        Args:
            device_type: Packet Tracer DeviceType integer (e.g. 0 for router, 1 for switch)
            model: Hardware model name (e.g. "2911", "2960-24TT")
            x: Target X canvas coordinate
            y: Target Y canvas coordinate

        Returns:
            The device identifier/name assigned by Packet Tracer (e.g. "Router0", "Switch0").

        Raises:
            PTMPError if creation fails or is rejected.
        """
        calls = [
            ("appWindow", []),
            ("getActiveWorkspace", []),
            ("getLogicalWorkspace", []),
            (
                "addDevice",
                [
                    (PARAM_TYPE_INT, device_type),
                    (PARAM_TYPE_STRING, model),
                    (PARAM_TYPE_DOUBLE, float(x)),
                    (PARAM_TYPE_DOUBLE, float(y)),
                ],
            ),
        ]

        logger.info(f"Adding PT device: type={device_type}, model='{model}', x={x}, y={y}")
        success, ret_val, err = self._send_ipc_calls(calls, timeout=10.0)

        if not success or not ret_val:
            error_text = err or "Packet Tracer did not return a valid device identifier"
            logger.error(f"Failed to add device '{model}' in Packet Tracer: {error_text}")
            raise PTMPError(f"Device creation failed: {error_text}")

        assigned_name = str(ret_val).strip()
        logger.info(f"Successfully created device in Packet Tracer: '{assigned_name}'")
        return assigned_name

    def rename_device(self, old_name: str, new_name: str) -> bool:
        """Rename an existing device in the Packet Tracer workspace.

        Args:
            old_name: Current name of the device (e.g. "Router0")
            new_name: Target new name (e.g. "Core-R1")

        Returns:
            True if rename succeeded.
        """
        if old_name == new_name:
            return True

        calls = [
            ("network", []),
            ("getDevice", [(PARAM_TYPE_QSTRING, old_name)]),
            ("setName", [(PARAM_TYPE_QSTRING, new_name)]),
        ]

        logger.info(f"Renaming PT device '{old_name}' -> '{new_name}'")
        success, _, err = self._send_ipc_calls(calls, timeout=5.0)

        if not success:
            logger.warning(f"Could not rename device '{old_name}' to '{new_name}': {err}")
            return False

        logger.info(f"Device successfully renamed to '{new_name}'")
        return True

    def get_device_count(self) -> int:
        """Query total number of devices currently existing in Packet Tracer."""
        calls = [
            ("network", []),
            ("getDeviceCount", []),
        ]
        success, ret_val, err = self._send_ipc_calls(calls, timeout=5.0)
        if success and ret_val is not None:
            try:
                return int(ret_val)
            except ValueError:
                pass
        return 0

    def get_device_name(self, name: str) -> Optional[str]:
        """Verify existence of a device by querying its name."""
        calls = [
            ("network", []),
            ("getDevice", [(PARAM_TYPE_QSTRING, name)]),
            ("getName", []),
        ]
        success, ret_val, _ = self._send_ipc_calls(calls, timeout=5.0)
        if success and ret_val:
            return str(ret_val).strip()
        return None

    def create_link(
        self,
        src_dev: str,
        src_port: str,
        dst_dev: str,
        dst_port: str,
        connect_type: int = 8100,
    ) -> bool:
        """Create a physical cable/link between two device interfaces in Packet Tracer.

        Uses verified Cisco PTMP call:
            appWindow.getActiveWorkspace().getLogicalWorkspace().createLink(
                QString dev1, String port1, QString dev2, String port2, int connectType
            )

        Args:
            src_dev: Source device name (e.g. 'R1')
            src_port: Source interface name (e.g. 'GigabitEthernet0/0')
            dst_dev: Destination device name (e.g. 'SW2-Root')
            dst_port: Destination interface name (e.g. 'GigabitEthernet0/1')
            connect_type: ConnectType integer (e.g. 8100 for straight, 8101 for crossover)

        Returns:
            True if creation succeeded, False otherwise.
        """
        calls = [
            ("appWindow", []),
            ("getActiveWorkspace", []),
            ("getLogicalWorkspace", []),
            (
                "createLink",
                [
                    (PARAM_TYPE_QSTRING, src_dev),
                    (PARAM_TYPE_STRING, src_port),
                    (PARAM_TYPE_QSTRING, dst_dev),
                    (PARAM_TYPE_STRING, dst_port),
                    (PARAM_TYPE_INT, int(connect_type)),
                ],
            ),
        ]

        logger.info(
            f"Creating PT link: '{src_dev}':{src_port} <--> '{dst_dev}':{dst_port} "
            f"(type={connect_type})"
        )
        success, ret_val, err = self._send_ipc_calls(calls, timeout=10.0)

        if not success or str(ret_val).lower() != "true":
            logger.warning(
                f"Failed to create link '{src_dev}':{src_port} <--> '{dst_dev}':{dst_port}: "
                f"ret={ret_val}, err={err}"
            )
            return False

        logger.info(f"Successfully created link '{src_dev}':{src_port} <--> '{dst_dev}':{dst_port}'")
        return True

    def delete_link(self, dev_name: str, port_name: str) -> bool:
        """Remove a link attached to a device port in Packet Tracer."""
        calls = [
            ("appWindow", []),
            ("getActiveWorkspace", []),
            ("getLogicalWorkspace", []),
            (
                "deleteLink",
                [
                    (PARAM_TYPE_QSTRING, dev_name),
                    (PARAM_TYPE_STRING, port_name),
                ],
            ),
        ]
        success, ret_val, err = self._send_ipc_calls(calls, timeout=5.0)
        return success and str(ret_val).lower() == "true"

    def get_link_count(self) -> int:
        """Query total count of active links on the Packet Tracer canvas."""
        calls = [
            ("network", []),
            ("getLinkCount", []),
        ]
        success, ret_val, _ = self._send_ipc_calls(calls, timeout=5.0)
        if success and ret_val is not None:
            try:
                return int(ret_val)
            except ValueError:
                pass
        return 0

    def get_device_ports(self, dev_name: str) -> List[str]:
        """Query all available port names on an instantiated Packet Tracer device."""
        calls_count = [
            ("network", []),
            ("getDevice", [(PARAM_TYPE_QSTRING, dev_name)]),
            ("getPortCount", []),
        ]
        success, count_val, _ = self._send_ipc_calls(calls_count, timeout=5.0)
        if not success or not count_val:
            return []

        try:
            port_count = int(count_val)
        except ValueError:
            return []

        port_names: List[str] = []
        for i in range(port_count):
            calls_p = [
                ("network", []),
                ("getDevice", [(PARAM_TYPE_QSTRING, dev_name)]),
                ("getPortAt", [(PARAM_TYPE_INT, i)]),
                ("getName", []),
            ]
            s, name_val, _ = self._send_ipc_calls(calls_p, timeout=5.0)
            if s and name_val:
                port_names.append(str(name_val).strip())

        return port_names

    def is_port_connected(self, dev_name: str, port_name: str) -> bool:
        """Verify whether a port on a device has an active cable link attached."""
        calls = [
            ("network", []),
            ("getDevice", [(PARAM_TYPE_QSTRING, dev_name)]),
            ("getPort", [(PARAM_TYPE_STRING, port_name)]),
            ("getLink", []),
            ("getConnectionType", []),
        ]
        success, ret_val, _ = self._send_ipc_calls(calls, timeout=5.0)
        return success and ret_val is not None

    def get_port_connect_type(self, dev_name: str, port_name: str) -> Optional[int]:
        """Query the ConnectType integer of the cable attached to a port."""
        calls = [
            ("network", []),
            ("getDevice", [(PARAM_TYPE_QSTRING, dev_name)]),
            ("getPort", [(PARAM_TYPE_STRING, port_name)]),
            ("getLink", []),
            ("getConnectionType", []),
        ]
        success, ret_val, _ = self._send_ipc_calls(calls, timeout=5.0)
        if success and ret_val is not None:
            try:
                return int(ret_val)
            except ValueError:
                pass
        return None

    def save_project_as(self, file_path: str) -> Tuple[bool, Optional[str]]:
        """Save current Packet Tracer canvas to a .pkt file via official PTMP IPC appWindow.fileSaveAs.
        
        Args:
            file_path: Absolute destination path for the .pkt file.
            
        Returns:
            Tuple of (success: bool, error_message: Optional[str])
        """
        import os
        norm_path = os.path.abspath(file_path).replace("\\", "/")
        # Ensure directory exists
        os.makedirs(os.path.dirname(norm_path), exist_ok=True)
        calls = [
            ("appWindow", []),
            ("fileSaveAs", [(PARAM_TYPE_QSTRING, norm_path)]),
        ]
        success, ret_val, err_msg = self._send_ipc_calls(calls, timeout=10.0)
        if not success:
            logger.warning(f"save_project_as IPC call failed: {err_msg}")
            return False, err_msg
        return bool(ret_val), None


