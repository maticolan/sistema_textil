import { useCallback, useEffect, useRef, useState } from 'react'
import './Produccion.css'
import Planificacion from './Planificacion.jsx'
import Despachos from './Despachos.jsx'
import Capacidad from './Capacidad.jsx'
import Equipo from './Equipo.jsx'
import Pedidos from './Pedidos.jsx'
import SectionIntro from './SectionIntro.jsx'
import LoomFields from './LoomFields.jsx'
import { createRequestGate } from './latestRequest.js'
import { usePolling } from './usePolling.js'
import { useNotice, useDismissNotices } from './useNotice.js'

const localDay = () => new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Lima' }).format(new Date())
const fmt = value => Number(value || 0).toLocaleString('es-PE', { maximumFractionDigits: 2 })
const empty = { detalles: [], tarjetas: [], procesos: [], combinaciones: [], estandares: [], registros: [], avances: [], ordenes: [], blancas: [], telares: [] }
function processNames(value) {
  try { return JSON.parse(value || '[]').map(p => p.nombre).join(', ') || '—' }
  catch { return '—' }
}
const recordAmount = r => r.codigo === 'REMETIDO' ? (r.completa_proceso ? 'Terminado' : 'En curso') : fmt(r.cantidad_procesada)
function Field({ label, children }) { return <label className="pr-field"><span>{label}</span>{children}</label> }
function Grid({ headers, rows, emptyText = 'Todavía no hay datos registrados.' }) {
  return <div className="pr-scroll"><table><thead><tr>{headers.map(h => <th key={h}>{h}</th>)}</tr></thead><tbody>
    {rows.length ? rows.map((row, i) => <tr key={i}>{row.map((v, j) => <td key={j}>{v}</td>)}</tr>) : <tr><td colSpan={headers.length}>{emptyText}</td></tr>}
  </tbody></table></div>
}

export default function Produccion({ apiUrl, fetchConToken, admin, initialTab = 'registro',onPedidos }) {
  const [data, setData] = useState(empty)
  const [metrics, setMetrics] = useState([])
  const [tab, setTab] = useState(admin && initialTab === 'registro' ? 'registros' : initialTab)
  const dashboard = admin && initialTab === 'rendimiento'
  const ordersOnly=admin && initialTab==='pedidos'
  const [panel, setPanel] = useState({ tejido_hoy: 0, avance_semanal: [], historico_calidad: [] })
  const [editing, setEditing] = useState(null)
  const setMessage=useNotice('produccion')
  const syncNotice=useNotice('produccion-sync')
  const dismissNotices=useDismissNotices()
  const [connection,setConnection]=useState('conectando')
  const [refreshKey,setRefreshKey]=useState(0)
  const [loading, setLoading] = useState(true)
  const [loaded, setLoaded] = useState(false)
  const [busy, setBusy] = useState(false)
  const [record, setRecord] = useState({ tarjeta_id: '', blanca_id:'', proceso_id: '', cantidad: '', turno:1, fecha: localDay(), completar: false, observaciones: '' })
  const [card, setCard] = useState({ detalle_id: '', numero_tarjeta: '', unidades: '', planta: 'Planta propia', tejido_externo:false,telar_id:'',telar_a_id:'',telar_b_id:'',fecha_urdido: localDay(), urdido_completo: false,numero_blanca:'',numero_blanca_a:'',numero_blanca_b:'' })
  const [assigning, setAssigning] = useState(null)
  const [workDay,setWorkDay] = useState(localDay())
  const [std, setStd] = useState({ combina_id: '', meta_tejido_diaria: '', dias_remetido: '', unidades_por_lote: '', vigente_desde: localDay(),parte:'UNICA',meta_acabado_diaria:'',minutos_acabado_prenda:'' })
  const [year, setYear] = useState('')
  const [orderId, setOrderId] = useState('')
  const [cardYear, setCardYear] = useState('')
  const [cardOrder, setCardOrder] = useState('')
  const [work, setWork] = useState('TEJIDO')
  const [filterDate, setFilterDate] = useState(localDay())
  const [workerId, setWorkerId] = useState('')
  const requestGate = useRef(createRequestGate())
  const syncGate=useRef(createRequestGate())
  const lastVersion=useRef(null),lastFull=useRef(0),childBusy=useRef(false)
  const mutationLock = useRef(false)
  const onChildBusy=useCallback(value=>{
    childBusy.current=value
    if(value){requestGate.current.invalidate();syncGate.current.invalidate()}
  },[])
  useEffect(()=>dismissNotices(),[tab,dismissNotices])
  useEffect(() => {
    const timer=setInterval(()=>setWorkDay(localDay()),30000)
    return ()=>clearInterval(timer)
  },[])
  const api = useCallback(async (path, body, method = 'POST') => {
    const response = await fetchConToken(`${apiUrl}/produccion/${path}`, body === undefined ? {} : {
      method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
    })
    if (response.status >= 500 && !response.headers.get('content-type')?.includes('application/json')) throw new Error('La API no está disponible. Se volverá a intentar automáticamente.')
    const result = await response.json()
    if (!response.ok || result.estado !== 'exito') throw new Error(result.mensaje || 'No se pudo completar la operación.')
    return result
  }, [apiUrl, fetchConToken])
  const refresh = useCallback(async () => {
    const current = requestGate.current.begin()
    try {
      const [d, m, p] = await Promise.all([api(ordersOnly?'pedidos':'datos'), admin && !ordersOnly ? api('rendimiento') : Promise.resolve({ rendimiento: [] }), admin && !ordersOnly ? api('panel') : Promise.resolve(null)])
      if (current()) { setData({...empty,...d}); setLoaded(true); setMetrics(m.rendimiento); if (p) setPanel(p);setRefreshKey(k=>k+1);lastFull.current=Date.now();return true }
    } catch (e) { if (current()) {setConnection('sin conexión');syncNotice({ error: true, text: e.message },{dedupe:true})} }
    finally { if (current()) setLoading(false) }
    return false
  }, [api, admin,ordersOnly,syncNotice])
  const synchronize=useCallback(async()=>{
    if(mutationLock.current || childBusy.current)return
    const current=syncGate.current.begin()
    try{
      const update=await api('actualizacion')
      if(!current() || mutationLock.current || childBusy.current)return
      if(lastVersion.current!==update.version || Date.now()-lastFull.current>=30000){
        if(!await refresh())return
        if(!current())return
        lastVersion.current=update.version
      }
      setConnection('conectado')
      syncNotice(null)
    }catch(e){if(current()){setConnection('sin conexión');setLoading(false);syncNotice({error:true,text:e.message},{dedupe:true})}}
  },[api,refresh,syncNotice])
  usePolling(synchronize,tab!=='equipo')
  useEffect(() => {
    const gate = requestGate.current
    const sync=syncGate.current
    return () => { gate.invalidate();sync.invalidate() }
  }, [synchronize])
  async function submit(event, path, body, reset, method = 'POST') {
    event.preventDefault()
    if (mutationLock.current) return
    mutationLock.current = true
    syncGate.current.invalidate()
    requestGate.current.invalidate()
    setBusy(true); setMessage(null)
    try {
      const result = await api(path, body, method)
      if (reset) reset(result)
      setMessage({ text: result.mensaje })
      await refresh()
    } catch (e) { setMessage({ error: true, text: e.message }) }
    finally { mutationLock.current = false; setBusy(false) }
  }
  const current = data.tarjetas.find(t => String(t.tarjeta_id) === record.tarjeta_id)
  const process = data.procesos.find(p => p.codigo === work)
  const isRem = process?.codigo === 'REMETIDO'
  const years = [...new Set(data.ordenes.map(o => String(o.anio)))].sort().reverse()
  const cards = data.tarjetas.filter(t => String(t.orden_id) === orderId && String(t.anio) === year && t.estado === 'ACTIVA')
  const faces = work === 'TEJIDO' && data.combinaciones.find(c => c.combina_id === current?.combina_id)?.tipo_nombre?.toLowerCase().includes('poncho')
  const progress = (id, code) => {
    const p = data.procesos.find(v => v.codigo === code)
    return data.avances.find(v => v.tarjeta_id === id && v.proceso_id === p?.proceso_id)
  }
  const cardDetail=data.detalles.find(d=>String(d.detalle_id)===String(card.detalle_id))
  const requiredSize=data.combinaciones.find(c=>c.combina_id===cardDetail?.combina_id)?.tamano_telar_requerido
  const cardLooms=data.telares.filter(l=>!requiredSize || l.tamano===requiredSize)
  const white=data.blancas.find(b=>String(b.blanca_id)===record.blanca_id && b.tarjeta_id===current?.tarjeta_id)
  const remaining=current && !isRem ? Math.max(0,work==='TEJIDO' ? (white ? Number(current.total_piezas_tejer)-Number(white.tejidas) : 0) : Number(current.tejidas)-Number(progress(current.tarjeta_id,'ACABADO')?.cantidad || 0)) : null
  const quantityInvalid=!isRem && (!record.cantidad || Number(record.cantidad)<=0 || Number(record.cantidad)>remaining)
  const cardPoncho=data.combinaciones.find(c=>c.combina_id===cardDetail?.combina_id)?.tipo_nombre?.toLowerCase().includes('poncho')
  const stdPoncho=data.combinaciones.find(c=>String(c.combina_id)===String(std.combina_id))?.tipo_nombre?.toLowerCase().includes('poncho')
  function openLoomAssignment(t){
    const whites=data.blancas.filter(b=>b.tarjeta_id===t.tarjeta_id)
    const a=whites.find(b=>b.parte==='A'),b=whites.find(b=>b.parte==='B')
    const poncho=data.combinaciones.find(c=>c.combina_id===t.combina_id)?.tipo_nombre?.toLowerCase().includes('poncho')
    setAssigning({...t,poncho,telar_id:poncho?'':String(t.telar_id || ''),telar_a_id:String(a?.telar_id || ''),telar_b_id:String(b?.telar_id || ''),locked:{telar_a_id:Boolean(a?.telar_id),telar_b_id:Boolean(b?.telar_id)}})
  }
  const whiteLoomLabel=b=>b.telar_id?`${b.telar_numero}${b.telar_nombre?' · '+b.telar_nombre:''}`:'Pendiente de asignar'
  function cardLoomLabel(t){
    if(t.tejido_externo)return 'Otra planta'
    const whites=data.blancas.filter(b=>b.tarjeta_id===t.tarjeta_id)
    const poncho=whites.some(b=>b.parte==='A' || b.parte==='B')
    const pending=poncho ? whites.length!==2 || whites.some(b=>!b.telar_id) : !t.telar_id
    return <>{poncho ? whites.map(b=><div key={b.blanca_id}>Cara {b.parte}: {whiteLoomLabel(b)}</div>) : t.telar_id?`${t.telar_numero} · ${t.telar_nombre || t.telar_tamano || ''}`:'Pendiente de asignar'}{pending && admin && <button type="button" onClick={()=>openLoomAssignment(t)}>Asignar {poncho?'telares':'telar'}</button>}</>
  }
  const individual = metrics.filter(r => String(r.user_id) === workerId && (!filterDate || r.fecha === filterDate))
  const workerTotals = code => individual.filter(r => r.proceso === 'TEJIDO' && r.unidad === code).reduce((total,r) => total + Number(r.cantidad),0)
  const tabs = admin ? [['registros', 'Trabajo y correcciones'], ['tarjetas', 'Lotes y tarjetas'], ['estandares', 'Metas'], ['anual','Programación anual'], ['planificacion', 'Capacidad estimada'], ['despachos','Despachos'],['equipo','Avance del equipo']] : [['registro', 'Registrar trabajo'], ['tarjetas', 'Lotes y tarjetas'], ['despachos','Despachos'],['equipo','Avance del equipo']]
  if (loading) return <section className="produccion" aria-busy="true">Cargando producción…</section>
  return <section className="produccion">
    <SectionIntro section={ordersOnly?'ADMINISTRACIÓN':'PRODUCCIÓN'} title={ordersOnly?'Pedidos':dashboard ? 'Panel de desempeño' : admin ? 'Control de producción' : 'Registra tu avance diario'} description={ordersOnly?'Crea pedidos, agrega combinaciones y actualiza las cantidades solicitadas.':dashboard ? 'Producción diaria, avance semanal y cumplimiento de metas.' : admin ? 'Consulta los lotes y corrige registros cuando haya una equivocación.' : 'Elige la tarjeta y registra el trabajo realizado.'}>
      {tab!=='equipo' && <span className={`pr-sync ${connection==='sin conexión'?'is-offline':''}`}>{connection==='sin conexión'?'Sin conexión · reintentando automáticamente':connection==='conectando'?'Conectando…':'Sincronización automática · cada segundo'}</span>}
    </SectionIntro>
    {!dashboard && !ordersOnly && <nav className="pr-tabs" aria-label="Producción">{tabs.map(([id, label]) => <button type="button" key={id} aria-pressed={tab === id} onClick={() => setTab(id)}>{label}</button>)}</nav>}
    {!loaded && <div className="pr-panel"><h3>Producción sin conexión</h3><p>No se muestran cifras hasta recuperar los datos del servidor.</p></div>}
    {loaded && tab === 'registro' && !admin && <>
      <div className="pr-panel"><h3>Registrar trabajo</h3>
        <ol className="pr-steps"><li>Elige el año y el pedido que estás trabajando.</li><li>Busca el número de la tarjeta amarilla de tu rollo.</li><li>Indica qué trabajo hiciste y cuánto avanzaste en tu jornada.</li></ol>
        <div className="pr-grid">
          <Field label="1. Año del pedido"><select value={year} onChange={e => { setYear(e.target.value); setOrderId(''); setRecord({ ...record, tarjeta_id:'', blanca_id:'' }) }}><option value="">Seleccionar año</option>{years.map(y => <option key={y}>{y}</option>)}</select></Field>
          <Field label="2. Pedido"><select disabled={!year} value={orderId} onChange={e => { setOrderId(e.target.value); setRecord({ ...record, tarjeta_id:'', blanca_id:'' }) }}><option value="">Seleccionar pedido</option>{data.ordenes.filter(o => String(o.anio) === year).map(o => <option key={o.orden_id} value={o.orden_id}>{o.numero_orden}</option>)}</select></Field>
        </div>
        {orderId && !cards.length && <p className="pr-message">Este pedido todavía no tiene tarjetas activas. Solicita al administrador que registre la tarjeta de tu rollo.</p>}
        <form onSubmit={e => submit(e, 'registros', { ...record, fecha:localDay(),proceso_id:process?.proceso_id, cantidad: isRem ? 0 : record.cantidad }, () => setRecord({ ...record, cantidad: '', completar: false, observaciones: '', procesos_realizados:[] }))}>
          <Field label="3. Número de tarjeta amarilla"><select required disabled={!orderId} value={record.tarjeta_id} onChange={e => setRecord({ ...record, tarjeta_id: e.target.value, blanca_id:'' })}><option value="">Seleccionar tarjeta</option>{cards.map(t => <option key={t.tarjeta_id} value={t.tarjeta_id}>{t.numero_tarjeta} · {t.producto} · {t.planta}</option>)}</select></Field>
          <fieldset className="pr-work"><legend>4. Trabajo realizado</legend><div className="pr-actions">{[['REMETIDO','Remetido'],['TEJIDO','Tejido'],['ACABADO','Prendas acabadas']].map(([code,label]) => <button key={code} type="button" aria-pressed={work===code} onClick={() => { setWork(code); setRecord({ ...record, cantidad:'', completar:false, procesos_realizados:[] }) }}>{label}</button>)}</div></fieldset>
          <div className="pr-grid">
            {work === 'TEJIDO' && <Field label="Tarjeta blanca y parte de tejido"><select required value={record.blanca_id} onChange={e=>setRecord({...record,blanca_id:e.target.value})}><option value="">Seleccionar tarjeta blanca</option>{data.blancas.filter(b=>String(b.tarjeta_id)===record.tarjeta_id).map(b=><option key={b.blanca_id} value={b.blanca_id}>{b.numero} · {b.parte==='UNICA'?'Prenda completa':`Poncho cara ${b.parte}`} · {fmt(b.tejidas)} tejidas{b.telar_id?` · Telar ${b.telar_numero}`:''}</option>)}</select></Field>}
            <Field label="Jornada de 8 horas"><select value={record.turno} onChange={e=>setRecord({...record,turno:Number(e.target.value)})}><option value={1}>Primer turno</option><option value={2}>Segundo turno</option></select></Field>
            <Field label="Fecha del trabajo · hoy en Perú"><input type="date" readOnly value={workDay} /></Field>
            {!isRem && <Field label={faces ? 'Caras tejidas de la parte seleccionada · admite 0.5, 1.5…' : 'Cantidad de prendas · admite 0.5, 1.5…'}><input type="number" min="0.01" max={remaining ?? undefined} step="0.01" required disabled={!current || (work==='TEJIDO' && !white) || remaining===0} value={record.cantidad} onChange={e => setRecord({ ...record, cantidad: e.target.value })} /></Field>}
            <Field label="Observaciones"><input maxLength={2000} value={record.observaciones} onChange={e => setRecord({ ...record, observaciones: e.target.value })} /></Field>
          </div>
          {current && <p className="pr-summary">Pedido {current.numero_orden} · {current.producto} · Tarjeta {current.numero_tarjeta}: {fmt(current.tejidas)} de {fmt(current.total_piezas_tejer)} prendas completas reunidas. Remetido: {progress(current.tarjeta_id, 'REMETIDO')?.estado || 'PENDIENTE'}.</p>}
          {remaining!==null && <p className={Number(record.cantidad)>remaining ? 'pr-message pr-error' : 'pr-muted'} role="status">{work==='TEJIDO' && !white ? 'Selecciona una tarjeta blanca para ver cuánto falta.' : remaining===0 ? (work==='TEJIDO' ? 'Esta tarjeta blanca ya tiene todo el tejido registrado.' : 'No hay prendas tejidas pendientes de acabado.') : `Puedes registrar hasta ${fmt(remaining)} ${faces?'caras de esta parte':'prendas'} más en este trabajo.`}</p>}
          {isRem && <><p>Si el remetido dura dos días: el primer día guarda el avance sin marcar «Terminé»; el segundo día registra otra jornada y marca el cierre si ya terminaste. Puedes continuar los días que necesites.</p>{current?.remetido && <p className="pr-summary">{current.remetido.jornadas} jornadas registradas en {current.remetido.dias} días de trabajo. Estándar de esta combinación: {current.remetido.dias_estandar == null ? 'pendiente de configurar' : `${fmt(current.remetido.dias_estandar)} días por rollo`}. El cierre depende de que el trabajo esté terminado.</p>}<label className="pr-check"><input type="checkbox" checked={record.completar} onChange={e => setRecord({ ...record, completar: e.target.checked })} />Terminé todo el remetido del rollo</label></>}
          {work === 'ACABADO' && <><p>Ingresa las prendas terminadas en tu jornada. Se comparan con la meta diaria de acabado; en ponchos se cuentan prendas con ambas caras reunidas.</p><details><summary>Indicar procesos realizados (opcional)</summary><div className="pr-processes">{data.procesos.filter(p => ['ACABADO','FINAL'].includes(p.etapa) && p.codigo !== 'ACABADO').map(p => <label className="pr-check" key={p.proceso_id}><input type="checkbox" checked={(record.procesos_realizados || []).includes(p.proceso_id)} onChange={e => setRecord({ ...record, procesos_realizados:e.target.checked ? [...(record.procesos_realizados || []),p.proceso_id] : record.procesos_realizados.filter(id => id !== p.proceso_id) })}/>{p.nombre}</label>)}</div></details></>}
          {work === 'TEJIDO' && <p className="pr-muted">Primero debe estar terminado el remetido. Si hoy terminaste de remeter y también tejiste, guarda un registro de cada trabajo. En ponchos registra por separado la cara A y la cara B de sus tarjetas blancas.</p>}
          <button className="pr-primary" disabled={busy || !record.tarjeta_id || !process || quantityInvalid}>{busy ? 'Guardando…' : 'Guardar trabajo'}</button>
        </form>
      </div>
      <div className="pr-panel"><h3>Últimos registros</h3><Grid headers={['Fecha', 'Tarjeta', 'Trabajadora', 'Trabajo', 'Avance', 'Procesos indicados']} rows={data.registros.map(r => [r.fecha_hora.slice(0,10), r.numero_tarjeta, r.trabajadora, `${r.proceso}${r.parte && r.parte!=='UNICA' ? ' · parte '+r.parte : ''}`, recordAmount(r),processNames(r.procesos_realizados)])} /></div>
    </>}
    {loaded && tab === 'registros' && admin && <div className="pr-panel"><h3>Trabajo de las trabajadoras</h3><p>Aquí ves el trabajo que ellas han ingresado y puedes corregir una equivocación. Cada corrección guarda su motivo y el valor anterior.</p>
      <Grid headers={['Fecha','Tarjeta','Trabajadora','Trabajo','Avance','Procesos indicados','Acciones']} rows={data.registros.map(r => [r.fecha_hora.slice(0,10),r.numero_tarjeta,r.trabajadora,`${r.proceso}${r.parte && r.parte!=='UNICA' ? ' · parte '+r.parte : ''}`,recordAmount(r),processNames(r.procesos_realizados),<button type="button" onClick={() => setEditing({ ...r, fecha: r.fecha_hora.slice(0,10), cantidad: r.cantidad_procesada || '0', completar: Boolean(r.completa_proceso), motivo: '' })}>Corregir</button>])} />
      {editing && <form className="pr-edit" onSubmit={e => submit(e,`registros/${editing.registro_id}`,editing,() => setEditing(null),'PATCH')}>
        <h3>Corregir {editing.proceso} · tarjeta {editing.numero_tarjeta}</h3><p>Trabajadora: {editing.trabajadora}</p><div className="pr-grid">
          <Field label="Jornada de 8 horas"><select value={editing.turno} onChange={e=>setEditing({...editing,turno:Number(e.target.value)})}><option value={1}>Primer turno</option><option value={2}>Segundo turno</option></select></Field><Field label="Fecha del trabajo"><input required type="date" max={localDay()} value={editing.fecha} onChange={e => setEditing({ ...editing, fecha: e.target.value })} /></Field>
          {editing.codigo !== 'REMETIDO' && <Field label="Cantidad de prendas"><input required type="number" min="0.01" step="0.01" value={editing.cantidad} onChange={e => setEditing({ ...editing, cantidad: e.target.value })} /></Field>}
          <Field label="Observaciones"><input maxLength={2000} value={editing.observaciones || ''} onChange={e => setEditing({ ...editing, observaciones: e.target.value })} /></Field>
          <Field label="Motivo de la corrección"><input required maxLength={500} value={editing.motivo} onChange={e => setEditing({ ...editing, motivo: e.target.value })} /></Field>
        </div>
        {editing.codigo === 'REMETIDO' && <label className="pr-check"><input type="checkbox" checked={editing.completar} onChange={e => setEditing({ ...editing, completar: e.target.checked })} />Remetido completo</label>}
        <div className="pr-actions"><button disabled={busy} className="pr-primary">Guardar corrección</button><button disabled={busy} type="button" onClick={() => setEditing(null)}>Cancelar</button></div>
      </form>}
    </div>}
    {loaded && tab === 'tarjetas' && <>
      {admin && <div className="pr-panel"><h3>Crear tarjeta para un rollo urdido</h3><p>Un pedido puede dividirse en varios rollos, cada uno con su tarjeta amarilla.</p>
        <form onSubmit={e => submit(e, 'tarjetas', card, () => setCard({ ...card, numero_tarjeta: '', numero_blanca:'',numero_blanca_a:'',numero_blanca_b:'',unidades: '', urdido_completo: false }))}>
          <div className="pr-grid">
            <Field label="Año del pedido"><select required value={cardYear} onChange={e => { setCardYear(e.target.value); setCardOrder(''); setCard({ ...card, detalle_id:'',telar_id:'',telar_a_id:'',telar_b_id:'' }) }}><option value="">Seleccionar año</option>{years.map(y => <option key={y}>{y}</option>)}</select></Field>
            <Field label="Pedido"><select required disabled={!cardYear} value={cardOrder} onChange={e => { setCardOrder(e.target.value); setCard({ ...card, detalle_id:'',telar_id:'',telar_a_id:'',telar_b_id:'' }) }}><option value="">Seleccionar pedido</option>{data.ordenes.filter(o => String(o.anio) === cardYear).map(o => <option key={o.orden_id} value={o.orden_id}>{o.numero_orden}</option>)}</select></Field>
            <Field label="Combinación del pedido"><select required disabled={!cardOrder} value={card.detalle_id} onChange={e => setCard({ ...card, detalle_id: e.target.value,telar_id:'',telar_a_id:'',telar_b_id:'' })}><option value="">Seleccionar combinación</option>{data.detalles.filter(d => String(d.orden_id) === cardOrder && String(d.anio) === cardYear).map(d => <option key={d.detalle_id} value={d.detalle_id}>{d.numero_orden} · {d.producto} · {fmt(Number(d.cantidad_solicitada)-Number(d.asignadas))} sin asignar</option>)}</select></Field>
            <Field label="Número de tarjeta amarilla"><input required maxLength={20} value={card.numero_tarjeta} onChange={e => setCard({ ...card, numero_tarjeta: e.target.value })} /></Field>
            {(cardPoncho ? [['numero_blanca_a','Tarjeta blanca · poncho parte A'],['numero_blanca_b','Tarjeta blanca · poncho parte B']] : [['numero_blanca','Número de tarjeta blanca']]).map(([key,label])=><Field key={key} label={label}><input required maxLength={20} value={card[key]} onChange={e=>setCard({...card,[key]:e.target.value})}/></Field>)}
            <Field label="Prendas que saldrán de este rollo"><input required type="number" min="1" step="1" value={card.unidades} onChange={e => setCard({ ...card, unidades: e.target.value })} /></Field>
            <Field label="Lugar de tejido"><select value={card.tejido_externo?'EXTERNA':'PROPIA'} onChange={e=>setCard({...card,tejido_externo:e.target.value==='EXTERNA',planta:e.target.value==='EXTERNA'?'':'Planta propia',telar_id:'',telar_a_id:'',telar_b_id:''})}><option value="PROPIA">Planta propia</option><option value="EXTERNA">Otra planta</option></select></Field>
            {card.tejido_externo ? <Field label="Nombre de la otra planta"><input required maxLength={80} value={card.planta} onChange={e => setCard({ ...card, planta: e.target.value })} /></Field> : <LoomFields poncho={cardPoncho} looms={cardLooms} value={card} onChange={setCard} disabled={!cardDetail}/>}
            {cardPoncho && <p className="pr-muted">El rollo conserva una tarjeta amarilla. Cada cara de tejido tiene su tarjeta blanca y, en planta propia, un telar distinto.</p>}
            {requiredSize==='GRANDE' && <p className="pr-muted">Las mantas se tejen únicamente en el telar grande.</p>}
            <Field label="Fecha de término del urdido"><input required type="date" max={localDay()} value={card.fecha_urdido} onChange={e => setCard({ ...card, fecha_urdido: e.target.value })} /></Field>
          </div>
          <label className="pr-check"><input type="checkbox" required checked={card.urdido_completo} onChange={e => setCard({ ...card, urdido_completo: e.target.checked })} />Confirmo que el urdido del rollo está completo</label>
          <button className="pr-primary" disabled={busy}>Crear tarjeta</button>
        </form>
      </div>}
      <div className="pr-panel"><h3>Lotes identificados por tarjeta</h3><p>Los pedidos y sus cantidades se administran en Administración → Pedidos.</p>{admin && onPedidos && <button type="button" onClick={onPedidos}>Ir a Administración → Pedidos</button>}<Grid headers={['Tarjeta amarilla','Tarjetas blancas','Orden','Combinación','Planta','Telar','Prendas reunidas / objetivo','Remetido','Tejido','Acabado']} rows={data.tarjetas.map(t => [t.numero_tarjeta,data.blancas.filter(b=>b.tarjeta_id===t.tarjeta_id).map(b=>`${b.numero} (${b.parte})`).join(' / '),t.numero_orden,t.producto,t.planta,cardLoomLabel(t),`${fmt(t.tejidas)} / ${fmt(t.total_piezas_tejer)}`,progress(t.tarjeta_id,'REMETIDO')?.estado,progress(t.tarjeta_id,'TEJIDO')?.estado,`${fmt(t.acabadas)} / ${fmt(t.total_piezas_tejer)}`])} /></div>
      {assigning && admin && <div className="pr-panel"><h3>Asignar {assigning.poncho?'telares':'telar'} · tarjeta {assigning.numero_tarjeta}</h3><p>Completa el destino de las piezas que todavía no tienen telar registrado.</p><form onSubmit={e=>submit(e,`tarjetas/${assigning.tarjeta_id}/telar`,{telar_id:assigning.telar_id,telar_a_id:assigning.telar_a_id,telar_b_id:assigning.telar_b_id},()=>setAssigning(null),'PATCH')}><div className="pr-grid"><LoomFields poncho={assigning.poncho} value={assigning} onChange={setAssigning} locked={assigning.locked} looms={data.telares.filter(l=>{const required=data.combinaciones.find(c=>c.combina_id===assigning.combina_id)?.tamano_telar_requerido;return !required || l.tamano===required})}/></div><div className="pr-actions"><button disabled={busy} className="pr-primary">Guardar {assigning.poncho?'telares':'telar'}</button><button type="button" disabled={busy} onClick={()=>setAssigning(null)}>Cancelar</button></div></form></div>}
    </>}
    {loaded && tab==='pedidos' && admin && <Pedidos data={data} busy={busy} submit={submit}/>}
    {loaded && dashboard && <>
      <div className="pr-dashboard-grid">
        <div className="pr-panel"><h3>🧶 Producción diaria de tejido</h3><strong className="pr-kpi">{fmt(panel.tejido_hoy)}</strong><p>Piezas o partes tejidas hoy</p></div>
        <div className="pr-panel"><h3>📈 Avance semanal de planta</h3><p>Producción registrada por área en los últimos siete días.</p><Grid headers={['Área','Cantidad']} rows={panel.avance_semanal.map(r => [r.area,fmt(r.total)])} /></div>
      </div>
      {panel.historico_calidad.length > 0 && <div className="pr-panel"><h3>Histórico de control de calidad</h3><p>Registros anteriores de aprobadas y rechazadas, conservados para consulta.</p><Grid headers={['Trabajadora','Aprobadas','Rechazadas']} rows={panel.historico_calidad.map(r => [r.trabajadora,fmt(r.aprobadas),fmt(r.rechazadas)])} /></div>}
    </>}
    {loaded && tab === 'rendimiento' && admin && <div className="pr-panel"><h3>Rendimiento por jornada de 8 horas</h3><p>La cantidad registrada se compara con la meta de la combinación para ese proceso y turno. En tejido de ponchos se suman las caras A y B de la trabajadora: 2 A + 2 B cumplen una meta de 4 caras.</p>
      <div className="pr-filter"><Field label="Fecha del rendimiento"><input type="date" value={filterDate} onChange={e => setFilterDate(e.target.value)} /></Field><button type="button" onClick={() => setFilterDate('')}>Ver todas las fechas</button><button type="button" onClick={() => setFilterDate(localDay())}>Ver hoy</button></div>
      <Grid headers={['Día','Turno','Trabajadora','Combinación','Proceso','A','B','Total','Unidad','Meta / 8 h','Diferencia','Cumplimiento']} rows={metrics.filter(r => !filterDate || r.fecha === filterDate).map(r => [r.fecha,r.turno,r.trabajadora,r.producto,r.proceso,r.unidad==='caras'?fmt(r.cantidad_a):'—',r.unidad==='caras'?fmt(r.cantidad_b):'—',fmt(r.cantidad),r.unidad,r.meta?fmt(r.meta):'Sin meta',r.diferencia===null?'—':fmt(r.diferencia),r.rendimiento === null ? '—' : `${fmt(r.rendimiento)} %`])} />
      <p className="pr-muted">Tejido y prendas acabadas se comparan por separado. No se suman piezas repetidas entre procesos ni se duplica la meta al trabajar las dos caras del poncho. La comparación usa jornadas completas de 8 horas.</p>
      <h3 className="pr-spaced-heading">Desempeño por trabajadora</h3><Field label="Trabajadora"><select value={workerId} onChange={e => setWorkerId(e.target.value)}><option value="">Seleccionar trabajadora</option>{data.trabajadoras?.map(w => <option key={w.user_id} value={w.user_id}>{w.nombre}</option>)}</select></Field>
      {workerId && <><p>Se usa el filtro de fecha de arriba. «Ver todas las fechas» muestra el historial disponible.</p><div className="worker-summary"><p>Prendas tejidas<strong>{fmt(workerTotals('prendas'))}</strong></p><p>Caras de poncho tejidas<strong>{fmt(workerTotals('caras'))}</strong></p><p>Prendas acabadas<strong>{fmt(individual.filter(r=>r.proceso==='ACABADO').reduce((n,r)=>n+Number(r.cantidad),0))}</strong></p></div><Grid headers={['Fecha','Turno','Combinación','Trabajo','Cantidad','Unidad','Meta / 8 h','Cumplimiento']} rows={individual.map(r => [r.fecha,r.turno,r.producto,r.proceso,fmt(r.cantidad),r.unidad,r.meta?fmt(r.meta):'Sin meta',r.rendimiento==null?'Sin cálculo':`${fmt(r.rendimiento)} %`])}/><p className="pr-muted">Cada fila conserva su comparación por combinación y jornada. Remetido muestra jornadas registradas; no se convierte a prendas ni se mezcla con el porcentaje de tejido.</p></>}
    </div>}
    {loaded && tab === 'estandares' && admin && <>
      <div className="pr-panel"><h3>Estándar por combinación</h3><p>Los estándares tienen fecha de vigencia. Los cambios no recalculan el rendimiento ya registrado.</p>
        <form onSubmit={e => submit(e,'estandares',std)}><div className="pr-grid">
          <Field label="Combinación"><select required value={std.combina_id} onChange={e => setStd({ ...std, combina_id: e.target.value, parte:'UNICA' })}><option value="">Seleccionar combinación</option>{data.combinaciones.map(c => <option key={c.combina_id} value={c.combina_id}>{c.producto}</option>)}</select></Field>
          <p className="pr-muted">{stdPoncho?'Meta conjunta de caras A+B por jornada de 8 horas. Acabado se mide en ponchos completos.':'Metas de prendas por jornada de 8 horas.'} Remetido y prendas por rollo pueden completarse cuando se reciban esos datos.</p>
          {[['meta_tejido_diaria',stdPoncho?'Meta de caras A+B / 8 h':'Meta de tejido · prendas / 8 h','0.01','0.01'],['dias_remetido','Días de remetido por lote','0','0.01'],['unidades_por_lote',stdPoncho?'Ponchos completos por lote':'Prendas por lote','1','1'],['meta_acabado_diaria','Meta de acabado · prendas / 8 h','0.01','0.01']].map(([key,label,min,step]) => <Field key={key} label={label}><input type="number" required={key==='meta_tejido_diaria'} min={min} step={step} value={std[key]} onChange={e => setStd({ ...std, [key]: e.target.value })} /></Field>)}
          <Field label="Vigente desde"><input type="date" required value={std.vigente_desde} onChange={e => setStd({ ...std, vigente_desde: e.target.value })} /></Field>
        </div><button disabled={busy} className="pr-primary">Guardar estándar</button></form>
      </div>
      <div className="pr-panel"><h3>Estándares registrados</h3><Grid headers={['Combinación','Meta de tejido','Desde','Piezas o caras / 8 h','Días de remetido','Prendas / rollo','Prendas de acabado / 8 h']} rows={data.estandares.map(s => [data.combinaciones.find(c => c.combina_id===s.combina_id)?.producto,data.combinaciones.find(c=>c.combina_id===s.combina_id)?.tipo_nombre?.toLowerCase().includes('poncho')?'Caras A+B':'Prendas',s.vigente_desde,s.meta_tejido_diaria?fmt(s.meta_tejido_diaria):'—',s.dias_remetido===null?'Pendiente':fmt(s.dias_remetido),s.unidades_por_lote?fmt(s.unidades_por_lote):'Pendiente',s.meta_acabado_diaria?fmt(s.meta_acabado_diaria):'Pendiente'])} /></div>
    </>}
    {loaded && tab === 'planificacion' && admin && <Capacidad api={api} production={data} onProgramacion={() => setTab('anual')}/>}
    {loaded && tab==='anual' && admin && <Planificacion api={api} refreshKey={refreshKey} onBusyChange={onChildBusy} onTarjetas={()=>setTab('tarjetas')}/>}
    {loaded && tab==='despachos' && <Despachos api={api} admin={admin} refreshKey={refreshKey} onBusyChange={onChildBusy}/>}
    {loaded && tab==='equipo' && <Equipo apiUrl={apiUrl}/>}
  </section>
}
