# Checklist de entrega – 06/12/2026

Marca cada punto solo cuando exista una prueba real. Los que están en blanco se explican en
`INFORME_FINAL.md` y `ESTADO_ACTUAL.md`.

## 1. Base de datos y despliegue

- [x] Migración 010 (`margen_vencimiento_min`) aplicada en local.
- [x] Migración 011 (`max_platos_pedido`) aplicada en local.
- [x] Migración 012 (`dia_cerrado`) aplicada en local.
- [x] Migraciones 010 y 011 aplicadas en Neon (confirmación del equipo, 06/12/2026).
- [x] Migración 012 (`dia_cerrado`) aplicada en Neon el 06/12/2026.
- [x] Rama `fase-3-12` integrada en `main`.
- [x] Despliegue de `main` en Render confirmado el 06/12/2026: `/admin/dias-atencion` responde 302 al login, señal de que la ruta de la Fase 3.12 está desplegada.
- [x] `python manage.py verificar-bd` ejecutado contra Neon: todos los objetos OK, incluido `dia_cerrado`.
- [x] `/api/v1/salud` responde 200 en `https://reservas-quero-uejl.onrender.com` con `base_datos: ok`.
- [ ] `/api/v1/salud` responde 503 cuando la base no está disponible (prueba controlada).

## 2. Prueba funcional real en Render + Neon

- [ ] Reserva web creada y visible como `pendiente` en la pizarra.
- [ ] Reserva confirmada por el staff y luego marcada como `llego`.
- [ ] Reserva de las 21:00 creada alrededor de las 20:30 (Lima) sigue `pendiente`;
      no vence antes de las 21:15.
- [ ] Pedido de recojo web creado y visible como `pendiente`.
- [ ] Pedido aceptado, cobrado y pasado a cocina.
- [ ] Pedido marcado como `listo` y `entregado`.
- [ ] Carrito con más de 20 platos bloqueado en `/pedir` con mensaje de WhatsApp.
- [ ] Comprobante de pago adjuntado y visible solo para el staff.
- [ ] Ticket de prueba impreso o previsualizado desde `/staff/imprimir/prueba`.
- [ ] Día futuro cerrado desde `/admin/dias-atencion` y `/reservar` lo muestra como **Cerrado** sin permitir enviar.
- [ ] Ese día reabierto y la web vuelve a aceptar reservas.

## 3. Respaldo y monitoreo

- [ ] Secreto `DATABASE_URL` configurado en GitHub Actions.
- [ ] Workflow **Respaldo y limpieza de Quero** ejecutado una vez.
- [ ] Artefacto `.sql` descargado y verificado (por ejemplo, 14 `CREATE TABLE`).
- [ ] Captura de la ejecución del workflow guardada.
- [ ] Monitor externo creado sobre `/api/v1/salud` cada 5 minutos.
- [ ] Captura del monitor en estado “up” guardada.

## 4. Documentación y defensa

- [x] `INFORME_FINAL.md` creado.
- [x] `MANUAL_TECNICO.md` con respaldo, restauración, salud y monitoreo.
- [x] `README.md` con instalación, migraciones, pruebas y comandos.
- [x] `DEFENSA_RUBRICA.md` actualizado a 14 tablas, 29 plantillas y 261 pruebas.
- [x] `GUION_EXPOSICION.md` actualizado a 14 tablas y 29 plantillas.
- [x] `ESTADO_ACTUAL.md` actualizado con las migraciones aplicadas en Neon.
- [x] `FALLOS_VERIFICADOS.md` actualizado al 06/12/2026.
- [ ] Manual de usuario final revisado y exportado a PDF/Word si corresponde.
- [ ] Capturas de pantalla del cliente y del staff guardadas.
- [ ] Video de demostración grabado y subido.

## 5. Cierre técnico

- [x] Suite completa en verde en `main` tras integrar la fase 3.12: 206 pruebas.
- [ ] Rama `fase-3-16` fusionada a `main` y migración 014 aplicada en Neon: 261 pruebas en verde.
- [x] Árbol de trabajo limpio antes de la entrega.
- [x] `main` integrado con las fases 3.13, 3.14 y 3.15.
- [x] Confirmar que no se subieron `.env`, `.venv/`, `__pycache__/` ni `respaldos/`.
- [ ] Revisar que `origin/main` sea el commit que Render está desplegando.

## 6. Trabajo futuro (no forma parte de esta entrega)

- WhatsApp automático por API.
- Correo automático.
- Impresión automática desde el servidor.
- Cuentas de cliente con correo/teléfono.
- Lista de espera walk-in por QR.
- Modo offline.
