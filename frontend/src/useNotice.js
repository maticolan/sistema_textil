import { createContext, useCallback, useContext } from 'react'
export const NotificationContext=createContext(null)
export function useNotice(source) {
  const store=useContext(NotificationContext)
  if(!store)throw new Error('Falta el proveedor de notificaciones.')
  return useCallback((message,options)=>store.show(message,source,options),[store,source])
}
export function useDismissNotices() {
  return useContext(NotificationContext).dismiss
}
