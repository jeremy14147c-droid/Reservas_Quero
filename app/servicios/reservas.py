"""Servicio de negocio para las reservas (toda la lógica vive aquí, no en las rutas).
Reglas de AGENTS.md sección 7:
- Estados: pendiente -> confirmada | rechazada | cancelada ; confirmada -> llego | no_llego | cancelada ;
  llego -> finalizada. Los estados finales no cambian.
- La web usa fn_hay_cupo como filtro DURO (la hora llena no se puede enviar).
- El staff NUNCA queda bloqueado por el cupo: se advierte y puede forzar (excede_cupo = TRUE).
- Tolerancia: es solo una alerta visual; el staff decide liberar o cambiar la hora.
- Lo calculado (carga del día, niveles) sale de las funciones SQL a través del DAO, no de Python.
- Fase 3.16: el staff puede liberar una mesa (confirmada -> cancelada, llego -> finalizada)
  y modificar una reserva aceptada (hora, personas, duración manual y nota).

Excepciones que las rutas traducen a mensajes claros (nunca 500):
- ValueError (o CupoNoDisponible, que hereda de él): validación de datos o de negocio.
"""
import logging
from datetime import date, datetime, time, timedelta
import psycopg

from app.dao.reserva_dao import ReservaDAO
from app.dao.cliente_dao import ClienteDAO
from app.dao.config_dao import ConfigDAO
from app.dao.dia_abierto_dao import DiaAbiertoDAO
from app.utils import normalizar_telefono, generar_codigo_reserva, formato_hora_12h, hoy, ahora_local, ZONA_HORARIA_LIMA
from app.servicios import clientes as servicio_clientes
from app.servicios import dias_atencion as servicio_dias
from app.config import Config

# Instancias por defecto de los DAOs
reserva_dao_default = ReservaDAO()
cliente_dao_default = ClienteDAO()
config_dao_default = ConfigDAO()
dia_abierto_dao_default = DiaAbiertoDAO()

logger = logging.getLogger(__name__)

# Transiciones permitidas (única fuente de verdad de los estados)
TRANSICIONES_VALIDAS = {
    "pendiente": {"confirmada", "rechazada", "cancelada"},
    "confirmada": {"llego", "no_llego", "cancelada"},
    "llego": {"finalizada"},
}

# Duración manual en mesa (Fase 3.16): múltiplos de 5 entre 15 y 480 minutos.
DURACION_MANUAL_MIN = 15
DURACION_MANUAL_MAX = 480
MOTIVO_LIBERAR_POR_DEFECTO = "Liberada por el staff"


class CupoNoDisponible(ValueError):
    """No hay cupo para la reserva en la hora pedida.
    Para la web es un rechazo final; para el staff es una advertencia que permite forzar.
    """


# ---------------------------------------------------------------- configuración

def obtener_config(config_dao=None):
    """Config del local (fila única de config_local)."""
    config_dao = config_dao or config_dao_default
    return config_dao.obtener()


# ---------------------------------------------------------------- validaciones

def validar_fecha(fecha_str, config_dao=None):
    """Convierte el texto de fecha (YYYY-MM-DD) y valida que esté entre hoy y hoy + dias_max_anticipacion."""
    config_dao = config_dao or config_dao_default
    try:
        fecha = datetime.strptime(str(fecha_str), "%Y-%m-%d").date()
    except (ValueError, TypeError):
        raise ValueError("La fecha tiene un formato inválido.")
    config = obtener_config(config_dao)
    maximo = hoy() + timedelta(days=config["dias_max_anticipacion"])
    if fecha < hoy():
        raise ValueError("La fecha no puede ser anterior a hoy. Elige una fecha futura.")
    if fecha > maximo:
        raise ValueError(
            f"Solo se puede reservar hasta {config['dias_max_anticipacion']} día(s) de anticipación."
        )
    return fecha


def validar_personas(personas_str, config_dao=None, maximo=None):
    """Las personas deben ser un entero positivo.

    `maximo=None` significa sin tope (el staff puede crear grupos grandes).
    La web pasa `config_local.max_personas_reserva`.
    """
    config_dao = config_dao or config_dao_default
    try:
        personas = int(personas_str)
    except (ValueError, TypeError):
        raise ValueError("La cantidad de personas es inválida.")
    if personas < 1:
        raise ValueError("La reserva debe ser para al menos 1 persona.")
    if maximo is not None and personas > maximo:
        raise ValueError(
            f"Para grupos de más de {maximo} personas escríbenos por WhatsApp o llámanos al local."
        )
    return personas


def validar_hora_en_franjas(fecha, hora_str, dao=None, config_dao=None):
    """La hora debe coincidir con el inicio de una franja del horario del local ese día."""
    dao = dao or reserva_dao_default
    hora = _a_hora(hora_str)
    if hora is None:
        raise ValueError("La hora tiene un formato inválido.")
    franjas = dao.consultar_carga_dia(fecha)
    horarios = [f["franja_inicio"] for f in franjas]
    if not horarios:
        raise ValueError("No hay franjas de atención para esa fecha. Revisa el horario del local.")
    if hora not in horarios:
        raise ValueError("La hora elegida está fuera del horario de atención o no coincide con una franja.")
    return hora


def _a_hora(valor):
    """Convierte 'HH:MM' (texto) a un objeto time, o devuelve el time que ya llegó."""
    if isinstance(valor, time):
        return valor
    try:
        partes = str(valor).strip().split(":")
        return time(int(partes[0]), int(partes[1]))
    except (ValueError, IndexError, TypeError):
        return None


def validar_duracion_manual(valor):
    """Duración manual en mesa (Fase 3.16).

    - None, "" o 0 significan "volver a la duración automática" y devuelven None.
    - Solo se aceptan enteros múltiplos de 5 entre 15 y 480 minutos.
    """
    if valor is None:
        return None
    if isinstance(valor, bool):
        raise ValueError("La duración debe ser un número entero de minutos (múltiplo de 5).")
    if isinstance(valor, str):
        valor = valor.strip()
        if valor == "":
            return None
    if isinstance(valor, float):
        if not valor.is_integer():
            raise ValueError("La duración debe ser un número entero de minutos (múltiplo de 5).")
        valor = int(valor)
    try:
        duracion = int(valor)
    except (TypeError, ValueError):
        raise ValueError("La duración debe ser un número entero de minutos (múltiplo de 5).")
    if duracion == 0:
        return None
    if (duracion < DURACION_MANUAL_MIN or duracion > DURACION_MANUAL_MAX
            or duracion % 5 != 0):
        raise ValueError(
            f"La duración debe ser un múltiplo de 5 entre {DURACION_MANUAL_MIN} "
            f"y {DURACION_MANUAL_MAX} minutos."
        )
    return duracion


def franja_reservable(fecha, hora_inicio, minutos_franja, ahora, canal="web", anticipacion_min=30):
    """Regla pura sin base de datos que determina si una franja es reservable.
    - Días futuros: siempre reservable (True, None).
    - Días pasados: nunca reservable (False, "Ese día ya pasó.").
    - Mismo día:
        - Web: reservable si hora_inicio >= ahora + anticipacion_min.
        - Staff: reservable si el fin de la franja > ahora (permite franja en curso).
    Retorna (reservable: bool, motivo: str | None).
    """
    if isinstance(fecha, str):
        fecha = datetime.strptime(fecha, "%Y-%m-%d").date()
    hora = _a_hora(hora_inicio)
    if hora is None:
        return False, "Formato de hora inválido."

    dia_ahora = ahora.date()
    if fecha < dia_ahora:
        return False, "Ese día ya pasó."
    if fecha > dia_ahora:
        return True, None

    tz = ahora.tzinfo
    inicio_dt = datetime.combine(fecha, hora, tzinfo=tz)

    if canal == "web":
        limite = ahora + timedelta(minutes=anticipacion_min)
        if inicio_dt < limite:
            return (
                False,
                f"Esa hora ya pasó. Elige una hora posterior; se necesitan al menos {anticipacion_min} min de anticipación.",
            )
        return True, None

    # canal staff
    fin_dt = inicio_dt + timedelta(minutes=minutos_franja)
    if fin_dt <= ahora:
        return False, "Esa franja horaria ya terminó."
    return True, None


# ---------------------------------------------------------------- cupo (funciones SQL)

def hay_cupo(fecha, hora, personas, excluir_reserva=None, duracion=None, dao=None):
    """Consulta directo a fn_hay_cupo de schema.sql a través del DAO.

    `duracion=None` usa la duración automática por tamaño del grupo. Un entero
    (Fase 3.16) usa la duración efectiva de la reserva que se crea o modifica.
    """
    dao = dao or reserva_dao_default
    if duracion is None:
        # Llamada clásica de 4 argumentos (compatibilidad con la web y con DAOs de prueba).
        return dao.hay_cupo(fecha, hora, personas, excluir_reserva)
    return dao.hay_cupo(fecha, hora, personas, excluir_reserva, duracion)


def carga_dia(fecha, excluir_reserva=None, dao=None):
    """Consulta directo a fn_carga_dia de schema.sql a través del DAO."""
    dao = dao or reserva_dao_default
    return dao.consultar_carga_dia(fecha, excluir_reserva)


# ---------------------------------------------------------------- vencimiento automático (AGENTS.md sección 7)

def liberar_reservas_vencidas(ahora=None, dao=None, config_dao=None):
    """Cierra de forma automática y perezosa las reservas vencidas:
    - pendiente cuya hora + margen_vencimiento_min ya pasó -> rechazada
      ('Vencida: nadie la atendió a tiempo')
    - confirmada cuya ocupación de mesa terminó -> no_llego ('Automático: no se registró la llegada')
    - llego no cambia.
    El margen sale de config_local y permite que el staff confirme a tiempo.
    Devuelve un diccionario con el total y desglose de cerradas.
    """
    dao = dao or reserva_dao_default
    config_dao = config_dao or config_dao_default
    ahora = ahora or ahora_local()
    config = obtener_config(config_dao)
    margen = max(0, int(config.get("margen_vencimiento_min", 15) or 0))
    rechazadas = dao.liberar_pendientes_vencidas(ahora, margen)
    no_llegaron = dao.liberar_confirmadas_vencidas(ahora)
    total = rechazadas + no_llegaron
    if total:
        logger.info(
            "reservas vencidas cerradas pendientes_rechazadas=%s confirmadas_no_llego=%s total=%s",
            rechazadas,
            no_llegaron,
            total,
        )
    return {
        "pendientes_rechazadas": rechazadas,
        "confirmadas_no_llego": no_llegaron,
        "total": total,
    }


def pendientes_otros_dias(fecha, dao=None):
    """Resumen de solicitudes pendientes que no pertenecen al día visible.
    La pizarra lo usa para avisar que hay trabajo pendiente en otras fechas."""
    dao = dao or reserva_dao_default
    fila = dao.contar_pendientes_otros_dias(fecha) or {}
    total = int(fila.get("total") or 0)
    return {
        "total": total,
        "fecha_mas_cercana": fila.get("fecha_mas_cercana") if total else None,
    }


# ---------------------------------------------------------------- semáforo público

def horarios_con_semaforo(fecha, dao=None, config_dao=None, ahora=None,
                          dia_abierto_dao=None):
    """Lista de franjas del día con el semáforo del cliente: disponible / pocas / lleno,
    e indicador de si la franja ya pasó ('pasada') o el día está cerrado ('cerrado').
    """
    dao = dao or reserva_dao_default
    config_dao = config_dao or config_dao_default
    dia_abierto_dao = dia_abierto_dao or dia_abierto_dao_default
    ahora = ahora or ahora_local()

    # Vencimiento perezoso
    liberar_reservas_vencidas(ahora=ahora, dao=dao, config_dao=config_dao)

    config = obtener_config(config_dao)
    dia_cerrado = not servicio_dias.esta_abierto(fecha, dao=dia_abierto_dao)
    anticipacion_min = config.get("anticipacion_min_min", 30)
    franja_min = config.get("franja_min", 30)

    resultado = []
    for franja in carga_dia(fecha, dao=dao):
        personas_libres = franja["personas_libres"]
        mesas_libres = franja["mesas_libres"]
        if personas_libres <= 0 or mesas_libres <= 0:
            semaforo = "lleno"
        else:
            limite_personas = franja["limite_personas"] or 0
            ocupacion = 0.0
            if limite_personas:
                ocupacion = max(ocupacion, franja["personas"] / limite_personas * 100)
            semaforo = "pocas" if ocupacion >= (100 - Config.PORC_POCAS) else "disponible"

        hora_inicio = franja["franja_inicio"]
        reservable, _ = franja_reservable(
            fecha,
            hora_inicio,
            franja_min,
            ahora,
            canal="web",
            anticipacion_min=anticipacion_min,
        )
        pasada = not reservable

        resultado.append({
            "hora": hora_inicio,
            "hora_12h": formato_hora_12h(hora_inicio),
            "semaforo": semaforo,
            "disponible": (semaforo != "lleno") and not pasada and not dia_cerrado,
            "pasada": pasada,
            "cerrado": dia_cerrado,
        })
    return resultado


# ---------------------------------------------------------------- creación

def _datos_comunes_validados(datos, exigir_consentimiento=True, config_dao=None, max_personas=None):
    """Validaciones compartidas por la web y el staff."""
    config_dao = config_dao or config_dao_default
    nombre = (datos.get("nombre") or "").strip()
    if not nombre:
        raise ValueError("El nombre del cliente es obligatorio.")
    if len(nombre) > 100:
        raise ValueError("El nombre es demasiado largo (máximo 100 caracteres).")

    telefono = normalizar_telefono(datos.get("telefono"))
    if not telefono:
        raise ValueError("El teléfono debe ser un número de 9 dígitos que empiece en 9 (celular de Perú).")

    correo = (datos.get("correo") or "").strip() or None
    if correo and ("@" not in correo or len(correo) > 120):
        raise ValueError("El correo es opcional, pero si se escribe debe ser válido.")

    if exigir_consentimiento and not datos.get("acepta_datos"):
        raise ValueError("Se necesita tu consentimiento para tratar los datos de la reserva.")

    fecha = validar_fecha(datos.get("fecha"), config_dao=config_dao)
    personas = validar_personas(datos.get("personas"), config_dao=config_dao, maximo=max_personas)
    return nombre, telefono, correo, fecha, personas


def _generar_codigo_unico(dao=None):
    """Genera un código de reserva (Q-XXXXXX) comprobando que no exista ya."""
    dao = dao or reserva_dao_default
    for _ in range(15):
        codigo = generar_codigo_reserva()
        if not dao.existe_codigo(codigo):
            return codigo
    raise ValueError("No se pudo generar un código de reserva. Intenta nuevamente.")


def _rechazo_por_reserva_duplicada(cliente_id, fecha, hora, dao=None):
    """Mensaje claro si el cliente ya tiene una reserva activa a esa fecha y hora."""
    dao = dao or reserva_dao_default
    existe = dao.existe_activa_cliente(cliente_id, fecha, hora)
    if existe:
        raise ValueError(
            "Este cliente ya tiene una reserva activa para esa fecha y hora. "
            "Puede cambiar la hora desde su tarjeta o cancelarla primero."
        )


def crear_reserva_web(datos, ahora=None, dao=None, cliente_dao=None, config_dao=None,
                      dia_abierto_dao=None):
    """Crea una reserva pedida por la web: nace 'pendiente' y NO cuenta para la capacidad.
    El cupo es un filtro duro y el tope de reservas por teléfono en 24 h se aplica aquí.
    """
    dao = dao or reserva_dao_default
    cliente_dao = cliente_dao or cliente_dao_default
    config_dao = config_dao or config_dao_default
    dia_abierto_dao = dia_abierto_dao or dia_abierto_dao_default
    ahora = ahora or ahora_local()

    config = obtener_config(config_dao)
    # El interruptor "Local abierto" de Administración también bloquea la web:
    # el staff puede seguir creando reservas, pero el cliente no.
    if not config.get("abierto", True):
        raise ValueError(
            "El local está cerrado en este momento. No se pueden hacer reservas por la web; "
            "vuelve cuando abramos."
        )

    nombre, telefono, correo, fecha, personas = _datos_comunes_validados(
        datos, config_dao=config_dao, max_personas=config.get("max_personas_reserva", 15)
    )
    # Fase 3.12: por defecto los días están cerrados. La web solo reserva
    # en los días que la administradora abrió explícitamente.
    if not servicio_dias.esta_abierto(fecha, dao=dia_abierto_dao):
        raise ValueError(
            "Ese día el local no atiende. Elige otra fecha disponible."
        )
    hora = validar_hora_en_franjas(fecha, datos.get("hora"), dao=dao, config_dao=config_dao)

    anticipacion_min = config.get("anticipacion_min_min", 30)
    franja_min = config.get("franja_min", 30)
    reservable, motivo_reservable = franja_reservable(
        fecha, hora, franja_min, ahora, canal="web", anticipacion_min=anticipacion_min
    )
    if not reservable:
        raise ValueError(motivo_reservable)

    nota = (datos.get("nota") or "").strip() or None
    if nota and len(nota) > 300:
        raise ValueError("La nota es demasiado larga (máximo 300 caracteres).")

    # Filtro duro de cupo para la web
    if not hay_cupo(fecha, hora, personas, dao=dao):
        raise CupoNoDisponible(
            "Lo sentimos: esa hora ya está llena. Elige otro horario disponible."
        )

    # Reutilizar ficha del cliente (nunca sobrescribe sus datos)
    cliente = servicio_clientes.obtener_o_crear_cliente(nombre, telefono, correo, dao=cliente_dao)

    # Tope de reservas web por teléfono en las últimas 24 h
    config = obtener_config(config_dao)
    contador = servicio_clientes.reservas_web_24h(cliente["cliente_id"], dao=cliente_dao)
    if contador >= config["max_reservas_web_por_telefono"]:
        raise ValueError(
            "Este teléfono ya alcanzó el límite de reservas por la web en las últimas 24 horas. "
            "Llámanos o escríbenos por WhatsApp para atender tu solicitud."
        )

    _rechazo_por_reserva_duplicada(cliente["cliente_id"], fecha, hora, dao=dao)

    try:
        return dao.insertar({
            "codigo": _generar_codigo_unico(dao),
            "cliente_id": cliente["cliente_id"],
            "fecha": fecha,
            "hora": hora,
            "cantidad_personas": personas,
            "estado": "pendiente",
            "canal": "web",
            "nota": nota,
            "excede_cupo": False
        })
    except Exception as e:
        if isinstance(e, psycopg.errors.UniqueViolation) or getattr(e, "pgcode", None) == "23505":
            _rechazo_por_reserva_duplicada(cliente["cliente_id"], fecha, hora, dao=dao)
        raise ValueError("No se pudo registrar la reserva. Verifica los datos e intenta nuevamente.")


def crear_reserva_staff(datos, personal_id, forzar=False, ahora=None, dao=None, cliente_dao=None, config_dao=None):
    """Crea una reserva desde el staff: nace 'confirmada'."""
    dao = dao or reserva_dao_default
    cliente_dao = cliente_dao or cliente_dao_default
    config_dao = config_dao or config_dao_default
    ahora = ahora or ahora_local()

    nombre, telefono, correo, fecha, personas = _datos_comunes_validados(datos, exigir_consentimiento=False, config_dao=config_dao)
    hora = validar_hora_en_franjas(fecha, datos.get("hora"), dao=dao, config_dao=config_dao)

    config = obtener_config(config_dao)
    franja_min = config.get("franja_min", 30)
    reservable, motivo_reservable = franja_reservable(
        fecha, hora, franja_min, ahora, canal="staff"
    )
    if not reservable:
        raise ValueError(motivo_reservable)

    nota = (datos.get("nota") or "").strip() or None
    if nota and len(nota) > 300:
        raise ValueError("La nota es demasiado larga (máximo 300 caracteres).")

    cliente = servicio_clientes.obtener_o_crear_cliente(nombre, telefono, correo, dao=cliente_dao)
    _rechazo_por_reserva_duplicada(cliente["cliente_id"], fecha, hora, dao=dao)

    forzado = False
    if not hay_cupo(fecha, hora, personas, dao=dao):
        if not forzar:
            raise CupoNoDisponible(
                f"ATENCIÓN: no hay cupo para {personas} persona(s) a las {_hora_txt(hora)} el {fecha.isoformat()}. "
                "Puedes forzar la reserva si la dueña lo autoriza."
            )
        forzado = True

    try:
        reserva = dao.insertar({
            "codigo": _generar_codigo_unico(dao),
            "cliente_id": cliente["cliente_id"],
            "fecha": fecha,
            "hora": hora,
            "cantidad_personas": personas,
            "estado": "confirmada",
            "canal": "staff",
            "excede_cupo": forzado,
            "nota": nota,
            "creado_por": personal_id
        })
    except Exception as e:
        if isinstance(e, psycopg.errors.UniqueViolation) or getattr(e, "pgcode", None) == "23505":
            _rechazo_por_reserva_duplicada(cliente["cliente_id"], fecha, hora, dao=dao)
        raise ValueError("No se pudo registrar la reserva. Verifica los datos e intenta nuevamente.")

    if forzado:
        logger.warning(
            "reserva forzada con excede_cupo=True codigo=%s personal_id=%s",
            reserva.get("codigo"),
            personal_id,
        )
    return reserva


# ---------------------------------------------------------------- transiciones

def transicion_reserva(reserva_id, nuevo_estado, motivo=None, excede_cupo=None, dao=None):
    """ÚNICA función que cambia el estado de una reserva. Rechaza las transiciones inválidas."""
    dao = dao or reserva_dao_default
    reserva = dao.buscar_por_id(reserva_id)
    if not reserva:
        raise ValueError("La reserva no existe.")

    estado_actual = reserva["estado"]
    if estado_actual not in TRANSICIONES_VALIDAS:
        raise ValueError(
            f"La reserva ya está en el estado final '{estado_actual}'; no se puede cambiar."
        )
    if nuevo_estado not in TRANSICIONES_VALIDAS[estado_actual]:
        raise ValueError(f"No se puede pasar de '{estado_actual}' a '{nuevo_estado}'.")

    motivo_txt = (motivo or "").strip() or None
    if motivo_txt and len(motivo_txt) > 200:
        raise ValueError("El motivo es demasiado largo (máximo 200 caracteres).")

    return dao.actualizar_estado(reserva_id, nuevo_estado, motivo=motivo_txt, excede_cupo=excede_cupo)


def confirmar_reserva(reserva_id, forzar=False, dao=None, personal_id=None):
    """Confirma una solicitud (la reserva pasa a ocupar capacidad)."""
    dao = dao or reserva_dao_default
    reserva = dao.buscar_por_id(reserva_id)
    if not reserva:
        raise ValueError("La reserva no existe.")

    if reserva["estado"] == "pendiente":
        if not hay_cupo(reserva["fecha"], reserva["hora"], reserva["cantidad_personas"], dao=dao):
            if not forzar:
                raise CupoNoDisponible(
                    "ATENCIÓN: confirmar esta solicitud ya no cabe en el cupo. Puedes forzarla "
                    "y quedará marcada con excede_cupo."
                )
            resultado = transicion_reserva(reserva_id, "confirmada", excede_cupo=True, dao=dao)
            logger.warning(
                "reserva forzada con excede_cupo=True codigo=%s personal_id=%s",
                reserva.get("codigo"),
                personal_id,
            )
            return resultado

    return transicion_reserva(reserva_id, "confirmada", dao=dao)


def rechazar_reserva(reserva_id, motivo=None, dao=None):
    return transicion_reserva(reserva_id, "rechazada", motivo=motivo, dao=dao)


def rechazar_pendientes_del_dia(fecha, motivo=None, dao=None):
    """Rechaza SOLO las solicitudes pendientes de una fecha.

    Cada reserva pasa por `transicion_reserva` (no se saltan reglas).
    Devuelve cuántas se rechazaron.
    """
    dao = dao or reserva_dao_default
    pendientes = dao.listar_pendientes_del_dia(fecha)
    for fila in pendientes:
        transicion_reserva(fila["reserva_id"], "rechazada", motivo=motivo, dao=dao)
    return len(pendientes)


def cancelar_reserva(reserva_id, motivo=None, dao=None):
    return transicion_reserva(reserva_id, "cancelada", motivo=motivo, dao=dao)


def marcar_llego(reserva_id, dao=None):
    return transicion_reserva(reserva_id, "llego", dao=dao)


def marcar_no_llego(reserva_id, dao=None):
    return transicion_reserva(reserva_id, "no_llego", dao=dao)


def liberar_reserva(reserva_id, motivo=None, personal_id=None, dao=None):
    """Libera la mesa de una reserva aceptada (Fase 3.16).

    - `confirmada` -> `cancelada` (motivo por defecto "Liberada por el staff").
    - `llego` -> `finalizada` (el grupo ya se fue; libera el cupo al instante).
    Cualquier otro estado lanza un error claro: no se libera lo que no ocupa mesa.
    """
    dao = dao or reserva_dao_default
    reserva = dao.buscar_por_id(reserva_id)
    if not reserva:
        raise ValueError("La reserva no existe.")

    estado_actual = reserva["estado"]
    if estado_actual == "confirmada":
        motivo_txt = (motivo or "").strip() or MOTIVO_LIBERAR_POR_DEFECTO
        resultado = transicion_reserva(reserva_id, "cancelada", motivo=motivo_txt, dao=dao)
    elif estado_actual == "llego":
        resultado = transicion_reserva(reserva_id, "finalizada", dao=dao)
    else:
        raise ValueError(
            "Solo se puede liberar una reserva confirmada o con el cliente ya llegado. "
            f"Esta reserva está '{estado_actual}'."
        )

    logger.info(
        "reserva liberada codigo=%s estado_anterior=%s personal_id=%s",
        reserva.get("codigo"),
        estado_actual,
        personal_id,
    )
    return resultado


# ---------------------------------------------------------------- cambiar hora

def cambiar_hora(reserva_id, nueva_hora_str, forzar=False, ahora=None, dao=None, config_dao=None, personal_id=None):
    """Cambia la hora de una reserva CONFIRMADA."""
    dao = dao or reserva_dao_default
    config_dao = config_dao or config_dao_default
    ahora = ahora or ahora_local()

    reserva = dao.buscar_por_id(reserva_id)
    if not reserva:
        raise ValueError("La reserva no existe.")
    if reserva["estado"] != "confirmada":
        raise ValueError(
            "Solo se puede cambiar la hora de una reserva confirmada. "
            "Confírmala primero (o crea una reserva nueva si quedó liberada)."
        )

    nueva_hora = validar_hora_en_franjas(reserva["fecha"], nueva_hora_str, dao=dao, config_dao=config_dao)
    if nueva_hora == reserva["hora"]:
        raise ValueError("La hora elegida es la misma que ya tiene la reserva.")

    config = obtener_config(config_dao)
    franja_min = config.get("franja_min", 30)
    reservable, motivo_reservable = franja_reservable(
        reserva["fecha"], nueva_hora, franja_min, ahora, canal="staff"
    )
    if not reservable:
        raise ValueError(motivo_reservable)

    _rechazo_por_reserva_duplicada(reserva["cliente_id"], reserva["fecha"], nueva_hora, dao=dao)

    forzado = False
    if not hay_cupo(reserva["fecha"], nueva_hora, reserva["cantidad_personas"],
                    excluir_reserva=reserva_id, duracion=reserva.get("duracion_manual_min"),
                    dao=dao):
        if not forzar:
            raise CupoNoDisponible(
                f"ATENCIÓN: mover la reserva a las {_hora_txt(nueva_hora)} supera el cupo. "
                "Puedes forzar el cambio si la dueña lo autoriza."
            )
        forzado = True

    resultado = dao.actualizar_hora(
        reserva_id,
        nueva_hora,
        hora_anterior=reserva["hora"],
        excede_cupo=forzado,
    )
    if forzado:
        logger.warning(
            "reserva forzada con excede_cupo=True codigo=%s personal_id=%s",
            reserva.get("codigo"),
            personal_id,
        )
    return resultado


def modificar_reserva(reserva_id, datos, forzar=False, personal_id=None, ahora=None,
                      dao=None, config_dao=None):
    """Modifica una reserva aceptada (Fase 3.16).

    Estados permitidos: `confirmada` y `llego`.
    - En `confirmada` se puede cambiar hora, personas, duración en mesa y nota.
    - En `llego` solo personas, duración y nota (la hora no: el grupo ya está sentado).
    - `duracion_min` vacío, 0 o None vuelve a la duración automática.
    - Si el cambio afecta la ocupación, se verifica el cupo excluyendo la propia
      reserva y con la duración efectiva; el staff puede forzar (excede_cupo = TRUE).
    """
    dao = dao or reserva_dao_default
    config_dao = config_dao or config_dao_default
    ahora = ahora or ahora_local()
    datos = datos or {}

    reserva = dao.buscar_por_id(reserva_id)
    if not reserva:
        raise ValueError("La reserva no existe.")
    estado = reserva["estado"]
    if estado not in ("confirmada", "llego"):
        raise ValueError(
            "Solo se puede modificar una reserva confirmada o con el cliente ya llegado. "
            f"Esta reserva está '{estado}'."
        )

    hora_actual = reserva["hora"]
    hora_actual = hora_actual if isinstance(hora_actual, time) else _a_hora(hora_actual)
    personas_actual = reserva["cantidad_personas"]
    duracion_actual = reserva.get("duracion_manual_min")
    nota_actual = (reserva.get("nota") or "").strip() or None

    # ---------------- hora (solo si la reserva sigue confirmada) ----------------
    nueva_hora = hora_actual
    hora_solicitada = datos.get("hora")
    if hora_solicitada not in (None, ""):
        hora_parseada = _a_hora(hora_solicitada)
        if hora_parseada is None:
            raise ValueError("La hora tiene un formato inválido.")
        if hora_parseada != hora_actual:
            if estado != "confirmada":
                raise ValueError(
                    "La hora no se puede cambiar cuando el cliente ya llegó. "
                    "Solo puedes modificar personas, duración y nota."
                )
            nueva_hora = validar_hora_en_franjas(
                reserva["fecha"], hora_solicitada, dao=dao, config_dao=config_dao
            )
            config = obtener_config(config_dao)
            franja_min = config.get("franja_min", 30)
            reservable, motivo_reservable = franja_reservable(
                reserva["fecha"], nueva_hora, franja_min, ahora, canal="staff"
            )
            if not reservable:
                raise ValueError(motivo_reservable)
            _rechazo_por_reserva_duplicada(
                reserva["cliente_id"], reserva["fecha"], nueva_hora, dao=dao
            )

    # ---------------- personas ----------------
    if datos.get("cantidad_personas") not in (None, ""):
        personas_nuevas = validar_personas(datos.get("cantidad_personas"), config_dao=config_dao)
    else:
        personas_nuevas = personas_actual

    # ---------------- duración manual ----------------
    if "duracion_min" in datos:
        duracion_nueva = validar_duracion_manual(datos.get("duracion_min"))
    else:
        duracion_nueva = duracion_actual

    # ---------------- nota ----------------
    if "nota" in datos:
        nota_nueva = (datos.get("nota") or "").strip() or None
        if nota_nueva and len(nota_nueva) > 300:
            raise ValueError("La nota es demasiado larga (máximo 300 caracteres).")
    else:
        nota_nueva = nota_actual

    # ---------------- ¿hay cambios reales? ----------------
    if (nueva_hora == hora_actual and personas_nuevas == personas_actual
            and duracion_nueva == duracion_actual and nota_nueva == nota_actual):
        raise ValueError("No hay cambios que guardar.")

    # ---------------- cupo (solo si cambia la ocupación) ----------------
    cambia_ocupacion = (
        nueva_hora != hora_actual
        or personas_nuevas != personas_actual
        or duracion_nueva != duracion_actual
    )
    excede_cupo = None
    if cambia_ocupacion:
        duracion_efectiva = duracion_nueva
        if duracion_efectiva is None:
            duracion_efectiva = dao.obtener_duracion_estadia(personas_nuevas)
        if not hay_cupo(
            reserva["fecha"], nueva_hora, personas_nuevas,
            excluir_reserva=reserva_id, duracion=duracion_efectiva, dao=dao,
        ):
            if not forzar:
                raise CupoNoDisponible(
                    f"ATENCIÓN: la modificación supera el cupo a las {_hora_txt(nueva_hora)}. "
                    "Puedes forzarla si la dueña lo autoriza; quedará marcada como FORZADA."
                )
            excede_cupo = True
        else:
            excede_cupo = False

    resultado = dao.modificar(
        reserva_id,
        hora=nueva_hora,
        hora_anterior=reserva["hora"] if nueva_hora != hora_actual else None,
        cantidad_personas=personas_nuevas,
        duracion_manual_min=duracion_nueva,
        nota=nota_nueva,
        excede_cupo=excede_cupo,
    )
    if excede_cupo:
        logger.warning(
            "reserva forzada con excede_cupo=True codigo=%s personal_id=%s",
            reserva.get("codigo"),
            personal_id,
        )
    logger.info(
        "reserva modificada codigo=%s personal_id=%s hora=%s personas=%s duracion_manual_min=%s",
        reserva.get("codigo"),
        personal_id,
        nueva_hora.strftime("%H:%M") if nueva_hora else None,
        personas_nuevas,
        duracion_nueva,
    )
    return resultado


# ---------------------------------------------------------------- consultas

def _hora_txt(hora):
    return formato_hora_12h(hora)


def obtener_reserva_detalle(reserva_id, dao=None):
    """Detalle completo de una reserva para el panel."""
    dao = dao or reserva_dao_default
    return dao.obtener_detalle(reserva_id)


def obtener_reserva_publica(token, dao=None):
    """Reserva para la página de seguimiento del cliente."""
    dao = dao or reserva_dao_default
    return dao.buscar_por_token(token)


def obtener_pizarra(fecha, ver_pasadas=False, dao=None, config_dao=None, cliente_dao=None):
    """Todo lo que la pizarra digital necesita para un día.
    Para HOY, por defecto solo muestra franjas cuyo fin es posterior a la hora actual
    y las reservas que aún ocupan mesa (a menos que ver_pasadas=True).
    """
    dao = dao or reserva_dao_default
    config_dao = config_dao or config_dao_default
    cliente_dao = cliente_dao or cliente_dao_default

    ahora = ahora_local()
    # Vencimiento perezoso
    liberar_reservas_vencidas(ahora=ahora, dao=dao, config_dao=config_dao)

    config = obtener_config(config_dao)
    franjas_sql = carga_dia(fecha, dao=dao)
    tolerancia = timedelta(minutes=config["tolerancia_min"])

    reservas_del_dia = dao.listar_del_dia(fecha)

    def _fecha_hora(r):
        fecha_r = r["fecha"]
        fecha_r = fecha_r if isinstance(fecha_r, date) else datetime.strptime(fecha_r, "%Y-%m-%d").date()
        hora_r = r["hora"]
        hora_r = hora_r if isinstance(hora_r, time) else datetime.strptime(str(hora_r)[:5], "%H:%M").time()
        return datetime.combine(fecha_r, hora_r, tzinfo=ZONA_HORARIA_LIMA)

    pendientes = []
    ocupadas = []
    for r in reservas_del_dia:
        if r["estado"] == "pendiente":
            actividad = servicio_clientes.actividad_24h(r.get("cliente_id") or 0, dao=cliente_dao)
            r = dict(r)
            r["actividad_24h"] = bool(
                actividad and (actividad["pedidos_24h"] + actividad["reservas_24h"]) > 0
            )
            pendientes.append(r)
        elif r["estado"] in ("confirmada", "llego"):
            r = dict(r)
            r["atrasada"] = (
                r["estado"] == "confirmada" and ahora > _fecha_hora(r) + tolerancia
            )
            ocupadas.append(r)

    franjas = []
    fecha_dt = fecha if isinstance(fecha, date) else datetime.strptime(str(fecha), "%Y-%m-%d").date()
    for f in franjas_sql:
        ini = datetime.combine(fecha_dt, f["franja_inicio"], tzinfo=ZONA_HORARIA_LIMA)
        fin = datetime.combine(fecha_dt, f["franja_fin"], tzinfo=ZONA_HORARIA_LIMA)
        ocupan_esta = []
        for r in ocupadas:
            inicio_reserva = _fecha_hora(r)
            fin_reserva = inicio_reserva + timedelta(minutes=r["duracion_min"])
            if inicio_reserva < fin and fin_reserva > ini:
                r = dict(r)
                r["continua"] = inicio_reserva < ini
                ocupan_esta.append(r)
        franja_dict = {
            "franja_inicio": f["franja_inicio"],
            "franja_fin": f["franja_fin"],
            "reservas_totales": f["reservas"],
            "personas": f["personas"],
            "mesas": f["mesas"],
            "limite_personas": f["limite_personas"],
            "limite_mesas": f["limite_mesas"],
            "personas_libres": f["personas_libres"],
            "mesas_libres": f["mesas_libres"],
            "limita": f["limita"],
            "nivel": f["nivel"],
            "ocupan": ocupan_esta,
        }

        # Para hoy, si no se pide ver_pasadas, ocultar franjas pasadas que no tengan ocupación activa
        if fecha_dt == ahora.date() and not ver_pasadas:
            if fin <= ahora and len(ocupan_esta) == 0:
                continue

        franjas.append(franja_dict)

    franjas_ocultas = len(franjas_sql) - len(franjas)

    return {
        "fecha": fecha,
        "nombre_local": config["nombre_local"],
        "franjas": franjas,
        "pendientes": pendientes,
        "pendientes_otros_dias": pendientes_otros_dias(fecha, dao=dao),
        "franjas_ocultas": franjas_ocultas,
        "ver_pasadas": bool(ver_pasadas),
    }
