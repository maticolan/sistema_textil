# Revisión de seguridad y preparación para nube · 29/11/2026

Se implementaron controles en la aplicación y se preparó una configuración para
Coolify. No se ha desplegado ni se ha realizado una auditoría de penetración.
La configuración del servidor, dominio y proveedor sigue pendiente de elección.

## Controles implementados

- La sesión ya no se devuelve en el JSON del inicio de sesión ni se guarda en
  localStorage. Se usa una cookie HttpOnly y SameSite=Strict. En producción es
  Secure y solo funciona por HTTPS. La cookie CSRF separada se envía en una cabecera
  para las operaciones que cambian datos. Se validan también los orígenes.
- Cada sesión tiene registro revocable en MariaDB. Cerrar sesión, restablecer o
  cambiar contraseña invalida los tokens correspondientes, aunque alguien copie
  una cookie anterior. Administración dura hasta una hora; trabajadoras y pantalla
  hasta ocho horas. Son límites absolutos, no una renovación automática indefinida.
- Los permisos se comprueban en el servidor contra el rol actual de la base,
  incluidas las rutas antiguas de administración. Ocultar un botón no constituye
  el control de acceso. Una cuenta Pantalla solo consulta sesión y avance colectivo,
  además de poder cambiar su propia contraseña o cerrar sesión.
- Las nuevas cuentas usan contraseñas con hash scrypt, de 12 a 128 caracteres,
  y deben cambiar la clave temporal al ingresar. El administrador puede restablecer
  las claves de trabajadoras y pantallas; no ve contraseñas almacenadas.
- Hay límites compartidos entre instancias: diez intentos por usuario y sesenta
  por IP en quince minutos, también para el cambio de contraseña. Los contadores
  guardan un hash de la clave de limitación, no la IP ni el usuario en claro.
  Los errores no revelan si un usuario existe. Un contador de IP compartido por
  varias personas debe dimensionarse al probar el proxy y la concurrencia real.
- Se limita el cuerpo a 1 MiB; se validan objetos JSON y se ocultan detalles
  internos de los errores. Se registran eventos de acceso, cambio/restablecimiento
  de claves y cambios de nombre de telar sin guardar contraseñas o tokens en logs.
- Se eliminó CORS abierto. La web y la API se sirven bajo el mismo origen.
  La API devuelve cabeceras contra interpretación de MIME y enmarcado; el proxy
  de producción añade CSP, HSTS y política de permisos. No se habilita el depurador.
- Producción rechaza claves JWT cortas/de ejemplo, acceso con DNI, usuario root de
  MySQL, contraseña de BD vacía y un APP_ORIGIN sin HTTPS.

La compatibilidad con DNI continúa únicamente para las cuentas antiguas del
entorno local de desarrollo. Al ingresar se les exige configurar una contraseña.
**No se han cambiado las contraseñas existentes ni la base original.** Antes de
pasar a producción, restablecer las cuentas antiguas desde Administración → Cuentas,
pedir que cambien su clave temporal y usar ALLOW_DNI_LOGIN=false.

Las pruebas de integración habilitan expresamente autenticación por cabecera con
app.testing. El servidor normal solo acepta cookies de sesiones registradas.
No se debe iniciar producción con TESTING o DEBUG.

## Coolify

Coolify admite desplegar este repositorio con Docker Compose; necesita un servidor
propio o contratado. No sustituye las medidas del sistema operativo, el firewall,
las actualizaciones ni los respaldos.

Archivos preparados:

- `compose.yaml`: web pública y API privada, sin publicar puertos de MariaDB/API.
- `frontend/Dockerfile`: compilación Vite y Nginx sin privilegios.
- `backend/Dockerfile`: Gunicorn, usuario sin privilegios y sistema de archivos
  de solo lectura. No ejecuta Flask/Vite de desarrollo.
- `deploy/nginx.conf`: archivos web, proxy `/api`, CSP y cabeceras.
- `.dockerignore`: evita incluir entornos, secretos, respaldos, pruebas y Excel.
- `backend/requirements.txt`: dependencias de ejecución fijadas.

En Coolify, elegir el repositorio y Docker Compose. Seleccionar **solo web** como
servicio público y asignarle un dominio HTTPS dirigido al puerto interno 8080.
La API no debe recibir dominio público. La base se crea como recurso privado
separado y se conecta por su red privada. Hay que comprobar esa conectividad en
el servidor elegido: no se asume un nombre de red de Coolify universal.

Variables que se configuran como secretos en Coolify, nunca en Git:

| Variable | Valor requerido |
|---|---|
| APP_ENV | production |
| APP_ORIGIN | Origen HTTPS exacto, sin ruta ni `/api` |
| JWT_SECRET_KEY | Secreto aleatorio de al menos 64 caracteres |
| ALLOW_DNI_LOGIN | false |
| TRUSTED_PROXY_HOPS | 1 con el Nginx incluido; verificar cadena real |
| DB_HOST | Host privado de la base |
| DB_NAME | Base importada, migrada y comprobada |
| DB_USER / DB_PASSWORD | Usuario de aplicación limitado y clave aleatoria |

La API debe quedar inaccesible desde Internet, pues confía en una cabecera de
proxy para identificar HTTPS. Nginx reemplaza las cabeceras de host y cliente;
solo acepta el protocolo que le entregue el proxy TLS de Coolify. Verificar
HTTPS, cookies, IP observada y limitación con la cadena de proxies definitiva.

Importar el esquema ampliado y datos autorizados en una base nueva. Aplicar las
migraciones en orden con una cuenta de migración separada. Las migraciones
001–013 extienden el esquema ampliado y no reconstruyen por sí solas todas las
tablas de un volcado antiguo de nueve tablas. La aplicación no ejecuta DDL al
arrancar ni migra automáticamente una base de producción.

Otorgar al usuario de ejecución únicamente SELECT, INSERT, UPDATE y DELETE
sobre la base de la aplicación, sin privilegios globales ni DDL. Mantener la base
en red privada; si vive en otro servidor, configurar TLS con verificación del
certificado en la conexión antes de habilitar el acceso remoto.

## Antes de publicar

Estos puntos requieren el servidor/proveedor y siguen pendientes:

1. Dominio, TLS y red privada verificados; solo 80/443 públicos para la web.
   Restringir SSH y el panel de Coolify; activar MFA para esas cuentas.
2. Revisar la conveniencia de MFA/SSO para administradores del sistema textil;
   la aplicación todavía no incorpora un segundo factor propio. No se ha
   demostrado un nivel de seguridad alto únicamente con estos cambios.
3. Confirmar la migración de credenciales antiguas y el usuario limitado de BD.
4. Respaldos cifrados fuera del servidor, con retención y prueba de restauración;
   incluir BD, configuración y claves necesarias. No basta con guardar un SQL
   en el mismo disco. Definir con la empresa cuánto dato puede perder y cuánto
   tiempo puede permanecer sin servicio.
5. Revisar periódicamente los digest fijados de las imágenes, volver a comprobar
   dependencias e imágenes, establecer mantenimiento, alertas y rotación de secretos.
6. Probar el despliegue en un entorno de ensayo y realizar una revisión de seguridad
   independiente antes de exponer datos reales. Verificar permisos, CSRF, caducidad,
   copia de cookies revocadas, HTTPS, errores, recuperación y pantalla de planta.

Actualización del 2/12/2026: Docker ya estaba disponible. Se construyeron y
ejecutaron las imágenes, se fijaron sus bases por digest y se completó un ensayo
local con HTTPS, base separada y datos ficticios. Consultar
[la verificación de contenedores](DOCKER_2026-12-02.md). Esto sustituye el bloqueo
anterior por Docker detenido; el despliegue en un servidor Coolify sigue pendiente.

Se actualizaron PyJWT a 2.15.1 y Werkzeug a 3.1.9 después de detectar avisos en las
versiones anteriores. El análisis posterior de requisitos con pip-audit y el de
dependencias de ejecución con npm audit no reportaron vulnerabilidades conocidas.
Es una comprobación puntual de los catálogos de avisos, no una garantía de ausencia
de vulnerabilidades. Las 17 pruebas del backend pasaron. Se comprobó el inicio de
sesión real a través del proxy local, la interfaz de administración y el desempeño;
la vista colectiva poblada y el remitido de varios días se revisaron con datos
temporales revertidos. El modo de presentación también ocupa la ventana cuando
el navegador integrado no permite activar la API de pantalla completa.

## Referencias

- [Coolify: Docker Compose](https://coolify.io/docs/applications/builds/docker-compose)
- [Repositorio oficial de Coolify](https://github.com/coollabsio/coolify)
- [OWASP: sesiones](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html)
- [Flask-JWT-Extended: cookies y CSRF](https://flask-jwt-extended.readthedocs.io/en/stable/token_locations.html)

## Base y verificación

La migración 006 se aplicó solo a `taller_textil_rosas_pruebas`, con respaldo en
`backend/backups/pruebas_antes_seguridad_20261129.sql`. Agrega nombre de telar,
bandera de cambio de clave, sesiones, limitación de acceso y auditoría.

Las pruebas usan rollback para que no permanezcan cuentas o producción ficticias:

```powershell
# Desde backend
.\venv\Scripts\python.exe -m unittest test_calendario_peru test_produccion test_planificacion test_seguridad -v
# Desde frontend
npm run lint
npm run build
node --test src/latestRequest.test.js
npm audit --omit=dev
```
