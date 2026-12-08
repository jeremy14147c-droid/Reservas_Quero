"""Rutas base de la API interna /api/v1/...
Las páginas web (pizarra, seguimiento) consumen estas rutas con fetch cada ~10 s.
Toda la lógica vive en app/servicios/.
"""
from datetime import date, time, datetime
import logging

from flask import Blueprint, current_app, jsonify, request
from app.api.helpers import respuesta_ok, respuesta_error
from app.auth.decoradores import requiere_rol
from app.db import consultar_uno
from app.servicios import carta as servicio_carta
from app.servicios import reservas as servicio_reservas
from app.servicios import pedidos as servicio_pedidos
from app.servicios import sin_reserva as servicio_sin_reserva
from app.auth.usuario import obtener_usuario_actual

api_bp = Blueprint("api", __name__, url_prefix="/api/v1")

CODIGO_CUPO = "CUPO_NO_DISPONIBLE"
logger = logging.getLogger(__name__)


def _iso(valor):
    """Serializa date/time/datetime a ISO 8601 (fechas y horas en formato uniforme)."""
    if isinstance(valor, (date, datetime)):
        return valor.isoformat()
    if isinstance(valor, time):
        return valor.isoformat("minutes")
    return valor


def _serializar_reserva(r):
    """Fila de reserva lista para JSON (sin datos sensibles internos)."""
    datos = dict(r)
    for campo in ("fecha", "hora", "hora_anterior", "creado_en", "hasta", "duracion_min"):
        if datos.get(campo) is not None:
            datos[campo] = _iso(datos[campo])
    return datos


@api_bp.route("/salud", methods=["GET"])
def salud():
    """Estado de la app para un monitor externo: base de datos y versión.

    Responde 503 si PostgreSQL no contesta, para que el monitor lo detecte por
    el código HTTP además de leer el JSON. No expone datos del local ni secretos.
    """
    try:
        consultar_uno("SELECT 1 AS ok")
        estado = "vivo"
        base_datos = "ok"
        codigo_http = 200
    except Exception as error:
        logger.error(
            "Fallo la comprobación de salud de la base de datos: %s",
            type(error).__name__,
        )
        estado = "degradado"
        base_datos = "error"
        codigo_http = 503

    datos = {
        "estado": estado,
        "base_datos": base_datos,
        "version": current_app.config.get("APP_VERSION", "desconocida"),
    }
    cuerpo = {"ok": codigo_http == 200, "datos": datos}
    if codigo_http != 200:
        cuerpo["error"] = {
            "codigo": "BASE_DATOS_NO_DISPONIBLE",
            "mensaje": "La base de datos no responde.",
        }
    return jsonify(cuerpo), codigo_http


@api_bp.route("/platos/buscar", methods=["GET"])
@requiere_rol("admin", "empleado")
def buscar_platos():
    """Busca platos activos por código numérico exacto o por nombre (insensible a tildes y mayúsculas).
    Retorna id, codigo, nombre, precio, disponible y categoria_nombre.
    """
    query = request.args.get("q", "")
    platos = servicio_carta.buscar_platos(query)
    # Formatear salida uniforme
    datos = [
        {
            "id": p["plato_id"],
            "codigo": p["codigo"],
            "nombre": p["nombre"],
            "precio": float(p["precio"]),
            "disponible": p["disponible"],
            "categoria": p["categoria_nombre"]
        }
        for p in platos
    ]
    return respuesta_ok(datos)


@api_bp.route("/platos/<int:plato_id>/disponible", methods=["POST"])
@requiere_rol("admin", "empleado")
def cambiar_disponible(plato_id):
    """Interruptor rápido para cambiar la disponibilidad de un plato (agotado / disponible)."""
    datos = request.get_json(silent=True) or {}
    if "disponible" not in datos:
        return respuesta_error("DATOS_INCOMPLETOS", "Se requiere el campo 'disponible' (true o false).", 400)

    try:
        resultado = servicio_carta.cambiar_disponibilidad_plato(plato_id, datos["disponible"])
        return respuesta_ok(resultado)
    except ValueError as e:
        return respuesta_error("ERROR_OPERACION", str(e), 400)
    except Exception:
        return respuesta_error("ERROR_INTERNO", "No se pudo actualizar la disponibilidad del plato.", 500)


@api_bp.route("/platos/<int:plato_id>/precio", methods=["POST"])
@requiere_rol("admin", "empleado")
def cambiar_precio(plato_id):
    """Actualiza el precio de un plato vía AJAX."""
    datos = request.get_json(silent=True) or {}
    if "precio" not in datos:
        return respuesta_error("DATOS_INCOMPLETOS", "Se requiere el campo 'precio'.", 400)

    try:
        resultado = servicio_carta.actualizar_precio_plato(plato_id, datos["precio"])
        return respuesta_ok(resultado)
    except ValueError as e:
        return respuesta_error("ERROR_OPERACION", str(e), 400)
    except Exception:
        return respuesta_error("ERROR_INTERNO", "No se pudo actualizar el precio.", 500)


# ---------------------------------------------------------------- reservas (Fase 2)

def _manejar_error_negocio(error):
    """Traduce los errores de negocio del servicio a errores JSON uniformes.
    CUPO_NO_DISPONIBLE devuelve 409: la pizarra lo usa para preguntar si el staff fuerza.
    """
    from app.servicios.reservas import CupoNoDisponible
    if isinstance(error, CupoNoDisponible):
        return respuesta_error(CODIGO_CUPO, str(error), 409)
    if isinstance(error, ValueError):
        return respuesta_error("ERROR_NEGOCIO", str(error), 400)
    return respuesta_error("ERROR_INTERNO", "Ocurrió un error inesperado en la operación.", 500)


@api_bp.route("/reservas/dia", methods=["GET"])
@requiere_rol("admin", "empleado")
def reservas_dia():
    """Pizarra digital del día: franjas con fn_carga_dia, reservas por franja y solicitudes pendientes.
    Ej: GET /api/v1/reservas/dia?fecha=2026-10-20
    """
    fecha = request.args.get("fecha")
    ver_pasadas = request.args.get("ver_pasadas") in ("1", "true", "True")
    if not fecha:
        fecha = servicio_reservas.hoy().isoformat()
    try:
        fecha_date = datetime.strptime(fecha, "%Y-%m-%d").date()
    except ValueError:
        return respuesta_error("PARAMETRO_INVALIDO", "La fecha debe tener el formato YYYY-MM-DD.", 400)

    try:
        pizarra = servicio_reservas.obtener_pizarra(fecha_date, ver_pasadas=ver_pasadas)
    except ValueError as e:
        return respuesta_error("ERROR_NEGOCIO", str(e), 400)

    franjas = []
    for f in pizarra["franjas"]:
        franja_datos = {
            "franja_inicio": _iso(f["franja_inicio"]),
            "franja_fin": _iso(f["franja_fin"]),
            "reservas": f["reservas_totales"],
            "personas": f["personas"],
            "mesas": f["mesas"],
            "limite_personas": f["limite_personas"],
            "limite_mesas": f["limite_mesas"],
            "personas_libres": f["personas_libres"],
            "mesas_libres": f["mesas_libres"],
            "limita": f["limita"],
            "nivel": f["nivel"],
            "ocupan": [_serializar_reserva(r) for r in f["ocupan"]],
        }
        franjas.append(franja_datos)

    otros_dias = pizarra.get("pendientes_otros_dias") or {}

    return respuesta_ok({
        "fecha": _iso(pizarra["fecha"]),
        "franjas": franjas,
        "pendientes": [_serializar_reserva(r) for r in pizarra["pendientes"]],
        "pendientes_otros_dias": {
            "total": otros_dias.get("total", 0),
            "fecha_mas_cercana": _iso(otros_dias.get("fecha_mas_cercana")),
        },
        "franjas_ocultas": pizarra.get("franjas_ocultas", 0),
        "ver_pasadas": pizarra.get("ver_pasadas", False),
        "sin_reserva_ahora": servicio_sin_reserva.total_actual(),
    })


@api_bp.route("/sin-reserva/sumar", methods=["POST"])
@requiere_rol("admin", "empleado")
def sumar_sin_reserva():
    """Suma personas que llegaron sin reservar y ocupan mesa ahora."""
    datos = request.get_json(silent=True) or {}
    usuario = obtener_usuario_actual()
    try:
        total = servicio_sin_reserva.sumar(datos.get("personas"), personal_id=getattr(usuario, "id", None))
        return respuesta_ok({"sin_reserva_ahora": total})
    except ValueError as e:
        return respuesta_error("ERROR_NEGOCIO", str(e), 400)


@api_bp.route("/sin-reserva/restar", methods=["POST"])
@requiere_rol("admin", "empleado")
def restar_sin_reserva():
    """Quita personas del grupo sin reserva vigente más reciente."""
    datos = request.get_json(silent=True) or {}
    try:
        resultado = servicio_sin_reserva.restar(datos.get("personas"))
        return respuesta_ok({"sin_reserva_ahora": resultado["total"], "quitadas": resultado["quitadas"]})
    except ValueError as e:
        return respuesta_error("ERROR_NEGOCIO", str(e), 400)


@api_bp.route("/reservas/<int:reserva_id>", methods=["GET"])
@requiere_rol("admin", "empleado")
def reserva_detalle(reserva_id):
    """Detalle de una reserva para el panel (el QR del ticket apunta a su vista HTML)."""
    try:
        reserva = servicio_reservas.obtener_reserva_detalle(reserva_id)
    except ValueError as e:
        return _manejar_error_negocio(e)
    if not reserva:
        return respuesta_error("NO_ENCONTRADO", "La reserva no existe.", 404)
    return respuesta_ok(_serializar_reserva(reserva))


@api_bp.route("/reservas", methods=["POST"])
@requiere_rol("admin", "empleado")
def crear_reserva():
    """Nueva reserva creada desde el staff: nace 'confirmada'.
    Si no hay cupo responde 409 y el tablero pregunta si se fuerza (excede_cupo = TRUE).
    """
    datos = request.get_json(silent=True) or {}
    from app.auth.usuario import obtener_usuario_actual
    usuario = obtener_usuario_actual()

    try:
        reserva = servicio_reservas.crear_reserva_staff(
            datos,
            personal_id=usuario.id if usuario else None,
            forzar=bool(datos.get("forzar")),
        )
        return respuesta_ok(_serializar_reserva(reserva), 201)
    except Exception as e:
        return _manejar_error_negocio(e)


@api_bp.route("/reservas/rechazar-pendientes", methods=["POST"])
@requiere_rol("admin", "empleado")
def rechazar_pendientes_reservas():
    """Rechaza todas las solicitudes pendientes de la fecha del tablero (una sola confirmación)."""
    datos = request.get_json(silent=True) or {}
    fecha = datos.get("fecha") or servicio_reservas.hoy()
    try:
        cantidad = servicio_reservas.rechazar_pendientes_del_dia(fecha, datos.get("motivo"))
        return respuesta_ok({"rechazadas": cantidad})
    except Exception as e:
        return _manejar_error_negocio(e)


@api_bp.route("/reservas/<int:reserva_id>/confirmar", methods=["POST"])
@requiere_rol("admin", "empleado")
def confirmar_reserva(reserva_id):
    """Confirma una solicitud pendiente. Con forzar=true la confirma aun sin cupo."""
    from app.auth.usuario import obtener_usuario_actual
    usuario = obtener_usuario_actual()
    datos = request.get_json(silent=True) or {}
    try:
        resultado = servicio_reservas.confirmar_reserva(
            reserva_id,
            forzar=bool(datos.get("forzar")),
            personal_id=usuario.id if usuario else None,
        )
        return respuesta_ok(_serializar_reserva(resultado))
    except Exception as e:
        return _manejar_error_negocio(e)


@api_bp.route("/reservas/<int:reserva_id>/rechazar", methods=["POST"])
@requiere_rol("admin", "empleado")
def rechazar_reserva(reserva_id):
    """Rechaza una solicitud (motivo obligatorio)."""
    datos = request.get_json(silent=True) or {}
    try:
        resultado = servicio_reservas.rechazar_reserva(reserva_id, datos.get("motivo"))
        return respuesta_ok(_serializar_reserva(resultado))
    except Exception as e:
        return _manejar_error_negocio(e)


@api_bp.route("/reservas/<int:reserva_id>/cancelar", methods=["POST"])
@requiere_rol("admin", "empleado")
def cancelar_reserva(reserva_id):
    """Cancela una reserva (pendiente o confirmada)."""
    datos = request.get_json(silent=True) or {}
    try:
        resultado = servicio_reservas.cancelar_reserva(reserva_id, datos.get("motivo"))
        return respuesta_ok(_serializar_reserva(resultado))
    except Exception as e:
        return _manejar_error_negocio(e)


@api_bp.route("/reservas/<int:reserva_id>/llego", methods=["POST"])
@requiere_rol("admin", "empleado")
def llego_reserva(reserva_id):
    """El cliente llegó: la marca como 'llego' (sigue ocupando capacidad)."""
    try:
        resultado = servicio_reservas.marcar_llego(reserva_id)
        return respuesta_ok(_serializar_reserva(resultado))
    except Exception as e:
        return _manejar_error_negocio(e)


@api_bp.route("/reservas/<int:reserva_id>/no_llego", methods=["POST"])
@requiere_rol("admin", "empleado")
def no_llego_reserva(reserva_id):
    """Liberar la mesa: el cliente no apareció. Estado final (solo alerta previa)."""
    try:
        resultado = servicio_reservas.marcar_no_llego(reserva_id)
        return respuesta_ok(_serializar_reserva(resultado))
    except Exception as e:
        return _manejar_error_negocio(e)


@api_bp.route("/reservas/<int:reserva_id>/liberar", methods=["POST"])
@requiere_rol("admin", "empleado")
def liberar_reserva(reserva_id):
    """Libera la mesa de una reserva aceptada (Fase 3.16).

    - confirmada -> cancelada (motivo opcional; por defecto "Liberada por el staff").
    - llego -> finalizada (el grupo ya se fue; libera el cupo al instante).
    """
    from app.auth.usuario import obtener_usuario_actual
    usuario = obtener_usuario_actual()
    datos = request.get_json(silent=True) or {}
    try:
        resultado = servicio_reservas.liberar_reserva(
            reserva_id,
            motivo=datos.get("motivo"),
            personal_id=usuario.id if usuario else None,
        )
        return respuesta_ok(_serializar_reserva(resultado))
    except Exception as e:
        return _manejar_error_negocio(e)


@api_bp.route("/reservas/<int:reserva_id>/modificar", methods=["POST"])
@requiere_rol("admin", "empleado")
def modificar_reserva(reserva_id):
    """Modifica una reserva aceptada: hora (solo confirmada), personas, duración y nota.

    Si el cambio no cabe responde 409 CUPO_NO_DISPONIBLE para que la pizarra
    ofrezca forzar (igual que confirmar). Con forzar=true queda excede_cupo=TRUE.
    """
    from app.auth.usuario import obtener_usuario_actual
    usuario = obtener_usuario_actual()
    datos = request.get_json(silent=True) or {}
    try:
        resultado = servicio_reservas.modificar_reserva(
            reserva_id,
            datos,
            forzar=bool(datos.get("forzar")),
            personal_id=usuario.id if usuario else None,
        )
        return respuesta_ok(_serializar_reserva(resultado))
    except Exception as e:
        return _manejar_error_negocio(e)


@api_bp.route("/reservas/<int:reserva_id>/cambiar-hora", methods=["POST"])
@requiere_rol("admin", "empleado")
def cambiar_hora_reserva(reserva_id):
    """Cambia la hora de una reserva confirmada (dos toques).
    Valida con fn_hay_cupo excluyendo la propia reserva; con forzar=true se marca excede_cupo.
    Funciona incluso pasada la tolerancia, mientras siga 'confirmada'.
    """
    from app.auth.usuario import obtener_usuario_actual
    usuario = obtener_usuario_actual()
    datos = request.get_json(silent=True) or {}
    if not datos.get("hora"):
        return respuesta_error("DATOS_INCOMPLETOS", "Se requiere la nueva 'hora'.", 400)
    try:
        resultado = servicio_reservas.cambiar_hora(
            reserva_id,
            datos["hora"],
            forzar=bool(datos.get("forzar")),
            personal_id=usuario.id if usuario else None,
        )
        return respuesta_ok(_serializar_reserva(resultado))
    except Exception as e:
        return _manejar_error_negocio(e)


# ---------------------------------------------------------------- pedidos (Fase 3)

def _serializar_pedido(p):
    """Fila de pedido (o detalle) lista para JSON: fechas ISO 8601 y montos como float."""
    datos = dict(p)
    for campo, valor in list(datos.items()):
        if campo == "token":
            datos[campo] = str(valor)
        elif hasattr(valor, "isoformat"):
            datos[campo] = _iso(valor)
        elif campo in ("total", "pagado") and valor is not None:
            datos[campo] = float(valor)
        elif campo in ("total", "pagado"):
            datos[campo] = 0.0
        elif campo == "cobrado":
            datos[campo] = bool(valor)
    # líneas y pagos (solo vienen en el detalle)
    for campo in ("lineas", "pagos"):
        if isinstance(datos.get(campo), list):
            for fila in datos[campo]:
                for subcampo, subvalor in list(fila.items()):
                    if hasattr(subvalor, "isoformat"):
                        fila[subcampo] = _iso(subvalor)
                    elif subcampo in ("precio_venta", "monto") and subvalor is not None:
                        fila[subcampo] = float(subvalor)
    return datos


def _manejar_error_pedido(error):
    """Igual que el de reservas: ValueError -> 400 con mensaje claro."""
    if isinstance(error, ValueError):
        return respuesta_error("ERROR_NEGOCIO", str(error), 400)
    return respuesta_error("ERROR_INTERNO", "Ocurrió un error inesperado en la operación.", 500)


@api_bp.route("/pedidos/cola", methods=["GET"])
@requiere_rol("admin", "empleado")
def pedidos_cola():
    """Cola del staff: pendientes, por cobrar, en cocina y listos (se refresca con fetch cada ~10 s)."""
    try:
        cola = servicio_pedidos.obtener_cola()
    except Exception as e:
        return _manejar_error_pedido(e)
    return respuesta_ok({
        columna: [_serializar_pedido(fila) for fila in filas]
        for columna, filas in cola.items()
    })


@api_bp.route("/pedidos/cocina", methods=["GET"])
@requiere_rol("admin", "empleado")
def pedidos_cocina():
    """Tablero de cocina: pedidos en preparación con minutos y la marca atrasado (solo visual)."""
    try:
        cocina = servicio_pedidos.obtener_cocina()
    except Exception as e:
        return _manejar_error_pedido(e)
    return respuesta_ok({"pedidos": [_serializar_pedido(f) for f in cocina],
                         "umbral_preparacion_min": servicio_pedidos.obtener_config()["umbral_preparacion_min"]})


@api_bp.route("/pedidos/<int:pedido_id>", methods=["GET"])
@requiere_rol("admin", "empleado")
def pedido_detalle(pedido_id):
    """Detalle completo (destino del QR del ticket)."""
    try:
        detalle = servicio_pedidos.obtener_pedido_detalle(pedido_id)
    except Exception as e:
        return _manejar_error_pedido(e)
    if not detalle:
        return respuesta_error("NO_ENCONTRADO", "El pedido no existe.", 404)
    return respuesta_ok(_serializar_pedido(detalle))


@api_bp.route("/pedidos/local", methods=["POST"])
@requiere_rol("admin", "empleado")
def crear_pedido_local():
    """Pedido en local creado por el staff (nace 'en_preparacion')."""
    from app.auth.usuario import obtener_usuario_actual
    usuario = obtener_usuario_actual()
    datos = request.get_json(silent=True) or {}
    try:
        pedido = servicio_pedidos.crear_pedido_local_staff(
            datos, personal_id=usuario.id if usuario else None
        )
        return respuesta_ok(_serializar_pedido(pedido), 201)
    except Exception as e:
        return _manejar_error_pedido(e)


@api_bp.route("/pedidos/<int:pedido_id>/actualizar-lineas", methods=["POST"])
@requiere_rol("admin", "empleado")
def actualizar_lineas(pedido_id):
    """Ajusta/quita líneas de un pedido pendiente. Al aceptar, el total queda fijo."""
    datos = request.get_json(silent=True) or {}
    try:
        detalle = servicio_pedidos.actualizar_lineas(pedido_id, datos.get("items"))
        return respuesta_ok(_serializar_pedido(detalle))
    except Exception as e:
        return _manejar_error_pedido(e)


@api_bp.route("/pedidos/rechazar-pendientes", methods=["POST"])
@requiere_rol("admin", "empleado")
def rechazar_pendientes_pedidos():
    """Rechaza todas las solicitudes pendientes de la cola (una sola confirmación)."""
    datos = request.get_json(silent=True) or {}
    try:
        cantidad = servicio_pedidos.rechazar_pendientes(datos.get("motivo"))
        return respuesta_ok({"rechazados": cantidad})
    except Exception as e:
        return _manejar_error_pedido(e)


@api_bp.route("/pedidos/<int:pedido_id>/aceptar", methods=["POST"])
@requiere_rol("admin", "empleado")
def aceptar_pedido(pedido_id):
    """El staff acepta el recojo pendiente: el monto queda fijo y se muestra al cliente la forma de pago."""
    try:
        resultado = servicio_pedidos.transicion_pedido(pedido_id, "aceptado")
        return respuesta_ok(_serializar_pedido(resultado))
    except Exception as e:
        return _manejar_error_pedido(e)


@api_bp.route("/pedidos/<int:pedido_id>/rechazar", methods=["POST"])
@requiere_rol("admin", "empleado")
def rechazar_pedido(pedido_id):
    """Rechaza un recojo pendiente (motivo obligatorio; se le informa al cliente)."""
    datos = request.get_json(silent=True) or {}
    try:
        resultado = servicio_pedidos.transicion_pedido(pedido_id, "rechazado",
                                                       motivo_rechazo=datos.get("motivo"))
        return respuesta_ok(_serializar_pedido(resultado))
    except Exception as e:
        return _manejar_error_pedido(e)


@api_bp.route("/pedidos/<int:pedido_id>/cancelar", methods=["POST"])
@requiere_rol("admin", "empleado")
def cancelar_pedido(pedido_id):
    """Cancela mientras no esté entregado."""
    try:
        resultado = servicio_pedidos.transicion_pedido(pedido_id, "cancelado")
        return respuesta_ok(_serializar_pedido(resultado))
    except Exception as e:
        return _manejar_error_pedido(e)


@api_bp.route("/pedidos/<int:pedido_id>/pagar", methods=["POST"])
@requiere_rol("admin", "empleado")
def pagar_pedido(pedido_id):
    """Registra un pago confirmado por el staff. Si queda cobrado y estaba aceptado, pasa a cocina."""
    from app.auth.usuario import obtener_usuario_actual
    usuario = obtener_usuario_actual()
    datos = request.get_json(silent=True) or {}
    if "monto" not in datos or "medio" not in datos:
        return respuesta_error("DATOS_INCOMPLETOS", "Se requieren 'monto' y 'medio'.", 400)
    try:
        resumen = servicio_pedidos.registrar_pago(
            pedido_id, datos["medio"], datos["monto"],
            referencia=datos.get("referencia"),
            personal_id=usuario.id if usuario else None
        )
        return respuesta_ok(_serializar_pedido(resumen))
    except Exception as e:
        return _manejar_error_pedido(e)


@api_bp.route("/pedidos/<int:pedido_id>/preparar", methods=["POST"])
@requiere_rol("admin", "empleado")
def preparar_pedido(pedido_id):
    """Pasa un aceptado y cobrado a cocina (normalmente ocurre solo al registrar el pago)."""
    try:
        resultado = servicio_pedidos.transicion_pedido(pedido_id, "en_preparacion")
        return respuesta_ok(_serializar_pedido(resultado))
    except Exception as e:
        return _manejar_error_pedido(e)


@api_bp.route("/pedidos/<int:pedido_id>/listo", methods=["POST"])
@requiere_rol("admin", "empleado")
def pedido_listo(pedido_id):
    """Cocina marca el pedido como listo."""
    try:
        resultado = servicio_pedidos.transicion_pedido(pedido_id, "listo")
        return respuesta_ok(_serializar_pedido(resultado))
    except Exception as e:
        return _manejar_error_pedido(e)


@api_bp.route("/pedidos/<int:pedido_id>/entregar", methods=["POST"])
@requiere_rol("admin", "empleado")
def pedido_entregar(pedido_id):
    """El cliente recibió su pedido (estado final)."""
    try:
        resultado = servicio_pedidos.transicion_pedido(pedido_id, "entregado")
        return respuesta_ok(_serializar_pedido(resultado))
    except Exception as e:
        return _manejar_error_pedido(e)
