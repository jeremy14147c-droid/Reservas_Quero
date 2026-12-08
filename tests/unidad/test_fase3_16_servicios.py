"""Pruebas unitarias de la Fase 3.16 con DAO falso (SIN base de datos).

Reglas cubiertas:
- Liberar una reserva confirmada la deja cancelada (con motivo por defecto o escrito).
- Liberar una reserva con el cliente ya llegado la deja finalizada.
- Liberar otros estados lanza un error claro.
- Modificar exige al menos un cambio real y valida la duración manual.
- Modificar verifica el cupo con la duración efectiva y permite forzar.
"""
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

import pytest

from app.servicios.reservas import (
    CupoNoDisponible,
    liberar_reserva,
    modificar_reserva,
)

ZONA_LIMA = ZoneInfo("America/Lima")


class FalsoReservaDAO:
    """ReservaDAO en memoria con lo mínimo que usan liberar_reserva y modificar_reserva."""

    def __init__(self, reserva=None, cupo=True, duracion_automatica=30, duplicada=False):
        self.reserva = reserva or {
            "reserva_id": 1,
            "codigo": "Q-TEST16",
            "cliente_id": 10,
            "fecha": date(2027, 1, 15),
            "hora": time(13, 0),
            "hora_anterior": None,
            "cantidad_personas": 2,
            "duracion_manual_min": None,
            "nota": None,
            "estado": "confirmada",
            "motivo": None,
            "excede_cupo": False,
        }
        self.cupo = cupo
        self.duracion_automatica = duracion_automatica
        self.duplicada = duplicada
        self.ultimo_cupo = None
        self.actualizada = False

    def buscar_por_id(self, reserva_id):
        if self.reserva and self.reserva.get("reserva_id") == reserva_id:
            return dict(self.reserva)
        return None

    def actualizar_estado(self, reserva_id, nuevo_estado, motivo=None, excede_cupo=None):
        self.reserva["estado"] = nuevo_estado
        self.reserva["motivo"] = motivo
        if excede_cupo is not None:
            self.reserva["excede_cupo"] = excede_cupo
        self.actualizada = True
        return dict(self.reserva)

    def hay_cupo(self, fecha, hora, personas, excluir_reserva_id=None, duracion=None):
        self.ultimo_cupo = {
            "fecha": fecha,
            "hora": hora,
            "personas": personas,
            "excluir_reserva_id": excluir_reserva_id,
            "duracion": duracion,
        }
        return self.cupo

    def obtener_duracion_estadia(self, personas):
        return self.duracion_automatica

    def existe_activa_cliente(self, cliente_id, fecha, hora):
        return self.duplicada

    def consultar_carga_dia(self, fecha, excluir_reserva_id=None):
        return [
            {"franja_inicio": time(13, 0), "franja_fin": time(13, 30)},
            {"franja_inicio": time(13, 30), "franja_fin": time(14, 0)},
        ]

    def modificar(self, reserva_id, hora, hora_anterior, cantidad_personas,
                  duracion_manual_min, nota, excede_cupo):
        self.reserva.update({
            "hora": hora,
            "hora_anterior": hora_anterior,
            "cantidad_personas": cantidad_personas,
            "duracion_manual_min": duracion_manual_min,
            "nota": nota,
        })
        if excede_cupo is not None:
            self.reserva["excede_cupo"] = excede_cupo
        self.actualizada = True
        return dict(self.reserva)


class FalsoConfigDAO:
    """Configuración mínima para validar franjas y cupos."""

    def obtener(self):
        return {
            "config_id": 1,
            "franja_min": 30,
            "tolerancia_min": 20,
            "hora_apertura": time(12, 0),
            "hora_cierre": time(23, 0),
            "aforo_personas": 60,
            "total_mesas": 15,
            "personas_por_mesa": 4,
        }


def _ahora_manana():
    return datetime(2027, 1, 15, 11, 0, tzinfo=ZONA_LIMA)


# ---------------------------------------------------------------- liberar


def test_liberar_confirmada_la_deja_cancelada_con_motivo_por_defecto():
    dao = FalsoReservaDAO()

    resultado = liberar_reserva(1, dao=dao)

    assert resultado["estado"] == "cancelada"
    assert resultado["motivo"] == "Liberada por el staff"


def test_liberar_confirmada_respeta_el_motivo_escrito():
    dao = FalsoReservaDAO()

    resultado = liberar_reserva(1, motivo="  El cliente avisó que no viene  ", dao=dao)

    assert resultado["estado"] == "cancelada"
    assert resultado["motivo"] == "El cliente avisó que no viene"


def test_liberar_llego_la_deja_finalizada():
    dao = FalsoReservaDAO(reserva={
        "reserva_id": 1, "codigo": "Q-TEST16", "cliente_id": 10,
        "fecha": date(2027, 1, 15), "hora": time(13, 0),
        "hora_anterior": None, "cantidad_personas": 8,
        "duracion_manual_min": None, "nota": None, "estado": "llego",
        "motivo": None, "excede_cupo": False,
    })

    resultado = liberar_reserva(1, motivo="ignorado", dao=dao)

    assert resultado["estado"] == "finalizada"


@pytest.mark.parametrize("estado", ["pendiente", "rechazada", "cancelada", "no_llego", "finalizada"])
def test_liberar_un_estado_no_permitido_falla_con_mensaje_claro(estado):
    dao = FalsoReservaDAO(reserva={
        "reserva_id": 1, "codigo": "Q-TEST16", "cliente_id": 10,
        "fecha": date(2027, 1, 15), "hora": time(13, 0),
        "hora_anterior": None, "cantidad_personas": 2,
        "duracion_manual_min": None, "nota": None, "estado": estado,
        "motivo": None, "excede_cupo": False,
    })

    with pytest.raises(ValueError, match="Solo se puede liberar"):
        liberar_reserva(1, dao=dao)


# ---------------------------------------------------------------- modificar


def test_modificar_sin_cambios_reales_falla():
    dao = FalsoReservaDAO()

    with pytest.raises(ValueError, match="No hay cambios"):
        modificar_reserva(1, {"personas_iguales": 2, "cantidad_personas": 2},
                          ahora=_ahora_manana(), dao=dao, config_dao=FalsoConfigDAO())


@pytest.mark.parametrize("valor", [7, 10, 14, 500, "texto", 22.5])
def test_modificar_duracion_invalida_falla(valor):
    dao = FalsoReservaDAO()

    with pytest.raises(ValueError, match="duración|duración"):
        modificar_reserva(1, {"duracion_min": valor},
                          ahora=_ahora_manana(), dao=dao, config_dao=FalsoConfigDAO())


def test_modificar_duracion_valida_guarda_los_minutos():
    dao = FalsoReservaDAO()

    resultado = modificar_reserva(1, {"duracion_min": 120},
                                  ahora=_ahora_manana(), dao=dao, config_dao=FalsoConfigDAO())

    assert resultado["duracion_manual_min"] == 120


def test_modificar_duracion_vacia_vuelve_a_automatica():
    dao = FalsoReservaDAO(reserva={
        "reserva_id": 1, "codigo": "Q-TEST16", "cliente_id": 10,
        "fecha": date(2027, 1, 15), "hora": time(13, 0),
        "hora_anterior": None, "cantidad_personas": 8,
        "duracion_manual_min": 120, "nota": None, "estado": "confirmada",
        "motivo": None, "excede_cupo": False,
    })

    resultado = modificar_reserva(1, {"duracion_min": ""},
                                  ahora=_ahora_manana(), dao=dao, config_dao=FalsoConfigDAO())

    assert resultado["duracion_manual_min"] is None


def test_modificar_verifica_el_cupo_con_la_duracion_efectiva():
    dao = FalsoReservaDAO()

    modificar_reserva(1, {"cantidad_personas": 4, "duracion_min": 90},
                      ahora=_ahora_manana(), dao=dao, config_dao=FalsoConfigDAO())

    assert dao.ultimo_cupo["excluir_reserva_id"] == 1
    assert dao.ultimo_cupo["duracion"] == 90


def test_modificar_sin_cupo_falla_y_con_forzar_marca_excede_cupo():
    dao = FalsoReservaDAO(cupo=False)

    with pytest.raises(CupoNoDisponible):
        modificar_reserva(1, {"cantidad_personas": 6}, ahora=_ahora_manana(),
                          dao=dao, config_dao=FalsoConfigDAO())

    resultado = modificar_reserva(1, {"cantidad_personas": 6}, forzar=True,
                                  ahora=_ahora_manana(), dao=dao, config_dao=FalsoConfigDAO())
    assert resultado["excede_cupo"] is True


def test_modificar_hora_de_una_llego_falla():
    dao = FalsoReservaDAO(reserva={
        "reserva_id": 1, "codigo": "Q-TEST16", "cliente_id": 10,
        "fecha": date(2027, 1, 15), "hora": time(13, 0),
        "hora_anterior": None, "cantidad_personas": 8,
        "duracion_manual_min": None, "nota": None, "estado": "llego",
        "motivo": None, "excede_cupo": False,
    })

    with pytest.raises(ValueError, match="hora"):
        modificar_reserva(1, {"hora": "13:30"}, ahora=_ahora_manana(),
                          dao=dao, config_dao=FalsoConfigDAO())


def test_modificar_hora_duplicada_del_mismo_cliente_falla():
    dao = FalsoReservaDAO(duplicada=True)

    with pytest.raises(ValueError, match="ya tiene una reserva activa"):
        modificar_reserva(1, {"hora": "13:30"}, ahora=_ahora_manana(),
                          dao=dao, config_dao=FalsoConfigDAO())


def test_modificar_nota_de_mas_de_300_caracteres_falla():
    dao = FalsoReservaDAO()

    with pytest.raises(ValueError, match="300"):
        modificar_reserva(1, {"nota": "x" * 301}, ahora=_ahora_manana(),
                          dao=dao, config_dao=FalsoConfigDAO())


def test_modificar_una_reserva_pendiente_falla():
    dao = FalsoReservaDAO(reserva={
        "reserva_id": 1, "codigo": "Q-TEST16", "cliente_id": 10,
        "fecha": date(2027, 1, 15), "hora": time(13, 0),
        "hora_anterior": None, "cantidad_personas": 2,
        "duracion_manual_min": None, "nota": None, "estado": "pendiente",
        "motivo": None, "excede_cupo": False,
    })

    with pytest.raises(ValueError, match="confirmada"):
        modificar_reserva(1, {"cantidad_personas": 4}, ahora=_ahora_manana(),
                          dao=dao, config_dao=FalsoConfigDAO())
