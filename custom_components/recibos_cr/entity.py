"""Entidad base."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import (
    CONF_PROVEEDOR,
    CONF_SERVICIO,
    DOMAIN,
    ICONOS_SERVICIO,
    PROVEEDORES,
    URL_CONSULTA,
)


def device_info(entry: ConfigEntry) -> DeviceInfo:
    proveedor = entry.data[CONF_PROVEEDOR]
    return DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        name=entry.title,
        manufacturer=PROVEEDORES.get(proveedor, proveedor),
        model=(entry.data.get(CONF_SERVICIO) or "otro").capitalize(),
        entry_type=DeviceEntryType.SERVICE,
        configuration_url=URL_CONSULTA.get(proveedor),
    )


class RecibosEntityMixin(Entity):
    """Atributos comunes."""

    _attr_has_entity_name = True

    def _init_recibos(self, entry: ConfigEntry, key: str) -> None:
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = device_info(entry)

    @property
    def icono_servicio(self) -> str:
        return ICONOS_SERVICIO.get(
            self._entry.data.get(CONF_SERVICIO), "mdi:receipt-text"
        )
