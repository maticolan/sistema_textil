import { useEffect, useState, useSyncExternalStore } from 'react'
import { createPortal } from 'react-dom'
import { createNotifications } from './notifications.js'
import './Notifications.css'
import { NotificationContext } from './useNotice.js'

export default function NotificationProvider({children}) {
  const [store]=useState(()=>createNotifications())
  const notice=useSyncExternalStore(store.subscribe,store.getSnapshot)
  // El portal también funciona sobre el panel de pantalla completa.
  const [container,setContainer]=useState(document.body)
  useEffect(()=>{const changed=()=>setContainer(document.fullscreenElement || document.body);document.addEventListener('fullscreenchange',changed);return()=>document.removeEventListener('fullscreenchange',changed)},[])
  return <NotificationContext.Provider value={store}>{children}{notice && createPortal(<div className={`app-toast ${notice.error?'is-error':''}`} role={notice.error?'alert':'status'} key={notice.id}><span>{notice.text}</span><button type="button" aria-label="Cerrar notificación" onClick={()=>store.dismiss(notice.id)}>×</button></div>,container)}</NotificationContext.Provider>
}
