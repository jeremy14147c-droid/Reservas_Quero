# Fase 3.16 – Liberar mesa y modificar una reserva (rama `fase-3-16`; migración 014)

> **EJECUTADA (07/12/2026).** Se implementó completa; la corrección de la migración 014 está en
> `FASE_3_16_AJUSTES.md` (también ejecutada). Estado final: **261 pruebas en verde**.
> Este documento queda como registro de la especificación original, no como trabajo pendiente.

Este archivo se pega tal cual en `PROMPTS_POR_FASE.md` (después de la Fase 3.15) o se le da directo al agente.
Revisado contra el código del zip `Reservas_Quero (8)` (rama `fase-3-12-dias-abiertos`, commit `26521c6`).

## 0. Antes de empezar (lo hace Jeremy, no el agente)
1. La rama `fase-3-12-dias-abiertos` debe estar fusionada con `main` y la migración 013 aplicada en Neon.
2. `git checkout main && git pull && git checkout -b fase-3-16`.
3. En tu PC: `python manage.py respaldar-bd` (respaldo antes de tocar la base).
4. `python -m pytest -q` debe dar todo en verde antes de empezar (hoy son 207 pruebas).

## 1. Qué encontré en el código (hechos verificados)
- El menú ⋮ de la pizarra (`menuContacto` en `app/templates/reservas/pizarra.html`) muestra "Cancelar reserva" **solo** cuando la reserva está `confirmada`. Llama a `POST /api/v1/reservas/<id>/cancelar` y deja la reserva en `cancelada`.
- **Cuando el cliente ya llegó (`llego`) no existe ninguna acción para liberar la mesa antes de tiempo.** `TRANSICIONES_VALIDAS` (en `app/servicios/reservas.py`) solo tiene salidas para `pendiente` y `confirmada`. Una reserva `llego` sigue ocupando mesa hasta que se cumple su duración automática (`fn_duracion_estadia`: 1–3 personas, 4–7 y 8 o más, según Configuración). Ese es el hueco real que pide la profesora.
- `cambiar_hora` solo funciona con reservas `confirmada`; una reserva `llego` no se puede modificar de ninguna forma.
- La duración de cada reserva sale **siempre** de `fn_duracion_estadia(cantidad_personas)`. No hay forma de darle una duración distinta a una sola reserva. Esa función se usa en 7 lugares: `schema.sql` (`fn_carga_dia` línea ~346 y `fn_hay_cupo` línea ~403) y `app/dao/reserva_dao.py` (4 consultas de listado y `liberar_confirmadas_vencidas`).
- En `pizarra.html` ya existe una función JavaScript llamada `liberar(id)`: sirve al botón "No llegó" (`/no_llego`, mensaje "Mesa liberada (no vino)"). **No reutilizar ese nombre**; la nueva se llama `liberarMesa`.
- La página `reservas/detalle.html` no tiene ningún botón de cancelar; solo "Llegó" y "No vino" para reservas confirmadas.
- Ya existe un patrón de pulsación larga en `pizarra.html` (variable `pulsacionSinReserva`, eventos `pointerdown`, ~líneas 383–460). Reutilizar la idea.

## 2. Decisiones de diseño (confirmadas con Jeremy salvo las marcadas "por confirmar")
| # | Decisión |
|---|---|
| D1 | En el menú ⋮ de reservas **aceptadas** (`confirmada` y `llego`) el texto pasa a **"Liberar"**, con el mismo estilo rojo (`dropdown-item text-danger`). Las pendientes no lo muestran. |
| D2 | "Liberar" sobre una reserva `confirmada` la deja en `cancelada` (motivo por defecto "Liberada por el staff" si queda vacío). *Por confirmar:* así se pierde la diferencia entre "el cliente avisó que no viene" y "No llegó", que ya existe como botón aparte. |
| D3 | "Liberar" sobre una reserva `llego` la deja en un **estado nuevo `finalizada`** ("el grupo ya se fue"). `finalizada` libera el cupo al instante porque `fn_carga_dia` solo cuenta `confirmada` y `llego`. |
| D4 | Nueva acción **"Modificar"** para reservas `confirmada` y `llego`. En `confirmada` se puede cambiar: hora, personas, duración en mesa y nota. En `llego` se puede cambiar: personas, duración y nota (la hora no, porque el grupo ya está sentado). Nombre y teléfono **no** se editan (son la identidad del cliente y el teléfono es único). |
| D5 | La duración manual es una columna nueva `reserva.duracion_manual_min` (NULL = automática). Valores válidos: múltiplos de 5 entre 15 y 480 minutos. *Por confirmar:* el máximo de 480. |
| D6 | "Modificar" se abre de tres formas: menú ⋮ → "Modificar", botón en "Ver detalle", y **pulsación larga** (600 ms) sobre la tarjeta de una reserva `confirmada` o `llego`. |
| D7 | La pizarra **no** muestra las `finalizada` (igual que hoy no muestra las `cancelada`). El historial de reservas cerradas queda fuera de esta fase. |

## 3. Prompt para el agente
```
Contexto: AGENTS.md secciones 7, 8 y 14 (TDD obligatorio, migraciones repetibles y numeradas), ESTADO_ACTUAL.md y este archivo (sección 1 con los hechos verificados y sección 2 con las decisiones). No tocar fases cerradas fuera de lo pedido. Presenta el plan antes de programar y muestra salida roja y verde de cada prueba.

Objetivo: (A) el staff puede liberar la mesa de una reserva aceptada con un botón rojo "Liberar"; (B) el staff puede modificar una sola reserva aceptada (hora, personas, duración en mesa y nota), por ejemplo extender de 1 h 30 a 2 h a un grupo de 8.

Haz, en este orden:

1. Migración 014_liberar_y_modificar.sql (repetible) y el mismo cambio en schema.sql. El orden dentro de la migración importa:
   a. ALTER TABLE reserva ADD COLUMN IF NOT EXISTS duracion_manual_min SMALLINT NULL, con CHECK (duracion_manual_min IS NULL OR (duracion_manual_min BETWEEN 15 AND 480 AND duracion_manual_min % 5 = 0)). Hacer la restricción repetible (verificar en pg_constraint antes de crearla).
   b. Reemplazar la restricción de estado de reserva para agregar 'finalizada' (pendiente, confirmada, rechazada, cancelada, llego, no_llego, finalizada). Averiguar el nombre real con \d reserva (probablemente reserva_estado_check) y dejar el CHECK en línea de schema.sql actualizado. El índice ux_reserva_cliente_fecha_hora no cambia.
   c. Cambiar fn_carga_dia: en el CTE "activas", el fin de cada reserva es (fecha + hora) + make_interval(mins => COALESCE(r.duracion_manual_min, fn_duracion_estadia(r.cantidad_personas))). Esto va DESPUÉS de crear la columna (las funciones SQL se validan al crearlas).
   d. Cambiar fn_hay_cupo para aceptar un quinto parámetro opcional p_duracion INT DEFAULT NULL y usar COALESCE(p_duracion, fn_duracion_estadia(p_personas)) en el filtro de franjas. CUIDADO: agregar un parámetro crea una función nueva y la vieja queda; una llamada con 4 argumentos sería ambigua. Ejecutar antes DROP FUNCTION IF EXISTS fn_hay_cupo(DATE, TIME, INT, INT);. Las llamadas viejas con 4 argumentos deben seguir funcionando gracias a los valores por defecto.
   e. Probar la migración dos veces seguidas en la base local (debe ser repetible) y revisar que `python manage.py verificar-bd` siga dando "Todo listo" (actualizarlo si revisa columnas o funciones).

2. ReservaDAO (app/dao/reserva_dao.py): reemplazar fn_duracion_estadia(r.cantidad_personas) por COALESCE(r.duracion_manual_min, fn_duracion_estadia(r.cantidad_personas)) en las cuatro consultas de listado (duracion_min y hasta) y en liberar_confirmadas_vencidas. Agregar duracion_manual_min a lo que devuelven las consultas de listado y buscar_por_id. hay_cupo recibe duracion=None y lo pasa como quinto parámetro. Método nuevo para modificar una reserva (hora, cantidad_personas, duracion_manual_min, nota, excede_cupo, actualizado_en) sin SQL en servicios.

3. Servicio (app/servicios/reservas.py):
   - TRANSICIONES_VALIDAS: agregar "llego": {"finalizada"}.
   - liberar_reserva(reserva_id, motivo=None, personal_id=None): si está "confirmada" pasa a "cancelada" con el motivo (por defecto "Liberada por el staff"); si está "llego" pasa a "finalizada"; cualquier otro estado lanza ValueError con un mensaje claro. Registrar el evento en el log estructurado.
   - modificar_reserva(reserva_id, datos, forzar=False, personal_id=None): solo estados "confirmada" o "llego". Campos opcionales: hora (solo si confirmada), cantidad_personas, duracion_min (vacío, 0 o null = volver a la duración automática), nota (máximo 300 caracteres, igual que hoy). Reglas: al menos un cambio real (si no, error "No hay cambios que guardar"); duración válida según D5; si cambia la hora, reutilizar las mismas validaciones de cambiar_hora (franjas, no pasada para staff y reserva duplicada del cliente); si cambia hora, personas o duración, verificar hay_cupo EXCLUYENDO la propia reserva y pasando la duración efectiva; si no cabe y forzar es falso, lanzar CupoNoDisponible con mensaje claro; con forzar verdadero guardar y marcar excede_cupo = TRUE; si cabe, excede_cupo = FALSE. Registrar en el log con código de reserva y personal_id.
   - cambiar_hora y confirmar siguen igual (no romper pruebas existentes).

4. API (app/api/routes.py), roles admin y empleado, CSRF como el resto:
   - POST /api/v1/reservas/<id>/liberar con JSON opcional {motivo}.
   - POST /api/v1/reservas/<id>/modificar con JSON {hora?, cantidad_personas?, duracion_min?, nota?, forzar?}. Errores por _manejar_error_negocio (CUPO_NO_DISPONIBLE debe llegar igual que en confirmar para que la pizarra ofrezca forzar).
   - _serializar_reserva y los datos de la pizarra incluyen duracion_manual_min y duracion_min.

5. Pizarra (app/templates/reservas/pizarra.html):
   a. En menuContacto, para estado confirmada y llego: reemplazar el ítem "Cancelar reserva" por "Liberar" (misma clase dropdown-item text-danger y mismo ícono), con onclick="liberarMesa(id)". Agregar antes un ítem "Modificar" (ícono bi-pencil-square) con onclick="abrirModificar(id)". "Cambiar hora" se queda para confirmada. Las pendientes no muestran ninguno de los dos.
   b. liberarMesa(id): confirm() con texto según el estado. Confirmada: "¿Liberar la mesa? La reserva quedará cancelada." y pide motivo opcional con prompt (como hoy). Llegó: "¿Liberar la mesa? El grupo ya se fue y la reserva quedará finalizada." sin motivo. Llama a /liberar, muestra aviso ("Mesa liberada.") y refresca. NO reutilizar el nombre liberar(id), que ya existe para "No llegó".
   c. Modal "Modificar reserva" (mismo estilo que el de cambiar hora): código y nombre del cliente de solo lectura; hora (lista de franjas, solo en confirmada); personas; duración en mesa con select o número en pasos de 5 y texto de ayuda "Automática: X min según el tamaño del grupo"; nota. Botón guardar llama a /modificar; si el error es CUPO_NO_DISPONIBLE, confirm() para reintentar con forzar (igual que confirmarReserva).
   d. Pulsación larga de 600 ms sobre la tarjeta de una reserva confirmada o llego abre abrirModificar(id). Cancelar la pulsación si el dedo se mueve más de 10 px, si se suelta antes o si el toque empezó sobre un enlace o botón (incluido el ⋮). Evitar seleccionar texto (user-select y -webkit-touch-callout) como ya se hace en el contador sin reserva.
   e. Si duracion_manual_min no es nulo, mostrar una marca discreta en la tarjeta (por ejemplo "⏱ 2 h") para que el staff sepa que esa duración fue editada.

6. Detalle (app/templates/reservas/detalle.html): para confirmada y llego agregar el botón rojo "Liberar" y el botón "Modificar" (abre el mismo modal; extraer modal y script a una plantilla parcial incluida desde la pizarra y el detalle, revisando antes qué funciones auxiliares ya existen en cada página).

7. Seguimiento del cliente (app/templates/publico/reserva_estado.html): agregar el caso 'finalizada' con un texto breve de agradecimiento. Revisar que ningún otro lugar rompa con el estado nuevo (grep de 'llego' en app/: reserva_dao, servicios/reservas, api/routes, pizarra, detalle, reserva_estado). La vista v_cliente_actividad_24h y dia_abierto_dao no necesitan cambios (solo excluyen cancelada/rechazada y cuentan pendiente/confirmada/llego).

8. Pruebas (rojo primero, en tests/test_fase3_16.py y en tests/unidad/ con DAO falso para las reglas del servicio):
   - Liberar confirmada → cancelada con motivo por defecto y con motivo escrito.
   - Liberar llego → finalizada y el cupo queda libre en fn_carga_dia (la reserva ya no cuenta en ninguna franja).
   - Liberar pendiente, rechazada, cancelada, no_llego o finalizada → error claro.
   - Duración manual: un grupo de 8 confirmado a las 13:00 con 120 min ocupa las franjas hasta las 15:00; con la duración automática (90 min) no ocupa la de 14:30.
   - Reducir la duración (por ejemplo a 30 min) libera las franjas posteriores; duración vacía vuelve a NULL y a la automática.
   - Duración inválida (7, 10, 14, 500, texto) rechazada.
   - Modificar personas que supera el cupo: sin forzar falla con CUPO_NO_DISPONIBLE; con forzar guarda y marca excede_cupo.
   - Modificar hora de una confirmada correcta; hora duplicada del mismo cliente rechazada; hora de una llego rechazada; reserva pendiente rechazada; modificación sin cambios rechazada; nota de más de 300 caracteres rechazada.
   - liberar_confirmadas_vencidas respeta la duración manual (una confirmada con 180 min manuales no vence a los 90).
   - fn_hay_cupo con cuatro argumentos sigue funcionando (compatibilidad) y con cinco usa la duración dada.
   - API: sin sesión 401; con rol empleado funciona; CSRF faltante rechazado; respuesta con el estado nuevo.
   - HTML: la pizarra servida a un empleado ya no contiene el texto "Cancelar reserva" en el menú y sí contiene "Liberar" y "Modificar" en el código de menuContacto.
   - Toda la suite anterior sigue en verde.

9. Documentación: schema.sql, DICCIONARIO_BASE_DE_DATOS.md (columna y estado nuevos), AGENTS.md sección 7 (estados, duración manual, quién puede liberar y modificar) y sección 14 punto 10 (migración 014), ESTADO_ACTUAL.md, MANUAL_TECNICO.md, PROMPTS_POR_FASE.md, PROBAR MANUAL.md (sección nueva) y el conteo de pruebas en todos los .md que lo mencionen.

Criterio de terminado (probar en el navegador, no solo con pruebas):
- Reserva de 8 personas confirmada a las 13:00: tocar "Llegó"; en "Modificar" poner duración 120 min; la pizarra la muestra ocupando hasta las 15:00 y /reservar ya marca como ocupadas las franjas hasta esa hora.
- Tocar "Liberar" a las 13:50: la reserva desaparece de la pizarra, las franjas se liberan y la web vuelve a aceptar reservas en esas horas.
- Una reserva confirmada: "Modificar" cambia la hora y las personas; si no hay cupo avisa y deja forzar; "Liberar" la deja cancelada.
- Una reserva pendiente no muestra "Liberar" ni "Modificar".
- Pulsación larga sobre una reserva aceptada abre "Modificar" en el celular sin seleccionar texto y sin abrir el menú.
- El menú ⋮ de una reserva aceptada ya no dice "Cancelar reserva".
Reporta archivos tocados, salida de la suite y el comando exacto para aplicar la migración 014 en Neon.
```

## 4. Después de programar (lo hace Jeremy)
1. Probar todo lo del criterio de terminado en el celular y en el computador.
2. `python manage.py respaldar-bd` y luego aplicar `migraciones/014_liberar_y_modificar.sql` en Neon **antes** de que Render despliegue el código nuevo. Las llamadas viejas a `fn_hay_cupo` con 4 argumentos siguen funcionando, pero el código nuevo llama con 5 y falla si la migración no está.
3. Merge a `main` y despliegue.
4. Actualizar el Word y los Excel (RF y casos de uso nuevos, conteo de pruebas, tabla `reserva` con la columna y el estado nuevos).

## 5. Fuera de esta fase
- Historial de reservas finalizadas o canceladas en la pizarra.
- Editar nombre o teléfono del cliente.
- Reportes de duración real de estadía.
