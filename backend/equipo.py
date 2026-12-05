"""Consulta colectiva de planta. No publica personas, metas individuales ni clientes."""
from collections import defaultdict
from flask import request
from produccion import bp,endpoint,today,number

@bp.get('/equipo')
@endpoint()
def progress(conn,cur,user):
    year=int(number(request.args.get('anio',today().year),'Año',2000,True))
    if year>2200:raise ValueError('Selecciona un año válido.')
    order=request.args.get('orden_id','')
    if order:order=int(number(order,'Pedido',1,True))
    cur.execute("SELECT DISTINCT anio FROM orden_produccion WHERE estado='Activo' ORDER BY anio DESC")
    years=sorted({year,*[r['anio'] for r in cur.fetchall()]},reverse=True)
    cur.execute("SELECT orden_id,numero_orden FROM orden_produccion WHERE estado='Activo' AND anio=%s ORDER BY numero_orden",(year,))
    orders=cur.fetchall()
    if order and not any(o['orden_id']==order for o in orders):raise ValueError('El pedido no pertenece al año seleccionado.')
    cur.execute("""SELECT d.detalle_id,d.cantidad_solicitada objetivo,o.numero_orden,
        CONCAT(t.cod_prefijo,m.nombre,'-',c.nombre) producto,LOWER(t.nombre) LIKE '%poncho%' poncho
        FROM detalle_orden d JOIN orden_produccion o ON d.orden_id=o.orden_id
        JOIN combinacion_prenda c ON d.combina_id=c.combina_id JOIN modelo_prenda m ON c.modelo_id=m.modelo_id
        JOIN tipo_prenda t ON m.tipo_id=t.tipo_id WHERE o.estado='Activo' AND o.anio=%s"""+
        (' AND o.orden_id=%s' if order else '')+' ORDER BY o.numero_orden,producto',(year,order) if order else (year,))
    rows=cur.fetchall();relevant={r['detalle_id'] for r in rows}
    cur.execute("""SELECT tp.detalle_id,tp.tarjeta_id,b.parte,COALESCE(SUM(r.cantidad_procesada),0) cantidad
        FROM tarjeta_produccion tp JOIN detalle_orden d ON tp.detalle_id=d.detalle_id
        JOIN orden_produccion o ON d.orden_id=o.orden_id
        JOIN tarjeta_blanca b ON tp.tarjeta_id=b.tarjeta_id
        LEFT JOIN registro_proceso r ON r.blanca_id=b.blanca_id
        WHERE o.anio=%s GROUP BY tp.tarjeta_id,b.parte""",(year,))
    cards=defaultdict(dict);detail_cards=defaultdict(set)
    for r in cur.fetchall():
        if r['detalle_id'] not in relevant:continue
        cards[r['tarjeta_id']][r['parte']]=r['cantidad'];detail_cards[r['detalle_id']].add(r['tarjeta_id'])
    for r in rows:
        parts=[cards[key] for key in detail_cards[r['detalle_id']]]
        r['completas']=sum(min(p.get('A',0),p.get('B',0)) if r['poncho'] else p.get('UNICA',0) for p in parts)
        r['faltantes']=max(0,r['objetivo']-r['completas'])
        r['caras_a']=sum(p.get('A',0) for p in parts);r['caras_b']=sum(p.get('B',0) for p in parts)
    total=sum(r['objetivo'] for r in rows);done=sum(r['completas'] for r in rows)
    from datetime import datetime,timezone,timedelta
    return dict(anio=year,anios=years,ordenes=orders,filas=rows,
        objetivo=total,completas=done,faltantes=max(0,total-done),
        actualizado_en=datetime.now(timezone(timedelta(hours=-5))).isoformat())
