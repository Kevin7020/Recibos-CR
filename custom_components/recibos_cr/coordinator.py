"""Coordinador de actualización y estado compartido."""

from __future__ import annotations

import logging
import random
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from . import api, planificador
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

_STORE_VERSION = 1
# Espera (segundos) antes de una consulta atrasada, para no competir con el arranque
_ESPERA_ARRANQUE = (30, 120)


def crear_store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    """Último resultado de un servicio, guardado en .storage."""
    return Store(hass, _STORE_VERSION, f"{DOMAIN}.{entry_id}", private=True)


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
        self._horas = int(
            entry.options.get(CONF_INTERVALO_HORAS, DEFAULT_INTERVALO_HORAS)
        )
        self._store = crear_store(hass, entry.entry_id)
        self._pausa_hasta: date | None = None
        self.proxima_consulta: datetime | None = None
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN}_{entry.entry_id}",
            update_interval=timedelta(hours=self._horas),
        )

    @property
    def en_pausa(self) -> bool:
        """Recibo del mes pagado: sin consultas hasta el mes siguiente."""
        return self._pausa_hasta is not None and (
            dt_util.now().date() < self._pausa_hasta
        )

    async def async_restaurar(self) -> bool:
        """Carga el último resultado guardado. Devuelve si había uno."""
        try:
            guardado = await self._store.async_load()
            if not guardado:
                return False
            resultado = Resultado.from_dict(guardado["resultado"])
            consultado = datetime.fromisoformat(guardado["consultado"])
            pausa = guardado.get("pausa_hasta")
            self._pausa_hasta = date.fromisoformat(pausa) if pausa else None
        except (KeyError, TypeError, ValueError) as err:
            _LOGGER.warning("Se ignoran los datos guardados no válidos: %s", err)
            return False
        self.data = resultado
        proxima = planificador.proxima_consulta(
            resultado,
            consultado,
            self._pausa_hasta,
            self._horas,
            self.config_entry.entry_id,
        )
        if proxima <= dt_util.now():
            self.programar_arranque()
        else:
            self._programar(proxima)
        return True

    def programar_arranque(self) -> None:
        """Consulta pronto, en segundo plano, sin retrasar el arranque de HA."""
        espera = random.uniform(*_ESPERA_ARRANQUE)
        self._programar(dt_util.now() + timedelta(seconds=espera))

    def _programar(self, momento: datetime) -> None:
        self.proxima_consulta = momento
        self.update_interval = max(momento - dt_util.now(), timedelta(seconds=1))

    async def _async_update_data(self) -> Resultado:
        # Si la consulta falla, se reintenta con el intervalo normal.
        self._programar(dt_util.now() + timedelta(hours=self._horas))
        resultado = await self._consultar()

        ahora = dt_util.now()
        self._pausa_hasta = planificador.calcular_pausa(
            self.data, resultado, self._pausa_hasta, ahora.date()
        )
        self._programar(
            planificador.proxima_consulta(
                resultado,
                ahora,
                self._pausa_hasta,
                self._horas,
                self.config_entry.entry_id,
            )
        )
        await self._store.async_save(
            {
                "resultado": resultado.as_dict(),
                "consultado": ahora.isoformat(),
                "pausa_hasta": (
                    self._pausa_hasta.isoformat() if self._pausa_hasta else None
                ),
            }
        )
        return resultado

    async def _consultar(self) -> Resultado:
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
