"""DAO de los días cerrados (Fase 3.12). Sin reglas de negocio."""
from app.db import consultar_todos, consultar_uno, ejecutar


class DiaCerradoDAO:
    """Acceso a la tabla dia_cerrado."""

    def listar_entre(self, desde, hasta):
        """Días cerrados en un rango inclusivo, ordenados por fecha."""
        return consultar_todos(
            """SELECT fecha, motivo, creado_por, creado_en
               FROM dia_cerrado
               WHERE fecha BETWEEN %s AND %s
               ORDER BY fecha""",
            (desde, hasta),
        )

    def esta_cerrado(self, fecha):
        """True si la fecha tiene una fila en dia_cerrado."""
        fila = consultar_uno("SELECT 1 FROM dia_cerrado WHERE fecha = %s", (fecha,))
        return fila is not None

    def cerrar(self, fecha, motivo=None, creado_por=None):
        """Cierra un día. Si ya estaba cerrado, actualiza motivo y autor."""
        ejecutar(
            """INSERT INTO dia_cerrado (fecha, motivo, creado_por)
               VALUES (%s, %s, %s)
               ON CONFLICT (fecha) DO UPDATE
               SET motivo = EXCLUDED.motivo,
                   creado_por = EXCLUDED.creado_por,
                   creado_en = now()""",
            (fecha, motivo, creado_por),
            commit=True,
        )

    def abrir(self, fecha):
        """Reabre un día eliminando su fila."""
        ejecutar("DELETE FROM dia_cerrado WHERE fecha = %s", (fecha,), commit=True)

    def contar_reservas_activas(self, fecha):
        """Reservas que aún ocupan o esperan atención en esa fecha."""
        fila = consultar_uno(
            """SELECT COUNT(*)::INT AS total
               FROM reserva
               WHERE fecha = %s AND estado IN ('pendiente', 'confirmada', 'llego')""",
            (fecha,),
        )
        return int(fila["total"]) if fila else 0
