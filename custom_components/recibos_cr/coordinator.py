"""Coordinador de actualización y estado compartido."""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from . import api
from .const import (
    CONF_DIAS_AVISO,
    CONF_INTERVALO_HORAS,
    CONF_PROVEEDOR,
    DEFAULT_DIAS_AVISO,
    DEFAULT_INTERVALO_HORAS,
    DOMAIN,
    ESTADO_AL_DIA,
    ESTADO_PENDIENTE,
    ESTADO_POR_VENCER,
    ESTADO_VENCIDO,
)
from .parsers import CuentaNoExiste, RecibosError, Resultado

_LOGGER = logging.getLogger(__name__)


def calcular_estado(
    total: float | None, vencimiento: date | None, dias_aviso: int, hoy: date
) -> str | None:
    """Estado de pago a partir del monto y el vencimiento."""
    if total is None:
        return None
    if total <= 0:
        return ESTADO_AL_DIA
    if vencimiento is None:
        return ESTADO_PENDIENTE
    if hoy > vencimiento:
        return ESTADO_VENCIDO
    if (vencimiento - hoy).days <= dias_aviso:
        return ESTADO_POR_VENCER
    return ESTADO_PENDIENTE


def dias_aviso(entry: ConfigEntry) -> int:
    return int(entry.options.get(CONF_DIAS_AVISO, DEFAULT_DIAS_AVISO))


class RecibosCoordinator(DataUpdateCoordinator[Resultado]):
    """Consulta periódica de un servicio."""

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        horas = int(entry.options.get(CONF_INTERVALO_HORAS, DEFAULT_INTERVALO_HORAS))
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN}_{entry.entry_id}",
            update_interval=timedelta(hours=horas),
        )

    async def _async_update_data(self) -> Resultado:
        entry = self.config_entry
        try:
            return await api.consultar(entry.data[CONF_PROVEEDOR], dict(entry.data))
        except CuentaNoExiste as err:
            raise UpdateFailed(
                f"El proveedor no reconoce el identificador: {err}"
            ) from err
        except RecibosError as err:
            raise UpdateFailed(str(err)) from err


@dataclass
class EstadoManual:
    """Valores ingresados a mano (proveedores sin consulta automática)."""

    monto: float | None = None
    vencimiento: date | None = None
    _listeners: list[Callable[[], None]] = field(default_factory=list)

    @callback
    def suscribir(self, cb: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(cb)
        return lambda: self._listeners.remove(cb)

    @callback
    def notificar(self) -> None:
        for cb in list(self._listeners):
            cb()


@dataclass
class RecibosData:
    """runtime_data de la config entry."""

    coordinator: RecibosCoordinator | None = None
    manual: EstadoManual | None = None
