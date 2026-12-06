"""Servidor del tester: datos sintéticos persistentes y enlace HTTPS privado.

No publica Vite/Flask de desarrollo ni copia datos de las bases de XAMPP.
Los secretos quedan en LOCALAPPDATA/SistemaTextilTester, fuera del repositorio.
"""
import argparse
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import time

from werkzeug.security import generate_password_hash

ROOT = Path(__file__).resolve().parents[1]
STATE = Path(os.getenv('LOCALAPPDATA', str(Path.home()))) / 'SistemaTextilTester'
CONFIG = STATE / 'config.json'
PROJECT = 'sistema-textil-tester'


def read_config():
    if not CONFIG.exists():
        raise RuntimeError('Primero ejecuta init --schema-file con estructura sin datos.')
    return json.loads(CONFIG.read_text(encoding='utf-8'))


def run(args, *, config=None, sql=None):
    env = os.environ.copy()
    if config:
        env.update(APP_ORIGIN=config['origin'], JWT_SECRET_KEY=config['jwt'],
                   DB_HOST='db', DB_NAME='textil_tester', DB_USER='textil_app',
                   DB_PASSWORD=config['db_password'],
                   TESTER_DB_ROOT_PASSWORD=config['root_password'],
                   TESTER_DIRECTORY=STATE.as_posix(), TESTER_PORT=str(config['port']))
    result = subprocess.run(args, cwd=ROOT, env=env, input=sql, capture_output=True,
                            text=True, encoding='utf-8', errors='replace')
    if result.returncode:
        message = result.stderr[-2000:]
        if config:
            for key in ('jwt', 'db_password', 'root_password'):
                message = message.replace(config[key], '[secreto]')
        raise RuntimeError(message or 'Falló el comando solicitado.')
    return result.stdout


def dc(config, *args, sql=None):
    files=['-f', str(ROOT / 'compose.yaml'), '-f', str(ROOT / 'deploy/compose.tester.yaml')]
    if config.get('access_mode')=='password_gateway':
        files+=['-f', str(ROOT / 'deploy/compose.tester-gateway.yaml')]
    return run(['docker', 'compose', '--project-name', PROJECT,*files,*args], config=config, sql=sql)


def save(config):
    CONFIG.write_text(json.dumps(config, indent=2), encoding='utf-8')


def database(config, sql):
    return dc(config, 'exec', '-T', 'db', 'sh', '-c',
              'MYSQL_PWD="$MARIADB_ROOT_PASSWORD" mariadb -uroot textil_tester', sql=sql)


def build():
    for service in ('api', 'web'):
        dockerfile = 'backend/Dockerfile' if service == 'api' else 'frontend/Dockerfile'
        print('Construyendo ' + service, flush=True)
        run(['docker', 'build', '-t', f'sistema-textil-{service}:tester', '-f', dockerfile, '.'])


def example_codes(year):
    manta,poncho=secrets.SystemRandom().sample(range(1600,2000),2)
    return dict(manta=str(manta),poncho=str(poncho),
                manta_combinacion=f'{secrets.randbelow(9)+1:04d}',
                poncho_combinacion=f'{secrets.randbelow(9)+1:04d}',
                pedido=f'{year % 100:02d}{secrets.randbelow(900)+100}')


def init(schema_file):
    if CONFIG.exists():
        raise RuntimeError('El entorno ya existe. Usa status o start; no se sobrescriben sus datos.')
    schema = schema_file.read_text(encoding='utf-8-sig')
    if re.search(r'\b(?:INSERT|REPLACE)\s+INTO\b|\b(?:CREATE|USE)\s+DATABASE\b|\bUSE\s+`?', schema, re.I):
        raise RuntimeError('Se necesita únicamente estructura de tablas, sin registros ni cambio de base.')
    build()
    schema = re.sub(r'\bAUTO_INCREMENT=\d+', 'AUTO_INCREMENT=1', schema)
    STATE.mkdir(parents=True, exist_ok=True)
    (STATE / 'schema.sql').write_text(schema, encoding='utf-8')
    config = dict(origin='https://textil.local.test', port=18080,
                  jwt=secrets.token_urlsafe(64), db_password=secrets.token_urlsafe(32),
                  root_password=secrets.token_urlsafe(32), initialized=False)
    save(config)
    print('Inicializando base aislada textil_tester', flush=True)
    dc(config, 'up', '-d', '--no-build', '--wait', '--wait-timeout', '180', 'db')
    accounts = []
    rows = []
    for user_id, role in enumerate(('admin', 'tejedora_1', 'tejedora_2', 'tejedora_3', 'pantalla'), 1):
        password = secrets.token_urlsafe(20)
        kind = 'Admin' if role == 'admin' else 'Pantalla' if role == 'pantalla' else 'Trabajadora'
        username = 'tester_' + role
        accounts.append(dict(usuario=username, clave_temporal=password, rol=kind))
        rows.append(f"({user_id},'Demo {role}','{username}','{generate_password_hash(password)}','{kind}','{99000000 + user_id}',1)")
    (STATE / 'credenciales.json').write_text(json.dumps(accounts, indent=2), encoding='utf-8')
    day = datetime.now(timezone(timedelta(hours=-5))).date().isoformat()
    year = int(day[:4])
    codes=example_codes(year)
    database(config, f"CREATE USER 'textil_app'@'%' IDENTIFIED BY '{config['db_password']}'; "
             "GRANT SELECT,INSERT,UPDATE,DELETE ON textil_tester.* TO 'textil_app'@'%';\n"
             "INSERT INTO usuario(user_id,nombre,username,password,tipo,usuario_ingreso,requiere_cambio_clave) VALUES " + ','.join(rows) + ";\n"
             "INSERT INTO area(area_id,nombre,estado) VALUES (1,'Tejido','Activo'),(2,'Acabado','Activo');\n"
             "INSERT INTO tipo_prenda(tipo_id,nombre,cod_prefijo,tamano_telar_requerido) VALUES (1,'Manta','M','GRANDE'),(2,'Poncho','J',NULL);\n"
             f"INSERT INTO modelo_prenda(modelo_id,nombre,tipo_id) VALUES (1,'{codes['manta']}',1),(2,'{codes['poncho']}',2);\n"
             f"INSERT INTO combinacion_prenda(combina_id,nombre,modelo_id) VALUES (1,'{codes['manta_combinacion']}',1),(2,'{codes['poncho_combinacion']}',2);\n"
             "INSERT INTO proceso(proceso_id,codigo,nombre,etapa,area_id,orden_referencia) VALUES "
             "(1,'URDIDO','Urdido','URDIDO',1,1),(2,'REMETIDO','Remetido','PREPARACION',1,2),"
             "(3,'TEJIDO','Tejido','TEJIDO',1,3),(4,'ACABADO','Acabado','ACABADO',2,4);\n")
    for migration in ('007_tamano_telares.sql', '010_sincronizacion.sql'):
        database(config, (ROOT / 'backend/migrations' / migration).read_text(encoding='utf-8'))
    database(config, "INSERT INTO ubicacion_produccion(codigo,nombre) VALUES "
             "('ALMACEN_A','Almacén A'),('ALMACEN_B','Almacén B'),('ALMACEN_C','Almacén C');\n"
             f"INSERT INTO orden_produccion(orden_id,numero_orden,anio) VALUES (1,'{codes['pedido']}',{year});\n"
             "INSERT INTO detalle_orden(detalle_id,orden_id,combina_id,cantidad_solicitada) VALUES (1,1,1,20),(2,1,2,20);\n"
             "INSERT INTO estandar_combinacion(combina_id,meta_tejido_diaria,dias_remetido,unidades_por_lote,vigente_desde,meta_acabado_diaria) "
             f"VALUES (1,5,2,5,'{day}',25),(2,4,2,10,'{day}',20);\n"
             f"INSERT INTO programacion_anual(plan_id,anio,inicio,dias_laborables) VALUES (1,{year},'{day}','0,1,2,3,4,5');\n"
             "INSERT INTO asignacion_anual_telar(plan_id,telar_id,turno,user_id) "
             "SELECT 1,telar_id,1,CASE numero WHEN 'G-01' THEN 4 WHEN 'C-01' THEN 2 ELSE 3 END "
             "FROM telar WHERE numero IN ('G-01','C-01','C-02');\n")
    config['initialized'] = True
    config['fixture_codes'] = codes
    save(config)
    dc(config, 'up', '-d', '--no-build', 'api', 'web')
    print('Entorno listo. Credenciales temporales (no compartir públicamente): ' + str(STATE / 'credenciales.json'))
    print('Sin acceso público. Ejecuta share --email con el correo autorizado del tester.')


def allowed_emails(emails):
    result = []
    for email in emails:
        email = email.strip().lower()
        if len(email)>254 or not re.fullmatch(r'[^\s@,*]+@[^\s@,*]+\.[^\s@,*]+', email):
            raise RuntimeError('Indica correos individuales; no se permiten comodines ni dominios completos.')
        if email not in result:result.append(email)
    if not result:raise RuntimeError('Indica al menos un correo autorizado.')
    return result


def stop_tunnel(config):
    # Solo el binario del túnel propio, nunca un PID que pudo ser reutilizado.
    if config.get('tunnel_pid') and os.name == 'nt':
        pid = int(config['tunnel_pid'])
        binary = str(STATE / 'tools/cloudflared.exe').replace("'", "''")
        script = (f"$p=Get-CimInstance Win32_Process -Filter 'ProcessId={pid}'; "
                  f"if ($p -and $p.ExecutablePath -eq '{binary}') {{ Stop-Process -Id {pid} }}")
        run(['powershell', '-NoProfile', '-Command', script])
    config.pop('tunnel_pid', None)
    save(config)


def share(emails, replace=False, password_gateway=False):
    emails=allowed_emails(emails)
    config = read_config()
    if not config.get('initialized'):
        raise RuntimeError('La inicialización no terminó. Revisa el entorno antes de compartir.')
    if config.get('tunnel_pid'):
        if not replace:
            raise RuntimeError('Ya hay un enlace registrado. Usa --replace para añadir correos y renovar el enlace.')
        emails=allowed_emails(config.get('tester_emails', [config['tester_email']]) + emails)
    password_gateway=password_gateway or config.get('access_mode')=='password_gateway'
    if password_gateway:
        from tester_gateway import prepare
        prepare()
        gateway_accounts=json.loads((STATE/'gateway-auth/credentials.json').read_text(encoding='utf-8'))
        if {a['usuario'] for a in gateway_accounts}!=set(emails):
            raise RuntimeError('Los correos deben coincidir con las cuentas privadas preparadas en la puerta de acceso.')
    binary = STATE / 'tools/cloudflared.exe'
    if not binary.exists():
        raise RuntimeError('Falta cloudflared oficial en ' + str(binary))
    if not password_gateway and '--allowed-mail' not in run([str(binary), 'tunnel', '--help']):
        raise RuntimeError('Actualiza cloudflared: esta versión no permite restringir por correo.')
    if config.get('tunnel_pid'):stop_tunnel(config)
    dc(config, 'up', '-d', '--no-build')
    log = STATE / 'tunnel.log'
    with log.open('w', encoding='utf-8') as stream:
        email_args=[] if password_gateway else [arg for email in emails for arg in ('--allowed-mail', email)]
        origin_port=18081 if password_gateway else config['port']
        process = subprocess.Popen([str(binary), 'tunnel', '--no-autoupdate', '--url',
                                    f"http://127.0.0.1:{origin_port}", *email_args],
                                   stdout=stream, stderr=subprocess.STDOUT,
                                   creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    try:
        for _ in range(60):
            if process.poll() is not None:
                raise RuntimeError('El túnel no pudo iniciar; revisa el registro local: ' + str(log))
            match = re.search(r'https://[a-z0-9-]+\.trycloudflare\.com', log.read_text(encoding='utf-8', errors='replace'))
            if match:
                config.update(origin=match[0], tunnel_pid=process.pid, tester_email=emails[0], tester_emails=emails)
                config['access_mode']='password_gateway' if password_gateway else 'email_pin'
                save(config)
                dc(config, 'up', '-d', '--no-build', '--force-recreate', 'api')
                print(('Enlace con claves privadas individuales: ' if password_gateway else 'Enlace restringido a los correos indicados: ') + config['origin'])
                return
            time.sleep(1)
        raise RuntimeError('Cloudflare no devolvió una URL en 60 segundos.')
    except Exception:
        process.terminate()
        config.pop('tunnel_pid', None)
        save(config)
        raise


def stop():
    config = read_config()
    stop_tunnel(config)
    dc(config, 'stop')
    print('Acceso detenido. La base del tester se conserva.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='action', required=True)
    commands.add_parser('init').add_argument('--schema-file', type=Path, required=True)
    sharing=commands.add_parser('share')
    sharing.add_argument('--email', required=True, action='append')
    sharing.add_argument('--replace', action='store_true', help='Añade correos a los actuales y renueva el enlace sin borrar datos.')
    sharing.add_argument('--password-gateway', action='store_true', help='Usar la puerta de claves privadas en lugar del PIN por correo; requiere aprobación del responsable.')
    for action in ('status', 'stop', 'start', 'build'):
        commands.add_parser(action)
    args = parser.parse_args()
    if args.action == 'init':init(args.schema_file)
    elif args.action == 'share':share(args.email,args.replace,args.password_gateway)
    elif args.action == 'stop':stop()
    elif args.action == 'build':build()
    elif args.action == 'start':
        config = read_config()
        dc(config, 'up', '-d', '--no-build')
        print('Contenedores iniciados. El túnel se inicia con share --email.')
    else:
        config = read_config()
        print(dc(config, 'ps'))
        print('Origen configurado: ' + config['origin'])
        print('Credenciales locales: ' + str(STATE / 'credenciales.json'))


if __name__ == '__main__':
    try:main()
    except (RuntimeError, OSError) as error:
        raise SystemExit(str(error))
