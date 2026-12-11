"""Clientes HTTP para cada proveedor.

Cada consulta abre su propia sesión con cookies: AcueductosCR (ASP.NET WebForms)
y Liberty (Liferay) dependen de la sesión entre pasos.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import aiohttp

from . import parsers
from .const import (
    CONF_ACUEDUCTO,
    CONF_IDENTIFICADOR,
    CONF_PROVINCIA,
    CONF_TIPO,
    PROV_ACUEDUCTOS,
    PROV_COOPEALFARORUIZ,
    PROV_LIBERTY,
)
from .parsers import CuentaNoExiste, RecibosError, Resultado

_LOGGER = logging.getLogger(__name__)

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0 Safari/537.36 HomeAssistant-RecibosCR"
    ),
    "Accept-Language": "es-CR,es;q=0.9",
}
_TIMEOUT = aiohttp.ClientTimeout(total=60)


def _session() -> aiohttp.ClientSession:
    return aiohttp.ClientSession(
        headers=_HEADERS, timeout=_TIMEOUT, cookie_jar=aiohttp.CookieJar()
    )


async def _run(func, *args):
    """Ejecuta el parseo (BeautifulSoup, síncrono) fuera del event loop."""
    return await asyncio.get_running_loop().run_in_executor(None, func, *args)


async def _text(resp: aiohttp.ClientResponse) -> str:
    if resp.status >= 400:
        raise RecibosError(f"HTTP {resp.status} en {resp.url}")
    return await resp.text(errors="replace")


# ------------------------------------------------------------------- AcueductosCR

ACUEDUCTOS_BASE = "https://www.acueductoscr.com"
ACUEDUCTOS_URL = f"{ACUEDUCTOS_BASE}/Recibos"


async def acueductos_listar(provincia: str) -> dict[str, str]:
    """Devuelve {id_acueducto: nombre} para una provincia."""
    async with _session() as session:
        async with session.get(
            ACUEDUCTOS_URL,
            params={"handler": "LoadAcueductos", "provinciaId": provincia},
            headers={"Accept": "application/json"},
        ) as resp:
            if resp.status >= 400:
                raise RecibosError(f"HTTP {resp.status} en {resp.url}")
            datos = await resp.json(content_type=None)
    return parsers.acueductos_opciones_json(datos)


async def _acueductos_por_formulario(
    session: aiohttp.ClientSession, provincia: str, acueducto: str, paja: str
) -> str:
    """Envía el formulario con su token antiforgery, como lo hace el navegador."""
    async with session.get(ACUEDUCTOS_URL) as resp:
        html = await _text(resp)
    data = await _run(parsers.hidden_fields, html, "#formRecibos")
    data.update({"ProvinciaId": provincia, "AcueductoId": acueducto, "Medidor": paja})
    async with session.post(
        ACUEDUCTOS_URL, params={"handler": "Consultar"}, data=data
    ) as resp:
        return await _text(resp)


async def acueductos_consultar(provincia: str, acueducto: str, paja: str) -> Resultado:
    async with _session() as session:
        # El formulario redirige a esta URL; consultarla directamente evita el token.
        async with session.get(
            ACUEDUCTOS_URL,
            params={"Provincia": provincia, "IdAcueducto": acueducto, "Medidor": paja},
        ) as resp:
            html = await _text(resp)
        try:
            return await _run(parsers.acueductos_resultado, html)
        except CuentaNoExiste:
            raise
        except RecibosError as err:
            _LOGGER.debug(
                "Consulta GET no reconocida (%s); probando el formulario", err
            )
        html = await _acueductos_por_formulario(session, provincia, acueducto, paja)
    return await _run(parsers.acueductos_resultado, html)


# ---------------------------------------------------------------- CoopeAlfaroRuiz

COOPE_URL = "https://www.coopealfaroruiz.com/consulta-pendientes"
COOPE_POST_URL = "https://www.coopealfaroruiz.com/consulta-pendientes-realizado"


async def coope_consultar(codigo: str) -> Resultado:
    async with _session() as session:
        async with session.get(COOPE_URL) as resp:
            csrf = await _run(parsers.coope_csrf, await _text(resp))
        form = aiohttp.FormData(
            {"csrf_token": csrf, "servicio": codigo}, default_to_multipart=True
        )
        async with session.post(COOPE_POST_URL, data=form) as resp:
            html = await _text(resp)
    return await _run(parsers.coope_resultado, html)


# ------------------------------------------------------------------------ Liberty

LIBERTY_URL = "https://prod.libertycr.com/pago-factura-online"


async def liberty_consultar(tipo: str, numero: str) -> Resultado:
    async with _session() as session:
        async with session.get(LIBERTY_URL) as resp:
            html = await _text(resp)
        accion1 = await _run(parsers.liberty_valor_input, html, "accionPaso1Action")
        data = await _run(parsers.hidden_fields, html, "#facturasPaso1Form")
        data.update({"facturas_tipo_pago": tipo, "facturas_id_usuario": numero})
        async with session.post(accion1, data=data) as resp:
            html = await _text(resp)
        try:
            accion_pin = await _run(
                parsers.liberty_valor_input, html, "accionPinAction"
            )
        except RecibosError:
            # Sin paso de PIN: la respuesta puede traer un mensaje de error
            return await _run(parsers.liberty_resultado, html)
        async with session.post(accion_pin, data={"IDUSUARIO": ""}) as resp:
            html = await _text(resp)
    return await _run(parsers.liberty_resultado, html)


# ---------------------------------------------------------------------- dispatcher


async def consultar(proveedor: str, datos: dict[str, Any]) -> Resultado:
    """Consulta según proveedor con los datos de la config entry."""
    try:
        if proveedor == PROV_ACUEDUCTOS:
            return await acueductos_consultar(
                datos[CONF_PROVINCIA], datos[CONF_ACUEDUCTO], datos[CONF_IDENTIFICADOR]
            )
        if proveedor == PROV_COOPEALFARORUIZ:
            return await coope_consultar(datos[CONF_IDENTIFICADOR])
        if proveedor == PROV_LIBERTY:
            return await liberty_consultar(datos[CONF_TIPO], datos[CONF_IDENTIFICADOR])
    except (aiohttp.ClientError, asyncio.TimeoutError) as err:
        raise RecibosError(f"Error de conexión: {err}") from err
    raise RecibosError(f"Proveedor sin consulta automática: {proveedor}")
