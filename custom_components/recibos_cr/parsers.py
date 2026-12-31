"""Parsers puros (sin Home Assistant) para las páginas de cada proveedor.

Se mantienen separados de la capa HTTP para poder probarlos con HTML de muestra.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from bs4 import BeautifulSoup


class RecibosError(Exception):
    """Error genérico al consultar un proveedor."""


class CuentaNoExiste(RecibosError):
    """El proveedor indica que el identificador no existe."""


@dataclass
class Recibo:
    """Un recibo/factura pendiente."""

    documento: str | None
    periodo: str | None
    monto: float
    vencimiento: date | None = None

    def as_dict(self) -> dict:
        return {
            "documento": self.documento,
            "periodo": self.periodo,
            "monto": self.monto,
            "vencimiento": self.vencimiento.isoformat() if self.vencimiento else None,
        }

    @classmethod
    def from_dict(cls, datos: dict[str, Any]) -> Recibo:
        venc = datos.get("vencimiento")
        return cls(
            documento=datos.get("documento"),
            periodo=datos.get("periodo"),
            monto=float(datos["monto"]),
            vencimiento=date.fromisoformat(venc) if venc else None,
        )


@dataclass
class Resultado:
    """Resultado de una consulta."""

    cliente: str | None = None
    recibos: list[Recibo] = field(default_factory=list)

    @property
    def total(self) -> float:
        return round(sum(r.monto for r in self.recibos), 2)

    @property
    def proximo_vencimiento(self) -> date | None:
        fechas = [r.vencimiento for r in self.recibos if r.vencimiento]
        return min(fechas) if fechas else None

    def as_dict(self) -> dict[str, Any]:
        return {
            "cliente": self.cliente,
            "recibos": [r.as_dict() for r in self.recibos],
        }

    @classmethod
    def from_dict(cls, datos: dict[str, Any]) -> Resultado:
        return cls(
            cliente=datos.get("cliente"),
            recibos=[Recibo.from_dict(r) for r in datos.get("recibos", [])],
        )


# --------------------------------------------------------------------------- utils


def parse_monto(texto: str) -> float:
    """Convierte '₡5 411', '25,245.00', '12287.38' o '1.234,50' a float."""
    s = re.sub(r"[^\d.,]", "", texto or "")
    if not s:
        raise ValueError(f"Monto vacío: {texto!r}")
    if "," in s and "." in s:
        # El último separador es el decimal.
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".") if re.search(r",\d{2}$", s) else s.replace(",", "")
    elif s.count(".") > 1 or re.search(r"\.\d{3}$", s):
        # '1.234' sin decimales => separador de miles
        s = s.replace(".", "")
    return float(s)


def parse_fecha(texto: str | None) -> date | None:
    """Fechas dd-mm-yyyy o dd/mm/yyyy."""
    if not texto:
        return None
    texto = texto.strip()
    for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(texto, fmt).date()
        except ValueError:
            continue
    return None


def _soup(html: str) -> BeautifulSoup:
    """Importa BeautifulSoup en el primer uso para no cargarlo al arrancar HA.

    Los parsers corren en un executor, así que el import no bloquea el event loop.
    """
    from bs4 import BeautifulSoup

    return BeautifulSoup(html, "html.parser")


def _clean(texto: str | None) -> str:
    return re.sub(r"\s+", " ", (texto or "").replace("\xa0", " ")).strip()


def hidden_fields(html: str, form_selector: str | None = None) -> dict[str, str]:
    soup = _soup(html)
    root = soup.select_one(form_selector) if form_selector else soup
    if root is None:
        return {}
    return {
        i["name"]: i.get("value", "") for i in root.select("input[type=hidden][name]")
    }


# ------------------------------------------------------------------- AcueductosCR


def acueductos_opciones(html: str) -> dict[str, str]:
    """Opciones del select de acueductos en HTML (sitio WebForms anterior)."""
    soup = _soup(html)
    sel = soup.find("select", id="MainContent_ddlAcueducto") or soup.find(
        "select", attrs={"name": "AcueductoId"}
    )
    if sel is None:
        raise RecibosError("No se encontró la lista de acueductos")
    return {
        o.get("value"): _clean(o.text)
        for o in sel.find_all("option")
        if o.get("value") not in (None, "", "0")
    }


def acueductos_opciones_json(datos: list[dict]) -> dict[str, str]:
    """Respuesta de /Recibos?handler=LoadAcueductos: [{value, text}, ...]."""
    if not isinstance(datos, list):
        raise RecibosError("Lista de acueductos con formato inesperado")
    return {
        str(d.get("value")): _clean(d.get("text"))
        for d in datos
        if isinstance(d, dict) and str(d.get("value")) not in ("None", "", "0")
    }


_SIN_PENDIENTES = re.compile(
    r"(no (hay|existen|tiene|posee)|sin (recibos|pendientes|facturas)|\b0 recibos)",
    re.IGNORECASE,
)


def _acueductos_tabla(soup: BeautifulSoup):
    """Tabla de recibos: por id (sitio anterior) o por sus encabezados."""
    tabla = soup.find("table", id="MainContent_grvRecibos")
    if tabla is not None:
        return tabla
    for t in soup.find_all("table"):
        heads = [_clean(th.text).lower() for th in t.find_all("th")]
        if any(h.startswith("monto") for h in heads) and any(
            h.startswith("vencimiento") for h in heads
        ):
            return t
    return None


def _acueductos_mensaje(soup: BeautifulSoup) -> str:
    el = soup.find(id="MainContent_lblMensaje")
    if el is not None:
        return _clean(el.text)
    return " ".join(_clean(a.text) for a in soup.select(".alert") if _clean(a.text))


def _acueductos_cliente(soup: BeautifulSoup) -> str | None:
    el = soup.find(id="MainContent_lblCliente")
    if el is not None:
        return _clean(el.text) or None
    # Sitio actual: <small>Abonado</small> seguido de <h3>NOMBRE</h3>
    etiqueta = soup.find(
        lambda t: (
            t.name in ("small", "span", "label") and _clean(t.text).lower() == "abonado"
        )
    )
    if etiqueta is not None:
        nombre = etiqueta.find_next(["h1", "h2", "h3", "h4", "h5", "h6", "strong"])
        if nombre is not None:
            return _clean(nombre.text) or None
    return None


def acueductos_resultado(html: str) -> Resultado:
    soup = _soup(html)
    mensaje = _acueductos_mensaje(soup)
    cliente = _acueductos_cliente(soup)

    if re.search(r"cuenta\b.*\bno existe\b", mensaje, re.IGNORECASE):
        raise CuentaNoExiste(mensaje)

    tabla = _acueductos_tabla(soup)
    if tabla is None:
        if _SIN_PENDIENTES.search(mensaje):
            return Resultado(cliente=cliente)
        raise RecibosError(f"Respuesta inesperada de AcueductosCR: {mensaje!r}")

    filas = tabla.find_all("tr")
    encabezados = [_clean(th.text).lower() for th in filas[0].find_all(["th", "td"])]

    def col(nombre: str) -> int:
        for i, h in enumerate(encabezados):
            if h.startswith(nombre):
                return i
        raise RecibosError(f"Columna {nombre!r} no encontrada en {encabezados}")

    i_doc, i_per, i_monto, i_venc = (
        col("documento"),
        col("periodo"),
        col("monto"),
        col("vencimiento"),
    )
    recibos = []
    for tr in filas[1:]:
        celdas = [_clean(td.text) for td in tr.find_all("td")]
        if len(celdas) < len(encabezados):
            continue  # fila de paginación u otra
        recibos.append(
            Recibo(
                documento=celdas[i_doc],
                periodo=celdas[i_per],
                monto=parse_monto(celdas[i_monto]),
                vencimiento=parse_fecha(celdas[i_venc]),
            )
        )
    return Resultado(cliente=cliente, recibos=recibos)


# ---------------------------------------------------------------- CoopeAlfaroRuiz


def coope_csrf(html: str) -> str:
    soup = _soup(html)
    el = soup.select_one(
        "#consulta_recibo_form input[name=csrf_token]"
    ) or soup.select_one("input[name=csrf_token]")
    if el is None:
        raise RecibosError("No se encontró csrf_token en CoopeAlfaroRuiz")
    return el.get("value", "")


def coope_resultado(html: str) -> Resultado:
    soup = _soup(html)
    tabla = None
    for t in soup.find_all("table"):
        heads = " ".join(_clean(th.text).lower() for th in t.find_all("th"))
        if "monto" in heads and "vencimiento" in heads:
            tabla = t
            break

    if tabla is None:
        texto = _clean(soup.get_text(" "))
        if _SIN_PENDIENTES.search(texto):
            return Resultado()
        raise RecibosError("Respuesta inesperada de CoopeAlfaroRuiz")

    encabezados = [_clean(th.text).lower() for th in tabla.find_all("th")]

    def col(fragmento: str) -> int:
        for i, h in enumerate(encabezados):
            if fragmento in h:
                return i
        raise RecibosError(f"Columna {fragmento!r} no encontrada en {encabezados}")

    i_nom, i_rec, i_per, i_venc, i_monto = (
        col("nombre"),
        col("recibo"),
        col("periodo"),
        col("vencimiento"),
        col("monto"),
    )
    cliente = None
    recibos = []
    body = tabla.find("tbody") or tabla
    for tr in body.find_all("tr"):
        celdas = [_clean(td.text) for td in tr.find_all("td")]
        if len(celdas) <= max(i_nom, i_rec, i_per, i_venc, i_monto):
            continue
        cliente = cliente or re.sub(r"\s*\(\d+\)\s*$", "", celdas[i_nom]) or None
        recibos.append(
            Recibo(
                documento=celdas[i_rec],
                periodo=celdas[i_per],
                monto=parse_monto(celdas[i_monto]),
                vencimiento=parse_fecha(celdas[i_venc]),
            )
        )
    return Resultado(cliente=cliente, recibos=recibos)


# ------------------------------------------------------------------------ Liberty


def liberty_valor_input(html: str, input_id: str) -> str:
    soup = _soup(html)
    el = soup.find("input", id=input_id)
    if el is None or not el.get("value"):
        raise RecibosError(f"Liberty: no se encontró {input_id}")
    return el["value"]


_PASO2 = re.compile(r"iniciarFormPaso2\(([\s\S]*?)\)\s*;")
_ARG = re.compile(r"'((?:[^'\\]|\\.)*)'")
_LIBERTY_SIN_FACTURAS = re.compile(
    r"no ten[eé]s facturas pendientes|no tiene facturas pendientes", re.IGNORECASE
)


def liberty_resultado(html: str) -> Resultado:
    m = _PASO2.search(html)
    if m is None:
        soup = _soup(html)
        # Aviso del portlet: "facturas__aviso--ok" = sin facturas pendientes
        aviso = soup.select_one(".facturas__aviso")
        if aviso is not None and "facturas__aviso--ok" in (aviso.get("class") or []):
            return Resultado()
        texto = _clean((aviso or soup).get_text(" "))
        if re.search(r"no existe\b|inv[aá]lid|incorrect", texto, re.IGNORECASE):
            raise CuentaNoExiste("Liberty indica que el número no es válido")
        if _SIN_PENDIENTES.search(texto) or _LIBERTY_SIN_FACTURAS.search(texto):
            return Resultado()
        raise RecibosError("Respuesta inesperada de Liberty")

    args = _ARG.findall(m.group(1))
    if len(args) < 6:
        raise RecibosError(f"Liberty: argumentos inesperados ({len(args)})")
    _tipo, _id, _saldo, _moneda, facturas_json, nombre = args[:6]
    try:
        facturas = json.loads(facturas_json or "[]")
    except json.JSONDecodeError as err:
        raise RecibosError("Liberty: JSON de facturas inválido") from err

    recibos = [
        Recibo(
            documento=str(f.get("numFac")) if f.get("numFac") else None,
            periodo=f.get("fecha"),
            monto=float(f.get("monto") or 0),
            vencimiento=None,  # Liberty no publica la fecha de vencimiento
        )
        for f in facturas
    ]
    return Resultado(cliente=_clean(nombre) or None, recibos=recibos)
