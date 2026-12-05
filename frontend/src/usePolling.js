import { useEffect } from 'react'
import { startPolling } from './polling.js'
export function usePolling(task,enabled=true) {
  useEffect(()=>{
    if(!enabled)return
    return startPolling(task,{visible:()=>document.visibilityState!=='hidden'})
  },[task,enabled])
}
