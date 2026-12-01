"""Rutas del módulo de pedidos para el staff.
Las páginas (cola, cocina, detalle, ticket) piden sus datos a /api/v1/pedidos/... con fetch
cada ~10 s; las acciones van por la API JSON. Toda la lógica vive en app/servicios/pedidos.py.
"""
from flask import Blueprint, render_template, request, redirect, url_for, flash, Response
from flask import current_app
from app.auth.decoradores import requiere_rol
from app.auth.usuario import obtener_usuario_actual
from app.servicios import pedidos as servicio_pedidos
from app.utils import generar_qr_data_url

pedidos_bp = Blueprint("pedidos", __name__, url_prefix="/staff")


@pedidos_bp.route("/pedidos")
@requiere_rol("admin", "empleado")
def cola():
    """Cola del staff: Pendientes · Por cobrar · En cocina · Listos (fetch cada ~10 s)."""
    return render_template("pedidos/cola.html")


@pedidos_bp.route("/cocina")
@pedidos_bp.route("/pedidos/cocina")
@requiere_rol("admin", "empleado")
def cocina():
    """Tablero kanban de cocina con temporizador y pantalla siempre encendida."""
    config = servicio_pedidos.obtener_config()
    return render_template("pedidos/cocina.html", umbral_min=config["umbral_preparacion_min"])


@pedidos_bp.route("/pedidos/nuevo")
@requiere_rol("admin", "empleado")
def nuevo():
    """Nuevo pedido en local: búsqueda por nombre, categoría o número de plato."""
    return render_template("pedidos/nuevo.html")


@pedidos_bp.route("/pedido/<int:pedido_id>")
@requiere_rol("admin", "empleado")
def detalle(pedido_id):
    """Detalle del pedido (a donde apunta el QR del ticket) con botones según el estado."""
    pedido = servicio_pedidos.obtener_pedido_detalle(pedido_id)
    if not pedido:
        return render_template("errores/404.html"), 404
    config = servicio_pedidos.obtener_config()
    return render_template("pedidos/detalle.html", pedido=pedido, config=config)


@pedidos_bp.route("/pedido/<int:pedido_id>/ticket")
@requiere_rol("admin", "empleado")
def ticket(pedido_id):
    """Ticket de pedido imprimible con QR hacia el detalle."""
    pedido = servicio_pedidos.obtener_pedido_detalle(pedido_id)
    if not pedido:
        return render_template("errores/404.html"), 404
    base_url = current_app.config.get("BASE_URL") or "http://localhost:5000"
    url_detalle = f"{base_url}/staff/pedido/{pedido_id}"
    return render_template("pedidos/ticket.html", pedido=pedido, qr=generar_qr_data_url(url_detalle))


@pedidos_bp.route("/imprimir/prueba")
@requiere_rol("admin", "empleado")
def imprimir_prueba():
    """Ticket de prueba para calibrar la tiquetera (80 mm o 58 mm)."""
    return render_template("pedidos/imprimir_prueba.html")


@pedidos_bp.route("/comprobante/<int:comprobante_id>")
@requiere_rol("admin", "empleado")
def ver_comprobante(comprobante_id):
    """Entrega la imagen del comprobante almacenada en BYTEA en la BD (Fase 3.7).
    Cabeceras para evitar almacenamiento en cachés públicas.
    """
    comprobante = servicio_pedidos.obtener_comprobante(comprobante_id)
    if not comprobante:
        return render_template("errores/404.html"), 404

    resp = Response(bytes(comprobante["contenido"]), mimetype=comprobante["tipo_mime"])
    resp.headers["Cache-Control"] = "private, no-cache, no-store, must-revalidate"
    resp.headers["Pragma"] = "no-cache"
    return resp


@pedidos_bp.route("/pedido/<int:pedido_id>/confirmar-comprobante", methods=["POST"])
@requiere_rol("admin", "empleado")
def confirmar_comprobante(pedido_id):
    """Confirma el pago del saldo por Yape con un solo clic, aprueba el comprobante y envía a cocina (Fase 3.7)."""
    comprobante_id = request.form.get("comprobante_id")
    if comprobante_id:
        try:
            comprobante_id = int(comprobante_id)
        except (ValueError, TypeError):
            comprobante_id = None

    usuario = obtener_usuario_actual()
    try:
        servicio_pedidos.confirmar_pago_comprobante(pedido_id, comprobante_id, usuario.personal_id, medio="yape")
        flash("Pago confirmado correctamente. El pedido pasó a cocina.", "success")
    except ValueError as e:
        flash(str(e), "danger")
    except Exception:
        flash("Ocurrió un error al confirmar el comprobante.", "danger")

    return redirect(url_for("pedidos.detalle", pedido_id=pedido_id))


@pedidos_bp.route("/pedido/<int:pedido_id>/cobrar-efectivo", methods=["POST"])
@requiere_rol("admin", "empleado")
def cobrar_efectivo(pedido_id):
    """Registra el cobro completo en efectivo y pasa el pedido a cocina (Fase 3.7)."""
    usuario = obtener_usuario_actual()
    try:
        servicio_pedidos.cobrar_efectivo_completo(pedido_id, usuario.personal_id)
        flash("Cobro en efectivo registrado correctamente. El pedido pasó a cocina.", "success")
    except ValueError as e:
        flash(str(e), "danger")
    except Exception:
        flash("Ocurrió un error al registrar el cobro en efectivo.", "danger")

    return redirect(url_for("pedidos.detalle", pedido_id=pedido_id))


@pedidos_bp.route("/comprobante/<int:comprobante_id>/rechazar", methods=["POST"])
@requiere_rol("admin", "empleado")
def rechazar_comprobante(comprobante_id):
    """Rechaza un comprobante (motivo opcional) para que el cliente pueda subir otro (Fase 3.7)."""
    motivo = request.form.get("motivo")
    pedido_id = request.form.get("pedido_id")
    usuario = obtener_usuario_actual()

    try:
        res = servicio_pedidos.rechazar_comprobante(comprobante_id, motivo, usuario.personal_id)
        flash("Comprobante rechazado. El cliente puede subir otro comprobante.", "warning")
        pid = pedido_id or (res.get("pedido_id") if res else None)
    except ValueError as e:
        flash(str(e), "danger")
        pid = pedido_id
    except Exception:
        flash("Ocurrió un error al rechazar el comprobante.", "danger")
        pid = pedido_id

    if pid:
        return redirect(url_for("pedidos.detalle", pedido_id=pid))
    return redirect(url_for("pedidos.cola"))
