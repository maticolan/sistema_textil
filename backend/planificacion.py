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

from programacion_tarjetas import entries as card_entries,project as card_project
import programacion_pedidos as pedidos


def project(cur,plan,baseline=False):
    return pedidos.project(cur,plan,baseline) if plan.get('origen')=='PEDIDOS' else card_project(cur,plan)


def entries(cur,plan_id):
    plan=load_plan(cur,plan_id)
    return [r for r in project(cur,plan)['tareas'] if r['etapa']=='TEJIDO' and not r['propuesta']] if plan.get('origen')=='PEDIDOS' else card_entries(cur,plan_id)

@plan_bp.get('/datos')
@endpoint(admin=True)
def data(conn,cur,user):
    cur.execute('SELECT * FROM telar ORDER BY numero'); looms=cur.fetchall()
    cur.execute("SELECT user_id,nombre FROM usuario WHERE tipo='Trabajadora' ORDER BY nombre"); workers=cur.fetchall()
    cur.execute('SELECT plan_id,anio,inicio,dias_laborables,congelado_en,origen,trabajadoras_acabado,dias_despacho FROM programacion_anual ORDER BY anio DESC'); plans=cur.fetchall()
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
    source=d.get('origen','PEDIDOS')
    if source not in ('PEDIDOS','TARJETAS'):raise ValueError('Origen de programación no válido.')
    cur.execute('INSERT INTO programacion_anual(anio,inicio,dias_laborables,origen) VALUES (%s,%s,%s,%s)',(year,start,'0,1,2,3,4,5',source))
    return dict(mensaje='Programación creada.',plan_id=cur.lastrowid)

@plan_bp.get('/planes/<int:plan_id>')
@endpoint(admin=True)
def read(conn,cur,user,plan_id):
    p=load_plan(cur,plan_id)
    fixed=json.loads(p['cliente_snapshot']) if p['cliente_snapshot'] else None
    draft=project(cur,p,True) if not fixed and p.get('origen')=='PEDIDOS' else None
    return dict(empresa=project(cur,p),cliente=fixed or draft,cliente_borrador=bool(draft),congelado_en=p['congelado_en'])


@plan_bp.patch('/planes/<int:plan_id>/configuracion')
@endpoint(admin=True)
def configure_plan(conn,cur,user,plan_id):
    load_plan(cur,plan_id,True);d=request.get_json() or {}
    workers=int(number(d.get('trabajadoras_acabado'),'Trabajadoras de acabado',1,True))
    delay=int(number(d.get('dias_despacho',0),'Días adicionales para despacho',0,True))
    if workers>500 or delay>365:raise ValueError('Revisa la capacidad de acabado o el plazo de despacho.')
    cur.execute('UPDATE programacion_anual SET trabajadoras_acabado=%s,dias_despacho=%s WHERE plan_id=%s',(workers,delay,plan_id))
    return dict(mensaje='Capacidad de acabado guardada. La copia fija del cliente se conserva.')


@plan_bp.post('/planes/<int:plan_id>/generar')
@endpoint(admin=True)
def generate(conn,cur,user,plan_id):
    plan=load_plan(cur,plan_id,True)
    if plan.get('origen')!='PEDIDOS':raise ValueError('Esta programación histórica utiliza tarjetas.')
    count=pedidos.persist(cur,plan)
    return dict(mensaje=f'{count} tandas guardadas desde el pedido. Ya puedes ajustar sus telares, prioridades y turnos.')

@plan_bp.post('/planes/<int:plan_id>/cola')
@endpoint(admin=True)
def add(conn,cur,user,plan_id):
    plan=load_plan(cur,plan_id)
    if plan.get('origen')=='PEDIDOS':raise ValueError('Las cantidades se calculan desde el pedido y las prendas por lote. Guarda las tandas propuestas para ajustar sus telares y turnos.')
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
    plan=load_plan(cur,plan_id,True);d=request.get_json() or {}
    if plan.get('origen')=='PEDIDOS':return change_planned(cur,plan,item_id,d)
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


def change_planned(cur,plan,item_id,d):
    if not d or set(d)-{'direccion','telar_id','turnos'} or 'direccion' in d and len(d)>1:
        raise ValueError('Ajusta la prioridad, el telar o los turnos de la tanda.')
    cur.execute('''SELECT p.*,t.hito,t.prioridad,t.detalle_id FROM pieza_programada p
        JOIN tanda_programada t ON p.tanda_id=t.tanda_id WHERE p.item_id=%s AND t.plan_id=%s FOR UPDATE''',(item_id,plan['plan_id']))
    piece=cur.fetchone()
    if not piece:raise ValueError('Primero guarda la propuesta de tandas de este año.')
    if 'direccion' in d:
        if d['direccion'] not in ('subir','bajar'):raise ValueError('Selecciona subir o bajar.')
        cur.execute('''SELECT DISTINCT t.tanda_id,t.prioridad FROM tanda_programada t JOIN pieza_programada p ON p.tanda_id=t.tanda_id
            WHERE t.plan_id=%s AND t.hito=%s AND p.telar_id=%s ORDER BY t.prioridad,t.tanda_id''',(plan['plan_id'],piece['hito'],piece['telar_id']))
        group=cur.fetchall();index=next(i for i,r in enumerate(group) if r['tanda_id']==piece['tanda_id'])
        other=index+(-1 if d['direccion']=='subir' else 1)
        if 0<=other<len(group):
            first,second=group[index],group[other]
            cur.execute('UPDATE tanda_programada SET prioridad=%s WHERE tanda_id=%s',(second['prioridad'],first['tanda_id']))
            cur.execute('UPDATE tanda_programada SET prioridad=%s WHERE tanda_id=%s',(first['prioridad'],second['tanda_id']))
    else:
        loom_id=int(number(d.get('telar_id',piece['telar_id']),'Telar',1,True))
        cur.execute('SELECT tamano FROM telar WHERE telar_id=%s AND activo=1',(loom_id,));loom=cur.fetchone()
        if not loom:raise ValueError('Selecciona un telar activo.')
        cur.execute('''SELECT t.tamano_telar_requerido FROM detalle_orden d JOIN combinacion_prenda c ON c.combina_id=d.combina_id
            JOIN modelo_prenda m ON m.modelo_id=c.modelo_id JOIN tipo_prenda t ON t.tipo_id=m.tipo_id WHERE d.detalle_id=%s''',(piece['detalle_id'],))
        validate_loom_compatibility(cur.fetchone()['tamano_telar_requerido'],loom['tamano'])
        cur.execute('SELECT item_id FROM pieza_programada WHERE tanda_id=%s AND item_id<>%s AND telar_id=%s',(piece['tanda_id'],item_id,loom_id))
        if cur.fetchone():raise ValueError('Las caras del poncho deben trabajar simultáneamente en dos telares distintos.')
        shifts,_,_=assigned_workers(cur,plan['plan_id'],loom_id,d.get('turnos',piece['turnos']))
        cur.execute('UPDATE pieza_programada SET telar_id=%s,turnos=%s WHERE item_id=%s',(loom_id,shifts,item_id))
    return dict(mensaje='Programación interna recalculada. Las caras del poncho siguen sincronizadas y la copia fija se conserva.')

@plan_bp.post('/planes/<int:plan_id>/congelar')
@endpoint(admin=True)
def freeze(conn,cur,user,plan_id):
    plan=load_plan(cur,plan_id,True)
    if plan['cliente_snapshot']: raise ValueError('La versión del cliente ya está congelada y no se modifica.')
    if plan.get('origen')=='PEDIDOS':pedidos.persist(cur,plan)
    snapshot=project(cur,plan,True)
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
        finish_key='despacho_previsto' if plan.get('origen')=='PEDIDOS' else 'fin_tejido'
        ready=bool(lots) and all(r[finish_key] for r in lots)
        periods={key:sum(r['cantidad'] for r in lots if r[finish_key] and period['inicio']<=r[finish_key]<=period['fin']) if ready else None for key,period in calendar['periodos'].items()}
        pending=('Completar capacidad, telares y estándares para prever el despacho' if plan.get('origen')=='PEDIDOS' else 'Completar telares, trabajadoras y estándares de las tarjetas') if not ready else ('Faltan tandas del pedido' if plan.get('origen')=='PEDIDOS' else f'Faltan tarjetas de planta para {detail["cantidad_solicitada"]-planned} prendas') if planned<detail['cantidad_solicitada'] else None
        rows.append(dict(producto=detail['producto'],solicitadas=detail['cantidad_solicitada'],programadas=planned,
            telares=sorted({r['telar'] for r in tasks if r['telar']}),trabajadoras=sorted({name for r in tasks for name in [r['trabajadora_1_nombre'],r['trabajadora_2_nombre']] if name}),
            meta_tejido=std['meta_tejido_diaria'] if std else None,meta_acabado=std['meta_acabado_diaria'] if std else None,
            unidad_tejido='caras A+B' if 'poncho' in detail['tipo_nombre'].lower() else 'prendas',pendiente=pending,**periods))
    return dict(pedido=order,calendario=calendar,filas=rows,origen=plan.get('origen'),
        formula=('Tandas desde la cantidad solicitada y prendas por lote. Tejido por cara = techo((remetido + cantidad / meta por jornada) / turnos); caras A/B simultáneas. Después se reserva capacidad de acabado y plazo de despacho.' if plan.get('origen')=='PEDIDOS' else 'Días por tarjeta blanca = techo((días de remetido + piezas de la tarjeta / meta por jornada) / turnos). Un poncho completo reúne su cara A y su cara B.'))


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
        cur.execute('''SELECT t.tamano_telar_requerido FROM pieza_programada pp JOIN tanda_programada q ON q.tanda_id=pp.tanda_id
            JOIN detalle_orden d ON q.detalle_id=d.detalle_id JOIN combinacion_prenda c ON d.combina_id=c.combina_id
            JOIN modelo_prenda m ON c.modelo_id=m.modelo_id JOIN tipo_prenda t ON m.tipo_id=t.tipo_id
            WHERE (pp.telar_id=%s OR pp.telar_base_id=%s) AND t.tamano_telar_requerido IS NOT NULL''',(loom_id,loom_id))
        for planned in cur.fetchall():validate_loom_compatibility(planned['tamano_telar_requerido'],size)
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
