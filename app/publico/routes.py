"""Rutas públicas para clientes (sin login).
Aquí se piden reservas y se sigue su estado; toda la lógica vive en app/servicios/.
"""
from datetime import timedelta
from flask import Blueprint, render_template, request, redirect, url_for, flash
from app.servicios import configuracion as servicio_configuracion
from app.servicios import carta as servicio_carta
from app.servicios import reservas as servicio_reservas
from app.servicios import pedidos as servicio_pedidos
from app.servicios import dias_atencion as servicio_dias
from app.servicios.marca import esta_abierto_ahora
from app.utils import hoy

publico_bp = Blueprint("publico", __name__)


def _config_basica():
    config = servicio_configuracion.obtener_config_local()
    return {
        "nombre_local": config["nombre_local"] if config else "Quero Gastrobar",
        "abierto": config["abierto"] if config else True,
    }


@publico_bp.route("/")
def inicio():
    """Página de inicio pública con información básica y accesos a reservar y pedir."""
    config = servicio_configuracion.obtener_config_local()
    nombre_local = config["nombre_local"] if config else "Quero Gastrobar"
    abierto = config["abierto"] if config else True
    return render_template("publico/index.html", nombre_local=nombre_local, abierto=abierto)


@publico_bp.route("/carta")
def carta():
    """Carta pública de platos para clientes, agrupada por categorías activas."""
    carta_datos = servicio_carta.obtener_carta_publica()
    config = servicio_configuracion.obtener_config_local()
    nombre_local = config["nombre_local"] if config else "Quero Gastrobar"
    return render_template("publico/carta.html", carta=carta_datos, nombre_local=nombre_local)


# ---------------------------------------------------------------- reservar

@publico_bp.route("/reservar", methods=["GET", "POST"])
def reservar():
    """Formulario público de reserva. La hora llena NO se puede enviar (filtro duro de cupo)
    y las validaciones se repiten en el servidor con el servicio de reservas."""
    config = _config_basica()

    # Rango de fechas permitidas: hoy .. hoy + dias_max_anticipacion
    fecha_default = servicio_reservas.hoy()
    config_local = servicio_reservas.obtener_config()
    fecha_max = fecha_default + timedelta(days=config_local["dias_max_anticipacion"])
    fechas_permitidas = []
    fecha_iter = fecha_default
    while fecha_iter <= fecha_max:
        fechas_permitidas.append(fecha_iter.isoformat())
        fecha_iter += timedelta(days=1)

    # Fase 3.12: por defecto todos los días están cerrados. Solo se puede
    # reservar en los días que la administradora abrió explícitamente.
    dias_abiertos = servicio_dias.mapa_abiertos(fecha_default, fecha_max)

    # Fecha seleccionada (por defecto, hoy). Si es inválida se revierte a hoy.
    fecha_sel = request.values.get("fecha", fecha_default.isoformat())
    if fecha_sel not in fechas_permitidas:
        fecha_sel = fecha_default.isoformat()
    dia_cerrado = fecha_sel not in dias_abiertos

    # Franjas con semáforo (disponible / pocas / lleno). NUNCA números de capacidad.
    horarios = servicio_reservas.horarios_con_semaforo(fecha_sel)

    if request.method == "POST":
        # Campo trampa (honeypot): los bots lo rellenan; un humano no lo ve.
        if (request.form.get("pagina_web") or "").strip():
            flash("No se pudo registrar la reserva. Verifica los datos e intenta nuevamente.", "danger")
        else:
            datos = {
                "nombre": request.form.get("nombre"),
                "telefono": request.form.get("telefono"),
                "correo": request.form.get("correo"),
                "fecha": fecha_sel,
                "hora": request.form.get("hora"),
                "personas": request.form.get("personas"),
                "nota": request.form.get("nota"),
                "acepta_datos": request.form.get("acepta_datos"),
            }
            try:
                reserva = servicio_reservas.crear_reserva_web(datos)
                flash(f"¡Tu solicitud fue enviada! Te avisaremos cuando la confirmemos. Código: {reserva['codigo']}", "success")
                return redirect(url_for("publico.reserva_estado", token=reserva["token"]))
            except ValueError as error:
                # Los errores de negocio llegan con un mensaje claro para el cliente
                flash(str(error), "danger")

    return render_template(
        "publico/reservar.html", config=config, horarios=horarios,
        fecha_sel=fecha_sel, fechas_permitidas=fechas_permitidas,
        dias_abiertos=dias_abiertos, dia_cerrado=dia_cerrado,
        aforo=config_local["aforo_personas"],
        max_personas=config_local.get("max_personas_reserva", 15),
    )


@publico_bp.route("/reserva/<uuid:token>")
def reserva_estado(token):
    """Seguimiento público de la reserva por token UUID (se refresca sola)."""
    reserva = servicio_reservas.obtener_reserva_publica(str(token))
    if not reserva:
        return render_template("errores/404.html"), 404
    config = _config_basica()
    return render_template("publico/reserva_estado.html", reserva=reserva, config=config)


# ---------------------------------------------------------------- pedir (recojo por la web)

@publico_bp.route("/pedir", methods=["GET", "POST"])
def pedir():
    """Formulario público de pedido para RECOJO. Nace 'pendiente': el staff lo revisa,
    ajusta si faltó algo y lo acepta: recién ahí se muestra la forma de pago al cliente.
    """
    config = _config_basica()
    # Fase 3.13: la web de pedidos se bloquea por el interruptor O por el horario.
    config_local = servicio_configuracion.obtener_config_local()
    config["abierto_ahora"] = esta_abierto_ahora(config_local)
    # Fase 3.12: por defecto hoy está cerrado. Solo se aceptan pedidos web
    # si la administradora abrió explícitamente el día de hoy.
    config["cerrado_hoy"] = not servicio_dias.esta_abierto(hoy())
    # Fase 3.14: tope total de platos por pedido web (el staff no tiene tope).
    config["max_platos_pedido"] = (config_local or {}).get("max_platos_pedido", 20)
    carta_datos = servicio_carta.obtener_carta_publica()
    complementos = servicio_carta.obtener_platos_complementarios(limite=3)

    if request.method == "POST":
        # Campo trampa (honeypot) anti bots
        if (request.form.get("pagina_web") or "").strip():
            flash("No se pudo registrar el pedido. Verifica los datos e intenta nuevamente.", "danger")
        else:
            # Los platos pedidos llegan como JSON en el campo oculto 'items'
            import json as json_mod
            try:
                items = json_mod.loads(request.form.get("items") or "[]")
            except ValueError:
                items = []

            datos = {
                "nombre": request.form.get("nombre"),
                "telefono": request.form.get("telefono"),
                "correo": request.form.get("correo"),
                "nota": request.form.get("nota"),
                "acepta_datos": request.form.get("acepta_datos"),
                "items": items,
            }
            try:
                pedido = servicio_pedidos.crear_pedido_recojo_web(datos)
                flash(f"¡Pedido recibido! El personal lo revisará en breve. "
                      f"Guarde este enlace para seguir su estado.", "success")
                return redirect(url_for("publico.pedido_estado", token=pedido["token"]))
            except ValueError as error:
                flash(str(error), "danger")

    return render_template("publico/pedir.html", config=config, carta=carta_datos, complementos=complementos)


@publico_bp.route("/pedido/<uuid:token>")
def pedido_estado(token):
    """Seguimiento público del pedido por token UUID (se refresca sola cada 15 s)."""
    pedido = servicio_pedidos.obtener_pedido_publico(str(token))
    if not pedido:
        return render_template("errores/404.html"), 404
    config = _config_basica()
    return render_template("publico/pedido_estado.html", pedido=pedido, config=config)


@publico_bp.route("/pedido/<uuid:token>/comprobante", methods=["POST"])
def subir_comprobante(token):
    """Permite al cliente adjuntar una captura de su pago para acelerar la verificación (Fase 3.7)."""
    # Campo trampa (honeypot)
    if (request.form.get("pagina_web") or "").strip():
        flash("Operación rechazada.", "danger")
        return redirect(url_for("publico.pedido_estado", token=token))

    archivo = request.files.get("comprobante")
    if not archivo or not archivo.filename:
        flash("Debes seleccionar una imagen para adjuntar.", "danger")
        return redirect(url_for("publico.pedido_estado", token=token))

    try:
        servicio_pedidos.adjuntar_comprobante(str(token), archivo)
        flash("Comprobante recibido con éxito. El local lo está verificando.", "success")
    except ValueError as e:
        if "no existe" in str(e).lower():
            return render_template("errores/404.html"), 404
        flash(str(e), "danger")
    except Exception:
        flash("Ocurrió un error al procesar la imagen del comprobante.", "danger")

    return redirect(url_for("publico.pedido_estado", token=token))
