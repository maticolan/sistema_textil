"""Programación por colas de telar y versión inmutable para cliente."""
import json
from datetime import date
from flask import Blueprint,request
from produccion import endpoint,number,standard,jsonable

plan_bp=Blueprint('planificacion',__name__,url_prefix='/produccion/planificacion')

def loom_size(value):
    if value not in ('CHICO','GRANDE'):raise ValueError('Selecciona el tamaño del telar: chico o grande.')
    return value

def validate_loom_compatibility(required,actual):
    if required and actual!=required:
        size='grande' if required=='GRANDE' else 'chico'
        raise ValueError(f'Esta combinación solo puede tejerse en un telar {size}.')

def day(value):
    try: return date.fromisoformat(value)
    except (ValueError,TypeError): raise ValueError('Indica una fecha válida.')

def load_plan(cur,plan_id,lock=False):
    cur.execute('SELECT * FROM programacion_anual WHERE plan_id=%s'+(' FOR UPDATE' if lock else ''),(plan_id,))
    plan=cur.fetchone()
    if not plan: raise ValueError('Selecciona una programación anual.')
    return plan

from programacion_tarjetas import entries,project

@plan_bp.get('/datos')
@endpoint(admin=True)
def data(conn,cur,user):
    cur.execute('SELECT * FROM telar ORDER BY numero'); looms=cur.fetchall()
    cur.execute("SELECT user_id,nombre FROM usuario WHERE tipo='Trabajadora' ORDER BY nombre"); workers=cur.fetchall()
    cur.execute('SELECT plan_id,anio,inicio,dias_laborables,congelado_en FROM programacion_anual ORDER BY anio DESC'); plans=cur.fetchall()
    cur.execute('''SELECT a.*,CONCAT(t.numero,' · ',CASE t.tamano WHEN 'CHICO' THEN 'Chico' WHEN 'GRANDE' THEN 'Grande' ELSE 'Sin clasificar' END,IF(COALESCE(t.nombre,'')='','',CONCAT(' · ',t.nombre))) telar,t.tamano tamano_telar,u.nombre trabajadora,p.anio FROM asignacion_anual_telar a JOIN telar t ON a.telar_id=t.telar_id JOIN usuario u ON a.user_id=u.user_id JOIN programacion_anual p ON a.plan_id=p.plan_id ORDER BY p.anio,t.numero,a.turno''')
    return dict(telares=looms,trabajadoras=workers,planes=plans,asignaciones=cur.fetchall())

@plan_bp.post('/telares')
@endpoint(admin=True)
def loom(conn,cur,user):
    d=request.get_json() or {}
    name=str(d.get('numero','')).strip()
    if not name or len(name)>30: raise ValueError('Indica un número o nombre de telar de hasta 30 caracteres.')
    label=str((request.get_json() or {}).get('nombre','')).strip()
    if len(label)>80:raise ValueError('El nombre admite hasta 80 caracteres.')
    size=loom_size(d.get('tamano'))
    cur.execute('INSERT INTO telar(numero,nombre,tamano) VALUES (%s,%s,%s)',(name,label or None,size))
    return dict(mensaje='Telar registrado.')

@plan_bp.post('/planes')
@endpoint(admin=True)
def create(conn,cur,user):
    d=request.get_json() or {};year=int(number(d.get('anio'),'Año',2000,True)); start=day(d.get('inicio'))
    if year>2200: raise ValueError('El año de programación debe estar entre 2000 y 2200.')
    if start.year<2000 or start.year>year:
        raise ValueError('La fecha inicial puede ser del año programado o de un año anterior, desde el año 2000.')
    cur.execute('INSERT INTO programacion_anual(anio,inicio,dias_laborables) VALUES (%s,%s,%s)',(year,start,'0,1,2,3,4,5'))
    return dict(mensaje='Programación creada.',plan_id=cur.lastrowid)

@plan_bp.get('/planes/<int:plan_id>')
@endpoint(admin=True)
def read(conn,cur,user,plan_id):
    p=load_plan(cur,plan_id)
    return dict(empresa=project(cur,p),cliente=json.loads(p['cliente_snapshot']) if p['cliente_snapshot'] else None,congelado_en=p['congelado_en'])

@plan_bp.post('/planes/<int:plan_id>/cola')
@endpoint(admin=True)
def add(conn,cur,user,plan_id):
    load_plan(cur,plan_id)
    raise ValueError('La producción se genera automáticamente desde las tarjetas del año. Registra allí la cantidad y el telar; aquí solo ajustas prioridad y turnos.')


def validate_workers(cur,d):
    shifts=int(number(d.get('turnos',1),'Turnos',1,True))
    if shifts not in (1,2): raise ValueError('Se permite uno o dos turnos.')
    w1=int(number(d.get('trabajadora_1'),'Trabajadora del primer turno',1,True))
    w2=int(number(d.get('trabajadora_2'),'Trabajadora del segundo turno',1,True)) if shifts==2 else None
    if w1==w2: raise ValueError('Cada turno debe tener una trabajadora distinta.')
    for w in [w1]+([w2] if w2 else []):
        cur.execute("SELECT user_id FROM usuario WHERE user_id=%s AND tipo='Trabajadora'",(w,))
        if not cur.fetchone(): raise ValueError('La asignación debe ser a una trabajadora.')
    return shifts,w1,w2

@plan_bp.patch('/planes/<int:plan_id>/cola/<int:item_id>')
@endpoint(admin=True)
def change(conn,cur,user,plan_id,item_id):
    load_plan(cur,plan_id,True);d=request.get_json() or {}
    if not d or set(d)-{'direccion','turnos'} or ('direccion' in d and 'turnos' in d):
        raise ValueError('Solo puedes ajustar prioridad o turnos. La cantidad y el telar provienen de la tarjeta.')
    queue=entries(cur,plan_id)
    item=next((r for r in queue if r['item_id']==item_id),None)
    if not item:raise ValueError('La tarjeta blanca no pertenece a esta programación.')
    if not item['telar_id'] or not item['telar_activo']:raise ValueError('Primero asigna un telar activo a la tarjeta.')
    if 'direccion' in d:
        if d['direccion'] not in ('subir','bajar'):raise ValueError('Selecciona subir o bajar.')
        group=[r for r in queue if r['telar_id']==item['telar_id']]
        ids=[r['item_id'] for r in group];pos=ids.index(item_id);other=pos+(-1 if d['direccion']=='subir' else 1)
        if 0<=other<len(ids):ids[pos],ids[other]=ids[other],ids[pos]
        for priority,key in enumerate(ids,1):
            cur.execute('''INSERT INTO ajuste_cola_tarjeta(plan_id,blanca_id,prioridad) VALUES (%s,%s,%s)
                ON DUPLICATE KEY UPDATE prioridad=VALUES(prioridad)''',(plan_id,key,priority))
    else:
        shifts,_,_=assigned_workers(cur,plan_id,item['telar_id'],d['turnos'])
        cur.execute('''INSERT INTO ajuste_cola_tarjeta(plan_id,blanca_id,turnos) VALUES (%s,%s,%s)
            ON DUPLICATE KEY UPDATE turnos=VALUES(turnos)''',(plan_id,item_id,shifts))
    return dict(mensaje='Proyección interna recalculada desde las tarjetas. La versión del cliente se conserva.')

@plan_bp.post('/planes/<int:plan_id>/congelar')
@endpoint(admin=True)
def freeze(conn,cur,user,plan_id):
    plan=load_plan(cur,plan_id,True)
    if plan['cliente_snapshot']: raise ValueError('La versión del cliente ya está congelada y no se modifica.')
    snapshot=project(cur,plan)
    if not snapshot['tareas'] or snapshot['pendientes']: raise ValueError('Completa la cola y los estándares pendientes antes de congelar la versión del cliente.')
    if any(r['fin'].year>plan['anio'] for r in snapshot['tareas']): raise ValueError('Hay tareas que exceden el año programado. Revisa capacidad y fechas.')
    cur.execute('UPDATE programacion_anual SET cliente_snapshot=%s,congelado_en=NOW(),congelado_por=%s WHERE plan_id=%s',(json.dumps(jsonable(snapshot),ensure_ascii=False),user['user_id'],plan_id))
    return dict(mensaje='Versión del cliente congelada. Las próximas modificaciones solo afectan a la empresa.')


def assigned_workers(cur,plan_id,telar_id,turnos):
    shifts=int(number(turnos,'Turnos',1,True))
    if shifts not in (1,2): raise ValueError('Selecciona uno o dos turnos.')
    cur.execute('SELECT turno,user_id FROM asignacion_anual_telar WHERE plan_id=%s AND telar_id=%s',(plan_id,telar_id))
    workers={r['turno']:r['user_id'] for r in cur.fetchall()}
    if not workers.get(1) or (shifts==2 and not workers.get(2)):
        raise ValueError('Primero asigna las trabajadoras de ese año al telar y sus turnos.')
    return shifts,workers[1],workers.get(2) if shifts==2 else None

@plan_bp.post('/planes/<int:plan_id>/asignaciones')
@endpoint(admin=True)
def assign(conn,cur,user,plan_id):
    load_plan(cur,plan_id,True);d=request.get_json() or {}
    cur.execute('SELECT telar_id FROM telar WHERE telar_id=%s AND activo=1',(d.get('telar_id'),))
    if not cur.fetchone(): raise ValueError('Selecciona un telar activo.')
    shifts,w1,w2=validate_workers(cur,{**d,'turnos':2 if d.get('trabajadora_2') else 1})
    workers=[w1]+([w2] if w2 else [])
    for worker in workers:
        cur.execute('SELECT asignacion_id FROM asignacion_anual_telar WHERE plan_id=%s AND user_id=%s AND telar_id<>%s',(plan_id,worker,d['telar_id']))
        if cur.fetchone(): raise ValueError('La trabajadora ya está asignada a otro telar en ese año.')
    double_shift=any(r['telar_id']==int(d['telar_id']) and r['turnos']==2 for r in entries(cur,plan_id))
    if not w2 and double_shift: raise ValueError('Cambia las producciones a un turno antes de retirar la segunda trabajadora.')
    cur.execute('DELETE FROM asignacion_anual_telar WHERE plan_id=%s AND telar_id=%s',(plan_id,d['telar_id']))
    for turno,worker in enumerate(workers,1):
        cur.execute('INSERT INTO asignacion_anual_telar(plan_id,telar_id,turno,user_id) VALUES (%s,%s,%s,%s)',(plan_id,d['telar_id'],turno,worker))
    return dict(mensaje='Asignación anual guardada. Las producciones usarán estas trabajadoras.')

@plan_bp.get('/planes/<int:plan_id>/capacidad/<int:order_id>')
@endpoint(admin=True)
def capacity(conn,cur,user,plan_id,order_id):
    plan=load_plan(cur,plan_id);projection=project(cur,plan);calendar=projection['calendario']
    cur.execute('SELECT orden_id,numero_orden,anio FROM orden_produccion WHERE orden_id=%s',(order_id,));order=cur.fetchone()
    if not order or order['anio']!=plan['anio']: raise ValueError('Selecciona un pedido del año programado.')
    cur.execute("""SELECT d.*,CONCAT(t.cod_prefijo,m.nombre,'-',c.nombre) producto,t.nombre tipo_nombre
        FROM detalle_orden d JOIN combinacion_prenda c ON d.combina_id=c.combina_id
        JOIN modelo_prenda m ON c.modelo_id=m.modelo_id JOIN tipo_prenda t ON m.tipo_id=t.tipo_id
        WHERE d.orden_id=%s ORDER BY producto""",(order_id,))
    details=cur.fetchall();rows=[]
    for detail in details:
        lots=[r for r in projection['lotes'] if r['detalle_id']==detail['detalle_id']]
        tasks=[r for r in projection['tareas'] if r.get('detalle_id')==detail['detalle_id'] and r['etapa']=='TEJIDO']
        std=standard(cur,detail['combina_id'],plan['inicio'])
        planned=sum(r['cantidad'] for r in lots)
        ready=bool(lots) and all(r['fin_tejido'] for r in lots)
        periods={key:sum(r['cantidad'] for r in lots if r['fin_tejido'] and period['inicio']<=r['fin_tejido']<=period['fin']) if ready else None for key,period in calendar['periodos'].items()}
        pending='Completar telares, trabajadoras y estándares de las tarjetas' if not ready else f'Faltan tarjetas de planta para {detail["cantidad_solicitada"]-planned} prendas' if planned<detail['cantidad_solicitada'] else None
        rows.append(dict(producto=detail['producto'],solicitadas=detail['cantidad_solicitada'],programadas=planned,
            telares=sorted({r['telar'] for r in tasks if r['telar']}),trabajadoras=sorted({name for r in tasks for name in [r['trabajadora_1_nombre'],r['trabajadora_2_nombre']] if name}),
            meta_tejido=std['meta_tejido_diaria'] if std else None,meta_acabado=std['meta_acabado_diaria'] if std else None,
            unidad_tejido='caras A+B' if 'poncho' in detail['tipo_nombre'].lower() else 'prendas',pendiente=pending,**periods))
    return dict(pedido=order,calendario=calendar,filas=rows,
        formula='Días por tarjeta blanca = techo((días de remetido + piezas de la tarjeta / meta por jornada) / turnos). Un poncho completo reúne su cara A y su cara B.')


@plan_bp.delete('/planes/<int:plan_id>/asignaciones/<int:loom_id>')
@endpoint(admin=True)
def release_workers(conn,cur,user,plan_id,loom_id):
    load_plan(cur,plan_id,True)
    cur.execute('DELETE FROM asignacion_anual_telar WHERE plan_id=%s AND telar_id=%s',(plan_id,loom_id))
    if not cur.rowcount:raise ValueError('Este telar no tiene trabajadoras asignadas en este año.')
    return dict(mensaje='Asignación retirada. Puedes asignar las trabajadoras a otro telar; las tarjetas conservan sus cantidades y destinos.')


@plan_bp.patch('/telares/<int:loom_id>')
@endpoint(admin=True)
def rename_loom(conn,cur,user,loom_id):
    d=request.get_json() or {}
    cur.execute('SELECT * FROM telar WHERE telar_id=%s FOR UPDATE',(loom_id,))
    loom=cur.fetchone()
    if not loom:raise ValueError('El telar no existe.')
    label=d.get('nombre',loom['nombre']) or ''
    if not isinstance(label,str) or len(label.strip())>80:raise ValueError('El nombre admite hasta 80 caracteres.')
    size=loom_size(d['tamano']) if 'tamano' in d else loom['tamano']
    if size!=loom['tamano']:
        cur.execute('''SELECT t.tamano_telar_requerido FROM cola_telar q
            JOIN detalle_orden d ON q.detalle_id=d.detalle_id JOIN combinacion_prenda c ON d.combina_id=c.combina_id
            JOIN modelo_prenda m ON c.modelo_id=m.modelo_id JOIN tipo_prenda t ON m.tipo_id=t.tipo_id
            WHERE q.telar_id=%s AND t.tamano_telar_requerido IS NOT NULL''',(loom_id,))
        for queued in cur.fetchall():validate_loom_compatibility(queued['tamano_telar_requerido'],size)
        cur.execute('''SELECT t.tamano_telar_requerido FROM tarjeta_produccion tp
            JOIN detalle_orden d ON tp.detalle_id=d.detalle_id JOIN combinacion_prenda c ON d.combina_id=c.combina_id
            JOIN modelo_prenda m ON c.modelo_id=m.modelo_id JOIN tipo_prenda t ON m.tipo_id=t.tipo_id
            WHERE (tp.telar_id=%s OR EXISTS(SELECT 1 FROM tarjeta_blanca b WHERE b.tarjeta_id=tp.tarjeta_id AND b.telar_id=%s))
              AND t.tamano_telar_requerido IS NOT NULL''',(loom_id,loom_id))
        for card in cur.fetchall():validate_loom_compatibility(card['tamano_telar_requerido'],size)
    cur.execute('UPDATE telar SET nombre=%s,tamano=%s WHERE telar_id=%s',(label.strip() or None,size,loom_id))
    from seguridad import audit
    audit(cur,'editar_telar',user['user_id'])
    return dict(mensaje='Telar actualizado. Se conservan su código y las asignaciones.')
