"""Sesiones revocables en cookies, permisos centrales y protección de acceso."""
import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit
from flask import g, jsonify, request
from flask_jwt_extended import (verify_jwt_in_request, get_jwt, get_jwt_identity,
    create_access_token, decode_token, set_access_cookies, unset_jwt_cookies)
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.exceptions import HTTPException

DUMMY_HASH=generate_password_hash(secrets.token_urlsafe(24))

def connection():
    from produccion import connect
    return connect()

def audit(cur,action,actor=None,affected=None):
    cur.execute('INSERT INTO auditoria_seguridad(actor_id,afectado_id,accion) VALUES (%s,%s,%s)',(actor,affected,action))

def validate_password(value,username=''):
    if not isinstance(value,str) or not 12<=len(value)<=128 or len(set(value))<6 or value.casefold()==username.casefold():
        raise ValueError('Usa una contraseña de 12 a 128 caracteres, con al menos seis caracteres distintos.')
    return value

def valid_credentials(user,password,allow_dni=False):
    hashed=user.get('password','') if user else DUMMY_HASH
    if hashed.startswith(('scrypt:','pbkdf2:')):
        return check_password_hash(hashed,password)
    check_password_hash(DUMMY_HASH,password)
    return bool(user and allow_dni and user['tipo']=='Trabajadora' and hmac.compare_digest(password.encode(),str(user['usuario_ingreso']).encode()))

def consume_login_attempt(username):
    """Contadores compartidos por todas las instancias; no almacena IP ni usuario en claro."""
    conn=connection();cur=conn.cursor(dictionary=True)
    try:
        keys=[('ip:'+str(request.remote_addr),60),('usuario:'+username.casefold(),10)]
        for raw,limit in keys:
            key=hashlib.sha256(raw.encode()).hexdigest()
            cur.execute('''INSERT INTO limite_acceso(clave,ventana,intentos) VALUES (%s,UTC_TIMESTAMP(),1)
                ON DUPLICATE KEY UPDATE intentos=IF(ventana<=UTC_TIMESTAMP()-INTERVAL 15 MINUTE,1,intentos+1),
                ventana=IF(ventana<=UTC_TIMESTAMP()-INTERVAL 15 MINUTE,UTC_TIMESTAMP(),ventana)''',(key,))
            cur.execute('SELECT intentos FROM limite_acceso WHERE clave=%s',(key,))
            if cur.fetchone()['intentos']>limit:
                conn.commit()
                return False
        cur.execute('DELETE FROM limite_acceso WHERE ventana<UTC_TIMESTAMP()-INTERVAL 1 DAY')
        conn.commit();return True
    finally:
        cur.close();conn.close()

def login_response(user):
    token=create_access_token(identity=str(user['user_id']),expires_delta=timedelta(hours=8 if user['tipo'] in ('Trabajadora','Pantalla') else 1))
    claims=decode_token(token)
    conn=connection();cur=conn.cursor()
    try:
        cur.execute('SELECT password FROM usuario WHERE user_id=%s FOR UPDATE',(user['user_id'],))
        current=cur.fetchone()
        if not current or current[0]!=user['password']:
            return jsonify(estado='error',mensaje='Las credenciales cambiaron. Vuelve a ingresar.'),401
        cur.execute('DELETE FROM sesion_segura WHERE expira_en<UTC_TIMESTAMP()-INTERVAL 1 DAY')
        cur.execute('INSERT INTO sesion_segura(jti,user_id,expira_en) VALUES (%s,%s,%s)',(claims['jti'],user['user_id'],datetime.fromtimestamp(claims['exp'],timezone.utc).replace(tzinfo=None)))
        audit(cur,'inicio_sesion',user['user_id'],user['user_id']);conn.commit()
    finally:cur.close();conn.close()
    response=jsonify(estado='exito',mensaje='Sesión iniciada.',nombre=user['nombre'],rol=user['tipo'],requiere_cambio_clave=bool(user['requiere_cambio_clave']))
    set_access_cookies(response,token)
    return response

def configure(app,jwt):
    production=os.getenv('APP_ENV','development')=='production'
    secret=os.getenv('JWT_SECRET_KEY','')
    origin=os.getenv('APP_ORIGIN','http://127.0.0.1:5173').rstrip('/')
    allow_dni=os.getenv('ALLOW_DNI_LOGIN','false' if production else 'true').lower()=='true'
    if production:
        parsed=urlsplit(origin)
        if len(secret)<64 or any(v in secret.lower() for v in ('reemplazar','super-secreta','change-me')):
            raise RuntimeError('Configura JWT_SECRET_KEY aleatoria de al menos 64 caracteres para producción.')
        if parsed.scheme!='https' or not parsed.netloc or parsed.path or parsed.hostname in ('localhost','127.0.0.1'):
            raise RuntimeError('APP_ORIGIN debe ser el origen HTTPS público, sin ruta.')
        if not os.getenv('DB_HOST') or not os.getenv('DB_NAME') or os.getenv('DB_USER','root').lower()=='root' or not os.getenv('DB_PASSWORD') or allow_dni:
            raise RuntimeError('Producción requiere usuario MySQL limitado, contraseña y ALLOW_DNI_LOGIN=false.')
    elif len(secret)<32 or 'super-secreta' in secret:
        path=Path(app.instance_path)/'jwt-local-secret'
        path.parent.mkdir(exist_ok=True)
        if not path.exists():path.write_text(secrets.token_urlsafe(64),encoding='ascii')
        secret=path.read_text(encoding='ascii').strip()
    app.config.update(JWT_SECRET_KEY=secret,JWT_TOKEN_LOCATION=['cookies'],JWT_COOKIE_SECURE=production,
        JWT_COOKIE_SAMESITE='Strict',JWT_COOKIE_CSRF_PROTECT=True,JWT_ACCESS_COOKIE_NAME='textil_session',
        JWT_ACCESS_CSRF_COOKIE_NAME='textil_csrf',MAX_CONTENT_LENGTH=1024*1024,
        ALLOW_DNI_LOGIN=allow_dni,PRODUCTION=production,APP_ORIGIN=origin)
    if production:app.config['TRUSTED_HOSTS']=[urlsplit(origin).hostname]
    hops=int(os.getenv('TRUSTED_PROXY_HOPS','0'))
    if hops not in (0,1):raise RuntimeError('TRUSTED_PROXY_HOPS admite 0 o 1.')
    if hops:app.wsgi_app=ProxyFix(app.wsgi_app,x_for=1,x_proto=1,x_host=1)

    @jwt.token_in_blocklist_loader
    def revoked(header,payload):
        if app.testing and request.headers.get('Authorization'):return False
        conn=connection();cur=conn.cursor(dictionary=True)
        try:
            cur.execute('SELECT revocada FROM sesion_segura WHERE jti=%s AND user_id=%s AND expira_en>UTC_TIMESTAMP()',(payload['jti'],payload['sub']))
            row=cur.fetchone();return not row or bool(row['revocada'])
        finally:cur.close();conn.close()

    @app.before_request
    def permissions():
        if production and not request.is_secure:return jsonify(estado='error',mensaje='Se requiere HTTPS.'),426
        if request.method=='OPTIONS':return jsonify(estado='error',mensaje='Método no permitido.'),405
        if request.method in ('POST','PUT','PATCH','DELETE'):
            allowed={origin} if production else {origin,'http://localhost:5173','http://127.0.0.1:5173'}
            if request.headers.get('Origin') and request.headers['Origin'] not in allowed:
                return jsonify(estado='error',mensaje='Origen no permitido.'),403
            if request.headers.get('Sec-Fetch-Site')=='cross-site':return jsonify(estado='error',mensaje='Solicitud no permitida.'),403
            if request.method!='DELETE' and not isinstance(request.get_json(silent=True),dict):return jsonify(estado='error',mensaje='Envía un objeto JSON válido.'),400
        if not request.endpoint or request.endpoint in ('home','login'):return
        verify_jwt_in_request()
        conn=connection();cur=conn.cursor(dictionary=True)
        try:
            cur.execute('SELECT user_id,nombre,tipo,requiere_cambio_clave FROM usuario WHERE user_id=%s',(get_jwt_identity(),))
            actor=cur.fetchone()
        finally:cur.close();conn.close()
        if not actor or actor['tipo'] not in ('Admin','Trabajadora','Pantalla'):return jsonify(estado='error',mensaje='Sesión no válida.'),401
        g.actor=actor
        if actor['requiere_cambio_clave'] and request.path not in ('/produccion/sesion','/auth/password','/auth/logout'):
            return jsonify(estado='error',mensaje='Actualiza tu contraseña para continuar.',requiere_cambio_clave=True),403
        if actor['tipo']=='Pantalla' and request.path not in ('/produccion/sesion','/produccion/equipo','/produccion/actualizacion','/auth/logout','/auth/password'):
            return jsonify(estado='error',mensaje='Esta cuenta solo puede consultar el avance del equipo.'),403
        if actor['tipo']!='Admin' and not request.path.startswith('/produccion/') and request.path not in ('/auth/logout','/auth/password'):
            return jsonify(estado='error',mensaje='Acción reservada a administración.'),403

    @app.after_request
    def headers(response):
        if response.status_code>=500:
            app.logger.error('Solicitud fallida: %s %s (%s)',request.method,request.path,response.status_code)
            response.set_data(app.json.dumps(dict(estado='error',mensaje='No se pudo completar la operación. Contacta al administrador.')))
            response.content_type='application/json'
        response.headers.update({'X-Content-Type-Options':'nosniff','X-Frame-Options':'DENY',
            'Referrer-Policy':'no-referrer','Cache-Control':'no-store','Permissions-Policy':'camera=(), microphone=(), geolocation=()',
            'Content-Security-Policy':"default-src 'none'; frame-ancestors 'none'; base-uri 'none'"})
        if production:response.headers['Strict-Transport-Security']='max-age=31536000'
        return response

    @app.errorhandler(HTTPException)
    def http_error(error):return jsonify(estado='error',mensaje='Solicitud no válida.'),error.code

    @app.errorhandler(Exception)
    def server_error(error):
        app.logger.exception('Error no controlado en %s',request.path)
        return jsonify(estado='error',mensaje='No se pudo completar la operación.'),500

    @app.post('/auth/logout')
    def logout():
        conn=connection();cur=conn.cursor()
        try:
            cur.execute('UPDATE sesion_segura SET revocada=1 WHERE jti=%s',(get_jwt()['jti'],))
            audit(cur,'cierre_sesion',g.actor['user_id'],g.actor['user_id']);conn.commit()
        finally:cur.close();conn.close()
        response=jsonify(estado='exito',mensaje='Sesión cerrada.');unset_jwt_cookies(response);return response

    @app.post('/auth/password')
    def change_password():
        d=request.get_json();password=d.get('actual','');new=d.get('nueva','')
        try:validate_password(new)
        except ValueError as e:return jsonify(estado='error',mensaje=str(e)),400
        if not isinstance(password,str) or len(password)>128:return jsonify(estado='error',mensaje='Contraseña actual incorrecta.'),400
        if not consume_login_attempt('cambio-clave:'+str(g.actor['user_id'])):return jsonify(estado='error',mensaje='Demasiados intentos. Espera 15 minutos.'),429
        conn=connection();cur=conn.cursor(dictionary=True)
        try:
            cur.execute('SELECT * FROM usuario WHERE user_id=%s FOR UPDATE',(g.actor['user_id'],));actor=cur.fetchone()
            if not valid_credentials(actor,password,app.config['ALLOW_DNI_LOGIN']) or hmac.compare_digest(password.encode(),new.encode()):
                return jsonify(estado='error',mensaje='Revisa la contraseña actual y elige una nueva distinta.'),400
            cur.execute('UPDATE usuario SET password=%s,requiere_cambio_clave=0 WHERE user_id=%s',(generate_password_hash(new),actor['user_id']))
            cur.execute('UPDATE sesion_segura SET revocada=1 WHERE user_id=%s',(actor['user_id'],))
            audit(cur,'cambio_clave',actor['user_id'],actor['user_id']);conn.commit()
        finally:cur.close();conn.close()
        response=jsonify(estado='exito',mensaje='Contraseña actualizada. Vuelve a ingresar.');unset_jwt_cookies(response);return response

    @app.post('/usuarios/<int:user_id>/credencial')
    def reset_password(user_id):
        try:new=validate_password(request.get_json().get('password'))
        except ValueError as e:return jsonify(estado='error',mensaje=str(e)),400
        conn=connection();cur=conn.cursor(dictionary=True)
        try:
            cur.execute("SELECT user_id FROM usuario WHERE user_id=%s AND tipo IN ('Trabajadora','Pantalla') FOR UPDATE",(user_id,))
            if not cur.fetchone():return jsonify(estado='error',mensaje='Cuenta no encontrada.'),404
            cur.execute('UPDATE usuario SET password=%s,requiere_cambio_clave=1 WHERE user_id=%s',(generate_password_hash(new),user_id))
            cur.execute('UPDATE sesion_segura SET revocada=1 WHERE user_id=%s',(user_id,))
            audit(cur,'restablecer_clave',g.actor['user_id'],user_id);conn.commit()
        finally:cur.close();conn.close()
        return jsonify(estado='exito',mensaje='Contraseña temporal guardada. La cuenta deberá cambiarla al ingresar.')
