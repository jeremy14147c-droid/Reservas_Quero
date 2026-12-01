"""DAO del contador de gente SIN reserva (Fase 3.10)."""
from app.db import consultar_todos, consultar_uno, ejecutar, ejecutar_retornando


class SinReservaDAO:
    """Acceso a la tabla ocupacion_sin_reserva. Sin reglas de negocio."""

    def insertar(self, personas, desde, hasta, creado_por=None):
        return ejecutar_retornando(
            """INSERT INTO ocupacion_sin_reserva (personas, desde, hasta, creado_por)
               VALUES (%s, %s, %s, %s)
               RETURNING ocupacion_id, personas, desde, hasta""",
            (personas, desde, hasta, creado_por),
        )

    def listar_vigentes(self, ahora):
        return consultar_todos(
            """SELECT ocupacion_id, personas, desde, hasta
               FROM ocupacion_sin_reserva
               WHERE desde <= %s AND hasta > %s
               ORDER BY desde, ocupacion_id""",
            (ahora, ahora),
        )

    def total_vigente(self, ahora):
        fila = consultar_uno(
            """SELECT COALESCE(SUM(personas), 0)::INT AS total
               FROM ocupacion_sin_reserva
               WHERE desde <= %s AND hasta > %s""",
            (ahora, ahora),
        )
        return fila["total"] if fila else 0

    def quitar_del_mas_reciente(self, personas, ahora):
        """Recorta o elimina el grupo vigente mas reciente. Devuelve cuanto se quito."""
        fila = consultar_uno(
            """SELECT ocupacion_id, personas FROM ocupacion_sin_reserva
               WHERE desde <= %s AND hasta > %s
               ORDER BY desde DESC, ocupacion_id DESC LIMIT 1""",
            (ahora, ahora),
        )
        if not fila:
            return 0
        quitadas = min(personas, fila["personas"])
        if quitadas >= fila["personas"]:
            ejecutar(
                "DELETE FROM ocupacion_sin_reserva WHERE ocupacion_id = %s",
                (fila["ocupacion_id"],),
                commit=True,
            )
        else:
            ejecutar(
                "UPDATE ocupacion_sin_reserva SET personas = personas - %s WHERE ocupacion_id = %s",
                (quitadas, fila["ocupacion_id"]),
                commit=True,
            )
        return quitadas
