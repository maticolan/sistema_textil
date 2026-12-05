const loomName=loom=>loom ? `${loom.numero} · ${loom.nombre || (loom.tamano==='GRANDE'?'Grande':'Chico')}` : 'Pendiente de asignar'

export default function LoomFields({poncho,looms,value,onChange,disabled=false,locked={}}) {
  const fields=poncho ? [['telar_a_id','Telar de la cara A'],['telar_b_id','Telar de la cara B']] : [['telar_id','Telar del rollo']]
  return <>{fields.map(([key,label])=>{
    const other=poncho ? value[key==='telar_a_id'?'telar_b_id':'telar_a_id'] : null
    return <label className="pr-field" key={key}><span>{label}</span><select required disabled={disabled || Boolean(locked[key])} value={value[key] || ''} onChange={e=>onChange({...value,[key]:e.target.value})}><option value="">Seleccionar telar</option>{looms.filter(l=>!other || String(l.telar_id)!==String(other)).map(l=><option key={l.telar_id} value={l.telar_id}>{loomName(l)}</option>)}</select></label>
  })}</>
}
