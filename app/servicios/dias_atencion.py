"""Días de atención (Fase 3.12).

Reglas:
- Por defecto todos los días están CERRADOS (sin fila en `dia_abierto`).
- La administradora abre explícitamente los días en que el local atenderá.
- Cerrar un día NO cancela las reservas existentes: solo bloquea la web
  (reservas y pedidos para ese día) y avisa al staff cuántas quedan afectadas.
- El staff nunca queda bloqueado: puede seguir operando y decidiendo.
"""
from datetime import date, datetime, timedelta

from app.dao.dia_abierto_dao import DiaAbiertoDAO

dia_abierto_dao_default = DiaAbiertoDAO()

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


def esta_abierto(fecha, dao=None):
    """True si la fecha fue abierta explícitamente por la administración."""
    dao = dao or dia_abierto_dao_default
    return dao.esta_abierto(_como_fecha(fecha))


def mapa_abiertos(desde, hasta, dao=None):
    """Diccionario {fecha ISO: motivo} con los días abiertos para pintar el selector público."""
    dao = dao or dia_abierto_dao_default
    desde = _como_fecha(desde)
    hasta = _como_fecha(hasta)
    return {
        _como_fecha(fila["fecha"]).isoformat(): fila.get("motivo")
        for fila in dao.listar_entre(desde, hasta)
    }


def abrir_dia(fecha, motivo=None, personal_id=None, dao=None):
    """Abre un día para atención web y devuelve si ya tenía reservas activas."""
    dao = dao or dia_abierto_dao_default
    fecha = _como_fecha(fecha)
    motivo = (motivo or "").strip() or None
    if motivo and len(motivo) > 100:
        raise ValueError("El motivo no puede superar los 100 caracteres.")
    dao.abrir(fecha, motivo=motivo, creado_por=personal_id)
    return {
        "fecha": fecha,
        "reservas_activas": dao.contar_reservas_activas(fecha),
    }


def cerrar_dia(fecha, dao=None):
    """Cierra un día eliminando su registro de apertura y avisa cuántas reservas quedan afectadas.

    No cancela nada: el staff decide qué hacer con esas reservas.
    """
    dao = dao or dia_abierto_dao_default
    fecha = _como_fecha(fecha)
    dao.cerrar(fecha)
    return {
        "fecha": fecha,
        "reservas_activas": dao.contar_reservas_activas(fecha),
    }


def _resumen_mes(fecha, dao):
    """Total y detalle de días abiertos del mes de la fecha."""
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
    dao = dao or dia_abierto_dao_default
    fecha_referencia = _como_fecha(fecha_referencia)
    lunes = lunes_de_semana(fecha_referencia)
    domingo = lunes + timedelta(days=6)
    abiertos = {fila["fecha"]: fila for fila in dao.listar_entre(lunes, domingo)}

    dias = []
    for dia in dias_de_semana(lunes):
        registro = abiertos.get(dia)
        abierto = registro is not None
        dias.append({
            "fecha": dia,
            "nombre": NOMBRES_DIAS[dia.weekday()],
            "fecha_corta": dia.strftime("%d/%m"),
            "abierto": abierto,
            "cerrado": not abierto,
            "motivo": registro.get("motivo") if registro else None,
            "reservas_activas": dao.contar_reservas_activas(dia) if not abierto else 0,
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
