# Fase 3.16 – Ajustes finales (rama `fase-3-16`; corrige la migración 014)

Reemplaza a `FASE_3_16_LIBERAR_Y_MODIFICAR.md` como lista de trabajo pendiente. Lo anterior ya está hecho y verificado; aquí solo queda lo que falta.
Revisado contra el zip `Reservas_Quero (9)` (rama `fase-3-16`, commit `119b83f`).

## 1. Lo que ya está bien (no rehacer)
Verificado en una base PostgreSQL limpia (schema.sql + datos de ejemplo):
- **260 pruebas pasan** (73 unitarias y 187 de integración; 36 de ellas son nuevas de la fase 3.16: 22 de integración y 14 unitarias).
- El menú ⋮ ya dice "Liberar" (rojo) y "Modificar"; "Cancelar reserva" ya no existe en `app/`.
- `liberar_reserva` (confirmada → cancelada con motivo por defecto; llego → finalizada) y `modificar_reserva` (hora solo en confirmada; personas, duración y nota; cupo con la propia reserva excluida; forzar marca `excede_cupo`) cumplen lo pedido.
- La pulsación larga de 600 ms tiene guardas (no se activa sobre botones o enlaces ni si el dedo se mueve más de 10 px).
- `fn_carga_dia` y `fn_hay_cupo` quedan **idénticas** si la base se arma con `schema.sql` o con la migración 014.
- Neon ya tiene la columna, el estado `finalizada` y las dos funciones (comprobado por Jeremy).

## 2. Errores que quedan (verificados)

### E1. La migración 014 borra la restricción `ck_reserva_forzar_solo_staff` (grave)
En `migraciones/014_liberar_y_modificar.sql`, la parte (b) elimina toda restricción de `reserva` cuya definición contenga `estado` y `pendiente`. Eso también atrapa a `ck_reserva_forzar_solo_staff` (su definición dice `estado = 'pendiente'`), que impide que la web fuerce el cupo. La migración nunca la vuelve a crear.

Prueba hecha: base con el esquema anterior (commit `26521c6`), aplicar la 014 dos veces.
- Antes: `ck_reserva_forzar_solo_staff`, `reserva_canal_check`, `reserva_cantidad_personas_check`, `reserva_estado_check`.
- Después: la primera ya no está, y se pudo insertar una reserva web pendiente con `excede_cupo = true`.

Neon **no** se dañó: Jeremy aplicó una versión corregida a mano. Pero el archivo del repo sigue mal y cualquier base que lo ejecute (por ejemplo el PostgreSQL local de Jeremy) pierde la restricción. `schema.sql` sí la tiene, por eso las pruebas pasan.

### E2. `schema.sql` y la migración nombran distinto la restricción de duración
- Migración: `ck_reserva_duracion_manual_min`.
- `schema.sql` (CHECK en la columna, sin nombre): PostgreSQL lo nombra `reserva_duracion_manual_min_check`.

No rompe nada, pero una base nueva y una migrada quedan con nombres distintos.

## 3. Prompt para el agente
```
Contexto: AGENTS.md secciones 7 y 14 (TDD obligatorio, migraciones repetibles). Rama fase-3-16. No tocar nada más que lo pedido. Muestra salida roja y verde.

Objetivo: corregir la migración 014 y dejar schema.sql y la migración iguales.

Haz, en este orden:

1. Prueba primero (roja). En tests/test_fase3_16.py agrega una prueba que lea migraciones/014_liberar_y_modificar.sql y la ejecute DOS veces sobre la base de pruebas con una conexión psycopg en modo autocommit (el archivo ya trae su propio BEGIN y COMMIT), y que después compruebe: (a) existe ck_reserva_forzar_solo_staff; (b) existen reserva_estado_check (con 'finalizada') y ck_reserva_duracion_manual_min; (c) insertar una reserva con canal 'web', estado 'pendiente', excede_cupo verdadero y creado_por nulo falla con CheckViolation; (d) fn_hay_cupo existe una sola vez, con 5 argumentos. Antes de ejecutar la migración dentro de la prueba, borra ck_reserva_forzar_solo_staff para simular una base ya dañada, y comprueba al final que la migración la dejó creada otra vez. Usa transacción o limpieza para no dejar datos ni restricciones cambiadas en la base de pruebas.

2. Migración 014, parte (b): cambia el filtro del bucle de borrado. Hoy usa ILIKE '%estado%' y '%pendiente%' y atrapa ck_reserva_forzar_solo_staff. Debe borrar solo el CHECK de los estados: usa ILIKE '%no_llego%' (ese texto solo aparece en el CHECK de estados). Deja la creación de reserva_estado_check como está.

3. Migración 014, reparación: justo después de la parte (b), agrega un DO $$ ... $$ que cree ck_reserva_forzar_solo_staff si no existe, con la misma definición de schema.sql:
   CHECK (NOT (excede_cupo AND canal = 'web' AND creado_por IS NULL AND estado = 'pendiente')).
   Así las bases donde la 014 ya corrió con el error quedan reparadas al volver a ejecutarla.

4. schema.sql: nombra la restricción de duración igual que la migración: reemplaza el CHECK en línea de duracion_manual_min por una restricción con nombre ck_reserva_duracion_manual_min (CONSTRAINT ck_reserva_duracion_manual_min CHECK (...) en la definición de la tabla, mismos valores: NULL o múltiplo de 5 entre 15 y 480).

5. Verifica con dos bases nuevas: (A) una armada con schema.sql y (B) una armada con el schema del commit 26521c6 más la migración 014 aplicada dos veces. Compara las restricciones de reserva (nombre y definición) y la definición de fn_carga_dia y fn_hay_cupo: deben ser idénticas. Pega la comparación en la respuesta.

6. python manage.py verificar-bd debe seguir dando "Todo listo". Si no revisa restricciones, no lo cambies.

7. Documentación: en ESTADO_ACTUAL.md y MANUAL_TECNICO.md anota la corrección de la 014 (una línea) y el conteo de pruebas nuevo; en FASE_3_16_LIBERAR_Y_MODIFICAR.md y PROMPTS_POR_FASE.md marca la fase 3.16 como ejecutada. No dupliques archivos.

Criterio de terminado: la suite completa en verde (con la prueba nueva), la migración 014 aplicada dos veces a una base con el esquema anterior deja ck_reserva_forzar_solo_staff creada, y schema.sql y la migración producen restricciones y funciones iguales. Reporta archivos tocados, salida de la suite y la comparación del punto 5.
```

## 4. Lo que hace Jeremy (no el agente)

**a) Reparar la base local de tu PC.** Si ejecutaste la migración 014 del repo en tu PostgreSQL local, mira si perdió la restricción:
```sql
SELECT conname FROM pg_constraint
WHERE conrelid = 'reserva'::regclass AND conname = 'ck_reserva_forzar_solo_staff';
```
Si no devuelve filas, créala:
```sql
ALTER TABLE reserva ADD CONSTRAINT ck_reserva_forzar_solo_staff
  CHECK (NOT (excede_cupo AND canal = 'web' AND creado_por IS NULL AND estado = 'pendiente'));
```

**b) Neon.** No hace falta tocarlo. Ya mostraste que `ck_reserva_forzar_solo_staff` está presente.

**c) Después de que el agente termine:** `python -m pytest -q`, commit, push, merge de `fase-3-16` a `main`. Render puede desplegar: Neon ya tiene todo.

**d) Probar a mano en celular y computador** (no hay forma de automatizarlo). Está en `PROBAR MANUAL.md`, sección "Liberar mesa y modificar una reserva". Lo mínimo para el video:
1. Reserva de 8 personas confirmada → **Llegó** → **Modificar** → duración 120 min: la pizarra la muestra ocupando hasta 2 h.
2. **Liberar** esa misma reserva: desaparece de la pizarra y la web vuelve a aceptar reservas en esas horas.
3. Pulsación larga sobre una reserva aceptada en el celular: abre "Modificar" sin seleccionar texto ni abrir el menú.
4. Una reserva pendiente no muestra "Liberar" ni "Modificar".

## 5. Nota para el informe
Con la fase 3.16 el Word y los Excel necesitan otro cambio: nuevo RF (liberar y modificar reserva), estado `finalizada`, columna `duracion_manual_min`, **261 pruebas** (hoy dicen 196) y 14 tablas. Se hace cuando el agente termine esta fase.

> Nota del agente (07/12/2026): al cerrar estos ajustes el conteo quedó en **261**, porque a las 260
> que ya había se sumó la prueba de regresión de la migración 014. Donde los documentos digan 260
> debe decir 261.
