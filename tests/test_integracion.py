"""Config flow y entidades con la API simulada (sin red)."""

from datetime import date
from unittest.mock import patch

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.recibos_cr.const import DOMAIN
from custom_components.recibos_cr.parsers import CuentaNoExiste, Recibo, Resultado

RES = Resultado(
    cliente="PERSONA DE PRUEBA",
    recibos=[Recibo("1001", "11-2026", 5411.0, date(2099, 12, 14))],
)


async def test_flujo_acueductos(hass: HomeAssistant) -> None:
    hass.config.language = "es"
    r = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert r["type"] is FlowResultType.MENU
    r = await hass.config_entries.flow.async_configure(
        r["flow_id"], {"next_step_id": "acueductoscr"}
    )
    assert r["step_id"] == "acueductoscr"
    with patch(
        "custom_components.recibos_cr.api.acueductos_listar",
        return_value={"111": "Ejemplo"},
    ):
        r = await hass.config_entries.flow.async_configure(
            r["flow_id"], {"provincia": "2"}
        )
    assert r["step_id"] == "acueductoscr_cuenta"

    with patch(
        "custom_components.recibos_cr.api.consultar", side_effect=CuentaNoExiste("x")
    ):
        r = await hass.config_entries.flow.async_configure(
            r["flow_id"], {"acueducto": "111", "identificador": "1"}
        )
    assert r["errors"] == {"base": "cuenta_no_existe"}

    with (
        patch("custom_components.recibos_cr.api.consultar", return_value=RES),
        patch(
            "custom_components.recibos_cr.coordinator.api.consultar", return_value=RES
        ),
    ):
        r = await hass.config_entries.flow.async_configure(
            r["flow_id"],
            {"acueducto": "111", "identificador": "1", "alias": "Agua Casa"},
        )
        assert r["type"] is FlowResultType.CREATE_ENTRY
        assert r["title"] == "Agua Casa"
        await hass.async_block_till_done()

    assert hass.states.get("sensor.agua_casa_monto_pendiente").state == "5411.0"
    assert hass.states.get("sensor.agua_casa_vencimiento").state == "2099-12-14"
    assert hass.states.get("sensor.agua_casa_estado").state == "pendiente"
    attrs = hass.states.get("sensor.agua_casa_monto_pendiente").attributes
    assert attrs["recibos"][0]["documento"] == "1001"

    # duplicado
    r = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    r = await hass.config_entries.flow.async_configure(
        r["flow_id"], {"next_step_id": "acueductoscr"}
    )
    with patch(
        "custom_components.recibos_cr.api.acueductos_listar",
        return_value={"111": "Ejemplo"},
    ):
        r = await hass.config_entries.flow.async_configure(
            r["flow_id"], {"provincia": "2"}
        )
    with patch("custom_components.recibos_cr.api.consultar", return_value=RES):
        r = await hass.config_entries.flow.async_configure(
            r["flow_id"], {"acueducto": "111", "identificador": "1"}
        )
    assert r["type"] is FlowResultType.ABORT and r["reason"] == "already_configured"


async def test_flujo_ice_manual(hass: HomeAssistant) -> None:
    hass.config.language = "es"
    r = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    r = await hass.config_entries.flow.async_configure(
        r["flow_id"], {"next_step_id": "ice"}
    )
    r = await hass.config_entries.flow.async_configure(
        r["flow_id"],
        {
            "tipo": "Telefónico",
            "identificador": "20000000",
            "servicio": "telefono",
            "alias": "Fijo",
        },
    )
    assert r["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()

    assert hass.states.get("sensor.fijo_estado").state == "unknown"
    await hass.services.async_call(
        "number",
        "set_value",
        {"entity_id": "number.fijo_monto_pendiente", "value": 9000},
        blocking=True,
    )
    await hass.services.async_call(
        "date",
        "set_value",
        {"entity_id": "date.fijo_vencimiento", "date": "2000-01-01"},
        blocking=True,
    )
    assert hass.states.get("sensor.fijo_estado").state == "vencido"
    await hass.services.async_call(
        "button",
        "press",
        {"entity_id": "button.fijo_marcar_como_pagado"},
        blocking=True,
    )
    assert hass.states.get("sensor.fijo_estado").state == "al_dia"
    assert hass.states.get("number.fijo_monto_pendiente").state == "0"


async def test_opciones_y_liberty(hass: HomeAssistant) -> None:
    hass.config.language = "es"
    r = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    r = await hass.config_entries.flow.async_configure(
        r["flow_id"], {"next_step_id": "liberty"}
    )
    vacio = Resultado(cliente=None, recibos=[])
    with (
        patch("custom_components.recibos_cr.api.consultar", return_value=vacio),
    ):
        r = await hass.config_entries.flow.async_configure(
            r["flow_id"],
            {"tipo": "Móvil", "identificador": "8000-0000", "servicio": "telefono"},
        )
        await hass.async_block_till_done()
        assert r["type"] is FlowResultType.CREATE_ENTRY
        assert r["data"]["identificador"] == "80000000"
        entry = hass.config_entries.async_entries(DOMAIN)[0]
        assert hass.states.get("sensor.liberty_movil_80000000_estado").state == "al_dia"

        r = await hass.config_entries.options.async_init(entry.entry_id)
        r = await hass.config_entries.options.async_configure(
            r["flow_id"], {"intervalo_horas": 12, "dias_aviso": 3}
        )
        assert r["type"] is FlowResultType.CREATE_ENTRY
        await hass.async_block_till_done()
    assert entry.runtime_data.coordinator.update_interval.total_seconds() == 12 * 3600
