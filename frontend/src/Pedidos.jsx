import { useState } from 'react'

const Field=({label,children})=><label className="pr-field"><span>{label}</span>{children}</label>
const emptyLine=()=>({combina_id:'',cantidad:''})
export default function Pedidos({data,busy,submit}) {
  const [order,setOrder]=useState({numero_orden:'',anio:new Date().getFullYear()})
  const [year,setYear]=useState(''),[orderId,setOrderId]=useState('')
  const [lines,setLines]=useState([emptyLine()])
  const years=[...new Set(data.ordenes.map(o=>String(o.anio)))].sort().reverse()
  const details=data.detalles.filter(d=>(!year || String(d.anio)===year) && (!orderId || String(d.orden_id)===orderId))
  const existing=id=>data.detalles.find(d=>String(d.orden_id)===orderId && String(d.combina_id)===String(id))
  function change(index,key,value){setLines(lines.map((r,i)=>i===index?{...r,[key]:value}:r))}
  function choose(index,id){setLines(lines.map((r,i)=>i===index?{combina_id:id,cantidad:existing(id)?.cantidad_solicitada || ''}:r))}
  function edit(detail){
    const row={combina_id:String(detail.combina_id),cantidad:detail.cantidad_solicitada}
    if(orderId!==String(detail.orden_id))setLines([row])
    else setLines(previous=>previous.some(r=>r.combina_id===row.combina_id)?previous.map(r=>r.combina_id===row.combina_id?row:r):previous.length===1&&!previous[0].combina_id?[row]:[...previous,row])
    setYear(String(detail.anio));setOrderId(String(detail.orden_id))
  }
  return <>
    <div className="pr-panel"><h3>Nuevo pedido</h3><p>Registra el número del pedido y su año. Después agrega las combinaciones y cantidades solicitadas.</p>
      <form onSubmit={e=>submit(e,'ordenes',order,result=>{setYear(String(order.anio));setOrderId(String(result.orden_id));setLines([emptyLine()]);setOrder({...order,numero_orden:''})})}><div className="pr-grid">
        <Field label="Número del pedido"><input required disabled={busy} maxLength={20} value={order.numero_orden} onChange={e=>setOrder({...order,numero_orden:e.target.value})}/></Field>
        <Field label="Año del nuevo pedido"><input required disabled={busy} type="number" min="2000" max="2200" value={order.anio} onChange={e=>setOrder({...order,anio:e.target.value})}/></Field>
      </div><button disabled={busy} className="pr-primary">Crear pedido</button></form>
    </div>
    <div className="pr-panel"><h3>Cantidades del pedido</h3><p>Agrega combinaciones nuevas o selecciona una existente para actualizar su cantidad total solicitada.</p>
      <div className="pr-grid">
        <Field label="Año del pedido"><select required disabled={busy} value={year} onChange={e=>{setYear(e.target.value);setOrderId('');setLines([emptyLine()])}}><option value="">Seleccionar año</option>{years.map(y=><option key={y}>{y}</option>)}</select></Field>
        <Field label="Pedido"><select required disabled={busy || !year} value={orderId} onChange={e=>{setOrderId(e.target.value);setLines([emptyLine()])}}><option value="">Seleccionar pedido</option>{data.ordenes.filter(o=>String(o.anio)===year).map(o=><option key={o.orden_id} value={o.orden_id}>{o.numero_orden}</option>)}</select></Field>
      </div>
      <form onSubmit={e=>submit(e,`pedidos/${orderId}/cantidades`,{lineas:lines},()=>setLines([emptyLine()]))}>
        {lines.map((r,i)=>{const saved=existing(r.combina_id);return <div className="pr-edit" key={i}><div className="pr-grid">
          <Field label={`Combinación · fila ${i+1}`}><select required disabled={busy || !orderId} value={r.combina_id} onChange={e=>choose(i,e.target.value)}><option value="">Seleccionar combinación</option>{data.combinaciones.filter(c=>!lines.some((other,j)=>j!==i && String(c.combina_id)===other.combina_id)).map(c=><option key={c.combina_id} value={c.combina_id}>{c.producto}</option>)}</select></Field>
          <Field label={`Cantidad solicitada · fila ${i+1}`}><input required disabled={busy || !orderId} type="number" min={Math.max(1,Number(saved?.asignadas || 0))} step="1" value={r.cantidad} onChange={e=>change(i,'cantidad',e.target.value)}/></Field>
        </div>{saved && <p className="pr-muted">Cantidad actual: {saved.cantidad_solicitada}. Ya hay {saved.asignadas} prendas asignadas a tarjetas.</p>}{lines.length>1 && <button type="button" disabled={busy} onClick={()=>setLines(lines.filter((_,j)=>i!==j))}>Quitar fila {i+1}</button>}</div>})}
        <div className="pr-actions pr-spaced-actions"><button type="button" disabled={busy || !orderId || lines.length>=100} onClick={()=>setLines([...lines,emptyLine()])}>Agregar otra combinación</button><button disabled={busy || !orderId} className="pr-primary">Guardar cantidades</button></div>
      </form>
    </div>
    <div className="pr-panel"><h3>Detalles del pedido</h3><p>Usa los filtros de año y pedido de arriba para consultar sus combinaciones.</p>
      <div className="pr-scroll"><table><thead><tr>{['Año','Pedido','Combinación','Solicitadas','Asignadas a rollos','Sin asignar','Acción'].map(h=><th key={h}>{h}</th>)}</tr></thead><tbody>{details.map(d=><tr key={d.detalle_id}><td>{d.anio}</td><td>{d.numero_orden}</td><td>{d.producto}</td><td>{d.cantidad_solicitada}</td><td>{d.asignadas}</td><td>{Number(d.cantidad_solicitada)-Number(d.asignadas)}</td><td><button type="button" disabled={busy} aria-label={`Editar cantidad de ${d.producto} del pedido ${d.numero_orden}`} onClick={()=>edit(d)}>Editar cantidad</button></td></tr>)}{!details.length && <tr><td colSpan={7}>No hay combinaciones para este pedido.</td></tr>}</tbody></table></div>
    </div>
  </>
}
