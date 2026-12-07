"""Botón 'Marcar como pagado' para servicios manuales."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import RecibosConfigEntry
from .entity import RecibosEntityMixin


async def async_setup_entry(
    hass: HomeAssistant,
    entry: RecibosConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([MarcarPagado(entry)])


class MarcarPagado(RecibosEntityMixin, ButtonEntity):
    _attr_icon = "mdi:check-circle-outline"

    def __init__(self, entry: RecibosConfigEntry) -> None:
        self._init_recibos(entry, "marcar_pagado")
        self._manual = entry.runtime_data.manual

    async def async_press(self) -> None:
        self._manual.monto = 0
        self._manual.vencimiento = None
        self._manual.notificar()
