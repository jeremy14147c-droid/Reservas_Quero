"""Pruebas de la Fase 3.14: tope total de platos por pedido web.

Cubre:
- Un pedido web justo en el tope se acepta.
- Un pedido web que supera el tope se rechaza e invita a WhatsApp.
- El tope suma varios platos y líneas repetidas del mismo plato.
- El pedido local creado por el staff no tiene tope.
- El campo se guarda desde Administración > Configuración.
- La página /pedir muestra el límite configurado.
"""
from datetime import datetime, time
from zoneinfo import ZoneInfo

import pytest

from app.db import consultar_uno, ejecutar


ZONA_LIMA = ZoneInfo("America/Lima")
TELS_F314 = ["977314001", "977314002", "977314003", "977314004", "977314005"]


@pytest.fixture
def limpiar_f314(app):
    """Elimina los pedidos y clientes creados por estas pruebas."""
    yield
    with app.app_context():
        ejecutar(
            """DELETE FROM detalle_pedido WHERE pedido_id IN (
                SELECT p.pedido_id FROM pedido p
                JOIN cliente c ON c.cliente_id = p.cliente_id
                WHERE c.telefono = ANY(%s))""",
            (TELS_F314,),
        )
        ejecutar(
            """DELETE FROM pedido WHERE cliente_id IN (
                SELECT cliente_id FROM cliente WHERE telefono = ANY(%s))""",
            (TELS_F314,),
        )
        ejecutar("DELETE FROM cliente WHERE telefono = ANY(%s)", (TELS_F314,))


@pytest.fixture
def config_f314(app):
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
        if "max_platos_pedido" in original:
            ejecutar(
                "UPDATE config_local SET max_platos_pedido = %s WHERE config_id = 1",
                (original["max_platos_pedido"],),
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


def _platos_disponibles(cantidad=2):
    platos = []
    for plato in range(1, cantidad + 1):
        fila = consultar_uno(
            "SELECT plato_id, precio, nombre FROM plato "
            "WHERE disponible = TRUE AND activo = TRUE "
            "ORDER BY plato_id LIMIT 1 OFFSET %s",
            (plato - 1,),
        )
        assert fila, "Las pruebas necesitan al menos dos platos disponibles"
        platos.append(fila)
    return platos


def _datos_pedido(items, telefono):
    return {
        "nombre": "Cliente F314",
        "telefono": telefono,
        "correo": "",
        "acepta_datos": "si",
        "items": items,
    }


def _total_platos(pedido_id):
    return consultar_uno(
        "SELECT COALESCE(SUM(cantidad), 0) AS total "
        "FROM detalle_pedido WHERE pedido_id = %s",
        (pedido_id,),
    )["total"]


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
        "umbral_alerta_pct": config["umbral_alerta_pct"],
        "hora_apertura": config["hora_apertura"].strftime("%H:%M"),
        "hora_cierre": config["hora_cierre"].strftime("%H:%M"),
        "dias_max_anticipacion": config["dias_max_anticipacion"],
        "anticipacion_min_min": config["anticipacion_min_min"],
        "margen_vencimiento_min": config["margen_vencimiento_min"],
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
        "max_platos_pedido": config.get("max_platos_pedido", 20),
    }


# ---------------------------------------------------------------- pedido web


def test_pedido_web_en_el_tope_pasa(app, config_f314, limpiar_f314):
    """Un pedido con exactamente el máximo permitido se registra."""
    from app.servicios import pedidos as servicio_pedidos

    with app.app_context():
        _actualizar_config(
            abierto=True,
            hora_apertura=time(12, 0),
            hora_cierre=time(22, 0),
            max_platos_pedido=3,
        )
        plato_1, plato_2 = _platos_disponibles(2)
        pedido = servicio_pedidos.crear_pedido_recojo_web(
            _datos_pedido(
                [
                    {"plato_id": plato_1["plato_id"], "cantidad": 1},
                    {"plato_id": plato_2["plato_id"], "cantidad": 2},
                ],
                TELS_F314[0],
            ),
            ahora=_ahora(18, 0),
        )

        assert pedido["estado"] == "pendiente"
        assert _total_platos(pedido["pedido_id"]) == 3


def test_pedido_web_sobre_el_tope_se_rechaza(app, config_f314, limpiar_f314):
    """Si el total supera el máximo, no se crea nada y se invita a WhatsApp."""
    from app.servicios import pedidos as servicio_pedidos

    with app.app_context():
        _actualizar_config(
            abierto=True,
            hora_apertura=time(12, 0),
            hora_cierre=time(22, 0),
            max_platos_pedido=3,
        )
        plato_1, plato_2 = _platos_disponibles(2)
        with pytest.raises(ValueError, match="WhatsApp"):
            servicio_pedidos.crear_pedido_recojo_web(
                _datos_pedido(
                    [
                        {"plato_id": plato_1["plato_id"], "cantidad": 2},
                        {"plato_id": plato_2["plato_id"], "cantidad": 2},
                    ],
                    TELS_F314[1],
                ),
                ahora=_ahora(18, 0),
            )

        assert consultar_uno(
            "SELECT 1 FROM cliente WHERE telefono = %s", (TELS_F314[1],)
        ) is None


def test_tope_suma_lineas_repetidas_del_mismo_plato(app, config_f314, limpiar_f314):
    """Dos líneas del mismo plato se combinan y también cuentan para el tope."""
    from app.servicios import pedidos as servicio_pedidos

    with app.app_context():
        _actualizar_config(
            abierto=True,
            hora_apertura=time(12, 0),
            hora_cierre=time(22, 0),
            max_platos_pedido=3,
        )
        plato = _platos_disponibles(1)[0]
        with pytest.raises(ValueError, match="3 platos"):
            servicio_pedidos.crear_pedido_recojo_web(
                _datos_pedido(
                    [
                        {"plato_id": plato["plato_id"], "cantidad": 2},
                        {"plato_id": plato["plato_id"], "cantidad": 2},
                    ],
                    TELS_F314[2],
                ),
                ahora=_ahora(18, 0),
            )


# ---------------------------------------------------------------- pedido local


def test_pedido_local_del_staff_no_tiene_tope(
    app, cliente, usuario_prueba, config_f314, limpiar_f314
):
    """El staff puede registrar más platos que el tope de la web."""
    from app.servicios import pedidos as servicio_pedidos

    with app.app_context():
        _actualizar_config(max_platos_pedido=2)
        plato = _platos_disponibles(1)[0]
        personal = consultar_uno(
            "SELECT personal_id FROM personal WHERE correo = %s",
            ("admin_test@quero.pe",),
        )
        pedido = servicio_pedidos.crear_pedido_local_staff(
            {
                "nombre": "Cliente Local F314",
                "telefono": TELS_F314[3],
                "mesa_referencia": "Mesa 1",
                "items": [{"plato_id": plato["plato_id"], "cantidad": 5}],
            },
            personal_id=personal["personal_id"],
        )

        assert pedido["estado"] == "en_preparacion"
        assert _total_platos(pedido["pedido_id"]) == 5


# ---------------------------------------------------------------- configuración


def test_admin_guarda_max_platos_pedido(
    app, cliente, usuario_prueba, config_f314, limpiar_f314
):
    """El campo nuevo viaja completo: plantilla -> ruta -> servicio -> DAO."""
    from app.servicios import configuracion as servicio_config

    with app.app_context():
        config = dict(servicio_config.obtener_config_local())

    datos = _formulario_config(config)
    datos["max_platos_pedido"] = 7
    cliente.post(
        "/auth/login",
        data={"correo": "admin_test@quero.pe", "password": "clave123"},
    )
    respuesta = cliente.post("/admin/config", data=datos)
    assert respuesta.status_code == 302

    with app.app_context():
        guardado = consultar_uno(
            "SELECT max_platos_pedido FROM config_local WHERE config_id = 1"
        )["max_platos_pedido"]
        assert guardado == 7


def test_config_rechaza_tope_menor_que_uno(app, config_f314):
    """El tope debe ser un número entero mayor o igual a 1."""
    from app.servicios import configuracion as servicio_config

    with app.app_context():
        config = dict(servicio_config.obtener_config_local())
        config["max_platos_pedido"] = 0
        with pytest.raises(ValueError, match="platos"):
            servicio_config.actualizar_config_local(config)


# ---------------------------------------------------------------- pantalla /pedir


def test_pedir_muestra_el_tope_configurado(app, cliente, config_f314):
    """/pedir informa el máximo y deja los datos para avisar en el navegador."""
    with app.app_context():
        _actualizar_config(
            abierto=True,
            hora_apertura=time(12, 0),
            hora_cierre=time(22, 0),
            max_platos_pedido=7,
        )

    html = cliente.get("/pedir").get_data(as_text=True)
    assert 'id="aviso-tope-platos"' in html
    assert 'data-max="7"' in html
    assert "7 platos" in html
