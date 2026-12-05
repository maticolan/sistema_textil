"""Proyección derivada de tarjetas: cantidades únicas por lote y recursos por pieza."""
from collections import defaultdict
from datetime import timedelta
from math import ceil
from calendario_peru import next_working,working,summary
from produccion import standard,jsonable


def entries(cur,plan_id):
    cur.execute('''SELECT b.blanca_id item_id,b.blanca_id,b.numero numero_blanca,b.parte,
        tp.tarjeta_id,tp.numero_tarjeta,tp.total_piezas_tejer cantidad,tp.fecha_urdido,d.detalle_id,d.combina_id,
        o.numero_orden,o.orden_id,LOWER(kind.nombre) LIKE '%poncho%' poncho,
        CONCAT(kind.cod_prefijo,m.nombre,'-',c.nombre) producto,kind.tamano_telar_requerido,
        l.telar_id,l.tamano tamano_telar,l.activo telar_activo,
        CONCAT(l.numero,' · ',CASE l.tamano WHEN 'CHICO' THEN 'Chico' WHEN 'GRANDE' THEN 'Grande' ELSE 'Sin clasificar' END,
            IF(COALESCE(l.nombre,'')='','',CONCAT(' · ',l.nombre))) telar,
        a.prioridad prioridad_guardada,COALESCE(a.turnos,1) turnos,
        w1.user_id trabajadora_1,w2.user_id trabajadora_2,
        u.nombre trabajadora_1_nombre,v.nombre trabajadora_2_nombre
        FROM programacion_anual p JOIN orden_produccion o ON o.anio=p.anio AND o.estado='Activo'
        JOIN detalle_orden d ON d.orden_id=o.orden_id JOIN tarjeta_produccion tp ON tp.detalle_id=d.detalle_id
        JOIN tarjeta_blanca b ON b.tarjeta_id=tp.tarjeta_id
        JOIN combinacion_prenda c ON c.combina_id=d.combina_id JOIN modelo_prenda m ON m.modelo_id=c.modelo_id
        JOIN tipo_prenda kind ON kind.tipo_id=m.tipo_id
        LEFT JOIN telar l ON l.telar_id=COALESCE(b.telar_id,IF(b.parte='UNICA',tp.telar_id,NULL))
        LEFT JOIN ajuste_cola_tarjeta a ON a.plan_id=p.plan_id AND a.blanca_id=b.blanca_id
        LEFT JOIN asignacion_anual_telar w1 ON w1.plan_id=p.plan_id AND w1.telar_id=l.telar_id AND w1.turno=1
        LEFT JOIN asignacion_anual_telar w2 ON w2.plan_id=p.plan_id AND w2.telar_id=l.telar_id AND w2.turno=2 AND a.turnos=2
        LEFT JOIN usuario u ON u.user_id=w1.user_id LEFT JOIN usuario v ON v.user_id=w2.user_id
        WHERE p.plan_id=%s AND tp.estado='ACTIVA' AND tp.tejido_externo=0''',(plan_id,))
    rows=cur.fetchall();by_loom=defaultdict(list)
    for row in rows:by_loom[row['telar_id']].append(row)
    for group in by_loom.values():
        group.sort(key=lambda r:(r['prioridad_guardada'] is None,r['prioridad_guardada'] or 0,r['tarjeta_id'],r['item_id']))
        for index,row in enumerate(group,1):row['prioridad']=index
    return sorted(rows,key=lambda r:(r['prioridad'],r['telar_id'] or 0,r['item_id']))


def scope(cur,plan):
    cur.execute('''SELECT tp.tarjeta_id,tp.numero_tarjeta,tp.total_piezas_tejer cantidad,tp.tejido_externo,
        d.detalle_id,d.combina_id,o.orden_id,o.numero_orden,
        CONCAT(kind.cod_prefijo,m.nombre,'-',c.nombre) producto,LOWER(kind.nombre) LIKE '%poncho%' poncho
        FROM tarjeta_produccion tp JOIN detalle_orden d ON d.detalle_id=tp.detalle_id
        JOIN orden_produccion o ON o.orden_id=d.orden_id JOIN combinacion_prenda c ON c.combina_id=d.combina_id
        JOIN modelo_prenda m ON m.modelo_id=c.modelo_id JOIN tipo_prenda kind ON kind.tipo_id=m.tipo_id
        WHERE o.anio=%s AND o.estado='Activo' AND tp.estado='ACTIVA' ORDER BY tp.tarjeta_id''',(plan['anio'],))
    cards=cur.fetchall()
    cur.execute('''SELECT d.detalle_id,d.cantidad_solicitada,
        CONCAT(kind.cod_prefijo,m.nombre,'-',c.nombre) producto,
        COALESCE(SUM(IF(tp.estado='ACTIVA',tp.total_piezas_tejer,0)),0) asignadas
        FROM detalle_orden d JOIN orden_produccion o ON o.orden_id=d.orden_id
        JOIN combinacion_prenda c ON c.combina_id=d.combina_id JOIN modelo_prenda m ON m.modelo_id=c.modelo_id
        JOIN tipo_prenda kind ON kind.tipo_id=m.tipo_id LEFT JOIN tarjeta_produccion tp ON tp.detalle_id=d.detalle_id
        WHERE o.anio=%s AND o.estado='Activo' GROUP BY d.detalle_id''',(plan['anio'],))
    return cards,cur.fetchall()


def finish_after(start,days):
    finish=start;remaining=days-1
    while remaining:
        finish+=timedelta(days=1)
        if working(finish):remaining-=1
    return finish


def project(cur,plan):
    from planificacion import validate_loom_compatibility
    queue=entries(cur,plan['plan_id']);cards,demand=scope(cur,plan)
    tasks=[];missing=[];loom_free={};worker_free={};blocked_looms=set();by_card=defaultdict(list)
    standards={}
    def current_standard(combination):
        if combination not in standards:standards[combination]=standard(cur,combination,plan['inicio'])
        return standards[combination]
    for item in queue:by_card[item['tarjeta_id']].append(item)
    invalid=set()
    for card in cards:
        if card['tejido_externo']:
            missing.append(f"Tarjeta {card['numero_tarjeta']}: tejido en otra planta; falta su fecha de entrega.")
            continue
        group=by_card[card['tarjeta_id']]
        expected={'A','B'} if card['poncho'] else {'UNICA'}
        if {r['parte'] for r in group}!=expected or len(group)!=len(expected):
            missing.append(f"Tarjeta {card['numero_tarjeta']}: completa sus tarjetas blancas.");invalid.add(card['tarjeta_id'])
        elif card['poncho'] and len({r['telar_id'] for r in group})!=2:
            missing.append(f"Tarjeta {card['numero_tarjeta']}: asigna un telar distinto a cada cara.");invalid.add(card['tarjeta_id'])
    for detail in demand:
        remaining=detail['cantidad_solicitada']-detail['asignadas']
        if remaining>0:missing.append(f"{detail['producto']}: faltan tarjetas para {remaining} prendas del pedido.")
    for item in queue:
        std=current_standard(item['combina_id'])
        row={**item,'inicio':None,'fin':None,'dias':None,'etapa':'TEJIDO',
            'unidad_plan':'caras '+item['parte'] if item['poncho'] else 'prendas',
            'cantidad_tejido':item['cantidad'],'unidad_tejido':'caras' if item['poncho'] else 'prendas'}
        problems=[]
        if not item['telar_id'] or not item['telar_activo']:problems.append('asigna un telar activo')
        else:
            try:validate_loom_compatibility(item['tamano_telar_requerido'],item['tamano_telar'])
            except ValueError as exc:problems.append(str(exc))
        if not item['trabajadora_1'] or (item['turnos']==2 and not item['trabajadora_2']):problems.append('completa las trabajadoras de este telar y sus turnos para el año')
        if not std or not std['meta_tejido_diaria'] or std['dias_remetido'] is None:problems.append('faltan la meta de tejido o los días de remetido')
        if item['tarjeta_id'] in invalid:problems.append('revisa las piezas del lote')
        if item['telar_id'] in blocked_looms:problems.append('depende de una tarjeta sin fechas')
        if problems:
            missing.append(f"Tarjeta {item['numero_tarjeta']} · {item['parte']}: "+'; '.join(problems)+'.')
            blocked_looms.add(item['telar_id']);tasks.append(row);continue
        workers=[item['trabajadora_1']]+([item['trabajadora_2']] if item['turnos']==2 else [])
        # Una tarjeta amarilla ya representa un rollo: no estimar su cantidad otra vez.
        days=max(1,ceil((float(std['dias_remetido'])+item['cantidad']/float(std['meta_tejido_diaria']))/item['turnos']))
        if days>3660:raise ValueError('Una tarjeta supera diez años de duración. Revisa sus estándares.')
        start=next_working(max([plan['inicio'],item['fecha_urdido'] or plan['inicio'],loom_free.get(item['telar_id'],plan['inicio'])]+[worker_free.get(w,plan['inicio']) for w in workers]))
        finish=finish_after(start,days)
        row.update(inicio=start,fin=finish,dias=days,estandar=jsonable(std))
        tasks.append(row);loom_free[item['telar_id']]=finish+timedelta(days=1)
        for worker in workers:worker_free[worker]=finish+timedelta(days=1)
    lots=[];scheduled=defaultdict(list)
    for row in tasks:scheduled[row['tarjeta_id']].append(row)
    for card in cards:
        if card['tejido_externo']:continue
        group=scheduled[card['tarjeta_id']]
        ready=card['tarjeta_id'] not in invalid and bool(group) and all(r['fin'] for r in group)
        finish=max(r['fin'] for r in group) if ready else None
        lots.append({**card,'unidad':'ponchos' if card['poncho'] else 'prendas','fin_tejido':finish,
            'telares':sorted({r['telar'] for r in group if r['telar']}),'caras':[{k:r[k] for k in ('parte','telar','cantidad','inicio','fin','numero_blanca')} for r in group]})
        std=current_standard(card['combina_id'])
        row={**card,'item_id':f"acabado-{card['tarjeta_id']}",'etapa':'ACABADO','unidad_plan':'ponchos' if card['poncho'] else 'prendas',
            'parte':'UNICA','telar':'—','prioridad':0,'turnos':1,'inicio':None,'fin':None,'dias':None,'trabajadora_1_nombre':'Por asignar','trabajadora_2_nombre':None}
        if not std or not std['meta_acabado_diaria']:
            missing.append(f"Tarjeta {card['numero_tarjeta']}: falta la meta diaria de acabado.")
        elif ready:
            days=max(1,ceil(card['cantidad']/float(std['meta_acabado_diaria'])))
            if days>3660:raise ValueError('El acabado supera diez años de duración. Revisa su estándar.')
            start=next_working(finish+timedelta(days=1))
            row.update(inicio=start,fin=finish_after(start,days),dias=days,estandar=jsonable(std))
        tasks.append(row)
    cur.execute('SELECT COUNT(*) n FROM cola_telar WHERE plan_id=%s',(plan['plan_id'],))
    if cur.fetchone()['n']:missing.append('Hay filas de la programación manual anterior: revisa su correspondencia con las tarjetas antes de congelar.')
    if any(r['fin'] and r['fin'].year>plan['anio'] for r in tasks):missing.append('La programación excede el año seleccionado. Revisa prioridades y capacidad antes de congelar.')
    return dict(plan_id=plan['plan_id'],anio=plan['anio'],inicio=plan['inicio'],dias_laborables='0,1,2,3,4,5',
        calendario=summary(plan['anio'],plan['inicio']),tareas=tasks,lotes=lots,pendientes=sorted(set(missing)),
        supuesto='Cantidades y telares de las tarjetas. Jornadas de 8 horas, de lunes a sábado, excepto feriados nacionales del Perú. Cada poncho se reúne al terminar sus dos caras; el acabado se estima por lote.')
