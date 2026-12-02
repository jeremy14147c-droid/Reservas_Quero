"""Pruebas de la regla: con el local cerrado, la web no acepta reservas ni pedidos.

El staff sí puede seguir operando (crea reservas y pedidos locales desde su panel);
lo que se bloquea es el canal web del cliente.
"""
import json

from app.db import consultar_uno, ejecutar


def _con_config_cerrada(app):
    """Cierra el local y lo restaura al salir, aunque la prueba falle."""
    with app.app_context():
        original = consultar_uno("SELECT abierto FROM config_local WHERE config_id = 1")["abierto"]
        ejecutar("UPDATE config_local SET abierto = FALSE WHERE config_id = 1")

    class Contexto:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            with app.app_context():
                ejecutar(
                    "UPDATE config_local SET abierto = %s WHERE config_id = 1",
                    (original,),
                )
            return False

    return Contexto()


def test_local_cerrado_bloquea_reservas_y_pedidos_web(cliente, app):
    """Con el interruptor 'Local abierto' apagado, la web no acepta reservas ni pedidos."""
    with _con_config_cerrada(app):
        # La página avisa y no deja enviar.
        html_reservar = cliente.get("/reservar").get_data(as_text=True)
        assert "No se pueden enviar reservas por la web" in html_reservar
        html_pedir = cliente.get("/pedir").get_data(as_text=True)
        assert "No se pueden enviar pedidos por la web" in html_pedir

        # Aunque se fuerce el POST, el servidor lo rechaza.
        resp_reserva = cliente.post("/reservar", data={
            "nombre": "Cliente Cerrado",
            "telefono": "986111222",
            "fecha": "2026-12-20",
            "hora": "13:00",
            "personas": "2",
            "acepta_datos": "si",
            "pagina_web": "",
        }, follow_redirects=True)
        assert "El local está cerrado" in resp_reserva.get_data(as_text=True)

        resp_pedido = cliente.post("/pedir", data={
            "nombre": "Cliente Cerrado",
            "telefono": "986111222",
            "acepta_datos": "si",
            "items": json.dumps([]),
            "pagina_web": "",
        }, follow_redirects=True)
        assert "El local está cerrado" in resp_pedido.get_data(as_text=True)

    with app.app_context():
        assert consultar_uno(
            "SELECT 1 AS existe FROM cliente WHERE telefono = '986111222'"
        ) is None
