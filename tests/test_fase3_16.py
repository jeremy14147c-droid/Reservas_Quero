"""Pruebas de la Fase 3.16: liberar mesa y modificar una reserva (contra PostgreSQL).

Cubre:
- Liberar una reserva confirmada (cancelada) y una con el cliente ya llegado (finalizada).
- El estado finalizada libera el cupo al instante en fn_carga_dia.
- Duración manual: ocupa más franjas, se reduce y se puede volver a la automática.
- Modificar personas/hora/nota con y sin cupo (forzar marca excede_cupo).
- El vencimiento automático respeta la duración manual.
- fn_hay_cupo sigue funcionando con 4 argumentos y usa la duración con 5.
- API con sesión, sin sesión y con CSRF faltante.
- La pizarra ya no muestra "Cancelar reserva" y sí "Liberar" y "Modificar".
"""
import secrets
from datetime import datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import psycopg
import pytest
from psycopg import errors as errores_pg
from werkzeug.security import generate_password_hash

from app import create_app
from app.config import Config
from app.db import consultar_uno, ejecutar, ejecutar_retornando
from app.dao.reserva_dao import ReservaDAO
from app.servicios import clientes as servicio_clientes
from app.servicios import reservas as servicio_reservas
from app.servicios.reservas import CupoNoDisponible

ZONA_LIMA = ZoneInfo("America/Lima")
TELS_F316 = ["966316001", "966316002", "966316003", "966316004", "966316005"]
CORREO_EMPLEADO_F316 = "empleado_f316@quero.pe"


# ---------------------------------------------------------------- fixtures


@pytest.fixture
def limpiar_f316(app):
    """Elimina las reservas y clientes creados por estas pruebas."""
    yield
    with app.app_context():
        ejecutar(
            "DELETE FROM reserva WHERE cliente_id IN "
            "(SELECT cliente_id FROM cliente WHERE telefono = ANY(%s))",
            (TELS_F316,),
        )
        ejecutar("DELETE FROM cliente WHERE telefono = ANY(%s)", (TELS_F316,))
        ejecutar("DELETE FROM intento_login WHERE correo_lower = %s", (CORREO_EMPLEADO_F316,))
        ejecutar("DELETE FROM personal WHERE correo = %s", (CORREO_EMPLEADO_F316,))


@pytest.fixture
def empleado_f316(app):
    """Empleado activo que ya cambió su clave (no lo desvían a /cambiar-clave)."""
    with app.app_context():
        ejecutar("DELETE FROM personal WHERE correo = %s", (CORREO_EMPLEADO_F316,))
        ejecutar(
            "INSERT INTO personal (nombre, correo, password_hash, rol, activo, debe_cambiar_clave) "
            "VALUES (%s, %s, %s, 'empleado', TRUE, FALSE)",
            ("Empleado F316", CORREO_EMPLEADO_F316, generate_password_hash("clave316")),
        )
    yield
    with app.app_context():
        ejecutar("DELETE FROM intento_login WHERE correo_lower = %s", (CORREO_EMPLEADO_F316,))
        ejecutar("DELETE FROM personal WHERE correo = %s", (CORREO_EMPLEADO_F316,))


# ---------------------------------------------------------------- utilidades


def _fecha_futura(dias=5):
    """Fecha futura abierta por la fixture autouse abrir_dias_base."""
    return servicio_reservas.hoy() + timedelta(days=dias)


def _codigos_franja(fecha):
    return [f["franja_inicio"].strftime("%H:%M") for f in servicio_reservas.carga_dia(fecha)]


def _crear_cliente(nombre, telefono):
    return servicio_clientes.obtener_o_crear_cliente(nombre, telefono)


def _insertar_reserva(cliente_id, fecha, hora, personas=2, estado="confirmada",
                      duracion_manual=None, canal="staff"):
    codigo = "Q-" + "".join(secrets.choice("23456789ABCDEFGHJKLMNPQRSTUVWXYZ") for _ in range(6))
    return ejecutar_retornando(
        """
        INSERT INTO reserva (codigo, cliente_id, fecha, hora, cantidad_personas,
                             estado, canal, duracion_manual_min)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING reserva_id, codigo
        """,
        (codigo, cliente_id, fecha, hora, personas, estado, canal, duracion_manual),
    )


def _franja_por_hora(fecha, hora):
    for franja in servicio_reservas.carga_dia(fecha):
        if franja["franja_inicio"] == hora:
            return franja
    raise AssertionError(f"No existe la franja {hora} el {fecha}")


def _ahora_para(fecha, hora=11):
    return datetime.combine(fecha, time(hora, 0), tzinfo=ZONA_LIMA)


# ---------------------------------------------------------------- liberar


def test_liberar_confirmada_queda_cancelada_con_motivo_por_defecto(app, limpiar_f316):
    with app.app_context():
        cliente = _crear_cliente("Cliente Liberar F316", TELS_F316[0])
        fecha = _fecha_futura()
        reserva = _insertar_reserva(cliente["cliente_id"], fecha, _codigos_franja(fecha)[0])

        resultado = servicio_reservas.liberar_reserva(reserva["reserva_id"])

        fila = consultar_uno("SELECT estado, motivo FROM reserva WHERE reserva_id = %s",
                             (reserva["reserva_id"],))
        assert resultado["estado"] == "cancelada"
        assert fila["estado"] == "cancelada"
        assert fila["motivo"] == "Liberada por el staff"


def test_liberar_confirmada_respeta_el_motivo_escrito(app, limpiar_f316):
    with app.app_context():
        cliente = _crear_cliente("Cliente Motivo F316", TELS_F316[0])
        fecha = _fecha_futura()
        reserva = _insertar_reserva(cliente["cliente_id"], fecha, _codigos_franja(fecha)[0])

        servicio_reservas.liberar_reserva(reserva["reserva_id"], motivo="Avisó que no viene")

        fila = consultar_uno("SELECT estado, motivo FROM reserva WHERE reserva_id = %s",
                             (reserva["reserva_id"],))
        assert fila["estado"] == "cancelada"
        assert fila["motivo"] == "Avisó que no viene"


def test_liberar_llego_la_deja_finalizada_y_libera_el_cupo(app, limpiar_f316):
    with app.app_context():
        cliente = _crear_cliente("Cliente Llegó F316", TELS_F316[0])
        fecha = _fecha_futura()
        hora = _codigos_franja(fecha)[0]
        base = _franja_por_hora(fecha, time.fromisoformat(hora))["personas"]

        reserva = _insertar_reserva(cliente["cliente_id"], fecha, hora, personas=8)
        servicio_reservas.marcar_llego(reserva["reserva_id"])
        ocupada = _franja_por_hora(fecha, time.fromisoformat(hora))["personas"]
        assert ocupada == base + 8

        resultado = servicio_reservas.liberar_reserva(reserva["reserva_id"])

        fila = consultar_uno("SELECT estado FROM reserva WHERE reserva_id = %s",
                             (reserva["reserva_id"],))
        libre = _franja_por_hora(fecha, time.fromisoformat(hora))["personas"]
        assert resultado["estado"] == "finalizada"
        assert fila["estado"] == "finalizada"
        assert libre == base


@pytest.mark.parametrize("estado", ["pendiente", "rechazada", "cancelada", "no_llego", "finalizada"])
def test_liberar_un_estado_no_permitido_falla(app, limpiar_f316, estado):
    with app.app_context():
        cliente = _crear_cliente("Cliente Estado F316", TELS_F316[0])
        fecha = _fecha_futura()
        reserva = _insertar_reserva(cliente["cliente_id"], fecha, _codigos_franja(fecha)[0],
                                    estado=estado)

        with pytest.raises(ValueError, match="Solo se puede liberar"):
            servicio_reservas.liberar_reserva(reserva["reserva_id"])


# ---------------------------------------------------------------- duración manual


def test_duracion_manual_ocupa_mas_franjas_y_la_automatica_no(app, limpiar_f316):
    with app.app_context():
        cliente = _crear_cliente("Cliente Duración F316", TELS_F316[0])
        fecha = _fecha_futura()
        horas = _codigos_franja(fecha)
        hora_inicio = time.fromisoformat(horas[2])          # 13:00 con el horario por defecto
        hora_1430 = time.fromisoformat(horas[5])            # 14:30
        base_1430 = _franja_por_hora(fecha, hora_1430)["personas"]

        reserva = _insertar_reserva(cliente["cliente_id"], fecha, hora_inicio,
                                    personas=8, duracion_manual=120)

        con_manual = _franja_por_hora(fecha, hora_1430)["personas"]
        assert con_manual == base_1430 + 8

        ejecutar("UPDATE reserva SET duracion_manual_min = NULL WHERE reserva_id = %s",
                 (reserva["reserva_id"],))
        sin_manual = _franja_por_hora(fecha, hora_1430)["personas"]
        assert sin_manual == base_1430


def test_reducir_duracion_libera_las_franjas_posteriores(app, limpiar_f316):
    with app.app_context():
        cliente = _crear_cliente("Cliente Reducir F316", TELS_F316[0])
        fecha = _fecha_futura()
        horas = _codigos_franja(fecha)
        hora_inicio = time.fromisoformat(horas[2])
        hora_siguiente = time.fromisoformat(horas[3])
        base_siguiente = _franja_por_hora(fecha, hora_siguiente)["personas"]

        reserva = _insertar_reserva(cliente["cliente_id"], fecha, hora_inicio,
                                    personas=8, duracion_manual=120)
        assert _franja_por_hora(fecha, hora_siguiente)["personas"] == base_siguiente + 8

        servicio_reservas.modificar_reserva(
            reserva["reserva_id"], {"duracion_min": 30},
            ahora=_ahora_para(fecha), config_dao=None,
        )

        assert _franja_por_hora(fecha, hora_siguiente)["personas"] == base_siguiente
        fila = consultar_uno("SELECT duracion_manual_min FROM reserva WHERE reserva_id = %s",
                             (reserva["reserva_id"],))
        assert fila["duracion_manual_min"] == 30


@pytest.mark.parametrize("valor", [7, 10, 14, 500, "texto"])
def test_duracion_invalida_se_rechaza(app, limpiar_f316, valor):
    with app.app_context():
        cliente = _crear_cliente("Cliente Inválida F316", TELS_F316[0])
        fecha = _fecha_futura()
        reserva = _insertar_reserva(cliente["cliente_id"], fecha, _codigos_franja(fecha)[0])

        with pytest.raises(ValueError, match="duración"):
            servicio_reservas.modificar_reserva(
                reserva["reserva_id"], {"duracion_min": valor},
                ahora=_ahora_para(fecha),
            )


# ---------------------------------------------------------------- modificar


def test_modificar_hora_y_personas_de_una_confirmada(app, limpiar_f316):
    with app.app_context():
        cliente = _crear_cliente("Cliente Modificar F316", TELS_F316[0])
        fecha = _fecha_futura()
        horas = _codigos_franja(fecha)
        reserva = _insertar_reserva(cliente["cliente_id"], fecha, horas[0], personas=2)

        resultado = servicio_reservas.modificar_reserva(
            reserva["reserva_id"],
            {"hora": horas[1], "cantidad_personas": 4},
            ahora=_ahora_para(fecha),
        )

        assert resultado["hora"].strftime("%H:%M") == horas[1]
        assert resultado["hora_anterior"].strftime("%H:%M") == horas[0]
        assert resultado["cantidad_personas"] == 4


def test_modificar_a_una_hora_duplicada_del_mismo_cliente_falla(app, limpiar_f316):
    with app.app_context():
        cliente = _crear_cliente("Cliente Duplicado F316", TELS_F316[0])
        fecha = _fecha_futura()
        horas = _codigos_franja(fecha)
        reserva = _insertar_reserva(cliente["cliente_id"], fecha, horas[0])
        _insertar_reserva(cliente["cliente_id"], fecha, horas[1])

        with pytest.raises(ValueError, match="ya tiene una reserva activa"):
            servicio_reservas.modificar_reserva(
                reserva["reserva_id"], {"hora": horas[1]}, ahora=_ahora_para(fecha)
            )


def test_modificar_la_hora_de_una_llego_falla(app, limpiar_f316):
    with app.app_context():
        cliente = _crear_cliente("Cliente Llegó Hora F316", TELS_F316[0])
        fecha = _fecha_futura()
        horas = _codigos_franja(fecha)
        reserva = _insertar_reserva(cliente["cliente_id"], fecha, horas[0], estado="llego")

        with pytest.raises(ValueError, match="hora"):
            servicio_reservas.modificar_reserva(
                reserva["reserva_id"], {"hora": horas[1]}, ahora=_ahora_para(fecha)
            )


def test_modificar_una_pendiente_falla(app, limpiar_f316):
    with app.app_context():
        cliente = _crear_cliente("Cliente Pendiente F316", TELS_F316[0])
        fecha = _fecha_futura()
        reserva = _insertar_reserva(cliente["cliente_id"], fecha, _codigos_franja(fecha)[0],
                                    estado="pendiente")

        with pytest.raises(ValueError, match="confirmada"):
            servicio_reservas.modificar_reserva(
                reserva["reserva_id"], {"cantidad_personas": 4}, ahora=_ahora_para(fecha)
            )


def test_modificar_sin_cambios_reales_falla(app, limpiar_f316):
    with app.app_context():
        cliente = _crear_cliente("Cliente Sin Cambios F316", TELS_F316[0])
        fecha = _fecha_futura()
        hora = _codigos_franja(fecha)[0]
        reserva = _insertar_reserva(cliente["cliente_id"], fecha, hora, personas=2)

        with pytest.raises(ValueError, match="No hay cambios"):
            servicio_reservas.modificar_reserva(
                reserva["reserva_id"],
                {"hora": hora, "cantidad_personas": 2, "nota": ""},
                ahora=_ahora_para(fecha),
            )


def test_modificar_nota_de_mas_de_300_caracteres_falla(app, limpiar_f316):
    with app.app_context():
        cliente = _crear_cliente("Cliente Nota F316", TELS_F316[0])
        fecha = _fecha_futura()
        reserva = _insertar_reserva(cliente["cliente_id"], fecha, _codigos_franja(fecha)[0])

        with pytest.raises(ValueError, match="300"):
            servicio_reservas.modificar_reserva(
                reserva["reserva_id"], {"nota": "x" * 301}, ahora=_ahora_para(fecha)
            )


def test_modificar_personas_sin_cupo_falla_y_con_forzar_marca_excede_cupo(app, limpiar_f316):
    with app.app_context():
        config = servicio_reservas.obtener_config()
        fecha = _fecha_futura()
        hora = _codigos_franja(fecha)[0]

        cliente_a = _crear_cliente("Cliente A F316", TELS_F316[0])
        reserva = _insertar_reserva(cliente_a["cliente_id"], fecha, hora, personas=2)

        cliente_b = _crear_cliente("Cliente B F316", TELS_F316[1])
        _insertar_reserva(cliente_b["cliente_id"], fecha, hora,
                          personas=config["aforo_personas"])

        with pytest.raises(CupoNoDisponible):
            servicio_reservas.modificar_reserva(
                reserva["reserva_id"], {"cantidad_personas": 4}, ahora=_ahora_para(fecha)
            )

        resultado = servicio_reservas.modificar_reserva(
            reserva["reserva_id"], {"cantidad_personas": 4, "forzar": True},
            forzar=True, ahora=_ahora_para(fecha),
        )

        fila = consultar_uno("SELECT cantidad_personas, excede_cupo FROM reserva WHERE reserva_id = %s",
                             (reserva["reserva_id"],))
        assert resultado["excede_cupo"] is True
        assert fila["cantidad_personas"] == 4
        assert fila["excede_cupo"] is True


# ---------------------------------------------------------------- vencimiento y fn_hay_cupo


def test_liberar_confirmadas_vencidas_respeta_la_duracion_manual(app, limpiar_f316):
    with app.app_context():
        cliente = _crear_cliente("Cliente Vence F316", TELS_F316[0])
        hoy = servicio_reservas.hoy()
        reserva = _insertar_reserva(cliente["cliente_id"], hoy, time(10, 0),
                                    personas=2, duracion_manual=180)
        base = datetime.combine(hoy, time(10, 0), tzinfo=ZONA_LIMA)

        dao = ReservaDAO()
        dao.liberar_confirmadas_vencidas(base + timedelta(minutes=120))
        fila = consultar_uno("SELECT estado FROM reserva WHERE reserva_id = %s",
                             (reserva["reserva_id"],))
        assert fila["estado"] == "confirmada"

        dao.liberar_confirmadas_vencidas(base + timedelta(minutes=181))
        fila = consultar_uno("SELECT estado, motivo FROM reserva WHERE reserva_id = %s",
                             (reserva["reserva_id"],))
        assert fila["estado"] == "no_llego"
        assert fila["motivo"] == "Automático: no se registró la llegada"


def test_fn_hay_cupo_con_cuatro_argumentos_y_con_duracion(app, limpiar_f316):
    with app.app_context():
        config = servicio_reservas.obtener_config()
        fecha = _fecha_futura()
        horas = _codigos_franja(fecha)
        hora_base = time.fromisoformat(horas[2])
        hora_relleno = time.fromisoformat(horas[5])

        cliente = _crear_cliente("Cliente Cupo F316", TELS_F316[0])
        _insertar_reserva(cliente["cliente_id"], fecha, hora_relleno,
                          personas=config["aforo_personas"])

        fila = consultar_uno(
            "SELECT fn_hay_cupo(%s, %s, %s, %s) AS hay, "
            "       fn_hay_cupo(%s, %s, %s, %s, %s) AS hay_largo",
            (fecha, hora_base, 2, None, fecha, hora_base, 2, None, 120),
        )
        assert fila["hay"] is True            # 30 min automáticos: no llega al relleno
        assert fila["hay_largo"] is False     # 120 min: choca con el relleno


# ---------------------------------------------------------------- API


def test_api_liberar_y_modificar_sin_sesion_devuelven_401(cliente):
    assert cliente.post("/api/v1/reservas/1/liberar", json={}).status_code == 401
    assert cliente.post("/api/v1/reservas/1/modificar", json={"cantidad_personas": 4}).status_code == 401


def test_api_modificar_funciona_con_rol_empleado(cliente, empleado_f316, app, limpiar_f316):
    with app.app_context():
        cliente_db = _crear_cliente("Cliente API F316", TELS_F316[0])
        fecha = _fecha_futura()
        horas = _codigos_franja(fecha)
        reserva = _insertar_reserva(cliente_db["cliente_id"], fecha, horas[0], personas=2)

    cliente.post("/auth/login", data={"correo": CORREO_EMPLEADO_F316, "password": "clave316"})
    respuesta = cliente.post(
        f"/api/v1/reservas/{reserva['reserva_id']}/modificar",
        json={"cantidad_personas": 4, "duracion_min": 60, "forzar": True},
    )

    assert respuesta.status_code == 200
    datos = respuesta.get_json()["datos"]
    assert datos["cantidad_personas"] == 4
    assert datos["duracion_manual_min"] == 60


def test_api_liberar_llego_responde_con_estado_finalizada(cliente, usuario_prueba, app, limpiar_f316):
    with app.app_context():
        cliente_db = _crear_cliente("Cliente API Liberar F316", TELS_F316[0])
        fecha = _fecha_futura()
        reserva = _insertar_reserva(cliente_db["cliente_id"], fecha, _codigos_franja(fecha)[0],
                                    estado="llego")

    cliente.post("/auth/login", data={"correo": "admin_test@quero.pe", "password": "clave123"})
    respuesta = cliente.post(f"/api/v1/reservas/{reserva['reserva_id']}/liberar", json={})

    assert respuesta.status_code == 200
    assert respuesta.get_json()["datos"]["estado"] == "finalizada"


class _ConfigCSRF(Config):
    TESTING = True
    WTF_CSRF_ENABLED = True


def test_api_modificar_sin_csrf_se_rechaza():
    aplicacion = create_app(_ConfigCSRF)
    cliente_csrf = aplicacion.test_client()

    respuesta = cliente_csrf.post(
        "/api/v1/reservas/1/modificar", json={"cantidad_personas": 4}
    )

    assert respuesta.status_code == 400


# ---------------------------------------------------------------- HTML del staff


def test_pizarra_ya_no_dice_cancelar_reserva_y_muestra_liberar_y_modificar(
    cliente, empleado_f316
):
    cliente.post("/auth/login", data={"correo": CORREO_EMPLEADO_F316, "password": "clave316"})
    respuesta = cliente.get("/staff/reservas")
    html = respuesta.get_data(as_text=True)

    assert respuesta.status_code == 200
    assert "Cancelar reserva" not in html
    assert "Liberar" in html
    assert "Modificar" in html
    assert "liberarMesa" in html


def test_detalle_muestra_botones_liberar_y_modificar(cliente, usuario_prueba, app, limpiar_f316):
    with app.app_context():
        cliente_db = _crear_cliente("Cliente Detalle F316", TELS_F316[0])
        fecha = _fecha_futura()
        reserva = _insertar_reserva(cliente_db["cliente_id"], fecha, _codigos_franja(fecha)[0])

    cliente.post("/auth/login", data={"correo": "admin_test@quero.pe", "password": "clave123"})
    respuesta = cliente.get(f"/staff/reserva/{reserva['reserva_id']}")
    html = respuesta.get_data(as_text=True)

    assert respuesta.status_code == 200
    assert "Liberar" in html
    assert "Modificar" in html


# ---------------------------------------------------------------- migración 014


def test_migracion_014_es_repetible_y_no_borra_ck_reserva_forzar_solo_staff(app):
    """Regresión de la migración 014 (Fase 3.16).

    La primera versión borraba toda restricción de `reserva` cuya definición
    mencionara 'estado' y 'pendiente', y eso atrapaba a
    `ck_reserva_forzar_solo_staff`, la que impide que una reserva web fuerce el
    cupo. Aquí se simula una base ya dañada (sin esa restricción), se ejecuta la
    migración DOS veces y se comprueba que la deja reparada e igual a schema.sql.

    El archivo trae su propio BEGIN/COMMIT, por eso la conexión va en autocommit.
    Al final la base queda con las restricciones correctas y sin datos de prueba.
    """
    ruta = Path(__file__).resolve().parents[1] / "migraciones" / "014_liberar_y_modificar.sql"
    sql = ruta.read_text(encoding="utf-8")
    codigo = "Q-" + "".join(secrets.choice("23456789ABCDEFGHJKLMNPQRSTUVWXYZ") for _ in range(6))

    with psycopg.connect(app.config["DATABASE_URL"], autocommit=True) as conexion:
        with conexion.cursor() as cursor:
            # Simula la base que dejó la versión anterior de la migración.
            cursor.execute("ALTER TABLE reserva DROP CONSTRAINT IF EXISTS ck_reserva_forzar_solo_staff")

            cursor.execute(sql)
            cursor.execute(sql)  # repetible: la segunda pasada no debe fallar

            cursor.execute(
                """
                SELECT conname, pg_get_constraintdef(oid)
                FROM pg_constraint
                WHERE conrelid = 'reserva'::regclass
                """
            )
            definiciones = {nombre: definicion for nombre, definicion in cursor.fetchall()}

            assert "ck_reserva_forzar_solo_staff" in definiciones, (
                "La migración 014 borró ck_reserva_forzar_solo_staff y no la volvió a crear"
            )
            assert "excede_cupo" in definiciones["ck_reserva_forzar_solo_staff"]
            assert "reserva_estado_check" in definiciones
            assert "finalizada" in definiciones["reserva_estado_check"]
            assert "ck_reserva_duracion_manual_min" in definiciones

            # fn_hay_cupo debe quedar una sola vez y con 5 argumentos (sin la vieja de 4).
            cursor.execute(
                """
                SELECT p.pronargs
                FROM pg_proc p
                JOIN pg_namespace n ON n.oid = p.pronamespace
                WHERE p.proname = 'fn_hay_cupo' AND n.nspname = 'public'
                """
            )
            assert [fila[0] for fila in cursor.fetchall()] == [5]

            # La web sigue sin poder forzar el cupo.
            cursor.execute(
                "INSERT INTO cliente (nombre, telefono, acepta_datos) "
                "VALUES ('MIGRACION 014', '900000014', TRUE) RETURNING cliente_id"
            )
            cliente_id = cursor.fetchone()[0]
            try:
                with pytest.raises(errores_pg.CheckViolation):
                    cursor.execute(
                        """
                        INSERT INTO reserva (codigo, cliente_id, fecha, hora, cantidad_personas,
                                             estado, canal, excede_cupo)
                        VALUES (%s, %s, CURRENT_DATE, '13:00', 2, 'pendiente', 'web', TRUE)
                        """,
                        (codigo, cliente_id),
                    )
            finally:
                cursor.execute("DELETE FROM reserva WHERE codigo = %s", (codigo,))
                cursor.execute("DELETE FROM cliente WHERE cliente_id = %s", (cliente_id,))
