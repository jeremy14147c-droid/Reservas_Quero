"""Configuración centralizada de logging estructurado (Fase 3.11).

La salida va a stdout para que Render la capture automáticamente en sus logs.
Formato: 2026-12-02 18:30:00 | INFO | app.auth.routes | login exitoso ...
La hora se muestra siempre en la zona America/Lima (no en UTC del servidor).
"""
import logging
import os
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

ZONA_LIMA = ZoneInfo("America/Lima")
FORMATO = "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
_MARCA_HANDLER = "_quero_stdout_handler"


class FormatoHoraLima(logging.Formatter):
    """Formatter que escribe la hora del registro en America/Lima."""

    def formatTime(self, record, datefmt=None):
        momento = datetime.fromtimestamp(record.created, tz=ZONA_LIMA)
        return momento.strftime(datefmt or "%Y-%m-%d %H:%M:%S")


def configurar_logging(nivel=None):
    """Configura el logger raíz una sola vez por proceso.

    Es idempotente: crear la app varias veces (por ejemplo en pytest) no
    duplica handlers ni líneas de log.
    """
    nivel_txt = (nivel or os.getenv("LOG_LEVEL", "INFO")).upper()
    nivel_valor = getattr(logging, nivel_txt, logging.INFO)

    raiz = logging.getLogger()
    if any(getattr(handler, _MARCA_HANDLER, False) for handler in raiz.handlers):
        raiz.setLevel(nivel_valor)
        return

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(FormatoHoraLima(FORMATO))
    setattr(handler, _MARCA_HANDLER, True)
    raiz.addHandler(handler)
    raiz.setLevel(nivel_valor)
