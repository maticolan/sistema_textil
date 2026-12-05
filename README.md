# Sistema textil · Wallo & Lily

Aplicación para pedidos, lotes y tarjetas, tejido, acabado, desempeño,
programación por telar y despacho a almacenes A/B/C.

- Frontend: React y Vite.
- API: Flask, Gunicorn en contenedores y MariaDB.
- Sesiones con cookies HttpOnly, CSRF, permisos por rol y auditoría.
- Programación interna ajustable y versión congelada para el cliente.

## Probar desde un celular

Ver [Acceso del tester](docs/ACCESO_TESTER.md). El enlace HTTPS conecta con un
entorno Docker separado, con datos ficticios y acceso restringido al correo
del tester. El sitio puede instalarse desde un navegador compatible, sin APK.
GitHub aloja el código; la PC o servidor ejecuta la aplicación y la base.

## Desarrollo local

1. Crear `backend/venv`, instalar `backend/requirements.txt` y configurar
   `backend/.env` usando `.env.example` como referencia.
2. Preparar una base de pruebas con el esquema del sistema y las migraciones
   de `backend/migrations`. Las migraciones amplían el esquema existente;
   no inicializan por sí solas una base vacía.
3. Ejecutar `npm ci` y `npm run dev` desde `frontend`. El comando inicia
   la API local y el frontend en `http://127.0.0.1:5173`.

Las pruebas de integración solo permiten `taller_textil_rosas_pruebas` y revierten
los datos de sus casos. No configurar esa base de pruebas sobre datos oficiales.

## Despliegue

`compose.yaml` ejecuta web y API; MariaDB se configura como recurso privado.
Ver [Seguridad y nube](docs/SEGURIDAD_Y_NUBE.md) y
[Verificación de contenedores](docs/DOCKER_2026-12-02.md).
No publicar `.env`, credenciales, respaldos ni documentos de la empresa.
