"""Días de atención (Fase 3.12).

Reglas:
- Sin fila en `dia_cerrado` = día abierto según el horario normal.
- Cerrar un día NO cancela las reservas existentes: solo bloquea la web
  (reservas y pedidos para ese día) y avisa al staff cuántas quedan afectadas.
- El staff nunca queda bloqueado: puede seguir operando y decidiendo.
"""
from datetime import date, datetime, timedelta

from app.dao.dia_cerrado_dao import DiaCerradoDAO

dia_cerrado_dao_default = DiaCerradoDAO()

NOMBRES_DIAS = (
    "Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"
)
NOMBRES_MESES = (
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
)


def _como_fecha(valor):
    """Convierte date, datetime o texto ISO (YYYY-MM-DD) a date."""
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    try:
        return date.fromisoformat(str(valor))
    except (TypeError, ValueError):
        raise ValueError("La fecha no es válida. Usa el formato AAAA-MM-DD.")


def lunes_de_semana(fecha):
    """Devuelve el lunes de la semana que contiene la fecha."""
    fecha = _como_fecha(fecha)
    return fecha - timedelta(days=fecha.weekday())


def dias_de_semana(fecha):
    """Lista de lunes a domingo de la semana que contiene la fecha."""
    lunes = lunes_de_semana(fecha)
    return [lunes + timedelta(days=indice) for indice in range(7)]


def esta_cerrado(fecha, dao=None):
    """True si la fecha está registrada como cerrada."""
    dao = dao or dia_cerrado_dao_default
    return dao.esta_cerrado(_como_fecha(fecha))


def mapa_cerrados(desde, hasta, dao=None):
    """Diccionario {fecha ISO: motivo} para pintar el selector público."""
    dao = dao or dia_cerrado_dao_default
    desde = _como_fecha(desde)
    hasta = _como_fecha(hasta)
    return {
        _como_fecha(fila["fecha"]).isoformat(): fila.get("motivo")
        for fila in dao.listar_entre(desde, hasta)
    }


def cerrar_dia(fecha, motivo=None, personal_id=None, dao=None):
    """Cierra un día y devuelve cuántas reservas activas quedan afectadas.

    No cancela nada: el staff decide qué hacer con esas reservas.
    """
    dao = dao or dia_cerrado_dao_default
    fecha = _como_fecha(fecha)
    motivo = (motivo or "").strip() or None
    if motivo and len(motivo) > 100:
        raise ValueError("El motivo no puede superar los 100 caracteres.")
    dao.cerrar(fecha, motivo=motivo, creado_por=personal_id)
    return {
        "fecha": fecha,
        "reservas_activas": dao.contar_reservas_activas(fecha),
    }


def abrir_dia(fecha, dao=None):
    """Reabre un día eliminando su registro de cierre."""
    dao = dao or dia_cerrado_dao_default
    fecha = _como_fecha(fecha)
    dao.abrir(fecha)
    return {"fecha": fecha}


def _resumen_mes(fecha, dao):
    """Total y detalle de días cerrados del mes de la fecha."""
    inicio = fecha.replace(day=1)
    if inicio.month == 12:
        siguiente = date(inicio.year + 1, 1, 1)
    else:
        siguiente = date(inicio.year, inicio.month + 1, 1)
    fin = siguiente - timedelta(days=1)
    dias = dao.listar_entre(inicio, fin)
    return {
        "anio": inicio.year,
        "mes": inicio.month,
        "etiqueta": f"{NOMBRES_MESES[inicio.month - 1]} {inicio.year}",
        "total": len(dias),
        "dias": dias,
    }


def obtener_semana(fecha_referencia, dao=None):
    """Datos completos para la vista semanal de Administración."""
    dao = dao or dia_cerrado_dao_default
    fecha_referencia = _como_fecha(fecha_referencia)
    lunes = lunes_de_semana(fecha_referencia)
    domingo = lunes + timedelta(days=6)
    cerrados = {fila["fecha"]: fila for fila in dao.listar_entre(lunes, domingo)}

    dias = []
    for dia in dias_de_semana(lunes):
        registro = cerrados.get(dia)
        cerrado = registro is not None
        dias.append({
            "fecha": dia,
            "nombre": NOMBRES_DIAS[dia.weekday()],
            "fecha_corta": dia.strftime("%d/%m"),
            "cerrado": cerrado,
            "motivo": registro.get("motivo") if registro else None,
            "reservas_activas": dao.contar_reservas_activas(dia) if cerrado else 0,
        })

    return {
        "fecha_referencia": fecha_referencia,
        "semana_inicio": lunes,
        "semana_fin": domingo,
        "semana_anterior": lunes - timedelta(days=7),
        "semana_siguiente": lunes + timedelta(days=7),
        "dias": dias,
        "resumen_mes": _resumen_mes(fecha_referencia, dao),
    }
