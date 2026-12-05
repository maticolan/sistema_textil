// Una sola notificación. El temporizador anterior nunca puede cerrar una nueva.
export function createNotifications({schedule=setTimeout,cancel=clearTimeout}={}) {
  let current=null,timer=null,sequence=0
  const listeners=new Set(),last=new Map()
  const emit=()=>listeners.forEach(fn=>fn())
  function dismiss(id) {
    if(id!==undefined && current?.id!==id)return
    if(timer!==null)cancel(timer)
    timer=null;current=null;emit()
  }
  function show(value,source='app',{dedupe=false}={}) {
    const text=typeof value==='object' ? value?.text : value
    if(!text){last.delete(source);if(current?.source===source)dismiss();return}
    const error=typeof value==='object' ? Boolean(value.error) : !/✅|guardad|cread|actualizad|asignad|registrad|eliminad|contraseña temporal|sesión cerrada/i.test(text)
    const fingerprint=`${error}:${text}`
    if(dedupe && last.get(source)===fingerprint)return
    last.set(source,fingerprint)
    if(timer!==null)cancel(timer)
    const id=++sequence
    current={id,source,text:String(text).replace(/^[✅❌]\s*/,''),error}
    timer=schedule(()=>dismiss(id),error?8000:5000)
    emit()
  }
  return {show,dismiss,getSnapshot:()=>current,subscribe(fn){listeners.add(fn);return()=>listeners.delete(fn)}}
}
