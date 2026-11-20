"""Topology Validation Engine.

Performs deterministic network topology validation using NetworkX graph analysis
and rule-based checks. Detects structural issues, addressing conflicts, broken
references, and graph disconnects.
"""
from enum import Enum
import ipaddress
from typing import List, Optional, Set, Dict, Any, Union
import networkx as nx
from pydantic import BaseModel, Field

from app.schemas.untm import UNTMTopology, DeviceModel, is_valid_ipv4, is_valid_ipv6


class ValidationSeverity(str, Enum):
    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


class ValidationIssue(BaseModel):
    code: str = Field(description="Unique machine-readable issue code")
    severity: ValidationSeverity = Field(description="Severity: 'error', 'warning', 'info'")
    message: str = Field(description="Human-readable description of the issue")
    related_device_ids: List[str] = Field(default_factory=list, description="Associated device identifiers")
    related_connection_ids: List[str] = Field(default_factory=list, description="Associated connection identifiers")
    suggested_correction: Optional[str] = Field(default=None, description="Actionable recommendation")


class ValidationResult(BaseModel):
    is_valid: bool = Field(description="True if topology has 0 error-level issues")
    total_errors: int = 0
    total_warnings: int = 0
    total_info: int = 0
    issues: List[ValidationIssue] = Field(default_factory=list)


class TopologyValidator:
    """Deterministic validator for Universal Network Topology Models."""

    def __init__(self, topology: Union[UNTMTopology, Dict[str, Any]]):
        if isinstance(topology, dict):
            # Parse dict into UNTMTopology
            self.topology = UNTMTopology.model_validate(topology)
        else:
            self.topology = topology
        self.issues: List[ValidationIssue] = []

    def validate(self) -> ValidationResult:
        """Run all validation rules and return comprehensive results."""
        self.issues = []

        self._check_devices()
        self._check_interfaces()
        self._check_connections()
        self._check_graph_connectivity()

        total_errors = sum(1 for i in self.issues if i.severity == ValidationSeverity.ERROR)
        total_warnings = sum(1 for i in self.issues if i.severity == ValidationSeverity.WARNING)
        total_info = sum(1 for i in self.issues if i.severity == ValidationSeverity.INFO)

        return ValidationResult(
            is_valid=(total_errors == 0),
            total_errors=total_errors,
            total_warnings=total_warnings,
            total_info=total_info,
            issues=self.issues,
        )

    def _check_devices(self) -> None:
        """Validate device uniqueness and hostnames."""
        seen_ids: Set[str] = set()
        seen_hostnames: Dict[str, str] = {}  # hostname -> device_id

        for dev in self.topology.devices:
            # 1. Duplicate device ID check
            if dev.id in seen_ids:
                self.issues.append(
                    ValidationIssue(
                        code="DUPLICATE_DEVICE_ID",
                        severity=ValidationSeverity.ERROR,
                        message=f"Duplicate device ID '{dev.id}' detected.",
                        related_device_ids=[dev.id],
                        suggested_correction=f"Assign a unique identifier to device '{dev.hostname}'.",
                    )
                )
            seen_ids.add(dev.id)

            # 2. Duplicate hostname check
            norm_hostname = dev.hostname.strip().lower()
            if norm_hostname:
                if norm_hostname in seen_hostnames:
                    existing_id = seen_hostnames[norm_hostname]
                    self.issues.append(
                        ValidationIssue(
                            code="DUPLICATE_HOSTNAME",
                            severity=ValidationSeverity.WARNING,
                            message=f"Duplicate hostname '{dev.hostname}' shared between devices '{existing_id}' and '{dev.id}'.",
                            related_device_ids=[existing_id, dev.id],
                            suggested_correction="Assign distinct network hostnames to avoid management ambiguity.",
                        )
                    )
                else:
                    seen_hostnames[norm_hostname] = dev.id

    def _check_interfaces(self) -> None:
        """Validate interface uniqueness, IP addressing, prefix lengths, and VLAN IDs."""
        seen_ips: Dict[str, str] = {}  # ip -> "dev_id:interface_id"

        for dev in self.topology.devices:
            seen_interface_ids: Set[str] = set()

            for intf in dev.interfaces:
                # 3. Duplicate interface ID within same device
                if intf.id in seen_interface_ids:
                    self.issues.append(
                        ValidationIssue(
                            code="DUPLICATE_INTERFACE_ID",
                            severity=ValidationSeverity.ERROR,
                            message=f"Duplicate interface ID '{intf.id}' on device '{dev.id}'.",
                            related_device_ids=[dev.id],
                            suggested_correction=f"Rename interface '{intf.id}' to a distinct port identifier.",
                        )
                    )
                seen_interface_ids.add(intf.id)

                # 4. Validate IPv4 address format
                if intf.ipv4_address:
                    raw_ip = intf.ipv4_address.strip()
                    if not is_valid_ipv4(raw_ip):
                        self.issues.append(
                            ValidationIssue(
                                code="INVALID_IPV4",
                                severity=ValidationSeverity.ERROR,
                                message=f"Invalid IPv4 address '{raw_ip}' on device '{dev.id}' interface '{intf.id}'.",
                                related_device_ids=[dev.id],
                                suggested_correction="Specify a valid dotted-decimal IPv4 address (e.g. '192.168.1.1').",
                            )
                        )
                    else:
                        # 5. Duplicate IP address check (across devices on active ports)
                        if intf.admin_state != "down":
                            if raw_ip in seen_ips:
                                other_loc = seen_ips[raw_ip]
                                self.issues.append(
                                    ValidationIssue(
                                        code="DUPLICATE_IP",
                                        severity=ValidationSeverity.ERROR,
                                        message=f"Duplicate IP address '{raw_ip}' detected on '{other_loc}' and '{dev.id}:{intf.id}'.",
                                        related_device_ids=[dev.id, other_loc.split(":")[0]],
                                        suggested_correction="Assign unique IP addresses within the subnet to avoid IP collisions.",
                                    )
                                )
                            else:
                                seen_ips[raw_ip] = f"{dev.id}:{intf.id}"

                # 6. Validate IPv4 prefix length
                if intf.ipv4_prefix_len is not None:
                    if intf.ipv4_prefix_len < 0 or intf.ipv4_prefix_len > 32:
                        self.issues.append(
                            ValidationIssue(
                                code="INVALID_PREFIX_LENGTH",
                                severity=ValidationSeverity.ERROR,
                                message=f"Invalid IPv4 prefix length /{intf.ipv4_prefix_len} on device '{dev.id}' interface '{intf.id}'.",
                                related_device_ids=[dev.id],
                                suggested_correction="IPv4 CIDR prefix length must be an integer between 0 and 32.",
                            )
                        )

                # 7. Validate IPv6 address format
                if intf.ipv6_address:
                    raw_v6 = intf.ipv6_address.strip()
                    if not is_valid_ipv6(raw_v6):
                        self.issues.append(
                            ValidationIssue(
                                code="INVALID_IPV6",
                                severity=ValidationSeverity.ERROR,
                                message=f"Invalid IPv6 address '{raw_v6}' on device '{dev.id}' interface '{intf.id}'.",
                                related_device_ids=[dev.id],
                                suggested_correction="Specify a valid hexadecimal IPv6 address notation.",
                            )
                        )

                # 8. Validate VLAN ID range
                if intf.vlan_id is not None:
                    if intf.vlan_id < 1 or intf.vlan_id > 4094:
                        self.issues.append(
                            ValidationIssue(
                                code="INVALID_VLAN_ID",
                                severity=ValidationSeverity.ERROR,
                                message=f"VLAN ID {intf.vlan_id} out of range on device '{dev.id}' interface '{intf.id}'.",
                                related_device_ids=[dev.id],
                                suggested_correction="IEEE 802.1Q VLAN IDs must be between 1 and 4094.",
                            )
                        )

    def _check_connections(self) -> None:
        """Validate connections between devices, interfaces, and detect self-loops/duplicates."""
        device_map: Dict[str, DeviceModel] = {dev.id: dev for dev in self.topology.devices}
        seen_links: Set[str] = set()

        for conn in self.topology.connections:
            # 9. Self-connection check
            if conn.source_device_id == conn.destination_device_id:
                self.issues.append(
                    ValidationIssue(
                        code="SELF_CONNECTION",
                        severity=ValidationSeverity.ERROR,
                        message=f"Self-connection detected on connection '{conn.id}' (device '{conn.source_device_id}').",
                        related_device_ids=[conn.source_device_id],
                        related_connection_ids=[conn.id],
                        suggested_correction="Connect link to a distinct destination device.",
                    )
                )

            # 10. Nonexistent source device
            source_dev = device_map.get(conn.source_device_id)
            if not source_dev:
                self.issues.append(
                    ValidationIssue(
                        code="CONNECTION_NONEXISTENT_DEVICE",
                        severity=ValidationSeverity.ERROR,
                        message=f"Connection '{conn.id}' references nonexistent source device '{conn.source_device_id}'.",
                        related_device_ids=[conn.source_device_id],
                        related_connection_ids=[conn.id],
                        suggested_correction="Update link source to an existing device ID or create the device.",
                    )
                )

            # 11. Nonexistent destination device
            dest_dev = device_map.get(conn.destination_device_id)
            if not dest_dev:
                self.issues.append(
                    ValidationIssue(
                        code="CONNECTION_NONEXISTENT_DEVICE",
                        severity=ValidationSeverity.ERROR,
                        message=f"Connection '{conn.id}' references nonexistent destination device '{conn.destination_device_id}'.",
                        related_device_ids=[conn.destination_device_id],
                        related_connection_ids=[conn.id],
                        suggested_correction="Update link destination to an existing device ID or create the device.",
                    )
                )

            # 12. Nonexistent or unresolved interfaces
            if source_dev:
                if conn.source_interface:
                    intf_ids = {i.id for i in source_dev.interfaces} | {i.name for i in source_dev.interfaces}
                    if conn.source_interface not in intf_ids and not conn.is_unresolved:
                        self.issues.append(
                            ValidationIssue(
                                code="CONNECTION_NONEXISTENT_INTERFACE",
                                severity=ValidationSeverity.ERROR,
                                message=f"Connection '{conn.id}' references nonexistent interface '{conn.source_interface}' on device '{source_dev.id}'.",
                                related_device_ids=[source_dev.id],
                                related_connection_ids=[conn.id],
                                suggested_correction=f"Add interface '{conn.source_interface}' to device '{source_dev.id}' or connect to an existing port.",
                            )
                        )
                else:
                    self.issues.append(
                        ValidationIssue(
                            code="UNRESOLVED_INTERFACE",
                            severity=ValidationSeverity.WARNING,
                            message=f"Connection '{conn.id}' has unresolved source interface on device '{source_dev.id}'.",
                            related_device_ids=[source_dev.id],
                            related_connection_ids=[conn.id],
                            suggested_correction="Select a specific physical port on the source device.",
                        )
                    )

            if dest_dev:
                if conn.destination_interface:
                    intf_ids = {i.id for i in dest_dev.interfaces} | {i.name for i in dest_dev.interfaces}
                    if conn.destination_interface not in intf_ids and not conn.is_unresolved:
                        self.issues.append(
                            ValidationIssue(
                                code="CONNECTION_NONEXISTENT_INTERFACE",
                                severity=ValidationSeverity.ERROR,
                                message=f"Connection '{conn.id}' references nonexistent interface '{conn.destination_interface}' on device '{dest_dev.id}'.",
                                related_device_ids=[dest_dev.id],
                                related_connection_ids=[conn.id],
                                suggested_correction=f"Add interface '{conn.destination_interface}' to device '{dest_dev.id}' or connect to an existing port.",
                            )
                        )
                else:
                    self.issues.append(
                        ValidationIssue(
                            code="UNRESOLVED_INTERFACE",
                            severity=ValidationSeverity.WARNING,
                            message=f"Connection '{conn.id}' has unresolved destination interface on device '{dest_dev.id}'.",
                            related_device_ids=[dest_dev.id],
                            related_connection_ids=[conn.id],
                            suggested_correction="Select a specific physical port on the destination device.",
                        )
                    )

            # 13. Duplicate physical link check
            if conn.source_interface and conn.destination_interface:
                pair = tuple(sorted([
                    f"{conn.source_device_id}:{conn.source_interface}",
                    f"{conn.destination_device_id}:{conn.destination_interface}"
                ]))
                pair_str = f"{pair[0]} <-> {pair[1]}"
                if pair_str in seen_links:
                    self.issues.append(
                        ValidationIssue(
                            code="DUPLICATE_LINK",
                            severity=ValidationSeverity.WARNING,
                            message=f"Duplicate physical connection between '{pair[0]}' and '{pair[1]}'.",
                            related_connection_ids=[conn.id],
                            suggested_correction="Remove redundant link definition or configure as aggregated Port-Channel.",
                        )
                    )
                seen_links.add(pair_str)

    def _check_graph_connectivity(self) -> None:
        """Use NetworkX to detect isolated/disconnected devices in the topology graph."""
        graph = nx.Graph()

        # Add all valid devices as nodes
        for dev in self.topology.devices:
            graph.add_node(dev.id, hostname=dev.hostname)

        # Add edges for connections between existing devices
        for conn in self.topology.connections:
            if graph.has_node(conn.source_device_id) and graph.has_node(conn.destination_device_id):
                if conn.source_device_id != conn.destination_device_id:
                    graph.add_edge(conn.source_device_id, conn.destination_device_id)

        # 14. Disconnected devices (degree == 0 when total devices > 1)
        if len(self.topology.devices) > 1:
            for dev_id in graph.nodes():
                if graph.degree(dev_id) == 0:
                    self.issues.append(
                        ValidationIssue(
                            code="DISCONNECTED_DEVICE",
                            severity=ValidationSeverity.WARNING,
                            message=f"Device '{dev_id}' is isolated with no active network connections.",
                            related_device_ids=[dev_id],
                            suggested_correction="Connect device to an adjacent switch or router, or remove it if unused.",
                        )
                    )


def validate_topology(topology: Union[UNTMTopology, Dict[str, Any]]) -> ValidationResult:
    """Convenience function to run topology validation."""
    validator = TopologyValidator(topology)
    return validator.validate()

