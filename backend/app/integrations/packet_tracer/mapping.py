"""UNTM to Cisco Packet Tracer 9.0.0 device hardware and model mapping engine."""
import re
from typing import Tuple, Optional, Dict, Any, Union
from app.schemas.untm import DeviceModel, DeviceRole
from app.core.logging import logger

# Official Cisco Packet Tracer 9.0.0 DeviceType integer constants
PT_DEVICE_TYPE_ROUTER = 0
PT_DEVICE_TYPE_SWITCH = 1
PT_DEVICE_TYPE_CLOUD = 2
PT_DEVICE_TYPE_BRIDGE = 3
PT_DEVICE_TYPE_HUB = 4
PT_DEVICE_TYPE_REPEATER = 5
PT_DEVICE_TYPE_CO_AXIAL_SPLITTER = 6
PT_DEVICE_TYPE_ACCESS_POINT = 7
PT_DEVICE_TYPE_PC = 8
PT_DEVICE_TYPE_SERVER = 9
PT_DEVICE_TYPE_PRINTER = 10
PT_DEVICE_TYPE_WIRELESS_ROUTER = 11
PT_DEVICE_TYPE_MULTI_LAYER_SWITCH = 16
PT_DEVICE_TYPE_SWITCH3650 = 17
PT_DEVICE_TYPE_LAPTOP = 18
PT_DEVICE_TYPE_ASA = 27

# Supported Packet Tracer models per role
DEFAULT_ROLE_MAPPINGS: Dict[str, Tuple[int, str, str]] = {
    DeviceRole.ROUTER.value: (PT_DEVICE_TYPE_ROUTER, "2911", "ROUTER"),
    DeviceRole.SWITCH_L2.value: (PT_DEVICE_TYPE_SWITCH, "2960-24TT", "SWITCH"),
    DeviceRole.SWITCH_L3.value: (PT_DEVICE_TYPE_MULTI_LAYER_SWITCH, "3560-24PS", "MULTI_LAYER_SWITCH"),
    DeviceRole.FIREWALL.value: (PT_DEVICE_TYPE_ASA, "5506-X", "ASA"),
    DeviceRole.PC_HOST.value: (PT_DEVICE_TYPE_PC, "PC-PT", "PC"),
    DeviceRole.SERVER.value: (PT_DEVICE_TYPE_SERVER, "Server-PT", "SERVER"),
    DeviceRole.CLOUD.value: (PT_DEVICE_TYPE_CLOUD, "Cloud-PT", "CLOUD"),
    DeviceRole.UNKNOWN.value: (PT_DEVICE_TYPE_ROUTER, "2911", "ROUTER"),
}

# Verified alternate models supported in Packet Tracer 9.0.0
MODEL_TYPE_OVERRIDES: Dict[str, Tuple[int, str, str]] = {
    # Routers
    "2911": (PT_DEVICE_TYPE_ROUTER, "2911", "ROUTER"),
    "2901": (PT_DEVICE_TYPE_ROUTER, "2901", "ROUTER"),
    "1941": (PT_DEVICE_TYPE_ROUTER, "1941", "ROUTER"),
    "4331": (PT_DEVICE_TYPE_ROUTER, "4331", "ROUTER"),
    "4321": (PT_DEVICE_TYPE_ROUTER, "4321", "ROUTER"),
    "819": (PT_DEVICE_TYPE_ROUTER, "819HG-4G-IO", "ROUTER"),
    "829": (PT_DEVICE_TYPE_ROUTER, "829", "ROUTER"),
    # Switches L2
    "2960": (PT_DEVICE_TYPE_SWITCH, "2960-24TT", "SWITCH"),
    "2960-24TT": (PT_DEVICE_TYPE_SWITCH, "2960-24TT", "SWITCH"),
    "2950-24": (PT_DEVICE_TYPE_SWITCH, "2950-24", "SWITCH"),
    # Switches L3
    "3560": (PT_DEVICE_TYPE_MULTI_LAYER_SWITCH, "3560-24PS", "MULTI_LAYER_SWITCH"),
    "3560-24PS": (PT_DEVICE_TYPE_MULTI_LAYER_SWITCH, "3560-24PS", "MULTI_LAYER_SWITCH"),
    "3650": (PT_DEVICE_TYPE_SWITCH3650, "3650-24PS", "SWITCH3650"),
    "3650-24PS": (PT_DEVICE_TYPE_SWITCH3650, "3650-24PS", "SWITCH3650"),
    # Firewalls
    "5506": (PT_DEVICE_TYPE_ASA, "5506-X", "ASA"),
    "5506-X": (PT_DEVICE_TYPE_ASA, "5506-X", "ASA"),
    "5505": (PT_DEVICE_TYPE_ASA, "5505", "ASA"),
    # End Devices
    "PC": (PT_DEVICE_TYPE_PC, "PC-PT", "PC"),
    "PC-PT": (PT_DEVICE_TYPE_PC, "PC-PT", "PC"),
    "Server": (PT_DEVICE_TYPE_SERVER, "Server-PT", "SERVER"),
    "Server-PT": (PT_DEVICE_TYPE_SERVER, "Server-PT", "SERVER"),
    "Laptop": (PT_DEVICE_TYPE_LAPTOP, "Laptop-PT", "LAPTOP"),
    "Laptop-PT": (PT_DEVICE_TYPE_LAPTOP, "Laptop-PT", "LAPTOP"),
    "Cloud": (PT_DEVICE_TYPE_CLOUD, "Cloud-PT", "CLOUD"),
    "Cloud-PT": (PT_DEVICE_TYPE_CLOUD, "Cloud-PT", "CLOUD"),
}


def sanitize_packet_tracer_name(name: Optional[str]) -> str:
    """Sanitize a hostname for Cisco Packet Tracer canvas compatibility."""
    if not name or not name.strip():
        return "Device"
    cleaned = name.strip().replace(" ", "_")
    # Replace characters that can cause issues in PT canvas/scripts
    cleaned = re.sub(r"[^\w\-.]", "_", cleaned)
    # Also replace dots with underscore
    cleaned = cleaned.replace(".", "_")
    # Collapse multiple underscores
    cleaned = re.sub(r"_+", "_", cleaned).strip("_")
    if not cleaned:
        return "Device"
    return cleaned[:48]


def map_untm_device_to_pt(
    device: Optional[DeviceModel] = None,
    role: Optional[Union[DeviceRole, str]] = None,
    model_hint: Optional[str] = None,
) -> Tuple[int, str, str, Optional[str]]:
    """Map a UNTM DeviceModel or role to Cisco Packet Tracer hardware specifications.

    Returns:
        (pt_device_type_int, pt_model_name, pt_type_label, warning_message_or_none)
    """
    if device is not None:
        role = device.device_role
        model_hint = device.model
        hostname = device.hostname
    else:
        hostname = "device"

    warning: Optional[str] = None
    role_key = role.value if hasattr(role, "value") else str(role or "unknown").lower()

    # 1. Check if explicit model requested matches a verified PT model (longest match first)
    if model_hint:
        model_cleaned = model_hint.strip()
        for known_model in sorted(MODEL_TYPE_OVERRIDES.keys(), key=len, reverse=True):
            m_type, canonical_model, m_label = MODEL_TYPE_OVERRIDES[known_model]
            if known_model.lower() == model_cleaned.lower():
                return m_type, canonical_model, m_label, None
            if known_model.lower() in model_cleaned.lower():
                return m_type, canonical_model, m_label, None

    # 2. Fall back to standard role-based mapping
    if role_key in DEFAULT_ROLE_MAPPINGS:
        pt_type, pt_model, pt_label = DEFAULT_ROLE_MAPPINGS[role_key]
        if role_key == DeviceRole.UNKNOWN.value:
            warning = f"Device '{hostname}' has role 'unknown'; defaulting to Cisco 2911 router."
        return pt_type, pt_model, pt_label, warning

    # 3. Default fallback for unmapped roles
    warning = f"Unmapped device role '{role_key}' for '{hostname}'; defaulting to Cisco 2911 router."
    logger.warning(warning)
    return PT_DEVICE_TYPE_ROUTER, "2911", "ROUTER", warning
