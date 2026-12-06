import { useState } from 'react'
import { useNotice } from './useNotice.js'

const F=({label,children})=><label className="pr-field"><span>{label}</span>{children}</label>
const day=value=>Date.parse(`${value}T00:00:00Z`)/86400000
const fmt=value=>value==null?'Pendiente':Number(value).toLocaleString('es-PE',{maximumFractionDigits:2})
const resource=row=>row.etapa==='TEJIDO'?`Telar ${row.telar}`:row.trabajadora_1_nombre || 'Acabado'

export default function PedidoForecast({result,base,busy,mutate,resources,assignments}){
  const [version,setVersion]=useState('cliente'),[view,setView]=useState('gantt')
  const [workers,setWorkers]=useState(String(result.empresa.trabajadoras_acabado || 2))
  const [dispatch,setDispatch]=useState(String(result.empresa.dias_despacho || 0))
  const [editing,setEditing]=useState(null),[exporting,setExporting]=useState(false)
  const notice=useNotice('prevision-pedido')
  const selected=result[version],draft=version==='cliente'&&result.cliente_borrador
  const rows=selected?.tareas || [],dated=rows.filter(r=>r.inicio&&r.fin)
  const start=dated.length?Math.min(...dated.map(r=>day(r.inicio))):0
  const end=dated.length?Math.max(...dated.map(r=>day(r.fin))):0,span=end-start+1
  const lanes=[...new Set(dated.map(resource))].sort()
  const differences=rows.filter(r=>r.etapa==='TEJIDO')
  const combinations=selected?.quincenas?.[0]?.combinaciones || []
  const compatible=editing?resources.telares.filter(t=>t.activo&&(!editing.tamano_telar_requerido||t.tamano===editing.tamano_telar_requerido)):[]
  const secondShift=editing&&assignments.some(a=>a.telar_id===Number(editing.telar_id)&&a.turno===2)
  async function download(){
    setExporting(true)
    try{const {createSchedulePdf}=await import('./projectionPdf.js');createSchedulePdf({schedule:selected,version,draft,date:new Intl.DateTimeFormat('en-CA',{timeZone:'America/Lima'}).format(new Date())}).save(`programacion-${selected.anio}-${version}.pdf`)}
    catch{notice({error:true,text:'No se pudo generar el PDF de programación.'})}
    finally{setExporting(false)}
  }
  return <>
    <div className="pr-panel"><h3>Previsión desde los pedidos</h3>
      <p>El pedido, las metas por jornada, los días de remetido y las prendas por lote permiten programar toda la producción antes de crear tarjetas. Las tandas alternan combinaciones compatibles; las caras A y B de un poncho se tejen simultáneamente en dos telares distintos.</p>
      <p>Los hitos 60 %, 80 % y 100 % se alcanzan cuando <strong>cada combinación</strong> tiene esa proporción terminada y prevista para despacho. No son porcentajes de despachos realmente registrados ni fechas de llegada al cliente.</p>
      {(!result.congelado_en||version==='empresa')&&<form onSubmit={e=>mutate(e,`${base}/configuracion`,{trabajadoras_acabado:workers,dias_despacho:dispatch},'PATCH')}>
        <div className="pr-grid"><F label="Trabajadoras de acabado · escenario"><input required disabled={busy} type="number" min="1" max="500" value={workers} onChange={e=>setWorkers(e.target.value)}/></F><F label="Días laborables adicionales para preparar el despacho"><input required disabled={busy} type="number" min="0" max="365" value={dispatch} onChange={e=>setDispatch(e.target.value)}/></F></div>
        <p className="pr-muted">Acabado es un equipo distinto de las tejedoras. Mientras no se guarde su capacidad, se muestra el escenario preliminar de 2 trabajadoras. Cero días adicionales supone despacho el mismo día en que termina acabado; no incluye transporte.</p><button disabled={busy}>Guardar capacidad de acabado</button>
      </form>}
    </div>
    <div className="pr-panel">
      <div className="pr-actions"><button type="button" aria-pressed={version==='cliente'} onClick={()=>setVersion('cliente')}>Cliente · fija</button><button type="button" aria-pressed={version==='empresa'} onClick={()=>setVersion('empresa')}>Empresa · ajustable</button></div>
      <div className="pr-report-heading"><div><h3>{version==='cliente'?'Planificación del cliente':'Planificación interna'}</h3><p className="pr-muted">{draft?'Previsión base en borrador: se calcula sin tarjetas.':version==='cliente'?`Copia fija generada: ${result.congelado_en}`:'Puedes cambiar telares, prioridades y turnos sin modificar la copia fija del cliente.'}</p></div><button disabled={!rows.length||busy||exporting} onClick={download}>Descargar PDF</button></div>
      {!result.congelado_en&&<><p>Cuando las fechas y la capacidad estén revisadas, guarda la copia fija que se presentará al cliente.</p><button disabled={busy||!rows.length||Boolean(result.cliente?.pendientes?.length)} className="pr-primary" onClick={async e=>{if(await mutate(e,`${base}/congelar`,{}))setVersion('cliente')}}>Fijar versión para el cliente</button></>}
      {version==='empresa'&&result.empresa.hay_propuesta&&<div className="pr-summary"><p>La propuesta ya cubre las cantidades del pedido. Guárdala para ajustar el orden, los telares y los turnos de las tandas. Las tarjetas reales se siguen registrando en Lotes y tarjetas.</p><button disabled={busy} onClick={async e=>{if(await mutate(e,`${base}/generar`,{}))setView('lista')}}>Guardar tandas para ajustar</button></div>}
      {selected?.pendientes?.length>0&&<details open><summary>Pendientes antes de fijar las fechas ({selected.pendientes.length})</summary><ul>{selected.pendientes.map((p,i)=><li key={i}>{p}</li>)}</ul></details>}
      <h3 className="pr-spaced-heading">Hitos de despacho previstos</h3>
      <div className="pr-scroll"><table><thead><tr><th>Objetivo por combinación</th><th>Fecha común prevista</th><th>Condición</th></tr></thead><tbody>{(selected?.hitos||[]).map(h=><tr key={h.porcentaje}><td>{h.porcentaje} % de cada combinación</td><td>{h.fecha||'Pendiente de datos'}</td><td>{h.combinaciones?.length?<details><summary>Ver cantidades por combinación</summary>{h.combinaciones.map(c=><p key={c.detalle_id}>{c.numero_orden} · {c.producto}: {fmt(c.previstas)} previstas / {fmt(c.objetivo)} necesarias ({fmt(c.porcentaje)} % del pedido)</p>)}</details>:'Completa las metas y la capacidad de todos los recursos.'}</td></tr>)}</tbody></table></div>
      <p className="pr-muted">La fecha común toma la combinación que llega más tarde. Un lote puede superar ligeramente el porcentaje objetivo; las prendas completas se cuentan una sola vez al reunir las dos caras.</p>
      <nav className="pr-tabs" aria-label="Vistas de la previsión">{[['gantt','Gantt por telar'],['lista','Lista de tandas'],['quincenas','Avance quincenal']].map(([key,label])=><button key={key} aria-pressed={view===key} onClick={()=>setView(key)}>{label}</button>)}</nav>
      {view==='quincenas'&&<div className="pr-scroll"><table><thead><tr><th>Quincena</th>{combinations.map(c=><th key={c.detalle_id}>{c.numero_orden} · {c.producto}</th>)}<th>Avance común a todas</th></tr></thead><tbody>{(selected?.quincenas||[]).map(q=><tr key={q.fecha}><td>{q.fecha}</td>{q.combinaciones.map(c=><td key={c.detalle_id}>{fmt(c.previstas)} / {fmt(c.solicitadas)} · {fmt(c.porcentaje)} %</td>)}<td>{fmt(q.porcentaje_comun)} %</td></tr>)}</tbody></table></div>}
      {view==='lista'&&<div className="pr-scroll"><table><thead><tr>{['Recurso','Tanda','Pedido / combinación','Parte','Hito','Cantidad','Inicio','Fin','Acciones'].map(h=><th key={h}>{h}</th>)}</tr></thead><tbody>{rows.map(r=><tr key={r.item_id}><td>{resource(r)}</td><td>{r.referencia}</td><td>{r.numero_orden} · {r.producto}</td><td>{r.etapa==='ACABADO'?'Acabado':r.parte}</td><td>{r.hito} %</td><td>{r.cantidad} {r.unidad_plan}</td><td>{r.inicio||'Pendiente'}</td><td>{r.fin||'Pendiente'}</td><td>{version==='empresa'&&r.etapa==='TEJIDO'&&(r.propuesta?<span>Guarda la propuesta para ajustar</span>:<div className="pr-actions"><button disabled={busy} aria-label={`Subir ${r.producto} ${r.referencia}`} onClick={e=>mutate(e,`${base}/cola/${r.item_id}`,{direccion:'subir'},'PATCH')}>↑</button><button disabled={busy} aria-label={`Bajar ${r.producto} ${r.referencia}`} onClick={e=>mutate(e,`${base}/cola/${r.item_id}`,{direccion:'bajar'},'PATCH')}>↓</button><button disabled={busy} onClick={()=>setEditing({...r,telar_id:String(r.telar_id||'')})}>Telar y turnos</button></div>)}</td></tr>)}{!rows.length&&<tr><td colSpan={9}>Completa las cantidades del pedido y las prendas por lote en Metas para calcular la propuesta.</td></tr>}</tbody></table></div>}
      {view==='gantt'&&(dated.length?<div className="pr-scroll"><div className="pr-gantt" style={{minWidth:Math.max(900,span*15)}} role="img" aria-label={`Gantt por telar ${selected.anio}`}><div className="pr-gantt-scale"><span>{new Date(start*86400000).toISOString().slice(0,10)}</span><span>{new Date(end*86400000).toISOString().slice(0,10)}</span></div>{lanes.map(lane=><div className="pr-gantt-row" key={lane}><strong>{lane}</strong><div className="pr-gantt-track" style={{height:48}}>{dated.filter(r=>resource(r)===lane).map(r=><span key={r.item_id} title={`${r.producto} · ${r.referencia} · ${r.parte} · ${r.cantidad} · ${r.inicio} a ${r.fin}`} style={{left:`${(day(r.inicio)-start)/span*100}%`,width:`${(day(r.fin)-day(r.inicio)+1)/span*100}%`,background:r.hito===60?'#9c4857':r.hito===80?'#537d73':'#76636a',fontSize:10}}>{r.producto} · {r.parte} · {r.cantidad}</span>)}</div></div>)}</div></div>:<p>El Gantt se mostrará cuando estén definidos los lotes, metas y recursos necesarios.</p>)}
      {editing&&<form className="pr-edit" onSubmit={async e=>{if(await mutate(e,`${base}/cola/${editing.item_id}`,{telar_id:editing.telar_id,turnos:editing.turnos},'PATCH'))setEditing(null)}}><h3>{editing.referencia} · {editing.producto} · {editing.parte}</h3><div className="pr-grid"><F label="Telar compatible"><select required disabled={busy} value={editing.telar_id} onChange={e=>setEditing({...editing,telar_id:e.target.value,turnos:1})}><option value="">Seleccionar telar</option>{compatible.map(t=><option key={t.telar_id} value={t.telar_id}>{t.numero} · {t.nombre}</option>)}</select></F><F label="Turnos"><select value={editing.turnos} onChange={e=>setEditing({...editing,turnos:Number(e.target.value)})}><option value={1}>Un turno</option><option value={2} disabled={!secondShift}>Dos turnos</option></select></F></div><p>El otro telar de la tanda de ponchos se sincroniza con este. Se necesitan dos telares distintos, con sus trabajadoras asignadas para el año.</p><div className="pr-actions"><button disabled={busy}>Guardar ajuste interno</button><button type="button" onClick={()=>setEditing(null)}>Cancelar</button></div></form>}
      <p className="pr-muted">{selected?.supuesto}</p>
      {!differences.length&&<p>No hay tandas de tejido calculables todavía.</p>}
    </div>
  </>
}
