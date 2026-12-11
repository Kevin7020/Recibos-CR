"""Capa HTTP de AcueductosCR contra un servidor local que imita el sitio."""

from pathlib import Path
from unittest.mock import patch

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer

from custom_components.recibos_cr import api
from custom_components.recibos_cr.parsers import CuentaNoExiste

FIX = Path(__file__).parent / "fixtures"
# Servidor HTTP local (127.0.0.1): el plugin de HA bloquea sockets por defecto.
pytestmark = pytest.mark.usefixtures("socket_enabled")

PENDIENTE = (FIX / "acueductos_v2_pendiente.html").read_text(encoding="utf-8")
NO_EXISTE = (FIX / "acueductos_v2_no_existe.html").read_text(encoding="utf-8")


def _app(get_ok: bool, vistos: list) -> web.Application:
    async def recibos(request: web.Request) -> web.StreamResponse:
        q = request.query
        if request.method == "GET" and q.get("handler") == "LoadAcueductos":
            vistos.append(("lista", q["provinciaId"]))
            return web.json_response(
                [
                    {"value": "0", "text": "Seleccione"},
                    {"value": "111", "text": "Ejemplo"},
                ]
            )
        if request.method == "GET" and "Medidor" in q:
            vistos.append(("get", q["Provincia"], q["IdAcueducto"], q["Medidor"]))
            if q["Medidor"] == "9":
                return web.Response(text=NO_EXISTE, content_type="text/html")
            if not get_ok:
                return web.Response(
                    text="<html>pagina vacia</html>", content_type="text/html"
                )
            return web.Response(text=PENDIENTE, content_type="text/html")
        if request.method == "GET":
            return web.Response(text=PENDIENTE, content_type="text/html")
        form = await request.post()
        vistos.append(("post", q.get("handler"), dict(form)))
        return web.Response(text=PENDIENTE, content_type="text/html")

    app = web.Application()
    app.router.add_route("*", "/Recibos", recibos)
    return app


async def _con_servidor(get_ok: bool, coro_factory):
    vistos: list = []
    server = TestServer(_app(get_ok, vistos))
    await server.start_server()
    try:
        with patch.object(api, "ACUEDUCTOS_URL", str(server.make_url("/Recibos"))):
            res = await coro_factory()
    finally:
        await server.close()
    return res, vistos


async def test_listar():
    res, vistos = await _con_servidor(True, lambda: api.acueductos_listar("2"))
    assert res == {"111": "Ejemplo"}
    assert vistos == [("lista", "2")]


async def test_consulta_get():
    res, vistos = await _con_servidor(
        True, lambda: api.acueductos_consultar("2", "111", "1")
    )
    assert res.total == 8211 and res.cliente == "PERSONA DE PRUEBA"
    assert vistos == [("get", "2", "111", "1")]


async def test_respaldo_formulario():
    res, vistos = await _con_servidor(
        False, lambda: api.acueductos_consultar("2", "111", "1")
    )
    assert res.total == 8211
    post = [v for v in vistos if v[0] == "post"][0]
    assert post[1] == "Consultar"
    assert post[2]["__RequestVerificationToken"] == "tok-abc"
    assert post[2]["AcueductoId"] == "111" and post[2]["Medidor"] == "1"


async def test_no_existe_no_reintenta():
    async def f():
        try:
            await api.acueductos_consultar("2", "111", "9")
        except CuentaNoExiste:
            return "no_existe"

    res, vistos = await _con_servidor(True, f)
    assert res == "no_existe"
    assert not any(v[0] == "post" for v in vistos)
