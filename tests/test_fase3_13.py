"""Pruebas de la Fase 3.13: horario de la web y vencimiento de pendientes.

Cubre:
- El pedido web solo entra si `esta_abierto_ahora(config, ahora)` (interruptor Y horario).
- La reserva web respeta solo el interruptor; puede pedirse para otro día aunque
  ahora estemos fuera del horario de atención.
- Una solicitud pendiente vence recién a `hora + margen_vencimiento_min`.
- Las pendientes se ordenan por `creado_en` (quien llegó primero).
- La pizarra avisa si hay pendientes en otros días.
- El margen se valida y se guarda desde Configuración.
"""
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.db import consultar_uno, ejecutar


ZONA_LIMA = ZoneInfo("America/Lima")
TELS_F313 = ["977313001", "977313002", "977313003", "977313004", "977313005"]


@pytest.fixture
def limpiar_f313(app):
    """Elimina los pedidos, reservas y clientes creados por estas pruebas."""
    yield
    with app.app_context():
        ejecutar(
            """DELETE FROM detalle_pedido WHERE pedido_id IN (
                SELECT p.pedido_id FROM pedido p
                JOIN cliente c ON c.cliente_id = p.cliente_id
                WHERE c.telefono = ANY(%s))""",
            (TELS_F313,),
        )
        ejecutar(
            """DELETE FROM pedido WHERE cliente_id IN (
                SELECT cliente_id FROM cliente WHERE telefono = ANY(%s))""",
            (TELS_F313,),
        )
        ejecutar(
            "DELETE FROM reserva WHERE cliente_id IN "
            "(SELECT cliente_id FROM cliente WHERE telefono = ANY(%s))",
            (TELS_F313,),
        )
        ejecutar("DELETE FROM cliente WHERE telefono = ANY(%s)", (TELS_F313,))


@pytest.fixture
def config_f313(app):
    """Restaura los campos de configuración que tocan estas pruebas."""
    with app.app_context():
        original = consultar_uno("SELECT * FROM config_local WHERE config_id = 1")
    yield original

    with app.app_context():
        ejecutar(
            "UPDATE config_local SET abierto = %s, hora_apertura = %s, hora_cierre = %s "
            "WHERE config_id = 1",
            (original["abierto"], original["hora_apertura"], original["hora_cierre"]),
        )
        if "margen_vencimiento_min" in original:
            ejecutar(
                "UPDATE config_local SET margen_vencimiento_min = %s WHERE config_id = 1",
                (original["margen_vencimiento_min"],),
            )


def _ahora(hora=18, minuto=0):
    """Hora de Lima del día actual, para inyectarla en las pruebas."""
    return datetime.combine(
        datetime.now(ZONA_LIMA).date(), time(hora, minuto), tzinfo=ZONA_LIMA
    )


def _actualizar_config(**campos):
    columnas = ", ".join(f"{campo} = %s" for campo in campos)
    ejecutar(
        f"UPDATE config_local SET {columnas} WHERE config_id = 1",
        tuple(campos.values()),
    )


def _plato_disponible():
    plato = consultar_uno(
        "SELECT plato_id, precio, nombre FROM plato "
        "WHERE disponible = TRUE AND activo = TRUE ORDER BY plato_id LIMIT 1"
    )
    assert plato, "Las pruebas necesitan al menos un plato disponible"
    return plato


def _datos_pedido(plato_id, telefono):
    return {
        "nombre": "Cliente F313",
        "telefono": telefono,
        "correo": "",
        "acepta_datos": "si",
        "items": [{"plato_id": plato_id, "cantidad": 1}],
    }


def _elegir_hora_con_cupo(fecha, personas=2):
    """Devuelve una franja con cupo para no depender de los datos de ejemplo."""
    from app.servicios import reservas as servicio_reservas

    for franja in servicio_reservas.carga_dia(fecha):
        if franja["personas_libres"] >= personas and franja["mesas_libres"] >= 1:
            return franja["franja_inicio"].strftime("%H:%M")
    raise AssertionError(f"No hay cupo de prueba para {fecha}")


def _crear_cliente(nombre, telefono):
    ejecutar(
        "INSERT INTO cliente (nombre, telefono, acepta_datos) VALUES (%s, %s, TRUE)",
        (nombre, telefono),
    )
    return consultar_uno(
        "SELECT cliente_id FROM cliente WHERE telefono = %s", (telefono,)
    )["cliente_id"]


def _insertar_reserva(cliente_id, fecha, hora, estado="pendiente", codigo=None,
                      creado_en=None):
    codigo = codigo or f"Q-F313-{cliente_id}-{hora.strftime('%H%M')}"
    columnas = ["codigo", "cliente_id", "fecha", "hora", "cantidad_personas", "estado", "canal"]
    valores = [codigo, cliente_id, fecha, hora, 2, estado, "web" if estado == "pendiente" else "staff"]
    if creado_en is not None:
        columnas.append("creado_en")
        valores.append(creado_en)
    ejecutar(
        f"INSERT INTO reserva ({', '.join(columnas)}) "
        f"VALUES ({', '.join(['%s'] * len(valores))})",
        tuple(valores),
    )
    return consultar_uno("SELECT reserva_id FROM reserva WHERE codigo = %s", (codigo,))


# ---------------------------------------------------------------- pedidos web


def test_pedido_web_fuera_de_horario_se_rechaza(app, config_f313, limpiar_f313):
    """Con el local abierto pero fuera de su horario, el pedido web no entra."""
    from app.servicios import pedidos as servicio_pedidos

    with app.app_context():
        _actualizar_config(abierto=True, hora_apertura=time(12, 0), hora_cierre=time(22, 0))
        plato = _plato_disponible()
        with pytest.raises(ValueError, match="horario"):
            servicio_pedidos.crear_pedido_recojo_web(
                _datos_pedido(plato["plato_id"], TELS_F313[0]),
                ahora=_ahora(23, 0),
            )


def test_pedido_web_dentro_de_horario_se_acepta(app, config_f313, limpiar_f313):
    """Con el local abierto y dentro del horario, el pedido web nace pendiente."""
    from app.servicios import pedidos as servicio_pedidos

    with app.app_context():
        _actualizar_config(abierto=True, hora_apertura=time(12, 0), hora_cierre=time(22, 0))
        plato = _plato_disponible()
        pedido = servicio_pedidos.crear_pedido_recojo_web(
            _datos_pedido(plato["plato_id"], TELS_F313[1]),
            ahora=_ahora(18, 0),
        )
        assert pedido["estado"] == "pendiente"
        assert pedido["tipo"] == "recojo"


def test_pedir_avisa_fuera_de_horario_y_deshabilita_el_boton(
    app, cliente, monkeypatch, config_f313
):
    """La página /pedir explica el motivo y no deja enviar fuera de horario."""
    from app.publico import routes as publico_routes

    with app.app_context():
        _actualizar_config(abierto=True)

    monkeypatch.setattr(publico_routes, "esta_abierto_ahora", lambda config: False)
    html = cliente.get("/pedir").get_data(as_text=True)
    assert "fuera del horario de atención" in html
    assert 'id="btn-enviar-pedido"' in html
    assert "disabled aria-disabled" in html


def test_pedido_web_con_interruptor_cerrado_mensaje_distinto(app, config_f313, limpiar_f313):
    """El botón 'Local abierto' apagado tiene un mensaje distinto al de fuera de horario."""
    from app.servicios import pedidos as servicio_pedidos

    with app.app_context():
        _actualizar_config(abierto=False, hora_apertura=time(12, 0), hora_cierre=time(22, 0))
        plato = _plato_disponible()
        with pytest.raises(ValueError, match="cerrado"):
            servicio_pedidos.crear_pedido_recojo_web(
                _datos_pedido(plato["plato_id"], TELS_F313[2]),
                ahora=_ahora(18, 0),
            )


# ---------------------------------------------------------------- reservas web


def test_reserva_web_no_se_bloquea_por_la_hora_del_dia(app, config_f313, limpiar_f313):
    """La reserva web se bloquea solo por el interruptor, no por el horario actual."""
    from app.servicios import reservas as servicio_reservas

    with app.app_context():
        _actualizar_config(abierto=True, hora_apertura=time(12, 0), hora_cierre=time(22, 0))
        fecha = datetime.now(ZONA_LIMA).date() + timedelta(days=2)
        hora = _elegir_hora_con_cupo(fecha)
        reserva = servicio_reservas.crear_reserva_web(
            {
                "nombre": "Reserva Nocturna F313",
                "telefono": TELS_F313[3],
                "correo": "",
                "fecha": fecha.isoformat(),
                "hora": hora,
                "personas": 2,
                "acepta_datos": "si",
            },
            ahora=_ahora(23, 0),
        )
        assert reserva["estado"] == "pendiente"


def test_reserva_web_respeta_el_interruptor_cerrado(app, config_f313, limpiar_f313):
    """Con el interruptor apagado, la web no acepta reservas aunque sea de otro día."""
    from app.servicios import reservas as servicio_reservas

    with app.app_context():
        _actualizar_config(abierto=False, hora_apertura=time(12, 0), hora_cierre=time(22, 0))
        fecha = datetime.now(ZONA_LIMA).date() + timedelta(days=2)
        hora = _elegir_hora_con_cupo(fecha)
        with pytest.raises(ValueError, match="cerrado"):
            servicio_reservas.crear_reserva_web(
                {
                    "nombre": "Reserva Cerrada F313",
                    "telefono": TELS_F313[4],
                    "correo": "",
                    "fecha": fecha.isoformat(),
                    "hora": hora,
                    "personas": 2,
                    "acepta_datos": "si",
                },
                ahora=_ahora(18, 0),
            )


# ---------------------------------------------------------------- vencimiento de pendientes


def test_pendiente_dentro_del_margen_sigue_pendiente_y_se_confirma(
    app, config_f313, limpiar_f313
):
    """Una pendiente de hace 5 min con margen 15 NO vence; el staff aún puede confirmarla."""
    from app.servicios import reservas as servicio_reservas

    with app.app_context():
        _actualizar_config(margen_vencimiento_min=15)
        ahora = _ahora(15, 0)
        cliente_id = _crear_cliente("Pendiente Reciente F313", TELS_F313[0])
        fila = _insertar_reserva(
            cliente_id,
            ahora.date(),
            (ahora - timedelta(minutes=5)).time(),
            codigo="QF313-REC",
        )

        resultado = servicio_reservas.liberar_reservas_vencidas(ahora=ahora)
        assert resultado["pendientes_rechazadas"] == 0

        estado = consultar_uno(
            "SELECT estado FROM reserva WHERE reserva_id = %s", (fila["reserva_id"],)
        )["estado"]
        assert estado == "pendiente"

        confirmada = servicio_reservas.confirmar_reserva(fila["reserva_id"])
        assert confirmada["estado"] == "confirmada"


def test_pendiente_fuera_del_margen_se_rechaza(app, config_f313, limpiar_f313):
    """Una pendiente de hace 20 min con margen 15 vence automáticamente."""
    from app.servicios import reservas as servicio_reservas

    with app.app_context():
        _actualizar_config(margen_vencimiento_min=15)
        ahora = _ahora(15, 0)
        cliente_id = _crear_cliente("Pendiente Vencida F313", TELS_F313[1])
        fila = _insertar_reserva(
            cliente_id,
            ahora.date(),
            (ahora - timedelta(minutes=20)).time(),
            codigo="QF313-VENC",
        )

        resultado = servicio_reservas.liberar_reservas_vencidas(ahora=ahora)
        assert resultado["pendientes_rechazadas"] >= 1

        vencida = consultar_uno(
            "SELECT estado, motivo FROM reserva WHERE reserva_id = %s",
            (fila["reserva_id"],),
        )
        assert vencida["estado"] == "rechazada"
        assert "Vencida" in vencida["motivo"]


def test_vencimiento_respeta_hora_lima_aunque_postgres_use_utc(
    app, config_f313, limpiar_f313
):
    """Regresión: en Neon la sesión suele estar en UTC.

    Una reserva de 9:00 pm no puede vencer a las 8:30 pm de Lima, y una
    confirmada de esa misma hora tampoco puede pasar a 'no_llego'. Antes se
    comparaba un TIMESTAMP sin zona contra un TIMESTAMPTZ y PostgreSQL lo
    interpretaba con la zona de la sesión (UTC), adelantando el vencimiento.
    """
    from app.servicios import reservas as servicio_reservas

    with app.app_context():
        ejecutar("SET TIME ZONE 'UTC'")
        _actualizar_config(margen_vencimiento_min=15)
        ahora = _ahora(20, 30)
        cliente_id = _crear_cliente("Zona Horaria F313", TELS_F313[4])
        pendiente = _insertar_reserva(
            cliente_id, ahora.date(), time(21, 0), codigo="QF313-21P"
        )
        confirmada = _insertar_reserva(
            cliente_id,
            ahora.date(),
            time(21, 10),
            estado="confirmada",
            codigo="QF313-21C",
        )

        servicio_reservas.liberar_reservas_vencidas(ahora=ahora)

        estado_pendiente = consultar_uno(
            "SELECT estado FROM reserva WHERE reserva_id = %s",
            (pendiente["reserva_id"],),
        )["estado"]
        estado_confirmada = consultar_uno(
            "SELECT estado FROM reserva WHERE reserva_id = %s",
            (confirmada["reserva_id"],),
        )["estado"]
        assert estado_pendiente == "pendiente"
        assert estado_confirmada == "confirmada"


def test_pendientes_se_ordenan_por_creado_en(app, config_f313, limpiar_f313):
    """La solicitud más antigua aparece primero, aunque su hora sea posterior."""
    from app.servicios import reservas as servicio_reservas

    with app.app_context():
        _actualizar_config(margen_vencimiento_min=15)
        fecha = datetime.now(ZONA_LIMA).date() + timedelta(days=3)
        cliente_id = _crear_cliente("Orden Pendientes F313", TELS_F313[2])
        ahora = datetime.now(ZONA_LIMA)
        # La más antigua tiene la hora MÁS TARDE: así se nota si ordena por hora.
        _insertar_reserva(
            cliente_id, fecha, time(17, 0), codigo="QF313-ANT",
            creado_en=ahora - timedelta(hours=2),
        )
        _insertar_reserva(
            cliente_id, fecha, time(16, 0), codigo="QF313-NUE",
            creado_en=ahora - timedelta(hours=1),
        )

        pizarra = servicio_reservas.obtener_pizarra(fecha)
        codigos = [
            r["codigo"] for r in pizarra["pendientes"]
            if r["codigo"].startswith("QF313-")
        ]
        assert codigos == ["QF313-ANT", "QF313-NUE"]


def test_api_avisa_pendientes_en_otros_dias(app, cliente, usuario_prueba,
                                             config_f313, limpiar_f313):
    """La API de la pizarra devuelve el conteo y la fecha más cercana de otros días."""
    with app.app_context():
        fecha_visible = datetime.now(ZONA_LIMA).date() + timedelta(days=4)
        fecha_pendiente = fecha_visible + timedelta(days=1)
        cliente_id = _crear_cliente("Otro Día F313", TELS_F313[3])
        _insertar_reserva(
            cliente_id, fecha_pendiente, time(15, 0), codigo="QF313-OTR"
        )

    cliente.post(
        "/auth/login",
        data={"correo": "admin_test@quero.pe", "password": "clave123"},
    )
    respuesta = cliente.get(f"/api/v1/reservas/dia?fecha={fecha_visible.isoformat()}")
    assert respuesta.status_code == 200
    datos = respuesta.get_json()["datos"]
    assert datos["pendientes_otros_dias"]["total"] >= 1
    assert datos["pendientes_otros_dias"]["fecha_mas_cercana"] is not None


# ---------------------------------------------------------------- configuración


def _formulario_config(config):
    """Copia del formulario de Configuración con todos sus campos obligatorios."""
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
        "hora_apertura": config["hora_apertura"].strftime("%H:%M"),
        "hora_cierre": config["hora_cierre"].strftime("%H:%M"),
        "dias_max_anticipacion": config["dias_max_anticipacion"],
        "anticipacion_min_min": config["anticipacion_min_min"],
        "porcentaje_reservable": (
            config["porcentaje_reservable"]
            if config["porcentaje_reservable"] is not None else ""
        ),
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


def test_admin_guarda_margen_vencimiento(app, cliente, usuario_prueba, config_f313):
    """El campo nuevo debe viajar completo: plantilla -> ruta -> servicio -> DAO."""
    from app.servicios import configuracion as servicio_config

    with app.app_context():
        config = dict(servicio_config.obtener_config_local())
        original = config.get("margen_vencimiento_min", 15)

    datos = _formulario_config(config)
    datos["margen_vencimiento_min"] = 7
    cliente.post(
        "/auth/login",
        data={"correo": "admin_test@quero.pe", "password": "clave123"},
    )
    respuesta = cliente.post("/admin/config", data=datos)
    assert respuesta.status_code == 302

    with app.app_context():
        guardado = consultar_uno(
            "SELECT margen_vencimiento_min FROM config_local WHERE config_id = 1"
        )["margen_vencimiento_min"]
        assert guardado == 7
        _actualizar_config(margen_vencimiento_min=original)


def test_config_rechaza_margen_fuera_de_rango(app, config_f313):
    """El margen de vencimiento debe estar entre 0 y 60 minutos."""
    from app.servicios import configuracion as servicio_config

    with app.app_context():
        config = dict(servicio_config.obtener_config_local())
        config["margen_vencimiento_min"] = 61
        with pytest.raises(ValueError, match="margen"):
            servicio_config.actualizar_config_local(config)
