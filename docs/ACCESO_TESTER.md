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
`textil_tester`, volumen persistente y datos ficticios: dos combinaciones con
códigos como `M####-####` y `J####-####`, un pedido numérico, metas de ejemplo,
siete telares y una programación con tres
trabajadoras ficticias asignadas. Las metas no son cifras confirmadas de la empresa.
La inicialización rechaza un entorno ya existente y volcados con registros.
Los modelos de cuatro dígitos, combinaciones de cuatro dígitos y número de
pedido se generan aleatoriamente con el formato habitual. No se copian códigos
de la empresa ni se muestran nombres «DEMO» en esos identificadores.

Las claves aleatorias y credenciales quedan fuera del repositorio, en
`%LOCALAPPDATA%\SistemaTextilTester`. El archivo `credenciales.json` contiene
las cuentas temporales. Compartir cada cuenta por un canal privado y cambiar
su clave al primer ingreso. No adjuntar ese archivo completo al repositorio.

## Comprobar programación anual y copia del cliente

Seleccionar la programación del mismo año que el pedido. Las dos versiones
calculan tandas usando cantidades solicitadas, prendas por lote, metas y días de
remetido. No requieren tarjetas reales. Las caras de los ponchos empiezan juntas
en dos telares distintos; las mantas solo usan el telar grande.

«Cliente · fija» muestra primero un borrador con Gantt, lista y avance quincenal.
Los hitos 60/80/100 % esperan a que cada combinación tenga esa proporción acabada
y prevista para despacho. Acabado usa un equipo separado: el escenario preliminar
de dos trabajadoras se identifica como no confirmado y puede cambiarse. Hay que
guardar la capacidad elegida y completar los recursos antes de fijar la copia.
Con «Fijar versión para el cliente» se conserva el contenido de forma inmutable.

«Empresa · ajustable» permite guardar las tandas propuestas y después cambiar
prioridades, telares compatibles y turnos sin alterar la copia fija. Las tarjetas
amarillas y blancas siguen registrando la ejecución real en Lotes y tarjetas.
Ver [las reglas completas y comprobaciones](PLANIFICACION_2026-12-05.md).

## Compartir y detener

### Método vigente: claves privadas individuales

El responsable aprobó el 5/12/2026 sustituir el PIN de Cloudflare, después de
dos fallos del callback en distintos navegadores. Los registros mostraron
ausencia de la cookie temporal de estado. No se atribuyó el fallo a una causa
concreta del navegador ni se cambiaron sus protecciones.

La alternativa conserva HTTPS, una puerta Nginx con claves aleatorias distintas
por persona y el inicio de sesión propio de la aplicación. Sustituye la prueba
de posesión del correo por otra contraseña: no constituye autenticación de
dos factores. Se usa únicamente para el entorno temporal con datos ficticios.

```powershell
# Preparar y comprobar la puerta solo en 127.0.0.1:18081:
.\backend\venv\Scripts\python.exe deploy/tester_gateway.py
# Publicarla tras autorizar el cambio de método:
.\backend\venv\Scripts\python.exe deploy/tester.py share --email CORREO_1 --email CORREO_2 --replace --password-gateway
```

Las claves de la puerta se guardan fuera de Git en
`%LOCALAPPDATA%\SistemaTextilTester\gateway-auth\credentials.json`. Los hashes
SHA-512 crypt con salt individual y 200000 rondas están en el archivo htpasswd.
El navegador solicita primero esas credenciales privadas; después la aplicación
solicita las suyas. La puerta no reenvía su cabecera Authorization a Flask.
Rechaza visitas anónimas y claves incorrectas, limita solicitudes y redirige
HTTP a HTTPS antes de pedir credenciales. API y BD conservan sus permisos y red
privada. Los dos puertos web solo escuchan en 127.0.0.1.

El modo se conserva para futuras renovaciones y para detener los contenedores.
Antes de incorporar otra persona, preparar su cuenta privada en la puerta;
el script rechaza publicar una lista que no coincida con las cuentas preparadas.
Para producción se debe configurar el método de acceso definitivo y revisarlo.

La alternativa se activó después de la aprobación del responsable. La comprobación
externa validó rechazo de acceso anónimo y clave incorrecta, acceso de ambas
cuentas privadas, manifiesto protegido, inicio de sesión del administrador,
cookie Secure/HttpOnly, consulta de sesión y cierre con CSRF. Se verificó también
que HTTP redirige a HTTPS antes de solicitar la clave. Las credenciales para cada
persona se entregan en archivos privados separados, fuera del repositorio.

### Método inicial por correo (histórico)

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
