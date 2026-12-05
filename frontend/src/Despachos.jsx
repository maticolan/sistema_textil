import { useNotice } from './useNotice.js'
import { useCallback, useEffect, useRef, useState } from 'react'
const today=()=>new Intl.DateTimeFormat('en-CA',{timeZone:'America/Lima'}).format(new Date())
const F=({label,children})=><label className="pr-field"><span>{label}</span>{children}</label>
export default function Despachos({api,admin,refreshKey,onBusyChange}){
  const setMessage=useNotice('despachos')
  const [rows,setRows]=useState([]),[busy,setBusy]=useState(false)
  const [tarjetas,setTarjetas]=useState([])
  const lock=useRef(false)
  const [form,setForm]=useState({numero_parte:'',fecha:today(),observaciones:'',lineas:[{tarjeta_id:'',A:'',B:'',C:''}]})
  const load=useCallback(async()=>{const d=await api('despachos');setRows(d.despachos);setTarjetas(d.tarjetas_disponibles)},[api])
  useEffect(()=>{let active=true;if(!lock.current)api('despachos').then(d=>{if(active&&!lock.current){setRows(d.despachos);setTarjetas(d.tarjetas_disponibles)}}).catch(e=>{if(active)setMessage({text:e.message,error:true},{dedupe:true})});return()=>{active=false}},[api,refreshKey,setMessage])
  function change(i,key,value){setForm({...form,lineas:form.lineas.map((r,j)=>i===j?{...r,[key]:value}:r)})}
  async function save(e){e.preventDefault();if(lock.current)return;lock.current=true;onBusyChange?.(true);setBusy(true)
    try{const d=await api('despachos',{...form,lineas:form.lineas.map(r=>({...r,A:r.A||0,B:r.B||0,C:r.C||0}))});setMessage(d.mensaje);setForm({...form,numero_parte:'',lineas:[{tarjeta_id:'',A:'',B:'',C:''}]});await load()}
    catch(e){setMessage({text:e.message,error:true});try{await load()}catch{/* conservar el error original */}}finally{lock.current=false;onBusyChange?.(false);setBusy(false)}
  }
  return <>
    {!admin&&<div className="pr-panel"><h3>Despacho a almacenes</h3><p>Parte de ingreso de productos terminados. Usa la tarjeta amarilla del lote; solo aparecen los lotes con todo el acabado terminado y prendas pendientes de despacho.</p><form onSubmit={save}>
      <div className="pr-grid"><F label="Número del parte"><input required maxLength={30} value={form.numero_parte} onChange={e=>setForm({...form,numero_parte:e.target.value})}/></F><F label="Fecha"><input required type="date" max={today()} value={form.fecha} onChange={e=>setForm({...form,fecha:e.target.value})}/></F></div>
      <p>A: prendas aceptadas · B: fallidas vendibles · C: estropeadas y fallidas.</p>
      {!tarjetas.length && <p className="pr-message">No hay lotes con el acabado completo pendientes de despacho.</p>}
      {form.lineas.map((r,i)=>{const selected=tarjetas.find(t=>String(t.tarjeta_id)===r.tarjeta_id);const total=Number(r.A||0)+Number(r.B||0)+Number(r.C||0);return <div className="pr-edit" key={i}><div className="pr-grid"><F label={`Tarjeta amarilla · renglón ${i+1}`}><select required value={r.tarjeta_id} onChange={e=>change(i,'tarjeta_id',e.target.value)}><option value="">Seleccionar lote</option>{tarjetas.filter(t=>!form.lineas.some((line,j)=>j!==i && line.tarjeta_id===String(t.tarjeta_id))).map(t=><option key={t.tarjeta_id} value={t.tarjeta_id}>{t.numero_tarjeta} · {t.producto} · pedido {t.numero_orden} · {t.disponibles} disponibles</option>)}</select></F>{['A','B','C'].map(a=><F key={a} label={`Almacén ${a}`}><input type="number" min="0" max={selected?.disponibles} step="1" disabled={!selected} value={r[a]} onChange={e=>change(i,a,e.target.value)}/></F>)}</div><p className={selected && total>Number(selected.disponibles)?"pr-message pr-error":""}>Total del renglón: {total}{selected && ` de ${selected.disponibles} disponibles`}</p>{form.lineas.length>1&&<button type="button" onClick={()=>setForm({...form,lineas:form.lineas.filter((_,j)=>i!==j)})}>Quitar renglón</button>}</div>})}
      <F label="Observaciones"><input maxLength={2000} value={form.observaciones} onChange={e=>setForm({...form,observaciones:e.target.value})}/></F><div className="pr-actions"><button type="button" disabled={form.lineas.length>=100} onClick={()=>setForm({...form,lineas:[...form.lineas,{tarjeta_id:'',A:'',B:'',C:''}]})}>Agregar tarjeta</button><button className="pr-primary" disabled={busy || form.lineas.some(r=>{const t=tarjetas.find(t=>String(t.tarjeta_id)===r.tarjeta_id);const n=Number(r.A||0)+Number(r.B||0)+Number(r.C||0);return !t || n<=0 || n>Number(t.disponibles)})}>Registrar parte</button></div>
    </form></div>}
    <div className="pr-panel"><h3>Partes registrados</h3><div className="pr-scroll"><table><thead><tr>{['Parte','Fecha','Tarjeta amarilla','Artículo / combinación','Pedido','A','B','C','Total','Responsable'].map(h=><th key={h}>{h}</th>)}</tr></thead><tbody>{rows.map((r,i)=><tr key={i}><td>{r.numero_parte}</td><td>{r.fecha.slice(0,10)}</td><td>{r.numero_tarjeta}</td><td>{r.producto}</td><td>{r.numero_orden}</td><td>{r.almacen_a}</td><td>{r.almacen_b}</td><td>{r.almacen_c}</td><td>{r.total}</td><td>{r.responsable}</td></tr>)}{!rows.length&&<tr><td colSpan={10}>Todavía no hay partes registrados.</td></tr>}</tbody></table></div></div>
  </>
}
