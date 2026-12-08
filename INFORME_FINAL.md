# Informe final – Quero Gastrobar

**Entrega:** 06/12/2026  
**Rama desplegada:** `main`  
**Base de datos:** PostgreSQL 16 (Neon en producción, PostgreSQL local para desarrollo)  
**Estado de las pruebas:** 261 pruebas automatizadas en verde (35 archivos de prueba)

> Este informe solo afirma lo que el código, los comandos y `git log` permiten demostrar.
> No se declara “verificado en producción” hasta completar una prueba real de pedido y reserva
> contra Render + Neon.

---

## 1. Resumen ejecutivo

Se entrega un sistema web para gestionar reservas y pedidos de una pollería pequeña de Lima.
Incluye:

- página pública con carta, reserva, pedido para recojo, seguimiento por enlace y contacto por WhatsApp;
- panel de staff con pizarra de reservas, cola de pedidos, cocina, carta y administración;
- reglas de capacidad, tolerancia, vencimiento automático y cupo calculadas en PostgreSQL;
- pagos con comprobante opcional y confirmación manual del staff;
- impresión manual de tickets desde el navegador;
- respaldo con `pg_dump`, workflow diario de GitHub Actions y endpoint de salud;
- arquitectura MVC + servicios + DAO con SQL parametrizado y pruebas TDD.

El sistema **no implementa** WhatsApp automático, correo automático, impresión automática desde el
servidor, cuentas de cliente, lista de espera walk-in por QR ni modo offline. Esas funciones quedan
como trabajo futuro y están documentadas en `ESTADO_ACTUAL.md` (sección 6).

---

## 2. Alcance entregado

### 2.1. Cliente (sin cuenta)

| Función | Ruta | Estado |
|---|---|---|
| Inicio con identidad del local | `/` | Entregado |
| Carta pública por categorías, buscador y carrito | `/carta`, `/pedir` | Entregado |
| Reserva web (nace `pendiente`) | `/reservar` | Entregado |
| Seguimiento de reserva por token UUID | `/reserva/<token>` | Entregado |
| Pedido de recojo (nace `pendiente`) | `/pedir` | Entregado |
| Seguimiento de pedido por token UUID | `/pedido/<token>` | Entregado |
| Adjuntar captura de pago como apoyo | `/pedido/<token>/comprobante` | Entregado |
| Contacto por WhatsApp, llamada y correo | menú ⋮ / botón flotante | Entregado |

### 2.2. Staff

| Función | Ruta | Estado |
|---|---|---|
| Login y cambio obligatorio de clave | `/auth/login`, `/cambiar-clave` | Entregado |
| Pizarra del día por franjas | `/staff/reservas` | Entregado |
| Detalle, confirmación, rechazo, llegada y cambio de hora | `/staff/reserva/<id>` | Entregado |
| Liberar mesa y modificar una reserva (hora, personas, duración y nota) | `/staff/reservas`, `/staff/reserva/<id>` | En la rama `fase-3-16`, migración 014 pendiente en Neon |
| Rechazar todas las pendientes del día | API + botón | Entregado |
| Contador de personas sin reserva | `/api/v1/sin-reserva/*` | Entregado |
| Cola de pedidos, aceptar, rechazar y cobrar | `/staff/pedidos` | Entregado |
| Cocina con temporizador y botón “Listo” | `/staff/cocina` | Entregado |
| Carta: crear, editar, disponibilidad y precios | `/staff/carta` | Entregado |
| Configuración del local | `/admin/config` | Entregado |
| Días de atención (cerrar/reabrir) | `/admin/dias-atencion` | Entregado |
| Gestión de personal | `/admin/personal` | Entregado |
| Ticket de prueba | `/staff/imprimir/prueba` | Entregado |

### 2.3. Administración y operación

- Configuración editable de aforo, mesas, duración de estadía, franjas, tolerancia, umbrales,
  porcentaje reservable, horario, anticipación, margen de vencimiento y topes web.
- Roles `admin` y `empleado` verificados en el servidor.
- `/api/v1/salud` con estado de la base y versión de la aplicación.
- `manage.py respaldar-bd` y workflow `.github/workflows/respaldo.yml`.
- Limpieza de comprobantes con `manage.py limpiar-comprobantes --dias 30`.
- `manage.py liberar-vencidas` y vencimiento perezoso al consultar la pizarra, el semáforo público
  y la API del día.

---

## 3. Arquitectura y decisiones técnicas

### 3.1. Capas

```
Vista        app/templates/ + app/static/
Controlador  app/*/routes.py + app/api/routes.py
Servicios    app/servicios/ (reglas de negocio, sin Flask y sin SQL)
DAO          app/dao/ (todo el SQL parametrizado)
Datos        schema.sql + PostgreSQL 16
```

La dependencia va en un solo sentido: **ruta → servicio → DAO → `db.py`**. Las rutas no importan
`app.db` ni escriben SQL; los servicios tampoco. Esto se defiende en la sustentación como MVC + DAO
y como separación de responsabilidades.

### 3.2. Decisiones importantes

- **Sin ORM:** la fuente de verdad del cupo, la carga por franja y la duración de estadía son
  funciones SQL (`fn_carga_dia`, `fn_hay_cupo`, `fn_duracion_estadia`). Reimplementarlas en Python
  duplicaría reglas.
- **Hora local:** toda la aplicación usa `America/Lima` mediante `ahora_local()` / `hoy()`.
  El vencimiento compara `fecha + hora` con `AT TIME ZONE 'America/Lima'` para no depender de la
  zona de la sesión de Neon (UTC).
- **Staff decide:** las solicitudes web nacen `pendiente` y no ocupan cupo. El staff confirma,
  rechaza, fuerza cupo o libera. La única excepción es el vencimiento automático por tiempo.
- **Cupo:** la web bloquea; el staff recibe alertas y puede forzar con confirmación explícita.
  Al forzar se guarda `reserva.excede_cupo = TRUE`.
- **Pagos:** el cliente puede adjuntar una captura, pero el staff confirma el pago mirando su
  Yape/Plin real. La captura nunca aprueba el pago sola.
- **Impresión:** solo impresión manual desde el navegador. La impresión automática desde el
  servidor queda fuera porque el servidor en la nube no alcanza la red del local.

---

## 4. Calidad y pruebas

- **261 pruebas automatizadas** en **35 archivos** de `tests/`.
- Pruebas unitarias sin base de datos para reglas puras en `tests/unidad/`.
- Pruebas de integración contra PostgreSQL para cupos, transiciones, comprobantes, salud y respaldo.
- Ciclo TDD documentado en `git log`: commits `test:` antes de `feat:` o `fix:`.
- Suite completa ejecutada: **261 passed**.
- Se corrigió una prueba dependiente de la hora (`tests/test_fase3_5.py`) forzando el horario
  local abierto durante sus POST.

Comando de verificación:

```powershell
.venv\Scripts\python.exe -X utf8 -m pytest -q
```

---

## 5. Seguridad

- Consultas SQL siempre parametrizadas.
- CSRF en formularios con Flask-WTF.
- Contraseñas con `werkzeug.security` (hash `scrypt`).
- Autoescape de Jinja2 activo.
- Validación en el servidor de fechas, horas, teléfonos, correos, montos, cupos y transiciones.
- Tokens UUID en URLs públicas; no se usan ids incrementales para seguimiento.
- Honeypot en formularios públicos.
- Cabeceras `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`,
  `Permissions-Policy` y HSTS en producción.
- Comprobantes: máximo 5 MB, JPEG/PNG/WebP verificados por contenido, reconvertidos con Pillow,
  guardados en `BYTEA` y visibles solo para el staff.
- Sin secretos en el repositorio; `.env` ignorado y `.env.example` con valores falsos.

---

## 6. Operación, respaldo y monitoreo

### 6.1. Migraciones

Las migraciones **010** (`margen_vencimiento_min`), **011** (`max_platos_pedido`),
**012** (`dia_cerrado`) y **013** (`dia_abierto`) fueron aplicadas en Neon el **06/12/2026**, según confirmación
del equipo. La Fase 3.12 está integrada en `main` y desplegada en Render (`/admin/dias-atencion` responde 302 al login); falta la prueba funcional real en producción.
La migración **014** (`duracion_manual_min` y el estado `finalizada`, Fase 3.16) está **pendiente de aplicar en Neon**
y debe ejecutarse antes de desplegar la rama `fase-3-16`.

Para comprobar la base de producción:

```powershell
$env:DATABASE_URL="postgresql://...cadena-de-neon...?sslmode=require"
.venv\Scripts\python.exe manage.py verificar-bd
```

### 6.2. Respaldo

- Comando local: `.venv\Scripts\python.exe manage.py respaldar-bd`.
- Se generó un respaldo real local: `respaldos/quero_20261205_123529.sql` (61.7 KB,
  13 `CREATE TABLE`). El directorio `respaldos/` está ignorado por Git.
- Workflow `.github/workflows/respaldo.yml`: diario a las `0 7 * * *` UTC
  (02:00 America/Lima). Ejecuta respaldo, `liberar-vencidas`, limpieza de comprobantes y sube el
  `.sql` como artefacto de 30 días.
- **Pendiente para cerrar la evidencia:** configurar el secreto `DATABASE_URL` en GitHub,
  ejecutar el workflow una vez y descargar el artefacto. No se declara activo hasta tener esa
  ejecución real.

### 6.3. Monitoreo

- `/api/v1/salud` responde `200` con `{"ok": true, "datos": {"base_datos": "ok", ...}}`.
- Si PostgreSQL falla, responde `503` con `codigo: BASE_DATOS_NO_DISPONIBLE`.
- **Pendiente:** crear un monitor externo gratuito (UptimeRobot o Better Stack) cada 5 minutos y
  guardar la captura. El endpoint ya está listo y probado localmente.

---

## 7. Riesgos conocidos y deuda técnica

| Riesgo / deuda | Impacto | Mitigación actual |
|---|---|---|
| Render gratuito se duerme por inactividad | Primer acceso lento | Abrir la web unos minutos antes de la demo; documentado en README |
| Workflow de respaldo sin ejecución real | No hay evidencia de respaldo automático | Ejecutarlo manualmente y guardar captura |
| Monitor externo no creado | Una caída no avisa sola | Crear monitor sobre `/api/v1/salud` |
| Prueba real en Render + Neon pendiente | No se puede afirmar “verificado en producción” | Hacer pedido y reserva reales y guardar evidencia |
| Impresión solo manual | Depende del equipo y `--kiosk-printing` | Guía en `GUIA_IMPRESION.md` |
| Sin modo offline | Si cae la red no se opera | Banner y botones deshabilitados |
| Sin WhatsApp/correo automático | El aviso es manual | Enlaces `wa.me`, `tel:` y `mailto:` |
| Fase 3.12 desplegada, sin prueba funcional de cierre de día | No se ha comprobado el flujo completo con una cuenta admin en Render | Ruta `/admin/dias-atencion` ya responde; falta cerrar y reabrir un día de prueba |
| Migraciones y despliegue verificados, pero sin pedido/reserva real en producción | No se puede afirmar “verificado en producción” | Hacer un pedido y una reserva reales y guardar evidencia |

---

## 8. Evidencias para la entrega

- `git log --oneline`: ramas por fase, commits `test:`, `feat:`, `fix:`, `docs:` y merges.
- `pytest -q`: 261 pruebas en verde.
- `https://reservas-quero-uejl.onrender.com/api/v1/salud`: HTTP 200 con `base_datos: ok` el 06/12/2026.
- `https://reservas-quero-uejl.onrender.com/admin/dias-atencion`: HTTP 302 al login, ruta de la Fase 3.12 desplegada.
- `respaldos/quero_20261205_123529.sql`: respaldo local real.
- `MANUAL_TECNICO.md`: restauración, workflow, salud y monitoreo.
- `GUIA_IMPRESION.md`: configuración de la tiquetera.
- `DEFENSA_RUBRICA.md` y `GUION_EXPOSICION.md`: defensa de MVC, DAO, SOLID y TDD.
- `ESTADO_ACTUAL.md`: estado real, pendientes y trabajo futuro.
- `FALLOS_VERIFICADOS.md`: errores corregidos y causas.

---

## 9. Conclusión

El sistema queda funcional en local, con la suite completa en verde, las migraciones 010, 011 y
012 aplicadas en Neon y el despliegue de Render confirmado: `/api/v1/salud` responde 200 con
`base_datos: ok` y la ruta `/admin/dias-atencion` ya existe. Para cerrar la entrega sin
afirmaciones falsas, falta:

1. probar un pedido y una reserva reales en producción;
2. probar el cierre y la reapertura de un día desde Administración > Días de atención;
3. activar y ejecutar una vez el workflow de respaldo;
4. crear el monitor externo de `/api/v1/salud`;
5. guardar capturas y grabar el video.

Lo demás (código, pruebas, documentación técnica y de defensa) está en el repositorio y es
verificable con los comandos citados.
