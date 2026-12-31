"""Cuándo volver a consultar un recibo.

Un monto en 0 no distingue entre "ya se pagó" y "el recibo aún no sale". Solo se
pausa hasta el mes siguiente cuando se vio el recibo de este mes y luego
desapareció; en cualquier otro caso con monto 0 se consulta una vez al día.
"""

from __future__ import annotations

import random
import re
from datetime import date, datetime, timedelta

from homeassistant.util import dt as dt_util

from .parsers import Recibo, Resultado

_HORAS_SIN_RECIBO = 24
_PERIODO = re.compile(r"^\s*(\d{1,2})\s*[-/]\s*(\d{4})\s*$")


def _mes_recibo(recibo: Recibo) -> tuple[int, int] | None:
    """(año, mes) al que corresponde un recibo: vencimiento o, si falta, período."""
    if recibo.vencimiento:
        return recibo.vencimiento.year, recibo.vencimiento.month
    if m := _PERIODO.match(recibo.periodo or ""):
        return int(m[2]), int(m[1])
    return None


def _primero_mes_siguiente(dia: date) -> date:
    return (dia.replace(day=1) + timedelta(days=32)).replace(day=1)


def calcular_pausa(
    anterior: Resultado | None,
    actual: Resultado,
    pausa_vigente: date | None,
    hoy: date,
) -> date | None:
    """Fecha hasta la que no hace falta consultar, o None."""
    if actual.total > 0:
        return None
    if pausa_vigente and hoy < pausa_vigente:
        return pausa_vigente
    if anterior is None or anterior.total <= 0:
        return None
    meses = [m for r in anterior.recibos if (m := _mes_recibo(r))]
    # Si lo pagado era de un mes anterior, todavía falta el recibo de este mes.
    if not meses or max(meses) < (hoy.year, hoy.month):
        return None
    return _primero_mes_siguiente(hoy)


def proxima_consulta(
    resultado: Resultado,
    consultado: datetime,
    pausa_hasta: date | None,
    horas: int,
    semilla: str,
) -> datetime:
    """Momento de la próxima consulta automática."""
    if resultado.total > 0:
        return consultado + timedelta(hours=horas)
    if pausa_hasta and consultado.date() < pausa_hasta:
        # Hora fija por servicio y mes, para que no despierten todos a la vez.
        azar = random.Random(f"{semilla}-{pausa_hasta.isoformat()}")
        return dt_util.start_of_local_day(pausa_hasta) + timedelta(
            seconds=azar.randrange(24 * 3600)
        )
    return consultado + timedelta(hours=max(horas, _HORAS_SIN_RECIBO))
