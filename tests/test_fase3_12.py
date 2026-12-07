"""Pruebas de la Fase 3.12: días de atención (cerrar y reabrir días).

Cubre:
- La vista semanal calcula lunes a domingo y navega entre semanas.
- Cerrar un día guarda la fecha y avisa cuántas reservas activas quedan afectadas.
- La web no permite reservar ni pedir para un día cerrado.
- El día anterior sigue permitiendo reservar para el siguiente día abierto.
- Reabrir un día vuelve a habilitarlo.
- El panel admin muestra la semana y permite cerrar/reabrir con un interruptor.
"""
from datetime import date, datetime, time, timedelta

import pytest

from app.db import consultar_uno, ejecutar
from app.utils import ahora_local, hoy


TELS_F312 = ["977312001", "977312002", "977312003", "977312004", "977312005"]


class FalsoDiaCerradoDAO:
    """DAO en memoria para probar reglas sin base de datos."""

    def __init__(self, cerrados=None, reservas_activas=0):
        self.cerrados = set(cerrados or [])
        self.reservas_activas = reservas_activas
        self.ultimo_motivo = None
        self.ultimo_creado_por = None

    def esta_cerrado(self, fecha):
        return fecha in self.cerrados

    def listar_entre(self, desde, hasta):
        return [
            {"fecha": f, "motivo": None}
            for f in sorted(self.cerrados)
            if desde <= f <= hasta
        ]

    def cerrar(self, fecha, motivo=None, creado_por=None):
        self.cerrados.add(fecha)
        self.ultimo_motivo = motivo
        self.ultimo_creado_por = creado_por

    def abrir(self, fecha):
        self.cerrados.discard(fecha)

    def contar_reservas_activas(self, fecha):
        return self.reservas_activas if fecha in self.cerrados else 0


@pytest.fixture
def limpiar_f312(app):
    """Borra los días cerrados y las reservas/pedidos creados por estas pruebas."""
    yield
    with app.app_context():
        try:
            ejecutar(
                "DELETE FROM dia_cerrado WHERE fecha BETWEEN %s AND %s",
                (hoy() - timedelta(days=2), hoy() + timedelta(days=15)),
            )
        except Exception:
            # La tabla puede no existir mientras la prueba está en rojo (TDD).
            pass
        ejecutar(
            """DELETE FROM detalle_pedido WHERE pedido_id IN (
                SELECT p.pedido_id FROM pedido p
                JOIN cliente c ON c.cliente_id = p.cliente_id
                WHERE c.telefono = ANY(%s))""",
            (TELS_F312,),
        )
        ejecutar(
            """DELETE FROM pedido WHERE cliente_id IN (
                SELECT cliente_id FROM cliente WHERE telefono = ANY(%s))""",
            (TELS_F312,),
        )
        ejecutar(
            "DELETE FROM reserva WHERE cliente_id IN "
            "(SELECT cliente_id FROM cliente WHERE telefono = ANY(%s))",
            (TELS_F312,),
        )
        ejecutar("DELETE FROM cliente WHERE telefono = ANY(%s)", (TELS_F312,))


def _fecha_futura(dias=2):
    return hoy() + timedelta(days=dias)


def _elegir_hora_con_cupo(fecha, personas=2):
    from app.servicios import reservas as servicio_reservas

    for franja in servicio_reservas.carga_dia(fecha):
        if franja["personas_libres"] >= personas and franja["mesas_libres"] >= 1:
            return franja["franja_inicio"].strftime("%H:%M")
    raise AssertionError(f"No hay cupo de prueba para {fecha}")


def _datos_reserva(fecha, hora, telefono):
    return {
        "nombre": "Cliente F312",
        "telefono": telefono,
        "correo": "",
        "fecha": fecha.isoformat() if hasattr(fecha, "isoformat") else fecha,
        "hora": hora,
        "personas": 2,
        "acepta_datos": "si",
    }


def _plato_disponible():
    plato = consultar_uno(
        "SELECT plato_id, precio, nombre FROM plato "
        "WHERE disponible = TRUE AND activo = TRUE ORDER BY plato_id LIMIT 1"
    )
    assert plato, "Las pruebas necesitan al menos un plato disponible"
    return plato


def _datos_pedido(plato_id, telefono):
    return {
        "nombre": "Cliente F312",
        "telefono": telefono,
        "correo": "",
        "acepta_datos": "si",
        "items": [{"plato_id": plato_id, "cantidad": 1}],
    }


# ---------------------------------------------------------------- reglas puras


def test_semana_calcula_lunes_y_siete_dias():
    """La vista semanal empieza el lunes y muestra exactamente 7 días."""
    from app.servicios.dias_atencion import dias_de_semana, lunes_de_semana

    domingo = date(2026, 12, 6)
    assert lunes_de_semana(domingo) == date(2026, 11, 30)
    dias = dias_de_semana(domingo)
    assert len(dias) == 7
    assert dias[0] == date(2026, 11, 30)
    assert dias[-1] == date(2026, 12, 6)


def test_cerrar_dia_avisa_cuantas_reservas_quedan_afectadas():
    """Cerrar no cancela reservas: informa cuántas hay para que el staff decida."""
    from app.servicios.dias_atencion import cerrar_dia

    falso = FalsoDiaCerradoDAO(reservas_activas=3)
    resultado = cerrar_dia(
        date(2026, 12, 7),
        motivo="Mantenimiento",
        personal_id=7,
        dao=falso,
    )

    assert resultado["reservas_activas"] == 3
    assert date(2026, 12, 7) in falso.cerrados
    assert falso.ultimo_motivo == "Mantenimiento"
    assert falso.ultimo_creado_por == 7


# ---------------------------------------------------------------- reservas web


def test_reserva_web_rechaza_dia_cerrado(app, limpiar_f312):
    """Una fecha cerrada no se puede reservar por la web, aunque haya cupo."""
    from app.servicios import reservas as servicio_reservas

    fecha = _fecha_futura(2)
    with app.app_context():
        hora = _elegir_hora_con_cupo(fecha)
        ejecutar(
            "INSERT INTO dia_cerrado (fecha, motivo) VALUES (%s, %s)",
            (fecha, "Cerrado por prueba"),
        )
        with pytest.raises(ValueError, match="no atiende"):
            servicio_reservas.crear_reserva_web(
                _datos_reserva(fecha, hora, TELS_F312[0]),
                ahora=ahora_local(),
            )


def test_reserva_web_permite_el_siguiente_dia_abierto(app, limpiar_f312):
    """Si mañana está cerrado, hoy sí se puede reservar para pasado mañana (abierto)."""
    from app.servicios import reservas as servicio_reservas

    lunes = _fecha_futura(1)
    martes = lunes + timedelta(days=1)
    with app.app_context():
        hora = _elegir_hora_con_cupo(martes)
        ejecutar("INSERT INTO dia_cerrado (fecha) VALUES (%s)", (lunes,))
        reserva = servicio_reservas.crear_reserva_web(
            _datos_reserva(martes, hora, TELS_F312[1]),
            ahora=ahora_local(),
        )
        assert reserva["estado"] == "pendiente"
        assert reserva["fecha"] == martes


def test_reabrir_dia_vuelve_a_permitir_reservas(app, limpiar_f312):
    """Al quitar la fecha de dia_cerrado, la web vuelve a aceptar ese día."""
    from app.servicios import dias_atencion as servicio_dias
    from app.servicios import reservas as servicio_reservas

    fecha = _fecha_futura(2)
    with app.app_context():
        hora = _elegir_hora_con_cupo(fecha)
        servicio_dias.cerrar_dia(fecha, motivo="Prueba")
        servicio_dias.abrir_dia(fecha)
        reserva = servicio_reservas.crear_reserva_web(
            _datos_reserva(fecha, hora, TELS_F312[2]),
            ahora=ahora_local(),
        )
        assert reserva["estado"] == "pendiente"


# ---------------------------------------------------------------- pedidos web


def test_pedido_web_rechaza_hoy_cerrado(app, limpiar_f312):
    """Si hoy está cerrado, no se pueden hacer pedidos de recojo por la web."""
    from app.servicios import pedidos as servicio_pedidos

    with app.app_context():
        ejecutar("INSERT INTO dia_cerrado (fecha) VALUES (%s)", (hoy(),))
        plato = _plato_disponible()
        with pytest.raises(ValueError, match="no atend"):
            servicio_pedidos.crear_pedido_recojo_web(
                _datos_pedido(plato["plato_id"], TELS_F312[3]),
                ahora=ahora_local(),
            )


# ---------------------------------------------------------------- páginas públicas


def test_reservar_muestra_dia_cerrado_y_deshabilita(cliente, app, limpiar_f312):
    """La fecha cerrada se muestra como 'Cerrado' y el botón no permite enviar."""
    fecha = _fecha_futura(2)
    with app.app_context():
        ejecutar("INSERT INTO dia_cerrado (fecha) VALUES (%s)", (fecha,))

    html = cliente.get(f"/reservar?fecha={fecha.isoformat()}").get_data(as_text=True)
    assert "Cerrado" in html
    assert "disabled aria-disabled" in html


def test_pedir_avisa_hoy_no_atendemos(cliente, app, limpiar_f312):
    """Si hoy está cerrado, /pedir lo dice y deshabilita el envío."""
    with app.app_context():
        ejecutar("INSERT INTO dia_cerrado (fecha) VALUES (%s)", (hoy(),))

    html = cliente.get("/pedir").get_data(as_text=True)
    assert "Hoy no atendemos" in html
    assert "disabled aria-disabled" in html


# ---------------------------------------------------------------- panel admin


def test_admin_cierra_y_reabre_un_dia(cliente, app, usuario_prueba, limpiar_f312):
    """El interruptor del panel admin crea y elimina la fila de dia_cerrado."""
    fecha = _fecha_futura(4)
    cliente.post(
        "/auth/login",
        data={"correo": "admin_test@quero.pe", "password": "clave123"},
    )

    respuesta = cliente.post(
        "/admin/dias-atencion",
        data={"fecha": fecha.isoformat(), "cerrado": "1", "motivo": "Feriado"},
        follow_redirects=True,
    )
    assert respuesta.status_code == 200
    assert "cerrado" in respuesta.get_data(as_text=True).lower()
    with app.app_context():
        fila = consultar_uno(
            "SELECT motivo FROM dia_cerrado WHERE fecha = %s", (fecha,)
        )
        assert fila and fila["motivo"] == "Feriado"

    respuesta = cliente.post(
        "/admin/dias-atencion",
        data={"fecha": fecha.isoformat(), "cerrado": "0"},
        follow_redirects=True,
    )
    assert respuesta.status_code == 200
    with app.app_context():
        assert consultar_uno(
            "SELECT 1 FROM dia_cerrado WHERE fecha = %s", (fecha,)
        ) is None


def test_admin_muestra_semana_y_aviso_de_reservas_afectadas(
    cliente, app, usuario_prueba, limpiar_f312
):
    """La vista semanal muestra los 7 días y el conteo de reservas afectadas."""
    fecha = _fecha_futura(2)
    with app.app_context():
        ejecutar(
            "INSERT INTO cliente (nombre, telefono, acepta_datos) "
            "VALUES ('Afectado F312', %s, TRUE)",
            (TELS_F312[4],),
        )
        fila_cliente = consultar_uno(
            "SELECT cliente_id FROM cliente WHERE telefono = %s", (TELS_F312[4],)
        )
        ejecutar(
            "INSERT INTO reserva (codigo, cliente_id, fecha, hora, cantidad_personas, estado, canal) "
            "VALUES ('QF312-AFECT', %s, %s, %s, 2, 'confirmada', 'staff')",
            (fila_cliente["cliente_id"], fecha, time(13, 0)),
        )
        ejecutar("INSERT INTO dia_cerrado (fecha) VALUES (%s)", (fecha,))

    cliente.post(
        "/auth/login",
        data={"correo": "admin_test@quero.pe", "password": "clave123"},
    )
    html = cliente.get(f"/admin/dias-atencion?semana={fecha.isoformat()}").get_data(as_text=True)
    assert "Días de atención" in html
    assert fecha.strftime("%d/%m/%Y") in html
    assert "reserva" in html.lower()
