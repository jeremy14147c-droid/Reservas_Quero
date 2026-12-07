"""DAO de los días abiertos explícitamente (Fase 3.12). Sin reglas de negocio."""
from app.db import consultar_todos, consultar_uno, ejecutar


class DiaAbiertoDAO:
    """Acceso a la tabla dia_abierto.

    Sin fila = día cerrado por defecto. Con fila = día abierto para atención web.
    """

    def listar_entre(self, desde, hasta):
        """Días abiertos en un rango inclusivo, ordenados por fecha."""
        return consultar_todos(
            """SELECT fecha, motivo, creado_por, creado_en
               FROM dia_abierto
               WHERE fecha BETWEEN %s AND %s
               ORDER BY fecha""",
            (desde, hasta),
        )

    def esta_abierto(self, fecha):
        """True si la fecha tiene una fila en dia_abierto."""
        fila = consultar_uno("SELECT 1 FROM dia_abierto WHERE fecha = %s", (fecha,))
        return fila is not None

    def abrir(self, fecha, motivo=None, creado_por=None):
        """Abre un día. Si ya estaba abierto, actualiza motivo y autor."""
        ejecutar(
            """INSERT INTO dia_abierto (fecha, motivo, creado_por)
               VALUES (%s, %s, %s)
               ON CONFLICT (fecha) DO UPDATE
               SET motivo = EXCLUDED.motivo,
                   creado_por = EXCLUDED.creado_por,
                   creado_en = now()""",
            (fecha, motivo, creado_por),
            commit=True,
        )

    def cerrar(self, fecha):
        """Cierra un día eliminando su fila."""
        ejecutar("DELETE FROM dia_abierto WHERE fecha = %s", (fecha,), commit=True)

    def contar_reservas_activas(self, fecha):
        """Reservas que aún ocupan o esperan atención en esa fecha."""
        fila = consultar_uno(
            """SELECT COUNT(*)::INT AS total
               FROM reserva
               WHERE fecha = %s AND estado IN ('pendiente', 'confirmada', 'llego')""",
            (fecha,),
        )
        return int(fila["total"]) if fila else 0
