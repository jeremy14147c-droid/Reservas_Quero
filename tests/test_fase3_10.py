"""Pruebas de la Fase 3.10: contador de gente SIN reserva y service worker en la raíz."""
import pytest

from app.db import ejecutar


@pytest.fixture
def limpiar_sin_reserva(app):
    with app.app_context():
        ejecutar("DELETE FROM ocupacion_sin_reserva")
    yield
    with app.app_context():
        ejecutar("DELETE FROM ocupacion_sin_reserva")


def _login(cliente):
    cliente.post("/auth/login", data={"correo": "admin_test@quero.pe", "password": "clave123"})


def test_api_sumar_y_restar_personas_sin_reserva(app, cliente, usuario_prueba, limpiar_sin_reserva):
    _login(cliente)

    r = cliente.post("/api/v1/sin-reserva/sumar", json={"personas": 4})
    assert r.status_code == 200
    assert r.get_json()["datos"]["sin_reserva_ahora"] == 4

    r2 = cliente.post("/api/v1/sin-reserva/restar", json={"personas": 2})
    assert r2.status_code == 200
    assert r2.get_json()["datos"] == {"quitadas": 2, "sin_reserva_ahora": 2}

    # Quitar mas de lo que hay deja el total en 0 (nunca negativo)
    r3 = cliente.post("/api/v1/sin-reserva/restar", json={"personas": 10})
    assert r3.status_code == 200
    assert r3.get_json()["datos"]["sin_reserva_ahora"] == 0


def test_api_sin_reserva_rechaza_cantidad_invalida(cliente, usuario_prueba, limpiar_sin_reserva):
    _login(cliente)
    r = cliente.post("/api/v1/sin-reserva/sumar", json={"personas": 0})
    assert r.status_code == 400
    assert r.get_json()["ok"] is False
    assert "al menos 1" in r.get_json()["error"]["mensaje"]


def test_api_sin_reserva_exige_sesion_de_staff(cliente, limpiar_sin_reserva):
    r = cliente.post("/api/v1/sin-reserva/sumar", json={"personas": 1})
    assert r.status_code == 401
    assert r.get_json()["ok"] is False


def test_la_pizarra_incluye_el_contador(cliente, usuario_prueba, limpiar_sin_reserva):
    _login(cliente)
    r = cliente.get("/staff/reservas")
    assert r.status_code == 200
    assert "Sin reserva ahora" in r.get_data(as_text=True)


def test_service_worker_se_sirve_desde_la_raiz(cliente):
    """Registrado en /sw.js su alcance es toda la app (PWA instalable)."""
    r = cliente.get("/sw.js")
    assert r.status_code == 200
    assert r.headers["Service-Worker-Allowed"] == "/"
    assert "javascript" in r.headers["Content-Type"]
