"""Pruebas de los parsers con HTML de muestra (datos ficticios)."""

import importlib.util
import sys
from datetime import date
from pathlib import Path

import pytest

_PATH = Path(__file__).parents[1] / "custom_components" / "recibos_cr" / "parsers.py"
_spec = importlib.util.spec_from_file_location("recibos_parsers", _PATH)
p = importlib.util.module_from_spec(_spec)
sys.modules["recibos_parsers"] = p
_spec.loader.exec_module(p)

FIX = Path(__file__).parent / "fixtures"


def html(nombre: str) -> str:
    return (FIX / nombre).read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("₡5\xa0411", 5411.0),
        ("₡ 25,245.00", 25245.0),
        ("12287.38", 12287.38),
        ("1.234,50", 1234.5),
        ("₡1.234", 1234.0),
        ("2,800", 2800.0),
    ],
)
def test_parse_monto(texto, esperado):
    assert p.parse_monto(texto) == esperado


def test_acueductos_opciones():
    assert p.acueductos_opciones(html("acueductos_pendiente.html")) == {
        "111": "Acueducto Ejemplo Norte",
        "222": "Acueducto Ejemplo Sur",
    }


def test_acueductos_resultado():
    r = p.acueductos_resultado(html("acueductos_pendiente.html"))
    assert r.cliente == "PERSONA DE PRUEBA"
    assert len(r.recibos) == 2
    assert r.total == 8211
    assert r.proximo_vencimiento == date(2026, 11, 16)
    assert r.recibos[0].documento == "1001"


def test_acueductos_no_existe():
    with pytest.raises(p.CuentaNoExiste):
        p.acueductos_resultado(html("acueductos_no_existe.html"))


def test_acueductos_sin_pendientes():
    r = p.acueductos_resultado(
        '<span id="MainContent_lblMensaje">No existen recibos pendientes</span>'
    )
    assert r.total == 0 and r.recibos == []


def test_acueductos_inesperado():
    with pytest.raises(p.RecibosError):
        p.acueductos_resultado("<html>mantenimiento</html>")


def test_hidden_fields():
    h = p.hidden_fields(html("acueductos_pendiente.html"))
    assert h["__VIEWSTATE"] == "abc"


def test_coope():
    assert p.coope_csrf(html("coope_form.html")) == "tok123"
    r = p.coope_resultado(html("coope_pendiente.html"))
    assert r.cliente == "Persona De Prueba"
    assert r.total == 25245
    assert r.recibos[0].documento == "1234567"
    assert r.proximo_vencimiento == date(2026, 12, 15)


def test_coope_sin_pendientes():
    r = p.coope_resultado(html("coope_sin_pendientes.html"))
    assert r.recibos == []


def test_liberty():
    assert "accionPin" in p.liberty_valor_input(
        html("liberty_pin.html"), "accionPinAction"
    )
    r = p.liberty_resultado(html("liberty_paso2.html"))
    assert r.cliente == "PERSONA DE PRUEBA"
    assert r.total == 12287.38
    assert r.recibos[0].periodo == "12/2026"
    assert r.proximo_vencimiento is None


def test_liberty_sin_pendientes():
    r = p.liberty_resultado(html("liberty_sin_pendientes.html"))
    assert r.recibos == []
    assert r.total == 0


def test_liberty_sin_pendientes_texto():
    r = p.liberty_resultado("<div>No tenés facturas pendientes de pago.</div>")
    assert r.total == 0


def test_liberty_inesperado():
    with pytest.raises(p.RecibosError):
        p.liberty_resultado("<html>Espere por favor</html>")


# ---- Sitio actual (ASP.NET Core, diciembre 2026)


def test_acueductos_v2_resultado():
    r = p.acueductos_resultado(html("acueductos_v2_pendiente.html"))
    assert r.cliente == "PERSONA DE PRUEBA"
    assert [x.documento for x in r.recibos] == ["1001", "1002"]
    assert r.total == 8211
    assert r.proximo_vencimiento == date(2026, 11, 16)


def test_acueductos_v2_no_existe():
    with pytest.raises(p.CuentaNoExiste):
        p.acueductos_resultado(html("acueductos_v2_no_existe.html"))


def test_acueductos_v2_sin_pendientes():
    r = p.acueductos_resultado(
        '<div class="alert alert-info"><span>No existen recibos pendientes</span></div>'
    )
    assert r.recibos == []


def test_acueductos_v2_formulario():
    h = p.hidden_fields(html("acueductos_v2_pendiente.html"), "#formRecibos")
    assert h == {"__Invariant": "Medidor", "__RequestVerificationToken": "tok-abc"}
    assert p.acueductos_opciones(html("acueductos_v2_pendiente.html")) == {
        "111": "Acueducto Ejemplo Norte"
    }


def test_acueductos_opciones_json():
    datos = [
        {"value": "0", "text": "Seleccione"},
        {"value": "311", "text": "Agua Azul de La Fortuna"},
        {"value": 62, "text": " Aguas  Zarcas "},
    ]
    assert p.acueductos_opciones_json(datos) == {
        "311": "Agua Azul de La Fortuna",
        "62": "Aguas Zarcas",
    }
    with pytest.raises(p.RecibosError):
        p.acueductos_opciones_json({"error": "x"})
