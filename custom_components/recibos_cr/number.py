"""Monto pendiente ingresado a mano (ICE / kölbi)."""

from __future__ import annotations

from homeassistant.components.number import NumberDeviceClass, NumberMode, RestoreNumber
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import RecibosConfigEntry
from .entity import RecibosEntityMixin


async def async_setup_entry(
    hass: HomeAssistant,
    entry: RecibosConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([MontoManual(entry)])


class MontoManual(RecibosEntityMixin, RestoreNumber):
    _attr_device_class = NumberDeviceClass.MONETARY
    _attr_native_unit_of_measurement = "CRC"
    _attr_native_min_value = 0
    _attr_native_max_value = 10_000_000
    _attr_native_step = 1
    _attr_mode = NumberMode.BOX

    def __init__(self, entry: RecibosConfigEntry) -> None:
        self._init_recibos(entry, "monto_pendiente")
        self._manual = entry.runtime_data.manual
        self._attr_icon = self.icono_servicio
        self._manual.suscribir(self._externo)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if (last := await self.async_get_last_number_data()) is not None:
            self._manual.monto = last.native_value
            self._manual.notificar()

    def _externo(self) -> None:
        if self.hass is not None:
            self.async_write_ha_state()

    @property
    def native_value(self) -> float | None:
        return self._manual.monto

    async def async_set_native_value(self, value: float) -> None:
        self._manual.monto = value
        self._manual.notificar()
