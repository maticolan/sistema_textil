import { useNotice } from './useNotice.js'
import { useEffect, useRef, useState } from 'react'
import { createRequestGate } from './latestRequest.js'
const F=({label,children})=><label className="pr-field"><span>{label}</span>{children}</label>
const fmt=v=>v===null||v===undefined?'Pendiente':Number(v).toLocaleString('es-PE',{maximumFractionDigits:2})

export default function Capacidad({api,production,onProgramacion}) {
  const setError=useNotice('capacidad')
  const [meta,setMeta]=useState({planes:[],asignaciones:[]})
  const [year,setYear]=useState(''),[order,setOrder]=useState('')
  const [data,setData]=useState(null),[busy,setBusy]=useState(false)
  const gate=useRef(createRequestGate())
  useEffect(()=>{let active=true;api('planificacion/datos').then(d=>{if(active)setMeta(d)}).catch(e=>{if(active)setError({text:e.message,error:true})});return()=>{active=false}},[api,production,setError])
  const plan=meta.planes.find(p=>String(p.anio)===year)
  useEffect(()=>{
    const requests=gate.current
    const current=requests.begin()
    if(!plan||!order)return()=>requests.invalidate()
    api(`planificacion/planes/${plan.plan_id}/capacidad/${order}`).then(d=>{if(current())setData(d)}).catch(e=>{if(current())setError({text:e.message,error:true})})
    return()=>requests.invalidate()
  },[api,plan,order,setError])
  const years=[...new Set([...production.ordenes.map(o=>String(o.anio)),...meta.planes.map(p=>String(p.anio))])].sort().reverse()
  const assignments=meta.asignaciones.filter(a=>a.plan_id===plan?.plan_id)
  async function download(){setBusy(true);try{const {createCapacityPdf}=await import('./projectionPdf.js');createCapacityPdf(data).save(`capacidad-pedido-${data.pedido.numero_orden}.pdf`)}catch{setError('No se pudo generar el PDF.')}finally{setBusy(false)}}
  return <div className="pr-panel pr-projection"><h3>Capacidad del pedido</h3><p>Se calcula con las cantidades y metas del pedido, la programación por telar, la capacidad de acabado y el calendario del Perú.</p>
    <div className="pr-grid"><F label="1. Año"><select value={year} onChange={e=>{gate.current.invalidate();setYear(e.target.value);setOrder('');setData(null);setError('')}}><option value="">Seleccionar año</option>{years.map(y=><option key={y}>{y}</option>)}</select></F><F label="2. Pedido"><select disabled={!year} value={order} onChange={e=>{gate.current.invalidate();setOrder(e.target.value);setData(null);setError('')}}><option value="">Seleccionar pedido</option>{production.ordenes.filter(o=>String(o.anio)===year).map(o=><option key={o.orden_id} value={o.orden_id}>{o.numero_orden}</option>)}</select></F></div>
    {year&&!plan&&<p>Crea la programación de este año y asigna las trabajadoras a sus telares. <button type="button" onClick={onProgramacion}>Ir a programación anual</button></p>}
    {data&&<><div className="pr-report-heading"><h3>Calendario y recursos del año {year}</h3><button disabled={busy} onClick={download}>Descargar PDF</button></div>
      <p>{data.calendario.regla}. Jornadas de 8 horas. {data.calendario.dias_anuales} días laborables en el año.</p>
      <p>{assignments.length} trabajadoras asignadas en {new Set(assignments.map(a=>a.telar_id)).size} telares. Cada pedido utiliza las asignaciones de sus producciones.</p>
      <div className="pr-periods">{['semana','mes','anio'].map(key=>{const p=data.calendario.periodos[key];return <p key={key}><strong>{key==='anio'?'Año':key==='mes'?'Mes':'Semana'}</strong>: {p.inicio} a {p.fin} · {p.dias} días laborables</p>})}</div>
      <h3>Metas por jornada de 8 horas</h3><div className="pr-scroll"><table><thead><tr>{['Combinación','Pedido','Programadas','Tejido / 8 h','Unidad de tejido','Acabado / 8 h','Telares'].map(h=><th key={h}>{h}</th>)}</tr></thead><tbody>{data.filas.map(r=><tr key={r.producto}><td>{r.producto}</td><td>{fmt(r.solicitadas)}</td><td>{fmt(r.programadas)}</td><td>{fmt(r.meta_tejido)}</td><td>{r.unidad_tejido}</td><td>{fmt(r.meta_acabado)}</td><td>{r.telares.join(', ')||'Sin asignar'}</td></tr>)}</tbody></table></div>
      <h3 className="pr-spaced-heading">{data.origen==='PEDIDOS'?'Prendas previstas para despacho':'Capacidad de ciclos completos'}</h3><div className="pr-scroll"><table><thead><tr>{['Combinación','Fin de semana','Fin de mes','Fin de año','Estado'].map(h=><th key={h}>{h}</th>)}</tr></thead><tbody>{data.filas.map(r=><tr key={r.producto}><td>{r.producto}</td><td>{fmt(r.semana)}</td><td>{fmt(r.mes)}</td><td>{fmt(r.anio)}</td><td>{r.pendiente||'Según la cola programada'}</td></tr>)}</tbody></table></div>
      <p className="pr-muted">{data.formula}</p>
    </>}
  </div>
}
