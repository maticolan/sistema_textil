"""Carga revisada. Simula con rollback salvo que se indique --aplicar."""
import argparse
import json
import re
import hashlib
from pathlib import Path
from decimal import Decimal
from datetime import date
from app import app
from produccion import connect

ROOT = Path(__file__).resolve().parent.parent

def import_catalog(conn, source, valid_from, ponchos='convertir'):
    if conn.database != 'taller_textil_rosas_pruebas':
        raise ValueError('Esta carga solo admite la base de pruebas.')
    cur = conn.cursor(dictionary=True)
    counts = dict(modelos_nuevos=0, combinaciones_nuevas=0, metas_nuevas=0, combinaciones=0)
    try:
        for original in source['filas']:
            row = dict(original)
            if row['codigo_completo'] == 'J1528-0002': row['promedio_acabado'] = 5
            match = re.fullmatch(r'([A-Z])(\d+)', row['articulo'])
            if not match or row['promedio_tejido'] is None or row['promedio_acabado'] is None:
                raise ValueError('Datos incompletos: ' + row['codigo_completo'])
            prefix, model = match.groups()
            cur.execute('SELECT tipo_id FROM tipo_prenda WHERE cod_prefijo=%s', (prefix,))
            kind = cur.fetchone()
            if not kind: raise ValueError('Falta tipo de prenda para ' + prefix)
            cur.execute('SELECT modelo_id,tipo_id FROM modelo_prenda WHERE nombre=%s', (model,))
            existing = cur.fetchone()
            if existing and existing['tipo_id'] != kind['tipo_id']:
                raise ValueError('El modelo existe bajo otro tipo: ' + model)
            if existing: model_id = existing['modelo_id']
            else:
                cur.execute('INSERT INTO modelo_prenda(nombre,tipo_id) VALUES (%s,%s)', (model,kind['tipo_id']))
                model_id = cur.lastrowid
                counts['modelos_nuevos'] += 1
            cur.execute('SELECT combina_id FROM combinacion_prenda WHERE modelo_id=%s AND nombre=%s', (model_id,row['combinacion']))
            combo = cur.fetchone()
            if combo: combo_id = combo['combina_id']
            else:
                cur.execute('INSERT INTO combinacion_prenda(nombre,modelo_id) VALUES (%s,%s)', (row['combinacion'],model_id))
                combo_id = cur.lastrowid
                counts['combinaciones_nuevas'] += 1
            cur.execute('''INSERT INTO ficha_combinacion(combina_id,articulo,descripcion,composicion,titulo_hilo,medidas,flecos,archivo_origen,referencia_origen)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) ON DUPLICATE KEY UPDATE archivo_origen=VALUES(archivo_origen)''',
                (combo_id,row['articulo'],row['descripcion'],row['composicion'],row['titulo_hilo'],row['medidas'],row['flecos'],source['archivo'],row['origen']['combinacion']))
            knit, finish = Decimal(str(row['promedio_tejido'])), Decimal(str(row['promedio_acabado']))
            if prefix == 'J':
                knit = knit * 2 if ponchos == 'convertir' else knit if ponchos == 'caras' else None
            cur.execute("SELECT * FROM estandar_combinacion WHERE combina_id=%s AND parte='UNICA' AND vigente_desde=%s", (combo_id,valid_from))
            previous = cur.fetchone()
            if previous:
                if previous['meta_tejido_diaria'] is None and knit is not None and previous['meta_acabado_diaria'] == finish:
                    cur.execute('''SELECT COUNT(*) n FROM registro_proceso r JOIN tarjeta_proceso ps ON r.tarjeta_proceso_id=ps.tarjeta_proceso_id
                        JOIN tarjeta_produccion t ON ps.tarjeta_id=t.tarjeta_id JOIN detalle_orden d ON t.detalle_id=d.detalle_id WHERE d.combina_id=%s''', (combo_id,))
                    if cur.fetchone()['n']: raise ValueError('Hay producción registrada. Revisa la vigencia antes de completar la meta.')
                    cur.execute('UPDATE estandar_combinacion SET meta_tejido_diaria=%s WHERE estandar_id=%s', (knit,previous['estandar_id']))
                    previous['meta_tejido_diaria'] = knit
                if previous['meta_tejido_diaria'] != knit or previous['meta_acabado_diaria'] != finish:
                    raise ValueError('Ya hay una meta distinta para esa vigencia: ' + row['codigo_completo'])
            else:
                cur.execute('''INSERT INTO estandar_combinacion(combina_id,meta_tejido_diaria,meta_acabado_diaria,dias_remetido,unidades_por_lote,vigente_desde,parte,jornada_horas)
                    VALUES (%s,%s,%s,NULL,NULL,%s,'UNICA',8)''', (combo_id,knit,finish,valid_from))
                counts['metas_nuevas'] += 1
            counts['combinaciones'] += 1
        return counts
    finally: cur.close()

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--aplicar', action='store_true')
    parser.add_argument('--vigencia', default='2026-11-29')
    parser.add_argument('--ponchos', choices=['pendiente','caras','convertir'], default='convertir')
    args = parser.parse_args()
    source = json.loads((ROOT/'docs/datos_recibidos/produccion_20261129_revision.json').read_text(encoding='utf-8'))
    if hashlib.sha256((ROOT/source['archivo']).read_bytes()).hexdigest() != source['sha256']:
        raise SystemExit('El Excel cambió. Es necesario revisar la extracción antes de cargarlo.')
    conn = connect()
    try:
        result = import_catalog(conn,source,date.fromisoformat(args.vigencia),args.ponchos)
        if args.aplicar: conn.commit()
        else: conn.rollback()
        print(json.dumps(dict(modo='APLICADO' if args.aplicar else 'SIMULACION', **result)))
    except Exception:
        conn.rollback()
        raise
    finally: conn.close()
