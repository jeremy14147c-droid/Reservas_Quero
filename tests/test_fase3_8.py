"""Pruebas para la Fase 3.8: Correcciones verificadas (FALLOS_VERIFICADOS.md).
TDD:
1. ReservaDAO.insertar guarda canal y creado_por; tope max_reservas_web_por_telefono funciona por flujo real.
2. Bootstrap no recrea admin@quero.pe / mozo1@quero.pe si ya existe un admin activo.
3. Cookie sin sesion_version es rechazada por cargar_usuario.
4. /favicon.ico responde y pie de /auth/login no muestra 'America/Lima'.
"""
from datetime import timedelta
import pytest

from app import create_app
from app.auth.usuario import cargar_usuario
from app.config import Config
from app.db import consultar_uno, ejecutar
from app.servicios import reservas as servicio_reservas


class _TestCfg(Config):
    TESTING = True
    WTF_CSRF_ENABLED = False


@pytest.fixture
def limpiar_reservas_f38(app):
    tels = ["988777661", "988777662"]
    yield
    with app.app_context():
        ejecutar(
            "DELETE FROM reserva WHERE cliente_id IN (SELECT cliente_id FROM cliente WHERE telefono = ANY(%s))",
            (tels,),
        )
        ejecutar("DELETE FROM cliente WHERE telefono = ANY(%s)", (tels,), commit=True)


def test_reserva_web_guarda_canal_web_y_activa_tope_por_telefono(app, limpiar_reservas_f38):
    """Las reservas creadas desde la web guardan canal='web', creado_por=NULL y respetan el tope en 24h."""
    with app.app_context():
        fecha = servicio_reservas.hoy() + timedelta(days=1)
        franjas = [f["franja_inicio"].strftime("%H:%M") for f in servicio_reservas.carga_dia(fecha)]
        config = servicio_reservas.obtener_config()
        tope = config["max_reservas_web_por_telefono"]

        for i in range(tope):
            res = servicio_reservas.crear_reserva_web({
                "nombre": "Cliente Tope 3.8",
                "telefono": "988777661",
                "fecha": fecha.isoformat(),
                "hora": franjas[i],
                "personas": 2,
                "acepta_datos": "si",
            })
            fila = consultar_uno("SELECT canal, creado_por FROM reserva WHERE reserva_id = %s", (res["reserva_id"],))
            assert fila["canal"] == "web"
            assert fila["creado_por"] is None

        # La siguiente reserva web con el mismo teléfono debe ser rechazada
        with pytest.raises(ValueError, match="l[ií]mite de reservas por la web"):
            servicio_reservas.crear_reserva_web({
                "nombre": "Cliente Tope 3.8",
                "telefono": "988777661",
                "fecha": fecha.isoformat(),
                "hora": franjas[tope],
                "personas": 2,
                "acepta_datos": "si",
            })


def test_reserva_staff_guarda_canal_staff_y_creado_por(app, usuario_prueba, limpiar_reservas_f38):
    """Las reservas creadas desde el staff guardan canal='staff' y el ID del usuario."""
    with app.app_context():
        admin = consultar_uno("SELECT personal_id FROM personal WHERE correo = 'admin_test@quero.pe'")
        fecha = servicio_reservas.hoy() + timedelta(days=1)
        franjas = [f["franja_inicio"].strftime("%H:%M") for f in servicio_reservas.carga_dia(fecha)]

        res = servicio_reservas.crear_reserva_staff(
            {
                "nombre": "Cliente Staff 3.8",
                "telefono": "988777662",
                "fecha": fecha.isoformat(),
                "hora": franjas[0],
                "personas": 3,
            },
            personal_id=admin["personal_id"],
        )
        fila = consultar_uno("SELECT canal, creado_por FROM reserva WHERE reserva_id = %s", (res["reserva_id"],))
        assert fila["canal"] == "staff"
        assert fila["creado_por"] == admin["personal_id"]


def test_bootstrap_no_recrea_cuentas_si_existe_otro_admin_activo(app, usuario_prueba):
    """Si ya existe un admin activo (ej. otro correo), create_app no recrea admin@quero.pe ni mozo1@quero.pe."""
    with app.app_context():
        ejecutar("UPDATE personal SET correo = 'duena_real@quero.pe' WHERE correo = 'admin@quero.pe'")
        ejecutar("UPDATE personal SET correo = 'mozo_real@quero.pe' WHERE correo = 'mozo1@quero.pe'", commit=True)

    try:
        create_app(_TestCfg)
        with app.app_context():
            assert consultar_uno("SELECT 1 FROM personal WHERE correo = 'admin@quero.pe'") is None
            assert consultar_uno("SELECT 1 FROM personal WHERE correo = 'mozo1@quero.pe'") is None
    finally:
        with app.app_context():
            ejecutar("DELETE FROM personal WHERE correo IN ('admin@quero.pe', 'mozo1@quero.pe')")
            ejecutar("UPDATE personal SET correo = 'admin@quero.pe' WHERE correo = 'duena_real@quero.pe'")
            ejecutar("UPDATE personal SET correo = 'mozo1@quero.pe' WHERE correo = 'mozo_real@quero.pe'", commit=True)


def test_cookie_sin_sesion_version_es_rechazada(app, usuario_prueba):
    """Una cookie sin sesion_version en session debe ser rechazada por cargar_usuario."""
    with app.app_context():
        admin = consultar_uno("SELECT personal_id FROM personal WHERE correo = 'admin_test@quero.pe'")
    with app.test_request_context("/staff/reservas"):
        # session sin sesion_version
        assert cargar_usuario(admin["personal_id"]) is None


def test_favicon_ico_y_pie_login(cliente):
    """/favicon.ico responde (sin 404) y /auth/login no muestra 'America/Lima'."""
    resp_fav = cliente.get("/favicon.ico", follow_redirects=False)
    assert resp_fav.status_code in (200, 301, 302)

    resp_login = cliente.get("/auth/login")
    html = resp_login.data.decode("utf-8")
    assert "America/Lima" not in html
    assert "Quero Gastrobar" in html
