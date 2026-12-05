import { useNotice } from './useNotice.js'
import { useCallback, useEffect, useRef, useState } from 'react'
import { sessionFetch } from './apiClient.js'
import { createRequestGate } from './latestRequest.js'
import { usePolling } from './usePolling.js'
const fmt=n=>Number(n||0).toLocaleString('es-PE',{maximumFractionDigits:2})
const yearNow=()=>new Intl.DateTimeFormat('en',{year:'numeric',timeZone:'America/Lima'}).format(new Date())

export default function Equipo({apiUrl}) {
  const setError=useNotice('equipo')
  const [year,setYear]=useState(yearNow),[order,setOrder]=useState('')
  const [data,setData]=useState(null),[busy,setBusy]=useState(false),[full,setFull]=useState(false)
  const gate=useRef(createRequestGate()),root=useRef(null)
  const lastVersion=useRef(null),lastFull=useRef(0),lastSelection=useRef('')
  const [connected,setConnected]=useState(true)
  const load=useCallback(async()=>{
    const current=gate.current.begin();setBusy(true)
    try{
      const r=await sessionFetch(`${apiUrl}/produccion/equipo?anio=${year}&orden_id=${order}`)
      const d=await r.json();if(!r.ok||d.estado!=='exito')throw new Error(d.mensaje||'No se pudo consultar el avance.')
      if(current()){setData(d);setError('');lastFull.current=Date.now();return true}
    }catch(e){if(current()){setConnected(false);setError({text:e.message,error:true},{dedupe:true})}}finally{if(current())setBusy(false)}
    return false
  },[apiUrl,year,order,setError])
  const synchronize=useCallback(async()=>{
    const current=gate.current.begin()
    try{
      const response=await sessionFetch(`${apiUrl}/produccion/actualizacion`)
      const update=await response.json()
      if(!response.ok || update.estado!=='exito')throw new Error(update.mensaje || 'No se pudo consultar el avance.')
      if(!current())return
      const selection=`${year}:${order}`
      if(lastVersion.current!==update.version || lastSelection.current!==selection || Date.now()-lastFull.current>=30000){
        if(!await load())return
        lastVersion.current=update.version;lastSelection.current=selection
      }
      setConnected(true)
      setError('')
    }catch(e){if(current()){setConnected(false);setError({text:e.message,error:true},{dedupe:true})}}
  },[apiUrl,year,order,load,setError])
  usePolling(synchronize)
  useEffect(()=>{
    const requests=gate.current
    return()=>requests.invalidate()
  },[synchronize])
  useEffect(()=>{const changed=()=>setFull(document.fullscreenElement===root.current);const escape=e=>{if(e.key==='Escape'&&!document.fullscreenElement)setFull(false)};document.addEventListener('fullscreenchange',changed);document.addEventListener('keydown',escape);return()=>{document.removeEventListener('fullscreenchange',changed);document.removeEventListener('keydown',escape)}},[])
  async function fullscreen(){if(full){if(document.fullscreenElement)await document.exitFullscreen();else setFull(false);return}try{await root.current.requestFullscreen()}catch{setFull(true)}}
  return <section className={`produccion team-board ${full?'is-expanded':''}`} ref={root}><div className="pr-intro"><div><span className="pr-eyebrow">WALLO & LILY · AVANCE DEL EQUIPO</span><h2>Juntas avanzamos</h2><p>Prendas tejidas y pendientes del pedido. Sincronización automática cada segundo.</p></div><div className="pr-actions"><button onClick={fullscreen}>{full?'Salir de pantalla completa':'Pantalla completa'}</button></div></div>
    {!connected && <p className="pr-sync is-offline">Sin conexión · reintentando automáticamente. Se conserva la última consulta correcta.</p>}
    {busy && !data && <p>Cargando avance…</p>}
    <div className="pr-filter"><label className="pr-field"><span>Año</span><select value={year} onChange={e=>{gate.current.invalidate();setYear(e.target.value);setOrder('');setData(null)}}>{(data?.anios||[year]).map(y=><option key={y}>{y}</option>)}</select></label><label className="pr-field"><span>Pedido</span><select value={order} onChange={e=>{gate.current.invalidate();setOrder(e.target.value);setData(null)}}><option value="">Todos los pedidos del año</option>{data?.ordenes.map(o=><option key={o.orden_id} value={o.orden_id}>{o.numero_orden}</option>)}</select></label></div>
    {data&&<><div className="team-totals">{[['Objetivo',data.objetivo],['Prendas completas tejidas',data.completas],['Prendas por tejer',data.faltantes]].map(([label,n])=><div className="pr-panel" key={label}><span>{label}</span><strong>{fmt(n)}</strong></div>)}</div><p className="pr-muted">Última consulta: {new Date(data.actualizado_en).toLocaleString('es-PE',{timeZone:'America/Lima'})}. En ponchos se reúne una cara A y una cara B del mismo rollo para contar una prenda completa.</p>
      <div className="team-orders">{data.filas.map(r=>{const percent=r.objetivo?Math.min(100,Number(r.completas)/Number(r.objetivo)*100):0;return <article className="pr-panel" key={r.detalle_id}><div className="pr-report-heading"><h3>{r.producto}</h3><span>Pedido {r.numero_orden}</span></div><strong>{fmt(r.completas)} / {fmt(r.objetivo)} prendas</strong><progress max="100" value={percent} aria-label={`Avance ${r.producto}`}/><p>Faltan <b>{fmt(r.faltantes)}</b> prendas · {fmt(percent)} %</p>{Boolean(r.poncho)&&<p className="pr-muted">Caras tejidas: A {fmt(r.caras_a)} · B {fmt(r.caras_b)}</p>}</article>})}</div>
      {!data.filas.length&&<div className="pr-panel"><p>No hay cantidades de pedido registradas para esta selección.</p></div>}
    </>}
  </section>
}
