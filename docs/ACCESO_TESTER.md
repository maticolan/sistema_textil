# Acceso del tester desde un celular

El código puede guardarse en GitHub, pero GitHub Pages solo sirve archivos
estáticos. La API Flask y MariaDB se ejecutan en Docker en la PC del responsable.
No se publica el servidor de desarrollo de Vite ni Flask.

El sitio incluye un manifiesto web, iconos y modo independiente. En un navegador
compatible, abrir el enlace HTTPS y elegir «Instalar aplicación» o «Añadir a
pantalla de inicio». No es un APK y necesita conexión para consultar y guardar.
No se almacenan registros de producción en una caché sin conexión.

## Preparación en la PC

Requisitos: Docker Desktop activo, Python del entorno backend y cloudflared
oficial 2026.9.2 o posterior con `--allowed-mail`. El binario se espera en
`%LOCALAPPDATA%\SistemaTextilTester\tools\cloudflared.exe`.

Exportar solo estructura, sin datos ni CREATE DATABASE, de la base de pruebas:

```powershell
$schemaTester = Join-Path $env:TEMP 'textil-tester-estructura.sql'
& 'C:\xampp\mysql\bin\mysqldump.exe' -uroot --host=127.0.0.1 --no-data --skip-comments "--result-file=$schemaTester" taller_textil_rosas_pruebas
.\backend\venv\Scripts\python.exe deploy/tester.py init --schema-file $schemaTester
```

Se crea exclusivamente el proyecto Docker `sistema-textil-tester`, con base
`textil_tester`, volumen persistente y datos ficticios: dos combinaciones,
pedido DEMO-001, metas de ejemplo, siete telares y una programación con tres
trabajadoras ficticias asignadas. Las metas no son cifras confirmadas de la empresa.
La inicialización rechaza un entorno ya existente y volcados con registros.

Las claves aleatorias y credenciales quedan fuera del repositorio, en
`%LOCALAPPDATA%\SistemaTextilTester`. El archivo `credenciales.json` contiene
las cuentas temporales. Compartir cada cuenta por un canal privado y cambiar
su clave al primer ingreso. No adjuntar ese archivo completo al repositorio.

## Compartir y detener

```powershell
.\backend\venv\Scripts\python.exe deploy/tester.py share --email CORREO_DEL_TESTER
# Para añadir otro correo conservando los actuales y renovar el enlace:
.\backend\venv\Scripts\python.exe deploy/tester.py share --email OTRO_CORREO --replace
.\backend\venv\Scripts\python.exe deploy/tester.py status
# Para retirar el acceso conservando datos:
.\backend\venv\Scripts\python.exe deploy/tester.py stop
```

Cloudflare solicita un código enviado al correo autorizado antes de permitir
acceder al sistema. Después, el tester inicia sesión con una cuenta de la
aplicación. No se admiten comodines ni acceso para dominios completos.
Se puede repetir `--email` para autorizar varias personas. `--replace` conserva
los correos anteriores y añade los nuevos; genera un enlace diferente para
todos, sin borrar cuentas ni datos. El enlace anterior deja de estar disponible.
La API conserva HTTPS obligatorio, cookies Secure/HttpOnly, CSRF y permisos.
API y BD no publican puertos; solo la web escucha en 127.0.0.1:18080.

El enlace es temporal: requiere PC, Docker, conexión y proceso cloudflared
activos. Después de detener el acceso, ejecutar `share` genera otro enlace;
será necesario volver a compartirlo y actualizar la instalación del celular.
No se configura inicio automático de Windows. Para un enlace permanente se
necesita configurar un dominio/túnel estable o desplegar en el servidor elegido.

Para actualizar imágenes tras cambios de código, detener el acceso, ejecutar
`build` y volver a ejecutar `share`. Los datos persistentes no se eliminan.
La base original y la base habitual de pruebas de XAMPP quedan separadas.

Referencias: [GitHub Pages](https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages),
[Cloudflare Quick Tunnels](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/),
[instalación de aplicaciones web](https://developer.mozilla.org/en-US/docs/Web/Progressive_web_apps/Guides/Making_PWAs_installable).
