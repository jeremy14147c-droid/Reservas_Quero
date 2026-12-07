"""Pruebas de la Fase 3.12: días de atención (abrir y cerrar días).

Regla nueva (06/12/2026): por defecto todos los días están CERRADOS.
La administradora abre explícitamente los días en que el local atenderá.
Sin fila en `dia_abierto` = cerrado.

Cubre:
- La vista semanal calcula lunes a domingo y navega entre semanas.
- Abrir un día guarda la fecha y el autor.
- Cerrar un día avisa cuántas reservas activas quedan afectadas.
- La web no permite reservar ni pedir para un día cerrado.
- Un día abierto sí permite reservar; al cerrarlo se bloquea otra vez.
- El panel admin muestra la semana y permite abrir/cerrar con un interruptor.
"""
from datetime import date, datetime, time, timedelta

import pytest

from app.db import consultar_uno, ejecutar
from app.utils import ahora_local, hoy


TELS_F312 = ["977312001", "977312002", "977312003", "977312004", "977312005"]


class FalsoDiaAbiertoDAO:
    """DAO en memoria para probar reglas sin base de datos."""

    def __init__(self, abiertos=None, reservas_activas=0):
        self.abiertos = set(abiertos or [])
        self.reservas_activas = reservas_activas
        self.ultimo_motivo = None
        self.ultimo_creado_por = None

    def esta_abierto(self, fecha):
        return fecha in self.abiertos

    def listar_entre(self, desde, hasta):
        return [
            {"fecha": f, "motivo": None}
            for f in sorted(self.abiertos)
            if desde <= f <= hasta
        ]

    def abrir(self, fecha, motivo=None, creado_por=None):
        self.abiertos.add(fecha)
        self.ultimo_motivo = motivo
        self.ultimo_creado_por = creado_por

    def cerrar(self, fecha):
        self.abiertos.discard(fecha)

    def contar_reservas_activas(self, fecha):
        return self.reservas_activas if fecha not in self.abiertos else 0


@pytest.fixture
def limpiar_f312(app):
    """Borra los días abiertos y las reservas/pedidos creados por estas pruebas."""
    yield
    with app.app_context():
        existe = consultar_uno("SELECT to_regclass('public.dia_abierto') AS tabla")
        if existe and existe["tabla"]:
            ejecutar(
                "DELETE FROM dia_abierto WHERE fecha BETWEEN %s AND %s",
                (hoy() - timedelta(days=2), hoy() + timedelta(days=15)),
            )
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


def test_abrir_dia_guarda_fecha_motivo_y_autor():
    """Abrir un día crea su registro explícito de atención."""
    from app.servicios.dias_atencion import abrir_dia

    falso = FalsoDiaAbiertoDAO()
    resultado = abrir_dia(
        date(2026, 12, 7),
        motivo="Atención normal",
        personal_id=7,
        dao=falso,
    )

    assert resultado["fecha"] == date(2026, 12, 7)
    assert date(2026, 12, 7) in falso.abiertos
    assert falso.ultimo_motivo == "Atención normal"
    assert falso.ultimo_creado_por == 7


def test_cerrar_dia_avisa_cuantas_reservas_quedan_afectadas():
    """Cerrar no cancela reservas: informa cuántas hay para que el staff decida."""
    from app.servicios.dias_atencion import cerrar_dia

    falso = FalsoDiaAbiertoDAO(
        abiertos=[date(2026, 12, 7)],
        reservas_activas=3,
    )
    resultado = cerrar_dia(date(2026, 12, 7), dao=falso)

    assert resultado["reservas_activas"] == 3
    assert date(2026, 12, 7) not in falso.abiertos


# ---------------------------------------------------------------- reservas web


def test_reserva_web_rechaza_dia_cerrado(app, limpiar_f312):
    """Sin fila en dia_abierto, el día está cerrado y la web no reserva."""
    from app.servicios import reservas as servicio_reservas

    fecha = _fecha_futura(2)
    with app.app_context():
        ejecutar("DELETE FROM dia_abierto WHERE fecha = %s", (fecha,))
        hora = _elegir_hora_con_cupo(fecha)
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
        ejecutar("DELETE FROM dia_abierto WHERE fecha IN (%s, %s)", (lunes, martes))
        hora = _elegir_hora_con_cupo(martes)
        ejecutar("INSERT INTO dia_abierto (fecha) VALUES (%s)", (martes,))
        reserva = servicio_reservas.crear_reserva_web(
            _datos_reserva(martes, hora, TELS_F312[1]),
            ahora=ahora_local(),
        )
        assert reserva["estado"] == "pendiente"
        assert reserva["fecha"] == martes


def test_cerrar_y_volver_a_abrir_dia_permite_reservar(app, limpiar_f312):
    """Abrir, cerrar y volver a abrir: la web respeta el último estado."""
    from app.servicios import dias_atencion as servicio_dias
    from app.servicios import reservas as servicio_reservas

    fecha = _fecha_futura(2)
    with app.app_context():
        ejecutar("DELETE FROM dia_abierto WHERE fecha = %s", (fecha,))
        hora = _elegir_hora_con_cupo(fecha)
        servicio_dias.abrir_dia(fecha, motivo="Prueba")
        servicio_dias.cerrar_dia(fecha)
        servicio_dias.abrir_dia(fecha, motivo="Reapertura")
        reserva = servicio_reservas.crear_reserva_web(
            _datos_reserva(fecha, hora, TELS_F312[2]),
            ahora=ahora_local(),
        )
        assert reserva["estado"] == "pendiente"


# ---------------------------------------------------------------- pedidos web


def test_pedido_web_rechaza_hoy_cerrado(app, limpiar_f312):
    """Si hoy no está abierto, no se pueden hacer pedidos de recojo por la web."""
    from app.servicios import pedidos as servicio_pedidos

    with app.app_context():
        ejecutar("DELETE FROM dia_abierto WHERE fecha = %s", (hoy(),))
        plato = _plato_disponible()
        with pytest.raises(ValueError, match="no atend"):
            servicio_pedidos.crear_pedido_recojo_web(
                _datos_pedido(plato["plato_id"], TELS_F312[3]),
                ahora=ahora_local(),
            )


# ---------------------------------------------------------------- páginas públicas


def test_reservar_muestra_dia_cerrado_y_deshabilita(cliente, app, limpiar_f312):
    """Por defecto el día está cerrado: se muestra 'Cerrado' y no permite enviar."""
    fecha = _fecha_futura(2)
    with app.app_context():
        ejecutar("DELETE FROM dia_abierto WHERE fecha = %s", (fecha,))

    html = cliente.get(f"/reservar?fecha={fecha.isoformat()}").get_data(as_text=True)
    assert "Cerrado" in html
    assert "disabled aria-disabled" in html


def test_pedir_avisa_hoy_no_atendemos(cliente, app, limpiar_f312):
    """Si hoy no está abierto, /pedir lo dice y deshabilita el envío."""
    with app.app_context():
        ejecutar("DELETE FROM dia_abierto WHERE fecha = %s", (hoy(),))

    html = cliente.get("/pedir").get_data(as_text=True)
    assert "Hoy no atendemos" in html
    assert "disabled aria-disabled" in html


# ---------------------------------------------------------------- panel admin


def test_admin_abre_y_cierra_un_dia(cliente, app, usuario_prueba, limpiar_f312):
    """El interruptor del panel admin crea y elimina la fila de dia_abierto."""
    fecha = _fecha_futura(4)
    with app.app_context():
        ejecutar("DELETE FROM dia_abierto WHERE fecha = %s", (fecha,))

    cliente.post(
        "/auth/login",
        data={"correo": "admin_test@quero.pe", "password": "clave123"},
    )

    respuesta = cliente.post(
        "/admin/dias-atencion",
        data={"fecha": fecha.isoformat(), "abierto": "1", "motivo": "Feriado"},
        follow_redirects=True,
    )
    assert respuesta.status_code == 200
    assert "abierto" in respuesta.get_data(as_text=True).lower()
    with app.app_context():
        fila = consultar_uno(
            "SELECT motivo FROM dia_abierto WHERE fecha = %s", (fecha,)
        )
        assert fila and fila["motivo"] == "Feriado"

    respuesta = cliente.post(
        "/admin/dias-atencion",
        data={"fecha": fecha.isoformat(), "abierto": "0"},
        follow_redirects=True,
    )
    assert respuesta.status_code == 200
    with app.app_context():
        assert consultar_uno(
            "SELECT 1 FROM dia_abierto WHERE fecha = %s", (fecha,)
        ) is None


def test_admin_muestra_semana_y_aviso_de_reservas_afectadas(
    cliente, app, usuario_prueba, limpiar_f312
):
    """La vista semanal muestra los 7 días y el conteo de reservas afectadas."""
    fecha = _fecha_futura(2)
    with app.app_context():
        ejecutar("DELETE FROM dia_abierto WHERE fecha = %s", (fecha,))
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

    cliente.post(
        "/auth/login",
        data={"correo": "admin_test@quero.pe", "password": "clave123"},
    )
    html = cliente.get(f"/admin/dias-atencion?semana={fecha.isoformat()}").get_data(as_text=True)
    assert "Días de atención" in html
    assert fecha.strftime("%d/%m/%Y") in html
    assert "1 reserva(s) activa(s)" in html
