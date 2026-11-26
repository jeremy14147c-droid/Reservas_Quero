"""Pruebas de integración para la Fase 3.7: Pago con comprobante del cliente y un solo botón.
TDD:
1. Cliente sube comprobante a su pedido aceptado.
2. Validación de pertenencia al token y estado.
3. Ruta /staff/comprobante/<id> protegida por sesión staff con cabeceras anti-caché.
4. "Confirmar pago y enviar a cocina": un solo clic registra pago por saldo y mueve a en_preparacion.
5. "Cobrar en efectivo": registra cobro y pasa a cocina.
6. "Rechazar comprobante": pide motivo y permite que el cliente suba otro.
7. Comando manage.py limpiar-comprobantes.
"""
import io
import pytest
from PIL import Image
from app.db import consultar_uno, ejecutar, ejecutar_retornando


def _crear_imagen_bytes(tamano=(400, 300), formato="JPEG"):
    """Crea bytes de una imagen válida para pruebas."""
    buf = io.BytesIO()
    img = Image.new("RGB", tamano, color=(0, 200, 100))
    img.save(buf, format=formato)
    buf.seek(0)
    return buf


@pytest.fixture
def pedido_aceptado_recojo(app):
    """Crea un pedido de recojo en estado 'aceptado' con saldo pendiente."""
    with app.app_context():
        # Crear cliente y plato
        c = ejecutar_retornando(
            "INSERT INTO cliente (nombre, telefono, acepta_datos) VALUES ('Cliente Pago 3.7', '999111222', TRUE) RETURNING cliente_id"
        )
        plato = consultar_uno("SELECT plato_id, precio FROM plato WHERE disponible = TRUE AND activo = TRUE LIMIT 1")

        p = ejecutar_retornando(
            """
            INSERT INTO pedido (cliente_id, tipo, canal, estado, aceptado_en)
            VALUES (%s, 'recojo', 'web', 'aceptado', now())
            RETURNING pedido_id, token
            """,
            (c["cliente_id"],)
        )
        ejecutar(
            "INSERT INTO detalle_pedido (pedido_id, plato_id, cantidad, precio_venta) VALUES (%s, %s, 2, %s)",
            (p["pedido_id"], plato["plato_id"], plato["precio"]),
            commit=True
        )

        yield p

        ejecutar("DELETE FROM comprobante_pago WHERE pedido_id = %s", (p["pedido_id"],))
        ejecutar("DELETE FROM pago WHERE pedido_id = %s", (p["pedido_id"],))
        ejecutar("DELETE FROM detalle_pedido WHERE pedido_id = %s", (p["pedido_id"],))
        ejecutar("DELETE FROM pedido WHERE pedido_id = %s", (p["pedido_id"],))
        ejecutar("DELETE FROM cliente WHERE cliente_id = %s", (c["cliente_id"],), commit=True)


def test_cliente_puede_adjuntar_comprobante(cliente, pedido_aceptado_recojo, app):
    """Un cliente con su token válido puede adjuntar una captura de Yape a su pedido aceptado."""
    token = pedido_aceptado_recojo["token"]
    pid = pedido_aceptado_recojo["pedido_id"]

    img_file = _crear_imagen_bytes()
    data = {
        "comprobante": (img_file, "captura_yape.jpg"),
        "pagina_web": ""  # honeypot
    }

    resp = cliente.post(f"/pedido/{token}/comprobante", data=data, content_type="multipart/form-data", follow_redirects=True)
    assert resp.status_code == 200
    assert "comprobante recibido" in resp.data.decode("utf-8").lower() or "verificando" in resp.data.decode("utf-8").lower()

    # Comprobar en base de datos
    with app.app_context():
        comp = consultar_uno("SELECT comprobante_id, estado, tipo_mime FROM comprobante_pago WHERE pedido_id = %s", (pid,))
    assert comp is not None
    assert comp["estado"] == "pendiente"
    assert comp["tipo_mime"] == "image/jpeg"


def test_no_puede_adjuntar_comprobante_a_pedido_ajeno_o_invalido(cliente):
    """Un token inexistente debe dar error 404."""
    img_file = _crear_imagen_bytes()
    data = {"comprobante": (img_file, "captura.jpg")}
    resp = cliente.post("/pedido/00000000-0000-0000-0000-000000000000/comprobante", data=data, content_type="multipart/form-data")
    assert resp.status_code in (404, 400)


def test_staff_puede_ver_comprobante_con_sesion(cliente, pedido_aceptado_recojo, usuario_prueba, app):
    """La ruta /staff/comprobante/<id> entrega la imagen con sesión staff y exige login para extraños."""
    pid = pedido_aceptado_recojo["pedido_id"]

    # Insertar comprobante directo
    with app.app_context():
        comp = ejecutar_retornando(
            "INSERT INTO comprobante_pago (pedido_id, contenido, tipo_mime, bytes) VALUES (%s, %s, 'image/jpeg', 10) RETURNING comprobante_id",
            (pid, b"fake_bytes")
        )
    cid = comp["comprobante_id"]

    # 1. Sin login -> redirige a /auth/login
    resp_anon = cliente.get(f"/staff/comprobante/{cid}")
    assert resp_anon.status_code == 302
    assert "/auth/login" in resp_anon.headers["Location"]

    # 2. Con login staff -> responde 200 con imagen y cabecera anti-caché
    cliente.post("/auth/login", data={"correo": "admin_test@quero.pe", "password": "clave123"})
    resp_staff = cliente.get(f"/staff/comprobante/{cid}")
    assert resp_staff.status_code == 200
    assert resp_staff.headers["Content-Type"] == "image/jpeg"
    assert "no-cache" in resp_staff.headers.get("Cache-Control", "")


def test_confirmar_pago_un_clic_y_enviar_a_cocina(cliente, pedido_aceptado_recojo, usuario_prueba, app):
    """El botón 'Confirmar pago y enviar a cocina' registra el pago total, aprueba comprobante y pasa a en_preparacion."""
    pid = pedido_aceptado_recojo["pedido_id"]

    with app.app_context():
        comp = ejecutar_retornando(
            "INSERT INTO comprobante_pago (pedido_id, contenido, tipo_mime, bytes) VALUES (%s, %s, 'image/jpeg', 10) RETURNING comprobante_id",
            (pid, b"bytes_yape")
        )
    cid = comp["comprobante_id"]

    cliente.post("/auth/login", data={"correo": "admin_test@quero.pe", "password": "clave123"})

    resp = cliente.post(f"/staff/pedido/{pid}/confirmar-comprobante", data={"comprobante_id": cid}, follow_redirects=True)
    assert resp.status_code == 200

    with app.app_context():
        p_act = consultar_uno("SELECT estado FROM pedido WHERE pedido_id = %s", (pid,))
        comp_act = consultar_uno("SELECT estado, revisado_por FROM comprobante_pago WHERE comprobante_id = %s", (cid,))
        pagos = consultar_uno("SELECT count(*)::INT as n, sum(monto) as total FROM pago WHERE pedido_id = %s", (pid,))

    assert p_act["estado"] == "en_preparacion"
    assert comp_act["estado"] == "aprobado"
    assert pagos["n"] == 1


def test_rechazar_comprobante_pide_motivo_y_pedido_sigue_aceptado(cliente, pedido_aceptado_recojo, usuario_prueba, app):
    """Rechazar comprobante marca estado 'rechazado' con su motivo; el pedido continúa en 'aceptado'."""
    pid = pedido_aceptado_recojo["pedido_id"]

    with app.app_context():
        comp = ejecutar_retornando(
            "INSERT INTO comprobante_pago (pedido_id, contenido, tipo_mime, bytes) VALUES (%s, %s, 'image/jpeg', 10) RETURNING comprobante_id",
            (pid, b"bytes_yape")
        )
    cid = comp["comprobante_id"]

    cliente.post("/auth/login", data={"correo": "admin_test@quero.pe", "password": "clave123"})

    resp = cliente.post(
        f"/staff/comprobante/{cid}/rechazar",
        data={"motivo": "Monto incompleto o captura borrosa"},
        follow_redirects=True
    )
    assert resp.status_code == 200

    with app.app_context():
        comp_act = consultar_uno("SELECT estado, motivo_rechazo FROM comprobante_pago WHERE comprobante_id = %s", (cid,))
        p_act = consultar_uno("SELECT estado FROM pedido WHERE pedido_id = %s", (pid,))

    assert comp_act["estado"] == "rechazado"
    assert comp_act["motivo_rechazo"] == "Monto incompleto o captura borrosa"
    assert p_act["estado"] == "aceptado"  # No cambió
