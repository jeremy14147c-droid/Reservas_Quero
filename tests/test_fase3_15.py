"""Pruebas de la Fase 3.15: respaldo, cron y monitoreo.

Cubre:
- El comando de respaldo se arma con pg_dump sin ejecutarlo en la prueba.
- El nombre del archivo lleva fecha y hora.
- La URL de la base se puede mostrar sin la contraseña.
- El comando `respaldar-bd` crea el archivo (con un pg_dump simulado).
- `/api/v1/salud` informa base de datos y versión, y responde 503 si falla.
- El workflow de GitHub deja listo el cron, el respaldo y la limpieza.
"""
import subprocess
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from app.db import consultar_uno

RAIZ = Path(__file__).resolve().parents[1]
ZONA_LIMA = ZoneInfo("America/Lima")


def test_comando_pg_dump_incluye_url_y_archivo_sin_ejecutar():
    """El comando se arma como lista, sin pasar por una shell."""
    from app.servicios.respaldo import construir_comando_pg_dump

    comando = construir_comando_pg_dump(
        "postgresql://usuario:clave@localhost:5432/quero",
        "respaldos/quero_20261205_183000.sql",
        pg_dump="C:/PostgreSQL/bin/pg_dump.exe",
    )

    assert comando[0] == "C:/PostgreSQL/bin/pg_dump.exe"
    assert "--dbname" in comando
    assert "postgresql://usuario:clave@localhost:5432/quero" in comando
    assert "--format=plain" in comando
    assert "--no-password" in comando
    assert "--file=respaldos/quero_20261205_183000.sql" in comando


def test_nombre_respaldo_lleva_fecha_y_hora():
    """El respaldo no se sobrescribe: cada ejecución usa un nombre distinto."""
    from app.servicios.respaldo import nombre_respaldo

    momento = datetime(2026, 12, 5, 18, 30, 45, tzinfo=ZONA_LIMA)
    assert nombre_respaldo(momento) == "quero_20261205_183045.sql"


def test_redactar_url_oculta_la_contrasena():
    """La URL se puede mostrar en documentación o logs sin filtrar la clave."""
    from app.servicios.respaldo import redactar_database_url

    visible = redactar_database_url(
        "postgresql://usuario:clave-secreta@localhost:5432/quero"
    )
    assert "clave-secreta" not in visible
    assert "usuario:***@localhost:5432" in visible


def test_respaldar_bd_crea_archivo_con_pg_dump_simulado(monkeypatch, tmp_path):
    """Prueba el comando completo sin instalar ni ejecutar pg_dump de verdad."""
    import manage

    def ejecutar_falso(comando, **kwargs):
        destino = next(
            argumento.split("=", 1)[1]
            for argumento in comando
            if argumento.startswith("--file=")
        )
        Path(destino).write_text("-- respaldo simulado\n", encoding="utf-8")
        return subprocess.CompletedProcess(comando, 0, stdout="", stderr="")

    monkeypatch.setattr(manage, "_encontrar_pg_dump", lambda: "pg_dump")
    monkeypatch.setattr(manage.subprocess, "run", ejecutar_falso)

    resultado = manage.app.test_cli_runner().invoke(
        manage.respaldar_bd, ["--salida", str(tmp_path)]
    )

    assert resultado.exit_code == 0, resultado.output
    archivos = list(tmp_path.glob("quero_*.sql"))
    assert len(archivos) == 1
    assert archivos[0].read_text(encoding="utf-8").startswith("-- respaldo")


def test_api_salud_informa_base_de_datos_y_version(cliente):
    """/api/v1/salud sirve para un monitor externo: base viva y versión."""
    respuesta = cliente.get("/api/v1/salud")
    assert respuesta.status_code == 200
    datos = respuesta.get_json()

    assert datos["ok"] is True
    assert datos["datos"]["estado"] == "vivo"
    assert datos["datos"]["base_datos"] == "ok"
    assert datos["datos"]["version"] == "3.15.0"
    assert consultar_uno("SELECT 1 AS ok")["ok"] == 1


def test_api_salud_responde_503_si_la_base_falla(cliente, monkeypatch):
    """Un monitor debe detectar la caída con el código HTTP, no solo leyendo JSON."""

    def fallar(*args, **kwargs):
        raise RuntimeError("base de datos no disponible")

    monkeypatch.setattr("app.api.routes.consultar_uno", fallar)

    respuesta = cliente.get("/api/v1/salud")
    assert respuesta.status_code == 503
    datos = respuesta.get_json()

    assert datos["ok"] is False
    assert datos["datos"]["estado"] == "degradado"
    assert datos["datos"]["base_datos"] == "error"
    assert datos["datos"]["version"] == "3.15.0"
    assert datos["error"]["codigo"] == "BASE_DATOS_NO_DISPONIBLE"


def test_workflow_de_respaldo_deja_listo_cron_y_limpieza():
    """El mecanismo real queda versionado, sin secretos dentro del repo."""
    ruta = RAIZ / ".github" / "workflows" / "respaldo.yml"
    assert ruta.exists(), "Falta el workflow de respaldo programado"

    contenido = ruta.read_text(encoding="utf-8")
    assert "schedule:" in contenido
    assert "workflow_dispatch:" in contenido
    assert "secrets.DATABASE_URL" in contenido
    assert "python manage.py respaldar-bd" in contenido
    assert "python manage.py liberar-vencidas" in contenido
    assert "python manage.py limpiar-comprobantes" in contenido
    assert "upload-artifact" in contenido
    assert "postgresql-client" in contenido
