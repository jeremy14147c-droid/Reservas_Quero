# ESTADO ACTUAL – léelo primero (actualizado el 01/12/2026)

Archivo para el equipo y el agente. Si algo contradice a otro documento del repo, manda este archivo y luego `AGENTS.md`.
**La entrega del proyecto final es el 02/12/2026.** Hasta entonces manda la sección 2 (prioridades) de este archivo.

## 1. Dónde estamos (verificado contra `git` y el código)
- **Desplegado (Render + Neon) = rama `main`.** Contiene las Fases 0, 1, 1.1, 2, 3, 3.0, 3.1, 3.2, 3.R, 3.3, 3.4, 3.5, 3.6, D, S1, S2, 3.7, 3.8, 3.9, **3.10, 3.11** y la Fase 4 recortada (**169 pruebas en verde**)
  más tres commits `apoyo` posteriores (arreglos en `reservar.html`, `pedir.html` y `base_cliente.html`: cambio de fecha por GET, horas sin segundos, `esc()` en el carrito).
- **Fase 3.7 (pago con comprobante) = INTEGRADA en `main`** (rama `fase-3-7` fusionada). Incluye subida con Pillow, retención, botón único de confirmación, motivo de rechazo OPCIONAL y pruebas de comprobantes.
- **Fase 3.8 (correcciones verificadas) = INTEGRADA en `main`**: `canal`/`creado_por` se guardan (tope web funciona), bootstrap solo crea cuentas si no hay admin, cookie sin `sesion_version` se rechaza, carrito se limpia al confirmar el servidor, acordeón multi-categoría, offcanvas derecho en escritorio, validación visible, favicon y "Abierto ahora" por horario.
- **Fase 3.9 = INTEGRADA en `main`**: `config_local.max_personas_reserva` (migración 008, por defecto 15), rechazo sin motivo en reservas y pedidos, botones "Rechazar todas (N)" con endpoints API, fecha/hora resaltadas. **Aplicar la 008 en Neon antes de desplegar.**
- **Fase 3.10 = HECHA en `main`**: contador de gente sin reserva (`ocupacion_sin_reserva`, migración 009), API `/api/v1/sin-reserva/sumar|restar`, panel "Sin reserva ahora" con un solo + y − (un toque cambia 1; mantener presionado acelera) en la pizarra; `fn_carga_dia` suma esa ocupación. **Aplicar la 009 en Neon antes de desplegar.**
- **Fase 3.11 = HECHA en `main`**: el panel del staff usa la identidad visual del sitio (colores, tipografía y logo), el login lleva directo a la pizarra, el menú ya no muestra la carta pública, el interruptor "Local abierto" bloquea reservas y pedidos web (el staff sí puede operar), y la cola de pedidos permite ver los platos con un toque o pulsación larga, aceptando o rechazando (motivo opcional) desde el mismo detalle. Pruebas nuevas en `tests/test_fase3_11.py`.
- **Fase 4 recortada = HECHA en lo esencial**: `manifest.webmanifest` + íconos + service worker sin caché, `/staff/imprimir/prueba`, `manage.py cargar-demo`, README real. Suite: **169 pruebas en verde**.
- **Pendiente antes de la entrega:** desplegar `main` (ejecutar migraciones 008 y 009 en Neon), probar en el navegador el recorrido completo, actualizar manuales/video y los documentos de defensa (conteo de pruebas y trabajo futuro). La Fase 3.11 está hecha; la 3.12 queda como opcional.
- **Fase 4 (instalable, impresión de prueba, demo, README) = HECHA**: existen `manifest.webmanifest`, service worker sin caché, `/staff/imprimir/prueba` y `manage.py cargar-demo`; el README ya no afirma nada que el código no demuestre.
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
4. Cambios de base de datos: scripts repetibles y numerados en `migraciones/` (existen 001 a 006; la 3.7 usa la **007**, la 3.9 la **008**, la 3.10 la **009** y la 3.12 la **010**) y el mismo resultado en `schema.sql`. Aplicar la migración en Neon antes de desplegar.
5. Probar en el navegador y reportar. Los documentos de defensa solo afirman lo que el código y `git log` demuestran.
6. Saltos de línea: el repo muestra cientos de archivos "modificados" por CRLF/LF. Agregar el `.gitattributes` incluido en este paquete y hacer `git add --renormalize .` en un commit aparte (`chore:`) antes de seguir.

## 5. Pendiente de decidir (equipo / dueña)
- Confirmar con la dueña si la **carta pública** (`/carta`) debe seguir existiendo: hoy solo se llega por URL directa.
- Confirmar el vencimiento automático (pendientes vencidas → rechazadas; confirmadas sin "Llegó" → no llegó): puede inflar las estadísticas de "no llegó".
- Dominio propio y plan de hosting definitivo (el plan gratuito de Render "duerme": la primera visita puede tardar o dar 503; abrir la página unos minutos antes de la demostración).
- Qué significa exactamente "no permitir reservar el día anterior" cuando un día está cerrado (Fase 3.12): se asume que **sí** se puede reservar el domingo para el martes si el lunes está cerrado; lo que se bloquea es reservar y pedir PARA el lunes.

## 6. Fuera de la entrega (trabajo futuro; no implementar ahora)
- WhatsApp: mensajes automáticos, botón "Avisar por WhatsApp" con textos redactados, API oficial, aceptar/rechazar por WhatsApp, recibir reservas por WhatsApp (antiguas Fases 3.8, 5A y 5C). Costos y límites en `WHATSAPP_COSTOS.md`.
- Correo automático al cliente con los datos de su pedido o reserva (SMTP) y tabla `notificacion`.
- Impresión automática desde el servidor con agente local (antigua Fase 5B).
- Verificación del contacto con código por correo (para confirmar que el correo o teléfono es del cliente).
- Inicio de sesión del staff con huella, rostro o patrón del dispositivo (passkeys / WebAuthn; requiere HTTPS, una tabla nueva y pruebas en dispositivos reales).
- Imágenes de platos (antigua Fase 3.9), app móvil nativa (descartada).

## 7. No hacer
Usar la API de WhatsApp, agregar ORM o frameworks de JavaScript, volver a escribir SQL dentro de servicios o rutas, tocar fases cerradas sin pedirlo, ni inventar datos del local.
