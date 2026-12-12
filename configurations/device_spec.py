from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import Literal, Mapping

from configurations.command_spec import CommandSpec


@dataclass(frozen=True)
class DeviceSpec:
    """Describe one configured shipping sensor or actuator."""

    kind: Literal["sensor", "actuator"]
    metric: str | None = None
    commands: Mapping[str, CommandSpec] = MappingProxyType({})
    device_type: str = ""
    display_name: str = ""
