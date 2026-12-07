"""Servicio de negocio para pedidos, cobros y cocina (TODA la lógica vive aquí).
Reglas de AGENTS.md sección 8:
- Tipos: 'local' (cliente presente, lo registra el staff) y 'recojo' (lo pide el cliente por la web; exige cliente).
- Estados: pendiente -> aceptado | rechazado | cancelado ; aceptado -> en_preparacion | cancelado ;
  en_preparacion -> listo | cancelado ; listo -> entregado. Las finales no cambian.
- TODAS las transiciones pasan por transicion_pedido() (única función; llena las marcas de tiempo).
- El detalle de un recojo solo se edita mientras está 'pendiente'; al aceptar el monto queda fijo.
- Pago: lo confirma SIEMPRE el staff mirando el Yape/Plin real. Nunca se paga de más.
- Un recojo aceptado pasa a cocina SOLO cuando queda cobrado. Un local del staff nace en_preparacion.
- precio_venta se copia del precio del plato; no se puede pedir un plato no disponible/inactivo.
- Los pedidos NO se limitan por aforo ni mesas.

Excepciones: ValueError con mensaje claro para el usuario.
"""
import logging
from datetime import datetime, timedelta

from app.dao.pedido_dao import PedidoDAO
from app.dao.carta_dao import CartaDAO
from app.dao.cliente_dao import ClienteDAO
from app.dao.config_dao import ConfigDAO
from app.dao.comprobante_dao import ComprobanteDAO
from app.dao.dia_abierto_dao import DiaAbiertoDAO
from app.utils import ahora_local, enlace_whatsapp, normalizar_telefono
from app.servicios import clientes as servicio_clientes
from app.servicios import archivos as servicio_archivos
from app.servicios import dias_atencion as servicio_dias
from app.servicios.marca import esta_abierto_ahora

pedido_dao_default = PedidoDAO()
carta_dao_default = CartaDAO()
cliente_dao_default = ClienteDAO()
config_dao_default = ConfigDAO()
comprobante_dao_default = ComprobanteDAO()
dia_abierto_dao_default = DiaAbiertoDAO()

logger = logging.getLogger(__name__)

# Única fuente de verdad de los estados
TRANSICIONES_VALIDAS = {
    "pendiente": {"aceptado", "rechazado", "cancelado"},
    "aceptado": {"en_preparacion", "cancelado"},
    "en_preparacion": {"listo", "cancelado"},
    "listo": {"entregado"},
}

MEDIOS_PAGO = ("efectivo", "yape", "plin", "transferencia", "otro")
MAX_CANTIDAD = 99


# ---------------------------------------------------------------- configuración

def obtener_config(config_dao=None):
    """Config del local (fila única)."""
    config_dao = config_dao or config_dao_default
    return config_dao.obtener()


# ---------------------------------------------------------------- validaciones

def _validar_items(items, carta_dao=None, max_platos=None, whatsapp_numero=None):
    """Valida la lista de líneas del pedido con el precio copiado del plato.

    `max_platos` solo lo usa el pedido web. El staff y la edición del detalle
    no tienen tope, así que lo llaman sin ese parámetro.
    """
    carta_dao = carta_dao or carta_dao_default
    if not items or not isinstance(items, list):
        raise ValueError("Agrega al menos un plato al pedido.")

    lineas = []
    for item in items:
        try:
            plato_id = int(item.get("plato_id"))
        except (TypeError, ValueError):
            raise ValueError("Hay una línea del pedido con plato inválido.")
        try:
            cantidad = int(item.get("cantidad"))
        except (TypeError, ValueError):
            raise ValueError("La cantidad de cada plato debe ser un número.")
        if cantidad < 1 or cantidad > MAX_CANTIDAD:
            raise ValueError(f"La cantidad por plato va de 1 a {MAX_CANTIDAD}.")

        plato = carta_dao.buscar_plato_por_id(plato_id)
        if not plato or not plato["activo"]:
            raise ValueError("Uno de los platos ya no existe en la carta. Actualiza la página.")
        if not plato["disponible"]:
            raise ValueError(f"El plato '{plato['nombre']}' está agotado. Quítalo del pedido.")

        nota = (item.get("nota") or "").strip() or None
        if nota and len(nota) > 200:
            raise ValueError("La nota de un plato es demasiado larga (máximo 200 caracteres).")

        lineas.append({
            "plato_id": plato_id,
            "nombre": plato["nombre"],
            "cantidad": cantidad,
            "nota": nota,
            "precio_venta": float(plato["precio"]),
        })

    combinadas = {}
    for linea in lineas:
        base = combinadas.get(linea["plato_id"])
        if base is None:
            combinadas[linea["plato_id"]] = dict(linea)
        else:
            base["cantidad"] += linea["cantidad"]
            notas = [nota for nota in (base["nota"], linea["nota"]) if nota]
            base["nota"] = "; ".join(notas) if notas else None

    lineas_combinadas = list(combinadas.values())
    if max_platos is not None:
        total_platos = sum(linea["cantidad"] for linea in lineas_combinadas)
        if total_platos > max_platos:
            mensaje = (
                f"Por la web puedes pedir hasta {max_platos} platos por pedido. "
                "Para un pedido más grande, escríbenos por WhatsApp"
            )
            numero = normalizar_telefono(whatsapp_numero)
            if numero:
                enlace = enlace_whatsapp(
                    numero,
                    f"¡Hola! Quisiera hacer un pedido con más de {max_platos} platos.",
                )
                mensaje = f"{mensaje}: {enlace}"
            else:
                mensaje = f"{mensaje}."
            raise ValueError(mensaje)

    return lineas_combinadas


# ---------------------------------------------------------------- creación

def crear_pedido_recojo_web(datos, dao=None, cliente_dao=None, carta_dao=None,
                            config_dao=None, ahora=None, dia_abierto_dao=None):
    """Pedido de recojo pedido por la web: nace 'pendiente'.
    Solo entra si el local está abierto AHORA: interruptor Y horario de atención,
    y si el día de hoy fue abierto en Administración > Días de atención.
    """
    dao = dao or pedido_dao_default
    cliente_dao = cliente_dao or cliente_dao_default
    carta_dao = carta_dao or carta_dao_default
    config_dao = config_dao or config_dao_default
    dia_abierto_dao = dia_abierto_dao or dia_abierto_dao_default
    ahora = ahora or ahora_local()

    # Fase 3.12: por defecto los días están cerrados. El pedido web solo entra
    # si la administradora abrió explícitamente el día de hoy.
    if not servicio_dias.esta_abierto(ahora.date(), dao=dia_abierto_dao):
        raise ValueError(
            "Hoy no atendemos. No se pueden hacer pedidos por la web en este día; "
            "vuelve en nuestro próximo día de atención."
        )

    # El interruptor "Local abierto" de Administración también bloquea la web.
    config = obtener_config(config_dao)
    if not config.get("abierto", True):
        raise ValueError(
            "El local está cerrado en este momento. No se pueden hacer pedidos por la web; "
            "vuelve cuando abramos."
        )
    # Fase 3.13: además del interruptor, el pedido web respeta el horario del local.
    # La reserva web NO se bloquea por la hora del día (solo por el interruptor).
    if not esta_abierto_ahora(config, ahora):
        raise ValueError(
            "El local está fuera del horario de atención. No se pueden hacer pedidos "
            "por la web en este momento; vuelve dentro de nuestro horario."
        )

    nombre = (datos.get("nombre") or "").strip()
    if not nombre:
        raise ValueError("Tu nombre es obligatorio.")
    if len(nombre) > 100:
        raise ValueError("Tu nombre es demasiado largo (máximo 100 caracteres).")

    telefono = normalizar_telefono(datos.get("telefono"))
    if not telefono:
        raise ValueError("El teléfono debe ser un número de 9 dígitos que empiece en 9 (celular de Perú).")

    if not datos.get("acepta_datos"):
        raise ValueError("Se necesita tu consentimiento para tratar tus datos.")

    correo = (datos.get("correo") or "").strip() or None
    if correo and ("@" not in correo or len(correo) > 120):
        raise ValueError("El correo es opcional, pero si lo escribe debe ser válido.")

    nota = (datos.get("nota") or "").strip() or None
    if nota and len(nota) > 300:
        raise ValueError("La nota es demasiado larga (máximo 300 caracteres).")

    lineas = _validar_items(
        datos.get("items"),
        carta_dao=carta_dao,
        max_platos=int(config.get("max_platos_pedido") or 20),
        whatsapp_numero=config.get("whatsapp_numero"),
    )
    cliente = servicio_clientes.obtener_o_crear_cliente(nombre, telefono, correo, dao=cliente_dao)

    fila_pedido = dao.insertar_recojo(cliente["cliente_id"], nota)
    dao.insertar_lineas(fila_pedido["pedido_id"], lineas)
    return fila_pedido


def crear_pedido_local_staff(datos, personal_id, dao=None, cliente_dao=None, carta_dao=None):
    """Pedido en local creado por el staff: nace 'en_preparacion'."""
    dao = dao or pedido_dao_default
    cliente_dao = cliente_dao or cliente_dao_default
    carta_dao = carta_dao or carta_dao_default

    cliente_id = None
    telefono = normalizar_telefono(datos.get("telefono"))
    nombre = (datos.get("nombre") or "").strip()
    if telefono or nombre:
        if not telefono:
            raise ValueError("Si registras un cliente, su teléfono de 9 dígitos (que empiece en 9) es obligatorio.")
        cliente = servicio_clientes.obtener_o_crear_cliente(
            nombre or "Cliente del local", telefono, datos.get("correo") or None, dao=cliente_dao
        )
        cliente_id = cliente["cliente_id"]

    mesa = (datos.get("mesa_referencia") or "").strip() or None
    if mesa and len(mesa) > 20:
        raise ValueError("La referencia de mesa es demasiado larga (máximo 20 caracteres).")

    nota = (datos.get("nota") or "").strip() or None
    if nota and len(nota) > 300:
        raise ValueError("La nota es demasiado larga (máximo 300 caracteres).")

    lineas = _validar_items(datos.get("items"), carta_dao=carta_dao)
    fila_pedido = dao.insertar_local(cliente_id, mesa, nota, personal_id)
    dao.insertar_lineas(fila_pedido["pedido_id"], lineas)
    return fila_pedido


# ---------------------------------------------------------------- transiciones

def transicion_pedido(pedido_id, nuevo_estado, motivo_rechazo=None, dao=None):
    """ÚNICA función que cambia el estado de un pedido."""
    dao = dao or pedido_dao_default
    resumen = dao.obtener_resumen(pedido_id)
    if not resumen:
        raise ValueError("El pedido no existe.")

    estado_actual = resumen["estado"]
    if estado_actual in ("entregado", "rechazado", "cancelado"):
        raise ValueError(f"El pedido ya está en el estado final '{estado_actual}'; no se puede cambiar.")
    if estado_actual not in TRANSICIONES_VALIDAS:
        raise ValueError(f"No se reconoce el estado actual '{estado_actual}'.")
    if nuevo_estado not in TRANSICIONES_VALIDAS[estado_actual]:
        raise ValueError(f"No se puede pasar de '{estado_actual}' a '{nuevo_estado}'.")

    motivo = (motivo_rechazo or "").strip() or None
    if motivo and len(motivo) > 200:
        raise ValueError("El motivo es demasiado largo (máximo 200 caracteres).")

    # Regla especial: de aceptado a cocina solo si el dinero ya entró
    if estado_actual == "aceptado" and nuevo_estado == "en_preparacion" and not resumen.get("cobrado"):
        raise ValueError(
            "El pedido pasa a cocina solo cuando queda cobrado. Registra el pago (monto real "
            "visto en Yape/Plin o efectivo) primero."
        )

    marcas = {
        "aceptado": "aceptado_en = now()",
        "en_preparacion": "preparacion_en = now()",
        "listo": "listo_en = now()",
        "entregado": "entregado_en = now()",
    }
    sql_marca = marcas.get(nuevo_estado, "")
    asignado = f"{sql_marca}, " if sql_marca else ""

    return dao.actualizar_estado(pedido_id, nuevo_estado, asignado_tiempo_sql=asignado, motivo_rechazo=motivo)


def aceptar_pedido(pedido_id, dao=None):
    return transicion_pedido(pedido_id, "aceptado", dao=dao)


def rechazar_pedido(pedido_id, motivo=None, dao=None):
    return transicion_pedido(pedido_id, "rechazado", motivo_rechazo=motivo, dao=dao)


def rechazar_pendientes(motivo=None, dao=None):
    """Rechaza SOLO las solicitudes pendientes de la cola.

    Cada pedido pasa por `transicion_pedido`. Devuelve cuántos se rechazaron.
    """
    dao = dao or pedido_dao_default
    pendientes = dao.listar_pendientes()
    for fila in pendientes:
        transicion_pedido(fila["pedido_id"], "rechazado", motivo_rechazo=motivo, dao=dao)
    return len(pendientes)


def cancelar_pedido(pedido_id, motivo=None, dao=None):
    return transicion_pedido(pedido_id, "cancelado", motivo_rechazo=motivo, dao=dao)


def pasar_a_preparacion(pedido_id, dao=None):
    return transicion_pedido(pedido_id, "en_preparacion", dao=dao)


def marcar_listo(pedido_id, dao=None):
    return transicion_pedido(pedido_id, "listo", dao=dao)


def marcar_entregado(pedido_id, dao=None):
    return transicion_pedido(pedido_id, "entregado", dao=dao)


# ---------------------------------------------------------------- edición de líneas

def actualizar_lineas(pedido_id, items, dao=None, carta_dao=None):
    """Ajusta las líneas de un pedido RECOJO pendiente."""
    dao = dao or pedido_dao_default
    carta_dao = carta_dao or carta_dao_default

    pedido = dao.buscar_por_id(pedido_id)
    if not pedido:
        raise ValueError("El pedido no existe.")
    if pedido["estado"] != "pendiente":
        raise ValueError("Solo se puede editar el detalle mientras el pedido está pendiente. "
                         "Al aceptarlo el monto queda fijo.")

    lineas = _validar_items(items, carta_dao=carta_dao)
    dao.limpiar_lineas(pedido_id)
    dao.insertar_lineas(pedido_id, lineas)
    return obtener_pedido_detalle(pedido_id, dao=dao)


# ---------------------------------------------------------------- pagos

def registrar_pago(pedido_id, medio, monto, referencia=None, personal_id=None, dao=None):
    """Registra un pago REAL confirmado por el staff."""
    dao = dao or pedido_dao_default
    monto_val = _a_monto(monto)
    resumen = dao.obtener_resumen(pedido_id)
    if not resumen:
        raise ValueError("El pedido no existe.")

    if resumen["estado"] not in ("aceptado", "en_preparacion", "listo"):
        raise ValueError(
            "No se puede registrar el pago en este estado: revisa primero el pedido "
            "(los pendientes se aceptan o rechazan antes de cobrar)."
        )

    if medio not in MEDIOS_PAGO:
        raise ValueError("El medio de pago no es válido.")

    saldo = float(resumen["total"]) - float(resumen["pagado"])
    if monto_val > saldo + 0.001:
        raise ValueError(
            f"No se puede pagar de más. El saldo por cobrar es S/ {saldo:.2f} "
            f"(total S/ {float(resumen['total']):.2f}, ya pagado S/ {float(resumen['pagado']):.2f})."
        )

    referencia_txt = (str(referencia) if referencia is not None else "").strip() or None
    if referencia_txt and len(referencia_txt) > 60:
        raise ValueError("La referencia de pago es demasiado larga (máximo 60 caracteres).")

    dao.registrar_pago(pedido_id, monto_val, medio, referencia_txt, personal_id)
    logger.info(
        "pago confirmado pedido_id=%s medio=%s personal_id=%s",
        pedido_id,
        medio,
        personal_id,
    )

    # Dinero ya completo y seguía esperando el cobro: entra directo a cocina
    if float(resumen["pagado"]) + monto_val >= float(resumen["total"]) - 0.001 \
            and resumen["estado"] == "aceptado":
        transicion_pedido(pedido_id, "en_preparacion", dao=dao)
        logger.info(
            "pedido enviado a cocina pedido_id=%s personal_id=%s",
            pedido_id,
            personal_id,
        )

    return dao.obtener_resumen(pedido_id)


def _a_monto(valor):
    """Convierte el monto texto/número a float válido (> 0)."""
    try:
        monto_val = round(float(str(valor).replace(",", ".").strip()), 2)
    except (TypeError, ValueError):
        raise ValueError("El monto del pago debe ser un número.")
    if monto_val <= 0:
        raise ValueError("El monto del pago debe ser mayor a 0.")
    return monto_val


# ---------------------------------------------------------------- consultas

def obtener_resumen(pedido_id, dao=None):
    """Fila de v_pedido_resumen (total, pagado, cobrado) + datos del pedido."""
    dao = dao or pedido_dao_default
    return dao.obtener_resumen(pedido_id)


def obtener_pedido_detalle(pedido_id, dao=None, cliente_dao=None, comprobante_dao=None):
    """Detalle completo para el panel del staff: pedido + líneas + cliente + comprobante."""
    dao = dao or pedido_dao_default
    cliente_dao = cliente_dao or cliente_dao_default
    cdao = comprobante_dao or comprobante_dao_default

    detalle = dao.obtener_pedido_detalle(pedido_id)
    if not detalle:
        return None

    detalle["lineas"] = dao.obtener_lineas_detalle(pedido_id)
    detalle["pagos"] = dao.obtener_pagos(pedido_id)

    if detalle.get("cliente_id"):
        actividad = servicio_clientes.actividad_24h(detalle["cliente_id"], dao=cliente_dao)
        detalle["actividad_24h"] = bool(
            actividad and (actividad["pedidos_24h"] + actividad["reservas_24h"]) > 0
        )
    else:
        detalle["actividad_24h"] = False

    # Comprobante adjunto (Fase 3.7)
    detalle["comprobante"] = cdao.obtener_ultimo_por_pedido(pedido_id)
    return detalle


def ordenar_pedidos_cocina_y_listos(pedidos):
    """Regla PURA (Fase 3.6): Ordena pedidos de cocina y listos.
    Primero los pedidos de tipo 'recojo' (para llevar) y luego los 'local',
    cada grupo ordenado por preparacion_en (o creado_en si falta) y desempate por pedido_id.
    """
    if not pedidos:
        return []

    return sorted(
        pedidos,
        key=lambda p: (
            0 if p.get("tipo") == "recojo" else 1,
            p.get("preparacion_en") or p.get("creado_en"),
            p.get("pedido_id") or 0
        )
    )


def obtener_cola(dao=None):
    """Datos de la cola del staff (4 columnas): pendientes, por cobrar, en cocina, listos.
    En cocina y listos van primero los de recojo (Fase 3.6).
    En pendientes y por cobrar se mantiene el orden por llegada.
    """
    dao = dao or pedido_dao_default
    filas = dao.listar_cola()

    cola = {"pendientes": [], "por_cobrar": [], "en_cocina": [], "listos": [], "entregados": []}
    for fila in filas:
        fila = dict(fila)
        fila["es_recojo"] = fila["tipo"] == "recojo"
        if fila["estado"] == "pendiente":
            cola["pendientes"].append(fila)
        elif fila["estado"] == "aceptado" and not fila["cobrado"]:
            cola["por_cobrar"].append(fila)
        elif fila["estado"] == "en_preparacion":
            cola["en_cocina"].append(fila)
        elif fila["estado"] == "listo":
            cola["listos"].append(fila)
        elif fila["estado"] == "entregado":
            cola["entregados"].append(fila)
        elif fila["estado"] == "aceptado":
            cola["por_cobrar"].append(fila)

    # Fase 3.7: En 'por_cobrar', los pedidos con comprobante recibido van primero
    cola["por_cobrar"].sort(
        key=lambda p: (
            0 if p.get("tiene_comprobante") else 1,
            p.get("creado_en") or p.get("preparacion_en"),
            p.get("pedido_id") or 0
        )
    )

    # Fase 3.6: Recojo primero en 'en_cocina' y 'listos'
    cola["en_cocina"] = ordenar_pedidos_cocina_y_listos(cola["en_cocina"])
    cola["listos"] = ordenar_pedidos_cocina_y_listos(cola["listos"])

    return cola


def obtener_cocina(dao=None, config_dao=None):
    """Tablero de cocina: pedidos en preparación con minutos transcurridos."""
    dao = dao or pedido_dao_default
    config_dao = config_dao or config_dao_default

    config = obtener_config(config_dao)
    from app.utils import ahora_local
    ahora = ahora_local()

    filas = dao.listar_cocina()

    cocina = []
    for fila in filas:
        fila = dict(fila)
        inicio = fila["preparacion_en"]
        minutos = 0
        if inicio is not None:
            minutos = int((ahora - inicio).total_seconds() // 60)
        fila["minutos"] = minutos
        fila["atrasado"] = inicio is not None and minutos >= config["umbral_preparacion_min"]
        cocina.append(fila)
    return ordenar_pedidos_cocina_y_listos(cocina)


def obtener_pedido_publico(token, dao=None, config_dao=None, comprobante_dao=None):
    """Datos del pedido para la página del cliente."""
    dao = dao or pedido_dao_default
    config_dao = config_dao or config_dao_default
    cdao = comprobante_dao or comprobante_dao_default

    pedido = dao.obtener_pedido_publico(token)
    if not pedido:
        return None

    pedido["lineas"] = dao.obtener_lineas_publicas(pedido["pedido_id"])
    if pedido["estado"] == "aceptado" and not pedido["cobrado"]:
        config = obtener_config(config_dao)
        pedido["instrucciones_pago"] = {
            "yape_numero": config["yape_numero"],
            "yape_titular": config["yape_titular"],
            "mensaje_pago": config["mensaje_pago"],
            "total": float(pedido["total"]),
        }
    else:
        pedido["instrucciones_pago"] = None

    # Último comprobante del cliente (Fase 3.7)
    pedido["comprobante"] = cdao.obtener_ultimo_por_pedido(pedido["pedido_id"])
    return pedido


# ---------------------------------------------------------------- comprobantes (Fase 3.7)

def adjuntar_comprobante(token, archivo, dao=None, comprobante_dao=None):
    """Adjunta un comprobante de pago subido por el cliente."""
    dao = dao or pedido_dao_default
    cdao = comprobante_dao or comprobante_dao_default

    pedido = dao.obtener_pedido_publico(token)
    if not pedido:
        raise ValueError("El pedido no existe o el enlace no es válido.")

    if pedido["estado"] != "aceptado" or pedido["cobrado"]:
        raise ValueError("Solo se pueden adjuntar comprobantes a pedidos aceptados pendientes de cobro.")

    pendientes = cdao.contar_pendientes_por_pedido(pedido["pedido_id"])
    if pendientes >= 3:
        raise ValueError("Ya tienes 3 comprobantes pendientes de revisión. Por favor espera a que el personal los verifique.")

    # Procesar y optimizar imagen con Pillow (máx 1200px, JPEG q70, sin EXIF)
    datos_img = servicio_archivos.procesar_imagen_comprobante(archivo)

    return cdao.insertar(
        pedido["pedido_id"],
        datos_img["contenido"],
        datos_img["tipo_mime"],
        datos_img["bytes"]
    )


def confirmar_pago_comprobante(pedido_id, comprobante_id, personal_id, medio="yape", dao=None, comprobante_dao=None):
    """El staff confirma el pago tras verificar en su Yape real:
    Registra el pago por el saldo completo, aprueba el comprobante y el pedido pasa a en_preparacion.
    """
    dao = dao or pedido_dao_default
    cdao = comprobante_dao or comprobante_dao_default

    resumen = dao.obtener_resumen(pedido_id)
    if not resumen:
        raise ValueError("El pedido no existe.")

    total = float(resumen["total"] or 0)
    pagado = float(resumen["pagado"] or 0)
    saldo = round(total - pagado, 2)

    if saldo <= 0:
        raise ValueError("El pedido ya está completamente cobrado.")

    # 1. Registrar pago por el saldo pendiente (transiciona el recojo a en_preparacion si queda cobrado)
    pago_res = registrar_pago(
        pedido_id=pedido_id,
        medio=medio,
        monto=saldo,
        referencia="Comprobante verificado",
        personal_id=personal_id,
        dao=dao
    )

    # 2. Aprobar comprobante si existe
    if comprobante_id:
        cdao.actualizar_estado(comprobante_id, "aprobado", revisado_por=personal_id)

    return pago_res


def cobrar_efectivo_completo(pedido_id, personal_id, dao=None):
    """Registra el cobro completo en efectivo por el staff."""
    return confirmar_pago_comprobante(pedido_id, None, personal_id, medio="efectivo", dao=dao)


def obtener_comprobante(comprobante_id, comprobante_dao=None):
    """Obtiene un comprobante completo por ID para servir la imagen al staff."""
    cdao = comprobante_dao or comprobante_dao_default
    return cdao.obtener_por_id(comprobante_id)


def limpiar_comprobantes_antiguos(dias=30, comprobante_dao=None):
    """Elimina comprobantes de pedidos cerrados con más de N días."""
    cdao = comprobante_dao or comprobante_dao_default
    return cdao.limpiar_antiguos(dias=dias)


def rechazar_comprobante(comprobante_id, motivo=None, personal_id=None, comprobante_dao=None):
    """Rechaza un comprobante; el motivo es opcional."""
    cdao = comprobante_dao or comprobante_dao_default
    motivo_limpio = (motivo or "").strip() or None
    if motivo_limpio and len(motivo_limpio) > 200:
        raise ValueError("El motivo del rechazo es demasiado largo (máximo 200 caracteres).")

    return cdao.actualizar_estado(comprobante_id, "rechazado", revisado_por=personal_id, motivo_rechazo=motivo_limpio)

