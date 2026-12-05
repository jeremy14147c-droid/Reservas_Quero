"""Utilidades puras para respaldos de la base de datos (Fase 3.15).

No se conecta a PostgreSQL ni ejecuta pg_dump: solo arma el nombre del archivo,
el comando seguro (sin pasar por una shell) y una URL visible sin contraseña.
Así se puede probar sin base de datos y sin tener pg_dump instalado.
"""
from urllib.parse import urlsplit, urlunsplit


def nombre_respaldo(ahora):
    """Devuelve un nombre único con fecha y hora, por ejemplo quero_20261205_183045.sql."""
    return f"quero_{ahora:%Y%m%d_%H%M%S}.sql"


def redactar_database_url(database_url):
    """Oculta la contraseña de DATABASE_URL para mostrarla en documentos o logs."""
    if not database_url:
        return ""
    partes = urlsplit(database_url)
    if not partes.password:
        return database_url

    usuario = partes.username or ""
    host = partes.hostname or ""
    puerto = f":{partes.port}" if partes.port else ""
    netloc = f"{usuario}:***@{host}{puerto}"
    return urlunsplit((partes.scheme, netloc, partes.path, partes.query, partes.fragment))


def construir_comando_pg_dump(database_url, ruta_salida, pg_dump="pg_dump"):
    """Arma el comando de pg_dump como lista para no exponer la URL a una shell.

    `--no-password` evita que un cron quede esperando una contraseña interactiva.
    La URL se pasa como argumento del proceso; el comando está pensado para un
    equipo del local o un runner de CI, no para mostrarse al cliente.
    """
    return [
        pg_dump,
        "--dbname",
        database_url,
        "--no-owner",
        "--no-privileges",
        "--no-password",
        "--format=plain",
        f"--file={ruta_salida}",
    ]
