"""Configuración común para las pruebas con pytest."""
from datetime import timedelta
import pytest
from werkzeug.security import generate_password_hash
from app import create_app
from app.config import Config
from app.db import consultar_todos, consultar_uno, ejecutar
from app.utils import hoy


class TestConfig(Config):
    TESTING = True
    WTF_CSRF_ENABLED = False  # Desactivar CSRF durante tests automatizados de formularios


@pytest.fixture
def app():
    """Instancia de la aplicación configurada para pruebas."""
    aplicacion = create_app(TestConfig)
    return aplicacion


@pytest.fixture
def cliente(app):
    """Cliente de pruebas de Flask."""
    return app.test_client()


@pytest.fixture
def usuario_prueba(app):
    """Crea usuarios de prueba para admin y empleado."""
    with app.app_context():
        # Limpiar usuarios de prueba e intentos si existían
        ejecutar("DELETE FROM personal WHERE correo IN ('admin_test@quero.pe', 'empleado_test@quero.pe')")
        ejecutar("DELETE FROM intento_login WHERE correo_lower IN ('admin_test@quero.pe', 'empleado_test@quero.pe')")

        hash_clave = generate_password_hash("clave123")
        ejecutar(
            "INSERT INTO personal (nombre, correo, password_hash, rol, activo, debe_cambiar_clave) "
            "VALUES (%s, %s, %s, 'admin', TRUE, FALSE)",
            ("Admin Prueba", "admin_test@quero.pe", hash_clave)
        )
        ejecutar(
            "INSERT INTO personal (nombre, correo, password_hash, rol, activo, debe_cambiar_clave) "
            "VALUES (%s, %s, %s, 'empleado', TRUE, TRUE)",
            ("Mozo Prueba", "empleado_test@quero.pe", hash_clave)
        )

    yield

    with app.app_context():
        ejecutar("DELETE FROM personal WHERE correo IN ('admin_test@quero.pe', 'empleado_test@quero.pe')")
        ejecutar("DELETE FROM intento_login WHERE correo_lower IN ('admin_test@quero.pe', 'empleado_test@quero.pe')")


@pytest.fixture(autouse=True)
def abrir_dias_base(request):
    """Base de pruebas: abre un rango de fechas durante las pruebas de integración
    para que los tests de otros flujos (reservas, pedidos, cupos) no fallen por
    la regla de días cerrados por defecto. Las pruebas de días cerrados los cierran
    explícitamente. Al terminar elimina solo las filas marcadas con '__prueba__'.
    """
    if not any(f in request.fixturenames for f in ("app", "cliente", "usuario_prueba")):
        yield
        return

    app_inst = request.getfixturevalue("app")
    insertados = []
    with app_inst.app_context():
        existe = consultar_uno("SELECT to_regclass('public.dia_abierto') AS tabla")
        if existe and existe["tabla"]:
            desde = hoy() - timedelta(days=2)
            hasta = hoy() + timedelta(days=20)
            existentes = {
                fila["fecha"]
                for fila in consultar_todos(
                    "SELECT fecha FROM dia_abierto WHERE fecha BETWEEN %s AND %s",
                    (desde, hasta),
                )
            }
            total_dias = (hasta - desde).days + 1
            for indice in range(total_dias):
                fecha_actual = desde + timedelta(days=indice)
                if fecha_actual not in existentes:
                    ejecutar(
                        "INSERT INTO dia_abierto (fecha, motivo) VALUES (%s, %s) ON CONFLICT (fecha) DO NOTHING",
                        (fecha_actual, "__prueba__"),
                    )
                    insertados.append(fecha_actual)

    yield

    if insertados:
        with app_inst.app_context():
            ejecutar(
                "DELETE FROM dia_abierto WHERE fecha = ANY(%s) AND motivo = %s",
                (insertados, "__prueba__"),
            )
