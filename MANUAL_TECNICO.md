# Manual técnico – Quero Gastrobar

> Actualizado el 07/12/2026. Este documento describe **solo lo que está en el
> repositorio y se puede ejecutar**. Lo que todavía depende de una acción del
> equipo (activar un secreto, crear el monitor externo o tomar una captura) se
> marca expresamente como **pendiente de activación**.

## 1. Arquitectura en una mirada

- **Vista:** `app/templates/` + `app/static/`.
- **Controladores:** `app/*/routes.py` y `app/api/routes.py`.
- **Reglas de negocio:** `app/servicios/`.
- **Acceso a datos:** `app/dao/`, con SQL explícito y parametrizado.
- **Base de datos:** PostgreSQL 16; `schema.sql` es la fuente de verdad y
  `migraciones/` contiene los cambios repetibles.
- **Hora oficial:** `America/Lima` mediante `ahora_local()` / `hoy()`.
- **Logs:** `app/logging_config.py` escribe a `stdout` con formato
  `fecha | nivel | módulo | mensaje`, en hora de Lima. Render captura ese
  `stdout` automáticamente.

Para la explicación detallada del flujo MVC + Servicios + DAO, ver
`GUIA_ENTENDER_EL_PROYECTO.md` y `DEFENSA_RUBRICA.md`.

## 2. Monitoreo y salud (Anexo A.6)

### 2.1 Endpoint `/api/v1/salud`

Es público, no requiere login y no devuelve datos de clientes ni secretos.
Comprueba la base de datos con `SELECT 1` y devuelve la versión de la app.

Respuesta normal (`HTTP 200`):

```json
{
  "ok": true,
  "datos": {
    "estado": "vivo",
    "base_datos": "ok",
    "version": "3.15.0"
  }
}
```

Si PostgreSQL no responde (`HTTP 503`):

```json
{
  "ok": false,
  "datos": {
    "estado": "degradado",
    "base_datos": "error",
    "version": "3.15.0"
  },
  "error": {
    "codigo": "BASE_DATOS_NO_DISPONIBLE",
    "mensaje": "La base de datos no responde."
  }
}
```

El monitor debe mirar el **código HTTP**, no solo el contenido. La versión se
puede cambiar con la variable de entorno `APP_VERSION`; si no se define, usa
`3.15.0`.

### 2.2 Monitor externo gratuito

Procedimiento recomendado (UptimeRobot, Better Stack o similar):

1. Crear una cuenta gratuita.
2. Agregar un monitor HTTP(S) a
   `https://<dominio-de-render>/api/v1/salud`.
3. Intervalo: 5 minutos.
4. Considerar caída cuando el código sea distinto de 200 durante 2 revisiones
   seguidas.
5. Configurar aviso por correo al equipo.

**Pendiente de activación:** crear el monitor y tomar la captura. El endpoint ya
funciona; la cuenta externa no vive en el repositorio.

### 2.3 Métricas de Render

En el panel de Render, revisar por servicio:

- CPU y memoria: detectar picos o falta de memoria.
- Tiempo de respuesta y errores 5xx.
- Reinicios inesperados.
- Plan gratuito: el servicio “duerme” tras un periodo sin visitas. Abrir la web
  unos minutos antes de la demostración o usar el monitor externo para evitar
  el primer 503.

### 2.4 Métricas clave del sistema

| Métrica | Cómo se obtiene | Objetivo / uso |
|---|---|---|
| Disponibilidad | Monitor externo sobre `/api/v1/salud` | Avisar si hay 2 fallos seguidos |
| Tiempo de respuesta | Métricas de Render o monitor | Vigilar p95; investigar si supera ~1 s |
| Errores 5xx | Logs y métricas de Render | Vigilar tendencia; revisar el traceback |
| Pedidos pendientes sin atender | `SELECT COUNT(*) FROM pedido WHERE estado = 'pendiente';` | Debe bajar rápido; si crece, revisar caja |
| Reservas pendientes del día | `SELECT COUNT(*) FROM reserva WHERE estado = 'pendiente' AND fecha = (now() AT TIME ZONE 'America/Lima')::date;` | El vencimiento automático las cierra; si quedan, revisar pizarra |
| Pedidos en cocina | `SELECT COUNT(*) FROM pedido WHERE estado = 'en_preparacion';` | Comparar con capacidad del turno |
| Respaldo ejecutado | GitHub Actions > respaldo | Debe completarse al menos una vez al día |

Estas consultas son de apoyo para revisión manual; no reemplazan una alerta
automática. No se guardan totales calculados en la base.

## 3. Respaldos (Anexo A.5)

### 3.1 Comando real

```bash
python manage.py respaldar-bd
```

Opcionalmente se puede indicar otra carpeta:

```bash
python manage.py respaldar-bd --salida respaldos
```

El comando:

1. Lee `DATABASE_URL` (no la imprime).
2. Busca `pg_dump` en `PATH`, en la variable `PG_DUMP` o en la instalación típica
   de PostgreSQL en Windows.
3. Crea la carpeta de salida si no existe.
4. Genera un archivo con nombre único:
   `respaldos/quero_AAAAMMDD_HHMMSS.sql`.
5. Falla con un mensaje claro si `pg_dump` no existe o si el archivo queda vacío.

La carpeta `respaldos/` está en `.gitignore`; los respaldos **nunca** se suben al
repositorio.

En Windows, si `pg_dump` no está en el `PATH`, se puede indicar la ruta:

```powershell
$env:PG_DUMP="C:\Program Files\PostgreSQL\16\bin\pg_dump.exe"
python manage.py respaldar-bd
```

### 3.2 Evidencia local

El 05/12/2026 se generó un respaldo real contra la base local:

```text
respaldos/quero_20261205_123529.sql
61.7 KB
13 tablas CREATE TABLE
```

El archivo no se versiona; es evidencia local de que el comando funciona.

### 3.3 Restauración

El respaldo es SQL plano, así que se restaura con `psql`.

En local, sobre una base nueva:

```bash
createdb quero_restaurado
psql "postgresql://usuario:clave@localhost:5433/quero_restaurado" \
  -f respaldos/quero_20261205_123529.sql
```

En Neon:

1. Crear una base o rama de prueba (no restaurar sobre producción sin avisar).
2. Abrir **SQL Editor** o usar `psql` con la cadena de esa base.
3. Ejecutar el archivo.
4. Verificar con:

```powershell
$env:DATABASE_URL="postgresql://...cadena-de-la-base-restaurada..."
python manage.py verificar-bd
```

### 3.4 Retención y seguridad

- Los respaldos locales se guardan fuera de Git.
- El workflow de GitHub conserva el artefacto **30 días**.
- `DATABASE_URL` vive en un secreto de GitHub, nunca en el repositorio.
- No pegar la cadena de conexión en capturas, issues o mensajes.
- Probar una restauración antes de confiar en el respaldo.

## 4. Cron jobs y limpieza

### 4.1 Mecanismo real incluido

El repositorio incluye `.github/workflows/respaldo.yml`. Se ejecuta:

- Automáticamente todos los días a las **02:00 de Lima** (`07:00 UTC`).
- Manualmente desde **Actions > Respaldo y limpieza de Quero > Run workflow**.

Pasos del workflow:

1. Instala Python 3.11 y el cliente de PostgreSQL (`postgresql-client`).
2. Instala `requirements.txt`.
3. Ejecuta `python manage.py respaldar-bd --salida respaldos`.
4. Ejecuta `python manage.py liberar-vencidas`.
5. Ejecuta `python manage.py limpiar-comprobantes --dias 30`.
6. Sube `respaldos/*.sql` como artefacto con retención de 30 días.

### 4.2 Activación (la hace el equipo)

1. En GitHub, ir a **Settings > Secrets and variables > Actions**.
2. Crear el secreto `DATABASE_URL` con la cadena de Neon.
3. Ir a **Actions > Respaldo y limpieza de Quero > Run workflow**.
4. Esperar a que termine en verde.
5. Abrir el artefacto `respaldo-quero-<run_id>` y comprobar que contiene el
   archivo `.sql`.
6. Tomar la captura para el informe.

**Pendiente de activación:** el secreto y la primera ejecución real. El archivo
del workflow ya está versionado y las pruebas verifican que contiene el cron,
los comandos y la subida del artefacto.

### 4.3 Alternativa con Render Cron Job

Si el equipo prefiere Render, se puede crear un Cron Job con el comando:

```bash
python manage.py respaldar-bd --salida respaldos && \
python manage.py liberar-vencidas && \
python manage.py limpiar-comprobantes --dias 30
```

Pero el disco de un servicio gratuito de Render es efímero: el archivo se
perdería si no se sube a un almacenamiento externo. Por eso el mecanismo
versionado y recomendado es GitHub Actions con artefactos.

## 5. Procedimiento ante una caída

1. Abrir `/api/v1/salud` y mirar el código HTTP.
2. Si es 503, revisar Render (servicio dormido, reinicio, base de Neon).
3. Revisar los logs de Render buscando `ERROR` y el endpoint afectado.
4. Si la base no responde, revisar el estado de Neon y la variable
   `DATABASE_URL`.
5. Si hubo pérdida de datos, restaurar el último respaldo en una base nueva y
   verificar con `manage.py verificar-bd` antes de cambiar producción.
6. Registrar la causa y la acción tomada.

## 6. Estado real de la Fase 3.15

| Elemento | Estado |
|---|---|
| Logging estructurado a stdout | Implementado |
| `/api/v1/salud` con base y versión | Implementado y probado |
| `manage.py respaldar-bd` | Implementado y probado |
| Respaldo real local | Generado |
| Workflow GitHub con cron | Versionado; falta activar el secreto y ejecutarlo |
| Limpieza de comprobantes y vencidas en el cron | Incluida en el workflow |
| Monitor externo | Pendiente de crear la cuenta |
| Captura de ejecución exitosa | Pendiente de la primera ejecución real |
| Restauración de prueba | Pendiente de ejecutar en una base de prueba |

Todo lo marcado como pendiente requiere una cuenta o un secreto fuera del
repositorio; no se declara como “verificado en producción” hasta que exista la
captura correspondiente.

## 7. Liberar mesa y modificar una reserva (Fase 3.16)

Esta fase cerró un hueco real: una reserva con el cliente ya sentado (`llego`)
no tenía forma de liberar la mesa antes de que terminara su duración automática.
Se implementó con TDD: primero las pruebas en rojo (`tests/unidad/test_fase3_16_servicios.py`
y `tests/test_fase3_16.py`), luego el código mínimo y después el refactor.

### 7.1 Base de datos (migración 014, repetible)

| Cambio | Detalle |
|---|---|
| `reserva.duracion_manual_min` | `SMALLINT NULL` con CHECK: NULL o múltiplo de 5 entre 15 y 480. NULL = automática por tamaño del grupo. |
| Estado `finalizada` | Se agregó al CHECK de `reserva.estado`. Libera el cupo al instante porque `fn_carga_dia` solo cuenta `confirmada` y `llego`. |
| `fn_carga_dia` | El fin de cada reserva es `(fecha + hora) + COALESCE(duracion_manual_min, fn_duracion_estadia(personas))`. |
| `fn_hay_cupo` | Quinto parámetro opcional `p_duracion`; se elimina antes la versión de 4 argumentos para evitar ambigüedad. |

La migración se ejecutó dos veces seguidas en la base local y `python manage.py verificar-bd`
(respuesta **"Todo listo"**) comprueba la columna nueva. **En Neon está pendiente de aplicar**;
el código nuevo llama a `fn_hay_cupo` con 5 argumentos y falla si la migración no está.

**Corrección del 07/12/2026 (migración 014).** La primera versión borraba toda restricción
de `reserva` cuya definición mencionara `estado` y `pendiente`, y eso incluía
`ck_reserva_forzar_solo_staff`: una base migrada dejaba que la web forzara el cupo. Ahora el
bucle solo borra el CHECK de estados (busca `no_llego`) y la migración **repara** esa restricción
si no existe, así que volver a ejecutarla arregla cualquier base dañada. Además, `schema.sql`
nombra la restricción de duración `ck_reserva_duracion_manual_min`, igual que la migración.
Una prueba nueva (`test_migracion_014_es_repetible_y_no_borra_ck_reserva_forzar_solo_staff`)
simula la base dañada, aplica la migración dos veces y comprueba las restricciones, que la web
sigue sin poder forzar el cupo y que solo queda la versión de 5 argumentos de `fn_hay_cupo`.

### 7.2 Capas

- **Servicio** (`app/servicios/reservas.py`): `liberar_reserva()` (`confirmada` → `cancelada`
  con motivo por defecto "Liberada por el staff"; `llego` → `finalizada`; otro estado = error claro),
  `modificar_reserva()` (solo `confirmada`/`llego`, hora solo en `confirmada`, duración manual,
  nota de hasta 300 caracteres, al menos un cambio real y verificación de cupo con la duración
  efectiva excluyendo la propia reserva) y `validar_duracion_manual()`.
- **DAO** (`app/dao/reserva_dao.py`): `hay_cupo(..., duracion=None)`, `modificar(...)`, y todas las
  consultas de reserva devuelven `duracion_manual_min`, `duracion_min`, `duracion_automatica` y
  `hasta`. `liberar_confirmadas_vencidas` respeta la duración manual.
- **API** (`app/api/routes.py`): `POST /api/v1/reservas/<id>/liberar` y
  `POST /api/v1/reservas/<id>/modificar`. El error de cupo responde 409 `CUPO_NO_DISPONIBLE`
  para que la pizarra ofrezca forzar, igual que al confirmar.
- **Vista**: `app/templates/reservas/_modal_modificar.html` (parcial compartida por la pizarra y
  el detalle), botón "Liberar", pulsación larga de 600 ms y la marca `⏱` cuando la duración fue
  editada.

### 7.3 Cómo se probó

- Suite completa: **261 pruebas en verde** (207 previas + 54 nuevas).
- En el navegador: reserva de 8 pax a las 13:00 → "Llegó" → duración 120 min (ocupa hasta las 15:00);
  "Liberar" la deja `finalizada`, desaparece de la pizarra y `/reservar` vuelve a ofrecer las horas;
  "Modificar" cambia hora y personas y, sin cupo, avisa y permite forzar (marca "Forzada");
  una pendiente no muestra "Liberar" ni "Modificar"; la pulsación larga abre el modal.

