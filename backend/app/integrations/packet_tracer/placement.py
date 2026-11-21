"""Device placement and coordinate calculation engine for Cisco Packet Tracer workspace."""
import math
from typing import List, Dict, Tuple
from app.schemas.untm import DeviceModel, DeviceRole

PT_MIN_X = 80.0
PT_MAX_X = 1200.0
PT_MIN_Y = 80.0
PT_MAX_Y = 800.0
MIN_DEVICE_DISTANCE = 75.0


def calculate_device_placements(devices: List[DeviceModel]) -> Dict[str, Tuple[float, float]]:
    """Calculate clean, readable (x, y) coordinates for a set of UNTM devices in Packet Tracer.

    Returns:
        dict mapping device_id -> (x, y)
    """
    if not devices:
        return {}

    # Check whether the majority of devices have non-zero coordinates
    valid_coords = [
        (d.position.x, d.position.y)
        for d in devices
        if d.position and (d.position.x > 0 or d.position.y > 0)
    ]

    has_meaningful_coords = len(valid_coords) >= max(1, len(devices) // 2)

    if has_meaningful_coords:
        # Scale and fit existing coordinates into PT workspace
        placements = _scale_existing_coordinates(devices)
    else:
        # Auto-arrange in hierarchical network tiers
        placements = _auto_hierarchical_layout(devices)

    # Resolve any remaining overlaps
    placements = _resolve_coordinate_overlaps(placements)

    return placements


def _scale_existing_coordinates(devices: List[DeviceModel]) -> Dict[str, Tuple[float, float]]:
    """Normalize and scale existing UNTM coordinates into Packet Tracer workspace space."""
    xs = [d.position.x for d in devices if d.position]
    ys = [d.position.y for d in devices if d.position]

    min_x, max_x = min(xs) if xs else 0.0, max(xs) if xs else 0.0
    min_y, max_y = min(ys) if ys else 0.0, max(ys) if ys else 0.0

    width = max_x - min_x
    height = max_y - min_y

    target_width = 850.0
    target_height = 550.0

    placements: Dict[str, Tuple[float, float]] = {}

    for d in devices:
        orig_x = d.position.x if d.position else 0.0
        orig_y = d.position.y if d.position else 0.0

        if width > 10.0:
            norm_x = (orig_x - min_x) / width
            x = PT_MIN_X + norm_x * target_width
        else:
            x = PT_MIN_X + 150.0

        if height > 10.0:
            norm_y = (orig_y - min_y) / height
            y = PT_MIN_Y + norm_y * target_height
        else:
            y = PT_MIN_Y + 150.0

        placements[d.id] = (round(x, 1), round(y, 1))

    return placements


def _auto_hierarchical_layout(devices: List[DeviceModel]) -> Dict[str, Tuple[float, float]]:
    """Group devices into network tiers and distribute them evenly across the X axis."""
    tier_cloud: List[DeviceModel] = []
    tier_routers: List[DeviceModel] = []
    tier_distribution: List[DeviceModel] = []
    tier_access: List[DeviceModel] = []
    tier_endpoints: List[DeviceModel] = []

    for d in devices:
        role = d.device_role.value if hasattr(d.device_role, "value") else str(d.device_role).lower()
        if role in (DeviceRole.CLOUD.value, DeviceRole.FIREWALL.value):
            tier_cloud.append(d)
        elif role == DeviceRole.ROUTER.value:
            tier_routers.append(d)
        elif role == DeviceRole.SWITCH_L3.value:
            tier_distribution.append(d)
        elif role in (DeviceRole.SWITCH_L2.value, DeviceRole.SWITCH.value):
            tier_access.append(d)
        else:
            tier_endpoints.append(d)

    tiers = [
        (tier_cloud, 100.0),
        (tier_routers, 220.0),
        (tier_distribution, 360.0),
        (tier_access, 500.0),
        (tier_endpoints, 640.0),
    ]

    placements: Dict[str, Tuple[float, float]] = {}

    for dev_list, y in tiers:
        count = len(dev_list)
        if count == 0:
            continue
        spacing = min(180.0, 900.0 / max(count, 1))
        start_x = 120.0 + (900.0 - (count - 1) * spacing) / 2.0
        for i, dev in enumerate(dev_list):
            x = start_x + i * spacing
            placements[dev.id] = (round(x, 1), round(y, 1))

    return placements


def _resolve_coordinate_overlaps(
    placements: Dict[str, Tuple[float, float]],
    min_dist: float = MIN_DEVICE_DISTANCE,
) -> Dict[str, Tuple[float, float]]:
    """Detect and gently push overlapping coordinates to ensure readability."""
    resolved = dict(placements)
    keys = list(resolved.keys())

    # Up to 5 adjustment passes
    for _ in range(5):
        any_collision = False
        for i in range(len(keys)):
            for j in range(i + 1, len(keys)):
                k1, k2 = keys[i], keys[j]
                x1, y1 = resolved[k1]
                x2, y2 = resolved[k2]
                dx = x2 - x1
                dy = y2 - y1
                dist = math.hypot(dx, dy)

                if dist < min_dist:
                    any_collision = True
                    # Offset k2
                    offset_x = min_dist - dist if abs(dx) < 1.0 else (dx / dist) * (min_dist - dist)
                    offset_y = (dy / dist) * (min_dist - dist) if dist > 0 else min_dist
                    resolved[k2] = (
                        min(PT_MAX_X, max(PT_MIN_X, round(x2 + offset_x + 10.0, 1))),
                        min(PT_MAX_Y, max(PT_MIN_Y, round(y2 + offset_y + 10.0, 1))),
                    )
        if not any_collision:
            break

    return resolved
