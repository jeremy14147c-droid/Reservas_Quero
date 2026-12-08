"""Script de gestión en consola para Quero Gastrobar.
Comandos disponibles:
  python manage.py init-db
  python manage.py cargar-ejemplo
  python manage.py crear-admin
  python manage.py liberar-vencidas
  python manage.py limpiar-comprobantes
  python manage.py respaldar-bd
  python manage.py verificar-bd
  python manage.py cargar-demo
"""
import glob
import os
import shutil
import subprocess
import sys
from pathlib import Path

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


def _encontrar_pg_dump():
    """Busca pg_dump en PATH, en PG_DUMP o en la instalación típica de Windows."""
    ruta = os.getenv("PG_DUMP") or shutil.which("pg_dump")
    if ruta:
        return ruta

    if os.name == "nt":
        base = os.getenv("ProgramFiles", r"C:\Program Files")
        candidatos = sorted(
            glob.glob(os.path.join(base, "PostgreSQL", "*", "bin", "pg_dump.exe"))
        )
        if candidatos:
            return candidatos[-1]
    return None


@app.cli.command("respaldar-bd")
@click.option(
    "--salida",
    default="respaldos",
    show_default=True,
    help="Carpeta donde se guarda el archivo .sql fechado",
)
def respaldar_bd(salida):
    """Genera un respaldo SQL de la base con pg_dump (Fase 3.15).

    No imprime DATABASE_URL para no filtrar la contraseña en la consola ni en
    los logs de un cron. El archivo queda fuera de Git (carpeta ignorada).
    """
    from app.servicios.respaldo import construir_comando_pg_dump, nombre_respaldo
    from app.utils import ahora_local

    database_url = app.config.get("DATABASE_URL")
    if not database_url:
        click.secho("Error: DATABASE_URL no está configurada.", fg="red")
        sys.exit(1)

    pg_dump = _encontrar_pg_dump()
    if not pg_dump:
        click.secho(
            "Error: no se encontró pg_dump. Instala el cliente de PostgreSQL, "
            "agrégalo al PATH o define la variable PG_DUMP.",
            fg="red",
        )
        sys.exit(1)

    carpeta = Path(salida)
    carpeta.mkdir(parents=True, exist_ok=True)
    destino = carpeta / nombre_respaldo(ahora_local())
    comando = construir_comando_pg_dump(database_url, str(destino), pg_dump)

    click.echo(f"Generando respaldo en {destino} ...")
    resultado = subprocess.run(comando, capture_output=True, text=True)

    if resultado.returncode != 0:
        detalle = (resultado.stderr or "").strip()
        click.secho(f"Error al ejecutar pg_dump: {detalle}", fg="red")
        sys.exit(1)

    if not destino.exists() or destino.stat().st_size == 0:
        click.secho("Error: pg_dump no generó un archivo válido.", fg="red")
        sys.exit(1)

    tamano_kb = destino.stat().st_size / 1024
    click.secho(f"Respaldo listo: {destino} ({tamano_kb:.1f} KB)", fg="green")


@app.cli.command("verificar-bd")
def verificar_bd():
    """Comprueba que la base tenga todas las tablas, columnas, vistas y funciones
    que el codigo necesita. Util antes de desplegar (por ejemplo, contra Neon).
    """
    from app.db import consultar_todos

    tablas = [
        "categoria", "plato", "cliente", "personal", "reserva", "pedido",
        "detalle_pedido", "pago", "comprobante_pago", "ocupacion_sin_reserva",
        "intento_login", "dia_abierto",
    ]
    columnas = [
        ("config_local", "max_personas_reserva"),
        ("config_local", "max_platos_pedido"),
        ("config_local", "anticipacion_min_min"),
        ("config_local", "margen_vencimiento_min"),
        ("config_local", "porcentaje_reservable"),
        ("config_local", "yape_numero"),
        ("config_local", "mensaje_pago"),
        ("personal", "sesion_version"),
        ("reserva", "canal"),
        ("reserva", "creado_por"),
        ("reserva", "excede_cupo"),
        ("reserva", "hora_anterior"),
        ("reserva", "duracion_manual_min"),
        ("pedido", "canal"),
        ("pedido", "creado_por"),
        ("pedido", "motivo_rechazo"),
        ("pedido", "token"),
        ("comprobante_pago", "motivo_rechazo"),
    ]
    vistas = ["v_pedido_resumen", "v_cliente_actividad_24h"]
    funciones = ["fn_carga_dia", "fn_hay_cupo", "fn_duracion_estadia"]

    with app.app_context():
        existentes = {
            fila["nombre"]
            for fila in consultar_todos(
                "SELECT table_name AS nombre FROM information_schema.tables "
                "WHERE table_schema = 'public'"
            )
        }
        columnas_db = {
            (fila["table_name"], fila["column_name"])
            for fila in consultar_todos(
                "SELECT table_name, column_name FROM information_schema.columns "
                "WHERE table_schema = 'public'"
            )
        }
        funciones_db = {
            fila["proname"]
            for fila in consultar_todos(
                "SELECT DISTINCT p.proname FROM pg_proc p "
                "JOIN pg_namespace n ON n.oid = p.pronamespace WHERE n.nspname = 'public'"
            )
        }

    faltantes = []
    click.echo("Revisando la base de datos...\n")
    for tabla in tablas:
        if tabla in existentes:
            click.secho(f"  OK    tabla {tabla}", fg="green")
        else:
            click.secho(f"  FALTA tabla {tabla}", fg="red")
            faltantes.append(f"tabla {tabla}")
    for tabla, columna in columnas:
        if (tabla, columna) in columnas_db:
            click.secho(f"  OK    columna {tabla}.{columna}", fg="green")
        else:
            click.secho(f"  FALTA columna {tabla}.{columna}", fg="red")
            faltantes.append(f"columna {tabla}.{columna}")
    for vista in vistas:
        if vista in existentes:
            click.secho(f"  OK    vista {vista}", fg="green")
        else:
            click.secho(f"  FALTA vista {vista}", fg="red")
            faltantes.append(f"vista {vista}")
    for funcion in funciones:
        if funcion in funciones_db:
            click.secho(f"  OK    funcion {funcion}", fg="green")
        else:
            click.secho(f"  FALTA funcion {funcion}", fg="red")
            faltantes.append(f"funcion {funcion}")

    if faltantes:
        click.secho(
            f"\nFaltan {len(faltantes)} objetos. Aplica las migraciones de "
            f"migraciones/ en orden (001 a 014) sobre esta base.",
            fg="red", bold=True,
        )
        sys.exit(1)
    click.secho("\nTodo listo: la base tiene lo que el codigo necesita.", fg="green", bold=True)


@app.cli.command("cargar-demo")
def cargar_demo():
    """Agrega datos de demostración creíbles SIN borrar datos reales (Fase 4).

    Todo lleva el prefijo DEMO y se ejecuta una sola vez (si ya existe, avisa).
    """
    from app.db import consultar_todos
    from app.servicios.reservas import hoy
    from datetime import timedelta

    with app.app_context():
        existe = consultar_uno("SELECT 1 FROM reserva WHERE nota = 'DEMO' LIMIT 1")
        if existe:
            click.secho("Los datos DEMO ya existen; no se agregó nada.", fg="yellow")
            return

        config = consultar_uno("SELECT * FROM config_local WHERE config_id = 1")
        personal = consultar_uno("SELECT personal_id FROM personal WHERE activo = TRUE ORDER BY personal_id LIMIT 1")
        plato = consultar_uno("SELECT plato_id, precio FROM plato WHERE activo = TRUE ORDER BY plato_id LIMIT 1")
        if not config or not plato:
            click.secho("Faltan configuración o platos: carga seed.sql antes.", fg="red")
            return
        creado_por = personal["personal_id"] if personal else None

        # Clientes demo (teléfonos que empiezan en 9 y no chocan con clientes reales)
        clientes = []
        for i, nombre in enumerate(["DEMO Familia Ríos", "DEMO Grupo Torres", "DEMO Ana Quispe", "DEMO Carlos Vega"]):
            telefono = f"99900000{i}"
            fila = consultar_uno(
                "INSERT INTO cliente (nombre, telefono, acepta_datos) VALUES (%s, %s, TRUE) "
                "ON CONFLICT (telefono) DO UPDATE SET nombre = EXCLUDED.nombre "
                "RETURNING cliente_id",
                (nombre, telefono),
            )
            clientes.append(fila["cliente_id"])

        manana = hoy() + timedelta(days=1)
        apertura = config["hora_apertura"]
        horas = []
        for i in (1, 2, 3):
            h = (apertura.hour * 60 + apertura.minute + i * config["franja_min"]) // 60
            m = (apertura.hour * 60 + apertura.minute + i * config["franja_min"]) % 60
            horas.append(f"{h:02d}:{m:02d}")

        reservas = [
            (clientes[0], manana, horas[0], 4, "confirmada", "staff"),
            (clientes[1], manana, horas[1], 8, "llego", "staff"),
            (clientes[2], manana, horas[2], 2, "pendiente", "web"),
            (clientes[3], hoy(), apertura.strftime("%H:%M"), 50, "confirmada", "staff"),
        ]
        for i, (cliente_id, fecha, hora, pax, estado, canal) in enumerate(reservas):
            ejecutar(
                """INSERT INTO reserva (codigo, cliente_id, fecha, hora, cantidad_personas, nota,
                                        estado, canal, creado_por, excede_cupo)
                   VALUES (%s, %s, %s, %s, %s, 'DEMO', %s, %s, %s, %s)""",
                (f"Q-DEMO{i + 1}", cliente_id, fecha, hora, pax, estado, canal,
                 creado_por if canal == "staff" else None, i == 3),
                commit=True,
            )

        # Pedidos demo en todos los estados
        estados = ["pendiente", "aceptado", "en_preparacion", "listo", "entregado"]
        for i, estado in enumerate(estados):
            tipo = "recojo" if i % 2 == 0 else "local"
            fila = consultar_uno(
                """INSERT INTO pedido (cliente_id, tipo, canal, estado, mesa_referencia, nota, creado_por,
                                       aceptado_en, preparacion_en, listo_en, entregado_en)
                   VALUES (%s, %s, %s, %s, %s, 'DEMO', %s,
                           CASE WHEN %s <> 'pendiente' THEN now() - interval '20 min' END,
                           CASE WHEN %s IN ('en_preparacion','listo','entregado') THEN now() - interval '15 min' END,
                           CASE WHEN %s IN ('listo','entregado') THEN now() - interval '5 min' END,
                           CASE WHEN %s = 'entregado' THEN now() END)
                   RETURNING pedido_id""",
                (clientes[i % len(clientes)], tipo, "web" if tipo == "recojo" else "staff", estado,
                 None if tipo == "recojo" else f"Mesa {i + 1}", creado_por,
                 estado, estado, estado, estado),
            )
            ejecutar(
                "INSERT INTO detalle_pedido (pedido_id, plato_id, cantidad, precio_venta, nota) "
                "VALUES (%s, %s, 2, %s, 'DEMO')",
                (fila["pedido_id"], plato["plato_id"], plato["precio"]),
                commit=True,
            )
            if estado != "pendiente" and creado_por:
                ejecutar(
                    "INSERT INTO pago (pedido_id, monto, medio, confirmado_por) VALUES (%s, %s, 'efectivo', %s)",
                    (fila["pedido_id"], float(plato["precio"]) * 2, creado_por),
                    commit=True,
                )

    click.secho("Datos DEMO agregados: 4 reservas (incluye una excedida) y 5 pedidos en todos los estados.", fg="green")


if __name__ == "__main__":
    app.cli()
