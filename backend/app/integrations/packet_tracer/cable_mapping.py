"""UNTM to Cisco Packet Tracer 9.0.0 cable and link type mapping engine."""
from typing import Tuple, Optional, Union, Dict, Any, List
from app.schemas.untm import LinkType, DeviceRole
from app.core.logging import logger

# Official Cisco Packet Tracer 9.0.0 ConnectType integer constants (from com.cisco.pt.ipc.enums.ConnectType)
PT_CONNECT_TYPE_ETHERNET_STRAIGHT = 8100
PT_CONNECT_TYPE_ETHERNET_CROSS = 8101
PT_CONNECT_TYPE_ETHERNET_ROLL = 8102
PT_CONNECT_TYPE_FIBER_SINGLEMODE = 8103
PT_CONNECT_TYPE_PHONE = 8104
PT_CONNECT_TYPE_CABLE = 8105
PT_CONNECT_TYPE_SERIAL = 8106
PT_CONNECT_TYPE_AUTO = 8107
PT_CONNECT_TYPE_CONSOLE = 8108
PT_CONNECT_TYPE_WIRELESS = 8109
PT_CONNECT_TYPE_COAXIAL = 8110
PT_CONNECT_TYPE_OCTAL = 8111
PT_CONNECT_TYPE_CELLULAR = 8112
PT_CONNECT_TYPE_USB = 8113
PT_CONNECT_TYPE_CUSTOM_IO = 8114
PT_CONNECT_TYPE_BLUETOOTH_PAIRED = 8115
PT_CONNECT_TYPE_BLUETOOTH_BROADCAST = 8116
PT_CONNECT_TYPE_FIBER_MULTIMODE = 8117
PT_CONNECT_TYPE_LAST_TYPE = 8118

# Human-readable labels
CONNECT_TYPE_NAMES: Dict[int, str] = {
    PT_CONNECT_TYPE_ETHERNET_STRAIGHT: "straight",
    PT_CONNECT_TYPE_ETHERNET_CROSS: "crossover",
    PT_CONNECT_TYPE_ETHERNET_ROLL: "rollover",
    PT_CONNECT_TYPE_FIBER_SINGLEMODE: "fiber_singlemode",
    PT_CONNECT_TYPE_PHONE: "phone",
    PT_CONNECT_TYPE_CABLE: "cable",
    PT_CONNECT_TYPE_SERIAL: "serial",
    PT_CONNECT_TYPE_AUTO: "auto",
    PT_CONNECT_TYPE_CONSOLE: "console",
    PT_CONNECT_TYPE_WIRELESS: "wireless",
    PT_CONNECT_TYPE_COAXIAL: "coaxial",
    PT_CONNECT_TYPE_FIBER_MULTIMODE: "fiber_multimode",
}

# Verified mappings from UNTM LinkType
LINK_TYPE_MAPPINGS: Dict[str, Tuple[int, str]] = {
    LinkType.ETHERNET.value: (PT_CONNECT_TYPE_ETHERNET_STRAIGHT, "straight"),
    LinkType.FAST_ETHERNET.value: (PT_CONNECT_TYPE_ETHERNET_STRAIGHT, "straight"),
    LinkType.GIGABIT_ETHERNET.value: (PT_CONNECT_TYPE_ETHERNET_STRAIGHT, "straight"),
    LinkType.TEN_GIGABIT_ETHERNET.value: (PT_CONNECT_TYPE_ETHERNET_STRAIGHT, "straight"),
    LinkType.FIBER.value: (PT_CONNECT_TYPE_FIBER_SINGLEMODE, "fiber"),
    LinkType.SERIAL.value: (PT_CONNECT_TYPE_SERIAL, "serial"),
    LinkType.WIRELESS.value: (PT_CONNECT_TYPE_WIRELESS, "wireless"),
}


def resolve_cable_type(
    link_type: Optional[Union[LinkType, str]] = None,
    src_role: Optional[Union[DeviceRole, str]] = None,
    dst_role: Optional[Union[DeviceRole, str]] = None,
    cable_hint: Optional[str] = None,
) -> Tuple[int, str, Optional[str]]:
    """Determine the verified Packet Tracer ConnectType for a UNTM connection.

    Args:
        link_type: UNTM LinkType (e.g. gigabit_ethernet, serial, fiber)
        src_role: Source device role
        dst_role: Destination device role
        cable_hint: Optional explicit cable hint (e.g. "crossover", "serial", "straight")

    Returns:
        (connect_type_int, cable_type_label, warning_or_none)
    """
    warning: Optional[str] = None

    # 1. Check explicit cable hint
    if cable_hint:
        h = cable_hint.lower().strip()
        if "cross" in h:
            return PT_CONNECT_TYPE_ETHERNET_CROSS, "crossover", None
        if "straight" in h or "copper" in h:
            return PT_CONNECT_TYPE_ETHERNET_STRAIGHT, "straight", None
        if "fiber" in h:
            return PT_CONNECT_TYPE_FIBER_SINGLEMODE, "fiber", None
        if "serial" in h:
            return PT_CONNECT_TYPE_SERIAL, "serial", None
        if "console" in h:
            return PT_CONNECT_TYPE_CONSOLE, "console", None
        if "auto" in h:
            return PT_CONNECT_TYPE_AUTO, "auto", None

    # 2. Check standard UNTM LinkType
    if link_type:
        lt_str = link_type.value if hasattr(link_type, "value") else str(link_type).lower()
        if lt_str in LINK_TYPE_MAPPINGS:
            c_type, c_label = LINK_TYPE_MAPPINGS[lt_str]
            return c_type, c_label, None

    # 3. Fall back to standard Ethernet Straight-Through (Packet Tracer Auto-MDIX compliant)
    return PT_CONNECT_TYPE_ETHERNET_STRAIGHT, "straight", None


def get_supported_cable_catalog() -> List[Dict[str, Any]]:
    """Return verified cable definitions for UI display."""
    return [
        {"id": "straight", "name": "Copper Straight-Through", "connect_type": PT_CONNECT_TYPE_ETHERNET_STRAIGHT, "recommended_for": ["router-switch", "switch-pc", "switch-server"]},
        {"id": "crossover", "name": "Copper Cross-Over", "connect_type": PT_CONNECT_TYPE_ETHERNET_CROSS, "recommended_for": ["switch-switch", "router-router", "pc-pc"]},
        {"id": "fiber", "name": "Fiber Singlemode", "connect_type": PT_CONNECT_TYPE_FIBER_SINGLEMODE, "recommended_for": ["fiber-backbone"]},
        {"id": "serial", "name": "Serial DCE/DTE", "connect_type": PT_CONNECT_TYPE_SERIAL, "recommended_for": ["wan-serial"]},
        {"id": "auto", "name": "Automatically Choose Connection Type", "connect_type": PT_CONNECT_TYPE_AUTO, "recommended_for": ["generic"]},
    ]

