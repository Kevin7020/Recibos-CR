"""Constantes de Recibos CR."""

from __future__ import annotations

DOMAIN = "recibos_cr"

CONF_PROVEEDOR = "proveedor"
CONF_IDENTIFICADOR = "identificador"
CONF_ALIAS = "alias"
CONF_SERVICIO = "servicio"
CONF_PROVINCIA = "provincia"
CONF_ACUEDUCTO = "acueducto"
CONF_ACUEDUCTO_NOMBRE = "acueducto_nombre"
CONF_TIPO = "tipo"
CONF_INTERVALO_HORAS = "intervalo_horas"
CONF_DIAS_AVISO = "dias_aviso"

DEFAULT_INTERVALO_HORAS = 6
DEFAULT_DIAS_AVISO = 5

PROV_ACUEDUCTOS = "acueductoscr"
PROV_COOPEALFARORUIZ = "coopealfaroruiz"
PROV_LIBERTY = "liberty"
PROV_ICE = "ice"

PROVEEDORES = {
    PROV_ACUEDUCTOS: "AcueductosCR (ASADAS)",
    PROV_COOPEALFARORUIZ: "CoopeAlfaroRuiz",
    PROV_LIBERTY: "Liberty",
    PROV_ICE: "ICE / kölbi (manual)",
}

# Proveedores que se consultan automáticamente
PROVEEDORES_AUTOMATICOS = {PROV_ACUEDUCTOS, PROV_COOPEALFARORUIZ, PROV_LIBERTY}

URL_CONSULTA = {
    PROV_ACUEDUCTOS: "https://www.acueductoscr.com/recibos",
    PROV_COOPEALFARORUIZ: "https://www.coopealfaroruiz.com/consulta-pendientes",
    PROV_LIBERTY: "https://libertycr.com/web/pago-factura-online",
    PROV_ICE: "https://www.grupoice.com/wps/portal/ICE/en-linea/consulta-de-facturas/",
}

SERVICIOS = ["agua", "electricidad", "internet", "telefono", "television", "otro"]

ICONOS_SERVICIO = {
    "agua": "mdi:water",
    "electricidad": "mdi:flash",
    "internet": "mdi:web",
    "telefono": "mdi:phone",
    "television": "mdi:television",
    "otro": "mdi:receipt-text",
}

PROVINCIAS = {
    "1": "San José",
    "2": "Alajuela",
    "3": "Cartago",
    "4": "Heredia",
    "5": "Guanacaste",
    "6": "Puntarenas",
    "7": "Limón",
}

LIBERTY_TIPOS = ["Móvil", "Hogar"]
ICE_TIPOS = ["Telefónico", "Eléctrico"]

ESTADO_AL_DIA = "al_dia"
ESTADO_PENDIENTE = "pendiente"
ESTADO_POR_VENCER = "por_vencer"
ESTADO_VENCIDO = "vencido"
ESTADOS = [ESTADO_AL_DIA, ESTADO_PENDIENTE, ESTADO_POR_VENCER, ESTADO_VENCIDO]
