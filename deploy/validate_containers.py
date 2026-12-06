"""Ensayo HTTP/TLS de las imágenes construidas, sin datos reales ni publicación.

Ejecutar con backend/venv y --schema-file un volcado SOLO de estructura.
No construye imágenes, instala Coolify ni modifica las bases locales.
El proyecto/volumen desechables se destruyen al finalizar, también ante un fallo.
"""
import argparse
import copy
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import http.cookiejar
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import ssl
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from werkzeug.security import generate_password_hash

ROOT=Path(__file__).resolve().parents[1]
SECRETS=[]

def command(args,*,input_text=None,env=None,check=True):
    result=subprocess.run(args,cwd=ROOT,input=input_text,text=True,capture_output=True,encoding='utf-8',errors='replace',env=env)
    if check and result.returncode:
        error=result.stderr[-1800:]
        for value in SECRETS:error=error.replace(value,'[secreto de ensayo]')
        raise RuntimeError('Falló '+str(args[0])+': '+error)
    return result

def free_port():
    with socket.socket() as probe:
        probe.bind(('127.0.0.1',0));return probe.getsockname()[1]

class Client:
    def __init__(self,base,cert,jar=None):
        self.base=base;self.jar=jar if jar is not None else http.cookiejar.CookieJar()
        self.opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPCookieProcessor(self.jar),urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=cert)))
    def call(self,path,body=None,expected=200,csrf=True,extra=None,timeout=15,method=None):
        headers={'Host':'textil.local.test','Origin':'https://textil.local.test'}
        if body is not None:
            headers['Content-Type']='application/json'
            token=next((c.value for c in self.jar if c.name=='textil_csrf'),None)
            if csrf and token:headers['X-CSRF-TOKEN']=token
        headers.update(extra or {})
        req=urllib.request.Request(self.base+path,data=json.dumps(body).encode() if body is not None else None,headers=headers,method=method)
        try:r=self.opener.open(req,timeout=timeout)
        except urllib.error.HTTPError as error:r=error
        content=r.read();assert r.status in (expected if isinstance(expected,tuple) else (expected,)),f'{path}: esperado {expected}, recibido {r.status}: {content[:200]!r}'
        return (json.loads(content) if 'application/json' in r.headers.get('Content-Type','') else content),r.headers

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--schema-file',type=Path,required=True)
    parser.add_argument('--openssl',default=shutil.which('openssl'))
    args=parser.parse_args()
    if not args.openssl:raise RuntimeError('Falta OpenSSL para generar el certificado exclusivo del ensayo.')
    schema=args.schema_file.read_text(encoding='utf-8-sig')
    if 'INSERT INTO' in schema.upper():raise RuntimeError('El volcado debe contener estructura, sin registros reales.')
    project='textil-qa-'+secrets.token_hex(5)
    folder=Path(tempfile.mkdtemp(prefix=project+'-'));(folder/'tls').mkdir()
    (folder/'schema.sql').write_text(schema,encoding='utf-8')
    cert=folder/'tls/cert.pem';key=folder/'tls/key.pem'
    command([args.openssl,'req','-x509','-newkey','rsa:2048','-nodes','-keyout',str(key),'-out',str(cert),'-days','2','-subj','/CN=textil.local.test','-addext','subjectAltName=DNS:textil.local.test,IP:127.0.0.1'])
    (folder/'gateway.conf').write_text('''server {
      listen 8443 ssl;
      server_name textil.local.test;
      ssl_certificate /run/tls/cert.pem;
      ssl_certificate_key /run/tls/key.pem;
      location / {
        proxy_pass http://web:8080;
        proxy_set_header Host textil.local.test;
        proxy_set_header X-Forwarded-Proto https;
      }
    }
''',encoding='utf-8')
    http_port,https_port=free_port(),free_port()
    db_password,root_password=secrets.token_urlsafe(32),secrets.token_urlsafe(32)
    SECRETS.extend([db_password,root_password])
    env={**os.environ,'APP_ORIGIN':'https://textil.local.test','JWT_SECRET_KEY':secrets.token_urlsafe(64),
        'DB_HOST':'db','DB_NAME':'textil_validacion','DB_USER':'textil_app','DB_PASSWORD':db_password,
        'QA_DB_ROOT_PASSWORD':root_password,'QA_DIRECTORY':folder.as_posix(),'QA_HTTP_PORT':str(http_port),'QA_HTTPS_PORT':str(https_port)}
    compose=['docker','compose','--project-name',project,'-f',str(ROOT/'compose.yaml'),'-f',str(ROOT/'deploy/compose.validation.yaml')]
    def dc(*parts,input_text=None,check=True):return command([*compose,*parts],input_text=input_text,env=env,check=check)
    def sql(text):return dc('exec','-T','db','sh','-c','MYSQL_PWD="$MARIADB_ROOT_PASSWORD" mariadb -uroot textil_validacion',input_text=text).stdout
    checks=[]
    def passed(label):checks.append(label);print('OK: '+label,flush=True)
    try:
        dc('config','--quiet')
        print('Iniciando proyecto aislado '+project,flush=True)
        dc('up','-d','--no-build','--wait','--wait-timeout','180')
        passwords={role:secrets.token_urlsafe(24) for role in ['admin','worker','second','display','third']}
        SECRETS.extend(passwords.values())
        users=[]
        for index,role in enumerate(passwords,1):
            kind='Admin' if role=='admin' else 'Pantalla' if role=='display' else 'Trabajadora'
            hashed=generate_password_hash(passwords[role])
            SECRETS.append(hashed)
            users.append(f"({index},'Cuenta de ensayo {role}','qa_{role}','{hashed}','{kind}','{99000000+index}',0)")
        sql(f"CREATE USER 'textil_app'@'%' IDENTIFIED BY '{db_password}'; GRANT SELECT,INSERT,UPDATE,DELETE ON textil_validacion.* TO 'textil_app'@'%';\n"+
            "INSERT INTO usuario(user_id,nombre,username,password,tipo,usuario_ingreso,requiere_cambio_clave) VALUES "+','.join(users)+";\n"+
            "INSERT INTO area(area_id,nombre,estado) VALUES (1,'Tejido','Activo'),(2,'Acabado','Activo');\n"+
            "INSERT INTO tipo_prenda(tipo_id,nombre,cod_prefijo,tamano_telar_requerido) VALUES (1,'Manta','M','GRANDE'),(2,'Poncho','J',NULL);\n"+
            "INSERT INTO modelo_prenda(modelo_id,nombre,tipo_id) VALUES (1,'QA-MANTA',1),(2,'QA-PONCHO',2);\n"+
            "INSERT INTO combinacion_prenda(combina_id,nombre,modelo_id) VALUES (1,'QA-0001',1),(2,'QA-0002',2);\n"+
            "INSERT INTO proceso(proceso_id,codigo,nombre,etapa,area_id,orden_referencia) VALUES (1,'URDIDO','Urdido','URDIDO',1,1),(2,'REMETIDO','Remetido','PREPARACION',1,2),(3,'TEJIDO','Tejido','TEJIDO',1,3),(4,'ACABADO','Acabado','ACABADO',2,4);\n")
        sql((ROOT/'backend/migrations/007_tamano_telares.sql').read_text(encoding='utf-8'))
        sql((ROOT/'backend/migrations/010_sincronizacion.sql').read_text(encoding='utf-8'))
        sql("INSERT INTO ubicacion_produccion(codigo,nombre) VALUES ('ALMACEN_A','Almacén A'),('ALMACEN_B','Almacén B'),('ALMACEN_C','Almacén C');")
        base=f'https://127.0.0.1:{https_port}'
        clients={role:Client(base,str(cert)) for role in ['admin','worker','display']}
        admin,worker,display=[clients[r] for r in ['admin','worker','display']]
        for _ in range(10):
            try:admin.call('/api/',timeout=2);break
            except (AssertionError,OSError):time.sleep(.5)
        else:raise RuntimeError('La API no respondió a través del proxy TLS.')
        page,headers=admin.call('/')
        assert b'<div id="root">' in page and 'Content-Security-Policy' in headers
        passed('Web compilada, TLS validado con certificado del ensayo y cabeceras de seguridad')
        Client(f'http://127.0.0.1:{http_port}',str(cert)).call('/api/',expected=426)
        passed('La API rechaza HTTP en modo producción')
        for role,client in clients.items():
            result,headers=client.call('/api/login',{'username':'qa_'+role,'password':passwords[role]})
            assert 'token' not in result
            session=next(c for c in client.jar if c.name=='textil_session')
            assert session.secure and 'HttpOnly' in session._rest and session._rest.get('SameSite')=='Strict'
        passed('Inicio de sesión de administrador, trabajadora y pantalla con cookies Secure/HttpOnly/SameSite')
        before=int(display.call('/api/produccion/actualizacion')[0]['version'])
        looms=admin.call('/api/produccion/planificacion/datos')[0]['telares']
        small=next(t['telar_id'] for t in looms if t['numero']=='C-01');large=next(t['telar_id'] for t in looms if t['numero']=='G-01')
        assert sum(t['tamano']=='CHICO' for t in looms)==6 and sum(t['tamano']=='GRANDE' for t in looms)==1
        day=datetime.now(timezone(timedelta(hours=-5))).date();previous=day-timedelta(days=1)
        order=admin.call('/api/produccion/ordenes',dict(numero_orden='QA-CONTENEDORES',anio=day.year))[0]['orden_id']
        assert int(display.call('/api/produccion/actualizacion')[0]['version'])>before
        for combo in (1,):
            admin.call(f'/api/produccion/pedidos/{order}/cantidades',dict(lineas=[dict(combina_id=combo,cantidad=3)]))
            admin.call('/api/produccion/estandares',dict(combina_id=combo,meta_tejido_diaria=2 if combo==1 else 4,dias_remetido=2,unidades_por_lote=10,meta_acabado_diaria=5,vigente_desde=str(previous)))
        data=admin.call('/api/produccion/datos')[0];details={d['combina_id']:d['detalle_id'] for d in data['detalles']}
        manta=dict(detalle_id=details[1],numero_tarjeta='QA-Y-1',numero_blanca='QA-W-1',unidades=3,planta='Ensayo',telar_id=large,fecha_urdido=str(previous),urdido_completo=True)
        admin.call('/api/produccion/tarjetas',{**manta,'telar_id':small},expected=400)
        card=admin.call('/api/produccion/tarjetas',manta)[0]['tarjeta_id']
        worker.call('/api/produccion/pedidos',expected=403)
        worker.call(f'/api/produccion/pedidos/{order}/cantidades',dict(lineas=[dict(combina_id=1,cantidad=4)]),expected=403)
        admin.call(f'/api/produccion/pedidos/{order}/cantidades',dict(lineas=[dict(combina_id=1,cantidad=2)]),expected=400)
        admin.call(f'/api/produccion/pedidos/{order}/cantidades',dict(lineas=[dict(combina_id=1,cantidad=3)]))
        catalog=admin.call('/api/produccion/pedidos')[0]
        assert len(catalog['detalles'])==1 and int(catalog['detalles'][0]['asignadas'])==3
        plan=admin.call('/api/produccion/planificacion/planes',dict(anio=day.year,inicio=str(day)))[0]['plan_id'];path=f'/api/produccion/planificacion/planes/{plan}'
        admin.call(path+'/configuracion',dict(trabajadoras_acabado=1),method='PATCH')
        admin.call(path+'/asignaciones',dict(telar_id=large,trabajadora_1=2,trabajadora_2=3))
        admin.call(path+'/asignaciones',dict(telar_id=small,trabajadora_1=5))
        admin.call(path+'/cola',dict(telar_id=small,detalle_id=details[1],cantidad=10),expected=400)
        admin.call(path+'/generar',{})
        schedule=admin.call(path)[0];task=schedule['empresa']['tareas'][0]
        admin.call(path+'/cola/'+str(task['item_id']),dict(turnos=2),method='PATCH')
        schedule=admin.call(path)[0];task=schedule['empresa']['tareas'][0]
        assert task['cantidad']==3 and task['turnos']==2 and task['trabajadora_2']==3 and not schedule['empresa']['pendientes']
        admin.call(path+'/congelar',{});frozen=admin.call(path)[0]['cliente']
        admin.call(path+'/cola/'+str(task['item_id']),dict(turnos=1),method='PATCH')
        assert admin.call(path)[0]['cliente']==frozen
        passed('Inventario 6+1, restricción de mantas, asignaciones, doble turno y copia del cliente inmutable')
        admin.call(f'/api/produccion/pedidos/{order}/cantidades',dict(lineas=[dict(combina_id=2,cantidad=2)]))
        admin.call('/api/produccion/estandares',dict(combina_id=2,meta_tejido_diaria=4,dias_remetido=2,unidades_por_lote=10,meta_acabado_diaria=5,vigente_desde=str(previous)))
        details={d['combina_id']:d['detalle_id'] for d in admin.call('/api/produccion/datos')[0]['detalles']}
        other_small=next(t['telar_id'] for t in looms if t['numero']=='C-02')
        poncho=dict(detalle_id=details[2],numero_tarjeta='QA-Y-PONCHO',numero_blanca_a='QA-W-A',numero_blanca_b='QA-W-B',unidades=2,planta='Ensayo',telar_a_id=small,telar_b_id=other_small,fecha_urdido=str(previous),urdido_completo=True)
        admin.call('/api/produccion/tarjetas',{**poncho,'telar_b_id':small},expected=400)
        poncho_card=admin.call('/api/produccion/tarjetas',poncho)[0]['tarjeta_id']
        faces={b['parte']:b for b in admin.call('/api/produccion/datos')[0]['blancas'] if b['tarjeta_id']==poncho_card}
        assert faces['A']['telar_id']==small and faces['B']['telar_id']==other_small
        assert admin.call(path)[0]['cliente']==frozen
        white=next(b['blanca_id'] for b in admin.call('/api/produccion/datos')[0]['blancas'] if b['tarjeta_id']==card)
        record=dict(tarjeta_id=card,fecha=str(previous),proceso_id=2,cantidad=0,completar=False)
        worker.call('/api/produccion/registros',record,expected=400)
        record['fecha']=str(day)
        worker.call('/api/produccion/registros',record)
        worker.call('/api/produccion/registros',{**record,'completar':True,'turno':2})
        worker.call('/api/produccion/registros',{**record,'fecha':str(day),'proceso_id':3,'blanca_id':white,'cantidad':1.5})
        worker.call('/api/produccion/registros',{**record,'fecha':str(day),'proceso_id':4,'cantidad':1})
        metrics=admin.call('/api/produccion/rendimiento')[0]['rendimiento']
        assert any(r['proceso']=='TEJIDO' and r['rendimiento']=='75.00' for r in metrics)
        worker.call('/api/produccion/registros',{**record,'proceso_id':3,'blanca_id':white,'cantidad':2},expected=400)
        dispatch=dict(numero_parte='QA-D-1',fecha=str(day),lineas=[dict(tarjeta_id=card,A=1,B=0,C=0)])
        worker.call('/api/produccion/despachos',dispatch,expected=400)
        assert not worker.call('/api/produccion/despachos')[0]['tarjetas_disponibles']
        # Dos peticiones compiten por 1.5 prendas restantes: solo una puede guardar 1.
        barrier=Barrier(2)
        def concurrent_capture(_):
            client=Client(base,str(cert))
            for cookie in worker.jar:client.jar.set_cookie(copy.copy(cookie))
            barrier.wait(timeout=10)
            return client.call('/api/produccion/registros',{**record,'proceso_id':3,'blanca_id':white,'cantidad':1},expected=(200,400))[0]['estado']
        with ThreadPoolExecutor(max_workers=2) as pool:
            assert sorted(pool.map(concurrent_capture,range(2)))==['error','exito']
        worker.call('/api/produccion/registros',{**record,'proceso_id':3,'blanca_id':white,'cantidad':.5})
        worker.call('/api/produccion/registros',{**record,'proceso_id':4,'cantidad':2})
        assert worker.call('/api/produccion/despachos')[0]['tarjetas_disponibles'][0]['disponibles']=='3.00'
        worker.call('/api/produccion/despachos',dispatch)
        passed('Fecha de hoy, avance de remetido, decimales, límites del rollo, acabado completo para despacho y rendimiento por meta')
        worker.call('/api/usuarios',expected=403);worker.call('/api/produccion/rendimiento',expected=403)
        display.call('/api/produccion/datos',expected=403)
        team=display.call('/api/produccion/equipo')[0]
        assert team['completas']=='3.00' and 'trabajadoras' not in team
        admin.call('/api/auth/logout',{},expected=401,csrf=False)
        admin.call('/api/auth/logout',{},expected=403,extra={'Origin':'https://otro.example'})
        replay_jar=http.cookiejar.CookieJar()
        for cookie in worker.jar:replay_jar.set_cookie(copy.copy(cookie))
        replay=Client(base,str(cert),replay_jar);worker.call('/api/auth/logout',{})
        replay.call('/api/produccion/sesion',expected=401)
        passed('Permisos de roles, pantalla sin desempeño individual, CSRF, origen y revocación de sesión')
        api_id=dc('ps','-q','api').stdout.strip();db_id=dc('ps','-q','db').stdout.strip()
        for container in [api_id,db_id]:
            ports=json.loads(command(['docker','inspect','--format','{{json .HostConfig.PortBindings}}',container]).stdout)
            assert not ports
        readonly=command(['docker','inspect','--format','{{.HostConfig.ReadonlyRootfs}}',api_id]).stdout.strip()
        assert readonly=='true' and dc('exec','-T','api','id','-u').stdout.strip()=='10001'
        result=dc('exec','-T','api','python','-c',"import os,mysql.connector; c=mysql.connector.connect(host=os.environ['DB_HOST'],user=os.environ['DB_USER'],password=os.environ['DB_PASSWORD'],database=os.environ['DB_NAME']); q=c.cursor();\ntry:q.execute('CREATE TABLE qa_prohibido(id INT)')\nexcept mysql.connector.Error as e:assert e.errno==1142;print('DDL denegado')\nelse:raise RuntimeError('El usuario de aplicación tiene DDL')")
        assert 'DDL denegado' in result.stdout
        passed('API sin root, raíz de solo lectura, usuario SQL sin DDL y puertos de API/BD privados')
        print(f'VALIDACIÓN COMPLETADA: {len(checks)} grupos de comprobaciones.',flush=True)
    finally:
        # Solo elimina este proyecto aleatorio y su volumen sintético.
        result=dc('down','--volumes','--remove-orphans',check=False)
        if result.returncode:print('No se pudo limpiar el proyecto '+project+': '+result.stderr[-600:],flush=True)
        else:print('Proyecto de ensayo eliminado; bases y contenedores existentes intactos.',flush=True)

if __name__=='__main__':main()
