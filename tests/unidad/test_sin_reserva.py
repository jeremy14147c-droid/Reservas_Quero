"""Pruebas unitarias del contador de gente SIN reserva (Fase 3.10).

Se prueban SIN base de datos usando DAOs falsos, para verificar las reglas puras:
- cuanto dura la ocupacion segun el tamano del grupo;
- validaciones de las cantidades;
- que la hora local de Lima se guarde sin zona horaria.
"""
from datetime import datetime

import pytest

from app.servicios import sin_reserva


class DaoSinReservaFalso:
    """Imita a SinReservaDAO sin tocar PostgreSQL."""

    def __init__(self, total=0, quitadas=0):
        self.total = total
        self.quitadas = quitadas
        self.insertados = []
        self.pedido_restar = None

    def insertar(self, personas, desde, hasta, creado_por=None):
        self.insertados.append(
            {"personas": personas, "desde": desde, "hasta": hasta, "creado_por": creado_por}
        )

    def total_vigente(self, ahora):
        return self.total

    def quitar_del_mas_reciente(self, personas, ahora):
        self.pedido_restar = personas
        return self.quitadas


class ReservaDaoFalso:
    """Devuelve la duracion que el test indique, como haria fn_duracion_estadia."""

    def __init__(self, duracion=60):
        self.duracion = duracion
        self.consultados = []

    def obtener_duracion_estadia(self, personas):
        self.consultados.append(personas)
        return self.duracion


AHORA = datetime(2026, 12, 1, 19, 0)


def test_sumar_guarda_el_grupo_con_su_duracion():
    dao = DaoSinReservaFalso(total=4)
    reserva_dao = ReservaDaoFalso(duracion=60)

    total = sin_reserva.sumar(4, personal_id=7, ahora=AHORA, dao=dao, reserva_dao=reserva_dao)

    assert total == 4
    assert reserva_dao.consultados == [4]
    assert len(dao.insertados) == 1
    registro = dao.insertados[0]
    assert registro["personas"] == 4
    assert registro["desde"] == AHORA
    assert registro["hasta"] == datetime(2026, 12, 1, 20, 0)
    assert registro["creado_por"] == 7


def test_sumar_usa_la_duracion_que_devuelve_la_base():
    """La duracion no se recalcula en Python: se copia la de fn_duracion_estadia."""
    dao = DaoSinReservaFalso()
    reserva_dao = ReservaDaoFalso(duracion=90)

    sin_reserva.sumar(8, ahora=AHORA, dao=dao, reserva_dao=reserva_dao)

    assert dao.insertados[0]["hasta"] == datetime(2026, 12, 1, 20, 30)


@pytest.mark.parametrize("cantidad", [0, -1, "cero", None])
def test_sumar_rechaza_cantidades_invalidas(cantidad):
    dao = DaoSinReservaFalso()
    with pytest.raises(ValueError):
        sin_reserva.sumar(cantidad, ahora=AHORA, dao=dao, reserva_dao=ReservaDaoFalso())
    assert dao.insertados == []


def test_sumar_rechaza_grupos_de_mas_de_100_personas():
    with pytest.raises(ValueError):
        sin_reserva.sumar(101, ahora=AHORA, dao=DaoSinReservaFalso(), reserva_dao=ReservaDaoFalso())


def test_restar_devuelve_lo_quitado_y_el_total():
    dao = DaoSinReservaFalso(total=2, quitadas=2)

    resultado = sin_reserva.restar(2, ahora=AHORA, dao=dao)

    assert resultado == {"quitadas": 2, "total": 2}
    assert dao.pedido_restar == 2


@pytest.mark.parametrize("cantidad", [0, -1, "dos", None])
def test_restar_rechaza_cantidades_invalidas(cantidad):
    dao = DaoSinReservaFalso()
    with pytest.raises(ValueError):
        sin_reserva.restar(cantidad, ahora=AHORA, dao=dao)
    assert dao.pedido_restar is None


def test_total_actual_delega_en_el_dao():
    assert sin_reserva.total_actual(ahora=AHORA, dao=DaoSinReservaFalso(total=9)) == 9


def test_la_hora_de_lima_se_guarda_sin_zona_horaria():
    """La tabla usa hora local sin zona (igual que reserva.fecha + reserva.hora)."""
    from zoneinfo import ZoneInfo

    dao = DaoSinReservaFalso()
    ahora_con_zona = datetime(2026, 12, 1, 19, 0, tzinfo=ZoneInfo("America/Lima"))

    sin_reserva.sumar(2, ahora=ahora_con_zona, dao=dao, reserva_dao=ReservaDaoFalso())

    assert dao.insertados[0]["desde"].tzinfo is None
    assert dao.insertados[0]["desde"] == datetime(2026, 12, 1, 19, 0)
