"""Polling coordinator for a Xiaomi vacuum (local MIoT)."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from miio.exceptions import DeviceException

from .const import DEFAULT_SCAN_INTERVAL, DOMAIN
from .device import DeviceCommunicationError, IjaiVacuumDevice, VacuumStatus

_LOGGER = logging.getLogger(__name__)


class XiaomiVacuumCoordinator(DataUpdateCoordinator[VacuumStatus]):
    """Fetches status from the vacuum over local MIoT on an interval."""

    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, device: IjaiVacuumDevice
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}:{device.model}",
            update_interval=timedelta(seconds=DEFAULT_SCAN_INTERVAL),
        )
        self.device = device
        self.entry = entry
        self.last_completed_clean_duration: int | None = None
        self.last_completed_clean_area: int | None = None
        self.last_completed_clean_end: datetime | None = None

    async def _async_update_data(self) -> VacuumStatus:
        try:
            status = await self.hass.async_add_executor_job(self.device.status)
        except (DeviceException, DeviceCommunicationError) as err:
            raise UpdateFailed(f"Error polling vacuum: {err}") from err
        _LOGGER.debug(
            "%s: status poll — activity=%s raw_status=%s battery=%s fault=%s",
            self.device.model, status.activity, status.raw_status, status.battery, status.fault,
        )

        prev_activity = self.data.activity if self.data is not None else None
        if prev_activity in ("cleaning", "paused", "returning") and status.activity == "docked":
            if status.clean_time is not None and status.clean_area is not None:
                self.last_completed_clean_duration = status.clean_time
                self.last_completed_clean_area = status.clean_area
                self.last_completed_clean_end = dt_util.utcnow()
                _LOGGER.debug(
                    "%s: clean finished — duration=%s min, area=%s m2",
                    self.device.model, status.clean_time, status.clean_area,
                )
            else:
                _LOGGER.warning(
                    "%s: activity went %s -> docked but clean_time/clean_area were unavailable this poll; last-completed-clean snapshot not updated",
                    self.device.model, prev_activity,
                )

        return status
