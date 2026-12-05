import { useNotice } from './useNotice.js'
import { useState } from 'react'
export default function Cuenta({apiUrl,fetchConToken,onDone,required,onCancel}) {
  const [form,setForm]=useState({actual:'',nueva:'',confirmar:''})
  const setError=useNotice('cuenta'),[busy,setBusy]=useState(false)
  async function save(e){
    e.preventDefault();if(busy)return
    if(form.nueva!==form.confirmar){setError('Las contraseñas nuevas no coinciden.');return}
    setBusy(true);setError('')
    try {
      const r=await fetchConToken(`${apiUrl}/auth/password`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(form)})
      const d=await r.json();if(!r.ok)throw new Error(d.mensaje)
      setForm({actual:'',nueva:'',confirmar:''});onDone()
    }catch(e){setError({text:e.message,error:true})}finally{setBusy(false)}
  }
  return <section className="produccion"><div className="pr-panel"><h2>{required?'Actualiza tu contraseña para continuar':'Cambiar contraseña'}</h2><p>Usa al menos 12 caracteres. Al guardar se cerrarán las sesiones abiertas de tu cuenta.</p><form onSubmit={save}><div className="pr-grid">{[['actual','Contraseña actual'],['nueva','Nueva contraseña'],['confirmar','Repetir nueva contraseña']].map(([key,label])=><label className="pr-field" key={key}><span>{label}</span><input type="password" autoComplete={key==='actual'?'current-password':'new-password'} minLength={key==='actual'?1:12} maxLength={128} required value={form[key]} onChange={e=>setForm({...form,[key]:e.target.value})}/></label>)}</div><div className="pr-actions"><button disabled={busy} className="pr-primary">Guardar contraseña</button>{!required&&<button type="button" disabled={busy} onClick={onCancel}>Cancelar</button>}</div></form></div></section>
}
