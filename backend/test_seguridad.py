"""Cookies reales y base de pruebas con rollback; no se exportan credenciales."""
import os
import unittest
from unittest.mock import patch
from uuid import uuid4
from werkzeug.security import generate_password_hash
from flask import Flask
from flask_jwt_extended import JWTManager
import app as app_module
from app import app
import test_planificacion as plan_tests
from test_produccion import TransactionView
from seguridad import configure

class SecurityFlow(unittest.TestCase):
    def setUp(self):
        plan_tests.ExtendedFlow.setUp(self)
        self.legacy=app_module.get_db_connection
        app_module.get_db_connection=lambda:TransactionView(self.conn)
        self.password='Clave temporal de prueba 9!'
        self.username='qa-'+uuid4().hex[:12]
        self.cur.execute("INSERT INTO usuario(nombre,username,password,tipo,usuario_ingreso) VALUES (%s,%s,%s,'Trabajadora',%s)",('Cuenta QA',self.username,generate_password_hash(self.password),str(10000000+int(uuid4().hex[:7],16)%89999999)))
        self.account=self.cur.lastrowid
    def tearDown(self):
        app_module.get_db_connection=self.legacy
        plan_tests.ExtendedFlow.tearDown(self)
    def login(self):
        r=self.client.post('/login',json=dict(username=self.username,password=self.password))
        self.assertEqual(r.status_code,200,r.get_json());return r
    def csrf(self):return {'X-CSRF-TOKEN':self.client.get_cookie('textil_csrf').value}
    def test_cookie_session_csrf_and_logout_revoke_replay(self):
        r=self.login();self.assertNotIn('token',r.get_json())
        cookies=r.headers.getlist('Set-Cookie')
        self.assertTrue(any('textil_session=' in c and 'HttpOnly' in c and 'SameSite=Strict' in c for c in cookies))
        old=self.client.get_cookie('textil_session').value
        self.assertEqual(self.client.get('/produccion/sesion').status_code,200)
        self.assertEqual(self.client.post('/auth/logout',json={}).status_code,401)
        self.assertEqual(self.client.post('/auth/logout',json={},headers={**self.csrf(),'Origin':'https://otro.example'}).status_code,403)
        self.assertEqual(self.client.post('/auth/logout',json={},headers=self.csrf()).status_code,200)
        replay=app.test_client();replay.set_cookie('textil_session',old)
        self.assertEqual(replay.get('/produccion/sesion').status_code,401)
    def test_workers_cannot_reach_legacy_administration(self):
        for path in ['/usuarios','/areas','/tipos_prendas','/modelos_prendas','/combinaciones_prendas','/orden_activa_detalle']:
            self.assertEqual(self.client.get(path,headers=self.wh).status_code,403,path)
            self.assertEqual(self.client.post(path,json={},headers=self.wh).status_code,403,path)
    def test_display_role_only_sees_team_totals(self):
        self.cur.execute("UPDATE usuario SET tipo='Pantalla' WHERE user_id=%s",(self.account,))
        self.login()
        result=self.client.get('/produccion/equipo')
        self.assertEqual(result.status_code,200,result.get_json())
        for key in ('trabajadoras','user_id','nombre','rendimiento','registros'):
            self.assertNotIn(key,result.get_json())
            self.assertTrue(all(key not in row for row in result.get_json()['filas']))
        for path in ['/usuarios','/produccion/datos','/produccion/rendimiento','/produccion/despachos','/produccion/planificacion/datos']:
            self.assertEqual(self.client.get(path).status_code,403,path)
    def test_login_has_generic_errors_and_shared_rate_limit(self):
        unknown=self.client.post('/login',json=dict(username='qa-no-existe-'+uuid4().hex[:8],password=self.password))
        bad=self.client.post('/login',json=dict(username=self.username,password='incorrecta'))
        self.assertEqual(unknown.status_code,401);self.assertEqual(unknown.get_json(),bad.get_json())
        for _ in range(9):self.client.post('/login',json=dict(username=self.username,password='incorrecta'))
        self.assertEqual(self.client.post('/login',json=dict(username=self.username,password=self.password)).status_code,429)
    def test_reset_requires_change_and_revokes_all_sessions(self):
        self.login();old=self.client.get_cookie('textil_session').value
        temporary='Nueva temporal de prueba 7!'
        r=self.client.post(f'/usuarios/{self.account}/credencial',json={'password':temporary},headers=self.ah)
        self.assertEqual(r.status_code,200,r.get_json())
        replay=app.test_client();replay.set_cookie('textil_session',old)
        self.assertEqual(replay.get('/produccion/sesion').status_code,401)
        self.password=temporary;r=self.login();self.assertTrue(r.get_json()['requiere_cambio_clave'])
        self.assertEqual(self.client.get('/produccion/datos').status_code,403)
        self.assertEqual(self.client.get('/produccion/sesion').status_code,200)
        r=self.client.post('/auth/password',json={'actual':temporary,'nueva':'Contraseña definitiva para QA 5!'},headers=self.csrf())
        self.assertEqual(r.status_code,200,r.get_json())
        self.password='Contraseña definitiva para QA 5!';self.assertFalse(self.login().get_json()['requiere_cambio_clave'])
    def test_headers_payload_limit_and_input_validation(self):
        r=self.client.get('/')
        self.assertEqual(r.headers['X-Content-Type-Options'],'nosniff')
        self.assertEqual(r.headers['Cache-Control'],'no-store')
        self.assertNotIn('Access-Control-Allow-Origin',r.headers)
        self.assertEqual(self.client.post('/login',json=[]).status_code,400)
        self.assertEqual(self.client.post('/login',json={'username':{},'password':[]}).status_code,401)
        self.assertEqual(self.client.post('/login',json={'x':'x'*(1024*1024)}).status_code,413)

class ProductionConfiguration(unittest.TestCase):
    def test_production_refuses_unsafe_configuration(self):
        with patch.dict(os.environ,{'APP_ENV':'production','JWT_SECRET_KEY':'corta'}):
            target=Flask('security-test')
            with self.assertRaises(RuntimeError):configure(target,JWTManager(target))
    def test_production_has_secure_cookies_and_https_requirement(self):
        env={'APP_ENV':'production','JWT_SECRET_KEY':'X9!'+uuid4().hex*3,'APP_ORIGIN':'https://textil.example','DB_USER':'textil_app','DB_PASSWORD':'solo-qa','ALLOW_DNI_LOGIN':'false','TRUSTED_PROXY_HOPS':'0'}
        with patch.dict(os.environ,env):
            target=Flask('security-test');configure(target,JWTManager(target))
            self.assertTrue(target.config['JWT_COOKIE_SECURE']);self.assertFalse(target.config['ALLOW_DNI_LOGIN'])
            response=target.test_client().post('/auth/logout',json={},base_url='http://textil.example')
            self.assertEqual(response.status_code,426)

if __name__=='__main__':unittest.main()
