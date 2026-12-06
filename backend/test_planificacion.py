"""Reglas de programación, versión de cliente, ponchos y almacenes con rollback."""
import unittest
from unittest.mock import patch
from datetime import date,timedelta
from uuid import uuid4
from flask_jwt_extended import create_access_token
from app import app
import produccion
from test_produccion import TransactionView

class ExtendedFlow(unittest.TestCase):
    def setUp(self):
        self.previous=(app.testing,app.config['JWT_TOKEN_LOCATION'])
        app.testing=True;app.config['JWT_TOKEN_LOCATION']=['headers','cookies']
        self.conn=produccion.connect()
        self.assertEqual(self.conn.database,'taller_textil_rosas_pruebas')
        self.original=produccion.connect
        produccion.connect=lambda:TransactionView(self.conn)
        self.cur=self.conn.cursor(dictionary=True)
        self.cur.execute("SELECT user_id FROM usuario WHERE tipo='Admin' LIMIT 1")
        self.admin_id=self.cur.fetchone()['user_id']
        self.cur.execute("SELECT user_id FROM usuario WHERE tipo='Trabajadora' ORDER BY user_id")
        self.workers=[r['user_id'] for r in self.cur.fetchall()]
        with app.app_context():
            self.ah={'Authorization':'Bearer '+create_access_token(identity=str(self.admin_id))}
            self.wh={'Authorization':'Bearer '+create_access_token(identity=str(self.workers[0]))}
        self.client=app.test_client(); self.day=produccion.today().isoformat()
    def tearDown(self):
        app.testing,app.config['JWT_TOKEN_LOCATION']=self.previous
        produccion.connect=self.original;self.cur.close();self.conn.rollback();self.conn.close()
    def call(self,path,body=None,method='POST',status=200,worker=False):
        # Casos de compatibilidad del modo histórico derivado de tarjetas.
        # La nueva previsión por pedido se prueba aparte sin este origen explícito.
        if path=='planificacion/planes' and body and method=='POST':
            body={**body,'origen':body.get('origen','TARJETAS')}
        if path=='tarjetas' and body and not body.get('tejido_externo'):
            self.cur.execute('SELECT combina_id FROM detalle_orden WHERE detalle_id=%s',(body['detalle_id'],))
            detail=self.cur.fetchone()
            if detail:
                self.cur.execute("SELECT numero,telar_id FROM telar WHERE numero IN ('G-01','C-01')")
                looms={r['numero']:r['telar_id'] for r in self.cur.fetchall()}
                body=dict(body)
                if produccion.is_poncho(self.cur,detail['combina_id']):
                    body.setdefault('telar_a_id',looms['G-01']);body.setdefault('telar_b_id',looms['C-01'])
                else:body.setdefault('telar_id',looms['G-01'])
        response=self.client.open('/produccion/'+path,method=method,json=body,headers=self.wh if worker else self.ah)
        self.assertEqual(response.status_code,status,response.get_json());return response.get_json()
    def combination(self,poncho=False,manta=False):
        kind="t.nombre='Manta'" if manta else "t.nombre='Poncho'" if poncho else "t.nombre NOT IN ('Poncho','Manta')"
        self.cur.execute("SELECT m.modelo_id FROM modelo_prenda m JOIN tipo_prenda t ON m.tipo_id=t.tipo_id WHERE "+kind+" LIMIT 1")
        model=self.cur.fetchone()['modelo_id']
        self.cur.execute('INSERT INTO combinacion_prenda(nombre,modelo_id) VALUES (%s,%s)',('QA-'+uuid4().hex[:8],model));return self.cur.lastrowid
    def order_detail(self,combination,year=2026,quantity=10):
        order=self.call('ordenes',dict(numero_orden='QA-'+uuid4().hex[:8],anio=year))['orden_id']
        self.call('detalles',dict(orden_id=order,combina_id=combination,cantidad=quantity))
        self.cur.execute('SELECT detalle_id FROM detalle_orden WHERE orden_id=%s',(order,));return self.cur.fetchone()['detalle_id']
    def std(self,combination,parte='UNICA'):
        self.call('estandares',dict(combina_id=combination,parte=parte,meta_tejido_diaria=2,dias_remetido=1,unidades_por_lote=10,vigente_desde=self.day,meta_acabado_diaria=5,minutos_acabado_prenda=20))
    def plan_card(self,detail,quantity,loom,second=None):
        body=dict(detalle_id=detail,numero_tarjeta='QA-Y-'+uuid4().hex[:8],unidades=quantity,planta='Planta propia',fecha_urdido=self.day,urdido_completo=True)
        if second is None:body.update(telar_id=loom,numero_blanca='QA-W-'+uuid4().hex[:8])
        else:body.update(telar_a_id=loom,telar_b_id=second,numero_blanca_a='QA-A-'+uuid4().hex[:8],numero_blanca_b='QA-B-'+uuid4().hex[:8])
        return self.call('tarjetas',body)['tarjeta_id']

    def test_order_quantities_update_and_add_atomically_without_changing_cards(self):
        first,second,third=self.combination(),self.combination(),self.combination()
        detail=self.order_detail(first,2099,10)
        self.cur.execute('SELECT orden_id FROM detalle_orden WHERE detalle_id=%s',(detail,));order=self.cur.fetchone()['orden_id']
        self.cur.execute("SELECT telar_id FROM telar WHERE numero='G-01'");loom=self.cur.fetchone()['telar_id']
        card=self.plan_card(detail,3,loom)
        base=f'pedidos/{order}/cantidades'
        body=dict(lineas=[dict(combina_id=first,cantidad=12),dict(combina_id=second,cantidad=5)])
        self.call(base,body)
        self.call(base,body)  # Repetir el guardado actualiza, sin duplicar líneas.
        self.call(base,dict(lineas=[dict(combina_id=third,cantidad=7)]))
        revision=self.call('actualizacion',method='GET')['version']
        self.call(base,dict(lineas=[dict(combina_id=second,cantidad=8),dict(combina_id=first,cantidad=2)]),status=400)
        self.assertEqual(self.call('actualizacion',method='GET')['version'],revision)
        self.cur.execute('SELECT detalle_id,combina_id,cantidad_solicitada FROM detalle_orden WHERE orden_id=%s',(order,))
        rows=self.cur.fetchall();self.assertEqual(len(rows),3)
        self.assertEqual({r['combina_id']:r['cantidad_solicitada'] for r in rows},{first:12,second:5,third:7})
        self.assertEqual(next(r['detalle_id'] for r in rows if r['combina_id']==first),detail)
        self.cur.execute('SELECT detalle_id,total_piezas_tejer FROM tarjeta_produccion WHERE tarjeta_id=%s',(card,))
        saved=self.cur.fetchone();self.assertEqual(saved['detalle_id'],detail);self.assertEqual(saved['total_piezas_tejer'],3)
        self.call(base,dict(lineas=[dict(combina_id=first,cantidad=3)]))
        catalog=self.call('pedidos',method='GET')
        self.assertEqual(set(catalog),{'estado','ordenes','detalles','combinaciones'})
        row=next(r for r in catalog['detalles'] if r['detalle_id']==detail)
        self.assertEqual(int(row['asignadas']),3);self.assertEqual(int(row['cantidad_solicitada']),3)

    def test_order_quantities_validate_lines_and_admin_permissions(self):
        combo=self.combination();detail=self.order_detail(combo,2099,10)
        self.cur.execute('SELECT orden_id FROM detalle_orden WHERE detalle_id=%s',(detail,));order=self.cur.fetchone()['orden_id']
        base=f'pedidos/{order}/cantidades'
        valid=dict(lineas=[dict(combina_id=combo,cantidad=15)])
        self.call('pedidos',method='GET',worker=True,status=403)
        self.call(base,valid,worker=True,status=403)
        self.assertEqual(self.client.get('/produccion/pedidos').status_code,401)
        revision=self.call('actualizacion',method='GET')['version']
        invalid=[None,[],{},[None]]
        invalid += [[dict(combina_id=combo,cantidad=1),dict(combina_id=combo,cantidad=2)]]
        invalid += [[dict(combina_id=combo,cantidad=q)] for q in (0,-1,1.5,'NaN',None)]
        invalid += [[dict(combina_id=i,cantidad=1)] for i in (-1,1.5,None,99999999)]
        invalid += [[dict(combina_id=combo,cantidad=1)]*101]
        for lines in invalid:
            with self.subTest(lines=lines):self.call(base,dict(lineas=lines),status=400)
        self.call('pedidos/99999999/cantidades',valid,status=400)
        self.cur.execute("UPDATE orden_produccion SET estado='Cerrado' WHERE orden_id=%s",(order,))
        self.call(base,valid,status=400)
        self.assertEqual(self.call('actualizacion',method='GET')['version'],revision)
        self.cur.execute('SELECT cantidad_solicitada FROM detalle_orden WHERE detalle_id=%s',(detail,))
        self.assertEqual(self.cur.fetchone()['cantidad_solicitada'],10)

    def test_campaign_can_start_in_december_of_previous_year(self):
        combo=self.combination();detail=self.order_detail(combo,2097,quantity=2);self.std(combo)
        plan=self.call('planificacion/planes',dict(anio=2097,inicio='2096-12-15'))['plan_id']
        base=f'planificacion/planes/{plan}'
        self.cur.execute("SELECT telar_id FROM telar WHERE numero='C-01'");loom=self.cur.fetchone()['telar_id']
        self.call(base+'/asignaciones',dict(telar_id=loom,trabajadora_1=self.workers[0]))
        self.plan_card(detail,2,loom)
        company=self.call(base,method='GET')['empresa']
        self.assertFalse(company['pendientes'])
        self.assertEqual(company['anio'],2097)
        self.assertEqual(company['calendario']['periodos']['mes']['fin'],'2096-12-31')
        woven=next(r for r in company['tareas'] if r['etapa']=='TEJIDO')
        self.assertGreaterEqual(woven['inicio'],'2096-12-15');self.assertLess(woven['fin'],'2097-01-01')
        self.call(base+'/congelar',{})
        self.assertEqual(self.call(base,method='GET')['cliente']['tareas'],company['tareas'])
        self.call('planificacion/planes',dict(anio=2098,inicio='2099-01-01'),status=400)

    def test_sync_revision_changes_only_after_successful_mutation(self):
        initial=int(self.call('actualizacion',method='GET',worker=True)['version'])
        combo=self.combination();self.order_detail(combo,2096)
        after=self.call('actualizacion',method='GET')
        self.assertGreater(int(after['version']),initial)
        self.call('planificacion/planes',dict(anio=9999,inicio=self.day),status=400)
        self.call('planificacion/planes',dict(anio=2096,inicio=self.day),status=403,worker=True)
        self.assertEqual(self.call('actualizacion',method='GET')['version'],after['version'])
        self.assertEqual(self.client.get('/produccion/actualizacion').status_code,401)

    def test_plan_snapshot_priorities_and_double_shift(self):
        first,second=self.combination(),self.combination()
        d1,d2=self.order_detail(first,2090,10),self.order_detail(second,2090,10)
        self.std(first);self.std(second)
        self.cur.execute("SELECT telar_id FROM telar WHERE numero='C-01'");loom=self.cur.fetchone()['telar_id']
        plan=self.call('planificacion/planes',dict(anio=2090,inicio='2090-01-02'))['plan_id'];base=f'planificacion/planes/{plan}'
        c1=self.plan_card(d1,10,loom);c2=self.plan_card(d2,10,loom)
        pending=self.call(base,method='GET')['empresa']
        self.assertEqual(len(pending['lotes']),2)
        self.assertTrue(pending['pendientes'])
        self.assertTrue(all(r['inicio'] is None for r in pending['tareas']))
        self.call(base+'/asignaciones',dict(telar_id=loom,trabajadora_1=self.workers[0]))
        initial=self.call(base,method='GET')['empresa'];self.assertEqual(initial['pendientes'],[])
        woven=[r for r in initial['tareas'] if r['etapa']=='TEJIDO']
        self.assertEqual([r['tarjeta_id'] for r in woven],[c1,c2])
        self.assertLess(woven[0]['fin'],woven[1]['inicio'])
        # Lecturas repetidas no crean ni duplican la cola.
        self.assertEqual(self.call(base,method='GET')['empresa']['tareas'],initial['tareas'])
        self.cur.execute('SELECT COUNT(*) n FROM cola_telar WHERE plan_id=%s',(plan,));self.assertEqual(self.cur.fetchone()['n'],0)
        self.call(base+'/cola',dict(detalle_id=d1,telar_id=loom,cantidad=100),status=400)
        self.call(base+'/congelar',{});frozen=self.call(base,method='GET')['cliente']
        item_id=next(r['item_id'] for r in woven if r['tarjeta_id']==c2)
        self.call(base+f'/cola/{item_id}',dict(cantidad=999),method='PATCH',status=400)
        self.call(base+f'/cola/{item_id}',dict(turnos=2),method='PATCH',status=400)
        self.call(base+f'/cola/{item_id}',dict(direccion='subir'),method='PATCH')
        self.call(base+'/asignaciones',dict(telar_id=loom,trabajadora_1=self.workers[0],trabajadora_2=self.workers[0]),status=400)
        self.call(base+'/asignaciones',dict(telar_id=loom,trabajadora_1=self.workers[0],trabajadora_2=self.workers[1]))
        self.call(base+f'/cola/{item_id}',dict(turnos=2),method='PATCH')
        self.call(base+'/asignaciones',dict(telar_id=loom,trabajadora_1=self.workers[0]),status=400)
        result=self.call(base,method='GET');self.assertEqual(result['cliente'],frozen)
        moved=next(r for r in result['empresa']['tareas'] if r['item_id']==item_id)
        self.assertEqual(moved['prioridad'],1);self.assertEqual(moved['dias'],3)
        self.assertEqual(moved['trabajadora_2'],self.workers[1])
        self.cur.execute('SELECT orden_id FROM detalle_orden WHERE detalle_id=%s',(d1,));order=self.cur.fetchone()['orden_id']
        capacity=self.call(base+f'/capacidad/{order}',method='GET')
        self.assertEqual(capacity['filas'][0]['programadas'],10)
        self.assertEqual(capacity['filas'][0]['anio'],10)
        self.call(base+'/congelar',{},status=400)
        self.call('planificacion/datos',method='GET',worker=True,status=403)
        missing=self.combination();new_detail=self.order_detail(missing,2090,5)
        self.plan_card(new_detail,5,loom)
        self.assertEqual(self.call(base,method='GET')['cliente'],frozen)
        self.assertTrue(self.call(base,method='GET')['empresa']['pendientes'])

    def test_poncho_plan_uses_both_looms_and_counts_complete_garments_once(self):
        combo=self.combination(True);detail=self.order_detail(combo,2091,20);self.std(combo)
        self.cur.execute('UPDATE estandar_combinacion SET meta_tejido_diaria=4,dias_remetido=0,unidades_por_lote=NULL WHERE combina_id=%s',(combo,))
        self.cur.execute("SELECT numero,telar_id FROM telar WHERE numero IN ('C-01','C-02')");looms={r['numero']:r['telar_id'] for r in self.cur.fetchall()}
        other=self.combination();filler=self.order_detail(other,2091,6);self.std(other)
        self.plan_card(filler,6,looms['C-02'])
        card=self.plan_card(detail,20,looms['C-01'],looms['C-02'])
        # También se incluyen las tarjetas creadas antes de crear el año programado.
        plan=self.call('planificacion/planes',dict(anio=2091,inicio='2091-01-02'))['plan_id'];base=f'planificacion/planes/{plan}'
        self.call(base+'/asignaciones',dict(telar_id=looms['C-01'],trabajadora_1=self.workers[0]))
        self.assertTrue(self.call(base,method='GET')['empresa']['pendientes'])
        self.call(base+'/asignaciones',dict(telar_id=looms['C-02'],trabajadora_1=self.workers[1]))
        result=self.call(base,method='GET')['empresa'];self.assertEqual(result['pendientes'],[])
        woven=[r for r in result['tareas'] if r['tarjeta_id']==card and r['etapa']=='TEJIDO']
        self.assertEqual(len(woven),2);self.assertEqual({r['parte'] for r in woven},{'A','B'})
        self.assertEqual({r['telar_id'] for r in woven},set(looms.values()))
        self.assertTrue(all(r['cantidad']==20 and r['cantidad_tejido']==20 and r['dias']==5 for r in woven))
        self.assertEqual(sum(r['cantidad_tejido'] for r in woven),40)
        ends={r['parte']:r['fin'] for r in woven};self.assertLess(ends['A'],ends['B'])
        finished=next(r for r in result['tareas'] if r['tarjeta_id']==card and r['etapa']=='ACABADO')
        self.assertEqual(finished['cantidad'],20);self.assertEqual(finished['dias'],4)
        self.assertGreater(finished['inicio'],max(ends.values()))
        lot=next(r for r in result['lotes'] if r['tarjeta_id']==card)
        self.assertEqual(lot['cantidad'],20);self.assertEqual(lot['fin_tejido'],max(ends.values()))
        self.cur.execute('SELECT orden_id FROM detalle_orden WHERE detalle_id=%s',(detail,));order=self.cur.fetchone()['orden_id']
        capacity=self.call(base+f'/capacidad/{order}',method='GET')['filas'][0]
        self.assertEqual(capacity['programadas'],20);self.assertEqual(capacity['anio'],20)
        self.call(base+'/congelar',{})
        self.assertEqual(self.call(base,method='GET')['cliente']['lotes'],result['lotes'])

    def test_poncho_parts_merge_and_warehouse_classification(self):
        combo=self.combination(True);detail=self.order_detail(combo,quantity=2)
        self.std(combo)
        self.cur.execute("UPDATE estandar_combinacion SET meta_tejido_diaria=4 WHERE combina_id=%s AND parte='UNICA'",(combo,))
        card=self.call('tarjetas',dict(detalle_id=detail,numero_tarjeta='QA-Y-'+uuid4().hex[:6],numero_blanca_a='QA-A-'+uuid4().hex[:6],numero_blanca_b='QA-B-'+uuid4().hex[:6],unidades=2,planta='Propia',fecha_urdido=self.day,urdido_completo=True))['tarjeta_id']
        self.cur.execute('SELECT parte,blanca_id FROM tarjeta_blanca WHERE tarjeta_id=%s',(card,));white={r['parte']:r['blanca_id'] for r in self.cur.fetchall()}
        self.assertEqual(set(white),{'A','B'})
        self.cur.execute('SELECT codigo,proceso_id FROM proceso');ids={r['codigo']:r['proceso_id'] for r in self.cur.fetchall()}
        body=dict(tarjeta_id=card,fecha=self.day,proceso_id=ids['REMETIDO'],cantidad=0,completar=True)
        self.call('registros',body,worker=True)
        woven={**body,'proceso_id':ids['TEJIDO'],'cantidad':2,'blanca_id':white['A']}
        self.call('registros',woven,worker=True)
        self.assertEqual(produccion.woven(self.cur,card),0)
        self.call('registros',{**body,'proceso_id':ids['ACABADO'],'cantidad':2},worker=True,status=400)
        self.call('registros',{**woven,'blanca_id':white['B']},worker=True)
        self.assertEqual(produccion.woven(self.cur,card),2)
        self.cur.execute("SELECT ps.estado FROM tarjeta_proceso ps JOIN proceso p ON ps.proceso_id=p.proceso_id WHERE ps.tarjeta_id=%s AND p.codigo='TEJIDO'",(card,))
        self.assertEqual(self.cur.fetchone()['estado'],'COMPLETO')
        self.call('registros',{**body,'proceso_id':ids['ACABADO'],'cantidad':2},worker=True)
        report=self.call('rendimiento',method='GET')['rendimiento']
        part_rows=[r for r in report if r['proceso']=='TEJIDO' and r['unidad']=='caras']
        self.assertTrue(any(r['parte']=='A+B' and r['cantidad_a']=='2.00' and r['cantidad_b']=='2.00' and r['rendimiento']=='100.00' for r in part_rows))
        self.cur.execute('SELECT registro_id FROM registro_proceso WHERE blanca_id=%s',(white['B'],));record_b=self.cur.fetchone()['registro_id']
        self.call(f'registros/{record_b}',dict(fecha=self.day,cantidad=2,turno=2,motivo='Corregir turno de la captura'),method='PATCH')
        shifts=[r for r in self.call('rendimiento',method='GET')['rendimiento'] if r['proceso']=='TEJIDO' and r['unidad']=='caras']
        self.assertTrue(any(r['turno']==1 and r['rendimiento']=='50.00' for r in shifts))
        self.assertTrue(any(r['turno']==2 and r['rendimiento']=='50.00' for r in shifts))
        payload=dict(numero_parte='QA-'+uuid4().hex[:8],fecha=self.day,lineas=[dict(tarjeta_id=card,A=1,B=1,C=0)])
        self.call('despachos',payload,worker=True)
        self.call('despachos',{**payload,'numero_parte':'QA-'+uuid4().hex[:8]},worker=True,status=400)
        self.cur.execute('SELECT almacen,cantidad FROM detalle_despacho WHERE tarjeta_id=%s',(card,))
        bins={r['almacen']:r['cantidad'] for r in self.cur.fetchall()};self.assertEqual(bins,{'A':1,'B':1})
        self.call('despachos',payload,status=403)

    def test_projection_reports_missing_cards_external_work_and_unassigned_looms(self):
        combo=self.combination();detail=self.order_detail(combo,2094,10);self.std(combo)
        self.cur.execute("SELECT telar_id FROM telar WHERE numero='G-01'");loom=self.cur.fetchone()['telar_id']
        card=self.plan_card(detail,3,loom)
        self.call('tarjetas',dict(detalle_id=detail,numero_tarjeta='QA-EXT-'+uuid4().hex[:8],numero_blanca='QA-W-'+uuid4().hex[:8],unidades=2,planta='Otra planta',tejido_externo=True,fecha_urdido=self.day,urdido_completo=True))
        plan=self.call('planificacion/planes',dict(anio=2094,inicio='2094-01-02'))['plan_id'];base=f'planificacion/planes/{plan}'
        self.call(base+'/asignaciones',dict(telar_id=loom,trabajadora_1=self.workers[0]))
        result=self.call(base,method='GET')['empresa']
        self.assertEqual(len(result['lotes']),1);self.assertEqual(result['lotes'][0]['cantidad'],3)
        self.assertTrue(any('faltan tarjetas para 5' in p for p in result['pendientes']))
        self.assertTrue(any('otra planta' in p for p in result['pendientes']))
        self.call(base+'/congelar',{},status=400)
        self.cur.execute('UPDATE tarjeta_blanca SET telar_id=NULL WHERE tarjeta_id=%s',(card,))
        self.cur.execute('UPDATE tarjeta_produccion SET telar_id=NULL WHERE tarjeta_id=%s',(card,))
        result=self.call(base,method='GET')['empresa']
        row=next(t for t in result['tareas'] if t['tarjeta_id']==card and t['etapa']=='TEJIDO')
        self.assertIsNone(row['telar_id']);self.assertIsNone(row['fin'])
        self.assertTrue(any('telar activo' in p for p in result['pendientes']))

    def test_worker_assignment_can_move_to_the_loom_already_stored_in_card(self):
        combo=self.combination();detail=self.order_detail(combo,2089,10);self.std(combo)
        self.cur.execute("SELECT numero,telar_id FROM telar WHERE numero IN ('C-02','C-04')")
        looms={r['numero']:r['telar_id'] for r in self.cur.fetchall()}
        card=self.plan_card(detail,10,looms['C-04'])
        plan=self.call('planificacion/planes',dict(anio=2089,inicio='2089-01-02'))['plan_id'];base=f'planificacion/planes/{plan}'
        self.call(base+'/asignaciones',dict(telar_id=looms['C-02'],trabajadora_1=self.workers[0]))
        self.call(base+'/asignaciones',dict(telar_id=looms['C-04'],trabajadora_1=self.workers[0]),status=400)
        self.call(base+f"/asignaciones/{looms['C-02']}",method='DELETE',worker=True,status=403)
        self.call(base+f"/asignaciones/{looms['C-02']}",method='DELETE')
        self.call(base+'/asignaciones',dict(telar_id=looms['C-04'],trabajadora_1=self.workers[0]))
        result=self.call(base,method='GET')['empresa'];self.assertFalse(result['pendientes'])
        task=next(r for r in result['tareas'] if r['etapa']=='TEJIDO')
        self.assertEqual(task['tarjeta_id'],card);self.assertEqual(task['cantidad'],10)
        self.assertEqual(task['telar_id'],looms['C-04']);self.assertEqual(task['trabajadora_1'],self.workers[0])
        self.call(base+'/congelar',{});frozen=self.call(base,method='GET')['cliente']
        self.call(base+f"/asignaciones/{looms['C-04']}",method='DELETE')
        result=self.call(base,method='GET')
        self.assertEqual(result['cliente'],frozen);self.assertTrue(result['empresa']['pendientes'])

    def test_poncho_requires_two_distinct_looms_and_preserves_each_face(self):
        combo=self.combination(True);detail=self.order_detail(combo,quantity=6)
        self.cur.execute("SELECT numero,telar_id FROM telar WHERE numero IN ('C-01','C-02','C-03')")
        looms={r['numero']:r['telar_id'] for r in self.cur.fetchall()}
        body=dict(detalle_id=detail,numero_tarjeta='QA-Y-'+uuid4().hex[:6],numero_blanca_a='QA-A-'+uuid4().hex[:6],numero_blanca_b='QA-B-'+uuid4().hex[:6],unidades=3,planta='Propia',fecha_urdido=self.day,urdido_completo=True,telar_a_id=looms['C-01'],telar_b_id=looms['C-02'])
        self.call('tarjetas',{**body,'telar_b_id':None},status=400)
        self.call('tarjetas',{**body,'telar_a_id':None},status=400)
        self.call('tarjetas',{**body,'telar_b_id':looms['C-01']},status=400)
        self.call('tarjetas',{**body,'telar_b_id':9999999},status=400)
        self.call('tarjetas',{**body,'telar_id':looms['C-01']},status=400)
        self.cur.execute('UPDATE telar SET activo=0 WHERE telar_id=%s',(looms['C-02'],))
        self.call('tarjetas',body,status=400)
        self.cur.execute('UPDATE telar SET activo=1 WHERE telar_id=%s',(looms['C-02'],))
        self.call('tarjetas',body,worker=True,status=403)
        self.cur.execute('SELECT COUNT(*) n FROM tarjeta_produccion WHERE detalle_id=%s',(detail,))
        self.assertEqual(self.cur.fetchone()['n'],0)
        card=self.call('tarjetas',body)['tarjeta_id']
        data=self.call('datos',method='GET')
        self.assertIsNone(next(t for t in data['tarjetas'] if t['tarjeta_id']==card)['telar_id'])
        whites={b['parte']:b for b in data['blancas'] if b['tarjeta_id']==card}
        self.assertEqual(whites['A']['telar_id'],looms['C-01']);self.assertEqual(whites['B']['telar_id'],looms['C-02'])
        self.assertEqual(whites['A']['telar_numero'],'C-01');self.assertEqual(whites['B']['telar_numero'],'C-02')
        self.assertEqual(whites['A']['numero'],body['numero_blanca_a']);self.assertEqual(whites['B']['numero'],body['numero_blanca_b'])
        assignment=dict(telar_a_id=looms['C-01'],telar_b_id=looms['C-02'])
        self.call(f'tarjetas/{card}/telar',assignment,method='PATCH',worker=True,status=403)
        self.call(f'tarjetas/{card}/telar',{**assignment,'telar_b_id':looms['C-03']},method='PATCH',status=400)
        # Un lote antiguo no debe duplicar su telar previo automáticamente en ambas caras.
        self.cur.execute('UPDATE tarjeta_blanca SET telar_id=NULL WHERE tarjeta_id=%s',(card,))
        self.cur.execute('UPDATE tarjeta_produccion SET telar_id=%s WHERE tarjeta_id=%s',(looms['C-01'],card))
        self.call(f'tarjetas/{card}/telar',assignment,method='PATCH')
        self.cur.execute('SELECT parte,telar_id FROM tarjeta_blanca WHERE tarjeta_id=%s',(card,))
        self.assertEqual({r['parte']:r['telar_id'] for r in self.cur.fetchall()},{'A':looms['C-01'],'B':looms['C-02']})
        # Otra planta conserva las dos tarjetas, sin utilizar telares locales.
        external={**body,'numero_tarjeta':'QA-Y-'+uuid4().hex[:6],'numero_blanca_a':'QA-A-'+uuid4().hex[:6],'numero_blanca_b':'QA-B-'+uuid4().hex[:6],'tejido_externo':True,'planta':'Otra planta','telar_a_id':'','telar_b_id':''}
        outside=self.call('tarjetas',external)['tarjeta_id']
        self.cur.execute('SELECT COUNT(*) n FROM tarjeta_blanca WHERE tarjeta_id=%s AND telar_id IS NULL',(outside,))
        self.assertEqual(self.cur.fetchone()['n'],2)

    def test_remetido_can_take_two_days_and_then_weaving_starts(self):
        from datetime import timedelta
        first_day=(produccion.today()-timedelta(days=1)).isoformat()
        combo=self.combination();detail=self.order_detail(combo,quantity=3);self.std(combo)
        self.cur.execute('UPDATE estandar_combinacion SET dias_remetido=2 WHERE combina_id=%s',(combo,))
        card=self.call('tarjetas',dict(detalle_id=detail,numero_tarjeta='QA-Y-'+uuid4().hex[:6],numero_blanca='QA-W-'+uuid4().hex[:6],unidades=3,planta='Propia',fecha_urdido=first_day,urdido_completo=True))['tarjeta_id']
        self.cur.execute('SELECT codigo,proceso_id FROM proceso');ids={r['codigo']:r['proceso_id'] for r in self.cur.fetchall()}
        rem=dict(tarjeta_id=card,fecha=first_day,proceso_id=ids['REMETIDO'],cantidad=0,completar=False)
        with patch('produccion.today',return_value=date.fromisoformat(first_day)):
            self.call('registros',rem,worker=True)
            self.call('registros',rem,worker=True,status=400)
        self.cur.execute('SELECT blanca_id FROM tarjeta_blanca WHERE tarjeta_id=%s',(card,));white=self.cur.fetchone()['blanca_id']
        woven={**rem,'blanca_id':white,'proceso_id':ids['TEJIDO'],'cantidad':'1.5'}
        self.call('registros',woven,worker=True,status=400)
        self.call('registros',{**rem,'fecha':self.day,'completar':True},worker=True)
        self.call('registros',woven,worker=True,status=400)
        self.call('registros',{**woven,'fecha':self.day},worker=True)
        data=self.call('datos',method='GET')
        saved=next(t for t in data['tarjetas'] if t['tarjeta_id']==card)
        self.assertEqual(saved['remetido']['dias'],2)
        self.assertEqual(saved['remetido']['jornadas'],2)
        self.assertEqual(saved['remetido']['dias_estandar'],'2.00')
        team=self.call('equipo?anio=2026',method='GET',worker=True)
        row=next(r for r in team['filas'] if r['detalle_id']==detail)
        self.assertEqual(row['completas'],'1.50');self.assertEqual(row['faltantes'],'1.50')

    def test_worker_today_limits_and_full_finishing_before_dispatch(self):
        combo=self.combination();detail=self.order_detail(combo,quantity=3);self.std(combo)
        yesterday=(produccion.today()-timedelta(days=1)).isoformat()
        card=self.call('tarjetas',dict(detalle_id=detail,numero_tarjeta='QA-Y-'+uuid4().hex[:6],numero_blanca='QA-W-'+uuid4().hex[:6],unidades=3,planta='Propia',fecha_urdido=yesterday,urdido_completo=True))['tarjeta_id']
        self.cur.execute('SELECT codigo,proceso_id FROM proceso');ids={r['codigo']:r['proceso_id'] for r in self.cur.fetchall()}
        self.cur.execute('SELECT blanca_id FROM tarjeta_blanca WHERE tarjeta_id=%s',(card,));white=self.cur.fetchone()['blanca_id']
        rem=dict(tarjeta_id=card,fecha=self.day,proceso_id=ids['REMETIDO'],cantidad=0,completar=True)
        self.call('registros',{**rem,'fecha':yesterday},worker=True,status=400)
        self.call('registros',{**rem,'fecha':(produccion.today()+timedelta(days=1)).isoformat()},worker=True,status=400)
        self.call('registros',rem,worker=True)
        weave={**rem,'proceso_id':ids['TEJIDO'],'blanca_id':white,'cantidad':'1.5'}
        self.call('registros',weave,worker=True)
        self.call('registros',{**weave,'cantidad':'1.51'},worker=True,status=400)
        self.call('registros',weave,worker=True)
        self.call('registros',{**weave,'cantidad':'.5'},worker=True,status=400)
        finish={**rem,'proceso_id':ids['ACABADO'],'cantidad':2}
        self.call('registros',finish,worker=True)
        dispatch=dict(numero_parte='QA-'+uuid4().hex[:8],fecha=self.day,lineas=[dict(tarjeta_id=card,A=1,B=0,C=0)])
        # Ni selector ni API admiten un lote con acabado parcial.
        self.assertNotIn(card,[t['tarjeta_id'] for t in self.call('despachos',method='GET',worker=True)['tarjetas_disponibles']])
        self.call('despachos',dispatch,worker=True,status=400)
        self.call('registros',{**finish,'cantidad':2},worker=True,status=400)
        self.call('registros',{**finish,'cantidad':1},worker=True)
        choices=self.call('despachos',method='GET',worker=True)['tarjetas_disponibles']
        self.assertEqual(next(t for t in choices if t['tarjeta_id']==card)['disponibles'],'3.00')
        self.call('registros',{**finish,'cantidad':'.5'},worker=True,status=400)
        self.call('despachos',{**dispatch,'fecha':yesterday},worker=True,status=400)
        self.call('despachos',dispatch,worker=True)
        choices=self.call('despachos',method='GET',worker=True)['tarjetas_disponibles']
        self.assertEqual(next(t for t in choices if t['tarjeta_id']==card)['disponibles'],'2.00')
        self.cur.execute('''SELECT r.registro_id FROM registro_proceso r JOIN tarjeta_proceso ps ON r.tarjeta_proceso_id=ps.tarjeta_proceso_id
            WHERE ps.tarjeta_id=%s AND ps.proceso_id=%s AND r.cantidad_procesada=1''',(card,ids['ACABADO']))
        finished_record=self.cur.fetchone()['registro_id']
        self.call(f'registros/{finished_record}',dict(fecha=self.day,cantidad='.5',motivo='Corrección incompatible con despacho'),method='PATCH',status=400)
        self.call('despachos',{**dispatch,'numero_parte':'QA-'+uuid4().hex[:8],'lineas':[dict(tarjeta_id=card,A=1,B=1,C=1)]},worker=True,status=400)
        self.call('despachos',{**dispatch,'numero_parte':'QA-'+uuid4().hex[:8],'lineas':[dict(tarjeta_id=card,A=1,B=1,C=0)]},worker=True)
        self.assertNotIn(card,[t['tarjeta_id'] for t in self.call('despachos',method='GET',worker=True)['tarjetas_disponibles']])
        # El administrador conserva la corrección de fechas con motivo.
        self.cur.execute('SELECT r.registro_id FROM registro_proceso r JOIN tarjeta_proceso ps ON r.tarjeta_proceso_id=ps.tarjeta_proceso_id WHERE ps.tarjeta_id=%s AND ps.proceso_id=%s',(card,ids['REMETIDO']))
        rem_record=self.cur.fetchone()['registro_id']
        self.call(f'registros/{rem_record}',dict(fecha=yesterday,cantidad=0,completar=True,motivo='Fecha real de preparación'),method='PATCH')

    def test_card_loom_is_required_compatible_and_persisted(self):
        combo=self.combination(manta=True);detail=self.order_detail(combo,quantity=6)
        self.cur.execute("SELECT telar_id,tamano FROM telar WHERE numero IN ('G-01','C-01')")
        looms={r['tamano']:r['telar_id'] for r in self.cur.fetchall()}
        body=dict(detalle_id=detail,numero_tarjeta='QA-Y-'+uuid4().hex[:6],numero_blanca='QA-W-'+uuid4().hex[:6],unidades=3,planta='Propia',fecha_urdido=self.day,urdido_completo=True)
        self.call('tarjetas',{**body,'telar_id':None},status=400)
        self.call('tarjetas',{**body,'telar_id':looms['CHICO']},status=400)
        self.call('tarjetas',{**body,'telar_id':looms['GRANDE']},worker=True,status=403)
        card=self.call('tarjetas',{**body,'telar_id':looms['GRANDE']})['tarjeta_id']
        data=self.call('datos',method='GET')
        saved=next(t for t in data['tarjetas'] if t['tarjeta_id']==card)
        self.assertEqual(saved['telar_id'],looms['GRANDE']);self.assertEqual(saved['telar_numero'],'G-01')
        self.assertEqual(data['fecha_actual'],self.day)
        self.call(f"planificacion/telares/{looms['GRANDE']}",dict(tamano='CHICO'),method='PATCH',status=400)
        # Los lotes anteriores no se asignan automáticamente.
        self.cur.execute('UPDATE tarjeta_produccion SET telar_id=NULL WHERE tarjeta_id=%s',(card,))
        self.call(f'tarjetas/{card}/telar',dict(telar_id=looms['GRANDE']),method='PATCH',worker=True,status=403)
        self.call(f'tarjetas/{card}/telar',dict(telar_id=looms['CHICO']),method='PATCH',status=400)
        self.call(f'tarjetas/{card}/telar',dict(telar_id=looms['GRANDE']),method='PATCH')
        # La planta externa se registra explícitamente y no toma un telar local.
        external={**body,'numero_tarjeta':'QA-Y-'+uuid4().hex[:6],'numero_blanca':'QA-W-'+uuid4().hex[:6],'tejido_externo':True,'planta':'Planta externa de ensayo'}
        self.call('tarjetas',{**external,'telar_id':looms['GRANDE']},status=400)
        outside=self.call('tarjetas',external)['tarjeta_id']
        self.cur.execute('SELECT telar_id,tejido_externo FROM tarjeta_produccion WHERE tarjeta_id=%s',(outside,))
        self.assertEqual(self.cur.fetchone(),dict(telar_id=None,tejido_externo=1))

    def test_loom_can_be_named_later_without_changing_assignments(self):
        self.call('planificacion/telares',dict(numero='QA-'+uuid4().hex[:8],tamano='CHICO'))
        self.cur.execute('SELECT MAX(telar_id) id FROM telar');loom=self.cur.fetchone()['id']
        self.call(f'planificacion/telares/{loom}',dict(nombre='Telar del fondo'),method='PATCH')
        self.call(f'planificacion/telares/{loom}',dict(nombre='Otro'),method='PATCH',worker=True,status=403)
        looms=self.call('planificacion/datos',method='GET')['telares']
        self.assertEqual(next(t for t in looms if t['telar_id']==loom)['nombre'],'Telar del fondo')

    def test_loom_size_is_validated_and_preserves_assignments_and_client_snapshot(self):
        self.call('planificacion/telares',dict(numero='QA-'+uuid4().hex[:8]),status=400)
        self.call('planificacion/telares',dict(numero='QA-'+uuid4().hex[:8],tamano='MEDIANO'),status=400)
        code='QA-'+uuid4().hex[:8]
        self.call('planificacion/telares',dict(numero=code,tamano='GRANDE'))
        self.cur.execute('SELECT telar_id FROM telar WHERE numero=%s',(code,));loom=self.cur.fetchone()['telar_id']
        combo=self.combination();detail=self.order_detail(combo,2092,10);self.std(combo)
        plan=self.call('planificacion/planes',dict(anio=2092,inicio='2092-01-02'))['plan_id']
        base=f'planificacion/planes/{plan}'
        self.call(base+'/asignaciones',dict(telar_id=loom,trabajadora_1=self.workers[0]))
        self.plan_card(detail,10,loom)
        self.call(base+'/congelar',{})
        original=self.call(base,method='GET')
        woven=next(t for t in original['empresa']['tareas'] if t['etapa']=='TEJIDO')
        self.assertEqual(woven['tamano_telar'],'GRANDE');self.assertIn('Grande',woven['telar'])
        self.call(f'planificacion/telares/{loom}',dict(tamano='MEDIANO'),method='PATCH',status=400)
        self.call(f'planificacion/telares/{loom}',dict(tamano='CHICO'),method='PATCH',worker=True,status=403)
        self.call(f'planificacion/telares/{loom}',dict(tamano='CHICO',nombre='Nombre actualizado'),method='PATCH')
        updated=self.call(base,method='GET')
        self.assertEqual(updated['cliente'],original['cliente'])
        current=next(t for t in updated['empresa']['tareas'] if t['etapa']=='TEJIDO')
        self.assertEqual(current['tamano_telar'],'CHICO')
        self.assertEqual(current['trabajadora_1'],self.workers[0])
        self.assertEqual(current['dias'],woven['dias'])
        self.assertEqual(current['telar_id'],loom)

    def test_annual_loom_workers_are_independent_between_years(self):
        self.call('planificacion/telares',dict(numero='QA-'+uuid4().hex[:8],tamano='CHICO'))
        self.cur.execute('SELECT MAX(telar_id) id FROM telar');first_loom=self.cur.fetchone()['id']
        self.call('planificacion/telares',dict(numero='QA-'+uuid4().hex[:8],tamano='GRANDE'))
        self.cur.execute('SELECT MAX(telar_id) id FROM telar');second_loom=self.cur.fetchone()['id']
        first=self.call('planificacion/planes',dict(anio=2093,inicio='2093-01-02'))['plan_id']
        second=self.call('planificacion/planes',dict(anio=2094,inicio='2094-01-02'))['plan_id']
        self.call(f'planificacion/planes/{first}/asignaciones',dict(telar_id=first_loom,trabajadora_1=self.workers[0]))
        self.call(f'planificacion/planes/{second}/asignaciones',dict(telar_id=second_loom,trabajadora_1=self.workers[0],trabajadora_2=self.workers[1]))
        assignments=self.call('planificacion/datos',method='GET')['asignaciones']
        self.assertEqual([(a['telar_id'],a['turno'],a['user_id']) for a in assignments if a['plan_id']==first],[(first_loom,1,self.workers[0])])
        self.assertEqual({(a['telar_id'],a['turno'],a['user_id']) for a in assignments if a['plan_id']==second},{(second_loom,1,self.workers[0]),(second_loom,2,self.workers[1])})
        self.call(f'planificacion/planes/{second}/asignaciones',dict(telar_id=second_loom,trabajadora_1=self.workers[0]))
        assignments=self.call('planificacion/datos',method='GET')['asignaciones']
        self.assertEqual(len([a for a in assignments if a['plan_id']==first]),1)
        self.assertEqual(len([a for a in assignments if a['plan_id']==second]),1)

    def test_blankets_require_a_large_loom_and_other_garments_keep_both_sizes(self):
        blanket,other=self.combination(manta=True),self.combination()
        detail=self.order_detail(blanket,2095,10);normal_detail=self.order_detail(other,2095,10)
        self.std(blanket);self.std(other)
        self.cur.execute("SELECT numero,telar_id FROM telar WHERE numero IN ('C-01','G-01')")
        ids={r['numero']:r['telar_id'] for r in self.cur.fetchall()}
        plan=self.call('planificacion/planes',dict(anio=2095,inicio='2095-01-02'))['plan_id'];base=f'planificacion/planes/{plan}'
        self.call(base+'/asignaciones',dict(telar_id=ids['C-01'],trabajadora_1=self.workers[0]))
        self.call(base+'/asignaciones',dict(telar_id=ids['G-01'],trabajadora_1=self.workers[1]))
        card=self.plan_card(detail,10,ids['G-01'])
        for loom in ids.values():self.plan_card(normal_detail,5,loom)
        self.assertFalse(self.call(base,method='GET')['empresa']['pendientes'])
        self.call(f"planificacion/telares/{ids['G-01']}",dict(tamano='CHICO'),method='PATCH',status=400)
        # Datos anteriores incompatibles tampoco deben generar fechas prometidas.
        self.cur.execute('UPDATE tarjeta_blanca SET telar_id=%s WHERE tarjeta_id=%s',(ids['C-01'],card))
        result=self.call(base,method='GET')['empresa']
        self.assertTrue(any('telar grande' in p for p in result['pendientes']))
        row=next(r for r in result['tareas'] if r['tarjeta_id']==card and r['etapa']=='TEJIDO')
        self.assertIsNone(row['inicio']);self.assertIsNone(row['fin'])

if __name__=='__main__':unittest.main()
