"""Fecha de vencimiento ingresada a mano (ICE / kölbi)."""

from __future__ import annotations

from datetime import date

from homeassistant.components.date import DateEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import RecibosConfigEntry
from .entity import RecibosEntityMixin


async def async_setup_entry(
    hass: HomeAssistant,
    entry: RecibosConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([VencimientoManual(entry)])


class VencimientoManual(RecibosEntityMixin, DateEntity, RestoreEntity):
    _attr_icon = "mdi:calendar-alert"

    def __init__(self, entry: RecibosConfigEntry) -> None:
        self._init_recibos(entry, "vencimiento")
        self._manual = entry.runtime_data.manual
        self._manual.suscribir(self._externo)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        if last is not None and last.state not in (None, "unknown", "unavailable"):
            try:
                self._manual.vencimiento = date.fromisoformat(last.state)
            except ValueError:
                pass
            else:
                self._manual.notificar()

    def _externo(self) -> None:
        if self.hass is not None:
            self.async_write_ha_state()

    @property
    def native_value(self) -> date | None:
        return self._manual.vencimiento

    async def async_set_value(self, value: date) -> None:
        self._manual.vencimiento = value
        self._manual.notificar()
