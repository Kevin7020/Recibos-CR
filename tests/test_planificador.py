"""Pausa tras el pago, persistencia y arranque sin bloqueo."""

import asyncio
import subprocess
import sys
from datetime import date, datetime, timedelta
from unittest.mock import patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import CoreState
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.recibos_cr import planificador as pl
from custom_components.recibos_cr.const import DOMAIN
from custom_components.recibos_cr.parsers import Recibo, RecibosError, Resultado

API = "custom_components.recibos_cr.coordinator.api.consultar"
CERO = Resultado()
HOY = date(2027, 1, 12)


def pend(vence=None, periodo=None):
    return Resultado("PERSONA DE PRUEBA", [Recibo("1", periodo, 100.0, vence)])


@pytest.mark.parametrize(
    ("anterior", "actual", "vigente", "esperado"),
    [
        # Pagado el recibo de este mes
        (pend(date(2027, 1, 14)), CERO, None, date(2027, 2, 1)),
        # Pagado por adelantado
        (pend(date(2027, 2, 3)), CERO, None, date(2027, 2, 1)),
        # Pago atrasado: falta el de enero
        (pend(date(2026, 12, 14)), CERO, None, None),
        # Liberty: sin vencimiento, solo período
        (pend(periodo="01/2027"), CERO, None, date(2027, 2, 1)),
        (pend(periodo="12/2026"), CERO, None, None),
        # Mes desconocido: no arriesgar
        (pend(periodo="enero"), CERO, None, None),
        # Aún no se ha visto el recibo del mes
        (CERO, CERO, None, None),
        (None, CERO, None, None),
        # La pausa se mantiene, vence o se cancela
        (CERO, CERO, date(2027, 2, 1), date(2027, 2, 1)),
        (CERO, CERO, date(2027, 1, 1), None),
        (CERO, pend(date(2027, 1, 20)), date(2027, 2, 1), None),
    ],
)
def test_calcular_pausa(anterior, actual, vigente, esperado):
    assert pl.calcular_pausa(anterior, actual, vigente, HOY) == esperado


def test_pausa_fin_de_anio():
    r = pl.calcular_pausa(pend(date(2026, 12, 31)), CERO, None, date(2026, 12, 31))
    assert r == date(2027, 1, 1)


def test_proxima_consulta():
    t = datetime(2027, 1, 12, 10, tzinfo=dt_util.get_default_time_zone())
    assert pl.proxima_consulta(pend(HOY), t, None, 6, "a") == t + timedelta(hours=6)
    assert pl.proxima_consulta(CERO, t, None, 6, "a") == t + timedelta(hours=24)
    assert pl.proxima_consulta(CERO, t, None, 48, "a") == t + timedelta(hours=48)
    horas = {
        pl.proxima_consulta(CERO, t, date(2027, 2, 1), 6, str(i)) for i in range(20)
    }
    assert {h.date() for h in horas} == {date(2027, 2, 1)}
    assert len(horas) > 15


def test_resultado_ida_y_vuelta():
    r = pend(date(2027, 1, 14), "01-2027")
    assert Resultado.from_dict(r.as_dict()) == r


def test_bs4_no_se_importa_al_cargar():
    codigo = "import sys, custom_components.recibos_cr.sensor; sys.exit('bs4' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", codigo], check=False).returncode == 0


def entrada(hass):
    e = MockConfigEntry(
        domain=DOMAIN,
        title="Prueba",
        data={
            "proveedor": "liberty",
            "tipo": "Móvil",
            "identificador": "80000000",
            "servicio": "telefono",
        },
    )
    e.add_to_hass(hass)
    hass.config.language = "es"
    return e


def estado(hass):
    return hass.states.get("sensor.prueba_estado")


async def test_arranque_no_espera_al_sitio(hass):
    """Sin datos guardados, el arranque no espera; la consulta llega después."""
    e = entrada(hass)
    hass.set_state(CoreState.starting)
    colgado = asyncio.Event()

    async def lento(*_):
        await colgado.wait()
        return pend(date(2099, 1, 1))

    with patch(API, side_effect=lento) as m:
        async with asyncio.timeout(2):
            assert await hass.config_entries.async_setup(e.entry_id)
        assert m.call_count == 0
        assert estado(hass).state == "unknown"
        colgado.set()
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=125))
        await hass.async_block_till_done(wait_background_tasks=True)
        assert m.call_count == 1
    assert estado(hass).state == "pendiente"


async def test_pago_pausa_y_sobrevive_reinicio(hass):
    e = entrada(hass)
    hoy = dt_util.now().date()
    with patch(API, return_value=pend(hoy + timedelta(days=0))) as m:
        assert await hass.config_entries.async_setup(e.entry_id)
        await hass.async_block_till_done()
        assert estado(hass).state == "por_vencer"
        assert estado(hass).attributes["consulta_en_pausa"] is False

        # Recarga: usa lo guardado sin consultar
        assert await hass.config_entries.async_reload(e.entry_id)
        await hass.async_block_till_done()
        assert m.call_count == 1
        assert estado(hass).state == "por_vencer"

        # Se paga
        m.return_value = CERO
        await e.runtime_data.coordinator.async_refresh()
        await hass.async_block_till_done()
        assert estado(hass).state == "al_dia"
        assert estado(hass).attributes["consulta_en_pausa"] is True
        proxima = estado(hass).attributes["proxima_consulta"]
        assert proxima.day == 1 and proxima.date() > hoy

        # Reinicio de HA: sigue en pausa, sin consultas
        assert await hass.config_entries.async_unload(e.entry_id)
        hass.set_state(CoreState.starting)
        assert await hass.config_entries.async_setup(e.entry_id)
        await hass.async_block_till_done()
        assert m.call_count == 2
        assert estado(hass).state == "al_dia"
        assert estado(hass).attributes["consulta_en_pausa"] is True
        assert estado(hass).attributes["proxima_consulta"] == proxima

        # Consulta manual durante la pausa: consulta y conserva la pausa
        await e.runtime_data.coordinator.async_refresh()
        assert m.call_count == 3
        assert e.runtime_data.coordinator.en_pausa


async def test_falla_no_borra_lo_guardado(hass, hass_storage):
    e = entrada(hass)
    with patch(API, return_value=pend(date(2099, 1, 1))) as m:
        assert await hass.config_entries.async_setup(e.entry_id)
        coord = e.runtime_data.coordinator
        m.side_effect = RecibosError("caído")
        await coord.async_refresh()
        await hass.async_block_till_done()
        assert estado(hass).state == "unavailable"
        assert abs(coord.update_interval.total_seconds() - 6 * 3600) < 5
    clave = f"{DOMAIN}.{e.entry_id}"
    assert hass_storage[clave]["data"]["resultado"]["recibos"][0]["monto"] == 100.0
    assert await hass.config_entries.async_remove(e.entry_id)
    assert clave not in hass_storage


async def test_datos_guardados_invalidos(hass, hass_storage):
    e = entrada(hass)
    hass_storage[f"{DOMAIN}.{e.entry_id}"] = {
        "version": 1,
        "key": f"{DOMAIN}.{e.entry_id}",
        "data": {"resultado": {"recibos": [{}]}, "consultado": "x"},
    }
    with patch(API, return_value=CERO):
        assert await hass.config_entries.async_setup(e.entry_id)
    assert e.state is ConfigEntryState.LOADED
    assert estado(hass).state == "al_dia"
