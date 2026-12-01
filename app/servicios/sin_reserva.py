"""Contador de gente SIN reserva (Fase 3.10).

Reglas:
- Cada "+" crea un grupo que ocupa mesa durante fn_duracion_estadia(personas)
  y vence solo (no se guarda ningun total calculado).
- "-" recorta o elimina el grupo vigente mas reciente.
- Nunca bloquea al staff: solo suma ocupacion en fn_carga_dia.
"""
from datetime import timedelta

from app.dao.reserva_dao import ReservaDAO
from app.dao.sin_reserva_dao import SinReservaDAO
from app.utils import ahora_local

sin_reserva_dao_default = SinReservaDAO()
reserva_dao_default = ReservaDAO()


def _ahora_naive(ahora):
    """La tabla guarda hora local de Lima SIN zona (igual que reserva.fecha + hora)."""
    ahora = ahora or ahora_local()
    return ahora.replace(tzinfo=None)


def sumar(personas, personal_id=None, ahora=None, dao=None, reserva_dao=None):
    """Registra un grupo sin reserva. Devuelve el total vigente de personas."""
    dao = dao or sin_reserva_dao_default
    reserva_dao = reserva_dao or reserva_dao_default
    ahora = _ahora_naive(ahora)
    try:
        personas = int(personas)
    except (TypeError, ValueError):
        raise ValueError("La cantidad de personas es invalida.")
    if personas < 1:
        raise ValueError("Debes sumar al menos 1 persona.")
    if personas > 100:
        raise ValueError("El grupo sin reserva no puede superar las 100 personas.")

    minutos = reserva_dao.obtener_duracion_estadia(personas)
    dao.insertar(personas, ahora, ahora + timedelta(minutes=minutos), creado_por=personal_id)
    return dao.total_vigente(ahora)


def restar(personas, ahora=None, dao=None):
    """Quita personas del grupo vigente mas reciente. Nunca baja de 0."""
    dao = dao or sin_reserva_dao_default
    ahora = _ahora_naive(ahora)
    try:
        personas = int(personas)
    except (TypeError, ValueError):
        raise ValueError("La cantidad de personas es invalida.")
    if personas < 1:
        raise ValueError("Debes restar al menos 1 persona.")
    quitadas = dao.quitar_del_mas_reciente(personas, ahora)
    return {"quitadas": quitadas, "total": dao.total_vigente(ahora)}


def total_actual(ahora=None, dao=None):
    dao = dao or sin_reserva_dao_default
    ahora = _ahora_naive(ahora)
    return dao.total_vigente(ahora)
