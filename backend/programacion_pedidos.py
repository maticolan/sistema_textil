"""Previsión por pedido: tandas alternadas, caras simultáneas e hitos comunes.

Las tarjetas describen ejecución real y nunca son una entrada de esta previsión.
Los GET construyen propuestas en memoria; solo generar/congelar guarda las tandas.
"""
from collections import defaultdict
from datetime import date,timedelta
from calendar import monthrange
from itertools import permutations
from math import ceil
from calendario_peru import next_working,summary
from produccion import standard,jsonable
from programacion_tarjetas import finish_after

MAX_TANDAS=5000


def demand(cur,plan):
    cur.execute('''SELECT d.*,o.numero_orden,o.orden_id,
        CONCAT(t.cod_prefijo,m.nombre,'-',c.nombre) producto,t.tamano_telar_requerido,
        LOWER(t.nombre) LIKE '%poncho%' poncho
        FROM detalle_orden d JOIN orden_produccion o ON o.orden_id=d.orden_id
        JOIN combinacion_prenda c ON c.combina_id=d.combina_id
        JOIN modelo_prenda m ON m.modelo_id=c.modelo_id JOIN tipo_prenda t ON t.tipo_id=m.tipo_id
        WHERE o.anio=%s AND o.estado='Activo' ORDER BY o.orden_id,producto''',(plan['anio'],))
    rows=cur.fetchall()
    for row in rows:row['estandar']=standard(cur,row['combina_id'],plan['inicio'])
    return rows


def resources(cur,plan_id):
    cur.execute('''SELECT l.*,a.user_id trabajadora_1,b.user_id trabajadora_2,
        u.nombre trabajadora_1_nombre,v.nombre trabajadora_2_nombre
        FROM telar l LEFT JOIN asignacion_anual_telar a ON a.telar_id=l.telar_id AND a.plan_id=%s AND a.turno=1
        LEFT JOIN asignacion_anual_telar b ON b.telar_id=l.telar_id AND b.plan_id=%s AND b.turno=2
        LEFT JOIN usuario u ON u.user_id=a.user_id LEFT JOIN usuario v ON v.user_id=b.user_id
        WHERE l.activo=1 ORDER BY l.numero''',(plan_id,plan_id))
    return cur.fetchall()


def saved(cur,plan):
    cur.execute('SELECT * FROM tanda_programada WHERE plan_id=%s ORDER BY prioridad,tanda_id',(plan['plan_id'],))
    batches=cur.fetchall()
    cur.execute('''SELECT p.* FROM pieza_programada p JOIN tanda_programada t ON p.tanda_id=t.tanda_id
        WHERE t.plan_id=%s ORDER BY p.item_id''',(plan['plan_id'],))
    pieces=defaultdict(list)
    for piece in cur.fetchall():pieces[piece['tanda_id']].append(piece)
    for batch in batches:batch['piezas']=pieces[batch['tanda_id']];batch['propuesta']=False
    return batches


def proposal(cur,plan):
    details=demand(cur,plan);looms=resources(cur,plan['plan_id']);batches=saved(cur,plan)
    assigned=defaultdict(int);sequence=defaultdict(int);availability=defaultdict(float)
    last_combo={};last_face={};loads=defaultdict(int)
    by_detail={d['detalle_id']:d for d in details};missing=[]
    for batch in batches:
        assigned[batch['detalle_id']]+=batch['cantidad']
        sequence[batch['detalle_id']]=max(sequence[batch['detalle_id']],batch['secuencia'])
        for piece in batch['piezas']:
            key=piece['telar_id'];loads[key]+=1;last_combo[key]=batch['detalle_id'];last_face[key]=piece['parte']
    priority=max((r['prioridad'] for r in batches),default=0)
    for hito in (60,80,100):
        while True:
            candidates=[d for d in details if assigned[d['detalle_id']]<ceil(d['cantidad_solicitada']*hito/100)]
            if not candidates:break
            # Repartir tandas entre combinaciones según su avance relativo.
            candidates.sort(key=lambda d:(assigned[d['detalle_id']]/d['cantidad_solicitada'],d['detalle_id']))
            progressed=False
            for detail in candidates:
                key=detail['detalle_id'];std=detail['estandar']
                if not std or not std['unidades_por_lote']:
                    missing.append(f"{detail['producto']}: falta definir prendas por lote.");continue
                if assigned[key]>=ceil(detail['cantidad_solicitada']*hito/100):continue
                qty=min(int(std['unidades_por_lote']),detail['cantidad_solicitada']-assigned[key])
                if qty<=0:continue
                if len(batches)>=MAX_TANDAS:raise ValueError('La programación supera 5000 tandas. Revisa las cantidades por lote.')
                eligible=[l for l in looms if not detail['tamano_telar_requerido'] or l['tamano']==detail['tamano_telar_requerido']]
                staffed=[l for l in eligible if l['trabajadora_1']]
                needed=2 if detail['poncho'] else 1
                pool=staffed if len(staffed)>=needed else eligible
                choices=list(permutations(pool,needed))
                def score(pair):
                    return (sum(not l['trabajadora_1'] for l in pair),max(availability[l['telar_id']] for l in pair),
                            sum(last_combo.get(l['telar_id'])==key for l in pair),
                            sum(last_face.get(l['telar_id'])==('AB'[i] if detail['poncho'] else 'UNICA') for i,l in enumerate(pair)),
                            sum(loads[l['telar_id']] for l in pair),tuple(l['telar_id'] for l in pair))
                pair=min(choices,key=score) if choices else [None]*needed
                parts=['A','B'] if detail['poncho'] else ['UNICA']
                sequence[key]+=1;priority+=1
                batch=dict(tanda_id=-(len(batches)+1),plan_id=plan['plan_id'],detalle_id=key,
                           secuencia=sequence[key],cantidad=qty,hito=hito,prioridad=priority,prioridad_base=priority,
                           propuesta=True,piezas=[])
                duration=max(1,ceil(float(std['dias_remetido'] or 0)+qty/float(std['meta_tejido_diaria'] or 1)))
                end=max((availability[l['telar_id']] for l in pair if l),default=0)+duration
                for index,(part,loom) in enumerate(zip(parts,pair)):
                    lid=loom['telar_id'] if loom else None
                    batch['piezas'].append(dict(item_id=f"propuesta-{abs(batch['tanda_id'])}-{index}",tanda_id=batch['tanda_id'],
                        parte=part,telar_id=lid,telar_base_id=lid,turnos=1,turnos_base=1))
                    if loom:availability[lid]=end;last_combo[lid]=key;last_face[lid]=part;loads[lid]+=1
                batches.append(batch);assigned[key]+=qty;progressed=True
            if not progressed:break
    for detail in details:
        if assigned[detail['detalle_id']]>detail['cantidad_solicitada']:
            missing.append(f"{detail['producto']}: las tandas guardadas superan el pedido; revisa la programación.")
    return batches,by_detail,looms,missing


def persist(cur,plan):
    batches,_,_,_=proposal(cur,plan);count=0
    for batch in batches:
        if not batch['propuesta']:continue
        cur.execute('''INSERT INTO tanda_programada(plan_id,detalle_id,secuencia,cantidad,hito,prioridad,prioridad_base)
            VALUES (%s,%s,%s,%s,%s,%s,%s)''',tuple(batch[k] for k in ('plan_id','detalle_id','secuencia','cantidad','hito','prioridad','prioridad_base')))
        key=cur.lastrowid
        for piece in batch['piezas']:
            cur.execute('''INSERT INTO pieza_programada(tanda_id,parte,telar_id,telar_base_id,turnos,turnos_base)
                VALUES (%s,%s,%s,%s,1,1)''',(key,piece['parte'],piece['telar_id'],piece['telar_base_id']))
        count+=1
    return count


def project(cur,plan,baseline=False):
    batches,details,looms,missing=proposal(cur,plan);loom_map={l['telar_id']:l for l in looms}
    priority_key='prioridad_base' if baseline else 'prioridad'
    batches.sort(key=lambda b:(b['hito'],b[priority_key],b['tanda_id']))
    tasks=[];lots=[];free={};blocked=set();phase=60;phase_end=plan['inicio']-timedelta(days=1)
    lower=plan['inicio'];rank=defaultdict(int)
    if not details:missing.append('Agrega las combinaciones y cantidades del pedido de este año.')
    for batch in batches:
        detail=details.get(batch['detalle_id'])
        if not detail:continue
        if batch['hito']!=phase:
            lower=max(lower,phase_end+timedelta(days=1));phase=batch['hito']
        std=detail['estandar'];pieces=batch['piezas'];problems=[]
        if detail['poncho'] and (len(pieces)!=2 or len({p['telar_base_id'] if baseline else p['telar_id'] for p in pieces})!=2):
            problems.append('las caras A y B necesitan dos telares distintos y simultáneos')
        if not std or not std['meta_tejido_diaria'] or std['dias_remetido'] is None:problems.append('faltan meta de tejido o días de remetido')
        rows=[];bound=[plan['inicio'],lower]
        for piece in pieces:
            lid=piece['telar_base_id'] if baseline else piece['telar_id'];loom=loom_map.get(lid)
            shifts=piece['turnos_base'] if baseline else piece['turnos']
            if not loom:problems.append('asigna un telar activo')
            elif detail['tamano_telar_requerido'] and loom['tamano']!=detail['tamano_telar_requerido']:problems.append('esta combinación necesita un telar grande')
            if loom and (not loom['trabajadora_1'] or shifts==2 and not loom['trabajadora_2']):problems.append(f"{loom['numero']}: asigna las trabajadoras de sus turnos para este año")
            if lid in blocked and not problems:problems.append('hay una tanda anterior sin fechas en este telar')
            bound.append(free.get(lid,plan['inicio']));rank[lid]+=1
            row={**{k:v for k,v in detail.items() if k!='estandar'},**piece}
            row.update(tanda_id=batch['tanda_id'],
                     referencia=f"Tanda {batch['secuencia']}",numero_tarjeta=None,numero_blanca=None,tarjeta_id=None,
                     cantidad=batch['cantidad'],hito=batch['hito'],propuesta=batch['propuesta'],prioridad=rank[lid],
                     telar_id=lid,telar=loom['numero'] if loom else None,tamano_telar=loom['tamano'] if loom else None,
                     telar_activo=bool(loom),turnos=shifts,trabajadora_1=loom['trabajadora_1'] if loom else None,
                     trabajadora_2=loom['trabajadora_2'] if loom and shifts==2 else None,
                     trabajadora_1_nombre=loom['trabajadora_1_nombre'] if loom else None,
                     trabajadora_2_nombre=loom['trabajadora_2_nombre'] if loom and shifts==2 else None,
                     inicio=None,fin=None,dias=None,etapa='TEJIDO',unidad_plan='caras '+piece['parte'] if detail['poncho'] else 'prendas')
            rows.append(row)
        if problems:
            missing.append(f"{detail['producto']}: "+'; '.join(sorted(set(problems)))+'.')
            blocked.update(r['telar_id'] for r in rows)
        else:
            start=next_working(max(bound))
            for row in rows:
                days=max(1,ceil((float(std['dias_remetido'])+batch['cantidad']/float(std['meta_tejido_diaria']))/row['turnos']))
                if days>3660:raise ValueError('Una tanda supera diez años. Revisa sus metas.')
                end=finish_after(start,days)
                row.update(inicio=start,fin=end,dias=days,estandar=jsonable(std))
                free[row['telar_id']]=end+timedelta(days=1);phase_end=max(phase_end,end)
        finish=max((r['fin'] for r in rows if r['fin']),default=None) if rows and all(r['fin'] for r in rows) else None
        lots.append({**{k:v for k,v in detail.items() if k!='estandar'},**batch,
                     'referencia':f"Tanda {batch['secuencia']}",'unidad':'ponchos' if detail['poncho'] else 'prendas',
                     'fin_tejido':finish,'fin_acabado':None,'despacho_previsto':None,
                     'telares':sorted({r['telar'] for r in rows if r['telar']}),
                     'caras':[{k:r[k] for k in ('parte','telar','cantidad','inicio','fin','numero_blanca')} for r in rows]})
        tasks.extend(rows)
    finishers=int(plan.get('trabajadoras_acabado') or 2)
    unconfirmed=not plan.get('trabajadoras_acabado')
    if unconfirmed:missing.append('Escenario preliminar: 2 trabajadoras de acabado. Guarda la capacidad elegida antes de fijar la versión del cliente.')
    finish_free=[plan['inicio']]*finishers
    finish_phase=60;finish_floor=plan['inicio'];finish_phase_end=plan['inicio']-timedelta(days=1)
    for lot in sorted(lots,key=lambda l:(l['hito'],l['fin_tejido'] or date.max,l[priority_key])):
        std=details[lot['detalle_id']]['estandar']
        if lot['hito']!=finish_phase:
            finish_floor=max(finish_floor,finish_phase_end+timedelta(days=1));finish_phase=lot['hito']
        if not std or not std['meta_acabado_diaria']:
            missing.append(f"{lot['producto']}: falta la meta diaria de acabado.");continue
        if not finishers or not lot['fin_tejido']:continue
        worker=min(range(finishers),key=lambda i:finish_free[i])
        start=next_working(max(lot['fin_tejido']+timedelta(days=1),finish_free[worker],finish_floor))
        days=max(1,ceil(lot['cantidad']/float(std['meta_acabado_diaria'])))
        if days>3660:raise ValueError('El acabado de una tanda supera diez años. Revisa su meta.')
        end=finish_after(start,days);finish_free[worker]=end+timedelta(days=1);finish_phase_end=max(finish_phase_end,end)
        lot['fin_acabado']=end
        lot['despacho_previsto']=end if not plan.get('dias_despacho') else finish_after(next_working(end+timedelta(days=1)),plan['dias_despacho'])
        finished={k:v for k,v in lot.items() if k not in ('piezas','caras')}
        finished.update(item_id=f"acabado-{lot['tanda_id']}",
                          parte='UNICA',etapa='ACABADO',telar='Acabado',telar_id=None,prioridad=0,turnos=1,
                          unidad_plan=lot['unidad'],trabajadora_1_nombre=f'Capacidad de acabado {worker+1}',
                          trabajadora_2_nombre=None,inicio=start,fin=end,dias=days)
        tasks.append(finished)
    if any(l['despacho_previsto'] and l['despacho_previsto'].year>plan['anio'] for l in lots):
        missing.append('El despacho previsto supera el año programado; revisa capacidad y fechas.')
    result=dict(plan_id=plan['plan_id'],anio=plan['anio'],inicio=plan['inicio'],dias_laborables='0,1,2,3,4,5',
                calendario=summary(plan['anio'],plan['inicio']),tareas=tasks,lotes=lots,pendientes=sorted(set(missing)),
                origen='PEDIDOS',hay_propuesta=any(b['propuesta'] for b in batches),
                trabajadoras_acabado=finishers,acabado_sin_confirmar=unconfirmed,dias_despacho=plan.get('dias_despacho',0),
                supuesto='Previsión desde cantidades del pedido y estándares, sin tarjetas. Tandas por lote; caras A/B simultáneas en dos telares. Avance por prendas acabadas previstas para despacho, no despachos reales. Lunes a sábado excepto feriados del Perú. Alternancia entre combinaciones compatibles; el último lote puede ser parcial. No incluye transporte al cliente.')
    result.update(progress(details,lots,plan))
    return result


def progress(details,lots,plan):
    def values(until,percent=None):
        rows=[]
        for detail in details.values():
            group=[l for l in lots if l['detalle_id']==detail['detalle_id']]
            known=bool(group) and sum(l['cantidad'] for l in group)>=detail['cantidad_solicitada'] and all(l['despacho_previsto'] for l in group)
            done=sum(l['cantidad'] for l in group if l['despacho_previsto'] and l['despacho_previsto']<=until) if known else None
            rows.append(dict(detalle_id=detail['detalle_id'],numero_orden=detail['numero_orden'],producto=detail['producto'],
                             solicitadas=detail['cantidad_solicitada'],previstas=done,
                             porcentaje=round(done/detail['cantidad_solicitada']*100,2) if done is not None else None,
                             objetivo=ceil(detail['cantidad_solicitada']*percent/100) if percent else None))
        return rows
    milestones=[]
    for percent in (60,80,100):
        dates=[]
        for detail in details.values():
            done=0;found=None
            for lot in sorted((l for l in lots if l['detalle_id']==detail['detalle_id'] and l['despacho_previsto']),key=lambda l:l['despacho_previsto']):
                done+=lot['cantidad']
                if done>=ceil(detail['cantidad_solicitada']*percent/100):found=lot['despacho_previsto'];break
            dates.append(found)
        when=max(dates) if dates and all(dates) else None
        milestones.append(dict(porcentaje=percent,fecha=when,combinaciones=values(when,percent) if when else []))
    periods=[];month=date(plan['inicio'].year,plan['inicio'].month,1)
    while month<=date(plan['anio'],12,31):
        last=monthrange(month.year,month.month)[1]
        for day in (15,last):
            end=date(month.year,month.month,day)
            if end<plan['inicio']:continue
            rows=values(end)
            common=min(r['porcentaje'] for r in rows) if rows and all(r['porcentaje'] is not None for r in rows) else None
            periods.append(dict(fecha=end,porcentaje_comun=common,combinaciones=rows))
        month=date(month.year+1,1,1) if month.month==12 else date(month.year,month.month+1,1)
    return dict(hitos=milestones,quincenas=periods)
