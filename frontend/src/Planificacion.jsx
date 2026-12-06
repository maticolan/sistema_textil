import { useNotice } from './useNotice.js'
import { useCallback, useEffect, useRef, useState } from 'react'
import { createRequestGate } from './latestRequest.js'
import PedidoForecast from './PedidoForecast.jsx'
const today = () => new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Lima' }).format(new Date())
const F = ({ label, children }) => <label className="pr-field"><span>{label}</span>{children}</label>
const dayNumber = value => Date.parse(`${value}T00:00:00Z`)/86400000
const sizeLabel = size => size === 'CHICO' ? 'Chico' : size === 'GRANDE' ? 'Grande' : 'Sin clasificar'
const loomLabel = t => `${t.numero} · ${sizeLabel(t.tamano)}${t.nombre ? ` · ${t.nombre}` : ''}`
export default function Planificacion({ api,refreshKey,onBusyChange,onTarjetas }) {
  const [resources,setResources]=useState({telares:[],trabajadoras:[],planes:[],asignaciones:[]})
  const [planId,setPlanId]=useState('')
  const [result,setResult]=useState(null)
  const setMessage=useNotice('planificacion')
  const [busy,setBusy]=useState(false)
  const [version,setVersion]=useState('empresa')
  const [view,setView]=useState('lista')
  const [loom,setLoom]=useState('')
  const [loomName,setLoomName]=useState('')
  const [loomSize,setLoomSize]=useState('CHICO')
  const [rename,setRename]=useState(null)
  const [plan,setPlan]=useState({anio:new Date().getFullYear(),inicio:today()})
  const [allocation,setAllocation]=useState({telar_id:'',trabajadora_1:'',trabajadora_2:'',doble_turno:false})
  const [editing,setEditing]=useState(null)
  const gate=useRef(createRequestGate()),lock=useRef(false)
  const load=useCallback(async (id=planId) => {
    const current=gate.current.begin()
    try {
      const meta=await api('planificacion/datos')
      const result=id?await api(`planificacion/planes/${id}`):null
      if(!current())return
      setResources(meta);setResult(result)
      if(!id&&meta.planes.length)setPlanId(String(meta.planes[0].plan_id))
    }catch(e){if(current())setMessage({text:e.message,error:true})}
  },[api,planId,setMessage])
  useEffect(() => {let active=true;const requests=gate.current;Promise.resolve().then(()=>{if(active&&!lock.current)load()});return()=>{active=false;requests.invalidate()}},[load,refreshKey])
  async function mutate(e,path,body,method='POST'){
    e?.preventDefault();if(lock.current)return;lock.current=true;onBusyChange?.(true);gate.current.invalidate();setBusy(true);setMessage('')
    try{const r=await api('planificacion/'+path,body,method);setMessage(r.mensaje);setEditing(null);if(r.plan_id)setPlanId(String(r.plan_id));await load(r.plan_id?String(r.plan_id):planId);return true}
    catch(e){setMessage({text:e.message,error:true});return false}finally{lock.current=false;onBusyChange?.(false);setBusy(false)}
  }
  const selected=result?.[version]
  const clientDraft=version==='cliente' && result && !result.cliente
  const pending=selected?.pendientes || (clientDraft?result.empresa?.pendientes:[]) || []
  const rows=selected?.tareas || []
  const dated=rows.filter(r=>r.inicio&&r.fin)
  const min=dated.length?Math.min(...dated.map(r=>dayNumber(r.inicio))):0
  const max=dated.length?Math.max(...dated.map(r=>dayNumber(r.fin))):0
  const span=max-min+1
  const base=`planes/${planId}`
  const assignments=resources.asignaciones.filter(a=>String(a.plan_id)===planId)
  const assigned=(loom,shift)=>assignments.find(a=>String(a.telar_id)===String(loom)&&a.turno===shift)
  const year=resources.planes.find(p=>String(p.plan_id)===planId)?.anio
  const activeLooms=resources.telares.filter(t=>t.activo)
  const smallCount=activeLooms.filter(t=>t.tamano==='CHICO').length
  const largeCount=activeLooms.filter(t=>t.tamano==='GRANDE').length
  const allocationLoom=resources.telares.find(t=>String(t.telar_id)===allocation.telar_id)
  const clearAllocation=()=>setAllocation({telar_id:'',trabajadora_1:'',trabajadora_2:'',doble_turno:false})
  function openAllocation(t){
    const first=assigned(t.telar_id,1),second=assigned(t.telar_id,2)
    setAllocation({telar_id:String(t.telar_id),trabajadora_1:first?String(first.user_id):'',trabajadora_2:second?String(second.user_id):'',doble_turno:Boolean(second)})
  }
  const workerSelect=(key,label)=><F label={label}><select required value={allocation[key]} onChange={e=>setAllocation({...allocation,[key]:e.target.value})}><option value="">Seleccionar trabajadora</option>{resources.trabajadoras.filter(w=>String(w.user_id)!==allocation[key==='trabajadora_1'?'trabajadora_2':'trabajadora_1']&&!assignments.some(a=>a.user_id===w.user_id&&String(a.telar_id)!==allocation.telar_id)).map(w=><option key={w.user_id} value={w.user_id}>{w.nombre}</option>)}</select></F>
  async function download(){
    setBusy(true)
    try { const {createSchedulePdf}=await import('./projectionPdf.js');createSchedulePdf({schedule:selected,version,date:today()}).save(`programacion-${selected.anio}-${version}.pdf`) }
    catch{setMessage('No se pudo generar el informe PDF.')}finally{setBusy(false)}
  }
  return <>
    <div className="pr-panel"><h3>Programación anual por telar</h3><p>La previsión del cliente usa pedidos, metas y prendas por lote antes de producir. La empresa puede modificar prioridades, telares y turnos. La copia fija conserva las fechas y estándares del momento en que se guarda.</p>
      <F label="Año programado"><select disabled={busy} value={planId} onChange={e=>{gate.current.invalidate();setResult(null);setPlanId(e.target.value);clearAllocation()}}><option value="">Seleccionar programación</option>{resources.planes.map(p=><option key={p.plan_id} value={p.plan_id}>{p.anio}{p.congelado_en?' · cliente congelado':''}</option>)}</select></F>
      <details><summary>Crear programación anual</summary>
        <form onSubmit={e=>mutate(e,'planes',plan)}><div className="pr-grid"><F label="Año"><input required type="number" min="2000" max="2200" value={plan.anio} onChange={e=>setPlan({...plan,anio:e.target.value})}/></F><F label="Fecha inicial"><input required type="date" value={plan.inicio} onChange={e=>setPlan({...plan,inicio:e.target.value})}/></F></div>
          <p>El año identifica la campaña del pedido. Puede empezar antes: por ejemplo, la campaña 2027 puede comenzar en diciembre de 2026.</p><p>Jornadas de 8 horas, de lunes a sábado. Se excluyen los domingos y los feriados nacionales del Perú, incluida Semana Santa.</p><button disabled={busy}>Crear programación</button>
        </form>
      </details>
    </div>
    <div className="pr-panel"><h3>Telares de la planta{year?` · ${year}`:''}</h3><p>{smallCount} {smallCount===1?'chico':'chicos'} · {largeCount} {largeCount===1?'grande':'grandes'} · {activeLooms.length} activos en total.</p>
      <p>El nombre identifica al telar. Sus trabajadoras se asignan por año: una para el primer turno y, si habrá doble turno, otra para el segundo. Puedes retirar una asignación para trasladar a la trabajadora a otro telar del mismo año.</p>
      {!planId&&<p className="pr-summary">Selecciona un año programado o crea la programación anual arriba para asignar las trabajadoras de cada telar.</p>}
      <div className="pr-scroll"><table><thead><tr><th>Código</th><th>Tamaño</th><th>Nombre</th><th>Estado</th><th>Primer turno{year?` · ${year}`:''}</th><th>Segundo turno{year?` · ${year}`:''}</th><th>Acciones</th></tr></thead><tbody>{resources.telares.map(t=><tr key={t.telar_id}><td>{t.numero}</td><td>{sizeLabel(t.tamano)}</td><td>{t.nombre||'Sin nombre'}</td><td>{t.activo?'Activo':'Inactivo'}</td><td>{planId?(assigned(t.telar_id,1)?.trabajadora||'Sin asignar'):'Selecciona un año'}</td><td>{planId?(assigned(t.telar_id,2)?.trabajadora||'Sin segundo turno'):'Selecciona un año'}</td><td><div className="pr-actions"><button disabled={busy||!planId||!t.activo} type="button" onClick={()=>openAllocation(t)}>{assigned(t.telar_id,1)?'Cambiar trabajadoras':'Asignar trabajadoras'}</button><button disabled={busy} type="button" onClick={()=>setRename({...t,nombre:t.nombre||'',tamano:t.tamano||''})}>Editar telar</button>{planId && assigned(t.telar_id,1) && <button disabled={busy} type="button" onClick={e=>mutate(e,`${base}/asignaciones/${t.telar_id}`,{},'DELETE')}>Retirar asignación</button>}</div></td></tr>)}</tbody></table></div>
      {planId&&allocationLoom&&<form className="pr-edit" onSubmit={async e=>{if(await mutate(e,`${base}/asignaciones`,{telar_id:allocation.telar_id,trabajadora_1:allocation.trabajadora_1,trabajadora_2:allocation.doble_turno?allocation.trabajadora_2:''}))clearAllocation()}}><h3>Trabajadoras de {allocationLoom.nombre||allocationLoom.numero} · {year}</h3><p>{loomLabel(allocationLoom)}. Esta asignación corresponde únicamente al año {year}.</p><div className="pr-grid">{workerSelect('trabajadora_1','Trabajadora · primer turno')}</div><label className="pr-check"><input type="checkbox" checked={allocation.doble_turno} onChange={e=>setAllocation({...allocation,doble_turno:e.target.checked,trabajadora_2:e.target.checked?allocation.trabajadora_2:''})}/>Habilitar segunda trabajadora para doble turno</label>{allocation.doble_turno&&<div className="pr-grid">{workerSelect('trabajadora_2','Trabajadora · segundo turno')}</div>}<p className="pr-muted">Cada turno necesita una trabajadora distinta. Las producciones que se programen a dos turnos usarán ambas asignaciones.</p><div className="pr-actions"><button disabled={busy} className="pr-primary">Guardar asignación de {year}</button><button disabled={busy} type="button" onClick={clearAllocation}>Cancelar</button></div></form>}
      {rename&&<form className="pr-edit" onSubmit={async e=>{if(await mutate(e,`telares/${rename.telar_id}`,{nombre:rename.nombre,tamano:rename.tamano},'PATCH'))setRename(null)}}><h3>Editar telar {rename.numero}</h3><div className="pr-grid"><F label="Nombre del telar"><input maxLength={80} value={rename.nombre} onChange={e=>setRename({...rename,nombre:e.target.value})}/></F><F label="Tamaño del telar"><select required value={rename.tamano} onChange={e=>setRename({...rename,tamano:e.target.value})}><option value="">Seleccionar tamaño</option><option value="CHICO">Chico</option><option value="GRANDE">Grande</option></select></F></div><div className="pr-actions"><button disabled={busy}>Guardar telar</button><button disabled={busy} type="button" onClick={()=>setRename(null)}>Cancelar</button></div></form>}
      <details><summary>Registrar otro telar</summary><form onSubmit={async e=>{if(await mutate(e,'telares',{numero:loom,nombre:loomName,tamano:loomSize})){setLoom('');setLoomName('')}}}><div className="pr-grid"><F label="Código o número del telar"><input required maxLength={30} value={loom} onChange={e=>setLoom(e.target.value)}/></F><F label="Tamaño del nuevo telar"><select required value={loomSize} onChange={e=>setLoomSize(e.target.value)}><option value="CHICO">Chico</option><option value="GRANDE">Grande</option></select></F><F label="Nombre del nuevo telar (opcional)"><input maxLength={80} value={loomName} onChange={e=>setLoomName(e.target.value)}/></F></div><button disabled={busy}>Registrar telar</button></form></details>
    </div>
    {planId&&(result?.empresa?.origen==='PEDIDOS'?<PedidoForecast key={planId} result={result} base={base} busy={busy} mutate={mutate} resources={resources} assignments={assignments}/>:<>
      <div className="pr-panel"><div className="pr-report-heading"><h3>Producción desde las tarjetas</h3><button type="button" onClick={onTarjetas}>Ir a lotes y tarjetas</button></div><p>Las cantidades y los telares se toman automáticamente de las tarjetas de los pedidos del año {year}. Aquí puedes ajustar la prioridad y los turnos.</p><p className="pr-muted">Cada lote de ponchos se cuenta una sola vez en prendas completas. Sus caras A y B ocupan sus respectivos telares, y el acabado espera a las dos.</p>
        <div className="pr-scroll"><table><thead><tr>{['Tarjeta amarilla','Pedido / combinación','Cantidad del lote','Telares de tejido'].map(h=><th key={h}>{h}</th>)}</tr></thead><tbody>{(result?.empresa?.lotes || []).map(l=><tr key={l.tarjeta_id}><td>{l.numero_tarjeta}</td><td>{l.numero_orden} · {l.producto}</td><td>{l.cantidad} {l.unidad}</td><td>{l.caras.map(c=><div key={c.parte}>{c.parte==='UNICA'?'Pieza':`Cara ${c.parte}`}: {c.telar || 'Pendiente de asignar'}</div>)}</td></tr>)}{!result?.empresa?.lotes?.length && <tr><td colSpan={4}>Todavía no hay tarjetas de planta propia para este año. Registra los lotes y sus telares en Lotes y tarjetas.</td></tr>}</tbody></table></div>
      </div>
      <div className="pr-panel">
        <div className="pr-actions"><button aria-pressed={version==='empresa'} onClick={()=>setVersion('empresa')}>Empresa · ajustable</button><button aria-pressed={version==='cliente'} onClick={()=>setVersion('cliente')}>Cliente · fija</button></div>
        <div className="pr-report-heading"><h3>{version==='empresa'?'Proyección interna':'Proyección del cliente'}</h3><div className="pr-actions"><button disabled={!selected||busy} aria-pressed={view==='lista'} onClick={()=>setView('lista')}>Lista</button><button disabled={!selected||busy} aria-pressed={view==='gantt'} onClick={()=>setView('gantt')}>Gantt</button><button disabled={!rows.length||busy} onClick={download}>Descargar PDF</button></div></div>
        {version==='empresa'&&!result?.cliente&&<><p>Congelar guarda una copia que no cambiará al mover combinaciones o habilitar doble turno. Revisa los datos antes de hacerlo.</p><button disabled={busy||!rows.length||Boolean(selected?.pendientes?.length)} onClick={e=>mutate(e,`${base}/congelar`,{})}>Congelar versión para cliente</button></>}
        {clientDraft&&<div className="pr-summary"><strong>La versión fija del cliente aún no se ha generado.</strong><p>Las tarjetas nuevas aparecen automáticamente en «Empresa · ajustable» del año {year}. Para verlas aquí, completa los pendientes y usa «Congelar versión para cliente» en la proyección interna.</p><p>Ahora hay {result.empresa?.lotes?.length || 0} lotes registrados en la proyección interna de {year}. Una vez congelada, la copia del cliente conserva sus fechas y cantidades aunque después se agreguen tarjetas o cambien las prioridades.</p><button type="button" onClick={()=>setVersion('empresa')}>Revisar proyección interna</button></div>}
        {pending.length>0&&<div className="pr-message"><strong>{clientDraft?'Pendientes antes de generar la versión fija del cliente':'Datos pendientes para completar la programación'}</strong><ul>{pending.map((m,i)=><li key={i}>{m}</li>)}</ul></div>}
        {selected&&<p className="pr-muted">{selected.supuesto}</p>}
        {selected&&view==='lista'&&<div className="pr-scroll"><table><thead><tr>{['Telar','Prioridad','Tarjetas','Pedido / combinación','Unidad','Etapa','Cantidad','Responsables','Turnos','Inicio','Fin',...(version==='empresa'?['Ajustar']:[])].map(h=><th key={h}>{h}</th>)}</tr></thead><tbody>
          {rows.map(r=><tr key={r.item_id}><td>{r.telar}</td><td>{r.prioridad||'—'}</td><td>{r.numero_tarjeta || '—'}{r.numero_blanca && <small> · Blanca {r.numero_blanca}</small>}</td><td>{r.numero_orden} · {r.producto}</td><td>{r.unidad_plan||r.parte}</td><td>{r.etapa}</td><td>{r.cantidad}</td><td>{r.trabajadora_1_nombre || 'Sin asignar'}{r.trabajadora_2_nombre&&` / ${r.trabajadora_2_nombre}`}</td><td>{r.turnos}</td><td>{r.inicio||'Pendiente'}</td><td>{r.fin||'Pendiente'}</td>{version==='empresa'&&<td>{r.etapa==='TEJIDO'&&<div className="pr-actions"><button disabled={busy || !r.telar_activo} aria-label={`Subir ${r.producto} ${r.parte}`} onClick={e=>mutate(e,`${base}/cola/${r.item_id}`,{direccion:'subir'},'PATCH')}>↑</button><button disabled={busy || !r.telar_activo} aria-label={`Bajar ${r.producto} ${r.parte}`} onClick={e=>mutate(e,`${base}/cola/${r.item_id}`,{direccion:'bajar'},'PATCH')}>↓</button><button disabled={busy || !r.telar_activo || !r.trabajadora_1} onClick={()=>setEditing({...r})}>Turnos</button></div>}</td>}</tr>)}
          {!rows.length&&<tr><td colSpan={version==='empresa'?12:11}>{version==='empresa'?`Registra tarjetas de lotes de los pedidos del año ${year} para ver su producción aquí.`:'Esta copia fija no contiene producciones.'}</td></tr>}
        </tbody></table></div>}
        {selected&&view==='gantt'&&(dated.length?<div className="pr-scroll"><div className="pr-gantt" role="img" aria-label={`Diagrama de Gantt ${version} ${selected.anio}`}><div className="pr-gantt-scale"><span>{new Date(min*86400000).toISOString().slice(0,10)}</span><span>{new Date(max*86400000).toISOString().slice(0,10)}</span></div>{dated.map(r=><div className="pr-gantt-row" key={r.item_id}><div>{r.etapa==='TEJIDO'?`Telar ${r.telar}`:'Acabado'} · {r.producto} · {r.cantidad} {r.unidad_plan||r.parte}<small>{r.inicio} → {r.fin}</small></div><div className="pr-gantt-track"><span title={`${r.producto}: ${r.inicio} a ${r.fin}`} style={{left:`${(dayNumber(r.inicio)-min)/span*100}%`,width:`${(dayNumber(r.fin)-dayNumber(r.inicio)+1)/span*100}%`,background:r.etapa==='ACABADO'?'#537d73':'#9c4857'}}>{r.cantidad}</span></div></div>)}</div></div>:<p>El Gantt aparecerá al completar los pendientes de la programación para calcular las fechas.</p>)}
      </div>
      {editing&&<div className="pr-panel"><h3>Turnos · {editing.producto} · {editing.parte}</h3><form onSubmit={e=>mutate(e,`${base}/cola/${editing.item_id}`,{turnos:editing.turnos},'PATCH')}><div className="pr-grid"><F label="Turnos"><select value={editing.turnos} onChange={e=>setEditing({...editing,turnos:Number(e.target.value)})}><option value={1}>Un turno</option><option value={2} disabled={!assigned(editing?.telar_id,2)}>Dos turnos</option></select></F><p>Se usarán las trabajadoras de la asignación anual del telar.</p></div><div className="pr-actions"><button disabled={busy}>Guardar y recalcular</button><button type="button" onClick={()=>setEditing(null)}>Cancelar</button></div></form></div>}
    </>)}
  </>
}
