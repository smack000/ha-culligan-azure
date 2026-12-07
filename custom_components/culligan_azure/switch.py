"""Switches: away mode and bypass."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import CulliganConfigEntry, CulliganCoordinator
from .discovery import async_add_new_devices
from .entity import CulliganEntity
from .health import (
    as_number,
    bypass_minutes_remaining,
    bypass_mode,
    is_bypassed,
)

# Reads come from the coordinator; commands go to the cloud one at a time.
PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CulliganConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_new_devices(
        entry,
        coordinator,
        async_add_entities,
        lambda serial: (
            CulliganAwayModeSwitch(coordinator, serial),
            CulliganBypassSwitch(coordinator, serial),
        ),
    )


class CulliganAwayModeSwitch(CulliganEntity, SwitchEntity):
    """Vacation / away mode. Verified: awayMode.set {"active": 0|1}."""

    _attr_translation_key = "away_mode"

    def __init__(self, coordinator: CulliganCoordinator, serial: str) -> None:
        super().__init__(coordinator, serial)
        self._attr_unique_id = f"{serial}_away_mode_switch"

    @property
    def is_on(self) -> bool | None:
        v = as_number(self.datapoints, "away_mode")
        return None if v is None else bool(v)

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_send_and_refresh(
            self.coordinator.client.async_set_away_mode(self._serial, True)
        )

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_send_and_refresh(
            self.coordinator.client.async_set_away_mode(self._serial, False)
        )


class CulliganBypassSwitch(CulliganEntity, SwitchEntity):
    """Permanent bypass.

    Bypass is three separate commands rather than one boolean:
      bypass.permanent.on {}          -- no timer
      bypass.timed.on {"duration": N} -- 30/60/90/120/180; the bypass_timed action
      bypass.off {}                   -- cancels either
    This switch models permanent-on/off. Timed bypass is a service because a
    duration cannot be expressed through a switch. The switch reads on during
    either kind; its attributes say which, and the minutes left of a timed one.

    WARNING: while bypassed the house receives UNSOFTENED water.
    """

    _attr_translation_key = "bypass"

    def __init__(self, coordinator: CulliganCoordinator, serial: str) -> None:
        super().__init__(coordinator, serial)
        self._attr_unique_id = f"{serial}_bypass_switch"

    @property
    def is_on(self) -> bool | None:
        # On for a timed bypass too, though turning the switch on starts a
        # permanent one. health.is_bypassed has the readings; unknown, not off,
        # when the unit reports none of them.
        return is_bypassed(self.datapoints)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "mode": bypass_mode(self.datapoints),
            "minutes_remaining": bypass_minutes_remaining(self.datapoints),
        }

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_send_and_refresh(
            self.coordinator.client.async_bypass_permanent(self._serial)
        )

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_send_and_refresh(
            self.coordinator.client.async_bypass_off(self._serial)
        )
