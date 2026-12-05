// Espera a que termine cada consulta; pestañas ocultas no generan tráfico.
export function startPolling(task,{interval=1000,schedule=setTimeout,cancel=clearTimeout,visible=()=>true,onError=()=>{}}={}) {
  let active=true,timer=null
  async function run() {
    if(!active)return
    try{if(visible())await task()}catch(e){if(active)onError(e)}
    finally{if(active)timer=schedule(run,interval)}
  }
  Promise.resolve().then(run)
  return ()=>{active=false;if(timer!==null)cancel(timer)}
}
