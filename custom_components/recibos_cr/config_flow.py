"""Config flow: cada servicio (recibo) es una entrada independiente."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
)

from . import api
from .const import (
    CONF_ACUEDUCTO,
    CONF_ACUEDUCTO_NOMBRE,
    CONF_ALIAS,
    CONF_DIAS_AVISO,
    CONF_IDENTIFICADOR,
    CONF_INTERVALO_HORAS,
    CONF_PROVEEDOR,
    CONF_PROVINCIA,
    CONF_SERVICIO,
    CONF_TIPO,
    DEFAULT_DIAS_AVISO,
    DEFAULT_INTERVALO_HORAS,
    DOMAIN,
    ICE_TIPOS,
    LIBERTY_TIPOS,
    PROV_ACUEDUCTOS,
    PROV_COOPEALFARORUIZ,
    PROV_ICE,
    PROV_LIBERTY,
    PROVEEDORES_AUTOMATICOS,
    PROVINCIAS,
    SERVICIOS,
)
from .parsers import CuentaNoExiste, RecibosError

_LOGGER = logging.getLogger(__name__)


def _select(
    opciones: list[str] | dict[str, str], translation_key: str | None = None
) -> SelectSelector:
    if isinstance(opciones, dict):
        options = [SelectOptionDict(value=k, label=v) for k, v in opciones.items()]
    else:
        options = list(opciones)
    config = SelectSelectorConfig(options=options, mode=SelectSelectorMode.DROPDOWN)
    if translation_key:
        config["translation_key"] = translation_key
    return SelectSelector(config)


def _servicio(default: str, permitidos: list[str] | None = None):
    return (
        vol.Required(CONF_SERVICIO, default=default),
        _select(permitidos or SERVICIOS, "servicio"),
    )


class RecibosConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._provincia: str | None = None
        self._acueductos: dict[str, str] = {}

    @staticmethod
    @callback
    def async_get_options_flow(entry: ConfigEntry) -> OptionsFlow:
        return RecibosOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return self.async_show_menu(
            step_id="user",
            menu_options=[
                PROV_ACUEDUCTOS,
                PROV_COOPEALFARORUIZ,
                PROV_LIBERTY,
                PROV_ICE,
            ],
        )

    # ------------------------------------------------------------------ helpers

    async def _crear(
        self, data: dict[str, Any], unique: str, titulo: str
    ) -> ConfigFlowResult:
        await self.async_set_unique_id(f"{data[CONF_PROVEEDOR]}_{unique}".lower())
        self._abort_if_unique_id_configured()
        alias = (data.pop(CONF_ALIAS, None) or "").strip()
        return self.async_create_entry(title=alias or titulo, data=data)

    async def _validar(self, data: dict[str, Any]) -> dict[str, str]:
        if data[CONF_PROVEEDOR] not in PROVEEDORES_AUTOMATICOS:
            return {}
        try:
            await api.consultar(data[CONF_PROVEEDOR], data)
        except CuentaNoExiste:
            return {"base": "cuenta_no_existe"}
        except RecibosError as err:
            _LOGGER.warning("Validación fallida: %s", err)
            return {"base": "cannot_connect"}
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Error inesperado validando")
            return {"base": "unknown"}
        return {}

    # ------------------------------------------------------------ AcueductosCR

    async def async_step_acueductoscr(self, user_input=None) -> ConfigFlowResult:
        if user_input is not None:
            self._provincia = user_input[CONF_PROVINCIA]
            return await self.async_step_acueductoscr_cuenta()
        return self.async_show_form(
            step_id=PROV_ACUEDUCTOS,
            data_schema=vol.Schema(
                {vol.Required(CONF_PROVINCIA, default="2"): _select(PROVINCIAS)}
            ),
        )

    async def async_step_acueductoscr_cuenta(self, user_input=None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if not self._acueductos:
            try:
                self._acueductos = await api.acueductos_listar(self._provincia)
            except Exception as err:  # noqa: BLE001
                _LOGGER.warning("No se pudo obtener la lista de acueductos: %s", err)
                return self.async_abort(reason="cannot_connect")

        if user_input is not None:
            data = {
                CONF_PROVEEDOR: PROV_ACUEDUCTOS,
                CONF_PROVINCIA: self._provincia,
                CONF_ACUEDUCTO: user_input[CONF_ACUEDUCTO],
                CONF_ACUEDUCTO_NOMBRE: self._acueductos.get(user_input[CONF_ACUEDUCTO]),
                CONF_IDENTIFICADOR: user_input[CONF_IDENTIFICADOR].strip(),
                CONF_SERVICIO: "agua",
                CONF_ALIAS: user_input.get(CONF_ALIAS),
            }
            errors = await self._validar(data)
            if not errors:
                return await self._crear(
                    data,
                    f"{data[CONF_ACUEDUCTO]}_{data[CONF_IDENTIFICADOR]}",
                    f"Agua {data[CONF_ACUEDUCTO_NOMBRE]}",
                )

        ordenados = dict(sorted(self._acueductos.items(), key=lambda kv: kv[1].lower()))
        return self.async_show_form(
            step_id="acueductoscr_cuenta",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_ACUEDUCTO): _select(ordenados),
                    vol.Required(CONF_IDENTIFICADOR): TextSelector(),
                    vol.Optional(CONF_ALIAS): TextSelector(),
                }
            ),
            errors=errors,
        )

    # --------------------------------------------------------- CoopeAlfaroRuiz

    async def async_step_coopealfaroruiz(self, user_input=None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            data = {
                CONF_PROVEEDOR: PROV_COOPEALFARORUIZ,
                CONF_IDENTIFICADOR: user_input[CONF_IDENTIFICADOR].strip().upper(),
                CONF_SERVICIO: user_input[CONF_SERVICIO],
                CONF_ALIAS: user_input.get(CONF_ALIAS),
            }
            errors = await self._validar(data)
            if not errors:
                return await self._crear(
                    data,
                    data[CONF_IDENTIFICADOR],
                    f"CoopeAlfaroRuiz {data[CONF_SERVICIO]} {data[CONF_IDENTIFICADOR]}",
                )
        key, sel = _servicio("electricidad", ["electricidad", "internet", "otro"])
        return self.async_show_form(
            step_id=PROV_COOPEALFARORUIZ,
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_IDENTIFICADOR): TextSelector(),
                    key: sel,
                    vol.Optional(CONF_ALIAS): TextSelector(),
                }
            ),
            errors=errors,
        )

    # ------------------------------------------------------------------ Liberty

    async def async_step_liberty(self, user_input=None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            numero = "".join(
                ch for ch in user_input[CONF_IDENTIFICADOR] if ch.isdigit()
            )
            data = {
                CONF_PROVEEDOR: PROV_LIBERTY,
                CONF_TIPO: user_input[CONF_TIPO],
                CONF_IDENTIFICADOR: numero,
                CONF_SERVICIO: user_input[CONF_SERVICIO],
                CONF_ALIAS: user_input.get(CONF_ALIAS),
            }
            if not numero:
                errors = {CONF_IDENTIFICADOR: "formato_invalido"}
            else:
                errors = await self._validar(data)
            if not errors:
                return await self._crear(
                    data, numero, f"Liberty {data[CONF_TIPO]} {numero}"
                )
        key, sel = _servicio("telefono", ["telefono", "internet", "television", "otro"])
        return self.async_show_form(
            step_id=PROV_LIBERTY,
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_TIPO, default="Móvil"): _select(LIBERTY_TIPOS),
                    vol.Required(CONF_IDENTIFICADOR): TextSelector(),
                    key: sel,
                    vol.Optional(CONF_ALIAS): TextSelector(),
                }
            ),
            errors=errors,
        )

    # ---------------------------------------------------------------------- ICE

    async def async_step_ice(self, user_input=None) -> ConfigFlowResult:
        if user_input is not None:
            data = {
                CONF_PROVEEDOR: PROV_ICE,
                CONF_TIPO: user_input[CONF_TIPO],
                CONF_IDENTIFICADOR: user_input[CONF_IDENTIFICADOR].strip(),
                CONF_SERVICIO: user_input[CONF_SERVICIO],
                CONF_ALIAS: user_input.get(CONF_ALIAS),
            }
            return await self._crear(
                data, data[CONF_IDENTIFICADOR], f"ICE {data[CONF_IDENTIFICADOR]}"
            )
        key, sel = _servicio(
            "telefono", ["telefono", "electricidad", "internet", "otro"]
        )
        return self.async_show_form(
            step_id=PROV_ICE,
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_TIPO, default="Telefónico"): _select(ICE_TIPOS),
                    vol.Required(CONF_IDENTIFICADOR): TextSelector(),
                    key: sel,
                    vol.Optional(CONF_ALIAS): TextSelector(),
                }
            ),
        )


class RecibosOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input=None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        opts = self.config_entry.options
        schema: dict = {}
        if self.config_entry.data[CONF_PROVEEDOR] in PROVEEDORES_AUTOMATICOS:
            schema[
                vol.Required(
                    CONF_INTERVALO_HORAS,
                    default=opts.get(CONF_INTERVALO_HORAS, DEFAULT_INTERVALO_HORAS),
                )
            ] = NumberSelector(
                NumberSelectorConfig(
                    min=1,
                    max=48,
                    step=1,
                    mode=NumberSelectorMode.BOX,
                    unit_of_measurement="h",
                )
            )
        schema[
            vol.Required(
                CONF_DIAS_AVISO, default=opts.get(CONF_DIAS_AVISO, DEFAULT_DIAS_AVISO)
            )
        ] = NumberSelector(
            NumberSelectorConfig(
                min=0,
                max=30,
                step=1,
                mode=NumberSelectorMode.BOX,
                unit_of_measurement="d",
            )
        )
        return self.async_show_form(step_id="init", data_schema=vol.Schema(schema))
