# ESTADO ACTUAL – léelo primero (actualizado el 07/12/2026)

Archivo para el equipo y el agente. Si algo contradice a otro documento del repo, manda este archivo y luego `AGENTS.md`.
**El plazo de entrega se amplió al domingo 06/12/2026.** Hasta entonces manda la sección 2b (ronda de correcciones críticas); la sección 2 queda como historial.

## 1. Dónde estamos (verificado contra `git` y el código)
- **Desplegado (Render + Neon) = rama `main`.** Contiene las Fases 0, 1, 1.1, 2, 3, 3.0, 3.1, 3.2, 3.R, 3.3, 3.4, 3.5, 3.6, D, S1, S2, 3.7, 3.8, 3.9, **3.10, 3.11** y la Fase 4 recortada (**169 pruebas en verde al momento de ese despliegue**). Las Fases 3.13, 3.14, 3.15 y 3.12 están integradas en `main` con **206 pruebas en verde**. Las migraciones 010, 011 y 012 ya fueron aplicadas en Neon el 06/12/2026. El despliegue de `main` en Render fue confirmado el 06/12/2026 (`/api/v1/salud` responde 200 y `/admin/dias-atencion` existe); falta la prueba funcional real de pedido, reserva y cierre de día, activar el respaldo programado y crear el monitor externo.
  más tres commits `apoyo` posteriores (arreglos en `reservar.html`, `pedir.html` y `base_cliente.html`: cambio de fecha por GET, horas sin segundos, `esc()` en el carrito).
- **Fase 3.7 (pago con comprobante) = INTEGRADA en `main`** (rama `fase-3-7` fusionada). Incluye subida con Pillow, retención, botón único de confirmación, motivo de rechazo OPCIONAL y pruebas de comprobantes.
- **Fase 3.8 (correcciones verificadas) = INTEGRADA en `main`**: `canal`/`creado_por` se guardan (tope web funciona), bootstrap solo crea cuentas si no hay admin, cookie sin `sesion_version` se rechaza, carrito se limpia al confirmar el servidor, acordeón multi-categoría, offcanvas derecho en escritorio, validación visible, favicon y "Abierto ahora" por horario.
- **Fase 3.9 = INTEGRADA en `main`**: `config_local.max_personas_reserva` (migración 008, por defecto 15), rechazo sin motivo en reservas y pedidos, botones "Rechazar todas (N)" con endpoints API, fecha/hora resaltadas. **Aplicar la 008 en Neon antes de desplegar.**
- **Fase 3.10 = HECHA en `main`**: contador de gente sin reserva (`ocupacion_sin_reserva`, migración 009), API `/api/v1/sin-reserva/sumar|restar`, panel "Sin reserva ahora" con un solo + y − (un toque cambia 1; mantener presionado acelera) en la pizarra; `fn_carga_dia` suma esa ocupación. **Aplicar la 009 en Neon antes de desplegar.**
- **Fase 3.11 = HECHA en `main`**: el panel del staff usa la identidad visual del sitio (colores, tipografía y logo), el login lleva directo a la pizarra, el menú ya no muestra la carta pública, el interruptor "Local abierto" bloquea reservas y pedidos web (el staff sí puede operar), y la cola de pedidos permite ver los platos con un toque o pulsación larga, aceptando o rechazando (motivo opcional) desde el mismo detalle. Pruebas nuevas en `tests/test_fase3_11.py`.
- **Fase 4 recortada = HECHA en lo esencial**: `manifest.webmanifest` + íconos + service worker sin caché, `/staff/imprimir/prueba`, `manage.py cargar-demo`, README real. Suite al cierre de esa fase: **169 pruebas en verde**; tras la 3.13, su corrección de zona horaria, la 3.14 y la 3.15: **196**.
- **Pendiente antes de la entrega:** probar en el navegador el recorrido completo en Render, activar el workflow de respaldo y el monitor externo, actualizar manuales/video y los documentos de defensa (conteo de pruebas y trabajo futuro). Las migraciones **010**, **011** y **012** ya están aplicadas en Neon y el despliegue de Render ya responde. La Fase 3.11 está hecha; la 3.15 está integrada (falta activar cron y monitor); la 3.12 está integrada y desplegada (falta la prueba funcional de cierre de día).
- **Fase 4 (instalable, impresión de prueba, demo, README) = HECHA**: existen `manifest.webmanifest`, service worker sin caché, `/staff/imprimir/prueba` y `manage.py cargar-demo`; el README ya no afirma nada que el código no demuestre.
- **Fase 3.16 (liberar mesa y modificar una reserva) = HECHA en la rama `fase-3-16` con 261 pruebas en verde** (07/12/2026). Agrega la columna `reserva.duracion_manual_min` (NULL = automática), el estado final `finalizada`, el botón rojo "Liberar" (`confirmada` → `cancelada`, `llego` → `finalizada`) y "Modificar" (hora solo en `confirmada`; personas, duración y nota en `confirmada` y `llego`). Incluye la migración **014** (aplicada dos veces en la base local para comprobar que es repetible). **Corrección (07/12/2026):** la primera versión de la 014 borraba por error `ck_reserva_forzar_solo_staff` (la web podía forzar el cupo); ya está corregida y la misma migración la repara al volver a ejecutarse. **Falta:** aplicar la 014 corregida en Neon si no se hizo a mano, fusionar la rama a `main`, desplegar y repetir la prueba funcional en Render.
- Después de cada fase se debe aplicar la migración nueva en **Neon** (la base de producción) antes de desplegar; si no, la página falla en producción aunque las pruebas locales pasen.

## 2. Prioridades hasta la entrega (decisión del 01/12/2026)
**Decisión de alcance:** esta entrega se presenta como proyecto final **SIN WhatsApp automático, SIN correo automático y SIN impresión automática desde el servidor**.
Esos tres puntos quedan documentados como **trabajo futuro** y no se mencionan como funciones entregadas (ver sección 6).

| Prioridad | Fase | Qué | Estado |
|---|---|---|---|
| 1 (obligatoria) | 3.7 | Terminar pago con comprobante, probar e integrar a `main` | Hecha |
| 2 (obligatoria) | 3.8 | Correcciones verificadas (ver `FALLOS_VERIFICADOS.md`) | Hecha |
| 3 (obligatoria) | 3.9 | Máximo de personas por reserva web, rechazar sin motivo obligatorio, "Rechazar todas", fecha y hora resaltadas | Hecha |
| 4 (si hay tiempo) | 3.10 | Contador de gente SIN reserva (aforo en sala) | Hecha |
| 5 (si hay tiempo) | 3.11 | Interfaz más simple y gestos en celular (deslizar, mantener presionado) | Hecha: identidad del panel, acceso directo al staff, local cerrado bloquea la web, detalle rápido de pedidos (toque y pulsación larga) y contador sin reserva con +/− |
| 6 (solo si sobra) | 3.12 | Días de atención: activar/desactivar días en vista semanal | Pendiente |
| 7 (obligatoria) | 4 recortada | `manifest` + íconos, `/staff/imprimir/prueba`, `cargar-demo`, README real, manuales y video | Hecha (falta video) |

Regla: **no se empieza una fase sin haber probado e integrado la anterior**. Si el tiempo se acaba, se corta por abajo (3.12, 3.11, 3.10) y se entrega con lo que esté estable en `main`.
Siempre debe quedar un `main` que funcione: nunca integrar una fase con pruebas en rojo el día de la entrega.

## 2b. Ronda de correcciones críticas y cierre (04/12/2026) – MANDA SOBRE LA SECCIÓN 2
**El plazo de entrega se amplió hasta el domingo 06/12/2026.** Orden obligatorio: primero errores críticos, luego rúbrica, luego lo opcional. Una fase a la vez, TDD, `main` siempre estable.
Las causas ya están localizadas en el código (ver `FALLOS_VERIFICADOS.md`, sección F). No reabrir el diagnóstico: reproducir con una prueba en rojo y corregir.

| Orden | Fase | Qué | Migración | Estado |
|---|---|---|---|---|
| 1 | 3.13 | Pedidos web bloqueados fuera del horario y con el local cerrado; margen de gracia de 15 min (editable) antes de vencer una reserva pendiente; pendientes ordenadas por llegada; aviso de pendientes en otros días | 010 | Integrada en `main` (196 pruebas; migración aplicada en Neon el 06/12/2026; falta prueba funcional en Render) |
| 2 | 3.14 | Tope total de platos por pedido web (editable); más platos por WhatsApp | 011 | Integrada en `main` (196 pruebas; migración aplicada en Neon el 06/12/2026; falta prueba funcional en Render) |
| 3 | 3.15 | Rúbrica: respaldo programado (`pg_dump`), cron, monitoreo y plan documentado (el logging estructurado ya existe) | ninguna | Integrada en `main` (196 pruebas; falta activar cron y monitor) |
| 4 | – | Informe, manuales, capturas y anexos (marcadores amarillos del informe) | – | Informe y checklist creados; faltan capturas, video y prueba real en Render |
| 5 (solo si sobra) | 3.12 | Días de atención en vista semanal (pasa a la migración **012**) | 012 | Integrada en `main` (206 pruebas); migración 012 aplicada en Neon y ruta desplegada en Render el 06/12/2026; falta la prueba funcional de cierre de día |
| 6 | 3.16 | Liberar mesa (botón rojo) y modificar una reserva (hora, personas, duración manual y nota) | 014 | **Hecha en la rama `fase-3-16` (261 pruebas); falta aplicar la 014 en Neon, fusionar y desplegar** |

**Decisiones del 04/12/2026**
- **Pedidos web:** se rechazan si NO se cumple `esta_abierto_ahora(config)` (interruptor Y horario `[hora_apertura, hora_cierre)`). Quedó corregido en `crear_pedido_recojo_web` y la página `/pedir` muestra el motivo y deshabilita el botón.
- **Reservas web:** siguen bloqueadas solo por el interruptor. NO se bloquean por la hora actual del día, porque reservar de noche para mañana es válido; la hora reservada ya se valida contra las franjas del horario.
- **Margen de gracia: 15 min por defecto, editable en Administración > Configuración** (`config_local.margen_vencimiento_min`, rango 0 a 60). Una pendiente vence a `hora + margen`, no a la hora exacta. El staff puede confirmarla dentro de ese margen.
- La anticipación mínima NO cambia de significado: una franja deja de ser reservable por la web cuando su inicio es anterior a `ahora + anticipacion_min_min`.
- **Tope total de platos por pedido web** (`config_local.max_platos_pedido`, valor inicial sugerido 20, a confirmar con la dueña). El staff no tiene tope. Mensaje al cliente: para más platos, escribir por WhatsApp (`wa.me`).
- **Orden y concurrencia:** las pendientes se ordenan por `creado_en` (quien llegó primero). No se agrega un límite global por rango de tiempo ni librerías nuevas; ya existen el tope de reservas web por teléfono en 24 h y el índice único contra reservas duplicadas.
- **Cuenta de cliente con correo y teléfono: APLAZADA** (después de la entrega). Es demasiado para el domingo y trae responsabilidad sobre datos personales y claves. Si se retoma: verificación por código (OTP) antes que cuentas con clave, passkeys como mejora posterior.
- **Correos automáticos: sin decidir.** No implementar sin confirmación explícita del equipo. Si se hace: solo si 3.13 a 3.15 están desplegadas, con proveedor por API HTTP (Render gratuito puede bloquear SMTP; verificarlo), envío en segundo plano que nunca bloquee la reserva ni el pedido, y versión mínima (aviso al admin y correo al cliente al aceptar o rechazar, solo si dejó correo).

**Plan por día:** viernes 04/12 = fase 3.13 y despliegue con prueba real de pedido y reserva; sábado 05/12 = 3.14 y 3.15 (hechas), informe y capturas; domingo 06/12 = cierre: informe final, 3.12 opcional en rama y entrega.

**Estado de la 3.13 (04/12/2026):** integrada en `main`; la migración **010** se aplicó en la base local y en Neon el 06/12/2026. Falta confirmar el despliegue de Render y hacer la prueba funcional real. La verificación visual en navegador y la prueba real en Render + Neon siguen pendientes.

**Estado de la 3.14 (05/12/2026):** integrada en `main` con **196 pruebas en verde**. La migración **011** se aplicó en la base local y en Neon el 06/12/2026. Falta confirmar el despliegue de Render y hacer la prueba funcional. El tope total de platos se aplica solo a pedidos web; el staff no tiene tope.

**Estado de la 3.15 (05/12/2026):** integrada en `main` con **196 pruebas en verde**. Incluye `manage.py respaldar-bd`, el workflow `.github/workflows/respaldo.yml` y `/api/v1/salud` con base y versión. Se generó un respaldo real local. Falta que el equipo configure el secreto `DATABASE_URL`, ejecute el workflow una vez, cree el monitor externo y guarde las capturas. Ver `MANUAL_TECNICO.md`.

**Estado de la 3.12 (06/12/2026):** integrada en `main` con **206 pruebas en verde**. Incluye la tabla `dia_cerrado` (migración 012), la vista semanal en Administración > Días de atención, el bloqueo de reservas y pedidos web para esos días y el aviso de reservas afectadas sin cancelarlas. La migración 012 se aplicó en la base local y en Neon el 06/12/2026. La ruta `/admin/dias-atencion` ya está desplegada en Render; falta la prueba funcional de cerrar y reabrir un día con una cuenta de administrador.

**Estado de la 3.16 (07/12/2026):** hecha en la rama `fase-3-16` con **261 pruebas en verde** (207 previas + 54 nuevas). Cierra el hueco de las reservas `llego`, que antes no tenían forma de liberar la mesa: ahora "Liberar" deja `cancelada` una confirmada y `finalizada` una con el cliente sentado. Agrega "Modificar" (menú ⋮, detalle y pulsación larga de 600 ms) con hora, personas, duración manual y nota. La migración **014** se aplicó dos veces en la base local (es repetible) y `python manage.py verificar-bd` responde "Todo listo". **Falta:** respaldar la base, aplicar la 014 en Neon, fusionar a `main`, desplegar y repetir la prueba en Render.

**Corrección de zona horaria (04/12/2026):** el vencimiento automático comparaba `fecha + hora` (TIMESTAMP sin zona) contra `ahora` (TIMESTAMPTZ). En Neon la sesión suele estar en UTC, así que una reserva de 9:00 pm podía rechazarse a las 8:30 pm de Lima. Ahora el SQL compara explícitamente con `AT TIME ZONE 'America/Lima'` para pendientes y para confirmadas. No requiere migración nueva; sí requiere desplegar el código corregido.

## 3. Decisiones ya tomadas
- Franja de 30 min. Tiempo en mesa: 1 a 3 personas 30 min, 4 a 7 personas 60 min, 8 o más 90 min (editables en Configuración).
- Anticipación mínima por defecto: 30 min (editable en Configuración).
- Imágenes (comprobantes y fotos de platos) se guardan en la base de datos, no en disco. Los comprobantes se borran a los 30 días.
- El comprobante de pago es solo apoyo: el staff verifica en su Yape real y confirma con un botón.
- El atajo "local directo a entregado" quedó descartado por ahora.
- **Sin cuenta de cliente.** Teléfono obligatorio y correo opcional. La protección contra datos falsos es que nada entra a cocina ni capacidad sin una acción del staff.
- **Nuevo (01/12/2026): máximo de personas por reserva web = 15 por defecto** (editable en Configuración). Para grupos mayores el cliente contacta por WhatsApp (enlace `wa.me`, sin API) o llama.
- **Nuevo (01/12/2026): rechazar una reserva o un pedido NO exige escribir un motivo.** El motivo es opcional.
- **Nuevo (01/12/2026): "Rechazar todas"** las solicitudes pendientes de un solo paso, con confirmación que muestra cuántas son.
- **Nuevo (01/12/2026): contador de gente sin reserva** (grupos que llegan sin reservar y ocupan mesa en la hora actual). Reemplaza la mala práctica de crear reservas falsas para contar aforo.
- Impresión en tiquetera en esta entrega: **niveles 1 y 2** (botón Imprimir y `--kiosk-printing`, ver `GUIA_IMPRESION.md`). Funciona igual para pedidos y reservas aceptados desde la web. La impresión automática desde el servidor es trabajo futuro.
- Datos reales del local: WhatsApp 996908138, Av. Inca Garcilaso de la Vega 54 (Villa María del Triunfo), Google Maps `https://maps.app.goo.gl/rATMHp75PEziVzCQ8`, Facebook `GastrobarPiqueosTragos` e Instagram `quero_gastrobar`. Paleta: rojo `#c8382b`, naranja `#e08a2e`, amarillo `#f2b233`, crema `#faf7f2`, tinta `#1e1b18`.
- Eslogan provisional (editable en Administración > Configuración): "El sabor del mar y lo criollo, en un solo lugar."

## 4. Cómo se trabaja (resumen de `AGENTS.md` sección 14)
1. Plan primero, aprobación después (en la entrega, el plan debe ser corto: máximo 15 líneas).
2. TDD: prueba en rojo (commit `test:`) → código mínimo en verde (`feat:` o `fix:`) → refactor. Mostrar la salida roja y la verde.
3. Una rama por fase; al terminar con todo en verde, integrar a `main`. Nunca versionar `.venv/`, `.env`, `__pycache__/` ni `.vscode/`.
4. Cambios de base de datos: scripts repetibles y numerados en `migraciones/` (existen 001 a 006; la 3.7 usa la **007**, la 3.9 la **008**, la 3.10 la **009**, la 3.13 la **010**, la 3.14 la **011**, la 3.12 la **012** y la 3.16 la **014**) y el mismo resultado en `schema.sql`. Aplicar la migración en Neon antes de desplegar.
5. Probar en el navegador y reportar. Los documentos de defensa solo afirman lo que el código y `git log` demuestran.
6. Saltos de línea: el repo muestra cientos de archivos "modificados" por CRLF/LF. Agregar el `.gitattributes` incluido en este paquete y hacer `git add --renormalize .` en un commit aparte (`chore:`) antes de seguir.

## 5. Pendiente de decidir (equipo / dueña)
- Confirmar con la dueña si la **carta pública** (`/carta`) debe seguir existiendo: hoy solo se llega por URL directa.
- Confirmar el vencimiento automático (pendientes vencidas → rechazadas; confirmadas sin "Llegó" → no llegó): puede inflar las estadísticas de "no llegó". Desde el 04/12 las pendientes vencen con 15 min de margen (3.13).
- Valor inicial de `max_platos_pedido` (sugerido 20) con la dueña.
- Activar la Fase 3.15 en producción: crear el secreto `DATABASE_URL` en GitHub Actions, ejecutar el workflow de respaldo una vez, guardar la captura y crear el monitor externo sobre `/api/v1/salud`.
- Si el error 500 al hacer pedidos en producción sigue ocurriendo: pedir el traceback de Render y la salida de `python manage.py verificar-bd` contra Neon antes de tocar código.
- Aplicar `migraciones/014_liberar_y_modificar.sql` en Neon, fusionar `fase-3-16` a `main` y desplegar; el código nuevo llama a `fn_hay_cupo` con 5 argumentos y falla si la migración no está aplicada.
- Dominio propio y plan de hosting definitivo (el plan gratuito de Render "duerme": la primera visita puede tardar o dar 503; abrir la página unos minutos antes de la demostración).
- Qué significa exactamente "no permitir reservar el día anterior" cuando un día está cerrado (Fase 3.12): se asume que **sí** se puede reservar el domingo para el martes si el lunes está cerrado; lo que se bloquea es reservar y pedir PARA el lunes.

## 6. Fuera de la entrega (trabajo futuro; no implementar ahora)
- WhatsApp: mensajes automáticos, botón "Avisar por WhatsApp" con textos redactados, API oficial, aceptar/rechazar por WhatsApp, recibir reservas por WhatsApp (antiguas Fases 3.8, 5A y 5C). Costos y límites en `WHATSAPP_COSTOS.md`.
- Correo automático al cliente con los datos de su pedido o reserva y tabla `notificacion` (sin decidir; ver 2b).
- Cuenta de cliente con correo y teléfono verificados (aplazada; ver 2b).
- Impresión automática desde el servidor con agente local (antigua Fase 5B).
- Verificación del contacto con código por correo (para confirmar que el correo o teléfono es del cliente).
- Inicio de sesión del staff con huella, rostro o patrón del dispositivo (passkeys / WebAuthn; requiere HTTPS, una tabla nueva y pruebas en dispositivos reales).
- Imágenes de platos (antigua Fase 3.9), app móvil nativa (descartada).

## 7. No hacer
Usar la API de WhatsApp, agregar ORM o frameworks de JavaScript, volver a escribir SQL dentro de servicios o rutas, tocar fases cerradas sin pedirlo, ni inventar datos del local.
