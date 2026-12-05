"""Integración MariaDB con rollback total de los datos de prueba."""
import unittest
from decimal import Decimal
from uuid import uuid4
from flask_jwt_extended import create_access_token
from app import app
import app as app_module
import produccion


class TransactionView:
    def __init__(self, conn):
        self.conn = conn
        with conn.cursor() as c: c.execute('SAVEPOINT request_test')
    def cursor(self, **kwargs): return self.conn.cursor(**kwargs)
    def __getattr__(self, name): return getattr(self.conn, name)
    def commit(self):
        with self.conn.cursor() as c: c.execute('RELEASE SAVEPOINT request_test')
    def rollback(self):
        with self.conn.cursor() as c: c.execute('ROLLBACK TO SAVEPOINT request_test')
    def close(self): pass


class ProductionFlow(unittest.TestCase):
    def setUp(self):
        self.previous=(app.testing,app.config['JWT_TOKEN_LOCATION'])
        app.testing=True;app.config['JWT_TOKEN_LOCATION']=['headers','cookies']
    def tearDown(self):
        app.testing,app.config['JWT_TOKEN_LOCATION']=self.previous
    def test_flujo_y_reglas(self):
        conn = produccion.connect()
        self.assertEqual(conn.database, 'taller_textil_rosas_pruebas')
        original = produccion.connect
        original_legacy = app_module.get_db_connection
        try:
            cur = conn.cursor(dictionary=True)
            cur.execute("SELECT user_id FROM usuario WHERE tipo='Admin' LIMIT 1")
            admin = cur.fetchone()['user_id']
            cur.execute("SELECT user_id FROM usuario WHERE tipo='Trabajadora' LIMIT 1")
            worker = cur.fetchone()['user_id']
            with app.app_context():
                ah = {'Authorization': 'Bearer '+create_access_token(identity=str(admin))}
                wh = {'Authorization': 'Bearer '+create_access_token(identity=str(worker))}
            produccion.connect = lambda: TransactionView(conn)
            app_module.get_db_connection = lambda: TransactionView(conn)
            client = app.test_client()
            def post(path, body, expected=200, headers=ah):
                response = client.post('/produccion/'+path, json=body, headers=headers)
                self.assertEqual(response.status_code, expected, response.get_json())
                return response.get_json()
            cur.execute('SELECT modelo_id FROM modelo_prenda LIMIT 1')
            model = cur.fetchone()['modelo_id']
            cur.execute('INSERT INTO combinacion_prenda(nombre,modelo_id) VALUES (%s,%s)', ('TEST-'+uuid4().hex[:8], model))
            combina = cur.lastrowid
            cur.execute('SELECT orden_id FROM orden_produccion LIMIT 1')
            order = cur.fetchone()['orden_id']
            post('detalles', dict(orden_id=order, combina_id=combina, cantidad=10))
            cur.execute('SELECT detalle_id FROM detalle_orden WHERE combina_id=%s', (combina,))
            detail = cur.fetchone()['detalle_id']
            day = produccion.today().isoformat()
            std = dict(combina_id=combina, meta_tejido_diaria='2', meta_acabado_diaria=5, dias_remetido='.5', unidades_por_lote=3, vigente_desde=day)
            post('estandares', std)
            post('estandares', std, 403, wh)
            post('estandares', {**std, 'meta_tejido_diaria': 'NaN'}, 400)
            cur.execute("SELECT telar_id FROM telar WHERE numero='G-01'")
            loom=cur.fetchone()['telar_id']
            body = dict(detalle_id=detail, numero_tarjeta='TEST-'+uuid4().hex[:8], numero_blanca='BL-'+uuid4().hex[:8], unidades=3, planta='Planta propia', telar_id=loom,fecha_urdido=day, urdido_completo=True)
            post('tarjetas', {**body, 'urdido_completo': False}, 400)
            card = post('tarjetas', body)['tarjeta_id']
            post('tarjetas', body, 409)
            post('tarjetas', {**body, 'numero_tarjeta': 'TEST-'+uuid4().hex[:8], 'numero_blanca':'BL-'+uuid4().hex[:8]})
            post('tarjetas', {**body, 'numero_tarjeta': 'TEST-'+uuid4().hex[:8], 'unidades': 8}, 400)
            legacy = client.post('/orden_activa_detalle', json={'orden_id': order, 'metas': [{'combinacion_id': combina, 'cantidad': 12}]}, headers=ah)
            self.assertEqual(legacy.status_code, 200, legacy.get_json())
            cur.execute('SELECT cantidad_solicitada FROM detalle_orden WHERE detalle_id=%s', (detail,))
            self.assertEqual(cur.fetchone()['cantidad_solicitada'], 12)
            self.assertEqual(client.get('/orden_activa_detalle', headers=ah).status_code, 200)
            cur.execute('SELECT codigo,proceso_id FROM proceso')
            ids = {r['codigo']: r['proceso_id'] for r in cur.fetchall()}
            cur.execute('SELECT blanca_id FROM tarjeta_blanca WHERE tarjeta_id=%s',(card,))
            white=cur.fetchone()['blanca_id']
            record = dict(tarjeta_id=card, blanca_id=white, fecha=day, proceso_id=ids['TEJIDO'], cantidad='1.5')
            post('registros', record, 403, ah)
            post('registros', record, 400, wh)
            post('registros', {**record, 'proceso_id': ids['REMETIDO'], 'cantidad': 0, 'completar': True}, headers=wh)
            post('registros', record, headers=wh)
            cur.execute('SELECT cantidad_procesada,meta_diaria_aplicada FROM registro_proceso r JOIN tarjeta_proceso p ON r.tarjeta_proceso_id=p.tarjeta_proceso_id WHERE p.tarjeta_id=%s AND p.proceso_id=%s', (card, ids['TEJIDO']))
            saved = cur.fetchone()
            self.assertEqual(saved['cantidad_procesada'], Decimal('1.50'))
            self.assertEqual(saved['meta_diaria_aplicada'], Decimal('2.00'))
            cur.execute('SELECT r.registro_id,r.tiempo_minutos FROM registro_proceso r JOIN tarjeta_proceso ps ON r.tarjeta_proceso_id=ps.tarjeta_proceso_id WHERE ps.tarjeta_id=%s AND ps.proceso_id=%s', (card, ids['TEJIDO']))
            saved_record = cur.fetchone()
            self.assertIsNone(saved_record['tiempo_minutos'])
            correction_url='/produccion/registros/'+str(saved_record['registro_id'])
            change=dict(fecha=day,cantidad=2,observaciones='Cantidad corregida',motivo='Error al ingresar prendas')
            self.assertEqual(client.patch(correction_url,json=change,headers=wh).status_code,403)
            self.assertEqual(client.patch(correction_url,json={**change,'motivo':''},headers=ah).status_code,400)
            response=client.patch(correction_url,json=change,headers=ah)
            self.assertEqual(response.status_code,200,response.get_json())
            self.assertEqual(client.patch(correction_url,json={**change,'cantidad':4},headers=ah).status_code,400)
            cur.execute('SELECT COUNT(*) n FROM correccion_registro WHERE registro_id=%s',(saved_record['registro_id'],))
            self.assertEqual(cur.fetchone()['n'],1)
            post('registros', {**record, 'cantidad': '2'}, 400, wh)
            response = client.patch('/produccion/procesos/'+str(ids['LAVADO']), json={'requiere_lote_completo': True}, headers=ah)
            self.assertEqual(response.status_code, 200)
            post('registros', {**record, 'proceso_id': ids['LAVADO'], 'cantidad': 1}, 400, wh)
            post('registros', {**record, 'proceso_id': ids['ACABADO'], 'cantidad': 3}, 400, wh)
            # El acabado parcial es válido: no espera el rollo completo ni exige etapas.
            post('registros', {**record, 'proceso_id': ids['ACABADO'], 'cantidad': 1, 'procesos_realizados':[ids['LAVADO']]}, headers=wh)
            post('registros', {**record,'cantidad':1}, headers=wh)
            post('registros', {**record, 'proceso_id': ids['ACABADO'], 'cantidad': 2}, headers=wh)
            self.assertEqual(client.patch(correction_url,json={**change,'cantidad':1},headers=ah).status_code,400)
            metrics = client.get('/produccion/rendimiento', headers=ah).get_json()['rendimiento']
            self.assertTrue(any(r['rendimiento'] == '150.00' for r in metrics))
            self.assertTrue(any(r['proceso']=='ACABADO' and r['meta']=='5.00' and r['rendimiento']=='60.00' for r in metrics))
            rows=client.get('/produccion/datos',headers=ah).get_json()['registros']
            self.assertTrue(any(r['procesos_realizados'] and 'Lavado' in r['procesos_realizados'] for r in rows))
            self.assertEqual(client.get('/produccion/rendimiento',headers=wh).status_code,403)
            self.assertEqual(client.get('/produccion/panel',headers=ah).status_code,200)
            self.assertEqual(client.get('/produccion/panel',headers=wh).status_code,403)
            self.assertEqual(client.get('/dashboard',headers=wh).status_code,403)
            self.assertEqual(client.post('/registro_produccion',json={},headers=ah).status_code,403)
            self.assertEqual(client.get('/produccion/sesion',headers=ah).get_json()['rol'],'Admin')
            self.assertEqual(client.get('/produccion/datos', headers=ah).status_code, 200)
            self.assertEqual(client.get('/produccion/datos').status_code, 401)
            cur.close()
        finally:
            produccion.connect = original
            app_module.get_db_connection = original_legacy
            conn.rollback()
            conn.close()


if __name__ == '__main__': unittest.main()
