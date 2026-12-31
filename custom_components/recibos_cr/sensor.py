"""Sensores: monto pendiente, vencimiento y estado."""

from __future__ import annotations

from datetime import date
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from . import RecibosConfigEntry
from .const import CONF_PROVEEDOR, ESTADOS, PROVEEDORES, URL_CONSULTA
from .coordinator import RecibosCoordinator, calcular_estado, dias_aviso
from .entity import RecibosEntityMixin

MONEDA = "CRC"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: RecibosConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    data = entry.runtime_data
    if data.coordinator is not None:
        c = data.coordinator
        async_add_entities(
            [MontoSensor(c, entry), VencimientoSensor(c, entry), EstadoSensor(c, entry)]
        )
    else:
        async_add_entities([EstadoManualSensor(entry)])


class _Base(RecibosEntityMixin, CoordinatorEntity[RecibosCoordinator], SensorEntity):
    def __init__(
        self, coordinator: RecibosCoordinator, entry: RecibosConfigEntry, key: str
    ) -> None:
        CoordinatorEntity.__init__(self, coordinator)
        self._init_recibos(entry, key)


class MontoSensor(_Base):
    """Total pendiente de pago."""

    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_state_class = SensorStateClass.TOTAL
    _attr_native_unit_of_measurement = MONEDA
    _attr_suggested_display_precision = 0

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator, entry, "monto_pendiente")
        self._attr_icon = self.icono_servicio

    @property
    def native_value(self) -> float | None:
        return self.coordinator.data.total if self.coordinator.data else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        res = self.coordinator.data
        prov = self._entry.data[CONF_PROVEEDOR]
        return {
            "proveedor": PROVEEDORES.get(prov, prov),
            "cliente": res.cliente if res else None,
            "cantidad_recibos": len(res.recibos) if res else None,
            "recibos": [r.as_dict() for r in res.recibos] if res else [],
            "url_consulta": URL_CONSULTA.get(prov),
        }


class VencimientoSensor(_Base):
    """Fecha de vencimiento más próxima."""

    _attr_device_class = SensorDeviceClass.DATE
    _attr_icon = "mdi:calendar-alert"

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator, entry, "vencimiento")

    @property
    def native_value(self) -> date | None:
        return (
            self.coordinator.data.proximo_vencimiento if self.coordinator.data else None
        )


class EstadoSensor(_Base):
    """al_dia / pendiente / por_vencer / vencido."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = ESTADOS

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator, entry, "estado")

    @property
    def native_value(self) -> str | None:
        res = self.coordinator.data
        if res is None:
            return None
        return calcular_estado(
            res.total,
            res.proximo_vencimiento,
            dias_aviso(self._entry),
            dt_util.now().date(),
        )

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "consulta_en_pausa": self.coordinator.en_pausa,
            "proxima_consulta": self.coordinator.proxima_consulta,
        }


class EstadoManualSensor(RecibosEntityMixin, SensorEntity):
    """Estado calculado a partir del monto y vencimiento ingresados a mano."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = ESTADOS
    _attr_should_poll = True  # recalcula al cambiar de día

    def __init__(self, entry: RecibosConfigEntry) -> None:
        self._init_recibos(entry, "estado")
        self._manual = entry.runtime_data.manual

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._manual.suscribir(self._actualizar))

    @callback
    def _actualizar(self) -> None:
        self.async_write_ha_state()

    @property
    def native_value(self) -> str | None:
        return calcular_estado(
            self._manual.monto,
            self._manual.vencimiento,
            dias_aviso(self._entry),
            dt_util.now().date(),
        )

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        prov = self._entry.data[CONF_PROVEEDOR]
        return {"modo": "manual", "url_consulta": URL_CONSULTA.get(prov)}
