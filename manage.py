"""Script de gestión en consola para Quero Gastrobar.
Comandos disponibles:
  python manage.py init-db
  python manage.py cargar-ejemplo
  python manage.py crear-admin
"""
import os
import sys
import click
from werkzeug.security import generate_password_hash
from app import create_app
from app.db import obtener_db, ejecutar, consultar_uno

app = create_app()


@app.cli.command("init-db")
def init_db():
    """Ejecuta el archivo schema.sql en la base de datos."""
    ruta_schema = os.path.join(os.path.dirname(__file__), "schema.sql")
    if not os.path.exists(ruta_schema):
        click.secho(f"Error: No se encontró {ruta_schema}", fg="red")
        return

    with open(ruta_schema, "r", encoding="utf-8") as f:
        sql = f.read()

    click.echo("Ejecutando schema.sql...")
    db = obtener_db()
    with db.cursor() as cur:
        cur.execute(sql)
    db.commit()
    click.secho("Base de datos inicializada correctamente con schema.sql.", fg="green")


@app.cli.command("cargar-ejemplo")
def cargar_ejemplo():
    """Ejecuta el archivo seed.sql con datos de ejemplo."""
    ruta_seed = os.path.join(os.path.dirname(__file__), "seed.sql")
    if not os.path.exists(ruta_seed):
        click.secho(f"Error: No se encontró {ruta_seed}", fg="red")
        return

    with open(ruta_seed, "r", encoding="utf-8") as f:
        sql = f.read()

    click.echo("Cargando datos de ejemplo desde seed.sql...")
    db = obtener_db()
    with db.cursor() as cur:
        cur.execute(sql)
    db.commit()
    click.secho("Datos de ejemplo cargados exitosamente.", fg="green")


@app.cli.command("crear-admin")
@click.option("--nombre", prompt="Nombre completo del administrador", help="Nombre del administrador")
@click.option("--correo", prompt="Correo electrónico", help="Correo electrónico")
@click.option("--password", prompt=True, hide_input=True, confirmation_prompt=True, help="Contraseña")
def crear_admin(nombre, correo, password):
    """Crea una cuenta inicial de administrador con debe_cambiar_clave en FALSE."""
    correo_limpio = correo.strip().lower()

    existente = consultar_uno("SELECT personal_id FROM personal WHERE lower(correo) = %s", (correo_limpio,))
    if existente:
        click.secho(f"Error: Ya existe un usuario registrado con el correo {correo_limpio}.", fg="red")
        return

    password_hash = generate_password_hash(password)

    ejecutar(
        "INSERT INTO personal (nombre, correo, password_hash, rol, activo, debe_cambiar_clave) "
        "VALUES (%s, %s, %s, 'admin', TRUE, FALSE)",
        (nombre.strip(), correo_limpio, password_hash)
    )

    click.secho(f"¡Administrador '{nombre.strip()}' ({correo_limpio}) creado exitosamente!", fg="green")


@app.cli.command("liberar-vencidas")
def liberar_vencidas():
    """Cierra de forma automática las reservas pendientes o confirmadas vencidas."""
    from app.servicios import reservas as servicio_reservas
    resultado = servicio_reservas.liberar_reservas_vencidas()
    click.secho(
        f"Reservas liberadas/cerradas: {resultado['total']} "
        f"({resultado['pendientes_rechazadas']} pendientes vencidas -> rechazadas, "
        f"{resultado['confirmadas_no_llego']} confirmadas vencidas -> no_llego).",
        fg="green"
    )


@app.cli.command("limpiar-comprobantes")
@click.option("--dias", default=30, help="Días de retención para comprobantes de pedidos cerrados (por defecto 30)")
def limpiar_comprobantes(dias):
    """Borra comprobantes de pedidos entregados, rechazados o cancelados con más de N días (Fase 3.7)."""
    from app.servicios import pedidos as servicio_pedidos
    total = servicio_pedidos.limpiar_comprobantes_antiguos(dias=dias)
    click.secho(f"Limpieza completada: se eliminaron {total} comprobante(s) antiguos (retención: {dias} días).", fg="green")


if __name__ == "__main__":
    app.cli()
