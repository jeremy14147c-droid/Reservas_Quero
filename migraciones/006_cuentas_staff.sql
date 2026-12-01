-- Migracion 006: cuentas de staff por defecto (admin y mozo)
-- Idempotente: no duplica si ya existen. Ejecutar una vez en la base (Neon/local).

INSERT INTO personal (nombre, correo, password_hash, rol, activo, debe_cambiar_clave)
SELECT 'Admin Quero', 'admin@quero.pe',
       'scrypt:32768:8:1$BuwIiGTnKNh7IPxg$080762ad110ba1b9d2b76d50d4359d11c58b7642c5a6fea24ec02f341d72b9963b646921feab9be2769d9333d093f361296d98fd8b88ab7f53635081e00b0cd3',
       'admin', TRUE, FALSE
WHERE NOT EXISTS (SELECT 1 FROM personal WHERE lower(correo) = 'admin@quero.pe');

INSERT INTO personal (nombre, correo, password_hash, rol, activo, debe_cambiar_clave)
SELECT 'Mozo 1', 'mozo1@quero.pe',
       'scrypt:32768:8:1$T1yHFWXgiqT8ye3V$3b94ff0f2cb67e0b7b3fc144be0560685b04dbaf66cc3398f23357c92e9b66e39661b169b11087d99f38a4e97976d7502f4adfc50b810a1d9bdfbfad06f7eba1',
       'empleado', TRUE, FALSE
WHERE NOT EXISTS (SELECT 1 FROM personal WHERE lower(correo) = 'mozo1@quero.pe');
