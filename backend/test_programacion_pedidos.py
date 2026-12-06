"""Previsión sin tarjetas, sincronización, recursos e hitos por combinación."""
import calendar
from datetime import date
from math import ceil
import unittest
from uuid import uuid4
import test_planificacion as fixtures
from calendario_peru import working


class OrderForecast(unittest.TestCase):
    setUp=fixtures.ExtendedFlow.setUp
    tearDown=fixtures.ExtendedFlow.tearDown
    call=fixtures.ExtendedFlow.call
    combination=fixtures.ExtendedFlow.combination
    order_detail=fixtures.ExtendedFlow.order_detail
    std=fixtures.ExtendedFlow.std
    plan_card=fixtures.ExtendedFlow.plan_card

    def setup_plan(self,quantity=50):
        poncho,manta=self.combination(True),self.combination(manta=True)
        first,second=self.order_detail(poncho,2087,quantity),self.order_detail(manta,2087,quantity)
        for combo in (poncho,manta):self.std(combo)
        self.cur.execute('UPDATE estandar_combinacion SET meta_tejido_diaria=4,unidades_por_lote=10,meta_acabado_diaria=5 WHERE combina_id=%s',(poncho,))
        self.cur.execute('UPDATE estandar_combinacion SET meta_tejido_diaria=5,unidades_por_lote=10,meta_acabado_diaria=5 WHERE combina_id=%s',(manta,))
        plan=self.call('planificacion/planes',dict(anio=2087,inicio='2087-01-02',origen='PEDIDOS'))['plan_id']
        base=f'planificacion/planes/{plan}'
        self.cur.execute("SELECT numero,telar_id FROM telar WHERE numero IN ('C-01','C-02','G-01')")
        looms={r['numero']:r['telar_id'] for r in self.cur.fetchall()}
        self.cur.execute("INSERT INTO usuario(nombre,username,password,tipo,usuario_ingreso) VALUES ('QA capacidad extra',%s,'sin-login','Trabajadora',%s)",('qa_'+uuid4().hex[:10],str(98000000+int(uuid4().hex[:5],16)%1000000)))
        worker=self.cur.lastrowid
        for number,user in zip(('C-01','C-02','G-01'),[*self.workers[:2],worker]):
            self.call(base+'/asignaciones',dict(telar_id=looms[number],trabajadora_1=user))
        return base,(first,second),looms

    def test_forecast_from_demand_without_cards_has_parallel_faces_and_common_milestones(self):
        base,details,_=self.setup_plan()
        self.call(base+'/configuracion',dict(trabajadoras_acabado=2,dias_despacho=1),method='PATCH')
        before=self.call('actualizacion',method='GET')['version']
        result=self.call(base,method='GET')
        self.assertTrue(result['cliente_borrador'])
        forecast=result['cliente'];self.assertEqual(forecast['pendientes'],[])
        self.assertEqual(self.call('actualizacion',method='GET')['version'],before)
        self.cur.execute('SELECT COUNT(*) n FROM tanda_programada WHERE plan_id=%s',(forecast['plan_id'],))
        self.assertEqual(self.cur.fetchone()['n'],0)  # Consultar no escribe propuestas.
        self.assertEqual(sum(l['cantidad'] for l in forecast['lotes'] if l['detalle_id']==details[0]),50)
        self.assertEqual(sum(l['cantidad'] for l in forecast['lotes'] if l['detalle_id']==details[1]),50)
        for lot in forecast['lotes']:
            rows=[r for r in forecast['tareas'] if r['tanda_id']==lot['tanda_id'] and r['etapa']=='TEJIDO']
            if lot['poncho']:
                self.assertEqual(len(rows),2);self.assertEqual({r['parte'] for r in rows},{'A','B'})
                self.assertNotEqual(rows[0]['telar_id'],rows[1]['telar_id'])
                self.assertEqual(rows[0]['inicio'],rows[1]['inicio'])
                self.assertTrue(all(r['cantidad']==10 for r in rows))
            else:self.assertTrue(all(r['telar']=='G-01' for r in rows))
            self.assertGreater(lot['fin_acabado'],lot['fin_tejido'])
            self.assertGreater(lot['despacho_previsto'],lot['fin_acabado'])
        for resource in {r['telar'] for r in forecast['tareas'] if r['etapa']=='TEJIDO'}:
            rows=sorted((r for r in forecast['tareas'] if r['etapa']=='TEJIDO' and r['telar']==resource),key=lambda r:r['inicio'])
            self.assertTrue(all(a['fin']<b['inicio'] for a,b in zip(rows,rows[1:])))
        for worker in {r['trabajadora_1_nombre'] for r in forecast['tareas'] if r['etapa']=='ACABADO'}:
            rows=sorted((r for r in forecast['tareas'] if r['etapa']=='ACABADO' and r['trabajadora_1_nombre']==worker),key=lambda r:r['inicio'])
            self.assertTrue(all(a['fin']<b['inicio'] for a,b in zip(rows,rows[1:])))
        for row in forecast['tareas']:
            self.assertTrue(working(date.fromisoformat(row['inicio'])))
            self.assertTrue(working(date.fromisoformat(row['fin'])))
        for milestone in forecast['hitos']:
            self.assertIsNotNone(milestone['fecha'])
            self.assertEqual(len(milestone['combinaciones']),2)
            crossing=[]
            for detail in details:
                count=0
                for lot in sorted((l for l in forecast['lotes'] if l['detalle_id']==detail),key=lambda l:l['despacho_previsto']):
                    count+=lot['cantidad']
                    if count>=ceil(50*milestone['porcentaje']/100):crossing.append(lot['despacho_previsto']);break
            self.assertEqual(milestone['fecha'],max(crossing))
            self.assertTrue(all(r['previstas']>=r['objetivo'] for r in milestone['combinaciones']))
        for period in forecast['quincenas']:
            day=date.fromisoformat(period['fecha'])
            self.assertIn(day.day,(15,calendar.monthrange(day.year,day.month)[1]))
            self.assertEqual(period['porcentaje_comun'],min(r['porcentaje'] for r in period['combinaciones']))
        self.cur.execute('SELECT COUNT(*) n FROM tarjeta_produccion WHERE detalle_id IN (%s,%s)',details)
        self.assertEqual(self.cur.fetchone()['n'],0)

    def test_fixed_copy_is_independent_of_internal_moves_and_capacity(self):
        base,_,looms=self.setup_plan()
        preview=self.call(base,method='GET')
        self.assertTrue(preview['cliente']['acabado_sin_confirmar'])
        self.assertTrue(preview['cliente']['hitos'][0]['fecha'])
        self.call(base+'/congelar',{},status=400)
        self.call(base+'/configuracion',dict(trabajadoras_acabado=2),method='PATCH')
        self.call(base+'/generar',{})
        initial=self.call(base,method='GET')
        self.call(base+'/generar',{})
        self.assertEqual(self.call(base,method='GET')['empresa']['tareas'],initial['empresa']['tareas'])
        first=next(r for r in initial['empresa']['tareas'] if r['etapa']=='TEJIDO' and r['parte']=='A')
        same=next(r for r in initial['empresa']['tareas'] if r['tanda_id']==first['tanda_id'] and r['parte']=='B')
        self.call(base+f"/cola/{first['item_id']}",dict(telar_id=same['telar_id']),method='PATCH',status=400)
        other=next(l for l in looms.values() if l not in (first['telar_id'],same['telar_id']))
        self.call(base+f"/cola/{first['item_id']}",dict(telar_id=other),method='PATCH')
        draft=self.call(base,method='GET')
        self.assertEqual(draft['cliente']['tareas'],initial['cliente']['tareas'])
        self.assertNotEqual(draft['empresa']['tareas'],initial['empresa']['tareas'])
        self.call(base+'/congelar',{})
        fixed=self.call(base,method='GET')['cliente']
        self.call(base+'/configuracion',dict(trabajadoras_acabado=3),method='PATCH')
        self.assertEqual(self.call(base,method='GET')['cliente'],fixed)
        self.call(base+'/congelar',{},status=400)

    def test_missing_standards_and_permissions_do_not_invent_dates(self):
        base,details,_=self.setup_plan(quantity=23)
        self.call(base+'/configuracion',dict(trabajadoras_acabado=0),method='PATCH',status=400)
        self.call(base+'/generar',{},worker=True,status=403)
        self.call(base+'/configuracion',dict(trabajadoras_acabado=2),method='PATCH',worker=True,status=403)
        self.cur.execute('UPDATE estandar_combinacion SET unidades_por_lote=NULL WHERE combina_id=(SELECT combina_id FROM detalle_orden WHERE detalle_id=%s)',(details[0],))
        result=self.call(base,method='GET')['cliente']
        self.assertTrue(any('prendas por lote' in p for p in result['pendientes']))
        self.assertTrue(all(h['fecha'] is None for h in result['hitos']))
        self.assertEqual(sum(l['cantidad'] for l in result['lotes'] if l['detalle_id']==details[1]),23)
        self.call(base+'/congelar',{},status=400)

    def test_real_cards_do_not_change_forecast_demand_or_batch_sizes(self):
        base,details,looms=self.setup_plan(quantity=23)
        self.call(base+'/configuracion',dict(trabajadoras_acabado=2),method='PATCH')
        before=self.call(base,method='GET')['cliente']
        self.plan_card(details[0],3,looms['C-01'],looms['C-02'])
        self.plan_card(details[1],2,looms['G-01'])
        after=self.call(base,method='GET')['cliente']
        self.assertEqual(after,before)
        for detail in details:
            quantities=sorted(l['cantidad'] for l in after['lotes'] if l['detalle_id']==detail)
            self.assertEqual(quantities,[3,10,10])


if __name__=='__main__':unittest.main()
