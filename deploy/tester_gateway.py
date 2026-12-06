"""Preparar y comprobar una puerta privada local, sin cambiar el túnel vigente.

La sustitución del PIN por correo necesita la aprobación del responsable.
Este script no publica ni inicia túneles, ni modifica cuentas de la aplicación.
"""
import base64
import http.client
import json
from pathlib import Path
import secrets
import subprocess
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit
from tester import ROOT, STATE, PROJECT, read_config, run, allowed_emails


def prepare():
    config = read_config()
    folder = STATE / 'gateway-auth'
    folder.mkdir(exist_ok=True)
    credentials = folder / 'credentials.json'
    if credentials.exists():
        accounts = json.loads(credentials.read_text(encoding='utf-8'))
    else:
        emails=allowed_emails(config.get('tester_emails',[config['tester_email']]))
        accounts=[dict(usuario=email,clave=secrets.token_urlsafe(24)) for email in emails]
        openssl = Path('C:/msys64/ucrt64/bin/openssl.exe')
        if not openssl.exists():raise RuntimeError('Falta OpenSSL para generar los hashes de las claves.')
        hashes=[]
        for account in accounts:
            salt='rounds=200000$'+secrets.token_hex(8)
            result=subprocess.run([str(openssl),'passwd','-6','-salt',salt,'-stdin'],
                                  input=account['clave']+'\n',capture_output=True,text=True)
            if result.returncode:raise RuntimeError('No se pudo generar el hash de acceso.')
            hashed=result.stdout.strip()
            if not hashed.startswith('$6$rounds=200000$'):raise RuntimeError('Formato de hash inesperado.')
            hashes.append(account['usuario']+':'+hashed)
        (folder/'htpasswd').write_text('\n'.join(hashes)+'\n',encoding='utf-8')
        credentials.write_text(json.dumps(accounts,indent=2),encoding='utf-8')
    run(['docker','compose','--project-name',PROJECT,
         '-f',str(ROOT/'compose.yaml'),'-f',str(ROOT/'deploy/compose.tester.yaml'),
         '-f',str(ROOT/'deploy/compose.tester-gateway.yaml'),
         'up','-d','--no-build','--no-deps','tester-gateway'],config=config)
    check(config,accounts)


def check(config,accounts):
    headers={'Host':urlsplit(config['origin']).hostname,'X-Forwarded-Proto':'https'}
    def call(path='/',account=None,secure=True):
        h=dict(headers)
        if not secure:h.pop('X-Forwarded-Proto')
        if account:h['Authorization']='Basic '+base64.b64encode((account['usuario']+':'+account['clave']).encode()).decode()
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self,*args,**kwargs):return None
        opener=urllib.request.build_opener(NoRedirect,urllib.request.ProxyHandler({}))
        try:r=opener.open(urllib.request.Request('http://127.0.0.1:18081'+path,headers=h),timeout=15)
        except urllib.error.HTTPError as e:r=e
        return r.status,r.read(),r.headers
    for attempt in range(20):
        try:
            initial=call()[0]
            break
        except (urllib.error.URLError,http.client.RemoteDisconnected):
            if attempt==19:raise
            time.sleep(.25)
    assert initial==401
    assert call('/manifest.webmanifest')[0]==401
    assert call('/api/produccion/pedidos')[0]==401
    assert call(account=dict(usuario=accounts[0]['usuario'],clave='incorrecta'))[0]==401
    assert call(secure=False)[0]==308
    for account in accounts:
        status,body,_=call(account=account)
        assert status==200 and b'<div id="root">' in body
        status,body,_=call('/api/produccion/pedidos',account=account)
        assert status==401 and isinstance(json.loads(body),dict)
    print('Puerta alternativa local: acceso anonimo rechazado, claves individuales verificadas, HTTPS obligatorio.')
    print('La API sigue requiriendo su propia sesion. Esta comprobacion no cambia el tunel activo.')


if __name__=='__main__':prepare()
