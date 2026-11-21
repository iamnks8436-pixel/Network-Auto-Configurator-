"""Interface name normalization and Packet Tracer hardware port mapping engine."""
import re
from typing import Tuple, Optional, List, Dict, Set
from app.core.logging import logger

# Canonical Cisco port prefix expansions
PORT_PREFIX_EXPANSIONS = [
    (re.compile(r"^gi(?:gabitethernet)?(?=\d)", re.IGNORECASE), "GigabitEthernet"),
    (re.compile(r"^fa(?:stethernet)?(?=\d)", re.IGNORECASE), "FastEthernet"),
    (re.compile(r"^te(?:ngigabitethernet)?(?=\d)", re.IGNORECASE), "TenGigabitEthernet"),
    (re.compile(r"^se(?:rial)?(?=\d)", re.IGNORECASE), "Serial"),
    (re.compile(r"^eth(?:ernet)?(?=\d)", re.IGNORECASE), "Ethernet"),
    (re.compile(r"^vl(?:an)?(?=\d)", re.IGNORECASE), "Vlan"),
]

# Standard default ports per verified hardware model
KNOWN_MODEL_DEFAULT_PORTS: Dict[str, List[str]] = {
    "2911": ["GigabitEthernet0/0", "GigabitEthernet0/1", "GigabitEthernet0/2"],
    "2901": ["GigabitEthernet0/0", "GigabitEthernet0/1"],
    "1941": ["GigabitEthernet0/0", "GigabitEthernet0/1"],
    "4331": ["GigabitEthernet0/0/0", "GigabitEthernet0/0/1", "GigabitEthernet0/0/2"],
    "4321": ["GigabitEthernet0/0/0", "GigabitEthernet0/0/1"],
    "2960-24TT": [
        *[f"FastEthernet0/{i}" for i in range(1, 25)],
        "GigabitEthernet0/1",
        "GigabitEthernet0/2",
    ],
    "2950-24": [f"FastEthernet0/{i}" for i in range(1, 25)],
    "3560-24PS": [
        *[f"FastEthernet0/{i}" for i in range(1, 25)],
        "GigabitEthernet0/1",
        "GigabitEthernet0/2",
    ],
    "3650-24PS": [
        *[f"GigabitEthernet1/0/{i}" for i in range(1, 25)],
        "GigabitEthernet1/1/1",
        "GigabitEthernet1/1/2",
        "GigabitEthernet1/1/3",
        "GigabitEthernet1/1/4",
    ],
    "5506-X": [f"GigabitEthernet1/{i}" for i in range(1, 9)],
    "PC-PT": ["FastEthernet0"],
    "Server-PT": ["FastEthernet0"],
    "Cloud-PT": ["Ethernet6", "Ethernet7", "Ethernet8", "Ethernet9"],
}


def normalize_interface_name(name: str) -> str:
    """Normalize common vendor/platform interface representations into Cisco canonical syntax.

    Examples:
        'Gi0/0' -> 'GigabitEthernet0/0'
        'fa0/1' -> 'FastEthernet0/1'
        'eth0'  -> 'FastEthernet0' or 'Ethernet0'
        'se0/0/0' -> 'Serial0/0/0'
    """
    if not name or not name.strip():
        return "FastEthernet0/1"

    cleaned = name.strip()

    # Expand prefix
    for pattern, canonical in PORT_PREFIX_EXPANSIONS:
        if pattern.match(cleaned):
            cleaned = pattern.sub(canonical, cleaned)
            break

    return cleaned


def resolve_interface_for_device(
    requested_intf: str,
    device_name: str,
    device_model: str,
    available_ports: Optional[List[str]] = None,
    allocated_ports: Optional[Set[str]] = None,
) -> Tuple[Optional[str], Optional[str]]:
    """Map a requested interface to an available physical port on a target Packet Tracer device.

    Args:
        requested_intf: Interface name from UNTM / PNETLab (e.g. 'Gi0/0', 'eth0')
        device_name: Packet Tracer device name (e.g. 'R1', 'SW2-Root')
        device_model: Hardware model (e.g. '2911', '2960-24TT', 'PC-PT')
        available_ports: List of ports physically on the device (live or catalog)
        allocated_ports: Ports already used by previous connections in this build

    Returns:
        (resolved_port_name_or_none, warning_or_error_message)
    """
    allocated = allocated_ports if allocated_ports is not None else set()
    ports_pool = available_ports or KNOWN_MODEL_DEFAULT_PORTS.get(device_model, [])

    # Filter out non-physical or management ports (like Vlan1, Bluetooth)
    valid_physical_ports = [
        p for p in ports_pool
        if not p.lower().startswith("vlan") and not p.lower().startswith("bluetooth")
    ]

    normalized = normalize_interface_name(requested_intf)

    # 1. Exact direct match
    for port in valid_physical_ports:
        if port.lower() == normalized.lower():
            if port in allocated:
                # Port already taken
                next_port = _find_next_compatible_port(port, valid_physical_ports, allocated)
                if next_port:
                    warning = (
                        f"Port '{port}' on '{device_name}' is already allocated; "
                        f"assigned next available port '{next_port}'."
                    )
                    return next_port, warning
                else:
                    return None, f"Port '{port}' on '{device_name}' is already in use and no compatible free ports remain."
            return port, None

    # 2. End Device adaptation (eth0 -> FastEthernet0)
    if ("pc" in device_model.lower() or "server" in device_model.lower()) and (
        "eth0" in requested_intf.lower() or "gi" in requested_intf.lower() or "fa" in requested_intf.lower()
    ):
        if "FastEthernet0" in valid_physical_ports and "FastEthernet0" not in allocated:
            warning = None
            if requested_intf.lower() != "fastethernet0":
                warning = f"Mapped interface '{requested_intf}' to 'FastEthernet0' on '{device_name}'."
            return "FastEthernet0", warning

    # 3. Switch port 0-index offset adaptation (e.g. PNETLab viosl2 Gi0/0 -> 2960 GigabitEthernet0/1)
    if "2960" in device_model or "3560" in device_model:
        # Match Gi0/0 -> GigabitEthernet0/1, Gi0/1 -> GigabitEthernet0/2
        match_gi = re.match(r"GigabitEthernet0/(\d+)", normalized, re.IGNORECASE)
        if match_gi:
            idx = int(match_gi.group(1))
            # Switch Gigabit ports start at 1
            target_port = f"GigabitEthernet0/{idx + 1}"
            if target_port in valid_physical_ports and target_port not in allocated:
                warning = f"Adapted 0-indexed '{requested_intf}' to '{target_port}' on switch '{device_name}'."
                return target_port, warning

            # If GigabitEthernet ports are filled, fallback to FastEthernet
            target_fa = f"FastEthernet0/{idx + 1}"
            if target_fa in valid_physical_ports and target_fa not in allocated:
                warning = f"Port '{requested_intf}' adapted to '{target_fa}' on switch '{device_name}'."
                return target_fa, warning

    # 4. Fallback: Search for any available free port with similar media speed
    is_gigabit = "gigabit" in normalized.lower()
    for port in valid_physical_ports:
        if port not in allocated:
            if is_gigabit and "gigabit" in port.lower():
                warning = f"Requested port '{requested_intf}' not found on '{device_name}'; mapped to available '{port}'."
                return port, warning
            elif not is_gigabit and "fast" in port.lower():
                warning = f"Requested port '{requested_intf}' not found on '{device_name}'; mapped to available '{port}'."
                return port, warning

    # 5. Last resort free port
    for port in valid_physical_ports:
        if port not in allocated:
            warning = f"Requested port '{requested_intf}' not found on '{device_name}'; mapped to fallback '{port}'."
            return port, warning

    return None, f"No available physical ports found on device '{device_name}' ({device_model}) for '{requested_intf}'."


def _find_next_compatible_port(
    busy_port: str,
    valid_ports: List[str],
    allocated: Set[str],
) -> Optional[str]:
    """Find the next available port sharing similar media capability."""
    is_gig = "gigabit" in busy_port.lower()
    is_fa = "fast" in busy_port.lower()
    is_ser = "serial" in busy_port.lower()

    for p in valid_ports:
        if p not in allocated:
            if is_gig and "gigabit" in p.lower():
                return p
            if is_fa and "fast" in p.lower():
                return p
            if is_ser and "serial" in p.lower():
                return p

    # Any remaining free port
    for p in valid_ports:
        if p not in allocated:
            return p

    return None

