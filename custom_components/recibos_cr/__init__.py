"""Recibos CR: estado de recibos de servicios públicos de Costa Rica."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .const import CONF_PROVEEDOR, PROVEEDORES_AUTOMATICOS
from .coordinator import EstadoManual, RecibosCoordinator, RecibosData

PLATFORMS_AUTO = [Platform.SENSOR]
PLATFORMS_MANUAL = [Platform.SENSOR, Platform.NUMBER, Platform.DATE, Platform.BUTTON]

type RecibosConfigEntry = ConfigEntry[RecibosData]


def _platforms(entry: ConfigEntry) -> list[Platform]:
    if entry.data[CONF_PROVEEDOR] in PROVEEDORES_AUTOMATICOS:
        return PLATFORMS_AUTO
    return PLATFORMS_MANUAL


async def async_setup_entry(hass: HomeAssistant, entry: RecibosConfigEntry) -> bool:
    if entry.data[CONF_PROVEEDOR] in PROVEEDORES_AUTOMATICOS:
        coordinator = RecibosCoordinator(hass, entry)
        await coordinator.async_config_entry_first_refresh()
        entry.runtime_data = RecibosData(coordinator=coordinator)
    else:
        entry.runtime_data = RecibosData(manual=EstadoManual())

    await hass.config_entries.async_forward_entry_setups(entry, _platforms(entry))
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def _async_reload(hass: HomeAssistant, entry: RecibosConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: RecibosConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, _platforms(entry))
