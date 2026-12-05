"""Pruebas de la Fase 3.11: detalle rápido de pedidos en la cola del staff.

La pulsación larga y el aspecto del modal se verifican a mano en el navegador;
aquí se comprueba el HTML del modal y el contrato JSON que lo alimenta.
"""
from datetime import datetime, time
from zoneinfo import ZoneInfo

from app.db import consultar_uno, ejecutar


ZONA_LIMA = ZoneInfo("America/Lima")


def _login(cliente, correo="admin_test@quero.pe"):
    return cliente.post("/auth/login", data={"correo": correo, "password": "clave123"})


def test_cola_tiene_modal_de_detalle_rapido(cliente, usuario_prueba):
    """La cola incluye el modal para ver los platos y aceptar/rechazar sin abrir ⋮."""
    _login(cliente)
    resp = cliente.get("/staff/pedidos")
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert 'id="modal-detalle-pedido"' in html
    assert 'id="detalle-contenido"' in html
    assert "mantén presionada una tarjeta" in html


def test_api_detalle_pedido_trae_los_platos_para_el_modal(cliente, app, usuario_prueba):
    """El modal se llena con GET /api/v1/pedidos/<id>, que debe incluir las líneas."""
    from app.servicios import pedidos as servicio_pedidos

    with app.app_context():
        plato = consultar_uno(
            "SELECT plato_id FROM plato WHERE disponible = TRUE AND activo = TRUE LIMIT 1"
        )
        ultimo_antes = consultar_uno(
            "SELECT COALESCE(MAX(pedido_id), 0) AS ultimo FROM pedido"
        )["ultimo"]
        pedido = servicio_pedidos.crear_pedido_recojo_web(
            {
                "nombre": "Cliente Modal",
                "telefono": "986222333",
                "acepta_datos": "si",
                "items": [{"plato_id": plato["plato_id"], "cantidad": 2}],
            },
            ahora=datetime.combine(
                datetime.now(ZONA_LIMA).date(), time(18, 0), tzinfo=ZONA_LIMA
            ),
        )
        pid = pedido["pedido_id"]

    try:
        _login(cliente)
        resp = cliente.get(f"/api/v1/pedidos/{pid}")
        assert resp.status_code == 200
        datos = resp.get_json()["datos"]
        assert datos["pedido_id"] == pid
        assert len(datos["lineas"]) == 1
        assert datos["lineas"][0]["plato_nombre"]
        assert datos["lineas"][0]["cantidad"] == 2
    finally:
        with app.app_context():
            nuevos = consultar_uno(
                "SELECT COUNT(*) AS n FROM pedido WHERE pedido_id > %s", (ultimo_antes,)
            )["n"]
            if nuevos:
                ejecutar("DELETE FROM detalle_pedido WHERE pedido_id = %s", (pid,))
                ejecutar("DELETE FROM pedido WHERE pedido_id = %s", (pid,))
            ejecutar(
                "DELETE FROM cliente WHERE telefono = '986222333' "
                "AND NOT EXISTS (SELECT 1 FROM pedido p WHERE p.cliente_id = cliente.cliente_id)"
            )
