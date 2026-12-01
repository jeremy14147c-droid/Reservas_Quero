"""Pruebas de la Fase 3.9: tope de personas web, rechazo sin motivo y 'Rechazar todas'."""
from datetime import timedelta
import pytest

from app.db import consultar_uno, ejecutar
from app.servicios import reservas as servicio_reservas

TEL = "988666901"


@pytest.fixture
def limpiar_f39(app):
    yield
    with app.app_context():
        ejecutar(
            "DELETE FROM reserva WHERE cliente_id IN (SELECT cliente_id FROM cliente WHERE telefono = %s)",
            (TEL,),
        )
        ejecutar("DELETE FROM cliente WHERE telefono = %s", (TEL,), commit=True)


def _datos(fecha, hora, personas):
    return {
        "nombre": "Cliente F39",
        "telefono": TEL,
        "fecha": fecha.isoformat(),
        "hora": hora,
        "personas": personas,
        "acepta_datos": "si",
    }


def test_web_acepta_15_y_rechaza_16(app, limpiar_f39):
    with app.app_context():
        config = servicio_reservas.obtener_config()
        assert config["max_personas_reserva"] == 15
        fecha = servicio_reservas.hoy() + timedelta(days=1)
        franjas = [f["franja_inicio"].strftime("%H:%M") for f in servicio_reservas.carga_dia(fecha)]

        ok = servicio_reservas.crear_reserva_web(_datos(fecha, franjas[0], 15))
        assert ok["cantidad_personas"] == 15

        with pytest.raises(ValueError, match="WhatsApp"):
            servicio_reservas.crear_reserva_web(_datos(fecha, franjas[1], 16))


def test_staff_puede_crear_20_personas(app, usuario_prueba, limpiar_f39):
    with app.app_context():
        admin = consultar_uno("SELECT personal_id FROM personal WHERE correo = 'admin_test@quero.pe'")
        fecha = servicio_reservas.hoy() + timedelta(days=1)
        franja = servicio_reservas.carga_dia(fecha)[0]["franja_inicio"].strftime("%H:%M")
        res = servicio_reservas.crear_reserva_staff(
            {"nombre": "Grupo Grande", "telefono": TEL, "fecha": fecha.isoformat(),
             "hora": franja, "personas": 20},
            personal_id=admin["personal_id"],
        )
        assert res["cantidad_personas"] == 20


def test_rechazar_pendientes_reservas_solo_pendientes(app, usuario_prueba, limpiar_f39):
    with app.app_context():
        fecha = servicio_reservas.hoy() + timedelta(days=1)
        franjas = [f["franja_inicio"].strftime("%H:%M") for f in servicio_reservas.carga_dia(fecha)]
        for i in range(2):
            servicio_reservas.crear_reserva_web(_datos(fecha, franjas[i], 2))
        confirmada = servicio_reservas.crear_reserva_staff(
            {"nombre": "Confirmada F39", "telefono": TEL, "fecha": fecha.isoformat(),
             "hora": franjas[2], "personas": 2},
            personal_id=consultar_uno("SELECT personal_id FROM personal WHERE correo = 'admin_test@quero.pe'")["personal_id"],
        )

        cantidad = servicio_reservas.rechazar_pendientes_del_dia(fecha, "sin atención")
        assert cantidad == 2
        assert consultar_uno("SELECT estado FROM reserva WHERE reserva_id = %s", (confirmada["reserva_id"],))["estado"] == "confirmada"
        pendientes = consultar_uno("SELECT count(*) AS n FROM reserva WHERE fecha = %s AND estado = 'pendiente'", (fecha,))
        assert pendientes["n"] == 0


def test_api_rechazar_pendientes_exige_sesion(cliente):
    resp = cliente.post("/api/v1/reservas/rechazar-pendientes", json={"fecha": "2026-12-02"})
    assert resp.status_code == 401
    resp2 = cliente.post("/api/v1/pedidos/rechazar-pendientes", json={})
    assert resp2.status_code == 401


def test_api_rechazar_pendientes_devuelve_conteo(cliente, usuario_prueba, limpiar_f39, app):
    with app.app_context():
        fecha = servicio_reservas.hoy() + timedelta(days=1)
        franjas = [f["franja_inicio"].strftime("%H:%M") for f in servicio_reservas.carga_dia(fecha)]
        servicio_reservas.crear_reserva_web(_datos(fecha, franjas[0], 2))

    cliente.post("/auth/login", data={"correo": "admin_test@quero.pe", "password": "clave123"})
    resp = cliente.post("/api/v1/reservas/rechazar-pendientes", json={"fecha": fecha.isoformat()})
    assert resp.status_code == 200
    assert resp.get_json()["datos"]["rechazadas"] == 1
