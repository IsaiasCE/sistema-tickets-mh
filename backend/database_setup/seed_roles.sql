
-- Roles iniciales del sistema.
-- Puede ejecutarse varias veces sin duplicarlos.

INSERT INTO roles (codigo, nombre)
VALUES
    ('ADMIN', 'Administrador'),
    ('TECNICO', 'Técnico'),
    ('USUARIO', 'Usuario')
ON CONFLICT (codigo) DO NOTHING;
