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
    html = r.get_data(as_text=True)
    assert r.status_code == 200
    assert "Sin reserva ahora" in html
    # Fase 3.11: un solo + y un solo − con pulsación larga (ya no +1/+2/+4).
    assert 'id="btn-sin-reserva-mas"' in html
    assert 'id="btn-sin-reserva-menos"' in html
    assert "+4" not in html


def test_service_worker_se_sirve_desde_la_raiz(cliente):
    """Registrado en /sw.js su alcance es toda la app (PWA instalable)."""
    r = cliente.get("/sw.js")
    assert r.status_code == 200
    assert r.headers["Service-Worker-Allowed"] == "/"
    assert "javascript" in r.headers["Content-Type"]


def _formulario_config(config):
    """Arma el formulario completo del admin a partir de la configuracion actual."""
    def hora(valor):
        return valor.strftime("%H:%M") if hasattr(valor, "strftime") else (valor or "")

    return {
        "nombre_local": config["nombre_local"],
        "aforo_personas": config["aforo_personas"],
        "total_mesas": config["total_mesas"],
        "personas_por_mesa": config["personas_por_mesa"],
        "duracion_1_3_min": config["duracion_1_3_min"],
        "duracion_4_7_min": config["duracion_4_7_min"],
        "duracion_8_mas_min": config["duracion_8_mas_min"],
        "franja_min": config["franja_min"],
        "tolerancia_min": config["tolerancia_min"],
        "umbral_preparacion_min": config["umbral_preparacion_min"],
        "max_reservas_web_por_telefono": config["max_reservas_web_por_telefono"],
        "max_personas_reserva": config["max_personas_reserva"],
        "max_platos_pedido": config.get("max_platos_pedido", 20),
        "umbral_alerta_pct": config["umbral_alerta_pct"],
        "hora_apertura": hora(config["hora_apertura"]),
        "hora_cierre": hora(config["hora_cierre"]),
        "dias_max_anticipacion": config["dias_max_anticipacion"],
        "anticipacion_min_min": config["anticipacion_min_min"],
        "porcentaje_reservable": config["porcentaje_reservable"] if config["porcentaje_reservable"] is not None else "",
        "abierto": "1" if config["abierto"] else "",
        "whatsapp_numero": config["whatsapp_numero"] or "",
        "direccion": config["direccion"] or "",
        "maps_url": config["maps_url"] or "",
        "instagram_url": config["instagram_url"] or "",
        "facebook_url": config["facebook_url"] or "",
        "eslogan": config["eslogan"] or "",
        "yape_numero": config["yape_numero"] or "",
        "yape_titular": config["yape_titular"] or "",
        "mensaje_pago": config["mensaje_pago"] or "",
    }


def test_admin_guarda_max_personas_y_anticipacion(app, cliente, usuario_prueba):
    """Regresion: el formulario de configuracion debe guardar max_personas_reserva
    y anticipacion_min_min (antes se enviaban al servicio y volvian a sus valores)."""
    from app.servicios import configuracion as servicio_config

    with app.app_context():
        original = servicio_config.obtener_config_local()
    formulario = _formulario_config(original)
    formulario["max_personas_reserva"] = 8
    formulario["anticipacion_min_min"] = 3

    _login(cliente)
    try:
        r = cliente.post("/admin/config", data=formulario, follow_redirects=True)
        assert r.status_code == 200
        assert "actualizada correctamente" in r.get_data(as_text=True)
        with app.app_context():
            guardada = servicio_config.obtener_config_local()
        assert guardada["max_personas_reserva"] == 8
        assert guardada["anticipacion_min_min"] == 3
    finally:
        # Dejar la configuracion como estaba: otras pruebas asumen 15 y 30.
        cliente.post("/admin/config", data=_formulario_config(original), follow_redirects=True)

