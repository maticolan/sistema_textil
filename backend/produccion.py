"""Flujo por tarjetas sobre la base ampliada. La conexión es independiente del legado."""
import os
import json
from functools import wraps
from decimal import Decimal, InvalidOperation
from datetime import date, datetime, timezone, timedelta
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
import mysql.connector

bp = Blueprint('produccion', __name__, url_prefix='/produccion')


def commit_data(conn,cur):
    cur.execute('UPDATE revision_datos SET version=version+1 WHERE id=1')
    conn.commit()

def number(value, label, minimum=Decimal('0'), integer=False):
    try:
        result = Decimal(str(value).replace(',', '.'))
        if not result.is_finite() or result < minimum or result > Decimal('99999999.99'):
            raise ValueError()
        if result != result.quantize(Decimal('0.01')) or (integer and result != int(result)):
            raise ValueError()
        return result
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError(f'{label}: ingresa un número válido de hasta dos decimales.')

def today():
    return datetime.now(timezone(timedelta(hours=-5))).date()

def jsonable(value):
    if isinstance(value, Decimal): return str(value)
    if isinstance(value, (date, datetime)): return value.isoformat()
    if isinstance(value, dict): return {k: jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)): return [jsonable(v) for v in value]
    return value

def connect():
    conn = mysql.connector.connect(host=os.getenv('DB_HOST', 'localhost'),
        user=os.getenv('DB_USER', 'root'), password=os.getenv('DB_PASSWORD') or '',
        database=os.getenv('DB_NAME', 'taller_textil_rosas_pruebas'))
    conn.time_zone = '-05:00'
    # Tras esperar el bloqueo de un rollo, leer los acumulados ya confirmados.
    conn.cmd_query('SET SESSION TRANSACTION ISOLATION LEVEL READ COMMITTED')
    return conn

def endpoint(admin=False, worker=False):
    def decorate(fn):
        @wraps(fn)
        @jwt_required()
        def run(*args, **kwargs):
            conn = None
            cursor = None
            try:
                conn = connect(); cursor = conn.cursor(dictionary=True)
                cursor.execute('SELECT user_id, tipo FROM usuario WHERE user_id=%s', (get_jwt_identity(),))
                user = cursor.fetchone()
                if not user or (admin and user['tipo'] != 'Admin') or (worker and user['tipo'] != 'Trabajadora'):
                    return jsonify(estado='error', mensaje='No tienes permiso para esta acción.'), 403
                result = fn(conn, cursor, user, *args, **kwargs)
                if request.method in ('POST','PATCH','PUT','DELETE'): commit_data(conn,cursor)
                else: conn.commit()
                return jsonify(jsonable(dict(estado='exito', **(result or {}))))
            except ValueError as exc:
                if conn: conn.rollback()
                return jsonify(estado='error', mensaje=str(exc)), 400
            except mysql.connector.IntegrityError:
                if conn: conn.rollback()
                return jsonify(estado='error', mensaje='El número ya existe o la relación de datos no es válida.'), 409
            except mysql.connector.Error:
                if conn: conn.rollback()
                return jsonify(estado='error', mensaje='No se pudo consultar producción. Revisa la conexión y la migración de la base de pruebas.'), 503
            finally:
                if cursor: cursor.close()
                if conn: conn.close()
        return run
    return decorate

def standard(cur, combina_id, day, parte="UNICA"):
    if parte != "UNICA" and is_poncho(cur, combina_id): parte = "UNICA"
    cur.execute('SELECT * FROM estandar_combinacion WHERE combina_id=%s AND vigente_desde<=%s AND parte=%s ORDER BY vigente_desde DESC LIMIT 1', (combina_id, day, parte))
    return cur.fetchone()

@bp.get('/sesion')
@endpoint()
def session(conn,cur,user):
    cur.execute('SELECT nombre FROM usuario WHERE user_id=%s',(user['user_id'],))
    from flask import g
    return dict(nombre=cur.fetchone()['nombre'],rol=user['tipo'],requiere_cambio_clave=bool(g.actor['requiere_cambio_clave']))


@bp.get('/actualizacion')
@endpoint()
def revision(conn,cur,user):
    cur.execute('SELECT version FROM revision_datos WHERE id=1')
    row=cur.fetchone()
    if not row: raise ValueError('Falta inicializar la revisión de datos.')
    return dict(version=str(row['version']),fecha=today())

def order_catalog(cur):
    cur.execute("SELECT orden_id,numero_orden,anio FROM orden_produccion WHERE estado='Activo'")
    ordenes=cur.fetchall()
    cur.execute('''SELECT d.*, o.numero_orden,o.anio, CONCAT(t.cod_prefijo,m.nombre,'-',c.nombre) producto,
        (SELECT COALESCE(SUM(tp.total_piezas_tejer),0) FROM tarjeta_produccion tp WHERE tp.detalle_id=d.detalle_id) asignadas
        FROM detalle_orden d JOIN orden_produccion o ON d.orden_id=o.orden_id
        JOIN combinacion_prenda c ON d.combina_id=c.combina_id
        JOIN modelo_prenda m ON c.modelo_id=m.modelo_id JOIN tipo_prenda t ON m.tipo_id=t.tipo_id
        WHERE o.estado='Activo' ORDER BY o.numero_orden,producto''')
    detalles = cur.fetchall()
    cur.execute('''SELECT c.combina_id,m.modelo_id,m.nombre modelo_nombre,t.tipo_id,t.nombre tipo_nombre,t.tamano_telar_requerido,
        CONCAT(t.cod_prefijo,m.nombre,'-',c.nombre) producto
        FROM combinacion_prenda c JOIN modelo_prenda m ON c.modelo_id=m.modelo_id
        JOIN tipo_prenda t ON m.tipo_id=t.tipo_id ORDER BY producto''')
    combinaciones = cur.fetchall()
    return dict(ordenes=ordenes,detalles=detalles,combinaciones=combinaciones)


@bp.get('/pedidos')
@endpoint(admin=True)
def orders(conn,cur,user):
    return order_catalog(cur)


@bp.get('/datos')
@endpoint()
def datos(conn,cur,user):
    catalog=order_catalog(cur)
    ordenes,detalles,combinaciones=(catalog[k] for k in ('ordenes','detalles','combinaciones'))
    cur.execute('''SELECT tp.*,l.numero telar_numero,l.nombre telar_nombre,l.tamano telar_tamano, d.orden_id,d.combina_id, o.numero_orden,o.anio, CONCAT(t.cod_prefijo,m.nombre,'-',c.nombre) producto,
        COALESCE((SELECT SUM(r.cantidad_procesada) FROM registro_proceso r
          JOIN tarjeta_proceso ps ON r.tarjeta_proceso_id=ps.tarjeta_proceso_id
          JOIN proceso p ON ps.proceso_id=p.proceso_id WHERE ps.tarjeta_id=tp.tarjeta_id AND p.codigo='TEJIDO'),0) tejidas
        FROM tarjeta_produccion tp LEFT JOIN telar l ON tp.telar_id=l.telar_id JOIN detalle_orden d ON tp.detalle_id=d.detalle_id
        JOIN orden_produccion o ON d.orden_id=o.orden_id JOIN combinacion_prenda c ON d.combina_id=c.combina_id
        JOIN modelo_prenda m ON c.modelo_id=m.modelo_id JOIN tipo_prenda t ON m.tipo_id=t.tipo_id ORDER BY tp.tarjeta_id DESC''')
    tarjetas = cur.fetchall()
    for tarjeta in tarjetas:
        tarjeta['tejidas'] = woven(cur, tarjeta['tarjeta_id'])
        tarjeta['acabadas'] = finished_available(cur, tarjeta['tarjeta_id'],today())
        cur.execute("""SELECT COUNT(*) jornadas,COUNT(DISTINCT DATE(r.fecha_hora)) dias,MIN(DATE(r.fecha_hora)) inicio
            FROM registro_proceso r JOIN tarjeta_proceso ps ON r.tarjeta_proceso_id=ps.tarjeta_proceso_id
            JOIN proceso p ON ps.proceso_id=p.proceso_id WHERE ps.tarjeta_id=%s AND p.codigo='REMETIDO'""",(tarjeta['tarjeta_id'],))
        tarjeta['remetido']=cur.fetchone()
        std=standard(cur,tarjeta['combina_id'],today())
        tarjeta['remetido']['dias_estandar']=std['dias_remetido'] if std else None
    cur.execute('''SELECT b.*,l.numero telar_numero,l.nombre telar_nombre,l.tamano telar_tamano,
        COALESCE(SUM(r.cantidad_procesada),0) tejidas FROM tarjeta_blanca b
        LEFT JOIN telar l ON b.telar_id=l.telar_id
        LEFT JOIN registro_proceso r ON b.blanca_id=r.blanca_id GROUP BY b.blanca_id''')
    blancas=cur.fetchall()
    cur.execute('SELECT * FROM proceso WHERE activo=1 ORDER BY orden_referencia')
    procesos = cur.fetchall()
    cur.execute('SELECT * FROM estandar_combinacion ORDER BY vigente_desde DESC, estandar_id DESC')
    estandares = cur.fetchall()
    clause, params = ('', ()) if user['tipo']=='Admin' else ('WHERE r.user_id=%s', (user['user_id'],))
    cur.execute('''SELECT r.*, p.nombre proceso,p.codigo,tp.numero_tarjeta,u.nombre trabajadora, b.numero numero_blanca,b.parte
        FROM registro_proceso r JOIN tarjeta_proceso ps ON r.tarjeta_proceso_id=ps.tarjeta_proceso_id
        JOIN proceso p ON ps.proceso_id=p.proceso_id JOIN tarjeta_produccion tp ON ps.tarjeta_id=tp.tarjeta_id
        JOIN usuario u ON r.user_id=u.user_id LEFT JOIN tarjeta_blanca b ON r.blanca_id=b.blanca_id ''' + clause + ' ORDER BY r.registro_id DESC LIMIT 100', params)
    registros=cur.fetchall()
    cur.execute('''SELECT ps.tarjeta_id,ps.proceso_id,ps.estado,ps.fecha_fin,
        COALESCE(SUM(r.cantidad_procesada),0) cantidad FROM tarjeta_proceso ps
        LEFT JOIN registro_proceso r ON ps.tarjeta_proceso_id=r.tarjeta_proceso_id
        GROUP BY ps.tarjeta_proceso_id''')
    avances=cur.fetchall()
    workers=[]
    if user['tipo']=='Admin':
        cur.execute("SELECT user_id,nombre FROM usuario WHERE tipo='Trabajadora' ORDER BY nombre")
        workers=cur.fetchall()
    cur.execute('SELECT * FROM telar WHERE activo=1 ORDER BY numero')
    return dict(fecha_actual=today(),telares=cur.fetchall(),ordenes=ordenes,detalles=detalles, combinaciones=combinaciones,tarjetas=tarjetas,
        procesos=procesos,estandares=estandares,registros=registros,avances=avances,blancas=blancas,trabajadoras=workers)

@bp.post('/estandares')
@endpoint(admin=True)
def save_standard(conn, cur, user):
    d=request.get_json() or {}
    meta=number(d.get('meta_tejido_diaria'), 'Meta diaria', Decimal('.01')) if d.get('meta_tejido_diaria') not in (None,'') else None
    days=number(d.get('dias_remetido'), 'Días de remetido') if d.get('dias_remetido') not in (None,'') else None
    units=number(d.get('unidades_por_lote'), 'Prendas por lote', Decimal('1'), True) if d.get('unidades_por_lote') not in (None,'') else None
    try: start=date.fromisoformat(d.get('vigente_desde',''))
    except (ValueError, TypeError): raise ValueError('Indica una fecha de vigencia válida.')
    parte=d.get('parte','UNICA')
    if parte!='UNICA': raise ValueError('La meta de ponchos es conjunta: caras A y B por jornada de 8 horas.')
    validate_part(cur,d.get('combina_id'),parte,allow_unica=True)
    if meta is None and (not is_poncho(cur,d.get('combina_id')) or parte!='UNICA'): raise ValueError('Falta la meta diaria de tejido para esta parte.')
    acabado=number(d['meta_acabado_diaria'],'Meta diaria de acabado',Decimal('.01')) if d.get('meta_acabado_diaria') not in (None,'') else None
    minutos=number(d['minutos_acabado_prenda'],'Minutos estándar por prenda',Decimal('.01')) if d.get('minutos_acabado_prenda') not in (None,'') else None
    cur.execute('''INSERT INTO estandar_combinacion (combina_id,meta_tejido_diaria,dias_remetido,unidades_por_lote,vigente_desde,parte,meta_acabado_diaria,minutos_acabado_prenda)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s)''', (d.get('combina_id'),meta,days,units,start,parte,acabado,minutos))
    return dict(mensaje='Estándar guardado. Los registros anteriores conservan su meta aplicada.')

@bp.post('/detalles')
@endpoint(admin=True)
def save_detail(conn, cur, user):
    d=request.get_json() or {}
    qty=number(d.get('cantidad'), 'Cantidad del pedido', Decimal('1'),True)
    cur.execute('SELECT orden_id FROM orden_produccion WHERE orden_id=%s AND estado=%s FOR UPDATE', (d.get('orden_id'),'Activo'))
    if not cur.fetchone(): raise ValueError('Selecciona una orden activa.')
    cur.execute('SELECT detalle_id FROM detalle_orden WHERE orden_id=%s AND combina_id=%s', (d.get('orden_id'),d.get('combina_id')))
    if cur.fetchone(): raise ValueError('Esta combinación ya tiene una línea de pedido en la orden.')
    cur.execute('INSERT INTO detalle_orden (orden_id,combina_id,cantidad_solicitada) VALUES (%s,%s,%s)', (d.get('orden_id'),d.get('combina_id'),qty))
    return dict(mensaje='Línea de pedido creada.')

@bp.post('/pedidos/<int:order_id>/cantidades')
@endpoint(admin=True)
def save_order_quantities(conn,cur,user,order_id):
    lines=(request.get_json() or {}).get('lineas')
    if not isinstance(lines,list) or not lines or len(lines)>100:
        raise ValueError('Agrega entre 1 y 100 combinaciones al pedido.')
    normalized={}
    for line in lines:
        if not isinstance(line,dict):raise ValueError('Cada línea debe indicar una combinación y su cantidad.')
        combination=int(number(line.get('combina_id'),'Combinación',1,True))
        if combination in normalized:raise ValueError('No repitas la misma combinación en el formulario.')
        normalized[combination]=number(line.get('cantidad'),'Cantidad solicitada',1,True)
    cur.execute("SELECT orden_id FROM orden_produccion WHERE orden_id=%s AND estado='Activo' FOR UPDATE",(order_id,))
    if not cur.fetchone():raise ValueError('Selecciona un pedido activo.')
    checked=[]
    for combination,qty in sorted(normalized.items()):
        cur.execute('SELECT combina_id FROM combinacion_prenda WHERE combina_id=%s',(combination,))
        if not cur.fetchone():raise ValueError('Una de las combinaciones no existe.')
        cur.execute('SELECT detalle_id FROM detalle_orden WHERE orden_id=%s AND combina_id=%s FOR UPDATE',(order_id,combination))
        row=cur.fetchone()
        if row:
            cur.execute('SELECT COALESCE(SUM(total_piezas_tejer),0) n FROM tarjeta_produccion WHERE detalle_id=%s',(row['detalle_id'],))
            if qty<cur.fetchone()['n']:
                raise ValueError('La cantidad solicitada no puede ser menor que las prendas ya asignadas a tarjetas.')
        checked.append((combination,qty,row['detalle_id'] if row else None))
    for combination,qty,detail_id in checked:
        if detail_id:
            cur.execute('UPDATE detalle_orden SET cantidad_solicitada=%s WHERE detalle_id=%s',(qty,detail_id))
        else:
            cur.execute('INSERT INTO detalle_orden(orden_id,combina_id,cantidad_solicitada) VALUES (%s,%s,%s)',(order_id,combination,qty))
    return dict(mensaje='Cantidades del pedido guardadas.')


@bp.post('/tarjetas')
@endpoint(admin=True)
def create_card(conn, cur, user):
    d=request.get_json() or {}
    if d.get('urdido_completo') is not True: raise ValueError('Debes confirmar que el urdido del rollo está completo.')
    num=str(d.get('numero_tarjeta','')).strip()
    planta=str(d.get('planta','')).strip()
    if not num or len(num)>20 or not planta or len(planta)>80: raise ValueError('Indica un número de tarjeta (hasta 20 caracteres) y una planta (hasta 80).')
    qty=number(d.get('unidades'),'Prendas del rollo',Decimal('1'),True)
    try: day=date.fromisoformat(d.get('fecha_urdido',''))
    except (ValueError, TypeError): raise ValueError('Indica la fecha de término de urdido.')
    if day>today(): raise ValueError('El urdido no puede haberse completado en una fecha futura.')
    cur.execute('SELECT * FROM detalle_orden WHERE detalle_id=%s FOR UPDATE', (d.get('detalle_id'),))
    detail=cur.fetchone()
    if not detail: raise ValueError('Selecciona una línea de pedido.')
    cur.execute('SELECT COALESCE(SUM(total_piezas_tejer),0) asignadas FROM tarjeta_produccion WHERE detalle_id=%s', (detail['detalle_id'],))
    if cur.fetchone()['asignadas']+qty>detail['cantidad_solicitada']: raise ValueError('Las prendas asignadas a los rollos excederían el pedido.')
    external=d.get('tejido_externo',False)
    if not isinstance(external,bool): raise ValueError('Indica si el tejido se realiza en otra planta.')
    parts=['A','B'] if is_poncho(cur,detail['combina_id']) else ['UNICA']
    looms=part_looms(cur,detail['combina_id'],d,parts,external)
    loom=looms.get('UNICA')
    cur.execute('''INSERT INTO tarjeta_produccion (numero_tarjeta,detalle_id,unidades,total_piezas_tejer,planta,fecha_urdido,responsable_urdido,telar_id,tejido_externo)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)''', (num,detail['detalle_id'],qty,qty,planta,day,user['user_id'],loom,external))
    card_id=cur.lastrowid
    for part in parts:
        key='numero_blanca' if part=='UNICA' else 'numero_blanca_'+part.lower()
        white=str(d.get(key,'')).strip()
        if not white or len(white)>20: raise ValueError('Ingresa el número de tarjeta blanca para '+part+' (hasta 20 caracteres).')
        cur.execute('INSERT INTO tarjeta_blanca(tarjeta_id,numero,parte,telar_id) VALUES (%s,%s,%s,%s)',(card_id,white,part,looms[part]))
    cur.execute('''INSERT INTO tarjeta_proceso (tarjeta_id,proceso_id,orden_paso,estado,fecha_fin)
        SELECT %s,proceso_id,orden_referencia,IF(codigo='URDIDO','COMPLETO','PENDIENTE'),
        IF(codigo='URDIDO',%s,NULL) FROM proceso WHERE activo=1''',(card_id,day))
    return dict(mensaje='Tarjeta creada para el rollo con urdido completo.',tarjeta_id=card_id)


def card_loom(cur,combination,loom_id,external=False):
    if external:
        if loom_id not in (None,''): raise ValueError('Un lote de otra planta no utiliza un telar de esta planta.')
        return None
    key=int(number(loom_id,'Telar',1,True))
    cur.execute('SELECT tamano FROM telar WHERE telar_id=%s AND activo=1 LOCK IN SHARE MODE',(key,))
    loom=cur.fetchone()
    if not loom: raise ValueError('Selecciona un telar activo para este rollo.')
    cur.execute('''SELECT t.tamano_telar_requerido FROM combinacion_prenda c
        JOIN modelo_prenda m ON c.modelo_id=m.modelo_id JOIN tipo_prenda t ON m.tipo_id=t.tipo_id WHERE c.combina_id=%s''',(combination,))
    from planificacion import validate_loom_compatibility
    validate_loom_compatibility(cur.fetchone()['tamano_telar_requerido'],loom['tamano'])
    return key


def part_looms(cur,combination,data,parts,external=False):
    if parts==['UNICA']:
        if any(data.get(key) not in (None,'') for key in ('telar_a_id','telar_b_id')):
            raise ValueError('Esta prenda tiene una sola pieza: selecciona el telar del rollo.')
        return {'UNICA':card_loom(cur,combination,data.get('telar_id'),external)}
    if data.get('telar_id') not in (None,''):
        raise ValueError('El poncho necesita un telar para la cara A y otro para la cara B.')
    if external:
        return {part:card_loom(cur,combination,data.get('telar_'+part.lower()+'_id'),True) for part in parts}
    if any(data.get(key) in (None,'') for key in ('telar_a_id','telar_b_id')):
        raise ValueError('Selecciona los dos telares del poncho: uno para la cara A y otro para la cara B.')
    selected={part:int(number(data['telar_'+part.lower()+'_id'],'Telar de la cara '+part,1,True)) for part in parts}
    if len(set(selected.values()))!=2:
        raise ValueError('Las caras A y B del poncho deben tener dos telares distintos.')
    # Bloquear los recursos en orden para evitar ciclos entre asignaciones.
    for key in sorted(selected.values()):card_loom(cur,combination,key)
    return selected


@bp.patch('/tarjetas/<int:card_id>/telar')
@endpoint(admin=True)
def assign_card_loom(conn,cur,user,card_id):
    cur.execute('''SELECT tp.*,d.combina_id FROM tarjeta_produccion tp JOIN detalle_orden d ON tp.detalle_id=d.detalle_id
        WHERE tp.tarjeta_id=%s FOR UPDATE''',(card_id,))
    card=cur.fetchone()
    if not card or card['estado']!='ACTIVA': raise ValueError('Selecciona un lote activo.')
    if card['tejido_externo']: raise ValueError('Este lote se teje en otra planta.')
    parts=['A','B'] if is_poncho(cur,card['combina_id']) else ['UNICA']
    looms=part_looms(cur,card['combina_id'],request.get_json() or {},parts)
    cur.execute('SELECT parte,telar_id FROM tarjeta_blanca WHERE tarjeta_id=%s FOR UPDATE',(card_id,))
    whites=cur.fetchall()
    if {row['parte'] for row in whites}!=set(parts):raise ValueError('Las tarjetas blancas del lote no corresponden a sus piezas de tejido.')
    for row in whites:
        if row['telar_id'] and row['telar_id']!=looms[row['parte']]:
            raise ValueError('Esta tarjeta blanca ya tiene un telar asignado. Conserva su trazabilidad.')
    if parts==['UNICA'] and card['telar_id'] and card['telar_id']!=looms['UNICA']:
        raise ValueError('El lote ya tiene un telar asignado. Conserva su trazabilidad.')
    for part,key in looms.items():cur.execute('UPDATE tarjeta_blanca SET telar_id=%s WHERE tarjeta_id=%s AND parte=%s',(key,card_id,part))
    cur.execute('UPDATE tarjeta_produccion SET telar_id=%s WHERE tarjeta_id=%s',(looms.get('UNICA'),card_id))
    from seguridad import audit
    audit(cur,'asignar_telar_lote',user['user_id'])
    return dict(mensaje='Telar asignado al lote.')

@bp.patch('/procesos/<int:process_id>')
@endpoint(admin=True)
def rule(conn,cur,user,process_id):
    d=request.get_json() or {}
    if not isinstance(d.get('requiere_lote_completo'),bool): raise ValueError('La regla debe ser verdadera o falsa.')
    cur.execute('UPDATE proceso SET requiere_lote_completo=%s WHERE proceso_id=%s AND etapa IN (%s,%s)',(d['requiere_lote_completo'],process_id,'ACABADO','FINAL'))
    if not cur.rowcount: raise ValueError('No se pudo actualizar la regla de acabado.')
    return dict(mensaje='Regla de acabado actualizada.')

@bp.post('/registros')
@endpoint(worker=True)
def save_record(conn, cur, user):
    d=request.get_json() or {}
    # La tarjeta serializa registros y evita que dos capturas superen su objetivo.
    cur.execute('SELECT tp.*,det.combina_id FROM tarjeta_produccion tp JOIN detalle_orden det ON tp.detalle_id=det.detalle_id WHERE tp.tarjeta_id=%s FOR UPDATE',(d.get('tarjeta_id'),))
    card=cur.fetchone()
    if not card or card['estado']!='ACTIVA': raise ValueError('Selecciona una tarjeta activa.')
    if not card['total_piezas_tejer']: raise ValueError('La tarjeta necesita una cantidad objetivo.')
    cur.execute('SELECT ps.*,p.codigo,p.etapa,p.requiere_lote_completo FROM tarjeta_proceso ps JOIN proceso p ON ps.proceso_id=p.proceso_id WHERE ps.tarjeta_id=%s AND p.proceso_id=%s AND p.activo=1',(card['tarjeta_id'],d.get('proceso_id')))
    step=cur.fetchone()
    if not step or step['codigo'] not in ('REMETIDO','TEJIDO','ACABADO'): raise ValueError('Selecciona tejido, remetido o prendas acabadas. Los procesos de acabado son información opcional.')
    if step['estado']=='COMPLETO': raise ValueError('Este proceso ya está completo para el rollo.')
    try: day=date.fromisoformat(d.get('fecha',''))
    except (ValueError, TypeError): raise ValueError('Indica una fecha válida.')
    if day!=today(): raise ValueError('Las trabajadoras solo pueden registrar el trabajo de hoy (hora de Perú). Solicita al administrador corregir un registro si hubo una equivocación.')
    if day>today() or not card['fecha_urdido'] or day<card['fecha_urdido']: raise ValueError('La fecha debe estar entre el término del urdido y hoy.')
    qty=number(d.get('cantidad',0),'Cantidad')
    cur.execute('''SELECT p.codigo,ps.estado,ps.fecha_fin,COALESCE(SUM(r.cantidad_procesada),0) cantidad
        FROM tarjeta_proceso ps JOIN proceso p ON ps.proceso_id=p.proceso_id
        LEFT JOIN registro_proceso r ON r.tarjeta_proceso_id=ps.tarjeta_proceso_id
        WHERE ps.tarjeta_id=%s GROUP BY ps.tarjeta_proceso_id''',(card['tarjeta_id'],))
    progress={row['codigo']:row for row in cur.fetchall()}
    rem=progress.get('REMETIDO',{})
    if step['codigo']=='TEJIDO' and (rem.get('estado')!='COMPLETO' or rem.get('fecha_fin').date()>day):
        raise ValueError('Primero registra y completa el remetido del rollo. Puede ser el mismo día.')
    tejido=progress.get('TEJIDO',{})
    if step['codigo']!='REMETIDO' and qty<=0: raise ValueError('La cantidad debe ser mayor a cero.')
    if step['codigo']=='REMETIDO' and qty!=0: raise ValueError('El remetido se registra como avance del proceso; registra cantidad cero.')
    blanca=None
    parte='UNICA'
    previous=progress.get(step['codigo'],{}).get('cantidad',Decimal(0))
    if step['codigo']=='TEJIDO':
        cur.execute('SELECT * FROM tarjeta_blanca WHERE blanca_id=%s AND tarjeta_id=%s',(d.get('blanca_id'),card['tarjeta_id']))
        blanca=cur.fetchone()
        if not blanca: raise ValueError('Selecciona la tarjeta blanca y la parte que estás tejiendo.')
        parte=blanca['parte']
        cur.execute('SELECT COALESCE(SUM(cantidad_procesada),0) n FROM registro_proceso WHERE blanca_id=%s',(blanca['blanca_id'],))
        previous=cur.fetchone()['n']
    accumulated=previous+qty
    if accumulated>card['total_piezas_tejer']: raise ValueError('El acumulado del proceso excedería las prendas del rollo.')
    if step['codigo']=='ACABADO' and accumulated>woven(cur,card['tarjeta_id'],day): raise ValueError('La cantidad acabada no puede superar las prendas tejidas disponibles en esa fecha.')
    complete=(d.get('completar') is True) if step['codigo']=='REMETIDO' else accumulated==card['total_piezas_tejer']
    shift=int(number(d.get('turno',1),'Turno',1,True))
    if shift not in (1,2): raise ValueError('El turno debe ser 1 o 2.')
    if step['codigo']=='REMETIDO':
        cur.execute('SELECT registro_id FROM registro_proceso WHERE tarjeta_proceso_id=%s AND user_id=%s AND DATE(fecha_hora)=%s AND turno=%s LIMIT 1',(step['tarjeta_proceso_id'],user['user_id'],day,shift))
        if cur.fetchone():raise ValueError('Ya registraste remetido de este rollo en esa fecha y turno. Si hay un error, solicita una corrección al administrador.')
    std=standard(cur,card['combina_id'],day,parte)
    applied=std['meta_tejido_diaria'] if std and step['codigo']=='TEJIDO' else std['meta_acabado_diaria'] if std and step['etapa'] in ('ACABADO','FINAL') else None
    unit='caras' if step['codigo']=='TEJIDO' and is_poncho(cur,card['combina_id']) else 'prendas'
    cur.execute('''INSERT INTO registro_proceso (tarjeta_proceso_id,user_id,fecha_hora,cantidad_procesada,observaciones,meta_diaria_aplicada,dias_remetido_aplicados,completa_proceso,blanca_id,turno,unidad_meta,procesos_realizados)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)''', (step['tarjeta_proceso_id'],user['user_id'],datetime.combine(day,datetime.min.time()),qty,str(d.get('observaciones',''))[:2000],applied,std['dias_remetido'] if std else None,complete if step['codigo']=='REMETIDO' else False,blanca['blanca_id'] if blanca else None,shift,unit,optional_processes(cur,d.get('procesos_realizados',[]))))
    rebuild_card(cur,card)
    return dict(mensaje='Registro guardado. '+('Remetido terminado; ya se puede registrar tejido.' if complete and step['codigo']=='REMETIDO' else 'Jornada de remetido registrada. Puedes continuar otro día sin marcar el cierre.' if step['codigo']=='REMETIDO' else 'Avance actualizado.'))

@bp.get('/rendimiento')
@endpoint(admin=True)
def performance(conn,cur,user):
    cur.execute("""SELECT u.user_id,u.nombre trabajadora,DATE(r.fecha_hora) fecha,r.turno,r.unidad_meta unidad,
        CONCAT(t.cod_prefijo,m.nombre,'-',c.nombre) producto,p.codigo proceso,
        IF(r.unidad_meta='caras','A+B','UNICA') parte,
        SUM(COALESCE(r.cantidad_procesada,0)) cantidad,
        SUM(IF(b.parte='A',r.cantidad_procesada,0)) cantidad_a,
        SUM(IF(b.parte='B',r.cantidad_procesada,0)) cantidad_b,
        MAX(r.meta_diaria_aplicada) meta,
        CASE WHEN COUNT(r.meta_diaria_aplicada)=COUNT(*) AND MIN(r.meta_diaria_aplicada)>0
          THEN ROUND(SUM(r.cantidad_procesada/r.meta_diaria_aplicada)*100,2) ELSE NULL END rendimiento,
        CASE WHEN COUNT(r.meta_diaria_aplicada)=COUNT(*)
          THEN SUM(r.cantidad_procesada)-MAX(r.meta_diaria_aplicada) ELSE NULL END diferencia
        FROM registro_proceso r JOIN usuario u ON r.user_id=u.user_id
        LEFT JOIN tarjeta_blanca b ON r.blanca_id=b.blanca_id
        JOIN tarjeta_proceso ps ON r.tarjeta_proceso_id=ps.tarjeta_proceso_id
        JOIN proceso p ON ps.proceso_id=p.proceso_id JOIN tarjeta_produccion tp ON ps.tarjeta_id=tp.tarjeta_id
        JOIN detalle_orden d ON tp.detalle_id=d.detalle_id JOIN combinacion_prenda c ON d.combina_id=c.combina_id
        JOIN modelo_prenda m ON c.modelo_id=m.modelo_id JOIN tipo_prenda t ON m.tipo_id=t.tipo_id
        GROUP BY r.user_id,DATE(r.fecha_hora),r.turno,c.combina_id,p.proceso_id,r.unidad_meta
        ORDER BY fecha DESC,trabajadora,producto LIMIT 500""")
    return dict(rendimiento=cur.fetchall(),jornada_horas=8)


def rebuild_card(cur, card):
    """Recalcular estados después de corregir, sin invalidar procesos dependientes."""
    cur.execute('''SELECT ps.tarjeta_proceso_id,p.codigo,p.etapa,p.requiere_lote_completo
        FROM tarjeta_proceso ps JOIN proceso p ON ps.proceso_id=p.proceso_id
        WHERE ps.tarjeta_id=%s''', (card['tarjeta_id'],))
    steps=cur.fetchall()
    states={}
    for step in steps:
        if step['codigo']=='URDIDO': continue
        cur.execute('SELECT * FROM registro_proceso WHERE tarjeta_proceso_id=%s ORDER BY fecha_hora,registro_id', (step['tarjeta_proceso_id'],))
        rows=cur.fetchall()
        if step['codigo']=='REMETIDO':
            keys=[(r['user_id'],r['fecha_hora'].date(),r['turno']) for r in rows]
            if len(keys)!=len(set(keys)):raise ValueError('La corrección duplicaría una jornada de remetido de la misma trabajadora.')
        total=sum((r['cantidad_procesada'] or Decimal(0) for r in rows),Decimal(0))
        if step['codigo']=='TEJIDO':
            by_white=white_totals(cur,card['tarjeta_id'])
            if any(w['cantidad']>card['total_piezas_tejer'] for w in by_white): raise ValueError('La cantidad excede el objetivo de una parte del rollo.')
            total=min((w['cantidad'] for w in by_white),default=Decimal(0))
        if total>card['total_piezas_tejer']:
            raise ValueError('La corrección excedería las prendas del rollo.')
        if any(r['fecha_hora'].date()<card['fecha_urdido'] for r in rows):
            raise ValueError('La corrección dejaría registros anteriores al urdido.')
        complete=any(r['completa_proceso'] for r in rows) if step['codigo']=='REMETIDO' else total==card['total_piezas_tejer']
        finish=max((r['fecha_hora'] for r in rows if r['completa_proceso']),default=None) if step['codigo']=='REMETIDO' else (rows[-1]['fecha_hora'] if rows and complete else None)
        states[step['codigo']]=dict(step=step,rows=rows,finish=finish,complete=complete)
    rem=states.get('REMETIDO',{})
    tejido=states.get('TEJIDO',{})
    if tejido.get('rows') and (not rem.get('finish') or tejido['rows'][0]['fecha_hora']<rem['finish']):
        raise ValueError('No se puede dejar tejido registrado antes de completar el remetido. Corrige primero los registros dependientes.')
    cur.execute('SELECT COALESCE(SUM(dd.cantidad),0) n FROM detalle_despacho dd WHERE dd.tarjeta_id=%s',(card['tarjeta_id'],))
    sent=cur.fetchone()['n']
    if sent and finished_available(cur,card['tarjeta_id'])<card['total_piezas_tejer']:
        raise ValueError('La corrección dejaría un lote despachado sin el acabado completo.')
    if sent>finished_available(cur,card['tarjeta_id']): raise ValueError('La corrección dejaría menos prendas acabadas que despachadas.')
    cur.execute('SELECT d.fecha,SUM(dd.cantidad) n FROM detalle_despacho dd JOIN despacho d ON dd.despacho_id=d.despacho_id WHERE dd.tarjeta_id=%s GROUP BY d.fecha ORDER BY d.fecha',(card['tarjeta_id'],))
    accumulated_sent=0
    for dispatch_day in cur.fetchall():
        accumulated_sent+=dispatch_day['n']
        if finished_available(cur,card['tarjeta_id'],dispatch_day['fecha'])<card['total_piezas_tejer']:
            raise ValueError('La corrección dejaría un despacho anterior al acabado completo del lote.')
        if accumulated_sent>finished_available(cur,card['tarjeta_id'],dispatch_day['fecha']): raise ValueError('La corrección dejaría un despacho anterior a las prendas acabadas disponibles.')
    for state in states.values():
        if state['step']['codigo']=='ACABADO':
            accumulated=Decimal(0)
            for record in state['rows']:
                accumulated+=record['cantidad_procesada']
                if accumulated>woven(cur,card['tarjeta_id'],record['fecha_hora'].date()): raise ValueError('La corrección dejaría prendas acabadas sin tejido disponible.')
        rows=state['rows']
        cur.execute('UPDATE tarjeta_proceso SET estado=%s,fecha_inicio=%s,fecha_fin=%s WHERE tarjeta_proceso_id=%s',
            ('COMPLETO' if state['complete'] else 'EN_PROCESO' if rows else 'PENDIENTE',rows[0]['fecha_hora'] if rows else None,state['finish'],state['step']['tarjeta_proceso_id']))
    cur.execute('UPDATE tarjeta_produccion SET fecha_inicio_tejido=%s,fecha_fin_tejido=%s WHERE tarjeta_id=%s',
        (tejido['rows'][0]['fecha_hora'] if tejido.get('rows') else None,tejido.get('finish'),card['tarjeta_id']))

@bp.patch('/registros/<int:record_id>')
@endpoint(admin=True)
def correct_record(conn,cur,user,record_id):
    d=request.get_json() or {}
    reason=str(d.get('motivo','')).strip()
    if not reason or len(reason)>500: raise ValueError('Indica el motivo de la corrección (hasta 500 caracteres).')
    # Buscar la tarjeta, bloquearla y volver a leer el registro bajo ese bloqueo.
    cur.execute('SELECT ps.tarjeta_id FROM registro_proceso r JOIN tarjeta_proceso ps ON r.tarjeta_proceso_id=ps.tarjeta_proceso_id WHERE r.registro_id=%s',(record_id,))
    link=cur.fetchone()
    if not link: raise ValueError('El registro no existe.')
    cur.execute('SELECT tp.*,d.combina_id FROM tarjeta_produccion tp JOIN detalle_orden d ON tp.detalle_id=d.detalle_id WHERE tp.tarjeta_id=%s FOR UPDATE',(link['tarjeta_id'],))
    card=cur.fetchone()
    cur.execute('SELECT r.*,p.codigo,p.etapa FROM registro_proceso r JOIN tarjeta_proceso ps ON r.tarjeta_proceso_id=ps.tarjeta_proceso_id JOIN proceso p ON ps.proceso_id=p.proceso_id WHERE r.registro_id=%s FOR UPDATE',(record_id,))
    old=cur.fetchone()
    try: day=date.fromisoformat(d.get('fecha',''))
    except (TypeError,ValueError): raise ValueError('Indica una fecha válida.')
    if day>today() or not card['fecha_urdido'] or day<card['fecha_urdido']:
        raise ValueError('La fecha debe estar entre el urdido y hoy.')
    qty=number(d.get('cantidad'),'Cantidad',Decimal(0) if old['codigo']=='REMETIDO' else Decimal('.01'))
    if old['codigo']=='REMETIDO' and qty!=0: raise ValueError('El remetido se registra con cantidad cero.')
    complete=d.get('completar') is True if old['codigo']=='REMETIDO' else bool(old['completa_proceso'])
    meta=old['meta_diaria_aplicada']; days=old['dias_remetido_aplicados']
    if day!=old['fecha_hora'].date():
        cur.execute('SELECT parte FROM tarjeta_blanca WHERE blanca_id=%s',(old['blanca_id'],))
        white=cur.fetchone()
        std=standard(cur,card['combina_id'],day,white['parte'] if white else 'UNICA')
        meta=std['meta_tejido_diaria'] if std and old['codigo']=='TEJIDO' else std['meta_acabado_diaria'] if std and old['etapa'] in ('ACABADO','FINAL') else None
        days=std['dias_remetido'] if std else None
    shift=int(number(d.get('turno',old['turno']),'Turno',1,True))
    if shift not in (1,2): raise ValueError('El turno debe ser 1 o 2.')
    cur.execute('''UPDATE registro_proceso SET turno=%s,fecha_hora=%s,cantidad_procesada=%s,observaciones=%s,
        completa_proceso=%s,meta_diaria_aplicada=%s,dias_remetido_aplicados=%s WHERE registro_id=%s''',
        (shift,datetime.combine(day,datetime.min.time()),qty,str(d.get('observaciones',''))[:2000],complete,meta,days,record_id))
    if 'procesos_realizados' in d and not isinstance(d['procesos_realizados'],str):
        cur.execute('UPDATE registro_proceso SET procesos_realizados=%s WHERE registro_id=%s',(optional_processes(cur,d['procesos_realizados']),record_id))
    rebuild_card(cur,card)
    cur.execute('SELECT * FROM registro_proceso WHERE registro_id=%s',(record_id,))
    new=cur.fetchone()
    cur.execute('INSERT INTO correccion_registro(registro_id,admin_id,motivo,anterior,nuevo) VALUES (%s,%s,%s,%s,%s)',
        (record_id,user['user_id'],reason,json.dumps(jsonable(old),ensure_ascii=False),json.dumps(jsonable(new),ensure_ascii=False)))
    return dict(mensaje='Corrección guardada. Los acumulados y el rendimiento se actualizaron.')

@bp.get('/panel')
@endpoint(admin=True)
def panel(conn,cur,user):
    # El histórico legacy no se migró a registro_proceso: se muestran ambos orígenes.
    cur.execute('''SELECT COALESCE(SUM(cantidad),0) total FROM (
        SELECT SUM(rp.cantidad_aprob) cantidad FROM registro_prod rp JOIN area a ON rp.area_id=a.area_id
          WHERE a.nombre LIKE '%Tejido%' AND DATE(rp.fecha_hora)=CURDATE()
        UNION ALL SELECT SUM(r.cantidad_procesada) FROM registro_proceso r
          JOIN tarjeta_proceso ps ON r.tarjeta_proceso_id=ps.tarjeta_proceso_id
          JOIN proceso p ON ps.proceso_id=p.proceso_id WHERE p.codigo='TEJIDO' AND DATE(r.fecha_hora)=CURDATE()
        ) diario''')
    daily=cur.fetchone()['total']
    cur.execute('''SELECT area,SUM(cantidad) total FROM (
        SELECT a.nombre area,rp.cantidad_aprob cantidad FROM registro_prod rp JOIN area a ON rp.area_id=a.area_id
          WHERE DATE(rp.fecha_hora)>=DATE_SUB(CURDATE(),INTERVAL 6 DAY)
        UNION ALL SELECT COALESCE(a.nombre,p.nombre) area,r.cantidad_procesada cantidad
          FROM registro_proceso r JOIN tarjeta_proceso ps ON r.tarjeta_proceso_id=ps.tarjeta_proceso_id
          JOIN proceso p ON ps.proceso_id=p.proceso_id LEFT JOIN area a ON p.area_id=a.area_id
          WHERE DATE(r.fecha_hora)>=DATE_SUB(CURDATE(),INTERVAL 6 DAY) AND p.codigo<>'REMETIDO'
        ) semanal GROUP BY area''')
    weekly=cur.fetchall()
    cur.execute('''SELECT u.nombre trabajadora,SUM(r.cantidad_aprob) aprobadas,SUM(r.cantidad_recha) rechazadas
        FROM registro_prod r JOIN usuario u ON r.user_id=u.user_id GROUP BY r.user_id''')
    quality=cur.fetchall()
    return dict(tejido_hoy=daily,avance_semanal=weekly,historico_calidad=quality)


def is_poncho(cur,combina_id):
    cur.execute("SELECT t.nombre FROM combinacion_prenda c JOIN modelo_prenda m ON c.modelo_id=m.modelo_id JOIN tipo_prenda t ON m.tipo_id=t.tipo_id WHERE c.combina_id=%s",(combina_id,))
    row=cur.fetchone()
    if not row: raise ValueError('La combinación no existe.')
    return 'poncho' in row['nombre'].lower()

def validate_part(cur,combina_id,parte,allow_unica=False):
    choices=['UNICA','A','B'] if is_poncho(cur,combina_id) and allow_unica else ['A','B'] if is_poncho(cur,combina_id) else ['UNICA']
    if parte not in choices: raise ValueError('Parte incorrecta para la combinación. Los ponchos se tejen como A y B.')

def white_totals(cur,card_id,day=None):
    clause=' AND DATE(r.fecha_hora)<=%s' if day else ''
    params=(day,card_id) if day else (card_id,)
    cur.execute("SELECT b.blanca_id,b.parte,COALESCE(SUM(r.cantidad_procesada),0) cantidad FROM tarjeta_blanca b LEFT JOIN registro_proceso r ON r.blanca_id=b.blanca_id"+clause+" WHERE b.tarjeta_id=%s GROUP BY b.blanca_id",params)
    return cur.fetchall()

def woven(cur,card_id,day=None):
    return min((w['cantidad'] for w in white_totals(cur,card_id,day)),default=Decimal(0))

@bp.post('/ordenes')
@endpoint(admin=True)
def create_order(conn,cur,user):
    d=request.get_json() or {};num=str(d.get('numero_orden','')).strip()
    year=int(number(d.get('anio'),'Año',2000,True))
    if not num or len(num)>20 or year>2200: raise ValueError('Ingresa número de pedido (hasta 20 caracteres) y año válido.')
    cur.execute('INSERT INTO orden_produccion(numero_orden,anio,estado) VALUES (%s,%s,%s)',(num,year,'Activo'))
    return dict(mensaje='Pedido registrado con su número.',orden_id=cur.lastrowid)

@bp.get('/despachos')
@endpoint()
def dispatches(conn,cur,user):
    cur.execute('''SELECT h.despacho_id,h.numero_parte,h.fecha,h.area,u.nombre responsable,
        t.numero_tarjeta,CONCAT(tp.cod_prefijo,m.nombre,'-',c.nombre) producto,o.numero_orden,
        SUM(IF(dd.almacen='A',dd.cantidad,0)) almacen_a,SUM(IF(dd.almacen='B',dd.cantidad,0)) almacen_b,
        SUM(IF(dd.almacen='C',dd.cantidad,0)) almacen_c,SUM(dd.cantidad) total
        FROM despacho h JOIN usuario u ON h.user_id=u.user_id JOIN detalle_despacho dd ON h.despacho_id=dd.despacho_id
        JOIN tarjeta_produccion t ON dd.tarjeta_id=t.tarjeta_id JOIN detalle_orden d ON t.detalle_id=d.detalle_id
        JOIN orden_produccion o ON d.orden_id=o.orden_id JOIN combinacion_prenda c ON d.combina_id=c.combina_id
        JOIN modelo_prenda m ON c.modelo_id=m.modelo_id JOIN tipo_prenda tp ON m.tipo_id=tp.tipo_id
        GROUP BY h.despacho_id,t.tarjeta_id ORDER BY h.despacho_id DESC LIMIT 200''')
    rows=cur.fetchall()
    cur.execute('''SELECT t.tarjeta_id,t.numero_tarjeta,t.total_piezas_tejer,o.numero_orden,
        CONCAT(tp.cod_prefijo,m.nombre,'-',c.nombre) producto,
        COALESCE((SELECT SUM(dd.cantidad) FROM detalle_despacho dd WHERE dd.tarjeta_id=t.tarjeta_id),0) despachadas
        FROM tarjeta_produccion t JOIN detalle_orden d ON t.detalle_id=d.detalle_id
        JOIN orden_produccion o ON d.orden_id=o.orden_id JOIN combinacion_prenda c ON d.combina_id=c.combina_id
        JOIN modelo_prenda m ON c.modelo_id=m.modelo_id JOIN tipo_prenda tp ON m.tipo_id=tp.tipo_id
        WHERE t.estado='ACTIVA' ORDER BY t.tarjeta_id DESC''')
    candidates=cur.fetchall();available=[]
    for card in candidates:
        total=card['total_piezas_tejer']
        if total and card['despachadas']<total and finished_available(cur,card['tarjeta_id'],today())>=total:
            available.append(dict(**card,disponibles=total-card['despachadas']))
    return dict(despachos=rows,tarjetas_disponibles=available)

@bp.post('/despachos')
@endpoint(worker=True)
def dispatch(conn,cur,user):
    d=request.get_json() or {};num=str(d.get('numero_parte','')).strip()
    if not num or len(num)>30: raise ValueError('Indica el número del parte (hasta 30 caracteres).')
    try: fecha=date.fromisoformat(d.get('fecha',''))
    except (ValueError,TypeError): raise ValueError('Selecciona la fecha del parte.')
    if fecha>today(): raise ValueError('La fecha de despacho no puede ser futura.')
    lines=d.get('lineas')
    if not isinstance(lines,list) or not lines or len(lines)>100: raise ValueError('Agrega entre 1 y 100 tarjetas al parte.')
    normalized=[]; seen=set()
    for line in lines:
        key=int(number(line.get('tarjeta_id'),'Tarjeta',1,True))
        if key in seen: raise ValueError('Agrupa las cantidades de cada tarjeta en un solo renglón.')
        seen.add(key)
        quantities={a:number(line.get(a,0),'Cantidad almacén '+a,0,True) for a in ['A','B','C']}
        if sum(quantities.values())<=0: raise ValueError('Cada renglón debe contener alguna prenda.')
        normalized.append((key,quantities))
    # Bloqueo ordenado para evitar acumulados simultáneos y ciclos entre varios lotes.
    for key,quantities in sorted(normalized):
        cur.execute('SELECT total_piezas_tejer,estado FROM tarjeta_produccion WHERE tarjeta_id=%s FOR UPDATE',(key,))
        card=cur.fetchone()
        if not card or card['estado']!='ACTIVA': raise ValueError('Selecciona un lote activo.')
        finished=finished_available(cur,key,fecha)
        if not card['total_piezas_tejer'] or finished<card['total_piezas_tejer']:
            raise ValueError('Solo se pueden despachar lotes con todo el acabado completo en la fecha del parte.')
        cur.execute('SELECT COALESCE(SUM(cantidad),0) n FROM detalle_despacho WHERE tarjeta_id=%s',(key,))
        if cur.fetchone()['n']+sum(quantities.values())>min(card['total_piezas_tejer'],finished): raise ValueError('El despacho excedería las prendas acabadas disponibles en esa fecha.')
    cur.execute('INSERT INTO despacho(numero_parte,fecha,user_id,observaciones) VALUES (%s,%s,%s,%s)',(num,fecha,user['user_id'],str(d.get('observaciones',''))[:2000]))
    key=cur.lastrowid
    for card,quantities in normalized:
        for almacen,qty in quantities.items():
            if not qty: continue
            cur.execute('INSERT INTO detalle_despacho(despacho_id,tarjeta_id,cantidad,almacen) VALUES (%s,%s,%s,%s)',(key,card,qty,almacen))
            cur.execute('SELECT ubicacion_id FROM ubicacion_produccion WHERE codigo=%s',('ALMACEN_'+almacen,));location=cur.fetchone()['ubicacion_id']
            cur.execute('''INSERT INTO movimiento_inventario(tarjeta_id,ubicacion_destino_id,tipo_movimiento,cantidad,fecha_hora,user_id,observaciones)
                VALUES (%s,%s,'INGRESO',%s,%s,%s,%s)''',(card,location,qty,fecha,user['user_id'],'Parte '+num))
    return dict(mensaje='Parte registrado y prendas clasificadas en almacenes A, B y C.')


def finished_available(cur,card_id,day=None):
    # CC_FINAL se conserva como histórico: nunca sumar dos etapas de las mismas prendas.
    cur.execute("""SELECT p.codigo,SUM(r.cantidad_procesada) n FROM registro_proceso r
        JOIN tarjeta_proceso ps ON r.tarjeta_proceso_id=ps.tarjeta_proceso_id JOIN proceso p ON ps.proceso_id=p.proceso_id
        WHERE ps.tarjeta_id=%s AND p.codigo IN ('ACABADO','CC_FINAL')"""+
        (' AND DATE(r.fecha_hora)<=%s' if day else '')+' GROUP BY p.codigo',(card_id,day) if day else (card_id,))
    total=max((r['n'] for r in cur.fetchall()),default=Decimal(0))
    return min(total,woven(cur,card_id,day))


def optional_processes(cur,ids):
    if not isinstance(ids,list) or len(ids)>30: raise ValueError('Selecciona los procesos realizados como una lista opcional.')
    result=[]
    for key in sorted({int(number(v,'Proceso opcional',1,True)) for v in ids}):
        cur.execute("SELECT proceso_id,nombre FROM proceso WHERE proceso_id=%s AND etapa IN ('ACABADO','FINAL') AND codigo<>'ACABADO'",(key,))
        row=cur.fetchone()
        if not row: raise ValueError('Un proceso opcional no es válido.')
        result.append(row)
    return json.dumps(result,ensure_ascii=False)
