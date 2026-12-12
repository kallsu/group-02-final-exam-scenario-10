"""Fixed physical layout of the refrigerated shipment container."""

from types import MappingProxyType


ROOM_LAYOUT = MappingProxyType({
    "container_front": (
        "t1", "pm1", "sm1", "ac1",
    ),
    "container_middle": (
        "t2", "pm2", "t3", "pm3", "ac2",
    ),
    "container_rear": (
        "t4", "pm4", "sm2", "ac3",
    ),
    "container_upper": (
        "t5", "pm5", "t6", "pm6", "ac4",
    ),
    "container_lower": (
        "t7", "pm7", "t8", "pm8",
    ),
    "container_control": (
        "t9", "pm9", "gl1", "gl2", "f1", "f2",
    ),
})


DEVICE_ROOMS = MappingProxyType({
    device: room
    for room, devices in ROOM_LAYOUT.items()
    for device in devices
})


def validate_layout(catalogue):
    devices = [
        device
        for members in ROOM_LAYOUT.values()
        for device in members
    ]

    if len(devices) != len(set(devices)) or set(devices) != set(catalogue):
        raise RuntimeError(
            "Room layout must include every supported device exactly once"
        )
